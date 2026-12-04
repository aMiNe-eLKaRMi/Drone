#!/usr/bin/env python3
"""
depth_cloud_sanitizer.py
Makes Gazebo depth point clouds safe for octomap_server.

Problem:
    ros_gz_bridge forwards the rgbd_camera PointCloudPacked with is_dense=true,
    but roughly half the pixels are NaN (no-return rays). octomap_server trusts
    the is_dense flag, skips NaN validation, and every insertion silently fails
    -> empty obstacle map -> A* plans blind.

Fix:
    Drops non-finite rows and republishes a genuinely dense x/y/z cloud on
    /points_clean, preserving frame_id and the original sim-time stamp.
"""

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy, DurabilityPolicy
import numpy as np
import sensor_msgs_py.point_cloud2 as pc2
from sensor_msgs.msg import PointCloud2, PointField
import time
from datetime import datetime, timezone
import json
import os

from safety.obstacle_freshness import (DEPTH_ACQUISITION_MAX_AGE_S,
                                      DEPTH_SOURCE_RECEIPT_TIMEOUT_S,
                                      acquisition_stamp_is_fresh)


LATEST_SAMPLE_DEPTH = 1
SENSOR_QOS = QoSProfile(history=HistoryPolicy.KEEP_LAST,
                        depth=LATEST_SAMPLE_DEPTH,
                        reliability=ReliabilityPolicy.BEST_EFFORT,
                        durability=DurabilityPolicy.VOLATILE)
# Depth projection already samples the same 4x4 pixel grid that this sanitizer
# historically retained from the dense Gazebo PointCloudPacked stream.
CLOUD_DECIMATION = 1


def sample_cloud(points, height, width, decimation=CLOUD_DECIMATION):
    """Keep a regular 2-D pixel grid; accept structured and xyz arrays."""
    if decimation <= 1 or height <= 0 or width <= 0:
        return points
    # read_points_numpy may return an organized cloud as a flat view even when
    # reshape_organized_cloud=True. Restore its pixel grid before decimating;
    # flat [::N] sampling walks every row and leaves most of the redundant
    # camera workload in place.
    if getattr(points, 'ndim', 0) == 1 and points.size == height * width:
        points = points.reshape(height, width)
    if getattr(points, 'ndim', 0) >= 2 and points.shape[0] == height and points.shape[1] == width:
        sampled = points[::decimation, ::decimation]
        return sampled.reshape(-1) if sampled.dtype.fields else sampled
    return points.reshape(-1, *points.shape[1:])[::decimation]


class DepthCloudSanitizer(Node):

    def __init__(self):
        super().__init__('depth_cloud_sanitizer')
        self.declare_parameter('input_topic', '/points')
        self.declare_parameter('output_topic', '/points_clean')
        # Empty means preserve the Gazebo frame. Relabelling a cloud without
        # transforming its coordinates corrupts the map.
        self.declare_parameter('output_frame_id', '')
        # Point clouds are sensor samples. Use the explicit sensor QoS on both
        # sides so a lost sample cannot block later fresh samples in DDS.
        # Safety freshness checks remain authoritative and fail closed.
        output_qos = SENSOR_QOS
        input_qos = SENSOR_QOS
        self.pub = self.create_publisher(
            PointCloud2, self.get_parameter('output_topic').value, output_qos
        )
        self.create_subscription(
            PointCloud2, self.get_parameter('input_topic').value, self._cb, input_qos
        )
        self._cloud_count = 0
        self._last_callback_monotonic = None
        self._last_acquisition = None
        trace_path = os.environ.get('SAADA_DEPTH_SANITIZER_TRACE_FILE')
        self._trace = open(trace_path, 'a', encoding='utf-8', buffering=1) if trace_path else None
        self.get_logger().info(
            f'DepthCloudSanitizer: {self.get_parameter("input_topic").value} -> '
            f'{self.get_parameter("output_topic").value} '
            '(NaN rows dropped; qos=BEST_EFFORT/KEEP_LAST/1/VOLATILE)'
        )

    def _trace_event(self, event, **values):
        if self._trace is None:
            return
        self._trace.write(json.dumps({
            'event': event,
            'time_utc': datetime.now(timezone.utc).isoformat(),
            'wall_ns': time.time_ns(),
            'monotonic_ns': time.monotonic_ns(),
            **values,
        }, separators=(',', ':'), allow_nan=False) + '\n')

    def _cb(self, msg: PointCloud2):
        callback_started = time.monotonic()
        receipt_gap = (None if self._last_callback_monotonic is None else
                       callback_started-self._last_callback_monotonic)
        previous_acquisition = self._last_acquisition
        self._last_callback_monotonic = callback_started
        self._cloud_count += 1
        try:
            acquired = msg.header.stamp.sec + msg.header.stamp.nanosec*1e-9
            sim_now = self.get_clock().now().nanoseconds*1e-9
            acquisition_age = sim_now-acquired
            self._last_acquisition = acquired
            acquisition_delta = (None if previous_acquisition is None
                                 else acquired-previous_acquisition)
            self._trace_event('input_received', acquisition_s=acquired,
                              sim_now_s=sim_now, acquisition_age_s=acquisition_age,
                              callback_gap_s=receipt_gap,
                              acquisition_delta_s=acquisition_delta,
                              source_bytes=len(msg.data), frame_id=msg.header.frame_id)
            if receipt_gap is not None and receipt_gap > DEPTH_SOURCE_RECEIPT_TIMEOUT_S:
                self.get_logger().warning(
                    'Depth receipt gap: time_utc=%s wall_ns=%d receipt_monotonic_ns=%d '
                    'callback_gap_wall=%.3fs previous_acquisition=%.6f acquisition=%.6f '
                    'acquisition_delta=%s sim_now=%.6f acquisition_age=%.3fs source_bytes=%d frame=%s' %
                    (datetime.now(timezone.utc).isoformat(), time.time_ns(), time.monotonic_ns(),
                     receipt_gap, previous_acquisition if previous_acquisition is not None else float('nan'),
                     acquired, 'n/a' if previous_acquisition is None else f'{acquired-previous_acquisition:.6f}',
                     sim_now, acquisition_age, len(msg.data), msg.header.frame_id))
            if not acquisition_stamp_is_fresh(acquisition_age):
                self._trace_event('input_rejected', reason='acquisition_stale',
                                  acquisition_s=acquired, sim_now_s=sim_now,
                                  acquisition_age_s=acquisition_age)
                self.get_logger().warning(
                    'Rejected stale depth cloud: acquisition=%.6f sim_now=%.6f age=%.3fs limit=%.3fs' %
                    (acquired, sim_now, acquisition_age, DEPTH_ACQUISITION_MAX_AGE_S),
                    throttle_duration_sec=2.)
                return
            pts = pc2.read_points_numpy(msg, field_names=('x', 'y', 'z'),
                                        skip_nans=False, reshape_organized_cloud=True)
            pts = sample_cloud(pts, msg.height, msg.width)
            if pts.dtype.fields:
                arr = np.stack([pts['x'], pts['y'], pts['z']], axis=-1).astype(np.float32, copy=False)
            else:
                arr = np.asarray(pts, dtype=np.float32).reshape(-1, 3)
            arr = arr.reshape(-1, 3)
            finite = np.all(np.isfinite(arr), axis=1)
            clean = arr[finite]
            if clean.shape[0] == 0:
                # Never turn an invalid/no-return image into a fresh heartbeat:
                # that could hide missing obstacle observations from the guard.
                self._trace_event('input_rejected', reason='no_finite_points',
                                  acquisition_s=acquired, sim_now_s=sim_now,
                                  acquisition_age_s=acquisition_age,
                                  sampled_points=len(arr), finite_points=0)
                self.get_logger().warning(
                    'Depth cloud rejected: reason=no_finite_points '
                    'acquisition=%.6f age=%.3fs sampled=%d' %
                    (acquired, acquisition_age, len(arr)), throttle_duration_sec=1.)
                return

            out = PointCloud2()
            out.header = msg.header
            output_frame = self.get_parameter('output_frame_id').value
            if output_frame:
                out.header.frame_id = output_frame
            out.height = 1
            out.width = int(clean.shape[0])
            out.fields = [
                PointField(name='x', offset=0, datatype=PointField.FLOAT32, count=1),
                PointField(name='y', offset=4, datatype=PointField.FLOAT32, count=1),
                PointField(name='z', offset=8, datatype=PointField.FLOAT32, count=1),
            ]
            out.is_bigendian = False
            out.point_step = 12
            out.row_step = 12 * out.width
            out.data = clean.tobytes()
            out.is_dense = True
            self.pub.publish(out)
            self._trace_event('output_published', acquisition_s=acquired,
                              sim_now_s=sim_now, acquisition_age_s=acquisition_age,
                              callback_gap_s=receipt_gap,
                              acquisition_delta_s=acquisition_delta,
                              sampled_points=len(arr), finite_points=len(clean),
                              output_bytes=len(out.data), frame_id=out.header.frame_id,
                              processing_ms=(time.monotonic()-callback_started)*1000.)
            if self._cloud_count % 10 == 0:
                self.get_logger().info(
                    'Depth timing: time_utc=%s wall_ns=%d receipt_monotonic_ns=%d '
                    'acquisition=%.6f sim_now=%.6f age=%.3fs callback_gap=%s acquisition_delta=%s '
                    'processing=%.1fms source_bytes=%d sampled=%d finite=%d decimation=%d' %
                    (datetime.now(timezone.utc).isoformat(), time.time_ns(), time.monotonic_ns(),
                     acquired, sim_now, acquisition_age,
                     'n/a' if receipt_gap is None else f'{receipt_gap:.3f}s',
                     'n/a' if previous_acquisition is None else f'{acquired-previous_acquisition:.6f}s',
                     (time.monotonic()-callback_started)*1000., len(msg.data), len(arr), len(clean),
                     CLOUD_DECIMATION))
        except Exception as e:
            self._trace_event('input_error', error=type(e).__name__,
                              detail=str(e)[:300])
            self.get_logger().error(f'Sanitizer error: {e}')


def main():
    rclpy.init()
    node = DepthCloudSanitizer()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node._trace is not None:
            node._trace.close()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
