"""scripts/reference/reference_tool.py: inventory, journal and assembly of the
visual defect reference. The tool never classifies: annotations come from the
analyst; it only checks hashes, identities and consistency."""
import hashlib
import importlib.util
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

PIL = pytest.importorskip('PIL.Image')

ROOT = Path(__file__).resolve().parents[2]
MISSION = 'cf0c7449-2fb3-42f3-93c0-49be6fe98787'
ENV = 'a' * 64


def load_tool(tmp_path, monkeypatch):
    monkeypatch.setenv('REFERENCE_DIR', str(tmp_path / 'ref'))
    monkeypatch.setenv('REFERENCE_RUNS_DIR', str(tmp_path / 'rosbags'))
    spec = importlib.util.spec_from_file_location('reference_tool_under_test', ROOT / 'scripts/reference/reference_tool.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.ROOT = tmp_path  # relative source paths are computed from here
    return module


def jpeg(shade):
    out = io.BytesIO()
    PIL.new('RGB', (64, 36), (shade, shade, 120)).save(out, format='JPEG')
    return out.getvalue()


def capture(run, name, key, data, accepted=True, sha=None):
    frames = run / 'inspection_frames'
    frames.mkdir(parents=True, exist_ok=True)
    (frames / name).write_bytes(data)
    (frames / name.replace('.jpg', '.json')).write_text(json.dumps({
        'accepted': accepted, 'phase': 'initial', 'image_sha256': sha or hashlib.sha256(data).hexdigest(),
        'camera_pose': {'frame_id': 'odom', 'position': [1.0, 2.0, 3.0], 'orientation_xyzw': [0, 0, 0, 1]},
        'inspection_context': {'asset_sha256': ENV, 'coverage_key': json.dumps(key),
                               'coordinate_transform': {'world_to_odom': [0.5, 0.5, 0.5]},
                               'mission_target_references': {'building_ref': key[0], 'facade_ref': key[1],
                                                             'floor_ref': key[2], 'apartment_association': 'to_confirm',
                                                             'apartment_candidates': ['X-A01', 'X-A02']}}}))


def key(fac, floor, sample):
    return ['SAADA-PREVIEW-42-B03', f'SAADA-PREVIEW-42-B03-FAC{fac}', f'SAADA-PREVIEW-42-B03-E0{floor}', sample]


@pytest.fixture()
def tool(tmp_path, monkeypatch):
    t = load_tool(tmp_path, monkeypatch)
    rosbags = tmp_path / 'rosbags'
    run1, run2 = rosbags / 'full_inspection_20261207_201107_1', rosbags / 'full_inspection_20261207_230000_2'
    for run in (run1, run2):
        run.mkdir(parents=True)
        (run / 'app_mission.json').write_text(json.dumps({'mission_id': MISSION}))
    capture(run1, 'initial_0000_1.jpg', key(1, 0, 0.0625), jpeg(10))
    capture(run1, 'initial_0001_1.jpg', key(1, 1, 0.0625), jpeg(40))
    capture(run1, 'initial_0002_1.jpg', key(2, 0, 0.5), jpeg(70), accepted=False)       # rejected capture
    capture(run1, 'initial_0003_1.jpg', key(2, 1, 0.5), jpeg(90), sha='0' * 64)          # corrupted file
    capture(run2, 'initial_0000_2.jpg', key(1, 0, 0.0625), jpeg(11))                     # resumed sortie: duplicate point
    capture(run2, 'initial_0001_2.jpg', key(3, 0, 0.25), jpeg(120))
    other = rosbags / 'full_inspection_20261207_100000_9'
    other.mkdir()
    (other / 'app_mission.json').write_text(json.dumps({'mission_id': 'other'}))
    capture(other, 'initial_0000_9.jpg', key(4, 0, 0.25), jpeg(200))                    # another mission: ignored
    return t


def test_point_identifier_matches_the_backend_rule(tool):
    assert tool.point_id_for(['SAADA-PREVIEW-42-B01', 'SAADA-PREVIEW-42-B01-FAC4', 'SAADA-PREVIEW-42-B01-E00',
                              0.08333333]) == 'B01_FAC4_E00_P0.083333'
    assert tool.point_id_for(json.dumps(key(1, 0, 0.0625))) == 'B03_FAC1_E00_P0.062500'


def test_inventory_record_assemble_and_check(tool, tmp_path, capsys):
    tool.cmd_inventory(SimpleNamespace(mission=MISSION))
    inv = tool.load_inventory()
    assert sorted(inv['points']) == ['B03_FAC1_E00_P0.062500', 'B03_FAC1_E01_P0.062500', 'B03_FAC3_E00_P0.250000']
    assert {r['reason'] for r in inv['rejected_captures']} == {'not_accepted', 'sha256_mismatch'}
    assert len(inv['duplicate_captures']) == 1                       # counted once, the first capture is kept
    point = inv['points']['B03_FAC1_E00_P0.062500']
    assert point['source_image_name'] == 'initial_0000_1.jpg' and point['camera_world_position'] == [0.5, 1.5, 2.5]
    assert point['apartment'] is None                                # two candidates, association not certain
    assert (tool.REF_DIR / point['reference_image']).read_bytes() == jpeg(10)
    progress = json.loads(tool.PROGRESS.read_text())
    assert progress['total_photos'] == 3 and progress['analyzed'] == 0 and progress['next_point'] == 'B03_FAC1_E00_P0.062500'

    batch = tmp_path / 'batch.json'
    batch.write_text(json.dumps([
        {'point_id': 'B03_FAC1_E00_P0.062500', 'status': 'defect_detected', 'justification': 'Fissure visible.',
         'defects': [{'type': 'crack', 'location': 'centre', 'description': 'Fissure oblique', 'certainty': 'high'},
                     {'type': 'corrosion', 'location': 'garde-corps', 'description': 'Rouille', 'certainty': 'medium'}]},
        {'point_id': 'B03_FAC1_E01_P0.062500', 'status': 'no_defect', 'defects': [], 'justification': 'Enduit sain.'}]))
    tool.cmd_record(SimpleNamespace(batch=str(batch)))
    bad = tmp_path / 'bad.json'
    bad.write_text(json.dumps([{'point_id': 'B03_FAC3_E00_P0.250000', 'status': 'no_defect', 'justification': 'x',
                                'defects': [{'type': 'crack', 'location': 'a', 'description': 'b', 'certainty': 'high'}]}]))
    with pytest.raises(ValueError):                                 # inconsistent: nothing is written
        tool.cmd_record(SimpleNamespace(batch=str(bad)))
    progress = json.loads(tool.PROGRESS.read_text())
    assert progress['analyzed'] == 2 and progress['remaining'] == 1
    assert progress['defect_counts']['crack'] == 1 and progress['defect_counts']['corrosion'] == 1
    assert progress['next_point'] == 'B03_FAC3_E00_P0.250000'

    tool.cmd_assemble(SimpleNamespace())
    doc = json.loads(tool.OUTPUT.read_text())
    crack = doc['points']['B03_FAC1_E00_P0.062500']
    assert crack['class_ids'] == [0, 3] and crack['defect_types'] == ['corrosion', 'crack']
    assert doc['points']['B03_FAC1_E01_P0.062500']['defect_types'] == ['no_defect']
    assert 'B03_FAC3_E00_P0.250000' not in doc['points']             # not analysed: never assumed sound
    assert len(crack['reference_view_signature']) == 32 * 18 * 2
    capsys.readouterr()
    tool.cmd_check(SimpleNamespace())
    assert json.loads(capsys.readouterr().out)['error_count'] == 0


def test_human_review_overrides_without_erasing_history(tool, tmp_path, capsys):
    tool.cmd_inventory(SimpleNamespace(mission=MISSION))
    batch = tmp_path / 'batch.json'
    batch.write_text(json.dumps([
        {'point_id': 'B03_FAC1_E00_P0.062500', 'status': 'needs_review', 'defects': [], 'justification': 'Doute.'},
        {'point_id': 'B03_FAC1_E01_P0.062500', 'status': 'needs_review', 'defects': [], 'justification': 'Doute.'}]))
    tool.cmd_record(SimpleNamespace(batch=str(batch)))
    review = tmp_path / 'review.json'
    review.write_text(json.dumps([
        {'point_id': 'B03_FAC1_E00_P0.062500', 'status': 'defect_detected', 'justification': 'Vérification humaine.',
         'defects': [{'type': 'leakage', 'location': 'arête', 'description': 'Classe retenue', 'certainty': 'medium'}]},
        {'point_id': 'B03_FAC1_E01_P0.062500', 'status': 'no_defect', 'defects': [],
         'justification': 'Vérification humaine.'}]))
    tool.cmd_human_review(SimpleNamespace(batch=str(review)))
    for bad in ([{'point_id': 'B03_FAC3_E00_P0.250000', 'status': 'no_defect', 'defects': [], 'justification': 'x'}],
                [{'point_id': 'B03_FAC1_E01_P0.062500', 'status': 'no_defect', 'defects': [], 'justification': 'x'}] * 2):
        review.write_text(json.dumps(bad))                          # never analysed / duplicated: nothing written
        with pytest.raises(ValueError):
            tool.cmd_human_review(SimpleNamespace(batch=str(review)))
    lines = [json.loads(l) for l in tool.JOURNAL.read_text().splitlines()]
    assert len(lines) == 4 and [l['analysis_source'] for l in lines] == ['claude_vision'] * 2 + ['human_review'] * 2
    assert lines[2]['previous_status'] == 'needs_review' and lines[2]['human_review_status'] == 'confirmed'
    progress = json.loads(tool.PROGRESS.read_text())
    assert progress['needs_review_points'] == [] and progress['status_counts']['defect_detected'] == 1
    assert progress['human_reviewed_points'] == ['B03_FAC1_E00_P0.062500', 'B03_FAC1_E01_P0.062500']
    tool.cmd_assemble(SimpleNamespace())
    point = json.loads(tool.OUTPUT.read_text())['points']['B03_FAC1_E00_P0.062500']
    assert point['analysis_source'] == 'human_review' and point['human_review_status'] == 'confirmed'
    assert point['class_ids'] == [1] and point['defect_types'] == ['leakage']
    capsys.readouterr()
    tool.cmd_check(SimpleNamespace())
    assert json.loads(capsys.readouterr().out)['error_count'] == 0


def test_atomic_write_keeps_files_readable_by_the_api_container(tool, tmp_path):
    # Regression: mkstemp's 0600 mode made the API (another user) crash on start.
    target = tmp_path / 'ref' / 'image_defects.json'
    tool.atomic_write(target, '{}')
    assert target.stat().st_mode & 0o777 == 0o644
