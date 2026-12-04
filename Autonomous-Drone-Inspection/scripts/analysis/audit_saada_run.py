#!/usr/bin/env python3
"""Read-only SQLite/CDR audit of the recorded poses, clock and resource samples.

Only standard ROS 2 CDR PoseStamped/Clock and SQLite bags are decoded here;
this does not replace ROS deserialization for arbitrary message types.
"""
import argparse
import json
from pathlib import Path
import sqlite3
import statistics
import struct
import subprocess


def decode_pose(data):
    if data[:2] != b'\x00\x01':
        raise ValueError('Expected little-endian CDR')
    payload = data[4:]
    sec,nsec,length = struct.unpack_from('<iII',payload)
    offset = (12+length+7)//8*8
    xyzq = struct.unpack_from('<7d',payload,offset)
    return dict(stamp=sec+nsec/1e9, position=xyzq[:3], quaternion=xyzq[3:])


def audit(run):
    result = dict(run=run.name, topics={}, poses={}, unavailable_metrics=['gui_fps','depth_rate_when_not_recorded'])
    clocks, received = [], []
    poses = {}
    for db in sorted((run/'bag').glob('*.db3')):
        with sqlite3.connect(f'file:{db}?mode=ro',uri=True) as connection:
            for tid,name,kind in connection.execute('SELECT id,name,type FROM topics'):
                count,first,last=connection.execute('SELECT count(*),min(timestamp),max(timestamp) FROM messages WHERE topic_id=?',(tid,)).fetchone()
                result['topics'][name]=dict(count=count,receive_duration_s=(last-first)/1e9 if count>1 else None)
                if kind == 'geometry_msgs/msg/PoseStamped':
                    samples = [decode_pose(r[0]) for r in connection.execute('SELECT data FROM messages WHERE topic_id=? ORDER BY timestamp',(tid,))]
                    poses.setdefault(name,[]).extend(samples)
                if name == '/clock':
                    for stamp,data in connection.execute('SELECT timestamp,data FROM messages WHERE topic_id=? ORDER BY timestamp',(tid,)):
                        sec,nsec=struct.unpack_from('<iI',data,4)
                        clocks.append(sec+nsec/1e9);received.append(stamp/1e9)
    for name,samples in poses.items():
        if samples:
            result['poses'][name]=dict(count=len(samples),first=samples[0],last=samples[-1],
                ranges_m=[[min(p['position'][i] for p in samples),max(p['position'][i] for p in samples)] for i in range(3)])
    if len(clocks)>1 and received[-1]>received[0]:
        result['simulation_duration_s']=clocks[-1]-clocks[0]
        result['record_duration_wall_s']=received[-1]-received[0]
        result['average_rtf_recorded']=(clocks[-1]-clocks[0])/(received[-1]-received[0])
        image=result['topics'].get('/camera/color/image_raw',{}).get('count',0)
        result['rgb_per_sim_second']=image/(clocks[-1]-clocks[0]) if clocks[-1]>clocks[0] else None
    resources=run/'resources.jsonl'
    cpu,ram,gpu,vram=[],[],[],[]
    if resources.exists():
        for line in resources.read_text().splitlines():
            s=json.loads(line)
            try:
                d=json.loads(s['docker']['stdout']);cpu.append(float(d['CPUPerc'].rstrip('%')))
                ram.append(d['MemUsage'])
            except (KeyError,ValueError,TypeError): pass
            try:
                fields=s['gpu']['stdout'].splitlines()[0].split(',')
                vram.append(float(fields[2]));gpu.append(float(fields[3]))
            except (KeyError,ValueError,IndexError,TypeError): pass
    def stats(v):return dict(min=min(v),median=statistics.median(v),max=max(v)) if v else None
    result['resources']=dict(docker_cpu_percent=stats(cpu),gpu_percent=stats(gpu),gpu_memory_mib=stats(vram),
                              docker_memory_samples=ram)
    video=run/'analysis/camera_color_image_raw.mp4'
    if video.exists():
        p=subprocess.run(['ffprobe','-v','error','-count_frames','-show_entries',
            'stream=width,height,nb_read_frames,avg_frame_rate,duration','-of','json',str(video)],capture_output=True,text=True)
        result['video']=json.loads(p.stdout) if p.returncode==0 else dict(error=p.stderr)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('run',type=Path);p.add_argument('--output',required=True,type=Path)
    a=p.parse_args();a.output.write_text(json.dumps(audit(a.run),indent=2)+'\n')


if __name__=='__main__':main()
