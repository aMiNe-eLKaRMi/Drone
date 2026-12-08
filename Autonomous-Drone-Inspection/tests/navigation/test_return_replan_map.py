"""A-05: map condition of the single return replan after a waypoint timeout.

Run full_inspection_20261207_032717_66439 (5 Dec mission 19767178): every depth
image was empty in open sky from t=818 s to 969 s, the OctoMap was therefore not
republished, and the replan was rejected at map_age=141 s although the depth
stream was 0.1 s old; the drone landed 22 m off H.
"""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/navigation'))
from safety.obstacle_freshness import return_replan_map_usable  # noqa: E402
import time  # noqa: E402
from types import SimpleNamespace as NS  # noqa: E402
from unittest.mock import Mock  # noqa: E402
from safety.ros_guard import NavigationGuard  # noqa: E402


def stalled_guard(map_age_s, depth_age_s, map_initialized=True):
    guard = NavigationGuard.__new__(NavigationGuard)
    now = time.monotonic()
    guard._return_timeout_replanned = False
    guard.pose_time = now
    guard.map_time = now - map_age_s
    guard.depth_time = None if depth_age_s is None else now - depth_age_s
    guard.map_stamp = 100.0 if map_initialized else None
    guard.travelled = []
    guard.config = {'navigation': {'pose_timeout': 2., 'map_timeout': 10.}}
    guard.map = NS(point_free=Mock(return_value=True), planning_map=Mock(return_value='snapshot'))
    guard.fence = NS(contains=Mock(return_value=True))
    guard.node = NS(get_logger=Mock(return_value=Mock()), _publish_status=Mock())
    guard.pool = NS(submit_search=Mock(return_value='future'), submit=Mock())
    return guard


class ReturnReplanMapTest(unittest.TestCase):
    def test_recent_map_is_usable(self):
        self.assertTrue(return_replan_map_usable(2.0, 10.0, True, 0.2))

    def test_unchanged_initialized_map_with_live_depth_is_usable(self):
        # The measured failure case.
        self.assertTrue(return_replan_map_usable(141.2, 10.0, True, 0.115))

    def test_dead_depth_stream_still_rejects(self):
        self.assertFalse(return_replan_map_usable(141.2, 10.0, True, 30.0))
        self.assertFalse(return_replan_map_usable(141.2, 10.0, True, float('inf')))

    def test_never_initialized_map_still_rejects(self):
        self.assertFalse(return_replan_map_usable(float('inf'), 10.0, False, 0.1))

    def test_guard_replans_in_the_measured_open_sky_case(self):
        guard = stalled_guard(map_age_s=141.2, depth_age_s=0.115)
        self.assertTrue(guard._replan_return_after_timeout((-6.5, 21.0, 14.2), (0., 0., 5.), 900.))
        guard.pool.submit_search.assert_called_once()

    def test_guard_still_fails_closed_without_live_depth(self):
        guard = stalled_guard(map_age_s=141.2, depth_age_s=None)
        self.assertFalse(guard._replan_return_after_timeout((-6.5, 21.0, 14.2), (0., 0., 5.), 900.))
        guard.pool.submit_search.assert_not_called()

    def test_clock_anomalies_reject(self):
        self.assertFalse(return_replan_map_usable(-1.0, 10.0, True, -0.5))


if __name__ == '__main__':
    unittest.main()
