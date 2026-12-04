#!/usr/bin/env python3
"""Filter defect hypotheses and generate capture-time, depth-grounded revisit poses.

Optical coordinates are converted to Gazebo sensor FLU, then transformed into
odom through the full camera TF at exposure time. Invalid geometry is rejected.
"""

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import Image, CameraInfo
from std_msgs.msg import String
from tf2_ros import Buffer, TransformListener, TransformException
from rclpy.time import Time
from rclpy.duration import Duration
from collections import deque
from uas_earthen_inspection.detection_utils import get_detection_score, get_detection_class
from vision_msgs.msg import Detection2DArray
from geometry_msgs.msg import PoseArray, Pose
from cv_bridge import CvBridge, CvBridgeError
import numpy as np
import math


from uas_earthen_inspection.managed_inspection import ManagedInspection


class RevisitWaypointGenerator(ManagedInspection, Node):
    """
    ROS2 Node for dynamic, confidence-triggered 3D revisit waypoint generation.
    """

    def __init__(self):
        super().__init__('revisit_waypoint_generator')

        # Declare parameters
        self.declare_parameter('flight_strategy', 'revisit') # Options: single_pass | revisit
        self.declare_parameter('detections_topic', '/inspection/detections')
        self.declare_parameter('camera_depth_topic', '/camera/depth/image_raw')
        self.declare_parameter('captured_depth_topic', '/inspection/captured_depth')
        self.declare_parameter('revisit_waypoints_topic', '/planner/revisit_waypoints')
        
        self.declare_parameter('confidence_threshold', 0.50)
        self.declare_parameter('max_bbox_area_ratio', 0.85)
        self.declare_parameter('max_depth_age_s', 0.15)
        self.declare_parameter('min_revisit_altitude', 1.0)
        self.declare_parameter('max_revisit_altitude', 7.0)
        self.declare_parameter('max_revisit_coordinate', 30.0)

        # Ambiguity threshold band
        self.declare_parameter('confidence_ambiguity_min', 0.5)
        self.declare_parameter('confidence_ambiguity_max', 1.0)

        # Standoff distance parameters (D_revisit = max(D_min, D_base - k * (1 - C)))
        self.declare_parameter('d_base', 3.0)      # Nominal flight standoff distance in meters
        self.declare_parameter('d_min', 1.0)       # Minimum safe standoff clearance in meters
        self.declare_parameter('k_standoff', 2.0)  # Uncertainty scaling coefficient

        # Camera Intrinsic Matrix Parameters (K)
        self.declare_parameter('fx', 525.0)
        self.declare_parameter('fy', 525.0)
        self.declare_parameter('cx', 320.0)
        self.declare_parameter('cy', 240.0)

        # Retrieve parameters
        self.strategy = self.get_parameter('flight_strategy').value
        self.det_topic = self.get_parameter('detections_topic').value
        self.depth_topic = self.get_parameter('camera_depth_topic').value
        self.captured_depth_topic = self.get_parameter('captured_depth_topic').value
        self.revisit_topic = self.get_parameter('revisit_waypoints_topic').value

        self.confidence_threshold = float(self.get_parameter('confidence_threshold').value)
        self.max_bbox_area_ratio = float(self.get_parameter('max_bbox_area_ratio').value)
        if not 0 <= self.confidence_threshold <= 1 or not 0 < self.max_bbox_area_ratio <= 1:
            raise ValueError('Invalid detection filter thresholds')
        self.depth_frames = deque(maxlen=30)
        self.camera_info = None
        self.tf_buffer = Buffer(cache_time=Duration(seconds=60.0))
        self.tf_listener = TransformListener(self.tf_buffer, self)
        self.processed_pub = self.create_publisher(String, '/inspection/processed_stamp', 10)
        self.create_subscription(CameraInfo, '/camera/color/camera_info', self._info_cb, qos_profile=10)
        self.c_min = self.get_parameter('confidence_ambiguity_min').value
        self.c_max = self.get_parameter('confidence_ambiguity_max').value
        self.d_base = self.get_parameter('d_base').value
        self.d_min = self.get_parameter('d_min').value
        self.k = self.get_parameter('k_standoff').value

        self.fx = self.get_parameter('fx').value
        self.fy = self.get_parameter('fy').value
        self.cx = self.get_parameter('cx').value
        self.cy = self.get_parameter('cy').value

        self.bridge = CvBridge()
        self.latest_captured_depth_msg = None  # depth frozen at the waypoint capture moment

        # QoS for MAVROS topics (Best Effort)
        qos_be = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)

        # Subscriptions
        self.sub_detections = self.create_subscription(
            Detection2DArray, self.det_topic, self.detections_callback, 10
        )
        # Capture-time depth published by per_waypoint_capture_node; preferred over
        # the live stream because VLM inference delays detection by seconds while
        # the vehicle keeps moving
        self.sub_captured_depth = self.create_subscription(
            Image, self.captured_depth_topic, self.captured_depth_callback, 10
        )
        # Publisher for revisit waypoints to A* planner
        self.pub_revisit_path = self.create_publisher(
            PoseArray, self.revisit_topic, 10
        )

        self.pairs_pub = self.create_publisher(PoseArray, '/planner/revisit_inspection_pairs', 10)

        self.get_logger().info(
            f"RevisitWaypointGenerator operational.\n"
            f"  Strategy Mode: [{self.strategy.upper()}]\n"
            f"  Ambiguity Band: [{self.c_min:.2f}, {self.c_max:.2f}]\n"
            f"  Revisit Topic: {self.revisit_topic}"
        )

        self._init_managed()

    def captured_depth_callback(self, msg: Image):
        """Caches the depth frame frozen at the waypoint capture moment."""
        self.latest_captured_depth_msg = msg
        self.depth_frames.append(msg)

    def _info_cb(self, msg):
        if msg.k[0] > 0 and msg.k[4] > 0:
            self.camera_info = msg
            self.fx, self.fy, self.cx, self.cy = msg.k[0], msg.k[4], msg.k[2], msg.k[5]

    @staticmethod
    def _stamp_ns(header):
        return header.stamp.sec * 1000000000 + header.stamp.nanosec

    def _sample_depth_at(self, u, v, header):
        # Never invent a range or use a later image to locate an earlier defect.
        stamp = self._stamp_ns(header)
        if not self.depth_frames:
            return None
        msg = min(self.depth_frames, key=lambda m: abs(self._stamp_ns(m.header) - stamp))
        age = abs(self._stamp_ns(msg.header) - stamp) / 1e9
        if age > float(self.get_parameter('max_depth_age_s').value):
            return None
        try:
            image = self.bridge.imgmsg_to_cv2(msg, desired_encoding='passthrough')
            if msg.encoding not in ('16UC1', '32FC1'):
                return None
            if self.camera_info is not None and image.shape != (self.camera_info.height, self.camera_info.width):
                return None
            if not (0 <= u < image.shape[1] and 0 <= v < image.shape[0]):
                return None
            patch = image[max(0, int(v)-2):int(v)+3, max(0, int(u)-2):int(u)+3]
            values = patch[np.isfinite(patch) & (patch > 0)]
            if not values.size:
                return None
            depth = float(np.median(values))
            return depth / 1000.0 if msg.encoding == '16UC1' else depth
        except (CvBridgeError, ValueError, IndexError) as exc:
            self.get_logger().warning(f'[REVISIT] Invalid depth: {exc}')
            return None

    def camera_to_map_frame(self, x_cam, y_cam, z_cam, header):
        # The image TF frame is OPTICAL (x right, y down, z forward), like the
        # image coordinates: rotate the optical vector as is. Converting it to
        # FLU first misplaced defects by a median 9.5 m (29 Nov 2026). Look up
        # the complete pose at exposure time; a live MAVROS pose is not equivalent.
        try:
            transform = self.tf_buffer.lookup_transform('odom', header.frame_id, Time.from_msg(header.stamp))
        except TransformException as exc:
            self.get_logger().warning(f'[REVISIT] Missing capture-time TF: {exc}')
            return None
        q = transform.transform.rotation
        quat = np.array([q.x, q.y, q.z], dtype=float)
        vector = np.array([x_cam, y_cam, z_cam], dtype=float)
        rotated = vector + 2 * np.cross(quat, np.cross(quat, vector) + q.w * vector)
        t = transform.transform.translation
        origin = np.array([t.x, t.y, t.z])
        return origin + rotated, origin

    def unproject_2d_to_3d(self, u: float, v: float, depth: float):
        """
        Unprojects 2D image coordinate (u, v) with depth Z into 3D camera coordinate frame (X, Y, Z).
        Formula:
            X = (u - cx) * Z / fx
            Y = (v - cy) * Z / fy
            Z = depth
        """
        x = (u - self.cx) * depth / self.fx
        y = (v - self.cy) * depth / self.fy
        z = depth
        return x, y, z

    def compute_revisit_standoff(self, confidence: float) -> float:
        """
        Computes dynamic revisit standoff distance:
            D_revisit = max(D_min, D_base - k * (1 - C))
        """
        d_revisit = self.d_base - self.k * (1.0 - confidence)
        return max(self.d_min, d_revisit)

    def detections_callback(self, msg: Detection2DArray):
        if getattr(self, 'managed', False):
            self._managed_detections(msg)
            return
        # Acknowledge even rejected/empty results so mission completion waits
        # for the final inference instead of racing the last coverage waypoint.
        try:
            self._process_detections(msg)
        finally:
            self.processed_pub.publish(String(data=str(self._stamp_ns(msg.header))))

    def _process_detections(self, msg):
        if self.strategy != 'revisit':
            return
        revisit_poses = PoseArray()
        revisit_poses.header.stamp = msg.header.stamp
        revisit_poses.header.frame_id = 'odom'
        inspection_pairs = PoseArray()
        inspection_pairs.header = revisit_poses.header
        for det in msg.detections:
            valid = [(get_detection_score(r), get_detection_class(r)) for r in det.results]
            valid = [(score, cls) for score, cls in valid if score is not None]
            if not valid:
                self.get_logger().warning('[REVISIT] Rejected: missing or invalid confidence')
                continue
            conf, class_name = max(valid)
            self.get_logger().info(f'[DETECTION] class={class_name} confidence={conf:.2f}')
            if conf < self.confidence_threshold:
                self.get_logger().info(f'[REVISIT] Rejected: confidence {conf:.2f} < {self.confidence_threshold:.2f}')
                continue
            if self.camera_info is None:
                self.get_logger().warning('[REVISIT] Rejected: camera calibration unavailable')
                continue
            center = getattr(det.bbox.center, 'position', det.bbox.center)
            u, v = center.x, center.y
            w, h = det.bbox.size_x, det.bbox.size_y
            iw, ih = self.camera_info.width, self.camera_info.height
            if (not all(math.isfinite(x) for x in (u, v, w, h)) or w <= 0 or h <= 0
                    or not 0 <= u < iw or not 0 <= v < ih
                    or w > iw or h > ih or w*h/(iw*ih) > self.max_bbox_area_ratio):
                self.get_logger().info('[REVISIT] Rejected: invalid or oversized bounding box')
                continue
            # Upper ambiguity limit remains configurable; default 1 accepts
            # all credible defects, including high-confidence YOLO detections.
            if not self.c_min <= conf <= self.c_max:
                self.get_logger().info('[REVISIT] Rejected: outside configured confidence band')
                continue
            depth = self._sample_depth_at(u, v, msg.header)
            if depth is None:
                self.get_logger().warning('[REVISIT] Rejected: no valid synchronized depth')
                continue
            result = self.camera_to_map_frame(*self.unproject_2d_to_3d(u, v, depth), msg.header)
            if result is None:
                continue
            target, origin = result
            direction = target[:2] - origin[:2]
            norm = float(np.linalg.norm(direction))
            if norm < 0.01:
                continue
            position = target.copy()
            position[:2] -= self.compute_revisit_standoff(conf) * direction / norm
            lo = float(self.get_parameter('min_revisit_altitude').value)
            hi = float(self.get_parameter('max_revisit_altitude').value)
            if not np.all(np.isfinite(position)) or not lo <= position[2] <= hi or max(abs(position[:2])) > float(self.get_parameter('max_revisit_coordinate').value):
                self.get_logger().warning('[REVISIT] Rejected: target outside flight envelope')
                continue
            pose = Pose()
            pose.position.x, pose.position.y, pose.position.z = map(float, position)
            yaw = math.atan2(target[1]-position[1], target[0]-position[0])
            pose.orientation.z, pose.orientation.w = math.sin(yaw/2), math.cos(yaw/2)
            revisit_poses.poses.append(pose)
            target_pose = Pose()
            target_pose.position.x, target_pose.position.y, target_pose.position.z = map(float, target)
            target_pose.orientation.w = 1.0
            inspection_pairs.poses.extend([pose, target_pose])
            self.get_logger().info(f'[REVISIT] Detection accepted class={class_name} confidence={conf:.2f}')
            self.get_logger().info(f'[REVISIT] Generated waypoint x={position[0]:.2f} y={position[1]:.2f} z={position[2]:.2f}')
        if revisit_poses.poses:
            self.pairs_pub.publish(inspection_pairs)
            self.pub_revisit_path.publish(revisit_poses)
            self.get_logger().info(f'[REVISIT] Published {len(revisit_poses.poses)} target(s) in odom')


def main(args=None):
    rclpy.init(args=args)
    node = RevisitWaypointGenerator()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info("Shutting down RevisitWaypointGenerator.")
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
