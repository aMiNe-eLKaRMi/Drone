#!/usr/bin/env python3
"""Measure received RGB, check live calibration and save a real sensor frame.

Run inside the ROS container with its setup.bash sourced. Pose is recorded;
this tool never commands the aircraft. Compare stationary captures only.
"""
import argparse
import json
import math
from pathlib import Path
import time
import statistics


def main():
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import Image, CameraInfo
    from geometry_msgs.msg import PoseStamped
    from std_msgs.msg import String
    from cv_bridge import CvBridge
    import cv2

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path)
    p.add_argument('--settings', required=True, type=Path)
    p.add_argument('--duration', type=float, default=30)
    a = p.parse_args()
    if not math.isfinite(a.duration) or a.duration <= 0:
        p.error('duration must be positive and finite')
    cfg = json.loads(a.settings.read_text())
    a.output.mkdir(parents=True, exist_ok=True)
    rclpy.init()
    node = rclpy.create_node('rgb_validation_probe')
    bridge = CvBridge()
    arrivals, stamps, calibrations, poses, dimensions = [], [], [], [], set()
    inference_times = []
    def inference(msg):
        result = json.loads(msg.data)
        elapsed = result.get('predict_and_transfer_ms')
        if result.get('valid') and elapsed is not None:
            inference_times.append(float(elapsed))
    def stamp(msg):
        return msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
    def pose(msg):
        poses.append(dict(stamp=stamp(msg), frame=msg.header.frame_id,
                          position=vars_point(msg.pose.position),
                          orientation=vars_point(msg.pose.orientation, True)))
    def image(msg):
        arrivals.append(time.monotonic())
        stamps.append(stamp(msg))
        dimensions.add((msg.width, msg.height))
        if len(arrivals) == 1:
            if not cv2.imwrite(str(a.output/'rgb.png'), bridge.imgmsg_to_cv2(msg, 'bgr8')):
                raise RuntimeError('Failed to write RGB capture')
            (a.output/'capture_pose.json').write_text(json.dumps(poses[-1] if poses else None, indent=2))
    def info(msg):
        valid = ((msg.width, msg.height) == (cfg['width'], cfg['height'])
                 and all(math.isclose(actual, cfg[key], rel_tol=.005, abs_tol=1)
                         for actual, key in zip((msg.k[0], msg.k[4], msg.k[2], msg.k[5]),
                                                ('fx', 'fy', 'cx', 'cy'))))
        calibrations.append(dict(valid=valid, width=msg.width, height=msg.height,
                                 k=list(msg.k), p=list(msg.p), frame=msg.header.frame_id))
    node.create_subscription(Image, '/camera/color/image_raw', image, qos_profile_sensor_data)
    node.create_subscription(CameraInfo, '/camera/color/camera_info', info, qos_profile_sensor_data)
    node.create_subscription(PoseStamped, '/navigation/vehicle_pose', pose, qos_profile_sensor_data)
    node.create_subscription(String, '/inspection/inference_result', inference, 10)
    start = time.monotonic()
    while time.monotonic()-start < a.duration:
        rclpy.spin_once(node, timeout_sec=.1)
    wall_hz = (len(arrivals)-1)/(arrivals[-1]-arrivals[0]) if len(arrivals)>1 else None
    gaps = sum(max(0, round((b-a)*cfg['update_rate'])-1) for a,b in zip(stamps, stamps[1:]))
    report = dict(frames=len(stamps), wall_hz=wall_hz, dimensions=sorted(dimensions),
                  inferred_missing_exposures=gaps,
                  missing_exposures_note='Estimated from simulation stamps; includes sensor stalls, not a DDS loss counter.',
                  calibration_ok=(bool(calibrations) and all(c['valid'] for c in calibrations)
                                  and dimensions == {(cfg['width'], cfg['height'])}),
                  yolo_samples=len(inference_times),
                  yolo_predict_transfer_median_ms=statistics.median(inference_times) if inference_times else None,
                  yolo_predict_transfer_max_ms=max(inference_times) if inference_times else None,
                  camera_info=calibrations[-1] if calibrations else None)
    (a.output/'metrics.json').write_text(json.dumps(report, indent=2)+'\n')
    node.destroy_node()
    rclpy.shutdown()
    if not stamps or not report['calibration_ok']:
        raise SystemExit('RGB absent or calibration mismatch: see metrics.json')


def vars_point(value, quaternion=False):
    return {key: getattr(value, key) for key in ('x', 'y', 'z', 'w')[:4 if quaternion else 3]}


if __name__ == '__main__':
    main()
