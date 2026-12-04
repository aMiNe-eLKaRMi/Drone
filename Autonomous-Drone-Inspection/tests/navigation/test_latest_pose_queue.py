"""Pose subscriptions must neither lose samples nor replay a stale backlog.

ISS-64 (3 Dec 2026): the former assertion (DDS depth 5) kept the queue short so
that a backlog was never replayed one message per cycle. That short queue is
what overwrote real poses in campaign sortie 8. The invariant is now: a deep
queue that is ALWAYS drained completely by its callback.
"""
import ast
from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[2]/'scripts/navigation/path_follower.py').read_text()


def test_pose_queues_hold_one_second_of_source_and_are_drained():
    subscriptions, bodies = {}, {}
    for node in ast.walk(ast.parse(SOURCE)):
        if isinstance(node, ast.FunctionDef):
            bodies[node.name] = ast.unparse(node)
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == 'create_subscription' and len(node.args) >= 4
                and isinstance(node.args[1], ast.Constant)):
            depth = next((kw.value.value for kw in getattr(node.args[3], 'keywords', ())
                          if kw.arg == 'depth'), None)
            subscriptions[node.args[1].value] = (getattr(node.args[2], 'attr', None), depth)
    for topic in ('/uas1/local_position/pose', '/gazebo/dynamic_pose'):
        callback, depth = subscriptions[topic]
        assert depth == 100
        assert 'drained(' in bodies[callback]
