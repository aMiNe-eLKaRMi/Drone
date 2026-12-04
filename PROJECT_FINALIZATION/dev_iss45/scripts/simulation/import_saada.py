#!/usr/bin/env python3
"""Validate a Saada generation before replacing its active asset and configuration.

Default is validation only. --apply installs only a fully validated bundle;
backups live outside the environment menu. A white GLB is never installed.
"""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import shutil
import struct
import sys
import tempfile
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/navigation'))
from safety.config import load_config
from safety.obstacles import glb_boxes, pose_matrix, ObstacleMap
from safety.trajectory import replan
from residence_metadata import build_metadata
from prepare_world import prepare


def sha256(path):
    # hashlib.file_digest exists only from Python 3.11; the simulator
    # container runs Python 3.10 (import failed there with AttributeError).
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def home_geometry(glb, source, config, output):
    home = source['drone_home']
    if home['coordinate_frame'] != 'blender_world_z_up':
        raise ValueError('Expected drone_home in blender_world_z_up')
    point = home['pad_center_m']
    if len(point) != 3 or not all(math.isfinite(v) for v in point):
        raise ValueError('Invalid drone_home.pad_center_m')
    matrix = pose_matrix(config['map_pose'])
    gltf = [point[0], point[2], -point[1], 1.]
    center = [sum(matrix[i][k]*gltf[k] for k in range(4)) for i in range(3)]
    boxes = glb_boxes(glb, config['map_pose'])
    pads = [b for b in boxes if b.name == 'Drone_Landing_Pad']
    if not pads:
        raise ValueError('Missing GLB Drone_Landing_Pad')
    measured = [(min(b.low[i] for b in pads)+max(b.high[i] for b in pads))/2 for i in range(3)]
    if math.dist(measured, center) > 1e-4:
        raise ValueError(f'JSON/GLB pad mismatch: {center} vs {measured}')
    if not any(b.name.startswith('Drone_Pad_H') for b in boxes):
        raise ValueError('Missing GLB H marking')
    # Ask the actual world generator for its padded, solid collision surfaces.
    physical = copy.deepcopy(config)
    physical['spawn_pose'][:2] = center[:2]
    world_report = prepare(ROOT/'gazebo_simulation/worlds/custom_inspection.sdf',
        Path(output)/'candidate_world.sdf', physical, glb, glb.resolve().as_uri(), '')
    supports = [b for b in world_report['spawn_supports'] if b['source_node'].startswith('Drone_')]
    if not supports:
        raise ValueError('No landing-pad collision under its center')
    top = max(b['max'][2] for b in supports)
    # Existing x500 configuration documents a .227 m model-origin/skid offset.
    # Keep 5 cm of initial settling clearance above the highest padded marking.
    spawn_z = top + .227 + .05
    return dict(reference=home['reference'], pad_center_blender_m=point,
                pad_center_world_m=center, measured_pad_center_world_m=measured,
                collision_surface_world_z=top, skid_offset_m=.227, spawn_margin_m=.05,
                spawn_world_m=[*center[:2], spawn_z],
                collision_supports=supports, runtime_gazebo_verified=False)


def candidate_config(original, source, home):
    cfg = copy.deepcopy(original)
    cfg.pop('_path', None)
    offset = cfg['world_to_odom']
    cfg['spawn_pose'] = [*home['spawn_world_m'], 0, 0, math.pi]
    cfg['drone_home'] = home
    takeoff = [home['pad_center_world_m'][0]+offset[0],
               home['pad_center_world_m'][1]+offset[1], cfg['mission']['takeoff'][2]]
    cfg['mission']['takeoff'] = takeoff
    # Retain the user's fence and enlarge only the part needed for the H.
    for i, axis in enumerate('xy'):
        cfg['geofence']['min_'+axis] = min(cfg['geofence']['min_'+axis], takeoff[i]-8)
        cfg['geofence']['max_'+axis] = max(cfg['geofence']['max_'+axis], takeoff[i]+8)
    # One nearby facade gives a short out-and-back instead of a 90 m city transit.
    nearest = min(source['buildings'], key=lambda b: math.dist(b['center'][:2], home['pad_center_blender_m'][:2]))
    if home['pad_center_blender_m'][0] <= nearest['center'][0]:
        raise ValueError('Short Saada mission expects H east of the nearest building')
    cfg['mission'].update(id='saada_h_short_v1', building_ids=[nearest['source_building_id']],
                          building_ref=nearest['reference'], facade_ids=['right'],
                          facade_samples=[.5], inspection_altitudes=[cfg['mission']['alt_min']])
    # Facade identities come from the new JSON; geometry side is verified later.
    side = next(z for z in nearest['common_zones'] if z['type'] == 'façade' and z['side'] == 3)
    cfg['mission']['facade_ref'] = side['reference']
    cfg['mission']['demo_geometry_node'] = f"Facade_{nearest['source_building_id']}_3"
    return cfg


def geometric_routes(glb, cfg):
    """Check candidate ascent, nearest facade transit and descent independently of color."""
    boxes = glb_boxes(glb, cfg['map_pose'], cfg['world_to_odom'])
    obstacles = ObstacleMap(cfg, boxes)
    planning = obstacles.planning_map(cfg['navigation']['obstacle_tracking_margin'])
    spawn = tuple(v+d for v,d in zip(cfg['spawn_pose'][:3], cfg['world_to_odom']))
    home = tuple(cfg['mission']['takeoff'])
    building = cfg['mission']['building_ids'][0]
    geometry = [b for b in boxes if b.name == f'Details_{building}' or
                b.name.startswith((f'Facade_{building}_', f'Doublage_{building}_'))]
    if not geometry:
        raise ValueError('Nearest building has no exported geometry')
    target = (max(b.high[0] for b in geometry),
              (min(b.low[1] for b in geometry)+max(b.high[1] for b in geometry))/2,
              cfg['mission']['alt_min']+.50078)
    view = (target[0]+cfg['navigation']['inspection_distance']+.13233+.25,
            target[1], cfg['mission']['alt_min'])
    outbound = replan(home, view, cfg, planning, target)
    inbound = replan(view, home, cfg, planning)
    corridor = obstacles.segment_free(spawn, home, ground_exempt=True)
    if not corridor or not outbound or not inbound:
        raise ValueError('Candidate H ascent, facade transit or return corridor is blocked')
    return dict(static_geometry_only=True, flight_validated=False,
                ascent_and_descent_free=corridor, observation=view,
                target=target, outbound=outbound, inbound=inbound)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--glb', default='residence_saada_colored.glb')
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--report', required=True, type=Path)
    a = parser.parse_args()
    source = a.source.resolve()
    glb = (source/a.glb).resolve()
    if glb.parent != source:
        parser.error('--glb must name a GLB in the same generation directory')
    report = dict(source=str(source), installed=False, errors=[])
    a.report.parent.mkdir(parents=True, exist_ok=True)
    try:
        for path in (source/'residence_preview.blend', source/'residia_preview.json', glb):
            if not path.is_file():
                raise ValueError(f'Missing generation asset: {path}')
        document = json.loads((source/'residia_preview.json').read_text())
        if len(document['buildings']) != 16:
            raise ValueError('Expected 16 Saada buildings')
        report['source_sha256'] = {p.name: sha256(p) for p in
            (glb, source/'residia_preview.json', source/'residence_preview.blend')}
        original = load_config(ROOT/'config/environments/residence_saada.yaml')
        with tempfile.TemporaryDirectory(prefix='saada-import-') as temporary:
            stage = Path(temporary)
            home = home_geometry(glb, document, original, stage)
            report['drone_home'] = home
            cfg = candidate_config(original, document, home)
            report['candidate_config'] = cfg
            report['geometric_routes'] = geometric_routes(glb, cfg)
            # Color validation and all Résidia landmark matches must pass before
            # any active file, metadata, configuration or cache can be changed.
            metadata = build_metadata(glb, cfg, source/'residia_preview.json')
            with glb.open('rb') as stream:
                stream.read(12)
                size, _ = struct.unpack('<II', stream.read(8))
                gltf = json.loads(stream.read(size))
            pad = next(n for n in gltf['nodes'] if n.get('name') == 'Drone_Landing_Pad')
            materials = [gltf['materials'][p['material']] for p in gltf['meshes'][pad['mesh']]['primitives']]
            orange = [m for m in materials if 'orange' in m.get('name', '').lower()]
            if not orange or not all('baseColorTexture' in m.get('pbrMetallicRoughness', {}) or
                    (m.get('pbrMetallicRoughness', {}).get('baseColorFactor', [1,1,1])[0] >
                     m.get('pbrMetallicRoughness', {}).get('baseColorFactor', [1,1,1])[2]*1.5)
                    for m in orange):
                raise ValueError('Landing-pad orange color was not exported')
            shutil.copyfile(glb, stage/'environment.glb')
            (stage/'environment.metadata.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2)+'\n')
            (stage/'navigation_config.yaml').write_text(json.dumps(cfg, ensure_ascii=False, indent=2)+'\n')
            cfg = load_config(stage/'navigation_config.yaml')
            from preflight_city_coverage import check
            from city_coverage import building_inspection_plan
            report['preflight'] = check(cfg)
            obstacles = ObstacleMap(cfg, glb_boxes(glb, cfg['map_pose'], cfg['world_to_odom']))
            spawn = tuple(v+d for v,d in zip(home['spawn_world_m'], cfg['world_to_odom']))
            takeoff = tuple(cfg['mission']['takeoff'])
            if not obstacles.segment_free(spawn, takeoff, ground_exempt=True):
                raise ValueError('H takeoff/descent corridor blocked')
            plan = building_inspection_plan(cfg)
            actual_facade = plan['waypoints'][0]['facade_id']
            cfg['mission']['facade_ref'] = actual_facade
            cfg['mission']['demo_geometry_node'] = next(f['geometry_node'] for f in
                metadata['residia']['facades'] if f['reference'] == actual_facade)
            last = tuple(plan['waypoints'][-1][k] for k in ('x','y','z'))
            report['return_route'] = replan(last, takeoff, cfg, obstacles.planning_map(cfg['navigation']['obstacle_tracking_margin']))
            if report['preflight']['failed'] or report['preflight']['unavailable_views'] or not report['return_route']:
                raise ValueError('Short mission or return route unavailable')
            report['metadata_verification'] = metadata['coordinate_transform']['verification']
            if a.apply:
                install(source, glb, stage, cfg, report)
    except Exception as exc:
        report['errors'].append(f'{type(exc).__name__}: {exc}')
    a.report.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps({k: report[k] for k in ('installed', 'errors')}, ensure_ascii=False, indent=2))
    if report['errors']:
        raise SystemExit(1)


def install(source, glb, stage, cfg, report):
    folder = ROOT/'gazebo_simulation/worlds/environments'
    asset = folder/'residence_saada.glb'
    previous = sha256(asset)
    archive = ROOT/'rosbags'/('saada_backup_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%f'))
    archive.mkdir(parents=True)
    # No global cache deletion: old Saada caches stay archived/addressed by hash.
    # The new asset hash selects a fresh cache on the normal launch path.
    targets = {
        asset: glb,
        folder/'residia_preview.json': source/'residia_preview.json',
        folder/'residence_saada.metadata.json': stage/'environment.metadata.json',
        ROOT/'config/environments/residence_saada.yaml': stage/'navigation_config.yaml',
    }
    provenance = dict(source_directory=str(source),
                      sha256=report['source_sha256'],
                      glb_asset_sha256=sha256(glb),
                      status='colored_glb_exported_and_landmarks_verified')
    (stage/'source.json').write_text(json.dumps(provenance, ensure_ascii=False, indent=2)+'\n')
    source_folder = folder/'residence_saada_source'
    targets[source_folder/'source.json'] = stage/'source.json'
    for filename in ('metadata.json', 'preview_inspection.json'):
        if not (source/filename).is_file():
            raise ValueError(f'Missing generation provenance: {source/filename}')
        targets[source_folder/filename] = source/filename
    export_report = glb.with_suffix('.export.json')
    # Never retain an export report describing a different scene generation.
    targets[folder/'residence_saada.export.json'] = export_report if export_report.is_file() else stage/'source.json'
    # _path is a validator implementation detail, never persist the temp path.
    clean = {k:v for k,v in cfg.items() if k != '_path'}
    (stage/'navigation_config.yaml').write_text(json.dumps(clean, ensure_ascii=False, indent=2)+'\n')
    for target in targets:
        if target.exists():
            saved = archive/target.relative_to(ROOT)
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, saved)
    try:
        for target, incoming in targets.items():
            target.parent.mkdir(parents=True, exist_ok=True)
            temp = target.with_name(target.name+'.incoming')
            shutil.copyfile(incoming, temp)
            temp.replace(target)
    except Exception:
        for target in targets:
            saved = archive/target.relative_to(ROOT)
            if saved.exists():
                shutil.copy2(saved, target)
            else:
                target.unlink(missing_ok=True)
            target.with_name(target.name+'.incoming').unlink(missing_ok=True)
        raise
    report.update(installed=True, backup=str(archive), previous_asset_sha256=previous,
                  active_asset_sha256=sha256(asset),
                  old_saada_cache_files=[str(p.relative_to(ROOT)) for p in sorted((ROOT/'rosbags/map_cache').glob(f'custom_map_{previous}_*'))])


if __name__ == '__main__':
    main()
