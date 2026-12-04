"""Apartment selection inspects only that unit's exterior cells (Saada, no ROS)."""
import copy
import hashlib
import json
import math
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/navigation'))
from city_coverage import building_inspection_plan
from exterior_coverage import summarize
from safety.config import load_config
import apartment_surfaces as surf

REF = 'SAADA-PREVIEW-42-'
C1, C5, C6 = REF+'B03-E00-A01', REF+'B03-E01-A01', REF+'B03-E01-A02'


@pytest.fixture(scope='module')
def base():
    return load_config(ROOT/'config/environments/residence_saada.yaml')


def plan(base, apartments=(), buildings=None):
    cfg = copy.deepcopy(base)
    meta = json.loads((ROOT/'gazebo_simulation/worlds'/cfg['environment']['metadata']).read_text())
    ids = {b['reference']: b['source_building_id'] for b in meta['residia']['buildings']}
    if apartments:
        buildings = sorted({ids[a.rsplit('-', 2)[0]] for a in apartments})
    cfg['mission'].update(coverage_mode='buildings', building_geometry='residia', coverage_scope='all_exterior',
                          building_ids=buildings or [], apartment_refs=sorted(apartments))
    return building_inspection_plan(cfg)


def key(w):
    return (w['building_id'], w['facade_id'], w['floor_ref'], round(w['sample'], 8))


def test_two_units_of_one_floor_get_disjoint_plans_on_their_own_cells(base):
    a, b = plan(base, [C5]), plan(base, [C6])
    for result, unit in ((a, C5), (b, C6)):
        zones = {z['id']: z for z in result['apartment_surfaces']['zones']}
        assert result['waypoints']
        for w in result['waypoints']:
            assert w['target_apartment_ref'] == unit and w['selected_apartment_refs'] == [unit]
            assert zones[w['apartment_surface_id']]['apartment_ref'] == unit
            # The planned image shows no other unit (E01 views: separation strips at most).
            assert set(w['planned_shares']) <= {unit, 'separation'}
        assert len({w['facade_id'] for w in result['waypoints']}) == 2   # corner unit: two facades
    assert not {key(w) for w in a['waypoints']} & {key(w) for w in b['waypoints']}
    # Before the fix both plans held the same 28 views of the whole floor.
    assert len(a['waypoints']) < 28 and len(b['waypoints']) < 28


def test_multiple_selection_is_the_union_without_duplicates(base):
    both = plan(base, [C5, C6])
    keys = [key(w) for w in both['waypoints']]
    assert len(keys) == len(set(keys))
    single = {key(w) for w in plan(base, [C5])['waypoints']} | {key(w) for w in plan(base, [C6])['waypoints']}
    assert set(keys) == single
    assert [t['reference'] for t in both['apartment_targets']] == [C5, C6]


def test_ground_floor_overlap_with_the_unit_above_is_declared(base):
    result = plan(base, [C1])
    assert result['waypoints']
    for w in result['waypoints']:
        # Geofence keeps the lens above the ground-floor ceiling: the image
        # also shows C5. Never presented as an exclusive C1 photo.
        assert w['apartment_association'] == 'to_confirm'
        assert C5 in w['apartment_candidates'] and w['apartment_candidates'][0] == C1


def test_common_parts_and_separations_are_never_a_unit(base):
    result = plan(base, [C1])
    zones = result['apartment_surfaces']['zones']
    entrance = [z for z in zones if z['kind'] == 'common' and 'entrée' in z['label']]
    parapet = [z for z in zones if z['kind'] == 'common' and 'acrotère' in z['label']]
    assert len(entrance) == 1 and len(parapet) == 4
    walls = {f['reference']: f for f in result['apartment_surfaces']['facades'][REF+'B03']}

    def point(zone, t=None, z=None):
        p = [0., 0., (zone['z'][0]+zone['z'][1])/2 if z is None else z]
        p[zone['axis']] = zone['plane']
        p[1-zone['axis']] = (zone['tangent'][0]+zone['tangent'][1])/2 if t is None else t
        return p
    assert surf.locate_point(point(entrance[0]), zones)['kind'] == 'common'
    party = next(z for z in zones if z['kind'] == 'separation' and z['floor_ref'] == REF+'B03-E01'
                 and len(z['between']) == 2 and z['between'][0].startswith(REF+'B03-E01'))
    assert surf.locate_point(point(party), zones)['kind'] == 'separation'
    cell = next(z for z in zones if z.get('apartment_ref') == C5)
    assert surf.locate_point(point(cell), zones)['apartment_ref'] == C5
    in_air = point(cell)
    in_air[cell['axis']] += cell['sign']*2.     # 2 m in front of the wall
    assert surf.locate_point(in_air, zones) is None
    assert walls[cell['facade_ref']]['plane'] == cell['plane']


def test_unverified_layout_attributes_nothing(base, tmp_path):
    cfg = copy.deepcopy(base)
    meta = json.loads((ROOT/'gazebo_simulation/worlds'/cfg['environment']['metadata']).read_text())
    for a in meta['residia']['apartments']:
        if a['reference'] == C5:
            a['position_odom_m'][0] += 1.5     # marker no longer at its cell centroid
    (tmp_path/'environment.metadata.json').write_text(json.dumps(meta))
    cfg['_path'] = str(tmp_path/'navigation_config.json')
    cfg['mission'].update(coverage_mode='buildings', building_geometry='residia', coverage_scope='all_exterior',
                          building_ids=['preview_B002'], apartment_refs=[C5, C1])
    result = building_inspection_plan(cfg)
    layout = {l['floor_ref']: l for l in result['apartment_surfaces']['layout'][REF+'B03']}
    assert layout[REF+'B03-E01']['verified'] is False
    assert all(w['target_apartment_ref'] != C5 for w in result['waypoints'])
    assert not any(z.get('apartment_ref', '').startswith(REF+'B03-E01') for z in result['apartment_surfaces']['zones'])


def test_building_and_residence_plans_are_unchanged(base):
    b03 = plan(base, buildings=['preview_B002'])
    assert 'apartment_surfaces' not in b03 and 'apartment_targets' not in b03
    digest = hashlib.sha256(json.dumps(b03['waypoints'], sort_keys=True).encode()).hexdigest()[:16]
    assert len(b03['waypoints']) == 84 and digest == '09dede42fc76e823'   # baseline before this change
    residence = plan(base, buildings=[])
    assert len(residence['waypoints']) == 1628


def test_optical_pose_footprint_matches_level_model():
    camera = dict(horizontal_fov=math.radians(75), width=1280, height=720)
    facade = dict(axis=1, plane=10., tangent=(-5., 5.), z=(0., 9.))
    # Level camera looking +y: optical z -> +y, x -> +x... rotation of -90° about x.
    q = (-math.sqrt(.5), 0., 0., math.sqrt(.5))
    a = surf.footprint_level((0., 7., 4.), math.pi/2, facade, camera)
    b = surf.footprint_optical((0., 7., 4.), q, facade, camera)
    assert a == b
    assert a['tangent'] == [round(-3*math.tan(math.radians(37.5)), 4), round(3*math.tan(math.radians(37.5)), 4)]


def test_summary_reports_unit_surfaces_not_floor(base):
    result = plan(base, [C5])
    for number, w in enumerate(result['waypoints'], 1):
        w['waypoint_id'] = f'WP_{number:04d}'
    result = dict(result, apartment_targets=[dict(t, surfaces=[dict(r, waypoints=[w['waypoint_id'] for w in result['waypoints']
        if w['apartment_surface_id'] == r['surface_id']]) for r in t['surfaces']]) for t in result['apartment_targets']])
    done = summarize(result, photographed=[w['waypoint_id'] for w in result['waypoints']])
    unit = next(a for a in done['apartments'] if a['reference'] == C5)
    assert unit['coverage'] == 'presumed_sector_complete' and len(unit['surfaces']) == 2
    assert all(r['horizontal_coverage'] == 1.0 and r['vertical_coverage'] == 1.0 for r in unit['surfaces'])
    other = next(a for a in done['apartments'] if a['reference'] == C6)
    assert other['coverage'] == 'to_confirm'


def test_surface_table_follows_the_run_frame_translation(base):
    # Run 142835 (29 Nov): waypoints were moved to the aligned frame but the
    # zones were not, so no real exposure pose ever fell on a wall.
    from preflight_city_coverage import translate_apartment_surfaces
    result = plan(base, [C5])
    delta = [-53.9, 43.75, .25]
    moved = copy.deepcopy(result)
    translate_apartment_surfaces(moved, delta)
    zones = {z['id']: z for z in moved['apartment_surfaces']['zones']}
    w0, w1 = result['waypoints'][0], moved['waypoints'][0]
    zone0 = next(z for z in result['apartment_surfaces']['zones'] if z['id'] == w0['apartment_surface_id'])
    zone1 = zones[w0['apartment_surface_id']]
    axis = zone0['axis']
    assert zone1['plane'] == pytest.approx(zone0['plane']+delta[axis])
    assert zone1['tangent'][0] == pytest.approx(zone0['tangent'][0]+delta[1-axis])
    assert zone1['z'][0] == pytest.approx(zone0['z'][0]+delta[2])
    assert w1['planned_footprint']['z'][0] == pytest.approx(w0['planned_footprint']['z'][0]+delta[2])
    # A point on the wall, expressed in the run frame, is located in the moved table only.
    p = [0., 0., (zone0['z'][0]+zone0['z'][1])/2+delta[2]]
    p[axis] = zone0['plane']+delta[axis]
    p[1-axis] = (zone0['tangent'][0]+zone0['tangent'][1])/2+delta[1-axis]
    assert surf.locate_point(p, list(zones.values()))['apartment_ref'] == C5
    assert surf.locate_point(p, result['apartment_surfaces']['zones']) is None


def test_revisit_refused_for_candidates_off_the_wall_or_off_the_target(base):
    """Run 150450 (29 Nov, unit B8): ANOM_001 was projected ~2 m in front of
    the wall and 2.7 m high; its revisit produced three street views."""
    from safety.obstacles import glb_boxes
    from city_coverage import environment_asset
    boxes = glb_boxes(environment_asset(base), base['map_pose'], base['world_to_odom'])
    walls = [b for b in boxes if b.name.startswith(('Facade_', 'Doublage_'))]
    result = plan(base, [C5])
    zones = result['apartment_surfaces']['zones']
    cell = next(z for z in zones if z.get('apartment_ref') == C5)
    on_wall = [0., 0., (cell['z'][0]+cell['z'][1])/2]
    on_wall[cell['axis']] = cell['plane']
    on_wall[1-cell['axis']] = (cell['tangent'][0]+cell['tangent'][1])/2
    in_air = list(on_wall)
    in_air[cell['axis']] += cell['sign']*2.
    assert surf.revisit_scope_refusal(on_wall, walls, zones, {C5}) is None
    assert 'hors façade' in surf.revisit_scope_refusal(in_air, walls, zones, {C5})
    assert 'hors du secteur' in surf.revisit_scope_refusal(on_wall, walls, zones, {C6})
    # Building missions keep revisiting real wall candidates.
    assert surf.revisit_scope_refusal(on_wall, walls) is None


def test_ground_floor_sector_is_never_declared_complete(base):
    result = plan(base, [C1])
    for number, w in enumerate(result['waypoints'], 1):
        w['waypoint_id'] = f'WP_{number:04d}'
    result = dict(result, apartment_targets=[dict(t, surfaces=[dict(r, waypoints=[w['waypoint_id'] for w in result['waypoints']
        if w['apartment_surface_id'] == r['surface_id']]) for r in t['surfaces']]) for t in result['apartment_targets']])
    done = summarize(result, photographed=[w['waypoint_id'] for w in result['waypoints']])
    unit = next(a for a in done['apartments'] if a['reference'] == C1)
    # All planned photos taken, but the geofence keeps the lens above 2.45 m
    # (no gimbal): on FAC4 the lower part of the ground floor stays out of
    # frame, so the unit is not complete.
    assert unit['coverage'] == 'presumed_sector_incomplete'
    assert any(r['vertical_coverage'] < .99 for r in unit['surfaces'])
    # Since 30 Nov 2026 the fallback takes the farthest safe distance (ISS-19):
    # FAC1 is framed from 0.02 m at 5.95 m. A declared coverage must match
    # what the planned footprints really frame, never more.
    for target in result['apartment_targets']:
        for r in target['surfaces']:
            band = r['z'][1]-r['z'][0]
            low = min(w['planned_footprint']['z'][0] for w in result['waypoints'] if w['apartment_surface_id'] == r['surface_id'])
            assert r['vertical_coverage'] == pytest.approx((r['z'][1]-max(low, r['z'][0]))/band, abs=.01)


def test_sector_is_documented_as_presumption_not_proof(base):
    zones = plan(base, [C5])['apartment_surfaces']['zones']
    assert all(z['basis'] == 'presumed_sector_nearest_marker' for z in zones if z['kind'] == 'apartment')
    assert 'NOT a proof' in surf.__doc__


def test_ground_floor_fallback_frames_the_most_height(base):
    """ISS-19: when no safe distance frames the whole ground floor, the view
    must be the safe one that frames most of it (not the closest)."""
    result = plan(base, [C1])
    cfg = base['navigation']
    for w in result['waypoints']:
        assert cfg['min_wall_distance'] <= w['camera_distance'] <= cfg['max_wall_distance']+.01
    rows = [r for t in result['apartment_targets'] for r in t['surfaces']]
    # Before the fix both facades of C1 were framed at 57 % of their height.
    assert min(r['vertical_coverage'] for r in rows) > .8
