#!/usr/bin/env python3
"""Offline evidence/recovery audit using saved ROS CSV and runtime collisions."""
import argparse
import csv
import json
from pathlib import Path
import re
import sqlite3
import struct
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'navigation'))
from safety.config import load_config
from safety.collisions import navigation_boxes
from safety.obstacles import ObstacleMap
from safety.geofence import Geofence
from capture_evidence import verify_run,sha256,source_digest


def audit(run):
    run=Path(run).resolve();cfg=load_config(run/'navigation_config.yaml')
    metadata=json.loads((run/'environment.metadata.json').read_text())
    plan=json.loads((run/'coverage_plan.json').read_text())
    log=(run/'navigation.log').read_text(errors='replace')
    triggers=[]
    for line in log.splitlines():
        if '[RECOVERY_TRIGGER] ' in line:
            item=json.loads(line.split('[RECOVERY_TRIGGER] ',1)[1]);triggers.append(item)
    connection=sqlite3.connect(f'file:{run/"bag/bag_0.db3"}?mode=ro',uri=True)
    start=connection.execute('select min(timestamp) from messages').fetchone()[0]/1e9
    rows=connection.execute("select m.timestamp,m.data from messages m join topics t on m.topic_id=t.id where t.name='/clock' order by m.timestamp").fetchall()
    clocks=[(t/1e9,struct.unpack_from('<iI',data,4)) for t,data in rows]
    clock_ratio=((clocks[-1][1][0]+clocks[-1][1][1]/1e9)-(clocks[0][1][0]+clocks[0][1][1]/1e9))/(clocks[-1][0]-clocks[0][0]) if len(clocks)>1 else None
    connection.close()
    def nearest(name,t):
        values=list(csv.DictReader((run/'analysis'/name).open()))
        item=min(values,key=lambda v:abs(float(v['time_s'])-t))
        return dict(values={k:float(v) for k,v in item.items()},receipt_skew_s=abs(float(item['time_s'])-t))
    for trigger in triggers:
        t=trigger['wall_time']-start
        trigger['physical_velocity_nearest']=nearest('navigation_velocity.csv',t)
        trigger['local_pose_nearest']=nearest('local_position.csv',t)
        lines=[line for line in log.splitlines() if '[COMMAND]' in line and
               float(re.search(r'\[([0-9]+\.[0-9]+)\]',line).group(1))<=trigger['wall_time']]
        trigger['last_logged_command']=lines[-1] if lines else None
    fence=Geofence(cfg['geofence']);obstacles=ObstacleMap(cfg,navigation_boxes(cfg,run/'environment.glb'))
    spawn=tuple(a+b for a,b in zip(cfg['spawn_pose'][:3],cfg['world_to_odom']))
    home=tuple(cfg['mission']['takeoff'])
    segments=[];last=home
    for view in plan['waypoints']:
        for point in view.get('validated_route',[]):
            segments.append(dict(start=last,end=point,free=obstacles.segment_free(last,point),
                                 endpoint_safe=fence.contains(point,safe=True)))
            last=point
    for point in plan.get('return_route') or []:
        segments.append(dict(start=last,end=point,free=obstacles.segment_free(last,point),endpoint_safe=fence.contains(point,safe=True)))
        last=point
    good,bad=verify_run(run,sha256(run/'environment.glb'),cfg['source_configuration_sha256'],source_digest(metadata))
    return dict(run=str(run),frame_id=cfg['frame_id'],safe_low=fence.safe_low,safe_high=fence.safe_high,
        world_to_odom=cfg['world_to_odom'],collision_volumes=len(obstacles.boxes),
        launch_and_approach_corridor_free=obstacles.segment_free(spawn,home,ground_exempt=True),
        H_xy_safe=all(a<=v<=b for v,a,b in zip(home[:2],fence.safe_low[:2],fence.safe_high[:2])),
        validated_route_segments=len(segments),invalid_segments=[s for s in segments if not s['free'] or not s['endpoint_safe']],
        sim_seconds_per_wall_second=clock_ratio,recovery_triggers=triggers,
        verified_observations=good,rejected_evidence=bad,
        return_result=json.loads((run/'run_status.json').read_text()).get('landing_result'))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('runs',nargs='+',type=Path);p.add_argument('--output',required=True,type=Path)
    a=p.parse_args();result=[audit(run) for run in a.runs];a.output.write_text(json.dumps(result,indent=2)+'\n')
    for r in result:
        print(Path(r['run']).name,'images=',len(r['verified_observations']),'invalid_segments=',len(r['invalid_segments']),
              'first_trigger=',r['recovery_triggers'][0]['position'] if r['recovery_triggers'] else None)
