#!/usr/bin/env python3
"""Repack a GLB with bounded embedded textures; preserve geometry and materials."""
import argparse
import io
import json
import struct
import hashlib
import sys
import re
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'navigation'))
from safety.obstacles import multiply, transform


# The six Enduit primitives used only by Saada's roof/parapet detail meshes
# have UVs into the black, unused part of the per-building Details atlas.
# Use the matching plaster albedo as a flat linear PBR factor for those faces;
# all facade, window, wood, metal, rust, texture, and collision data is retained.
PARAPET_ENDUIT_BASE_COLOR = [0.716, 0.680, 0.627, 1.0]


def fix_parapet_enduit_materials(document):
    """Replace black-atlas sampling on the small Enduit parapet submeshes."""
    changed = []
    for node in document.get('nodes', []):
        if not re.fullmatch(r'Details_preview_B\d{3}', node.get('name', '')):
            continue
        if 'mesh' not in node:
            continue
        for primitive in document['meshes'][node['mesh']].get('primitives', []):
            material_index = primitive.get('material')
            if material_index is None:
                continue
            material = document.get('materials', [])[material_index]
            if not material.get('name', '').startswith('Enduit_'):
                continue
            pbr = material.get('pbrMetallicRoughness', {})
            if 'baseColorTexture' not in pbr:
                continue
            # Materials can be shared by facade meshes. Clone before changing
            # the detail primitive so the correction cannot recolor other faces.
            material = json.loads(json.dumps(material))
            material['name'] = material.get('name', 'Enduit') + '_parapet_flat'
            pbr = material.setdefault('pbrMetallicRoughness', {})
            del pbr['baseColorTexture']
            pbr['baseColorFactor'] = list(PARAPET_ENDUIT_BASE_COLOR)
            document['materials'].append(material)
            primitive['material'] = len(document['materials']) - 1
            changed.append(dict(node=node['name'], material=material['name']))
    return changed


def orient_flat_roads_up(document, stream, binary_start):
    """Fix Saada's Y-up road sheets; leave positions, UVs and shared data intact."""
    replacements, changes = {}, []
    def values(index, width):
        a=document['accessors'][index];view=document['bufferViews'][a['bufferView']]
        code={5121:'B',5123:'H',5125:'I',5126:'f'}[a['componentType']]
        fmt='<'+code*width;size=struct.calcsize(fmt)
        stream.seek(binary_start+view.get('byteOffset',0))
        raw=stream.read(view['byteLength']);start=a.get('byteOffset',0)
        return [struct.unpack_from(fmt,raw,start+i*view.get('byteStride',size)) for i in range(a['count'])]
    def clone(index, raw, target):
        view=len(document['bufferViews'])
        document['bufferViews'].append(dict(buffer=0,byteOffset=0,byteLength=len(raw),target=target))
        replacements[view]=raw
        accessor=dict(document['accessors'][index],bufferView=view,byteOffset=0)
        document['accessors'].append(accessor)
        return len(document['accessors'])-1
    for node in document['nodes']:
        if not re.fullmatch(r'Rue_courbe_\d+',node.get('name','')) or 'mesh' not in node:continue
        if any(k in node for k in ('matrix','translation','rotation','scale')):
            raise ValueError('Road orientation correction requires identity road node transforms')
        for primitive in document['meshes'][node['mesh']]['primitives']:
            if primitive.get('mode',4)!=4 or 'TANGENT' in primitive['attributes']:
                raise ValueError('Expected a static triangle road without tangent-space maps')
            position=document['accessors'][primitive['attributes']['POSITION']]
            if position['componentType']!=5126 or abs(position['max'][1]-position['min'][1])>1e-7:
                raise ValueError('Expected a horizontal Y-up road sheet')
            points=values(primitive['attributes']['POSITION'],3)
            indices=[v[0] for v in values(primitive['indices'],1)]
            flipped=0
            for i in range(0,len(indices),3):
                a,b,c=[points[j] for j in indices[i:i+3]]
                normal_y=(b[2]-a[2])*(c[0]-a[0])-(b[0]-a[0])*(c[2]-a[2])
                if normal_y < -1e-10:
                    indices[i+1],indices[i+2]=indices[i+2],indices[i+1];flipped+=1
            if not flipped:continue
            original_index=primitive['indices'];original_normal=primitive['attributes']['NORMAL']
            code={5121:'B',5123:'H',5125:'I'}[document['accessors'][original_index]['componentType']]
            primitive['indices']=clone(original_index,struct.pack('<'+code*len(indices),*indices),34963)
            normals=document['accessors'][original_normal]
            if normals['componentType']!=5126:raise ValueError('Expected FLOAT normals')
            primitive['attributes']['NORMAL']=clone(original_normal,struct.pack('<fff',0,1,0)*normals['count'],34962)
            updated_normal=document['accessors'][primitive['attributes']['NORMAL']]
            for bound in ('min','max'):
                if bound in updated_normal:updated_normal[bound]=[0,1,0]
            changes.append(dict(node=node['name'],triangles_flipped=flipped,height_gltf_y=position['min'][1],
                                original_indices=original_index,new_indices=primitive['indices'],
                                original_normals=original_normal,new_normals=primitive['attributes']['NORMAL']))
    return replacements,changes


def deduplicate_identical(document, stream, binary_start):
    """Remove only opaque draw copies with identical payloads and world pose.

    Material names and texture table indices are not visual differences. UVs,
    normals, indices, textures, PBR parameters and hierarchy transforms are.
    Nodes and their business properties remain present even when mesh is removed.
    """
    hashes = {}
    def view_hash(index):
        if index not in hashes:
            view=document['bufferViews'][index]
            stream.seek(binary_start+view.get('byteOffset',0))
            hashes[index]=hashlib.sha256(stream.read(view['byteLength'])).hexdigest()
        return hashes[index]
    def accessor(index):
        a=dict(document['accessors'][index]);view=a.pop('bufferView')
        return dict(descriptor=a,payload=view_hash(view),
                    byte_stride=document['bufferViews'][view].get('byteStride'))
    def texture(index):
        t=dict(document['textures'][index]);source=t.pop('source',None)
        if source is None:raise ValueError('Cannot deduplicate extension-only textures')
        image=document['images'][source]
        sampler=document.get('samplers',[])[t.pop('sampler')] if 'sampler' in t else {}
        return dict(texture=t,image=view_hash(image['bufferView']),sampler=sampler)
    def normalize(value,key=''):
        if isinstance(value,dict):
            return {k:(texture(v) if k=='index' and key.endswith('Texture') else normalize(v,k))
                    for k,v in value.items()}
        if isinstance(value,list):return [normalize(v) for v in value]
        return value
    candidates=[]
    def visit(index,parent,seen_nodes):
        if index in seen_nodes:raise ValueError('Cyclic GLB hierarchy')
        n=document['nodes'][index]
        local=([[n['matrix'][j*4+i] for j in range(4)] for i in range(4)] if 'matrix' in n else
               transform(n.get('translation',(0,0,0)),n.get('rotation',(0,0,0,1)),n.get('scale',(1,1,1))))
        matrix=multiply(parent,local)
        if 'mesh' in n and not n.get('children') and not any(k in n for k in ('skin','weights','extensions')):
            primitives=[]
            for p in document['meshes'][n['mesh']]['primitives']:
                m=dict(document.get('materials',[])[p['material']]) if 'material' in p else {}
                if m.get('alphaMode','OPAQUE')!='OPAQUE':break
                m.pop('name',None)
                primitives.append(dict(mode=p.get('mode',4), material=normalize(m),
                    attributes={k:accessor(v) for k,v in p['attributes'].items()},
                    indices=accessor(p['indices']) if 'indices' in p else None,
                    other={k:v for k,v in p.items() if k not in ('mode','material','attributes','indices')}))
            else:
                signature=json.dumps(dict(pose=matrix,primitives=primitives),sort_keys=True)
                candidates.append((index,hashlib.sha256(signature.encode()).hexdigest()))
        for child in n.get('children',[]):visit(child,matrix,seen_nodes|{index})
    for index in document['scenes'][document.get('scene',0)].get('nodes',[]):visit(index,transform(),set())
    seen,removed={},[]
    # Keep the source Facade identity in preference to its Doublage copy.
    for index,key in sorted(candidates,key=lambda item:document['nodes'][item[0]].get('name','').startswith('Doublage_')):
        node=document['nodes'][index]
        if key in seen:
            removed.append(dict(removed=node.get('name',str(index)),kept=seen[key]))
            del node['mesh']
        else:seen[key]=node.get('name',str(index))
    used=sorted({n['mesh'] for n in document['nodes'] if 'mesh' in n})
    mapping={old:new for new,old in enumerate(used)}
    document['meshes']=[document['meshes'][i] for i in used]
    for n in document['nodes']:
        if 'mesh' in n:n['mesh']=mapping[n['mesh']]
    return removed


def prepare(source, target, limit, deduplicate_ground=False, deduplicate_draws=False, orient_roads=False):
    with source.open('rb') as stream:
        magic, version, _ = struct.unpack('<4sII', stream.read(12))
        if (magic, version) != (b'glTF', 2):
            raise ValueError('Expected a GLB version 2')
        size, kind = struct.unpack('<II', stream.read(8))
        if kind != 0x4E4F534A:
            raise ValueError('Missing JSON chunk')
        document = json.loads(stream.read(size))
        size, kind = struct.unpack('<II', stream.read(8))
        if kind != 0x004E4942 or len(document['buffers']) != 1:
            raise ValueError('Expected one embedded binary buffer')
        binary_start = stream.tell()
        removed=[]
        fixed_parapets = fix_parapet_enduit_materials(document)
        if fixed_parapets:
            print('Fixed black atlas sampling on parapet Enduit materials: '
                  + ', '.join(item['material'] for item in fixed_parapets), flush=True)
        if deduplicate_draws:
            removed=deduplicate_identical(document,stream,binary_start)
            print(f'Removed {len(removed)} identical opaque draw copies',flush=True)
        if deduplicate_ground:
            # Only remove identical opaque, flat geometry at identical poses.
            # Keep node indices/children stable; the original GLB stays untouched.
            seen = {}
            for node in document.get('nodes', []):
                if 'mesh' not in node or node.get('children'):
                    continue
                mesh = document['meshes'][node['mesh']]
                if len(mesh['primitives']) != 1:
                    continue
                primitive = mesh['primitives'][0]
                position = document['accessors'][primitive['attributes']['POSITION']]
                material = document.get('materials', [])[primitive['material']]
                if (position.get('count', 0) > 16 or 'min' not in position
                        or position['min'][1] != position['max'][1]
                        or material.get('alphaMode', 'OPAQUE') != 'OPAQUE'):
                    continue
                view = document['bufferViews'][position['bufferView']]
                stream.seek(binary_start + view.get('byteOffset', 0))
                signature = (json.dumps({k: node[k] for k in ('matrix', 'translation', 'rotation', 'scale') if k in node}, sort_keys=True),
                             hashlib.sha256(stream.read(view['byteLength'])).hexdigest())
                if signature in seen:
                    print(f"Removed duplicate ground: {node.get('name')} (kept {seen[signature]})", flush=True)
                    del node['mesh']
                else:
                    seen[signature] = node.get('name', 'ground')
        replacements = {}
        road_changes=[]
        if orient_roads:
            replacements,road_changes=orient_flat_roads_up(document,stream,binary_start)
            print(f'Oriented {len(road_changes)} road sheets upwards; heights unchanged',flush=True)
        for image in document.get('images', []):
            if 'bufferView' not in image:
                raise ValueError('External images are not supported')
            index = image['bufferView']
            view = document['bufferViews'][index]
            stream.seek(binary_start + view.get('byteOffset', 0))
            original = stream.read(view['byteLength'])
            if image['mimeType']=='image/png' and original[:8]==b'\x89PNG\r\n\x1a\n':
                before=struct.unpack('>II',original[16:24])
                if max(before)<=limit:
                    replacements[index]=original
                    continue
            from PIL import Image
            with Image.open(io.BytesIO(original)) as texture:
                before = texture.size
                if max(before) <= limit:
                    replacements[index] = original
                    print(f'Texture {index}: {before} preserved byte-for-byte', flush=True)
                    continue
                texture.thumbnail((limit, limit), Image.Resampling.LANCZOS)
                output = io.BytesIO()
                if image['mimeType'] == 'image/jpeg':
                    texture.convert('RGB').save(output, 'JPEG', quality=95)
                else:
                    texture.save(output, 'PNG')
                replacements[index] = output.getvalue()
                print(f'Texture {index}: {before} -> {texture.size}', flush=True)
        packed = bytearray()
        for index, view in enumerate(document['bufferViews']):
            if view.get('buffer', 0) != 0:
                raise ValueError('External buffers are not supported')
            stream.seek(binary_start + view.get('byteOffset', 0))
            data = replacements.get(index)
            if data is None:
                data = stream.read(view['byteLength'])
            packed.extend(b'\0' * (-len(packed) % 4))
            view['byteOffset'] = len(packed)
            view['byteLength'] = len(data)
            packed.extend(data)
    document['buffers'][0]['byteLength'] = len(packed)
    metadata = json.dumps(document, separators=(',', ':')).encode()
    metadata += b' ' * (-len(metadata) % 4)
    packed.extend(b'\0' * (-len(packed) % 4))
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix('.partial')
    with temporary.open('wb') as stream:
        stream.write(struct.pack('<4sII', b'glTF', 2, 28 + len(metadata) + len(packed)))
        stream.write(struct.pack('<II', len(metadata), 0x4E4F534A))
        stream.write(metadata)
        stream.write(struct.pack('<II', len(packed), 0x004E4942))
        stream.write(packed)
    temporary.replace(target)
    if deduplicate_draws:
        target.with_suffix('.dedup.json').write_text(json.dumps(removed,indent=2)+'\n')
    if orient_roads:
        target.with_suffix('.roads.json').write_text(json.dumps(road_changes,indent=2)+'\n')
    print(f'GLB ready: {target} ({target.stat().st_size / 1024**2:.1f} MiB)', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('target', type=Path)
    parser.add_argument('--texture-size', type=int, default=1024)
    parser.add_argument('--deduplicate-ground', action='store_true')
    parser.add_argument('--deduplicate-identical', action='store_true', help='Remove only opaque, pixel-identical coincident draw copies')
    parser.add_argument('--orient-roads-up', action='store_true', help='Correct horizontal Saada road winding/normals without moving vertices')
    args = parser.parse_args()
    if args.texture_size < 64:
        parser.error('--texture-size must be at least 64')
    if args.source.resolve() == args.target.resolve():
        parser.error('Source and target must differ')
    prepare(args.source, args.target, args.texture_size, args.deduplicate_ground, args.deduplicate_identical, args.orient_roads_up)
