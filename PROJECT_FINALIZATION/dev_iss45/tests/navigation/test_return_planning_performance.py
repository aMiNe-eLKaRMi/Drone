"""ISS-45: faster return planning must take exactly the same safety decisions.

The optimisations (nearest-centre shortcut, batched segment samples, lazy edge
evaluation, one shared return deadline) are checked against the unchanged
reference voxel test on random maps, and the returned routes are re-verified
edge by edge with the reference segment test.
"""
import math
from pathlib import Path
import random
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/navigation'))
import numpy as np
from safety.obstacles import Box, ObstacleMap
from safety import trajectory
from safety.trajectory import route, return_route


def config(**nav):
    cfg = {
        'navigation': dict(obstacle_clearance=2.5, roof_clearance=2.0, ground_clearance=1.0,
                           resolution=.5, max_search_nodes=200000, search_timeout=30.,
                           max_replan_attempts=3, planning_timeout=45., tracking_margin=1.,
                           map_uncertainty_margin=.5, inspection_distance=3.,
                           obstacle_tracking_margin=.3, min_wall_distance=2.),
        'ground_z': 0.,
        'geofence': dict(min_x=-40, max_x=40, min_y=-40, max_y=40, min_z=0, max_z=25,
                         safety_margin=1.),
        'emergency': dict(recovery_timeout=20.),
    }
    cfg['navigation'].update(nav)
    return cfg


def reference_point_free(obstacles, point):
    """The pre-ISS-45 rule: any voxel box within clearance blocks the point."""
    size = obstacles.voxel_size
    for cell in np.asarray(obstacles._dynamic_cells):
        low = tuple(float(v)*size for v in cell)
        if sum(max(a-v, 0, v-a-size)**2 for v, a in zip(point, low)) <= obstacles.clearance**2:
            return False
    return True


def reference_segment_free(obstacles, start, end):
    if any(b.intersects(start, end) for b in obstacles.static):
        return False
    step = min(.1, obstacles.config['navigation']['resolution']/2)
    count = max(1, math.ceil(math.dist(start, end)/step))
    floor = obstacles.ground + obstacles.ground_clearance
    for index in range(count+1):
        point = tuple(a+(b-a)*index/count for a, b in zip(start, end))
        if point[2] < floor or not reference_point_free(obstacles, point):
            return False
    return True


def facade_voxels(x0, y_range, z_range, drift=(0., 0., 0.)):
    ys = np.arange(*y_range, .2)
    zs = np.arange(*z_range, .2)
    grid = np.stack(np.meshgrid([x0], ys, zs, indexing='ij'), -1).reshape(-1, 3)
    return grid + np.asarray(drift)


class DynamicClearanceEquivalenceTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(45)
        self.map = ObstacleMap(config(), ())
        cloud = np.concatenate([facade_voxels(5., (-10, 10), (0, 12), (.13, 0, .07)),
                                rng.uniform((-20, -20, 0), (20, 20, 15), (400, 3))])
        self.map.update(cloud)
        self.rng = random.Random(45)

    def test_point_decisions_match_reference_exactly(self):
        disagreements = []
        for _ in range(3000):
            # Concentrate samples around the clearance shell of the facade.
            point = (self.rng.uniform(-1., 11.), self.rng.uniform(-12., 12.), self.rng.uniform(1., 14.))
            if self.map._dynamic_point_free(point) != reference_point_free(self.map, point):
                disagreements.append(point)
        self.assertEqual(disagreements, [])

    def test_points_exactly_on_the_clearance_band_match_reference(self):
        size, clearance = self.map.voxel_size, self.map.clearance
        cell = np.asarray(self.map._dynamic_cells)[0]
        centre = (cell.astype(float)+.5)*size
        for offset in np.linspace(clearance-.2, clearance+math.sqrt(3)*size/2+.05, 60):
            point = tuple(float(v) for v in centre+np.array([offset, 0., 0.]))
            self.assertEqual(self.map._dynamic_point_free(point), reference_point_free(self.map, point), offset)

    def test_segment_decisions_match_reference_exactly(self):
        for _ in range(400):
            start = (self.rng.uniform(-1., 11.), self.rng.uniform(-12., 12.), self.rng.uniform(1.2, 14.))
            end = tuple(v+self.rng.uniform(-1.5, 1.5) for v in start)
            self.assertEqual(self.map.segment_free(start, end), reference_segment_free(self.map, start, end),
                             (start, end))


class LazySearchSafetyTests(unittest.TestCase):
    def test_every_returned_edge_passes_the_reference_segment_test(self):
        cfg = config()
        wall = Box((-1., -15., 0.), (1., 15., 12.), 'wall')
        obstacles = ObstacleMap(cfg, [wall]).with_dynamic(facade_voxels(-6., (-8, 8), (0, 10), (.3, 0, 0)))
        snapshot = obstacles.planning_map(1.)
        start, goal = (-20., 0., 6.), (20., 0., 6.)
        path = route(start, goal, cfg, snapshot)
        self.assertTrue(path, snapshot.last_search)
        for a, b in zip([start, *path], path):
            if a == start:
                # The start connector uses the nominal (start) map, as before.
                self.assertTrue(obstacles.segment_free(a, b))
            else:
                self.assertTrue(reference_segment_free(snapshot, a, b), (a, b))

    def test_blocked_edge_is_reparented_not_lost(self):
        # Two free nodes separated by a thin live obstacle that only blocks
        # the straight edge: the lazy search must route around it.
        cfg = config(obstacle_clearance=.3, min_wall_distance=0., map_uncertainty_margin=0.,
                     ground_clearance=.5)
        cloud = np.array([[0., y, z] for y in np.arange(-3., 3.01, .2) for z in np.arange(.6, 6., .2)])
        obstacles = ObstacleMap(cfg, ()).with_dynamic(cloud)
        path = route((-3., 0., 3.), (3., 0., 3.), cfg, obstacles)
        self.assertTrue(path, obstacles.last_search)
        for a, b in zip([(-3., 0., 3.), *path], path):
            self.assertTrue(reference_segment_free(obstacles, a, b))

    def test_return_strategies_share_one_deadline(self):
        cfg = config(planning_timeout=5.)
        # Goal inside a closed courtyard taller than the geofence: the goal
        # point itself is free, but no route exists, so every A* strategy
        # searches until its budget ends and no history corridor exists.
        walls = [Box((10., -12., 0.), (12., 12., 40.), 'w'), Box((28., -12., 0.), (30., 12., 40.), 'e'),
                 Box((10., -12., 0.), (30., -10., 40.), 's'), Box((10., 10., 0.), (30., 12., 40.), 'n')]
        obstacles = ObstacleMap(cfg, walls).with_dynamic(facade_voxels(-5., (-30, 30), (0, 20)))
        snapshot = obstacles.planning_map(1.)
        began = time.monotonic()
        self.assertTrue(snapshot.point_free((20., 0., 6.)))
        points = return_route((-20., 0., 6.), (20., 0., 6.), cfg, snapshot, (), obstacles)
        elapsed = time.monotonic()-began
        self.assertFalse(points)
        statuses = [a.get('status') for a in snapshot.last_return_plan['attempts']]
        self.assertIn('deadline', statuses)
        self.assertLessEqual(elapsed, 5.*trajectory.RETURN_TOTAL_FRACTION_OF_PLANNING_TIMEOUT+1.)


class PlannerProcessTests(unittest.TestCase):
    def _case(self):
        cfg = config()
        wall = Box((-1., -15., 0.), (1., 15., 12.), 'wall')
        live = ObstacleMap(cfg, [wall]).with_dynamic(facade_voxels(-6., (-8, 8), (0, 10), (.3, 0, 0)))
        live.point_free((0., 0., 30.))  # fill the memo cache: must not be pickled
        return cfg, live

    def test_snapshot_pickles_without_caches_and_keeps_decisions(self):
        import pickle
        cfg, live = self._case()
        snapshot = live.planning_map(1.)
        copy = pickle.loads(pickle.dumps(snapshot))
        self.assertEqual(copy._cache, {})
        for point in [(-6.5, 0., 5.), (-10., 0., 5.), (-3., 2., 4.), (5., 0., 5.)]:
            self.assertEqual(copy.point_free(point), snapshot.point_free(point))

    def test_process_worker_returns_the_same_route_and_diagnostics(self):
        from safety.planning_worker import PlanningExecutor
        cfg, live = self._case()
        start, goal = (-20., 0., 6.), (20., 0., 6.)
        expected = return_route(start, goal, cfg, live.planning_map(1.), (), live)
        executor = PlanningExecutor()
        try:
            self.assertEqual(executor.mode, 'process')
            snapshot = live.planning_map(1.)
            future = executor.submit_search('return_route', start, goal, cfg, snapshot, (), live)
            points = future.result(timeout=120)
        finally:
            executor.shutdown(wait=True)
        self.assertEqual([tuple(p) for p in points], [tuple(p) for p in expected])
        self.assertEqual(snapshot.last_return_plan['strategy'], 'astar_return_margin')
        self.assertIn('planned_dynamic', snapshot.__dict__)

    def test_thread_fallback_when_process_disabled(self):
        from safety.planning_worker import PlanningExecutor
        cfg, live = self._case()
        executor = PlanningExecutor(use_process=False)
        try:
            self.assertEqual(executor.mode, 'thread')
            snapshot = live.planning_map(1.)
            points = executor.submit_search('return_route', (-20., 0., 6.), (20., 0., 6.), cfg,
                                            snapshot, (), live).result(timeout=120)
        finally:
            executor.shutdown(wait=True)
        self.assertTrue(points)
        self.assertEqual(snapshot.last_return_plan['strategy'], 'astar_return_margin')


if __name__ == '__main__':
    unittest.main()
