import importlib.util
import math
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('camera_profiles', ROOT/'scripts/simulation/camera_profiles.py')
profiles = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profiles)


class CameraProfilesTests(unittest.TestCase):
    def test_rgbd_extrinsics_and_physics_survive_all_profiles(self):
        source = ROOT/'gazebo_simulation/models/x500_depth/model.sdf'
        original = ET.parse(source)
        for camera in ('inspection', 'exploration'):
            for quality in ('fluide', 'qualite'):
                cfg = profiles.settings(camera, quality)
                with tempfile.TemporaryDirectory() as folder:
                    target = Path(folder)/'model.sdf'
                    profiles.configure(source, target, cfg)
                    tree = ET.parse(target)
                for path in ('.//inertial', './/joint', './/link/pose', './/sensor/pose'):
                    self.assertEqual(ET.tostring(tree.find(path)), ET.tostring(original.find(path)))
                c = tree.find('.//sensor/camera')
                width = int(c.findtext('image/width'))
                self.assertAlmostEqual(width/(2*math.tan(float(c.findtext('horizontal_fov'))/2)), cfg['fx'])
                self.assertGreater(float(c.findtext('clip/far')), 100)
                self.assertEqual(float(c.findtext('depth_camera/clip/far')), 19.1)

    def test_exploration_can_frame_source_building_at_proposed_distance(self):
        cfg = profiles.settings('exploration', 'fluide')
        width = 2*9.7*math.tan(cfg['horizontal_fov']/2)
        self.assertGreater(width, 16.684)
        self.assertGreater(width*cfg['height']/cfg['width'], 12.228)

    def test_invalid_profile_fails(self):
        with self.assertRaises(ValueError):
            profiles.settings('unknown')

    def test_reference_matches_original_projection(self):
        source = ET.parse(ROOT/'gazebo_simulation/models/x500_depth/model.sdf')
        cfg = profiles.settings('reference')
        self.assertEqual(cfg['horizontal_fov'], float(source.findtext('.//camera/horizontal_fov')))
        self.assertEqual(cfg['far'], float(source.findtext('.//camera/clip/far')))
        self.assertEqual(cfg['width'], int(source.findtext('.//camera/image/width')))
