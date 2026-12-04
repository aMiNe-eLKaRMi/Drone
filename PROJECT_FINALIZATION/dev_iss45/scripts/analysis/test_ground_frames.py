#!/usr/bin/env python3
"""Explicit SITL negative test; only publishes if MAVROS confirms disarmed/on-ground.

Run manually while the inspection nodes are active, before arming. This test is
not part of normal missions. Its injected image must be skipped by inference.
"""
import time
from pathlib import Path
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image
from mavros_msgs.msg import State, ExtendedState
from std_msgs.msg import Int32
from cv_bridge import CvBridge
import cv2

rclpy.init();node=Node('explicit_ground_frame_rejection_test');data={}
for kind,topic,key in [(Image,'/camera/color/image_raw','rgb'),(State,'/uas1/state','state'),(ExtendedState,'/uas1/extended_state','extended')]:
 node.create_subscription(kind,topic,lambda m,k=key:data.__setitem__(k,m),qos_profile_sensor_data)
trigger=node.create_publisher(Int32,'/uav/waypoint_reached',10)
frames=node.create_publisher(Image,'/inspection/captured_frame',10)
deadline=time.monotonic()+45
while time.monotonic()<deadline:
 rclpy.spin_once(node,timeout_sec=.1)
 if all(k in data for k in ('rgb','state','extended')) and trigger.get_subscription_count() and frames.get_subscription_count():break
if not all(k in data for k in ('rgb','state','extended')):
 raise SystemExit('Ground-test telemetry did not arrive before timeout')
assert data['state'].armed is False
assert data['extended'].landed_state==ExtendedState.LANDED_STATE_ON_GROUND
print('[EXPLICIT NEGATIVE TEST] Trigger and direct image sent while disarmed on ground',flush=True)
trigger.publish(Int32(data=-99));frames.publish(data['rgb'])
image=CvBridge().imgmsg_to_cv2(data['rgb'],'bgr8');cv2.imwrite('/home/uas/rosbags/render_audit/ground_after.jpg',image)
for _ in range(20):rclpy.spin_once(node,timeout_sec=.05)
node.destroy_node();rclpy.shutdown()
