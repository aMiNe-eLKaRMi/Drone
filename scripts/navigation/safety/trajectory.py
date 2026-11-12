"""Bounded 3D A* shared by coverage execution and the existing revisit planner."""
import heapq
import itertools
import math
import time
from .geofence import Geofence, command_geofence
from .validation import validate_waypoint, alternatives


def route(start, goal, config, obstacles, target=None):
    """Return a collision-checked route, preserving the inspected target.

    The exact start is never snapped out of an obstacle. All edges, including
    grid diagonal connectors and exact endpoints, are checked against clearance.
    """
    fence = Geofence(config['geofence'])
    commands = command_geofence(config)
    start_map = getattr(obstacles,'start_map',obstacles)
    result = validate_waypoint(*goal, config, obstacles, target=target)
    if result.point is None or not fence.contains(start, safe=True) or not start_map.point_free(start):
        obstacles.last_search = 'invalid endpoint or unsafe start'
        return None
    goal = result.point
    if obstacles.segment_free(start, goal):
        obstacles.last_search = 'direct segment'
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
    for delta in itertools.product(range(-2, 3), repeat=3):
        c = tuple(v+d for v,d in zip(rounded, delta))
        if not all(0 <= i < len(axis) for i,axis in zip(c,axes)):
            continue
        p = point(c)
        if commands.contains(p, safe=True) and obstacles.point_free(p) and start_map.segment_free(start, p):
            seeds.append((math.dist(start,p), c))
    if not seeds:
        obstacles.last_search = 'no collision-free start connector within two grid cells'
        return None
    costs = {c: cost for cost,c in seeds}
    parent = {c: None for _,c in seeds}
    frontier = [(cost+math.dist(point(c),goal),cost,c) for cost,c in seeds]
    heapq.heapify(frontier)
    moves = tuple(d for d in itertools.product((-1, 0, 1), repeat=3) if any(d))
    limit = config['navigation'].get('max_search_nodes', 30000)
    expanded = 0
    deadline = time.monotonic() + config['navigation'].get('search_timeout', 2.)
    last = None
    while frontier and expanded < limit:
        _, cost, current = heapq.heappop(frontier)
        if cost != costs[current]:
            continue
        expanded += 1
        if expanded % 32 == 0 and time.monotonic() > deadline:
            obstacles.last_search = f'search deadline after {expanded} nodes'
            return None
        p = point(current)
        if math.dist(p,goal) <= res*1.8 and obstacles.segment_free(p, goal):
            last = current
            break
        for delta in moves:
            nxt = tuple(v+d for v, d in zip(current, delta))
            if not all(0 <= i < len(axis) for i,axis in zip(nxt,axes)):
                continue
            q = point(nxt)
            if not commands.contains(q, safe=True) or not obstacles.point_free(q):
                continue
            new_cost = cost + math.dist(p, q)
            if new_cost >= costs.get(nxt, math.inf) or not obstacles.segment_free(p, q):
                continue
            costs[nxt], parent[nxt] = new_cost, current
            heapq.heappush(frontier, (new_cost+math.dist(q, goal), new_cost, nxt))
    if last is None:
        obstacles.last_search = f'no route after {expanded} nodes (limit={limit}, frontier={len(frontier)})'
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
    obstacles.last_search = f'route found after {expanded} nodes'
    return output


def replan(start, requested, config, obstacles, target=None):
    """Try a bounded number of endpoints, keeping the same inspection target."""
    for index, candidate in enumerate(alternatives(requested, config)):
        if index >= config['navigation']['max_replan_attempts']:
            break
        path = route(start, candidate, config, obstacles, target)
        if path:
            return path
    return None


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
    """Plan from the actual interruption point, then recheck the flown corridor."""
    points = replan(start, goal, config, obstacles)
    if points:
        return points
    checked_map = travelled_map if travelled_map is not None else obstacles
    # The last sampled breadcrumb may precede the current pose. The helper
    # checks this connector along with every reversed edge against today's map.
    return via_checked_history(start, goal, [*history, start], checked_map)
