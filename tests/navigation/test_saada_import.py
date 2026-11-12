"""Protect the active scene from invalid or partially imported Saada generations."""
import importlib.util
import json
import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/simulation'))
spec = importlib.util.spec_from_file_location('import_saada', ROOT/'scripts/simulation/import_saada.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def geometry_fixture(path):
    # Bounds-only fixture for the static AABB parser, never a renderable asset.
    document = dict(asset=dict(version='2.0'), scene=0, scenes=[dict(nodes=[0,1,2])],
        nodes=[dict(name='Drone_Landing_Pad',mesh=0), dict(name='Drone_Pad_H.002',mesh=1),
               dict(name='Facade_preview_B012_3',mesh=2)],
        meshes=[dict(primitives=[dict(attributes=dict(POSITION=i), material=0)]) for i in range(3)],
        materials=[dict(name='Enduit')], accessors=[
            dict(min=[53.25,.025,43.25],max=[54.75,.025,44.75]),
            dict(min=[53.9,.026,43.97],max=[54.1,.028,44.03]),
            dict(min=[44,0,38],max=[44,12,50])])
    raw=json.dumps(document).encode(); raw+=b' '*((-len(raw))%4)
    path.write_bytes(struct.pack('<4sII',b'glTF',2,20+len(raw))+struct.pack('<II',len(raw),0x4E4F534A)+raw)


class SaadaImportTests(unittest.TestCase):
    def source(self):
        return dict(drone_home=dict(reference='SAADA-DRONE-H',coordinate_frame='blender_world_z_up',
                                   pad_center_m=[54.,-44.,.025]))

    def test_home_uses_generated_collision_top_not_visual_height(self):
        cfg=module.load_config(ROOT/'config/environments/residence_saada.yaml')
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder); glb=p/'test.glb'; geometry_fixture(glb)
            home=module.home_geometry(glb,self.source(),cfg,p)
        for actual, expected in zip(home['pad_center_world_m'],[54,-44,.025]):
            self.assertAlmostEqual(actual,expected)
        self.assertAlmostEqual(home['collision_surface_world_z'],.033)
        self.assertAlmostEqual(home['spawn_world_m'][2],.310)
        self.assertFalse(home['runtime_gazebo_verified'])

    def test_wrong_json_home_is_rejected(self):
        cfg=module.load_config(ROOT/'config/environments/residence_saada.yaml')
        source=self.source();source['drone_home']['pad_center_m'][0]+=1
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);glb=p/'test.glb';geometry_fixture(glb)
            with self.assertRaisesRegex(ValueError,'pad mismatch'):
                module.home_geometry(glb,source,cfg,p)

    def test_apply_never_installs_a_white_glb(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);glb=p/'residence_preview.glb';geometry_fixture(glb)
            (p/'residence_preview.blend').write_bytes(b'fixture')
            source=self.source();source['buildings']=[dict(center=[36,-44,0],source_building_id='preview_B012',
                reference='B13',common_zones=[dict(type='façade',side=3,reference='F4')]) for _ in range(16)]
            (p/'residia_preview.json').write_text(json.dumps(source))
            report=p/'report.json'
            with patch.object(sys,'argv',['import_saada',str(p),'--glb',glb.name,'--apply','--report',str(report)]), \
                    patch.object(module,'install') as install, patch.object(module,'geometric_routes',return_value={}):
                with self.assertRaises(SystemExit) as result:
                    module.main()
                self.assertEqual(result.exception.code,1)
                install.assert_not_called()
            self.assertIn('sans couleurs',json.loads(report.read_text())['errors'][0])

    def test_install_archives_previous_files_and_preserves_unrelated_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source=root/'incoming';stage=root/'stage'
            source.mkdir();stage.mkdir()
            active=root/'gazebo_simulation/worlds/environments';active.mkdir(parents=True)
            config=root/'config/environments';config.mkdir(parents=True)
            for name in ('residence_saada.glb','residia_preview.json','residence_saada.metadata.json'):
                (active/name).write_bytes(b'previous')
            (config/'residence_saada.yaml').write_text('previous config')
            unrelated=root/'rosbags/map_cache/unrelated.glb';unrelated.parent.mkdir(parents=True)
            unrelated.write_bytes(b'other scene')
            incoming=source/'colored.glb';incoming.write_bytes(b'validated fixture')
            for name in ('residia_preview.json','metadata.json','preview_inspection.json'):
                (source/name).write_text('{"generation":"new"}')
            for name in ('environment.metadata.json','navigation_config.yaml'):
                (stage/name).write_text('{}')
            report=dict(source_sha256={})
            with patch.object(module,'ROOT',root):
                module.install(source,incoming,stage,dict(_path='/temporary/config',drone_home={}),report)
            self.assertTrue(report['installed'])
            self.assertEqual((active/'residence_saada.glb').read_bytes(),b'validated fixture')
            self.assertEqual(json.loads((active/'residia_preview.json').read_text())['generation'],'new')
            self.assertNotIn('_path',json.loads((config/'residence_saada.yaml').read_text()))
            saved=Path(report['backup'])/'gazebo_simulation/worlds/environments/residence_saada.glb'
            self.assertEqual(saved.read_bytes(),b'previous')
            self.assertEqual(unrelated.read_bytes(),b'other scene')


if __name__ == '__main__':
    unittest.main()
