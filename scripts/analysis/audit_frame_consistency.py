#!/usr/bin/env python3
"""Measure estimator/truth disagreement from recorded TF and local poses."""
import argparse
import bisect
import json
import math
from pathlib import Path
import sqlite3
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    args = parser.parse_args()
    if not (args.run/'bag/metadata.yaml').exists():
        raise RuntimeError('Bag is not finalized. Stop the recorder before auditing; live SQLite reads can block recording.')
    local, truth = [], []
    stamp = lambda h: h.stamp.sec*10**9+h.stamp.nanosec
    for database in (args.run/'bag').glob('*.db3'):
        with sqlite3.connect(f'file:{database}?mode=ro', uri=True) as connection:
            for topic_id, name, kind in connection.execute('SELECT id,name,type FROM topics'):
                if name not in ('/tf', '/uas1/local_position/pose'):
                    continue
                cls = get_message(kind)
                for received, data in connection.execute('SELECT timestamp,data FROM messages WHERE topic_id=?', (topic_id,)):
                    msg = deserialize_message(data, cls)
                    if name.endswith('/pose'):
                        p = msg.pose.position
                        local.append((received, (p.x,p.y,p.z)))
                    else:
                        for t in msg.transforms:
                            if t.header.frame_id != 'odom' or t.child_frame_id != 'base_link':
                                continue
                            p, q = t.transform.translation, t.transform.rotation
                            dz = (2*(q.x*q.z+q.w*q.y), 2*(q.y*q.z-q.w*q.x), 1-2*(q.x*q.x+q.y*q.y))
                            truth.append((received, tuple(a-.24*b for a,b in zip((p.x,p.y,p.z),dz))))
    local.sort()
    stamps = [s for s,p in local]
    differences = []
    for stamp_ns, point in sorted(truth):
        index = bisect.bisect_left(stamps, stamp_ns)
        candidates = local[max(0,index-1):index+1]
        if not candidates:
            continue
        s, p = min(candidates, key=lambda a: abs(a[0]-stamp_ns))
        if abs(s-stamp_ns) <= 100_000_000:
            delta = tuple(a-b for a,b in zip(p,point))
            differences.append(dict(stamp=stamp_ns, delta=delta, norm=math.sqrt(sum(v*v for v in delta))))
    if not differences:
        raise RuntimeError('No synchronized odom truth and MAVROS samples found')
    result = dict(time_basis='bag receive timestamps; approximate comparison, not exposure-time calibration',
                  samples=len(differences), first=differences[0], last=differences[-1],
                  worst=max(differences,key=lambda a:a['norm']))
    (args.run/'frame_consistency.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()
