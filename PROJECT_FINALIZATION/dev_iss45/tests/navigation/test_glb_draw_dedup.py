"""Prove that only the identical opaque Saada facade copies are removed."""
import importlib.util
import json
from pathlib import Path
import struct
import unittest

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('prepare_glb',ROOT/'scripts/simulation/prepare_glb.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


def read(path):
    stream=path.open('rb');stream.read(12);size,kind=struct.unpack('<II',stream.read(8))
    document=json.loads(stream.read(size));stream.read(8)
    return stream,document,stream.tell()


class DrawDedupTests(unittest.TestCase):
    def test_all_64_copies_match_without_discarding_unique_nodes_or_materials(self):
        path=ROOT/'gazebo_simulation/worlds/environments/residence_saada.glb'
        stream,doc,offset=read(path)
        try:
            original_names=[n['name'] for n in doc['nodes']]
            materials=json.dumps(doc['materials'],sort_keys=True)
            removed=m.deduplicate_identical(doc,stream,offset)
            self.assertEqual(len(removed),64)
            self.assertTrue(all(r['removed'].startswith('Doublage_') and r['kept'].startswith('Facade_') for r in removed))
            self.assertEqual([n['name'] for n in doc['nodes']],original_names)
            self.assertEqual(json.dumps(doc['materials'],sort_keys=True),materials)
            self.assertTrue(all('mesh' in n for n in doc['nodes'] if n['name'].startswith(('Facade_','Details_'))))
        finally:stream.close()

    def test_material_difference_prevents_removal(self):
        stream,doc,offset=read(ROOT/'gazebo_simulation/worlds/environments/residence_saada.glb')
        try:
            node=next(n for n in doc['nodes'] if n['name']=='Doublage_preview_B000_0')
            material=doc['meshes'][node['mesh']]['primitives'][0]['material']
            doc['materials'][material]['pbrMetallicRoughness']['roughnessFactor']=.1234
            removed=m.deduplicate_identical(doc,stream,offset)
            self.assertNotIn('Doublage_preview_B000_0',[r['removed'] for r in removed])
            self.assertIn('mesh',node)
        finally:stream.close()

    def test_reference_city_has_no_duplicate_draws(self):
        stream,doc,offset=read(ROOT/'gazebo_simulation/worlds/environments/moroccan_mini_city_v2.glb')
        try:self.assertEqual(m.deduplicate_identical(doc,stream,offset),[])
        finally:stream.close()


if __name__=='__main__':unittest.main()
