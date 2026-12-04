"""Reject ground/glitched input before any detector backend executes."""
from types import SimpleNamespace
import numpy as np
import pytest
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import PoseStamped, TwistStamped
from mavros_msgs.msg import State, ExtendedState
from std_msgs.msg import Header, String
from sensor_msgs.msg import Image
from uas_earthen_inspection.frame_validation import InspectionFrameGate, image_rejection_reason


def textured():
    return np.random.default_rng(17).integers(10, 245, (48, 64, 3), dtype=np.uint8)


@pytest.mark.parametrize('value', [0, 255, 127])
def test_black_white_and_flat_frames_rejected(value):
    assert image_rejection_reason(np.full((48, 64, 3), value, np.uint8), np.full((48, 64), 3.))


@pytest.mark.parametrize('value', [np.nan, np.inf, 0., .05, 30.])
def test_invalid_near_and_far_depth_rejected(value):
    assert image_rejection_reason(textured(), np.full((48, 64), value))


def test_valid_facade_frame_allowed():
    assert image_rejection_reason(textured(), np.full((48, 64), 3.)) is None


@pytest.fixture
def gate():
    rclpy.init()
    node = Node('frame_gate_test')
    gate = InspectionFrameGate(node)
    gate._state(State(connected=True, armed=False))
    gate._extended(ExtendedState(landed_state=ExtendedState.LANDED_STATE_ON_GROUND))
    pose = PoseStamped()
    pose.pose.position.z = -.6  # EKF local origin need not coincide with the ground.
    gate._pose(pose)
    gate._phase(String(data='COVERAGE_ACTIVE'))
    gate._velocity(TwistStamped())
    yield gate
    node.destroy_node()
    rclpy.shutdown()


def header(gate):
    return Header(stamp=gate.node.get_clock().now().to_msg())


def test_ground_rejected_even_when_waypoint_status_says_active(gate):
    assert gate.flight_rejection_reason(header(gate))
    gate._state(State(connected=True, armed=True))
    assert gate.flight_rejection_reason(header(gate))


def test_airborne_at_height_allowed_and_landing_rejected(gate):
    gate._state(State(connected=True, armed=True))
    gate._extended(ExtendedState(landed_state=ExtendedState.LANDED_STATE_IN_AIR))
    pose = PoseStamped()
    pose.pose.position.z = 1.
    gate._pose(pose)
    assert gate.flight_rejection_reason(header(gate)) is None
    gate._extended(ExtendedState(landed_state=ExtendedState.LANDED_STATE_LANDING))
    assert gate.flight_rejection_reason(header(gate))


def _validation_fake(**extra):
    from types import MethodType
    from uas_earthen_inspection.capture_validation_node import CaptureValidationNode
    results, sent = [], []
    fake = SimpleNamespace(get_logger=lambda: SimpleNamespace(warning=lambda _: None, info=lambda _: None),
        inference_result_pub=SimpleNamespace(publish=results.append),
        pub_detections=SimpleNamespace(publish=sent.append), **extra)
    for name in ('_reject', '_publish', '_drain_pending_frames', '_process_frame'):
        if name not in extra:
            setattr(fake, name, MethodType(getattr(CaptureValidationNode, name), fake))
    return CaptureValidationNode, fake, results, sent


def test_rejected_frame_is_acknowledged_as_invalid_without_any_model():
    import json
    node, fake, results, sent = _validation_fake(
        frame_gate=SimpleNamespace(flight_rejection_reason=lambda _: 'vehicle on ground'))
    frame = Image()
    frame.header.frame_id = 'camera'
    node.frame_callback(fake, frame)
    assert len(sent) == 1 and not sent[0].detections and sent[0].header == frame.header
    result = json.loads(results[0].data)
    assert result['valid'] is False and result['reason'] == 'vehicle on ground'
    assert result['onboard_inference'] is False


def test_nonfinite_vehicle_pose_rejected(gate):
    gate._state(State(connected=True, armed=True))
    gate._extended(ExtendedState(landed_state=ExtendedState.LANDED_STATE_IN_AIR))
    pose = PoseStamped()
    pose.pose.position.z = float('nan')
    gate._pose(pose)
    assert gate.flight_rejection_reason(header(gate))


@pytest.mark.parametrize('angular', [False, True])
def test_capture_rejects_translation_and_rotation(gate, angular):
    gate._state(State(connected=True, armed=True))
    gate._extended(ExtendedState(landed_state=ExtendedState.LANDED_STATE_IN_AIR))
    pose = PoseStamped()
    pose.pose.position.z = 2.
    gate._pose(pose)
    velocity = TwistStamped()
    if angular:
        velocity.twist.angular.z = .3
    else:
        velocity.twist.linear.x = .4
    gate._velocity(velocity)
    assert gate.flight_rejection_reason(header(gate)) == 'camera moving or rotating'


def test_rgb_waits_for_matching_depth_before_validation():
    import time
    from collections import deque
    processed = []
    node, fake, results, rejected = _validation_fake(pending_frames=deque(), depth_frames=deque(), capture_pair_wait_s=1.,
        frame_gate=SimpleNamespace(flight_rejection_reason=lambda _: None, max_capture_depth_skew_s=.1),
        _process_frame=lambda frame, depth: processed.append((frame, depth)))
    frame, depth = Image(), Image()
    frame.header.stamp.sec = depth.header.stamp.sec = 4
    old_depth = Image()
    old_depth.header.stamp.sec = 1
    fake.depth_frames.append(old_depth)
    node.frame_callback(fake, frame)
    assert not processed and not rejected
    node._captured_depth_callback(fake, depth)
    assert processed == [(frame, depth)] and not rejected
    # Missing depth times out with an explicit invalid acknowledgement.
    frame2 = Image()
    frame2.header.stamp.sec = 8
    fake.pending_frames.append((frame2, time.monotonic()-2))
    fake._drain_pending_frames()
    assert len(processed) == 1 and len(rejected) == 1 and not rejected[0].detections
