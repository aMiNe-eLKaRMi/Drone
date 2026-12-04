#!/usr/bin/env python3
"""Check the entire configured city tour before arming; no ROS dependency."""
import argparse
import copy
import json
import math
import os
from pathlib import Path
import re
import time
from city_coverage import building_inspection_plan, environment_asset
from safety.config import load_config
from safety.obstacles import glb_boxes,ObstacleMap
from safety.collisions import navigation_boxes
from safety.trajectory import (route, via_checked_history,
                               obstacle_tracking_margin, return_route as plan_return_route)

MAX_RETRY_SEARCH_NODES = 200_000
MAX_RETRY_SEARCH_TIMEOUT_S = 45.0
# The previous 15 s allowance per photo materially overpredicted the active
# Saada route: 52 capture starts had a 6.05 s median interval while the
# collision-checked path distance is already budgeted separately below.
# Keep 9 s for stabilization/capture/detection and timing variance; the live
# battery reserve and flight watchdog remain the authoritative return gates.
CAPTURE_CYCLE_ALLOWANCE_S = 9.0


def estimate_sortie_flight_s(report, plan, speed):
    """Estimate a checked sortie without counting transit twice as photo time."""
    speed = float(speed)
    if not math.isfinite(speed) or speed <= 0:
        raise ValueError('Inspection speed must be positive and finite')
    travel = sum(math.dist(a, b) for route_report in report['routes']
                 for a, b in zip([route_report['start'], *route_report['points']],
                                 route_report['points']))
    home_distance = sortie_home_distance(report, plan)
    return (45.0 + travel / speed + CAPTURE_CYCLE_ALLOWANCE_S *
            len(plan.get('waypoints', [])) + home_distance / speed)


def sortie_home_distance(report, plan):
    """Length of the collision-checked route from the last point back to H."""
    last = (report['routes'][-1]['points'][-1] if report['routes'] and
            report['routes'][-1]['points'] else plan.get('waypoints', [{}])[-1])
    if isinstance(last, dict):
        last = tuple(last[k] for k in ('x', 'y', 'z'))
    home_route = report.get('return_route') or []
    return sum(math.dist(a, b) for a, b in zip([last, *home_route], home_route))


def longest_prefix_within_budget(report, plan, speed, budget):
    """Number of leading checked routes whose estimate fits the budget."""
    home = tuple(report['routes'][0]['start']) if report['routes'] else None
    elapsed, best = 45.0, 0
    for index, item in enumerate(report['routes'], 1):
        seq = [item['start'], *item['points']]
        elapsed += sum(math.dist(a, b) for a, b in zip(seq, seq[1:]))/speed + CAPTURE_CYCLE_ALLOWANCE_S
        back = 1.3*math.dist(seq[-1], home)/speed
        if elapsed + back <= budget:
            best = index
    return best


def _search_budget_exhausted(reason):
    """True when A* stopped with unexplored work, rather than proving no path."""
    if reason.startswith('search deadline'):
        return True
    match = re.search(r'no route after \d+ nodes \(limit=\d+, frontier=(\d+)\)$', reason)
    return bool(match and int(match.group(1)) > 0)


def route_with_bounded_retry(start, goal, config, obstacles, target=None):
    """Retry a budget-exhausted A* search once with a larger bounded budget.

    A non-empty frontier at the node cap means the search was truncated, not
    that the target is unreachable. Collision, endpoint, and exhausted-frontier
    failures retain their original meaning. Safety checks are unchanged.
    """
    points = route(start, goal, config, obstacles, target)
    first_reason = obstacles.last_search
    if points or not _search_budget_exhausted(first_reason):
        return points, None

    retry_config = copy.deepcopy(config)
    nav = retry_config['navigation']
    initial_timeout = float(nav.get('search_timeout', 2.0))
    initial_nodes = int(nav.get('max_search_nodes', 30_000))
    total_limit = float(nav.get('planning_timeout', 45.0))
    retry_timeout = min(max(initial_timeout * 3.0, MAX_RETRY_SEARCH_TIMEOUT_S), total_limit)
    if retry_timeout <= initial_timeout:
        return points, dict(first_reason=first_reason, retry_timeout_s=0.0,
                            retry_reason='retry_budget_not_greater_than_initial')
    retry_nodes = max(initial_nodes, min(initial_nodes * 8, MAX_RETRY_SEARCH_NODES))
    if first_reason.startswith('no route after') and retry_nodes <= initial_nodes:
        return points, dict(first_reason=first_reason, retry_timeout_s=0.0,
                            retry_max_nodes=retry_nodes,
                            retry_reason='retry_node_budget_not_greater_than_initial')
    nav['search_timeout'] = retry_timeout
    nav['max_search_nodes'] = retry_nodes
    points = route(start, goal, retry_config, obstacles, target)
    retry_reason = obstacles.last_search
    obstacles.last_search = (f'{first_reason}; bounded retry {retry_timeout:.1f}s: '
                             f'{"route found" if points else retry_reason}')
    return points, dict(first_reason=first_reason, retry_timeout_s=retry_timeout,
                        retry_max_nodes=retry_nodes,
                        retry_reason=retry_reason, succeeded=bool(points))


def classify_failed_views(waypoints, failures):
    """Separate proven route failures from searches that stopped at a budget.

    A deadline or a node cap with frontier remaining says only that this
    preflight did not finish the search. Such a target stays pending for a
    later sortie and must not be persisted as physically unavailable.
    """
    by_id = {item['waypoint_id']: item for item in failures}
    unavailable, deferred = [], []
    for waypoint in waypoints:
        failure = by_id.get(waypoint['waypoint_id'])
        if failure is None:
            continue
        item = dict(waypoint, reason=failure['reason'],
                    proposed_waypoint_id=waypoint['waypoint_id'])
        if _search_budget_exhausted(failure['reason']):
            item['disposition'] = 'deferred_search_budget'
            deferred.append(item)
        else:
            unavailable.append(item)
    return unavailable, deferred


def check(config, plan=None, progress=False):
    if config['mission'].get('coverage_mode') != 'buildings':
        return dict(mode='legacy_facade', city_preflight_required=False)
    boxes = glb_boxes(environment_asset(config),config['map_pose'],config['world_to_odom'])
    nominal = ObstacleMap(config,navigation_boxes(config,environment_asset(config)))
    obstacles = nominal.planning_map(config['navigation'].get('obstacle_tracking_margin',.3))
    plan = plan if plan is not None else building_inspection_plan(config,boxes)
    start = tuple(config['mission']['takeoff'])
    spawn = tuple(a+b for a,b in zip(config['spawn_pose'][:3],config['world_to_odom']))
    if not nominal.segment_free(spawn,start,ground_exempt=True):
        raise ValueError('Configured H takeoff/descent corridor obstructed')
    failed, routes, search_retries = [],[],[]
    history = [start]
    if progress:
        print('[INVENTORY] '+json.dumps(plan.get('inventory_counts',{})),flush=True)
    for index,w in enumerate(plan['waypoints'],1):
        waypoint_started = time.monotonic()
        goal = tuple(w[k] for k in ('x','y','z'))
        target = tuple(w[k] for k in ('target_x','target_y','target_z'))
        cached = w.get('validated_route')
        if cached:
            cached = [tuple(point) for point in cached]
        retry = None
        points = (cached if cached and math.dist(cached[-1],goal)<1e-6 and
                  all(obstacles.segment_free(a,b) for a,b in zip([start,*cached],cached)) else
                  None)
        if points is None:
            points, retry = route_with_bounded_retry(start,goal,config,obstacles,target)
            if retry:
                search_retries.append(dict(waypoint_id=w['waypoint_id'], **retry))
        if not points and config['mission'].get('coverage_scope') == 'all_exterior':
            points = via_checked_history(start,goal,history,obstacles)
        if progress:
            elapsed = time.monotonic() - waypoint_started
            if points:
                detail = f'route_valid segments={len(points)}'
            else:
                detail = f'route_rejected reason={obstacles.last_search}'
            retry_detail = ''
            if retry:
                retry_detail = (f' retry_s={retry.get("retry_timeout_s", 0):.1f}'
                                f' retry_nodes={retry.get("retry_max_nodes", 0)}'
                                f' retry_reason={retry.get("retry_reason", "")}'
                                f' retry_succeeded={retry.get("succeeded", False)}')
            print(f'[PREFLIGHT_ROUTE] index={index}/{len(plan["waypoints"])} '
                  f'waypoint={w.get("waypoint_id")} building={w.get("building_id")} '
                  f'facade={w.get("facade_id")} elapsed_s={elapsed:.3f} '
                  f'{detail}{retry_detail}', flush=True)
        if not points:
            failed.append(dict(waypoint_id=w['waypoint_id'],building_id=w['building_id'],
                               facade_id=w['facade_id'],reason=obstacles.last_search))
            continue
        # Do not accept an automatic endpoint correction under the identity
        # of the requested photograph. Its camera footprint belongs there.
        if math.dist(points[-1],goal) > 1e-6:
            failed.append(dict(waypoint_id=w['waypoint_id'],building_id=w['building_id'],
                               facade_id=w['facade_id'],reason='route_changed_inspection_endpoint'))
            continue
        if not all(nominal.segment_free(a,b) for a,b in zip([start,*points],points)):
            raise RuntimeError('Planner returned a segment below nominal obstacle clearance')
        routes.append(dict(waypoint_id=w['waypoint_id'],start=start,points=points))
        w['validated_route'] = points
        history.extend(points)
        start = points[-1]
    home = tuple(config['mission']['takeoff'])
    # The live controller requires a larger obstacle tracking reserve on a
    # return than on inspection legs. Build the cached return with that same
    # conservative map so preflight cannot approve a route the controller
    # would later reject.
    return_margin = obstacle_tracking_margin(config, returning_home=True)
    return_obstacles = nominal.planning_map(return_margin)
    # Same strategy as the live controller: bounded return-budget A* on the
    # return-margin map, then the checked corridor at that margin. The nominal
    # corridor fallback is not accepted before arming (run 140126 flew such a
    # corridor 0.18 m above a roof envelope and landed 63 m from H).
    return_route = plan_return_route(start,home,config,return_obstacles,tuple(history[:-1]),None)
    return_search = dict(return_obstacles.last_return_plan, margin_m=return_margin)
    return_search.pop('points', None)
    if return_route:
        sequence = [start,*return_route]
        # The exact start connector may use nominal clearance (planning_map
        # start escape); every later edge must keep the return reserve.
        checked_map = (nominal.planning_map(config['navigation'].get('obstacle_tracking_margin',.3))
                       if return_search.get('strategy')=='astar_inspection_margin' else return_obstacles)
        if not (nominal.segment_free(sequence[0],sequence[1]) and
                all(checked_map.segment_free(a,b) for a,b in zip(sequence[1:],sequence[2:]))):
            raise RuntimeError('Return planner returned a segment below return clearance')
        return_search['segments'] = len(return_route)
        return_search['length_m'] = round(sum(math.dist(a,b) for a,b in zip(sequence,sequence[1:])),3)
    else:
        statuses = [a.get('status') for a in return_search['attempts']]
        return_search['outcome'] = ('search_interrupted' if any(s in ('deadline','node_cap') for s in statuses)
                                    else 'search_exhausted' if statuses and all(s=='exhausted' for s in statuses)
                                    else 'no_route')
    if return_route:
        return_search['outcome'] = 'route_found'
    if progress:
        print('[PREFLIGHT_RETURN] '+json.dumps(return_search, default=str), flush=True)
    plan['return_route'] = return_route
    return dict(buildings_planned=plan['buildings_planned'],facades_planned=plan['facades_planned'],
        inspection_waypoints_generated=len(plan['waypoints']), validated_routes=len(routes),
        unavailable_views=plan['unavailable_views'],failed=failed,routes=routes,
        search_retries=search_retries,
        inventory_counts=plan.get('inventory_counts',{}), return_route=return_route,
        return_search=return_search,
        collision_volumes=len(nominal.boxes), mode='buildings')


def app_mission_plan(config):
    """Reuse the exact preview routes, translating them with frame alignment.

    AppDrone previews before PX4/Gazebo startup. The live frame alignment is a
    rigid translation; carry the collision-checked route through that same
    translation, then validate every segment again against the aligned map.
    A failed revalidation falls back to normal route search, never to unsafe
    plan acceptance.
    """
    mission=config.get('mission',{})
    mission_id=mission.get('app_mission_id')
    if not mission_id:
        return None
    if not re.fullmatch(r'[0-9a-f-]{36}',mission_id):
        raise ValueError('Invalid AppDrone mission ID in navigation configuration')
    profile=Path(config.get('_path','')).resolve()
    candidates=[]
    if profile.parent.name==mission_id: candidates.append(profile.parent)
    candidates.extend((profile.parent.parent/'app_missions'/mission_id,
                      Path('/home/uas/rosbags/app_missions')/mission_id))
    root=next((candidate for candidate in candidates if (candidate/'plan.json').is_file()),candidates[0])
    plan_path=root/'plan.json'
    source_path=root/'navigation_config.json'
    if not plan_path.is_file() or not source_path.is_file():
        raise ValueError('AppDrone validated plan/configuration snapshot is missing')
    source_config=load_config(source_path)
    plan=json.loads(plan_path.read_text())
    from mission_plan import verify_plan,seal_plan
    verify_plan(plan,source_config)
    for key in ('app_mission_id','app_scope','app_target_references','building_ids','apartment_refs','coverage_scope'):
        if source_config.get('mission',{}).get(key)!=mission.get(key):
            raise ValueError(f'AppDrone target/configuration changed before flight: {key}')
    delta=[float(a)-float(b) for a,b in zip(config['world_to_odom'],source_config['world_to_odom'])]
    for waypoint in plan.get('waypoints',[]):
        for axis,key in enumerate(('x','y','z')):
            waypoint[key]+=delta[axis]
            target_key='target_'+key
            if target_key in waypoint: waypoint[target_key]+=delta[axis]
        if waypoint.get('validated_route'):
            waypoint['validated_route']=[[float(p[i])+delta[i] for i in range(3)] for p in waypoint['validated_route']]
    if plan.get('return_route'):
        plan['return_route']=[[float(p[i])+delta[i] for i in range(3)] for p in plan['return_route']]
    translate_apartment_surfaces(plan,delta)
    return seal_plan(plan,config)


def translate_apartment_surfaces(plan, delta):
    """Move the unit surface table into the run frame with the waypoints.

    Photo poses and anomaly positions are recorded in the aligned run frame;
    zones left in the planning frame would never contain them (seen on
    29 Nov, run 142835: every capture fell outside the walls).
    """
    def shift(item):
        axis=item['axis']
        item['plane']=round(item['plane']+delta[axis],4)
        item['tangent']=[round(v+delta[1-axis],4) for v in item['tangent']]
        item['z']=[round(v+delta[2],4) for v in item['z']]
    surfaces=plan.get('apartment_surfaces')
    if not surfaces:
        return
    for zone in surfaces.get('zones',[]):
        shift(zone)
    for rows in (surfaces.get('facades') or {}).values():
        for facade in rows:
            shift(facade)
    axes={f['reference']:f['axis'] for rows in (surfaces.get('facades') or {}).values() for f in rows}
    for waypoint in plan.get('waypoints',[]):
        footprint=waypoint.get('planned_footprint')
        if footprint and waypoint.get('facade_id') in axes:
            t=1-axes[waypoint['facade_id']]
            footprint['tangent']=[round(v+delta[t],4) for v in footprint['tangent']]
            footprint['z']=[round(v+delta[2],4) for v in footprint['z']]
    for target in plan.get('apartment_targets',[]):
        for row in target.get('surfaces',[]):
            t=1-axes.get(row['facade_ref'],0)
            row['tangent']=[round(v+delta[t],4) for v in row['tangent']]
            row['z']=[round(v+delta[2],4) for v in row['z']]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--plan-output',type=Path)
    args = parser.parse_args()
    config = load_config(args.profile)
    plan = app_mission_plan(config)
    if plan is None and config['mission'].get('coverage_mode') == 'buildings':
        plan = building_inspection_plan(config)
    if (os.environ.get('SAADA_CHECKPOINT') and plan is not None and
            config['environment'].get('id')=='residence_saada' and config['mission'].get('coverage_scope')=='all_exterior'):
        from saada_sorties import choose
        checkpoint_path=Path(os.environ['SAADA_CHECKPOINT'])
        limit=(int(os.environ.get('SORTIE_MAX_POINTS') or '2')
               if os.environ.get('SAADA_TEST_MODE')=='1' else None)
        plan=choose(plan,json.loads(checkpoint_path.read_text()),limit,config)
        print('[CAMPAIGN] total_inventory='+json.dumps(plan.get('campaign_inventory',{}))+
              f' total_points={plan["sortie"]["source_total"]} remaining_before={plan["sortie"]["remaining_before"]} sortie_points={len(plan["waypoints"])}',flush=True)
    if plan is not None and plan.get('sortie') and not plan['waypoints']:
        raise SystemExit('No remaining inspection point in the checkpoint; no arming')
    report = check(config,plan,progress=True)
    if plan is not None and plan.get('sortie'):
        speed=config['navigation'].get('inspection_speed_mps',1.)
        budget=config['navigation'].get('sortie_flight_budget_s',600.)
        while True:
            estimate=estimate_sortie_flight_s(report,plan,speed)
            if estimate<=budget:
                break
            if len(plan['waypoints'])<=1:
                raise SystemExit('Collision-checked next point and return exceed sortie flight budget; no arming')
            # Trim to the longest prefix whose checked legs plus a 1.3x
            # straight-line return fit, then re-check once (the return route
            # from the new last point is searched again, never assumed).
            keep=longest_prefix_within_budget(report,plan,speed,budget)
            ids=[w['waypoint_id'] for w in plan['waypoints']]
            cut=(ids.index(report['routes'][keep-1]['waypoint_id'])+1) if keep else 1
            plan['waypoints']=plan['waypoints'][:max(1,min(cut,len(plan['waypoints'])-1))]
            report=check(config,plan,progress=True)
        # Worst case over the sortie: a battery-ended flight may stop at any
        # selected point, not only the last one.
        home=tuple(config['mission']['takeoff'])
        farthest=max((math.dist(home,tuple(w[k] for k in ('x','y','z'))) for w in plan['waypoints']),default=0.)
        plan['sortie'].update(selected_keys=[w['coverage_key'] for w in plan['waypoints']],
            estimated_flight_s=estimate,flight_budget_s=budget,
            return_reserve_s=max(45.,sortie_home_distance(report,plan)/speed+20.,
                                 1.5*farthest/speed+20.))
        print(f'[CAMPAIGN] validated_sortie_points={len(plan["waypoints"])} estimated_flight_s={estimate:.1f} budget_s={budget}',flush=True)
    if plan is not None and config['mission'].get('coverage_scope') == 'all_exterior':
        # Inaccessible transit is a coverage result, not a reason to discard
        # every safe view. A search timeout is not proof of inaccessibility;
        # preserve it as deferred work while only validated routes can fly.
        failed_ids = {w['waypoint_id'] for w in report['failed']}
        unavailable, deferred = classify_failed_views(plan['waypoints'], report['failed'])
        plan['unavailable_views'].extend(unavailable)
        plan['deferred_views'] = deferred
        for item in plan['unavailable_views']:
            item.pop('waypoint_id',None)
        plan['waypoints'] = [w for w in plan['waypoints'] if w['waypoint_id'] not in failed_ids]
        for i,w in enumerate(plan['waypoints'],1):
            w['proposed_waypoint_id'] = w['waypoint_id']
            w['waypoint_id'] = f'WP_{i:04d}'
        plan['buildings_planned'] = len({w['building_id'] for w in plan['waypoints']})
        plan['facades_planned'] = len({(w['building_id'],w['facade_id']) for w in plan['waypoints']})
    if args.plan_output and plan is not None:
        from mission_plan import seal_plan
        plan = seal_plan(plan,config)
        args.plan_output.write_text(json.dumps(plan,indent=2)+'\n')
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('routes','unavailable_views','return_route','failed')},indent=2))
    print(f'[PREFLIGHT] valid_points={len(plan["waypoints"]) if plan else 0} unavailable_views={len(plan["unavailable_views"]) if plan else 0}')
    if plan is not None and (not plan['waypoints'] or not report['return_route']):
        raise SystemExit('No usable inspection tour or collision-free return to home: see '+str(args.output))
    if report.get('failed') and config['mission'].get('coverage_scope') != 'all_exterior':
        raise SystemExit('Coverage preflight failed; no arming: see '+str(args.output))
