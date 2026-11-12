#!/usr/bin/env python3
"""Preserve the enclosing Pose_V acquisition stamp (ros_gz loses it).

The stamp is Gazebo simulation time, also PX4 HRT in lockstep. Receipt wall,
receipt simulation, publication simulation and acquisition are separate fields.
"""
import argparse
import json
import time
import rclpy
from rclpy.node import Node as RosNode
from rclpy.qos import qos_profile_sensor_data
from geometry_msgs.msg import TransformStamped
from tf2_msgs.msg import TFMessage
from std_msgs.msg import String
from gz.transport13 import Node as GzNode
from gz.msgs10.pose_v_pb2 import Pose_V


class PoseBridge(RosNode):
    def __init__(self, topic):
        super().__init__('gazebo_acquisition_pose_bridge', parameter_overrides=[
            rclpy.parameter.Parameter('use_sim_time', value=True)])
        self.pub = self.create_publisher(TFMessage, '/gazebo/dynamic_pose', qos_profile_sensor_data)
        self.timing = self.create_publisher(String, '/navigation/gazebo_pose_timing', 10)
        self.last = -1
        self.gz = GzNode()
        if not self.gz.subscribe(Pose_V, topic, self.receive):
            raise RuntimeError('Cannot subscribe to '+topic)

    def receive(self, msg):
        received_wall = time.monotonic_ns()
        received_sim = self.get_clock().now().nanoseconds
        stamp = msg.header.stamp
        acquired = stamp.sec*10**9 + stamp.nsec
        valid = acquired > self.last and acquired > 0
        timing = dict(source_clock='gazebo_sim', acquisition_ns=acquired,
                      receipt_monotonic_ns=received_wall, receipt_sim_ns=received_sim,
                      valid=valid, reason=None if valid else 'zero_or_out_of_order_acquisition_stamp')
        if valid:
            transforms = []
            for pose in msg.pose:
                if pose.name != 'x500_depth_0':
                    continue
                tr = TransformStamped()
                tr.header.stamp.sec, tr.header.stamp.nanosec = stamp.sec, stamp.nsec
                tr.header.frame_id = 'gazebo_world'
                tr.child_frame_id = pose.name
                for axis in 'xyz':
                    setattr(tr.transform.translation, axis, getattr(pose.position, axis))
                for axis in 'xyzw':
                    setattr(tr.transform.rotation, axis, getattr(pose.orientation, axis))
                transforms.append(tr)
            if transforms:
                self.pub.publish(TFMessage(transforms=transforms))
                self.last = acquired
        timing['publication_sim_ns'] = self.get_clock().now().nanoseconds
        self.timing.publish(String(data=json.dumps(timing)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--topic', required=True)
    args = parser.parse_args()
    rclpy.init()
    node = PoseBridge(args.topic)
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
