import ast
import copy
import importlib.util
import json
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
from flight_gates import settled_launch,home_landing,physical_landing_settled
from saada_sorties import choose,commit
from safety.trajectory import return_route


def pose(x=54.,y=-44.,z=.02):
    return NS(pose=NS(position=NS(x=x,y=y,z=z)))


class SaadaReturnTests(unittest.TestCase):
    def test_interrupted_return_reuses_flown_corner_when_search_exhausted(self):
        cfg=load_config(ROOT/'config/environments/residence_saada.yaml')
        # A wall separates home and the interruption point. The drone flew
        # around its north edge, stopping before the last planned photograph.
        home=(52.,-44.,5.);start=(62.,-44.,5.)
        history=[home,(52.,-35.,5.),(62.,-35.,5.),(62.,-43.,5.)]
        obstacles=ObstacleMap(cfg,[Box((56.,-46.,0.),(58.,-40.,10.),'wall')])
        with patch('safety.trajectory.replan',return_value=None):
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
        with patch('safety.trajectory.replan',return_value=None):
            self.assertIsNone(return_route(start,home,cfg,obstacles,history))

    def test_return_prefers_successful_current_position_search(self):
        with patch('safety.trajectory.replan',return_value=[(0.,0.,5.)]):
            self.assertEqual(return_route((1.,0.,5.),(0.,0.,5.),{},None,[]),[(0.,0.,5.)])

    def test_low_breach_can_climb_through_virtual_floor_but_not_wall(self):
        cfg=load_config(ROOT/'config/environments/residence_saada.yaml')
        obstacles=ObstacleMap(cfg,[Box((50,-50,.4),(60,-40,.46),'curb')])
        current=(54.,-44.,1.80);target=(54.,-44.,2.25)
        self.assertFalse(obstacles.segment_free(current,target))
        self.assertEqual(vertical_recovery(current,target,cfg,obstacles),target)
        self.assertIsNone(vertical_recovery((54.,-44.,.43),target,cfg,obstacles))
        blocked=ObstacleMap(cfg,[Box((53,-45,1.9),(55,-43,3.))])
        self.assertIsNone(vertical_recovery(current,target,cfg,blocked))

    def test_vertical_exception_cannot_make_a_low_horizontal_transit(self):
        cfg=load_config(ROOT/'config/environments/residence_saada.yaml')
        obstacles=ObstacleMap(cfg,[])
        current=(54.,-44.,1.8)
        self.assertEqual(vertical_recovery(current,(55.,-44.,2.25),cfg,obstacles),(54.,-44.,2.25))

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

    def test_disarmed_airborne_pose_is_not_the_final_landing_verdict(self):
        cfg=load_config(ROOT/'config/environments/residence_saada.yaml')
        airborne=home_landing(pose(54.549,-44,1.292),cfg)
        self.assertEqual(airborne['status'],'outside_H')
        self.assertFalse(physical_landing_settled(airborne,0.,.01))
        settled=home_landing(pose(54.277438474,-43.884464906,.018965306),cfg)
        self.assertEqual(settled['status'],'landed_on_H')
        self.assertAlmostEqual(settled['horizontal_error_m'],.300533633,places=6)
        self.assertTrue(physical_landing_settled(settled,.01,.01))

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
        ns=dict(time=time,SetMode=NS(Request=lambda **k:NS(**k)))
        exec(compile(ast.Module(body=[method],type_ignores=[]),'path_follower.py','exec'),ns)
        future=Mock();future.done.return_value=False
        node=NS(landing=False,guard=NS(fallback_mode=None),mode_cli=Mock(),_mode_pending=None)
        node.mode_cli.call_async.return_value=future
        for _ in range(50):ns['_call_set_mode'](node,'OFFBOARD')
        self.assertEqual(node.mode_cli.call_async.call_count,1)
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
