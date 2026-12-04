#!/usr/bin/env python3
"""
per_waypoint_capture_node.py
Decoupled Camera Capture Node for Earthen Heritage UAV Inspection.

Author: Autonomous UAV Inspection Team
Description:
    Subscribes to the continuous UAV camera topic, but only processes, freezes,
    and publishes a frame when triggered by the drone reaching a designated coverage waypoint.
    This implements a decoupled logging strategy, eliminating motion blur and reducing
    redundant video stream compute overhead.
"""

import rclpy
from rclpy.time import Time
from tf2_ros import Buffer, TransformListener, TransformException
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
from sensor_msgs.msg import Image
from std_msgs.msg import String, Int32
from cv_bridge import CvBridge, CvBridgeError
import cv2
import numpy as np
from uas_earthen_inspection.frame_validation import InspectionFrameGate
import os
import json
import time
from collections import deque
from datetime import datetime


class PerWaypointCaptureNode(Node):
    """
    ROS2 Node for decoupled camera frame capture upon waypoint arrival.
    """

    def __init__(self):
        super().__init__('per_waypoint_capture_node')

        # Declare parameters
        self.declare_parameter('camera_rgb_topic', '/camera/color/image_raw')
        self.declare_parameter('camera_depth_topic', '/camera/depth/image_raw')
        self.declare_parameter('waypoint_reached_topic', '/uav/waypoint_reached')
        self.declare_parameter('captured_frame_topic', '/inspection/captured_frame')
        self.declare_parameter('captured_depth_topic', '/inspection/captured_depth')
        self.declare_parameter('save_captured_frames', True)
        self.declare_parameter('output_dir', 'results/raw_logs/captured_frames')

        # Retrieve parameters
        self.rgb_topic = self.get_parameter('camera_rgb_topic').value
        self.depth_topic = self.get_parameter('camera_depth_topic').value
        self.trigger_topic = self.get_parameter('waypoint_reached_topic').value
        self.out_frame_topic = self.get_parameter('captured_frame_topic').value
        self.out_depth_topic = self.get_parameter('captured_depth_topic').value
        self.save_frames = self.get_parameter('save_captured_frames').value
        self.output_dir = resolve_project_path(self.get_parameter('output_dir').value)

        # Initialize CV Bridge & State Variables
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)
        self.bridge = CvBridge()
        self.frame_gate = InspectionFrameGate(self)
        self.latest_rgb_msg = None
        self.latest_depth_msg = None
        self.pending_request = None
        self.depth_buffer = deque(maxlen=30)
        self.context_pub = self.create_publisher(String, '/inspection/frame_context', 10)
        self.capture_result_pub = self.create_publisher(String, '/inspection/capture_result', 10)
        self.create_subscription(String, '/inspection/capture_request', self.request_callback, 10)
        self.create_timer(.1, self._try_request)
        self.capture_pending = False
        self.current_waypoint_id = 0

        if self.save_frames:
            try:
                os.makedirs(self.output_dir, exist_ok=True)
            except OSError as e:
                # Read-only mounts must degrade to publish-only mode, not crash the node
                self.get_logger().error(
                    f"Cannot create output dir '{self.output_dir}' ({e}). "
                    "Disabling frame saving; captured frames are still published."
                )
                self.save_frames = False

        # Subscribers
        camera_qos = QoSProfile(history=HistoryPolicy.KEEP_LAST, depth=1,
                                reliability=ReliabilityPolicy.RELIABLE)
        self.sub_rgb = self.create_subscription(
            Image, self.rgb_topic, self.rgb_callback, camera_qos
        )
        self.sub_depth = self.create_subscription(
            Image, self.depth_topic, self.depth_callback, camera_qos
        )
        self.sub_trigger = self.create_subscription(
            Int32, self.trigger_topic, self.waypoint_reached_callback, 10
        )

        # Publisher for decoupled captured RGB frame
        self.pub_captured_frame = self.create_publisher(Image, self.out_frame_topic, 10)
        # Capture-time depth, paired with the RGB frame so downstream unprojection
        # uses geometry from the waypoint moment, not the live (later) stream
        self.pub_captured_depth = self.create_publisher(Image, self.out_depth_topic, 10)

        self.get_logger().info(
            f"PerWaypointCaptureNode initialized.\n"
            f"  Subscribed RGB: {self.rgb_topic}\n"
            f"  Subscribed Depth: {self.depth_topic}\n"
            f"  Subscribed Trigger: {self.trigger_topic}\n"
            f"  Publishing Captured Frame: {self.out_frame_topic}\n"
            f"  Publishing Captured Depth: {self.out_depth_topic}"
        )

    def rgb_callback(self, msg: Image):
        """Cache latest incoming continuous RGB frame."""
        self.latest_rgb_msg = msg

    def depth_callback(self, msg: Image):
        """Cache latest incoming depth frame."""
        self.latest_depth_msg = msg
        self.depth_buffer.append(msg)

    def waypoint_reached_callback(self, msg: Int32):
        """
        Triggered when UAV navigation stack signals arrival at a coverage waypoint.
        Captures the cached frame, logs metadata, and forwards frame to detection node.
        """
        self.current_waypoint_id = msg.data
        self.get_logger().info(
            f"[TRIGGER RECEIVED] Waypoint {self.current_waypoint_id} reached. Capturing frame..."
        )

        if self.latest_rgb_msg is None:
            self.get_logger().warn("Trigger received, but no RGB frame received yet!")
            return

        reason = self.frame_gate.flight_rejection_reason(self.latest_rgb_msg.header)
        if reason is None:
            reason, _ = self.frame_gate.rgbd_rejection_reason(
                self.latest_rgb_msg, self.latest_depth_msg, self.bridge)
        if reason:
            self.get_logger().warning(f'[FRAME REJECTED] waypoint={self.current_waypoint_id}: {reason}')
            return
        self.pub_captured_depth.publish(self.latest_depth_msg)
        self.get_logger().info(f'[FRAME ACCEPTED] waypoint={self.current_waypoint_id}: airborne, fresh RGB-D')

        # Queue depth before inference to minimize cross-topic ordering races.
        self.pub_captured_frame.publish(self.latest_rgb_msg)

        # Optionally save frame to disk
        if self.save_frames:
            try:
                cv_img = self.bridge.imgmsg_to_cv2(self.latest_rgb_msg, desired_encoding='bgr8')
                timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
                filename = f"waypoint_{self.current_waypoint_id:03d}_{timestamp_str}.png"
                filepath = os.path.join(self.output_dir, filename)
                if not cv2.imwrite(filepath, cv_img):
                    self.get_logger().error(f"cv2.imwrite failed for {filepath}")
                else:
                    self.get_logger().info(f"Saved captured waypoint frame to {filepath}")
            except CvBridgeError as e:
                self.get_logger().error(f"CvBridge Conversion Failure: {str(e)}")

    def request_callback(self, msg):
        request = json.loads(msg.data)
        if self.pending_request and self.pending_request[0]['request_id'] != request['request_id']:
            self.get_logger().error('[VISION] Concurrent capture request rejected')
            return
        request = dict(request, requested_stamp=self.get_clock().now().nanoseconds)
        self.pending_request = (request, time.monotonic())
        self._try_request()

    def _try_request(self):
        if self.pending_request is None:
            return
        request, started = self.pending_request
        rgb = self.latest_rgb_msg
        reason = 'no fresh RGB-D'
        depth = None
        if rgb is not None:
            ns = lambda m: m.header.stamp.sec*1000000000+m.header.stamp.nanosec
            depth = min(self.depth_buffer, key=lambda d: abs(ns(d)-ns(rgb)), default=None)
            reason = ('waiting for a new exposure after capture request'
                      if ns(rgb) <= request['requested_stamp']
                      else self.frame_gate.flight_rejection_reason(rgb.header))
            if reason is None:
                reason, image = self.frame_gate.rgbd_rejection_reason(rgb, depth, self.bridge)
        if reason and time.monotonic()-started < 3.:
            return
        self.pending_request = None
        response = dict(request, accepted=not bool(reason), reason=reason or '')
        diagnostics = dict(request_id=request['request_id'],valid_for_detection=not bool(reason),reason=reason,
            resolution=[rgb.width,rgb.height] if rgb is not None else None)
        try:
            d = self.bridge.imgmsg_to_cv2(depth,desired_encoding='passthrough').astype(float)
            if depth.encoding == '16UC1':
                d /= 1000.
            valid_depth = d[np.isfinite(d) & (d > 0)]
            diagnostics['mean_depth'] = float(np.mean(valid_depth)) if valid_depth.size else None
            diagnostics['depth_p10'] = float(np.percentile(valid_depth,10)) if valid_depth.size else None
        except (AttributeError,ValueError,TypeError,CvBridgeError):
            diagnostics['mean_depth'] = None
        self.get_logger().info('[VISION] '+json.dumps(diagnostics))
        if reason:
            if self.save_frames and rgb is not None:
                folder = os.path.join(self.output_dir,'rejected')
                os.makedirs(folder,exist_ok=True)
                try:
                    bad_image = self.bridge.imgmsg_to_cv2(rgb,desired_encoding='bgr8')
                    cv2.imwrite(os.path.join(folder,request['request_id']+'.jpg'),bad_image)
                    with open(os.path.join(folder,request['request_id']+'.json'),'w') as stream:
                        json.dump(diagnostics,stream,indent=2)
                except (ValueError,TypeError,CvBridgeError) as exc:
                    self.get_logger().warning(f'[VISION] Cannot save rejected exposure: {exc}')
            self.get_logger().warning(f'[VISION] Frame rejected: {reason}')
            self.capture_result_pub.publish(String(data=json.dumps(response)))
            return
        response['stamp'] = rgb.header.stamp.sec*1000000000+rgb.header.stamp.nanosec
        response['camera_pose'] = None
        response['camera_pose_status'] = 'tf_unavailable'
        response['camera_frame'] = rgb.header.frame_id
        try:
            pose = self.tf_buffer.lookup_transform('odom', rgb.header.frame_id, Time.from_msg(rgb.header.stamp))
            t, q = pose.transform.translation, pose.transform.rotation
            response['camera_pose'] = dict(frame_id='odom', stamp_ns=response['stamp'],
                position=[t.x, t.y, t.z], orientation_xyzw=[q.x, q.y, q.z, q.w])
            response['camera_pose_status'] = 'exposure_tf'
        except TransformException:
            pass
        if self.save_frames:
            name = os.path.join(self.output_dir, request['request_id']+'.jpg')
            if not cv2.imwrite(name, image):
                raise OSError(f'Cannot save capture {name}')
            import hashlib
            with open(name,'rb') as captured:
                response['image_sha256'] = hashlib.sha256(captured.read()).hexdigest()
            with open(os.path.splitext(name)[0]+'.json', 'w') as stream:
                json.dump(response, stream, ensure_ascii=False, indent=2)
        # Acknowledgement follows durable exposure evidence, including empty YOLO results.
        self.context_pub.publish(String(data=json.dumps(response)))
        self.capture_result_pub.publish(String(data=json.dumps(response)))
        self.pub_captured_depth.publish(depth)
        self.pub_captured_frame.publish(rgb)
        self.get_logger().info(f'[VISION] Capture accepted: {request["request_id"]} phase={request["phase"]}')

    # Implementation logic extension points:
    # 1. Synchronize RGB and Depth image timestamps using message_filters.TimeSynchronizer.
    # 2. Add UAV pose extraction from TF2/vehicle_pose topic at capture moment.


def resolve_project_path(value: str) -> str:
    """Resolve repository-relative paths when launched from an installed ROS workspace."""
    if os.path.isabs(value):
        return value
    root = os.environ.get('UAS_INSPECTION_ROOT', os.getcwd())
    return os.path.join(root, value)


def main(args=None):
    rclpy.init(args=args)
    node = PerWaypointCaptureNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info("Shutting down PerWaypointCaptureNode.")
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
