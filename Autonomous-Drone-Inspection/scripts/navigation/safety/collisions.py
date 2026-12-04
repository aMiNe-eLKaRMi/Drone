"""Static navigation volumes matching the Gazebo SDF, in navigation odom."""
import json
import hashlib
from pathlib import Path
import xml.etree.ElementTree as ET
from .config import ROOT
from .obstacles import Box, glb_boxes


def solid_boxes(boxes):
    """The same thin-surface closure used by the world generator."""
    unique = set()
    result = []
    for box in boxes:
        low,high = list(box.low),list(box.high)
        size = [b-a for a,b in zip(low,high)]
        if size[2]<.02 and size[0]>1 and size[1]>1:
            low[2]=high[2]-.05
        for i in range(3):
            if high[i]-low[i]<.012:
                center=(low[i]+high[i])/2
                low[i],high[i]=center-.006,center+.006
        key=tuple(round(x,6) for x in low+high)
        if key not in unique:
            unique.add(key)
            result.append(Box(tuple(low),tuple(high),box.name))
    return result


def navigation_boxes(config, glb=None):
    offset=config['world_to_odom']
    glb=Path(glb) if glb else ROOT/'gazebo_simulation/worlds'/config['environment']['glb']
    if config.get('physics',{}).get('collision_mode')!='static_boxes':
        return glb_boxes(glb,config['map_pose'],offset)
    run=Path(config['_path']).parent
    sdf=run/'world.sdf'
    if (run/'environment.glb').exists() and sdf.exists():
        expected=config['environment'].get('collision_sdf_sha256')
        if expected and hashlib.sha256(sdf.read_bytes()).hexdigest()!=expected:
            raise ValueError('Loaded collision SDF differs from the run configuration')
        # Generated collision positions are already in WORLD coordinates.
        # Do not apply map_pose a second time.
        tree=ET.parse(sdf)
        model=tree.find(".//model[@name='custom_houses_collision']")
        if model is None:
            raise ValueError('Runtime SDF has no expected static collision model')
        boxes=[]
        for collision in model.findall('./link/collision'):
            pose=list(map(float,collision.findtext('pose').split()))
            size=list(map(float,collision.findtext('./geometry/box/size').split()))
            if len(pose)!=6 or any(abs(a)>1e-8 for a in pose[3:]):
                raise ValueError('Expected world-axis-aligned static collision boxes')
            boxes.append(Box(tuple(v-s/2 for v,s in zip(pose,size)),
                             tuple(v+s/2 for v,s in zip(pose,size)),collision.get('name','')))
        if not boxes:
            raise ValueError('Runtime SDF collision set is empty')
        report=run/'world_preparation.json'
        if report.exists() and json.loads(report.read_text())['collisions']!=len(boxes):
            raise ValueError('Runtime SDF/world report collision count mismatch')
    else:
        boxes=solid_boxes(glb_boxes(glb,config['map_pose']))
    return [Box(tuple(v+d for v,d in zip(b.low,offset)),
                tuple(v+d for v,d in zip(b.high,offset)),b.name) for b in boxes]
