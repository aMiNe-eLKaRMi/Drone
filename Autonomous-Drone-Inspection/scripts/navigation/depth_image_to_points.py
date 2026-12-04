#!/usr/bin/env python3
"""Project sparse, acquisition-stamped PointCloud2 samples from the depth image.

The Gazebo PointCloudPacked bridge expands a 1280x720 image into a 22 MiB
message. The depth image is already bridged for inspection and is much
smaller. This adapter uses the same 4x4 pixel grid previously retained by the
sanitizer, keeps the original frame and acquisition stamp, and publishes with
sensor-data QoS. Freshness is checked both here and by downstream guards.
"""
from datetime import datetime, timezone
import json
import os
import time
import numpy as np

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
from sensor_msgs.msg import Image, CameraInfo, PointCloud2, PointField
from std_msgs.msg import Header

from safety.obstacle_freshness import acquisition_stamp_is_fresh
from depth_projection import PIXEL_STRIDE, depth_array_from_image, project_depth, xyz_to_bytes
IMAGE_QOS = QoSProfile(history=HistoryPolicy.KEEP_LAST, depth=1,
                       reliability=ReliabilityPolicy.RELIABLE)
SENSOR_QOS = QoSProfile(history=HistoryPolicy.KEEP_LAST, depth=1,
                        reliability=ReliabilityPolicy.BEST_EFFORT)


def stamp_seconds(stamp):
    return float(stamp.sec) + float(stamp.nanosec) * 1e-9


class DepthImageToPoints(Node):
    def __init__(self):
        super().__init__('depth_image_to_points')
        self.declare_parameter('input_topic', '/camera/depth/image_raw')
        self.declare_parameter('camera_info_topic', '/camera/color/camera_info')
        self.declare_parameter('output_topic', '/points')
        self.info = None
        self.last_mono = None
        self.last_acquisition = None
        self.window_started = time.monotonic()
        self.window_count = 0
        self.window_max_gap = 0.0
        self.window_max_age = 0.0
        self.window_max_processing_ms = 0.0
        self.reject_counts = {}
        self._input_qos_logged = False
        trace_path = os.environ.get('SAADA_DEPTH_TRACE_FILE')
        self.trace = open(trace_path, 'a', encoding='utf-8', buffering=1) if trace_path else None
        self.count = 0
        self.publisher = self.create_publisher(
            PointCloud2, self.get_parameter('output_topic').value, SENSOR_QOS)
        # Sensor liveness is separate from obstacle endpoints. A valid depth
        # image can contain no finite endpoints (all rays saw beyond the far
        # clip); that must refresh the source watchdog without publishing an
        # empty cloud that could alter OctoMap's obstacle state.
        self.liveness_pub = self.create_publisher(
            Header, '/depth/image_heartbeat', SENSOR_QOS)
        self.info_sub = self.create_subscription(
            CameraInfo, self.get_parameter('camera_info_topic').value,
            self.on_camera_info, IMAGE_QOS)
        self.image_sub = self.create_subscription(
            Image, self.get_parameter('input_topic').value, self.on_image, IMAGE_QOS)
        self.get_logger().info(
            'DepthImageToPoints ready: depth image -> sparse /points; '
            f'pixel_stride={PIXEL_STRIDE}, qos=best_effort/keep_last/1')

    def write_trace(self, event, **values):
        if self.trace is not None:
            self.trace.write(json.dumps({'event': event, **values}, separators=(',', ':'))+'\n')

    def on_camera_info(self, msg):
        if len(msg.k) != 9 or msg.k[0] <= 0 or msg.k[4] <= 0:
            self.get_logger().warning('Ignoring CameraInfo with invalid K intrinsics')
            return
        self.info = msg

    def on_image(self, msg):
        started = time.monotonic()
        if not self._input_qos_logged:
            self._input_qos_logged = True
            try:
                endpoints = self.get_publishers_info_by_topic(
                    self.get_parameter('input_topic').value)
                profiles = []
                for endpoint in endpoints:
                    qos = endpoint.qos_profile
                    profiles.append(dict(node=endpoint.node_name,namespace=endpoint.node_namespace,
                        reliability=int(qos.reliability),history=int(qos.history),
                        depth=int(qos.depth),durability=int(qos.durability)))
                self.get_logger().info('[DEPTH_INPUT_QOS] '+json.dumps({
                    'topic':self.get_parameter('input_topic').value,
                    'publisher_endpoints':profiles,
                    'subscriber_qos':dict(reliability=int(IMAGE_QOS.reliability),
                        history=int(IMAGE_QOS.history),depth=IMAGE_QOS.depth,
                        durability=int(IMAGE_QOS.durability))}))
            except Exception as exc:
                self.get_logger().warning(
                    f'[DEPTH_INPUT_QOS] endpoint inspection failed: {type(exc).__name__}')
        stamp = stamp_seconds(msg.header.stamp)
        now_sim = self.get_clock().now().nanoseconds * 1e-9
        age = now_sim - stamp
        gap = None if self.last_mono is None else started - self.last_mono
        acquisition_gap = (None if self.last_acquisition is None else
                           stamp - self.last_acquisition)
        self.last_acquisition = stamp
        self.last_mono = started
        receipt_utc = datetime.now(timezone.utc).isoformat()
        receipt_wall_ns = time.time_ns()
        receipt_mono_ns = time.monotonic_ns()
        timing = dict(acquisition_s=stamp, sim_now_s=now_sim, age_s=age,
                      acquisition_delta_s=acquisition_gap,
                      receipt_utc=receipt_utc, receipt_wall_ns=receipt_wall_ns,
                      receipt_monotonic_ns=receipt_mono_ns,
                      callback_gap_s=gap, image_bytes=len(msg.data),
                      encoding=msg.encoding, frame_id=msg.header.frame_id,
                      width=msg.width, height=msg.height)
        if not acquisition_stamp_is_fresh(age):
            self.reject_counts['acquisition_stale'] = self.reject_counts.get('acquisition_stale', 0) + 1
            self.write_trace('image_rejected', reason='acquisition_stale', **timing)
            self.get_logger().warning(
                f'Depth image rejected: reason=acquisition_stale age={age:.3f}s '
                f'stamp={stamp:.6f} sim_now={now_sim:.6f} '
                f'receipt_utc={receipt_utc} receipt_monotonic_ns={receipt_mono_ns}')
            return
        info = self.info
        if info is None:
            self.reject_counts['camera_info_missing'] = self.reject_counts.get('camera_info_missing', 0) + 1
            self.write_trace('image_rejected', reason='camera_info_missing', **timing)
            self.get_logger().warning(
                f'Depth image rejected: reason=camera_info_missing stamp={stamp:.6f} '
                f'receipt_utc={receipt_utc} receipt_monotonic_ns={receipt_mono_ns}')
            return
        if info.header.frame_id and msg.header.frame_id != info.header.frame_id:
            self.reject_counts['frame_mismatch'] = self.reject_counts.get('frame_mismatch', 0) + 1
            self.write_trace('image_rejected', reason='frame_mismatch',
                             camera_info_frame=info.header.frame_id, **timing)
            self.get_logger().error(
                'Depth image rejected: reason=frame_mismatch '
                f'image_frame={msg.header.frame_id} camera_info_frame={info.header.frame_id}')
            return
        if (info.width, info.height) != (msg.width, msg.height):
            self.reject_counts['calibration_dimensions_mismatch'] = self.reject_counts.get('calibration_dimensions_mismatch', 0) + 1
            self.write_trace('image_rejected', reason='calibration_dimensions_mismatch',
                             camera_info_width=info.width, camera_info_height=info.height, **timing)
            self.get_logger().error(
                'Depth image rejected: reason=calibration_dimensions_mismatch '
                f'image={msg.width}x{msg.height} camera_info={info.width}x{info.height}')
            return
        try:
            depth = depth_array_from_image(msg)
            xyz = project_depth(depth, info.k[0], info.k[4], info.k[2], info.k[5])
            finite_positive = int((np.isfinite(depth) & (depth > 0)).sum())
            positive_infinity = int(np.isposinf(depth).sum())
            nan_pixels = int(np.isnan(depth).sum())
            zero_pixels = int((depth == 0).sum())
            negative_infinity = int(np.isneginf(depth).sum())
            cloud = PointCloud2()
            cloud.header = msg.header  # preserve Gazebo acquisition stamp and frame
            cloud.height = 1
            cloud.width = int(xyz.shape[0] * xyz.shape[1])
            cloud.fields = [
                PointField(name='x', offset=0, datatype=PointField.FLOAT32, count=1),
                PointField(name='y', offset=4, datatype=PointField.FLOAT32, count=1),
                PointField(name='z', offset=8, datatype=PointField.FLOAT32, count=1),
            ]
            cloud.is_bigendian = False
            cloud.point_step = 12
            cloud.row_step = cloud.point_step * cloud.width
            cloud.data = xyz_to_bytes(xyz)
            cloud.is_dense = False
            self.publisher.publish(cloud)
            heartbeat = Header()
            heartbeat.stamp = msg.header.stamp
            heartbeat.frame_id = msg.header.frame_id
            self.liveness_pub.publish(heartbeat)
            self.count += 1
            self.window_count += 1
            self.window_max_gap = max(self.window_max_gap, gap or 0.0)
            self.window_max_age = max(self.window_max_age, age)
            processing_ms = (time.monotonic()-started)*1000.0
            self.write_trace('points_published', points=cloud.width,
                             cloud_bytes=len(cloud.data), processing_ms=processing_ms,
                             finite_positive_depth_pixels=finite_positive,
                             positive_infinity_pixels=positive_infinity,
                             nan_pixels=nan_pixels, zero_pixels=zero_pixels,
                             negative_infinity_pixels=negative_infinity,
                             camera_info_frame=info.header.frame_id, **timing)
            self.window_max_processing_ms = max(self.window_max_processing_ms, processing_ms)
            window_elapsed = time.monotonic() - self.window_started
            if window_elapsed >= 5.0:
                rate = self.window_count / window_elapsed
                self.get_logger().info(
                    'Depth projection window: '
                    f'count={self.window_count} rate={rate:.2f}Hz '
                    f'max_callback_gap={self.window_max_gap:.3f}s '
                    f'max_acquisition_age={self.window_max_age:.3f}s '
                    f'max_processing={self.window_max_processing_ms:.1f}ms '
                    f'rejects={self.reject_counts} '
                    f'image_frame={msg.header.frame_id!r} '
                    f'camera_info_frame={info.header.frame_id!r} '
                    f'acquisition_gap={acquisition_gap}')
                self.window_started = time.monotonic()
                self.window_count = 0
                self.window_max_gap = 0.0
                self.window_max_age = 0.0
                self.window_max_processing_ms = 0.0
            self.get_logger().info(
                'Depth image converted: '
                f'acquisition={stamp:.6f} sim_now={now_sim:.6f} age={age:.3f}s '
                f'receipt_utc={receipt_utc} receipt_monotonic_ns={receipt_mono_ns} '
                f'callback_gap={"n/a" if gap is None else f"{gap:.3f}s"} '
                f'image_bytes={len(msg.data)} encoding={msg.encoding} '
                f'points={cloud.width} cloud_bytes={len(cloud.data)} '
                f'processing_ms={processing_ms:.1f}',
                throttle_duration_sec=2.0)
        except Exception as exc:
            self.write_trace('projection_failed', reason=f'{type(exc).__name__}:{exc}', **timing)
            self.get_logger().error(
                f'Depth image conversion failed: reason={type(exc).__name__}:{exc}')


def main():
    rclpy.init()
    node = DepthImageToPoints()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node.trace is not None:
            node.trace.close()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
