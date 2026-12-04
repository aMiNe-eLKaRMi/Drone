#!/usr/bin/env python3
"""Read-only evidence extraction for the reported early-landing rosbag."""
import argparse
import csv
import json
import re
import sqlite3
from pathlib import Path
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message


def audit(run):
    if not (run/'bag/metadata.yaml').exists():
        raise RuntimeError('Bag is not finalized; stop the recorder before SQLite audits')
    navigation = (run/'navigation.log').read_text(errors='replace')
    log = run/'perception.log' if (run/'perception.log').exists() else run/'yolo.log'
    perception = log.read_text(errors='replace') if log.exists() else ''
    paths, validated, setpoints, topics = [],[],[],{}
    def xyz(p): return tuple(getattr(p,a) for a in 'xyz')
    for database in (run/'bag').glob('*.db3'):
        with sqlite3.connect(f'file:{database}?mode=ro',uri=True) as db:
            for topic_id,name,kind in db.execute('SELECT id,name,type FROM topics'):
                topics[name] = topics.get(name,0)+db.execute('SELECT count(*) FROM messages WHERE topic_id=?',(topic_id,)).fetchone()[0]
                if name not in ('/planner/coverage_path','/navigation/validated_path','/uas1/setpoint_position/local'):
                    continue
                cls = get_message(kind)
                for (data,) in db.execute('SELECT data FROM messages WHERE topic_id=? ORDER BY timestamp',(topic_id,)):
                    msg = deserialize_message(data,cls)
                    if name == '/uas1/setpoint_position/local':
                        setpoints.append(xyz(msg.pose.position))
                    elif name == '/planner/coverage_path':
                        paths = [xyz(p.pose.position) for p in msg.poses]
                    else:
                        validated.append([xyz(p.pose.position) for p in msg.poses])
    reached = navigation.count('[NAV] Arrived;')
    batteries = list(csv.DictReader((run/'analysis/battery.csv').open()))
    percentages = [100*float(row['percentage']) for row in batteries]
    endpoints = [path[-1] for path in validated if path]
    sent = [goal for goal in endpoints if any(sum((a-b)**2 for a,b in zip(goal,p))<1e-8 for p in setpoints)]
    return dict(run=run.name,inspection_waypoints_generated=len(paths),
        navigation_target_requests=navigation.count('[NAV] Requested waypoint:'),
        validated_routes=len(validated), validated_inspection_endpoints_sent=len(sent),
        px4_setpoint_messages=len(setpoints), inspection_waypoints_reached=reached,
        frames_captured=topics.get('/inspection/captured_frame',0),
        frames_processed=len(re.findall(r'\[(?:CAPTURE|YOLO)\] frame=\d+',perception)),
        inference_messages=topics.get('/inspection/inference_result',0),
        battery_start=percentages[0],battery_min=min(percentages),battery_end=percentages[-1],
        stopping_evidence=[line for line in navigation.splitlines() if any(s in line for s in
            ('first grid connector obstructed','[MISSION] Stopping because:','[MISSION] Incomplete:',
             '[MISSION] Landing','[NAV] Route changed','[MISSION] Coverage complete'))],
        battery_stop_logged='[BATTERY]' in navigation, timeout_logged=bool(re.search(r'\[.*(?:timeout|deadline).*',navigation,re.I)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    result = audit(args.run)
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
