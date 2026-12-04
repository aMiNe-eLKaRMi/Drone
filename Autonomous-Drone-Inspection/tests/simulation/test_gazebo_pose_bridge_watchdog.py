"""Phase 2: the Gazebo pose bridge re-creates a silent subscription (mission f005501d)."""
import importlib.util
import sys
import time
import types
from pathlib import Path
from unittest.mock import MagicMock


def load_bridge(subscribe_results):
    created = []

    class FakeGzNode:
        def __init__(self):
            created.append(self)

        def subscribe(self, *_args):
            return subscribe_results.pop(0) if subscribe_results else True

    gz = types.ModuleType('gz'); transport = types.ModuleType('gz.transport13'); msgs = types.ModuleType('gz.msgs10')
    pose = types.ModuleType('gz.msgs10.pose_v_pb2'); transport.Node = FakeGzNode; pose.Pose_V = object
    sys.modules.update({'gz': gz, 'gz.transport13': transport, 'gz.msgs10': msgs, 'gz.msgs10.pose_v_pb2': pose})
    path = Path(__file__).resolve().parents[2] / 'scripts/simulation/gazebo_pose_bridge.py'
    spec = importlib.util.spec_from_file_location('gazebo_pose_bridge_test', path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module, created


def test_silent_subscription_is_recreated_and_a_live_one_is_kept():
    module, created = load_bridge([True])
    bridge = module.PoseBridge.__new__(module.PoseBridge)
    bridge.topic, bridge.resubscriptions, bridge.received_at = '/world/w/pose/info', 0, None
    bridge.get_logger = MagicMock()
    bridge._subscribe()
    bridge.started_at = time.monotonic() - 3.0          # silent for 3 s
    bridge._watchdog()
    assert bridge.resubscriptions == 1 and len(created) == 2
    bridge.received_at = time.monotonic()               # messages flowing again
    bridge._watchdog()
    assert bridge.resubscriptions == 1 and len(created) == 2
