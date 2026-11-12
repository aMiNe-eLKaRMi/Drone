"""CLI and physical invariants for accelerated Gazebo/PX4 simulation."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/navigation'))
from safety.config import load_config
from navigation_frames import SetpointKeepalive


class SimulationSpeedTests(unittest.TestCase):
    def stream(self):
        sink=Mock()
        node=NS(landing=False,state=NS(armed=True,mode='OFFBOARD'),
            guard=NS(fallback_mode=None,pose_time=1.),_local_pose_received=1.,
            get_clock=lambda:NS(now=lambda:NS(to_msg=lambda:'simulated stamp')))
        command=NS(header=NS(stamp='original'),pose=NS(position=(1.,2.,3.)))
        return SetpointKeepalive(sink,node),sink,node,command

    @patch('navigation_frames.time.monotonic',return_value=1.)
    def test_keepalive_repeats_validated_coordinates_without_mutating_input(self,clock):
        stream,sink,node,command=self.stream()
        stream.publish(command)
        clock.return_value=1.05
        stream.repeat()
        self.assertEqual(sink.publish.call_count,2)
        repeated=sink.publish.call_args.args[0]
        self.assertEqual(repeated.pose.position,command.pose.position)
        self.assertEqual(repeated.header.stamp,'simulated stamp')
        self.assertEqual(command.header.stamp,'original')

    @patch('navigation_frames.time.monotonic',return_value=1.)
    def test_keepalive_cannot_mask_stalled_navigation_stale_pose_or_landing(self,clock):
        for condition in ('expired','landing','failsafe','recovery','mode','disarmed','local_stale','truth_stale'):
            with self.subTest(condition=condition):
                stream,sink,node,command=self.stream()
                clock.return_value=1.;stream.publish(command);sink.reset_mock()
                if condition=='expired':
                    clock.return_value=1.21;node._local_pose_received=node.guard.pose_time=1.21
                elif condition=='landing':node.landing=True
                elif condition=='failsafe':node.guard.fallback_mode='AUTO.LAND'
                elif condition=='recovery':node.guard.recovery=NS(active=True)
                elif condition=='mode':node.state.mode='AUTO.LAND'
                elif condition=='disarmed':node.state.armed=False
                elif condition=='local_stale':node._local_pose_received=0.
                elif condition=='truth_stale':node.guard.pose_time=0.
                stream.repeat()
                sink.publish.assert_not_called()

    def parse(self,*args):
        return subprocess.run(['bash','-c',
            'source scripts/simulation/simulation_speed.sh; parse_simulation_arguments "$@" || exit; '
            'printf "factor=%s px4=%s\\n" "$UAS_SIM_SPEED" "$PX4_SIM_SPEED_FACTOR"; '
            'printf "path=<%s>\\n" "${ENVIRONMENT_ARGS[@]}"','test',*args],
            cwd=ROOT,env={k:v for k,v in os.environ.items() if k!='UAS_SIM_SPEED'},capture_output=True,text=True)

    def test_default_and_positive_decimals_preserve_glb_path(self):
        self.assertIn('factor=1 px4=1',self.parse().stdout)
        for value in ('2','1.5','.5','0.00000001'):
            for args in ((f'SPEED={value}',),('a b.glb',f'SPEED={value}'),(f'SPEED={value}','a b.glb')):
                result=self.parse(*args)
                self.assertEqual(result.returncode,0,result.stderr)
                if len(args)==2:
                    self.assertIn('path=<a b.glb>',result.stdout)
                self.assertNotIn('path=<SPEED=',result.stdout)

    def test_invalid_arguments_fail_explicitly(self):
        for value in ('','0','-2','nan','inf','1e2','two','1;echo bad','1.2.3','1 2'):
            result=self.parse(f'SPEED={value}')
            self.assertNotEqual(result.returncode,0,value)
            self.assertIn('SPEED invalide',result.stderr)
        for args in (('SPEED=1','SPEED=2'),('one.glb','two.glb'),('FAST=2',),('--unknown',)):
            self.assertNotEqual(self.parse(*args).returncode,0)

    def test_inherited_campaign_factor(self):
        result=subprocess.run(['bash','-c',
            'source scripts/simulation/simulation_speed.sh; parse_simulation_arguments map.glb'],
            cwd=ROOT,env=dict(os.environ,UAS_SIM_SPEED='1.5',UAS_SORTIE_CHILD='1'),capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('×1.5',result.stdout)
        standalone=subprocess.run(['bash','-c',
            'source scripts/simulation/simulation_speed.sh; parse_simulation_arguments'],
            cwd=ROOT,env=dict(os.environ,UAS_SIM_SPEED='2',UAS_SORTIE_CHILD='0'),capture_output=True,text=True)
        self.assertEqual(standalone.returncode,0,standalone.stderr)
        self.assertIn('×1 ',standalone.stdout)

    def test_no_path_selects_saada_directly(self):
        result=subprocess.run(['bash','-c',
            'ROOT=$PWD; source scripts/simulation/select_environment.sh; '
            'select_inspection_environment; printf "selected=%s\\n" "$MAP"',
            ],cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('residence_saada.glb',result.stdout)
        self.assertNotIn('Environnements disponibles',result.stdout)

    def test_speed_only_menu_selection_and_explicit_path_select_same_map(self):
        target=ROOT/'gazebo_simulation/worlds/environments/residence_saada.glb'
        for args in (['SPEED=2'],[str(target),'SPEED=2']):
            result=subprocess.run(['bash','-c',
                'ROOT=$PWD; source scripts/simulation/simulation_speed.sh; '
                'parse_simulation_arguments "$@" || exit; '
                'source scripts/simulation/select_environment.sh; '
                'select_inspection_environment "${ENVIRONMENT_ARGS[@]}" || exit; '
                'printf "selected=%s factor=%s\\n" "$MAP" "$UAS_SIM_SPEED"',
                'test',*args],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn(f'selected={target} factor=2',result.stdout)

    def test_old_maps_are_not_selectable(self):
        for name in ('custom_map.glb','moroccan_mini_city.glb','moroccan_mini_city_v2.glb'):
            path=ROOT/'gazebo_simulation/worlds'/name
            if path.exists():
                result=subprocess.run(['bash','-c',
                    'ROOT=$1; source scripts/simulation/select_environment.sh; select_inspection_environment "$2"',
                    'test',str(ROOT),str(path)],cwd=ROOT,capture_output=True,text=True)
                self.assertNotEqual(result.returncode,0,name)

    def test_acceleration_changes_only_real_time_factor(self):
        spec=importlib.util.spec_from_file_location('speed_prepare',ROOT/'scripts/simulation/prepare_world.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        cfg=load_config(ROOT/'config/environments/residence_saada.yaml')
        with tempfile.TemporaryDirectory() as folder:
            trees=[]
            for speed in (1.,2.):
                effective=copy.deepcopy(cfg);effective['simulation']=dict(speed_factor=speed)
                target=Path(folder)/f'{speed}.sdf'
                report=module.prepare(ROOT/'gazebo_simulation/worlds/custom_inspection.sdf',target,effective,
                    ROOT/'gazebo_simulation/worlds'/cfg['environment']['glb'],'file:///visual.glb','file:///collision.glb')
                tree=ET.parse(target)
                factor=tree.find('.//physics/real_time_factor')
                self.assertEqual(float(factor.text),speed)
                self.assertEqual(report['requested_speed_factor'],speed)
                factor.text='1.0'
                trees.append(ET.tostring(tree.getroot()))
            self.assertEqual(trees[0],trees[1])


if __name__=='__main__':
    unittest.main()
