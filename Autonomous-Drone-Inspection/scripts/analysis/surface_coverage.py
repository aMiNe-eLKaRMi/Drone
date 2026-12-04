#!/usr/bin/env python3
"""Facade SURFACE covered by accepted photos (distinct from the point count).

Each photo's image footprint is the camera frustum cut by its facade plane
(pinhole model, optical-frame pose recorded at exposure, converted from the
run's odom frame to the world frame with the sidecar's world_to_odom), clipped to the
facade rectangle from the exported geometry, rasterised on a 0.1 m grid.
Occlusion and image quality are NOT modelled: this is an upper bound of the
area visible in the photos. Read-only: reads a mission folder and DataSum.
Usage: surface_coverage.py MISSION_DIR DATASUM_CAMPAIGN_DIR OUT_JSON
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/navigation'))
sys.path.insert(0, str(ROOT/'scripts/simulation'))
CELL = 0.1


def rotation(q):
    x, y, z, w = q
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                     [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                     [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])


def footprint(position, quaternion, camera, axis, plane):
    """Facade-plane points (tangent, z) of the 4 image corners, or None."""
    r = rotation(quaternion)
    half_w = math.tan(camera['horizontal_fov']/2)
    half_h = half_w*camera['height']/camera['width']
    corners = []
    for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        # Recorded pose is the optical frame: z forward, x right, y down.
        ray = r @ np.array([u*half_w, v*half_h, 1.])
        if abs(ray[axis]) < 1e-6:
            return None
        t = (plane-position[axis])/ray[axis]
        if t <= 0:
            return None
        hit = np.asarray(position)+t*ray
        corners.append((hit[1-axis], hit[2]))
    return corners


def rasterise(polygon, grid_t, grid_z):
    from matplotlib.path import Path as Polygon
    points = np.column_stack([grid_t.ravel(), grid_z.ravel()])
    return Polygon(polygon).contains_points(points).reshape(grid_t.shape)


def facades(config):
    from city_coverage import environment_asset
    from safety.obstacles import glb_boxes  # same loader as the planner
    boxes = glb_boxes(environment_asset(config), config['map_pose'], config['world_to_odom'])
    metadata = json.loads((ROOT/'gazebo_simulation/worlds'/config['environment']['metadata']).read_text())
    result = {}
    for facade in metadata['residia']['facades']:
        surfaces = [p for p in boxes if p.name == facade['geometry_node']]
        if not surfaces:
            continue
        low = [min(p.low[i] for p in surfaces) for i in range(3)]
        high = [max(p.high[i] for p in surfaces) for i in range(3)]
        axis = min((0, 1), key=lambda i: high[i]-low[i])
        result[facade['reference']] = dict(axis=axis, plane=(low[axis]+high[axis])/2,
                                           t=(low[1-axis], high[1-axis]), z=(low[2], high[2]))
    return result


def main(mission_dir, campaign, out):
    from camera_profiles import settings
    config = json.loads((Path(mission_dir)/'navigation_config.json').read_text())
    config['_path'] = str(Path(mission_dir)/'navigation_config.json')
    camera = settings('inspection', 'fluide')
    faces = facades(config)
    masks, photos, skipped = {}, {}, []
    for sidecar in sorted((Path(campaign)/'metadata').glob('*.json')):
        d = json.loads(sidecar.read_text())
        ref = d['inspection_context']['mission_target_references']['facade_ref']
        face = faces.get(ref)
        pose = d.get('camera_pose') or {}
        if not face or pose.get('frame_id') != 'odom' or not d.get('accepted'):
            skipped.append(sidecar.name)
            continue
        if ref not in masks:
            gt, gz = np.meshgrid(np.arange(face['t'][0]+CELL/2, face['t'][1], CELL),
                                 np.arange(face['z'][0]+CELL/2, face['z'][1], CELL))
            masks[ref] = (gt, gz, np.zeros(gt.shape, bool))
        offset = d['inspection_context']['coordinate_transform']['world_to_odom']
        world = [a-b for a, b in zip(pose['position'], offset)]
        polygon = footprint(world, pose['orientation_xyzw'], camera, face['axis'], face['plane'])
        if polygon is None:
            skipped.append(sidecar.name)
            continue
        gt, gz, mask = masks[ref]
        mask |= rasterise(polygon, gt, gz)
        photos[ref] = photos.get(ref, 0)+1
    rows = []
    for ref, (gt, gz, mask) in sorted(masks.items()):
        rows.append(dict(facade=ref, photos=photos.get(ref, 0), area_m2=round(mask.size*CELL*CELL, 1),
                         covered_m2=round(float(mask.sum())*CELL*CELL, 1),
                         covered_pct=round(100*float(mask.mean()), 1)))
    total = sum(r['area_m2'] for r in rows)
    covered = sum(r['covered_m2'] for r in rows)
    summary = dict(facades_with_photos=len(rows), facades_in_geometry=len(faces), photos_used=sum(photos.values()),
                   photos_skipped=len(skipped), facade_area_m2=round(total, 1), covered_m2=round(covered, 1),
                   covered_pct=round(100*covered/total, 1) if total else None,
                   facades_below_80_pct=sum(r['covered_pct'] < 80 for r in rows),
                   model='pinhole footprint on facade plane, no occlusion, 0.1 m grid', facades=rows)
    Path(out).write_text(json.dumps(summary, indent=1))
    print(json.dumps({k: v for k, v in summary.items() if k != 'facades'}))


if __name__ == '__main__':
    main(*sys.argv[1:4])
