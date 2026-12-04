#!/usr/bin/env python3
"""Surface normal acceptance and accuracy on recorded captures (no flight).

Uses the rows of eval_localization_replay.py (visible ground-truth defects in
recorded captures). True facade normal: area-weighted mean of the defect's
Saada buildings are axis-aligned, so the true facade normal is the horizontal
axis (x or y) dominant in (camera - defect), oriented towards the camera.
(Blender triangle normals cannot be averaged: Facade and Doublage duplicate
the defect faces with opposite orientations.)
Compares the current inspection_geometry.surface_normal with a frozen copy
of the former band filter (+/-max(15 cm, 8 %)).
"""
import json, sys, numpy as np, rosbag2_py, collections
from pathlib import Path
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message
from cv_bridge import CvBridge
from uas_earthen_inspection import inspection_geometry as g

def former(depth, u, v, K, q, target, origin):
    pts = [g.pixel_ray_optical(x, y, float(depth[y, x]), K) for y in range(max(0, int(v)-12), min(depth.shape[0], int(v)+13), 3)
           for x in range(max(0, int(u)-12), min(depth.shape[1], int(u)+13), 3) if np.isfinite(depth[y, x]) and depth[y, x] > 0]
    if len(pts) < 12: return None
    P = np.asarray(pts); m = np.median(P[:, 2]); P = P[np.abs(P[:, 2]-m) < max(.15, m*.08)]
    if len(P) < 12: return None
    _, s, vh = np.linalg.svd(P-P.mean(0), full_matrices=False)
    if s[1] < 1e-5 or s[2]/s[1] > .3: return None
    n = g.rotate(vh[-1], q)
    if abs(n[2]) > .5: return None
    n[2] = 0; n /= np.linalg.norm(n)
    return -n if np.dot(n, np.asarray(origin)-np.asarray(target)) < 0 else n

rows = json.load(open(sys.argv[2])); D = json.load(open(sys.argv[1]))['instances']
cent, true_n = {}, {}
for k, d in D.items():
    cent[k] = np.asarray([p for t in d['tris'] for p in t]).mean(0)
K = (834.0642386183716, 834.0642386183716, 640., 360.); bridge = CvBridge(); cache = {}
res = collections.defaultdict(lambda: dict(accepted=0, angles=[]))
for r in rows:
    run = Path('/home/uas/rosbags')/r['run']
    if r['run'] not in cache:
        rd = rosbag2_py.SequentialReader(); rd.open(rosbag2_py.StorageOptions(uri=str(run/'bag'), storage_id='sqlite3'), rosbag2_py.ConverterOptions('cdr', 'cdr'))
        ty = {t.name: t.type for t in rd.get_all_topics_and_types()}; rd.set_filter(rosbag2_py.StorageFilter(topics=['/inspection/captured_depth'])); dd = {}
        while rd.has_next():
            t, data, ts = rd.read_next(); m = deserialize_message(data, get_message(ty[t])); dd[m.header.stamp.sec*10**9+m.header.stamp.nanosec] = m
        cache[r['run']] = (dd, np.asarray(json.loads((run/'navigation_config.yaml').read_text())['world_to_odom']))
    dd, w2o = cache[r['run']]; s = json.load(open(run/'inspection_frames'/(r['capture']+'.json')))
    arr = bridge.imgmsg_to_cv2(dd[s['stamp']], desired_encoding='passthrough').astype(float)
    cam = np.asarray(s['camera_pose']['position']); q = s['camera_pose']['orientation_xyzw']; c = cent[r['defect']]+w2o
    u, v, d = g.project_optical(g.rotate(c-cam, (-q[0], -q[1], -q[2], q[3])), K)
    h = (cam-c)[:2]; axis = int(np.argmax(np.abs(h))); truth = np.zeros(3); truth[axis] = np.sign(h[axis])
    for label, fn in (('former', former), ('current_r12', g.surface_normal),
                      ('r24', lambda *a: g.surface_normal(*a, radius=24)), ('r40', lambda *a: g.surface_normal(*a, radius=40)),
                      ('r64', lambda *a: g.surface_normal(*a, radius=64)),
                      ('cascade_64_40_24_12', lambda *a: next((n for r in (64, 40, 24, 12) if (n := g.surface_normal(*a, radius=r)) is not None), None))):
        n = fn(arr, u, v, K, q, c, cam)
        if n is not None:
            res[label]['accepted'] += 1
            res[label]['angles'].append(float(np.degrees(np.arccos(np.clip(np.dot(n, truth), -1, 1)))))
out = {k: dict(cases=len(rows), accepted=v['accepted'], acceptance=round(v['accepted']/len(rows), 3),
               angle_median_deg=round(float(np.median(v['angles'])), 1), angle_p90_deg=round(float(np.percentile(v['angles'], 90)), 1),
               within_15deg=round(float(np.mean(np.asarray(v['angles']) < 15)), 3)) for k, v in res.items()}
print(json.dumps(out, indent=1))
