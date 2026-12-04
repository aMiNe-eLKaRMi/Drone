"""Return planning: search outcomes, voxel pruning, envelope escape."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/navigation'))
import numpy as np
from safety.obstacles import Box, ObstacleMap
from safety.geofence import Geofence
from safety.trajectory import route, return_route, search_interrupted
from safety.recovery import static_envelope_escape


def config(**nav):
    cfg = {
        'navigation': dict(obstacle_clearance=2.0, roof_clearance=2.0, ground_clearance=1.0,
                           resolution=.5, max_search_nodes=30000, search_timeout=5.,
                           max_replan_attempts=3, planning_timeout=45., tracking_margin=.4,
                           map_uncertainty_margin=.2, inspection_distance=3.),
        'ground_z': 0.,
        'geofence': dict(min_x=-30, max_x=30, min_y=-30, max_y=30, min_z=0, max_z=20,
                         safety_margin=1.),
        'emergency': dict(recovery_timeout=20.),
    }
    cfg['navigation'].update(nav)
    return cfg


WALL = Box((-1., -20., 0.), (1., 20., 10.), 'wall')


class ReturnSearchOutcomeTests(unittest.TestCase):
    def test_node_cap_with_open_frontier_is_interrupted_not_exhausted(self):
        cfg = config(max_search_nodes=50)
        m = ObstacleMap(cfg, [WALL])
        self.assertIsNone(route((-10., 0., 3.), (10., 0., 3.), cfg, m))
        self.assertEqual(m.last_search_info['status'], 'node_cap')
        self.assertGreater(m.last_search_info['frontier'], 0)
        self.assertTrue(search_interrupted(m.last_search_info))

    def test_return_route_uses_larger_bounded_budget_and_records_strategy(self):
        cfg = config(max_search_nodes=50)
        m = ObstacleMap(cfg, [WALL])
        snap = m.planning_map(1.0)
        points = return_route((-10., 0., 3.), (10., 0., 3.), cfg, snap, (), m)
        self.assertTrue(points)
        plan = snap.last_return_plan
        self.assertEqual(plan['strategy'], 'astar_return_margin')
        self.assertEqual(plan['attempts'][0]['status'], 'found')
        seq = [(-10., 0., 3.), *points]
        self.assertTrue(all(snap.segment_free(a, b) for a, b in zip(seq[1:], seq[2:])))

    def test_prune_subsumed_voxels_keeps_every_decision(self):
        cfg = config()
        rng = np.random.default_rng(3)
        face = np.c_[np.full(4000, 1.), rng.uniform(-19, 19, 4000), rng.uniform(1.5, 9.5, 4000)]
        stray = np.array([[8., 8., 5.], [-8., -6., 4.]])
        live = ObstacleMap(cfg, [WALL]).with_dynamic(np.r_[face, stray])
        pruned, ref = live.planning_map(1.0), live.planning_map(1.0)
        removed = pruned.prune_subsumed_dynamic()
        self.assertGreater(removed, 0)
        self.assertGreaterEqual(len(pruned.dynamic), len(stray))
        points = [tuple(q) for q in np.c_[rng.uniform(-25, 25, 3000), rng.uniform(-25, 25, 3000),
                                          rng.uniform(1, 18, 3000)]]
        self.assertEqual([pruned.point_free(q) for q in points], [ref.point_free(q) for q in points])
        segs = list(zip(points[:400], points[400:800]))
        self.assertEqual([pruned.segment_free(*s) for s in segs], [ref.segment_free(*s) for s in segs])
        # The live map itself is never pruned.
        self.assertFalse(getattr(live, 'planning_snapshot', False))

    def test_shallow_roof_intrusion_escapes_upward(self):
        cfg = config()
        roof = Box((-5., -5., 0.), (5., 5., 10.), 'roof')
        m = ObstacleMap(cfg, [roof])
        p = (0., 0., 11.999)  # 1 mm inside the 2 m roof envelope
        self.assertFalse(m.point_free(p))
        target, details = static_envelope_escape(p, m, Geofence(cfg['geofence']), .4)
        self.assertIsNotNone(target, details)
        self.assertEqual(details['axis'], 'z')
        self.assertTrue(m.point_free(target))
        self.assertGreater(target[2], p[2])

    def test_deep_intrusion_or_live_voxel_conflict_is_refused(self):
        cfg = config()
        roof = Box((-5., -5., 0.), (5., 5., 10.), 'roof')
        fence = Geofence(cfg['geofence'])
        m = ObstacleMap(cfg, [roof])
        target, details = static_envelope_escape((0., 0., 11.), m, fence, .4)
        self.assertIsNone(target)
        self.assertEqual(details['refused'], 'no_checked_axis_exit')
        live = m.with_dynamic(np.array([[0., 0., 12.5]]))
        target, details = static_envelope_escape((0., 0., 11.999), live, fence, .4)
        self.assertIsNone(target)
        self.assertEqual(details['refused'], 'live_voxel_conflict')

    def test_escape_never_moves_toward_the_real_box(self):
        cfg = config(geofence=None)
        cfg['geofence'] = dict(min_x=-30, max_x=30, min_y=-30, max_y=30, min_z=0, max_z=12.2,
                               safety_margin=0.)
        roof = Box((-5., -5., 0.), (5., 5., 10.), 'roof')
        m = ObstacleMap(cfg, [roof])
        # Beside the wall, under the fence ceiling: +x exit only (away from the wall).
        target, details = static_envelope_escape((6.999, 0., 9.), m, Geofence(cfg['geofence']), .4)
        self.assertIsNotNone(target, details)
        self.assertEqual((details['axis'], details['sign']), ('x', 1))


if __name__ == '__main__':
    unittest.main()
