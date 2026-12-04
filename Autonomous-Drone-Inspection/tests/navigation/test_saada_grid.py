"""Saada GUI grid is disabled persistently without modifying the world geometry."""
import copy
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/navigation'))
from safety.config import load_config
spec=importlib.util.spec_from_file_location('prepare_world',ROOT/'scripts/simulation/prepare_world.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


class SaadaGridTests(unittest.TestCase):
    def prepare(self,config,path):
        return m.prepare(ROOT/'gazebo_simulation/worlds/custom_inspection.sdf',path,config,
                         ROOT/'gazebo_simulation/worlds'/config['environment']['glb'],
                         'file:///unchanged_visual.glb','file:///unchanged_collision.glb')

    def test_both_saada_profiles_disable_grid(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ('residence_saada','residence_saada_multi'):
                c=load_config(ROOT/f'config/environments/{name}.yaml');target=Path(folder)/(name+'.sdf')
                result=self.prepare(c,target)
                self.assertFalse(result['gui_grid'])
                self.assertEqual(ET.parse(target).findtext('.//world/scene/grid'),'false')

    def test_only_scene_grid_changes_no_visual_or_collision_changes(self):
        c=load_config(ROOT/'config/environments/residence_saada.yaml')
        baseline=copy.deepcopy(c);baseline['rendering'].pop('gui_grid')
        with tempfile.TemporaryDirectory() as folder:
            before,after=Path(folder)/'before.sdf',Path(folder)/'after.sdf'
            self.prepare(baseline,before);self.prepare(c,after)
            a,b=ET.parse(before),ET.parse(after)
            scene=b.find('.//world/scene');scene.remove(scene.find('grid'))
            self.assertEqual(ET.tostring(a.getroot()),ET.tostring(b.getroot()))

    def test_reference_city_keeps_existing_grid_setting(self):
        c=load_config(ROOT/'config/environments/moroccan_mini_city_v2.yaml')
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'world.sdf';self.prepare(c,target)
            self.assertIsNone(ET.parse(target).find('.//world/scene/grid'))


if __name__=='__main__':unittest.main()
