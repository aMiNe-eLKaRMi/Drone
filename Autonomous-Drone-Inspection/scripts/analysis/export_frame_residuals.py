#!/usr/bin/env python3
"""Export synchronized Gazebo/PX4 frame residuals from one ROS 2 SQLite bag."""
import argparse
import csv
import json
import math
import sqlite3
from pathlib import Path

from rclpy.serialization import deserialize_message
from geometry_msgs.msg import PoseStamped, TwistStamped
from std_msgs.msg import String


def main():
    p = argparse.ArgumentParser()
    p.add_argument('run', type=Path)
    p.add_argument('--csv', type=Path, required=True)
    p.add_argument('--summary', type=Path, required=True)
    a = p.parse_args()
    db = sqlite3.connect(f'file:{a.run}/bag/bag_0.db3?mode=ro', uri=True)
    ids = {name: topic_id for name, topic_id in db.execute('select name,id from topics')}
    names = ['/navigation/frame_diagnostics']
    missing = set(names)-ids.keys()
    if missing:
        raise RuntimeError(f'missing topics: {sorted(missing)}')
    velocities={};orientations={}
    for topic in ('/navigation/vehicle_pose','/uas1/local_position/pose'):
        if topic not in ids: continue
        values=[]
        for _,data in db.execute('select timestamp,data from messages where topic_id=? order by timestamp',(ids[topic],)):
            m=deserialize_message(data,PoseStamped)
            stamp=m.header.stamp.sec+m.header.stamp.nanosec*1e-9
            q=m.pose.orientation
            values.append((stamp,(q.x,q.y,q.z,q.w),m.header.frame_id))
        orientations[topic]=values
    for topic in ('/navigation/vehicle_velocity','/uas1/local_position/velocity_local'):
        if topic not in ids: continue
        values=[]
        for _,data in db.execute('select timestamp,data from messages where topic_id=? order by timestamp',(ids[topic],)):
            m=deserialize_message(data,TwistStamped)
            stamp=m.header.stamp.sec+m.header.stamp.nanosec*1e-9
            v=m.twist.linear
            values.append((stamp,(v.x,v.y,v.z)))
        velocities[topic]=values
    records=[]
    for receive_ns, data in db.execute('select timestamp,data from messages where topic_id=? order by timestamp', (ids[names[0]],)):
        z=json.loads(deserialize_message(data,String).data)
        if z.get('event')!='setpoint_conversion':
            continue
        physical=z['physical_position'];px4=z['px4_position'];tr=z['transform'];obs=z['observed_transform']
        record=dict(receive_s=receive_ns/1e9,publication_s=z['publication_sim_s'],
            physical_acq_s=z['physical_acquisition_s'],px4_acq_s=z['px4_acquisition_s'],
            pair_skew_s=z['pair_skew_s'],physical_age_s=z['physical_age_s'],px4_age_s=z['px4_age_s'],
            armed=z['armed'],mode=z['mode'],epoch=z['epoch'],reset_counter=z.get('reset_counter'),
            heading_correction_rad=z.get('heading_correction_rad'),
            nav_x=physical[0],nav_y=physical[1],nav_z=physical[2],
            px4_x=px4[0],px4_y=px4[1],px4_z=px4[2],
            nav_yaw=z['physical_yaw'],px4_yaw=z['px4_yaw'],
            nav_to_px4_dx=px4[0]-physical[0],nav_to_px4_dy=px4[1]-physical[1],nav_to_px4_dz=px4[2]-physical[2],
            fixed_tx=tr[0],fixed_ty=tr[1],fixed_tz=tr[2],fixed_yaw=tr[3],
            observed_tx=obs[0],observed_ty=obs[1],observed_tz=obs[2],observed_yaw=obs[3],
            residual_x=obs[0]-tr[0],residual_y=obs[1]-tr[1],residual_z=obs[2]-tr[2],
            residual_norm=math.dist(obs[:3],tr[:3]),
            target_x=z['target'][0],target_y=z['target'][1],target_z=z['target'][2],
            setpoint_px4_x=z['px4_target'][0],setpoint_px4_y=z['px4_target'][1],setpoint_px4_z=z['px4_target'][2])
        for topic,values in velocities.items():
            key='physical_velocity' if topic.startswith('/navigation/') else 'px4_velocity'
            match=min(values,key=lambda v:abs(v[0]-(z['physical_acquisition_s'] if key=='physical_velocity' else z['px4_acquisition_s']))) if values else None
            record.update({key+'_acq_s':match[0] if match else None,
                key+'_dx_s':match[0]-(z['physical_acquisition_s'] if key=='physical_velocity' else z['px4_acquisition_s']) if match else None,
                key+'_x_mps':match[1][0] if match else None,key+'_y_mps':match[1][1] if match else None,key+'_z_mps':match[1][2] if match else None})
        for topic,values in orientations.items():
            key='physical_orientation' if topic.startswith('/navigation/') else 'px4_orientation'
            target=z['physical_acquisition_s'] if key=='physical_orientation' else z['px4_acquisition_s']
            match=min(values,key=lambda v:abs(v[0]-target)) if values else None
            record.update({key+'_acq_s':match[0] if match else None,key+'_dx_s':match[0]-target if match else None,
                key+'_frame':match[2] if match else None})
            for i,axis in enumerate(('qx','qy','qz','qw')):
                record[key+'_'+axis]=match[1][i] if match else None
        records.append(record)
    if not records:
        raise RuntimeError('no setpoint_conversion samples')
    a.csv.parent.mkdir(parents=True,exist_ok=True)
    with a.csv.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=records[0].keys());w.writeheader();w.writerows(records)

    def fit(rows):
        # Best planar proper rotation and translation for local = R * nav + t.
        mx=sum(r['nav_x'] for r in rows)/len(rows);my=sum(r['nav_y'] for r in rows)/len(rows)
        ex=sum(r['px4_x'] for r in rows)/len(rows);ey=sum(r['px4_y'] for r in rows)/len(rows)
        axy=bxy=0.
        for r in rows:
            x,y=r['nav_x']-mx,r['nav_y']-my;u,v=r['px4_x']-ex,r['px4_y']-ey
            axy+=x*u+y*v;bxy+=x*v-y*u
        yaw=math.atan2(bxy,axy);c,s=math.cos(yaw),math.sin(yaw)
        tx=ex-(c*mx-s*my);ty=ey-(s*mx+c*my)
        residual=[math.hypot(r['px4_x']-(c*r['nav_x']-s*r['nav_y']+tx),r['px4_y']-(s*r['nav_x']+c*r['nav_y']+ty)) for r in rows]
        return dict(samples=len(rows),rotation_yaw_rad=yaw,translation_xy_m=[tx,ty],xy_rmse_m=math.sqrt(sum(x*x for x in residual)/len(residual)),xy_max_m=max(residual))

    def correlation(x,y):
        if len(x)<2:return None
        mx=sum(x)/len(x);my=sum(y)/len(y)
        dx=[v-mx for v in x];dy=[v-my for v in y]
        den=math.sqrt(sum(v*v for v in dx)*sum(v*v for v in dy))
        return sum(a*b for a,b in zip(dx,dy))/den if den else None

    armed=[r for r in records if r['armed']]
    path=0.;previous=None
    for r in armed:
        if previous is not None:path+=math.dist([r['nav_x'],r['nav_y'],r['nav_z']],[previous['nav_x'],previous['nav_y'],previous['nav_z']])
        r['cumulative_path_m']=path;previous=r
    windows=[]
    if armed:
        start=armed[0]['publication_s'];end=armed[-1]['publication_s']
        t=start
        while t<end:
            rows=[r for r in armed if t<=r['publication_s']<t+10]
            if rows:
                z0,z1=rows[0]['residual_z'],rows[-1]['residual_z']
                windows.append(dict(start_sim_s=t,end_sim_s=min(t+10,end),samples=len(rows),
                    residual_x_m=[rows[0]['residual_x'],rows[-1]['residual_x']],
                    residual_y_m=[rows[0]['residual_y'],rows[-1]['residual_y']],
                    residual_z_m=[z0,z1],residual_norm_m=[rows[0]['residual_norm'],rows[-1]['residual_norm']],
                    physical_z_m=[rows[0]['nav_z'],rows[-1]['nav_z']],px4_z_m=[rows[0]['px4_z'],rows[-1]['px4_z']],
                    xy_fit=fit(rows)))
            t+=10
    zs=[r['residual_z'] for r in armed]
    dt=max(1e-9,armed[-1]['publication_s']-armed[0]['publication_s']) if armed else 1.
    speeds=[math.sqrt(r.get('physical_velocity_x_mps',0)**2+r.get('physical_velocity_y_mps',0)**2+r.get('physical_velocity_z_mps',0)**2) for r in armed]
    stationary=[(i,r) for i,r in enumerate(armed) if speeds[i]<.08]
    groups=[]
    for i,r in stationary:
        if not groups or i>groups[-1][-1][0]+1:groups.append([])
        groups[-1].append((i,r))
    hover_segments=[]
    for g in groups:
        if len(g)<20:continue
        x=[r['publication_s'] for _,r in g];z=[r['residual_z'] for _,r in g]
        hover_segments.append(dict(start_s=x[0],end_s=x[-1],duration_s=x[-1]-x[0],samples=len(g),
            mean_physical_speed_mps=sum(speeds[i] for i,_ in g)/len(g),
            residual_z_m=[z[0],z[-1]],residual_z_change_m=z[-1]-z[0],
            residual_z_slope_mps=(z[-1]-z[0])/max(1e-9,x[-1]-x[0]),
            physical_altitude_m=[g[0][1]['nav_z'],g[-1][1]['nav_z']],
            cumulative_path_m=[g[0][1]['cumulative_path_m'],g[-1][1]['cumulative_path_m']]))
    summary=dict(run=str(a.run),samples=len(records),armed_samples=len(armed),
        clocks='ROS diagnostic receipt is bag time; *_acq_s/publication_s are ROS simulation/Gazebo/PX4 HRT seconds',
        first_armed=armed[0] if armed else None,last_armed=armed[-1] if armed else None,
        residual_z_slope_mps=(zs[-1]-zs[0])/dt if armed else None,
        total_physical_path_m=path,
        residual_z_correlations=dict(time=correlation([r['publication_s'] for r in armed],zs),
            altitude=correlation([r['nav_z'] for r in armed],zs),distance=correlation([r['cumulative_path_m'] for r in armed],zs),
            speed=correlation(speeds,zs)),
        stationary_segments_speed_below_0_08=hover_segments,
        residual_xyz_rmse_m=math.sqrt(sum(r['residual_norm']**2 for r in armed)/len(armed)) if armed else None,
        residual_z_range_m=[min(zs),max(zs)] if zs else None,
        whole_run_xy_fit=fit(armed) if len(armed)>2 else None,windows_10s=windows)
    a.summary.write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps({k:v for k,v in summary.items() if k not in ('first_armed','last_armed','windows_10s')},indent=2))

if __name__=='__main__':
    main()
