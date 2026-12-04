#!/usr/bin/env python3
"""Align saved physical/estimator CSV samples with landing log events, without ROS."""
import argparse
import csv
import json
import math
from pathlib import Path
import re
import sqlite3


def audit(run):
    run=Path(run).resolve()
    config=json.loads((run/'navigation_config.yaml').read_text())
    offset=config['world_to_odom'];home=config['drone_home']['pad_center_world_m']
    with sqlite3.connect(f'file:{run/"bag/bag_0.db3"}?mode=ro',uri=True) as connection:
        start=connection.execute('select min(timestamp) from messages').fetchone()[0]/1e9
    def stamp(line):
        return float(re.search(r'\[([0-9]+\.[0-9]+)\]',line).group(1))
    lines=(run/'navigation.log').read_text(errors='replace').splitlines()
    request=next(stamp(line) for line in lines if '[MISSION] RETURN_HOME -> LANDING' in line)
    confirmed=next(stamp(line) for line in lines if 'FCU mode: AUTO.LAND' in line and stamp(line)>=request)
    final=next(stamp(line) for line in lines if '[LANDING_RESULT]' in line)
    gates=[stamp(line) for line in lines if '[HOME_GATE]' in line and stamp(line)<request]
    events=[('first_H_gate',gates[0]),('last_H_gate',gates[-1]),('request_AUTO_LAND',request),
            ('confirmed_AUTO_LAND',confirmed),('descent_3s',confirmed+3.),('descent_6s',confirmed+6.),
            ('descent_9s',confirmed+9.),('landed',final)]
    rows={}
    for name in ('navigation_position.csv','local_position.csv','navigation_velocity.csv','velocity_local.csv'):
        with (run/'analysis'/name).open() as stream:
            rows[name]=list(csv.DictReader(stream))
    result=[]
    for name,t in events:
        values={n:min(items,key=lambda x:abs(float(x['time_s'])-(t-start))) for n,items in rows.items()}
        physical=[float(values['navigation_position.csv'][k]) for k in ('x_m','y_m','z_m')]
        local=[float(values['local_position.csv'][k]) for k in ('x_m','y_m','z_m')]
        world=[v-d for v,d in zip(physical,offset)]
        velocity=values['navigation_velocity.csv']
        commands=[line for line in lines if '[COMMAND]' in line and stamp(line)<=t]
        frames=[line for line in lines if '[FRAME]' in line and stamp(line)<=t]
        result.append(dict(event=name,wall_time=t,position_world=world,controller_odom=physical,
            local_estimate=local,offset_odom_to_local=[v-d for v,d in zip(local,physical)],
            horizontal_error_m=math.dist(world[:2],home[:2]),horizontal_speed_mps=math.hypot(float(velocity['vx_mps']),float(velocity['vy_mps'])),
            physical_velocity=velocity,local_velocity=values['velocity_local.csv'],
            last_logged_command=commands[-1] if commands else None,last_logged_frame=frames[-1] if frames else None,
            receipt_skew_s={n:float(item['time_s'])-(t-start) for n,item in values.items()}))
    # A step is evidence of a discontinuity, not proof of an EKF reset.
    steps=[]
    poses=rows['local_position.csv']
    for a,b in zip(poses,poses[1:]):
        dt=float(b['time_s'])-float(a['time_s'])
        jump=math.dist([float(a[k]) for k in ('x_m','y_m','z_m')],[float(b[k]) for k in ('x_m','y_m','z_m')])
        if 0<dt<.1 and jump>.3:
            steps.append(dict(time_s=float(b['time_s']),dt_s=dt,jump_m=jump))
    notices=[]
    for path in (run/'px4_gz.log',run/'mavros_tmux.log'):
        if path.exists():
            notices.extend(dict(file=path.name,line=line) for line in path.read_text(errors='replace').splitlines() if 'reset' in line.lower() or 'time jump' in line.lower())
    return dict(run=str(run),world_to_odom=offset,home_world=home,measurements=result,
        local_steps_over_0_3m_in_under_0_1s=steps,reset_or_timesync_notices=notices,
        note='nearest recorded samples, receipt skew reported; last command/frame logs are throttled')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);p.add_argument('--output',required=True,type=Path)
    a=p.parse_args();result=audit(a.run);a.output.write_text(json.dumps(result,indent=2)+'\n')
    for item in result['measurements']:
        print(item['event'],f'error={item["horizontal_error_m"]:.6f} m horizontal_speed={item["horizontal_speed_mps"]:.6f} m/s')
