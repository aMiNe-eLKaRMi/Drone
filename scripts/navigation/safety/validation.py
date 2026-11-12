"""Central endpoint validation; every correction is rechecked, never assumed safe."""
from dataclasses import dataclass
import math
from .geofence import command_geofence


@dataclass(frozen=True)
class Validation:
    status: str
    point: tuple | None
    reason: str


def alternatives(point, config):
    """Bounded lateral/vertical alternatives around the same inspection target."""
    step = max(config['navigation']['obstacle_clearance'], config['navigation']['resolution'])
    yield point
    for dx,dy,dz in ((0,.5,0),(0,-.5,0),(0,1.,0),(0,-1.,0),(.5,0,0),(-.5,0,0),(0,0,.5)):
        yield tuple(v+d for v,d in zip(point,(dx,dy,dz)))
    for attempt in range(config['navigation']['max_replan_attempts']):
        radius = step * (1 + attempt//2)
        for dx, dy, dz in ((0, 0, radius), (radius, 0, 0), (-radius, 0, 0),
                           (0, radius, 0), (0, -radius, 0), (0, 0, -radius)):
            yield tuple(v+d for v, d in zip(point, (dx, dy, dz)))


def validate_waypoint(x, y, z, environment_config, obstacles=None, start=None, target=None, allow_correction=True):
    requested = (x, y, z)
    fence = command_geofence(environment_config)
    if not all(math.isfinite(v) for v in requested):
        return Validation('rejected', None, 'Nonfinite waypoint')
    clamped = fence.clamp(requested)
    reason = 'outside_geofence'
    for candidate in (alternatives(clamped, environment_config) if allow_correction else [requested]):
        if not fence.contains(candidate, safe=True):
            continue
        floor = environment_config['ground_z'] + environment_config['navigation']['ground_clearance']
        if candidate[2] < floor:
            reason = 'ground_clearance'
            continue
        if target is not None:
            minimum = environment_config['navigation'].get('min_wall_distance', environment_config['navigation']['obstacle_clearance'])
            if math.dist(candidate[:2], target[:2]) < minimum+.13233:
                reason = 'too_close_to_facade'
                continue
            if math.dist(candidate[:2], target[:2])-.13233 > environment_config['navigation'].get('max_wall_distance',float('inf')):
                reason = 'too_far_from_facade'
                continue
        if obstacles is not None:
            if not obstacles.point_free(candidate):
                reason = 'inside_building_or_obstacle_clearance'
                continue
            if target is not None and not obstacles.visible(candidate, target):
                reason = 'facade_occluded'
                continue
            if start is not None and not obstacles.segment_free(start, candidate):
                reason = 'trajectory_obstructed'
                continue
        return Validation('valid' if candidate == requested else 'corrected', candidate,
                          'Waypoint accepted' if candidate == requested else 'Geofence/clearance/visibility correction')
    return Validation('rejected', None, reason)
