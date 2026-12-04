"""Realtime pose subscriptions must not accumulate stale DDS history."""
import ast
from pathlib import Path


def test_physical_pose_history_is_bounded_and_px4_keeps_interpolation_history():
    source = (Path(__file__).resolve().parents[2] /
              'scripts/navigation/path_follower.py').read_text()
    tree = ast.parse(source)
    depths = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if not isinstance(node.func, ast.Attribute) or node.func.attr != 'create_subscription':
            continue
        if len(node.args) < 4 or not isinstance(node.args[1], ast.Constant):
            continue
        topic = node.args[1].value
        if topic not in ('/uas1/local_position/pose', '/gazebo/dynamic_pose'):
            continue
        qos = node.args[3]
        depth = next((kw.value for kw in qos.keywords if kw.arg == 'depth'), None)
        depths[topic] = depth.value if isinstance(depth, ast.Constant) else None

    assert depths == {
        '/uas1/local_position/pose': 50,
        '/gazebo/dynamic_pose': 5,
    }
