#!/usr/bin/env python3
"""Keep mission outcome independent from video encoding and camera motion."""
import argparse
import json
import re
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'navigation'))
from flight_gates import return_outcome
from exterior_coverage import building_progress


def verified_cleanup_landing(run):
    """Read a terminal contact result from the EXIT-trap landing helper.

    The navigation node can be interrupted before it writes its mission
    summary.  The shutdown helper independently waits for fresh MAVROS
    landed/disarmed state and, for Saada ground-truth navigation, settled
    physical contact.  Only accept its structured result when both its log
    and lifecycle record say that this verification completed.
    """
    log_path=run/'landing.log'
    lifecycle_path=run/'lifecycle.jsonl'
    if not log_path.is_file() or not lifecycle_path.is_file():
        return None
    log=log_path.read_text(errors='replace')
    if 'Physical contact and disarm verified;' not in log:
        return None
    events=[]
    try:
        events=[json.loads(line).get('event') for line in lifecycle_path.read_text().splitlines() if line.strip()]
    except (OSError,json.JSONDecodeError):
        return None
    if 'landing_confirmed' not in events or 'landing_requested' not in events:
        return None
    match=re.search(r'Physical contact and disarm verified; landing_result=(\{[^\n]*\})',log)
    if not match:
        return None
    try:
        landing=json.loads(match.group(1))
    except json.JSONDecodeError:
        return None
    if landing.get('status') not in {'landed_on_H','outside_H'}:
        return None
    distance=landing.get('horizontal_error_m')
    if not isinstance(distance,(int,float)):
        return None
    expected='landed_on_H' if distance < .5 else 'outside_H'
    if landing['status']!=expected:
        return None
    return landing


def verified_sensor_exit_contact(run):
    """Sensor profile: the EXIT trap verified fresh ON_GROUND, disarm and a
    settled EKF estimate, but leaves the H verdict to the navigation gate."""
    try:
        log=(run/'landing.log').read_text(errors='replace')
        events=[json.loads(line).get('event') for line in (run/'lifecycle.jsonl').read_text().splitlines() if line.strip()]
    except (OSError,json.JSONDecodeError):
        return False
    match=re.search(r'Physical contact and disarm verified; landing_result=(\{[^\n]*\})',log)
    if not match or 'landing_confirmed' not in events or 'landing_unconfirmed' in events:
        return False
    try:
        result=json.loads(match.group(1))
    except json.JSONDecodeError:
        return False
    return result.get('status')=='landed' and result.get('source')=='sensor_exit_trap'


def summarize(run, exit_code, export_status):
    log = (run/'navigation.log').read_text(errors='replace') if (run/'navigation.log').exists() else ''
    report_path = run/'anomalies/inspection_report.json'
    inspection = json.loads(report_path.read_text()) if report_path.exists() else {}
    navigation = inspection.get('navigation', {})
    first=re.search(r'\[MISSION\] Stopping because: ([^\n]+)',log)
    reason = navigation.get('initial_return_reason') or (first.group(1).strip() if first else None) or navigation.get('stop_reason') or None
    failure_match=re.search(r'\[GEOFENCE\] Emergency fallback: ([^\n]+)',log)
    failure_reason=navigation.get('navigation_failure_reason') or (failure_match.group(1).strip() if failure_match else None)
    # The EXIT trap runs after the controller can fail or be interrupted. Its
    # measured contact/disarm result is later and stronger evidence than an
    # earlier navigation summary that may only say "outside_H" and omit
    # whether the vehicle finally disarmed.
    cleanup_landing=verified_cleanup_landing(run)
    if cleanup_landing is not None:
        landing=cleanup_landing
        landing_source='verified_exit_trap_contact'
    else:
        landing=navigation.get('landing_result')
        landing_source='navigation_summary' if landing else None
        # ISS-29: two independent verifications, both required: the sensor
        # navigation gate (fresh PX4 ON_GROUND + disarm, settled estimate,
        # consistent height, distance to H) AND the EXIT trap contact/disarm.
        if (isinstance(landing,dict) and landing.get('source')=='sensor_profile' and
                landing.get('status') in {'landed_on_H','outside_H'} and verified_sensor_exit_contact(run)):
            landing_source='sensor_gate_and_verified_exit_trap'
    if landing is None and 'landed_outside_H' in log:
        landing=dict(status='unverified',logged_status='outside_H',reason='legacy verdict; final physical settling was not checked')
    sortie=navigation.get('sortie')
    plan_path=run/'coverage_plan.json'
    plan=json.loads(plan_path.read_text()) if plan_path.exists() else {}
    if sortie and plan_path.exists():
        sortie=dict(sortie,total_keys=plan.get('sortie',{}).get('total_keys',[]))
    photographed=set(navigation.get('coverage_keys_photographed',[]))
    capture_dir=run/'inspection_frames'
    has_capture=bool(list(capture_dir.glob('*.jpg'))) if capture_dir.is_dir() else False
    pid_path=run/'navigation.log.pid'
    try:
        pid_text=pid_path.read_text().strip()
        controller_pid=bool(pid_text.isdigit() and int(pid_text)>1)
    except OSError:
        controller_pid=False
    stages_path=run/'stages.jsonl'
    try:
        stages=[json.loads(line).get('stage') for line in stages_path.read_text().splitlines() if line.strip()]
    except (OSError,json.JSONDecodeError):
        stages=[]
    controller_started=controller_pid or any(stage in {'navigation_launch_ready','mission_started'} for stage in stages)
    startup_incomplete=(exit_code not in (0,130,124) and not controller_started and not has_capture and
        not any(marker in log for marker in ('[MISSION] STARTING','[MISSION] Mission complete','[MISSION] Incomplete','[MISSION] Takeoff')))
    completed_ids=[w['waypoint_id'] for w in plan.get('waypoints',[]) if w.get('coverage_key') in photographed]
    buildings=building_progress(plan,completed_ids,completed_ids)
    diagnostic_only = '[DIAGNOSTIC] Communication preflight passed; diagnostic_no_arm=true' in log
    if diagnostic_only:
        mission = 'diagnostic_only'
        reason = 'ground_sensor_diagnostic_complete'
        failure_reason = None
    elif exit_code == 130 and not log.strip():
        # A controlled cleanup before navigation produced any log is a safe
        # startup interruption, not an in-flight operator stop. Keep the
        # absent landing location unconfirmed; the startup retry gate still
        # requires disarmed, terminal cleanup and no active SITL processes.
        mission = 'startup_failed'
        failure_reason = failure_reason or 'navigation_launch_not_started'
    elif ('Communication preflight did not pass; refusing to arm' in log and
          'Drone ARMED and in OFFBOARD mode' not in log and '"armed": true' not in log):
        # Run 20261130_204455_30401: the communication preflight (depth chain
        # silent) refused to arm. The vehicle never left the H; this is a
        # start failure, not a landing failure (ISS-41).
        mission = 'startup_failed'
        failure_reason = 'communication_preflight_refused_arming'
    elif exit_code == 130:
        mission = 'operator_stop'
    elif '[MISSION] Mission complete' in log:
        mission = 'succeeded'
    elif '[MISSION] Incomplete' in log or 'Takeoff failed' in log:
        mission = 'navigation_failed'
    elif exit_code == 124:
        mission = 'timeout'
    elif startup_incomplete:
        # Bootstrap diagnostics may already have reached the transport log;
        # without a controller PID or a mission-start stage the flight never
        # started and the safe startup retry gate is the correct recovery path.
        mission = 'startup_failed'
        transport=(run/'navigation_launch_transport.log').read_text(errors='replace').strip() if (run/'navigation_launch_transport.log').exists() else ''
        failure_reason=(transport.splitlines()[-1].strip() if transport else 'navigation_launch_not_started')
    else:
        mission = 'startup_failed' if not log.strip() else 'runtime_failed'
        if mission == 'startup_failed':
            transport=(run/'navigation_launch_transport.log').read_text(errors='replace').strip() if (run/'navigation_launch_transport.log').exists() else ''
            failure_reason=(transport.splitlines()[-1].strip() if transport else
                            failure_reason or 'navigation_launch_not_started')
    return_result=return_outcome(landing)
    # A sortie ended by its planned battery/time return, then landed on H and
    # disarmed, is a successful sortie even if selected points remain: they
    # stay pending for the next sortie (run 205752: 123 photos, return at 27 %).
    planned_return=(str(reason or '').startswith(('battery_return_reserve','sortie_time_budget_return','host_memory_reserve'))
        # Every selected point photographed (run 011237: 131/131, failed=0);
        # an unresolved YOLO revisit or skipped intermediate target must not
        # turn a completed, safely landed sortie into a failure.
        or (str(reason or '').startswith('all_inspection_waypoints') and
            navigation.get('inspection_waypoints_generated',0)>0 and
            navigation.get('inspection_waypoints_completed',0)==navigation.get('inspection_waypoints_generated',0)))
    if (mission=='navigation_failed' and planned_return and not failure_reason and
            return_result.get('status')=='returned' and
            (landing or {}).get('status')=='landed_on_H' and
            isinstance((landing or {}).get('horizontal_error_m'),(int,float)) and landing['horizontal_error_m']<=.5 and
            landing_source in {'verified_exit_trap_contact','sensor_gate_and_verified_exit_trap'}):
        mission='succeeded'
    # Armed at least once? A sortie aborted before arming (e.g. PX4 "Arming
    # denied: barometer 0 missing", run 201543) never left H and must not
    # report a successful return.
    armed_seen = ('Drone ARMED and in OFFBOARD mode' in log or '"armed": true' in log)
    # Positive evidence only: the arming phase was reached and no armed state
    # was ever logged. Logs without these markers keep the previous meaning.
    never_armed = (('[Startup] Arming vehicle' in log or 'startup_OFFBOARD_not_confirmed' in log)
                   and not armed_seen)
    flight_attempted = mission != 'startup_failed' and not diagnostic_only and not never_armed
    if mission == 'startup_failed' or (not flight_attempted and not diagnostic_only):
        # The vehicle never left H: a contact on H is its resting state, not a
        # return. Run 191852 reported return_result=returned before takeoff.
        return_result={'status':'not_attempted','reason':None,
                       'horizontal_error_m':None,'horizontal_limit_m':0.5}
    if diagnostic_only:
        return_result={'status':'not_attempted','reason':'ground_sensor_diagnostic_complete',
                       'horizontal_error_m':None,'horizontal_limit_m':0.5}
    completed=navigation.get('inspection_waypoints_completed',0)
    generated=navigation.get('inspection_waypoints_generated',0)
    inspection_completed=bool(generated) and completed==generated
    quality_path = run/'analysis/video_quality.json'
    simulation_path = run/'simulation_time.json'
    cleanup_disarm_confirmed=landing_source in {'verified_exit_trap_contact','sensor_gate_and_verified_exit_trap'}
    if landing_source=='navigation_summary':
        cleanup_disarm_confirmed=bool(navigation.get('disarm_confirmed'))
    return dict(mission=mission, stop_reason=return_result['reason'] or failure_reason or reason,
                navigation_failure_reason=failure_reason,
                inspection_result=dict(status='completed' if inspection_completed else 'incomplete',completed_points=completed,planned_points=generated),
                return_result=return_result,buildings_visited=buildings['buildings_visited'],
                buildings_inspected=buildings['buildings_complete'],
                buildings_completely_covered=buildings['buildings_complete'], exit_code=exit_code,
                run=str(run),
                simulation_time=json.loads(simulation_path.read_text()) if simulation_path.exists() else None,
                initial_return_reason=reason,landing_result=landing,
                flight_attempted=flight_attempted,
                landing_result_source=landing_source,
                disarm_confirmed=cleanup_disarm_confirmed,
                coverage_keys_photographed=navigation.get('coverage_keys_photographed',[]),
                sortie=sortie,asset_sha256=navigation.get('asset_sha256'),
                source_configuration_sha256=navigation.get('source_configuration_sha256'),
                export=export_status, video_quality=json.loads(quality_path.read_text()) if quality_path.exists() else None,
                video_path='analysis/camera_color_image_raw.mp4' if (run/'analysis/camera_color_image_raw.mp4').exists() else None)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('run',type=Path); p.add_argument('--exit-code',type=int,required=True)
    p.add_argument('--export-status',required=True,choices=['not_attempted','succeeded','failed','no_finalized_bag','recorder_close_failed','csv_only'])
    p.add_argument('--failure-reason',default=None,
                   help='launcher/supervisor failure reason recorded independently of the return/landing result')
    a=p.parse_args();result=summarize(a.run,a.exit_code,a.export_status)
    if a.failure_reason:
        result['navigation_failure_reason']=a.failure_reason
        if result.get('mission')=='startup_failed':
            result['stop_reason']=a.failure_reason
        if (result.get('landing_result') or {}).get('status')=='outside_H':
            result['stop_reason']='landing_outside_H'
    (a.run/'run_status.json').write_text(json.dumps(result,indent=2)+'\n')
    if os.environ.get('UAS_SORTIE_RESULT'):
        Path(os.environ['UAS_SORTIE_RESULT']).write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':main()
