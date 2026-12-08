"""Sortie 13 (run 024401_295080): shallow live-voxel intrusion must be left, never landed in place by default."""
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/navigation'))
import numpy as np
import pytest
from safety.obstacles import Box, ObstacleMap
from safety.geofence import Geofence
from safety.recovery import live_voxel_escape, static_envelope_escape

CFG = {'navigation': dict(obstacle_clearance=2.0, roof_clearance=2.0, ground_clearance=1.0, resolution=.5,
                          max_search_nodes=30000, search_timeout=5., max_replan_attempts=3, planning_timeout=45.,
                          tracking_margin=.4, map_uncertainty_margin=.2, inspection_distance=3.),
       'ground_z': 0., 'geofence': dict(min_x=-30, max_x=30, min_y=-30, max_y=30, min_z=0, max_z=20,
                                         safety_margin=1.),
       'emergency': dict(recovery_timeout=20.)}
WALL = Box((-1., -20., 0.), (1., 20., 10.), 'wall')     # static envelope reaches x = 3.0
P = (3.15, 0., 6.7)                                      # 0.15 m outside it, like the incident (0.150 m)


def facade(x):
    """Facade voxels reconstructed at ``x`` (a little in front of the modelled wall)."""
    return np.array([[x, y, z] for y in np.arange(-3., 3.01, .2) for z in np.arange(4., 9.01, .2)])


def test_incident_geometry_escapes_straight_away_from_the_facade():
    live = ObstacleMap(CFG, [WALL]).with_dynamic(facade(1.35))   # voxel boxes end at x = 1.4 -> gap 1.75 m
    assert not live.point_free(P)                                # the conflict that caused AUTO.LAND
    assert static_envelope_escape(P, live, Geofence(CFG['geofence']), .4)[1]['refused'] == 'no_static_conflict'
    target, details = live_voxel_escape(P, live, Geofence(CFG['geofence']), .4)
    assert target is not None, details
    assert details['depth_m'] == pytest.approx(.25, abs=1e-6)
    assert target[0] > P[0] and abs(target[1]) < 1e-6 and target[2] >= P[2]
    assert live.point_free(target)                               # full 2 m clearance restored, not reduced
    assert target[0] - P[0] == pytest.approx(.25 + .3, abs=1e-6)


@pytest.mark.parametrize('voxels,reason', [
    (facade(2.05), 'deep_live_voxel_intrusion'),                           # 0.95 m from the voxels: too deep
    (np.r_[facade(1.35), facade(4.95)], None),                             # squeezed between two facades
])
def test_unsafe_or_ambiguous_escapes_are_refused(voxels, reason):
    live = ObstacleMap(CFG, [WALL]).with_dynamic(voxels)
    target, details = live_voxel_escape(P, live, Geofence(CFG['geofence']), .4)
    assert target is None and details['refused']
    if reason:
        assert details['refused'] == reason


def test_static_or_ground_conflicts_and_free_poses_are_not_handled_here():
    live = ObstacleMap(CFG, [WALL]).with_dynamic(facade(1.35))
    fence = Geofence(CFG['geofence'])
    assert live_voxel_escape((2.9, 0., 6.7), live, fence, .4)[1]['refused'] == 'static_conflict'
    assert live_voxel_escape((3.15, 0., .5), live, fence, .4)[1]['refused'] == 'ground_clearance_conflict'
    assert live_voxel_escape((9., 0., 6.7), live, fence, .4)[1]['refused'] == 'no_live_voxel_conflict'


def test_escape_that_would_leave_the_geofence_is_refused():
    cfg = dict(CFG, geofence=dict(min_x=-30, max_x=3.5, min_y=-30, max_y=30, min_z=0, max_z=20, safety_margin=0.))
    live = ObstacleMap(cfg, [WALL]).with_dynamic(facade(1.35))
    target, details = live_voxel_escape(P, live, Geofence(cfg['geofence']), .4)
    assert target is None and details['refused'] == 'escape_target_not_free'


def test_guard_tries_the_live_voxel_escape_after_the_static_refusal():
    from safety.ros_guard import NavigationGuard
    live = ObstacleMap(CFG, [WALL]).with_dynamic(facade(1.35))
    logger = SimpleNamespace(error=Mock(), warning=Mock())
    guard = SimpleNamespace(config=CFG, map=live, fence=Geofence(CFG['geofence']), reset=Mock(),
                            node=SimpleNamespace(get_logger=lambda: logger),
                            pose_command=lambda target, requested=None: ('setpoint', target),
                            MAX_ENVELOPE_ESCAPES=3)
    command = NavigationGuard._start_envelope_escape(guard, P, 'route_changed_current_position', None)
    assert command[0] == 'setpoint' and command[1][0] > P[0]
    logged = logger.warning.call_args[0][0]
    assert '[ENVELOPE_ESCAPE]' in logged and 'live_voxel' in logged and 'no_static_conflict' in logged
    logger.error.assert_not_called()
