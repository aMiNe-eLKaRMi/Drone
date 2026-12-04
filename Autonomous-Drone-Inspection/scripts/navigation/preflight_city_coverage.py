#!/usr/bin/env python3
"""Check the entire configured city tour before arming; no ROS dependency."""
import argparse
import copy
import json
import math
import os
from pathlib import Path
from city_coverage import building_inspection_plan, environment_asset
from safety.config import load_config
from safety.obstacles import glb_boxes,ObstacleMap
from safety.collisions import navigation_boxes
from safety.trajectory import replan, route, via_checked_history

MAX_RETRY_SEARCH_NODES = 100_000
MAX_RETRY_SEARCH_TIMEOUT_S = 15.0


def route_with_deadline_retry(start, goal, config, obstacles, target=None):
    """Retry only time-budgeted A* failures with a larger, bounded budget.

    A deadline is a planner load result, not proof that a view is unreachable.
    Collision, endpoint and node-limit failures keep their existing meaning.
    """
    points = route(start, goal, config, obstacles, target)
    first_reason = obstacles.last_search
    if points or not first_reason.startswith('search deadline'):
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
    nav['search_timeout'] = retry_timeout
    retry_nodes = max(initial_nodes, min(initial_nodes * 4, MAX_RETRY_SEARCH_NODES))
    nav['max_search_nodes'] = retry_nodes
    points = route(start, goal, retry_config, obstacles, target)
    retry_reason = obstacles.last_search
    obstacles.last_search = (f'{first_reason}; bounded retry {retry_timeout:.1f}s: '
                             f'{"route found" if points else retry_reason}')
    return points, dict(first_reason=first_reason, retry_timeout_s=retry_timeout,
                        retry_max_nodes=retry_nodes,
                        retry_reason=retry_reason, succeeded=bool(points))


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
        goal = tuple(w[k] for k in ('x','y','z'))
        target = tuple(w[k] for k in ('target_x','target_y','target_z'))
        cached = w.get('validated_route')
        if cached:
            cached = [tuple(point) for point in cached]
        points = (cached if cached and math.dist(cached[-1],goal)<1e-6 and
                  all(obstacles.segment_free(a,b) for a,b in zip([start,*cached],cached)) else
                  None)
        if points is None:
            points, retry = route_with_deadline_retry(start,goal,config,obstacles,target)
            if retry:
                search_retries.append(dict(waypoint_id=w['waypoint_id'], **retry))
        if not points and config['mission'].get('coverage_scope') == 'all_exterior':
            points = via_checked_history(start,goal,history,obstacles)
        if progress and index%25 == 0:
            print(f'[PREFLIGHT] checked={index}/{len(plan["waypoints"])} valid={len(routes)} unavailable_transits={len(failed)}',flush=True)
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
    return_route = replan(start,home,config,obstacles)
    if not return_route:
        return_route = via_checked_history(start,home,history,obstacles)
    plan['return_route'] = return_route
    return dict(buildings_planned=plan['buildings_planned'],facades_planned=plan['facades_planned'],
        inspection_waypoints_generated=len(plan['waypoints']), validated_routes=len(routes),
        unavailable_views=plan['unavailable_views'],failed=failed,routes=routes,
        search_retries=search_retries,
        inventory_counts=plan.get('inventory_counts',{}), return_route=return_route,
        collision_volumes=len(nominal.boxes), mode='buildings')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--plan-output',type=Path)
    args = parser.parse_args()
    config = load_config(args.profile)
    plan = building_inspection_plan(config) if config['mission'].get('coverage_mode') == 'buildings' else None
    if (os.environ.get('SAADA_CHECKPOINT') and plan is not None and
            config['environment'].get('id')=='residence_saada' and config['mission'].get('coverage_scope')=='all_exterior'):
        from saada_sorties import choose
        checkpoint_path=Path(os.environ['SAADA_CHECKPOINT'])
        limit=(int(os.environ.get('SORTIE_MAX_POINTS') or '2')
               if os.environ.get('SAADA_TEST_MODE')=='1' else None)
        plan=choose(plan,json.loads(checkpoint_path.read_text()),limit,config)
        print('[CAMPAIGN] total_inventory='+json.dumps(plan.get('campaign_inventory',{}))+
              f' total_points={plan["sortie"]["source_total"]} remaining_before={plan["sortie"]["remaining_before"]} sortie_points={len(plan["waypoints"])}',flush=True)
    report = check(config,plan,progress=True)
    if plan is not None and plan.get('sortie'):
        speed=config['navigation'].get('inspection_speed_mps',1.)
        budget=config['navigation'].get('sortie_flight_budget_s',600.)
        while True:
            travel=sum(math.dist(a,b) for r in report['routes']
                       for a,b in zip([r['start'],*r['points']],r['points']))
            last=report['routes'][-1]['points'][-1] if report['routes'] else config['mission']['takeoff']
            home_route=report.get('return_route') or []
            home_distance=sum(math.dist(a,b) for a,b in zip([last,*home_route],home_route))
            estimate=45.+travel/speed+15.*len(plan['waypoints'])+home_distance/speed
            if estimate<=budget:
                break
            if len(plan['waypoints'])<=1:
                raise SystemExit('Collision-checked next point and return exceed sortie flight budget; no arming')
            plan['waypoints'].pop()
            report=check(config,plan)
        plan['sortie'].update(selected_keys=[w['coverage_key'] for w in plan['waypoints']],
            estimated_flight_s=estimate,flight_budget_s=budget,return_reserve_s=max(45.,home_distance/speed+20.))
        print(f'[CAMPAIGN] validated_sortie_points={len(plan["waypoints"])} estimated_flight_s={estimate:.1f} budget_s={budget}',flush=True)
    if plan is not None and config['mission'].get('coverage_scope') == 'all_exterior':
        # Inaccessible transit is a coverage result, not a reason to discard
        # every safe view. Only the validated subset is published to flight.
        failed = {w['waypoint_id']:w for w in report['failed']}
        plan['unavailable_views'].extend(dict(w,reason=failed[w['waypoint_id']]['reason'],
                                             proposed_waypoint_id=w['waypoint_id'])
            for w in plan['waypoints'] if w['waypoint_id'] in failed)
        for item in plan['unavailable_views']:
            item.pop('waypoint_id',None)
        plan['waypoints'] = [w for w in plan['waypoints'] if w['waypoint_id'] not in failed]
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
