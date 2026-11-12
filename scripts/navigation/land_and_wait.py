#!/usr/bin/env python3
"""Request AUTO.LAND and wait for fresh landed + disarmed MAVROS evidence.

Used by the full-run EXIT trap, including errors/timeouts. Never force-disarms
an airborne vehicle. A timeout leaves Gazebo/PX4 alive for manual recovery.
"""
import argparse
import time
import json
import math
from pathlib import Path
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from std_msgs.msg import Bool
from mavros_msgs.msg import State, ExtendedState
from mavros_msgs.srv import SetMode, CommandBool
from geometry_msgs.msg import PoseStamped
from tf2_msgs.msg import TFMessage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--timeout', type=float, default=120)
    parser.add_argument('--config',type=Path)
    args = parser.parse_args()
    rclpy.init()
    node = Node('inspection_shutdown_landing')
    state, extended = [None], [None]
    cfg=json.loads(args.config.read_text()) if args.config else {}
    physical,velocity=[None,0.],[0.,0.]
    if cfg.get('navigation',{}).get('ground_truth_navigation') and cfg.get('drone_home'):
        previous=[None]
        def world_cb(msg):
            for item in msg.transforms:
                if item.child_frame_id!='x500_depth_0':continue
                now=time.monotonic();p=item.transform.translation
                point=(p.x,p.y,p.z)
                pose=PoseStamped()
                for axis,value,offset in zip('xyz',point,cfg['world_to_odom']):
                    setattr(pose.pose.position,axis,value+offset)
                physical[:]=[pose,now]
                if previous[0] is not None:
                    old_time,old_point=previous[0];dt=now-old_time
                    if dt>1e-5:velocity[:]=[math.dist(point,old_point)/dt,now]
                previous[0]=(now,point)
                break
        node.create_subscription(TFMessage,'/gazebo/dynamic_pose',world_cb,qos_profile_sensor_data)
    def verified_contact():
        if not (cfg.get('navigation',{}).get('ground_truth_navigation') and cfg.get('drone_home')):
            return True
        from flight_gates import home_landing,physical_landing_settled
        return (physical[0] is not None and time.monotonic()-physical[1]<2. and
            physical_landing_settled(home_landing(physical[0],cfg),velocity[0],time.monotonic()-velocity[1]))
    node.create_subscription(State, '/uas1/state', lambda m: state.__setitem__(0, m), qos_profile_sensor_data)
    node.create_subscription(ExtendedState, '/uas1/extended_state', lambda m: extended.__setitem__(0, m), qos_profile_sensor_data)
    mode = node.create_client(SetMode, '/uas1/set_mode')
    arm = node.create_client(CommandBool, '/uas1/cmd/arming')
    abort = node.create_publisher(Bool, '/navigation/abort_landing', 10)
    deadline, last = time.monotonic()+args.timeout, 0
    success = False
    try:
        while time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
            if state[0] is None or extended[0] is None:
                continue
            grounded = extended[0].landed_state == ExtendedState.LANDED_STATE_ON_GROUND
            if grounded and not state[0].armed and verified_contact():
                node.get_logger().info('[MISSION] Landed and disarmed (shutdown verified)')
                success = True
                break
            abort.publish(Bool(data=True))
            if time.monotonic()-last > 2:
                last = time.monotonic()
                if grounded and arm.service_is_ready():
                    if verified_contact():
                        arm.call_async(CommandBool.Request(value=False))
                    elif mode.service_is_ready():
                        node.get_logger().warning('FCU ground flag without settled physical contact; retaining AUTO.LAND')
                        mode.call_async(SetMode.Request(custom_mode='AUTO.LAND'))
                elif mode.service_is_ready():
                    node.get_logger().info('[MISSION] Landing (shutdown recovery)')
                    mode.call_async(SetMode.Request(custom_mode='AUTO.LAND'))
    finally:
        node.destroy_node()
        rclpy.shutdown()
    if not success:
        raise SystemExit('Landing unconfirmed: keep simulation running for recovery')


if __name__ == '__main__':
    main()
