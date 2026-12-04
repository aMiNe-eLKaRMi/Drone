"""Run under the ROS environment: pytest -q test/test_revisit_pipeline.py."""
import math
import sys
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pytest
import rclpy
from geometry_msgs.msg import TransformStamped, Pose, PoseStamped
from sensor_msgs.msg import CameraInfo
from vision_msgs.msg import Detection2DArray, Detection2D, ObjectHypothesisWithPose, ObjectHypothesis
from std_msgs.msg import String
from uas_earthen_inspection.detection_utils import get_detection_score, set_detection_hypothesis
from uas_earthen_inspection.revisit_waypoint_generator import RevisitWaypointGenerator


class Sink:
    def __init__(self): self.messages = []
    def publish(self, msg): self.messages.append(msg)


@pytest.fixture
def generator():
    rclpy.init()
    node = RevisitWaypointGenerator()
    node.pub_revisit_path = Sink()
    node.processed_pub = Sink()
    info = CameraInfo(width=640, height=480)
    info.k = [465., 0., 320., 0., 465., 240., 0., 0., 1.]
    node._info_cb(info)
    transform = TransformStamped()
    transform.header.frame_id = 'odom'
    transform.child_frame_id = 'camera'
    transform.transform.translation.y = 10.
    transform.transform.translation.z = 3.
    # Optical camera frame (x right, y down, z forward) looking along world +y,
    # as recorded in flight (e.g. C2 exposure quaternion -0.707,-0.015,0.011,0.707).
    # Former fixture: a FLU frame, which the real TF tree never publishes.
    transform.transform.rotation.x = -math.sqrt(.5)
    transform.transform.rotation.w = math.sqrt(.5)
    node.tf_buffer.set_transform_static(transform, 'test')
    depth = node.bridge.cv2_to_imgmsg(np.full((480, 640), 3., dtype=np.float32), encoding='32FC1')
    depth.header.frame_id = 'camera'
    depth.header.stamp.sec = 1
    node.captured_depth_callback(depth)
    yield node
    node.destroy_node()
    rclpy.shutdown()


def detection(conf=.73, width=80., height=80.):
    msg = Detection2DArray()
    msg.header.frame_id = 'camera'
    msg.header.stamp.sec = 1
    det = Detection2D()
    det.bbox.center.position.x = 320.
    det.bbox.center.position.y = 240.
    det.bbox.size_x, det.bbox.size_y = width, height
    result = ObjectHypothesisWithPose()
    assert set_detection_hypothesis(result, 'crack', conf)
    det.results.append(result)
    msg.detections.append(det)
    return msg


def test_installed_message_compatibility():
    result = ObjectHypothesisWithPose()
    assert 'hypothesis' in result.get_fields_and_field_types()
    assert 'score' not in result.get_fields_and_field_types()
    assert set_detection_hypothesis(result, 'crack', .73)
    assert get_detection_score(result) == .73
    assert get_detection_score(ObjectHypothesis(score=.8)) == .8
    for value in [None, 'bad', float('nan'), float('inf'), -1., 1.1]:
        assert get_detection_score(SimpleNamespace(score=value)) is None
    assert get_detection_score(object()) is None


def test_good_detection_uses_capture_tf_and_publishes_odom(generator):
    generator.detections_callback(detection())
    published = generator.pub_revisit_path.messages
    assert len(published) == 1
    assert published[0].header.frame_id == 'odom'
    pose = published[0].poses[0]
    assert pose.position.x == pytest.approx(0., abs=1e-6)
    assert pose.position.y == pytest.approx(10.54)
    assert pose.position.z == pytest.approx(3.)
    assert pose.orientation.z == pytest.approx(math.sqrt(.5))
    assert generator.processed_pub.messages[-1].data == '1000000000'


@pytest.mark.parametrize('conf,w,h', [(.25, 80., 80.), (.73, 639., 473.)])
def test_weak_and_oversized_detections_rejected(generator, conf, w, h):
    generator.detections_callback(detection(conf, w, h))
    assert not generator.pub_revisit_path.messages
    assert generator.processed_pub.messages


def test_missing_depth_does_not_invent_target(generator):
    generator.depth_frames.clear()
    generator.detections_callback(detection())
    assert not generator.pub_revisit_path.messages


def test_invalid_depth_rejected(generator):
    depth = generator.depth_frames[-1]
    depth.data = np.full((480, 640), np.inf, dtype=np.float32).tobytes()
    generator.detections_callback(detection())
    assert not generator.pub_revisit_path.messages


def navigation_module(name):
    import importlib.util
    root = Path(__file__).resolve().parents[3]
    location = root / 'scripts' / 'navigation' / (name + '.py')
    if not location.exists():
        location = Path('/home/uas/scripts/navigation') / (name + '.py')
    spec = importlib.util.spec_from_file_location(name, location)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_planner_executes_full_revisit_and_ignores_repeated_status():
    from geometry_msgs.msg import PoseArray
    module = navigation_module('planner_3d')
    rclpy.init()
    planner = module.Planner3D()
    try:
        planner.path_pub = Sink()
        planner.revisit_status_pub = Sink()
        planner.pose = Pose()
        planner.pose.position.z = 2.
        goal = Pose()
        goal.position.x, goal.position.z = 4., 2.
        goal.orientation.z = math.sqrt(.5)
        goal.orientation.w = math.sqrt(.5)
        targets = PoseArray()
        targets.header.frame_id = 'odom'
        targets.poses = [goal, goal]
        planner.revisit_cb(targets)
        planner._follower_status_cb(String(data='COVERAGE_DONE'))
        assert len(planner.path_pub.messages) == 1
        assert len(planner._revisit_queue) == 1
        assert planner.path_pub.messages[0].poses[-1].pose.position.x == 4.
        assert planner.path_pub.messages[0].poses[-1].pose.orientation.z == goal.orientation.z
        planner._follower_status_cb(String(data='COVERAGE_DONE'))
        assert len(planner.path_pub.messages) == 1
        planner._follower_status_cb(String(data='REVISIT_ACTIVE'))
        planner._follower_status_cb(String(data='REVISIT_LEG_DONE'))
        assert len(planner.path_pub.messages) == 2
        planner._follower_status_cb(String(data='REVISIT_ACTIVE'))
        planner._follower_status_cb(String(data='REVISIT_LEG_DONE'))
        assert planner.revisit_status == 'IDLE'
    finally:
        planner.destroy_node()
        rclpy.shutdown()


def test_follower_keeps_camera_yaw_and_waits_for_processing(monkeypatch):
    module = navigation_module('path_follower')
    monkeypatch.setattr(module.PathFollower, '_startup_worker', lambda self: None)
    rclpy.init()
    follower = module.PathFollower()
    try:
        follower.sp_pub = Sink()
        follower.taking_off = False
        follower.pose = PoseStamped()
        follower.pose.pose.position.z = 2.
        target = PoseStamped()
        target.pose.position.x, target.pose.position.z = 4., 2.
        target.pose.orientation.z = math.sqrt(.5)
        target.pose.orientation.w = math.sqrt(.5)
        follower.path = [target]
        follower._timer_cb()
        assert follower.sp_pub.messages[-1].pose.orientation.z == pytest.approx(math.sqrt(.5))
        follower.path = []
        follower._primary_done = True
        follower.land_on_completion = True
        follower._planner_status = 'IDLE'
        follower._capture_stamps = {'1'}
        follower._processed_stamps = set()
        follower._timer_cb()
        assert not follower.landing
        follower._processed_stamps = {'1'}
        follower._completion_since = module.time.monotonic()-6
        modes = []
        follower._call_set_mode = modes.append
        follower._timer_cb()
        assert follower.landing and modes == ['AUTO.LAND']
        follower.state.armed = True
        follower.state.mode = 'AUTO.LAND'
        follower._timer_cb()
        assert modes == ['AUTO.LAND']
        follower.landed = True
        requests = []
        follower.arm_cli = SimpleNamespace(call_async=requests.append)
        follower._last_req_time = 0
        follower._timer_cb()
        assert len(requests) == 1 and not requests[0].value
        follower.state.armed = False
        follower.startup_complete = True  # Simulate the successful takeoff that this test bypasses.
        follower._timer_cb()
        assert follower.current_status == 'MISSION_COMPLETE'
    finally:
        follower.destroy_node()
        rclpy.shutdown()


def test_stale_depth_rejected(generator):
    msg = detection()
    msg.header.stamp.sec = 2
    generator.detections_callback(msg)
    assert not generator.pub_revisit_path.messages


def test_optical_right_maps_to_negative_body_y(generator):
    # Camera looking along +Y: image right (optical +x) points towards world +X.
    msg = detection()
    msg.detections[0].bbox.center.position.x = 400.
    generator.detections_callback(msg)
    pose = generator.pub_revisit_path.messages[0].poses[0]
    assert pose.position.x > 0
