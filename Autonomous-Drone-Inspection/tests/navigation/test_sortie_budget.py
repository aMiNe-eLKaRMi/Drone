import importlib.util
from pathlib import Path
import unittest


MODULE_PATH = Path(__file__).resolve().parents[2] / 'scripts/navigation/sortie_budget.py'
SPEC = importlib.util.spec_from_file_location('sortie_budget', MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class SortieBudgetTests(unittest.TestCase):
    def test_normal_saada_uses_battery_calibrated_ceiling(self):
        self.assertEqual(MODULE.resolve_sortie_flight_budget('residence_saada'), 2200.0)

    def test_explicit_test_mode_remains_bounded(self):
        self.assertEqual(MODULE.resolve_sortie_flight_budget('residence_saada', test_mode=True), 600.0)
        with self.assertRaisesRegex(ValueError, 'may not exceed 600'):
            MODULE.resolve_sortie_flight_budget('residence_saada', test_mode=True, override=1200)

    def test_other_profiles_keep_their_configured_budget(self):
        self.assertEqual(MODULE.resolve_sortie_flight_budget('other', configured=480), 480.0)

    def test_invalid_budgets_are_rejected(self):
        for value in ('not-a-number', 45, float('nan'), float('inf')):
            with self.subTest(value=value), self.assertRaises(ValueError):
                MODULE.resolve_sortie_flight_budget('residence_saada', override=value)


if __name__ == '__main__':
    unittest.main()
