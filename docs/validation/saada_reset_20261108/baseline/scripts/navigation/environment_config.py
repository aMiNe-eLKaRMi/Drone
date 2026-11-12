#!/usr/bin/env python3
"""Resolve and inspect a GLB navigation configuration without ROS or Docker."""
import argparse
import json
import sys
from pathlib import Path
from safety.config import ROOT, config_for_glb, load_config
from safety.obstacles import ObstacleMap, glb_boxes
from safety.validation import validate_waypoint


def prepare_associated_metadata(glb, config):
    """Prepare the residence inventory before launch, using the selected asset."""
    metadata = config['environment'].get('metadata')
    if not metadata:
        return
    target = ROOT/'gazebo_simulation/worlds'/metadata
    if config['environment'].get('id') != 'residence_saada':
        if not target.is_file():
            raise ValueError(f'Missing associated environment metadata: {target}')
        return
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'simulation'))
    from residence_metadata import build_metadata
    source = Path(glb).parent/'residia_preview.json'
    if not source.is_file():
        source = ROOT/'gazebo_simulation/worlds/environments/residia_preview.json'
    result = build_metadata(Path(glb), config, source if source.is_file() else None)
    if config['mission'].get('coverage_scope') == 'all_exterior':
        import math
        from safety.obstacles import pose_matrix
        home = result['residia']['source_document']['drone_home']
        if home['coordinate_frame'] != 'blender_world_z_up':
            raise ValueError('Saada home must use Blender world Z-up meters')
        x,y,z = home['pad_center_m']
        point = (x,z,-y,1)
        matrix = pose_matrix(config['map_pose'])
        world = [sum(matrix[i][j]*point[j] for j in range(4)) for i in range(3)]
        local = [a+b for a,b in zip(world,config['world_to_odom'])]
        if (math.dist(world[:2],config['spawn_pose'][:2]) > 1e-4 or
                math.dist(local[:2],config['mission']['takeoff'][:2]) > 1e-4):
            raise ValueError('Spawn/return point differs from new Résidia drone_home.pad_center_m')
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix('.json.partial')
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    temporary.replace(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('glb')
    parser.add_argument('--config')
    parser.add_argument('--shell', action='store_true', help='Emit fixed-order values for the launch script (no eval)')
    parser.add_argument('--prepare-metadata', action='store_true', help='Validate and regenerate associated residence metadata before launch')
    parser.add_argument('--validate', nargs=3, type=float, metavar=('X', 'Y', 'Z'))
    args = parser.parse_args()
    path = Path(args.config) if args.config else config_for_glb(args.glb)
    config = load_config(path)
    if Path(args.glb).name != Path(config['environment']['glb']).name:
        raise ValueError('Configuration does not match selected GLB')
    if args.prepare_metadata:
        prepare_associated_metadata(args.glb, config)
    if args.shell:
        m = config['mission']
        values = [str(path.resolve()), ' '.join(map(str, config['map_pose'])),
                  ','.join(map(str, config['spawn_pose'])), *m['takeoff'],
                  m['facade_x_min'], m['facade_x_max'], m['wall_y'],
                  m['alt_min'], m['alt_max'], config['navigation']['inspection_distance'],
                  config.get('rendering', {}).get('renderer', 'auto')]
        print('\n'.join(map(str, values)))
    else:
        print('[NAV] Environment:', config['environment']['name'])
        print('[GEOFENCE]', json.dumps(config['geofence']))
        boxes = glb_boxes(args.glb, config['map_pose'], config['world_to_odom'])
        obstacles = ObstacleMap(config, boxes)
        print(f'[NAV] Static obstacle volumes: {len(boxes)}; terrain envelope Z={obstacles.ground:.3f}')
        takeoff = validate_waypoint(*config['mission']['takeoff'], config, obstacles)
        print('[NAV] Takeoff:', takeoff)
        if takeoff.status != 'valid':
            raise ValueError('Configured takeoff is unsafe: adjust the environment configuration')
        if args.validate:
            print('[NAV] Requested waypoint:', tuple(args.validate))
            result = validate_waypoint(*args.validate, config, obstacles)
            print('[NAV]', result)
            if result.status == 'rejected':
                raise SystemExit(2)


if __name__ == '__main__':
    main()
