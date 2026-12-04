"""Mock 6-condition values must never become an unlabelled results table."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT/f'scripts/{name}.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


class UnmeasuredMetrics(unittest.TestCase):
    def test_mock_rows_are_tagged_and_table_is_refused(self):
        sweep, table = load('run_6condition_sweep'), load('generate_table4_figure6')
        sweep.time.sleep = lambda *_: None
        with tempfile.TemporaryDirectory() as temp:
            sweeps, out = Path(temp)/'sweeps', Path(temp)/'out'
            sweep.run_sweep(str(sweeps), mock=True)
            summary = json.loads((sweeps/'sweep_summary.json').read_text())
            self.assertTrue(all(row['measured'] is False for row in summary.values()))
            with self.assertRaises(SystemExit) as refused:
                table.generate_table4_and_figure6(str(sweeps), str(out))
            self.assertIn('REFUSED', str(refused.exception))
            self.assertFalse((out/'table4_summary.json').exists())
            table.generate_table4_and_figure6(str(sweeps), str(out), allow_unmeasured=True)
            rows = json.loads((out/'table4_summary.json').read_text())
            self.assertTrue(all(r['measured'] is False and r['provenance'] == 'mock_constants_not_measured' for r in rows))

    def test_real_runner_is_not_faked(self):
        with self.assertRaises(RuntimeError):
            load('run_6condition_sweep').run_sweep(tempfile.mkdtemp(), mock=False)


if __name__ == '__main__':
    unittest.main()
