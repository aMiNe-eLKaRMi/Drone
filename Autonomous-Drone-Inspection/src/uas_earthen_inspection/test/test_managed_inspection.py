"""Regression tests for the live candidate/capture/follower protocol."""
import json
import time
from types import SimpleNamespace
from unittest.mock import Mock
import numpy as np
import pytest
import rclpy
from geometry_msgs.msg import PoseStamped
from sensor_msgs.msg import Image, BatteryState
from std_msgs.msg import String
from vision_msgs.msg import Detection2DArray, Detection2D
from uas_earthen_inspection.anomaly_tracking import AnomalyRegistry
from uas_earthen_inspection.revisit_waypoint_generator import RevisitWaypointGenerator


@pytest.fixture
def managed(tmp_path):
    rclpy.init(args=['--ros-args', '-p', 'explicit_capture_control:=true',
                     '-p', f'anomaly_output_dir:={tmp_path}'])
    node = RevisitWaypointGenerator()
    node.camera_info = SimpleNamespace(width=640, height=480)
    node._target_visible = lambda *args: True
    a, _ = node.registry.observe('crack', (4., 0., 5.), .8, 1., (-1., 0., 0.))
    node.registry.schedule((0., 0., 5.))
    yield node, a
    node.destroy_node()
    rclpy.shutdown()


def exposure():
    msg = Detection2DArray()
    msg.header.stamp.sec = 2
    return msg, np.zeros((480, 640, 3), dtype=np.uint8)


def observation(position=(4., 0., 5.), confidence=.9):
    return dict(class_name='crack', target=position, confidence=confidence,
                normal=(-1., 0., 0.), bbox=(320., 240., 80., 80.))


def test_confirmation_updates_requested_target_even_when_neighbour_is_closer():
    r = AnomalyRegistry()
    a, _ = r.observe('crack', (0., 0., 5.), .9, 1.)
    b, _ = r.observe('crack', (1., 0., 5.), .8, 1.)
    r.schedule((0., 0., 5.))
    r.record_confirmation(a.id, (.6, 0., 5.), .95, 2.)
    r.resolve(a.id, valid=True, confidence=.95)
    assert a.status == 'CONFIRMED' and a.observations == 2
    assert b.status == 'CANDIDATE' and b.observations == 1


def test_perpendicular_facades_are_not_merged():
    r = AnomalyRegistry()
    r.observe('crack', (0., 0., 5.), .9, 1., (-1., 0., 0.))
    _, merged = r.observe('crack', (.1, .1, 5.), .9, 2., (0., -1., 0.))
    assert not merged and len(r.anomalies) == 2


def test_all_declared_regions_share_one_coverage_completion():
    from coverage_planner import CoveragePlanner
    from safety.config import load_config, ROOT
    rclpy.init()
    node = CoveragePlanner()
    try:
        cfg = load_config(ROOT/'config/environments/moroccan_mini_city_v2.yaml')
        cfg['mission']['coverage_mode'] = 'regions'
        cfg['mission']['regions'] = [dict(facade_x_min=5.,facade_x_max=6.),
                                     dict(facade_x_min=6.,facade_x_max=7.,alt_min=6.,alt_max=6.)]
        node.environment_config = cfg
        published = []
        node.path_pub = SimpleNamespace(publish=published.append)
        node.pairs_pub = SimpleNamespace(publish=lambda _: None)
        node._publish_path()
        node._publish_path()  # Late camera info/fallback must not restart it.
        assert len(published) == 1
        points = published[0].poses
        assert len(points) == 6
        assert points[0].pose.position.x == 5.
        assert points[-1].pose.position.x == 7.
        assert points[-1].pose.position.z == 6.
    finally:
        node.destroy_node()
        rclpy.shutdown()


@pytest.mark.parametrize('gate_reason', [None, 'depth invalid'])
def test_capture_validation_acknowledges_every_exposure_without_detections(gate_reason):
    """Valid exposures complete as processed (no onboard model); invalid ones are explicit."""
    import json
    from types import MethodType
    from uas_earthen_inspection.capture_validation_node import CaptureValidationNode
    published, results = [], []
    node = SimpleNamespace(frame_gate=SimpleNamespace(rgbd_rejection_reason=lambda *args:
        (gate_reason, np.zeros((480,640,3),np.uint8))), frame_number=0,
        bridge=SimpleNamespace(imgmsg_to_cv2=lambda *a, **k: np.full((4,4), 2.0)),
        get_logger=Mock(), pub_detections=SimpleNamespace(publish=published.append),
        inference_result_pub=SimpleNamespace(publish=results.append))
    node._publish = MethodType(CaptureValidationNode._publish, node)
    node._reject = MethodType(CaptureValidationNode._reject, node)
    depth = Image()
    depth.encoding = '32FC1'
    CaptureValidationNode._process_frame(node, Image(), depth)
    assert len(published) == 1 and not published[0].detections
    result = json.loads(results[0].data)
    assert result['valid'] is (gate_reason is None) and result['raw_boxes'] == 0
    if gate_reason is None:
        assert result['frame_number'] == 1 and result['mean_depth_m'] == 2.0


def test_confirmation_with_unlocalizable_boxes_is_not_false_positive(managed):
    node, a = managed
    msg, image = exposure()
    msg.detections.append(Detection2D())
    node._confirm(dict(anomaly_id=a.id, request_id='r'),
                  [observation((4., 2., 5.))], msg, image, rejected=1)
    assert a.status == 'CANDIDATE'
    assert node.registry.report()['false_positives'] == 0


def test_confirmation_keeps_new_defects_and_saves_separate_photos(managed):
    node, a = managed
    msg, image = exposure()
    a.initial_image = node._save_image(a.id, 'initial', image, [])
    node._confirm(dict(anomaly_id=a.id, request_id='r'),
                  [observation(), observation((4., 2., 5.))], msg, image)
    assert a.status == 'CONFIRMED' and a.observations == 2
    assert node.registry.work()['pending_revisits'] == 1
    assert a.initial_image != a.revisit_image
    saved = json.loads((node.artifacts/a.id/'detection.json').read_text())
    assert saved['confirmation_confidence'] == .9


def test_rejected_revisit_releases_active_confirmation(managed):
    node, a = managed
    node._execution_failed(String(data=json.dumps(dict(anomaly_id=a.id, reason='blocked route'))))
    assert node.registry.active is None
    assert node.registry.work()['pending_revisits'] == 1
    assert node.registry.work()['pending_confirmations'] == 0


def test_capture_waits_for_exposure_after_request(monkeypatch):
    from uas_earthen_inspection.per_waypoint_capture_node import PerWaypointCaptureNode
    rclpy.init()
    node = PerWaypointCaptureNode()
    try:
        node.save_frames = False
        node.frame_gate.flight_rejection_reason = lambda _: None
        node.frame_gate.rgbd_rejection_reason = lambda *args: (None, np.zeros((4,4,3), np.uint8))
        old = Image()
        old.header.stamp.sec = 1
        node.latest_rgb_msg = old
        node.depth_buffer.append(old)
        node.request_callback(String(data=json.dumps(dict(request_id='r', phase='initial'))))
        assert node.pending_request is not None
        new = Image()
        ns = node.pending_request[0]['requested_stamp']+1
        new.header.stamp.sec, new.header.stamp.nanosec = divmod(ns, 10**9)
        node.latest_rgb_msg = new
        node.depth_buffer.append(new)
        node._try_request()
        assert node.pending_request is None
    finally:
        node.destroy_node()
        rclpy.shutdown()


@pytest.mark.parametrize('pending', ['pending_revisits', 'pending_confirmations', 'pending_captures', 'unresolved', None])
def test_live_follower_waits_for_registry_before_landing(monkeypatch, pending):
    from path_follower import PathFollower
    monkeypatch.setattr(PathFollower, '_startup_worker', lambda self: None)
    rclpy.init(args=['--ros-args', '-p', 'explicit_capture_control:=true'])
    node = PathFollower()
    try:
        node.pose = PoseStamped()
        node.pose.pose.position.z = 3.
        node._primary_done = node.land_on_completion = node.startup_complete = True
        node.taking_off = False
        node._planner_status = 'IDLE'
        work = dict(initial_finished=True, pending_revisits=0, pending_confirmations=0, pending_captures=0)
        if pending:
            work[pending] = 1
        node._work_cb(String(data=json.dumps(work)))
        node._completion_since = time.monotonic()-6.
        modes = []
        node._call_set_mode = modes.append
        node._timer_cb()
        assert node.landing == (pending in (None, 'unresolved'))
        if pending and pending != 'unresolved':
            node._battery_cb(BatteryState(percentage=.14))
            assert node._returning_home and node.fault and not node.landing
            node._battery_cb(BatteryState(percentage=.09))
            assert node.landing and node.fault and modes[-1] == 'AUTO.LAND'
    finally:
        node.destroy_node()
        rclpy.shutdown()


def test_failed_waypoint_is_retried_and_never_counted_as_completed(monkeypatch):
    from path_follower import PathFollower
    monkeypatch.setattr(PathFollower,'_startup_worker',lambda self: None)
    rclpy.init(args=['--ros-args','-p','explicit_capture_control:=true'])
    node = PathFollower()
    try:
        node.pose = PoseStamped()
        node.pose.pose.position.z = 5.
        first,second = PoseStamped(),PoseStamped()
        first.pose.position.x, second.pose.position.x = 1.,2.
        first.pose.position.z = second.pose.position.z = 5.
        node._coverage_all = [first,second]
        node.path = [first,second]
        node.environment_config = dict(navigation=dict(max_waypoint_retries=1))
        node.taking_off = False
        node.guard = SimpleNamespace(monitor=lambda:False,track=lambda *args:(None,False,True),
            reset=lambda:None,skipped=[],replans={},last_failure='blocked_grid_connector')
        node._timer_cb()
        assert node.path == [second,first]
        assert not node._failed_captures and not node._completed_waypoints and not node._primary_done
        node._timer_cb()
        node._timer_cb()
        assert len(node._failed_captures) == 1 and node.path == [second]
        assert not node._primary_done and not node.landing
        node._timer_cb()
        assert node._primary_done and len(node._failed_captures) == 2
        assert len(node._completed_waypoints) == 0
        node.land_on_completion = True
        node._planner_status = 'IDLE'
        node._work_cb(String(data=json.dumps(dict(initial_finished=True,pending_revisits=0,
            pending_confirmations=0,pending_captures=0))))
        node._completion_since = time.monotonic()-6.
        node._timer_cb()
        assert node._returning_home and 'work_blocked_after_retries' in node._stop_reason
        assert node.fault and not node.landing
    finally:
        node.destroy_node()
        rclpy.shutdown()


@pytest.mark.parametrize('percent',[60.,70.,80.,90.])
def test_available_battery_never_stops_inspection(monkeypatch,percent):
    from path_follower import PathFollower
    monkeypatch.setattr(PathFollower,'_startup_worker',lambda self:None)
    rclpy.init()
    node = PathFollower()
    try:
        node._call_set_mode = Mock()
        node._battery_cb(BatteryState(percentage=percent/100))
        assert not node.low_battery and not node.landing and not node._returning_home
        node._call_set_mode.assert_not_called()
    finally:
        node.destroy_node()
        rclpy.shutdown()


def test_quality_rejection_replans_same_waypoint_without_counting_success(monkeypatch):
    from path_follower import PathFollower
    monkeypatch.setattr(PathFollower,'_startup_worker',lambda self:None)
    rclpy.init(args=['--ros-args','-p','explicit_capture_control:=true'])
    node = PathFollower()
    try:
        target = PoseStamped()
        target.pose.position.z = 5.
        node.path = [target]
        node._inspection_hold = target
        node._capture_attempt = 1
        node._capture_outcome = dict(outcome='rejected',reason='RGB has no usable visual detail')
        node.guard = SimpleNamespace(map=SimpleNamespace(point_free=lambda _:True),
                                     improve_initial_view=lambda *args:True)
        node._inspection_tick()
        assert node._inspection_hold is None and node.path == [target]
        assert not node._completed_waypoints and not node._failed_captures
        assert node._capture_request is None and node._capture_outcome is None
    finally:
        node.destroy_node()
        rclpy.shutdown()


def test_two_views_at_same_position_have_distinct_completion_ids(monkeypatch):
    import copy
    from path_follower import PathFollower
    monkeypatch.setattr(PathFollower,'_startup_worker',lambda self:None)
    rclpy.init()
    node = PathFollower()
    try:
        a = PoseStamped()
        a.pose.position.z = 5.
        b = copy.deepcopy(a)
        node._coverage_all = [a,b]
        node.path = [a,b]
        node._capture_outcome = dict(outcome='processed')
        node._release_inspection_waypoint()
        node._capture_outcome = dict(outcome='processed')
        node._release_inspection_waypoint()
        assert node._completed_waypoints == {'WP_0001','WP_0002'}
    finally:
        node.destroy_node()
        rclpy.shutdown()


def test_capture_ack_survives_slow_control_callback(monkeypatch):
    """Exercise real ROS delivery while command publication exceeds its period."""
    import threading
    from rclpy.executors import MultiThreadedExecutor
    from path_follower import PathFollower
    monkeypatch.setattr(PathFollower, '_startup_worker', lambda self: None)
    rclpy.init()
    node = PathFollower()
    node._capture_request = {'request_id': 'slow-control-capture'}
    node.sp_pub = SimpleNamespace(publish=lambda msg: time.sleep(.15))
    publisher = node.create_publisher(String, '/inspection/capture_complete', 10)
    executor = MultiThreadedExecutor(num_threads=3)
    executor.add_node(node)
    worker = threading.Thread(target=executor.spin)
    worker.start()
    try:
        deadline = time.monotonic()+3.
        while node._capture_outcome is None and time.monotonic() < deadline:
            publisher.publish(String(data=json.dumps(dict(request_id='slow-control-capture', outcome='processed'))))
            time.sleep(.05)
        assert node._capture_outcome == dict(request_id='slow-control-capture', outcome='processed')
    finally:
        executor.shutdown()
        worker.join(timeout=3)
        node.destroy_node()
        rclpy.shutdown()
