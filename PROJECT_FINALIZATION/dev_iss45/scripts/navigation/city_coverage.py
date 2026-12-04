"""Survey real named GLB building volumes; retain explicit facade identities.

Only observable, collision-free facade views inside the configured fence are
planned. Inaccessible faces are listed, not silently counted as inspected.
"""
import math
import json
import re
from pathlib import Path
from safety.config import ROOT
from safety.obstacles import glb_boxes, ObstacleMap, Box
from safety.validation import validate_waypoint
from safety.collisions import navigation_boxes


def environment_asset(config):
    captured = Path(config['_path']).parent/'environment.glb'
    return captured if captured.exists() else ROOT/'gazebo_simulation/worlds'/config['environment']['glb']


def scene_buildings(config, boxes):
    """Use verified Résidia identities and the exported geometry, not city coordinates."""
    mission = config['mission']
    if mission.get('building_geometry') != 'residia':
        pattern = mission.get('building_name_pattern', r'^Building(?:\.\d+)?$')
        return [(b,b.name,{}) for b in boxes if re.fullmatch(pattern,b.name)]
    snapshot = Path(config['_path']).parent/'environment.metadata.json'
    path = snapshot if snapshot.exists() else ROOT/'gazebo_simulation/worlds'/config['environment']['metadata']
    metadata = json.loads(path.read_text())
    if metadata['residia']['status'] != 'mapped_and_landmarks_verified':
        raise ValueError('Building coverage requires verified Résidia references')
    selected = mission.get('building_ids')
    known = {b['source_building_id'] for b in metadata['residia']['buildings']}
    if selected and not set(selected) <= known:
        raise ValueError('Unknown source building in mission.building_ids')
    result = []
    for b in metadata['residia']['buildings']:
        source_id = b['source_building_id']
        if selected and source_id not in selected:
            continue
        geometry = [p for p in boxes if p.name == f'Details_{source_id}' or
                    p.name.startswith((f'Facade_{source_id}_',f'Doublage_{source_id}_'))]
        if not geometry:
            raise ValueError(f'No exported geometry for {source_id}')
        union = Box(tuple(min(p.low[i] for p in geometry) for i in range(3)),
                    tuple(max(p.high[i] for p in geometry) for i in range(3)),source_id)
        facades = {}
        for facade in metadata['residia']['facades']:
            if facade['building_reference'] != b['reference']:
                continue
            surfaces = [p for p in geometry if p.name == facade['geometry_node']]
            low = [min(p.low[i] for p in surfaces) for i in range(3)]
            high = [max(p.high[i] for p in surfaces) for i in range(3)]
            axis = min((0,1), key=lambda i: high[i]-low[i])
            sign = 1 if low[axis]+high[axis] > union.low[axis]+union.high[axis] else -1
            facades[(axis,sign)] = facade['reference']
        result.append((union,b['reference'],facades))
    return result


def building_inspection_plan(config, boxes=None):
    if boxes is None:
        boxes = glb_boxes(environment_asset(config), config['map_pose'], config['world_to_odom'])
    physical = navigation_boxes(config,environment_asset(config)) if config.get('physics',{}).get('collision_mode')=='static_boxes' else boxes
    obstacles = ObstacleMap(config, physical).planning_map(config['navigation'].get('obstacle_tracking_margin',.3))
    buildings = sorted(scene_buildings(config,boxes), key=lambda item:item[0].name)
    if not buildings:
        raise ValueError('No identifiable buildings in GLB; refusing empty coverage')
    nav, mission = config['navigation'], config['mission']
    full = mission.get('coverage_scope') == 'all_exterior'
    if full and mission.get('building_geometry') != 'residia':
        raise ValueError('all_exterior requires verified Résidia building/floor metadata')
    data = None
    if mission.get('building_geometry') == 'residia':
        from exterior_coverage import inventory, floor_grid
        data = inventory(config)
    selected_apartments = set(mission.get('apartment_refs') or [])
    if selected_apartments:
        known = {a['reference'] for a in data['residia']['apartments']}
        if not selected_apartments <= known:
            raise ValueError('Unknown apartment reference in mission.apartment_refs')
    minimum = nav['min_wall_distance']
    nominal = nav['inspection_distance']
    maximum = nav.get('max_wall_distance',5.)
    distances = sorted({nominal, maximum, *[minimum+.1*i for i in range(math.ceil((maximum-minimum)*10)+1)]},
                       key=lambda d:(abs(d-nominal),d))
    groups, unavailable = [], []
    surfaces = {}
    if selected_apartments:
        import apartment_surfaces
        source_ids = {b['reference']: b['source_building_id'] for b in data['residia']['buildings']}
        for _, reference, _ in buildings:
            surfaces[reference] = apartment_surfaces.building_surfaces(
                data, reference, apartment_surfaces.geometry_for(boxes, source_ids[reference]))
    for number, (box, reference, facade_references) in enumerate(buildings,1):
        building_id = reference if facade_references else f'BUILDING_{number:03d}'
        items = []
        if selected_apartments:
            # Only the selected units' own exterior cells, never the whole floor.
            for facade_id, axis, sign in (('front',1,-1),('right',0,1),('back',1,1),('left',0,-1)):
                facade_ref = facade_references.get((axis,sign),facade_id)
                views, missing = apartment_views(config, obstacles, box, building_id, facade_ref, axis, sign,
                                                 surfaces[reference], selected_apartments, distances)
                items.extend(views)
                unavailable.extend(missing)
            if items:
                groups.append(items)
            continue
        # Ordered outward normals. Tangent samples inspect both halves of a face.
        for facade_id, axis, sign in (('front',1,-1),('right',0,1),('back',1,1),('left',0,-1)):
            if mission.get('facade_ids') and facade_id not in mission['facade_ids']:
                continue
            face = []
            grid = (floor_grid(config,data,building_id,box,axis) if full else
                    [(f,z,None,[],z+.50078) for f in mission.get('facade_samples',[.3,.7])
                     for z in mission.get('inspection_altitudes',[mission['alt_min']])])
            for fraction, altitude, floor_ref, apartment_refs, target_height in grid:
                if selected_apartments:
                    matched = sorted(selected_apartments.intersection(apartment_refs))
                    if not matched:
                        continue
                tangent = 1-axis
                target = [(a+b)/2 for a,b in zip(box.low,box.high)]
                target[axis] = box.high[axis] if sign > 0 else box.low[axis]
                target[tangent] = box.low[tangent]+fraction*(box.high[tangent]-box.low[tangent])
                target[2] = target_height
                accepted = None
                if target[2] < box.high[2]-.2:
                    for lateral in (0.,-1.,1.,-2.,2.,-3.,3.,-4.,4.):
                        for distance in distances:
                            if not minimum <= distance <= maximum:
                                continue
                            if full:
                                camera = config.get('rendering',{}).get('camera',{})
                                half_vertical = (distance+.25)*math.tan(camera.get('horizontal_fov',math.radians(75))/2)*camera.get('height',720)/camera.get('width',1280)
                                if abs(target_height-altitude-.50078) > .9*half_vertical:
                                    continue
                            goal = list(target)
                            goal[axis] += sign*(distance+.13233+.25)
                            goal[tangent] += lateral
                            goal[2] = altitude
                            result = validate_waypoint(*goal,config,obstacles,target=target,allow_correction=False)
                            if result.point is not None:
                                yaw = math.atan2(target[1]-goal[1],target[0]-goal[0])
                                accepted = dict(x=goal[0],y=goal[1],z=goal[2],yaw=yaw,
                                    target_x=target[0],target_y=target[1],target_z=target[2],
                                    building_id=building_id,building_name=box.name,
                                    facade_id=facade_references.get((axis,sign),facade_id),
                                    camera_distance=math.dist(goal[:2],target[:2])-.13233, sample=fraction,
                                    view_type='normal' if lateral == 0 else 'oblique')
                                if full:
                                    accepted.update(floor_ref=floor_ref, apartment_candidates=apartment_refs,
                                                    apartment_association='to_confirm', exterior_only=True)
                                    if selected_apartments:
                                        accepted['selected_apartment_refs'] = matched
                                break
                        if accepted:
                            break
                if accepted:
                    face.append(accepted)
                else:
                    unavailable.append(dict(building_id=building_id,
                        facade_id=facade_references.get((axis,sign),facade_id), floor_ref=floor_ref,
                        sample=fraction, reason='no_safe_visible_view_inside_geofence'))
            items.extend(face)
        if not items and not full:
            raise ValueError(f'{building_id}: no accessible facade; cannot declare a complete building tour')
        if items:
            groups.append(items)
    # Keep each building together; choose the next building and face by travel.
    ordered, position = [], tuple(mission['takeoff'])
    while groups:
        group = min(groups,key=lambda g:min(math.dist(position,(w['x'],w['y'],w['z'])) for w in g))
        groups.remove(group)
        if full:
            # Finish one facade in ascending floor order before changing face.
            faces = {}
            for item in group:
                faces.setdefault(item['facade_id'],[]).append(item)
            group = []
            while faces:
                key = min(faces,key=lambda k:math.dist(position,tuple(faces[k][0][a] for a in ('x','y','z'))))
                face = faces.pop(key)
                for item in face:
                    ordered.append(dict(item,waypoint_id=f'WP_{len(ordered)+1:04d}'))
                position = tuple(face[-1][a] for a in ('x','y','z'))
            continue
        while group:
            item = min(group,key=lambda w:math.dist(position,(w['x'],w['y'],w['z'])))
            group.remove(item)
            ordered.append(dict(item, waypoint_id=f'WP_{len(ordered)+1:04d}'))
            position = (item['x'],item['y'],item['z'])
    point_limit = mission.get('app_point_limit')
    if point_limit is not None:
        if type(point_limit) is not int or point_limit < 1:
            raise ValueError('mission.app_point_limit must be a positive integer')
        mission_plan_limit = dict(limit=point_limit, points_before_limit=len(ordered),
                                  points_in_short_mission=min(point_limit,len(ordered)))
        ordered = ordered[:point_limit]
    else:
        mission_plan_limit = None
    result = dict(waypoints=ordered, buildings_planned=len({w['building_id'] for w in ordered}),
                facades_planned=len({(w['building_id'],w['facade_id']) for w in ordered}),
                unavailable_views=unavailable)
    if surfaces:
        import apartment_surfaces
        zones = [z for s in surfaces.values() for z in s['zones']]
        result.update(apartment_surfaces=dict(policy=apartment_surfaces.__doc__.strip(),
            camera=apartment_surfaces.camera_model(config), zones=zones,
            layout={ref: s['layout'] for ref, s in surfaces.items()},
            facades={ref: s['facades'] for ref, s in surfaces.items()}),
            apartment_targets=apartment_targets(ordered, unavailable, zones, selected_apartments))
    if data is not None:
        source = data['residia']
        result.update(inventory_counts=dict(buildings=len(source['buildings']),facades=len(source['facades']),
            floors=len(source['floors']),apartments=len(source['apartments'])),
            apartment_inventory=[{k:a[k] for k in ('reference','building_reference','floor_reference')}
                                 for a in source['apartments']],
            coverage_scope=mission.get('coverage_scope','selected_exterior'))
    if mission_plan_limit:
        result['app_validation_limit'] = mission_plan_limit
    if not ordered:
        raise ValueError(f'No usable inspection view: {len(unavailable)} unavailable exterior zones')
    return result


def apartment_views(config, obstacles, box, building_id, facade_ref, axis, sign, surfaces, selected, distances):
    """Normal views tiling each selected unit's presumed sector on one facade.

    The sector is a presumption (see apartment_surfaces): the source gives no
    partition. Tiles reach the sector edges so that the whole sector is in
    frame; the closest distance whose image spans the floor band is
    preferred, otherwise the safe distance that frames most of it. Overlap that cannot be avoided (ground floor: the geofence
    keeps the camera above the slab) is declared, never hidden.
    """
    import apartment_surfaces as surf
    nav, minimum, maximum = config['navigation'], config['navigation']['min_wall_distance'], config['navigation'].get('max_wall_distance',5.)
    camera = surf.camera_model(config)
    tan_h = math.tan(camera['horizontal_fov']/2)
    tan_v = tan_h*camera['height']/camera['width']
    facade = next((f for f in surfaces['facades'] if f['reference'] == facade_ref), None)
    if facade is None:
        return [], []
    zones = surfaces['zones']
    cells = sorted((z for z in zones if z['kind'] == 'apartment' and z['facade_ref'] == facade_ref
                    and z['apartment_ref'] in selected), key=lambda z: (z['z'][0], z['tangent'][0]))
    floor_min = max(config['geofence']['min_z']+config['geofence']['safety_margin']+nav.get('tracking_margin',0.),
                    config['ground_z']+nav['ground_clearance'])
    tangent = 1-axis
    face = box.high[axis] if sign > 0 else box.low[axis]
    gap = abs(face-facade['plane'])
    views, missing = [], []
    for cell in cells:
        center_z = (cell['z'][0]+cell['z'][1])/2
        camera_z = max(floor_min+.05+surf.SENSOR_OFFSET[2], center_z)
        altitude = camera_z-surf.SENSOR_OFFSET[2]
        t0, t1 = cell['tangent']
        accepted = None
        # Prefer the closest distance whose image spans the unit's whole floor
        # band (complete sector), then fall back to the closest usable one.
        usable_distances = sorted(d for d in distances if minimum <= d <= maximum)
        spans = [d for d in usable_distances
                 if camera_z-(d+.25+gap)*tan_v <= cell['z'][0] and camera_z+(d+.25+gap)*tan_v >= cell['z'][1]]
        # Fallback when no safe distance frames the whole band: the one that
        # frames the MOST of it (farthest safe distance; the camera has no
        # gimbal and the geofence keeps it above the slab). The former
        # closest-first fallback left Saada ground floors at 56-57 % of their
        # height (24 facades, 30 Nov 2026) although farther safe views existed.
        for distance in spans+[d for d in sorted(usable_distances, reverse=True) if d not in spans]:
            wall = distance+.25+gap
            half_h, half_v = wall*tan_h, wall*tan_v
            if camera_z-.9*half_v > center_z:
                continue   # the unit's mid-height would be out of frame
            # Tiles reach the sector edges: the whole presumed sector is in
            # frame; pose error only adds a sliver of the neighbouring strip.
            if t1-t0 >= 2*half_h:
                count = max(1, math.ceil((t1-t0)/(2*half_h)))
                first, last = t0+half_h, t1-half_h
                centers = [(first+last)/2] if count == 1 else [first+(last-first)*i/(count-1) for i in range(count)]
            else:
                centers = [(t0+t1)/2]
            tiles = []
            for center in centers:
                target = [(a+b)/2 for a, b in zip(box.low, box.high)]
                target[axis] = face
                target[tangent] = center
                target[2] = min(max(center_z, cell['z'][0]), cell['z'][1])
                goal = list(target)
                goal[axis] += sign*(distance+.13233+.25)
                goal[2] = altitude
                check = validate_waypoint(*goal,config,obstacles,target=target,allow_correction=False)
                if check.point is None:
                    break
                yaw = math.atan2(target[1]-goal[1],target[0]-goal[0])
                lens = (goal[0]+surf.SENSOR_OFFSET[0]*math.cos(yaw), goal[1]+surf.SENSOR_OFFSET[0]*math.sin(yaw), camera_z)
                footprint = surf.footprint_level(lens, yaw, facade, camera)
                planned = surf.classify(footprint, zones, facade_ref, cell['apartment_ref'])
                candidates = [cell['apartment_ref']] + sorted(k for k in planned['shares']
                    if k not in (cell['apartment_ref'],'separation','common','outside'))
                tiles.append(dict(x=goal[0],y=goal[1],z=goal[2],yaw=yaw,
                    target_x=target[0],target_y=target[1],target_z=target[2],
                    building_id=building_id,building_name=box.name,facade_id=facade_ref,
                    camera_distance=math.dist(goal[:2],target[:2])-.13233,
                    sample=(center-box.low[tangent])/(box.high[tangent]-box.low[tangent]),
                    view_type='normal',floor_ref=cell['floor_ref'],exterior_only=True,
                    apartment_candidates=candidates,selected_apartment_refs=[cell['apartment_ref']],
                    target_apartment_ref=cell['apartment_ref'],apartment_surface_id=cell['id'],
                    apartment_association=planned['association'] if planned['association'] in ('exclusive','primary') else 'to_confirm',
                    planned_footprint=footprint,planned_shares=planned['shares']))
            if len(tiles) == len(centers):
                accepted = tiles
                break
        if accepted:
            views.extend(accepted)
        else:
            missing.append(dict(building_id=building_id,facade_id=facade_ref,floor_ref=cell['floor_ref'],
                apartment_ref=cell['apartment_ref'],apartment_surface_id=cell['id'],sample=None,
                reason='no_safe_view_of_apartment_surface_inside_geofence'))
    return views, missing


def apartment_targets(waypoints, unavailable, zones, selected):
    """Per selected unit: its cells, the planned views and what they cover."""
    result = []
    for ref in sorted(selected):
        cells = [z for z in zones if z['kind'] == 'apartment' and z.get('apartment_ref') == ref]
        rows = []
        for cell in cells:
            views = [w for w in waypoints if w.get('apartment_surface_id') == cell['id']]
            covered_t = _union_length([w['planned_footprint']['tangent'] for w in views], cell['tangent'])
            covered_z = _union_length([w['planned_footprint']['z'] for w in views], cell['z'])
            rows.append(dict(surface_id=cell['id'],facade_ref=cell['facade_ref'],floor_ref=cell['floor_ref'],
                tangent=cell['tangent'],z=cell['z'],waypoints=[w['waypoint_id'] for w in views],
                horizontal_coverage=round(covered_t/(cell['tangent'][1]-cell['tangent'][0]),3),
                vertical_coverage=round(covered_z/(cell['z'][1]-cell['z'][0]),3),
                planned_associations=sorted({w['apartment_association'] for w in views}),
                unavailable=any(u.get('apartment_surface_id') == cell['id'] for u in unavailable)))
        result.append(dict(reference=ref,surfaces=rows,facades=sorted({r['facade_ref'] for r in rows}),
            points=sum(len(r['waypoints']) for r in rows)))
    return result


def _union_length(intervals, bounds):
    pieces = sorted((max(a,bounds[0]),min(b,bounds[1])) for a,b in intervals if min(b,bounds[1]) > max(a,bounds[0]))
    total, end = 0., -math.inf
    for a, b in pieces:
        if b <= end:
            continue
        total += b-max(a,end)
        end = b
    return total
