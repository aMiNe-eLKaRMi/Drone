"""A run that never left H must not report a successful return."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/analysis'))
import write_run_status as status


class NotFlownStatusTests(unittest.TestCase):
    def test_startup_failure_reports_return_not_attempted(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run/'landing.log').write_text(
                '[INFO] [1.0] [inspection_shutdown_landing]: [MISSION] Physical contact and disarm verified; '
                'landing_result={"status":"landed_on_H","horizontal_error_m":0.0,"vertical_error_m":0.0}\n')
            (run/'lifecycle.jsonl').write_text('{"event":"landing_requested"}\n{"event":"landing_confirmed"}\n')
            (run/'stages.jsonl').write_text('{"stage":"alignment_ready"}\n')
            result = status.summarize(run, 1, 'not_attempted')
            self.assertEqual(result['mission'], 'startup_failed')
            self.assertFalse(result['flight_attempted'])
            self.assertEqual(result['return_result']['status'], 'not_attempted')


if __name__ == '__main__':
    unittest.main()
