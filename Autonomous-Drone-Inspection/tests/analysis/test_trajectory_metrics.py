import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts/evaluation'))
from trajectory_metrics import metrics


def test_rigid_offset_is_no_error_and_known_noise_is_measured():
    t = np.arange(0, 60, .05)
    truth = np.column_stack([5*np.cos(t/8), 5*np.sin(t/8), 3+.2*t])
    yaw = t/8
    a = .7
    r = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    moved = truth @ r.T + [3, -2, 1]
    clean = metrics(t, moved, yaw+a, truth, yaw)
    assert clean['ate_rmse_m'] == clean['rpe_1s_rmse_m'] == clean['yaw_rmse_deg'] == 0
    rng = np.random.default_rng(1)
    noisy = metrics(t, moved+rng.normal(0, .1, moved.shape)*[0, 0, 1], yaw+a, truth, yaw)
    assert .09 < noisy['vertical_rmse_m'] < .11 and noisy['horizontal_rmse_m'] < .02
