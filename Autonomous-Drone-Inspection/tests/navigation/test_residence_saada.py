"""Actual residence geometry, launch selection, and lossless source preservation."""
import importlib.util
import json
import math
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/navigation'))
from safety.config import load_config, config_for_glb
from safety.obstacles import glb_boxes, ObstacleMap
from safety.validation import validate_waypoint


def require_residence_export():
    if not (ROOT/'gazebo_simulation/worlds/environments/residence_saada.glb').exists():
        raise unittest.SkipTest('Nouveau .blend pas encore exporté ; ancien GLB blanc retiré')


def test_residence_scan_and_ascent_against_real_mesh_bounds():
    require_residence_export()
    cfg = load_config(ROOT/'config/environments/residence_saada.yaml')
    glb = ROOT/'gazebo_simulation/worlds'/cfg['environment']['glb']
    boxes = glb_boxes(glb, cfg['map_pose'], cfg['world_to_odom'])
    obstacles = ObstacleMap(cfg, boxes)
    spawn, takeoff = tuple(cfg['spawn_pose'][:3]), tuple(cfg['mission']['takeoff'])
    assert obstacles.point_free(spawn, ground_exempt=True)
    assert obstacles.segment_free(spawn, takeoff, ground_exempt=True)
    assert validate_waypoint(*takeoff, cfg, obstacles).status == 'valid'
    if cfg['mission'].get('coverage_scope') == 'all_exterior':
        from city_coverage import building_inspection_plan
        plan = building_inspection_plan(cfg,boxes)
        assert plan['inventory_counts']['buildings'] == 16
        for item in plan['waypoints']:
            point = tuple(item[k] for k in ('x','y','z'))
            target = tuple(item[k] for k in ('target_x','target_y','target_z'))
            assert validate_waypoint(*point,cfg,obstacles,target=target,allow_correction=False).status == 'valid'
        return
    m = cfg['mission']; distance = cfg['navigation']['inspection_distance']
    y = m['wall_y']-.25+distance
    # Same fallback RGB-D intrinsics/overlap as CoveragePlanner._build_region.
    step = 2*distance*(480/2)/465.74*(1-.3)
    strips = max(1, math.ceil((m['alt_max']-m['alt_min'])/step)+1)
    columns = max(1, math.ceil((m['facade_x_max']-m['facade_x_min'])/(2*distance*320/465.74*.7)))
    previous = takeoff
    for i in range(strips):
        z = min(m['alt_max'], m['alt_min']+i*step)
        xs = [m['facade_x_min']+(m['facade_x_max']-m['facade_x_min'])*j/columns for j in range(columns+1)]
        for x in xs if i % 2 == 0 else reversed(xs):
            p = (x,y,z); target = (x,m['wall_y']-.25,z+.50078)
            assert validate_waypoint(*p,cfg,obstacles,start=previous,target=target,allow_correction=False).status == 'valid'
            previous = p
    assert obstacles.segment_free(previous, takeoff)
    assert any(b.name == 'Facade_preview_B000_0' for b in boxes)


def test_saada_is_the_only_environment_selectable_by_launcher():
    require_residence_export()
    glb = ROOT/'gazebo_simulation/worlds/environments/residence_saada.glb'
    assert load_config(config_for_glb(glb))['environment']['glb'].endswith('residence_saada.glb')
    result = subprocess.run(['bash','-c',
        'ROOT="$1"; source "$ROOT/scripts/simulation/select_environment.sh"; select_inspection_environment "$2"',
        'test',str(ROOT),str(glb)],capture_output=True,text=True)
    assert result.returncode == 0, result.stderr


def test_residia_source_preserved_without_inventing_business_ids(tmp_path):
    require_residence_export()
    spec = importlib.util.spec_from_file_location('residence_metadata', ROOT/'scripts/simulation/residence_metadata.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    source = tmp_path/'residia_preview.json'
    document = json.loads((ROOT/'gazebo_simulation/worlds/environments/residia_preview.json').read_text())
    source.write_text(json.dumps(document, ensure_ascii=False))
    cfg = load_config(ROOT/'config/environments/residence_saada.yaml')
    metadata = module.build_metadata(ROOT/'gazebo_simulation/worlds/environments/residence_saada.glb', cfg, source)
    assert metadata['residia']['source_document'] == document
    assert metadata['residia']['residence_ref'] == document['residence']['reference']
    assert len(metadata['residia']['buildings']) == 16
    assert len(metadata['residia']['facades']) == 64
    assert len(metadata['residia']['floors']) == 56
    assert len(metadata['residia']['apartments']) == 224
    assert {a['reference'] for a in metadata['residia']['apartments']} == {
        a['reference'] for b in document['buildings'] for f in b['levels'] for a in f['apartments']}
    assert metadata['coordinate_transform']['verification']['matched_apartments'] == 224
    assert metadata['coordinate_transform']['verification']['max_error_m'] < 1e-4
    assert all(m['reference_status'] == 'verified_against_residia_source' for m in metadata['apartment_markers'])
    assert len(metadata['anomaly_sources']['blender_simulated']) == 150
    assert metadata['anomaly_sources']['yolov11_prediction'] == []
    assert metadata['association_policy']['notification_enabled'] is False
    # Check that a wrong source file is rejected instead of silently accepted.
    document['buildings'][0]['levels'][0]['apartments'][0]['marker_position'][0] += 1
    source.write_text(json.dumps(document))
    try:
        module.build_metadata(ROOT/'gazebo_simulation/worlds/environments/residence_saada.glb', cfg, source)
    except ValueError as exc:
        assert 'position mismatch' in str(exc)
    else:
        raise AssertionError('Mismatched source/GLB must fail')


# Keep these geometry checks runnable with the repository's stdlib test runner.
import tempfile
import unittest


class ResidenceTests(unittest.TestCase):
    def test_launch_regenerates_missing_and_stale_metadata(self):
        require_residence_export()
        from unittest.mock import patch
        spec = importlib.util.spec_from_file_location('environment_config', ROOT/'scripts/navigation/environment_config.py')
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        cfg = load_config(ROOT/'config/environments/residence_saada.yaml')
        glb = ROOT/'gazebo_simulation/worlds/environments/residence_saada.glb'
        with tempfile.TemporaryDirectory() as folder, patch.object(module, 'ROOT', Path(folder)):
            target = Path(folder)/'gazebo_simulation/worlds'/cfg['environment']['metadata']
            self.assertFalse(target.exists())
            module.prepare_associated_metadata(glb, cfg)
            result = json.loads(target.read_text())
            self.assertEqual(result['residia']['status'], 'mapped_and_landmarks_verified')
            target.write_text('{"stale": true}')
            module.prepare_associated_metadata(glb, cfg)
            self.assertEqual(json.loads(target.read_text())['asset_sha256'], result['asset_sha256'])
            self.assertFalse(target.with_suffix('.json.partial').exists())

    def test_all_white_export_rejected(self):
        spec = importlib.util.spec_from_file_location('residence_metadata', ROOT/'scripts/simulation/residence_metadata.py')
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        doc = dict(meshes=[dict(primitives=[dict(material=0)])], materials=[dict(name='Enduit')])
        with self.assertRaisesRegex(ValueError, 'sans couleurs'):
            module.validate_exported_colors(doc)
        # An unrelated coloured cube did exist in the defective original GLB.
        doc['nodes'] = [dict(name='Facade_preview_B000_0', mesh=0), dict(name='Cube', mesh=1)]
        doc['meshes'].append(dict(primitives=[dict(material=1)]))
        doc['materials'].append(dict(name='Material', pbrMetallicRoughness=dict(baseColorFactor=[.8,.8,.8,1])))
        with self.assertRaisesRegex(ValueError, 'sans couleurs'):
            module.validate_exported_colors(doc)
        doc['materials'][0]['pbrMetallicRoughness'] = dict(baseColorFactor=[.7,.4,.2,1])
        self.assertEqual(module.validate_exported_colors(doc)['nonwhite_materials'], ['Enduit'])

    def test_new_source_schema(self):
        folder = ROOT/'gazebo_simulation/worlds/environments'
        doc = json.loads((folder/'residia_preview.json').read_text())
        self.assertEqual(doc['residence']['reference'], 'SAADA-PREVIEW-42')
        self.assertEqual(len(doc['buildings']), 16)
        self.assertTrue(all(len(f['apartments']) == 4 for b in doc['buildings'] for f in b['levels']))

    def test_scan(self):
        test_residence_scan_and_ascent_against_real_mesh_bounds()

    def test_selection(self):
        test_saada_is_the_only_environment_selectable_by_launcher()

    def test_source(self):
        with tempfile.TemporaryDirectory() as folder:
            test_residia_source_preserved_without_inventing_business_ids(Path(folder))
