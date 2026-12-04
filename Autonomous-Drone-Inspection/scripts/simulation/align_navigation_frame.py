#!/usr/bin/env python3
"""Align the run profile's Gazebo coordinates with MAVROS local ENU at rest."""
import argparse
import json
import math
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'navigation'))
from safety.config import load_config


def validate_translation(config, offset, world_position):
    """Bound estimator error relative to the configured spawn, not world zero.

    PX4 local ENU starts near zero even when Gazebo spawns far from (0, 0).
    A spawn at (-36, -31) therefore legitimately needs about (+36, +31).
    """
    if any(len(p) != 3 or not all(math.isfinite(v) for v in p)
           for p in (offset, world_position)):
        raise RuntimeError('Nonfinite or invalid frame alignment coordinates')
    spawn = config['spawn_pose'][:3]
    if math.dist(world_position[:2], spawn[:2]) > 2 or abs(world_position[2]-spawn[2]) > 2:
        raise RuntimeError(f'Gazebo drone is not near configured spawn: actual={world_position}, spawn={spawn}')
    expected = (-spawn[0], -spawn[1], 0.)
    residual = tuple(a-b for a, b in zip(offset, expected))
    if any(abs(v) >= 10 for v in residual):
        raise RuntimeError(f'Unexpected frame translation relative to spawn: {offset}; residual={residual}')


def synchronized_pairs(local_samples, world_samples, max_skew=.1):
    """Pair acquisition stamps already in Gazebo/PX4 lockstep time.

    Each record is (acquisition_time, position_xyz, quaternion_xyzw).
    Receipt clocks must never be substituted for an acquisition stamp.
    """
    result = []
    for sample in local_samples:
        peer = min(world_samples, key=lambda other: abs(other[0]-sample[0]), default=None)
        if peer is not None and abs(peer[0]-sample[0]) <= max_skew:
            result.append((sample,peer))
    return result


def align(config, offset):
    """Translate all odom geometry together; leave the Gazebo placement intact."""
    previous = config['world_to_odom']
    delta = [a-b for a, b in zip(offset, previous)]
    config['world_to_odom'] = list(offset)
    config['ground_z'] += delta[2]
    for axis, d in zip('xyz', delta):
        for edge in ('min_', 'max_'):
            config['geofence'][edge+axis] += d
    mission = config['mission']
    mission['takeoff'] = [a+d for a, d in zip(mission['takeoff'], delta)]
    for region in [mission, *mission.get('regions', [])]:
        if 'inspection_altitudes' in region:
            region['inspection_altitudes'] = [z+delta[2] for z in region['inspection_altitudes']]
    for key, d in (('facade_x_min', delta[0]), ('facade_x_max', delta[0]),
                   ('wall_y', delta[1]), ('alt_min', delta[2]), ('alt_max', delta[2])):
        mission[key] += d
        for region in mission.get('regions', []):
            if key in region:
                region[key] += d
    return config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile', type=Path)
    parser.add_argument('--world', default='custom_inspection_runtime')
    parser.add_argument('--model', default='x500_depth_0')
    args = parser.parse_args()
    original = load_config(args.profile)
    import rclpy
    from rclpy.node import Node
    from rclpy.qos import qos_profile_sensor_data
    from geometry_msgs.msg import PoseStamped
    from mavros_msgs.msg import State, ExtendedState
    from tf2_msgs.msg import TFMessage
    rclpy.init()
    node = Node('align_navigation_frame',parameter_overrides=[rclpy.parameter.Parameter('use_sim_time',value=True)])
    poses, states, landed = [], [], []
    local_samples, world_samples = [], []
    def local_callback(message):
        acquired = message.header.stamp.sec+message.header.stamp.nanosec/1e9
        now = node.get_clock().now().nanoseconds/1e9
        if acquired<=0 or not -.1<=now-acquired<=.5 or (local_samples and acquired<=local_samples[-1][0]):
            return
        poses.append(message)
        p,q = message.pose.position,message.pose.orientation
        local_samples.append((acquired,(p.x,p.y,p.z),(q.x,q.y,q.z,q.w)))
    def world_callback(message):
        for item in message.transforms:
            if item.child_frame_id == args.model:
                acquired=item.header.stamp.sec+item.header.stamp.nanosec/1e9
                sim_now=node.get_clock().now().nanoseconds/1e9
                if acquired<=0 or not -.1<=sim_now-acquired<=.5 or (world_samples and acquired<=world_samples[-1][0]):
                    return
                p,q=item.transform.translation,item.transform.rotation
                world_samples.append((acquired,(p.x,p.y,p.z),(q.x,q.y,q.z,q.w)))

    _subscriptions = [  # keep the subscriptions alive while spinning
        node.create_subscription(PoseStamped, '/uas1/local_position/pose', local_callback, qos_profile_sensor_data),
        node.create_subscription(TFMessage, '/gazebo/dynamic_pose', world_callback, qos_profile_sensor_data),
        node.create_subscription(State, '/uas1/state', states.append, qos_profile_sensor_data),
        node.create_subscription(ExtendedState, '/uas1/extended_state', landed.append, qos_profile_sensor_data),
    ]
    try:
        deadline = time.monotonic()+15
        while time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=.1)
            if len(synchronized_pairs(local_samples,world_samples)) >= 30 and states and landed:
                break
        if len(poses) < 10 or not states or not landed or states[-1].armed or landed[-1].landed_state != 1:
            raise RuntimeError('Frame alignment requires a landed, disarmed drone and live telemetry')
        pairs = synchronized_pairs(local_samples,world_samples)[-30:]
        if len(pairs) < 10:
            raise RuntimeError('No synchronized Gazebo/PX4 pose pairs within 100 ms acquisition skew; check /gazebo/dynamic_pose bridge')
        def yaw(q):
            return math.atan2(2*(q['w']*q['z']+q['x']*q['y']),
                              1-2*(q['y']**2+q['z']**2))
        local_q,world_q = pairs[-1][0][2],pairs[-1][1][2]
        local_yaw = yaw(dict(zip(('x','y','z','w'),local_q)))
        world_yaw = yaw(dict(zip(('x','y','z','w'),world_q)))
        if abs(math.remainder(local_yaw-world_yaw, 2*math.pi)) > .25:
            raise RuntimeError('Gazebo and local ENU headings differ; translation-only alignment is invalid')
        local = tuple(statistics.median(p[0][1][i] for p in pairs) for i in range(3))
        world_position = tuple(statistics.median(p[1][1][i] for p in pairs) for i in range(3))
        offset = tuple(statistics.median(p[0][1][i]-p[1][1][i] for p in pairs) for i in range(3))
        validate_translation(original, offset, world_position)
        config = align(original, offset)
        config['frame_alignment'] = dict(method='gazebo_px4_lockstep_acquisition_pairs', samples=len(pairs),
            max_acquisition_skew_s=max(abs(a[0]-b[0]) for a,b in pairs),
            note='Gazebo acquisition preserved; PX4 lockstep HRT passes through MAVROS without timesync offset')
        metadata_path = args.profile.parent/'environment.metadata.json'
        asset_path = args.profile.parent/'environment.glb'
        if config['environment'].get('id') == 'residence_saada' and metadata_path.exists() and asset_path.exists():
            from residence_metadata import build_metadata
            snapshot = json.loads(metadata_path.read_text())
            refreshed = build_metadata(asset_path, config, source_snapshot=snapshot['residia'])
            temporary = metadata_path.with_suffix('.json.partial')
            temporary.write_text(json.dumps(refreshed, ensure_ascii=False, indent=2)+'\n')
            temporary.replace(metadata_path)
        args.profile.write_text(json.dumps(config, indent=2)+'\n')
        load_config(args.profile)
        print(f'[NAV] Measured Gazebo -> odom translation: {offset}', flush=True)
        print(f'[NAV] Drone spawned at Gazebo {world_position}; local ENU {local}', flush=True)
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
