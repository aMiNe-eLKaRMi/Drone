"""Latched recovery state machine with confirmation and monotonic deadline."""
import itertools
import math
from .geofence import Geofence


VERTICAL_ESCAPE_ABOVE_FLOOR_M = 1.0


def vertical_recovery(position, target, config, obstacles):
    """Escape a low-altitude clearance breach by climbing vertically only.

    Exempt only the virtual floor along the escape, never occupied volumes.
    Re-anchor XY each callback so descent/drift cannot turn this into a traverse.
    """
    fence=Geofence(config['geofence'])
    if (position[2] < fence.safe_low[2] and target[2] > position[2] and
            all(a<=v<=b for v,a,b in zip(position[:2],fence.safe_low[:2],fence.safe_high[:2]))):
        # Run 214901: with only ~0.6 m of lead, PX4 (GPS height, estimate
        # drifting ~3 cm/s) never climbed and the vehicle sank for 20 s.
        # Prefer a decisive climb to safe floor + 1 m; fall back to the
        # nominal recovery height. Both are checked identically.
        strong=min(fence.safe_high[2],max(target[2],fence.safe_low[2]+VERTICAL_ESCAPE_ABOVE_FLOOR_M))
        for z in dict.fromkeys((strong,target[2])):
            climb=(position[0],position[1],z)
            if (fence.contains(climb,safe=True) and obstacles.point_free(climb) and
                    not any(box.intersects(position,climb) for box in obstacles.boxes) and
                    obstacles.segment_free(position,climb,ground_exempt=True)):
                return climb
    return None


def recovery_route(position,target,config,obstacles):
    """Find an interior connector, then use the existing bounded A*."""
    from .trajectory import route
    from .validation import alternatives
    fence=Geofence(config['geofence'])
    if fence.contains(position,safe=True):
        return route(position,target,config,obstacles)
    for index,connector in enumerate(alternatives(target,config)):
        if index>=config['navigation']['max_replan_attempts']:
            break
        if not fence.contains(connector,safe=True) or not obstacles.segment_free(position,connector):
            continue
        remainder=route(connector,target,config,obstacles)
        if remainder:
            return [connector,*remainder]
    return None


class Recovery:
    def __init__(self, config):
        self.config = config
        self.fence = Geofence(config['geofence'])
        self.active = False
        self.started = None
        self.confirmed_since = None
        self.target = None

    def update(self, position, now):
        if not all(math.isfinite(v) for v in position):
            return 'failed'
        if not self.active and not self.fence.contains(position, safe=True):
            if not self.config['emergency']['boundary_recovery']:
                return 'failed'
            self.active, self.started = True, now
            # Aim inside the zone: tracking error can keep a command exactly
            # on its face outside forever, until the recovery deadline expires.
            inset = max(.25, self.config['navigation'].get('tracking_margin',0.)+.15)
            self.target = tuple(max(lo+min(inset, (hi-lo)/4),
                                    min(v, hi-min(inset, (hi-lo)/4)))
                                for v, lo, hi in zip(position, self.fence.safe_low, self.fence.safe_high))
        if not self.active:
            return 'normal'
        if now - self.started >= self.config['emergency']['recovery_timeout']:
            return 'failed'
        # Crossing the boundary by millimetres is not a stable recovery. The
        # controller must reach the interior before the saved route resumes.
        inset = min(.15, self.config['navigation'].get('tracking_margin', 0.)/2)
        interior = all(lo+inset <= v <= hi-inset for v,lo,hi in
                       zip(position, self.fence.safe_low, self.fence.safe_high))
        if interior:
            if self.confirmed_since is None:
                self.confirmed_since = now
            if now-self.confirmed_since >= self.config['emergency']['confirmation_time']:
                self.active = False
                self.confirmed_since = None
                self.target = None
                return 'resumed'
        else:
            self.confirmed_since = None
        return 'recovering'

    def command(self, position):
        # Position mode: bounded lead distance limits the return demand. PX4's
        # velocity limits are reduced separately by the ROS adapter.
        if self.target is None:
            return None
        distance = math.dist(position, self.target)
        lead = self.config['navigation']['recovery_speed'] * .5
        ratio = min(1., lead/max(distance, 1e-9))
        return tuple(a+(b-a)*ratio for a, b in zip(position, self.target))


ESCAPE_EXTRA_M = 0.3


def static_envelope_escape(position, obstacles, fence, max_depth):
    """Axis-aligned exit from a shallow intrusion into a static clearance volume.

    Run 140126 landed 63 m from H because tracking error put the vehicle 1 mm
    inside the 2 m clearance envelope of a roof; the guard then commanded
    AUTO.LAND in place. This helper accepts only a *static* intrusion no deeper
    than ``max_depth`` (the vehicle is still at least clearance-max_depth from
    the real geometry), never a ground or live-voxel conflict. The chosen axis
    must not reduce the distance to the real (unexpanded) box, the exit target
    must be free, inside the safe geofence, and the connector outside the
    conflicting envelope is checked like any other segment. No clearance is
    reduced: the vehicle only moves back to where the map says it may be.

    Returns ``(target, details)``; ``target`` is None when refused.
    """
    p = tuple(float(v) for v in position)
    conflicts = [b for b in obstacles._static_near(p, p) if b.intersects(p, p)]
    details = dict(position=p, max_depth_m=float(max_depth),
                   conflicts=[b.name for b in conflicts])
    floor = obstacles.ground + obstacles.ground_clearance
    if not conflicts:
        details['refused'] = 'no_static_conflict'
        return None, details
    if p[2] < floor:
        details['refused'] = 'ground_clearance_conflict'
        return None, details
    if not obstacles._dynamic_point_free(p):
        details['refused'] = 'live_voxel_conflict'
        return None, details
    real = {b.name: b for b in obstacles.boxes}
    options = []
    for axis, sign in ((2, 1), (0, 1), (0, -1), (1, 1), (1, -1)):
        depth = 0.
        valid = True
        for box in conflicts:
            inner = real.get(box.name)
            if inner is None:
                valid = False
                break
            # Moving along +axis never reduces the gap to the real box when the
            # vehicle is not below its low face on that axis (and vice versa).
            if (sign > 0 and p[axis] < inner.low[axis]) or (sign < 0 and p[axis] > inner.high[axis]):
                valid = False
                break
            depth = max(depth, (box.high[axis]-p[axis]) if sign > 0 else (p[axis]-box.low[axis]))
        if not valid or depth > max_depth:
            continue
        exit_point = list(p)
        exit_point[axis] += sign*(depth+1e-3)
        target = list(p)
        target[axis] += sign*(depth+ESCAPE_EXTRA_M)
        exit_point, target = tuple(exit_point), tuple(target)
        # Inner part: only the conflicting envelopes may contain it, and it
        # must be free of live voxels and above the ground floor.
        others = [b for b in obstacles._static_near(p, exit_point)
                  if b not in conflicts and b.intersects(p, exit_point)]
        steps = max(1, math.ceil(depth/.05))
        inner_free = not others and all(
            obstacles._dynamic_point_free(tuple(a+(b-a)*i/steps for a, b in zip(p, exit_point)))
            and p[2]+(exit_point[2]-p[2])*i/steps >= floor for i in range(steps+1))
        if (inner_free and fence.contains(target, safe=True) and obstacles.point_free(target)
                and obstacles.segment_free(exit_point, target)):
            options.append((depth, axis != 2, target, axis, sign))
    if not options:
        details['refused'] = 'no_checked_axis_exit'
        return None, details
    depth, _, target, axis, sign = min(options)
    details.update(target=target, depth_m=depth, axis='xyz'[axis], sign=sign)
    return target, details


def _voxel_gaps(obstacles, point):
    """Distance from ``point`` to every live voxel box closer than the clearance band."""
    size = obstacles.voxel_size
    reach = obstacles.clearance + math.sqrt(3)*size/2 + 1e-9
    tree = getattr(obstacles, '_dynamic_tree', None)
    if tree is not None:
        cells = [obstacles._dynamic_cells[i] for i in tree.query_ball_point(point, reach)]
    else:
        ranges = [range(math.floor((v-reach)/size), math.floor((v+reach)/size)+1) for v in point]
        cells = [c for c in itertools.product(*ranges) if c in obstacles.dynamic]
    out = []
    for cell in cells:
        lo = tuple(float(v)*size for v in cell)
        nearest = tuple(min(max(v, a), a+size) for v, a in zip(point, lo))
        out.append((math.dist(point, nearest), nearest))
    return out


def live_voxel_escape(position, obstacles, fence, max_depth):
    """Leave a shallow intrusion into the clearance band of *live* voxels only.

    Run 024401_295080 (campaign cf0c7449, sortie 13) landed 80.3 m from H: a map
    update put the facade voxels 1.6 to 1.85 m away while the clearance is
    2.0 m; the vehicle was outside every static envelope, so the static escape
    refused (``no_static_conflict``) and the guard commanded AUTO.LAND in place.

    Accepted only when: no static and no ground conflict; every live voxel is
    still at least ``clearance - max_depth`` away; the move goes straight away
    from the intruding voxels; along the whole move the distance to the live
    voxels never decreases and no static envelope is entered; the target is
    free (static + live + ground) and inside the safe geofence. The clearance
    itself is never reduced. Returns ``(target, details)``; ``target`` is None
    when refused.
    """
    p = tuple(float(v) for v in position)
    details = dict(position=p, max_depth_m=float(max_depth), kind='live_voxel')
    if any(b.intersects(p, p) for b in obstacles._static_near(p, p)):
        details['refused'] = 'static_conflict'
        return None, details
    if p[2] < obstacles.ground + obstacles.ground_clearance:
        details['refused'] = 'ground_clearance_conflict'
        return None, details
    if not len(obstacles.dynamic) or obstacles._dynamic_point_free(p):
        details['refused'] = 'no_live_voxel_conflict'
        return None, details
    gaps = [(d, q) for d, q in _voxel_gaps(obstacles, p) if d <= obstacles.clearance]
    closest = min(d for d, _ in gaps)
    depth = obstacles.clearance - closest
    details.update(intruding_voxels=len(gaps), closest_voxel_m=closest, depth_m=depth)
    if closest <= 1e-6 or depth > max_depth:
        details['refused'] = 'deep_live_voxel_intrusion'
        return None, details
    # Sum of unit vectors pointing from each intruding voxel towards the vehicle.
    away = [sum((p[i]-q[i])/max(d, 1e-9) for d, q in gaps) for i in range(3)]
    away[2] = max(away[2], 0.)          # never descend to leave a live-voxel band
    norm = math.sqrt(sum(v*v for v in away))
    if norm < 1e-6:
        details['refused'] = 'no_escape_direction'
        return None, details
    unit = tuple(v/norm for v in away)
    distance = depth + ESCAPE_EXTRA_M
    target = tuple(a+u*distance for a, u in zip(p, unit))
    steps = max(2, math.ceil(distance/.05))
    previous = closest
    for i in range(1, steps+1):
        q = tuple(a+u*distance*i/steps for a, u in zip(p, unit))
        if any(b.intersects(q, q) for b in obstacles._static_near(q, q)) or \
                q[2] < obstacles.ground + obstacles.ground_clearance:
            details['refused'] = 'escape_path_enters_static_or_ground_envelope'
            return None, details
        near = [d for d, _ in _voxel_gaps(obstacles, q)]
        gap = min(near) if near else math.inf
        if gap < previous - 1e-3:
            details['refused'] = 'escape_path_approaches_live_voxels'
            return None, details
        previous = gap
    if not (fence.contains(target, safe=True) and obstacles.point_free(target)):
        details['refused'] = 'escape_target_not_free'
        return None, details
    details.update(target=target, direction=unit, distance_m=distance)
    return target, details
