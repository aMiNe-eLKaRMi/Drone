"""Blender-only reference renders before/after GLB reimport from the same camera.

blender -b residence_preview.blend --python compare_residence_blender.py -- --glb residence_saada.glb --output comparisons
The original .blend is never saved or modified on disk.
"""
import argparse
import json
import math
from pathlib import Path
import sys
import bpy
from mathutils import Vector


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--glb',required=True,type=Path)
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--position',nargs=3,type=float,default=[-35.97572768,-33.07397842,5.00078])
    p.add_argument('--yaw',type=float,default=-math.pi/2)
    a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);a.output.mkdir(parents=True,exist_ok=True)
    scene=bpy.context.scene
    camera=bpy.data.objects.new('ComparisonCamera',bpy.data.cameras.new('ComparisonCamera'))
    scene.collection.objects.link(camera);scene.camera=camera
    camera.location=a.position
    forward=Vector((math.cos(a.yaw),math.sin(a.yaw),0))
    camera.rotation_euler=forward.to_track_quat('-Z','Y').to_euler()
    camera.data.type='PERSP';camera.data.lens_unit='FOV';camera.data.angle=1.204
    scene.render.engine='CYCLES';scene.cycles.samples=32
    scene.render.resolution_x=640;scene.render.resolution_y=480;scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'
    # Identical camera, source lights, world and view transform for both renders.
    scene.render.filepath=str(a.output/'blender_source.png');bpy.ops.render.render(write_still=True)
    for obj in list(scene.objects):
        if obj.type not in ('LIGHT','CAMERA'):
            bpy.data.objects.remove(obj,do_unlink=True)
    bpy.ops.import_scene.gltf(filepath=str(a.glb))
    scene.camera=camera
    scene.render.filepath=str(a.output/'glb_reimport.png');bpy.ops.render.render(write_still=True)
    (a.output/'camera.json').write_text(json.dumps(dict(position=a.position,yaw=a.yaw,
        horizontal_fov=1.204,resolution=[640,480],frame='Blender_world_meters'),indent=2)+'\n')
    print('[COMPARE] Identical camera in both Blender renders; original .blend not saved')


if __name__=='__main__':main()
