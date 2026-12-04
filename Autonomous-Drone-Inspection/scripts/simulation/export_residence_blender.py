"""Run inside Blender: export source colours, baking procedural base colours.

Never saves or modifies the source .blend. Example:
blender -b residence_preview.blend --python export_residence_blender.py -- --output residence_saada.glb
"""
import argparse
import json
import re
from pathlib import Path
import sys

import bpy


def orient_road_up(obj):
    """Correct the source road sheets in memory before baking/export, never save blend."""
    if obj.type!='MESH' or not re.fullmatch(r'Rue_courbe_\d+',obj.name):
        return 0
    import bmesh
    obj.data=obj.data.copy()
    mesh=bmesh.new()
    try:
        mesh.from_mesh(obj.data);mesh.normal_update()
        normal_matrix=obj.matrix_world.to_3x3().inverted().transposed()
        faces=[face for face in mesh.faces if (normal_matrix @ face.normal).z < -.99]
        if faces:
            bmesh.ops.reverse_faces(mesh,faces=faces)
            mesh.normal_update();mesh.to_mesh(obj.data);obj.data.update()
        return len(faces)
    finally:
        mesh.free()


def principled_material(material):
    viewport = tuple(material.diffuse_color)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    output = next((n for n in nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output), None)
    if output is None or not output.inputs['Surface'].is_linked:
        raise RuntimeError(f'Material without active surface: {material.name}')
    shader = output.inputs['Surface'].links[0].from_node
    if shader.type != 'BSDF_PRINCIPLED':
        raise RuntimeError(f'Unsupported surface shader {shader.type}: {material.name}; manual baking required')
    color = shader.inputs['Base Color']
    # Procedural generators often set viewport diffuse_color only. glTF reads
    # the Principled input, so a default white shader exports as white otherwise.
    corrected = False
    if not color.is_linked and all(abs(v-1) < 1e-6 for v in color.default_value[:3]):
        if any(abs(v-1) > 1e-6 for v in viewport[:3]):
            color.default_value = viewport
            corrected = True
    return shader, output, corrected


def bake_object_base_color(obj, resolution):
    """Bake colour only, excluding light/shadow, into a packed per-object atlas."""
    bpy.ops.object.select_all(action='DESELECT')
    obj.hide_set(False)
    obj.hide_render = False
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    # Work on private copies: never overwrite UVs shared with another object.
    obj.data = obj.data.copy()
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(island_margin=0.02)
    bpy.ops.object.mode_set(mode='OBJECT')
    image = bpy.data.images.new(f'{obj.name}_base_color', width=resolution, height=resolution, alpha=True)
    materials = []
    for slot in obj.material_slots:
        if slot.material is None:
            raise RuntimeError(f'Missing material slot on {obj.name}')
        material = slot.material.copy()
        slot.material = material
        shader, output, _ = principled_material(material)
        color = shader.inputs['Base Color']
        roughness = shader.inputs['Roughness'].default_value
        metallic = shader.inputs['Metallic'].default_value
        nodes, links = material.node_tree.nodes, material.node_tree.links
        emission = nodes.new('ShaderNodeEmission')
        if color.is_linked:
            links.new(color.links[0].from_socket, emission.inputs['Color'])
        else:
            emission.inputs['Color'].default_value = color.default_value
        links.new(emission.outputs[0], output.inputs['Surface'])
        target = nodes.new('ShaderNodeTexImage')
        target.image = image
        nodes.active = target
        materials.append((material, roughness, metallic))
    bpy.ops.object.bake(type='EMIT', margin=8, use_clear=True)
    image.pack()
    for material, roughness, metallic in materials:
        nodes, links = material.node_tree.nodes, material.node_tree.links
        nodes.clear()
        output = nodes.new('ShaderNodeOutputMaterial')
        shader = nodes.new('ShaderNodeBsdfPrincipled')
        texture = nodes.new('ShaderNodeTexImage')
        texture.image = image
        shader.inputs['Roughness'].default_value = roughness
        shader.inputs['Metallic'].default_value = metallic
        links.new(texture.outputs['Color'], shader.inputs['Base Color'])
        links.new(shader.outputs['BSDF'], output.inputs['Surface'])
    return image.name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--texture-size', default=1024, type=int)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    if args.texture_size < 64:
        parser.error('texture-size must be at least 64')
    if not bpy.data.filepath:
        raise RuntimeError('Open the source .blend with Blender -b first')
    report = dict(source_blend=bpy.data.filepath, blender=bpy.app.version_string,
                  viewport_colors_corrected=[], procedural_objects_baked=[], roads_oriented_up=[])
    for obj in list(bpy.context.scene.objects):
        count=orient_road_up(obj)
        if count:
            report['roads_oriented_up'].append(dict(object=obj.name,faces_flipped=count))
    for material in list(bpy.data.materials):
        if material.users == 0:
            continue
        _, _, corrected = principled_material(material)
        if corrected:
            report['viewport_colors_corrected'].append(material.name)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 1  # EMIT has no Monte Carlo lighting to converge.
    for obj in list(scene.objects):
        if obj.type != 'MESH' or not obj.data.polygons:
            continue
        linked_color = any(slot.material and principled_material(slot.material)[0].inputs['Base Color'].is_linked
                           for slot in obj.material_slots)
        if linked_color:
            atlas = bake_object_base_color(obj, args.texture_size)
            report['procedural_objects_baked'].append(dict(object=obj.name, image=atlas))
            print(f'[COLOR] Baked {obj.name}', flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_name(args.output.stem+'.partial.glb')
    bpy.ops.export_scene.gltf(filepath=str(temporary), export_format='GLB',
        export_materials='EXPORT', export_image_format='AUTO', export_texcoords=True,
        export_normals=True, export_yup=True, export_extras=True, export_apply=True,
        export_cameras=False, export_lights=False, use_selection=False)
    temporary.replace(args.output)
    args.output.with_suffix('.export.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(f'[COLOR] Exported {args.output}', flush=True)


if __name__ == '__main__':
    main()
