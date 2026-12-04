#!/usr/bin/env python3
"""Offline benchmark of the in-flight return planner (ISS-45).

Rebuilds, from a recorded run directory, the exact static collision map
(``world.sdf`` + ``navigation_config.yaml``), the flown trajectory
(``/uas1/local_position/pose`` in the rosbag) and the return request
(``[RETURN_TRIGGER]`` position, ``H`` goal), then times ``return_route``.

The rosbags do not record the OctoMap, so the live voxels are RECONSTRUCTED:
faces of the collision boxes seen within the depth range of the flown
trajectory, sampled on the 0.2 m OctoMap lattice and optionally shifted by a
frame offset (``--drift``) to emulate an estimator-frame map (sensor profile)
or a mesh/collision-box mismatch. This is a reconstruction, stated as such in
every result; it is used to compare planner versions on identical inputs.

Usage:
  bench_return_planning.py RUN_DIR [RUN_DIR...] [--drift 0,0.3,0.6] [--repeat 1]
         [--budget 45] [--out result.json]
"""
import argparse
import json
import math
import sqlite3
import statistics
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/navigation'))
from safety.config import load_config  # noqa: E402
from safety.collisions import navigation_boxes  # noqa: E402
from safety.obstacles import ObstacleMap  # noqa: E402
from safety import trajectory  # noqa: E402

DEPTH_RANGE_M = 12.0
VOXEL_M = 0.2


def _pose_xyz(data):
    """Position of a CDR-encoded geometry_msgs/PoseStamped (no ROS needed)."""
    import struct
    body = data[4:]                      # encapsulation header
    length = struct.unpack_from('<I', body, 8)[0]
    offset = 12+length
    offset += (-offset) % 8              # float64 alignment
    return struct.unpack_from('<3d', body, offset)


def bag_trajectory(run, stride=10):
    con = sqlite3.connect(str(run / 'bag/bag_0.db3'))
    topic = con.execute("select id from topics where name='/uas1/local_position/pose'").fetchone()
    if topic is None:
        return []
    rows = con.execute('select data from messages where topic_id=? order by timestamp', topic).fetchall()
    return [_pose_xyz(data) for index, (data,) in enumerate(rows) if not index % stride]


def return_requests(run):
    """(start, goal) of every return recorded in the navigation log."""
    lines = (run / 'navigation.log').read_text(errors='replace').splitlines()
    out = []
    for index, line in enumerate(lines):
        if '[RETURN_TRIGGER]' not in line:
            continue
        info = json.loads(line.split('[RETURN_TRIGGER] ', 1)[1])
        start = info.get('position_odom') or info.get('position')
        goal = None
        for later in lines[index:index + 40]:
            if '[NAV] Requested waypoint:' in later:
                goal = tuple(float(v) for v in later.split('waypoint: (', 1)[1].rstrip(')').split(','))
                break
        if start and goal:
            out.append((tuple(float(v) for v in start), goal))
    return out


def synthetic_voxels(boxes, trajectory_points, floor_z, drift):
    """Visible box faces on the 0.2 m lattice, shifted by ``drift`` (x,y,z)."""
    if not trajectory_points:
        return np.empty((0, 3))
    from scipy.spatial import cKDTree
    track = cKDTree(np.asarray(trajectory_points))
    clouds = []
    for box in boxes:
        lo, hi = np.asarray(box.low), np.asarray(box.high)
        if hi[2] <= floor_z:
            continue
        centre = (lo + hi) / 2
        radius = np.linalg.norm(hi - lo) / 2
        if not track.query_ball_point(centre, DEPTH_RANGE_M + radius):
            continue
        for axis in range(3):
            if axis == 2:
                planes = (hi[2],)  # roofs; floors are never observed
            else:
                planes = (lo[axis], hi[axis])
            others = [a for a in range(3) if a != axis]
            grids = [np.arange(lo[a], hi[a] + 1e-9, VOXEL_M) for a in others]
            if not all(len(g) for g in grids):
                continue
            mesh = np.stack(np.meshgrid(*grids, indexing='ij'), -1).reshape(-1, 2)
            for plane in planes:
                pts = np.empty((len(mesh), 3))
                pts[:, axis] = plane
                pts[:, others[0]] = mesh[:, 0]
                pts[:, others[1]] = mesh[:, 1]
                pts = pts[pts[:, 2] > floor_z]
                if not len(pts):
                    continue
                distance, _ = track.query(pts, distance_upper_bound=DEPTH_RANGE_M)
                clouds.append(pts[np.isfinite(distance)])
    if not clouds:
        return np.empty((0, 3))
    cloud = np.concatenate(clouds) + np.asarray(drift)
    return np.unique(np.floor(cloud / VOXEL_M), axis=0) * VOXEL_M + VOXEL_M / 2


def history_points(trajectory_points, live):
    history = []
    for point in trajectory_points:
        if not live.point_free(point):
            continue
        if not history or math.dist(history[-1], point) >= .5:
            if history and not live.segment_free(history[-1], point):
                history = []
            history.append(point)
    return history


class Contention:
    """Background Python work holding the GIL ``duty`` of the time.

    Emulates the ROS callbacks of path_follower (pose, depth heartbeat, map
    install, 20 Hz control) that share the GIL with an in-process search.
    """

    def __init__(self, duty):
        import threading
        self.duty, self.stop = duty, threading.Event()
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def _loop(self):
        period = .01
        while not self.stop.is_set():
            end = time.perf_counter()+period*self.duty
            value = 0
            while time.perf_counter() < end:
                value += 1
            time.sleep(period*(1-self.duty))

    def __enter__(self):
        if self.duty > 0:
            self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()


def plan_return(worker, start, goal, config, snapshot, history, live):
    if worker == 'inline':
        return trajectory.return_route(start, goal, config, snapshot, history, live)
    if worker == 'thread-legacy':
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(trajectory.return_route, start, goal, config, snapshot, history, live).result()
    from safety.planning_worker import PlanningExecutor
    executor = PlanningExecutor(use_process=(worker == 'process'))
    try:
        if worker == 'process':
            executor._warm.result()          # the guard warms its worker at start-up
        return executor.submit_search('return_route', start, goal, config, snapshot, history, live).result()
    finally:
        executor.shutdown(wait=True)


def run_case(run, drift, budget, worker='inline', duty=0., starts=0):
    config = load_config(run / 'navigation_config.yaml')
    config['_path'] = str(run / 'navigation_config.yaml')
    boxes = navigation_boxes(config)
    base = ObstacleMap(config, boxes)
    track = bag_trajectory(run)
    floor = base.ground + base.ground_clearance
    voxels = synthetic_voxels(boxes, track, floor, drift)
    live = base.with_dynamic(voxels) if len(voxels) else base
    results = []
    requests = return_requests(run)
    if starts and requests:
        # Extra cases: flown positions >3 m above the pad, evenly spaced,
        # returning to the same H goal (deterministic selection).
        goal = requests[0][1]
        airborne = [p for p in track if p[2] > goal[2]-1. and math.dist(p, goal) > 10. and live.point_free(p)]
        step = max(1, len(airborne)//starts)
        requests += [(tuple(p), goal) for p in airborne[::step][:starts]]
    for start, goal in requests:
        snapshot = live.planning_map(trajectory.obstacle_tracking_margin(config, returning_home=True))
        history = tuple(history_points(track, live))
        history = tuple(p for p in history if math.dist(p, start) > 1e-6)
        with Contention(duty):
            began = time.monotonic()
            points = plan_return(worker, start, goal, config, snapshot, history, live)
            elapsed = time.monotonic() - began
        plan = getattr(snapshot, 'last_return_plan', {}) or {}
        results.append(dict(run=run.name, drift=list(drift), worker=worker, gil_duty=duty, start=start, goal=goal,
                            live_voxels=int(len(voxels)), pruned=int(getattr(snapshot, 'subsumed_dynamic', 0)),
                            elapsed_s=round(elapsed, 3), within_budget=elapsed <= budget and bool(points),
                            found=bool(points), strategy=plan.get('strategy'),
                            attempts=[{k: a.get(k) for k in ('status', 'elapsed_s', 'expanded')}
                                      for a in plan.get('attempts', [])]))
        print(json.dumps(results[-1]), flush=True)
    return results


def summary(results, budget):
    times = sorted(r['elapsed_s'] for r in results)
    if not times:
        return {}
    p95 = times[min(len(times) - 1, math.ceil(.95 * len(times)) - 1)]
    return dict(cases=len(times), median_s=statistics.median(times), p95_s=p95, max_s=times[-1],
                success_rate=sum(r['within_budget'] for r in results) / len(times), budget_s=budget)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('runs', nargs='+')
    parser.add_argument('--drift', default='0')
    parser.add_argument('--budget', type=float, default=45.)
    parser.add_argument('--out')
    parser.add_argument('--worker', default='inline', choices=('inline', 'thread-legacy', 'thread', 'process'))
    parser.add_argument('--gil-duty', type=float, default=0.)
    parser.add_argument('--starts', type=int, default=0)
    args = parser.parse_args()
    drifts = []
    for value in args.drift.split(';'):
        parts = [float(v) for v in value.split(',')]
        drifts.append(tuple(parts) if len(parts) == 3 else (parts[0], parts[0], 0.))
    results = []
    for run in args.runs:
        for drift in drifts:
            results.extend(run_case(Path(run), drift, args.budget, args.worker, args.gil_duty, args.starts))
    report = dict(note='live voxels reconstructed from collision-box faces (no OctoMap in bags)',
                  summary=summary(results, args.budget), results=results)
    print(json.dumps(report['summary']))
    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
