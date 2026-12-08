"""Final ROS setpoint gate and recovery, owned by the existing PathFollower.

Planning runs in a worker so OFFBOARD setpoint streaming stays at 20 Hz.
Only the control callback publishes commands; workers never touch MAVROS.
"""
from copy import deepcopy
import math
import queue
import threading
import time
import numpy as np
from geometry_msgs.msg import PoseStamped, PoseArray
from sensor_msgs.msg import PointCloud2
import sensor_msgs_py.point_cloud2 as pc2
from std_msgs.msg import Header
from .config import ROOT
from .geofence import Geofence
from .obstacles import ObstacleMap
from .collisions import navigation_boxes
from .validation import validate_waypoint
from .trajectory import (cached_route_is_safe,
                         obstacle_tracking_margin)
from .recovery import Recovery, vertical_recovery, static_envelope_escape, live_voxel_escape
from .visualization import NavigationVisuals
from .obstacle_freshness import SIM_CLOCK_FUTURE_SKEW_S, return_replan_map_usable
from .latest_snapshot import close_latest_queue, offer_latest
from .planning_worker import PlanningExecutor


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
        # ISS-45: searches run in a separate process (no GIL sharing with the
        # ROS callbacks); falls back to the former in-process thread.
        self.pool = PlanningExecutor(node.get_logger())
        node.get_logger().info(f'[PLANNER_WORKER] mode={self.pool.mode}')
        self.future = None
        # OctoMap publishes a complete occupied-centre snapshot. Build its
        # dynamic index away from the ROS executor so a slow NumPy/SciPy update
        # cannot hold up acquisition callbacks. Keep only the newest pending
        # snapshot: older full snapshots have no value once a newer one exists.
        self._map_queue = queue.Queue(maxsize=1)
        self._map_worker_stop = threading.Event()
        self._map_queue_replaced = 0
        self._map_worker = threading.Thread(
            target=self._map_worker_loop, name='obstacle-map-builder', daemon=True)
        self._map_worker.start()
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
        self.depth_count = 0
        self.depth_last_gap = None
        self._depth_log_at = 0.0
        self.depth_qos_logged = False
        self.recovery_route = []
        self.last_recovery = 'normal'
        self.generation = 0
        self.travelled = []
        self.skipped = []
        self.request_started = None
        self.request_sim_started = None
        self.request_initial_distance_m = None
        self.request_best_distance_m = None
        self._return_timeout_replanned = False
        self.replans = {}
        self.original_speed = float(node.get_parameter('inspection_speed_mps').value)
        self.velocity_futures = []
        self.velocity_pending = False
        self.fallback_mode = None
        self.fallback_started = None
        self.rtl_confirmed = False
        self.last_mode_request = 0.
        from rclpy.qos import QoSProfile, DurabilityPolicy, ReliabilityPolicy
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
        # OctoMap's centers topic is change-published and /points_clean can
        # legitimately contain no obstacle endpoints when every depth ray
        # returns NaN/out-of-range. Track fresh, validated image acquisitions
        # independently so an empty scan neither looks like sensor loss nor
        # erases the conservative obstacle map.
        depth_qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
        node.create_subscription(Header, '/depth/image_heartbeat', self.depth_cb, depth_qos,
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
        self._map_worker_stop.set()
        close_latest_queue(self._map_queue, None)
        self._map_worker.join(timeout=1.0)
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
            if not finite_pose(pose) or acquired<=previous or not -SIM_CLOCK_FUTURE_SKEW_S<=age<=self.config['navigation']['pose_timeout']:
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
        if msg.header.frame_id != 'odom':
            self.node.get_logger().warning('[NAV] Ignoring obstacle map outside odom frame')
            return
        queued_at = time.monotonic()
        item = (msg, queued_at)
        replaced = offer_latest(self._map_queue, item)
        if replaced:
            # This topic contains a full map snapshot, so replacing an older
            # pending snapshot preserves the latest obstacle state. The map
            # freshness watchdog still runs from installation, not enqueue.
            self._map_queue_replaced += 1

    def _map_worker_loop(self):
        while not self._map_worker_stop.is_set():
            try:
                item = self._map_queue.get(timeout=.1)
            except queue.Empty:
                continue
            if item is None:
                break
            msg, queued_at = item
            try:
                self._build_live_map(msg, queued_at)
            except Exception as exc:
                self.node.get_logger().error(
                    f'[NAV_MAP_BUILD] failed: {type(exc).__name__}: {exc}')

    def _build_live_map(self, msg, queued_at):
        started=time.monotonic()
        started_sim=self.node._sim_seconds()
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
                msg.header.frame_id,len(points),below_flight_floor,flight_floor,
                started_sim,self.node._sim_seconds(),time.monotonic()-started,
                started-queued_at,self._map_queue_replaced)
        self.node._control_events.append((self._install_live_map,result))

    def depth_cb(self, msg):
        received = time.monotonic()
        header = msg.header if hasattr(msg, 'header') else msg
        acquired = header.stamp.sec + header.stamp.nanosec * 1e-9
        frame_id = header.frame_id
        age = self.node._sim_seconds() - acquired
        if not frame_id or not math.isfinite(acquired) or acquired <= 0.:
            self.node.get_logger().warning(
                '[NAV] Rejected depth liveness sample: frame=%r acquisition=%.3f' %
                (frame_id, acquired), throttle_duration_sec=2.)
            return
        # Acquisition freshness is validated by the sanitizer in its own
        # clock domain. This node uses monotonic time for stream liveness;
        # its local /clock callback can lag under point-cloud load.
        gap = None if self.depth_time is None else received-self.depth_time
        previous_stamp = self.depth_stamp
        self.depth_time = received
        self.depth_stamp = acquired
        self.depth_count += 1
        self.depth_last_gap = gap
        if not self.depth_qos_logged:
            self.depth_qos_logged = True
            try:
                endpoints = self.node.get_publishers_info_by_topic('/depth/image_heartbeat')
                qos = {
                    'publishers': [{'node': endpoint.node_name,
                                    'reliability': int(endpoint.qos_profile.reliability),
                                    'history': int(endpoint.qos_profile.history),
                                    'depth': int(endpoint.qos_profile.depth),
                                    'durability': int(endpoint.qos_profile.durability)}
                                   for endpoint in endpoints],
                    'subscribers': [{'node': endpoint.node_name,
                                     'reliability': int(endpoint.qos_profile.reliability),
                                     'history': int(endpoint.qos_profile.history),
                                     'depth': int(endpoint.qos_profile.depth),
                                     'durability': int(endpoint.qos_profile.durability)}
                                    for endpoint in self.node.get_subscriptions_info_by_topic('/depth/image_heartbeat')],
                }
            except Exception as exc:
                qos = [{'inspection_error': type(exc).__name__}]
            self.node.get_logger().info('[NAV_DEPTH_QOS] '+str(qos))
        if gap is None or gap >= 0.5 or received-self._depth_log_at >= 1.0:
            self._depth_log_at = received
            self.node.get_logger().info(
                '[NAV_DEPTH_RECEIPT] topic=/depth/image_heartbeat count=%d acquisition=%.6f '
                'sim_now=%.6f acquisition_age=%.3fs wall_ns=%d receipt_monotonic_ns=%d '
                'callback_gap=%s acquisition_delta=%s frame=%s' % (
                    self.depth_count, acquired, self.node._sim_seconds(), age,
                    time.time_ns(), time.monotonic_ns(),
                    'first' if gap is None else f'{gap:.3f}s',
                    'first' if previous_stamp is None else f'{acquired-previous_stamp:.6f}s',
                    frame_id))

    def _install_live_map(self, result):
        (updated,acquired,frame,count,excluded,floor,started_sim,finished_sim,
         build_elapsed,queue_delay,replaced) = result
        age=self.node._sim_seconds()-acquired
        if not -SIM_CLOCK_FUTURE_SKEW_S<=age<=self.config['navigation']['map_timeout']:
            self.node.get_logger().warning('[NAV] Discarded stale obstacle acquisition age=%.3f' % age)
            return
        self.map = updated
        self.map_time = time.monotonic()
        self.map_stamp = acquired
        self.map_frame = frame
        if hasattr(self.node, '_frame_diagnostics_pub'):
            import json
            info=dict(event='map_build',acquisition_s=acquired,
                started_sim_s=started_sim,finished_sim_s=finished_sim,
                elapsed_wall_s=build_elapsed,queue_delay_wall_s=queue_delay,
                accepted_voxels=count,excluded_voxels=excluded,
                replaced_pending_snapshots=replaced)
            self.node._frame_diagnostics_pub.publish(
                self.node._frame_diagnostics_type(data=json.dumps(info)))
        self.node.get_logger().info(
            f'[NAV] live obstacle voxels={count} below_flight_floor_excluded={excluded} '
            f'floor_z={floor:.3f} frame=odom', throttle_duration_sec=10.)
        # A ground-only sensor diagnostic must not arm or enter the flight
        # state machine. It can still explain whether the measured live map
        # would block the configured launch corridor, including the exact
        # sampled point and occupied voxel. This evidence is needed to decide
        # whether a later launch-path change is justified; it does not relax
        # any collision or clearance check.
        if getattr(self.node, 'diagnostic_no_arm', False) and not getattr(self, '_diagnostic_takeoff_logged', False):
            pose=self.node.pose
            if pose is not None:
                start=xyz(pose)
                target=(self.node.takeoff_x,self.node.takeoff_y,self.node.takeoff_z)
                details=self.map.segment_clearance_diagnostics(start,target,ground_exempt=True)
                import json
                self.node.get_logger().info('[DIAGNOSTIC_TAKEOFF_CORRIDOR] '+json.dumps(dict(
                    acquisition_s=acquired,sim_now_s=self.node._sim_seconds(),age_s=age,
                    frame=frame,voxel_count=count,excluded_below_floor=excluded,
                    floor_z=floor,configured_ground_z=self.config['ground_z'],
                    ground_clearance_m=self.config['navigation']['ground_clearance'],
                    obstacle_clearance_m=self.map.clearance,pose_frame=pose.header.frame_id,
                    start=start,target=target,diagnosis=details),allow_nan=False,
                    default=lambda value:value.item() if hasattr(value,'item') else str(value)))
                self._diagnostic_takeoff_logged=True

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
        self.request_sim_started = None
        self.request_initial_distance_m = None
        self.request_best_distance_m = None

    def _waypoint_timeout_expired(self, position, goal, now_sim):
        """Timeout a stalled waypoint, not a long but progressing route.

        A planned route may contain several checked transit legs. The previous
        deadline ran from the original request, so a long return could be
        rejected at its final leg despite continuous progress toward the goal.
        Keep the configured timeout unchanged and restart its clock only after
        measurable reduction in distance to the requested endpoint.
        """
        if self.request_sim_started is None:
            return False
        distance = math.dist(position, goal)
        best = self.request_best_distance_m
        if best is None:
            best = distance
            self.request_best_distance_m = distance
        progress_epsilon = float(self.config['navigation'].get('waypoint_progress_epsilon_m', .1))
        if best - distance >= progress_epsilon:
            self.request_sim_started = now_sim
            self.request_best_distance_m = distance
            return False
        elapsed = now_sim - self.request_sim_started
        timeout = float(self.config['navigation'].get('waypoint_timeout', 120.))
        if elapsed > timeout:
            self.node.get_logger().warning(
                '[NAV] Waypoint timeout diagnostics: ' + __import__('json').dumps(
                    dict(target=goal, initial_distance_m=self.request_initial_distance_m,
                         best_distance_m=best, current_distance_m=distance,
                         no_progress_s=elapsed, timeout_s=timeout,
                         progress_epsilon_m=progress_epsilon), allow_nan=False))
            return True
        return False

    def _replan_return_after_timeout(self, position, goal, now_sim):
        """Rebuild one stalled return corridor from the measured physical pose.

        A stale/preflighted corridor can leave a return flight stationary at an
        intermediate 3-D waypoint even though a new collision-checked route is
        available from its current Gazebo pose. Retry once; if this route also
        stalls, the normal fail-closed landing path remains in force.
        """
        if self._return_timeout_replanned:
            return False
        now = time.monotonic()
        pose_age = now-self.pose_time if self.pose_time is not None else math.inf
        map_age = now-self.map_time if self.map_time is not None else math.inf
        depth_time = getattr(self, 'depth_time', None)  # absent = no depth evidence
        depth_age = now-depth_time if depth_time is not None else math.inf
        if (pose_age < 0 or pose_age > self.config['navigation']['pose_timeout'] or
                not return_replan_map_usable(map_age, self.config['navigation']['map_timeout'],
                                             getattr(self, 'map_stamp', None) is not None, depth_age) or
                not self.map.point_free(position) or not self.fence.contains(position, safe=True)):
            self.node.get_logger().error('[RETURN_REPLAN_REJECTED] '+__import__('json').dumps(
                dict(reason='stale_or_unsafe_current_state', position=position,
                     pose_age_s=pose_age, map_age_s=map_age,
                     depth_age_s=depth_age if math.isfinite(depth_age) else None), allow_nan=False))
            return False

        margin = obstacle_tracking_margin(self.config, returning_home=True)
        snapshot = self.map.planning_map(margin)
        self.search_map = snapshot
        self.hold = tuple(position)
        self.route = []
        self.future = self.pool.submit_search('return_route', tuple(position), tuple(goal),
                                              self.config, snapshot, tuple(self.travelled), self.map)
        self.request_started = now
        self.request_sim_started = now_sim
        self.request_initial_distance_m = math.dist(position, goal)
        self.request_best_distance_m = self.request_initial_distance_m
        self._return_timeout_replanned = True
        self.node.get_logger().warning('[RETURN_ROUTE_REPLAN] '+__import__('json').dumps(
            dict(reason='waypoint_timeout', position=position, goal=goal,
                 margin_m=margin, pose_age_s=pose_age, map_age_s=map_age,
                 route_history_points=len(self.travelled)), allow_nan=False))
        self.node._publish_status('RETURN_HOME')
        return True

    def _hold_recovery_action(self, position):
        """Keep a safe measured pose when a moving obstacle invalidates an old hold connector."""
        current_free=self.map.point_free(position)
        if not current_free:
            return 'unsafe_current_position'
        if self.hold is None or not self.map.point_free(self.hold) or not self.map.segment_free(position,self.hold):
            return 'reanchor_current_position'
        return 'continue_to_hold'

    def fail(self, reason, allow_return=True):
        if self.fallback_mode:
            return
        self.node.get_logger().error(f'[GEOFENCE] Emergency fallback: {reason}')
        self.node._navigation_failure_reason = getattr(self.node,'_navigation_failure_reason',None) or reason
        self.node._stop_reason = self.node._stop_reason or reason
        self.node.get_logger().error(f'[MISSION] Stopping because: {reason}')
        self.escape = None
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
                                               depth_stream_required)
        # Sample the same monotonic clock after reading the concurrently
        # updated receipt timestamp; `now` belongs to the timer's earlier entry.
        depth_age = None if self.depth_time is None else time.monotonic()-self.depth_time
        approach=getattr(self.node,'_home_approach',None)
        returning_home=getattr(self.node,'_returning_home',False)
        depth_required=depth_stream_required(returning_home,getattr(approach,'phase',None))
        # A depth timeout triggers return once. During the checked return,
        # reuse the initialized map instead of retriggering that timeout into
        # AUTO.LAND at the current position. Map presence, pose freshness,
        # route collision checks, fences and the H descent corridor stay active.
        reason = live_obstacle_failure_reason(
            self.map_stamp is not None, depth_age if depth_required else 0.0)
        if reason:
            if reason.startswith('Depth cloud stale'):
                self.node.get_logger().error(
                    '[NAV_DEPTH_STALE] '+reason+
                    ' topic=/points_clean callbacks=%d last_acquisition=%s '
                    'last_callback_gap=%s receipt_monotonic_ns=%s' % (
                        self.depth_count,
                        'none' if self.depth_stamp is None else f'{self.depth_stamp:.6f}',
                        'unknown' if self.depth_last_gap is None else f'{self.depth_last_gap:.3f}s',
                        'none' if self.depth_time is None else int(self.depth_time*1e9)))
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
                self.future=self.pool.submit_search('recovery_route',p,target,self.config,self.map)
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

    MAX_ENVELOPE_ESCAPES = 3

    def _start_envelope_escape(self, p, context, requested):
        """Leave a shallow static or live-voxel clearance intrusion instead of landing in place."""
        import json
        count = getattr(self, '_envelope_escapes', 0)
        max_depth = float(self.config['navigation'].get('tracking_margin', .4))
        target, details = static_envelope_escape(p, self.map, self.fence, max_depth)
        if target is None and details.get('refused') == 'no_static_conflict':
            # Sortie 13 (run 024401_295080): live voxels only, a few cm inside the band.
            static_refusal = details
            target, details = live_voxel_escape(p, self.map, self.fence, max_depth)
            details['static_refusal'] = static_refusal.get('refused')
        details.update(context=context, escape_index=count+1, map_revision=self.map.revision)
        if target is None or count >= self.MAX_ENVELOPE_ESCAPES:
            if target is not None:
                details['refused'] = 'escape_budget_exhausted'
            self.node.get_logger().error('[ENVELOPE_ESCAPE_REFUSED] '+json.dumps(details, default=str))
            return None
        self._envelope_escapes = count+1
        self.reset()
        self.escape = dict(target=target, started=time.monotonic(), context=context)
        self.node.get_logger().warning('[ENVELOPE_ESCAPE] '+json.dumps(details, default=str))
        return self.pose_command(target, requested)

    def _envelope_escape_step(self, p, requested):
        """Drive a started escape; returns a setpoint, or None when finished."""
        escape = getattr(self, 'escape', None)
        if not escape:
            return None
        if self.map.point_free(p):
            self.escape = None
            self.key = None  # replan the same request from the measured pose
            self.node.get_logger().warning('[ENVELOPE_ESCAPE_DONE] '+__import__('json').dumps(
                dict(position=p, context=escape['context'],
                     elapsed_s=time.monotonic()-escape['started'])))
            return self.pose_command(p, requested)
        if (time.monotonic()-escape['started'] > self.config['emergency']['recovery_timeout'] or
                not self.map.point_free(escape['target'])):
            self.escape = None
            self._log_clearance_conflict('envelope_escape_failed')
            self.fail('Envelope escape did not reach a free pose')
            return False
        return self.pose_command(escape['target'], requested)

    def track(self, requested, inspection=True):
        """Return (setpoint, endpoint_reached, rejected). Keeps mission endpoints intact."""
        p, goal = xyz(self.node.pose), xyz(requested)
        if requested.header.frame_id not in ('', 'odom', 'map'):
            self.node.get_logger().warning('[NAV] Rejected waypoint frame')
            return None, False, True
        escape_command = self._envelope_escape_step(p, requested)
        if escape_command is False:
            return None, False, False
        if escape_command is not None:
            return escape_command, False, False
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
        now_sim = self.node.get_clock().now().nanoseconds/1e9
        if key == self.key and self._waypoint_timeout_expired(p, goal, now_sim):
            if not inspection and self._replan_return_after_timeout(p, goal, now_sim):
                return self.pose_command(p, requested), False, False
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
            self._return_timeout_replanned = False
            self.last_recovery = 'normal'
            # A previous target's search text must not be reported as the
            # cause of a later, unrelated failure (run 140126 MODE_REQUEST).
            self.last_failure = None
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
            self.request_sim_started = now_sim
            self.request_initial_distance_m = self.request_best_distance_m = math.dist(p, goal)
            margin = obstacle_tracking_margin(self.config, returning_home=not inspection)
            snapshot = self.map.planning_map(margin)
            if not inspection:
                self.node.get_logger().info(f'[NAV] Return route obstacle tracking margin={margin:.3f}m')
            self.search_map = snapshot
            plan = getattr(self.node,'_coverage_plan',{})
            cached = plan.get('return_route') if not inspection else next((w.get('validated_route') for w in
                plan.get('waypoints',[]) if tuple(round(w[k],6) for k in ('x','y','z')) ==
                tuple(round(v,6) for v in goal) and abs(math.remainder(w['yaw']-yaw,2*math.pi))<1e-5),None)
            if cached:
                cached = [tuple(point) for point in cached]
            # A preflighted return can safely begin with a short detour away
            # from home. Validate the entire cached corridor against today's
            # live obstacle map and geofence before using it.
            if cached_route_is_safe(p,cached,result.point,snapshot,self.fence,
                                    allow_initial_backtrack=not inspection):
                self.future = self.pool.submit(lambda route=tuple(cached):list(route))
            else:
                if inspection:
                    self.future = self.pool.submit_search('replan', p, result.point, self.config, snapshot, self.target)
                else:
                    self.future = self.pool.submit_search('return_route', p, result.point, self.config,
                                                          snapshot, tuple(self.travelled), self.map)
            self.node._publish_status('NAV_REPLANNING' if inspection else 'RETURN_HOME')
        if self.future:
            hold_free = self.map.point_free(self.hold)
            hold_segment_free = self.map.segment_free(p, self.hold)
            if not hold_free or not hold_segment_free:
                action=self._hold_recovery_action(p)
                diagnostics = {
                    'current_clearance':self.map.clearance_diagnostics(p),
                    'hold_clearance':self.map.clearance_diagnostics(self.hold) if self.hold is not None else None,
                    'connector':self.map.segment_clearance_diagnostics(p,self.hold) if self.hold is not None else None,
                }
                if action=='reanchor_current_position':
                    old_hold=self.hold
                    self.hold=tuple(p)
                    self.node.get_logger().warning('[NAV] Re-anchoring route-planning hold at current safe pose after map update '+
                        __import__('json').dumps(dict(current_position=p,previous_hold=old_hold,
                            map_revision=self.map.revision,diagnostics=diagnostics),allow_nan=False),
                        throttle_duration_sec=2.)
                    return self.pose_command(self.hold,requested),False,False
                self.node.get_logger().error('[NAV] Return/route hold invalidated ' + __import__('json').dumps(
                    dict(current_position=p, hold_position=self.hold, hold_point_free=hold_free,
                         current_to_hold_segment_free=hold_segment_free, map_revision=self.map.revision,
                         action=action,obstacle_diagnostics=diagnostics), allow_nan=False))
                self._log_clearance_conflict('unsafe_current_pose_during_route_planning')
                escape = (self._start_envelope_escape(p, 'unsafe_current_pose_during_route_planning', requested)
                          if action == 'unsafe_current_position' else None)
                if escape is not None:
                    return escape, False, False
                self.fail('Current position conflicts with updated obstacle clearance while route planning')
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
            if not inspection:
                import json
                self.node.get_logger().info('[RETURN_ROUTE_PLAN] '+json.dumps(dict(
                    getattr(self.search_map,'last_return_plan',None) or dict(strategy='cached_preflight_route',
                        points=[tuple(round(v,3) for v in q) for q in self.route]),
                    margin_m=obstacle_tracking_margin(self.config, returning_home=True),
                    live_voxels_pruned=getattr(self.search_map,'subsumed_dynamic',0),
                    live_voxels_planning=getattr(self.search_map,'planned_dynamic',len(getattr(self.search_map,'dynamic',()))),
                    planner_worker=self.pool.mode,
                    map_revision=self.map.revision), default=str))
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
        connector_free=self.map.segment_free(p,command)
        command_in_fence=self.fence.contains(command,safe=True)
        if not connector_free or not command_in_fence:
            import json
            detail=dict(target=goal,current=p,next_command=command,
                map_revision=self.map.revision,map_age_s=(time.monotonic()-self.map_time
                    if self.map_time is not None else None),
                segment_free=connector_free,next_command_in_safe_geofence=command_in_fence,
                segment_clearance=(None if connector_free else
                    self.map.segment_clearance_diagnostics(p,command)))
            self.node.get_logger().warning(
                '[NAV] Route changed by obstacle update; replanning same target '+
                json.dumps(detail,allow_nan=False,default=lambda value:value.item()
                    if hasattr(value,'item') else str(value)))
            self.key = None
            if not self.map.point_free(p):
                self._log_clearance_conflict('route_changed_current_position')
                escape = self._start_envelope_escape(p, 'route_changed_current_position', requested)
                if escape is not None:
                    return escape, False, False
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
