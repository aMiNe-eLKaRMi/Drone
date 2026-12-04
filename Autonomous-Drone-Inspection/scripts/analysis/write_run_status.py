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


def summarize(run, exit_code, export_status):
    log = (run/'navigation.log').read_text(errors='replace') if (run/'navigation.log').exists() else ''
    report_path = run/'anomalies/inspection_report.json'
    inspection = json.loads(report_path.read_text()) if report_path.exists() else {}
    navigation = inspection.get('navigation', {})
    first=re.search(r'\[MISSION\] Stopping because: ([^\n]+)',log)
    reason = navigation.get('initial_return_reason') or (first.group(1).strip() if first else None) or navigation.get('stop_reason') or None
    failure_match=re.search(r'\[GEOFENCE\] Emergency fallback: ([^\n]+)',log)
    failure_reason=navigation.get('navigation_failure_reason') or (failure_match.group(1).strip() if failure_match else None)
    landing=navigation.get('landing_result')
    if landing is None and 'landed_outside_H' in log:
        landing=dict(status='unverified',logged_status='outside_H',reason='legacy verdict; final physical settling was not checked')
    sortie=navigation.get('sortie')
    plan_path=run/'coverage_plan.json'
    plan=json.loads(plan_path.read_text()) if plan_path.exists() else {}
    if sortie and plan_path.exists():
        sortie=dict(sortie,total_keys=plan.get('sortie',{}).get('total_keys',[]))
    photographed=set(navigation.get('coverage_keys_photographed',[]))
    completed_ids=[w['waypoint_id'] for w in plan.get('waypoints',[]) if w.get('coverage_key') in photographed]
    buildings=building_progress(plan,completed_ids,completed_ids)
    if exit_code == 130:
        mission = 'operator_stop'
    elif '[MISSION] Mission complete' in log:
        mission = 'succeeded'
    elif '[MISSION] Incomplete' in log or 'Takeoff failed' in log:
        mission = 'navigation_failed'
    elif exit_code == 124:
        mission = 'timeout'
    else:
        mission = 'startup_failed' if not log else 'runtime_failed'
    return_result=return_outcome(landing)
    completed=navigation.get('inspection_waypoints_completed',0)
    generated=navigation.get('inspection_waypoints_generated',0)
    inspection_completed=bool(generated) and completed==generated
    quality_path = run/'analysis/video_quality.json'
    simulation_path = run/'simulation_time.json'
    return dict(mission=mission, stop_reason=return_result['reason'] or failure_reason or reason,
                navigation_failure_reason=failure_reason,
                inspection_result=dict(status='completed' if inspection_completed else 'incomplete',completed_points=completed,planned_points=generated),
                return_result=return_result,buildings_visited=buildings['buildings_visited'],
                buildings_inspected=buildings['buildings_complete'],
                buildings_completely_covered=buildings['buildings_complete'], exit_code=exit_code,
                run=str(run),
                simulation_time=json.loads(simulation_path.read_text()) if simulation_path.exists() else None,
                initial_return_reason=reason,landing_result=landing,
                coverage_keys_photographed=navigation.get('coverage_keys_photographed',[]),
                sortie=sortie,asset_sha256=navigation.get('asset_sha256'),
                source_configuration_sha256=navigation.get('source_configuration_sha256'),
                export=export_status, video_quality=json.loads(quality_path.read_text()) if quality_path.exists() else None,
                video_path='analysis/camera_color_image_raw.mp4' if (run/'analysis/camera_color_image_raw.mp4').exists() else None)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('run',type=Path); p.add_argument('--exit-code',type=int,required=True)
    p.add_argument('--export-status',required=True,choices=['not_attempted','succeeded','failed','no_finalized_bag','recorder_close_failed','csv_only'])
    a=p.parse_args();result=summarize(a.run,a.exit_code,a.export_status)
    (a.run/'run_status.json').write_text(json.dumps(result,indent=2)+'\n')
    if os.environ.get('UAS_SORTIE_RESULT'):
        Path(os.environ['UAS_SORTIE_RESULT']).write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':main()
