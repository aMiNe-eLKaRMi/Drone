"""Persist exposure progress independently from return and validate evidence."""
import copy
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock
import ast

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/navigation'))
from saada_sorties import choose,commit,atomic_write,campaign_paths
from capture_evidence import verify_run,sha256,source_digest
from safety.config import load_config
from safety.recovery import Recovery


def plan():
    return dict(waypoints=[dict(building_id='B',facade_id='F',floor_ref='L',sample=i/10,
        x=54.,y=-44.+i,z=4.5) for i in range(8)],inventory_counts=dict(buildings=16))


class CampaignProgressTests(unittest.TestCase):
    def test_diagnostic_campaign_checkpoint_keeps_outputs_in_its_isolated_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);override=root/'replay'/'checkpoint.json'
            report_folder,checkpoint=campaign_paths(root,'0123456789abcdefdeadbeef',override)
            self.assertEqual(checkpoint,override)
            self.assertEqual(report_folder,override.parent)
            self.assertNotEqual(report_folder,root/'rosbags'/'saada_campaign_0123456789abcdef')

    def test_campaign_checkpoint_override_cannot_escape_repository(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError,'inside the repository'):
                campaign_paths(Path(folder), 'identity', Path(folder).parent/'outside.json')

    def test_return_failure_persists_and_resumes_without_repeating_photo(self):
        first=choose(plan(),{},2)
        keys=first['sortie']['selected_keys']
        checkpoint=dict(completed=[],failed=[])
        result=dict(sortie=first['sortie'],run='/run',initial_return_reason='recovery_timeout',
            landing_result=dict(status='outside_H',horizontal_error_m=6.),
            verified_observations=[dict(coverage_key=keys[0],image='/run/first.jpg')])
        commit(checkpoint,result)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'checkpoint.json';atomic_write(path,checkpoint)
            saved=json.loads(path.read_text())
        self.assertEqual(saved['completed'],keys[:1])
        self.assertEqual(saved['last_return']['cause'],'landing_outside_H')
        self.assertEqual(saved['last_return']['initial_return_reason'],'recovery_timeout')
        self.assertFalse(saved['last_return']['confirmed'])
        resumed=choose(plan(),saved,2)
        self.assertNotIn(keys[0],resumed['sortie']['selected_keys'])
        self.assertIn(keys[1],resumed['sortie']['selected_keys'])

    def test_claim_without_verified_file_does_not_advance(self):
        sortie=choose(plan(),{},2)['sortie'];checkpoint={}
        commit(checkpoint,dict(sortie=sortie,coverage_keys_photographed=sortie['selected_keys'],
            landing_result=dict(status='landed_on_H',horizontal_error_m=.1)))
        self.assertEqual(checkpoint['completed'],[])
        self.assertEqual(checkpoint['stop_cause'],'no_new_validated_observation')

    def test_scene_change_does_not_mutate_checkpoint(self):
        checkpoint=dict(asset_sha256='one',completed=[]);before=copy.deepcopy(checkpoint)
        with self.assertRaises(ValueError):commit(checkpoint,dict(asset_sha256='two'))
        self.assertEqual(checkpoint,before)

    def test_budget_limits_sortie_without_limiting_campaign(self):
        config=load_config(ROOT/'config/environments/residence_saada.yaml')
        config['navigation']['sortie_flight_budget_s']=100.
        selected=choose(plan(),{},None,config)
        self.assertEqual(selected['sortie']['source_total'],8)
        self.assertGreater(len(selected['waypoints']),0)
        self.assertLess(len(selected['waypoints']),8)
        self.assertIsNone(selected['sortie']['max_points'])

    def test_recovery_target_reserves_tracking_error_and_confirmation_inset(self):
        config=load_config(ROOT/'config/environments/residence_saada.yaml')
        recovery=Recovery(config);low=recovery.fence.safe_low[2]
        recovery.update((54.,-44.,low-.01),1.)
        actual=list(recovery.target);actual[2]-=config['navigation']['tracking_margin']
        self.assertGreaterEqual(actual[2],low+.15-1e-9)
        self.assertEqual(recovery.update(tuple(actual),2.),'recovering')
        self.assertEqual(recovery.update(tuple(actual),5.),'resumed')

    def test_return_requires_settled_home_before_auto_land(self):
        tree=ast.parse((ROOT/'scripts/navigation/path_follower.py').read_text())
        method=next(m for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='PathFollower'
                    for m in n.body if isinstance(m,ast.FunctionDef) and m.name=='_return_tick')
        elapsed=[1.];simulated=[1.]
        def pose():return NS(header=NS(frame_id=''),pose=NS(position=NS(x=54.,y=-44.,z=4.5),orientation=NS(w=1.)))
        namespace=dict(PoseStamped=pose,time=NS(monotonic=lambda:elapsed[0]))
        exec(compile(ast.Module(body=[method],type_ignores=[]),'path_follower.py','exec'),namespace)
        node=NS(_truth_navigation=False,environment_config=None,pose=pose(),state=NS(armed=True,mode='OFFBOARD'),takeoff_x=54.,takeoff_y=-44.,takeoff_z=4.5,
            guard=NS(track=Mock(return_value=(pose(),True,False))),sp_pub=Mock(),_speed=1.,_velocity_received=1.,
            _return_stable_since=None,_stabilization_time=1.5,_returning_home=True,_sim_seconds=lambda:simulated[0],
            get_logger=Mock(),_distance_to=Mock(return_value=.1),_call_set_mode=Mock(),_publish_status=Mock())
        namespace['_return_tick'](node);node._call_set_mode.assert_not_called()
        node._speed=.1;namespace['_return_tick'](node);node._call_set_mode.assert_not_called()
        elapsed[0]=3.;node._velocity_received=3.;namespace['_return_tick'](node)
        node._call_set_mode.assert_not_called()  # Wall time alone cannot settle the drone.
        simulated[0]=3.;namespace['_return_tick'](node)
        node._call_set_mode.assert_called_once_with('AUTO.LAND')

    @unittest.skipUnless(shutil.which('ffmpeg'),'ffmpeg required for whole-image decoding')
    def test_corrupted_jpeg_and_wrong_reference_are_not_coverage(self):
        source=ROOT/'rosbags/full_inspection_20261107_151019_6019'
        if not source.exists():self.skipTest('saved run fixture unavailable')
        with tempfile.TemporaryDirectory() as folder:
            run=Path(folder)/source.name;run.mkdir();(run/'inspection_frames').mkdir()
            for name in ('navigation_config.yaml','environment.metadata.json','coverage_plan.json'):
                shutil.copyfile(source/name,run/name)
            (run/'environment.glb').symlink_to(source/'environment.glb')
            sidecar=next((source/'inspection_frames').glob('initial_*.json'))
            target=run/'inspection_frames'/sidecar.name;shutil.copyfile(sidecar,target)
            image=target.with_suffix('.jpg');shutil.copyfile(sidecar.with_suffix('.jpg'),image)
            cfg=json.loads((run/'navigation_config.yaml').read_text())
            args=(run,sha256(run/'environment.glb'),cfg['source_configuration_sha256'],
                  source_digest(json.loads((run/'environment.metadata.json').read_text())))
            good,bad=verify_run(*args);self.assertEqual((len(good),len(bad)),(1,0))
            image.write_bytes(b'not a JPEG')
            good,bad=verify_run(*args);self.assertEqual((len(good),len(bad)),(0,1))
            shutil.copyfile(sidecar.with_suffix('.jpg'),image)
            exposure=json.loads(target.read_text());exposure['inspection_context']['mission_target_references']['building_ref']='WRONG'
            target.write_text(json.dumps(exposure))
            good,bad=verify_run(*args);self.assertEqual((len(good),len(bad)),(0,1))
