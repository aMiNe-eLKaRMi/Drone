#!/usr/bin/env python3
"""Intersect the world vertical line below a spawn with original GLB triangles."""
import argparse
import itertools
import json
from pathlib import Path
import struct
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'navigation'))
from safety.config import load_config
from safety.obstacles import multiply,transform,pose_matrix


def probe(path,map_pose,x,y):
    with path.open('rb') as stream:
        stream.read(12);size,kind=struct.unpack('<II',stream.read(8));doc=json.loads(stream.read(size))
        size,kind=struct.unpack('<II',stream.read(8));binary=stream.read(size)
    def accessor(index):
        a=doc['accessors'][index];v=doc['bufferViews'][a['bufferView']]
        fmt='<'+{5126:'f',5125:'I',5123:'H',5121:'B'}[a['componentType']]*{'VEC3':3,'SCALAR':1}[a['type']]
        size=struct.calcsize(fmt);start=v.get('byteOffset',0)+a.get('byteOffset',0)
        return [struct.unpack_from(fmt,binary,start+i*v.get('byteStride',size)) for i in range(a['count'])]
    hits=[]
    def point(matrix,p):return tuple(sum(matrix[i][j]*(*p,1)[j] for j in range(4)) for i in range(3))
    def visit(index,parent):
        node=doc['nodes'][index]
        local=([[node['matrix'][j*4+i] for j in range(4)] for i in range(4)] if 'matrix' in node else
               transform(node.get('translation',(0,0,0)),node.get('rotation',(0,0,0,1)),node.get('scale',(1,1,1))))
        matrix=multiply(parent,local)
        if 'mesh' in node:
            for primitive in doc['meshes'][node['mesh']]['primitives']:
                if primitive.get('mode',4)!=4:continue
                a=doc['accessors'][primitive['attributes']['POSITION']]
                bounds=[point(matrix,p) for p in itertools.product(*zip(a['min'],a['max']))]
                if not all(min(p[i] for p in bounds)<=v<=max(p[i] for p in bounds) for i,v in enumerate((x,y))):continue
                vertices=[point(matrix,p) for p in accessor(primitive['attributes']['POSITION'])]
                indices=([v[0] for v in accessor(primitive['indices'])] if 'indices' in primitive else list(range(len(vertices))))
                for offset in range(0,len(indices),3):
                    a,b,c=[vertices[i] for i in indices[offset:offset+3]]
                    det=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
                    if abs(det)<1e-12:continue
                    u=((b[1]-c[1])*(x-c[0])+(c[0]-b[0])*(y-c[1]))/det
                    v=((c[1]-a[1])*(x-c[0])+(a[0]-c[0])*(y-c[1]))/det
                    if min(u,v,1-u-v)>=-1e-7:
                        hits.append(dict(node=node.get('name',str(index)),z=u*a[2]+v*b[2]+(1-u-v)*c[2],
                                         triangle=offset//3,normal_z_sign=1 if det>0 else -1))
        for child in node.get('children',[]):visit(child,matrix)
    for index in doc['scenes'][doc.get('scene',0)]['nodes']:visit(index,pose_matrix(map_pose))
    return hits


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('glb',type=Path);p.add_argument('--config',required=True,type=Path)
    a=p.parse_args();c=load_config(a.config);print(json.dumps(probe(a.glb,c['map_pose'],*c['spawn_pose'][:2]),indent=2))
