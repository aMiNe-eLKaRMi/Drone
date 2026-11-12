#!/usr/bin/env python3
"""Check recorded Gazebo truth trajectory against the selected map and fence.

Launch/landing are excluded using the recorded mission phase. Static boxes
are conservative scene bounds; conflicts are reported without asserting that
a bounding-box overlap alone proves contact with rendered triangles.
"""
import argparse
import bisect
import copy
import json
from pathlib import Path
import sqlite3
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'navigation'))
from safety.config import load_config
from safety.geofence import Geofence
from safety.obstacles import ObstacleMap,glb_boxes
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message


def audit(run):
    if not (run/'bag/metadata.yaml').exists():
        raise RuntimeError('Bag is not finalized; stop the recorder before SQLite audits')
    cfg = load_config(run/'navigation_config.yaml')
    fence = Geofence(cfg['geofence'])
    collision = copy.deepcopy(cfg)
    collision['navigation'].update(obstacle_clearance=.5,min_wall_distance=.5,roof_clearance=.5)
    boxes = glb_boxes(run/'environment.glb',cfg['map_pose'],cfg['world_to_odom'])
    obstacles = ObstacleMap(collision,boxes)
    nominal = ObstacleMap(cfg,boxes)
    phases,poses = [],[]
    for database in sorted((run/'bag').glob('*.db3')):
        with sqlite3.connect(f'file:{database}?mode=ro',uri=True) as db:
            for topic_id,name,kind in db.execute('SELECT id,name,type FROM topics'):
                if name not in ('/tf','/inspection/navigation_work'):
                    continue
                cls = get_message(kind)
                for received,data in db.execute('SELECT timestamp,data FROM messages WHERE topic_id=? ORDER BY timestamp',(topic_id,)):
                    msg = deserialize_message(data,cls)
                    if name == '/inspection/navigation_work':
                        phases.append((received,json.loads(msg.data).get('phase','UNKNOWN')))
                    else:
                        for t in msg.transforms:
                            if t.header.frame_id != 'odom' or t.child_frame_id != 'base_link':
                                continue
                            p,q = t.transform.translation,t.transform.rotation
                            dz = (2*(q.x*q.z+q.w*q.y),2*(q.y*q.z-q.w*q.x),1-2*(q.x*q.x+q.y*q.y))
                            poses.append((received,tuple(a-.24*b for a,b in zip((p.x,p.y,p.z),dz))))
    phases.sort()
    times = [s for s,phase in phases]
    active = {'NAVIGATING','STABILIZING','CAPTURING','DETECTING','REVISIT_PLANNING',
              'REVISITING','CONFIRMING','COMPLETION_CHECK','RETURN_HOME'}
    count = outside = outside_margin = conflicts = nominal_conflicts = 0
    previous = None
    low,high = [float('inf')]*3,[-float('inf')]*3
    examples = []
    for received,p in sorted(poses):
        index = bisect.bisect_right(times,received)-1
        if index < 0 or phases[index][1] not in active:
            previous = None
            continue
        count += 1
        outside += not fence.contains(p)
        outside_margin += not fence.contains(p,safe=True)
        free = obstacles.segment_free(previous,p) if previous is not None else obstacles.point_free(p)
        if not free:
            conflicts += 1
            if len(examples)<5:
                examples.append(dict(received=received,position=p,phase=phases[index][1]))
        nominal_conflicts += not (nominal.segment_free(previous,p) if previous is not None else nominal.point_free(p))
        previous = p
        low = [min(a,b) for a,b in zip(low,p)]
        high = [max(a,b) for a,b in zip(high,p)]
    if not count:
        raise RuntimeError('No truth samples with recorded active inspection phases')
    return dict(samples=count,physical_geofence_violations=outside,safety_margin_violations=outside_margin,
        conservative_05m_clearance_conflicts=conflicts,nominal_clearance_conflicts=nominal_conflicts,position_min=low,position_max=high,examples=examples)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    result = audit(args.run)
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
    if result['physical_geofence_violations'] or result['conservative_05m_clearance_conflicts']:
        raise SystemExit(1)
