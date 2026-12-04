"""Conservative GLB scene bounds plus live occupied OctoMap voxels.

Bounds include node hierarchy, rotation and scale. Bounding boxes deliberately
reserve concavities and overhangs: false obstacles are preferable to shortcuts.
"""
import itertools
import json
import math
import struct
import copy
from dataclasses import dataclass


def multiply(a, b):
    return [[sum(a[i][k]*b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def transform(translation=(0, 0, 0), rotation=(0, 0, 0, 1), scale=(1, 1, 1)):
    x, y, z, w = rotation
    n = math.sqrt(x*x+y*y+z*z+w*w)
    if n == 0:
        raise ValueError('Invalid zero quaternion')
    x, y, z, w = (v/n for v in rotation)
    r = [[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
         [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
         [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]]
    return [[r[i][j]*scale[j] for j in range(3)] + [translation[i]] for i in range(3)] + [[0, 0, 0, 1]]


def pose_matrix(pose):
    x, y, z, roll, pitch, yaw = pose
    cr, sr, cp, sp, cy, sy = math.cos(roll/2), math.sin(roll/2), math.cos(pitch/2), math.sin(pitch/2), math.cos(yaw/2), math.sin(yaw/2)
    return transform((x, y, z), (sr*cp*cy-cr*sp*sy, cr*sp*cy+sr*cp*sy, cr*cp*sy-sr*sp*cy, cr*cp*cy+sr*sp*sy))


@dataclass(frozen=True)
class Box:
    low: tuple
    high: tuple
    name: str = ''

    def expanded(self, xy, z):
        return Box(tuple(a-v for a, v in zip(self.low, (xy, xy, z))),
                   tuple(a+v for a, v in zip(self.high, (xy, xy, z))), self.name)

    def intersects(self, start, end):
        lo, hi = 0., 1.
        for a, b, c, d in zip(start, end, self.low, self.high):
            delta = b-a
            if abs(delta) < 1e-12:
                if not c <= a <= d:
                    return False
            else:
                t, u = sorted(((c-a)/delta, (d-a)/delta))
                lo, hi = max(lo, t), min(hi, u)
                if lo > hi:
                    return False
        return True


def glb_boxes(path, map_pose, offset=(0, 0, 0)):
    with open(path, 'rb') as stream:
        magic, version, total = struct.unpack('<4sII', stream.read(12))
        if magic != b'glTF' or version != 2:
            raise ValueError('Expected GLB 2.0')
        size, kind = struct.unpack('<II', stream.read(8))
        if kind != 0x4E4F534A:
            raise ValueError('Expected GLB JSON chunk')
        doc = json.loads(stream.read(size))
    result = []
    world = multiply(transform(offset), pose_matrix(map_pose))

    def visit(index, parent, ancestors):
        if index in ancestors:
            raise ValueError('Cycle in GLB scene')
        node = doc['nodes'][index]
        if 'skin' in node or 'weights' in node:
            raise ValueError('Animated/deformed maps need baked static geometry')
        local = ([[node['matrix'][j*4+i] for j in range(4)] for i in range(4)]
                 if 'matrix' in node else transform(node.get('translation', (0, 0, 0)), node.get('rotation', (0, 0, 0, 1)), node.get('scale', (1, 1, 1))))
        matrix = multiply(parent, local)
        if 'mesh' in node:
            for primitive in doc['meshes'][node['mesh']]['primitives']:
                acc = doc['accessors'][primitive['attributes']['POSITION']]
                if 'min' not in acc or 'max' not in acc:
                    raise ValueError('GLB POSITION bounds required')
                points = [tuple(sum(matrix[i][k]*p[k] for k in range(4)) for i in range(3))
                          for c in itertools.product(*zip(acc['min'], acc['max'])) for p in [(*c, 1)]]
                result.append(Box(tuple(min(p[i] for p in points) for i in range(3)), tuple(max(p[i] for p in points) for i in range(3)), node.get('name', str(index))))
        for child in node.get('children', []):
            visit(child, matrix, ancestors | {index})
    if doc.get('animations'):
        raise ValueError('Animated GLBs must be baked before navigation')
    for index in doc['scenes'][doc.get('scene', 0)].get('nodes', []):
        visit(index, world, set())
    return result


class ObstacleMap:
    def __init__(self, config, boxes=()):
        self.config = config
        self.boxes = tuple(boxes)
        self.dynamic = ()
        self._cache = {}
        self.revision = 0
        self.clearance = max(config['navigation']['obstacle_clearance'], config['navigation'].get('min_wall_distance', 0.))
        self.roof = config['navigation']['roof_clearance']
        self.ground = config['ground_z']
        self.ground_clearance = config['navigation']['ground_clearance']
        # Thin, horizontal ground slabs belong to the terrain envelope.
        terrain = [b.high[2] for b in self.boxes if b.high[2]-b.low[2] < 1.1
                   and b.high[2] <= self.ground + 1.0]
        self.ground = max([self.ground, *terrain])
        uncertainty = config['navigation'].get('static_uncertainty',0.)
        self.static = tuple(b.expanded(self.clearance+uncertainty, self.roof+uncertainty)
                            for b in self.boxes if b.high[2] > self.ground + .05)
        self._static_cells = {}
        self._large_static = []
        self._index_size = max(2., self.clearance*2)
        for box in self.static:
            ranges = [range(math.floor(a/self._index_size), math.floor(b/self._index_size)+1)
                      for a,b in zip(box.low, box.high)]
            if math.prod(map(len, ranges)) > 10000:
                self._large_static.append(box)
            else:
                for key in itertools.product(*ranges):
                    self._static_cells.setdefault(key, []).append(box)

    def _static_near(self, start, end):
        ranges = [range(math.floor(min(a,b)/self._index_size),
                        math.floor(max(a,b)/self._index_size)+1) for a,b in zip(start,end)]
        # Long segments may be cheaper to check against all boxes. Either
        # branch is a broad phase only; the exact slab test remains authoritative.
        if math.prod(map(len, ranges)) > len(self.static):
            return self.static
        boxes = dict.fromkeys(self._large_static)
        for key in itertools.product(*ranges):
            boxes.update(dict.fromkeys(self._static_cells.get(key, ())))
        return boxes

    def planning_map(self, margin):
        """Reserve tracking error in planned paths, retain nominal start escape.

        A free exact start may be inside this extra planning reserve. Only its
        connector may use nominal clearance; all remaining edges use the reserve.
        Occupied voxel coordinates and their immutable tree are shared.
        """
        if margin <= 0:
            return self
        cfg = copy.deepcopy(self.config)
        cfg['navigation']['obstacle_clearance'] = self.clearance+margin
        cfg['navigation']['min_wall_distance'] = self.clearance+margin
        cfg['navigation']['roof_clearance'] = self.roof+margin
        cfg['navigation']['static_uncertainty'] = self.config['navigation'].get('map_uncertainty_margin',.2)
        result = ObstacleMap(cfg,self.boxes)
        result.dynamic = self.dynamic
        if self.dynamic:
            result.voxel_size = self.voxel_size
            result._dynamic_tree = self._dynamic_tree
            if hasattr(self,'_dynamic_cells'):
                result._dynamic_cells = self._dynamic_cells
        result.start_map = self
        return result

    def update(self, points, voxel_size=.2):
        # Index occupied voxels spatially instead of inflating millions of cells.
        import numpy as np
        self.voxel_size = voxel_size
        coordinates = np.asarray(points if isinstance(points, np.ndarray) else list(points),
                                 dtype=np.float64)
        if coordinates.size == 0:
            coordinates = np.empty((0, 3), dtype=np.float64)
        else:
            coordinates = coordinates.reshape((-1, 3))
            coordinates = coordinates[np.isfinite(coordinates).all(axis=1)]
        cells = np.floor(coordinates / voxel_size).astype(np.int64)
        self.dynamic = frozenset(map(tuple, cells))
        self._dynamic_tree = None
        if self.dynamic:
            try:
                from scipy.spatial import cKDTree
                self._dynamic_cells = tuple(self.dynamic)
                centers = (np.asarray(self._dynamic_cells, dtype=np.float64) + .5) * voxel_size
                self._dynamic_tree = cKDTree(centers)
            except ImportError:
                pass  # Exact hash-grid fallback for minimal installations.
        self._cache.clear()
        self.revision += 1

    def with_dynamic(self, points, voxel_size=.2):
        """Return a live-map snapshot while reusing immutable static geometry."""
        result = copy.copy(self)
        result._cache = {}
        result.update(points, voxel_size)
        return result

    def point_free(self, point, ground_exempt=False):
        key = (point, ground_exempt)
        if key in self._cache:
            return self._cache[key]
        valid = ground_exempt or point[2] >= self.ground + self.ground_clearance
        if valid:
            valid = not any(b.intersects(point, point) for b in self._static_near(point, point))
        if valid and self.dynamic:
            size = self.voxel_size
            r = self.clearance + size
            ranges = [range(math.floor((v-r)/size), math.floor((v+r)/size)+1) for v in point]
            cells = (self._dynamic_cells[i] for i in self._dynamic_tree.query_ball_point(
                point, self.clearance+math.sqrt(3)*size/2+1e-9)) if self._dynamic_tree is not None else itertools.product(*ranges)
            for cell in cells:
                if cell in self.dynamic:
                    lo = tuple(v*size for v in cell)
                    # Distance to voxel AABB, includes occupied volume, not only center.
                    if sum(max(a-v, 0, v-a-size)**2 for v, a in zip(point, lo)) <= self.clearance**2:
                        valid = False
                        break
        if len(self._cache) > 100000:
            self._cache.clear()
        self._cache[key] = valid
        return valid

    def clearance_diagnostics(self, point, max_obstacles=5):
        """Explain a rejected pose in the same map frame, without changing it."""
        floor = self.ground + self.ground_clearance
        report = {
            'point': tuple(float(v) for v in point),
            'ground_floor_z': float(floor),
            'ground_margin_m': float(point[2] - floor),
            'ground_conflict': bool(point[2] < floor),
            'map_frame': 'odom',
            'clearance_m': float(self.clearance),
            'static_conflicts': [],
            'nearest_static': [],
            'dynamic_conflicts': [],
            'nearest_dynamic': [],
        }

        def box_gap(box):
            gap = tuple(max(lo-v, 0., v-hi) for v, lo, hi in zip(point, box.low, box.high))
            return math.sqrt(sum(v*v for v in gap))

        static = sorted(((box_gap(box), box) for box in self._static_near(point, point)),
                        key=lambda item: item[0])
        for distance, box in static[:max_obstacles]:
            item = {'name': box.name, 'expanded_low': box.low, 'expanded_high': box.high,
                    'distance_m': distance, 'margin_m': distance}
            report['nearest_static'].append(item)
            if distance <= 1e-9:
                report['static_conflicts'].append(item)

        if self.dynamic:
            size = self.voxel_size
            query_radius = self.clearance + math.sqrt(3)*size/2 + 1e-9
            if self._dynamic_tree is not None:
                indices = self._dynamic_tree.query_ball_point(point, query_radius)
                cells = (self._dynamic_cells[i] for i in indices)
            else:
                ranges = [range(math.floor((v-query_radius)/size),
                                math.floor((v+query_radius)/size)+1) for v in point]
                cells = itertools.product(*ranges)
            nearest = []
            for cell in cells:
                if cell not in self.dynamic:
                    continue
                low = tuple(v*size for v in cell)
                high = tuple(v+size for v in low)
                gap = tuple(max(lo-v, 0., v-hi) for v, lo, hi in zip(point, low, high))
                distance = math.sqrt(sum(v*v for v in gap))
                item = {'voxel': tuple(cell), 'low': low, 'high': high,
                        'distance_m': distance,
                        'clearance_margin_m': distance-self.clearance}
                nearest.append(item)
                if distance <= self.clearance:
                    report['dynamic_conflicts'].append(item)
            nearest.sort(key=lambda item: item['distance_m'])
            report['nearest_dynamic'] = nearest[:max_obstacles]
            report['dynamic_conflicts'] = report['dynamic_conflicts'][:max_obstacles]

        if report['ground_conflict']:
            report['blocking_reason'] = 'configured_ground_clearance'
        elif report['static_conflicts']:
            report['blocking_reason'] = 'static_collision_volume'
        elif report['dynamic_conflicts']:
            report['blocking_reason'] = 'live_occupied_voxel_clearance'
        else:
            report['blocking_reason'] = 'none_detected'
        return report

    def segment_free(self, start, end, ground_exempt=False):
        if any(b.intersects(start, end) for b in self._static_near(start, end)):
            return False
        step = min(.1, self.config['navigation']['resolution']/2)
        count = max(1, math.ceil(math.dist(start, end)/step))
        return all(self.point_free(tuple(a+(b-a)*i/count for a, b in zip(start, end)), ground_exempt) for i in range(count+1))

    def visible(self, point, target):
        # The endpoint lies on the inspected surface. Test up to 20 cm before it.
        distance = math.dist(point, target)
        if distance < self.clearance:
            return False
        end = tuple(b + (a-b)*min(.2/distance, .5) for a, b in zip(point, target))
        if any(b.intersects(point, end) for b in self.boxes):
            return False
        if self.dynamic:
            size = self.voxel_size
            # Surface voxels include their entire cell, not just the measured
            # surface. Exclude the target's discretization envelope so the
            # facade does not occlude itself. Static geometry stays exact.
            surface_band = .2 + math.sqrt(3)*size
            end = tuple(b + (a-b)*min(surface_band/distance, .5)
                        for a, b in zip(point, target))
            count = max(1, math.ceil(math.dist(point, end)/(size/2)))
            for i in range(count+1):
                p = tuple(a+(b-a)*i/count for a, b in zip(point, end))
                if tuple(math.floor(v/size) for v in p) in self.dynamic:
                    return False
        return True
