#!/usr/bin/env python3
"""Counterfactual fixed-reference replay, NOT a closed-loop flight validation.

Archived zero-stamp Gazebo poses cannot be certified acquisition pairs. Reject
those in a production replay; only calculate the fixed-transform invariant
from the known launch reference, explicitly labelled counterfactual.
"""
import argparse
import bisect
import json
import math
from pathlib import Path
import sqlite3
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'navigation'))
from frame_sync import FrameSynchronizer,apply_transform,xyz
from geometry_msgs.msg import PoseStamped
from tf2_msgs.msg import TFMessage
from rclpy.serialization import deserialize_message


def main():
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);p.add_argument('--output',required=True,type=Path)
    a=p.parse_args();db=sqlite3.connect(f'file:{a.run}/bag/bag_0.db3?mode=ro',uri=True)
    names={n:i for i,n in db.execute('select id,name from topics')}
    def rows(name,cls):
        return [(t/1e9,deserialize_message(d,cls)) for t,d in db.execute(
            'select timestamp,data from messages where topic_id=? order by timestamp',(names[name],))]
    truth=rows('/navigation/vehicle_pose',PoseStamped);local=rows('/uas1/local_position/pose',PoseStamped)
    commands=rows('/uas1/setpoint_position/local',PoseStamped)
    raw=rows('/gazebo/dynamic_pose',TFMessage)
    stamps=[tr.header.stamp.sec+tr.header.stamp.nanosec/1e9 for _,m in raw for tr in m.transforms if tr.child_frame_id=='x500_depth_0']
    # Reference from the locked launch transform reported by the old run.
    transform=(-.024,.063,.971,math.radians(-.95))
    target=PoseStamped();target.header.frame_id='odom';target.pose.orientation.w=1.
    target.pose.position.x,target.pose.position.y,target.pose.position.z=(-5.011352310997275,-3.594552383892595,.9568312307994556)
    fixed=apply_transform(target,transform)
    selected=[(t,m) for t,m in commands if 87.444<=t<=91.808]
    result=dict(run=str(a.run),validation='counterfactual_conversion_only_not_flight',
        raw_gazebo_samples=len(stamps),missing_acquisition=sum(t<=0 for t in stamps),
        can_certify_original_acquisition_pairs=bool(stamps) and all(t>0 for t in stamps),
        archived_first_xyz=xyz(selected[0][1]),archived_last_xyz=xyz(selected[-1][1]),
        archived_z_change_m=xyz(selected[-1][1])[2]-xyz(selected[0][1])[2],
        elapsed_ros_s=selected[-1][0]-selected[0][0],
        counterfactual_fixed_reference=transform,counterfactual_fixed_xyz=xyz(fixed),
        counterfactual_z_change_m=0.,
        note='No dynamic trajectory predicted. Original raw zero acquisition stamps must fail closed; reference is the logged locked launch transform, not a revalidated pair.')
    a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':main()
