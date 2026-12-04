"""Bounded 3D A* shared by coverage execution and the existing revisit planner."""
import heapq
import itertools
import math
import time
from .geofence import Geofence, command_geofence
from .validation import validate_waypoint, alternatives


# A return-route segment in Saada run 190044 lost 0.945 m of vertical
# tracking clearance next to a roof. Preserve a 1 m reserve on return routes;
# this only makes the obstacle map more conservative and does not alter the
# geofence, landing thresholds, or requested waypoints.
RETURN_OBSTACLE_TRACKING_MARGIN_M = 1.0


def obstacle_tracking_margin(config, returning_home=False):
    configured = float(config['navigation'].get('obstacle_tracking_margin', .3))
    return max(configured, RETURN_OBSTACLE_TRACKING_MARGIN_M) if returning_home else configured


def _record(obstacles, status, text, started, **extra):
    """Keep the legacy text and a structured outcome of the last search.

    ``status`` distinguishes a found route (``found``/``direct``), a proven
    exhaustion of the reachable grid (``exhausted``) and a search interrupted
    by its budget (``deadline`` or ``node_cap`` with an open frontier). Only
    ``exhausted`` says that no grid route exists under this map and fence.
    """
    obstacles.last_search = text
    obstacles.last_search_info = dict(status=status, elapsed_s=round(time.monotonic()-started, 4),
                                      **extra)


def search_interrupted(info):
    """True when a search stopped on a budget with unexplored work left."""
    return bool(info) and info.get('status') in ('deadline', 'node_cap')


def route(start, goal, config, obstacles, target=None, search_deadline=None):
    """Return a collision-checked route, preserving the inspected target.

    The exact start is never snapped out of an obstacle. All edges, including
    grid diagonal connectors and exact endpoints, are checked against clearance.
    """
    started = time.monotonic()
    if getattr(obstacles, 'planning_snapshot', False):
        # Exact: removes only live voxels already covered by a static volume.
        obstacles.prune_subsumed_dynamic()
    fence = Geofence(config['geofence'])
    commands = command_geofence(config)
    start_map = getattr(obstacles,'start_map',obstacles)
    result = validate_waypoint(*goal, config, obstacles, target=target)
    if result.point is None or not fence.contains(start, safe=True) or not start_map.point_free(start):
        _record(obstacles, 'invalid_endpoint', 'invalid endpoint or unsafe start', started,
                endpoint_reason=getattr(result, 'reason', None),
                start_in_fence=fence.contains(start, safe=True))
        return None
    goal = result.point
    if obstacles.segment_free(start, goal):
        _record(obstacles, 'direct', 'direct segment', started, expanded=0)
        return [goal]
    res = config['navigation']['resolution']
    # Retain exact start/goal coordinate planes in the bounded grid. A narrow
    # safe corridor near a facade/fence may contain no multiples of resolution.
    # Snapping both endpoints to the same global lattice loses that corridor.
    axes = []
    for lo,hi,a,b in zip(commands.safe_low,commands.safe_high,start,goal):
        values = {i*res for i in range(math.ceil(lo/res),math.floor(hi/res)+1)}
        values.update((lo,hi))
        values.add(b)
        if lo <= a <= hi:
            values.add(a)
        axes.append(sorted(values))
    def cell(p):
        return tuple(min(range(len(axis)),key=lambda i:abs(axis[i]-v)) for axis,v in zip(axes,p))
    def point(c):
        return tuple(axis[i] for axis,i in zip(axes,c))
    # The nearest rounded cell can be occupied while the exact start is free.
    # Connect the exact start to ALL visible nearby cells, never teleport it
    # or abandon a reachable corridor because one rounding choice was blocked.
    rounded = cell(start)
    seeds = []
    # A photo point sits ~2 m from its facade; the return map adds a 1.2 m
    # reserve, so the nearest admissible node can be more than two cells
    # away (AppDrone apartment plan, 28 Nov: no_start_connector on every H
    # candidate). Widen only when nothing is found; every connector is still
    # checked against nominal clearance and every node against the reserve.
    for radius in (2, 3, 4, 5, 6, 7, 8):
        for delta in itertools.product(range(-radius, radius+1), repeat=3):
            if radius > 2 and max(abs(d) for d in delta) < radius:
                continue
            c = tuple(v+d for v,d in zip(rounded, delta))
            if not all(0 <= i < len(axis) for i,axis in zip(c,axes)):
                continue
            p = point(c)
            if commands.contains(p, safe=True) and obstacles.point_free(p) and start_map.segment_free(start, p):
                seeds.append((math.dist(start,p), c))
        if seeds:
            break
    if not seeds:
        _record(obstacles, 'no_start_connector',
                'no collision-free start connector within eight grid cells', started)
        return None
    # A mildly weighted A* focuses the bounded search on the goal. Collision
    # and clearance checks still validate every returned edge exactly; the
    # weight affects route optimality, never whether a segment is accepted.
    heuristic_weight = float(config['navigation'].get('search_heuristic_weight', 1.5))
    moves = tuple(d for d in itertools.product((-1, 0, 1), repeat=3) if any(d))
    limit = config['navigation'].get('max_search_nodes', 30000)
    expanded = 0
    deadline = time.monotonic() + config['navigation'].get('search_timeout', 2.)
    if search_deadline is not None:
        deadline = min(deadline, search_deadline)
    last = None
    # ISS-45: LAZY edge evaluation. The previous search checked the swept
    # clearance of all 26 edges of every expanded node (each edge sampled every
    # 0.1 m against the live voxels) although at most one edge per node is
    # kept. Here a node is queued once its POINT is free, and the single edge
    # parent->node is checked exactly when the node is taken from the queue.
    # A node is closed only through a checked edge, so every edge of the
    # returned route was verified with the same segment_free test as before.
    # If that edge is blocked, the node is offered again from each of its
    # already-closed neighbours (each edge again checked when taken).
    closed = {}          # node -> cost through a verified edge
    parent = {}
    best = {c: cost for cost, c in seeds}
    frontier = [(cost+heuristic_weight*math.dist(point(c), goal), cost, c, None) for cost, c in seeds]
    heapq.heapify(frontier)
    edge_checks = 0
    blocked = set()
    while frontier and expanded < limit:
        _, cost, current, via = heapq.heappop(frontier)
        if current in closed:
            continue
        p = point(current)
        if via is not None:
            edge_checks += 1
            if not obstacles.segment_free(point(via), p):
                # Blocked edge: re-offer the node from its other closed
                # neighbours; their edges are checked when taken. Each blocked
                # edge is remembered, so the search always terminates.
                blocked.add((via, current))
                best[current] = math.inf
                for delta in moves:
                    other = tuple(v+d for v, d in zip(current, delta))
                    if other not in closed or (other, current) in blocked:
                        continue
                    alt = closed[other]+math.dist(point(other), p)
                    best[current] = min(best[current], alt)
                    heapq.heappush(frontier, (alt+heuristic_weight*math.dist(p, goal), alt, current, other))
                continue
        closed[current] = cost
        parent[current] = via
        expanded += 1
        if expanded % 32 == 0 and time.monotonic() > deadline:
            _record(obstacles, 'deadline', f'search deadline after {expanded} nodes', started,
                    expanded=expanded, frontier=len(frontier), limit=limit, edge_checks=edge_checks,
                    timeout_s=round(deadline-started, 3))
            return None
        if math.dist(p,goal) <= res*1.8 and obstacles.segment_free(p, goal):
            last = current
            break
        for delta in moves:
            nxt = tuple(v+d for v, d in zip(current, delta))
            if nxt in closed or not all(0 <= i < len(axis) for i,axis in zip(nxt,axes)):
                continue
            q = point(nxt)
            if not commands.contains(q, safe=True) or not obstacles.point_free(q):
                continue
            new_cost = cost + math.dist(p, q)
            if new_cost >= best.get(nxt, math.inf):
                continue
            best[nxt] = new_cost
            heapq.heappush(frontier, (new_cost+heuristic_weight*math.dist(q, goal), new_cost, nxt, current))
    if last is None:
        _record(obstacles, 'node_cap' if frontier else 'exhausted',
                f'no route after {expanded} nodes (limit={limit}, frontier={len(frontier)})', started,
                expanded=expanded, frontier=len(frontier), limit=limit, edge_checks=edge_checks)
        return None
    path = [goal]
    while last is not None:
        path.append(point(last))
        last = parent[last]
    path.reverse()
    # Greedy shortcutting keeps every swept segment validated.
    output, anchor = [], start
    for i, p in enumerate(path):
        if i+1 == len(path) or not obstacles.segment_free(anchor, path[i+1]):
            if math.dist(anchor, p) > 1e-6:
                output.append(p)
                anchor = p
    _record(obstacles, 'found', f'route found after {expanded} nodes', started,
            expanded=expanded, frontier=len(frontier), limit=limit, segments=len(output),
            edge_checks=edge_checks)
    return output


def replan(start, requested, config, obstacles, target=None):
    """Try a bounded number of endpoints, keeping the same inspection target."""
    attempts = []
    obstacles.last_replan_attempts = attempts
    for index, candidate in enumerate(alternatives(requested, config)):
        if index >= config['navigation']['max_replan_attempts']:
            break
        path = route(start, candidate, config, obstacles, target)
        attempts.append(dict(candidate=tuple(candidate), **getattr(obstacles, 'last_search_info', {})))
        if path:
            return path
    return None


# A return is planned while the vehicle holds a checked pose, inside the
# navigation planning_timeout. Give it a larger bounded search than an
# inspection leg: the Saada B12->H return needed 46k nodes, above the 25k cap.
RETURN_SEARCH_MAX_NODES = 200_000
RETURN_SEARCH_FRACTION_OF_PLANNING_TIMEOUT = 0.6
# All return strategies together stop at 80 % of planning_timeout, leaving
# the guard time to install the route before its own deadline fires.
RETURN_TOTAL_FRACTION_OF_PLANNING_TIMEOUT = 0.8


def return_search_config(config):
    """Copy of config with the bounded return-search budget (never smaller)."""
    import copy
    result = copy.deepcopy(config)
    nav = result['navigation']
    planning = float(nav.get('planning_timeout', 45.))
    nav['search_timeout'] = max(float(nav.get('search_timeout', 2.)),
                                planning*RETURN_SEARCH_FRACTION_OF_PLANNING_TIMEOUT)
    nav['max_search_nodes'] = max(int(nav.get('max_search_nodes', 30000)), RETURN_SEARCH_MAX_NODES)
    return result


def via_checked_history(start, goal, history, obstacles):
    """Reuse a previously checked corridor when bounded A* exhausts its budget.

    This only reverses travelled/planned segments and shortcuts visible edges;
    it never invents an unchecked connection or relaxes obstacle clearance.
    """
    if not history or math.dist(start,history[-1]) > 1e-6:
        return None
    candidates = sorted(range(len(history)),key=lambda i:math.dist(history[i],goal))
    anchor = next((i for i in candidates if obstacles.segment_free(history[i],goal)),None)
    if anchor is None:
        return None
    path = [*reversed(history[anchor:]),goal]
    if not all(obstacles.segment_free(a,b) for a,b in zip(path,path[1:])):
        return None
    result,position,index = [],start,0
    while index < len(path):
        # Prefer the furthest visible point, removing loops introduced when
        # a later building was reached by backtracking an earlier corridor.
        last = len(path)-1
        while last >= index and not obstacles.segment_free(position,path[last]):
            last -= 1
        if last < index:
            return None
        if math.dist(position,path[last])>1e-6:
            result.append(path[last])
        position,index = path[last],last+1
    return result or [goal]


def return_route(start, goal, config, obstacles, history, travelled_map=None):
    """Plan from the actual interruption point, then recheck the flown corridor.

    Order of strategies, each recorded in ``obstacles.last_return_plan``:
    1. bounded A* on the return-margin map with the larger return budget;
    2. the flown corridor rechecked against the same return-margin map;
    3. the flown corridor rechecked against the nominal live map (no tracking
       reserve). This last one is kept because landing away from H is worse,
       but it is logged explicitly as ``history_nominal_clearance``.
    """
    started = time.monotonic()
    # ISS-45: ONE deadline for the whole return plan. Each strategy used to
    # get its own budget (27 s A*, then alternatives, then a second 27 s A*
    # at the inspection margin), so the sum could exceed planning_timeout
    # and the guard declared "Path planning exceeded deadline" while a
    # cheaper, equally checked corridor was never tried. Strategies keep the
    # same order and the same maps; they now share the budget.
    planning = float(config['navigation'].get('planning_timeout', 45.))
    overall = started + planning*RETURN_TOTAL_FRACTION_OF_PLANNING_TIMEOUT
    search_config = return_search_config(config)
    first = route(start, goal, search_config, obstacles, search_deadline=overall)
    attempts = [dict(candidate=tuple(goal), **getattr(obstacles, 'last_search_info', {}))]
    points = first
    strategy = 'astar_return_margin' if first else None
    if not points:
        remaining = overall - time.monotonic()
        if remaining > 1.:
            alt_config = return_search_config(config)
            alt_config['navigation']['search_timeout'] = remaining/max(1, config['navigation']['max_replan_attempts']-1)
            for index, candidate in enumerate(alternatives(goal, config)):
                if index == 0:
                    continue
                if index >= config['navigation']['max_replan_attempts'] or time.monotonic() >= overall:
                    break
                points = route(start, candidate, alt_config, obstacles, search_deadline=overall)
                attempts.append(dict(candidate=tuple(candidate), **getattr(obstacles, 'last_search_info', {})))
                if points:
                    strategy = 'astar_return_margin_alternative'
                    break
    if not points:
        points = via_checked_history(start, goal, [*history, start], obstacles)
        strategy = 'history_return_margin' if points else None
    if not points and getattr(obstacles, 'start_map', None) is not None and time.monotonic() < overall:
        # A photo point between two buildings can leave no node admissible at
        # the 1.2 m return reserve (Saada B03-E01, 28 Nov): plan the exit with
        # the inspection tracking margin that was used to fly in, never less.
        inspection_margin = float(config['navigation'].get('obstacle_tracking_margin', .3))
        inspection_map = obstacles.start_map.planning_map(inspection_margin)
        points = route(start, goal, search_config, inspection_map, search_deadline=overall)
        attempts.append(dict(candidate=tuple(goal), margin_m=inspection_margin,
                             **getattr(inspection_map, 'last_search_info', {})))
        strategy = 'astar_inspection_margin' if points else None
    if not points and travelled_map is not None and travelled_map is not obstacles:
        # The last sampled breadcrumb may precede the current pose. The helper
        # checks this connector along with every reversed edge against today's map.
        points = via_checked_history(start, goal, [*history, start], travelled_map)
        strategy = 'history_nominal_clearance' if points else None
    obstacles.last_return_plan = dict(
        strategy=strategy or 'none', start=tuple(start), goal=tuple(goal),
        attempts=attempts, history_points=len(history),
        elapsed_s=round(time.monotonic()-started, 4),
        points=[tuple(round(v, 3) for v in p) for p in (points or [])])
    return points


def cached_route_progresses(start, route_points, goal, *, epsilon=1e-3, allow_initial_backtrack=False):
    """Whether a cached route still advances from the vehicle's live position.

    A cached route is generated from an earlier sortie position. After a
    geofence recovery, reusing it verbatim can send the vehicle backwards to
    its original transit point. Keep the cache only when its first point is
    measurably closer to the requested endpoint than the current position;
    otherwise the caller must replan from ``start`` against the live map.
    """
    if not route_points:
        return False
    if allow_initial_backtrack:
        # The caller must still validate the full connector and every cached
        # segment against the live obstacle map and geofence. A return corridor
        # can legitimately begin with a short detour away from home.
        return True
    try:
        current_distance = math.dist(tuple(start), tuple(goal))
        first_distance = math.dist(tuple(route_points[0]), tuple(goal))
    except (TypeError, ValueError):
        return False
    return first_distance + max(0.0, float(epsilon)) < current_distance


def cached_route_is_safe(start, route_points, goal, obstacles, fence, *,
                         allow_initial_backtrack=False):
    """Accept a cached corridor only if its live connector and every leg are safe."""
    if not route_points or math.dist(route_points[-1],goal)>1e-6:
        return False
    if not cached_route_progresses(start,route_points,goal,
                                   allow_initial_backtrack=allow_initial_backtrack):
        return False
    return (all(obstacles.segment_free(a,b) for a,b in zip([start,*route_points],route_points)) and
            all(fence.contains(point,safe=True) for point in route_points))
