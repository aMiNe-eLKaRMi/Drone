"""The fluid inspection profile reduces sensor load without reducing image detail."""
import unittest

from scripts.simulation.camera_profiles import settings


class CameraProfileTests(unittest.TestCase):
    def test_fluid_inspection_keeps_resolution_and_uses_freshness_safe_rate(self):
        profile = settings(camera='inspection', quality='fluide')
        self.assertEqual((profile['width'], profile['height']), (1280, 720))
        self.assertEqual(profile['yolo_image_size'], 640)
        self.assertEqual(profile['update_rate'], 4)

    def test_quality_profile_keeps_its_existing_resolution_and_rate(self):
        profile = settings(camera='inspection', quality='qualite')
        self.assertEqual((profile['width'], profile['height']), (1920, 1080))
        self.assertEqual(profile['update_rate'], 5)


if __name__ == '__main__':
    unittest.main()
