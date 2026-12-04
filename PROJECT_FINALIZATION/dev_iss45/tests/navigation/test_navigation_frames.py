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


def test_home_velocity_received_between_clock_reads_is_not_marked_future(monkeypatch):
    import navigation_frames
    from frame_sync import xyz
    from test_frame_sync import pose as timed_pose

    elapsed=iter((10.0,10.013))
    monkeypatch.setattr(navigation_frames.time,'monotonic',lambda:next(elapsed))
    node=SimpleNamespace(environment_config={},_sim_seconds=lambda:10.,
        state=SimpleNamespace(armed=True,mode='OFFBOARD'),
        guard=SimpleNamespace(fail=Mock(),fallback_mode=None,recovery=SimpleNamespace(active=False)),
        _home_approach=SimpleNamespace(phase='descending'),
        _velocity_sample=lambda:((0.,0.,0.),10.012),
        get_logger=Mock(),get_clock=Mock(),_frame_diagnostics_pub=Mock(),
        _frame_diagnostics_type=lambda **kw:SimpleNamespace(**kw))
    sink=Mock();publisher=NavigationSetpointPublisher(sink,node)
    publisher.sync.add('physical',timed_pose(10.,z=2.),10.,9.99)
    publisher.sync.add('px4',timed_pose(10.,z=3.),10.,9.99)
    publisher.publish(timed_pose(10.,z=5.))

    sink.publish.assert_called_once()
    assert xyz(sink.publish.call_args.args[0])[2]==6.
    node.guard.fail.assert_not_called()


def test_home_approach_snapshots_receipt_before_monotonic_read(monkeypatch):
    import json
    import path_follower
    from flight_gates import HomeApproach

    clock=[10.0]
    def monotonic():
        value=clock[0]
        clock[0]=10.012  # simulate a ROS pose callback between the two reads
        return value
    monkeypatch.setattr(path_follower.time,'monotonic',monotonic)

    class Guard:
        fallback_mode=None
        def fail(self,*args,**kwargs):
            raise AssertionError((args,kwargs))
        def pose_command(self,target,home):
            return pose(target[0],target[1],target[2])
        @property
        def pose_time(self):
            return clock[0]

    node=path_follower.PathFollower.__new__(path_follower.PathFollower)
    node._home_approach=HomeApproach((0.,0.,1.),.1,0.)
    node._home_approach.phase='descending'
    node._velocity_sample=lambda:((0.,0.,0.),10.)
    node.guard=Guard()
    node.sp_pub=Mock()
    node.pose=pose(1.)
    node._local_pose=None
    node.environment_config={'world_to_odom':[0.,0.,0.]}
    node.state=SimpleNamespace(armed=True,mode='OFFBOARD')
    node._sim_seconds=lambda:10.
    node.get_logger=Mock()

    node._home_approach_tick((0.,0.,1.))

    outcome=node._home_approach
    assert outcome.failure is None
    logged=json.loads(node.get_logger().info.call_args.args[0].removeprefix('[HOME_APPROACH] '))
    assert logged['pose_age_s']==0.
    assert logged['velocity_age_s']==0.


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


def test_depth_camera_info_optical_axes_are_rotated_into_body_axes():
    from tf_bridge_node import OPTICAL_TO_BODY_QUATERNION

    x, y, z, w = OPTICAL_TO_BODY_QUATERNION

    def rotate(vector):
        # Quaternion-vector rotation, matching the TF interpretation.
        qv = (x, y, z)
        cross = (qv[1]*vector[2]-qv[2]*vector[1],
                 qv[2]*vector[0]-qv[0]*vector[2],
                 qv[0]*vector[1]-qv[1]*vector[0])
        twice = tuple(2*v for v in cross)
        second = (qv[1]*twice[2]-qv[2]*twice[1],
                  qv[2]*twice[0]-qv[0]*twice[2],
                  qv[0]*twice[1]-qv[1]*twice[0])
        return tuple(vector[i] + w*twice[i] + second[i] for i in range(3))

    assert rotate((1., 0., 0.)) == (0., -1., 0.)  # optical right -> body right
    assert rotate((0., 1., 0.)) == (0., 0., -1.)  # optical down -> body down
    assert rotate((0., 0., 1.)) == (1., 0., 0.)   # optical forward -> body forward


def test_navigation_depth_receipt_trace_uses_monotonic_and_acquisition(monkeypatch):
    import rclpy
    from safety.ros_guard import NavigationGuard

    received = iter((100.0, 100.25))
    monkeypatch.setattr('safety.ros_guard.time.monotonic', lambda: next(received))
    logger = Mock()
    node = SimpleNamespace(_sim_seconds=lambda: 10.3, get_logger=lambda: logger,
                           get_publishers_info_by_topic=lambda topic: [])
    guard = SimpleNamespace(node=node, depth_time=None, depth_stamp=None,
                            depth_count=0, depth_last_gap=None, _depth_log_at=0.,
                            depth_qos_logged=False)
    msg = SimpleNamespace(header=SimpleNamespace(
        stamp=SimpleNamespace(sec=10, nanosec=0), frame_id='depth_optical'))

    NavigationGuard.depth_cb(guard, msg)
    msg.header.stamp.sec = 10
    msg.header.stamp.nanosec = 250_000_000
    NavigationGuard.depth_cb(guard, msg)

    assert guard.depth_count == 2
    assert guard.depth_last_gap == pytest.approx(0.25)
    assert guard.depth_stamp == pytest.approx(10.25)
    assert guard.depth_time == pytest.approx(100.25)
    assert any('[NAV_DEPTH_QOS]' in call.args[0] for call in logger.info.call_args_list)
    assert any('[NAV_DEPTH_RECEIPT]' in call.args[0] and 'acquisition=10.000000' in call.args[0]
               for call in logger.info.call_args_list)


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


def test_sensor_profile_tf_follows_the_ekf_estimate_not_ground_truth(tmp_path):
    """ISS-43: in the sensor profile, exposure poses, defect localisation and
    the OctoMap must come from the EKF2 estimate; ground truth only in the
    stable profile."""
    import json, rclpy
    from geometry_msgs.msg import PoseStamped
    from safety.config import load_config, ROOT
    from tf_bridge_node import TfBridge
    results = {}
    for name in ('residence_saada.yaml', 'residence_saada_sensors_experimental.yaml'):
        cfg = load_config(ROOT/'config/environments'/name)
        cfg['world_to_odom'] = [1., 2., 3.]
        path = tmp_path/f'{name}.json'
        path.write_text(json.dumps(cfg))
        rclpy.init(args=['--ros-args', '-p', f'environment_config:={path}'])
        bridge = TfBridge()
        try:
            sent = []
            bridge.tf_broadcaster = type('B', (), {'sendTransform': lambda self, t: sent.append(t)})()
            pose = PoseStamped()
            pose.pose.position.x, pose.pose.position.y, pose.pose.position.z = 4., 5., 6.
            pose.pose.orientation.w = 1.
            bridge._pose_cb(pose)
            results[name] = (bridge.world_offset, [(t.child_frame_id, t.transform.translation.x) for t in sent])
        finally:
            bridge.destroy_node()
            rclpy.shutdown()
    assert results['residence_saada.yaml'][0] == (1., 2., 3.)
    assert results['residence_saada.yaml'][1] == []                      # TF comes from ground truth
    assert results['residence_saada_sensors_experimental.yaml'][0] is None
    assert results['residence_saada_sensors_experimental.yaml'][1] == [('base_link', 4.)]   # TF = EKF pose
