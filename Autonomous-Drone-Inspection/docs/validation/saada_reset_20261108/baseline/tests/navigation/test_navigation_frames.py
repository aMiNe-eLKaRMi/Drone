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


def test_fixed_epoch_publisher_records_pair_and_rejects_reset(monkeypatch):
    import navigation_frames
    from frame_sync import xyz
    from test_frame_sync import pose as timed_pose
    elapsed=[1.]
    monkeypatch.setattr(navigation_frames.time,'monotonic',lambda:elapsed[0])
    node=SimpleNamespace(environment_config={},_sim_seconds=lambda:elapsed[0],
        state=SimpleNamespace(armed=False,mode='AUTO.LOITER'),
        guard=SimpleNamespace(fail=Mock(),fallback_mode=None,recovery=SimpleNamespace(active=False)),
        get_logger=Mock(),get_clock=Mock(),_frame_diagnostics_pub=Mock(),
        _frame_diagnostics_type=lambda **kw:SimpleNamespace(**kw))
    sink=Mock();publisher=NavigationSetpointPublisher(sink,node)
    publisher.observe('physical',timed_pose(1.,z=2.))
    publisher.observe('px4',timed_pose(1.,z=3.))
    goal=timed_pose(1.,z=5.)
    publisher.publish(goal)
    assert xyz(sink.publish.call_args.args[0])[2]==6.
    assert node._last_navigation_command['pair_skew_s']==0.
    node.state.armed=True;node.state.mode='OFFBOARD';publisher.sync.set_armed(True)
    elapsed[0]=1.1
    publisher.observe('physical',timed_pose(1.1,z=2.1))
    publisher.observe('px4',timed_pose(1.1,z=3.1))
    publisher.publish(goal)
    assert xyz(sink.publish.call_args.args[0])[2]==6.
    sink.reset_mock()
    elapsed[0]=1.2
    publisher.observe('physical',timed_pose(1.2,z=2.2))
    publisher.observe('px4',timed_pose(1.2,z=13.2))
    publisher.publish(goal)
    sink.publish.assert_not_called()
    assert 'frame_discontinuity' in node.guard.fail.call_args.args[0]
    assert node.guard.fail.call_args.kwargs=={'allow_return':False}


def test_missing_acquisition_never_publishes(monkeypatch):
    import navigation_frames
    monkeypatch.setattr(navigation_frames.time,'monotonic',lambda:10.)
    node=SimpleNamespace(environment_config={},_sim_seconds=lambda:10.,
        state=SimpleNamespace(armed=True,mode='OFFBOARD'),guard=SimpleNamespace(fail=Mock(),fallback_mode=None),get_logger=Mock(),_frame_diagnostics_pub=Mock(),_frame_diagnostics_type=lambda **kw:SimpleNamespace(**kw))
    sink=Mock();publisher=NavigationSetpointPublisher(sink,node)
    desired=pose(1.,2.,3.);desired.header.frame_id='odom'
    publisher.publish(desired)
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
    bridge.get_clock=lambda:SimpleNamespace(now=lambda:SimpleNamespace(nanoseconds=current[0]*10**9))
    current=[1]
    try:
        velocities = []
        bridge.navigation_velocity_pub = SimpleNamespace(publish=velocities.append)
        t = TransformStamped()
        t.child_frame_id = 'x500_depth_0'
        t.transform.rotation.w = 1.
        t.header.stamp.sec = 1
        bridge._ground_truth_cb(TFMessage(transforms=[t]))
        current[0]=2
        t.header.stamp.sec = 2
        bridge._ground_truth_cb(TFMessage(transforms=[t]))
        assert velocities[-1].twist.linear.z == 0.
        current[0]=3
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
        node._sim_seconds=lambda:3.
        estimated = pose(z=100.)
        estimated.header.stamp.sec=3
        estimated.header.frame_id = 'map'
        node._pose_cb(estimated)
        assert node.pose is None
        physical = pose(z=4.5)
        physical.header.stamp.sec=3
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
