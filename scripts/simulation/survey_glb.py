#!/usr/bin/env python3
"""Print transformed mesh bounds to survey a GLB in the custom Gazebo world."""
import argparse
import itertools
import json
import struct
import numpy as np
from scipy.spatial.transform import Rotation


def survey(path):
    with open(path, 'rb') as stream:
        stream.read(12)
        size, _ = struct.unpack('<II', stream.read(8))
        document = json.loads(stream.read(size))
    world = np.array([[1, 0, 0, 0], [0, 0, -1, 0],
                      [0, 1, 0, -11.362591743469238], [0, 0, 0, 1.]])

    def visit(index, parent):
        node = document['nodes'][index]
        if 'matrix' in node:
            matrix = np.array(node['matrix']).reshape(4, 4, order='F')
        else:
            matrix = np.eye(4)
            matrix[:3, :3] = Rotation.from_quat(node.get('rotation', [0, 0, 0, 1])).as_matrix() @ np.diag(node.get('scale', [1, 1, 1]))
            matrix[:3, 3] = node.get('translation', [0, 0, 0])
        transform = parent @ matrix
        bounds = []
        if 'mesh' in node:
            for primitive in document['meshes'][node['mesh']]['primitives']:
                accessor = document['accessors'][primitive['attributes']['POSITION']]
                if 'min' in accessor:
                    corners = np.array([list(c)+[1] for c in itertools.product(*zip(accessor['min'], accessor['max']))])
                    bounds.extend((transform @ corners.T).T[:, :3])
            if bounds:
                bounds = np.array(bounds)
                lo, hi = bounds.min(axis=0), bounds.max(axis=0)
                if lo[0] < 20 and hi[0] > -20 and lo[1] < 30 and hi[1] > -20:
                    print(node.get('name', str(index)), 'min', lo.round(3).tolist(), 'max', hi.round(3).tolist())
        for child in node.get('children', []):
            visit(child, transform)
    for root in document['scenes'][document.get('scene', 0)]['nodes']:
        visit(root, world)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('map')
    survey(parser.parse_args().map)
