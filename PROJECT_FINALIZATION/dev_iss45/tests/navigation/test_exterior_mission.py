"""Regression tests runnable without ROS: frame control, plan identity, coverage."""
import copy
import math
from pathlib import Path
from types import SimpleNamespace as NS
import sys
import unittest
from unittest.mock import Mock
import ast
import json

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/navigation'))
from navigation_frames import local_setpoint, yaw
from mission_plan import seal_plan, verify_plan, path_matches
from exterior_coverage import summarize
from city_coverage import building_inspection_plan
from safety.config import load_config
from safety.obstacles import ObstacleMap, Box
from safety.trajectory import via_checked_history


def pose(x=0.,y=0.,z=0.,heading=0.):
    return NS(header=NS(frame_id='odom'),pose=NS(position=NS(x=x,y=y,z=z),
        orientation=NS(x=0.,y=0.,z=math.sin(heading/2),w=math.cos(heading/2))))


class ExteriorMissionTests(unittest.TestCase):
    def test_position_controller_converges_after_quarter_turn_estimator_reset(self):
        physical=pose();target=pose(4.,1.,2.,.8)
        for _ in range(100):
            # Same physical location expressed in a frame rotated by +90deg.
            estimated=pose(100-physical.pose.position.y,200+physical.pose.position.x,
                           50+physical.pose.position.z,math.pi/2)
            command=local_setpoint(target,physical,estimated)
            dx=command.pose.position.x-estimated.pose.position.x
            dy=command.pose.position.y-estimated.pose.position.y
            physical.pose.position.x+=.1*dy
            physical.pose.position.y-=.1*dx
            physical.pose.position.z+=.1*(command.pose.position.z-estimated.pose.position.z)
        self.assertLess(math.dist(tuple(vars(physical.pose.position).values()),(4,1,2)),.001)

    def test_heading_wrap_does_not_command_full_turn(self):
        result=local_setpoint(pose(heading=math.pi),pose(heading=math.pi-.01),pose(heading=-math.pi+.01))
        self.assertAlmostEqual(math.remainder(yaw(result.pose.orientation)-(-math.pi+.02),2*math.pi),0.)

    def test_plan_rejects_wrong_path_or_changed_profile(self):
        cfg=dict(mission=dict(id='same'),world_to_odom=[0,0,0])
        plan=seal_plan(dict(waypoints=[dict(x=1,y=2,z=3,yaw=math.pi)]),cfg)
        verify_plan(plan,cfg)
        self.assertTrue(path_matches(plan,[pose(1,2,3,-math.pi)]))
        self.assertFalse(path_matches(plan,[pose(0,2,3,math.pi)]))
        altered=copy.deepcopy(cfg);altered['world_to_odom'][0]=1
        with self.assertRaises(ValueError): verify_plan(plan,altered)
        plan['waypoints'][0]['x']=9
        with self.assertRaises(ValueError): verify_plan(plan,cfg)

    def test_photo_does_not_prove_apartment_window_ownership(self):
        plan=dict(waypoints=[dict(waypoint_id='WP_0001',building_id='B',facade_id='F',floor_ref='L')],
                  apartment_inventory=[dict(reference='A',building_reference='B',floor_reference='L')])
        r=summarize(plan,['WP_0001'],['WP_0001'])
        self.assertEqual(r['photographed'],1)
        self.assertTrue(r['apartments'][0]['facade_floor_photographed'])
        self.assertEqual(r['apartments'][0]['coverage'],'to_confirm')

    def test_saada_all_inventory_and_two_height_short_plan(self):
        cfg=load_config(ROOT/'config/environments/residence_saada.yaml')
        plan=building_inspection_plan(cfg)
        self.assertEqual(plan['inventory_counts'],dict(buildings=16,facades=64,floors=56,apartments=224))
        self.assertEqual(len({w['building_id'] for w in plan['waypoints']}),16)
        self.assertEqual(plan['facades_planned'],64)
        self.assertTrue(all(w['floor_ref'] and w['apartment_association']=='to_confirm' for w in plan['waypoints']))
        cfg['mission'].update(coverage_scope='short',building_ids=['preview_B012'],facade_ids=['right'],
                              facade_samples=[.5],inspection_altitudes=[4.5,6.5])
        short=building_inspection_plan(cfg)
        self.assertEqual(len(short['waypoints']),2)
        self.assertEqual({w['z'] for w in short['waypoints']},{4.5,6.5})

    def test_minicity_keeps_its_own_geometry(self):
        cfg=load_config(ROOT/'config/environments/moroccan_mini_city_v2.yaml')
        plan=building_inspection_plan(cfg)
        self.assertEqual(plan['buildings_planned'],16)
        self.assertGreaterEqual(len(plan['waypoints']),80)
        self.assertTrue(all(w['building_id'].startswith('BUILDING_') for w in plan['waypoints']))

    def test_empty_detection_success_advances_to_next_point(self):
        # Exercise the real follower transition without importing ROS packages.
        tree=ast.parse((ROOT/'scripts/navigation/path_follower.py').read_text())
        method=next(m for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='PathFollower'
                    for m in n.body if isinstance(m,ast.FunctionDef) and m.name=='_release_inspection_waypoint')
        namespace={}
        exec(compile(ast.Module(body=[method],type_ignores=[]),'path_follower.py','exec'),namespace)
        first,second=pose(1),pose(2)
        node=NS(path=[first,second],_primary_done=False,_capture_outcome=dict(outcome='processed',detections=0),
            _completed_waypoints=set(),_waypoint_sequence=0,guard=NS(reset=Mock(),replans={}),
            _inspection_key=lambda p:'WP_0001' if p is first else 'WP_0002',get_logger=Mock(),_on_path_complete=Mock(),
            _persist_verified_campaign_capture=Mock())
        namespace['_release_inspection_waypoint'](node)
        self.assertEqual(node.path,[second])
        # The validated photo is persisted to the checkpoint before advancing.
        node._persist_verified_campaign_capture.assert_called_once_with(first)
        self.assertEqual(node._completed_waypoints,{'WP_0001'})
        self.assertEqual(node._waypoint_sequence,1)
        node._on_path_complete.assert_not_called()

    def test_return_can_reuse_checked_corridor_when_direct_line_is_blocked(self):
        cfg=load_config(ROOT/'config/environments/moroccan_mini_city_v2.yaml')
        cfg['navigation'].update(obstacle_clearance=.2,min_wall_distance=.2,roof_clearance=.2)
        obstacles=ObstacleMap(cfg,[Box((-1,-1,0),(1,1,9))])
        home=(-2.,0.,5.);start=(2.,0.,5.)
        history=[home,(-2.,2.,5.),(2.,2.,5.),start]
        self.assertFalse(obstacles.segment_free(start,home))
        returned=via_checked_history(start,home,history,obstacles)
        self.assertTrue(returned)
        self.assertEqual(returned[-1],home)
        self.assertTrue(all(obstacles.segment_free(a,b) for a,b in zip([start,*returned],returned)))
        changed=ObstacleMap(cfg,[Box((-1,-1,0),(1,1,9)),Box((1.8,1.8,4.8),(2.2,2.2,5.2))])
        self.assertIsNone(via_checked_history(start,home,history,changed))
