"""Drawing a flight trail must never publish inside the telemetry callback."""
from collections import deque
import threading
from unittest.mock import Mock
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts/navigation'))
from safety.visualization import NavigationVisuals


def test_telemetry_observation_is_bounded_and_never_publishes():
    drawing = NavigationVisuals.__new__(NavigationVisuals)
    drawing.trail = deque(maxlen=2000)
    drawing._trail_lock = threading.Lock()
    drawing._trail_dirty = False
    drawing.flown = Mock()
    drawing.trail_path = Mock(return_value='path')
    for index in range(6000):
        drawing.observe((float(index), 0., 5.))
    assert len(drawing.trail) == 2000
    drawing.flown.publish.assert_not_called()
    drawing.publish_trail()
    drawing.flown.publish.assert_called_once_with('path')
    drawing.publish_trail()
    drawing.flown.publish.assert_called_once()


def test_trail_path_reuses_messages_and_drops_expired_points():
    from types import SimpleNamespace
    drawing = NavigationVisuals.__new__(NavigationVisuals)
    drawing._trail_poses = {}
    built = []

    def path(points):
        built.extend(points)
        return SimpleNamespace(header='h', poses=[SimpleNamespace(point=p, header=None) for p in points])
    drawing.path = path
    first = drawing.trail_path([(0., 0., 1.), (1., 0., 1.)])
    second = drawing.trail_path([(1., 0., 1.), (2., 0., 1.)])
    assert built == [(0., 0., 1.), (1., 0., 1.), (2., 0., 1.)]
    assert second.poses[0] is first.poses[1]
    assert [p.point for p in second.poses] == [(1., 0., 1.), (2., 0., 1.)]
    assert len(drawing._trail_poses) == 2
