"""Presumed exterior sector of each apartment, from the only data available.

What the Résidia source provides: one marker per apartment (generator
convention: centre of a 2 x 2 grid per floor), the facade walls and one merged
``Details`` mesh per building. What it does NOT provide: partitions, unit
outlines, area, or any window/balcony -> apartment link (facades are even
declared as common zones). Apartment limits therefore cannot be proven.

A unit's *presumed sector* on a facade is the part of the wall, on its floor,
nearest to its marker (nearest-marker split). The regular-grid check below
only verifies that the markers form that grid; it is NOT a proof of the
partition. Consequences, enforced by the callers:

* a sector is used to aim the camera and to report coverage, never to
  attribute a defect to an apartment or its client automatically;
* strips at sector boundaries (party wall, slab edge) and common parts
  (roof parapet, ground-floor element, probably the entrance) are never part
  of a sector.
"""
import math
from statistics import mean

SEPARATION_M = .25          # half width of the party-wall strip between two units
SLAB_M = .15                # half height of the slab-edge strip between two floors
LAYOUT_TOLERANCE_M = .25    # marker vs centroid of its nearest-marker cell
ELEMENT_MAX_WIDTH_M = 3.    # wider Details parts are cornices/balconies, not entrances
PLANE_TOLERANCE_M = .5      # anomaly position must lie on the wall, not in the air
POSITION_MARGIN_M = .3      # capture gate: hold pose within 0.3 m of the setpoint
SENSOR_OFFSET = (.13233, 0., .50078)
PRIMARY_SHARE = .7          # photo « principalement » on one unit


def _r(value):
    return round(float(value), 4)


def camera_model(config):
    camera = config.get('rendering', {}).get('camera', {})
    return dict(horizontal_fov=camera.get('horizontal_fov', math.radians(75)),
                width=camera.get('width', 1280), height=camera.get('height', 720),
                sensor_offset=list(SENSOR_OFFSET))


def geometry_for(boxes, source_id):
    return [p for p in boxes if p.name == f'Details_{source_id}' or
            p.name.startswith((f'Facade_{source_id}_', f'Doublage_{source_id}_'))]


def _union(parts):
    return [min(p.low[i] for p in parts) for i in range(3)], [max(p.high[i] for p in parts) for i in range(3)]


def building_surfaces(data, building_ref, geometry):
    """Zones (apartment cells, separations, common parts) of one building."""
    low, high = _union(geometry)
    facades = []
    for facade in data['residia']['facades']:
        if facade['building_reference'] != building_ref:
            continue
        parts = [p for p in geometry if p.name == facade['geometry_node']]
        plow, phigh = _union(parts)
        axis = min((0, 1), key=lambda i: phigh[i]-plow[i])
        sign = 1 if plow[axis]+phigh[axis] > low[axis]+high[axis] else -1
        tangent = 1-axis
        main = max(parts, key=lambda p: (p.high[tangent]-p.low[tangent])*(p.high[2]-p.low[2]))
        facades.append(dict(reference=facade['reference'], axis=axis, sign=sign,
                            plane=main.high[axis] if sign > 0 else main.low[axis],
                            tangent=(main.low[tangent], main.high[tangent]), z=(main.low[2], main.high[2])))
    apartments = [a for a in data['residia']['apartments'] if a['building_reference'] == building_ref]
    floors = sorted({a['floor_reference'] for a in apartments},
                    key=lambda ref: mean(a['position_odom_m'][2] for a in apartments if a['floor_reference'] == ref))
    heights = [mean(a['position_odom_m'][2] for a in apartments if a['floor_reference'] == f) for f in floors]
    wall_bottom = min(f['z'][0] for f in facades)
    wall_top = max(f['z'][1] for f in facades)
    bounds = [wall_bottom, *[(a+b)/2 for a, b in zip(heights, heights[1:])], wall_top]
    # Wall footprint: x from the faces normal to y, y from the faces normal to x.
    xs = [f['tangent'] for f in facades if f['axis'] == 1]
    ys = [f['tangent'] for f in facades if f['axis'] == 0]
    footprint = ((min(a for a, _ in xs), max(b for _, b in xs)), (min(a for a, _ in ys), max(b for _, b in ys)))
    zones, layout = [], []
    for index, floor_ref in enumerate(floors):
        markers = sorted(((a['reference'], a['position_odom_m'][:2]) for a in apartments
                          if a['floor_reference'] == floor_ref))
        errors = _layout_errors(markers, footprint)
        verified = bool(errors) and max(errors.values()) <= LAYOUT_TOLERANCE_M
        layout.append(dict(floor_ref=floor_ref, verified=verified,
                           max_marker_to_centroid_m=_r(max(errors.values())) if errors else None))
        z_low = bounds[index] + (SLAB_M if index else 0.)
        z_high = bounds[index+1] - (SLAB_M if index < len(floors)-1 else 0.)
        for facade in facades:
            base = dict(facade_ref=facade['reference'], floor_ref=floor_ref, axis=facade['axis'],
                        sign=facade['sign'], plane=_r(facade['plane']))
            if not verified:
                zones.append(dict(base, kind='separation', between=[m[0] for m in markers],
                                  label='disposition des logements non vérifiée',
                                  tangent=[_r(v) for v in facade['tangent']], z=[_r(z_low), _r(z_high)]))
                continue
            runs = _nearest_runs(markers, facade)
            for i, (ref, a, b) in enumerate(runs):
                a2 = a + (SEPARATION_M if i else 0.)
                b2 = b - (SEPARATION_M if i < len(runs)-1 else 0.)
                if b2 > a2:
                    zones.append(dict(base, kind='apartment', apartment_ref=ref, basis='presumed_sector_nearest_marker',
                                      tangent=[_r(a2), _r(b2)], z=[_r(z_low), _r(z_high)]))
                if i:
                    zones.append(dict(base, kind='separation', between=[runs[i-1][0], ref],
                                      label='limite entre deux logements (mur mitoyen)',
                                      tangent=[_r(a-SEPARATION_M), _r(a+SEPARATION_M)], z=[_r(z_low), _r(z_high)]))
        if index:
            for facade in facades:
                zones.append(dict(facade_ref=facade['reference'], floor_ref=floor_ref, axis=facade['axis'],
                                  sign=facade['sign'], plane=_r(facade['plane']), kind='separation',
                                  between=[floors[index-1], floor_ref], label='nez de dalle entre deux étages',
                                  tangent=[_r(v) for v in facade['tangent']],
                                  z=[_r(bounds[index]-SLAB_M), _r(bounds[index]+SLAB_M)]))
    top = high[2]
    for facade in facades:
        if top > wall_top + .05:
            zones.append(dict(facade_ref=facade['reference'], floor_ref=None, axis=facade['axis'],
                              sign=facade['sign'], plane=_r(facade['plane']), kind='common',
                              label='acrotère / toiture (partie commune)',
                              tangent=[_r(v) for v in facade['tangent']], z=[_r(wall_top), _r(top)]))
        for part in geometry:
            if not part.name.startswith('Details_'):
                continue
            t, axis = 1-facade['axis'], facade['axis']
            width = part.high[t]-part.low[t]
            touches = part.low[axis]-.5 <= facade['plane'] <= part.high[axis]+.5
            if (width <= ELEMENT_MAX_WIDTH_M and touches and part.low[2] <= wall_bottom+.1 and
                    part.high[2] <= bounds[1] and facade['tangent'][0] < part.low[t] < part.high[t] < facade['tangent'][1]):
                zones.append(dict(facade_ref=facade['reference'], floor_ref=floors[0], axis=axis,
                                  sign=facade['sign'], plane=_r(facade['plane']), kind='common',
                                  label='élément de rez-de-chaussée non rattaché à un logement (entrée probable)',
                                  tangent=[_r(part.low[t]), _r(part.high[t])], z=[_r(part.low[2]), _r(part.high[2])]))
    for number, zone in enumerate(zones, 1):
        zone['id'] = f'{building_ref}-Z{number:03d}'
        zone['building_ref'] = building_ref
    return dict(building_ref=building_ref, zones=zones, layout=layout, facades=[
        dict(reference=f['reference'], axis=f['axis'], sign=f['sign'], plane=_r(f['plane']),
             tangent=[_r(v) for v in f['tangent']], z=[_r(v) for v in f['z']]) for f in facades],
        floor_bounds=[_r(b) for b in bounds], slab_m=SLAB_M, separation_m=SEPARATION_M)


def _layout_errors(markers, footprint, step=.1):
    (x0, x1), (y0, y1) = footprint
    sums = {ref: [0., 0., 0] for ref, _ in markers}
    nx, ny = max(1, int((x1-x0)/step)), max(1, int((y1-y0)/step))
    for i in range(nx):
        x = x0 + (i+.5)*(x1-x0)/nx
        for j in range(ny):
            y = y0 + (j+.5)*(y1-y0)/ny
            ref = min(markers, key=lambda m: (m[1][0]-x)**2 + (m[1][1]-y)**2)[0]
            s = sums[ref]; s[0] += x; s[1] += y; s[2] += 1
    positions = dict(markers)
    return {ref: (math.dist((s[0]/s[2], s[1]/s[2]), positions[ref]) if s[2] else math.inf)
            for ref, s in sums.items()}


def _nearest_runs(markers, facade, step=.01):
    """Intervals of the facade line where each marker is the nearest one."""
    axis, t = facade['axis'], 1-facade['axis']
    a, b = facade['tangent']
    count = max(1, int(round((b-a)/step)))
    runs = []
    for i in range(count+1):
        value = a + (b-a)*i/count
        point = [0., 0.]
        point[axis], point[t] = facade['plane'], value
        ref = min(markers, key=lambda m: (m[1][0]-point[0])**2 + (m[1][1]-point[1])**2)[0]
        if runs and runs[-1][0] == ref:
            runs[-1][2] = value
        else:
            if runs:
                middle = (runs[-1][2]+value)/2
                runs[-1][2] = middle
                value_start = middle
            else:
                value_start = a
            runs.append([ref, value_start, value])
    runs[-1][2] = b
    return [tuple(run) for run in runs]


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


# --- revisit scope -----------------------------------------------------------

FACADE_TOLERANCE_M = .6


def distance_to_boxes(point, boxes):
    """Distance from a point to the nearest axis-aligned box (0 inside)."""
    best = math.inf
    for box in boxes:
        d = math.sqrt(sum(max(box.low[i]-point[i], 0., point[i]-box.high[i])**2 for i in range(3)))
        best = min(best, d)
    return best


def revisit_scope_refusal(target, facade_boxes, zones=None, selected=()):
    """Why a YOLO candidate must not be revisited, or None.

    A revisit flies the drone to the candidate. A candidate that is not on a
    wall (depth projected into the air or the ground) produced street views
    in run 150450 (29 Nov). In a unit mission the candidate must also lie on
    a selected unit's sector, otherwise the revisit photographs a neighbour.
    """
    if not isinstance(target, (list, tuple)) or len(target) != 3 or not all(math.isfinite(v) for v in target):
        return 'position du candidat invalide'
    distance = distance_to_boxes(target, facade_boxes)
    if distance > FACADE_TOLERANCE_M:
        return f'candidat hors façade ({distance:.1f} m du mur le plus proche) : position non localisée'
    if selected:
        zone = locate_point(target, zones or [])
        if zone is None or zone['kind'] != 'apartment' or zone.get('apartment_ref') not in selected:
            label = zone.get('apartment_ref') or zone.get('label') if zone else 'aucun secteur'
            return f'candidat hors du secteur ciblé ({label})'
    return None
