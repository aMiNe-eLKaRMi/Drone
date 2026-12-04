#!/usr/bin/env python3
"""Explicit SITL test: inject labeled hypotheses using real synchronized RGB-D.

This does NOT run in normal missions and does NOT claim to be YOLO output.
Use during coverage to verify rejection + acceptance + actual revisit flight.
"""
import math
import time
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, DurabilityPolicy, qos_profile_sensor_data
from sensor_msgs.msg import Image
from geometry_msgs.msg import PoseStamped
from std_msgs.msg import String
from vision_msgs.msg import Detection2DArray, Detection2D, ObjectHypothesisWithPose


def main():
    rclpy.init()
    node = Node('explicit_sitl_revisit_test')
    data = {}
    def cache(key):
        return lambda msg: data.__setitem__(key, msg)
    node.create_subscription(Image, '/camera/color/image_raw', cache('rgb'), qos_profile_sensor_data)
    node.create_subscription(Image, '/camera/depth/image_raw', cache('depth'), qos_profile_sensor_data)
    node.create_subscription(PoseStamped, '/uas1/local_position/pose', cache('pose'), qos_profile_sensor_data)
    node.create_subscription(String, '/path_follower/status', cache('status'), QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
    depth_pub = node.create_publisher(Image, '/inspection/captured_depth', 10)
    detections_pub = node.create_publisher(Detection2DArray, '/inspection/detections', 10)
    deadline = time.monotonic()+240
    try:
        while time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=.1)
            if not all(key in data for key in ('rgb', 'depth', 'pose', 'status')):
                continue
            p, q = data['pose'].pose.position, data['pose'].pose.orientation
            yaw = math.atan2(2*(q.w*q.z+q.x*q.y), 1-2*(q.y*q.y+q.z*q.z))
            if data['status'].data != 'COVERAGE_ACTIVE' or p.y < 8.8 or p.z < 1.8 or abs(yaw-math.pi/2) > .1:
                continue
            rgb, depth = data['rgb'], data['depth']
            stamp = lambda msg: msg.header.stamp.sec+msg.header.stamp.nanosec/1e9
            if abs(stamp(rgb)-stamp(depth)) > .1:
                continue
            # Three separate confidence/geometry cases, visibly synthetic labels.
            depth_pub.publish(depth)
            for _ in range(10):
                rclpy.spin_once(node, timeout_sec=.02)
            msg = Detection2DArray()
            msg.header = rgb.header
            for label, score, width, height in [('TEST_LOW', .25, 80., 80.), ('TEST_OVERSIZED', .73, 639., 473.), ('TEST_ACCEPTED', .73, 80., 80.)]:
                det = Detection2D()
                det.header = rgb.header
                det.bbox.center.position.x, det.bbox.center.position.y = 320., 240.
                det.bbox.size_x, det.bbox.size_y = width, height
                result = ObjectHypothesisWithPose()
                result.hypothesis.class_id, result.hypothesis.score = label, score
                det.results.append(result)
                msg.detections.append(det)
                print(f'[SITL TEST INJECTION] class={label} confidence={score} pose=({p.x:.2f},{p.y:.2f},{p.z:.2f})', flush=True)
            detections_pub.publish(msg)
            for _ in range(20):
                rclpy.spin_once(node, timeout_sec=.05)
            return
        raise SystemExit('No suitable facade-facing coverage capture before timeout')
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
