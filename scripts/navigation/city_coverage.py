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
    minimum = nav['min_wall_distance']
    nominal = nav['inspection_distance']
    maximum = nav.get('max_wall_distance',5.)
    distances = sorted({nominal, maximum, *[minimum+.1*i for i in range(math.ceil((maximum-minimum)*10)+1)]},
                       key=lambda d:(abs(d-nominal),d))
    groups, unavailable = [], []
    for number, (box, reference, facade_references) in enumerate(buildings,1):
        building_id = reference if facade_references else f'BUILDING_{number:03d}'
        items = []
        # Ordered outward normals. Tangent samples inspect both halves of a face.
        for facade_id, axis, sign in (('front',1,-1),('right',0,1),('back',1,1),('left',0,-1)):
            if mission.get('facade_ids') and facade_id not in mission['facade_ids']:
                continue
            face = []
            grid = (floor_grid(config,data,building_id,box,axis) if full else
                    [(f,z,None,[],z+.50078) for f in mission.get('facade_samples',[.3,.7])
                     for z in mission.get('inspection_altitudes',[mission['alt_min']])])
            for fraction, altitude, floor_ref, apartment_refs, target_height in grid:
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
    result = dict(waypoints=ordered, buildings_planned=len(buildings),
                facades_planned=len({(w['building_id'],w['facade_id']) for w in ordered}),
                unavailable_views=unavailable)
    if data is not None:
        source = data['residia']
        result.update(inventory_counts=dict(buildings=len(source['buildings']),facades=len(source['facades']),
            floors=len(source['floors']),apartments=len(source['apartments'])),
            apartment_inventory=[{k:a[k] for k in ('reference','building_reference','floor_reference')}
                                 for a in source['apartments']],
            coverage_scope=mission.get('coverage_scope','selected_exterior'))
    if not ordered:
        raise ValueError(f'No usable inspection view: {len(unavailable)} unavailable exterior zones')
    return result
