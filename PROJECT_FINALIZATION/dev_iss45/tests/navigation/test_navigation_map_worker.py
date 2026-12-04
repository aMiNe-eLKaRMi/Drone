import importlib.util
import queue
import sys
import threading
import time
from collections import deque
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/navigation'))
pytest.importorskip('rclpy')
from safety import ros_guard


class FakeMap:
    ground = 0.0
    ground_clearance = 1.0

    def __init__(self):
        self.updated = False

    def with_dynamic(self, points):
        self.updated = True
        assert points.tolist() == [[1.0, 2.0, 3.0]]
        return object()


class FakeLogger:
    def warning(self, *args, **kwargs):
        pass

    def error(self, *args, **kwargs):
        raise AssertionError(args)


def make_msg(frame='odom'):
    return SimpleNamespace(
        header=SimpleNamespace(
            frame_id=frame,
            stamp=SimpleNamespace(sec=12, nanosec=500_000_000)))


def test_map_callback_queues_and_worker_builds_without_blocking_callback(monkeypatch):
    monkeypatch.setattr(ros_guard.pc2, 'read_points_numpy',
                        lambda *args, **kwargs: __import__('numpy').array([[1., 2., 3.]]))
    guard = object.__new__(ros_guard.NavigationGuard)
    guard.node = SimpleNamespace(
        _sim_seconds=lambda: 12.6,
        _control_events=deque(),
        get_logger=lambda: FakeLogger())
    guard.map = FakeMap()
    guard._map_queue = queue.Queue(maxsize=1)
    guard._map_worker_stop = threading.Event()
    guard._map_queue_replaced = 0

    guard.map_cb(make_msg())
    assert not guard.map.updated
    msg, _queued_at = guard._map_queue.get_nowait()
    guard._build_live_map(msg, time.monotonic())

    assert guard.map.updated
    callback, result = guard.node._control_events.pop()
    assert callback.__name__ == '_install_live_map'
    assert result[1:6] == (12.5, 'odom', 1, 0, 1.0)


def test_map_callback_ignores_wrong_frame_without_enqueuing():
    logger = FakeLogger()
    guard = object.__new__(ros_guard.NavigationGuard)
    guard.node = SimpleNamespace(get_logger=lambda: logger)
    guard._map_queue = queue.Queue(maxsize=1)
    guard._map_queue_replaced = 0

    guard.map_cb(make_msg(frame='map'))
    assert guard._map_queue.empty()
