#!/usr/bin/env python3
"""Record acquisition, DDS receipt, callback, and /clock timing for /points."""
import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import rclpy
from rclpy.node import Node
from rclpy.parameter import Parameter
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import PointCloud2


def stamp_seconds(stamp):
    return float(stamp.sec) + float(stamp.nanosec) * 1e-9


class DepthChainCapture(Node):
    def __init__(self, output, duration):
        super().__init__('depth_chain_capture', parameter_overrides=[Parameter('use_sim_time', value=True)])
        self.output = output
        self.duration = duration
        self.stream = output.open('a', encoding='utf-8', buffering=1)
        self.started = time.monotonic()
        self.last_clock = None
        self.last_clock_mono = None
        self.last_point_stamp = None
        self.last_point_mono = None
        self.clock_log_mono = 0.0
        self.endpoint_log_mono = 0.0
        self.last_endpoint_state = None
        self.count = 0
        self.qos = QoSProfile(history=HistoryPolicy.KEEP_LAST, depth=1,
                              reliability=ReliabilityPolicy.BEST_EFFORT)
        self.create_subscription(Clock, '/clock', self.on_clock, self.qos)
        # Humble rclpy invokes subscription callbacks with the message only;
        # writer/receiver DDS timestamps are not exposed by this API version.
        self.create_subscription(PointCloud2, '/points', self.on_points, self.qos)
        self.create_timer(1.0, self.on_timer)
        self.write({'event': 'capture_started', 'duration_s': duration,
                    'ros_domain_id': os.environ.get('ROS_DOMAIN_ID'),
                    'use_sim_time': True, 'topics': ['/clock', '/points']})

    def write(self, record):
        record.update(time_utc=datetime.now(timezone.utc).isoformat(),
                      wall_ns=time.time_ns(), monotonic_ns=time.monotonic_ns())
        self.stream.write(json.dumps(record, separators=(',', ':'), allow_nan=False) + '\n')

    def on_clock(self, msg):
        now = time.monotonic()
        gap = None if getattr(self, '_last_clock_callback', None) is None else now - self._last_clock_callback
        self.last_clock = stamp_seconds(msg.clock)
        self.last_clock_mono = now
        if now - self.clock_log_mono >= 1.0:
            self.clock_log_mono = now
            self.write({'event': 'ros_clock', 'sim_clock_s': self.last_clock,
                        'clock_callback_gap_s': gap})
        self._last_clock_callback = now

    def on_points(self, msg, info=None):
        now = time.monotonic()
        acquired = stamp_seconds(msg.header.stamp)
        sim_now = self.get_clock().now().nanoseconds * 1e-9
        record = {'event': 'ros_points_callback', 'topic': '/points',
                  'acquisition_stamp_s': acquired, 'sim_clock_s': sim_now,
                  'clock_topic_last_s': self.last_clock,
                  'clock_topic_age_wall_s': None if self.last_clock_mono is None else now - self.last_clock_mono,
                  'acquisition_age_s': sim_now - acquired,
                  'callback_gap_wall_s': None if self.last_point_mono is None else now - self.last_point_mono,
                  'acquisition_delta_s': None if self.last_point_stamp is None else acquired - self.last_point_stamp,
                  'frame_id': msg.header.frame_id, 'height': msg.height, 'width': msg.width,
                  'data_bytes': len(msg.data), 'point_step': msg.point_step, 'row_step': msg.row_step}
        if info is not None:
            record['dds_source_timestamp_ns'] = getattr(info, 'source_timestamp', None)
            record['dds_received_timestamp_ns'] = getattr(info, 'received_timestamp', None)
        self.write(record)
        self.count += 1
        self.last_point_stamp = acquired
        self.last_point_mono = now

    def on_timer(self):
        elapsed = time.monotonic() - self.started
        if time.monotonic() - self.endpoint_log_mono >= 1.0:
            self.endpoint_log_mono = time.monotonic()
            publishers = self.get_publishers_info_by_topic('/points')
            endpoint_state = [{'node_name': item.node_name, 'namespace': item.node_namespace,
                               'topic_type': item.topic_type,
                               'reliability': str(item.qos_profile.reliability),
                               'history': str(item.qos_profile.history),
                               'depth': item.qos_profile.depth}
                              for item in publishers]
            if endpoint_state != self.last_endpoint_state:
                self.last_endpoint_state = endpoint_state
                self.write({'event': 'ros_points_publishers', 'topic': '/points',
                            'publisher_count': len(endpoint_state), 'publishers': endpoint_state})
        if elapsed >= self.duration:
            self.write({'event': 'capture_finished', 'elapsed_wall_s': elapsed,
                        'points_received': self.count})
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
    parser.add_argument('--duration', type=float, default=900)
    args = parser.parse_args()
    if args.duration <= 0:
        parser.error('--duration must be positive')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.with_suffix(args.output.suffix + '.pid').write_text(str(os.getpid()) + '\n')
    rclpy.init()
    node = DepthChainCapture(args.output, args.duration)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if rclpy.ok():
            node.destroy_node()
            rclpy.shutdown()


if __name__ == '__main__':
    main()
