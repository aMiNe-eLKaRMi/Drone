"""Exterior facade/floor coverage; apartment markers are never window ownership."""
import json
import math
from pathlib import Path
from safety.config import ROOT


def inventory(config):
    snapshot = Path(config['_path']).parent/'environment.metadata.json'
    path = snapshot if snapshot.exists() else ROOT/'gazebo_simulation/worlds'/config['environment']['metadata']
    data = json.loads(path.read_text())
    if data['asset_sha256'] != config.get('environment', {}).get('asset_sha256', data['asset_sha256']):
        raise ValueError('Coverage metadata/GLB hash mismatch')
    if data['residia']['status'] != 'mapped_and_landmarks_verified':
        raise ValueError('Exterior coverage requires verified Résidia source')
    return data


def floor_grid(config, data, building_ref, box, axis):
    camera = config.get('rendering', {}).get('camera', {})
    hfov = camera.get('horizontal_fov', math.radians(75))
    # Use the minimum permitted distance so alternative close views cannot
    # silently leave gaps that nominal-distance spacing would miss.
    distance = config['navigation']['min_wall_distance']
    footprint = 2*distance*math.tan(hfov/2)
    count = max(1, math.ceil((box.high[1-axis]-box.low[1-axis])/(footprint*.7)))
    fractions = [(i+.5)/count for i in range(count)]
    floor_min = max(config['geofence']['min_z']+config['geofence']['safety_margin']+
                    config['navigation'].get('tracking_margin',0.),
                    config['ground_z']+config['navigation']['ground_clearance'])
    result = []
    levels = sorted((f for f in data['residia']['floors'] if f['building_reference']==building_ref),
                    key=lambda f:f['floor'])
    for index, floor in enumerate(levels):
        apartments = [a for a in data['residia']['apartments'] if a['floor_reference']==floor['reference']]
        height = sum(a['position_odom_m'][2] for a in apartments)/len(apartments)
        altitude = max(floor_min+.05, height-.50078)
        refs = [a['reference'] for a in apartments]
        for fraction in fractions if index%2==0 else reversed(fractions):
            result.append((fraction, altitude, floor['reference'], refs, height))
    return result


def summarize(plan, visited=(), photographed=(), failures=()):
    visited, photographed = set(visited), set(photographed)
    failed = {f['waypoint']:f.get('reason','failed') for f in failures}
    zones = {}
    for item in [*plan.get('waypoints',[]), *plan.get('unavailable_views',[])]:
        key = (item['building_id'],item['facade_id'],item.get('floor_ref'))
        zone = zones.setdefault(key,dict(building_ref=key[0],facade_ref=key[1],floor_ref=key[2],
            planned=0,visited=0,photographed=0,inaccessible=0,failed=0,reasons=[]))
        wid = item.get('waypoint_id')
        if wid:
            zone['planned'] += 1
            zone['visited'] += wid in visited
            zone['photographed'] += wid in photographed
            zone['failed'] += wid in failed
            if wid in failed:
                zone['reasons'].append(failed[wid])
        else:
            zone['inaccessible'] += 1
            zone['reasons'].append(item.get('reason','no_safe_view'))
    apartments = []
    targets = {t['reference']: t for t in plan.get('apartment_targets', [])}
    for apt in plan.get('apartment_inventory',[]):
        if apt['reference'] in targets:
            # Selected unit: its own verified cells, photographed or not.
            rows = targets[apt['reference']]['surfaces']
            done = [r for r in rows if r['waypoints'] and set(r['waypoints']) <= photographed]
            # Complete only when every sector is photographed AND fully in
            # frame (ground floor: the geofence leaves its lower part unseen).
            full = all(r['horizontal_coverage'] >= .99 and r['vertical_coverage'] >= .99 for r in rows)
            apartments.append(dict(reference=apt['reference'], floor_ref=apt['floor_reference'], exterior_only=True,
                coverage=('presumed_sector_complete' if rows and len(done) == len(rows) and full else
                          'presumed_sector_incomplete' if rows and len(done) == len(rows) else
                          'partial' if any(set(r['waypoints']) & photographed for r in rows) else 'not_photographed'),
                surfaces=[dict(surface_id=r['surface_id'], facade_ref=r['facade_ref'],
                               photographed=bool(r['waypoints']) and set(r['waypoints']) <= photographed,
                               horizontal_coverage=r['horizontal_coverage'], vertical_coverage=r['vertical_coverage'])
                          for r in rows],
                reason='Secteur présumé (repère le plus proche) : la source ne fournit ni cloisons ni lien fenêtres-logement'))
            continue
        related = [z for z in zones.values() if z['building_ref']==apt['building_reference'] and
                   z['floor_ref']==apt['floor_reference']]
        apartments.append(dict(reference=apt['reference'],floor_ref=apt['floor_reference'],
            exterior_only=True, coverage='to_confirm',
            facade_floor_photographed=any(z['photographed'] for z in related),
            reason='Apartment marker does not establish an exterior opening or window association'))
    progress=building_progress(plan,visited,photographed)
    return dict(zones=list(zones.values()),apartments=apartments,**progress,
                planned=len(plan.get('waypoints',[])),visited=len(visited),photographed=len(photographed),
                inaccessible=len(plan.get('unavailable_views',[])),
                apartment_coverage_to_confirm=len(apartments))


def building_progress(plan,visited=(),photographed=()):
    """Building completion uses the campaign inventory, never a sortie subset."""
    def key(view):
        return view.get('coverage_key') or json.dumps([view['building_id'],view['facade_id'],
            view.get('floor_ref'),round(view.get('sample',0.),8)],separators=(',',':'))
    views={view['waypoint_id']:view for view in plan.get('waypoints',[])}
    total=plan.get('sortie',{}).get('total_keys')
    complete_inventory=bool(total) or (plan.get('coverage_scope')=='all_exterior' and not plan.get('sortie'))
    total=total or [key(view) for view in views.values()]
    completed=set(plan.get('campaign_completed_keys',[]))|{key(views[wid]) for wid in photographed if wid in views}
    seen=completed|{key(views[wid]) for wid in visited if wid in views}
    by_building={b['reference']:set() for b in plan.get('building_inventory',[])}
    for item in total:
        by_building.setdefault(json.loads(item)[0],set()).add(item)
    unavailable={v['building_id'] for v in plan.get('campaign_unavailable_views',plan.get('unavailable_views',[]))}
    result=[]
    for reference,keys in sorted(by_building.items()):
        complete=complete_inventory and bool(keys) and keys<=completed and reference not in unavailable
        result.append(dict(reference=reference,coverage='complete' if complete else
            ('partial' if keys&seen else 'not_visited'),photographed=len(keys&completed),
            visited=bool(keys&seen),expected_points=len(keys),
            scope='campaign_exterior_inventory; apartment ownership remains to_confirm'))
    by_facade={}
    for item in total:
        building,facade,_,_=json.loads(item)
        by_facade.setdefault((building,facade),set()).add(item)
    facades=[]
    unavailable_facades={(v['building_id'],v['facade_id']) for v in plan.get('campaign_unavailable_views',plan.get('unavailable_views',[]))}
    for identity in unavailable_facades:
        by_facade.setdefault(identity,set())
    for (building,facade),keys in sorted(by_facade.items()):
        complete=complete_inventory and bool(keys) and keys<=completed and (building,facade) not in unavailable_facades
        facades.append(dict(building_ref=building,reference=facade,
            coverage='complete' if complete else ('partial' if keys&seen else 'not_visited'),
            photographed=len(keys&completed),expected_points=len(keys),inaccessible=(building,facade) in unavailable_facades))
    return dict(facades=facades,facades_complete=sum(f['coverage']=='complete' for f in facades),
        facades_partial=sum(f['coverage']=='partial' for f in facades),
        facades_not_visited=sum(f['coverage']=='not_visited' for f in facades),
        buildings=result,buildings_complete=sum(b['coverage']=='complete' for b in result),
        buildings_visited=sum(b['visited'] for b in result),
        buildings_partial=sum(b['coverage']=='partial' for b in result),
        buildings_not_visited=sum(b['coverage']=='not_visited' for b in result))
