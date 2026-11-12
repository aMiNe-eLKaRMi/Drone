#!/usr/bin/env python3
"""Compare the GLB source to the visual cache, including embedded payloads."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct


def inspect(path):
    with path.open('rb') as stream:
        magic,version,total=struct.unpack('<4sII',stream.read(12))
        if magic != b'glTF' or version != 2 or total != path.stat().st_size:
            raise ValueError('Invalid GLB 2.0')
        size,kind=struct.unpack('<II',stream.read(8));doc=json.loads(stream.read(size))
        size,kind=struct.unpack('<II',stream.read(8));binary=stream.read(size)
    def digest_view(index):
        v=doc['bufferViews'][index];start=v.get('byteOffset',0)
        return hashlib.sha256(binary[start:start+v['byteLength']]).hexdigest()
    images=[digest_view(im['bufferView']) for im in doc.get('images',[])]
    accessors=[]
    for a in doc['accessors']:
        accessors.append(dict(descriptor=a,buffer_sha256=digest_view(a['bufferView'])))
    triangles=sum(doc['accessors'][p['indices']]['count']//3 if 'indices' in p else
                  doc['accessors'][p['attributes']['POSITION']]['count']//3
                  for m in doc['meshes'] for p in m['primitives'] if p.get('mode',4)==4)
    validation=dict(normal_vectors=0,nonfinite_normals=0,max_normal_length_error=0.,uv_vectors=0,nonfinite_uvs=0)
    visited=set()
    for mesh in doc['meshes']:
        for primitive in mesh['primitives']:
            for semantic,index in primitive['attributes'].items():
                if (semantic!='NORMAL' and not semantic.startswith('TEXCOORD_')) or index in visited:continue
                visited.add(index);a=doc['accessors'][index]
                if a['componentType']!=5126:continue
                count=3 if semantic=='NORMAL' else 2
                view=doc['bufferViews'][a['bufferView']];stride=view.get('byteStride',count*4)
                start=view.get('byteOffset',0)+a.get('byteOffset',0)
                for i in range(a['count']):
                    values=struct.unpack_from('<'+'f'*count,binary,start+i*stride)
                    finite=all(math.isfinite(v) for v in values)
                    if semantic=='NORMAL':
                        validation['normal_vectors']+=1
                        validation['nonfinite_normals']+=not finite
                        if finite:validation['max_normal_length_error']=max(validation['max_normal_length_error'],abs(math.sqrt(sum(v*v for v in values))-1))
                    else:
                        validation['uv_vectors']+=1;validation['nonfinite_uvs']+=not finite
    return dict(nodes=doc['nodes'],scenes=doc['scenes'],accessors=accessors,meshes=doc['meshes'],
                materials=doc.get('materials',[]),textures=doc.get('textures',[]),samplers=doc.get('samplers',[]),
                image_hashes=images,triangles=triangles,bytes=path.stat().st_size,attribute_validation=validation)


def compare(source,prepared):
    a,b=inspect(source),inspect(prepared)
    return dict(source=str(source),prepared=str(prepared),source_bytes=a['bytes'],prepared_bytes=b['bytes'],
        source_triangles=a['triangles'],prepared_triangles=b['triangles'],
        source_attribute_validation=a['attribute_validation'],prepared_attribute_validation=b['attribute_validation'],
        identical={key:a[key]==b[key] for key in ('nodes','scenes','accessors','meshes','materials','textures','samplers','image_hashes')})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('prepared',type=Path)
    p.add_argument('--output',type=Path);a=p.parse_args();r=compare(a.source,a.prepared)
    text=json.dumps(r,indent=2)+'\n'
    if a.output:a.output.write_text(text)
    print(text)
