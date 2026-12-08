#!/usr/bin/env python3
"""
path_follower.py  (Navigation Phase 1 - Coverage + Revisit support)

Changes vs original:
  1. Subscribes to /planner/coverage_path in addition to /planned_path
     (coverage planner pushes on /planner/coverage_path; A* pushes on /planned_path).
  2. Forwards full PoseStamped (position + orientation) to MAVROS so yaw is
     preserved — previously only position was forwarded, causing yaw=0 (facing away
     from wall).
  3. Adds a sequential revisit-leg queue: revisit waypoints accumulate in a list and
     execute one-by-one after the primary coverage pass completes. This prevents the
     "last path wins" bug where all but the final revisit leg were discarded.
  4. Exposes /path_follower/status (String) for integration-test assertions.

MAVROS setpoint publisher is the sole owner of /uas1/setpoint_position/local.
fly_pattern.py must NOT run simultaneously with this node.
"""

import math
import json
import os
import sys
from pathlib import Path as PathlibPath
from collections import deque
from copy import deepcopy
from safety.config import node_config
from safety.ros_guard import NavigationGuard
from safety.obstacle_freshness import SIM_CLOCK_FUTURE_SKEW_S
from safety.work_status import navigation_failure_reason
from safety.battery_reserve import (return_trigger_percent, live_return_reserve_s,
                                    host_memory_headroom_mb, HOST_MEMORY_RETURN_RESERVE_MB,
                                    host_memory_available_mb, HOST_MEMORY_AVAILABLE_RETURN_MB)
from stream_drain import drained, mavlink_msgid, StallMonitor
import threading
import subprocess
import time
import rclpy
from rclpy.node import Node
from rclpy.clock import Clock, ClockType
from geometry_msgs.msg import PoseStamped, TwistStamped
from nav_msgs.msg import Path
from mavros_msgs.msg import State, ExtendedState
from mavros_msgs.srv import SetMode, CommandBool, ParamSetV2, ParamSet, ParamPull
from rcl_interfaces.msg import ParameterType
from sensor_msgs.msg import BatteryState, Image
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
from rclpy.callback_groups import ReentrantCallbackGroup, MutuallyExclusiveCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from std_msgs.msg import Bool, String
from tf2_msgs.msg import TFMessage



TERMINAL_LANDED_STATUSES = ('MISSION_COMPLETE', 'MISSION_INCOMPLETE', 'ABORT_LANDED')


def incomplete_phase(stop_reason, landing_status):
    """Display phase of an incomplete sortie, without hiding real incidents.

    - landed outside the H or landing not confirmed: safety landing (never shown as normal);
    - planned battery return that landed on the H: normal end of sortie, more points to come;
    - anything else (planner, capture or safety stop that landed on the H): incomplete sortie.
    """
    if landing_status not in (None, 'landed_on_H', 'landed'):
        return 'LANDED_OUTSIDE_H' if landing_status == 'outside_H' else 'EMERGENCY'
    if str(stop_reason or '').startswith('battery_return_reserve') and landing_status == 'landed_on_H':
        return 'BATTERY_RETURN_LANDED'
    return 'INCOMPLETE'

class PathFollower(Node):
    def __init__(self):
        super().__init__('path_follower')
        # Telemetry must be serviced while the serialized control callback plans
        # or publishes a capture. An overdue 20 Hz timer must not starve it.
        from simulation_clock import isolate_simulation_clock
        isolate_simulation_clock(self)
        self.telemetry_group = MutuallyExclusiveCallbackGroup()
        # High-rate velocity feedback must not queue behind arbitrary MAVLink
        # traffic (which includes non-ODOMETRY messages examined by the reset
        # monitor) or it can become stale during the checked H descent.
        self.velocity_group = MutuallyExclusiveCallbackGroup()
        self.reset_monitor_group = MutuallyExclusiveCallbackGroup()
        self.physical_pose_group = MutuallyExclusiveCallbackGroup()
        self.px4_pose_group = MutuallyExclusiveCallbackGroup()
        self.event_group = ReentrantCallbackGroup()
        self._control_events = deque()

        # ---- Internal state --------------------------------------------------
        # Each element is a PoseStamped (position + orientation).
        self.path: list[PoseStamped] = []
        # Revisit legs queued by revisit_waypoint_generator via /planned_path.
        # Elements are nav_msgs/Path messages; consumed sequentially after primary pass.
        self._revisit_queue: list[list[PoseStamped]] = []
        self._primary_done = False
        self.landing = False
        self.landed = False
        self._completion_since = None
        self._planner_status = None
        self._capture_stamps = set()
        self._processed_stamps = set()
        self.declare_parameter('land_on_completion', False)
        self.declare_parameter('inspection_speed_mps', 1.5)
        self.land_on_completion = bool(self.get_parameter('land_on_completion').value)


        self.state = State()
        self.pose: PoseStamped | None = None
        self._navigation_pose_received_at = None
        self._local_pose = None
        self._local_pose_received = 0.
        self._truth_navigation = False
        self.battery = None
        self.low_battery = False
        self.taking_off = True
        self.startup_complete = False
        self.fault = False
        self._last_req_time = 0.0
        # Hover hold point: latched once when entering hover, NOT continuously
        # re-sampled. Streaming the live estimate back as a setpoint lets EKF
        # drift drag the vehicle across the world (observed 1.3 km runaway).
        self._hover_anchor: PoseStamped | None = None
        self.preflight_ok = False

        # Position tolerance (m) to declare a waypoint reached
        self.declare_parameter('position_tolerance_m', 0.2)
        self.tol = self.get_parameter('position_tolerance_m').value
        self.declare_parameter('takeoff_x', 0.0)
        self.declare_parameter('takeoff_y', 2.25)
        self.declare_parameter('takeoff_z', 2.0)
        self.takeoff_x = float(self.get_parameter('takeoff_x').value)
        self.takeoff_y = float(self.get_parameter('takeoff_y').value)
        self.takeoff_z = float(self.get_parameter('takeoff_z').value)
        self.declare_parameter('require_preflight', True)
        self.declare_parameter('diagnostic_no_arm', False)
        self.diagnostic_no_arm = bool(self.get_parameter('diagnostic_no_arm').value)
        self.declare_parameter('queue_planned_paths', True)
        require_preflight = self.get_parameter('require_preflight').value
        self.require_preflight = (
            require_preflight.lower() in ('1', 'true', 'yes')
            if isinstance(require_preflight, str)
            else bool(require_preflight)
        )
        queue_paths = self.get_parameter('queue_planned_paths').value
        self.queue_planned_paths = (
            queue_paths.lower() in ('1', 'true', 'yes')
            if isinstance(queue_paths, str)
            else bool(queue_paths)
        )

        # ---- QoS -------------------------------------------------------------
        qos_be = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)

        # ---- Publishers ------------------------------------------------------
        self.sp_pub = self.create_publisher(
            PoseStamped, '/uas1/setpoint_position/local', 10
        )
        status_qos = QoSProfile(
            depth=1,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
            reliability=ReliabilityPolicy.RELIABLE,
        )
        self.status_pub = self.create_publisher(String, '/path_follower/status', status_qos)
        self.current_status = 'STARTING'
        self._publish_status('STARTING')

        # ---- Subscriptions ---------------------------------------------------
        # MAVROS state
        self._subscribe_event(State, '/uas1/state', self._state_cb, 10)
        # MAVROS local pose
        # ISS-64: a short queue overwrote poses that had really arrived while
        # this interpreter was stalled; a deep one used to lag because it was
        # replayed one message per executor cycle. Each callback now drains the
        # whole queue, so nothing is lost and nothing lags. Acquisition age,
        # order, skew and interpolation gates stay in FrameSynchronizer.
        self._px4_pose_sub = self.create_subscription(PoseStamped, '/uas1/local_position/pose',
                                 self._pose_stream_cb, QoSProfile(depth=100, reliability=ReliabilityPolicy.BEST_EFFORT),
                                 callback_group=self.px4_pose_group)
        # Battery
        self._subscribe_event(BatteryState, '/uas1/battery',
                                 self._battery_cb, qos_be)
        self._subscribe_event(
            Bool, '/navigation/preflight_ok', self._preflight_cb, 10
        )
        # A* planned path (obstacle routing / manual goals / revisit legs)
        self._subscribe_event(Path, '/planned_path', self._planned_path_cb, 10)
        # Coverage planner path (primary lawnmower pass).
        # TRANSIENT_LOCAL must match the publisher's latched QoS — otherwise ROS2
        # silently rejects the connection and the subscriber never receives anything.
        latched_qos = QoSProfile(
            depth=1,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
            reliability=ReliabilityPolicy.RELIABLE,
        )
        self._subscribe_event(Path, '/planner/coverage_path',
                                 self._coverage_path_cb, latched_qos)

        self._subscribe_event(ExtendedState, '/uas1/extended_state', self._extended_state_cb, qos_be)
        self._subscribe_event(String, '/planner/revisit_status',
            lambda m: setattr(self, '_planner_status', m.data), latched_qos)
        self._subscribe_event(Image, '/inspection/captured_frame',
            lambda m: self._capture_stamps.add(str(m.header.stamp.sec*1000000000+m.header.stamp.nanosec)), 10)
        self._subscribe_event(String, '/inspection/processed_stamp',
            lambda m: self._processed_stamps.add(m.data), 10)

        self._subscribe_event(Bool, '/navigation/abort_landing', self._abort_landing_cb, 10)

        # ---- Service clients -------------------------------------------------
        self.mode_cli = self.create_client(SetMode, '/uas1/set_mode')
        self.arm_cli = self.create_client(CommandBool, '/uas1/cmd/arming')
        self.param_v2_cli = self.create_client(ParamSetV2, '/uas1/param/set')
        self.param_legacy_cli = self.create_client(ParamSet, '/uas1/mavros/param/set')
        self.param_pull_cli = self.create_client(ParamPull, '/uas1/param/pull')

        self.declare_parameter('environment_glb', '')
        self.environment_config = node_config(self)
        self._app_mission = (self.environment_config or {}).get('mission', {})
        self._app_stop_file = self._app_mission.get('app_stop_request_file')
        self._app_status_file = self._app_mission.get('app_live_status_file')
        if self.environment_config:
            self.takeoff_x,self.takeoff_y,self.takeoff_z = map(float,self.environment_config['mission']['takeoff'])
        self._truth_navigation = bool(self.environment_config and self.environment_config['navigation'].get('ground_truth_navigation',False))
        if self.environment_config and 'inspection_speed_mps' in self.environment_config['navigation']:
            from rclpy.parameter import Parameter
            self.set_parameters([Parameter('inspection_speed_mps',value=float(self.environment_config['navigation']['inspection_speed_mps']))])
        self.guard = NavigationGuard(self, self.environment_config) if self.environment_config else None
        factor=float((self.environment_config or {}).get('simulation',{}).get('speed_factor',1.))
        if factor>1.:
            from navigation_frames import SetpointKeepalive
            self._setpoint_keepalive=SetpointKeepalive(self.sp_pub,self)
            self.sp_pub=self._setpoint_keepalive
            self._setpoint_stream_group=MutuallyExclusiveCallbackGroup()
            self.create_timer(max(.005,.05/factor),self._setpoint_keepalive.repeat,
                clock=Clock(clock_type=ClockType.STEADY_TIME),callback_group=self._setpoint_stream_group)
        if self._truth_navigation:
            from navigation_frames import NavigationSetpointPublisher
            self._frame_diagnostics_type = String
            self._frame_diagnostics_pub = self.create_publisher(String,'/navigation/frame_diagnostics',10)
            self._frame_sync_invalid = None
            self.sp_pub = NavigationSetpointPublisher(self.sp_pub,self)
            from mavros_msgs.msg import Mavlink
            from frame_sync import OdometryResetMonitor
            self._odometry_resets=OdometryResetMonitor()
            # ~400 messages/s, of which only ODOMETRY (331) is used: read the
            # msgid from the serialized bytes and decode only that one.
            self._mavlink_type = Mavlink
            self._mavlink_sub = self.create_subscription(Mavlink,'/uas1/mavlink_source',
                self._mavlink_stream_cb,QoSProfile(depth=400,reliability=ReliabilityPolicy.BEST_EFFORT),
                callback_group=self.reset_monitor_group,raw=True)
            # Subscribe to the stamp-preserving Gazebo bridge directly. The
            # TF bridge also republishes this pose for visualization, but its
            # callback chain can drop acquisition samples under load. Pair the
            # original Gazebo acquisition with PX4 here for setpoint control.
            self._gazebo_pose_sub = self.create_subscription(TFMessage,'/gazebo/dynamic_pose',
                self._gazebo_pose_stream_cb,
                # Drained on every callback like the PX4 pose above (ISS-64).
                QoSProfile(depth=100, reliability=ReliabilityPolicy.BEST_EFFORT),
                callback_group=self.physical_pose_group)

        self.declare_parameter('explicit_capture_control', False)
        self.explicit_capture_control = bool(self.get_parameter('explicit_capture_control').value)
        self._inspection_hold = None
        self._capture_request = None
        self._capture_outcome = None
        self._stable_since = None
        self._capture_attempt = 0
        self._waypoint_sequence = 0
        self._failed_captures = []
        self._coverage_plan = {}
        self._coverage_all = []
        self._completed_waypoints = set()
        self._visited_waypoints = set()
        self._plan_ready = False
        self._waypoint_retries = {}
        self._stop_reason = ''
        self._navigation_failure_reason = None
        self._landing_result = None
        self._home_approach = None
        self._physical_velocity = (float('inf'),)*3
        self._velocity_sample_lock = threading.Lock()
        self._landing_wait_started = None
        self._landing_stable_since = None
        self._landed_time = None
        self._state_time = None
        self._ground_reference = None
        self._left_ground = False
        self._recovery_trigger = None
        self._mode_pending = None
        self._mode_requested_at = 0.
        self._phase = 'TAKEOFF'
        self._returning_home = False
        self._battery_start = self._battery_end = None
        self._work = None
        self._work_received = 0.
        self._revisit_context = None
        self._speed = 0.
        self._velocity_received = 0.
        self._capture_started = None
        self._capture_pub = self.create_publisher(String, '/inspection/capture_request', 10)
        self._nav_work_pub = self.create_publisher(String, '/inspection/navigation_work', latched_qos)
        self._subscribe_event(String, '/inspection/capture_complete', self._capture_complete_cb, 10)
        self._revisit_failed_pub = self.create_publisher(String, '/inspection/revisit_failed', 10)
        self._subscribe_event(String, '/inspection/work_status', self._work_cb, latched_qos)
        self._subscribe_event(String, '/inspection/coverage_plan', self._coverage_plan_cb, latched_qos)
        self._subscribe_event(String, '/inspection/capture_result', self._capture_started_cb, 10)
        self._subscribe_event(String, '/inspection/revisit_context', self._revisit_context_cb, latched_qos)
        self.create_subscription(TwistStamped, '/navigation/vehicle_velocity' if self._truth_navigation else '/uas1/local_position/velocity_local', self._velocity_cb, qos_be, callback_group=self.velocity_group)
        inspection = (self.environment_config or {}).get('inspection', {})
        self._stabilization_time = float(inspection.get('stabilization_time', 1.5))
        self._max_yaw_error = math.radians(float(inspection.get('max_yaw_error_deg',8.)))
        battery = (self.environment_config or {}).get('battery', {})
        self._critical_percent = float(battery.get('critical_percent', 10.))
        self._return_percent = float(battery.get('return_home_percent', 15.))
        self._warning_percent = float(battery.get('warning_percent',25.))
        self._sim_bat_drain_s = (self.environment_config or {}).get('simulation', {}).get('px4_battery_drain_s')
        self._battery_reserve_margin_s = float(battery.get('return_reserve_margin_s', 20.))
        if not 0 < self._critical_percent < self._return_percent <= 100:
            raise ValueError('Invalid battery reserve thresholds')

        # Navigation retains its simulated-time cadence. The lightweight
        # keepalive above reserves OFFBOARD streaming under acceleration.
        self.create_timer(.05, self._timer_cb)

        # ---- Background startup worker ---------------------------------------
        threading.Thread(target=self._startup_worker, daemon=True).start()

        self.get_logger().info('PathFollower initialised (yaw-aware, coverage + revisit queue).')

    # ---- Callbacks -----------------------------------------------------------

    def _subscribe_event(self, kind, topic, callback, qos):
        # Receive promptly in a separate group, but mutate mission state only
        # on the control loop. Thus acknowledgements cannot starve behind an
        # overdue timer, and route/battery events cannot race route execution.
        def receive(message):
            self._control_events.append((callback, message))
        return self.create_subscription(kind, topic, receive, qos, callback_group=self.event_group)

    def _drain_control_events(self):
        events = getattr(self, '_control_events', ())
        for _ in range(min(len(events), 256)):
            callback, message = events.popleft()
            callback(message)


    def _extended_state_cb(self, msg: ExtendedState):
        # ISS-29: keep the receipt time; the sensor-profile landing gate needs
        # a fresh PX4 land-detector verdict, not the last value ever seen.
        self.landed = msg.landed_state == ExtendedState.LANDED_STATE_ON_GROUND
        self._landed_time = time.monotonic()
        if self.landed and not self.state.armed and not self._left_ground and self.pose is not None:
            # Last EKF estimate on the H before takeoff: reference of the
            # sensor-profile landing gate (same estimator, same pad).
            p = self.pose.pose.position
            self._ground_reference = (p.x, p.y, p.z)
        elif not self.landed and self.state.armed:
            self._left_ground = True

    def _state_cb(self, msg: State):
        self._state_time = time.monotonic()
        mode_changed=msg.mode!=self.state.mode
        if mode_changed:
            self.get_logger().info(f'FCU mode: {msg.mode}')
        if msg.armed != self.state.armed:
            self.get_logger().info(f'Armed: {msg.armed}')
        if self._truth_navigation and hasattr(self.sp_pub,'sync'):
            self.sp_pub.sync.set_armed(msg.armed)
        self.state = msg
        if mode_changed and msg.mode=='AUTO.LAND':
            self._log_home_state('AUTO_LAND_CONFIRMED')

    def _pose_stream_cb(self, msg):
        for item in drained(self._px4_pose_sub, msg):
            self._pose_cb(item)

    def _gazebo_pose_stream_cb(self, msg):
        for item in drained(self._gazebo_pose_sub, msg):
            self._gazebo_navigation_pose_cb(item)

    def _mavlink_stream_cb(self, raw):
        from rclpy.serialization import deserialize_message
        for item in drained(self._mavlink_sub, raw, limit=512):
            if mavlink_msgid(item) in (331, None):
                self._estimator_reset_cb(deserialize_message(item, self._mavlink_type))

    def _pose_cb(self, msg: PoseStamped):
        if self._truth_navigation and not self.sp_pub.observe('px4',msg):
            return
        self._local_pose = msg
        self._local_pose_received = time.monotonic()
        if self._truth_navigation:
            return
        if getattr(self, 'guard', None) and not self.guard.observe(msg):
            return
        self.pose = msg
        self._navigation_pose_received_at = time.time()

    def _estimator_reset_cb(self,msg):
        received=time.monotonic();sim_now=self._sim_seconds()
        update=self._odometry_resets.observe(msg,received_monotonic=received,received_sim=sim_now)
        if update is not None:
            counter,usable,info=update
            acquired=info['acquisition_s']
            if not -SIM_CLOCK_FUTURE_SKEW_S<=sim_now-acquired<=self.sp_pub.sync.max_age:
                usable=False;info['decision']='fallback';info['decision_reason']='reset_acquisition_age_out_of_bounds'
            info['retain_fixed_reference']=usable
            sync=self.sp_pub.sync
            with sync.lock:
                info.update(receipt_monotonic_s=received,receipt_sim_s=sim_now,
                    reset_age_s=sim_now-acquired,armed=self.state.armed,mode=self.state.mode,
                    transform_before=sync.reference,heading_correction_before_rad=sync.heading_correction)
                sync.estimator_reset(counter,retain_fixed_reference=usable,evidence=info)
                info.update(transform_after=sync.reference,heading_correction_after_rad=sync.heading_correction,
                            invalid_reason=sync.invalid)
                # Store the complete, final decision rather than the preliminary classifier result.
                sync.last_reset=dict(info)
            self._frame_diagnostics_pub.publish(String(data=json.dumps(info)))
            if info['event']=='estimator_reset':
                self.get_logger().warning('[ESTIMATOR_RESET] '+json.dumps(info))

    def _navigation_pose_cb(self,msg):
        if self._truth_navigation and not self.sp_pub.observe('physical',msg):
            return
        if self.guard and self.guard.observe(msg):
            self.pose = msg
            self._navigation_pose_received_at = time.time()

    def _gazebo_navigation_pose_cb(self,msg):
        from navigation_frames import gazebo_navigation_pose
        offset=self.environment_config['world_to_odom']
        for transform in msg.transforms:
            if transform.child_frame_id=='x500_depth_0':
                self._navigation_pose_cb(gazebo_navigation_pose(transform,offset))
                return

    def _battery_cb(self, msg: BatteryState):
        self.battery = msg
        percent = float(msg.percentage)*100.
        if not math.isfinite(percent) or not 0 <= percent <= 100:
            self.get_logger().warning('[BATTERY] Charge unavailable', throttle_duration_sec=10.)
            return
        if self._battery_start is None:
            self._battery_start = percent
        # PX4's simulated battery resets to 100 % once disarmed on the ground
        # (the simulated recharge): report the last charge measured in flight,
        # not the reset (29 Nov: summaries showed 100 -> 100 after a 33 % low).
        if self.state.armed or self._battery_end is None:
            self._battery_end = percent
        if percent <= self._warning_percent:
            self.get_logger().warning(f'[BATTERY] warning={percent:.1f}%; return reserve={self._return_percent}%',throttle_duration_sec=20.)
        if percent <= self._critical_percent:
            self.low_battery = self.fault = self.landing = True
            self._stop_reason = self._stop_reason or f'battery_critical: {percent:.1f}% <= {self._critical_percent}%'
            self.get_logger().error(f'[MISSION] Stopping because: {self._stop_reason}')
            self._publish_status('BATTERY_CRITICAL')
            self._call_set_mode('AUTO.LAND')
            return
        sortie = (self._coverage_plan or {}).get('sortie', {})
        planned_reserve_s = sortie.get('return_reserve_s')
        position = None
        if self.pose is not None:
            pp = self.pose.pose.position
            position = (pp.x, pp.y, pp.z)
        return_reserve_s = (live_return_reserve_s(
            position, (self.takeoff_x, self.takeoff_y, self.takeoff_z),
            (self.environment_config or {}).get('navigation', {}).get('inspection_speed_mps', 1.0),
            planned_reserve_s) if self.state.armed else planned_reserve_s)
        trigger_percent = return_trigger_percent(
            self._return_percent, self._critical_percent, return_reserve_s,
            self._sim_bat_drain_s, self._battery_reserve_margin_s)
        if percent <= trigger_percent and not self.low_battery:
            self.low_battery = True
            self.fault = True
            detail = (f'{percent:.1f}% <= reserve-aware {trigger_percent:.1f}% '
                      f'(nominal={self._return_percent:.1f}%, critical={self._critical_percent:.1f}%, '
                      f'return_reserve_s={return_reserve_s}, simulated_drain_s={self._sim_bat_drain_s}, '
                      f'margin_s={self._battery_reserve_margin_s:.1f})')
            self._begin_return(f'battery_return_reserve: {detail}')

    def _abort_landing_cb(self, msg: Bool):
        if msg.data and self.landing and self.landed and not self.state.armed and \
                self.current_status in TERMINAL_LANDED_STATUSES:
            # Shutdown abort after a landing already confirmed and disarmed: nothing left to command. Keep the real
            # outcome (complete / incomplete battery return) instead of relabelling it as an abort landing.
            self.get_logger().info(f'[MISSION] Abort request after terminal landing ignored; '
                                   f'status stays {self.current_status}')
            return
        if msg.data:
            self._stop_reason = self._stop_reason or 'operator_or_shutdown_abort'
            self.get_logger().warning(f'[MISSION] Stopping because: {self._stop_reason}')
            self.path.clear()
            self._revisit_queue.clear()
            self.landing = True
            self._publish_status('ABORT_LANDING')

    def _preflight_cb(self, msg: Bool):
        if msg.data and not self.preflight_ok:
            self.get_logger().info('[Startup] Communication preflight passed.')
        self.preflight_ok = bool(msg.data)

    def _coverage_path_cb(self, msg: Path):
        """Primary lawnmower coverage path. Replaces current path immediately."""
        if self.low_battery or self.landing:
            return
        if not msg.poses:
            return
        self._primary_done = False
        self._hover_anchor = None
        if self.guard:
            self.guard.reset()
        self.path = list(msg.poses)
        self._coverage_all = list(msg.poses)
        self._completed_waypoints = set()
        self.get_logger().info(
            f'[PathFollower] Coverage path received: {len(self.path)} waypoints.'
        )
        self._publish_status('COVERAGE_ACTIVE')
        self._check_plan_ready()

    def _planned_path_cb(self, msg: Path):
        """
        A*-planned path (obstacle routing or revisit leg).
        """
        if self.low_battery or self.landing:
            return
        if not msg.poses:
            return

        self._completion_since = None
        if self.queue_planned_paths and self.path:
            # Coverage still in progress — enqueue revisit for later
            self._revisit_queue.append(list(msg.poses))
            self.get_logger().info(
                f'[PathFollower] Revisit leg queued '
                f'({len(self._revisit_queue)} in queue).'
            )
        else:
            # No active coverage path — execute now
            self._hover_anchor = None
            self.path = list(msg.poses)
            self.get_logger().info(
                f'[REVISIT] Navigating to target ({len(self.path)} path points).'
            )
            if self._primary_done:
                self._publish_status('REVISIT_ACTIVE')

    # ---- Background startup worker -------------------------------------------

    def _startup_worker(self):
        self.get_logger().info('[Startup] Waiting for /uas1/cmd/arming service...')
        self.arm_cli.wait_for_service(timeout_sec=60.0)
        self.mode_cli.wait_for_service(timeout_sec=60.0)

        # Wait for EKF2 position estimate
        self.get_logger().info('[Startup] Waiting for EKF2 position estimate...')
        for _ in range(60):
            if self.pose is not None:
                break
            time.sleep(0.5)

        if self.pose is None:
            self.get_logger().error('[Startup] No valid local position; refusing to arm.')
            self.fault = True
            self._publish_status('PREFLIGHT_FAILED')
            return

        if (self.environment_config or {}).get('mission',{}).get('coverage_mode') == 'buildings':
            deadline = time.monotonic()+60.
            while not self._plan_ready and not self.fault and time.monotonic() < deadline:
                time.sleep(.1)
            if not self._plan_ready:
                self.fault = True
                self.get_logger().error('[PLAN] Validated plan/path missing or inconsistent; refusing to arm')
                self._publish_status('PREFLIGHT_FAILED')
                return

        if self.require_preflight:
            self.get_logger().info('[Startup] Waiting for communication preflight...')
            deadline = time.time() + 120.0
            while not self.preflight_ok and time.time() < deadline:
                time.sleep(0.2)
            if not self.preflight_ok:
                self.get_logger().error(
                    '[Startup] Communication preflight did not pass; refusing to arm.'
                )
                self._publish_status('PREFLIGHT_FAILED')
                return

        if self.diagnostic_no_arm:
            # Explicit ground-only sensor diagnostic. Preflight must still
            # pass; this branch precedes PX4 setup, setpoints, and arming.
            self._stop_reason = 'ground_sensor_diagnostic_complete'
            self.get_logger().info(
                '[DIAGNOSTIC] Communication preflight passed; diagnostic_no_arm=true; '
                'vehicle remains disarmed and no takeoff command will be sent.'
            )
            self._publish_status('DIAGNOSTIC_COMPLETE')
            return

        # Configure SITL params through the typed MAVROS service. A previous
        # implementation called a nonexistent px4-param executable and hid
        # every error, leaving PX4 compass/preflight checks active.
        self.get_logger().info('[Startup] Configuring SITL parameters via MAVROS...')
        if not self._pull_px4_params():
            self.get_logger().error('[Startup] PX4 parameter cache is not synchronized; refusing to arm.')
            return
        if not self._configure_sitl_params():
            self.get_logger().error('[Startup] Critical PX4 parameters could not be set; refusing to arm.')
            return

        # Stream setpoints for 3 seconds before requesting mode switch
        self.get_logger().info('[Startup] Streaming initial setpoints (OFFBOARD precondition)...')
        time.sleep(3.0)

        if self.fault or (self.guard and self.guard.fallback_mode):
            self.get_logger().error('[Startup] Navigation safety check failed; refusing to arm.')
            return

        if self._truth_navigation:
            deadline=time.monotonic()+45.
            stable=False
            while time.monotonic()<deadline and not self.fault and not self.landing:
                evidence=self.sp_pub.sync.ground_reference(self._sim_seconds(),latch=True)
                self._frame_diagnostics_pub.publish(String(data=json.dumps(evidence)))
                if evidence['ready']:
                    stable=True;break
                self.get_logger().info('[GROUND_REFERENCE] '+json.dumps(evidence),throttle_duration_sec=2.)
                time.sleep(.1)
            if not stable:
                self.fault=True;self._stop_reason='ground_reference_not_stable'
                self.get_logger().error('[Startup] Stable acquisition window absent; refusing to arm')
                self._publish_status('PREFLIGHT_FAILED')
                return

        # Arm the vehicle FIRST (OFFBOARD is often rejected if not armed)
        self.get_logger().info('[Startup] Arming vehicle...')
        for _ in range(15):
            if self.fault or self.landing or (self.guard and self.guard.fallback_mode):
                return
            if self.state.armed:
                break
            req = CommandBool.Request(value=True)
            self.arm_cli.call_async(req)
            time.sleep(0.4)
            if not self.state.armed and not self._truth_navigation:
                try:
                    subprocess.run(
                        ['/home/uas/PX4-Autopilot/build/px4_sitl_default/bin/px4-commander', 'arm', '-f'],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1.0
                    )
                except Exception:
                    pass
            time.sleep(0.4)

        # Switch to OFFBOARD mode
        self.get_logger().info('[Startup] Requesting OFFBOARD mode...')
        for _ in range(10):
            if self.fault or self.landing or (self.guard and self.guard.fallback_mode):
                return
            if self.state.mode == 'OFFBOARD':
                break
            self._call_set_mode('OFFBOARD')
            time.sleep(0.5)

        if not self.state.armed or self.state.mode!='OFFBOARD':
            self._stop_reason=self._stop_reason or 'startup_OFFBOARD_not_confirmed'
            self.fault=True
            self.landing=bool(self.state.armed)
            if self.landing:
                self._call_set_mode('AUTO.LAND')
            return
        self._sortie_started_at = self._sim_seconds()
        if self.state.armed:
            self.get_logger().info(f'>>> Drone ARMED and in OFFBOARD mode! Lifting off to {self.takeoff_z:.2f}m...')

        # Starting a descending inspection leg on the first altitude crossing
        # caused an early floor breach in Saada. Require a settled launch pose.
        t_start = self._sim_seconds()
        stable_since=None
        while self.taking_off and (self._sim_seconds() - t_start) < 60.0:
            if self.fault or self.landing or (self.guard and self.guard.fallback_mode):
                return
            from flight_gates import settled_launch
            _,velocity_received=self._velocity_sample()
            velocity_age=time.monotonic()-velocity_received
            stable=settled_launch(self.pose,(self.takeoff_x,self.takeoff_y,self.takeoff_z),
                                  self._speed,velocity_age,
                                  self.state.armed,self.state.mode)
            stable_since=(stable_since if stable_since is not None else self._sim_seconds()) if stable else None
            self.get_logger().info(f'[TAKEOFF_GATE] stable={stable} speed={self._speed:.3f} '
                f'distance={self._distance_to(self.takeoff_x,self.takeoff_y,self.takeoff_z):.3f} '
                f'mode={self.state.mode}',throttle_duration_sec=2.)
            if stable_since is not None and self._sim_seconds()-stable_since>=self._stabilization_time:
                self.get_logger().info(f'>>> Takeoff altitude reached (Z={self.pose.pose.position.z:.2f}m). Starting inspection sweep!')
                self.taking_off = False
                break
            time.sleep(0.2)
        if self.taking_off:
            self._stop_reason = self._stop_reason or 'takeoff_timeout: launch pose not settled within 60 seconds'
            self.get_logger().error(
                f'>>> Takeoff failed: launch pose did not settle at ({self.takeoff_x},{self.takeoff_y},{self.takeoff_z}); speed={self._speed:.3f}m/s.'
            )
            self.fault = True
            self._publish_status('TAKEOFF_FAILED')
            self.landing = True
            self._call_set_mode('AUTO.LAND')
            return
        self.taking_off = False
        self.startup_complete = True
        self._set_phase('INITIAL_INSPECTION')
        self.get_logger().info('>>> Proceeding to coverage inspection waypoints!')
        self._publish_status('COVERAGE_ACTIVE' if self.path else 'IDLE')

    # ---- 20 Hz timer ---------------------------------------------------------

    def _timer_cb(self):
        self._drain_control_events()
        if self._app_stop_file and PathlibPath(self._app_stop_file).exists():
            if self.state.armed:
                if not self._returning_home and not self.landing:
                    self.get_logger().warning('[OPERATOR_STOP] cooperative return requested by AppDrone')
                    self._begin_return('operator_requested_return_to_H')
            elif not self.startup_complete and not self.landing:
                self._stop_reason = self._stop_reason or 'operator_stop_before_takeoff'
                self.fault = True
                self.landing = True
                self._publish_status('OPERATOR_STOPPED_GROUNDED')
        self._write_app_live_status()
        sp = PoseStamped()
        # Planner paths, MAVROS local pose and local setpoints share odom.
        sp.header.frame_id = 'odom'
        sp.header.stamp = self.get_clock().now().to_msg()
        # Keep the configured launch heading during ascent; a Saada launch
        # must not inherit the +Y heading of the original heritage wall.
        launch_yaw = (self.environment_config or {}).get('spawn_pose',[0,0,0,0,0,math.pi/2])[5]
        sp.pose.orientation.z = math.sin(launch_yaw/2)
        sp.pose.orientation.w = math.cos(launch_yaw/2)

        # Periodically publish status
        if time.monotonic()-getattr(self, "_last_heartbeat", 0.) >= 1.:
            self._last_heartbeat = time.monotonic()
            status_msg = String()
            status_msg.data = self.current_status
            self.status_pub.publish(status_msg)

        # Ground diagnostics still run the complete communications preflight,
        # but must not enter any takeoff, obstacle-corridor, or flight-control
        # state machine after that gate passes.  The startup thread exits
        # before arming; without this timer guard its concurrent TAKEOFF state
        # could incorrectly trigger an emergency landing on a stationary UAV.
        if self.diagnostic_no_arm:
            return

        if self.landing:
            self._log_home_state('AUTO_LAND_DESCENT',periodic=True)
            # AUTO.LAND owns descent; never force OFFBOARD again here.
            if self.landed and not self.state.armed:
                if self.current_status not in ('MISSION_COMPLETE', 'ABORT_LANDED', 'MISSION_INCOMPLETE'):
                    if self.pose is not None:
                        error=math.hypot(self.pose.pose.position.x-self.takeoff_x,self.pose.pose.position.y-self.takeoff_y)
                        self._landing_result=dict(status='landed_on_H' if error<=.5 else 'outside_H',horizontal_error_m=error,
                            position_odom=[self.pose.pose.position.x,self.pose.pose.position.y,self.pose.pose.position.z])
                        if (self.environment_config or {}).get('drone_home'):
                            from flight_gates import home_landing
                            self._landing_result=home_landing(self.pose,self.environment_config)
                            velocity_vector,velocity_received=self._velocity_sample()
                            pose_received=self.guard.pose_time if self.guard is not None else None
                            now=time.monotonic()
                            if self._landing_wait_started is None:
                                self._landing_wait_started=now
                            pose_age=(now-pose_received) if pose_received is not None else math.inf
                            fresh=pose_age<2.
                            if not self._truth_navigation:
                                # ISS-29: EKF2 height is not comparable with the
                                # world height of the H; use PX4 evidence instead.
                                from flight_gates import sensor_home_landing
                                p=self.pose.pose.position
                                self._landing_result=sensor_home_landing(
                                    (p.x,p.y,p.z),self._ground_reference,self.landed,
                                    None if self._landed_time is None else now-self._landed_time,
                                    self.state.armed,None if self._state_time is None else now-self._state_time,
                                    pose_age,self._speed,now-velocity_received,velocity=velocity_vector)
                            from flight_gates import physical_contact_settled
                            # Once PX4 reports landed and disarmed, low fresh
                            # physical speed can close an off-H failure too.
                            # H distance/height still determines success below.
                            if self._truth_navigation:
                                stable=physical_contact_settled(self._speed,now-velocity_received) and fresh
                            else:
                                from flight_gates import sensor_contact_settled
                                stable=sensor_contact_settled(velocity_vector,now-velocity_received) and fresh
                            self._landing_stable_since=(self._landing_stable_since or now) if stable else None
                            if (now-self._landing_wait_started<5. and
                                    (self._landing_stable_since is None or now-self._landing_stable_since<.5)):
                                self.get_logger().info(f'[LANDING_GATE] waiting for physical settling: {self._landing_result} speed={self._speed:.3f}',throttle_duration_sec=1.)
                                return
                            if self._landing_stable_since is None or now-self._landing_stable_since<.5:
                                self._landing_result.update(status='unconfirmed',reason='physical landing did not settle within 5 seconds')
                    self.get_logger().info('[MISSION] Landed and disarmed')
                    landing_pose_received=self.guard.pose_time if self.guard is not None else None
                    landing_check_now=time.monotonic()
                    if self.current_status == 'ABORT_LANDING':
                        self._publish_status('ABORT_LANDED')
                    elif ((self.environment_config or {}).get('drone_home') and
                          (self.pose is None or landing_pose_received is None or
                           landing_check_now-landing_pose_received > 2.)):
                        self._landing_result=dict(status='unconfirmed',reason='home_landing_pose_stale_or_unavailable')
                        self.get_logger().error('[MISSION] Incomplete: '+self._landing_result['reason'])
                        self._publish_status('MISSION_INCOMPLETE')
                    elif (self.environment_config or {}).get('drone_home') and self._landing_result['status']!='landed_on_H':
                        from flight_gates import return_outcome
                        self._landing_result.update(reason=return_outcome(self._landing_result)['reason'],horizontal_limit_m=.5)
                        self.get_logger().error(f'[MISSION] Incomplete: landing={self._landing_result} initial_reason={self._stop_reason}')
                        self._publish_status('MISSION_INCOMPLETE')
                    elif self.fault or navigation_failure_reason(
                            getattr(self, '_failed_captures', []), getattr(self, '_work', None)) or not self.startup_complete or (self.guard and (self.guard.skipped or self.guard.fallback_mode or self._planner_status == 'INCOMPLETE')):
                        self.get_logger().error(f'[MISSION] Incomplete: reason={self._stop_reason}; '
                            f'failed_waypoints={len(self._failed_captures)}; fault={bool(self.fault)}; '
                            f'startup_complete={self.startup_complete}; '
                            f'guard_skipped={len(self.guard.skipped) if self.guard else 0}; '
                            f'guard_fallback={getattr(self.guard,"fallback_mode",None) if self.guard else None}; '
                            f'planner_status={self._planner_status}')
                        self._publish_status('MISSION_INCOMPLETE')
                    else:
                        if not (self.environment_config or {}).get('drone_home'):
                            self._landing_result=dict(status='landed')
                        if (self.environment_config or {}).get('drone_home'):
                            self.get_logger().info(f'[HOME] Landed and disarmed within 0.5 m of H; '
                                f'position=({self.pose.pose.position.x:.3f},{self.pose.pose.position.y:.3f}) '
                                f'home=({self.takeoff_x:.3f},{self.takeoff_y:.3f})')
                        self.get_logger().info('[MISSION] Mission complete')
                        self._publish_status('MISSION_COMPLETE')
                    self.get_logger().info('[LANDING_RESULT] '+json.dumps(self._landing_result))
            elif self.landed and self.state.armed and time.monotonic() - self._last_req_time > 2:
                if (self.environment_config or {}).get('drone_home'):
                    from flight_gates import home_landing,physical_landing_settled
                    velocity_vector,velocity_received=self._velocity_sample()
                    pose_received=self.guard.pose_time if self.guard is not None else None
                    now=time.monotonic()
                    pose_age=(now-pose_received) if pose_received is not None else math.inf
                    fresh=self.pose is not None and self.guard and pose_age<2.
                    if self._truth_navigation:
                        settled=fresh and physical_landing_settled(home_landing(self.pose,self.environment_config),self._speed,now-velocity_received)
                    else:
                        from flight_gates import sensor_disarm_ready
                        p=self.pose.pose.position if self.pose is not None else None
                        settled=bool(fresh) and sensor_disarm_ready(
                            (p.x,p.y,p.z),self._ground_reference,self.landed,
                            None if self._landed_time is None else now-self._landed_time,
                            pose_age,self._speed,now-velocity_received,velocity=velocity_vector)
                    if not settled:
                        self.get_logger().warning('[LANDING_GATE] FCU ground flag without settled physical contact; withholding disarm',throttle_duration_sec=2.)
                        self._call_set_mode('AUTO.LAND')
                        return
                self._last_req_time = time.monotonic()
                self.get_logger().info('[MISSION] Disarming on ground')
                self.arm_cli.call_async(CommandBool.Request(value=False))
            elif not self.landed and self.state.mode != 'AUTO.LAND' and time.monotonic() - self._last_req_time > 2:
                self._last_req_time = time.monotonic()
                self._call_set_mode('AUTO.LAND')
            return

        if self.guard and self.guard.monitor():
            return

        if self._returning_home:
            self._return_tick()
            return

        sortie=self._coverage_plan.get('sortie',{})
        if (sortie.get('flight_budget_s') and self.startup_complete and
                getattr(self,'_sortie_started_at',None) is not None and
                self._sim_seconds()-self._sortie_started_at >= sortie['flight_budget_s']-sortie['return_reserve_s']):
            self._begin_return('sortie_time_budget_return: preserving return reserve')
            return
        if self.startup_complete and self.state.armed:
            now_mono=time.monotonic()
            if now_mono-getattr(self,'_memory_checked_at',0.)>=5.:
                self._memory_checked_at=now_mono
                try:
                    meminfo=open('/proc/meminfo').read()
                    headroom=host_memory_headroom_mb(meminfo)
                    available=host_memory_available_mb(meminfo)
                except OSError:
                    headroom=available=None
                if available is not None and available<HOST_MEMORY_AVAILABLE_RETURN_MB:
                    self._begin_return(f'host_memory_reserve: {available:.0f} MB RAM available '
                                       f'< {HOST_MEMORY_AVAILABLE_RETURN_MB:.0f} MB (swap would stall telemetry)')
                    return
                if headroom is not None and headroom<HOST_MEMORY_RETURN_RESERVE_MB:
                    self._begin_return(f'host_memory_reserve: {headroom:.0f} MB available+swap '
                                       f'< {HOST_MEMORY_RETURN_RESERVE_MB:.0f} MB')
                    return

        if getattr(self, 'explicit_capture_control', False):
            self._publish_navigation_work()
            if self._inspection_hold is not None:
                self._inspection_tick()
                return

        if self.land_on_completion and self._primary_done and not self.path and not self._revisit_queue:
            work = self._work
            ready = (self._planner_status in ('IDLE', 'INCOMPLETE') and (self._capture_stamps or (self.guard and self.guard.skipped))
                     and self._capture_stamps <= self._processed_stamps)
            if self.explicit_capture_control:
                work = self._work
                ready = bool(work and work.get('initial_finished') and time.monotonic()-self._work_received < 3.
                             and not work['pending_revisits'] and not work['pending_confirmations']
                             and not work['pending_captures'] and self._capture_request is None
                             and self._planner_status in ('IDLE', 'INCOMPLETE'))
            if ready:
                self._set_phase('COMPLETION_CHECK')
                if self._completion_since is None:
                    self._completion_since = time.monotonic()
                if time.monotonic() - self._completion_since >= 5.0:
                    work_failure = navigation_failure_reason(self._failed_captures, work)
                    if work_failure:
                        self.fault = True
                        self._begin_return(work_failure)
                    elif self.guard and (len(self._completed_waypoints) != len(self._coverage_all)
                            or (work or {}).get('pending_sortie_points',0)):
                        self._completion_since = None
                        self.get_logger().warning('[MISSION] Completion refused: inspection waypoints/buildings remain',throttle_duration_sec=5.)
                    elif self.guard:
                        self._begin_return('all_inspection_waypoints_and_revisits_completed')
                    else:
                        self.landing = True
                        self._publish_status('LANDING')
                        self._call_set_mode('AUTO.LAND')
                    return
            else:
                self._completion_since = None
                if self.explicit_capture_control:
                    if getattr(self,'_completion_wait_started',None) is None:
                        self._completion_wait_started = time.monotonic()
                    elif time.monotonic()-self._completion_wait_started > 120.:
                        self.fault = True
                        self._begin_return('perception_work_timeout_after_coverage')
                        return

        if self.fault:
            self.landing = True
            self._call_set_mode('AUTO.LAND')
            return

        if not self.guard and self.startup_complete and self.state.armed and self.pose:
            p = self.pose.pose.position
            if (
                not all(math.isfinite(v) for v in (p.x, p.y, p.z))
                or abs(p.x) > 50.0
                or abs(p.y) > 50.0
                or p.z < 0.1
                or p.z > 8.0
            ):
                self.get_logger().error(
                    f'Flight envelope violated at ({p.x:.2f}, {p.y:.2f}, {p.z:.2f}); landing.'
                )
                self.path = []
                self._revisit_queue.clear()
                self.fault = True
                self.landing = True
                self._publish_status('FLIGHT_ENVELOPE_FAULT')
                self._call_set_mode('AUTO.LAND')
                return

        # Enforce OFFBOARD mode during active flight
        if not self.low_battery and self.state.armed and self.state.mode != 'OFFBOARD':
            self._call_set_mode('OFFBOARD')

        if self.low_battery:
            # Emergency RTH
            sp.pose.position.x = 0.0
            sp.pose.position.y = 0.0
            sp.pose.position.z = 1.5
            if self.pose and self._distance_to(0.0, 0.0, 1.5) < 0.5:
                self.get_logger().info('Home reached — landing.')
                self._call_set_mode('AUTO.LAND')
        elif self.taking_off:
            # Climb to a configured safe point. The facade default is not safe
            # in obstacle_maze, where y=2.25 intersects an inner wall.
            sp.pose.position.x = self.takeoff_x
            sp.pose.position.y = self.takeoff_y
            sp.pose.position.z = self.takeoff_z
        elif self.path:
            # ---- Waypoint tracking (preserves orientation for yaw) -----------
            target: PoseStamped = self.path[0]
            self._trace_waypoint(target)
            if self.guard:
                command, reached, rejected = self.guard.track(target)
                if command is not None:
                    self.sp_pub.publish(command)
                if reached and self.explicit_capture_control:
                    if not self._primary_done:
                        self._visited_waypoints.add(self._inspection_key(target))
                    self._set_phase('STABILIZING')
                    self._inspection_hold = deepcopy(command or target)
                    self._stable_since = None
                    self._capture_started = time.monotonic()
                    self._capture_pose_started_sim = self._sim_seconds()
                    self.get_logger().info('[NAV] Arrived; holding for yaw and camera stabilization')
                    return
                if rejected and self.explicit_capture_control:
                    if self._primary_done and self._revisit_context:
                        # Registry owns retry exhaustion; a failed attempt is
                        # not a permanently failed coverage waypoint.
                        if self.guard.skipped:
                            self.guard.skipped.pop()
                        self._revisit_failed_pub.publish(String(data=json.dumps(dict(
                            anomaly_id=self._revisit_context['anomaly_id'], reason='unsafe or unreachable revisit waypoint'))))
                    else:
                        target = self.path.pop(0)
                        key = self._inspection_key(target)
                        attempts = self._waypoint_retries.get(key,0)+1
                        self._waypoint_retries[key] = attempts
                        budget = (self.environment_config or {}).get('navigation',{}).get('max_waypoint_retries',3)
                        reason = getattr(self.guard,'last_failure','unsafe waypoint')
                        if attempts <= budget:
                            self.path.append(target)
                            self.get_logger().warning(f'[NAV] retry waypoint={key} attempt={attempts}/{budget} reason={reason}; deferred behind remaining inspection work')
                            if self.guard.skipped:
                                self.guard.skipped.pop()
                            self.guard.replans.clear()
                        else:
                            self._failed_captures.append(dict(waypoint=key,reason=reason,attempts=attempts))
                        self.guard.reset()
                        if not self.path:
                            self._on_path_complete()
                        return
                if reached or rejected:
                    self.path.pop(0)
                    self.guard.reset()
                    if not self.path:
                        self._on_path_complete()
                return
            sp.pose = deepcopy(target.pose)

            if self.pose:
                tx = target.pose.position.x
                ty = target.pose.position.y
                tz = target.pose.position.z
                dist = self._distance_to(tx, ty, tz)
                cx = self.pose.pose.position.x
                cy = self.pose.pose.position.y
                cz = self.pose.pose.position.z

                # The planner owns viewing direction. Preserve its facade/defect
                # orientation even while translating sideways across a strip.

                self.get_logger().info(
                    f'Flying to wp ({tx:.2f}, {ty:.2f}, {tz:.2f}) | Current: ({cx:.2f}, {cy:.2f}, {cz:.2f}) | Dist: {dist:.2f}m | Left: {len(self.path)}',
                    throttle_duration_sec=2.0
                )

                if dist < self.tol:
                    self.path.pop(0)
                    remaining = len(self.path)
                    self.get_logger().info(
                        f'>>> Waypoint reached! {remaining} waypoints remaining.'
                    )
                    if remaining == 0:
                        self._on_path_complete()
        elif self.pose:
            # Hover at the latched anchor (see __init__ note on feedback loops)
            if self._hover_anchor is None:
                self._hover_anchor = PoseStamped()
                self._hover_anchor.header.frame_id = 'odom'
                self._hover_anchor.pose = self.pose.pose
                self._hover_anchor.pose.position.z = max(
                    self.pose.pose.position.z, 1.5)
                self.get_logger().info(
                    'Hover anchor latched at (%.2f, %.2f, %.2f).'
                    % (self._hover_anchor.pose.position.x,
                       self._hover_anchor.pose.position.y,
                       self._hover_anchor.pose.position.z))
            sp.pose = deepcopy(self._hover_anchor.pose)
        else:
            return  # No pose yet; skip publish

        if self.guard and not self.taking_off:
            sp = self.guard.validate_idle(sp)
            if sp is None:
                return
        self.sp_pub.publish(sp)

    # ---- Path-complete handler -----------------------------------------------

    def _on_path_complete(self):
        """Called each time the current path list empties."""
        self._hover_anchor = None  # next hover re-latches at the arrival point
        if not self._primary_done:
            # Primary coverage pass just finished
            self._primary_done = True
            self.get_logger().info(f'[MISSION] Initial pass exhausted: completed={len(self._completed_waypoints)}/'
                f'{len(self._coverage_all)}, failed={len(self._failed_captures)}; processing revisit queue before completion check')
            self.get_logger().info('[MISSION] Starting revisit phase')
            self._publish_status('COVERAGE_DONE')
            self._advance_revisit_queue()
        else:
            # A revisit leg finished
            self.get_logger().info('[REVISIT] Target reached')
            self._publish_status('REVISIT_LEG_DONE')
            self._advance_revisit_queue()

    def _advance_revisit_queue(self):
        """Pop and execute the next revisit leg (if any)."""
        if self._revisit_queue:
            next_leg = self._revisit_queue.pop(0)
            self.path = next_leg
            self.get_logger().info(
                f'[PathFollower] Starting revisit leg '
                f'({len(next_leg)} pts, '
                f'{len(self._revisit_queue)} still queued).'
            )
            self._publish_status('REVISIT_ACTIVE')
        else:
            self.get_logger().info('[MISSION] Waiting for detection processing and planner queue')

    def _velocity_cb(self, msg):
        v = msg.twist.linear
        with self._velocity_sample_lock:
            self._physical_velocity = (v.x,v.y,v.z)
            self._speed = .8*self._speed+.2*math.sqrt(v.x*v.x+v.y*v.y+v.z*v.z)
            self._velocity_received = time.monotonic()

    def _velocity_sample(self):
        """Return one coherent physical-velocity sample and its receipt time."""
        with self._velocity_sample_lock:
            return self._physical_velocity, self._velocity_received

    def _work_cb(self, msg):
        self._work = json.loads(msg.data)
        self._work_received = time.monotonic()

    def _revisit_context_cb(self, msg):
        self._revisit_context = json.loads(msg.data)

    def _capture_complete_cb(self, msg):
        item = json.loads(msg.data)
        if self._capture_request and item['request_id'] == self._capture_request['request_id']:
            self._capture_outcome = item

    def _publish_navigation_work(self):
        completed = getattr(self,'_completed_waypoints',set())
        plan = getattr(self,'_coverage_plan',{})
        from exterior_coverage import summarize,building_progress
        from flight_gates import return_outcome
        progress=building_progress(plan,getattr(self,'_visited_waypoints',()),completed)
        inspected=progress['buildings_complete']
        signature = (plan.get('plan_sha256'),len(getattr(self,'_visited_waypoints',())),len(completed),len(self._failed_captures))
        exterior_changed = signature != getattr(self,'_exterior_signature',None)
        if exterior_changed:
            self._exterior_report = summarize(plan,getattr(self,'_visited_waypoints',()),completed,self._failed_captures)
            self._exterior_signature = signature
        exterior = self._exterior_report
        if exterior_changed and self.environment_config and self.environment_config.get('mission',{}).get('coverage_scope') == 'all_exterior':
            folder = PathlibPath(self.environment_config['_path']).parent
            if (folder/'environment.glb').exists():
                serialized = json.dumps(exterior,indent=2)
                if serialized != getattr(self,'_last_exterior_report',None):
                    temporary = folder/'exterior_coverage.partial.json'
                    temporary.write_text(serialized+'\n')
                    temporary.replace(folder/'exterior_coverage.json')
                    self._last_exterior_report = serialized
        payload = json.dumps(dict(
            pending_waypoints=(len(self._coverage_all)-len(completed)) if self._coverage_all else (len(self.path) if not self._primary_done else 0),
            inspection_waypoints_generated=len(self._coverage_all), inspection_waypoints_completed=len(completed),
            inspection_completed=bool(self._coverage_all) and len(completed)==len(self._coverage_all),
            pending_sortie_points=len(self._coverage_all)-len(completed),
            inspection_waypoints_failed=len(self._failed_captures), buildings_planned=plan.get('buildings_planned',0),
            buildings_inspected=inspected,buildings_completely_covered=inspected,
            buildings_visited=progress['buildings_visited'],facades_planned=plan.get('facades_planned',0),
            pending_buildings=len(progress['buildings'])-inspected, battery_start=self._battery_start,battery_end=self._battery_end,
            exterior_coverage={k:exterior[k] for k in ('planned','visited','photographed','inaccessible','apartment_coverage_to_confirm')},
            stop_reason=(return_outcome(self._landing_result)['reason'] or self._navigation_failure_reason or self._stop_reason),
            navigation_failure_reason=self._navigation_failure_reason, phase=self._phase,
            return_result=return_outcome(self._landing_result),
            initial_return_reason=self._stop_reason, landing_result=self._landing_result,
            recovery_trigger=self._recovery_trigger,
            coverage_keys_photographed=[w['coverage_key'] for w in plan.get('waypoints',[])
                                       if w['waypoint_id'] in completed and 'coverage_key' in w],
            asset_sha256=(self.environment_config or {}).get('environment',{}).get('asset_sha256'),
            source_configuration_sha256=(self.environment_config or {}).get('source_configuration_sha256'),
            sortie=dict({k:v for k,v in plan.get('sortie',{}).items() if k!='total_keys'},failed_keys=[w['coverage_key'] for w in plan.get('waypoints',[])
                if 'coverage_key' in w and w['waypoint_id'] in {f['waypoint'] for f in self._failed_captures}]+
                [w['coverage_key'] for w in plan.get('unavailable_views',[]) if 'coverage_key' in w]),
            pending_revisit_legs=len(self._revisit_queue), failed_waypoints=self._failed_captures,
            initial_finished=self._primary_done, status=self.current_status))
        now = time.monotonic()
        if payload != getattr(self,'_last_navigation_payload',None) or now-getattr(self,'_last_navigation_publish',0.) >= 1.:
            self._nav_work_pub.publish(String(data=payload))
            self._last_navigation_payload, self._last_navigation_publish = payload,now

    @staticmethod
    def _waypoint_key(pose):
        p = pose.pose.position
        return tuple(round(v,6) for v in (p.x,p.y,p.z))

    def _inspection_key(self,pose):
        # Different facades may share one position with different viewing
        # directions. Completion belongs to a planned view, not an XYZ point.
        for index,item in enumerate(self._coverage_all,1):
            if item is pose:
                return f'WP_{index:04d}'
        return self._waypoint_key(pose)

    def _coverage_plan_cb(self,msg):
        self._coverage_plan = json.loads(msg.data)
        self._check_plan_ready()

    def _check_plan_ready(self):
        if not self._coverage_plan or not self._coverage_all:
            return
        from mission_plan import verify_plan, path_matches
        try:
            verify_plan(self._coverage_plan,self.environment_config)
            if not path_matches(self._coverage_plan,self._coverage_all):
                raise ValueError('Published path differs from validated inspection plan')
        except ValueError as exc:
            self.fault = True
            self._plan_ready = False
            self.get_logger().error(f'[PLAN] {exc}')
            return
        self._plan_ready = True
        if self.guard:
            for w in self._coverage_plan['waypoints']:
                self.guard.target_pairs[tuple(round(w[k],6) for k in ('x','y','z'))] = tuple(w[k] for k in ('target_x','target_y','target_z'))
        self.get_logger().info(f'[PLAN] follower accepted digest={self._coverage_plan["plan_sha256"]} points={len(self._coverage_all)}')

    def _trace_waypoint(self,target):
        if not self.pose:
            return
        from navigation_frames import yaw
        position = self.pose.pose.position
        requested,measured = yaw(target.pose.orientation),yaw(self.pose.pose.orientation)
        self.get_logger().info(f'[PROGRESS] waypoint={self._inspection_key(target)} remaining={len(self.path)} '
            f'position=({position.x:.3f},{position.y:.3f},{position.z:.3f}) '
            f'distance={self._distance_to(target.pose.position.x,target.pose.position.y,target.pose.position.z):.3f} '
            f'yaw_requested={requested:.4f} yaw_measured={measured:.4f} '
            f'yaw_error_deg={math.degrees(math.remainder(requested-measured,2*math.pi)):.2f} '
            f'mode={self.state.mode} armed={self.state.armed} phase={self._phase} '
            f'gate={"awaiting_position" if self._inspection_hold is None else "stabilization_or_capture"}',
            throttle_duration_sec=2.)

    def _capture_started_cb(self,msg):
        if json.loads(msg.data).get('accepted'):
            self._set_phase('CONFIRMING' if self._primary_done else 'DETECTING')

    def _set_phase(self,phase):
        previous = getattr(self,'_phase','STARTING')
        if previous != phase:
            self.get_logger().info(f'[MISSION] {previous} -> {phase}')
            self._phase = phase

    def _begin_return(self,reason):
        self._stop_reason = self._stop_reason or reason
        p=self.pose.pose.position if self.pose else None
        self.get_logger().warning('[RETURN_TRIGGER] '+json.dumps(dict(initial_reason=self._stop_reason,
            transition_reason=reason,mode=self.state.mode,armed=self.state.armed,battery_percent=self._battery_end,
            return_threshold=self._return_percent,waypoint=self._inspection_key(self.path[0]) if self.path else None,
            position_odom=[p.x,p.y,p.z] if p else None,recovery_trigger=self._recovery_trigger)))
        self._inspection_hold = None
        self._returning_home = True
        self._return_stable_since = None
        self._home_approach = None
        if self.guard:
            self.guard.reset()
        self.get_logger().info(f'[MISSION] Stopping because: {reason}')
        self._publish_status('RETURN_HOME')

    def _return_tick(self):
        if not self.pose:
            return
        if not self.state.armed:
            self.landing=True
            return
        if self.state.mode!='OFFBOARD':
            self._call_set_mode('OFFBOARD')
        home = PoseStamped()
        home.header.frame_id = 'odom'
        home.pose.position.x,home.pose.position.y = float(self.takeoff_x),float(self.takeoff_y)
        home.pose.position.z = float(self.takeoff_z)
        home.pose.orientation.w = 1.
        if self._truth_navigation and self.environment_config.get('drone_home') and self._home_approach is not None:
            self._home_approach_tick(home)
            return
        if self.guard:
            command,reached,rejected = self.guard.track(home,inspection=False)
            if command:
                self.sp_pub.publish(command)
            if rejected:
                self.guard.fail('return_home_route_unavailable: '+self._stop_reason+
                                '; navigation_failure='+str(getattr(self.guard,'last_failure','unknown')))
                return
        else:
            self.sp_pub.publish(home)
            reached = self._distance_to(self.takeoff_x,self.takeoff_y,self.takeoff_z) < self.tol
        if reached:
            if self._truth_navigation and self.environment_config.get('drone_home'):
                from flight_gates import HomeApproach
                cfg=self.environment_config
                pad=cfg['drone_home']
                contact=(pad['collision_surface_world_z']-(.24-pad['skid_offset_m'])+cfg['world_to_odom'][2])
                self._home_approach=HomeApproach((self.takeoff_x,self.takeoff_y,self.takeoff_z),contact,self._sim_seconds())
                self._home_approach_tick(home)
                return
            from flight_gates import settled_launch
            now=time.monotonic()
            stable=settled_launch(self.pose,(self.takeoff_x,self.takeoff_y,self.takeoff_z),
                self._speed,now-self._velocity_received,self.state.armed,self.state.mode)
            self._return_stable_since=(self._return_stable_since if self._return_stable_since is not None else self._sim_seconds()) if stable else None
            if self._return_stable_since is not None and self._sim_seconds()-self._return_stable_since>=self._stabilization_time:
                self._returning_home=False;self.landing=True
                self._publish_status('LANDING');self._call_set_mode('AUTO.LAND')
        else:
            self._return_stable_since=None

    def _log_home_state(self,event,periodic=False):
        if self.pose is None or not (self.environment_config or {}).get('drone_home'):
            return
        from flight_gates import home_landing
        p=self.pose.pose.position
        local=self._local_pose.pose.position if self._local_pose else None
        message='[HOME_STATE] '+json.dumps(dict(event=event,
            **home_landing(self.pose,self.environment_config),position_odom=[p.x,p.y,p.z],
            local_position=[local.x,local.y,local.z] if local else None,
            odom_to_local=[a-b for a,b in zip((local.x,local.y,local.z),(p.x,p.y,p.z))] if local else None,
            velocity_odom=self._physical_velocity,mode=self.state.mode,
            command=getattr(self,'_last_navigation_command',None)))
        if periodic:
            self.get_logger().info(message,throttle_duration_sec=1.)
        else:
            self.get_logger().info(message)

    def _home_approach_tick(self,home):
        approach=self._home_approach
        velocity,velocity_received=self._velocity_sample()
        # Snapshot receipt times before sampling monotonic time. ROS callbacks
        # can publish a new timestamp between two reads on a multithreaded
        # executor; reading the clock first can produce a negative age.
        pose_received=self.guard.pose_time if self.guard is not None else None
        now=time.monotonic()
        pose_age=now-pose_received if pose_received is not None else math.inf
        velocity_age=now-velocity_received
        position=(self.pose.pose.position.x,self.pose.pose.position.y,self.pose.pose.position.z)
        outcome=approach.update(position,velocity,self._sim_seconds(),
            pose_age,velocity_age,self.state.armed,self.state.mode)
        self.get_logger().info('[HOME_APPROACH] '+json.dumps(dict(phase=approach.phase,
            position_odom=position,position_world=[v-d for v,d in zip(position,self.environment_config['world_to_odom'])],
            target_odom=approach.target,horizontal_error_m=math.dist(position[:2],approach.home[:2]),
            horizontal_speed_mps=math.hypot(*velocity[:2]),velocity_odom=velocity,
            pose_age_s=pose_age,velocity_age_s=velocity_age,
            stable_seconds=self._sim_seconds()-approach.stable_since if approach.stable_since is not None else 0.,
            pose_frame=self.pose.header.frame_id,local_position=(self._local_pose.pose.position.x,
                self._local_pose.pose.position.y,self._local_pose.pose.position.z) if self._local_pose else None,
            mode=self.state.mode)),throttle_duration_sec=1.)
        if outcome=='failed':
            self.guard.fail(approach.failure)
            return
        if outcome=='auto_land':
            self._log_home_state('AUTO_LAND_REQUEST')
            self.get_logger().info('[HOME_HANDOFF] '+json.dumps(dict(position_odom=position,
                horizontal_error_m=math.dist(position[:2],approach.home[:2]),
                horizontal_speed_mps=math.hypot(*self._physical_velocity[:2]),height_above_contact_m=position[2]-approach.contact_z)))
            self._returning_home=False;self.landing=True
            self._publish_status('LANDING');self._call_set_mode('AUTO.LAND')
            return
        self.sp_pub.publish(self.guard.pose_command(approach.target,home))

    def _inspection_tick(self):
        hold = self._inspection_hold
        if self.path:
            self._trace_waypoint(self.path[0])
        hold.header.stamp = self.get_clock().now().to_msg()
        if self.guard:
            if not self.guard.map.point_free((hold.pose.position.x,hold.pose.position.y,hold.pose.position.z)):
                self.fault = True
                self.guard.fail('Inspection hold became unsafe')
                return
        self.sp_pub.publish(hold)
        now = time.monotonic()
        if self._capture_outcome:
            outcome = self._capture_outcome['outcome']
            if outcome == 'rejected' and not self._primary_done and self._capture_attempt < 3:
                reason = self._capture_outcome.get('reason','')
                improve = (self.guard and self.path and
                           (self.environment_config or {}).get('environment',{}).get('id') != 'residence_saada' and
                           any(s in reason for s in ('surface','detail','blurred'))
                           and self.guard.improve_initial_view(self.path[0],hold,reason))
                self._capture_request = self._capture_outcome = None
                self._stable_since = None
                if improve:
                    self._inspection_hold = None
                return
            if outcome == 'rejected' and not self._primary_done:
                self._failed_captures.append(dict(waypoint=self._inspection_key(self.path[0]), reason=self._capture_outcome['reason']))
            self._release_inspection_waypoint()
            return
        if self._capture_request:
            if now-self._capture_started > 120.:
                self.fault = True
                if self.guard:
                    self._begin_return('Capture/inference acknowledgement timeout')
                else:
                    self._call_set_mode('AUTO.LAND')
            return
        if self._primary_done:
            context_ready = bool(self._revisit_context)
            if context_ready and self.guard:
                context_ready = (self.guard.target is not None and
                    math.dist(self._revisit_context['target'], self.guard.target) < .01)
            if not context_ready:
                if now-self._capture_started > 10.:
                    self.fault = True
                    self.guard.fail('Revisit context does not match inspection target') if self.guard else self._call_set_mode('AUTO.LAND')
                return
        if self.pose is None:
            return
        q, wanted = self.pose.pose.orientation, hold.pose.orientation
        yaw = math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
        target_yaw = math.atan2(2*(wanted.w*wanted.z+wanted.x*wanted.y),1-2*(wanted.y*wanted.y+wanted.z*wanted.z))
        p = hold.pose.position
        stable = (self._distance_to(p.x,p.y,p.z) < max(self.tol,.3)
                  and abs(math.remainder(yaw-target_yaw,2*math.pi)) < self._max_yaw_error
                  and self._speed < .25 and now-self._velocity_received < 2.)
        self.get_logger().info(f'[NAV] distance={self._distance_to(p.x,p.y,p.z):.3f}m '
            f'yaw_error={math.degrees(abs(math.remainder(yaw-target_yaw,2*math.pi))):.2f}deg '
            f'physical_speed={self._speed:.3f}m/s',throttle_duration_sec=2.)
        if not stable:
            self._stable_since = None
            if self._sim_seconds()-self._capture_pose_started_sim > 45.:
                reason = f'Cannot stabilize inspection pose: distance={self._distance_to(p.x,p.y,p.z):.3f}, speed={self._speed:.3f}, yaw_error_deg={math.degrees(abs(math.remainder(yaw-target_yaw,2*math.pi))):.2f}'
                if not self._primary_done:
                    self._failed_captures.append(dict(waypoint=self._inspection_key(self.path[0]),reason=reason))
                    self.get_logger().warning('[NAV] Skipping inspection point: '+reason)
                    self._release_inspection_waypoint()
                else:
                    self.fault = True
                    self.guard.fail(reason) if self.guard else self._call_set_mode('AUTO.LAND')
            return
        if self._stable_since is None:
            self._stable_since = self._sim_seconds()
        if self._sim_seconds()-self._stable_since < self._stabilization_time:
            return
        self._capture_attempt += 1
        phase = 'revisit' if self._primary_done else 'initial'
        request = dict(request_id=f'{phase}_{self._waypoint_sequence:04d}_{self._capture_attempt}',
                       phase=phase, waypoint=self._waypoint_sequence)
        cfg = self.environment_config or {}
        planned_view = next((w for w in self._coverage_plan.get('waypoints', [])
                             if phase == 'initial' and self.path and
                             w['waypoint_id'] == self._inspection_key(self.path[0])), {})
        request['inspection_context'] = dict(
            environment_id=cfg.get('environment', {}).get('id', cfg.get('environment', {}).get('name')),
            environment_glb=cfg.get('environment', {}).get('glb'),
            asset_sha256=cfg.get('environment', {}).get('asset_sha256'),
            mission_id=cfg.get('mission', {}).get('id', 'facade_inspection'),
            coverage_key=planned_view.get('coverage_key'),
            plan_sha256=self._coverage_plan.get('plan_sha256'),
            source_json_sha256=cfg.get('source_json_sha256'),
            run_id=PathlibPath(cfg['_path']).parent.name if cfg.get('_path') else None,
            coordinate_transform=dict(map_pose=cfg.get('map_pose'), world_to_odom=cfg.get('world_to_odom')),
            geometry_node=cfg.get('mission', {}).get('demo_geometry_node') if phase == 'initial' else None,
            residence_ref=cfg.get('mission', {}).get('residence_ref'),
            mission_target_references=(dict(building_ref=planned_view.get('building_id',cfg.get('mission', {}).get('building_ref')),
                facade_ref=planned_view.get('facade_id',cfg.get('mission', {}).get('facade_ref')),
                floor_ref=planned_view.get('floor_ref'),
                apartment_candidates=planned_view.get('apartment_candidates',[]),
                apartment_association='to_confirm') if phase == 'initial' else None),
            building_ref=None, facade_ref=None, floor_ref=None, apartment_ref=None,
            localization_status='to_verify',
            anomaly_source='post_flight_analysis', notification_enabled=False)
        if phase == 'revisit':
            request.update(self._revisit_context)
        self._capture_request = request
        self._set_phase('CAPTURING')
        self._capture_started = now
        self._capture_pub.publish(String(data=json.dumps(request)))
        self.get_logger().info(f'[REVISIT] Camera centered; capturing confirmation image for {request.get("anomaly_id")}') if phase == 'revisit' else self.get_logger().info('[NAV] Stable inspection capture requested')

    def _release_inspection_waypoint(self):
        if self.path:
            self.get_logger().info(f'[PROGRESS] finished waypoint={self._inspection_key(self.path[0])} '
                f'outcome={self._capture_outcome} next_remaining={len(self.path)-1}')
        if not self._primary_done and self.path and self._capture_outcome and self._capture_outcome['outcome'] == 'processed':
            self._completed_waypoints.add(self._inspection_key(self.path[0]))
            self._persist_verified_campaign_capture(self.path[0])
        self._inspection_hold = None
        self._capture_request = self._capture_outcome = None
        self._stable_since = None
        self._capture_attempt = 0
        self._waypoint_sequence += 1
        if self.path:
            self.path.pop(0)
        if self.guard:
            self.guard.reset()
            self.guard.replans.clear()
        if not self.path:
            self._on_path_complete()

    def _persist_verified_campaign_capture(self, pose):
        """Durably checkpoint a camera-accepted, hash-matched photo during flight."""
        checkpoint_value=os.environ.get('SAADA_CHECKPOINT')
        request=getattr(self,'_capture_request',None) or {}
        if not checkpoint_value:
            return
        config=self.environment_config or {}
        config_path=PathlibPath(config.get('_path',''))
        run_dir=config_path.parent if config_path.name else None
        if run_dir is None:
            return
        try:
            from campaign_checkpoint import persist_capture
            proof=persist_capture(checkpoint_value,run_dir,request,self._coverage_plan,
                config.get('environment',{}).get('asset_sha256'))
            if proof:
                self.get_logger().info(f'[CAMPAIGN_CHECKPOINT] photographed key={proof["coverage_key"]} proof={proof["image"]}')
        except (OSError,ValueError,TypeError,json.JSONDecodeError) as exc:
            self.get_logger().warning(f'[CAMPAIGN_CHECKPOINT] could not persist accepted capture: {type(exc).__name__}: {exc}')

    # ---- Helpers -------------------------------------------------------------

    def _sim_seconds(self):
        """Flight durations follow /clock; service/inference watchdogs use wall time."""
        return self.get_clock().now().nanoseconds/1e9

    def _distance_to(self, x: float, y: float, z: float) -> float:
        if self.pose is None:
            return float('inf')
        p = self.pose.pose.position
        return math.sqrt((p.x - x)**2 + (p.y - y)**2 + (p.z - z)**2)

    def _call_set_mode(self, mode: str):
        now=time.monotonic()
        if mode=='OFFBOARD' and (self.landing or (self.guard and self.guard.fallback_mode)):
            return
        pending=getattr(self,'_mode_pending',None)
        if pending is not None and not pending.done():
            if mode==getattr(self,'_requested_mode',None):
                return
            pending.cancel()
        if mode==getattr(self,'_requested_mode',None) and now-getattr(self,'_mode_requested_at',0.)<1.:
            return
        caller=sys._getframe(1)
        p=self.pose.pose.position if self.pose is not None else None
        target=self.path[0].pose.position if self.path else None
        detail=dict(mode=mode,caller=f'{caller.f_code.co_name}:{caller.f_lineno}',
            phase=getattr(self,'_phase',None),status=self.current_status,
            armed=bool(getattr(self.state,'armed',False)),current_mode=getattr(self.state,'mode',None),
            landing=bool(self.landing),returning_home=bool(self._returning_home),
            reason=self._stop_reason or None,
            guard_failure=getattr(self.guard,'last_failure',None) if self.guard else None,
            battery_percent=self._battery_end,
            position_odom=([p.x,p.y,p.z] if p is not None else None),
            target_odom=([target.x,target.y,target.z] if target is not None else None))
        self.get_logger().warning('[MODE_REQUEST] '+json.dumps(detail,allow_nan=False))
        req = SetMode.Request(custom_mode=mode)
        self._requested_mode,self._mode_requested_at=mode,now
        future=self.mode_cli.call_async(req)
        self._mode_pending=future
        def report_mode_response(done):
            try:
                response=done.result()
                outcome=dict(mode=mode,caller=detail['caller'],mode_sent=bool(response.mode_sent),error=None)
            except Exception as exc:
                outcome=dict(mode=mode,caller=detail['caller'],mode_sent=False,
                             error=f'{type(exc).__name__}: {exc}')
            self.get_logger().warning('[MODE_RESPONSE] '+json.dumps(outcome,allow_nan=False))
        future.add_done_callback(report_mode_response)

    def _set_param(self, name: str, value: int | float, use_float: bool) -> bool:
        """Set one PX4 parameter using the service's declared wire type."""
        client = None
        kind = ''
        candidates = []
        if self.param_v2_cli.wait_for_service(timeout_sec=0.5):
            candidates.append((self.param_v2_cli, 'v2'))
        if self.param_legacy_cli.wait_for_service(timeout_sec=0.5):
            candidates.append((self.param_legacy_cli, 'legacy'))

        for client, kind in candidates:
            if kind == 'v2':
                request = ParamSetV2.Request()
                request.force_set = True
                request.param_id = name
                if use_float:
                    request.value.type = ParameterType.PARAMETER_DOUBLE
                    request.value.double_value = float(value)
                else:
                    request.value.type = ParameterType.PARAMETER_INTEGER
                    request.value.integer_value = int(value)
            else:
                request = ParamSet.Request()
                request.param_id = name
                if use_float:
                    request.value.real = float(value)
                else:
                    request.value.integer = int(value)

            # PX4 may still be processing the previous parameter transaction.
            # Retry the typed request rather than silently moving on.
            for _ in range(2):
                future = client.call_async(request)
                deadline = time.time() + 3.0
                while not future.done() and time.time() < deadline:
                    time.sleep(0.05)
                if future.done() and future.result() is not None and future.result().success:
                    time.sleep(0.15)
                    return True
                time.sleep(0.25)
        return False

    def _pull_px4_params(self) -> bool:
        """Wait for MAVROS' PX4 parameter cache before any set operation."""
        if not self.param_pull_cli.wait_for_service(timeout_sec=30.0):
            self.get_logger().error('MAVROS /uas1/param/pull is unavailable.')
            return False
        request = ParamPull.Request()
        request.force_pull = False
        future = self.param_pull_cli.call_async(request)
        deadline = time.time() + 60.0
        while not future.done() and time.time() < deadline:
            time.sleep(0.1)
        if not future.done() or future.result() is None:
            self.get_logger().error('MAVROS parameter pull timed out.')
            return False
        response = future.result()
        received = int(response.param_received)
        self.get_logger().info(
            f'MAVROS parameter pull: success={response.success}, received={received}'
        )
        if not response.success or received < 10:
            return False
        # Let the parameter-event/cache update settle before the first set.
        time.sleep(1.0)
        return True

    def _configure_sitl_params(self) -> bool:
        integer_params = {
            'COM_ARM_WO_GPS': 1,
            'COM_RC_IN_MODE': 1,
            'CBRK_IO_SAFETY': 22027,
            'CBRK_SUPPLY_CHK': 894281,
            'COM_LOW_BAT_ACT': 2,
            'COM_RCL_EXCEPT': 4,
            'NAV_RCL_ACT': 0,
            'NAV_DLL_ACT': 0,
            # The x500 depth SITL model has no calibrated compass stream.
            'COM_ARM_MAG_STR': 0,
            'EKF2_MAG_CHECK': 0,
            'EKF2_REQ_NSATS': 0,
            'EKF2_GPS_CHECK': 0,
        }
        float_params = {
            'BAT_LOW_THR': self._return_percent/100.,
            'BAT_CRIT_THR': self._critical_percent/100.,
            'BAT_EMERGEN_THR': max(.05, (self._critical_percent-5.)/100.),
            'COM_ARM_EKF_YAW': 1.0,
            'COM_ARM_EKF_POS': 1.0,
            'COM_ARM_EKF_VEL': 1.0,
            'COM_ARM_EKF_HGT': 1.0,
            'EKF2_REQ_GPS_H': 0.0,
        }
        if self.land_on_completion:
            speed = float(self.get_parameter('inspection_speed_mps').value)
            if not 0 < speed <= 5:
                self.get_logger().error('inspection_speed_mps must be in (0, 5]')
                return False
            # Keep the PX4 position controller's vertical response inside the
            # same physical speed envelope used by route timing. Leaving the
            # Z limits at PX4 defaults allowed a short low-altitude segment to
            # overshoot the planned waypoint and cross the configured flight
            # floor before the map guard could switch to a safe return.
            float_params.update({'MPC_XY_VEL_MAX': speed, 'MPC_XY_CRUISE': speed,
                                 'MPC_Z_VEL_MAX_UP': speed, 'MPC_Z_VEL_MAX_DN': speed,
                                 'MPC_TILTMAX_AIR': 15.0})
        failures = []
        for name, value in integer_params.items():
            if self._set_param(name, value, use_float=False):
                self.get_logger().info(f'[Startup] PX4 {name}={value}')
            else:
                failures.append(name)
        for name, value in float_params.items():
            if self._set_param(name, value, use_float=True):
                self.get_logger().info(f'[Startup] PX4 {name}={value}')
            else:
                failures.append(name)
        if failures:
            self.get_logger().error(f'[Startup] PX4 parameter failures: {", ".join(failures)}')
        critical = {
            'COM_ARM_WO_GPS', 'COM_RC_IN_MODE', 'CBRK_IO_SAFETY',
            'CBRK_SUPPLY_CHK', 'COM_ARM_MAG_STR', 'EKF2_MAG_CHECK',
            'EKF2_GPS_CHECK', 'COM_ARM_EKF_YAW', 'COM_ARM_EKF_POS',
            'COM_ARM_EKF_VEL', 'COM_ARM_EKF_HGT',
        }
        critical_failures = sorted(critical.intersection(failures))
        if critical_failures:
            self.get_logger().error(
                f'[Startup] Critical PX4 parameter failures: {", ".join(critical_failures)}'
            )
            return False
        if failures:
            self.get_logger().warn(
                'Optional PX4 parameters unavailable; continuing: ' + ', '.join(failures)
            )
        return True

    def _publish_status(self, status: str):
        self.current_status = status
        msg = String()
        msg.data = status
        self.status_pub.publish(msg)
        phases = dict(STARTING='TAKEOFF',NAV_REPLANNING='NAVIGATING',NAV_TRANSIT='NAVIGATING',
            COVERAGE_DONE='REVISIT_PLANNING',REVISIT_ACTIVE='REVISITING',REVISIT_LEG_DONE='COMPLETION_CHECK',
            RETURN_HOME='RETURN_HOME',LANDING='LANDING',MISSION_COMPLETE='COMPLETE',MISSION_INCOMPLETE='EMERGENCY',
            GEOFENCE_FAILSAFE='EMERGENCY',BATTERY_CRITICAL='EMERGENCY')
        if status == 'MISSION_INCOMPLETE':
            phases['MISSION_INCOMPLETE'] = incomplete_phase(
                self._stop_reason, (getattr(self, '_landing_result', None) or {}).get('status'))
        if status in phases:
            self._set_phase(phases[status])
        if hasattr(self, '_nav_work_pub') and self.explicit_capture_control:
            self._publish_navigation_work()
        self._write_app_live_status()

    def _write_app_live_status(self):
        if not getattr(self, '_app_status_file', None):
            return
        try:
            target = None
            if self.path:
                p = self.path[0].pose.position
                target = [p.x, p.y, p.z]
            pose = getattr(self, 'pose', None)
            position_odom = None
            pose_acquired_at = None
            pose_frame = None
            yaw_world = None
            if pose is not None:
                p = pose.pose.position
                position_odom = [float(p.x), float(p.y), float(p.z)]
                stamp = pose.header.stamp
                pose_acquired_at = float(stamp.sec) + float(stamp.nanosec) * 1e-9
                pose_frame = pose.header.frame_id
                q = pose.pose.orientation
                yaw_world = math.atan2(2.0*(float(q.w)*float(q.z)+float(q.x)*float(q.y)),
                    1.0-2.0*(float(q.y)*float(q.y)+float(q.z)*float(q.z)))
            offset = (self.environment_config or {}).get('world_to_odom', [0., 0., 0.])
            position_world = ([v-float(d) for v,d in zip(position_odom,offset)]
                              if position_odom is not None else None)
            payload = dict(updated_at=time.time(), status=self.current_status,
                position_received_at=self._navigation_pose_received_at,
                position_source='gazebo_ground_truth' if self._truth_navigation else 'mavros_px4_local',
                position_odom=position_odom,
                position_world=position_world, yaw_world=yaw_world, pose_acquired_at=pose_acquired_at,
                pose_frame=pose_frame,
                phase=getattr(self,'_phase','STARTING'), armed=bool(getattr(getattr(self,'state',None),'armed',False)), mode=getattr(getattr(self,'state',None),'mode',''),
                planned=len(self._coverage_all), reached=len(self._visited_waypoints),
                captured=len(self._completed_waypoints), failed=len(self._failed_captures),
                current_waypoint=self._waypoint_key(self.path[0]) if self.path else None,
                current_target_odom=target, return_result=getattr(self,'_landing_result',None),
                stop_reason=self._stop_reason or None,
                mission_id=getattr(self,'_app_mission',{}).get('app_mission_id'))
            path = PathlibPath(self._app_status_file)
            path.parent.mkdir(parents=True,exist_ok=True)
            temporary = path.with_suffix('.partial.json')
            temporary.write_text(json.dumps(payload,allow_nan=False)+'\n')
            temporary.replace(path)
        except (OSError, TypeError, ValueError) as exc:
            self.get_logger().warning(f'[APP_STATUS] Could not persist live status: {type(exc).__name__}',throttle_duration_sec=10.)


def main():
    rclpy.init()
    node = PathFollower()
    # Keep independent acquisition streams and the OFFBOARD control timer
    # schedulable while OctoMap snapshots are refreshed from 4 Hz depth data.
    # Freshness and synchronizer gates remain authoritative; extra workers only
    # reduce executor queueing, they do not accept stale samples.
    executor = MultiThreadedExecutor(num_threads=8)
    executor.add_node(node)
    stalls = StallMonitor(node.get_logger().warning)
    stalls.start()
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        stalls.close()
        if node.guard:
            node.guard.close()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
