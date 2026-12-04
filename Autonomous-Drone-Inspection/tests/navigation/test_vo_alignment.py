"""Phase 3: visual-odometry alignment and gating (no ROS, no ground truth)."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/navigation'))
from vo_alignment import (Alignment, Gate, LOST_COVARIANCE, REALIGN_STABLE_SAMPLES,
                          quat_yaw, yaw_of)


def feed(gate, start, count, position=lambda k: (0.1 * k, 0.0, 0.0), yaw=0.0, cov=0.01, ekf=None, still=True, dt=0.1):
    out = []
    for k in range(count):
        t = start + k * dt
        out.append(gate.offer(t, t + 0.05, position(k), quat_yaw(yaw), cov, ekf, still))
    return out


class AlignmentTest(unittest.TestCase):
    def test_alignment_maps_vo_origin_onto_ekf_pose_with_yaw(self):
        a = Alignment.from_pair((10.0, -5.0, 0.2), quat_yaw(math.pi / 2), (0.0, 0.0, 0.0), quat_yaw(0.0))
        self.assertAlmostEqual(a.yaw, math.pi / 2)
        x, y, z = a.position((1.0, 0.0, 0.0))     # 1 m forward in VO = +y in local
        self.assertAlmostEqual(x, 10.0); self.assertAlmostEqual(y, -4.0); self.assertAlmostEqual(z, 0.2)
        self.assertAlmostEqual(yaw_of(a.orientation(quat_yaw(0.3))), math.pi / 2 + 0.3)


class GateTest(unittest.TestCase):
    EKF = ((0.0, 0.0, 0.0), quat_yaw(0.0))

    def test_nothing_is_sent_before_a_still_aligned_start(self):
        gate = Gate()
        out = feed(gate, 0.0, REALIGN_STABLE_SAMPLES - 1, ekf=self.EKF)
        self.assertTrue(all(o is None for o in out))
        moving = Gate()
        self.assertTrue(all(o is None for o in feed(moving, 0.0, 20, ekf=self.EKF, still=False)))

    def test_aligned_samples_are_published(self):
        gate = Gate()
        out = feed(gate, 0.0, REALIGN_STABLE_SAMPLES + 5, ekf=self.EKF)
        self.assertIsNotNone(out[-1])
        self.assertEqual(gate.counts['accepted'], 6)

    def test_lost_tracking_is_never_sent_and_realigns_after_stable_tracking(self):
        gate = Gate()
        feed(gate, 0.0, REALIGN_STABLE_SAMPLES + 2, ekf=self.EKF)
        self.assertIsNone(gate.offer(5.0, 5.01, (0, 0, 0), quat_yaw(0), LOST_COVARIANCE, self.EKF, False))
        self.assertTrue(gate.lost)
        # RTAB-Map restarts its frame at (0,0,0); EKF2 meanwhile is at (3, 1, 4).
        ekf_now = ((3.0, 1.0, 4.0), quat_yaw(0.2))
        out = feed(gate, 6.0, REALIGN_STABLE_SAMPLES + 1, position=lambda k: (0.0, 0.0, 0.0),
                   yaw=0.0, ekf=ekf_now, still=False)
        self.assertEqual(gate.counts['realigned'], 1)
        position, _ = out[-1]
        self.assertAlmostEqual(position[0], 3.0); self.assertAlmostEqual(position[2], 4.0)

    def test_stale_and_jumping_samples_are_rejected(self):
        gate = Gate()
        feed(gate, 0.0, REALIGN_STABLE_SAMPLES + 1, ekf=self.EKF)
        self.assertIsNone(gate.offer(10.0, 11.0, (1.0, 0, 0), quat_yaw(0), 0.01, self.EKF, True))
        self.assertEqual(gate.counts['stale'], 1)
        # After a long gap nothing is trusted: realignment is required.
        self.assertIsNone(gate.offer(10.1, 10.12, (50.0, 0, 0), quat_yaw(0), 0.01, self.EKF, True))
        self.assertEqual(gate.counts['gap'], 1)
        self.assertTrue(gate.lost)
        # A jump between consecutive samples is rejected.
        fresh = Gate()
        feed(fresh, 0.0, REALIGN_STABLE_SAMPLES + 1, ekf=self.EKF)
        self.assertIsNone(fresh.offer(1.1, 1.12, (40.0, 0, 0), quat_yaw(0), 0.01, self.EKF, True))
        self.assertEqual(fresh.counts['jump'], 1)
        self.assertTrue(fresh.lost)

    def test_zero_quaternion_reset_counts_as_lost(self):
        gate = Gate()
        feed(gate, 0.0, REALIGN_STABLE_SAMPLES + 1, ekf=self.EKF)
        self.assertIsNone(gate.offer(3.0, 3.01, (0, 0, 0), (0.0, 0.0, 0.0, 0.0), 0.01, self.EKF, True))
        self.assertTrue(gate.lost)


if __name__ == '__main__':
    unittest.main()


def test_ekf_history_pairs_a_late_vo_sample_with_its_own_instant():
    from vo_alignment import EkfHistory
    history = EkfHistory()
    for i in range(60):
        history.add(10 + i/30, (i/30, 0., 0.), (0., 0., 0., 1.))
    latest = 10 + 59/30
    position, _ = history.at(latest - .3)
    assert abs(position[0] - (latest - .3 - 10)) < .03
    assert history.at(latest + 1.) is None
    assert history.at(5.) is None
    assert history.still() is False


def test_ekf_history_still_needs_a_full_quiet_window():
    from vo_alignment import EkfHistory
    history = EkfHistory()
    history.add(1., (0., 0., 0.), (0., 0., 0., 1.))
    assert history.still() is False
    for i in range(1, 60):
        history.add(1. + i/30, (.02 * (i % 2), 0., 0.), (0., 0., 0., 1.))
    assert history.still() is True
    history.add(3.1, (.5, 0., 0.), (0., 0., 0., 1.))
    assert history.still() is False
