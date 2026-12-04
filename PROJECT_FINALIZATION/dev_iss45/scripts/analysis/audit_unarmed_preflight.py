#!/usr/bin/env python3
"""Read an incomplete ROS 2 bag and report whether MAVROS ever observed arming.

This is a narrow recovery check for an interrupted SITL preflight. It does not
infer landing or disarm at the end of a flight; it requires a useful State
sample set and fails closed if any sample was armed or the topic is missing.
"""
import json
import sqlite3
import sys

from mavros_msgs.msg import State
from rclpy.serialization import deserialize_message


def audit(path):
    connection = sqlite3.connect(f'file:{path}?mode=ro', uri=True)
    try:
        topic = connection.execute(
            "SELECT id FROM topics WHERE name='/uas1/state' AND type='mavros_msgs/msg/State'"
        ).fetchone()
        if topic is None:
            return {'valid': False, 'reason': 'mavros_state_topic_missing', 'samples': 0}
        rows = connection.execute(
            'SELECT data FROM messages WHERE topic_id=? ORDER BY timestamp', (topic[0],)
        )
        samples = connected = armed = 0
        modes = set()
        for (data,) in rows:
            state = deserialize_message(bytes(data), State)
            samples += 1
            connected += int(state.connected)
            armed += int(state.armed)
            if state.mode:
                modes.add(state.mode)
    finally:
        connection.close()
    return {
        'valid': samples >= 20 and connected > 0 and armed == 0,
        'reason': ('verified_no_armed_state' if samples >= 20 and connected > 0 and armed == 0
                   else 'insufficient_or_armed_state_evidence'),
        'samples': samples,
        'connected_samples': connected,
        'armed_samples': armed,
        'modes': sorted(modes),
    }


if __name__ == '__main__':
    try:
        report = audit(sys.argv[1])
    except Exception as exc:
        report = {'valid': False, 'reason': f'{type(exc).__name__}: {str(exc)[:200]}'}
    print(json.dumps(report, sort_keys=True))
    raise SystemExit(0 if report.get('valid') else 1)
