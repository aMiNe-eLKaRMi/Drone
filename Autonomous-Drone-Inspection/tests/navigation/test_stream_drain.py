"""ISS-64: no lost pose under an interpreter stall, real outages still detected."""
import gc
import struct
import sys
import time
from collections import deque
from pathlib import Path
import numpy as np
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts/navigation'))
from stream_drain import StallMonitor, drained, mavlink_msgid


class Handle:
    def __init__(self, items):
        self.items = deque(items)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def take_message(self, kind, raw):
        return (self.items.popleft(), {}) if self.items else None


class Sub:
    msg_type, raw = object, False

    def __init__(self, items):
        self.handle = Handle(items)


def test_drain_takes_the_whole_backlog_in_order_and_is_bounded():
    assert list(drained(Sub(range(1, 25)), 0)) == list(range(25))
    sub = Sub(range(1000))
    assert len(list(drained(sub, -1, limit=256))) == 257
    assert len(sub.handle.items) == 744


def test_mavlink_msgid_matches_real_serialization():
    pytest.importorskip('rclpy')
    from mavros_msgs.msg import Mavlink
    from rclpy.serialization import deserialize_message, serialize_message
    for frame in ('', 'a', 'map', 'long_frame_name'):
        for msgid in (0, 30, 331, 0xFFFFFF):
            m = Mavlink(msgid=msgid, sysid=1, compid=1, len=230, payload64=[1, 2, 3])
            m.header.frame_id = frame
            raw = serialize_message(m)
            assert mavlink_msgid(raw) == msgid
            assert deserialize_message(raw, Mavlink).payload64[1] == 2


def test_unreadable_mavlink_is_never_silently_dropped():
    assert mavlink_msgid(b'') is None
    assert mavlink_msgid(b'\0\0' + b'\0'*40) is None
    assert mavlink_msgid(b'\0\1\0\0' + b'\0'*8 + struct.pack('<I', 1 << 20)) is None


@pytest.mark.parametrize('n', [0, 1, 5000])
def test_packed_unique_is_identical_to_numpy_rows(n):
    from safety.obstacles import unique_cells
    cells = np.random.default_rng(n).integers(-40, 40, (n, 3))
    np.testing.assert_array_equal(unique_cells(cells), np.unique(cells, axis=0))


def test_packed_unique_extremes_and_out_of_range_fallback():
    from safety.obstacles import unique_cells
    edge = (1 << 20)
    cells = np.array([[edge-1, -edge, 0], [-edge, edge-1, -1], [0, 0, 0], [0, 0, 0]])
    np.testing.assert_array_equal(unique_cells(cells), np.unique(cells, axis=0))
    far = np.array([[edge, 0, 0], [edge, 0, 0], [-edge-1, 0, 0]])
    np.testing.assert_array_equal(unique_cells(far), np.unique(far, axis=0))


def _pose(t):
    geometry = pytest.importorskip('geometry_msgs.msg')
    m = geometry.PoseStamped()
    m.header.stamp.sec, m.header.stamp.nanosec = int(t), round((t-int(t))*1e9)
    m.pose.orientation.w = 1.
    return m


def _replay(physical_delivered, px4_delivered, now):
    from frame_sync import FrameSynchronizer
    sync = FrameSynchronizer(position_yaw=0.)
    for name, stamps in (('physical', physical_delivered), ('px4', px4_delivered)):
        for t in stamps:
            sync.add(name, _pose(t), now, now)
    return sync.current(now, now)


def test_campaign_sortie_8_hole_is_lossless_with_the_drained_stream():
    """Bag of 182817: source every 20 ms; the old 5-deep queue delivered a hole."""
    from frame_sync import FrameUnavailable
    source = [344.20+.02*i for i in range(24)]
    px4 = [344.20+.032*i for i in range(14)]
    lost = [t for t in source if t <= 344.377 or t >= 344.60]
    with pytest.raises(FrameUnavailable, match='acquisition_support_too_wide'):
        _replay([t for t in lost if t <= 344.377]+[344.664], [*px4, 344.596], 344.752)
    _replay(source, px4, 344.752)


def test_a_real_prolonged_pose_loss_is_still_refused():
    from frame_sync import FrameUnavailable
    px4 = [10.+.032*i for i in range(50)]
    with pytest.raises(FrameUnavailable, match='no_fresh_acquisition'):
        _replay([9.8+.02*i for i in range(11)], px4, 11.58)


def test_stall_monitor_reports_and_detaches():
    lines = []
    monitor = StallMonitor(lines.append, threshold_s=.05, period_s=.005)
    monitor.start()
    time.sleep(.03)
    previous = sys.getswitchinterval()
    sys.setswitchinterval(.3)
    try:
        end = time.monotonic()+.2
        while time.monotonic() < end:
            pass
    finally:
        sys.setswitchinterval(previous)
    time.sleep(.05)
    monitor.close()
    monitor.join(1)
    assert any('[STALL]' in line and 'process_cpu' in line for line in lines)
    assert monitor._gc not in gc.callbacks
    assert not monitor.is_alive()
