#!/usr/bin/env python3
"""Forward Gazebo's native clock on an isolated, latest-sample ROS channel.

The camera bridge also handles a 22 MB depth cloud. Keeping /clock in that
parameter_bridge let sensor-copy work delay clock delivery by seconds. This
process subscribes only to the native Gazebo clock and copies its simulation
timestamp verbatim; wall/receipt time is diagnostic only.
"""
import argparse
import time

import rclpy
from rclpy.node import Node
from rclpy.qos import (DurabilityPolicy, HistoryPolicy, QoSProfile,
                       ReliabilityPolicy)
from rosgraph_msgs.msg import Clock
from gz.transport13 import Node as GzNode
from gz.msgs10.clock_pb2 import Clock as GzClock


def ros_clock_from_gazebo(message):
    """Copy Gazebo's simulation clock, never receipt or publication time."""
    result = Clock()
    result.clock.sec = int(message.sim.sec)
    result.clock.nanosec = int(message.sim.nsec)
    return result


class GazeboClockBridge(Node):
    def __init__(self, topic):
        super().__init__('gazebo_native_clock_bridge')
        qos = QoSProfile(history=HistoryPolicy.KEEP_LAST, depth=1,
                         reliability=ReliabilityPolicy.BEST_EFFORT,
                         durability=DurabilityPolicy.VOLATILE)
        self.pub = self.create_publisher(Clock, '/clock', qos)
        self.gz = GzNode()
        self.count = 0
        self.previous_monotonic_ns = None
        self.previous_sim_ns = None
        if not self.gz.subscribe(GzClock, topic, self.receive):
            raise RuntimeError('Cannot subscribe to Gazebo clock '+topic)
        self.get_logger().info(f'Clock bridge ready: {topic} -> /clock (latest-only, best-effort)')

    def receive(self, message):
        received_ns = time.monotonic_ns()
        sim_ns = int(message.sim.sec)*1_000_000_000+int(message.sim.nsec)
        ros_message = ros_clock_from_gazebo(message)
        self.pub.publish(ros_message)
        published_ns = time.monotonic_ns()
        self.count += 1
        if self.count % 250 == 0:
            wall_gap = (None if self.previous_monotonic_ns is None else
                        (received_ns-self.previous_monotonic_ns)/1e9)
            sim_gap = (None if self.previous_sim_ns is None else
                       (sim_ns-self.previous_sim_ns)/1e9)
            self.get_logger().info(
                'Clock timing: gazebo_sim=%.6f receipt_monotonic=%.6f publish_monotonic=%.6f '
                'publish_delay_ms=%.3f window_sim_s=%s window_wall_s=%s' %
                (sim_ns/1e9, received_ns/1e9, published_ns/1e9,
                 (published_ns-received_ns)/1e6,
                 'n/a' if sim_gap is None else f'{sim_gap:.3f}',
                 'n/a' if wall_gap is None else f'{wall_gap:.3f}'))
        self.previous_monotonic_ns = received_ns
        self.previous_sim_ns = sim_ns


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--topic', required=True)
    args = parser.parse_args()
    rclpy.init()
    node = GazeboClockBridge(args.topic)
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
