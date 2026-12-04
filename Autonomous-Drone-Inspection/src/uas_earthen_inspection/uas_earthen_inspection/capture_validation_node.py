#!/usr/bin/env python3
"""Capture validation node — replaces the onboard YOLO/VLM detection node (4 Dec. 2026).

The drone no longer runs defect inference. Photographs are analysed after the
flight by AppDrone (FastAPI + Groq vision). This node keeps the *capture*
contract the navigation relies on, without any model:

* pairs each captured RGB frame (``/inspection/captured_frame``) with its depth
  exposure (``/inspection/captured_depth``), within the configured skew;
* applies the unchanged ``InspectionFrameGate`` checks (flight state,
  freshness, RGB-D validity);
* publishes ``/inspection/inference_result`` — kept name for compatibility with
  the coordinator, rosbags and evidence tools — whose ``valid`` field now means
  "exposure valid for post-flight analysis";
* publishes an empty ``Detection2DArray`` on ``/inspection/detections`` so the
  coordinator acknowledges the capture (``processed``) and the follower moves on.

No detection means no onboard anomaly and therefore no in-flight revisit:
revisits are now proposed after the flight from validated AppDrone findings.
"""
import json
import time
from collections import deque

import numpy as np
import rclpy
from cv_bridge import CvBridge
from rclpy.clock import Clock, ClockType
from rclpy.node import Node
from sensor_msgs.msg import Image
from std_msgs.msg import String
from vision_msgs.msg import Detection2DArray

from uas_earthen_inspection.frame_validation import InspectionFrameGate, stamp_seconds


class CaptureValidationNode(Node):
    def __init__(self):
        super().__init__('capture_validation_node')
        self.declare_parameter('captured_frame_topic', '/inspection/captured_frame')
        self.declare_parameter('captured_depth_topic', '/inspection/captured_depth')
        self.declare_parameter('detections_topic', '/inspection/detections')
        self.declare_parameter('capture_pair_wait_s', 5.0)
        self.bridge = CvBridge()
        self.frame_gate = InspectionFrameGate(self)
        self.depth_frames = deque(maxlen=20)
        self.pending_frames = deque()
        self.frame_number = 0
        self.capture_pair_wait_s = float(self.get_parameter('capture_pair_wait_s').value)
        self.inference_result_pub = self.create_publisher(String, '/inspection/inference_result', 10)
        self.pub_detections = self.create_publisher(Detection2DArray, self.get_parameter('detections_topic').value, 10)
        self.create_subscription(Image, self.get_parameter('captured_depth_topic').value, self._captured_depth_callback, 10)
        self.create_subscription(Image, self.get_parameter('captured_frame_topic').value, self.frame_callback, 10)
        self.create_timer(.05, self._drain_pending_frames, clock=Clock(clock_type=ClockType.STEADY_TIME))
        self.get_logger().info('[CAPTURE] Capture validation ready (no onboard inference; analysis after the flight).')

    def frame_callback(self, msg: Image):
        reason = self.frame_gate.flight_rejection_reason(msg.header)
        if reason:
            self._reject(msg, reason)
            return
        self.pending_frames.append((msg, time.monotonic()))
        self._drain_pending_frames()

    def _captured_depth_callback(self, msg):
        self.depth_frames.append(msg)
        self._drain_pending_frames()

    def _drain_pending_frames(self):
        # DDS orders messages within a topic, not between RGB and depth: wait
        # for the matching exposure instead of using the previous depth.
        while self.pending_frames:
            msg, received = self.pending_frames[0]
            depth = min(self.depth_frames, key=lambda d: abs(stamp_seconds(d.header) - stamp_seconds(msg.header)),
                        default=None)
            matched = depth is not None and abs(stamp_seconds(depth.header) - stamp_seconds(msg.header)) <= \
                self.frame_gate.max_capture_depth_skew_s + 1e-6
            if not matched:
                if time.monotonic() - received < self.capture_pair_wait_s:
                    return
                self.pending_frames.popleft()
                self._reject(msg, 'matching depth timeout')
                continue
            self.pending_frames.popleft()
            self._process_frame(msg, depth)

    def _process_frame(self, msg, depth):
        reason, cv_img = self.frame_gate.rgbd_rejection_reason(msg, depth, self.bridge)
        if reason:
            self._reject(msg, reason)
            return
        self.frame_number += 1
        mean_depth = None
        try:
            values = self.bridge.imgmsg_to_cv2(depth, desired_encoding='passthrough').astype(float)
            if depth.encoding == '16UC1':
                values /= 1000.
            values = values[np.isfinite(values) & (values > 0)]
            mean_depth = round(float(np.mean(values)), 3) if values.size else None
        except (AttributeError, TypeError, ValueError):
            pass
        self.get_logger().info(f'[CAPTURE] frame={self.frame_number} stamp={stamp_seconds(msg.header):.6f} '
                               f'resolution={cv_img.shape[1]}x{cv_img.shape[0]} mean_depth={mean_depth} valid=true')
        self._publish(msg, True, '', frame_number=self.frame_number, mean_depth_m=mean_depth)

    def _reject(self, msg, reason):
        self.get_logger().warning(f'[CAPTURE REJECTED] {reason}')
        self._publish(msg, False, reason)

    def _publish(self, msg, valid, reason, **extra):
        self.inference_result_pub.publish(String(data=json.dumps(dict(
            stamp=msg.header.stamp.sec * 1000000000 + msg.header.stamp.nanosec, valid=valid, reason=reason,
            raw_boxes=0, after_confidence=0, onboard_inference=False, **extra))))
        empty = Detection2DArray()
        empty.header = msg.header
        self.pub_detections.publish(empty)


def main(args=None):
    rclpy.init(args=args)
    node = CaptureValidationNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
