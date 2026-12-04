import copy
import math
import pytest
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/navigation'))
sys.path.insert(0,str(ROOT/'scripts/simulation'))
from capture_evidence import (camera_profiles_compatible, expected_camera_position,
                              resolve_view_by_capture_key)
from camera_profiles import settings


def test_fluide_capture_geometry_is_compatible_across_8_and_4_hz():
    archived=settings('inspection','fluide')
    current=copy.deepcopy(archived)
    archived['update_rate']=8
    current['update_rate']=4
    assert camera_profiles_compatible(archived,current)


def test_capture_profile_rejects_changes_to_image_geometry():
    archived=settings('inspection','fluide')
    current=copy.deepcopy(archived)
    current['update_rate']=4
    current['width']=1920
    assert not camera_profiles_compatible(archived,current)


def test_capture_profile_rejects_different_camera_kind():
    archived=settings('inspection','fluide')
    current=settings('exploration','fluide')
    assert not camera_profiles_compatible(archived,current)


def test_capture_resolves_stable_key_when_execution_order_differs_from_plan_order():
    plan={'waypoints':[
        {'coverage_key':'key-a','building_id':'B1'},
        {'coverage_key':'key-b','building_id':'B1'},
        {'coverage_key':'key-c','building_id':'B2'},
    ]}
    exposure={'waypoint':1,'inspection_context':{'coverage_key':'key-c'}}
    assert resolve_view_by_capture_key(plan,exposure)==plan['waypoints'][2]


def test_capture_stable_key_must_be_unique_and_present():
    exposure={'waypoint':0,'inspection_context':{'coverage_key':'key-a'}}
    try:
        resolve_view_by_capture_key({'waypoints':[{'coverage_key':'key-a'},
                                                  {'coverage_key':'key-a'}]},exposure)
    except ValueError as exc:
        assert 'ambiguous' in str(exc)
    else:
        raise AssertionError('duplicate stable key was accepted')

    exposure['inspection_context']['coverage_key']='missing'
    try:
        resolve_view_by_capture_key({'waypoints':[{'coverage_key':'key-a'}]},exposure)
    except ValueError as exc:
        assert 'absent' in str(exc)
    else:
        raise AssertionError('unknown stable key was accepted')


def test_camera_mount_offset_uses_vehicle_yaw_not_optical_camera_rotation():
    import math
    import statistics
    from pathlib import Path
    import json

    run=ROOT/'rosbags/full_inspection_20261125_165239_118789'
    if not run.exists():
        # Keep the archived-run replay optional on machines without this run.
        return
    plan=json.loads((run/'coverage_plan.json').read_text())
    views={item['coverage_key']:item for item in plan['waypoints']}
    errors=[]
    for sidecar in sorted((run/'inspection_frames').glob('initial_*.json')):
        exposure=json.loads(sidecar.read_text())
        view=views[exposure['inspection_context']['coverage_key']]
        position=exposure['camera_pose']['position']
        expected=expected_camera_position(view)
        errors.append(math.dist(position,expected))
    assert len(errors)==36
    assert max(errors)<.3


def test_camera_mount_offset_rotates_in_body_xy_at_quarter_turn():
    result=expected_camera_position({'x':1.,'y':2.,'z':3.,'yaw':math.pi/2})
    assert result==pytest.approx([1.,2.13233,3.50078],abs=1e-8)
