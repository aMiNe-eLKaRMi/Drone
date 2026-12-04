import json
import hashlib
import hmac
from http.server import ThreadingHTTPServer
import os
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from scripts import appdrone_executor as executor
from scripts.appdrone_executor import persist_stop_request


class AppDroneStopPersistenceTest(unittest.TestCase):
    def test_runtime_failed_preflight_surfaces_first_concrete_points_qos_error(self):
        with tempfile.TemporaryDirectory() as directory:
            run=Path(directory)/'full_inspection_test'
            run.mkdir()
            (run/'navigation.log').write_text(
                '[communication_preflight]: Communication preflight started\n'
                "[communication_preflight]: New publisher discovered on topic '/points', offering incompatible QoS. No messages will be received from it. Last incompatible policy: RELIABILITY\n"
                '[communication_preflight]: Preflight blocked: /points: incompatible QoS ros_gz_bridge->communication_preflight\n')
            diagnostic=executor.run_failure_diagnostic({
                'mission':'runtime_failed','run':str(run),
                'inspection_result':{'completed_points':0},
                'stop_reason':'operator_or_shutdown_abort'},Path(directory)/'mission')
        self.assertEqual(diagnostic['failure_stage'],'Prévol des capteurs')
        self.assertIn("topic '/points'",diagnostic['first_error'])
        self.assertIn('RELIABILITY',diagnostic['first_error'])

    def test_finalized_csv_only_export_is_terminal_with_landing_and_disarm_evidence(self):
        events={'landing_confirmed','recorder_cleanup_finished','exit_trap_finished'}
        log='[MISSION] Landed and disarmed (shutdown verified)'
        live={'armed':False}
        status={'export':'csv_only','landing_result':{'status':'landed_on_H','horizontal_error_m':0.1}}
        self.assertTrue(executor.terminal_landing_and_disarm_confirmed(
            status,events,log,live))
        self.assertTrue(executor.terminal_landing_and_disarm_confirmed(
            status,events,'Physical contact and disarm verified; landing_result={}',live))
        status['landing_result']['horizontal_error_m']=0.51
        self.assertFalse(executor.terminal_landing_and_disarm_confirmed(
            status,events,'Physical contact and disarm verified; landing_result={}',live))
        status['landing_result']['horizontal_error_m']=0.1
        status['export']='failed'
        self.assertFalse(executor.terminal_landing_and_disarm_confirmed(
            status,events,log,live))
        status['export']='csv_only';live['armed']=True
        self.assertFalse(executor.terminal_landing_and_disarm_confirmed(
            status,events,log,live))

    def test_outside_h_contact_is_terminal_for_explicit_recovery_but_not_a_h_landing(self):
        events={'landing_confirmed','recorder_cleanup_finished','exit_trap_finished'}
        log='[MISSION] Physical contact and disarm verified; landing_result={"status":"outside_H"}'
        live={'armed':False}
        outside={'mission':'navigation_failed','export':'csv_only',
            'landing_result_source':'verified_exit_trap_contact','disarm_confirmed':True,
            'landing_result':{'status':'outside_H','horizontal_error_m':100.1}}
        self.assertTrue(executor.terminal_outside_h_contact_confirmed(outside,events,log,live))
        self.assertFalse(executor.terminal_landing_and_disarm_confirmed(outside,events,log,live))
        self.assertFalse(executor.terminal_outside_h_contact_confirmed(
            outside,events-{'exit_trap_finished'},log,live))
        stale_live=dict(armed=True)
        self.assertTrue(executor.terminal_outside_h_contact_confirmed(
            outside,events,log,stale_live))
        outside['disarm_confirmed']=False
        self.assertFalse(executor.terminal_outside_h_contact_confirmed(
            outside,events,log,live))
        outside['disarm_confirmed']=True
        outside['landing_result']['horizontal_error_m']=0.4
        self.assertFalse(executor.terminal_outside_h_contact_confirmed(outside,events,log,live))

    def test_outside_h_checkpoint_integrity_supports_b13_and_residence_campaigns(self):
        for count in (96,1628):
            keys=[f'point-{i}' for i in range(count)]
            completed=keys[:min(114,count)]
            self.assertTrue(executor._checkpoint_coverage_verified(
                keys,completed,completed,True))
            self.assertFalse(executor._checkpoint_coverage_verified(
                keys,completed,completed[:-1],True))
            self.assertFalse(executor._checkpoint_coverage_verified(
                keys+[keys[0]],completed,completed,True))
            self.assertFalse(executor._checkpoint_coverage_verified(
                keys,completed,completed,False))

    def test_run_snapshot_orders_newest_mission_run_last(self):
        mission_id='81a56ee2-9192-4a93-9c0c-44eaf5d57720'
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);old_root=executor.ROOT;executor.ROOT=root
            try:
                runs=root/'rosbags';older=runs/'full_inspection_20261118_190000_10000';newer=runs/'full_inspection_20261118_202900_63644'
                for run in (newer,older):
                    run.mkdir(parents=True)
                    (run/'app_mission.json').write_text(json.dumps({'mission_id':mission_id,'run_id':run.name}))
                snapshot=executor.run_snapshot({'id':mission_id,'state':'running','pid':None,'error':''})
                self.assertEqual([r['run_id'] for r in snapshot['runs']],[older.name,newer.name])
            finally:
                executor.ROOT=old_root

    def test_run_snapshot_keeps_campaign_key_arrays_out_of_poll_response(self):
        mission_id='81a56ee2-9192-4a93-9c0c-44eaf5d57720'
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);old_root=executor.ROOT;executor.ROOT=root
            try:
                run=root/'rosbags'/'full_inspection_20261118_190000_10000';run.mkdir(parents=True)
                (run/'app_mission.json').write_text(json.dumps({'mission_id':mission_id,'run_id':run.name}))
                status={'mission':'runtime_failed','sortie':{'selected_keys':['a','b'],
                    'total_keys':[f'key-{i}' for i in range(1628)],'failed_keys':[]}}
                plan={'waypoints':[{'x':i} for i in range(20)],'campaign_completed_keys':['old']*368}
                (run/'run_status.json').write_text(json.dumps(status))
                (run/'coverage_plan.json').write_text(json.dumps(plan))
                (run/'coverage_preflight.json').write_text(json.dumps({'validated_routes':20,
                    'unavailable_views':[{'reason':'blocked'}],'failed':[]}))
                snapshot=executor.run_snapshot({'id':mission_id,'state':'running','pid':None,'error':''})
                entry=snapshot['runs'][0]
                self.assertNotIn('coverage_plan',entry)
                self.assertNotIn('total_keys',entry['run_status']['sortie'])
                self.assertEqual(entry['run_status']['sortie']['campaign_total_count'],1628)
                self.assertEqual(entry['coverage_preflight']['unavailable_views_count'],1)
                self.assertEqual(json.loads((run/'coverage_plan.json').read_text()),plan)
            finally:
                executor.ROOT=old_root

    def test_outside_h_restart_authorization_is_idempotent_per_failed_run(self):
        with tempfile.TemporaryDirectory() as directory:
            mission_dir=Path(directory)
            legacy=mission_dir/'outside_h_restart.json'
            legacy.write_text('{"preserve":true}\n')
            first=executor.outside_h_restart_record_path(
                mission_dir,'full_inspection_20261118_181809_17540')
            second=executor.outside_h_restart_record_path(
                mission_dir,'full_inspection_20261118_194314_49089')
            self.assertNotEqual(first,second)
            self.assertEqual(first.name,'outside_h_restart_full_inspection_20261118_181809_17540.json')
            first.write_text('{"decision":"admin-confirmed"}\n')
            second.write_text('{"decision":"admin-confirmed"}\n')
            self.assertTrue(legacy.exists())
            with self.assertRaisesRegex(ValueError,'invalid_run_id'):
                executor.outside_h_restart_record_path(mission_dir,'../../outside_h_restart.json')

    def test_outside_h_restart_record_allows_retry_only_for_same_verified_run(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'restart.json'
            path.write_text(json.dumps({'mission_id':'mission-1',
                'previous_run_id':'full_inspection_20261127_115752_40751',
                'landing_result':'outside_H','landing_confirmed':True,
                'disarm_confirmed':True,'new_simulation_must_initialize_at_H':True,
                'normal_preflight_required':True}))
            self.assertTrue(executor.outside_h_restart_record_matches(
                path,'mission-1','full_inspection_20261127_115752_40751'))
            self.assertFalse(executor.outside_h_restart_record_matches(
                path,'mission-2','full_inspection_20261127_115752_40751'))
            self.assertFalse(executor.outside_h_restart_record_matches(
                path,'mission-1','full_inspection_20261127_120000_40752'))

    def test_verified_h_landing_after_zero_capture_navigation_failure_is_retryable(self):
        run_dir=Path('/tmp/full_inspection_20261118_190106_30370')
        status={'mission':'navigation_failed','run':str(run_dir),'export':'succeeded',
            'inspection_result':{'status':'incomplete','completed_points':0,'planned_points':21},
            'coverage_keys_photographed':[],
            'return_result':{'status':'returned','horizontal_error_m':.1698},
            'landing_result':{'status':'landed_on_H','horizontal_error_m':.1698}}
        sortie={'run':str(run_dir),'coverage_keys_photographed':[],
            'return_result':{'status':'returned','horizontal_error_m':.1698},
            'landing_result':{'status':'landed_on_H','horizontal_error_m':.1698}}
        events={'landing_confirmed','recorder_cleanup_finished','exit_trap_finished'}
        self.assertTrue(executor._safe_return_without_progress(status,sortie,run_dir,events,
            '[MISSION] Landed and disarmed (shutdown verified)',[]))
        status['export']='failed'
        self.assertFalse(executor._safe_return_without_progress(status,sortie,run_dir,events,
            '[MISSION] Landed and disarmed (shutdown verified)',[]))

    def test_reports_exact_launcher_error_when_startup_failed_before_preflight(self):
        with tempfile.TemporaryDirectory() as directory:
            mission_dir=Path(directory)
            (mission_dir/'executor.log').write_text(
                'Gazebo renderer active\n'
                '/home/amine/Project/Autonomous-Drone-Inspection/scripts/run_full_inspection.sh: line 496: sortie_checkpoint: unbound variable\n')
            diagnostic=executor.startup_failure_diagnostic(mission_dir)
            self.assertEqual(diagnostic['failure_stage'],
                'Démarrage de l’enregistrement et préparation du prévol')
            self.assertIn('sortie_checkpoint: unbound variable',diagnostic['first_error'])

    def test_navigation_failure_with_confirmed_H_return_is_not_reported_as_finished(self):
        mission_id='7b3952f4-7467-4aa7-9429-4bf46360d84e'
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);old_root=executor.ROOT;old_db=executor.DB_PATH
            executor.ROOT=root;executor.DB_PATH=root/'rosbags/app_missions/executor.sqlite3'
            now=time.time();mission_dir=root/'rosbags/app_missions'/mission_id;mission_dir.mkdir(parents=True)
            checkpoint=mission_dir/'checkpoint.json';checkpoint.write_text('{}\n')
            run=root/'rosbags/full_inspection_20261115_000001_1';run.mkdir(parents=True)
            (run/'app_mission.json').write_text(json.dumps({'mission_id':mission_id,'run_id':run.name}))
            (run/'run_status.json').write_text(json.dumps({
                'mission':'navigation_failed','navigation_failure_reason':'frame_sync_invalid:position_continuity',
                'inspection_result':{'status':'incomplete','completed_points':0,'planned_points':2},
                'return_result':{'status':'returned','horizontal_error_m':.22},
                'landing_result':{'status':'landed_on_H','horizontal_error_m':.22}}))
            (run/'mission_summary.json').write_text(json.dumps({'inspection_completed':False,'status':'MISSION_INCOMPLETE'}))
            conn=executor.db()
            try:
                conn.execute('INSERT INTO missions(id,idempotency_key,scope,targets,state,config_path,checkpoint_path,pid,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?)',
                    (mission_id,mission_id,'residence','[]','running',str(mission_dir/'navigation_config.json'),str(checkpoint),99999999,now,now))
                conn.commit();row=conn.execute('SELECT * FROM missions WHERE id=?',(mission_id,)).fetchone()
                reconciled=executor.reconcile(conn,row)
                self.assertEqual(reconciled['state'],'failed')
                snapshot=json.loads(reconciled['snapshot'])
                self.assertEqual(snapshot['runs'][0]['failure_stage'],'Décollage / navigation')
                self.assertIn('position_continuity',snapshot['runs'][0]['first_error'])
            finally:
                conn.close();executor.ROOT=old_root;executor.DB_PATH=old_db

    def test_reconciles_explicit_gpu_preflight_refusal_without_a_run(self):
        mission_id='62bd7b9c-003e-4188-863e-4f849f50c323'
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);old_root=executor.ROOT;old_db=executor.DB_PATH
            executor.ROOT=root;executor.DB_PATH=root/'rosbags/app_missions/executor.sqlite3'
            now=time.time();mission_dir=root/'rosbags/app_missions'/mission_id;mission_dir.mkdir(parents=True)
            checkpoint=mission_dir/'checkpoint.json';checkpoint.write_text('{"preserved":true}\n')
            (mission_dir/'executor.log').write_text(
                '[RENDER] UAS_GZ_RENDERER=gpu\nnvidia-smi absent : accès NVIDIA WSL requis.\n'
                'Sortie stopped without landing/capture evidence (exit=1); checkpoint unchanged\n')
            conn=executor.db()
            try:
                conn.execute('INSERT INTO missions(id,idempotency_key,scope,targets,state,config_path,checkpoint_path,pid,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?)',
                    (mission_id,mission_id,'apartments','[]','recovery_required',str(mission_dir/'navigation_config.json'),str(checkpoint),99999999,now,now))
                conn.commit();row=conn.execute('SELECT * FROM missions WHERE id=?',(mission_id,)).fetchone()
                reconciled=executor.reconcile(conn,row)
                self.assertEqual(reconciled['state'],'failed')
                self.assertEqual(checkpoint.read_text(),'{"preserved":true}\n')
                self.assertEqual(json.loads(reconciled['snapshot'])['runs'],[])
            finally:
                conn.close();executor.ROOT=old_root;executor.DB_PATH=old_db

    def test_reconciles_terminal_run_with_summary_in_anomalies_folder(self):
        mission_id = "a27951ab-36f8-435e-aef7-e0111834036b"
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);old_root=executor.ROOT;old_db=executor.DB_PATH
            executor.ROOT=root;executor.DB_PATH=root/'rosbags/app_missions/executor.sqlite3'
            now=time.time();mission_dir=root/'rosbags/app_missions'/mission_id;mission_dir.mkdir(parents=True)
            run=root/'rosbags/full_inspection_test';(run/'anomalies').mkdir(parents=True)
            (run/'app_mission.json').write_text(json.dumps({'mission_id':mission_id,'run_id':run.name}))
            (run/'anomalies/mission_summary.json').write_text(json.dumps({
                'inspection_completed':False,
                'landing_result':{'status':'outside_H','horizontal_error_m':6.03},
            }))
            (run/'run_status.json').write_text(json.dumps({'mission':'navigation_failed','export':'failed'}))
            conn=executor.db()
            try:
                conn.execute('INSERT INTO missions(id,idempotency_key,scope,targets,state,config_path,checkpoint_path,pid,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?)',
                    (mission_id,mission_id,'apartments','[]','recovery_required',str(mission_dir/'navigation_config.json'),str(mission_dir/'checkpoint.json'),99999999,now,now))
                conn.commit()
                row=conn.execute('SELECT * FROM missions WHERE id=?',(mission_id,)).fetchone()
                reconciled=executor.reconcile(conn,row)
                self.assertEqual(reconciled['state'],'recovery_required')
                saved=json.loads(reconciled['snapshot'])
                self.assertEqual(saved['runs'][0]['mission_summary']['landing_result']['status'],'outside_H')
            finally:
                conn.close();executor.ROOT=old_root;executor.DB_PATH=old_db

    def test_repeated_click_keeps_one_original_stop_request(self):
        mission_id = "a27951ab-36f8-435e-aef7-e0111834036b"
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            first, created = persist_stop_request(folder, mission_id)
            first_bytes = (folder / "stop.request").read_bytes()
            time.sleep(0.002)
            second, created_again = persist_stop_request(folder, mission_id)
            self.assertTrue(created)
            self.assertFalse(created_again)
            self.assertEqual(first, second)
            self.assertEqual(first_bytes, (folder / "stop.request").read_bytes())
            self.assertEqual(json.loads(first_bytes)["mission_id"], mission_id)

    def test_does_not_overwrite_another_missions_marker(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            marker = folder / "stop.request"
            marker.write_text(json.dumps({"mission_id": "different-mission"}))
            before = marker.read_bytes()
            with self.assertRaisesRegex(RuntimeError, "another mission"):
                persist_stop_request(folder, "a27951ab-36f8-435e-aef7-e0111834036b")
            self.assertEqual(before, marker.read_bytes())

    def _post(self, port, secret, mission_id):
        path='/stop';body=json.dumps({'mission_id':mission_id},separators=(',',':')).encode()
        stamp=str(int(time.time()));nonce=os.urandom(16).hex()
        canonical='\n'.join((stamp,nonce,'POST',path,hashlib.sha256(body).hexdigest())).encode()
        signature=hmac.new(secret,canonical,hashlib.sha256).hexdigest()
        request=urllib.request.Request(f'http://127.0.0.1:{port}{path}',data=body,method='POST',headers={
            'Content-Type':'application/json','X-ADI-Timestamp':stamp,'X-ADI-Nonce':nonce,'X-ADI-Signature':signature})
        try:
            response=urllib.request.urlopen(request,timeout=3)
            return response.status,json.loads(response.read())
        except urllib.error.HTTPError as exc:
            status=exc.code;payload=json.loads(exc.read());exc.close()
            return status,payload

    def test_stop_endpoint_is_idempotent_and_rejects_recovery_required(self):
        secret=b'test-executor-secret-that-is-long-enough-123456'
        active_id='a27951ab-36f8-435e-aef7-e0111834036b'
        terminal_id='77777777-7777-4777-8777-777777777777'
        landed_id='88888888-8888-4888-8888-888888888888'
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);old_root=executor.ROOT;old_glb=executor.GLB
            old_metadata=executor.METADATA;old_db=executor.DB_PATH
            executor.ROOT=root;executor.GLB=root/'residence_saada.glb'
            executor.METADATA=root/'residence_saada.metadata.json';executor.DB_PATH=root/'rosbags/app_missions/executor.sqlite3'
            executor.GLB.touch();executor.METADATA.write_text('{}')
            with executor.db() as conn:
                for mission_id,state in ((active_id,'running'),(terminal_id,'recovery_required'),(landed_id,'running')):
                    folder=root/'rosbags/app_missions'/mission_id;folder.mkdir(parents=True,exist_ok=True)
                    if mission_id==landed_id:
                        (folder/'live.json').write_text(json.dumps({'armed':False,'status':'MISSION_INCOMPLETE',
                            'return_result':{'status':'landed_on_H','horizontal_error_m':0.16}}))
                    conn.execute('INSERT INTO missions(id,idempotency_key,scope,targets,state,config_path,checkpoint_path,created,updated) VALUES(?,?,?,?,?,?,?,?,?)',
                        (mission_id,mission_id,'apartments','[]',state,str(folder/'config.json'),str(folder/'checkpoint.json'),time.time(),time.time()))
                conn.commit()
            server=ThreadingHTTPServer(('127.0.0.1',0),executor.Handler);server.secret=secret
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                first_status,first=self._post(server.server_port,secret,active_id)
                marker=root/'rosbags/app_missions'/active_id/'stop.request';first_bytes=marker.read_bytes()
                second_status,second=self._post(server.server_port,secret,active_id)
                self.assertEqual(first_status,200);self.assertTrue(first['stop_request']['created'])
                self.assertEqual(second_status,200);self.assertFalse(second['stop_request']['created'])
                self.assertEqual(first_bytes,marker.read_bytes())
                rejected_status,rejected=self._post(server.server_port,secret,terminal_id)
                self.assertEqual(rejected_status,409)
                self.assertEqual(rejected['error'],'mission_not_stopable')
                self.assertFalse((root/'rosbags/app_missions'/terminal_id/'stop.request').exists())
                landed_status,landed=self._post(server.server_port,secret,landed_id)
                self.assertEqual(landed_status,409)
                self.assertEqual(landed['error'],'flight_already_terminal')
                self.assertFalse((root/'rosbags/app_missions'/landed_id/'stop.request').exists())
            finally:
                server.shutdown();server.server_close();thread.join(timeout=2)
                executor.ROOT=old_root;executor.GLB=old_glb
                executor.METADATA=old_metadata;executor.DB_PATH=old_db


if __name__ == "__main__":
    unittest.main()
