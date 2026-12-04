"""Photo and anomaly attribution against the simulator's apartment surfaces.

Port of the attribution half of ``scripts/navigation/apartment_surfaces.py``
(Autonomous-Drone-Inspection): the plan of each run carries the zones
(apartment cells, party-wall/slab strips, common parts) in the run's own
frame, so a recorded exposure pose or an anomaly position can be checked
against them here, at import, without trusting the planned intention.
Keep the constants and rules identical to the simulator module.
"""
import math

PLANE_TOLERANCE_M = .5
PRIMARY_SHARE = .7


def _r(value):
    return round(float(value), 4)


# --- footprints and attribution -------------------------------------------

def _corner_rays(camera):
    tx = math.tan(camera['horizontal_fov']/2)
    ty = tx*camera['height']/camera['width']
    return [(sx*tx, sy*ty) for sx in (-1, 1) for sy in (-1, 1)]


def _rotate(q, v):
    x, y, z, w = q
    u = (x, y, z)
    c1 = (u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0])
    c1 = tuple(c1[i] + w*v[i] for i in range(3))
    c2 = (u[1]*c1[2]-u[2]*c1[1], u[2]*c1[0]-u[0]*c1[2], u[0]*c1[1]-u[1]*c1[0])
    return tuple(v[i] + 2*c2[i] for i in range(3))


def _intersect(origin, directions, facade):
    axis, t = facade['axis'], 1-facade['axis']
    points = []
    for d in directions:
        if abs(d[axis]) < 1e-9:
            return None
        s = (facade['plane']-origin[axis])/d[axis]
        if s <= 0:
            return None
        points.append((origin[t]+s*d[t], origin[2]+s*d[2]))
    return dict(tangent=[_r(min(p[0] for p in points)), _r(max(p[0] for p in points))],
                z=[_r(min(p[1] for p in points)), _r(max(p[1] for p in points))])


def footprint_level(camera_position, yaw, facade, camera):
    """Footprint of a level camera (fixed mount, no gimbal) on a wall plane."""
    f = (math.cos(yaw), math.sin(yaw), 0.)
    right = (math.sin(yaw), -math.cos(yaw), 0.)
    rays = [tuple(f[i] + x*right[i] - y*(0., 0., 1.)[i] for i in range(3)) for x, y in _corner_rays(camera)]
    return _intersect(camera_position, rays, facade)


def footprint_optical(position, orientation_xyzw, facade, camera):
    """Footprint from a recorded exposure pose (optical frame: x right, y down, z forward)."""
    rays = [_rotate(orientation_xyzw, (x, y, 1.)) for x, y in _corner_rays(camera)]
    return _intersect(position, rays, facade)


def _overlap(a, b):
    t = min(a['tangent'][1], b['tangent'][1]) - max(a['tangent'][0], b['tangent'][0])
    z = min(a['z'][1], b['z'][1]) - max(a['z'][0], b['z'][0])
    return max(0., t)*max(0., z)


def classify(footprint, zones, facade_ref, target=None):
    """Shares of a photo footprint per apartment/separation/common/outside."""
    if footprint is None:
        return dict(association='not_on_facade', apartment_ref=None, shares={})
    area = (footprint['tangent'][1]-footprint['tangent'][0])*(footprint['z'][1]-footprint['z'][0])
    if area <= 0:
        return dict(association='not_on_facade', apartment_ref=None, shares={})
    local = [z for z in zones if z['facade_ref'] == facade_ref]
    common = [z for z in local if z['kind'] == 'common']
    shares = {}
    for zone in local:
        part = _overlap(footprint, zone)
        if zone['kind'] == 'apartment':
            part -= sum(_overlap(dict(tangent=[max(footprint['tangent'][0], zone['tangent'][0]),
                                               min(footprint['tangent'][1], zone['tangent'][1])],
                                      z=[max(footprint['z'][0], zone['z'][0]), min(footprint['z'][1], zone['z'][1])]), c)
                        for c in common)
            key = zone['apartment_ref']
        else:
            key = zone['kind']
        if part > 1e-9:
            shares[key] = shares.get(key, 0.) + part/area
    shares['outside'] = max(0., 1-sum(shares.values()))
    shares = {k: round(v, 3) for k, v in shares.items() if round(v, 3) > 0}
    units = {k: v for k, v in shares.items() if k not in ('separation', 'common', 'outside')}
    best = target if target in units else (max(units, key=units.get) if units else None)
    share = units.get(best, 0.)
    if best and share >= .999:
        association = 'exclusive'
    elif best and share >= PRIMARY_SHARE:
        association = 'primary'
    elif shares.get('common', 0) >= PRIMARY_SHARE:
        association, best = 'common', None
    else:
        association, best = 'shared', None
    return dict(association=association, apartment_ref=best, shares=shares)


def locate_point(point, zones):
    """Zone containing a 3-D point on a wall, or None (point not on a facade)."""
    found = []
    for zone in zones:
        axis, t = zone['axis'], 1-zone['axis']
        if (abs(point[axis]-zone['plane']) <= PLANE_TOLERANCE_M and
                zone['tangent'][0] <= point[t] <= zone['tangent'][1] and zone['z'][0] <= point[2] <= zone['z'][1]):
            found.append(zone)
    if not found:
        return None
    order = {'common': 0, 'separation': 1, 'apartment': 2}
    return min(found, key=lambda z: order[z['kind']])
