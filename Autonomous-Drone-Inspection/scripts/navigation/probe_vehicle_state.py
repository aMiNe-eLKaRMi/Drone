#!/usr/bin/env python3
"""Read-only probe of the live PX4 state through MAVROS (ISS-48).

Prints one JSON line: whether fresh /uas1/state and /uas1/extended_state
messages were received during the window, and their content. It never
publishes, never calls a service and never changes the vehicle state.
"""
import argparse
import json
import time

import rclpy
from mavros_msgs.msg import ExtendedState, State
from rclpy.qos import qos_profile_sensor_data

LANDED = {0: 'UNDEFINED', 1: 'ON_GROUND', 2: 'IN_AIR', 3: 'TAKEOFF', 4: 'LANDING'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--window', type=float, default=6.0)
    args = parser.parse_args()
    rclpy.init()
    node = rclpy.create_node('kept_session_state_probe')
    seen = {}

    def on_state(msg):
        seen['state'] = dict(received=time.monotonic(), connected=bool(msg.connected),
                             armed=bool(msg.armed), mode=msg.mode)

    def on_extended(msg):
        seen['extended'] = dict(received=time.monotonic(), landed_state=int(msg.landed_state))

    node.create_subscription(State, '/uas1/state', on_state, qos_profile_sensor_data)
    node.create_subscription(ExtendedState, '/uas1/extended_state', on_extended, qos_profile_sensor_data)
    deadline = time.monotonic() + args.window
    while time.monotonic() < deadline and not ('state' in seen and 'extended' in seen):
        rclpy.spin_once(node, timeout_sec=0.1)
    # Keep listening briefly so the reported values are the latest ones.
    settle = time.monotonic() + 1.0
    while time.monotonic() < min(settle, deadline + 1.0):
        rclpy.spin_once(node, timeout_sec=0.1)
    now = time.monotonic()
    state, extended = seen.get('state'), seen.get('extended')
    result = dict(
        state_received=state is not None, extended_received=extended is not None,
        state_age_s=round(now - state['received'], 3) if state else None,
        extended_age_s=round(now - extended['received'], 3) if extended else None,
        connected=state['connected'] if state else None, armed=state['armed'] if state else None,
        mode=state['mode'] if state else None,
        landed_state=LANDED.get(extended['landed_state'], str(extended['landed_state'])) if extended else None)
    print(json.dumps(result), flush=True)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
