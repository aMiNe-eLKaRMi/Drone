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
from geometry_msgs.msg import PoseStamped, TwistStamped
from tf2_msgs.msg import TFMessage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--timeout', type=float, default=120)
    parser.add_argument('--config',type=Path)
    parser.add_argument('--reason',default='launcher_exit_cleanup')
    parser.add_argument('--launcher-exit-code',type=int)
    args = parser.parse_args()
    # ISS-50 (1 Dec 2026): with ROS/DDS communication broken, no MAVROS state
    # ever arrived and the process then hung for > 19 min in the ROS shutdown,
    # blocking the EXIT trap. A hard process deadline guarantees the trap
    # continues; a non-zero exit keeps the landing UNCONFIRMED.
    # ISS-72 (4 Dec 2026): a Python handler never runs while the main thread is
    # stuck in native DDS code (37 min observed): keep the kernel default action,
    # which ends the process with a non-zero status whatever it is doing.
    import signal
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.alarm(int(args.timeout) + 30)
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
    truth=bool(cfg.get('navigation',{}).get('ground_truth_navigation') and cfg.get('drone_home'))
    sensor=bool(cfg.get('drone_home')) and not truth
    if sensor:
        # ISS-29: sensor profile. No ground truth: require a fresh, settled
        # EKF estimate (MAVROS) instead of accepting the ground flag alone.
        def ekf_pose_cb(msg):
            physical[:]=[msg,time.monotonic()]
        def ekf_velocity_cb(msg):
            v=msg.twist.linear
            velocity[:]=[(v.x,v.y,v.z),time.monotonic()]
        node.create_subscription(PoseStamped,'/uas1/local_position/pose',ekf_pose_cb,qos_profile_sensor_data)
        node.create_subscription(TwistStamped,'/uas1/local_position/velocity_local',ekf_velocity_cb,qos_profile_sensor_data)
    stable_since=[None]
    def verified_contact():
        if not (truth or sensor):
            return True
        from flight_gates import physical_contact_settled,sensor_contact_settled
        now=time.monotonic()
        moving_check=(sensor_contact_settled(velocity[0],now-velocity[1]) if sensor and isinstance(velocity[0],tuple)
                      else physical_contact_settled(velocity[0],now-velocity[1]) if not sensor else False)
        settled=(physical[0] is not None and now-physical[1]<2. and moving_check)
        stable_since[0]=(stable_since[0] or now) if settled else None
        return stable_since[0] is not None and now-stable_since[0]>=.5
    received={}
    def keep(slot,name):
        def callback(m):
            slot[0]=m;received[name]=time.monotonic()
        return callback
    node.create_subscription(State, '/uas1/state', keep(state,'state'), qos_profile_sensor_data)
    node.create_subscription(ExtendedState, '/uas1/extended_state', keep(extended,'extended'), qos_profile_sensor_data)
    def fresh_fcu():
        now=time.monotonic()
        return all(now-received.get(name,-math.inf)<2. for name in ('state','extended'))
    mode = node.create_client(SetMode, '/uas1/set_mode')
    arm = node.create_client(CommandBool, '/uas1/cmd/arming')
    abort = node.create_publisher(Bool, '/navigation/abort_landing', 10)
    deadline, last = time.monotonic()+args.timeout, 0
    success = False
    try:
        while time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
            if state[0] is None or extended[0] is None:
                if time.monotonic()-last > 10:
                    last = time.monotonic()
                    node.get_logger().warning('[LANDING_WAIT] no MAVROS state/extended_state received yet '
                        f'(state={state[0] is not None}, extended={extended[0] is not None})')
                continue
            grounded = extended[0].landed_state == ExtendedState.LANDED_STATE_ON_GROUND
            if grounded and not state[0].armed and fresh_fcu() and verified_contact():
                from flight_gates import home_landing
                if truth:
                    outcome=home_landing(physical[0],cfg)
                else:
                    # Sensor profile: the H verdict belongs to the navigation
                    # gate, which holds the pre-takeoff ground reference.
                    outcome={'status':'landed','source':'sensor_exit_trap' if sensor else 'fcu_flags'}
                node.get_logger().info('[MISSION] Physical contact and disarm verified; '
                                       f"landing_result={json.dumps(outcome,separators=(',',':'))}")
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
                    position=None
                    if physical[0] is not None:
                        p=physical[0].pose.position
                        position=[float(p.x),float(p.y),float(p.z)]
                    node.get_logger().warning('[MODE_REQUEST] '+json.dumps(dict(
                        mode='AUTO.LAND',caller='land_and_wait.shutdown_recovery',
                        reason=args.reason,launcher_exit_code=args.launcher_exit_code,
                        armed=bool(state[0].armed),current_mode=state[0].mode,
                        landed_state=int(extended[0].landed_state),position_odom=position),separators=(',',':')))
                    future=mode.call_async(SetMode.Request(custom_mode='AUTO.LAND'))
                    def report_mode_response(done):
                        try:
                            response=done.result()
                            detail=dict(mode='AUTO.LAND',caller='land_and_wait.shutdown_recovery',
                                        mode_sent=bool(response.mode_sent),error=None)
                        except Exception as exc:
                            detail=dict(mode='AUTO.LAND',caller='land_and_wait.shutdown_recovery',
                                        mode_sent=False,error=f'{type(exc).__name__}: {exc}')
                        node.get_logger().warning('[MODE_RESPONSE] '+json.dumps(detail,separators=(',',':')))
                    future.add_done_callback(report_mode_response)
    finally:
        node.destroy_node()
        rclpy.shutdown()
    if not success:
        raise SystemExit('Landing unconfirmed: keep simulation running for recovery')


if __name__ == '__main__':
    main()
