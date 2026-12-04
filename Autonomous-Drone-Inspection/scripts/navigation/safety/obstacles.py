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
        if start == end:
            return all(low <= value <= high
                       for value, low, high in zip(start, self.low, self.high))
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


def unique_cells(cells):
    """``np.unique(cells, axis=0)`` without its GIL-bound void-dtype sort.

    ISS-64: that sort blocked every thread 13-57 ms per depth frame on an idle
    host. Voxel indices fit 21 bits per axis (+/-209 km at 0.2 m); the packed
    keys keep the lexicographic order, so the result is identical.
    """
    import numpy as np
    limit = 1 << 20
    if not len(cells) or (cells < -limit).any() or (cells >= limit).any():
        return np.unique(cells, axis=0)
    shifted = cells + limit
    keys = np.unique((shifted[:, 0] << 42) | (shifted[:, 1] << 21) | shifted[:, 2])
    mask = (1 << 21) - 1
    return np.stack(((keys >> 42) & mask, (keys >> 21) & mask, keys & mask), axis=1) - limit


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
        # A* performs many clearance samples in the same broad-phase cell.
        # Cache the immutable candidate-box tuple per cell to avoid rebuilding
        # a dict/set for every sample; exact AABB checks remain authoritative.
        self._point_static_cache = {}
        self._index_size = max(2., self.clearance*2)
        for box in self.static:
            ranges = [range(math.floor(a/self._index_size), math.floor(b/self._index_size)+1)
                      for a,b in zip(box.low, box.high)]
            if math.prod(map(len, ranges)) > 10000:
                self._large_static.append(box)
            else:
                for key in itertools.product(*ranges):
                    self._static_cells.setdefault(key, []).append(box)

    def __getstate__(self):
        # Planning snapshots are sent to the planner process (ISS-45). The
        # memo caches are derived data and can hold 100k entries: rebuild them.
        state = self.__dict__.copy()
        state['_cache'] = {}
        state['_point_static_cache'] = {}
        return state

    def _static_near(self, start, end):
        if start == end:
            key = tuple(math.floor(value/self._index_size) for value in start)
            cached = self._point_static_cache.get(key)
            if cached is not None:
                return cached
            candidates = tuple(self._large_static)+tuple(self._static_cells.get(key,()))
            self._point_static_cache[key] = candidates
            return candidates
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
        if len(self.dynamic):
            result.voxel_size = self.voxel_size
            result._dynamic_tree = self._dynamic_tree
            if hasattr(self,'_dynamic_cells'):
                result._dynamic_cells = self._dynamic_cells
        result.start_map = self
        result.planning_snapshot = True
        return result

    def prune_subsumed_dynamic(self):
        """Drop live voxels whose whole clearance cube lies in one static volume.

        A point within ``clearance`` of such a voxel is inside that expanded
        static box, which every point/segment query checks first. Removing the
        voxel therefore changes no collision decision; it only shrinks the set
        sampled by A*. Run 140126 planned its return on ~69k facade voxels at
        ~250 nodes/s and fell back to a nominal-clearance corridor.
        Idempotent; used only on planning snapshots, never on the live map.
        """
        if getattr(self, '_pruned_revision', None) == self.revision:
            return getattr(self, 'subsumed_dynamic', 0)
        self._pruned_revision = self.revision
        self.subsumed_dynamic = 0
        if not len(self.dynamic) or getattr(self, '_dynamic_tree', None) is None:
            return 0
        import numpy as np
        from scipy.spatial import cKDTree
        cells = np.asarray(self._dynamic_cells)
        low = cells.astype(np.float64)*self.voxel_size - self.clearance
        high = low + self.voxel_size + 2*self.clearance
        keep = np.ones(len(cells), dtype=bool)
        for box in self.static:
            candidates = np.flatnonzero(keep)
            if not len(candidates):
                break
            inside = ((low[candidates] >= np.asarray(box.low)).all(axis=1) &
                      (high[candidates] <= np.asarray(box.high)).all(axis=1))
            keep[candidates[inside]] = False
        removed = int((~keep).sum())
        if removed:
            kept = cells[keep]
            self.dynamic = kept
            self._dynamic_cells = kept
            self._dynamic_tree = (cKDTree((kept.astype(np.float64)+.5)*self.voxel_size)
                                  if len(kept) else None)
            self._cache.clear()
        self.subsumed_dynamic = removed
        return removed

    def update(self, points, voxel_size=.2):
        # Index occupied voxels spatially instead of inflating millions of cells.
        # Keep the voxel coordinates as a NumPy array when SciPy is available.
        # The previous frozenset(map(tuple, cells)) walked tens of thousands of
        # points in Python on every depth frame (4 Hz); on the SITL executor this
        # held the GIL long enough to starve pose/depth callbacks and lose their
        # interpolation bracket. The KD tree is authoritative in this path, so
        # materializing a Python hash set is unnecessary.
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
        cells = unique_cells(cells)
        self._dynamic_tree = None
        try:
            from scipy.spatial import cKDTree
            self.dynamic = cells
            self._dynamic_cells = cells
            if len(cells):
                centers = (cells.astype(np.float64) + .5) * voxel_size
                self._dynamic_tree = cKDTree(centers)
        except ImportError:
            # Exact hash-grid fallback for minimal installations.
            self.dynamic = frozenset(map(tuple, cells))
            self._dynamic_cells = tuple(self.dynamic)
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
        if valid:
            valid = self._dynamic_point_free(point)
        if len(self._cache) > 100000:
            self._cache.clear()
        self._cache[key] = valid
        return valid

    def _dynamic_point_free(self, point):
        """Check live voxels only; callers must have checked static boxes."""
        if not len(self.dynamic):
            return True
        size = self.voxel_size
        if self._dynamic_tree is not None:
            # ISS-45: exact shortcut on the nearest voxel CENTRE (one C call).
            # The distance from a point to a voxel box is at most its distance
            # to the centre and at least that minus the half diagonal, so:
            #  - nearest centre beyond clearance + half diagonal: every voxel
            #    box is beyond clearance (the old ball query was empty);
            #  - nearest centre within clearance: that box is within clearance.
            # Only the thin band in between needs the exact box test below.
            # The previous code walked ~1000 facade voxels in Python per query
            # with the 3.5 m return clearance and starved the return search.
            radius = self.clearance+math.sqrt(3)*size/2+1e-9
            nearest, _ = self._dynamic_tree.query(point, distance_upper_bound=radius)
            if not nearest <= radius:
                return True
            if nearest < self.clearance-1e-9:
                return False
            return self._dynamic_point_free_exact(point, radius)
        return self._dynamic_point_free_exact(point, None)

    def _dynamic_point_free_exact(self, point, radius):
        """Reference voxel-box test (unchanged decision rule)."""
        size = self.voxel_size
        if self._dynamic_tree is not None:
            cells = (self._dynamic_cells[i] for i in self._dynamic_tree.query_ball_point(
                point, self.clearance+math.sqrt(3)*size/2+1e-9))
            for cell in cells:
                lo = tuple(v*size for v in cell)
                # Distance to voxel AABB, includes occupied volume, not only center.
                if sum(max(a-v, 0, v-a-size)**2 for v, a in zip(point, lo)) <= self.clearance**2:
                    return False
            return True
        ranges = [range(math.floor((v-self.clearance-size)/size),
                        math.floor((v+self.clearance+size)/size)+1) for v in point]
        for cell in itertools.product(*ranges):
            if cell not in self.dynamic:
                continue
            lo = tuple(v*size for v in cell)
            if sum(max(a-v, 0, v-a-size)**2 for v, a in zip(point, lo)) <= self.clearance**2:
                return False
        return True

    def clearance_diagnostics(self, point, max_obstacles=5, ground_exempt=False):
        """Explain a rejected pose in the same map frame, without changing it."""
        floor = self.ground + self.ground_clearance
        report = {
            'point': tuple(float(v) for v in point),
            'ground_floor_z': float(floor),
            'ground_margin_m': float(point[2] - floor),
            'ground_conflict': bool(not ground_exempt and point[2] < floor),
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

        if len(self.dynamic):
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
                if self._dynamic_tree is None and cell not in self.dynamic:
                    continue
                low = tuple(v*size for v in cell)
                high = tuple(v+size for v in low)
                gap = tuple(max(lo-v, 0., v-hi) for v, lo, hi in zip(point, low, high))
                distance = math.sqrt(sum(v*v for v in gap))
                item = {'voxel': tuple(int(v) for v in cell), 'low': low, 'high': high,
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
        floor = self.ground + self.ground_clearance
        if len(self.dynamic) and self._dynamic_tree is not None:
            # ISS-45: same samples and same decision as the loop below, but the
            # nearest-centre distances of all samples come from one KD query.
            import numpy as np
            a = np.asarray(start, dtype=np.float64)
            b = np.asarray(end, dtype=np.float64)
            samples = a[None, :]+(b-a)[None, :]*np.arange(count+1, dtype=np.float64)[:, None]/count
            if not ground_exempt and (samples[:, 2] < floor).any():
                return False
            radius = self.clearance+math.sqrt(3)*self.voxel_size/2+1e-9
            nearest, _ = self._dynamic_tree.query(samples, distance_upper_bound=radius)
            if (nearest < self.clearance-1e-9).any():
                return False
            for index in np.flatnonzero(nearest <= radius):
                if not self._dynamic_point_free_exact(tuple(float(v) for v in samples[index]), radius):
                    return False
            return True
        for index in range(count+1):
            point = tuple(a+(b-a)*index/count for a, b in zip(start, end))
            # The exact slab test above covers static geometry for the whole
            # segment. Sampling therefore needs only ground and live voxels;
            # repeating every static-box check at every sample was dominant in
            # A* profiles and changed no collision decisions.
            if not ground_exempt and point[2] < floor:
                return False
            if not self._dynamic_point_free(point):
                return False
        return True

    def segment_clearance_diagnostics(self, start, end, ground_exempt=False):
        """Report the first exact static or sampled dynamic blocker on a segment."""
        for box in self._static_near(start, end):
            if box.intersects(start, end):
                return {'blocking_reason':'static_collision_volume','box':box.name,
                        'start':tuple(start),'end':tuple(end)}
        step=min(.1,self.config['navigation']['resolution']/2)
        distance=math.dist(start,end)
        count=max(1,math.ceil(distance/step))
        for index in range(count+1):
            fraction=index/count
            point=tuple(a+(b-a)*fraction for a,b in zip(start,end))
            if not self.point_free(point,ground_exempt):
                return {'blocking_reason':'sampled_clearance','fraction':fraction,
                        'sample':point,'clearance':self.clearance_diagnostics(
                            point, ground_exempt=ground_exempt)}
        return {'blocking_reason':'none_detected','start':tuple(start),'end':tuple(end)}

    def visible(self, point, target):
        # The endpoint lies on the inspected surface. Test up to 20 cm before it.
        distance = math.dist(point, target)
        if distance < self.clearance:
            return False
        end = tuple(b + (a-b)*min(.2/distance, .5) for a, b in zip(point, target))
        if any(b.intersects(point, end) for b in self.boxes):
            return False
        if len(self.dynamic):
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
                voxel = tuple(math.floor(v/size) for v in p)
                if self._dynamic_tree is None:
                    if voxel in self.dynamic:
                        return False
                else:
                    center = tuple((v+.5)*size for v in voxel)
                    if self._dynamic_tree.query_ball_point(center, r=1e-9):
                        return False
        return True
