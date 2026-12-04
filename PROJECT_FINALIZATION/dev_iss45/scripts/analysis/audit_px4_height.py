#!/usr/bin/env python3
"""Export PX4 height-source evidence from a ULog using its embedded schemas."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

PRIMITIVES={'uint64_t':'Q','int64_t':'q','uint32_t':'I','int32_t':'i','uint16_t':'H','int16_t':'h','uint8_t':'B','int8_t':'b','bool':'?','float':'f','double':'d','char':'c'}
SELECTED={'vehicle_local_position','estimator_status_flags','estimator_status','estimator_aid_src_baro_hgt',
          'estimator_aid_src_gnss_hgt','estimator_aid_src_ev_hgt','estimator_aid_src_rng_hgt',
          'vehicle_air_data','vehicle_gps_position','estimator_sensor_bias','vehicle_local_position_groundtruth'}


def records(path, topic_names=None):
    formats={};subscriptions={}
    with Path(path).open('rb') as stream:
        if stream.read(16)[:4]!=b'ULog':raise ValueError('Invalid ULog header')
        while True:
            header=stream.read(3)
            if not header:break
            if len(header)!=3:raise ValueError('Truncated ULog record')
            size,kind=struct.unpack('<HB',header);data=stream.read(size)
            if len(data)!=size:raise ValueError('Truncated ULog payload')
            if kind==ord('F'):
                name,definition=data.decode().split(':',1);formats[name]=definition
            elif kind==ord('A'):
                instance,mid=struct.unpack_from('<BH',data);subscriptions[mid]=(data[3:].decode(),instance)
                if topic_names is not None:topic_names.add(data[3:].decode())
            elif kind==ord('D'):
                mid=struct.unpack_from('<H',data)[0];name,instance=subscriptions.get(mid,('',0))
                if name not in SELECTED or instance!=0:continue
                offset=2;value={}
                for field in formats[name].split(';'):
                    if not field:continue
                    dtype,key=field.split(' ');array=re.fullmatch(r'(\w+)\[(\d+)\]',dtype)
                    base,count=(array[1],int(array[2])) if array else (dtype,1)
                    if base not in PRIMITIVES:raise ValueError(f'Unsupported {name} field type {dtype}')
                    fmt='<'+PRIMITIVES[base]*count;n=struct.calcsize(fmt)
                    if offset+n>len(data):
                        if key.startswith('_padding'):break
                        raise ValueError(f'Missing {name}.{key}')
                    values=struct.unpack_from(fmt,data,offset);offset+=n
                    if not key.startswith('_padding'):value[key]=values[0] if count==1 else values
                yield name,value


def main():
    p=argparse.ArgumentParser();p.add_argument('ulog',type=Path);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();streams={name:[] for name in SELECTED};topic_names=set()
    for name,row in records(a.ulog,topic_names):streams[name].append(row)
    present={k:v for k,v in streams.items() if v}
    if not present:raise RuntimeError('No selected PX4 height topics found')
    lpos=present.get('vehicle_local_position',[])
    aid={name:rows for name,rows in present.items() if name.startswith('estimator_aid_src_')}
    result=dict(ulog=str(a.ulog),sha256=hashlib.sha256(a.ulog.read_bytes()).hexdigest(),
        topics={name:len(rows) for name,rows in present.items()},
        height_fusion={name:dict(samples=len(rows),fused_count=sum(bool(r.get('fused',False)) for r in rows),
            first=rows[0],last=rows[-1],
            max_abs_innovation=max((abs(r.get('innovation',0)) for r in rows),default=None),
            max_innovation_test_ratio=max((r.get('test_ratio',0) for r in rows),default=None),
            windows_10s=[] ) for name,rows in aid.items()},
        topics_found=sorted(topic_names),
        vehicle_local_position=dict(first=lpos[0] if lpos else None,last=lpos[-1] if lpos else None,
            samples_10s=[]))
    truth=present.get('vehicle_local_position_groundtruth',[])
    if lpos:
        for t in range(0,int(lpos[-1]['timestamp']/1e6)+1,10):
            rows=[r for r in lpos if t<=r['timestamp']/1e6<t+10]
            if rows:
                result['vehicle_local_position']['samples_10s'].append(dict(start_s=t,end_s=t+10,count=len(rows),
                    z_ned_m=[rows[0].get('z'),rows[-1].get('z')],vz_ned_mps=[rows[0].get('vz'),rows[-1].get('vz')],
                    z_reset_counter=[rows[0].get('z_reset_counter'),rows[-1].get('z_reset_counter')],
                    delta_z=[rows[0].get('delta_z'),rows[-1].get('delta_z')],
                    dist_bottom_m=[rows[0].get('dist_bottom'),rows[-1].get('dist_bottom')]))
    if truth:
        result['vehicle_local_position_groundtruth']=dict(samples=len(truth),windows_10s=[])
        for t in range(0,int(truth[-1]['timestamp']/1e6)+1,10):
            rows=[r for r in truth if t<=r['timestamp']/1e6<t+10]
            if rows:
                result['vehicle_local_position_groundtruth']['windows_10s'].append(dict(start_s=t,count=len(rows),
                    position_ned_m={k:[rows[0].get(k),rows[-1].get(k)] for k in ('x','y','z')},
                    velocity_ned_mps={k:[rows[0].get('v'+k),rows[-1].get('v'+k)] for k in ('x','y','z')}))
        result['estimate_minus_px4_sim_truth_ned'] = []
        for t in (68,74,80,88,100,110,120,140,150,156):
            est=min(lpos,key=lambda r:abs(r['timestamp']/1e6-t))
            gt=min(truth,key=lambda r:abs(r['timestamp']/1e6-t))
            result['estimate_minus_px4_sim_truth_ned'].append(dict(time_s=t,
                estimator_time_s=est['timestamp']/1e6,truth_time_s=gt['timestamp']/1e6,
                estimator_minus_truth_xyz_ned_m=[est.get(k,0)-gt.get(k,0) for k in ('x','y','z')],
                estimator_vxyz_ned_mps=[est.get(k) for k in ('vx','vy','vz')],
                truth_vxyz_ned_mps=[gt.get(k) for k in ('vx','vy','vz')],
                reset_counters={k:est.get(k) for k in ('xy_reset_counter','z_reset_counter','heading_reset_counter')}))
        baseline=result['estimate_minus_px4_sim_truth_ned'][0]
        for row in result['estimate_minus_px4_sim_truth_ned']:
            row['change_since_68s_xyz_ned_m']=[v-b for v,b in zip(row['estimator_minus_truth_xyz_ned_m'],baseline['estimator_minus_truth_xyz_ned_m'])]
    for name,rows in aid.items():
        for t in range(0,int(rows[-1]['timestamp']/1e6)+1,10):
            win=[r for r in rows if t<=r['timestamp']/1e6<t+10]
            if win:
                result['height_fusion'][name]['windows_10s'].append(dict(start_s=t,count=len(win),
                    fused=sum(bool(r.get('fused',False)) for r in win),
                    innovation_m=[win[0].get('innovation'),win[-1].get('innovation')],
                    max_abs_innovation_m=max(abs(r.get('innovation',0)) for r in win),
                    max_test_ratio=max(r.get('test_ratio',0) for r in win)))
    flags=present.get('estimator_status_flags',[])
    result['fusion_flags_10s']=[]
    for t in range(0,(int(flags[-1]['timestamp']/1e6)+1 if flags else 0),10):
        win=[r for r in flags if t<=r['timestamp']/1e6<t+10]
        if win:
            fields=('cs_baro_hgt','cs_gps_hgt','cs_rng_hgt','cs_fake_hgt','cs_in_air','cs_gps','reject_ver_pos','reject_hagl')
            result['fusion_flags_10s'].append(dict(start_s=t,first={k:win[0].get(k) for k in fields},last={k:win[-1].get(k) for k in fields}))
    for name in ('estimator_status_flags','vehicle_air_data','vehicle_gps_position','estimator_sensor_bias'):
        rows=present.get(name,[])
        if rows:
            result[name]=dict(first=rows[0],last=rows[-1],samples=len(rows))
            if name=='vehicle_gps_position':
                result[name]['windows_10s']=[]
                lat0=rows[0].get('latitude_deg',0.)
                for t in range(0,int(rows[-1]['timestamp']/1e6)+1,10):
                    win=[r for r in rows if t<=r['timestamp']/1e6<t+10]
                    if win:
                        x0,y0=win[0].get('latitude_deg'),win[0].get('longitude_deg');x1,y1=win[-1].get('latitude_deg'),win[-1].get('longitude_deg')
                        result[name]['windows_10s'].append(dict(start_s=t,count=len(win),
                            displacement_north_east_m=[(x1-x0)*111320,(y1-y0)*111320*__import__('math').cos(__import__('math').radians(lat0))],
                            altitude_msl_m=[win[0].get('altitude_msl_m'),win[-1].get('altitude_msl_m')],
                            eph_m=[win[0].get('eph'),win[-1].get('eph')],epv_m=[win[0].get('epv'),win[-1].get('epv')],
                            satellites=[win[0].get('satellites_used'),win[-1].get('satellites_used')]))
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(ulog=result['ulog'],sha256=result['sha256'],topics=result['topics'],topics_found=result['topics_found'],height_fusion=result['height_fusion'],
        local_position_windows=result['vehicle_local_position']['samples_10s'],flags_first=result.get('estimator_status_flags',{}).get('first'),
        flags_last=result.get('estimator_status_flags',{}).get('last'),
        estimate_minus_px4_sim_truth_ned=result.get('estimate_minus_px4_sim_truth_ned')),indent=2))

if __name__=='__main__':main()
