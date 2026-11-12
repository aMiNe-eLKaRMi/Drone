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
from rclpy.qos import QoSProfile
import numpy as np
import sensor_msgs_py.point_cloud2 as pc2
from sensor_msgs.msg import PointCloud2, PointField
import time

from safety.obstacle_freshness import (DEPTH_ACQUISITION_MAX_AGE_S,
                                      acquisition_stamp_is_fresh)


LATEST_SAMPLE_DEPTH = 1
CLOUD_DECIMATION = 4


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
        qos = QoSProfile(depth=LATEST_SAMPLE_DEPTH)
        self.pub = self.create_publisher(
            PointCloud2, self.get_parameter('output_topic').value, qos
        )
        self.create_subscription(
            PointCloud2, self.get_parameter('input_topic').value, self._cb, qos
        )
        self._cloud_count = 0
        self._last_callback_monotonic = None
        self.get_logger().info(
            f'DepthCloudSanitizer: {self.get_parameter("input_topic").value} -> '
            f'{self.get_parameter("output_topic").value} (NaN rows dropped)'
        )

    def _cb(self, msg: PointCloud2):
        callback_started = time.monotonic()
        receipt_gap = (None if self._last_callback_monotonic is None else
                       callback_started-self._last_callback_monotonic)
        self._last_callback_monotonic = callback_started
        self._cloud_count += 1
        try:
            acquired = msg.header.stamp.sec + msg.header.stamp.nanosec*1e-9
            sim_now = self.get_clock().now().nanoseconds*1e-9
            acquisition_age = sim_now-acquired
            if not acquisition_stamp_is_fresh(acquisition_age):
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
            if self._cloud_count % 10 == 0:
                self.get_logger().info(
                    'Depth timing: acquisition=%.6f sim_now=%.6f age=%.3fs callback_gap=%s '
                    'processing=%.1fms source_bytes=%d sampled=%d finite=%d decimation=%d' %
                    (acquired, sim_now, acquisition_age,
                     'n/a' if receipt_gap is None else f'{receipt_gap:.3f}s',
                     (time.monotonic()-callback_started)*1000., len(msg.data), len(arr), len(clean),
                     CLOUD_DECIMATION))
        except Exception as e:
            self.get_logger().error(f'Sanitizer error: {e}')


def main():
    rclpy.init()
    node = DepthCloudSanitizer()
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
