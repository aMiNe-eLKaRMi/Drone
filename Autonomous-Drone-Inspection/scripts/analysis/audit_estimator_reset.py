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
SELECTED={'vehicle_local_position','vehicle_status','estimator_status_flags','estimator_event_flags'}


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
    previous=None;resets=[];flags=[];states=[]
    correction={'xy_reset_counter':'delta_xy','z_reset_counter':'delta_z',
                'vxy_reset_counter':'delta_vxy','vz_reset_counter':'delta_vz','heading_reset_counter':'delta_heading'}
    for name,value in records(path):
        if name=='estimator_status_flags':flags.append(value)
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
    return dict(ulog=str(path),sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),resets=resets)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('ulog',type=Path);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();result=audit(args.ulog);args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps([dict(timestamp_s=z['timestamp_s'],changes=z['changes']) for z in result['resets']],indent=2))
