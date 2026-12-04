#!/usr/bin/env python3
"""Quality of the map reconstructed by the drone's sensors (Phase 4).

Inputs: a run directory with analysis/octomap.ply (OctoMap occupied-voxel
centres, odom frame), navigation_config.yaml and world.sdf (static collision
volumes of the Saada residence, the independent reference geometry).
Measured (no estimate):
  * voxel count, bounding box, file size;
  * distance from every voxel to the nearest static volume (outside > 0):
    median, p95, share within 0.2 / 0.5 / 1.0 m (geometric consistency);
  * voxels far (> 1 m) from any volume: obstacles absent from the reference
    or reconstruction errors (reported, not classified);
  * per building: voxels within 1 m of its volumes (which facades were mapped).
Usage: map_quality.py RUN_DIR [--out report.json]
"""
import argparse
import json
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/navigation'))


def read_ply(path):
    data = Path(path).read_bytes()
    header_end = data.index(b'end_header\n') + len(b'end_header\n')
    header = data[:header_end].decode('ascii', 'replace').splitlines()
    count = next(int(l.split()[-1]) for l in header if l.startswith('element vertex'))
    props = [l.split() for l in header if l.startswith('property')]
    fmt = {'float': 'f', 'float32': 'f', 'double': 'd', 'uchar': 'B', 'uint8': 'B', 'int': 'i', 'uint': 'I'}
    layout = '<' + ''.join(fmt[p[1]] for p in props)
    size = struct.calcsize(layout)
    names = [p[-1] for p in props]
    rows = np.frombuffer(data[header_end:header_end + size * count],
                         dtype=np.dtype([(n, '<' + fmt[p[1]].replace('B', 'u1').replace('f', 'f4').replace('d', 'f8')
                                          .replace('i', 'i4').replace('I', 'u4')) for n, p in zip(names, props)]))
    return np.stack([rows['x'], rows['y'], rows['z']], axis=1).astype(np.float64)


def box_distance(points, low, high):
    gap = np.maximum(np.maximum(low - points, 0.0), points - high)
    return np.sqrt((gap ** 2).sum(axis=1))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('run')
    parser.add_argument('--out')
    args = parser.parse_args()
    run = Path(args.run)
    from safety.config import load_config
    from safety.collisions import navigation_boxes
    config = load_config(run / 'navigation_config.yaml')
    config['_path'] = str(run / 'navigation_config.yaml')
    boxes = [b for b in navigation_boxes(config) if b.high[2] > config['ground_z'] + 0.3]
    points = read_ply(run / 'analysis/octomap.ply')
    nearest = np.full(len(points), np.inf)
    owner = np.full(len(points), -1)
    for index, box in enumerate(boxes):
        d = box_distance(points, np.asarray(box.low), np.asarray(box.high))
        better = d < nearest
        nearest[better], owner[better] = d[better], index
    buildings = {}
    for index, box in enumerate(boxes):
        ref = (box.name or 'inconnu').split('_')[0]
        hits = int(((owner == index) & (nearest <= 1.0)).sum())
        if hits:
            buildings[ref] = buildings.get(ref, 0) + hits
    report = dict(
        run=run.name, frame='odom (navigation frame of the run)', voxels=int(len(points)),
        ply_bytes=(run / 'analysis/octomap.ply').stat().st_size,
        bbox_min=points.min(0).round(2).tolist(), bbox_max=points.max(0).round(2).tolist(),
        reference_volumes=len(boxes),
        distance_to_reference_m=dict(median=float(np.median(nearest)), p95=float(np.percentile(nearest, 95)),
                                     within_0_2=float((nearest <= .2).mean()), within_0_5=float((nearest <= .5).mean()),
                                     within_1_0=float((nearest <= 1.).mean())),
        voxels_far_from_reference=int((nearest > 1.).sum()),
        voxels_per_reference_object=dict(sorted(buildings.items(), key=lambda kv: -kv[1])[:20]),
        note='OctoMap resolution 0.2 m; the reference is the static collision geometry, not a survey')
    text = json.dumps(report, indent=2, ensure_ascii=False)
    if args.out:
        Path(args.out).write_text(text)
    print(text)


if __name__ == '__main__':
    main()
