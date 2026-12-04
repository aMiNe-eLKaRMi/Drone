"""Road height is preserved while correcting its front face, with shared data safe."""
import copy
import importlib.util
import io
import json
from pathlib import Path
import struct
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/analysis'))
from probe_glb_support import probe
spec=importlib.util.spec_from_file_location('prepare_glb',ROOT/'scripts/simulation/prepare_glb.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


class RoadOrientationTests(unittest.TestCase):
    def test_downward_road_fixture_flips_without_overwriting_shared_indices(self):
        raw=struct.pack('<12f',0,0,0,1,0,0,1,0,1,0,0,1)+struct.pack('<6H',0,1,2,0,2,3)+struct.pack('<12f',*([0,-1,0]*4))
        doc=dict(nodes=[dict(name='Rue_courbe_0',mesh=0)],
            meshes=[dict(primitives=[dict(attributes=dict(POSITION=0,NORMAL=2),indices=1)])],
            accessors=[dict(bufferView=0,componentType=5126,count=4,min=[0,0,0],max=[1,0,1]),
                       dict(bufferView=1,componentType=5123,count=6),dict(bufferView=2,componentType=5126,count=4)],
            bufferViews=[dict(byteOffset=0,byteLength=48),dict(byteOffset=48,byteLength=12),dict(byteOffset=60,byteLength=48)])
        before=copy.deepcopy(doc)
        replacements,changes=m.orient_flat_roads_up(doc,io.BytesIO(raw),0)
        self.assertEqual(changes[0]['triangles_flipped'],2)
        self.assertEqual(doc['accessors'][:3],before['accessors'])
        self.assertEqual(doc['bufferViews'][:3],before['bufferViews'])
        self.assertNotEqual(changes[0]['new_indices'],changes[0]['original_indices'])

    def load(self,name='residence_saada'):
        path=ROOT/f'gazebo_simulation/worlds/environments/{name}.glb'
        stream=path.open('rb');stream.read(12);size,kind=struct.unpack('<II',stream.read(8))
        doc=json.loads(stream.read(size));stream.read(8)
        return stream,doc,stream.tell()

    def test_already_exported_roads_preserve_positions_and_materials(self):
        stream,doc,start=self.load()
        try:
            before=copy.deepcopy(doc)
            replacements,changes=m.orient_flat_roads_up(doc,stream,start)
            self.assertEqual(len(changes),0)
            self.assertEqual(replacements,{})
            self.assertEqual(doc['accessors'][:len(before['accessors'])],before['accessors'])
            self.assertEqual(doc['bufferViews'][:len(before['bufferViews'])],before['bufferViews'])
            self.assertEqual(doc['nodes'],before['nodes'])
            self.assertEqual(doc['materials'],before['materials'])
            self.assertEqual(doc['images'],before['images'])
            for a,b in zip(before['meshes'],doc['meshes']):
                for p,q in zip(a['primitives'],b['primitives']):
                    self.assertEqual(p['attributes']['POSITION'],q['attributes']['POSITION'])
                    self.assertEqual(p['attributes'].get('TEXCOORD_0'),q['attributes'].get('TEXCOORD_0'))
            # The three roads shared one index accessor. It must NOT be edited
            # in place because unrelated meshes may also use those triangles.
            self.assertEqual(len({c['original_indices'] for c in changes}),0)
            self.assertEqual(len({c['new_indices'] for c in changes}),0)
            for change in changes:
                a=doc['accessors'][change['new_normals']]
                raw=replacements[a['bufferView']]
                self.assertEqual(list(struct.iter_unpack('<fff',raw)),[(0.,1.,0.)]*4)
                self.assertAlmostEqual(change['height_gltf_y'],.012,places=6)
        finally:stream.close()

    def test_exported_roads_are_above_terrain_and_face_up(self):
        path=ROOT/'gazebo_simulation/worlds/environments/residence_saada.glb'
        pose=[0,0,0,1.5707963267948966,0,0]
        for y in (-29.5,0.,29.5):
            hits=probe(path,pose,0,y)
            road=next(h for h in hits if h['node'].startswith('Rue_courbe_'))
            terrain=max(h['z'] for h in hits if h['node']=='Terrain')
            self.assertAlmostEqual(road['z']-terrain,.017,places=6)
            self.assertEqual(road['normal_z_sign'],1)

    def test_reference_city_unchanged(self):
        stream,doc,start=self.load('moroccan_mini_city_v2')
        try:self.assertEqual(m.orient_flat_roads_up(doc,stream,start),({},[]))
        finally:stream.close()


if __name__=='__main__':unittest.main()
