import ast
import copy
import importlib.util
import json
import math
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock,patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/navigation'))
from safety.config import load_config
from safety.collisions import navigation_boxes
from safety.obstacles import Box,ObstacleMap
from safety.recovery import Recovery,vertical_recovery
from safety.ros_guard import NavigationGuard
from flight_gates import (settled_launch,home_landing,physical_landing_settled,
                          physical_contact_settled,HomeApproach,home_corridor_safe)
from saada_sorties import choose,commit
from safety.trajectory import (return_route, cached_route_progresses,
                               cached_route_is_safe, obstacle_tracking_margin)


def pose(x=54.,y=-44.,z=.02):
    return NS(pose=NS(position=NS(x=x,y=y,z=z)))


class SaadaReturnTests(unittest.TestCase):
    def test_route_planning_hold_reanchors_only_when_current_pose_is_safe(self):
        tree=ast.parse((ROOT/'scripts/navigation/safety/ros_guard.py').read_text())
        klass=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NavigationGuard')
        method=next(n for n in klass.body if isinstance(n,ast.FunctionDef) and n.name=='_hold_recovery_action')
        namespace={}
        exec(compile(ast.Module(body=[method],type_ignores=[]),'ros_guard.py','exec'),namespace)
        guard=NS(map=NS(point_free=Mock(side_effect=[True,True]),segment_free=Mock(return_value=False)),hold=(1.,0.,5.))
        self.assertEqual(namespace['_hold_recovery_action'](guard,(.9,0.,5.)),'reanchor_current_position')
        guard.map.point_free=Mock(return_value=False)
        self.assertEqual(namespace['_hold_recovery_action'](guard,(.9,0.,5.)),'unsafe_current_position')

    def test_segment_diagnostic_identifies_dynamic_clearance_sample(self):
        config={'ground_z':0.,'navigation':{'obstacle_clearance':.06,'min_wall_distance':0.,
            'roof_clearance':.1,'ground_clearance':0.,'resolution':.1}}
        obstacles=ObstacleMap(config)
        obstacles.update([(0.10,0.,5.)],voxel_size=.01)
        start=(0.,0.,5.);end=(.2,0.,5.)
        self.assertTrue(obstacles.point_free(start))
        self.assertTrue(obstacles.point_free(end))
        self.assertFalse(obstacles.segment_free(start,end))
        diagnostic=obstacles.segment_clearance_diagnostics(start,end)
        self.assertEqual(diagnostic['blocking_reason'],'sampled_clearance')
        self.assertEqual(diagnostic['clearance']['blocking_reason'],'live_occupied_voxel_clearance')

    def test_waypoint_timeout_tracks_stalls_instead_of_total_route_duration(self):
        tree=ast.parse((ROOT/'scripts/navigation/safety/ros_guard.py').read_text())
        klass=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NavigationGuard')
        method=next(n for n in klass.body if isinstance(n,ast.FunctionDef) and n.name=='_waypoint_timeout_expired')
        namespace={'math':math}
        exec(compile(ast.Module(body=[method],type_ignores=[]),'ros_guard.py','exec'),namespace)
        guard=NS(config={'navigation':{'waypoint_timeout':120.,'waypoint_progress_epsilon_m':.1}},
                 node=NS(get_logger=Mock()),request_sim_started=0.,
                 request_initial_distance_m=95.,request_best_distance_m=95.)

        # A route that takes longer than 120 s is allowed while measured
        # distance keeps decreasing, even when it crosses intermediate legs.
        now=2.
        distance=95.
        for _ in range(70):
            distance-=1.3
            self.assertFalse(namespace['_waypoint_timeout_expired'](guard,(distance,0.,5.),(0.,0.,5.),now))
            now+=2.
        self.assertGreater(now,120.)

        # Once progress stops, the original timeout still fails closed.
        stuck_at=guard.request_sim_started
        self.assertFalse(namespace['_waypoint_timeout_expired'](guard,(distance,0.,5.),(0.,0.,5.),stuck_at+119.9))
        self.assertTrue(namespace['_waypoint_timeout_expired'](guard,(distance,0.,5.),(0.,0.,5.),stuck_at+120.1))
        guard.node.get_logger().warning.assert_called_once()

    def test_stalled_return_replans_once_from_fresh_safe_physical_pose(self):
        guard=NavigationGuard.__new__(NavigationGuard)
        now=time.monotonic()
        guard._return_timeout_replanned=False
        guard.pose_time=guard.map_time=now
        guard.config={'navigation':{'pose_timeout':2.,'map_timeout':10.,'obstacle_tracking_margin':.3}}
        guard.map=NS(point_free=Mock(return_value=True),planning_map=Mock(return_value='snapshot'))
        guard.fence=NS(contains=Mock(return_value=True))
        guard.pool=NS(submit_search=Mock(return_value='fresh-route-future'))
        guard.travelled=[(-79.,68.,3.),(-54.5,67.,3.)]
        guard.route=[(-52.5,49.5,3.),(-31.,37.5,3.)]
        guard.node=NS(get_logger=Mock(return_value=Mock()),_publish_status=Mock())

        position=(-52.5,49.5,2.5)
        goal=(-.05,.02,3.4)
        self.assertTrue(guard._replan_return_after_timeout(position,goal,780.))
        self.assertTrue(guard._return_timeout_replanned)
        self.assertEqual(guard.hold,position)
        self.assertEqual(guard.route,[])
        self.assertEqual(guard.future,'fresh-route-future')
        self.assertEqual(guard.request_sim_started,780.)
        guard.pool.submit_search.assert_called_once()
        args=guard.pool.submit_search.call_args.args
        # ISS-45: the search is named, then run by the planner process.
        self.assertEqual(args[0],'return_route')
        from safety.planning_worker import _function
        self.assertIs(_function(args[0]),return_route)
        self.assertEqual(args[1:3],(position,goal))
        self.assertEqual(args[3:6],(guard.config,'snapshot',tuple(guard.travelled)))
        self.assertIs(args[6],guard.map)
        guard.map.point_free.assert_called_once_with(position)
        guard.fence.contains.assert_called_once_with(position,safe=True)

    def test_stalled_return_replan_fails_closed_for_stale_or_unsafe_state_and_no_loop(self):
        guard=NavigationGuard.__new__(NavigationGuard)
        guard._return_timeout_replanned=False
        guard.pose_time=guard.map_time=time.monotonic()-20.
        guard.config={'navigation':{'pose_timeout':2.,'map_timeout':10.}}
        guard.map=NS(point_free=Mock(return_value=True),planning_map=Mock())
        guard.fence=NS(contains=Mock(return_value=True))
        guard.node=NS(get_logger=Mock(return_value=Mock()))
        guard.pool=NS(submit_search=Mock(),submit=Mock())
        self.assertFalse(guard._replan_return_after_timeout((1.,2.,3.),(0.,0.,3.),10.))
        guard.map_time=time.monotonic()
        guard.pose_time=time.monotonic()
        guard.map.point_free.return_value=False
        self.assertFalse(guard._replan_return_after_timeout((1.,2.,3.),(0.,0.,3.),11.))
        guard.map.point_free.return_value=True
        guard.fence.contains.return_value=False
        self.assertFalse(guard._replan_return_after_timeout((1.,2.,3.),(0.,0.,3.),12.))
        guard._return_timeout_replanned=True
        guard.fence.contains.return_value=True
        self.assertFalse(guard._replan_return_after_timeout((1.,2.,3.),(0.,0.,3.),13.))
        guard.pool.submit_search.assert_not_called()
        guard.pool.submit.assert_not_called()

    def test_return_planning_uses_measured_conservative_obstacle_margin(self):
        cfg={'navigation':{'obstacle_tracking_margin':.3}}
        self.assertEqual(obstacle_tracking_margin(cfg,returning_home=True),1.0)
        self.assertEqual(obstacle_tracking_margin(cfg,returning_home=False),.3)
        cfg['navigation']['obstacle_tracking_margin']=1.4
        self.assertEqual(obstacle_tracking_margin(cfg,returning_home=True),1.4)

    def test_preflight_and_runtime_validate_return_cache_with_return_margin(self):
        """Both route creation and cache acceptance must use the return snapshot."""
        guard_tree=ast.parse((ROOT/'scripts/navigation/safety/ros_guard.py').read_text())
        guard_class=next(n for n in guard_tree.body if isinstance(n,ast.ClassDef)
                         and n.name=='NavigationGuard')
        track=next(n for n in guard_class.body if isinstance(n,ast.FunctionDef)
                   and n.name=='track')
        cached_gate=next(n for n in ast.walk(track) if isinstance(n,ast.Call)
                         and isinstance(n.func,ast.Name)
                         and n.func.id=='cached_route_is_safe')
        self.assertEqual(cached_gate.args[3].id,'snapshot')

        preflight_tree=ast.parse((ROOT/'scripts/navigation/preflight_city_coverage.py').read_text())
        check=next(n for n in preflight_tree.body if isinstance(n,ast.FunctionDef)
                   and n.name=='check')
        # The preflight uses the same return planner as the live controller,
        # on the return-margin snapshot, and without the nominal-clearance
        # corridor fallback (travelled_map=None) before arming.
        return_calls=[n for n in ast.walk(check) if isinstance(n,ast.Call)
                      and isinstance(n.func,ast.Name) and n.func.id=='plan_return_route']
        self.assertEqual(len(return_calls),1)
        self.assertEqual(return_calls[0].args[3].id,'return_obstacles')
        self.assertIsNone(return_calls[0].args[5].value)

    def test_cached_coverage_route_is_not_replayed_from_behind_after_recovery(self):
        goal=(-49.07535,10.28857,2.13174)
        sortie_route=[(-6.5,9.,2.13174),goal]
        # The original sortie starts at H and its first transit point advances
        # toward this facade. After a geofence recovery at the facade, replaying
        # that same route would send the drone 42 m back toward its old start.
        self.assertTrue(cached_route_progresses((0.,0.,2.1),sortie_route,goal))
        self.assertFalse(cached_route_progresses((-49.08,10.30,2.11),sortie_route,goal))

    def test_preflighted_return_route_may_begin_with_safe_detour_away_from_home(self):
        home=(0.,0.,5.)
        start=(-97.4,11.2,10.5)
        # The known return corridor first rejoins a point behind the aircraft
        # before proceeding home around the building. Its complete path is
        # separately checked against the live map by NavigationGuard.track.
        route=[(-100.9,9.7,5.3),(-57.5,.5,15.9),(-7.,.5,13.),home]
        self.assertFalse(cached_route_progresses(start,route,home))
        self.assertTrue(cached_route_progresses(start,route,home,allow_initial_backtrack=True))

    def test_cached_return_detour_is_used_only_when_every_live_segment_and_fence_pass(self):
        home=(0.,0.,5.); start=(-97.4,11.2,10.5)
        route=[(-100.9,9.7,5.3),(-57.5,.5,15.9),(-7.,.5,13.),home]
        obstacles=NS(segment_free=Mock(return_value=True))
        fence=NS(contains=Mock(return_value=True))
        self.assertTrue(cached_route_is_safe(start,route,home,obstacles,fence,
                                             allow_initial_backtrack=True))
        self.assertEqual(obstacles.segment_free.call_count,len(route))
        obstacles.segment_free=Mock(side_effect=[True,True,False])
        self.assertFalse(cached_route_is_safe(start,route,home,obstacles,fence,
                                              allow_initial_backtrack=True))
        fence.contains=Mock(side_effect=[True,True,False,True])
        obstacles.segment_free=Mock(return_value=True)
        self.assertFalse(cached_route_is_safe(start,route,home,obstacles,fence,
                                              allow_initial_backtrack=True))

    def test_interrupted_return_reuses_flown_corner_when_search_exhausted(self):
        cfg=load_config(ROOT/'config/environments/residence_saada.yaml')
        # A wall separates home and the interruption point. The drone flew
        # around its north edge, stopping before the last planned photograph.
        home=(52.,-44.,5.);start=(62.,-44.,5.)
        history=[home,(52.,-35.,5.),(62.,-35.,5.),(62.,-43.,5.)]
        obstacles=ObstacleMap(cfg,[Box((56.,-46.,0.),(58.,-40.,10.),'wall')])
        with patch('safety.trajectory.route',return_value=None):
            points=return_route(start,home,cfg,obstacles,history)
        self.assertTrue(points)
        self.assertEqual(points[-1],home)
        self.assertTrue(all(obstacles.segment_free(a,b) for a,b in zip([start,*points],points)))

    def test_return_history_rejects_new_obstacle_or_disconnected_pose(self):
        cfg=load_config(ROOT/'config/environments/residence_saada.yaml')
        home=(52.,-44.,5.);start=(62.,-44.,5.)
        history=[home,(52.,-35.,5.),(62.,-35.,5.)]
        obstacles=ObstacleMap(cfg,[Box((56.,-46.,0.),(58.,-40.,10.),'wall'),
                                   Box((61.,-41.,0.),(63.,-40.,10.),'new_obstacle')])
        with patch('safety.trajectory.route',return_value=None):
            self.assertIsNone(return_route(start,home,cfg,obstacles,history))

    def test_return_prefers_successful_current_position_search(self):
        cfg=load_config(ROOT/'config/environments/residence_saada.yaml')
        obstacles=ObstacleMap(cfg,[])
        with patch('safety.trajectory.route',return_value=[(0.,0.,5.)]):
            self.assertEqual(return_route((1.,0.,5.),(0.,0.,5.),cfg,obstacles,[]),[(0.,0.,5.)])
        self.assertEqual(obstacles.last_return_plan['strategy'],'astar_return_margin')

    def test_low_breach_can_climb_through_virtual_floor_but_not_wall(self):
        cfg=load_config(ROOT/'config/environments/residence_saada.yaml')
        obstacles=ObstacleMap(cfg,[Box((50,-50,.4),(60,-40,.46),'curb')])
        current=(54.,-44.,1.80);target=(54.,-44.,2.25)
        self.assertFalse(obstacles.segment_free(current,target))
        from safety.geofence import Geofence
        from safety.recovery import VERTICAL_ESCAPE_ABOVE_FLOOR_M
        fence=Geofence(cfg['geofence'])
        strong=(54.,-44.,min(fence.safe_high[2],max(target[2],fence.safe_low[2]+VERTICAL_ESCAPE_ABOVE_FLOOR_M)))
        # Decisive climb to safe floor + 1 m (run 214901), same checks.
        self.assertEqual(vertical_recovery(current,target,cfg,obstacles),strong)
        self.assertIsNone(vertical_recovery((54.,-44.,.43),target,cfg,obstacles))
        # A higher obstacle that blocks only the strong climb falls back to the nominal height.
        partial=ObstacleMap(cfg,[Box((50,-50,.4),(60,-40,.46),'curb'),Box((53,-45,target[2]+2.5),(55,-43,target[2]+3.),'eave')])
        self.assertIn(vertical_recovery(current,target,cfg,partial),(strong,target))
        blocked=ObstacleMap(cfg,[Box((53,-45,1.9),(55,-43,3.))])
        self.assertIsNone(vertical_recovery(current,target,cfg,blocked))

    def test_vertical_exception_cannot_make_a_low_horizontal_transit(self):
        cfg=load_config(ROOT/'config/environments/residence_saada.yaml')
        obstacles=ObstacleMap(cfg,[])
        current=(54.,-44.,1.8)
        climb=vertical_recovery(current,(55.,-44.,2.25),cfg,obstacles)
        # Purely vertical: X/Y of the current pose, never the target's X.
        self.assertEqual(climb[:2],(54.,-44.))
        self.assertGreaterEqual(climb[2],2.25)

    def test_first_altitude_crossing_at_speed_is_not_a_settled_takeoff(self):
        self.assertFalse(settled_launch(pose(z=4.72),(54,-44,4.5),5.,.01,True,'OFFBOARD'))
        self.assertFalse(settled_launch(pose(z=4.5),(54,-44,4.5),0.,3.,True,'OFFBOARD'))
        self.assertTrue(settled_launch(pose(z=4.5),(54,-44,4.5),.1,.01,True,'OFFBOARD'))

    def test_real_world_home_uses_translation_once_and_requires_low_height(self):
        cfg=load_config(ROOT/'config/environments/residence_saada.yaml')
        cfg['world_to_odom']=[-54.,44.,.01]
        good=home_landing(pose(0.,0.,.03),cfg)
        self.assertEqual(good['status'],'landed_on_H')
        self.assertAlmostEqual(good['horizontal_error_m'],0.)
        self.assertEqual(home_landing(pose(.55,0.,.03),cfg)['status'],'outside_H')
        self.assertEqual(home_landing(pose(0.,0.,1.3),cfg)['status'],'above_H')

    def test_generic_glb_box_at_surveyed_h_contact_is_only_allowed_support(self):
        home=(.0496500972,-.2004594430,4.032068955)
        contact=-.4479310443
        cfg={'geofence':{'min_x':-10.,'max_x':10.,'min_y':-10.,'max_y':10.,
                         'min_z':-1.,'max_z':10.,'safety_margin':.2},
             'world_to_odom':[0.,0.,-.4599310443],
             'drone_home':{'collision_surface_world_z':.025,'skid_offset_m':.227}}
        approach=HomeApproach(home,contact,0.)
        position=(.0169331121,-.1712430278,-.4353423469)
        plate=Box((-.0328499061,-.2329594418,-.4469310443),
                  (.1321501005,-.1679594442,-.4349310443),'box_0271')
        obstacles=NS(boxes=[plate],segment_free=Mock(return_value=True))

        self.assertTrue(home_corridor_safe(position,approach,cfg,obstacles))

        nearby=Box((-.0028499061,-.2329594418,-.4469310443),
                   (.1621501005,-.1679594442,-.4349310443),'box_0272')
        obstacles.boxes=[nearby]
        self.assertFalse(home_corridor_safe(position,approach,cfg,obstacles))

    def test_disarmed_airborne_pose_is_not_the_final_landing_verdict(self):
        cfg=load_config(ROOT/'config/environments/residence_saada.yaml')
        airborne=home_landing(pose(54.549,-44,1.292),cfg)
        self.assertEqual(airborne['status'],'outside_H')
        self.assertFalse(physical_landing_settled(airborne,0.,.01))
        settled=home_landing(pose(54.277438474,-43.884464906,.018965306),cfg)
        self.assertEqual(settled['status'],'landed_on_H')
        self.assertAlmostEqual(settled['horizontal_error_m'],.300533633,places=6)
        self.assertTrue(physical_landing_settled(settled,.01,.01))

    def test_off_home_contact_can_finalize_but_does_not_count_as_home_return(self):
        cfg=load_config(ROOT/'config/environments/residence_saada.yaml')
        cfg['world_to_odom']=[-54.,44.,.01]
        roof_contact=home_landing(pose(0.,0.,12.94),cfg)
        self.assertEqual(roof_contact['status'],'above_H')
        self.assertTrue(physical_contact_settled(.01,.01))
        self.assertFalse(physical_contact_settled(.30,.01))
        self.assertFalse(physical_contact_settled(.01,2.01))
        # A settled contact away from H remains a failed return.
        self.assertNotEqual(roof_contact['status'],'landed_on_H')

    def test_runtime_sdf_is_used_and_map_pose_is_not_applied_again(self):
        cfg=load_config(ROOT/'config/environments/residence_saada.yaml')
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);(p/'environment.glb').touch()
            (p/'world.sdf').write_text('<sdf><world><model name="custom_houses_collision"><link><collision name="one"><pose>54 -44 .025 0 0 0</pose><geometry><box><size>1.5 1.5 .05</size></box></geometry></collision></link></model></world></sdf>')
            (p/'world_preparation.json').write_text('{"collisions":1}')
            cfg['_path']=str(p/'navigation_config.yaml');cfg['world_to_odom']=[-54,44,1]
            boxes=navigation_boxes(cfg)
        self.assertEqual(len(boxes),1)
        self.assertEqual(boxes[0].low,(-.75,-.75,1.))
        self.assertEqual(boxes[0].high,(.75,.75,1.05))

    def test_sortie_preserves_verified_captures_even_when_return_fails(self):
        original=dict(waypoints=[dict(building_id='B',facade_id='F',floor_ref='L',sample=i/10) for i in range(5)])
        checkpoint=dict(completed=[],failed=[])
        first=choose(copy.deepcopy(original),checkpoint,2)
        result=dict(landing_result=dict(status='landed_on_H',horizontal_error_m=.1),
            coverage_keys_photographed=first['sortie']['selected_keys'],sortie=first['sortie'],
            verified_observations=[dict(coverage_key=k,image=f'/run/{i}.jpg') for i,k in enumerate(first['sortie']['selected_keys'])])
        commit(checkpoint,result)
        next_sortie=choose(copy.deepcopy(original),checkpoint,2)
        self.assertFalse(set(first['sortie']['selected_keys'])&set(next_sortie['sortie']['selected_keys']))
        before=copy.deepcopy(checkpoint)
        result['landing_result']=dict(status='outside_H',horizontal_error_m=.55)
        commit(checkpoint,result)
        self.assertEqual(checkpoint['completed'],before['completed'])
        self.assertEqual(checkpoint['observations'],before['observations'])
        self.assertFalse(checkpoint['last_return']['confirmed'])
        self.assertTrue(checkpoint['stop_cause'].startswith('return_to_H_failed'))

    def test_mode_requests_have_no_OFFBOARD_backlog_during_landing(self):
        tree=ast.parse((ROOT/'scripts/navigation/path_follower.py').read_text())
        method=next(m for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='PathFollower' for m in n.body if isinstance(m,ast.FunctionDef) and m.name=='_call_set_mode')
        ns=dict(time=time,sys=sys,json=json,SetMode=NS(Request=lambda **k:NS(**k)))
        exec(compile(ast.Module(body=[method],type_ignores=[]),'path_follower.py','exec'),ns)
        future=Mock();future.done.return_value=False
        logger=Mock()
        node=NS(landing=False,guard=NS(fallback_mode=None),mode_cli=Mock(),_mode_pending=None,
            pose=None,current_status='WAITING_FOR_PREFLIGHT',state=NS(armed=False,mode='AUTO.LOITER'),
            _returning_home=False,_stop_reason=None,_battery_end=100.,
            path=[NS(pose=NS(position=NS(x=1.25,y=-2.5,z=3.75)))],
            get_logger=lambda:logger)
        node.mode_cli.call_async.return_value=future
        for _ in range(50):ns['_call_set_mode'](node,'OFFBOARD')
        self.assertEqual(node.mode_cli.call_async.call_count,1)
        self.assertIn('caller',logger.warning.call_args.args[0])
        self.assertIn('"target_odom": [1.25, -2.5, 3.75]',logger.warning.call_args.args[0])
        node.landing=True
        ns['_call_set_mode'](node,'AUTO.LAND')
        ns['_call_set_mode'](node,'OFFBOARD')
        self.assertEqual(node.mode_cli.call_async.call_count,2)

    def test_landing_failure_does_not_overwrite_initial_return_reason(self):
        spec=importlib.util.spec_from_file_location('write_run_status',ROOT/'scripts/analysis/write_run_status.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);(p/'anomalies').mkdir()
            (p/'navigation.log').write_text('[MISSION] Stopping because: Return corridor obstructed\n[MISSION] Incomplete: landed_outside_H')
            (p/'anomalies/inspection_report.json').write_text(json.dumps(dict(navigation=dict(stop_reason='landed_outside_H'))))
            result=module.summarize(p,1,'succeeded')
            self.assertEqual(result['initial_return_reason'],'Return corridor obstructed')
            self.assertEqual(result['landing_result']['logged_status'],'outside_H')
            self.assertEqual(result['landing_result']['status'],'unverified')
