"""Final ROS setpoint gate and recovery, owned by the existing PathFollower.

Planning runs in a worker so OFFBOARD setpoint streaming stays at 20 Hz.
Only the control callback publishes commands; workers never touch MAVROS.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import math
import time
import numpy as np
from pathlib import Path
import numpy as np
from geometry_msgs.msg import PoseStamped, PoseArray
from sensor_msgs.msg import PointCloud2
import sensor_msgs_py.point_cloud2 as pc2
from .config import ROOT
from .geofence import Geofence
from .obstacles import ObstacleMap, glb_boxes
from .collisions import navigation_boxes
from .validation import validate_waypoint
from .trajectory import replan, return_route
from .recovery import Recovery, vertical_recovery, recovery_route
from .visualization import NavigationVisuals


def xyz(pose):
    p = pose.pose.position
    return (p.x, p.y, p.z)


class NavigationGuard:
    def __init__(self, node, config):
        self.node, self.config = node, config
        source = node.get_parameter('environment_glb').value or str(ROOT/'gazebo_simulation/worlds'/config['environment']['glb'])
        self.map = ObstacleMap(config, navigation_boxes(config,source))
        self.fence = Geofence(config['geofence'])
        self.recovery = Recovery(config)
        self.visuals = NavigationVisuals(node, config)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.future = None
        self.key, self.route, self.target = None, [], None
        self.target_pairs = {}
        self.view_overrides = {}
        self.view_target_overrides = {}
        self.target_wait_started = None
        self.hold = None
        self.map_time, self.pose_time = time.monotonic(), None
        self.map_stamp = None
        self.map_frame = None
        self.depth_time = None
        self.depth_stamp = None
        self.recovery_route = []
        self.last_recovery = 'normal'
        self.generation = 0
        self.travelled = []
        self.skipped = []
        self.request_started = None
        self.request_sim_started = None
        self.replans = {}
        self.original_speed = float(node.get_parameter('inspection_speed_mps').value)
        self.velocity_futures = []
        self.velocity_pending = False
        self.fallback_mode = None
        self.fallback_started = None
        self.rtl_confirmed = False
        self.last_mode_request = 0.
        from rclpy.qos import QoSProfile, DurabilityPolicy
        node.create_subscription(PoseArray, '/navigation/inspection_target_pair', self.target_pair_cb,
                                 QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
        node.create_subscription(PoseArray, '/navigation/coverage_inspection_pairs', self.coverage_pairs_cb,
                                 QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
        # Building the immutable obstacle snapshot must not block /clock or
        # the flight timer. Install it atomically after processing completes.
        from rclpy.callback_groups import MutuallyExclusiveCallbackGroup
        self.map_group = MutuallyExclusiveCallbackGroup()
        self.depth_group = MutuallyExclusiveCallbackGroup()
        node.create_subscription(PointCloud2, '/octomap_point_cloud_centers', self.map_cb, 1,
                                 callback_group=self.map_group)
        # OctoMap's centers topic is change-published and may remain silent
        # while the scene is unchanged. Keep a separate, lightweight freshness
        # clock on the sanitized stream to distinguish that from sensor loss,
        # without receiving another copy of each 22 MB source cloud.
        node.create_subscription(PointCloud2, '/points_clean', self.depth_cb, 1,
                                 callback_group=self.depth_group)
        node.get_logger().info(f"[NAV] Environment: {config['environment']['name']}")
        node.get_logger().info(f'[COLLISIONS] loaded={len(self.map.boxes)} source=runtime_SDF_or_shared_generator offset={config["world_to_odom"]}')
        node.get_logger().info(f'[GEOFENCE] X={self.fence.low[0], self.fence.high[0]}, Y={self.fence.low[1], self.fence.high[1]}, Z={self.fence.low[2], self.fence.high[2]}; margin={self.fence.margin}')
        takeoff = (node.takeoff_x, node.takeoff_y, node.takeoff_z)
        if validate_waypoint(*takeoff, config, self.map).status != 'valid':
            raise ValueError('Unsafe configured takeoff target; refusing to start')
        self.takeoff_checked = False
        self.takeoff_trigger_logged = False
        self.takeoff_start = None
        self.recovery_heading = None

    def coverage_pairs_cb(self, msg):
        if msg.header.frame_id != 'odom' or len(msg.poses) % 2:
            return
        for a,b in zip(msg.poses[::2],msg.poses[1::2]):
            key = tuple(round(v,6) for v in (a.position.x,a.position.y,a.position.z))
            self.target_pairs[key] = (b.position.x,b.position.y,b.position.z)

    def target_pair_cb(self, msg):
        if msg.header.frame_id != 'odom' or len(msg.poses) != 2:
            return
        a, b = msg.poses
        key = tuple(round(v, 6) for v in (a.position.x, a.position.y, a.position.z))
        self.target_pairs[key] = (b.position.x, b.position.y, b.position.z)

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)

    def observe(self, pose):
        # v2 receives fixed-world Gazebo odom; legacy profiles use the
        # configured aligned MAVROS frame.
        if pose.header.frame_id not in (self.config['frame_id'], 'map'):
            self.node.get_logger().error('[NAV] Invalid pose frame; refusing position update')
            return False
        if self.config['navigation'].get('ground_truth_navigation'):
            from frame_sync import finite_pose,stamp
            acquired = stamp(pose)
            age = self.node._sim_seconds()-acquired
            previous = getattr(self,'_last_pose_acquisition',0.)
            if not finite_pose(pose) or acquired<=previous or not -.1<=age<=self.config['navigation']['pose_timeout']:
                self.node.get_logger().error('[NAV] Invalid physical acquisition: stamp=%s age=%s previous=%s' % (acquired,age,previous),throttle_duration_sec=2.)
                return False
            self._last_pose_acquisition = acquired
        self.pose_time = time.monotonic()
        point = xyz(pose)
        self.visuals.observe(point)
        if self.fence.contains(point, safe=True) and self.map.point_free(point):
            if not self.travelled:
                self.travelled.append(point)
            elif math.dist(self.travelled[-1],point) >= .5:
                # Never bridge a telemetry jump or a corner through an obstacle.
                if not self.map.segment_free(self.travelled[-1],point):
                    self.travelled = []
                self.travelled.append(point)
        return True

    def map_cb(self, msg):
        started=time.monotonic()
        started_sim=self.node._sim_seconds()
        if msg.header.frame_id != 'odom':
            self.node.get_logger().warning('[NAV] Ignoring obstacle map outside odom frame')
            return
        flight_floor = self.map.ground + self.map.ground_clearance
        # Decode and filter equally typed PointCloud2 fields in NumPy. The old
        # per-point Python loop held the GIL while walking tens of thousands of
        # voxels and could starve the OFFBOARD control timer.
        cloud = np.asarray(pc2.read_points_numpy(
            msg, field_names=('x', 'y', 'z'), skip_nans=True), dtype=np.float64).reshape((-1, 3))
        finite = np.isfinite(cloud).all(axis=1)
        above_floor = finite & (cloud[:, 2] > flight_floor)
        points = cloud[above_floor]
        below_flight_floor = int(np.count_nonzero(finite & ~above_floor))
        if len(points) > 200000:
            self.node.get_logger().error('[NAV] Obstacle map exceeds budget; requesting safe landing')
            self.node._control_events.append((self.fail,'Obstacle map overflow'))
            return
        # Static collision boxes and their spatial index do not change between
        # live OctoMap revisions; rebuild only the dynamic voxel index.
        updated = self.map.with_dynamic(points)
        result=(updated,msg.header.stamp.sec + msg.header.stamp.nanosec/1e9,
                msg.header.frame_id,len(points),below_flight_floor,flight_floor)
        self.node._control_events.append((self._install_live_map,result))
        if hasattr(self.node,'_frame_diagnostics_pub'):
            import json
            info=dict(event='map_build',acquisition_s=result[1],started_sim_s=started_sim,
                finished_sim_s=self.node._sim_seconds(),elapsed_wall_s=time.monotonic()-started,
                accepted_voxels=len(points),excluded_voxels=below_flight_floor)
            self.node._frame_diagnostics_pub.publish(self.node._frame_diagnostics_type(data=json.dumps(info)))

    def depth_cb(self, msg):
        from frame_sync import stamp
        acquired = stamp(msg)
        age = self.node._sim_seconds() - acquired
        if not msg.header.frame_id or not math.isfinite(acquired) or acquired <= 0.:
            self.node.get_logger().warning(
                '[NAV] Rejected depth liveness sample: frame=%r acquisition=%.3f' %
                (msg.header.frame_id, acquired), throttle_duration_sec=2.)
            return
        # Acquisition freshness is validated by the sanitizer in its own
        # clock domain. This node uses monotonic time for stream liveness;
        # its local /clock callback can lag under point-cloud load.
        self.depth_time = time.monotonic()
        self.depth_stamp = acquired

    def _install_live_map(self, result):
        updated,acquired,frame,count,excluded,floor = result
        age=self.node._sim_seconds()-acquired
        if not -.1<=age<=self.config['navigation']['map_timeout']:
            self.node.get_logger().warning('[NAV] Discarded stale obstacle acquisition age=%.3f' % age)
            return
        self.map = updated
        self.map_time = time.monotonic()
        self.map_stamp = acquired
        self.map_frame = frame
        self.node.get_logger().info(
            f'[NAV] live obstacle voxels={count} below_flight_floor_excluded={excluded} '
            f'floor_z={floor:.3f} frame=odom', throttle_duration_sec=10.)

    def _log_clearance_conflict(self, context):
        """Record synchronized pose/frame/map evidence before failing closed."""
        import json
        pose = self.node.pose
        local = getattr(self.node, '_local_pose', None)
        if pose is None:
            return
        p = xyz(pose)
        diagnostics = self.map.clearance_diagnostics(p)
        pose_stamp = pose.header.stamp.sec + pose.header.stamp.nanosec/1e9
        local_stamp = (local.header.stamp.sec + local.header.stamp.nanosec/1e9) if local else None
        map_stamp = self.map_stamp
        if local:
            from navigation_frames import yaw
            angle = math.remainder(yaw(local.pose.orientation)-yaw(pose.pose.orientation), 2*math.pi)
            c, s = math.cos(angle), math.sin(angle)
            lp = local.pose.position
            op = pose.pose.position
            frame_translation = (lp.x-(c*op.x-s*op.y), lp.y-(s*op.x+c*op.y), lp.z-op.z)
            frame_yaw_deg = math.degrees(angle)
            local_position = xyz(local)
        else:
            frame_translation, frame_yaw_deg, local_position = None, None, None
        offset = tuple(float(v) for v in self.config.get('world_to_odom', (0.,0.,0.)))
        report = {
            'event': 'CLEARANCE_CONFLICT', 'context': context,
            'pose': {'position': p, 'frame': pose.header.frame_id, 'stamp_sim_s': pose_stamp,
                     'gazebo_world_position': tuple(a-b for a,b in zip(p,offset)),
                     'source': 'Gazebo truth via /navigation/vehicle_pose' if self.config['navigation'].get('ground_truth_navigation') else 'MAVROS local pose'},
            'px4': {'position': local_position, 'frame': local.header.frame_id if local else None,
                    'stamp_sim_s': local_stamp,
                    'odom_to_px4_translation_m': frame_translation,
                    'odom_to_px4_yaw_deg': frame_yaw_deg,
                    'pose_stamp_skew_s': abs(pose_stamp-local_stamp) if local_stamp is not None else None},
            'obstacle_map': {'frame': self.map_frame, 'stamp_sim_s': map_stamp,
                             'pose_map_skew_s': abs(pose_stamp-map_stamp) if map_stamp is not None else None,
                             'transform': 'OctoMap TF2 cloud -> odom; no second transform in NavigationGuard',
                             'revision': self.map.revision},
            'applied_setpoint_conversion': getattr(self.node, '_last_navigation_command', None),
            'clearance': diagnostics,
        }
        self.node.get_logger().error('[CLEARANCE_CONFLICT] '+json.dumps(report, separators=(',',':')))

    def pose_command(self, point, reference=None):
        msg = deepcopy(reference) if reference is not None else PoseStamped()
        msg.header.frame_id = 'odom'
        msg.header.stamp = self.node.get_clock().now().to_msg()
        msg.pose.position.x, msg.pose.position.y, msg.pose.position.z = map(float, point)
        if self.target is not None and self.node.pose is not None:
            p = xyz(self.node.pose)
            yaw = math.atan2(self.target[1]-p[1], self.target[0]-p[0])
            msg.pose.orientation.x = msg.pose.orientation.y = 0.
            msg.pose.orientation.z, msg.pose.orientation.w = math.sin(yaw/2), math.cos(yaw/2)
        elif reference is None:
            if self.recovery.active and self.recovery_heading is not None:
                msg.pose.orientation = deepcopy(self.recovery_heading)
            else:
                msg.pose.orientation.w = 1.
        return msg

    def reset(self):
        self.generation += 1
        if self.future:
            self.future.cancel()
        self.future = None
        self.key, self.route, self.hold, self.target = None, [], None, None
        self.request_started = None

    def fail(self, reason, allow_return=True):
        if self.fallback_mode:
            return
        self.node.get_logger().error(f'[GEOFENCE] Emergency fallback: {reason}')
        self.node._navigation_failure_reason = getattr(self.node,'_navigation_failure_reason',None) or reason
        self.node._stop_reason = self.node._stop_reason or reason
        self.node.get_logger().error(f'[MISSION] Stopping because: {reason}')
        self.reset()
        if (allow_return and self.config['navigation'].get('ground_truth_navigation') and
                self.config['emergency']['return_home_on_failure'] and not self.node._returning_home and
                self.node.pose is not None and self.map.point_free(xyz(self.node.pose)) and
                self.fence.contains(xyz(self.node.pose),safe=True) and
                self.pose_time is not None and time.monotonic()-self.pose_time<self.config['navigation']['pose_timeout'] and
                time.monotonic()-self.map_time<self.config['navigation']['map_timeout']):
            self.node.fault=True
            self.node._begin_return(reason)
            return
        # PX4 RTL navigates in its drifting estimator/home frame; use checked
        # odom return above for truth navigation, or LAND if no safe route exists.
        self.fallback_mode = ('AUTO.RTL' if not self.config['navigation'].get('ground_truth_navigation') and
                              self.config['emergency']['return_home_on_failure'] else 'AUTO.LAND')
        self.fallback_started = time.monotonic()
        self.node._publish_status('GEOFENCE_FAILSAFE')
        self.node._call_set_mode(self.fallback_mode)
        if self.fallback_mode == 'AUTO.LAND':
            self.node.landing = True

    def _speed_limit(self, speed):
        # SetMode/parameter services are asynchronous; no blocking in 20 Hz loop.
        from mavros_msgs.srv import ParamSetV2
        from rcl_interfaces.msg import ParameterType
        if not self.node.param_v2_cli.service_is_ready():
            return False
        self.velocity_futures = []
        for name in ('MPC_XY_VEL_MAX', 'MPC_XY_CRUISE', 'MPC_Z_VEL_MAX_UP', 'MPC_Z_VEL_MAX_DN'):
            req = ParamSetV2.Request()
            req.force_set, req.param_id = True, name
            req.value.type, req.value.double_value = ParameterType.PARAMETER_DOUBLE, float(speed)
            self.velocity_futures.append(self.node.param_v2_cli.call_async(req))
        self.velocity_pending = True
        return True

    def monitor(self):
        """Return True if recovery/failsafe owns this control cycle."""
        now = time.monotonic()
        if self.fallback_mode:
            if self.fallback_mode == 'AUTO.RTL':
                if self.node.state.mode == 'AUTO.RTL':
                    self.rtl_confirmed = True
                # RTL rejection or prolonged recovery falls back to LAND.
                if ((not self.rtl_confirmed and now-self.fallback_started > 3.)
                        or now-self.fallback_started > self.config['emergency']['recovery_timeout']):
                    self.fallback_mode = 'AUTO.LAND'
                    self.node.landing = True
                if now-self.last_mode_request > 1.:
                    self.node._call_set_mode(self.fallback_mode)
                    self.last_mode_request = now
            return True
        if self.node.pose is None:
            return True
        p = xyz(self.node.pose)
        if not all(math.isfinite(v) for v in p):
            self.fail('Nonfinite position')
            return True
        if self.node.state.armed and (self.pose_time is None or now-self.pose_time > self.config['navigation']['pose_timeout']):
            self.fail(f'Position telemetry stale: received_age={now-self.pose_time:.3f}s limit={self.config["navigation"]["pose_timeout"]:.3f}s' if self.pose_time is not None else 'Position telemetry absent')
            return True
        if self.node.taking_off:
            if self.takeoff_start is None:
                self.takeoff_start = p
            target = (self.node.takeoff_x, self.node.takeoff_y, self.node.takeoff_z)
            if not self.map.segment_free(p, target, ground_exempt=True):
                nearest = sorted(self.map.dynamic,
                                 key=lambda cell: sum((v*self.map.voxel_size-a)**2 for v, a in zip(cell, p)))[:5]
                self.node.get_logger().error(
                    f'[NAV] Blocked takeoff: start={p}, target={target}, '
                    f'ground={self.map.ground}, nearest occupied cells={nearest}')
                self.node.fault = True
                self.fail('Takeoff corridor blocked')
                return True
        if not self.node.state.armed:
            return False
        from safety.obstacle_freshness import (live_obstacle_failure_reason,
                                               home_descent_can_use_initialized_map)
        # Sample the same monotonic clock after reading the concurrently
        # updated receipt timestamp; `now` belongs to the timer's earlier entry.
        depth_age = None if self.depth_time is None else time.monotonic()-self.depth_time
        approach=getattr(self.node,'_home_approach',None)
        home_descent=home_descent_can_use_initialized_map(
            getattr(self.node,'_returning_home',False),
            getattr(approach,'phase',None))
        # Once aligned over the H, the descent follows its checked vertical
        # corridor in the initialized map. Keep map, pose, velocity and
        # corridor checks active; the remote depth stream is no longer needed.
        reason = live_obstacle_failure_reason(
            self.map_stamp is not None, 0.0 if home_descent else depth_age)
        if reason:
            self.fail(reason)
            return True
        map_age = now-self.map_time
        if map_age > self.config['navigation']['map_timeout']:
            self.node.get_logger().warning(
                '[NAV] OctoMap unchanged for %.3fs while depth input remains fresh (%.3fs); retaining initialized map' %
                (map_age, depth_age), throttle_duration_sec=5.)
        if approach is not None and approach.phase=='descending':
            from flight_gates import home_corridor_safe
            if not home_corridor_safe(p,approach,self.config,self.map):
                self.fail(f'home_descent_corridor_unsafe: position={p}, frame={self.config["frame_id"]}')
                return True
            # The lower virtual flight floor alone is exempted here; stale
            # telemetry/map, XY/upper fences and every collision stay checked.
            return False
        if self.node.taking_off:
            # The launch/descent corridor may cross min_z, never the XY fence.
            xy_safe = all(a <= v <= b for v,a,b in zip(p[:2], self.fence.safe_low[:2], self.fence.safe_high[:2]))
            upper_exceeded = p[2] > self.fence.safe_high[2]
            if not xy_safe or upper_exceeded:
                if not self.takeoff_trigger_logged:
                    import json
                    self.takeoff_trigger_logged = True
                    local = getattr(self.node, '_local_pose', None)
                    details = dict(horizontal_exceeded=not xy_safe, vertical_upper_exceeded=upper_exceeded,
                        measured=p, target=(self.node.takeoff_x,self.node.takeoff_y,self.node.takeoff_z),
                        start_reference=self.takeoff_start, safe_low=self.fence.safe_low,
                        safe_high=self.fence.safe_high, world_to_odom=self.config['world_to_odom'],
                        home_world=self.config.get('drone_home',{}).get('pad_center_world_m'),
                        measured_frame=self.node.pose.header.frame_id, limits_frame=self.config['frame_id'],
                        target_frame='odom', local_frame=local.header.frame_id if local else None,
                        local_position=xyz(local) if local else None,
                        armed=self.node.state.armed, mode=self.node.state.mode,
                        taking_off=self.node.taking_off, speed_mps=self.node._speed)
                    self.node.get_logger().error('[TAKEOFF_LIMIT] '+json.dumps(details))
                self.fail('Takeoff outside horizontal/upper safety limits: '
                          f'horizontal={not xy_safe}, vertical_upper={upper_exceeded}, '
                          f'z={p[2]:.6f}, upper={self.fence.safe_high[2]:.6f}')
                return True
            # Check the whole initial takeoff corridor using raw obstacle volumes,
            # exempting only launch-floor clearance, never walls or foliage.
            if not self.takeoff_checked:
                target = (self.node.takeoff_x, self.node.takeoff_y, self.node.takeoff_z)
                if any(b.intersects(p, target) for b in self.map.static):
                    self.fail('Takeoff corridor blocked by static obstacles')
                    return True
                self.takeoff_checked = True
            return False
        outcome = self.recovery.update(p, self.node.get_clock().now().nanoseconds/1e9)
        if outcome == 'normal':
            return False
        if outcome == 'failed':
            self.fail(f'Boundary recovery timeout or invalid position: position={p}, target={self.recovery.target}, '
                      f'elapsed={self.node.get_clock().now().nanoseconds/1e9-self.recovery.started if self.recovery.started is not None else 0.:.3f}s, frame={self.config["frame_id"]}')
            return True
        if outcome == 'resumed':
            if not self._speed_limit(self.original_speed):
                self.fail('Cannot restore PX4 velocity limits')
                return True
            self.reset()
            self.last_recovery = 'normal'
            self.node.get_logger().info('[GEOFENCE] Safe position confirmed; resuming saved mission')
            self.node._publish_status('REVISIT_ACTIVE' if self.node._primary_done else 'COVERAGE_ACTIVE')
            return False
        if self.last_recovery != 'recovering':
            self.recovery_heading = deepcopy(self.node.pose.pose.orientation)
            self.reset()
            self.node._publish_status('GEOFENCE_RECOVERY')
            self.node.get_logger().warning(f'[GEOFENCE] Boundary approached/exceeded at {p}; recovery owns navigation')
            violations={axis:dict(value=value,low=lo,high=hi) for axis,value,lo,hi in
                        zip('xyz',p,self.fence.safe_low,self.fence.safe_high) if not lo<=value<=hi}
            self.node._recovery_trigger=dict(violations=violations,position=p,
                wall_time=time.time(),monotonic_time=now,mode=self.node.state.mode,battery_percent=self.node._battery_end,
                speed_mps=self.node._speed,frame_id=self.config['frame_id'],
                safe_low=self.fence.safe_low,safe_high=self.fence.safe_high,
                world_to_odom=self.config['world_to_odom'],
                command=getattr(self.node,'_last_navigation_command',None),
                waypoint_position=xyz(self.node.path[0]) if self.node.path else None,
                virtual_ground_floor=self.map.ground+self.map.ground_clearance,
                collision_volumes=len(self.map.boxes),target=self.recovery.target,
                waypoint=self.node._inspection_key(self.node.path[0]) if self.node.path else None)
            self.node.get_logger().warning('[RECOVERY_TRIGGER] '+__import__('json').dumps(self.node._recovery_trigger))
            if not self._speed_limit(self.config['navigation']['recovery_speed']):
                self.fail('Cannot reduce PX4 velocity limits')
                return True
        self.last_recovery = 'recovering'
        if self.velocity_pending and all(f.done() for f in self.velocity_futures):
            if not all(f.exception() is None and f.result() is not None and f.result().success for f in self.velocity_futures):
                self.fail('PX4 rejected recovery velocity limit')
                return True
            self.velocity_pending = False
        target = self.recovery.target
        climb=vertical_recovery(p,target,self.config,self.map)
        if climb is not None:
            self.node.get_logger().info(f'[RECOVERY] vertical escape start={p} target={climb}; '
                f'virtual_floor={self.map.ground+self.map.ground_clearance:.6f}; '
                'virtual ground clearance exempted; collision checks retained',throttle_duration_sec=2.)
            self.node.sp_pub.publish(self.pose_command(climb))
            return True
        if not self.fence.contains(target, safe=True) or not self.map.point_free(target):
            self.fail('No collision-free boundary return target')
            return True
        if not self.map.segment_free(p, target):
            if not self.map.point_free(p):
                self._log_clearance_conflict('recovery_start_vertical_escape')
                self.fail('Recovery start conflicts with obstacle/ground clearance; no safe vertical escape')
                return True
            if self.future is None and not self.route:
                self.future=self.pool.submit(recovery_route,p,target,self.config,self.map)
                self.request_started=now
            if self.future is not None and not self.future.done():
                self.node.sp_pub.publish(self.pose_command(p))
                return True
            if self.future is not None:
                try:
                    self.route=self.future.result() or []
                except Exception as exc:
                    self.fail('Recovery planner exception: '+str(exc))
                    return True
                self.future=None
            if not self.route:
                self.fail('No collision-free recovery route after bounded A*')
                return True
            while self.route and math.dist(p,self.route[0])<.2:
                self.route.pop(0)
            next_point=self.route[0] if self.route else target
            if not self.map.segment_free(p,next_point):
                self.fail('Recovery route changed by live obstacles')
                return True
            self.node.sp_pub.publish(self.pose_command(next_point))
            return True
        # A breached current point makes an intermediate lead point outside the
        # fence unavoidable. Send only the validated interior target to PX4;
        # reduced PX4 velocity limits provide the slowed recovery.
        self.node.sp_pub.publish(self.pose_command(target))
        self.visuals.publish_plan([p, target])
        return True

    def track(self, requested, inspection=True):
        """Return (setpoint, endpoint_reached, rejected). Keeps mission endpoints intact."""
        p, goal = xyz(self.node.pose), xyz(requested)
        if requested.header.frame_id not in ('', 'odom', 'map'):
            self.node.get_logger().warning('[NAV] Rejected waypoint frame')
            return None, False, True
        view_key = tuple(round(v, 6) for v in goal)
        exact_target = self.view_target_overrides.get(view_key, self.target_pairs.get(view_key))
        if inspection and self.node._primary_done and exact_target is None:
            if self.target_wait_started is None:
                self.target_wait_started = time.monotonic()
            if time.monotonic()-self.target_wait_started > 3.:
                self.fail('Revisit inspection target metadata missing')
                return None, False, False
            self.node._publish_status('NAV_REPLANNING')
            return self.pose_command(p), False, False
        self.target_wait_started = None
        key = (*goal, requested.pose.orientation.z, requested.pose.orientation.w)
        if (key == self.key and self.request_sim_started is not None and
                self.node.get_clock().now().nanoseconds/1e9-self.request_sim_started > self.config['navigation'].get('waypoint_timeout',120.)):
            self.last_failure = 'waypoint_timeout: position not reached within budget'
            self.skipped.append(goal)
            return self.pose_command(p,requested), False, True
        if key != self.key:
            self.replans[key] = self.replans.get(key, 0) + 1
            if self.replans[key] > self.config['navigation']['max_replan_attempts']:
                self.last_failure = 'replan_budget_exhausted'
                self.skipped.append(goal)
                self.node.get_logger().warning('[NAV] Replan budget exhausted; target unresolved')
                return None, False, True
            self.reset()
            self.last_recovery = 'normal'
            self.key = key
            q = requested.pose.orientation
            yaw = math.atan2(2*(q.w*q.z+q.x*q.y), 1-2*(q.y*q.y+q.z*q.z))
            d = self.config['navigation']['inspection_distance']
            # Existing Path/PoseArray contract carries yaw but no 3D target.
            # Preserve its viewing ray as a fixed virtual facade target.
            self.target = (exact_target or (goal[0]+d*math.cos(yaw), goal[1]+d*math.sin(yaw), goal[2])) if inspection else None
            self.node.get_logger().info(f'[NAV] Requested waypoint: {goal}')
            for index,item in enumerate(getattr(self.node,'_coverage_plan',{}).get('waypoints',[]),1):
                if tuple(round(item[k],6) for k in ('x','y','z')) == tuple(round(v,6) for v in goal):
                    self.node.get_logger().info(f'[NAV] Building {item["building_id"]} facade={item["facade_id"]} '
                        f'waypoint={index}/{len(self.node._coverage_plan["waypoints"])} target={self.target}')
                    break
            endpoint = self.view_overrides.get(tuple(round(v,6) for v in goal),goal) if inspection else goal
            result = validate_waypoint(*endpoint, self.config, self.map, target=self.target)
            if result.point is None:
                self.last_failure = result.reason
                self.node.get_logger().warning(f'[GEOFENCE] target rejected reason={result.reason}')
                self.node.get_logger().warning(f'[NAV] Waypoint rejected: {result.reason}')
                self.skipped.append(goal)
                return None, False, True
            if result.status == 'corrected':
                self.node.get_logger().warning(f'[GEOFENCE] Waypoint outside safe zone or clearance; corrected waypoint: {result.point}')
            self.node.get_logger().info(f'[GEOFENCE] target accepted point={result.point}')
            self.hold = p
            self.request_started = time.monotonic()
            self.request_sim_started = self.node.get_clock().now().nanoseconds/1e9
            snapshot = self.map.planning_map(self.config['navigation'].get('obstacle_tracking_margin',.3))
            self.search_map = snapshot
            plan = getattr(self.node,'_coverage_plan',{})
            cached = plan.get('return_route') if not inspection else next((w.get('validated_route') for w in
                plan.get('waypoints',[]) if tuple(round(w[k],6) for k in ('x','y','z')) ==
                tuple(round(v,6) for v in goal) and abs(math.remainder(w['yaw']-yaw,2*math.pi))<1e-5),None)
            if cached:
                cached = [tuple(point) for point in cached]
            if (cached and math.dist(cached[-1],result.point)<1e-6 and
                    all(self.map.segment_free(a,b) for a,b in zip([p,*cached],cached))):
                self.future = self.pool.submit(lambda route=tuple(cached):list(route))
            else:
                if inspection:
                    self.future = self.pool.submit(replan, p, result.point, self.config, snapshot, self.target)
                else:
                    self.future = self.pool.submit(return_route, p, result.point, self.config,
                                                   snapshot, tuple(self.travelled), self.map)
            self.node._publish_status('NAV_REPLANNING' if inspection else 'RETURN_HOME')
        if self.future:
            if not self.map.point_free(self.hold) or not self.map.segment_free(p, self.hold):
                self.fail('Planning hold point is no longer safe')
                return None, False, False
            if time.monotonic()-self.request_started > self.config['navigation'].get('planning_timeout',self.config['emergency']['recovery_timeout']):
                self.fail('Path planning exceeded deadline')
                return None, False, False
            if not self.future.done():
                return self.pose_command(self.hold, requested), False, False
            try:
                self.route = self.future.result() or []
            except Exception as exc:
                self.fail(f'Planning exception: {exc}')
                return None, False, False
            self.future = None
            if not self.route:
                self.last_failure = getattr(self.search_map,'last_search','no_route')
                self.skipped.append(goal)
                self.node.get_logger().warning('[NAV] No route after bounded replanning; target recorded unresolved, continuing mission; '
                    + getattr(self.search_map, 'last_search', 'no search diagnostics'))
                return self.pose_command(self.hold, requested), False, True
            self.visuals.publish_plan([p, *self.route])
            self.node.get_logger().info('[NAV] Waypoint accepted; swept route checked')
        if not self.route:
            if not inspection:
                if math.dist(p,goal)>=self.node.tol:
                    self.key = None
                    return self.pose_command(p,requested),False,False
                return self.pose_command(goal,requested),True,False
            return None, True, False
        command = self.route[0]
        if not self.map.segment_free(p, command) or not self.fence.contains(command, safe=True):
            self.node.get_logger().warning('[NAV] Route changed by obstacle update; replanning same target')
            self.key = None
            if not self.map.point_free(p):
                self._log_clearance_conflict('route_changed_current_position')
                self.fail('Current position conflicts with updated obstacle clearance')
                return None, False, False
            return self.pose_command(p, requested), False, False
        if inspection and len(self.route) == 1 and not self.map.visible(command, self.target):
            self.key = None
            return self.pose_command(p, requested), False, False
        if math.dist(p, command) < self.node.tol:
            self.route.pop(0)
            if not self.route:
                self.node._publish_status(('REVISIT_ACTIVE' if self.node._primary_done else 'COVERAGE_ACTIVE') if inspection else 'RETURN_HOME')
                return self.pose_command(command, requested), True, False
        # Suppress captures on transit/recovery/hold setpoints, while retaining
        # the existing capture contract at the final corrected endpoint.
        self.node._publish_status((('REVISIT_ACTIVE' if self.node._primary_done else 'COVERAGE_ACTIVE')
                                  if len(self.route) <= 1 else 'NAV_TRANSIT') if inspection else 'RETURN_HOME')
        return self.pose_command(command, requested), False, False

    def improve_initial_view(self, requested, hold, reason=''):
        """Try a checked backoff/oblique view of the same facade after rejection."""
        if self.target is None:
            return False
        p = xyz(hold)
        direction = (p[0]-self.target[0],p[1]-self.target[1])
        length = math.hypot(*direction)
        if length < .1:
            return False
        nx,ny = (v/length for v in direction)
        candidates = [(p[0]+.5*nx,p[1]+.5*ny,p[2]),
                      (p[0]-.7*ny,p[1]+.7*nx,p[2]),
                      (p[0]+.7*ny,p[1]-.7*nx,p[2])]
        views = [(candidate,self.target) for candidate in candidates]
        if 'detail' in reason or 'uniform' in reason:
            # Backing away from an undecorated tall wall cannot add detail.
            # Frame its upper edge while retaining the facade and logical ID.
            for box in self.map.boxes:
                if not box.name.startswith('Building'):
                    continue
                tx,ty,tz = self.target
                on_face = (box.low[0]-.15 <= tx <= box.high[0]+.15
                           and box.low[1]-.15 <= ty <= box.high[1]+.15
                           and min(abs(tx-box.low[0]),abs(tx-box.high[0]),
                                   abs(ty-box.low[1]),abs(ty-box.high[1])) < .15)
                if not on_face:
                    continue
                camera_z = box.high[2]-.6
                new_z = camera_z-.50078
                if abs(new_z-p[2]) > .4:
                    views.insert(0,((p[0],p[1],new_z),(tx,ty,camera_z)))
                break
        planning = self.map.planning_map(self.config['navigation'].get('obstacle_tracking_margin',.3))
        for candidate,target in views:
            result = validate_waypoint(*candidate,self.config,planning,target=target,allow_correction=False)
            if result.point is not None and self.map.segment_free(p,result.point):
                key = tuple(round(v,6) for v in xyz(requested))
                self.view_overrides[key] = result.point
                self.view_target_overrides[key] = target
                self.node.get_logger().info(f'[NAV] Replanning initial view after rejected image: {result.point}; same facade target={target}; reason={reason}')
                self.replans.clear()
                self.reset()
                return True
        return False

    def validate_idle(self, command):
        p, goal = xyz(self.node.pose), xyz(command)
        result = validate_waypoint(*goal, self.config, self.map, start=p)
        if result.point is None:
            self.fail('Idle/low-battery waypoint has no safe direct route')
            return None
        return self.pose_command(result.point, command)
