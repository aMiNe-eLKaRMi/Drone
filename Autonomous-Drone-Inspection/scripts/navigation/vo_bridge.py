#!/usr/bin/env python3
"""RTAB-Map visual velocity -> PX4 EKF2 (MAVLink ODOMETRY), experimental profile.

/vo/odom (rtabmap_odom rgbd_odometry) -> /uas1/mavlink_sink (MAVROS router -> PX4).
Never reads Gazebo ground truth. Only the body velocity is fused
(EKF2_EV_CTRL=4): see mavlink_odometry.py and vo_velocity.py. Statistics every
5 s in the log and in `stats_path` (JSON lines).
"""
import json
import time

import rclpy
from mavros_msgs.msg import Mavlink
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data

from mavlink_odometry import frame, payload
from vo_velocity import VelocityGate


class VoBridge(Node):
    def __init__(self):
        super().__init__('vo_bridge')
        self.declare_parameter('stats_path', '')
        self.gate = VelocityGate()
        self.seq = 0
        self.latencies, self.accepted, self.received = [], 0, 0
        self.window_start = time.monotonic()
        self.pub = self.create_publisher(Mavlink, '/uas1/mavlink_sink', qos_profile_sensor_data)
        self.create_subscription(Odometry, '/vo/odom', self.on_vo, qos_profile_sensor_data)
        self.create_timer(5.0, self.report)
        self.get_logger().info('[VO_BRIDGE] ready: /vo/odom velocity -> PX4 ODOMETRY (no ground truth)')

    def now_s(self):
        return self.get_clock().now().nanoseconds * 1e-9

    def on_vo(self, msg):
        self.received += 1
        stamp, now = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9, self.now_s()
        linear = msg.twist.twist.linear
        velocity = (linear.x, linear.y, linear.z)
        variance = self.gate.offer(stamp, now, velocity, msg.pose.covariance[0], msg.twist.covariance[0])
        if variance is None:
            return
        self.seq = (self.seq + 1) % 256
        fields = frame(payload(round(stamp * 1e6), velocity, variance, 0), self.seq)
        out = Mavlink(**fields)
        out.header.stamp = msg.header.stamp
        self.pub.publish(out)
        self.latencies.append(now - stamp)
        self.accepted += 1

    def report(self):
        elapsed = max(1e-6, time.monotonic() - self.window_start)
        lat = sorted(self.latencies)
        row = dict(event='vo_bridge_window', input_hz=round(self.received / elapsed, 2),
                   rate_hz=round(self.accepted / elapsed, 2),
                   latency_ms_median=round(1000 * lat[len(lat) // 2], 1) if lat else None,
                   latency_ms_max=round(1000 * lat[-1], 1) if lat else None,
                   sink_subscribers=self.pub.get_subscription_count(),
                   counts=dict(self.gate.counts), sim_time_s=round(self.now_s(), 3))
        self.get_logger().info('[VO_BRIDGE] ' + json.dumps(row))
        path = self.get_parameter('stats_path').value
        if path:
            with open(path, 'a') as handle:
                handle.write(json.dumps(row) + '\n')
        self.latencies, self.accepted, self.received = [], 0, 0
        self.window_start = time.monotonic()


def main():
    rclpy.init()
    node = VoBridge()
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
