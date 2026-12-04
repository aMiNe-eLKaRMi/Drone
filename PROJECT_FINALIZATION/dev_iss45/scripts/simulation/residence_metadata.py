#!/usr/bin/env python3
"""Inventory the original residence GLB; preserve optional Résidia JSON verbatim."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/navigation'))
from safety.config import load_config
from safety.obstacles import glb_boxes, multiply, transform, pose_matrix


def validate_exported_colors(document):
    """Reject the original all-white export before it becomes selectable."""
    facade_meshes = {n['mesh'] for n in document.get('nodes', [])
                     if n.get('name', '').startswith('Facade_') and 'mesh' in n}
    meshes = ([document['meshes'][i] for i in facade_meshes] if facade_meshes
              else document.get('meshes', []))
    # A coloured helper cube must not hide missing building surface colours.
    used = {p.get('material') for m in meshes for p in m['primitives']}
    colored, textured = [], []
    for index in used:
        if index is None:
            continue
        material = document.get('materials', [])[index]
        pbr = material.get('pbrMetallicRoughness', {})
        if any(abs(v-1) > 1e-5 for v in pbr.get('baseColorFactor', [1,1,1,1])[:3]):
            colored.append(material.get('name', str(index)))
        if 'baseColorTexture' in pbr:
            texture = document['textures'][pbr['baseColorTexture']['index']]
            image = document['images'][texture['source']]
            if 'bufferView' not in image:
                raise ValueError('Residence base-color textures must be embedded in GLB')
            textured.append(material.get('name', str(index)))
    if not colored and not textured:
        raise ValueError('GLB sans couleurs exportées : matériaux blancs sans baseColorFactor ni texture. '
                         'Réexporter le nouveau .blend avec export_residence_windows.ps1.')
    return dict(nonwhite_materials=colored, textured_materials=textured,
                status='exported_color_data_present', rendered_validation='pending_gazebo')


def map_residia(document, markers, nodes, world):
    """Map the observed v1 source schema, failing on inconsistent references."""
    if document.get('schema_version') != 1 or document.get('coordinate_units') != 'meters':
        raise ValueError('Expected Résidia schema_version=1 and coordinate_units=meters')
    residence_ref = document['residence']['reference']
    buildings, facades, floors, apartments, matches = [], [], [], [], []
    seen = {residence_ref}
    marker_by_ref = {}
    for marker in markers:
        ref = marker['demo_apartment_ref']
        if ref in marker_by_ref:
            raise ValueError(f'Duplicate GLB apartment marker: {ref}')
        marker_by_ref[ref] = marker
    node_names = {n.get('name') for n in nodes}

    def register(ref):
        if not isinstance(ref, str) or not ref or ref in seen:
            raise ValueError(f'Invalid or duplicate source reference: {ref}')
        seen.add(ref)

    def blender_to_odom(point):
        if len(point) != 3 or not all(math.isfinite(v) for v in point):
            raise ValueError('Invalid Blender position')
        # Standard Blender world -> glTF Y-up, then configured scene placement.
        gltf = (point[0], point[2], -point[1], 1)
        return [sum(world[i][k]*gltf[k] for k in range(4)) for i in range(3)]

    for building in document['buildings']:
        bref = building['reference']
        register(bref)
        source_id = building['source_building_id']
        buildings.append(dict(building, residence_reference=residence_ref))
        for zone in building['common_zones']:
            register(zone['reference'])
            if zone['type'] == 'façade':
                node_name = f"Facade_{source_id}_{zone['side']}"
                if node_name not in node_names:
                    raise ValueError(f'Missing GLB facade: {node_name}')
                facades.append(dict(zone, building_reference=bref, geometry_node=node_name))
        count = 0
        for level in building['levels']:
            register(level['reference'])
            if len(level['apartments']) != 4:
                raise ValueError(f"Expected four apartments: {level['reference']}")
            floors.append(dict(level, building_reference=bref))
            for apartment in level['apartments']:
                ref = apartment['reference']
                register(ref)
                if apartment['floor'] != level['floor']:
                    raise ValueError(f'Inconsistent apartment floor: {ref}')
                marker = marker_by_ref.get(ref)
                if marker is None:
                    raise ValueError(f'Missing GLB apartment: {ref}')
                if marker['original_name'] != f"{ref} | Famille {apartment['family_fictitious']}":
                    raise ValueError(f'GLB/source fictitious family mismatch: {ref}')
                position = blender_to_odom(apartment['marker_position'])
                error = math.dist(position, marker['position_odom_m'])
                if error > 1e-4:
                    raise ValueError(f'JSON/GLB position mismatch for {ref}: {error} m')
                matches.append(dict(reference=ref, source_blender_m=apartment['marker_position'],
                                    position_odom_m=position, error_m=error))
                apartments.append(dict(apartment, building_reference=bref,
                                       floor_reference=level['reference'], position_odom_m=position,
                                       glb_node_index=marker['node_index']))
                marker['reference_status'] = 'verified_against_residia_source'
                marker['apartment_reference'] = ref
                count += 1
        if count != building['apartment_count']:
            raise ValueError(f'Inconsistent apartment count: {bref}')
    if set(marker_by_ref) != {a['reference'] for a in apartments}:
        raise ValueError('GLB contains apartment markers absent from source')
    # Require spatially independent landmarks, including a height difference.
    points = [m['source_blender_m'] for m in matches]
    if len(points) < 3 or max(p[2] for p in points)-min(p[2] for p in points) < .1:
        raise ValueError('Insufficient landmark height variation')
    a = points[0]
    b = next((p for p in points if math.dist(a, p) > .1), None)
    if b is None or not any(sum(v*v for v in (
            (b[1]-a[1])*(p[2]-a[2])-(b[2]-a[2])*(p[1]-a[1]),
            (b[2]-a[2])*(p[0]-a[0])-(b[0]-a[0])*(p[2]-a[2]),
            (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0]))) > .01 for p in points):
        raise ValueError('Landmarks must not be collinear')
    buildings_by_ref = {b['reference']: b for b in buildings}
    zones_by_ref = {z['reference']: b['reference'] for b in buildings for z in b['common_zones']}
    anomalies = []
    for anomaly in document['simulated_anomalies']:
        register(anomaly['reference'])
        bref = anomaly['building_reference']
        if bref not in buildings_by_ref or zones_by_ref.get(anomaly['zone_reference']) != bref:
            raise ValueError('Unknown anomaly building/zone association')
        if anomaly['source'] != 'blender_ground_truth':
            raise ValueError('Expected Blender ground truth source')
        anomalies.append(dict(anomaly, position_odom_m=blender_to_odom(anomaly['approximate_world_position']),
                              provenance='blender_simulated', localization_status='approximate_facade_or_zone'))
    return dict(status='mapped_and_landmarks_verified', residence_ref=residence_ref,
                buildings=buildings, facades=facades, floors=floors, apartments=apartments), anomalies, dict(
                    matched_apartments=len(matches), max_error_m=max(m['error_m'] for m in matches),
                    tolerance_m=1e-4, landmarks=matches)


def build_metadata(glb, config, source=None, source_snapshot=None):
    with glb.open('rb') as stream:
        header = stream.read(12)
        magic, version, total = struct.unpack('<4sII', header)
        if magic != b'glTF' or version != 2 or total != glb.stat().st_size:
            raise ValueError('Invalid GLB 2.0')
        size, kind = struct.unpack('<II', stream.read(8))
        if kind != 0x4E4F534A:
            raise ValueError('Missing JSON chunk')
        doc = json.loads(stream.read(size))
    color_validation = validate_exported_colors(doc)
    boxes = glb_boxes(glb, config['map_pose'], config['world_to_odom'])
    markers = []
    world = multiply(transform(config['world_to_odom']), pose_matrix(config['map_pose']))
    def visit(index, parent):
        node = doc['nodes'][index]
        local = ([[node['matrix'][j*4+i] for j in range(4)] for i in range(4)]
                 if 'matrix' in node else transform(node.get('translation', (0,0,0)),
                     node.get('rotation', (0,0,0,1)), node.get('scale', (1,1,1))))
        matrix = multiply(parent, local)
        if ' | Famille' in node.get('name', ''):
            markers.append(dict(node_index=index, original_name=node['name'],
                demo_apartment_ref=node['name'].split(' | ', 1)[0],
                position_odom_m=[matrix[i][3] for i in range(3)],
                reference_status='unverified_until_residia_source'))
        for child in node.get('children', []):
            visit(child, matrix)
    for index in doc['scenes'][doc.get('scene', 0)].get('nodes', []):
        visit(index, world)
    result = {
        'apartment_markers': markers,
        'color_validation': color_validation,
        'schema_version': 1, 'environment_id': 'residence_saada',
        'asset_sha256': hashlib.sha256(glb.read_bytes()).hexdigest(),
        'asset': doc['asset'], 'bounds_odom_m': {
            'min': [min(b.low[i] for b in boxes) for i in range(3)],
            'max': [max(b.high[i] for b in boxes) for i in range(3)]},
        'coordinate_transform': {
            'glb_to_world': 'map_pose; unit scale 1; glTF Y-up -> Gazebo Z-up',
            'map_pose': config['map_pose'], 'world_to_odom': config['world_to_odom'],
            'blender_json_to_odom_candidate': 'identity (Blender X,Y,Z metres; standard glTF export)',
            'json_transform_status': 'pending_source_and_landmark_verification',
            'metric_scale_status': 'GLB metre convention; physical dimension reference pending'},
        'residia': {'status': 'source_preserved_pending_mapping' if source else 'awaiting_source',
                    'source_file': source.name if source else None,
                    'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest() if source else None,
                    'source_document': json.loads(source.read_text()) if source else None,
                    'residence_ref': None, 'buildings': [], 'facades': [], 'floors': [], 'apartments': []},
        'association_policy': {'object_names_are_business_ids': False,
            'uncertain_exterior_detection': 'facade_only_or_to_verify',
            'apartment_assignment': 'requires_verified_reference_and_localization',
            'notification_enabled': False, 'client_authorization': 'resolved_later_by_residia'},
        'anomaly_sources': {'blender_simulated': [], 'yolov11_prediction': []},
        'nodes': [dict(index=i, name=n.get('name'), mesh=n.get('mesh'),
                       extras=n.get('extras'), translation=n.get('translation'),
                       rotation=n.get('rotation'), scale=n.get('scale'), matrix=n.get('matrix'))
                  for i, n in enumerate(doc['nodes'])],
        'landmarks_odom': [dict(node=b.name, min=b.low, max=b.high) for b in boxes
                           if b.name in ('Terrain', 'Facade_preview_B000_0')]
    }
    if source_snapshot:
        for key in ('source_file','source_sha256','source_document'):
            result['residia'][key] = source_snapshot.get(key)
    if result['residia']['source_document'] is not None:
        mapping, anomalies, verification = map_residia(result['residia']['source_document'], markers, doc['nodes'], world)
        result['residia'].update(mapping)
        result['anomaly_sources']['blender_simulated'] = anomalies
        result['coordinate_transform'].update(
            json_transform_status='verified_against_all_apartment_markers',
            blender_json_to_odom_candidate='verified: standard Blender -> glTF -> configured map_pose + world_to_odom',
            metric_scale_status='unit scale verified against source marker positions in meters; physical survey not performed',
            blender_json_to_odom_matrix=multiply(world, [[1,0,0,0], [0,0,1,0], [0,-1,0,0], [0,0,0,1]]),
            verification=verification)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--residia', type=Path)
    args = parser.parse_args()
    folder = ROOT/'gazebo_simulation/worlds/environments'
    source = args.residia or folder/'residia_preview.json'
    if args.residia and not source.is_file():
        parser.error(f'Missing source: {source}')
    cfg = load_config(ROOT/'config/environments/residence_saada.yaml')
    if not (folder/'residence_saada.glb').is_file():
        parser.error('Ancien GLB retiré. Exporter le nouveau .blend avec '
                     'scripts/simulation/export_residence_windows.ps1 avant de régénérer les métadonnées.')
    result = build_metadata(folder/'residence_saada.glb', cfg, source if source.is_file() else None)
    (folder/'residence_saada.metadata.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
    print(result['residia']['status'])


if __name__ == '__main__':
    main()
