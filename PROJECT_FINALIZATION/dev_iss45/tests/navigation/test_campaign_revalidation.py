"""Interrupted runs are rediscovered; missing evidence remains traceable."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/navigation'))
from saada_sorties import choose,revalidate_checkpoint,saved_run_result,backup_checkpoint


class CampaignRevalidationTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup)
        self.root=Path(self.folder.name)
        self.plan=choose(dict(waypoints=[dict(building_id='B',facade_id='F',floor_ref='L',sample=i/10)
                                        for i in range(4)]),{},4)
        self.keys=self.plan['sortie']['selected_keys']
        self.checkpoint=dict(asset_sha256='asset',source_configuration_sha256='cfg',source_json_sha256='inventory',
                             completed=[],failed=[],sorties=[],total_keys=self.keys)

    def run_dir(self,name='full_inspection_20261107_164132_2169',status=False,error=6.):
        run=self.root/name;run.mkdir()
        (run/'coverage_plan.json').write_text(json.dumps(self.plan))
        (run/'navigation_config.yaml').write_text(json.dumps(dict(
            environment=dict(asset_sha256='asset'),source_configuration_sha256='cfg')))
        (run/'anomalies').mkdir()
        nav=dict(landing_result=dict(status='outside_H',horizontal_error_m=error),
                 initial_return_reason='operator_or_shutdown_abort',
                 sortie=dict(self.plan['sortie'],failed_keys=[self.keys[3]]))
        (run/'anomalies/inspection_report.json').write_text(json.dumps(dict(navigation=nav)))
        if status:
            (run/'run_status.json').write_text(json.dumps(dict(nav,run='/home/uas/rosbags/'+name,
                asset_sha256='asset',source_configuration_sha256='cfg')))
        return run

    def collector(self,result,*args):
        observations=[]
        if '164132' in result['run']:
            for i,key in enumerate((self.keys[1],self.keys[1],self.keys[2])):
                observations.append(dict(coverage_key=key,image=result['run']+f'/{i}.jpg'))
        return dict(result,source_json_sha256='inventory',verified_observations=observations,
                    rejected_evidence=[dict(sidecar=result['run']+'/bad.json',reason='pose out of tolerance')])

    def revalidate(self,state=None):
        with patch('saada_sorties.collect_result',side_effect=self.collector):
            return revalidate_checkpoint(state or self.checkpoint,self.root,'asset','cfg','inventory')

    def test_interrupt_without_status_recovers_unique_points_not_permanent_failures(self):
        run=self.run_dir()
        result,_=saved_run_result(run)
        self.assertTrue(result['recovered_without_run_status'])
        self.assertEqual(result['sortie']['failed_keys'],[])
        state,report=self.revalidate()
        self.assertEqual(state['completed'],self.keys[1:3])
        self.assertEqual(len(state['observations']),3)
        self.assertEqual(state['failed'],[])
        self.assertFalse(state['last_return']['confirmed'])
        self.assertEqual(report['runs'][0]['unfinalized_failed_keys'],self.keys[3:])
        self.assertFalse((run/'run_status.json').exists())  # Do not rewrite original evidence.

    def test_missing_historical_evidence_is_quarantined_and_explained(self):
        self.checkpoint.update(completed=self.keys[:1],observations=[dict(image='/missing.jpg',coverage_key=self.keys[0])],
            sorties=[dict(run='/old/full_inspection_missing',photographed=7,new_photographed=7)])
        before=deepcopy(self.checkpoint)
        state,report=self.revalidate()
        self.assertEqual(self.checkpoint,before)
        self.assertEqual(state['completed'],before['completed'])
        self.assertTrue(report['revalidation_blocked'])
        self.assertEqual(state['observations'],before['observations'])
        self.assertIn('directory is missing',report['runs'][0]['reason'])
        self.assertEqual(state['sorties'],before['sorties'])

    def test_repeat_audit_is_idempotent_and_resume_skips_only_verified_keys(self):
        self.run_dir()
        first,_=self.revalidate()
        second,_=self.revalidate(first)
        self.assertEqual(first['completed'],second['completed'])
        self.assertEqual(first['observations'],second['observations'])
        self.assertEqual(len(second['sorties']),1)
        resumed=choose(deepcopy(self.plan),second,4)
        self.assertEqual(resumed['sortie']['selected_keys'],[self.keys[0],self.keys[3]])

    def test_importing_older_interruption_retains_latest_return_verdict(self):
        self.run_dir()
        latest=self.run_dir('full_inspection_20261107_182205_62950',status=True,error=7.8)
        self.checkpoint['sorties']=[dict(run='/home/uas/rosbags/'+latest.name,photographed=0)]
        state,_=self.revalidate()
        self.assertEqual(state['last_return']['run'],str(latest))
        self.assertEqual(state['last_return']['horizontal_error_m'],7.8)
        self.assertEqual(len(state['sorties']),2)

    def test_scene_rejection_is_reported_without_deleting_evidence(self):
        run=self.run_dir();photo=run/'keep.jpg';photo.write_bytes(b'preserve original')
        with patch('saada_sorties.collect_result',side_effect=ValueError('different GLB/configuration/source JSON')):
            state,report=revalidate_checkpoint(self.checkpoint,self.root,'asset','cfg','inventory')
        self.assertEqual(state['completed'],[])
        self.assertIn('different GLB',report['runs'][0]['reason'])
        self.assertEqual(photo.read_bytes(),b'preserve original')

    def test_zero_verified_evidence_preserves_existing_checkpoint_and_blocks(self):
        self.run_dir()
        state_before=deepcopy(self.checkpoint)
        self.checkpoint.update(completed=self.keys[:2],observations=[
            dict(image='/archived/one.jpg',coverage_key=self.keys[0]),
            dict(image='/archived/two.jpg',coverage_key=self.keys[1])])
        with patch('saada_sorties.collect_result',return_value=dict(
                verified_observations=[],rejected_evidence=[dict(reason="[Errno 2] No such file or directory: 'ffmpeg'")],
                landing_result=None)):
            state,report=revalidate_checkpoint(self.checkpoint,self.root,'asset','cfg','inventory')
        self.assertTrue(report['revalidation_blocked'])
        self.assertEqual(state['completed'],self.keys[:2])
        self.assertEqual(state['observations'],self.checkpoint['observations'])
        self.assertEqual(report['verified_points'],0)
        self.assertEqual(self.checkpoint['completed'],self.keys[:2])

    def test_checkpoint_backup_is_immutable_and_content_addressed(self):
        path=self.root/'coverage_checkpoint.json';original=json.dumps(self.checkpoint).encode()
        path.write_bytes(original);backup_checkpoint(path);backup_checkpoint(path)
        snapshots=list((self.root/'revalidation_backups').glob('*.json'))
        self.assertEqual(len(snapshots),1)
        self.assertEqual(snapshots[0].read_bytes(),original)
        self.assertEqual(path.read_bytes(),original)


if __name__=='__main__':unittest.main()
