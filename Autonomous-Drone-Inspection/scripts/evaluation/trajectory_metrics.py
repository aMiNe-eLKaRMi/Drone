#!/usr/bin/env python3
"""ATE / RPE / vertical / yaw error of EKF2 against Gazebo truth, per run.

Truth is read from the bag as an independent reference only. Both streams carry
simulation stamps; truth is interpolated at the EKF2 stamp. One rigid
alignment (yaw + translation, least squares) is applied for the ATE; RPE needs
none. Run with ROS sourced:
    trajectory_metrics.py LABEL=RUN_DIR [LABEL=RUN_DIR ...]
"""
import json
import sys
from pathlib import Path
import numpy as np


def align_se2(estimate, truth):
    """Yaw + translation mapping ``estimate`` onto ``truth`` (z: translation)."""
    ce, ct = estimate.mean(0), truth.mean(0)
    e, t = estimate-ce, truth-ct
    angle = np.arctan2((e[:, 0]*t[:, 1]-e[:, 1]*t[:, 0]).sum(), (e[:, :2]*t[:, :2]).sum())
    c, s = np.cos(angle), np.sin(angle)
    rotation = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.]])
    return e @ rotation.T + ct, angle


def wrap(a):
    return (a+np.pi) % (2*np.pi)-np.pi


def metrics(t, estimate, yaw_e, truth, yaw_t, delta_s=1.):
    aligned, angle = align_se2(estimate, truth)
    error = aligned-truth
    horizontal = np.hypot(error[:, 0], error[:, 1])
    norm = np.linalg.norm(error, axis=1)
    yaw = wrap(yaw_e+angle-yaw_t)
    j = np.searchsorted(t, t+delta_s)
    i = np.flatnonzero(j < len(t))
    j = j[i]
    ok = t[j]-t[i] < 1.5*delta_s
    i, j = i[ok], j[ok]
    rpe = np.linalg.norm((aligned[j]-aligned[i])-(truth[j]-truth[i]), axis=1)

    def rmse(v):
        return round(float(np.sqrt((v**2).mean())), 3)
    return dict(samples=len(t), duration_s=round(float(t[-1]-t[0]), 1),
                path_m=round(float(np.linalg.norm(np.diff(truth, axis=0), axis=1).sum()), 1),
                ate_rmse_m=rmse(norm), horizontal_rmse_m=rmse(horizontal),
                horizontal_p95_m=round(float(np.percentile(horizontal, 95)), 3),
                vertical_rmse_m=rmse(error[:, 2]), rpe_1s_rmse_m=rmse(rpe),
                yaw_rmse_deg=round(float(np.degrees(np.sqrt((yaw**2).mean()))), 2))


def load(run):
    import rosbag2_py
    from rclpy.serialization import deserialize_message
    from rosidl_runtime_py.utilities import get_message
    reader = rosbag2_py.SequentialReader()
    reader.open(rosbag2_py.StorageOptions(uri=str(Path(run)/'bag'), storage_id='sqlite3'),
                rosbag2_py.ConverterOptions('cdr', 'cdr'))
    types = {x.name: get_message(x.type) for x in reader.get_all_topics_and_types()}
    wanted = ['/gazebo/dynamic_pose', '/uas1/local_position/pose', '/uas1/state']
    reader.set_filter(rosbag2_py.StorageFilter(topics=wanted))
    truth, ekf, armed, span = [], [], False, []

    def row(stamp, p, q):
        return (stamp.sec+stamp.nanosec*1e-9, p.x, p.y, p.z,
                np.arctan2(2*(q.w*q.z+q.x*q.y), 1-2*(q.y*q.y+q.z*q.z)))
    while reader.has_next():
        topic, data, _ = reader.read_next()
        m = deserialize_message(data, types[topic])
        if topic == '/uas1/state':
            armed = m.armed
        elif topic == '/uas1/local_position/pose':
            ekf.append(row(m.header.stamp, m.pose.position, m.pose.orientation))
            if armed:
                span.append(ekf[-1][0])
        else:
            for tf in m.transforms:
                if tf.child_frame_id.endswith('x500_depth_0'):
                    truth.append(row(tf.header.stamp, tf.transform.translation, tf.transform.rotation))
                    break
    return np.array(truth), np.array(ekf), span


def evaluate(run):
    truth, ekf, span = load(run)
    if not span or not len(truth):
        return dict(error='no armed interval or no truth')
    ekf = ekf[(ekf[:, 0] >= span[0]) & (ekf[:, 0] <= span[-1])]
    ekf = ekf[(ekf[:, 0] >= truth[0, 0]) & (ekf[:, 0] <= truth[-1, 0])]
    t = ekf[:, 0]
    reference = np.column_stack([np.interp(t, truth[:, 0], truth[:, k]) for k in (1, 2, 3)])
    yaw = np.interp(t, truth[:, 0], np.unwrap(truth[:, 4]))
    return metrics(t, ekf[:, 1:4], ekf[:, 4], reference, yaw)


if __name__ == '__main__':
    for item in sys.argv[1:]:
        label, run = item.split('=', 1)
        print(json.dumps(dict(profile=label, run=Path(run).name, **evaluate(run))))
