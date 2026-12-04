import importlib.util
from pathlib import Path
import unittest


MODULE_PATH = Path(__file__).resolve().parents[2] / 'scripts/navigation/safety/battery_reserve.py'
SPEC = importlib.util.spec_from_file_location('battery_reserve', MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class BatteryReserveTests(unittest.TestCase):
    def test_nominal_fifteen_percent_is_kept_when_return_fits_reserve(self):
        self.assertEqual(MODULE.return_trigger_percent(15, 10, 30, 1200, 20), 15)

    def test_return_reserve_raises_trigger_without_changing_nominal_or_critical(self):
        self.assertAlmostEqual(MODULE.return_trigger_percent(15, 10, 173, 1200, 20), 26.0833333333)

    def test_missing_model_or_plan_falls_back_to_nominal_threshold(self):
        self.assertEqual(MODULE.return_trigger_percent(15, 10, None, 1200, 20), 15)
        self.assertEqual(MODULE.return_trigger_percent(15, 10, 173, None, 20), 15)

    def test_invalid_inputs_are_rejected(self):
        for args in ((15, 10, -1, 1200, 0), (15, 10, 10, 0, 0),
                     (15, 15, 10, 1200, 0), (15, 10, 10, 1200, -1)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                MODULE.return_trigger_percent(*args)


if __name__ == '__main__':
    unittest.main()
