import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    'write_run_status', ROOT / 'scripts/analysis/write_run_status.py')
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class GroundDiagnosticRunStatusTest(unittest.TestCase):
    def test_ground_sensor_diagnostic_is_not_reported_as_a_flight_or_landing(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / 'navigation.log').write_text(
                '[DIAGNOSTIC] Communication preflight passed; diagnostic_no_arm=true; '
                'vehicle remains disarmed and no takeoff command will be sent.\n')
            status = MODULE.summarize(run, 0, 'csv_only')
        self.assertEqual(status['mission'], 'diagnostic_only')
        self.assertEqual(status['return_result']['status'], 'not_attempted')
        self.assertIsNone(status['landing_result'])
        self.assertEqual(status['inspection_result']['planned_points'], 0)


if __name__ == '__main__':
    unittest.main()
