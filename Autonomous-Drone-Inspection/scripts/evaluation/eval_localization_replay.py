#!/usr/bin/env python3
"""Replay recorded captures to measure 3-D defect localisation (no flight).

For every capture whose bag keeps /inspection/captured_depth, each Blender
ground-truth defect (centroid, world frame) that projects into the image and
is confirmed visible by the recorded depth (|depth - expected| < 0.3 m) is
localised with the SAME functions as the flight nodes: pixel + recorded
depth -> optical ray -> recorded exposure rotation -> odom -> world. Reports
the error to the true centroid and the acceptance of surface_normal.
"""
import glob, json, sys, numpy as np, rosbag2_py
from pathlib import Path
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message
from cv_bridge import CvBridge
from uas_earthen_inspection.inspection_geometry import rotate, surface_normal, pixel_ray_optical, project_optical

defects = json.load(open(sys.argv[1]))['instances']
cent = {k: np.asarray([p for t in d['tris'] for p in t]).mean(0) for k, d in defects.items()}
K = (834.0642386183716, 834.0642386183716, 640., 360.)
bridge = CvBridge(); errors = []; accepted = 0; rows = []
for run in sys.argv[2:]:
    run = Path(run); cfg = json.loads((run/'navigation_config.yaml').read_text()); w2o = np.asarray(cfg['world_to_odom'])
    r = rosbag2_py.SequentialReader(); r.open(rosbag2_py.StorageOptions(uri=str(run/'bag'), storage_id='sqlite3'), rosbag2_py.ConverterOptions('cdr', 'cdr'))
    types = {t.name: t.type for t in r.get_all_topics_and_types()}
    r.set_filter(rosbag2_py.StorageFilter(topics=['/inspection/captured_depth']))
    depths = {}
    while r.has_next():
        t, data, ts = r.read_next(); m = deserialize_message(data, get_message(types[t]))
        depths[m.header.stamp.sec*10**9+m.header.stamp.nanosec] = m
    for side in glob.glob(str(run/'inspection_frames/*.json')):
        s = json.load(open(side)); d = depths.get(s.get('stamp'))
        if d is None or s.get('camera_pose', {}).get('frame_id') != 'odom': continue
        arr = bridge.imgmsg_to_cv2(d, desired_encoding='passthrough').astype(float)
        cam = np.asarray(s['camera_pose']['position']); q = s['camera_pose']['orientation_xyzw']
        for k, c in cent.items():
            c_odom = c + w2o
            pix = project_optical(rotate(c_odom-cam, (-q[0], -q[1], -q[2], q[3])), K)
            if pix is None: continue
            u, v, expected = pix
            if not (12 <= u < 1268 and 12 <= v < 708): continue
            depth = float(arr[int(v), int(u)])
            if not np.isfinite(depth) or abs(depth-expected) > .3: continue   # occluded or out of range
            located = cam + rotate(pixel_ray_optical(u, v, depth, K), q)
            err = float(np.linalg.norm(located-c_odom)); errors.append(err)
            normal = surface_normal(arr, u, v, K, q, located, cam)
            accepted += normal is not None
            rows.append(dict(run=run.name, capture=Path(side).stem, defect=k, distance=round(expected, 2), error_m=round(err, 3), normal=None if normal is None else [round(x, 3) for x in normal]))
e = np.asarray(errors)
print(json.dumps(dict(cases=len(e), median_error_m=round(float(np.median(e)), 3) if len(e) else None,
    p90_error_m=round(float(np.percentile(e, 90)), 3) if len(e) else None, max_error_m=round(float(e.max()), 3) if len(e) else None,
    within_0_5_m=round(float((e < .5).mean()), 3) if len(e) else None, surface_normal_accepted=accepted), indent=1))
json.dump(rows, open('localization_replay_rows.json', 'w'), indent=1)
