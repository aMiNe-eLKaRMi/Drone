import math
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/navigation'))
from city_coverage import building_inspection_plan
from safety.config import load_config, ROOT
from safety.obstacles import ObstacleMap, glb_boxes, Box
from safety.geofence import command_geofence
from safety.trajectory import route


def test_real_city_has_multiple_safe_facades_on_every_building():
    cfg = load_config(ROOT/'config/environments/moroccan_mini_city_v2.yaml')
    boxes = glb_boxes(ROOT/'gazebo_simulation/worlds'/cfg['environment']['glb'],cfg['map_pose'])
    plan = building_inspection_plan(cfg,boxes)
    obstacles = ObstacleMap(cfg,boxes)
    items = plan['waypoints']
    assert plan['buildings_planned'] == 16
    assert len(items) >= 80 and plan['facades_planned'] >= 40
    assert len({w['waypoint_id'] for w in items}) == len(items)
    for building in {w['building_id'] for w in items}:
        assert len({w['facade_id'] for w in items if w['building_id']==building}) >= 2
    for w in items:
        p = (w['x'],w['y'],w['z'])
        target = (w['target_x'],w['target_y'],w['target_z'])
        assert command_geofence(cfg).contains(p,safe=True)
        assert obstacles.point_free(p) and obstacles.visible(p,target)
        assert math.atan2(target[1]-p[1],target[0]-p[0]) == w['yaw']
        assert 2 <= w['camera_distance'] <= 5
    assert any(w['x'] < -15 for w in items) and any(w['x'] > 15 for w in items)
    assert any(w['y'] < -15 for w in items) and any(w['y'] > 15 for w in items)


def test_blocked_nearest_grid_cell_does_not_abort_reachable_route():
    cfg = load_config(ROOT/'config/environments/moroccan_mini_city_v2.yaml')
    cfg['navigation'].update(obstacle_clearance=.2,min_wall_distance=.2,resolution=.5,roof_clearance=.2)
    obstacles = ObstacleMap(cfg,[Box((0.,-1.,0.),(.01,1.,9.)),Box((-.5,2.,0.),(0.,2.2,9.))])
    start,goal = (-.25,0.,5.),(-.25,5.,5.)
    assert obstacles.point_free(start)
    assert not obstacles.point_free((0.,0.,5.))  # Original rounding choice.
    assert not obstacles.segment_free(start,goal)
    points = route(start,goal,cfg,obstacles)
    assert points
    for a,b in zip([start,*points],points):
        assert obstacles.segment_free(a,b)


def test_planned_route_reserves_tracking_error_without_teleporting_start():
    cfg = load_config(ROOT/'config/environments/moroccan_mini_city_v2.yaml')
    nominal = ObstacleMap(cfg,[Box((-1.,-1.,0.),(1.,1.,7.))])
    planned = nominal.planning_map(.3)
    start,goal = (3.1,0.,5.),(7.,5.,5.)
    assert nominal.point_free(start) and not planned.point_free(start)
    points = route(start,goal,cfg,planned)
    assert points
    assert all(planned.point_free(p) for p in points)
    for a,b in zip([start,*points],points):
        assert nominal.segment_free(a,b)


def test_exact_coordinate_planes_preserve_narrow_safe_facade_corridor():
    cfg = load_config(ROOT/'config/environments/moroccan_mini_city_v2.yaml')
    cfg['navigation']['map_uncertainty_margin'] = 0.
    cfg['geofence'].update(min_x=-5.,max_x=5.,min_y=-5.,max_y=5.,safety_margin=1.)
    nominal = ObstacleMap(cfg,[Box((-1.25,-1.,0.),(1.,1.,7.))])
    planned = nominal.planning_map(.3)
    start,goal = (0.,4.,5.),(-3.58,0.,5.)
    assert planned.point_free(goal)
    assert not planned.point_free((-3.5,0.,5.))
    points = route(start,goal,cfg,planned)
    assert points and points[-1] == goal
    for a,b in zip([start,*points],points):
        assert nominal.segment_free(a,b)


def test_departing_narrow_corridor_tolerates_tracking_outside_command_inset():
    cfg = load_config(ROOT/'config/environments/moroccan_mini_city_v2.yaml')
    cfg['navigation']['map_uncertainty_margin'] = 0.
    cfg['geofence'].update(min_x=-5.,max_x=5.,min_y=-5.,max_y=5.,safety_margin=1.)
    nominal = ObstacleMap(cfg,[Box((-1.25,-1.,0.),(1.,1.,7.))])
    planned = nominal.planning_map(.3)
    start,goal = (-3.7,0.,5.),(0.,3.5,5.)
    assert nominal.point_free(start)
    assert not command_geofence(cfg).contains(start,safe=True)
    points = route(start,goal,cfg,planned)
    assert points and points[-1] == goal
    for a,b in zip([start,*points],points):
        assert nominal.segment_free(a,b)


def test_rejected_view_backoff_is_validated_and_preserves_requested_identity():
    from types import SimpleNamespace
    from unittest.mock import Mock
    from geometry_msgs.msg import PoseStamped
    from safety.ros_guard import NavigationGuard
    cfg = load_config(ROOT/'config/environments/moroccan_mini_city_v2.yaml')
    nominal = ObstacleMap(cfg,[Box((4.,-5.,0.),(5.,5.,10.))])
    pose = PoseStamped()
    pose.pose.position.x,pose.pose.position.z = 1.5,5.
    guard = SimpleNamespace(target=(4.,0.,5.5),map=nominal,config=cfg,
        view_overrides={},view_target_overrides={},replans={},reset=Mock(),node=Mock())
    assert NavigationGuard.improve_initial_view(guard,pose,pose)
    updated = guard.view_overrides[(1.5,0.,5.)]
    assert updated[0] < 1.5
    assert nominal.segment_free((1.5,0.,5.),updated)
    assert pose.pose.position.x == 1.5


def test_featureless_facade_reframes_roof_edge_without_changing_view_id():
    from types import SimpleNamespace
    from unittest.mock import Mock
    from geometry_msgs.msg import PoseStamped
    from safety.ros_guard import NavigationGuard
    cfg = load_config(ROOT/'config/environments/moroccan_mini_city_v2.yaml')
    obstacles = ObstacleMap(cfg,[Box((4.,-5.,0.),(5.,5.,12.),'Building')])
    pose = PoseStamped()
    pose.pose.position.x,pose.pose.position.z = 1.,5.
    guard = SimpleNamespace(target=(4.,0.,5.5),map=obstacles,config=cfg,
        view_overrides={},view_target_overrides={},replans={},reset=Mock(),node=Mock())
    assert NavigationGuard.improve_initial_view(guard,pose,pose,'image lacks inspectable detail')
    updated = guard.view_overrides[(1.,0.,5.)]
    target = guard.view_target_overrides[(1.,0.,5.)]
    assert updated[2] > 10. and target[2] > 10.
    assert obstacles.segment_free((1.,0.,5.),updated)
    assert pose.pose.position.z == 5.


def test_roof_reframing_never_exits_geofence():
    from types import SimpleNamespace
    from unittest.mock import Mock
    from geometry_msgs.msg import PoseStamped
    from safety.ros_guard import NavigationGuard
    cfg = load_config(ROOT/'config/environments/moroccan_mini_city_v2.yaml')
    obstacles = ObstacleMap(cfg,[Box((4.,-5.,0.),(5.,5.,30.),'Building')])
    pose = PoseStamped()
    pose.pose.position.x,pose.pose.position.z = 1.,5.
    guard = SimpleNamespace(target=(4.,0.,5.5),map=obstacles,config=cfg,
        view_overrides={},view_target_overrides={},replans={},reset=Mock(),node=Mock())
    assert NavigationGuard.improve_initial_view(guard,pose,pose,'image lacks inspectable detail')
    updated = guard.view_overrides[(1.,0.,5.)]
    assert updated[2] == 5.
