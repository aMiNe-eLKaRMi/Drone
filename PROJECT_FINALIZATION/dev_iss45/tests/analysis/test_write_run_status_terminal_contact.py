"""The launcher fallback landing is a terminal result, including outside H."""
import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location(
    'terminal_contact_status',ROOT/'scripts/analysis/write_run_status.py')
status=importlib.util.module_from_spec(spec);spec.loader.exec_module(status)


def prepare_run(run, *, landing_status='outside_H', distance=133.3973615,
                confirmed=True):
    (run/'anomalies').mkdir()
    (run/'anomalies/inspection_report.json').write_text(json.dumps({'navigation':{
        'initial_return_reason':'operator_or_shutdown_abort',
        'inspection_waypoints_completed':5,
        'inspection_waypoints_generated':51,
        'coverage_keys_photographed':[],
        'sortie':{'selected_keys':[],'total_keys':[],'failed_keys':[]}}}))
    outcome={'status':landing_status,'horizontal_error_m':distance,
             'reason':'landing_outside_H' if landing_status=='outside_H' else None,
             'horizontal_limit_m':0.5}
    (run/'landing.log').write_text(
        '[MISSION] Physical contact and disarm verified; landing_result='+
        json.dumps(outcome,separators=(',',':'))+'\n')
    # This fixture represents a launched controller interrupted during flight;
    # without a startup marker summarize() correctly classifies it as a
    # preflight failure and never exercises terminal landing reconciliation.
    (run/'navigation.log').write_text(
        '[MISSION] STARTING -> TAKEOFF\n'
        '[MISSION] Stopping because: operator_or_shutdown_abort\n')
    events=[{'event':'landing_requested'}]
    if confirmed: events.append({'event':'landing_confirmed'})
    (run/'lifecycle.jsonl').write_text(''.join(json.dumps(item)+'\n' for item in events))


def test_exit_trap_contact_is_saved_as_terminal_outside_h_result(tmp_path):
    prepare_run(tmp_path)
    result=status.summarize(tmp_path,1,'csv_only')
    assert result['mission']=='runtime_failed'
    assert result['initial_return_reason']=='operator_or_shutdown_abort'
    assert result['landing_result']['status']=='outside_H'
    assert result['landing_result']['horizontal_error_m']==133.3973615
    assert result['landing_result_source']=='verified_exit_trap_contact'
    assert result['disarm_confirmed'] is True
    assert result['return_result']=={
        'status':'failed','reason':'landing_outside_H',
        'horizontal_error_m':133.3973615,'horizontal_limit_m':0.5}
    assert result['stop_reason']=='landing_outside_H'


def test_unconfirmed_cleanup_log_cannot_become_terminal_landing(tmp_path):
    prepare_run(tmp_path,confirmed=False)
    result=status.summarize(tmp_path,1,'csv_only')
    assert result['landing_result'] is None
    assert result['landing_result_source'] is None
    assert result['disarm_confirmed'] is False
    assert result['return_result']['status']=='pending'


def test_verified_cleanup_contact_overrides_stale_navigation_landing_summary(tmp_path):
    prepare_run(tmp_path)
    report=tmp_path/'anomalies/inspection_report.json'
    data=json.loads(report.read_text())
    data['navigation']['landing_result']={
        'status':'outside_H','horizontal_error_m':133.3973615,
        'reason':'landing_outside_H'}
    data['navigation']['disarm_confirmed']=False
    report.write_text(json.dumps(data))
    result=status.summarize(tmp_path,1,'csv_only')
    assert result['landing_result_source']=='verified_exit_trap_contact'
    assert result['disarm_confirmed'] is True
    assert result['landing_result']['status']=='outside_H'
    assert result['return_result']['status']=='failed'
