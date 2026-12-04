#!/usr/bin/env python3
"""EKF2 (MAVROS local pose) vs Gazebo ground truth for one run (ISS-07/29).

Ground truth (/gazebo/dynamic_pose) is an INDEPENDENT REFERENCE only: it is
recorded by the run, never used for control in the sensor profile. Both
trajectories are compared as displacements from their first sample (same
pre-takeoff instant on the H). Run inside uas_sim with ROS sourced:
    python3 scripts/evaluation/ekf_vs_truth.py /home/uas/rosbags/<run>
"""
import bisect, json, sys
from pathlib import Path
import numpy as np
import rosbag2_py
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message

HOME_XY = np.asarray([54., -44.])   # world centre of the Saada H pad


def main(run):
    r = rosbag2_py.SequentialReader()
    r.open(rosbag2_py.StorageOptions(uri=str(run/'bag'), storage_id='sqlite3'), rosbag2_py.ConverterOptions('cdr', 'cdr'))
    types = {t.name: t.type for t in r.get_all_topics_and_types()}
    r.set_filter(rosbag2_py.StorageFilter(topics=['/gazebo/dynamic_pose', '/uas1/local_position/pose', '/uas1/state', '/uas1/extended_state']))
    truth_t, truth_p, ekf, armed, landed = [], [], [], [], []
    while r.has_next():
        topic, data, ts = r.read_next()
        m = deserialize_message(data, get_message(types[topic]))
        if topic == '/gazebo/dynamic_pose':
            for tf in m.transforms:
                if tf.child_frame_id.endswith('x500_depth_0'):
                    v = tf.transform.translation; truth_t.append(ts); truth_p.append((v.x, v.y, v.z)); break
        elif topic == '/uas1/local_position/pose':
            p = m.pose.position; ekf.append((ts, np.asarray((p.x, p.y, p.z))))
        elif topic == '/uas1/state':
            armed.append((ts, m.armed, m.mode))
        elif topic == '/uas1/extended_state':
            landed.append((ts, m.landed_state))
    if not truth_t or not ekf:
        print(json.dumps(dict(error='missing ground truth or EKF samples', truth=len(truth_t), ekf=len(ekf))))
        return 1
    truth_p = np.asarray(truth_p)
    pairs = [(p, truth_p[min(bisect.bisect_left(truth_t, ts), len(truth_t)-1)]) for ts, p in ekf]
    e0, g0 = pairs[0]
    d = np.asarray([(p-e0)-(g-g0) for p, g in pairs])
    h, v = np.linalg.norm(d[:, :2], axis=1), d[:, 2]
    final_truth = truth_p[-1]
    out = dict(run=run.name, samples=dict(truth=len(truth_t), ekf=len(ekf)),
               ekf_minus_truth=dict(horizontal_median_m=round(float(np.median(h)), 3), horizontal_max_m=round(float(h.max()), 3),
                                    vertical_median_m=round(float(np.median(v)), 3), vertical_max_abs_m=round(float(np.abs(v).max()), 3),
                                    final_horizontal_m=round(float(h[-1]), 3), final_vertical_m=round(float(v[-1]), 3)),
               truth_final=dict(height_above_start_m=round(float(final_truth[2]-g0[2]), 3),
                                distance_to_H_centre_m=round(float(np.linalg.norm(final_truth[:2]-HOME_XY)), 3)),
               truth_max_altitude_m=round(float(truth_p[:, 2].max()-g0[2]), 2),
               last_fcu_state=dict(armed=armed[-1][1], mode=armed[-1][2]) if armed else None,
               last_landed_state=landed[-1][1] if landed else None)
    print(json.dumps(out, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main(Path(sys.argv[1])))
