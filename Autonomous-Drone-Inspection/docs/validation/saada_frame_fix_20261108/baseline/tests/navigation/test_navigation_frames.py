import copy
import math
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/navigation'))
import pytest
messages = pytest.importorskip('geometry_msgs.msg')
from navigation_frames import local_setpoint,NavigationSetpointPublisher,yaw


def pose(x=0.,y=0.,z=0.,heading=0.):
    msg = messages.PoseStamped()
    msg.pose.position.x,msg.pose.position.y,msg.pose.position.z = x,y,z
    msg.pose.orientation.z,msg.pose.orientation.w = math.sin(heading/2),math.cos(heading/2)
    return msg


def test_fixed_world_target_is_not_shifted_by_estimator_origin_or_heading():
    desired,truth,estimated = pose(11.,18.,6.,1.),pose(10.,20.,5.,.5),pose(100.,200.,50.,.7)
    result = local_setpoint(desired,truth,estimated)
    assert result.header.frame_id == 'map'
    assert result.pose.position.x == pytest.approx(100.+math.cos(.2)+2*math.sin(.2))
    assert result.pose.position.y == pytest.approx(200.+math.sin(.2)-2*math.cos(.2))
    assert result.pose.position.z == 51.
    assert yaw(result.pose.orientation) == pytest.approx(1.2)
    assert desired.pose.position.x == 11.
    # A later EKF reset changes only the converted local setpoint.
    estimated.pose.position.z += 4.
    assert local_setpoint(desired,truth,estimated).pose.position.z == 55.


def test_measured_frame_drift_compensation_has_bounded_slew(monkeypatch):
    import navigation_frames
    elapsed = [0.]
    monkeypatch.setattr(navigation_frames.time,'monotonic',lambda:elapsed[0])
    node = SimpleNamespace(pose=pose(z=5.),_local_pose=pose(z=105.),
        _local_pose_received=0.,taking_off=True,state=SimpleNamespace(armed=False),
        guard=SimpleNamespace(fail=Mock()),get_logger=Mock())
    sink=Mock();publisher=NavigationSetpointPublisher(sink,node)
    publisher.publish(pose(z=5.))
    node.state.armed=True
    node._local_pose.pose.position.z += .75
    previous=105.
    for i in range(1,201):
        elapsed[0]=i*.05;node._local_pose_received=elapsed[0]
        publisher.publish(pose(z=5.))
        command=sink.publish.call_args.args[0].pose.position.z
        assert 0 <= command-previous <= .005+1e-9
        previous=command
    assert command == pytest.approx(105.75)
    node.guard.fail.assert_not_called()


def test_boundary_recovery_uses_live_physical_to_px4_transform(monkeypatch):
    import navigation_frames
    monkeypatch.setattr(navigation_frames.time,'monotonic',lambda:10.)
    physical=pose(-4.438675,-2.135310,2.654425)
    physical.header.frame_id='odom'
    estimated=pose(-5.056,-2.694,4.645)
    estimated.header.frame_id='map'
    node=SimpleNamespace(pose=physical,_local_pose=estimated,_local_pose_received=10.,
        taking_off=False,state=SimpleNamespace(armed=True),
        guard=SimpleNamespace(recovery=SimpleNamespace(active=True),fail=Mock()),
        get_logger=Mock())
    sink=Mock();publisher=NavigationSetpointPublisher(sink,node)
    # Deliberately seed a stale bounded-slew correction. It must not displace
    # the physical recovery displacement in the setpoint sent to PX4.
    publisher.frame_reference=(copy.deepcopy(physical),copy.deepcopy(estimated))
    publisher.frame_drift=[.5,.31,-.18]
    estimated.pose.orientation.z=math.sin(1.29/2)
    estimated.pose.orientation.w=math.cos(1.29/2)
    desired=pose(-5.003981,-2.509885,3.043331)
    desired.header.frame_id='odom'
    publisher.publish(desired)
    command=sink.publish.call_args.args[0]
    delta_physical=tuple(a-b for a,b in zip(
        (desired.pose.position.x,desired.pose.position.y,desired.pose.position.z),
        (physical.pose.position.x,physical.pose.position.y,physical.pose.position.z)))
    delta_px4=tuple(a-b for a,b in zip(
        (command.pose.position.x,command.pose.position.y,command.pose.position.z),
        (estimated.pose.position.x,estimated.pose.position.y,estimated.pose.position.z)))
    assert delta_px4 == pytest.approx(delta_physical)
    assert yaw(command.pose.orientation) == pytest.approx(yaw(desired.pose.orientation))
    assert node._last_navigation_command['recovery_frame']=='live_physical_to_px4'
    node.guard.fail.assert_not_called()


def test_airborne_waypoint_preserves_physical_displacement_despite_stale_frame_drift(monkeypatch):
    import navigation_frames
    monkeypatch.setattr(navigation_frames.time,'monotonic',lambda:10.)
    physical=pose(-.13,-.302,4.048)
    local=pose(-.993,-1.238,1.708)
    node=SimpleNamespace(pose=physical,_local_pose=local,_local_pose_received=10.,
        taking_off=False,state=SimpleNamespace(armed=True),guard=SimpleNamespace(fail=Mock()),
        get_logger=Mock())
    sink=Mock();publisher=NavigationSetpointPublisher(sink,node)
    publisher.frame_reference=(copy.deepcopy(physical),copy.deepcopy(local))
    publisher.frame_drift=[3.,2.,-1.]
    goal=pose(-5.235,-3.470,1.836)
    publisher.publish(goal)
    actual=sink.publish.call_args.args[0].pose.position
    for axis in 'xyz':
        commanded_delta=getattr(actual,axis)-getattr(local.pose.position,axis)
        physical_delta=getattr(goal.pose.position,axis)-getattr(physical.pose.position,axis)
        assert commanded_delta == pytest.approx(physical_delta)
    assert node._last_navigation_command['frame_mode']=='live_physical_to_px4'
    node.guard.fail.assert_not_called()


def test_stale_estimator_pose_cannot_silently_publish_wrong_frame(monkeypatch):
    import navigation_frames
    monkeypatch.setattr(navigation_frames.time,'monotonic',lambda:10.)
    node = SimpleNamespace(pose=pose(),_local_pose=pose(),_local_pose_received=0.,
        state=SimpleNamespace(armed=True),guard=SimpleNamespace(fail=Mock()))
    sink = Mock()
    NavigationSetpointPublisher(sink,node).publish(pose(1.,2.,3.))
    sink.publish.assert_not_called()
    node.guard.fail.assert_called_once()


def test_navigation_velocity_comes_from_physical_motion_not_estimator(tmp_path):
    import json
    import rclpy
    from geometry_msgs.msg import TransformStamped
    from tf2_msgs.msg import TFMessage
    from safety.config import load_config,ROOT
    from tf_bridge_node import TfBridge
    cfg = load_config(ROOT/'config/environments/moroccan_mini_city_v2.yaml')
    config_path = tmp_path/'navigation.json'
    config_path.write_text(json.dumps(cfg))
    rclpy.init(args=['--ros-args','-p',f'environment_config:={config_path}'])
    bridge = TfBridge()
    try:
        velocities = []
        bridge.navigation_velocity_pub = SimpleNamespace(publish=velocities.append)
        t = TransformStamped()
        t.child_frame_id = 'x500_depth_0'
        t.transform.rotation.w = 1.
        t.header.stamp.sec = 1
        bridge._ground_truth_cb(TFMessage(transforms=[t]))
        t.header.stamp.sec = 2
        bridge._ground_truth_cb(TFMessage(transforms=[t]))
        assert velocities[-1].twist.linear.z == 0.
        t.header.stamp.sec = 3
        t.transform.translation.x = 1.
        bridge._ground_truth_cb(TFMessage(transforms=[t]))
        assert velocities[-1].twist.linear.x > 0.
        assert velocities[-1].header.frame_id == 'odom'
    finally:
        bridge.destroy_node()
        rclpy.shutdown()


def test_capture_uses_consistent_physical_pose_despite_large_ekf_offset(tmp_path,monkeypatch):
    import json
    import time
    import rclpy
    from path_follower import PathFollower
    from safety.config import load_config,ROOT
    monkeypatch.setattr(PathFollower,'_startup_worker',lambda self:None)
    cfg = load_config(ROOT/'config/environments/moroccan_mini_city_v2.yaml')
    path = tmp_path/'profile.json'
    path.write_text(json.dumps(cfg))
    rclpy.init(args=['--ros-args','-p',f'environment_config:={path}','-p','explicit_capture_control:=true'])
    node = PathFollower()
    try:
        estimated = pose(z=100.)
        estimated.header.frame_id = 'map'
        node._pose_cb(estimated)
        assert node.pose is None
        physical = pose(z=4.5)
        physical.header.frame_id = 'odom'
        node._navigation_pose_cb(physical)
        node._velocity_cb(messages.TwistStamped())
        node._inspection_hold = copy.deepcopy(physical)
        node.path = [copy.deepcopy(physical)]
        node._capture_started = time.monotonic()-3
        node._sim_seconds = lambda: 3.
        node._capture_pose_started_sim = 0.
        node._stable_since = 1.
        node._inspection_tick()
        assert node._capture_request is not None
        assert node.pose.pose.position.z == 4.5
    finally:
        node.guard.close()
        node.destroy_node()
        rclpy.shutdown()
