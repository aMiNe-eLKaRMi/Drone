"""Fail-closed flight and RGB-D checks shared by capture and inference nodes.

These checks reject unobservable/invalid input; they do not determine whether a
textured scene or an apparent crack is physically correct.
"""
import math
import numpy as np
import cv2
from cv_bridge import CvBridgeError
from geometry_msgs.msg import PoseStamped, TwistStamped
from mavros_msgs.msg import State, ExtendedState
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
from std_msgs.msg import String


def stamp_seconds(header):
    return header.stamp.sec + header.stamp.nanosec / 1e9


def image_rejection_reason(image, depth, *, max_extreme_ratio=.95,
                           min_depth_fraction=.25, min_depth_m=.15, max_depth_m=19.0,
                           min_wall_distance=2.5, max_uniform_fraction=.9, min_sharpness=10.):
    if image is None or image.size == 0 or image.dtype != np.uint8:
        return 'empty or unsupported RGB image'
    if image.ndim != 3 or image.shape[2] != 3:
        return 'invalid RGB dimensions'
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    extreme = (gray <= 3) | (gray >= 252)
    if float(np.mean(extreme)) >= max_extreme_ratio:
        return 'RGB dominated by black/white clipping'
    if float(np.std(gray)) < 2.0:
        return 'RGB has no usable visual detail'
    if depth is None or depth.ndim != 2 or depth.shape != image.shape[:2]:
        return 'missing or mismatched depth'
    valid = np.isfinite(depth) & (depth >= min_depth_m) & (depth <= max_depth_m)
    if float(np.mean(valid)) < min_depth_fraction:
        return 'insufficient valid depth (sky, clipping or invalid sensor frame)'
    if float(np.mean(np.isfinite(depth) & (depth > 0) & (depth < min_depth_m))) > .25:
        return 'camera intersects a near surface'
    center_depth = depth[depth.shape[0]//5:4*depth.shape[0]//5, depth.shape[1]//5:4*depth.shape[1]//5]
    center_valid = center_depth[np.isfinite(center_depth) & (center_depth > 0)]
    if not center_valid.size or np.percentile(center_valid, 10) < min_wall_distance:
        return 'camera too close to surface'
    histogram = np.bincount((gray//8).ravel(), minlength=32)
    edges = cv2.Canny(gray, 40, 100)
    if histogram.max()/gray.size > max_uniform_fraction and np.count_nonzero(edges)/gray.size < .001:
        return 'image dominated by a uniform surface'
    if cv2.Laplacian(gray, cv2.CV_64F).var() < min_sharpness:
        return 'image blurred or lacks inspectable detail'
    return None


def is_frame_valid_for_detection(image, depth, **kwargs):
    return image_rejection_reason(image, depth, **kwargs) is None


class InspectionFrameGate:
    def __init__(self, node):
        self.node = node
        defaults = dict(require_airborne_capture=True, minimum_inspection_height_m=1.0,
                        max_capture_age_s=1.0, max_capture_depth_skew_s=.1,
                        max_extreme_pixel_ratio=.95, min_valid_depth_fraction=.25,
                        min_valid_depth_m=.15, max_valid_depth_m=19.0,
                        min_wall_distance=2.5, max_uniform_fraction=.9, min_sharpness=10.,
                        require_stable_capture=True, max_capture_speed=.25, max_capture_angular_speed=.15)
        defaults.update(vehicle_pose_topic='/uas1/local_position/pose',vehicle_velocity_topic='/uas1/local_position/velocity_local')
        for key, value in defaults.items():
            node.declare_parameter(key, value)
            setattr(self, key, node.get_parameter(key).value)
        self.state = None
        self.extended = None
        self.pose = None
        self.velocity = None
        self.ground_z = None
        self.phase = 'STARTING'
        self.seen = {}
        be = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
        node.create_subscription(State, '/uas1/state', self._state, be)
        node.create_subscription(ExtendedState, '/uas1/extended_state', self._extended, be)
        node.create_subscription(PoseStamped, self.vehicle_pose_topic, self._pose, be)
        node.create_subscription(TwistStamped, self.vehicle_velocity_topic, self._velocity, be)
        node.create_subscription(String, '/path_follower/status', self._phase,
                                 QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))

    def now(self):
        return self.node.get_clock().now().nanoseconds / 1e9

    def _state(self, msg):
        self.state = msg
        self.seen['state'] = self.now()

    def _extended(self, msg):
        self.extended = msg
        self.seen['extended'] = self.now()

    def _pose(self, msg):
        self.pose = msg
        self.seen['pose'] = self.now()
        if (self.extended is not None and self.state is not None
                and not self.state.armed
                and self.extended.landed_state == ExtendedState.LANDED_STATE_ON_GROUND
                and math.isfinite(msg.pose.position.z)):
            self.ground_z = msg.pose.position.z

    def _phase(self, msg):
        self.phase = msg.data
        self.seen['phase'] = self.now()

    def _velocity(self, msg):
        self.velocity = msg.twist
        self.seen['velocity'] = self.now()

    def flight_rejection_reason(self, header):
        now = self.now()
        age = now - stamp_seconds(header)
        if not math.isfinite(age) or age < -.1 or age > self.max_capture_age_s:
            return 'stale or future RGB timestamp'
        if not self.require_airborne_capture:
            return None
        # Heartbeat is ~1 Hz simulated; ExtendedState and pose must also be live.
        if any(key not in self.seen or now-self.seen[key] > 3.0
               for key in ('state', 'extended', 'pose', 'phase')):
            return 'flight state unavailable or stale'
        if not self.state.connected or not self.state.armed:
            return 'vehicle disconnected or disarmed'
        if self.extended.landed_state != ExtendedState.LANDED_STATE_IN_AIR:
            return 'vehicle is on ground, taking off or landing'
        if self.phase not in ('COVERAGE_ACTIVE', 'REVISIT_ACTIVE'):
            return f'not in active coverage ({self.phase})'
        position = self.pose.pose.position
        if not all(math.isfinite(value) for value in (position.x, position.y, position.z)):
            return 'non-finite vehicle position'
        if self.ground_z is None or position.z-self.ground_z < self.minimum_inspection_height_m:
            return 'inspection height above measured ground is insufficient'
        if self.require_stable_capture:
            if self.velocity is None or now-self.seen.get('velocity', -math.inf) > 2.:
                return 'velocity unavailable or stale'
            for vector, limit in ((self.velocity.linear, self.max_capture_speed),
                                  (self.velocity.angular, self.max_capture_angular_speed)):
                values = (vector.x, vector.y, vector.z)
                if not all(math.isfinite(v) for v in values) or math.sqrt(sum(v*v for v in values)) > limit:
                    return 'camera moving or rotating'
        return None

    def rgbd_rejection_reason(self, rgb_msg, depth_msg, bridge):
        if depth_msg is None:
            return 'missing depth', None
        if abs(stamp_seconds(rgb_msg.header)-stamp_seconds(depth_msg.header)) > self.max_capture_depth_skew_s+1e-6:
            return 'RGB and depth timestamps do not match', None
        try:
            rgb = bridge.imgmsg_to_cv2(rgb_msg, desired_encoding='bgr8')
            depth = bridge.imgmsg_to_cv2(depth_msg, desired_encoding='passthrough')
            if depth_msg.encoding == '16UC1':
                depth = depth.astype(np.float32) / 1000.0
            elif depth_msg.encoding != '32FC1':
                return 'unsupported depth encoding', None
            reason = image_rejection_reason(rgb, depth,
                max_extreme_ratio=self.max_extreme_pixel_ratio,
                min_depth_fraction=self.min_valid_depth_fraction,
                min_depth_m=self.min_valid_depth_m, max_depth_m=self.max_valid_depth_m,
                min_wall_distance=self.min_wall_distance, max_uniform_fraction=self.max_uniform_fraction,
                min_sharpness=self.min_sharpness)
            return reason, rgb
        except (CvBridgeError, ValueError, TypeError, RuntimeError) as exc:
            return f'invalid RGB-D encoding: {exc}', None
