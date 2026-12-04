"""A successful exposure/landing must not hide a frame failure during return."""
import importlib.util
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/navigation'))
spec=importlib.util.spec_from_file_location('reset_run_status',ROOT/'scripts/analysis/write_run_status.py')
status=importlib.util.module_from_spec(spec);spec.loader.exec_module(status)
from saada_sorties import commit


def test_final_stop_reason_keeps_failure_and_initial_return_reason(tmp_path):
    (tmp_path/'navigation.log').write_text('[MISSION] Stopping because: all_inspection_waypoints_and_revisits_completed\n[GEOFENCE] Emergency fallback: frame_sync_invalid: drift\n[MISSION] Incomplete\n')
    (tmp_path/'anomalies').mkdir()
    (tmp_path/'anomalies/inspection_report.json').write_text(json.dumps(dict(navigation=dict(
        initial_return_reason='all_inspection_waypoints_and_revisits_completed',
        landing_result=dict(status='landed_on_H',horizontal_error_m=.08)))))
    result=status.summarize(tmp_path,1,'succeeded')
    assert result['initial_return_reason']=='all_inspection_waypoints_and_revisits_completed'
    assert result['stop_reason']=='frame_sync_invalid: drift'
    assert result['return_result']['status']=='returned'
    assert result['mission']=='navigation_failed'


def test_checkpoint_retains_failure_and_allows_restart_after_safe_return_with_progress():
    checkpoint=dict(completed=[],failed=[])
    result=dict(verified_observations=[dict(coverage_key='key',image='preserved.jpg')],
        sortie=dict(selected_keys=['key'],total_keys=['key','next'],failed_keys=[]),
        navigation_failure_reason='frame_sync_invalid: drift',
        landing_result=dict(status='landed_on_H',horizontal_error_m=.08))
    commit(checkpoint,result)
    assert checkpoint['completed']==['key']
    assert checkpoint['observations'][0]['image']=='preserved.jpg'
    assert checkpoint['last_return']['confirmed']
    assert checkpoint['stop_cause'] is None
    assert checkpoint['sorties'][0]['navigation_failure_reason']=='frame_sync_invalid: drift'


def test_checkpoint_still_blocks_after_navigation_failure_without_safe_return():
    checkpoint=dict(completed=[],failed=[])
    result=dict(verified_observations=[dict(coverage_key='key',image='preserved.jpg')],
        sortie=dict(selected_keys=['key'],total_keys=['key','next'],failed_keys=[]),
        navigation_failure_reason='frame_sync_invalid: drift',
        landing_result=dict(status='outside_H',horizontal_error_m=2.))
    commit(checkpoint,result)
    assert checkpoint['completed']==['key']
    assert checkpoint['last_return']['confirmed'] is False
    assert checkpoint['stop_cause'].startswith('return_to_H_failed:')
