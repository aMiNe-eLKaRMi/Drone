#!/usr/bin/env python3
"""Record ROS depth-image acquisition and delivery timing without decoding pixels."""
import argparse
import json
import os
import signal
import time
from datetime import datetime, timezone
from pathlib import Path

import rclpy
from rclpy.node import Node
from rclpy.parameter import Parameter
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import Image


def stamp_seconds(stamp):
    return float(stamp.sec) + float(stamp.nanosec) * 1e-9


class Capture(Node):
    def __init__(self, output, topic, duration):
        super().__init__('ros_depth_image_chain_capture',
                         parameter_overrides=[Parameter('use_sim_time', value=True)])
        self.stream = output.open('a', encoding='utf-8', buffering=1)
        self.topic = topic
        self.duration = duration
        self.started = time.monotonic()
        self.last_clock = self.last_clock_mono = None
        self.last_stamp = self.last_receipt = None
        clock_qos = QoSProfile(history=HistoryPolicy.KEEP_LAST, depth=1,
                               reliability=ReliabilityPolicy.BEST_EFFORT)
        image_qos = QoSProfile(history=HistoryPolicy.KEEP_LAST, depth=1,
                               reliability=ReliabilityPolicy.RELIABLE)
        self.create_subscription(Clock, '/clock', self.on_clock, clock_qos)
        self.create_subscription(Image, topic, self.on_image, image_qos)
        self.create_timer(1.0, self.on_timer)
        self.write({'event': 'capture_started', 'topic': topic, 'duration_s': duration,
                    'ros_domain_id': os.environ.get('ROS_DOMAIN_ID'),
                    'use_sim_time': True,
                    'image_qos': 'reliable/keep_last/1',
                    'clock_qos': 'best_effort/keep_last/1'})

    def write(self, row):
        wall_ns = time.time_ns()
        row.update(time_utc=datetime.fromtimestamp(wall_ns/1e9, timezone.utc).isoformat(),
                   wall_ns=wall_ns, monotonic_ns=time.monotonic_ns())
        self.stream.write(json.dumps(row, separators=(',', ':'), allow_nan=False)+'\n')

    def on_clock(self, msg):
        self.last_clock = stamp_seconds(msg.clock)
        self.last_clock_mono = time.monotonic()

    def on_image(self, msg):
        receipt = time.monotonic()
        stamp = stamp_seconds(msg.header.stamp)
        sim_now = self.get_clock().now().nanoseconds*1e-9
        self.write({'event': 'ros_depth_image_callback', 'topic': self.topic,
                    'acquisition_stamp_s': stamp, 'sim_clock_s': sim_now,
                    'clock_topic_last_s': self.last_clock,
                    'clock_topic_age_wall_s': None if self.last_clock_mono is None else receipt-self.last_clock_mono,
                    'acquisition_age_s': sim_now-stamp,
                    'callback_gap_wall_s': None if self.last_receipt is None else receipt-self.last_receipt,
                    'acquisition_delta_s': None if self.last_stamp is None else stamp-self.last_stamp,
                    'frame_id': msg.header.frame_id, 'width': msg.width, 'height': msg.height,
                    'encoding': msg.encoding, 'step': msg.step, 'data_bytes': len(msg.data)})
        self.last_stamp, self.last_receipt = stamp, receipt

    def on_timer(self):
        if time.monotonic()-self.started >= self.duration:
            self.write({'event': 'capture_finished', 'elapsed_wall_s': time.monotonic()-self.started})
            self.destroy_node()
            rclpy.shutdown()

    def destroy_node(self):
        if not self.stream.closed:
            self.stream.flush()
            self.stream.close()
        super().destroy_node()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--topic', default='/camera/depth/image_raw')
    parser.add_argument('--duration', type=float, default=900)
    args = parser.parse_args()
    if args.duration <= 0:
        parser.error('--duration must be positive')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    rclpy.init()
    node = Capture(args.output, args.topic, args.duration)
    try:
        rclpy.spin(node)
    finally:
        if rclpy.ok():
            node.destroy_node()
            rclpy.shutdown()


if __name__ == '__main__':
    main()
