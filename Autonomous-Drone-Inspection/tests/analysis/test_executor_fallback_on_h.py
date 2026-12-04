"""Sortie ended by a navigation safety fallback but landed ON H (29 Nov run 154313)."""
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts'))
import appdrone_executor as executor


def status(photographed, landing='landed_on_H', error=0.033, disarm=True):
    return {'mission': 'navigation_failed', 'export': 'csv_only',
            'navigation_failure_reason': 'frame_sync_invalid: physical:no_acquisition_interpolation_bracket',
            'landing_result': {'status': landing, 'horizontal_error_m': error}, 'disarm_confirmed': disarm,
            'coverage_keys_photographed': ['k']*photographed}


class FallbackOnH(unittest.TestCase):
    def reconcile(self, run_status, complete):
        conn = sqlite3.connect(':memory:'); conn.row_factory = sqlite3.Row
        conn.execute('CREATE TABLE missions (id, state, pid, checkpoint_path, updated, snapshot, error)')
        conn.execute("INSERT INTO missions VALUES ('m1','running',4242,'/nonexistent/checkpoint.json',0,'{}','')")
        snap = {'runs': [{'run_id': 'full_inspection_20261129_154313_29508', 'run_status': run_status,
                          'mission_summary': {'inspection_completed': False}}]}
        with tempfile.TemporaryDirectory() as temp, \
                mock.patch.object(executor, 'ROOT', Path(temp)), \
                mock.patch.object(executor, 'process_alive', return_value=False), \
                mock.patch.object(executor, 'run_snapshot', return_value=snap), \
                mock.patch.object(executor, '_checkpoint_campaign_complete', return_value=complete):
            (Path(temp)/'rosbags/app_missions/m1').mkdir(parents=True)
            row = conn.execute("SELECT * FROM missions WHERE id='m1'").fetchone()
            row = executor.reconcile(conn, row)
            events = [json.loads(l)['event'] for l in (Path(temp)/'rosbags/app_missions/m1/lifecycle.jsonl').read_text().splitlines()]
        return row['state'], events

    def test_complete_building_after_fallback_on_h_is_finished(self):
        state, events = self.reconcile(status(89), complete=True)
        self.assertEqual(state, 'finished')
        self.assertIn('safety_fallback_landed_on_H', events)

    def test_incomplete_building_with_progress_queues_next_sortie(self):
        self.assertEqual(self.reconcile(status(12), complete=False)[0], 'queued')

    def test_no_progress_does_not_loop(self):
        self.assertNotIn(self.reconcile(status(0), complete=False)[0], ('queued', 'finished'))

    def test_outside_h_still_requires_explicit_recovery(self):
        self.assertEqual(self.reconcile(status(23, landing='outside_H', error=38.4), complete=False)[0], 'recovery_required')

    def test_not_disarmed_is_never_resumed(self):
        self.assertNotIn(self.reconcile(status(23, disarm=False), complete=False)[0], ('queued', 'finished'))


if __name__ == '__main__':
    unittest.main()
