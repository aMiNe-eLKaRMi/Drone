#!/usr/bin/env python3
"""Measure achieved sim/wall speed and stamped topic cadence independently of /clock."""
import argparse
import json
import time
from pathlib import Path

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import CameraInfo, Imu
from geometry_msgs.msg import PoseStamped
from std_msgs.msg import String
from mavros_msgs.msg import State


class Monitor(Node):
    def __init__(self, requested, output):
        super().__init__('simulation_time_monitor')
        self.requested, self.output = requested, Path(output)
        self.sim = None
        self.origin = None
        self.previous = None
        self.topics = {}
        self.offboard = False
        self.subscriptions_kept = []
        self.subscriptions_kept.append(self.create_subscription(Clock, '/clock', self.clock, qos_profile_sensor_data))
        self.subscriptions_kept.append(self.create_subscription(State, '/uas1/state', self.state, qos_profile_sensor_data))
        for name, kind, topic in (
            ('camera', CameraInfo, '/camera/color/camera_info'),
            ('imu', Imu, '/uas1/imu/data'),
            ('px4_pose', PoseStamped, '/uas1/local_position/pose'),
            ('truth_pose', PoseStamped, '/navigation/vehicle_pose'),
            ('setpoint', PoseStamped, '/uas1/setpoint_position/local'),
        ):
            self.subscriptions_kept.append(self.create_subscription(kind, topic,
                lambda msg, name=name: self.observe(name, msg), qos_profile_sensor_data))
        for name, topic in (('capture_results','/inspection/capture_result'),
                            ('inference_results','/inspection/inference_result')):
            self.subscriptions_kept.append(self.create_subscription(String, topic,
                lambda msg, name=name: self.observe(name, None), 100))

    def observe(self, name, msg):
        item=self.topics.setdefault(name,dict(count=0,stamp=None,first_stamp=None,max_gap_sim_s=0.,backwards=0,
                                            max_offboard_gap_sim_s=0.,previous_offboard=False))
        item['count']+=1
        if msg is not None:
            stamp=msg.header.stamp.sec+msg.header.stamp.nanosec/1e9
            if item['first_stamp'] is None:
                item['first_stamp']=stamp
            if item['stamp'] is not None:
                gap=stamp-item['stamp']
                item['max_gap_sim_s']=max(item['max_gap_sim_s'],gap)
                if name=='setpoint' and self.offboard and item['previous_offboard']:
                    item['max_offboard_gap_sim_s']=max(item['max_offboard_gap_sim_s'],gap)
                item['backwards']+=int(gap<0)
            item['stamp']=stamp
            item['previous_offboard']=self.offboard

    def state(self, msg):
        self.offboard=msg.armed and msg.mode=='OFFBOARD'

    def clock(self, msg):
        self.sim=msg.clock.sec+msg.clock.nanosec/1e9

    def report(self):
        wall=time.monotonic()
        if self.sim is None:
            print('[SIM] En attente de /clock',flush=True)
            return
        current=(wall,self.sim)
        if self.origin is None:
            self.origin=self.previous=current
            return
        duration=wall-self.previous[0]
        factor=(self.sim-self.previous[1])/duration
        total_sim=self.sim-self.origin[1]
        total_wall=wall-self.origin[0]
        topics={name:dict(item,stamp_age_sim_s=self.sim-item['stamp'] if item['stamp'] is not None else None,
                    hz_sim=(item['count']-1)/(item['stamp']-item['first_stamp'])
                    if item['stamp'] is not None and item['stamp']>item['first_stamp'] else None)
                for name,item in self.topics.items()}
        result=dict(requested_factor=self.requested,achieved_factor=factor,
                    average_factor=total_sim/total_wall,sim_elapsed_s=total_sim,wall_elapsed_s=total_wall,
                    topics=topics,below_requested=factor<self.requested*.95)
        temporary=self.output.with_suffix('.partial.json')
        temporary.write_text(json.dumps(result,indent=2)+'\n')
        temporary.replace(self.output)
        with self.output.with_suffix('.jsonl').open('a') as stream:
            stream.write(json.dumps(result)+'\n')
        print(f'[SIM] demandé=×{self.requested:g} obtenu=×{factor:.3f} moyenne=×{total_sim/total_wall:.3f}'
              + (' — inférieur au facteur demandé (charge/pauses)' if result['below_requested'] else ''),flush=True)
        self.previous=current


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--requested',type=float,required=True)
    parser.add_argument('--output',required=True)
    args=parser.parse_args()
    rclpy.init()
    node=Monitor(args.requested,args.output)
    deadline=time.monotonic()+1.
    try:
        while rclpy.ok():
            rclpy.spin_once(node,timeout_sec=.1)
            if time.monotonic()>=deadline:
                node.report()
                deadline=time.monotonic()+10.
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__=='__main__':
    main()
