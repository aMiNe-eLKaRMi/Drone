#!/usr/bin/env python3
"""Record Gazebo NavSat/clock and ROS PX4 GPS/clock timing without changing flight control."""
from __future__ import annotations

import argparse
import json
import select
from pathlib import Path
import signal
import subprocess
import threading
import time


def monotonic_ns() -> int:
    return time.monotonic_ns()


def gz_topics():
    result = subprocess.run(['gz', 'topic', '-l'], text=True, capture_output=True, timeout=5)
    if result.returncode:
        return []
    return [line.strip() for line in result.stdout.splitlines() if line.startswith('/')]


def record_gz(topic: str, output: Path, stop: threading.Event):
    command = ['gz', 'topic', '-e', '--json-output', '-t', topic]
    with output.open('a', buffering=1) as stream:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, bufsize=1)
        assert process.stdout is not None
        block=[]; depth=0; first_mono=first_wall=None
        try:
            while not stop.is_set():
                ready,_,_=select.select([process.stdout],[],[],.2)
                if not ready:
                    if process.poll() is not None: break
                    continue
                line=process.stdout.readline()
                if not line:
                    if process.poll() is not None: break
                    continue
                if not block:
                    first_mono=monotonic_ns(); first_wall=time.time_ns()
                block.append(line.rstrip('\n'))
                depth += line.count('{') - line.count('}')
                if depth <= 0 and block:
                    raw='\n'.join(block)
                    try: payload=json.loads(raw)
                    except json.JSONDecodeError: payload=None
                    stream.write(json.dumps({'topic':topic,'receipt_monotonic_ns':first_mono,
                        'receipt_wall_ns':first_wall,'payload':payload,'raw':None if payload is not None else raw},
                        separators=(',',':'))+'\n')
                    block=[]; depth=0
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
                try: process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    try: process.wait(timeout=2)
                    except subprocess.TimeoutExpired: process.kill()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--discover-timeout',type=float,default=120.)
    parser.add_argument('--duration',type=float,default=240.)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    stop=threading.Event(); gz_threads=[]; discovered=set(); topic_lock=threading.Lock()

    def discover_gazebo():
        deadline=time.monotonic()+args.discover_timeout
        while not stop.is_set() and time.monotonic()<deadline:
            try: topics=gz_topics()
            except (OSError,subprocess.SubprocessError): topics=[]
            gps=[t for t in topics if 'navsat' in t.lower() or 'gps' in t.lower()]
            clocks=[t for t in topics if 'clock' in t.lower()]
            (args.output/'gazebo_topics.json').write_text(json.dumps({
                'updated_at_wall_ns':time.time_ns(),'updated_at_monotonic_ns':monotonic_ns(),
                'topics':topics,'gps_topics':gps,'clock_topics':clocks},indent=2)+'\n')
            for topic in sorted(set(gps+clocks)-discovered):
                discovered.add(topic)
                output=args.output/(('gazebo_navsat' if 'navsat' in topic.lower() or 'gps' in topic.lower() else 'gazebo_clock')+'.jsonl')
                thread=threading.Thread(target=record_gz,args=(topic,output,stop),daemon=True)
                thread.start();gz_threads.append(thread)
            if gps and clocks: break
            time.sleep(.25)

    discovery_thread=threading.Thread(target=discover_gazebo,name='gazebo-topic-discovery',daemon=True)
    discovery_thread.start()

    import rclpy
    from rclpy.node import Node
    from rclpy.qos import qos_profile_sensor_data
    from rosgraph_msgs.msg import Clock
    from sensor_msgs.msg import MagneticField, NavSatFix

    class Watch(Node):
        def __init__(self):
            super().__init__('gps_chain_diagnostic')
            self.out=(args.output/'ros_gps_clock.jsonl').open('a',buffering=1)
            self.create_subscription(Clock,'/clock',self.on_clock,qos_profile_sensor_data)
            self.create_subscription(NavSatFix,'/uas1/global_position/raw/fix',self.on_fix,qos_profile_sensor_data)
            self.create_subscription(NavSatFix,'/uas1/global_position/global',self.on_global,qos_profile_sensor_data)
            self.create_subscription(MagneticField,'/uas1/imu/mag',self.on_mag,qos_profile_sensor_data)
            self.timer=self.create_timer(.25,self.check_stop)
            self.end=time.monotonic()+args.duration
        def write(self,topic,msg):
            now=monotonic_ns(); wall=time.time_ns()
            if topic=='/clock':
                stamp=msg.clock
                payload={'sim_sec':int(stamp.sec),'sim_nanosec':int(stamp.nanosec)}
            elif topic == '/uas1/imu/mag':
                stamp=msg.header.stamp
                payload={'stamp_sec':int(stamp.sec),'stamp_nanosec':int(stamp.nanosec),
                    'magnetic_field_tesla':[float(msg.magnetic_field.x),float(msg.magnetic_field.y),
                                            float(msg.magnetic_field.z)]}
            else:
                stamp=msg.header.stamp
                payload={'stamp_sec':int(stamp.sec),'stamp_nanosec':int(stamp.nanosec),
                    'latitude':float(msg.latitude),'longitude':float(msg.longitude),'altitude':float(msg.altitude),
                    'status':int(msg.status.status),'service':int(msg.status.service)}
            self.out.write(json.dumps({'topic':topic,'receipt_monotonic_ns':now,'receipt_wall_ns':wall,
                'payload':payload},separators=(',',':'))+'\n')
        def on_clock(self,msg): self.write('/clock',msg)
        def on_fix(self,msg): self.write('/uas1/global_position/raw/fix',msg)
        def on_global(self,msg): self.write('/uas1/global_position/global',msg)
        def on_mag(self,msg): self.write('/uas1/imu/mag',msg)
        def check_stop(self):
            if time.monotonic()>=self.end: rclpy.shutdown()

    rclpy.init()
    node=Watch()
    try: rclpy.spin(node)
    except KeyboardInterrupt: pass
    finally:
        node.out.close();node.destroy_node()
        if rclpy.ok(): rclpy.shutdown()
        stop.set()
        discovery_thread.join(timeout=2)
        for thread in gz_threads: thread.join(timeout=3)


if __name__=='__main__': main()
