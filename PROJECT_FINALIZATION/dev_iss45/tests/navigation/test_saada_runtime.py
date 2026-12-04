"""Runtime asset preparation, real Saada routes and independent run outcomes."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/navigation'))
from safety.config import load_config
from preflight_city_coverage import check
from city_coverage import building_inspection_plan
from safety.obstacles import glb_boxes, ObstacleMap
from safety.trajectory import replan


def module(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


class SaadaRuntimeTests(unittest.TestCase):
    def test_collision_boxes_keep_visuals_and_close_downward_road(self):
        prepare=module('prepare_world','scripts/simulation/prepare_world.py').prepare
        cfg=load_config(ROOT/'config/environments/residence_saada.yaml')
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'world.sdf'
            report=prepare(ROOT/'gazebo_simulation/worlds/custom_inspection.sdf',target,cfg,
                ROOT/'gazebo_simulation/worlds/environments/residence_saada.glb','file:///original_visual.glb','')
            tree=ET.parse(target)
            self.assertEqual(tree.find('.//visual/geometry/mesh/uri').text,'file:///original_visual.glb')
            self.assertEqual(tree.find(".//model[@name='custom_houses_map']/pose").text,' '.join(map(str,cfg['map_pose'])))
            self.assertFalse(tree.findall('.//collision/geometry/mesh'))
            self.assertGreaterEqual(len(tree.findall('.//collision/geometry/box')),368)
            pad=next(b for b in report['spawn_supports'] if b['source_node']=='Drone_Landing_Pad')
            self.assertAlmostEqual(pad['max'][2],.025,places=6)
            self.assertAlmostEqual(pad['max'][2]-pad['min'][2],.05)
            # The world geometry must be identical after navigation origin shifts.
            shifted=copy.deepcopy(cfg);shifted['world_to_odom']=[36,31,2]
            again=prepare(ROOT/'gazebo_simulation/worlds/custom_inspection.sdf',target,shifted,
                ROOT/'gazebo_simulation/worlds/environments/residence_saada.glb','file:///original_visual.glb','')
            self.assertEqual(again['boxes'],report['boxes'])

    def test_mini_city_still_uses_existing_mesh_path(self):
        prepare=module('prepare_world','scripts/simulation/prepare_world.py').prepare
        cfg=load_config(ROOT/'config/environments/moroccan_mini_city_v2.yaml')
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'world.sdf'
            report=prepare(ROOT/'gazebo_simulation/worlds/custom_inspection.sdf',target,cfg,
                ROOT/'gazebo_simulation/worlds/environments/moroccan_mini_city_v2.glb','file:///visual.glb','file:///collision.glb')
            self.assertEqual(report['collision_mode'],'mesh')
            self.assertEqual(ET.parse(target).find('.//collision/geometry/mesh/uri').text,'file:///collision.glb')

    def test_short_and_multiple_facade_routes_use_residia(self):
        for name,count,faces in [('residence_saada',2,1),('residence_saada_multi',8,2)]:
            cfg=load_config(ROOT/f'config/environments/{name}.yaml')
            if name == 'residence_saada':
                cfg['mission'].update(coverage_scope='short',building_ids=['preview_B012'],facade_ids=['right'],
                    facade_samples=[.5],inspection_altitudes=[4.5,6.5])
            plan=building_inspection_plan(cfg)
            self.assertEqual(len(plan['waypoints']),count)
            self.assertEqual(plan['facades_planned'],faces)
            self.assertFalse(plan['unavailable_views'])
            expected='SAADA-PREVIEW-42-B13' if name == 'residence_saada' else 'SAADA-PREVIEW-42-B01'
            self.assertTrue(all(p['building_id']==expected for p in plan['waypoints']))
            self.assertTrue(all(p['facade_id'].startswith(expected+'-FAC') for p in plan['waypoints']))
            result=check(cfg)
            self.assertEqual(result['validated_routes'],count)
            self.assertFalse(result['failed'])
            boxes=glb_boxes(ROOT/'gazebo_simulation/worlds'/cfg['environment']['glb'],cfg['map_pose'],cfg['world_to_odom'])
            obstacles=ObstacleMap(cfg,boxes)
            last=plan['waypoints'][-1]
            route=replan(tuple(last[k] for k in ('x','y','z')),tuple(cfg['mission']['takeoff']),cfg,
                         obstacles.planning_map(cfg['navigation']['obstacle_tracking_margin']))
            self.assertTrue(route,'Return-to-launch route must exist after final view')

    def test_shifted_source_inventory_and_altitudes_stay_consistent(self):
        metadata_module=module('residence_metadata','scripts/simulation/residence_metadata.py')
        align=module('align_navigation_frame','scripts/simulation/align_navigation_frame.py').align
        cfg=load_config(ROOT/'config/environments/residence_saada_multi.yaml')
        glb=ROOT/'gazebo_simulation/worlds/environments/residence_saada.glb'
        original=metadata_module.build_metadata(glb,cfg,glb.parent/'residia_preview.json')
        shifted=align(copy.deepcopy(cfg),(36.,31.,2.))
        self.assertEqual(shifted['mission']['inspection_altitudes'],[6.5,8.5])
        fresh=metadata_module.build_metadata(glb,shifted,source_snapshot=original['residia'])
        self.assertEqual(fresh['residia']['source_sha256'],original['residia']['source_sha256'])
        self.assertEqual(fresh['residia']['source_document'],original['residia']['source_document'])
        for a,b in zip(original['residia']['apartments'],fresh['residia']['apartments']):
            self.assertEqual(a['reference'],b['reference'])
            for x,y,delta in zip(a['position_odom_m'],b['position_odom_m'],(36.,31.,2.)):
                self.assertAlmostEqual(y-x,delta)
        self.assertLess(fresh['coordinate_transform']['verification']['max_error_m'],1e-4)
        plan=building_inspection_plan(shifted)
        self.assertEqual({p['z'] for p in plan['waypoints']},{6.5,8.5})

    def test_run_export_and_operator_status_are_independent(self):
        summarize=module('write_run_status','scripts/analysis/write_run_status.py').summarize
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)
            (p/'navigation.log').write_text('[MISSION] Incomplete: reason=takeoff_timeout')
            r=summarize(p,1,'succeeded')
            self.assertEqual((r['mission'],r['export']),('navigation_failed','succeeded'))
            self.assertEqual(summarize(p,130,'succeeded')['mission'],'operator_stop')
            startup=p/'startup';startup.mkdir()
            interrupted=summarize(startup,130,'succeeded')
            self.assertEqual(interrupted['mission'],'startup_failed')
            self.assertEqual(interrupted['navigation_failure_reason'],'navigation_launch_not_started')
            bootstrap=p/'bootstrap';bootstrap.mkdir()
            (bootstrap/'navigation.log').write_text('[navigation-bootstrap] reached container shell')
            (bootstrap/'navigation_launch_transport.log').write_text('[navigation-bootstrap] reached container shell')
            failed_bootstrap=summarize(bootstrap,1,'succeeded')
            self.assertEqual(failed_bootstrap['mission'],'startup_failed')
            self.assertIn('navigation-bootstrap',failed_bootstrap['navigation_failure_reason'])
            (p/'navigation.log').write_text('[MISSION] Mission complete')
            r=summarize(p,0,'failed')
            self.assertEqual((r['mission'],r['export']),('succeeded','failed'))


if __name__=='__main__':unittest.main()
