#!/usr/bin/env python3
"""EKF2 vs true speed after PX4 reports ON_GROUND (ISS-29 settling window).

Prints, every second after the last transition to landed_state=ON_GROUND,
the EKF2 speed (/uas1/local_position/velocity_local) and the true speed from
Gazebo poses. Ground truth is only an independent reference.
Usage (in uas_sim, ROS sourced): ekf_ground_settling.py /home/uas/rosbags/<run> [seconds]
"""
import bisect, math, sys
from pathlib import Path
import rosbag2_py
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message

run, horizon = Path(sys.argv[1]), float(sys.argv[2]) if len(sys.argv) > 2 else 30.
r = rosbag2_py.SequentialReader()
r.open(rosbag2_py.StorageOptions(uri=str(run/'bag'), storage_id='sqlite3'), rosbag2_py.ConverterOptions('cdr', 'cdr'))
types = {t.name: t.type for t in r.get_all_topics_and_types()}
r.set_filter(rosbag2_py.StorageFilter(topics=['/uas1/local_position/velocity_local', '/uas1/extended_state', '/gazebo/dynamic_pose', '/uas1/state']))
vel, landed, truth, armed = [], [], [], []
while r.has_next():
    topic, data, ts = r.read_next(); m = deserialize_message(data, get_message(types[topic]))
    if topic.endswith('velocity_local'):
        v = m.twist.linear; vel.append((ts, math.sqrt(v.x*v.x+v.y*v.y+v.z*v.z), math.hypot(v.x, v.y), abs(v.z)))
    elif topic.endswith('extended_state'):
        landed.append((ts, m.landed_state))
    elif topic.endswith('/state'):
        armed.append((ts, m.armed))
    else:
        for tf in m.transforms:
            if tf.child_frame_id.endswith('x500_depth_0'):
                p = tf.transform.translation; truth.append((ts, (p.x, p.y, p.z))); break
ground = [ts for (ts, s), (_, prev) in zip(landed[1:], landed[:-1]) if s == 1 and prev != 1]
if not ground:
    print(f'run {run.name}: no transition to ON_GROUND recorded in the bag; last landed_state samples: {[s for _, s in landed[-5:]]}')
    sys.exit(0)
t0 = ground[-1]
disarm = next((ts for ts, a in armed if ts > t0 and not a), None)
print(f'run {run.name}: ON_GROUND at t0; disarm at {((disarm-t0)/1e9) if disarm else None} s')
tt = [ts for ts, _ in truth]
for k in range(int(horizon)+1):
    t = t0 + k*1e9
    window = [(s, h, z) for ts, s, h, z in vel if t <= ts < t+1e9]
    i = bisect.bisect_left(tt, t); j = bisect.bisect_left(tt, t+1e9)
    true_speed = math.dist(truth[min(j, len(truth)-1)][1], truth[min(i, len(truth)-1)][1]) if j > i else float('nan')
    if window:
        print(f'{k:3d}s  ekf_speed max={max(w[0] for w in window):.3f}  horizontal max={max(w[1] for w in window):.3f}  vertical max={max(w[2] for w in window):.3f}  true_speed={true_speed:.3f} m/s')
