#!/usr/bin/env python3
"""Read native ULog reset counters/corrections without replaying a flight.

Uses the format declarations embedded in the same ULog, not a guessed PX4
message version. This small forensic reader supports the primitive fields of
these topics and refuses an unsupported schema rather than guessing offsets.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

PRIMITIVES={'uint64_t':'Q','int64_t':'q','uint32_t':'I','int32_t':'i','uint16_t':'H','int16_t':'h','uint8_t':'B','int8_t':'b','bool':'?','float':'f','double':'d','char':'c'}
SELECTED={'vehicle_local_position','vehicle_status','estimator_status_flags','estimator_event_flags',
          'sensor_gps','sensor_mag','vehicle_gps_position','vehicle_global_position_groundtruth',
          'vehicle_local_position_groundtruth','battery_status','failsafe_flags'}


def records(path):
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
            elif kind==ord('D'):
                mid=struct.unpack_from('<H',data)[0]
                name,instance=subscriptions.get(mid,('',0))
                if name not in SELECTED or instance!=0:continue
                offset=2;values={}
                for field in formats[name].split(';'):
                    if not field:continue
                    dtype,key=field.split(' ');array=re.fullmatch(r'(\w+)\[(\d+)\]',dtype)
                    base,count=(array[1],int(array[2])) if array else (dtype,1)
                    if base not in PRIMITIVES:raise ValueError('Unsupported ULog schema '+dtype)
                    fmt='<'+PRIMITIVES[base]*count;n=struct.calcsize(fmt)
                    if offset+n>len(data):
                        if key.startswith('_padding'):break
                        raise ValueError('Missing ULog field '+key)
                    value=struct.unpack_from(fmt,data,offset);offset+=n
                    if not key.startswith('_padding'):values[key]=value[0] if count==1 else value
                yield name,values


def audit(path):
    previous=None;resets=[];flags=[];events=[];states=[];failsafe_flags=[]
    gps={'sensor_gps':[],'vehicle_gps_position':[]};mag=[]
    simulator_inputs={'vehicle_global_position_groundtruth':[],
                      'vehicle_local_position_groundtruth':[]};batteries=[]
    correction={'xy_reset_counter':'delta_xy','z_reset_counter':'delta_z',
                'vxy_reset_counter':'delta_vxy','vz_reset_counter':'delta_vz','heading_reset_counter':'delta_heading'}
    for name,value in records(path):
        if name=='estimator_status_flags':flags.append(value)
        elif name=='estimator_event_flags':events.append(value)
        elif name=='failsafe_flags':failsafe_flags.append(value)
        elif name in gps:gps[name].append(value)
        elif name=='sensor_mag':mag.append(value)
        elif name in simulator_inputs:simulator_inputs[name].append(value)
        elif name=='battery_status':batteries.append(value)
        elif name=='vehicle_status':states.append(value)
        elif name=='vehicle_local_position':
            if previous is not None:
                changed={key:dict(before=previous[key],after=value[key],correction=value[delta])
                         for key,delta in correction.items() if previous[key]!=value[key]}
                if changed:resets.append(dict(timestamp_s=value['timestamp']/1e6,changes=changed,before=previous,after=value))
            previous=value
    for reset in resets:
        t=reset['after']['timestamp']
        before=[v for v in flags if v['timestamp']<t];after=[v for v in flags if v['timestamp']>=t]
        reset['flags_before']=before[-1] if before else None
        reset['flags_after']=after[0] if after else None
        reset['vehicle_state']=min(states,key=lambda v:abs(v['timestamp']-t)) if states else None
        nearby_events=[v for v in events if abs(v['timestamp']-t)<=250_000]
        reset['event_flags_nearby']=min(nearby_events,key=lambda v:abs(v['timestamp']-t)) if nearby_events else None
    gps_summary={}
    for name,samples in gps.items():
        stamps=[v['timestamp'] for v in samples]
        gaps=[(b-a)/1e6 for a,b in zip(stamps,stamps[1:])]
        gps_summary[name]=dict(count=len(samples),first_timestamp_s=stamps[0]/1e6 if stamps else None,
            last_timestamp_s=stamps[-1]/1e6 if stamps else None,
            median_interval_s=sorted(gaps)[len(gaps)//2] if gaps else None,
            max_interval_s=max(gaps) if gaps else None,
            last_sample={k:samples[-1].get(k) for k in ('timestamp_sample','fix_type','satellites_used','eph','epv',
                'vel_m_s','latitude_deg','longitude_deg','altitude_msl_m') if samples and k in samples[-1]})
    mag_stamps=[v['timestamp'] for v in mag]
    mag_gaps=[(b-a)/1e6 for a,b in zip(mag_stamps,mag_stamps[1:])]
    mag_summary=dict(count=len(mag),first_timestamp_s=mag_stamps[0]/1e6 if mag_stamps else None,
        last_timestamp_s=mag_stamps[-1]/1e6 if mag_stamps else None,
        max_interval_s=max(mag_gaps) if mag_gaps else None,
        last_sample={k:mag[-1].get(k) for k in ('timestamp_sample','device_id','x','y','z','error_count')
                     if mag and k in mag[-1]})
    simulator_input_summary={}
    for name,samples in simulator_inputs.items():
        stamps=[v.get('timestamp_sample',v.get('timestamp',0)) for v in samples]
        gaps=[(b-a)/1e6 for a,b in zip(stamps,stamps[1:])]
        simulator_input_summary[name]=dict(count=len(samples),first_sample_s=stamps[0]/1e6 if stamps else None,
            last_sample_s=stamps[-1]/1e6 if stamps else None,max_interval_s=max(gaps) if gaps else None)
    battery_stamps=[v['timestamp'] for v in batteries]
    battery_gaps=[(b-a)/1e6 for a,b in zip(battery_stamps,battery_stamps[1:])]
    battery_summary=dict(count=len(batteries),first_timestamp_s=battery_stamps[0]/1e6 if battery_stamps else None,
        last_timestamp_s=battery_stamps[-1]/1e6 if battery_stamps else None,
        max_interval_s=max(battery_gaps) if battery_gaps else None,
        last_sample={k:batteries[-1].get(k) for k in ('voltage_v','current_a','remaining','warning','connected','faults')
                     if batteries and k in batteries[-1]})
    first_failsafe=next((v for v in states if v.get('failsafe')),None)
    first_failsafe_flags=(min(failsafe_flags,key=lambda v:abs(v['timestamp']-first_failsafe['timestamp']))
                          if first_failsafe and failsafe_flags else None)
    return dict(ulog=str(path),sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),resets=resets,
                gps_streams=gps_summary,mag_stream=mag_summary,
                px4_simulator_inputs=simulator_input_summary,battery_stream=battery_summary,
                first_failsafe={k:first_failsafe.get(k) for k in ('timestamp','failsafe','nav_state','arming_state')}
                    if first_failsafe else None,
                first_failsafe_flags={k:first_failsafe_flags.get(k) for k in ('timestamp','battery_unhealthy',
                    'offboard_control_signal_lost','local_position_invalid','local_velocity_invalid',
                    'global_position_invalid')} if first_failsafe_flags else None)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('ulog',type=Path);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();result=audit(args.ulog);args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps([dict(timestamp_s=z['timestamp_s'],changes=z['changes']) for z in result['resets']],indent=2))
