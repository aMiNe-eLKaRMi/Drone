"""Visual velocity: gating, MAVLink encoding, and no ground-truth input."""
import math
import struct
import sys
from pathlib import Path
import pytest
NAV = Path(__file__).resolve().parents[2]/'scripts/navigation'
sys.path.insert(0, str(NAV))
import mavlink_odometry as mav
from vo_velocity import VelocityGate

OK = (.01, .01)


def feed(gate, stamps, velocity=(1., 0., 0.), cov=OK):
    return [gate.offer(t, t + .3, velocity, *cov) for t in stamps]


def test_accepts_after_warmup_with_a_variance_floor():
    assert feed(VelocityGate(), [1., 1.125, 1.25, 1.375]) == [None, None, .01, .01]


def test_loss_gap_speed_jump_and_stale_are_never_sent():
    gate = VelocityGate()
    feed(gate, [1., 1.125, 1.25])
    assert gate.offer(1.375, 1.7, (1., 0., 0.), 9999., .01) is None
    assert feed(gate, [1.5, 1.625]) == [None, None]
    assert gate.offer(1.75, 2., (1., 0., 0.), *OK) == .01
    assert gate.offer(1.875, 2.1, (9., 0., 0.), *OK) is None
    assert gate.offer(5., 5.1, (1., 0., 0.), *OK) is None
    feed(gate, [5.125, 5.25, 5.375])
    assert gate.offer(5.5, 5.6, (4., 0., 0.), *OK) is None
    assert gate.offer(5.625, 7., (1., 0., 0.), *OK) is None
    assert gate.offer(5.4, 5.6, (1., 0., 0.), *OK) is None
    assert gate.offer(6., 6.1, (math.nan, 0., 0.), *OK) is None
    assert gate.counts['lost'] == 2 and gate.counts['speed'] == gate.counts['jump'] == 1
    assert gate.counts['gap'] == gate.counts['stale'] == gate.counts['order'] == 1


def test_odometry_is_decoded_by_the_project_reset_reader():
    from types import SimpleNamespace
    from frame_sync import mavlink_odometry_reset
    body = mav.payload(123456789, (1., 2., 3.), .04, 7)
    fields = mav.frame(body, 5)
    assert len(body) == fields['len'] == 233
    # compid 197 is NOT the autopilot: the reset monitor must ignore our own frame.
    assert mavlink_odometry_reset(SimpleNamespace(**fields)) is None
    assert mavlink_odometry_reset(SimpleNamespace(**dict(fields, compid=1))) == 7
    data = b''.join(v.to_bytes(8, 'little') for v in fields['payload64'])[:233]
    assert data == body
    assert struct.unpack_from('<Q', data)[0] == 123456789
    assert struct.unpack_from('<3f', data, 36) == (1., -2., -3.)
    assert all(math.isnan(v) for v in struct.unpack_from('<7f', data, 8))
    assert (data[228], data[229], data[230], data[231]) == (20, 12, 7, 2)


def test_x25_reference_vector_and_invalid_input():
    assert mav.x25(b'123456789') == 0x6F91
    for velocity, variance in (((math.nan, 0, 0), .1), ((0, 0, 0), 0.), ((0, 0, 0), math.inf)):
        with pytest.raises(ValueError):
            mav.payload(1, velocity, variance, 0)


def test_bridge_has_no_ground_truth_input():
    source = (NAV/'vo_bridge.py').read_text()
    assert '/gazebo' not in source and '/navigation/vehicle_pose' not in source
    assert source.count('create_subscription(') == 1
