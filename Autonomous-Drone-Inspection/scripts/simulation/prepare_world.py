#!/usr/bin/env python3
"""Build the runtime SDF with unchanged visuals and explicit static collisions."""
import argparse
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'navigation'))
from safety.config import load_config
from safety.obstacles import glb_boxes
from safety.collisions import solid_boxes


def prepare(template, output, config, glb, visual_uri, collision_uri):
    tree = ET.parse(template)
    world = tree.getroot().find('world')
    world.set('name', 'custom_inspection_runtime')
    speed=float(config.get('simulation',{}).get('speed_factor',1.))
    if not math.isfinite(speed) or speed<=0:
        raise ValueError('simulation.speed_factor must be positive and finite')
    physics=world.find('physics')
    if physics is None:
        raise ValueError('Runtime world requires explicit physics settings')
    factor=physics.find('real_time_factor')
    if factor is None:
        factor=ET.SubElement(physics,'real_time_factor')
    factor.text=str(speed)
    model = world.find("model[@name='custom_houses_map']")
    model.find('pose').text = ' '.join(map(str, config['map_pose']))
    for uri in model.findall('.//visual/geometry/mesh/uri'):
        uri.text = visual_uri
    mode = config.get('physics', {}).get('collision_mode', 'mesh')
    report = dict(collision_mode=mode, visual_uri=visual_uri, map_pose=config['map_pose'])
    report.update(requested_speed_factor=speed,max_step_size=physics.findtext('max_step_size'))
    gui_grid = config.get('rendering', {}).get('gui_grid')
    if gui_grid is not None:
        if type(gui_grid) is not bool:
            raise ValueError('rendering.gui_grid must be boolean')
        scene = world.find('scene')
        if scene is None:
            scene = ET.SubElement(world, 'scene')
        grid = scene.find('grid')
        if grid is None:
            grid = ET.SubElement(scene, 'grid')
        grid.text = 'true' if gui_grid else 'false'
        report['gui_grid'] = gui_grid
    camera = config.get('rendering', {}).get('camera', {})
    if camera and camera.get('camera') != 'reference':
        # Neutral ambient fill reveals the shaded facade without moving any
        # geometry, changing materials, or creating extra shadow edges.
        scene = world.find('scene')
        if scene is None:
            scene = ET.SubElement(world, 'scene')
        ambient = scene.find('ambient')
        if ambient is None:
            ambient = ET.SubElement(scene, 'ambient')
        ambient.text = '0.55 0.52 0.48 1'
        report['ambient'] = ambient.text
    if mode == 'mesh':
        for uri in model.findall('.//collision/geometry/mesh/uri'):
            uri.text = collision_uri
        report['collision_uri'] = collision_uri
    elif mode == 'static_boxes':
        for link in model.findall('link'):
            for collision in link.findall('collision'):
                link.remove(collision)
        collision_model = ET.SubElement(world, 'model', name='custom_houses_collision')
        ET.SubElement(collision_model, 'static').text = 'true'
        link = ET.SubElement(collision_model, 'link', name='collision_link')
        # Coordinates are Gazebo WORLD, not the translated navigation odom.
        boxes = solid_boxes(glb_boxes(glb, config['map_pose']))
        unique, summaries = set(), []
        for box in boxes:
            low, high = list(box.low), list(box.high)
            size = [b-a for a,b in zip(low,high)]
            key = tuple(round(x,6) for x in low+high)
            if key in unique:
                continue
            unique.add(key)
            collision = ET.SubElement(link, 'collision', name=f'box_{len(summaries):04d}')
            ET.SubElement(collision, 'pose').text = ' '.join(map(str, [(a+b)/2 for a,b in zip(low,high)]+[0,0,0]))
            geometry = ET.SubElement(collision, 'geometry')
            ET.SubElement(ET.SubElement(geometry,'box'),'size').text = ' '.join(str(b-a) for a,b in zip(low,high))
            summaries.append(dict(source_node=box.name, min=low, max=high))
        report.update(collisions=len(summaries), boxes=summaries,
                      limitation='Conservative per-primitive AABBs; building interiors and concavities reserved')
        spawn = config['spawn_pose'][:3]
        report['spawn_supports'] = [b for b in summaries if all(a <= p <= z for a,p,z in
                                    zip(b['min'][:2],spawn[:2],b['max'][:2]))]
    else:
        raise ValueError(f'Unknown collision mode: {mode}')
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix('.partial.sdf')
    tree.write(temporary, encoding='unicode')
    temporary.replace(output)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('profile',type=Path); p.add_argument('glb',type=Path)
    p.add_argument('--template',required=True,type=Path); p.add_argument('--output',required=True,type=Path)
    p.add_argument('--visual-uri',required=True); p.add_argument('--collision-uri',default='')
    p.add_argument('--report',required=True,type=Path)
    a=p.parse_args()
    report=prepare(a.template,a.output,load_config(a.profile),a.glb,a.visual_uri,a.collision_uri)
    a.report.write_text(json.dumps(report,indent=2)+'\n')
    print(f"[PHYSICS] mode={report['collision_mode']}, boxes={report.get('collisions',0)}")


if __name__=='__main__': main()
