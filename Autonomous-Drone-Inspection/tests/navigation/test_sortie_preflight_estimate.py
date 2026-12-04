import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts' / 'navigation'))

from preflight_city_coverage import (  # noqa: E402
    CAPTURE_CYCLE_ALLOWANCE_S,
    estimate_sortie_flight_s,
    sortie_home_distance,
)


class SortiePreflightEstimateTests(unittest.TestCase):
    def test_counts_checked_transit_and_return_once_plus_measured_capture_allowance(self):
        report = {
            'routes': [
                {'start': (0., 0., 0.), 'points': [(3., 0., 0.)]},
                {'start': (3., 0., 0.), 'points': [(3., 4., 0.)]},
            ],
            'return_route': [(0., 4., 0.), (0., 0., 0.)],
        }
        plan = {'waypoints': [{'x': 3.}, {'x': 3.}]}

        estimate = estimate_sortie_flight_s(report, plan, 2.)

        self.assertEqual(CAPTURE_CYCLE_ALLOWANCE_S, 9.)
        self.assertAlmostEqual(70., estimate)
        self.assertAlmostEqual(7., sortie_home_distance(report, plan))

    def test_rejects_invalid_speed(self):
        with self.assertRaisesRegex(ValueError, 'positive and finite'):
            estimate_sortie_flight_s({'routes': [], 'return_route': []},
                                     {'waypoints': []}, 0.)


if __name__ == '__main__':
    unittest.main()
