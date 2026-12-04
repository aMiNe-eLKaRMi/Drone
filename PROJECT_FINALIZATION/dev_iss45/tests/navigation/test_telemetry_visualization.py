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
    drawing.path = Mock(return_value='path')
    for index in range(6000):
        drawing.observe((float(index), 0., 5.))
    assert len(drawing.trail) == 2000
    drawing.flown.publish.assert_not_called()
    drawing.publish_trail()
    drawing.flown.publish.assert_called_once_with('path')
    drawing.publish_trail()
    drawing.flown.publish.assert_called_once()
