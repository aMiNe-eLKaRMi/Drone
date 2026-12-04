#!/usr/bin/env python3
"""Quantify the last failed stabilization from a finalized ROS SQLite bag."""
import argparse
import bisect
import json
import math
from pathlib import Path
import re
import sqlite3
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    args = parser.parse_args()
    if not (args.run/'bag/metadata.yaml').exists():
        raise RuntimeError('Stop/finalize the recorder before auditing')
    text = (args.run/'navigation.log').read_text()
    stop = float(re.findall(r'\[(\d+\.\d+)\].*Emergency fallback: Cannot stabilize',text)[-1])
    data = {name:[] for name in ('/uas1/local_position/pose','/uas1/local_position/velocity_local','/uas1/setpoint_position/local','/tf')}
    for file in (args.run/'bag').glob('*.db3'):
        with sqlite3.connect(f'file:{file}?mode=ro',uri=True) as db:
            for topic_id,name,kind in db.execute('SELECT id,name,type FROM topics'):
                if name not in data:
                    continue
                cls = get_message(kind)
                for received,raw in db.execute('SELECT timestamp,data FROM messages WHERE topic_id=? AND timestamp BETWEEN ? AND ? ORDER BY timestamp',
                        (topic_id,int((stop-40)*1e9),int((stop-.5)*1e9))):
                    data[name].append((received,deserialize_message(raw,cls)))
    def yaw(q):
        return math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
    def nearest(items,stamp):
        index = bisect.bisect_left([s for s,m in items],stamp)
        return min(items[max(0,index-1):index+1],key=lambda v:abs(v[0]-stamp))[1]
    samples = []
    for stamp,p in data['/uas1/local_position/pose']:
        sp = nearest(data['/uas1/setpoint_position/local'],stamp)
        v = nearest(data['/uas1/local_position/velocity_local'],stamp).twist.linear
        distance = math.dist(tuple(getattr(p.pose.position,a) for a in 'xyz'),tuple(getattr(sp.pose.position,a) for a in 'xyz'))
        error = abs(math.degrees(math.remainder(yaw(p.pose.orientation)-yaw(sp.pose.orientation),2*math.pi)))
        speed = math.sqrt(v.x*v.x+v.y*v.y+v.z*v.z)
        samples.append(dict(stamp=stamp,distance=distance,yaw_error_deg=error,speed=speed,
            position=[getattr(p.pose.position,a) for a in 'xyz'],target=[getattr(sp.pose.position,a) for a in 'xyz']))
    truth = []
    for stamp,msg in data['/tf']:
        for t in msg.transforms:
            if t.header.frame_id == 'odom' and t.child_frame_id == 'base_link':
                q,p = t.transform.rotation,t.transform.translation
                dz=(2*(q.x*q.z+q.w*q.y),2*(q.y*q.z-q.w*q.x),1-2*(q.x*q.x+q.y*q.y))
                truth.append((stamp,tuple(a-.24*b for a,b in zip((p.x,p.y,p.z),dz))))
    truth.sort()
    speeds = [math.dist(p,truth[i-50][1])/((s-truth[i-50][0])/1e9) for i,(s,p) in enumerate(truth) if i>=50 and s>truth[i-50][0]]
    report = dict(samples=len(samples),truth_first=truth[0] if truth else None,truth_last=truth[-1] if truth else None,
        truth_mean_speed=sum(speeds)/len(speeds) if speeds else None,truth_max_speed=max(speeds) if speeds else None,
        distance_ok_fraction=sum(s['distance']<.3 for s in samples)/len(samples),
        yaw_ok_fraction=sum(s['yaw_error_deg']<8 for s in samples)/len(samples),
        speed_ok_fraction=sum(s['speed']<.25 for s in samples)/len(samples),
        first=samples[0],last=samples[-1],worst_distance=max(samples,key=lambda s:s['distance']),
        worst_yaw=max(samples,key=lambda s:s['yaw_error_deg']))
    (args.run/'stabilization_audit.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__ == '__main__':
    main()
