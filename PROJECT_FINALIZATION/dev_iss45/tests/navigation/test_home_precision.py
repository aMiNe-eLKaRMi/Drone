import tempfile
"""Regression of the measured Saada AUTO.LAND drift and reporting semantics."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock,patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/navigation'))
from flight_gates import HomeApproach,home_corridor_safe,return_outcome
from exterior_coverage import building_progress
from saada_sorties import choose
from navigation_frames import NavigationSetpointPublisher
from safety.config import load_config
from safety.obstacles import ObstacleMap,Box


def pose(x=54.,y=-44.,z=4.5):
    return NS(header=NS(frame_id='odom',stamp=NS(sec=1,nanosec=0)),pose=NS(position=NS(x=x,y=y,z=z),orientation=NS(x=0.,y=0.,z=0.,w=1.)))


class HomePrecisionTests(unittest.TestCase):
    def setUp(self):
        self.approach=HomeApproach((54.,-44.,4.5),.02,0.)

    def tick(self,t,position=(54.,-44.,4.5),velocity=(0.,0.,0.)):
        return self.approach.update(position,velocity,t,.01,.01,True,'OFFBOARD')

    def centre(self):
        for i in range(1,45):self.tick(i*.05)
        self.assertEqual(self.approach.phase,'descending')

    def test_measured_handoff_of_failed_run_cannot_begin_descent(self):
        for i in range(1,81):
            self.tick(i*.05,(53.857,-44.0938,4.537),(-.153,.051,0.))
        self.assertEqual(self.approach.phase,'centering')
        self.assertEqual(self.approach.target,(54.,-44.,4.5))

    def test_horizontal_motion_resets_continuous_confirmation(self):
        for i in range(1,30):self.tick(i*.05)
        self.tick(1.5,velocity=(.081,0.,0.))
        for i in range(31,65):self.tick(i*.05)
        self.assertEqual(self.approach.phase,'centering')
        for i in range(65,75):self.tick(i*.05)
        self.assertEqual(self.approach.phase,'descending')

    def test_callback_gap_cannot_count_as_continuous_stability(self):
        self.tick(.05);self.tick(3.)
        self.assertEqual(self.approach.phase,'centering')

    def test_descent_stops_on_lateral_drift_and_handoff_only_near_ground(self):
        self.centre()
        self.tick(2.25,(54.,-44.,4.5))
        self.assertLess(self.approach.target[2],4.5)
        previous=self.approach.target[2]
        self.tick(2.30,(54.,-44.,4.8))
        self.assertLessEqual(self.approach.target[2],previous)
        previous=self.approach.target[2]
        self.tick(2.35,(54.2,-44.,4.48))
        self.assertEqual(self.approach.target[2],previous)
        # Reproduce centred descent at <=0.2 m/s, retaining low lead distance.
        z=4.48;t=2.35
        while z>.37+1e-6:
            t+=.05;z=max(.37,z-.01)
            self.tick(t,(54.,-44.,z),(0.,0.,-.2))
        for _ in range(42):
            t+=.05;outcome=self.tick(t,(54.,-44.,.37))
        self.assertEqual(outcome,'auto_land')
        self.assertEqual(self.approach.phase,'handoff')

    def test_missing_velocity_cannot_authorize_descent(self):
        self.assertEqual(self.approach.update((54.,-44.,4.5),(0.,0.,0.),1.,.01,.6,True,'OFFBOARD'),'failed')

    def test_floor_exception_is_limited_to_checked_H_cylinder(self):
        cfg=load_config(ROOT/'config/environments/residence_saada.yaml')
        empty=ObstacleMap(cfg,[])
        self.assertTrue(home_corridor_safe((54.,-44.,1.),self.approach,cfg,empty))
        self.assertFalse(home_corridor_safe((54.41,-44.,1.),self.approach,cfg,empty))
        wall=ObstacleMap(cfg,[Box((53.9,-44.1,.5),(54.1,-43.9,.6),'obstruction')])
        self.assertFalse(home_corridor_safe((54.,-44.,1.),self.approach,cfg,wall))

    def test_real_H_support_slab_is_allowed_only_at_contact(self):
        # Geometry and frame offsets recorded by the sortie that reported
        # home_descent_corridor_unsafe: position=(-0.778..., at the H slab).
        home=(.2609433829160466,-.1819544956102277,3.6890588423412036)
        world_to_odom=(-53.73905661708395,43.81804550438977,-.8109411576587964)
        cfg={
            'geofence':dict(min_x=-10.,max_x=10.,min_y=-10.,max_y=10.,min_z=-10.,max_z=10.,safety_margin=.5),
            'world_to_odom':world_to_odom,
            'drone_home':dict(collision_surface_world_z=.033000000700364344,skid_offset_m=.227),
        }
        contact=.033000000700364344-(.24-.227)+world_to_odom[2]
        approach=HomeApproach(home,contact,0.)
        support=Box((.1784433796377911,-.2144544944181348,-.789941156958432),
                    (.34344338619430204,-.1494544944181348,-.777941156958432),'Drone_Pad_H.002')
        class Obstacles:
            boxes=(support,)
            def segment_free(self,*args,**kwargs):return True
        point=(.24952233092798082,-.1633778524115641,-.77803298951138)
        self.assertAlmostEqual(point[2]-contact,.012908167447052,places=5)
        self.assertTrue(home_corridor_safe(point,approach,cfg,Obstacles()))
        obstruction=Box((.23,-.19,-.65),(.29,-.13,-.60),'unrelated_obstruction')
        blocked=type('Obstacles',(),{'boxes':(support,obstruction),'segment_free':lambda *_a,**_k:True})()
        self.assertFalse(home_corridor_safe(point,approach,cfg,blocked))
        wrong_support=Box((support.low[0],support.low[1],contact+.07),
                          (support.high[0],support.high[1],contact+.09),'Drone_Pad_H.002')
        above=type('Obstacles',(),{'boxes':(wrong_support,),'segment_free':lambda *_a,**_k:True})()
        self.assertFalse(home_corridor_safe((point[0],point[1],contact+.08),approach,cfg,above))

    @patch('navigation_frames.time.monotonic',return_value=1.)
    def test_H_feedback_uses_measured_frame_and_brakes_physical_motion(self,clock):
        node=NS(pose=pose(54.1,-44.,1.),_local_pose=pose(.5,2.,3.),_local_pose_received=1.,
            state=NS(armed=True,mode='OFFBOARD'),taking_off=False,_home_approach=self.approach,
            _physical_velocity=(.06,0.,0.),_velocity_received=1.,_sim_seconds=lambda:1.,
            guard=NS(fail=Mock(),fallback_mode=None,recovery=NS(active=False)),get_logger=Mock(),
            _frame_diagnostics_pub=Mock(),_frame_diagnostics_type=lambda data:NS(data=data),
            get_clock=lambda:NS(now=lambda:NS(to_msg=lambda:NS(sec=1,nanosec=0))))
        sink=Mock();adapter=NavigationSetpointPublisher(sink,node)
        adapter.sync.add('physical',node.pose,1.,1.)
        adapter.sync.add('px4',node._local_pose,1.,1.)
        adapter.publish(pose(54.,-44.,.9))
        command=sink.publish.call_args.args[0]
        self.assertAlmostEqual(command.pose.position.x,.37)  # .5-.1-.03 braking
        self.assertAlmostEqual(command.pose.position.z,2.9)
        node.guard.fail.assert_not_called()

    def test_partial_facade_never_counts_as_complete_building(self):
        views=[dict(waypoint_id=f'WP_{i}',building_id='B',facade_id=f'F{i//2}',floor_ref='L',sample=i/10) for i in range(8)]
        full=dict(waypoints=views,coverage_scope='all_exterior')
        short=choose(copy.deepcopy(full),{},2)
        counts=building_progress(short,['WP_0','WP_1'],['WP_0','WP_1'])
        self.assertEqual(counts['buildings_visited'],1)
        self.assertEqual(counts['buildings_complete'],0)
        done=building_progress(full,list(v['waypoint_id'] for v in views),list(v['waypoint_id'] for v in views))
        self.assertEqual(done['buildings_complete'],1)

    def test_inspection_completion_is_separate_from_landing_failure(self):
        p=ROOT/'scripts/analysis/write_run_status.py';spec=importlib.util.spec_from_file_location('status_home',p)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        # The recorded run full_inspection_20261107_154659_17409 no longer
        # exists. Synthetic fixture (not a flight record) reproducing its
        # situation: every selected point photographed, landing 0.685 m off H.
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        run=Path(folder.name)/'full_inspection_20261107_154659_17409';(run/'anomalies').mkdir(parents=True)
        keys=[json.dumps(['B','F0','L',s]) for s in (.25,.75,.5)]
        (run/'coverage_plan.json').write_text(json.dumps(dict(waypoints=[dict(waypoint_id=f'WP_{i}',building_id='B',
            facade_id='F0',floor_ref='L',sample=s,coverage_key=k) for i,(s,k) in enumerate(zip((.25,.75,.5),keys))])))
        (run/'anomalies/inspection_report.json').write_text(json.dumps(dict(navigation=dict(
            landing_result=dict(status='outside_H',horizontal_error_m=.6854152106445397),
            inspection_waypoints_generated=2,inspection_waypoints_completed=2,coverage_keys_photographed=keys[:2]))))
        (run/'navigation.log').write_text('[MISSION] Stopping because: all_inspection_waypoints_and_revisits_completed\n'
            '[MISSION] Incomplete: landing=outside_H\n')
        result=module.summarize(run,1,'succeeded')
        self.assertEqual(result['inspection_result']['status'],'completed')
        self.assertEqual(result['return_result']['reason'],'landing_outside_H')
        self.assertAlmostEqual(result['return_result']['horizontal_error_m'],.6854152106445397)
        self.assertEqual(result['buildings_visited'],1)
        self.assertEqual(result['buildings_inspected'],0)
        self.assertEqual(return_outcome(dict(status='landed_on_H',horizontal_error_m=.5))['status'],'failed')
