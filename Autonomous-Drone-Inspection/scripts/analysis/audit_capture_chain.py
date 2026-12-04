#!/usr/bin/env python3
"""Audit recorded waypoint RGB-D exposures without arming or publishing ROS data.

--diagnose-rejected additionally runs YOLO on rejected views to reproduce old
false candidates; these outputs are diagnostic and never confirmed anomalies.
Run in the simulation image with CUDA and the ROS workspace sourced.
"""
import argparse
import json
from pathlib import Path
import sqlite3
import numpy as np
from cv_bridge import CvBridge
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message
from uas_earthen_inspection.detection_node import YOLOv11Detector
from uas_earthen_inspection.frame_validation import image_rejection_reason


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--weights', default='models/yolo/yolo_earthen_v11.pt')
    parser.add_argument('--diagnose-rejected', action='store_true')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not (args.run/'bag/metadata.yaml').exists():
        raise RuntimeError('Bag is not finalized; stop the recorder before SQLite audits')
    bridge = CvBridge()
    frames, depths = {}, {}
    for database in sorted((args.run/'bag').glob('*.db3')):
        with sqlite3.connect(f'file:{database}?mode=ro', uri=True) as connection:
            for topic_id, name, kind in connection.execute('SELECT id,name,type FROM topics'):
                if name not in ('/inspection/captured_frame', '/inspection/captured_depth'):
                    continue
                target = frames if name.endswith('frame') else depths
                cls = get_message(kind)
                for (data,) in connection.execute('SELECT data FROM messages WHERE topic_id=?', (topic_id,)):
                    msg = deserialize_message(data, cls)
                    stamp = msg.header.stamp.sec*10**9+msg.header.stamp.nanosec
                    target[stamp] = msg
    if not frames:
        raise RuntimeError('No recorded waypoint RGB images found')
    model = YOLOv11Detector(args.weights)
    import yaml
    config_path = args.run/'navigation_config.yaml'
    config = yaml.safe_load(config_path.read_text()) if config_path.exists() else {}
    model.confidence = float(config.get('yolo',{}).get('confidence_threshold',.5))
    model.iou = float(config.get('yolo',{}).get('iou_threshold',.45))
    clearance = float(config.get('navigation',{}).get('min_wall_distance',2.5))
    report = dict(classes=model.model.names, device=model.device, confidence=model.confidence, iou=model.iou, frames=[])
    for stamp, msg in sorted(frames.items()):
        image = bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
        nearest = min(depths, key=lambda s: abs(s-stamp), default=None)
        depth = None
        if nearest is not None and abs(nearest-stamp) <= 100_000_000:
            dm = depths[nearest]
            if dm.encoding in ('16UC1', '32FC1'):
                depth = bridge.imgmsg_to_cv2(dm, desired_encoding='passthrough').astype(float)
                if dm.encoding == '16UC1':
                    depth /= 1000.
        reason = image_rejection_reason(image, depth, min_wall_distance=clearance)
        detections = model.detect(image) if not reason or args.diagnose_rejected else []
        valid = depth[np.isfinite(depth) & (depth > 0)] if depth is not None else []
        item = dict(stamp=stamp, resolution=[msg.width, msg.height], encoding='BGR8',
                    rejection_reason=reason, median_depth_m=float(np.median(valid)) if len(valid) else None,
                    post_nms_detections=detections, diagnostic_only=bool(reason))
        report['frames'].append(item)
        print(json.dumps(item), flush=True)
    report['accepted_frames'] = sum(f['rejection_reason'] is None for f in report['frames'])
    report['rejected_frames'] = len(frames)-report['accepted_frames']
    report['accepted_raw_detections'] = sum(len(f['post_nms_detections']) for f in report['frames'] if not f['diagnostic_only'])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2)+'\n')


if __name__ == '__main__':
    main()
