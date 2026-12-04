"""Deterministic navigation tests; run without ROS, PX4, NumPy or Docker."""
import copy
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/navigation'))
from safety.config import config_for_glb, load_config, node_config
from safety.geofence import Geofence
from safety.obstacles import Box, ObstacleMap, glb_boxes
from safety.validation import validate_waypoint
from safety.trajectory import replan, route
from safety.recovery import Recovery


def profile(name='moroccan_mini_city_v2'):
    return load_config(ROOT/'config/environments'/f'{name}.yaml')


class GeofenceTests(unittest.TestCase):
    def setUp(self):
        self.config = profile()
        self.fence = Geofence(self.config['geofence'])

    def test_inside(self):
        self.assertTrue(self.fence.contains((0, 0, 8), safe=True))
        self.assertEqual(validate_waypoint(0, 0, 8, self.config).status, 'valid')

    def test_outside(self):
        self.assertFalse(self.fence.contains((26.3, 5.2, 8)))
        self.assertEqual(validate_waypoint(26.3, 5.2, 8, self.config).point, (22.6, 5.2, 8))

    def test_exact_physical_boundary_is_inside_but_corrected_for_margin(self):
        self.assertTrue(self.fence.contains((25, 0, 8)))
        self.assertFalse(self.fence.contains((25, 0, 8), safe=True))
        result = validate_waypoint(25, 0, 8, self.config)
        self.assertEqual((result.status, result.point), ('corrected', (22.6, 0, 8)))

    def test_command_boundary_reserves_tracking_error_inside_safe_boundary(self):
        self.assertEqual(validate_waypoint(23, 0, 8, self.config).status, 'corrected')
        self.assertEqual(validate_waypoint(22.6, 0, 8, self.config).status, 'valid')

    def test_low_and_high_altitude(self):
        self.assertEqual(validate_waypoint(0, 0, -9, self.config).point[2], 4.4)
        self.assertEqual(validate_waypoint(0, 0, 100, self.config).point[2], 17.6)

    def test_all_six_faces(self):
        for point in ((-100, 0, 8), (100, 0, 8), (0, -100, 8), (0, 100, 8), (0, 0, -1), (0, 0, 100)):
            self.assertTrue(self.fence.contains(validate_waypoint(*point, self.config).point, safe=True))

    def test_nonfinite_rejected(self):
        for value in (math.nan, math.inf, -math.inf):
            self.assertEqual(validate_waypoint(value, 0, 8, self.config).status, 'rejected')

    def test_invalid_margin_rejected(self):
        config = dict(self.config['geofence'], safety_margin=100)
        with self.assertRaises(ValueError):
            Geofence(config)


class CollisionTests(unittest.TestCase):
    def setUp(self):
        self.config = profile()
        self.obstacle = Box((-1, -1, 0), (1, 1, 6), 'building')
        self.map = ObstacleMap(self.config, [self.obstacle])

    def test_endpoint_is_moved_out_of_building(self):
        result = validate_waypoint(0, 0, 5, self.config, self.map)
        self.assertNotEqual(result.status, 'valid')
        if result.point:
            self.assertTrue(self.map.point_free(result.point))

    def test_segment_crossing_wall_rejected_even_if_endpoint_is_free(self):
        self.assertTrue(self.map.point_free((-5, 0, 5)))
        self.assertTrue(self.map.point_free((5, 0, 5)))
        self.assertFalse(self.map.segment_free((-5, 0, 5), (5, 0, 5)))

    def test_segment_optimization_matches_exact_static_and_sampled_dynamic_checks(self):
        cfg = copy.deepcopy(self.config)
        cfg['navigation']['resolution'] = .25
        obs = ObstacleMap(cfg, [Box((-1., -1., 0.), (1., 1., 6.), 'wall')])
        obs.update([(3.0, 2.0, 5.0), (4.0, -2.0, 5.0)])
        segments = [((-4., -3., 5.), (4., -3., 5.)),
                    ((-4., 0., 5.), (-3., 0., 5.)),
                    ((-4., 2., 5.), (4., 2., 5.)),
                    ((-4., -2., 3.), (4., 2., 3.))]
        for start, end in segments:
            exact_static_free = not any(box.intersects(start, end) for box in obs._static_near(start, end))
            count = max(1, math.ceil(math.dist(start, end)/min(.1, cfg['navigation']['resolution']/2)))
            sampled_free = all(obs.point_free(tuple(a+(b-a)*i/count for a,b in zip(start,end)))
                               for i in range(count+1))
            self.assertEqual(obs.segment_free(start, end), exact_static_free and sampled_free)

    def test_grid_route_never_hugs_inner_geofence_after_takeoff(self):
        cfg = copy.deepcopy(self.config)
        cfg['navigation'].update(obstacle_clearance=.5, min_wall_distance=.5,
                                 roof_clearance=.5, resolution=.25, search_timeout=4.)
        obstacles = ObstacleMap(cfg, [Box((-1, 2, 0), (1, 3, 8))])
        points = route((0., 0., 4.2), (0., 6., 5.), cfg, obstacles)
        self.assertTrue(points)
        # Safe flight min_z=4; command min_z=4.4. Even -.2 m tracking
        # error must remain safely inside, including the first rounded cell.
        self.assertTrue(all(p[2] >= 4.4 for p in points))
        self.assertTrue(all(Geofence(cfg['geofence']).contains((p[0],p[1],p[2]-.2), safe=True)
                            for p in points))

    def test_roof_clearance(self):
        self.assertFalse(self.map.point_free((0, 0, 7.9)))
        self.assertTrue(self.map.point_free((0, 0, 8.1)))

    def test_ground_clearance_and_takeoff_exception(self):
        self.assertFalse(self.map.point_free((10, 10, .5)))
        self.assertTrue(self.map.point_free((10, 10, .5), ground_exempt=True))
        self.assertFalse(self.map.point_free((0, 0, .5), ground_exempt=True))

    def test_dynamic_voxels_invalidate_cached_clearance(self):
        p = (10., 0., 6.)
        self.assertTrue(self.map.point_free(p))
        self.map.update([(10., 0., 6.)])
        self.assertFalse(self.map.point_free(p))
        self.assertFalse(self.map.segment_free((7., 0., 6.), (13., 0., 6.)))

    def test_clearance_diagnostics_identify_ground_static_and_dynamic_causes(self):
        ground = self.map.clearance_diagnostics((10., 10., .5))
        self.assertEqual(ground['blocking_reason'], 'configured_ground_clearance')
        self.assertLess(ground['ground_margin_m'], 0.)
        self.assertEqual(ground['static_conflicts'], [])

        static = self.map.clearance_diagnostics((0., 0., 5.))
        self.assertEqual(static['blocking_reason'], 'static_collision_volume')
        self.assertEqual(static['static_conflicts'][0]['name'], 'building')

        self.map.update([(10., 0., 6.)])
        dynamic = self.map.clearance_diagnostics((10., 0., 6.))
        self.assertEqual(dynamic['blocking_reason'], 'live_occupied_voxel_clearance')
        self.assertLessEqual(dynamic['dynamic_conflicts'][0]['clearance_margin_m'], 0.)

    def test_takeoff_diagnostic_respects_ground_exemption_and_reports_dynamic_blocker(self):
        self.map.update([(10., 0., 1.)])
        report = self.map.clearance_diagnostics((10., 0., .5), ground_exempt=True)
        self.assertFalse(report['ground_conflict'])
        self.assertEqual(report['blocking_reason'], 'live_occupied_voxel_clearance')
        segment = self.map.segment_clearance_diagnostics(
            (10., 0., .5), (10., 0., 6.), ground_exempt=True)
        self.assertEqual(segment['blocking_reason'], 'sampled_clearance')
        self.assertEqual(segment['clearance']['blocking_reason'],
                         'live_occupied_voxel_clearance')

    def test_spatial_index_preserves_exact_static_and_voxel_collision_decisions(self):
        import random
        rng = random.Random(19)
        cfg = copy.deepcopy(self.config)
        cfg['navigation'].update(obstacle_clearance=.5, min_wall_distance=.5)
        boxes = [Box((x, y, 0.), (x+1., y+2., 8.)) for x in range(-10,11,4) for y in range(-10,11,4)]
        obs = ObstacleMap(cfg, boxes)
        voxels = [(rng.uniform(-12,12), rng.uniform(-12,12), rng.uniform(2,10)) for _ in range(100)]
        obs.update(voxels)
        for _ in range(120):
            p = tuple(rng.uniform(-12,12) for _ in range(2))+(rng.uniform(2,10),)
            static_free = not any(b.intersects(p,p) for b in obs.static)
            voxel_free = all(sum(max(v*.2-q,0,q-v*.2-.2)**2 for q,v in zip(p,c)) > .5**2
                             for c in obs.dynamic)
            self.assertEqual(obs.point_free(p), static_free and voxel_free)
            q = (p[0]+rng.uniform(-3,3), p[1]+rng.uniform(-3,3), p[2])
            self.assertEqual(any(b.intersects(p,q) for b in obs._static_near(p,q)),
                             any(b.intersects(p,q) for b in obs.static))

    def test_visibility_checks_uninflated_geometry(self):
        self.assertTrue(self.map.visible((-5., 0., 4.), (-1., 0., 4.)))
        self.assertFalse(self.map.visible((-5., 0., 4.), (4., 0., 4.)))
        self.assertFalse(self.map.visible((-2., 0., 4.), (-1., 0., 4.)))

    def test_voxelized_target_surface_does_not_occlude_itself(self):
        obs = ObstacleMap(self.config)
        obs.update([(2.8, 0., 5.)])
        self.assertTrue(obs.visible((0., 0., 5.), (3., 0., 5.)))
        obs.update([(2.2, 0., 5.)])
        self.assertFalse(obs.visible((0., 0., 5.), (3., 0., 5.)))

    def test_astar_routes_around_obstacle_with_swept_clearance(self):
        cfg = copy.deepcopy(self.config)
        cfg['navigation'].update(obstacle_clearance=.5, min_wall_distance=.5, roof_clearance=.5, resolution=.5, search_timeout=4.)
        obs = ObstacleMap(cfg, [self.obstacle])
        start, goal = (-3., 0., 5.), (3., 0., 5.)
        points = route(start, goal, cfg, obs)
        self.assertTrue(points)
        self.assertEqual(points[-1], goal)
        for a, b in zip([start, *points], points):
            self.assertTrue(obs.segment_free(a, b))
            self.assertTrue(Geofence(cfg['geofence']).contains(b, safe=True))

    def test_astar_rejects_start_in_obstacle(self):
        self.assertIsNone(route((0, 0, 5), (10, 0, 5), self.config, self.map))

    def test_diagonal_cannot_cut_building_corner(self):
        box = Box((0., 0., 0.), (2., 2., 10.))
        obs = ObstacleMap(self.config, [box])
        self.assertFalse(obs.segment_free((-3., 1., 5.), (1., -3., 5.)))

    def test_closed_fence_rejects_unreachable_target_with_bounded_search(self):
        cfg = copy.deepcopy(self.config)
        cfg['navigation'].update(max_replan_attempts=1, max_search_nodes=40)
        wall = Box((-1, -30, 0), (1, 30, 30))
        self.assertIsNone(replan((-5., 0., 5.), (5., 0., 5.), cfg, ObstacleMap(cfg, [wall])))


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.recovery = Recovery(profile())

    def test_recover_and_confirm_before_resume(self):
        r = self.recovery
        self.assertEqual(r.update((26., 0., 8.), 10.), 'recovering')
        self.assertLessEqual(r.target[0], r.fence.safe_high[0]-profile()['navigation']['tracking_margin'])
        self.assertEqual(r.update((22.8, 0., 8.), 11.), 'recovering')
        self.assertEqual(r.update((22.8, 0., 8.), 13.1), 'resumed')
        self.assertFalse(r.active)

    def test_margin_approach_triggers_before_physical_breach(self):
        self.assertEqual(self.recovery.update((24, 0, 8), 1), 'recovering')

    def test_barely_crossing_safety_face_does_not_resume_repeatedly(self):
        r = self.recovery
        r.update((24., 0., 8.), 1.)
        for now in (2., 3., 5.):
            self.assertEqual(r.update((22.99, 0., 8.), now), 'recovering')
        self.assertEqual(r.update((22.75, 0., 8.), 6.), 'recovering')
        self.assertEqual(r.update((22.75, 0., 8.), 8.1), 'resumed')

    def test_recovery_targets_are_inside_all_faces_despite_tracking_error(self):
        fence = self.recovery.fence
        for axis in range(3):
            for direction in (-1, 1):
                r = Recovery(profile())
                p = [0., 0., 8.]
                p[axis] = (fence.low[axis]-1 if direction < 0 else fence.high[axis]+1)
                self.assertEqual(r.update(tuple(p), 1), 'recovering')
                actual = list(r.target)
                actual[axis] += direction*.1  # ordinary position tracking error
                self.assertTrue(fence.contains(actual, safe=True))
                self.assertEqual(r.update(tuple(actual), 2), 'recovering')
                self.assertEqual(r.update(tuple(actual), 5), 'resumed')

    def test_confirmation_resets_on_new_excursion(self):
        r = self.recovery
        r.update((26., 0., 8.), 1.)
        r.update((22., 0., 8.), 2.)
        r.update((24., 0., 8.), 3.)
        self.assertEqual(r.update((22., 0., 8.), 4.), 'recovering')
        self.assertEqual(r.update((22., 0., 8.), 5.), 'recovering')

    def test_recovery_timeout(self):
        self.recovery.update((26., 0., 8.), 1.)
        self.assertEqual(self.recovery.update((26., 0., 8.), 22.), 'failed')

    def test_nonfinite_is_immediate_failure(self):
        self.assertEqual(self.recovery.update((math.nan, 0, 8), 1), 'failed')

    def test_recovery_lead_is_speed_limited(self):
        r = self.recovery
        p = (26., 0., 8.)
        r.update(p, 1)
        self.assertLessEqual(math.dist(p, r.command(p)), .25)

    def test_second_breach_after_resume(self):
        r = self.recovery
        r.update((26, 0, 8), 1)
        r.update((22, 0, 8), 2)
        r.update((22, 0, 8), 5)
        self.assertEqual(r.update((-26, 0, 8), 10), 'recovering')
        self.assertGreaterEqual(r.target[0], r.fence.safe_low[0]+profile()['navigation']['tracking_margin'])


class EnvironmentTests(unittest.TestCase):
    def test_unsafe_later_region_fails_before_takeoff(self):
        cfg = profile()
        cfg['mission']['regions'] = [dict(name='safe'),dict(name='unsafe',wall_y=100.)]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'regions.yaml'
            path.write_text(json.dumps(cfg))
            with self.assertRaisesRegex(ValueError, 'Mission coverage'):
                load_config(path)
    def test_shell_profile_selects_renderer_without_shifting_geometry(self):
        for name, renderer in (('custom_map', 'gpu'), ('moroccan_mini_city', 'gpu'),
                               ('moroccan_mini_city_v2', 'gpu')):
            cfg = profile(name)
            result = subprocess.run([sys.executable, str(ROOT/'scripts/navigation/environment_config.py'),
                                     cfg['environment']['glb'], '--shell'], text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            lines = result.stdout.splitlines()
            self.assertEqual(len(lines), 13)
            self.assertEqual(lines[12], renderer)
            self.assertEqual(list(map(float, lines[3:6])), cfg['mission']['takeoff'])
            self.assertEqual(float(lines[11]), cfg['navigation']['inspection_distance'])

    def test_same_waypoint_is_environment_specific(self):
        point = (30., 0., 8.)
        self.assertEqual(validate_waypoint(*point, profile('moroccan_mini_city')).status, 'valid')
        result = validate_waypoint(*point, profile('moroccan_mini_city_v2'))
        self.assertEqual((result.status, result.point), ('corrected', (22.6, 0., 8.)))

    def test_glb_without_profile_cannot_disable_guard(self):
        node = Mock()
        node.has_parameter.return_value = True
        node.get_parameter.side_effect = lambda key: SimpleNamespace(
            value={'environment_config': '', 'environment_glb': 'city.glb'}[key])
        with self.assertRaisesRegex(ValueError, 'requires an explicit'):
            node_config(node)

    def test_legacy_launch_without_glb_remains_available(self):
        node = Mock()
        node.has_parameter.return_value = True
        node.get_parameter.return_value = SimpleNamespace(value='')
        self.assertIsNone(node_config(node))

    def test_invalid_mission_and_search_settings_fail_before_launch(self):
        cases = [('mission', 'alt_max', 100), ('mission', 'alt_min', 7),
                 ('mission', 'facade_x_max', 100), ('mission', 'wall_y', math.nan),
                 ('mission', 'takeoff', [0, 0, 3]),
                 ('navigation', 'ground_clearance', 5),
                 ('navigation', 'max_search_nodes', 0),
                 ('navigation', 'search_timeout', math.inf),
                 ('navigation', 'max_replan_attempts', True)]
        for section, key, value in cases:
            with self.subTest(section=section, key=key), tempfile.TemporaryDirectory() as d:
                cfg = profile()
                cfg[section][key] = value
                path = Path(d)/'invalid.yaml'
                path.write_text(json.dumps(cfg))
                with self.assertRaises(ValueError):
                    load_config(path)

    def test_auto_load_every_environment_and_switch(self):
        configs = [load_config(config_for_glb(n+'.glb')) for n in ('custom_map','moroccan_mini_city','moroccan_mini_city_v2')]
        self.assertEqual([c['environment']['name'] for c in configs], ['custom_map','moroccan_mini_city','moroccan_mini_city_v2'])
        self.assertNotEqual(configs[0]['geofence'], configs[2]['geofence'])
        self.assertNotEqual(configs[1]['map_pose'], configs[2]['map_pose'])

    def test_unknown_environment_fails_closed(self):
        with self.assertRaises(ValueError):
            config_for_glb('unknown.glb')

    def test_actual_glbs_have_safe_takeoff_and_inspection_endpoints(self):
        for name in ('custom_map', 'moroccan_mini_city', 'moroccan_mini_city_v2'):
            cfg = profile(name)
            source = ROOT/'gazebo_simulation/worlds'/cfg['environment']['glb']
            if not source.exists():
                if name == 'custom_map':
                    continue  # Original large asset is intentionally gitignored.
                self.fail(f'Missing asset {source}')
            obs = ObstacleMap(cfg, glb_boxes(source, cfg['map_pose'], cfg['world_to_odom']))
            m = cfg['mission']
            self.assertEqual(validate_waypoint(*m['takeoff'], cfg, obs).status, 'valid', name)
            start = tuple(m['takeoff'])
            for z in (m['alt_min'], m['alt_max']):
                for x in (m['facade_x_min'], m['facade_x_max']):
                    goal = (x, m['wall_y']-.25+m.get('facade_normal',[0,-1,0])[1]*cfg['navigation']['inspection_distance'], z)
                    target = (x, m['wall_y']-.25, z)
                    self.assertNotEqual(validate_waypoint(*goal, cfg, obs, target=target).status, 'rejected', (name, goal))
                    points = replan(start, goal, cfg, obs, target)
                    self.assertTrue(points, (name, goal))
                    for a,b in zip([start, *points], points):
                        self.assertTrue(obs.segment_free(a,b))
                    start = points[-1]

    def test_cli_v2_correction_and_auto_loading(self):
        result = subprocess.run([sys.executable, str(ROOT/'scripts/navigation/environment_config.py'),
            str(ROOT/'gazebo_simulation/worlds/environments/moroccan_mini_city_v2.glb'),
            '--validate', '26.3', '5.2', '8'], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('moroccan_mini_city_v2', result.stdout)
        self.assertIn("status='corrected'", result.stdout)
        self.assertIn('point=(22.6,', result.stdout)

    def test_only_saada_is_accepted_by_launcher(self):
        command = 'set -Eeuo pipefail; ROOT=$PWD; source scripts/simulation/select_environment.sh; select_inspection_environment'
        result = subprocess.run(['bash', '-c', command], cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.rstrip().endswith('residence_saada.glb'))
        old = ROOT/'gazebo_simulation/worlds/environments/moroccan_mini_city_v2.glb'
        result = subprocess.run(['bash','-c',
            'ROOT=$1; source scripts/simulation/select_environment.sh; select_inspection_environment "$2"',
            'test',str(ROOT),str(old)],cwd=ROOT,text=True,capture_output=True)
        self.assertNotEqual(result.returncode,0)

    def test_invalid_profile_refuses_unsafe_takeoff(self):
        cfg = profile()
        cfg['mission']['takeoff'] = [50, 0, 4]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'bad.yaml'
            path.write_text(json.dumps(cfg))
            with self.assertRaises(ValueError):
                load_config(path)


if __name__ == '__main__':
    unittest.main()
