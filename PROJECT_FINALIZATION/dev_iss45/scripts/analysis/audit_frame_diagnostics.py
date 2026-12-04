#!/usr/bin/env python3
"""Audit recorded acquisition pairs and actual fixed-epoch commands."""
import argparse
import collections
import json
import math
from pathlib import Path
import sqlite3
from rclpy.serialization import deserialize_message
from std_msgs.msg import String
p=argparse.ArgumentParser();p.add_argument('run',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
db=sqlite3.connect(f'file:{a.run}/bag/bag_0.db3?mode=ro',uri=True)
tid=db.execute("select id from topics where name='/navigation/frame_diagnostics'").fetchone()[0]
groups=collections.defaultdict(list);count=0;skew=age=0.;translation_residual=0.;first=last=None;previous=None;max_gap=0.;max_wall_gap=0.;invalid=[];build_times=[]
for t,data in db.execute('select timestamp,data from messages where topic_id=? order by timestamp',(tid,)):
    z=json.loads(deserialize_message(data,String).data)
    if z.get('event')=='frame_invalid' and z.get('armed'):
        invalid.append(z)
    if z.get('event')=='map_build':
        build_times.append(z['elapsed_wall_s'])
    if z.get('event')!='setpoint_conversion' or not z['armed']:continue
    if previous is not None:
        max_gap=max(max_gap,z['publication_sim_s']-previous['publication_sim_s'])
        max_wall_gap=max(max_wall_gap,z['publication_monotonic_s']-previous['publication_monotonic_s'])
    previous=z
    count+=1;first=first or z;last=z
    skew=max(skew,z['pair_skew_s']);age=max(age,z['physical_age_s'],z['px4_age_s'])
    translation_residual=max(translation_residual,math.dist(z['transform'][:3],z['observed_transform'][:3]))
    groups[(z['epoch'],*z['target'],z['target_yaw'])].append(z)
spans=[]
for key,rows in groups.items():
    spans.append(dict(epoch=key[0],target=key[1:4],samples=len(rows),
        px4_span_m=[max(z['px4_target'][i] for z in rows)-min(z['px4_target'][i] for z in rows) for i in range(3)],
        start_sim_s=rows[0]['publication_sim_s'],end_sim_s=rows[-1]['publication_sim_s']))
result=dict(run=str(a.run),armed_conversion_samples=count,max_pair_skew_s=skew,max_acquisition_age_s=age,
    max_translation_residual_m=translation_residual,target_groups=spans,
    armed_invalid_events=invalid,max_command_gap_sim_s=max_gap,max_command_gap_wall_s=max_wall_gap,
    max_map_build_wall_s=max(build_times,default=None),
    maximum_fixed_target_span_m=max((max(s['px4_span_m']) for s in spans),default=None),
    first_armed=first,last_armed=last)
a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('first_armed','last_armed','target_groups')},indent=2))
