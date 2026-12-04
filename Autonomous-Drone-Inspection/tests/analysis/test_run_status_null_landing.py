"""ISS-68: a run that never reached landing must still write its status."""
import json
import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts/analysis'))
import write_run_status as status


@pytest.mark.parametrize('landing, expected', [
    (None, 'preflight_failed'), ({}, 'preflight_failed'),
    ({'status': 'outside_H'}, 'landing_outside_H')])
def test_startup_failure_with_null_landing_is_recorded(tmp_path, monkeypatch, landing, expected):
    monkeypatch.setattr(status, 'summarize', lambda *a: {'mission': 'startup_failed', 'landing_result': landing})
    monkeypatch.setattr(sys, 'argv', ['x', str(tmp_path), '--exit-code', '1', '--export-status',
                                     'csv_only', '--failure-reason', 'preflight_failed'])
    monkeypatch.delenv('UAS_SORTIE_RESULT', raising=False)
    status.main()
    written = json.loads((tmp_path/'run_status.json').read_text())
    assert written['stop_reason'] == expected
    assert written['navigation_failure_reason'] == 'preflight_failed'
