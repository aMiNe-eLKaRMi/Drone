"""An origin shift must preserve every physical clearance and mission target."""
import copy
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('align_navigation_frame', ROOT/'scripts/simulation/align_navigation_frame.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class AlignmentTests(unittest.TestCase):
    def test_pose_pairing_rejects_stale_samples_and_mixes_no_clock_domains(self):
        q=(0,0,0,1)
        local=[(10.,(.1,-.05,2.),q),(10.2,(.2,-.05,2.1),q),(12.,(0,0,0),q)]
        world=[(10.04,(-36,-31,-.017),q),(10.23,(-36,-31,-.017),q)]
        pairs=module.synchronized_pairs(local,world)
        self.assertEqual(len(pairs),2)
        self.assertLessEqual(max(abs(a[0]-b[0]) for a,b in pairs),.1)
        self.assertEqual(module.synchronized_pairs(local,[]),[])

    def test_saada_reported_translation_is_expected_for_remote_spawn(self):
        from safety.config import load_config
        from safety.obstacles import ObstacleMap, glb_boxes
        from safety.validation import validate_waypoint
        config = load_config(ROOT/'config/environments/residence_saada.yaml')
        offset = (-53.971407598350275, 44.108641998231032, .2818265492744776)
        module.validate_translation(config, offset, (54., -44., .27))
        shifted = module.align(copy.deepcopy(config), offset)
        self.assertAlmostEqual(shifted['mission']['takeoff'][0], .028592401649725)
        self.assertAlmostEqual(shifted['mission']['takeoff'][1], .108641998231032)
        boxes = glb_boxes(ROOT/'gazebo_simulation/worlds'/config['environment']['glb'],
                          shifted['map_pose'], shifted['world_to_odom'])
        self.assertEqual(validate_waypoint(*shifted['mission']['takeoff'], shifted,
                         ObstacleMap(shifted, boxes)).status, 'valid')

    def test_translation_rejects_wrong_spawn_and_estimator_outliers(self):
        config = dict(spawn_pose=[-36., -31., .55, 0, 0, 0])
        with self.assertRaisesRegex(RuntimeError, 'not near configured spawn'):
            module.validate_translation(config, (36.,31.,.2), (0.,0.,.3))
        with self.assertRaisesRegex(RuntimeError, 'relative to spawn'):
            module.validate_translation(config, (80.,31.,.2), (-36.,-31.,.3))
        with self.assertRaisesRegex(RuntimeError, 'Nonfinite'):
            module.validate_translation(config, (float('nan'),31.,.2), (-36.,-31.,.3))

    def test_origin_spawn_keeps_existing_tolerance(self):
        config = dict(spawn_pose=[0, 0, .55, 0, 0, 0])
        module.validate_translation(config, (.2,-.1,1.2), (0,0,.3))
        with self.assertRaisesRegex(RuntimeError, 'relative to spawn'):
            module.validate_translation(config, (10.,0.,0.), (0,0,.3))

    def test_translation_preserves_geometry_and_clearances_for_all_maps(self):
        from safety.config import load_config
        from safety.obstacles import ObstacleMap, glb_boxes
        from safety.validation import validate_waypoint
        for path in (ROOT/'config/environments').glob('*.yaml'):
            with self.subTest(profile=path.stem):
                original = load_config(path)
                shifted = module.align(copy.deepcopy(original), (.2, -.1, 1.2))
                delta = (.2, -.1, 1.2)
                self.assertEqual(shifted['map_pose'], original['map_pose'])
                self.assertEqual(shifted['spawn_pose'], original['spawn_pose'])
                self.assertEqual(shifted['navigation'], original['navigation'])
                for a, b, d in zip(original['mission']['takeoff'], shifted['mission']['takeoff'], delta):
                    self.assertAlmostEqual(b-a, d)
                source = ROOT/'gazebo_simulation/worlds'/original['environment']['glb']
                if source.exists():
                    boxes = glb_boxes(source, shifted['map_pose'], shifted['world_to_odom'])
                    obstacles = ObstacleMap(shifted, boxes)
                    self.assertEqual(validate_waypoint(*shifted['mission']['takeoff'], shifted, obstacles).status, 'valid')
                restored = module.align(shifted, original['world_to_odom'])
                for key in ('ground_z',):
                    self.assertAlmostEqual(restored[key], original[key])
                for key in original['geofence']:
                    self.assertAlmostEqual(restored['geofence'][key], original['geofence'][key])
