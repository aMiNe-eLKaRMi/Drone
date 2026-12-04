import importlib.util
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "appdrone_executor.py"
SPEC = importlib.util.spec_from_file_location("appdrone_executor", SCRIPT)
executor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(executor)


class SafeResumeChecksTest(unittest.TestCase):
    def test_failed_spawn_after_outside_h_authorization_returns_to_recovery_ui(self):
        mission_id="c880868e-7eb0-4d77-8a2b-c7fb931100ed"
        run_id="full_inspection_20261127_115752_40751"
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); old_root=executor.ROOT; executor.ROOT=root
            try:
                mission_dir=root/"rosbags/app_missions"/mission_id
                run_dir=root/"rosbags"/run_id
                mission_dir.mkdir(parents=True); run_dir.mkdir(parents=True)
                (run_dir/"app_mission.json").write_text(json.dumps({"mission_id":mission_id,"run_id":run_id}))
                record=executor.outside_h_restart_record_path(mission_dir,run_id)
                record.write_text(json.dumps({"mission_id":mission_id,"previous_run_id":run_id,
                    "landing_result":"outside_H","landing_confirmed":True,"disarm_confirmed":True,
                    "new_simulation_must_initialize_at_H":True,"normal_preflight_required":True}))
                (mission_dir/"lifecycle.jsonl").write_text(
                    json.dumps({"event":"fresh_sitl_restart_after_outside_H_authorized","previous_run_id":run_id})+"\n"+
                    json.dumps({"event":"process_spawn_failed","error":"bash missing"})+"\n")
                conn=sqlite3.connect(":memory:");conn.row_factory=sqlite3.Row
                conn.execute("CREATE TABLE missions (id TEXT,state TEXT,pid INTEGER,error TEXT,updated REAL)")
                conn.execute("INSERT INTO missions VALUES (?,?,?,?,?)",(mission_id,"start_failed",None,"[Errno 2] bash",1.0))
                executor.reconcile_unstarted_outside_h_restarts(conn)
                row=conn.execute("SELECT * FROM missions WHERE id=?",(mission_id,)).fetchone()
                self.assertEqual(row["state"],"recovery_required")
                self.assertEqual(row["error"],"[Errno 2] bash")
                self.assertIn("outside_h_restart_spawn_failure_reconciled",(mission_dir/"lifecycle.jsonl").read_text())
            finally:
                executor.ROOT=old_root

    def test_unarmed_preflight_retry_requires_incomplete_bag_evidence_not_landing_claim(self):
        with tempfile.TemporaryDirectory() as temp:
            run_dir = Path(temp) / "full_inspection_20261126_113035_119578"
            (run_dir / "bag").mkdir(parents=True)
            (run_dir / "bag" / "bag_0.db3").write_bytes(b"read-only fixture")
            status = {
                "mission": "startup_failed",
                "navigation_failure_reason": "navigation_launch_not_started",
                "export": "recorder_close_failed",
                "return_result": {"status": "pending"},
                "landing_result": {"status": "pending"},
                "landing_confirmed": False,
                "disarm_confirmed": False,
            }
            report = {"valid": True, "reason": "verified_no_armed_state", "samples": 971,
                      "connected_samples": 970, "armed_samples": 0, "modes": ["AUTO.LAND"]}
            completed = __import__("subprocess").CompletedProcess([], 0, json.dumps(report), "")
            with patch.object(executor.subprocess, "run", return_value=completed) as run:
                result = executor._unarmed_preflight_session_evidence(
                    status, run_dir, run_dir.name)
            self.assertTrue(result["valid"], result)
            self.assertEqual(result["armed_samples"], 0)
            self.assertEqual(run.call_args.args[0][:3], ["docker", "exec", "uas_sim"])

            armed = dict(report, valid=False, reason="insufficient_or_armed_state_evidence",
                         armed_samples=1)
            with patch.object(executor.subprocess, "run", return_value=
                              __import__("subprocess").CompletedProcess([], 1, json.dumps(armed), "")):
                result = executor._unarmed_preflight_session_evidence(status, run_dir, run_dir.name)
            self.assertFalse(result["valid"])

    def test_ground_abort_retry_requires_terminal_h_evidence_and_fresh_live_not_armed(self):
        run_dir = Path("/tmp/full_inspection_ground_abort")
        status = {
            "mission": "runtime_failed", "run": str(run_dir), "export": "csv_only",
            "inspection_result": {"completed_points": 0, "planned_points": 2},
            "coverage_keys_photographed": [],
        }
        events = {"landing_confirmed", "recorder_cleanup_finished", "exit_trap_finished"}
        lifecycle = [{"event": "landing_confirmed", "wall_time": 100.0}]
        landing_log = (
            'Physical contact and disarm verified; landing_result='
            '{"status":"landed_on_H","horizontal_error_m":0.02,"vertical_error_m":0.01}\n'
        )

        self.assertTrue(executor._safe_ground_abort_without_progress(
            status, run_dir, events, lifecycle, landing_log, [], [],
            {"armed": True, "updated_at": 99.0},
        ))
        self.assertFalse(executor._safe_ground_abort_without_progress(
            status, run_dir, events, lifecycle, landing_log, [], [],
            {"armed": True, "updated_at": 101.0},
        ))
        self.assertFalse(executor._safe_ground_abort_without_progress(
            status, run_dir, events - {"landing_confirmed"}, lifecycle,
            landing_log, [], [], {"armed": False, "updated_at": 101.0},
        ))

    def test_pre_navigation_failure_retry_requires_exit_trap_h_landing_and_disarm(self):
        run_dir = Path("/tmp/full_inspection_preflight_failure")
        status = {
            "mission": "startup_failed", "navigation_failure_reason": "navigation_launch_not_started",
            "export": "no_finalized_bag", "inspection_result": {"completed_points": 0, "planned_points": 0},
            "coverage_keys_photographed": [],
        }
        events = {"landing_confirmed", "recorder_cleanup_finished", "exit_trap_finished"}
        lifecycle = [{"event": "landing_confirmed", "wall_time": 100.0}]
        landing_log = (
            'Physical contact and disarm verified; landing_result='
            '{"status":"landed_on_H","horizontal_error_m":0.02,"vertical_error_m":0.01}\n'
        )
        self.assertTrue(executor._safe_startup_failure_after_confirmed_landing(
            status, run_dir, events, lifecycle, landing_log, [], [],
            {"armed": True, "updated_at": 99.0},
        ))
        self.assertFalse(executor._safe_startup_failure_after_confirmed_landing(
            status, run_dir, events, lifecycle, landing_log, [], [],
            {"armed": True, "updated_at": 101.0},
        ))
        self.assertFalse(executor._safe_startup_failure_after_confirmed_landing(
            status, run_dir, events - {"landing_confirmed"}, lifecycle,
            landing_log, [], [], {"armed": False, "updated_at": 101.0},
        ))

    def test_finalized_refused_arming_still_requires_the_unarmed_bag_audit(self):
        """ISS-62: campaign 3348e5b1 sortie 5 (depth 0 Hz, arming refused, run finalized)."""
        import tempfile
        from unittest import mock
        run_dir = Path(tempfile.mkdtemp()) / "full_inspection_20261201_171534_60332"
        (run_dir / "bag").mkdir(parents=True); (run_dir / "bag" / "bag_0.db3").write_bytes(b"x")
        status = {"mission": "startup_failed", "navigation_failure_reason": "communication_preflight_refused_arming",
                  "export": "csv_only", "disarm_confirmed": True, "flight_attempted": False,
                  "landing_confirmed": None, "coverage_keys_photographed": []}
        audited = mock.Mock(returncode=0, stdout='{"valid": true, "samples": 120, "armed_samples": 0}\n', stderr="")
        with mock.patch.object(executor.subprocess, "run", return_value=audited) as run:
            self.assertTrue(executor._unarmed_preflight_session_evidence(status, run_dir, run_dir.name)["valid"])
            run.assert_called_once()                          # the bag audit is still performed
        armed = mock.Mock(returncode=1, stdout='{"valid": false, "reason": "armed_state_observed"}\n', stderr="")
        with mock.patch.object(executor.subprocess, "run", return_value=armed):
            self.assertFalse(executor._unarmed_preflight_session_evidence(status, run_dir, run_dir.name)["valid"])
        for change in ({"flight_attempted": True}, {"disarm_confirmed": None}, {"coverage_keys_photographed": ["k"]}):
            with mock.patch.object(executor.subprocess, "run", return_value=audited) as run:
                self.assertFalse(executor._unarmed_preflight_session_evidence(dict(status, **change), run_dir, run_dir.name)["valid"])
                run.assert_not_called()

    def test_process_inventory_ignores_its_own_docker_probe_and_detects_controller(self):
        probe = """\
  410 docker.exe docker.exe exec uas_sim sh -lc ps -eo pid=,comm=,args=
  411 sh sh -lc ps -eo pid=,comm=,args= | grep -E 'gz sim|path_follower.py'
  412 grep grep -E gz sim|path_follower.py
"""
        self.assertEqual(executor.active_sitl_process_lines(probe), [])

        live = probe + "  901 python3 python3 /home/uas/scripts/navigation/path_follower.py --ros-args\n"
        self.assertEqual(
            executor.active_sitl_process_lines(live),
            ["901 python3 python3 /home/uas/scripts/navigation/path_follower.py --ros-args"],
        )

    def test_post_run_contact_addendum_accepts_off_home_landing_without_rewriting_run(self):
        mission_id = "c880868e-7eb0-4d77-8a2b-c7fb931100ed"
        run_id = "full_inspection_20261122_170123_37177"
        with tempfile.TemporaryDirectory() as temp:
            run_dir = Path(temp) / run_id
            run_dir.mkdir()
            status = {
                "mission": "navigation_failed", "export": "csv_only",
                "landing_result": {"status": "unconfirmed", "horizontal_error_m": 96.37565248149811,
                                   "position_world": [-42.375647390802406, -44.03132472207385, 12.924403352748037]},
            }
            status_path = run_dir / "run_status.json"
            status_path.write_text(json.dumps(status))
            evidence = {
                "schema_version": 1, "mission_id": mission_id, "run_id": run_id,
                "armed": False, "landed_state": 1, "physical_contact_settled": True,
                "stable_duration_s": 0.5, "landing_result": "outside_H",
                "horizontal_error_m": 96.37565248149811,
                "position_world": [-42.375647390802406, -44.03132472207385, 12.924403352748037],
                "run_status_sha256": executor.hashlib.sha256(status_path.read_bytes()).hexdigest(),
            }
            (run_dir / "post_run_physical_contact_check.json").write_text(json.dumps(evidence))
            result = executor.verified_post_run_contact_evidence(
                run_dir, mission_id, run_id, status,
                {"return_result": {"status": "failed"}},
            )
            self.assertIsNotNone(result)
            self.assertEqual(json.loads(status_path.read_text())["landing_result"]["status"], "unconfirmed")
            evidence["mission_id"] = "another-mission"
            (run_dir / "post_run_physical_contact_check.json").write_text(json.dumps(evidence))
            self.assertIsNone(executor.verified_post_run_contact_evidence(
                run_dir, mission_id, run_id, status, {"return_result": {"status": "failed"}}
            ))

    def test_outside_h_terminal_accepts_runtime_failed_only_for_explicit_outside_h_result(self):
        status = {
            "mission": "runtime_failed", "stop_reason": "landing_outside_H",
            "export": "csv_only", "landing_result_source": "verified_exit_trap_contact",
            "disarm_confirmed": True,
            "landing_result": {"status": "outside_H", "horizontal_error_m": 95.1882},
        }
        events = {"landing_confirmed", "recorder_cleanup_finished", "exit_trap_finished"}
        log = "Physical contact and disarm verified"
        self.assertTrue(executor.terminal_outside_h_contact_confirmed(
            status, events, log, {"armed": False}))
        status["stop_reason"] = "unknown_runtime_error"
        self.assertFalse(executor.terminal_outside_h_contact_confirmed(
            status, events, log, {"armed": False}))

    def test_outside_h_restart_checks_accepts_historic_runtime_failed_with_terminal_evidence(self):
        mission_id = "c880868e-7eb0-4d77-8a2b-c7fb931100ed"
        run_id = "full_inspection_20261125_201145_195281"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            mission_dir = root / "rosbags" / "app_missions" / mission_id
            run_dir = root / "rosbags" / run_id
            mission_dir.mkdir(parents=True)
            run_dir.mkdir(parents=True)
            glb = root / "residence.glb"
            glb.write_bytes(b"fixture asset")
            status = {
                "mission": "runtime_failed", "stop_reason": "landing_outside_H",
                "export": "csv_only", "run": str(run_dir),
                "landing_result_source": "navigation_summary", "disarm_confirmed": False,
                "landing_result": {"status": "outside_H", "horizontal_error_m": 95.1882416},
                "return_result": {"status": "failed", "reason": "landing_outside_H", "horizontal_error_m": 95.1882416},
            }
            (run_dir / "run_status.json").write_text(json.dumps(status))
            (run_dir / "lifecycle.jsonl").write_text(
                '{"event":"landing_requested"}\n'
                '{"event":"landing_confirmed"}\n'
                '{"event":"recorder_cleanup_finished"}\n'
                '{"event":"exit_trap_finished"}\n')
            (run_dir / "landing.log").write_text(
                'Physical contact and disarm verified; landing_result={"status":"outside_H","horizontal_error_m":95.1882416}\n')
            # Direct AppDrone launches can terminate before saada_sorties.py
            # writes last_sortie.json. The EXIT-trap proof remains authoritative.
            # Stale live telemetry must not override verified terminal data.
            (mission_dir / "live.json").write_text(json.dumps({"armed": True}))
            checkpoint = {
                "total_keys": ["k"], "completed": [], "observations": [],
                "asset_sha256": executor.hashlib.sha256(glb.read_bytes()).hexdigest(),
            }
            checkpoint_path = mission_dir / "checkpoint.json"
            checkpoint_path.write_text(json.dumps(checkpoint))
            snapshot = {"runs": [{"run_id": run_id, "path": str(run_dir), "frames": []}]}
            conn = sqlite3.connect(":memory:")
            conn.execute("CREATE TABLE missions (id TEXT, state TEXT)")
            row = {"id": mission_id, "state": "recovery_required",
                   "checkpoint_path": str(checkpoint_path)}

            def command(args, **kwargs):
                if args[0] == "ps":
                    return __import__("subprocess").CompletedProcess(args, 0, "", "")
                if args[0] == "tmux":
                    return __import__("subprocess").CompletedProcess(args, 1, "", "")
                return __import__("subprocess").CompletedProcess(args, 0, "", "")

            with patch.object(executor, "ROOT", root), \
                 patch.object(executor, "GLB", glb), \
                 patch.object(executor, "run_snapshot", return_value=snapshot), \
                 patch.object(executor, "process_alive", return_value=False), \
                 patch.object(executor.subprocess, "run", side_effect=command):
                result = executor.outside_h_restart_checks(conn, row, campaign_lock_held=True)
            conn.close()
        self.assertTrue(result["recoverable"], result)
        self.assertEqual(result["run_id"], run_id)
        self.assertEqual(result["verified_points"], 0)
        checks = {check["name"]: check["passed"] for check in result["checks"]}
        self.assertTrue(checks["latest_run_confirmed_outside_H"])
        self.assertTrue(checks["terminal_landing_and_disarm_confirmed"])

    def test_outside_h_terminal_still_requires_exit_trap_disarm_proof(self):
        status = {
            "mission": "runtime_failed", "stop_reason": "landing_outside_H",
            "export": "csv_only", "landing_result_source": "verified_exit_trap_contact",
            "disarm_confirmed": False,
            "landing_result": {"status": "outside_H", "horizontal_error_m": 133.397},
        }
        events = {"landing_confirmed", "recorder_cleanup_finished", "exit_trap_finished"}
        self.assertFalse(executor.terminal_outside_h_contact_confirmed(
            status, events, "Physical contact and disarm verified", {"armed": True}))

    def test_confirmed_h_landing_retry_does_not_require_sitl_loss_decision(self):
        mission_id = "c880868e-7eb0-4d77-8a2b-c7fb931100ed"
        run_id = "full_inspection_test"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            run_dir = root / "run"
            mission_dir = root / "rosbags" / "app_missions" / mission_id
            run_dir.mkdir()
            mission_dir.mkdir(parents=True)
            (run_dir / "run_status.json").write_text(json.dumps({
                "mission": "navigation_failed",
                "run": str(run_dir),
                "inspection_result": {"completed_points": 0},
                "landing_result": {"status": "landed_on_H", "horizontal_error_m": 0.12},
                "export": "csv_only",
            }))
            (run_dir / "lifecycle.jsonl").write_text(
                '{"event":"landing_confirmed"}\n'
                '{"event":"recorder_cleanup_finished"}\n'
                '{"event":"exit_trap_finished"}\n'
            )
            (run_dir / "landing.log").write_text(
                "Physical contact and disarm verified; landing_result={\"status\":\"landed_on_H\",\"horizontal_error_m\":0.12}\n")
            (mission_dir / "last_sortie.json").write_text(json.dumps({
                "run": str(run_dir),
                "coverage_keys_photographed": [],
                "return_result": {"status": "returned"},
                "landing_result": {"status": "landed_on_H", "horizontal_error_m": 0.12},
            }))

            conn = sqlite3.connect(":memory:")
            conn.execute("CREATE TABLE missions (id TEXT, state TEXT)")
            row = {"id": mission_id, "state": "failed", "checkpoint_path": str(mission_dir / "checkpoint.json")}
            snapshot = {"runs": [{"run_id": run_id, "path": str(run_dir), "frames": []}]}
            completed = __import__("subprocess").CompletedProcess([], 0, "", "")
            with patch.object(executor, "ROOT", root), \
                 patch.object(executor, "run_snapshot", return_value=snapshot), \
                 patch.object(executor, "_safe_return_without_progress", return_value=True), \
                 patch.object(executor, "_checkpoint_proofs_valid", return_value=(True, 0, 0)), \
                 patch.object(executor.subprocess, "run", return_value=completed):
                result = executor.startup_retry_checks(conn, row, campaign_lock_held=True)
            conn.close()

        names = {check["name"] for check in result["checks"]}
        self.assertTrue(result["retryable"], result)
        self.assertEqual(result["retry_kind"], "safe_return_no_progress")
        self.assertNotIn("previous_loss_recorded", names)

    def test_runtime_failed_zero_capture_run_is_retryable_only_after_verified_h_export(self):
        mission_id = "c880868e-7eb0-4d77-8a2b-c7fb931100ed"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            run_dir = root / "rosbags" / "full_inspection_test"
            mission_dir = root / "rosbags" / "app_missions" / mission_id
            (run_dir / "inspection_frames").mkdir(parents=True)
            mission_dir.mkdir(parents=True)
            status = {
                "mission": "runtime_failed", "run": str(run_dir), "export": "csv_only",
                "inspection_result": {"completed_points": 0, "planned_points": 36},
                "coverage_keys_photographed": [],
                "return_result": {"status": "returned"},
                "landing_result": {"status": "landed_on_H", "horizontal_error_m": 0.02},
            }
            (run_dir / "run_status.json").write_text(json.dumps(status))
            (run_dir / "lifecycle.jsonl").write_text(
                '{"event":"landing_confirmed"}\n'
                '{"event":"recorder_cleanup_finished"}\n'
                '{"event":"exit_trap_finished"}\n'
            )
            (run_dir / "landing.log").write_text(
                'Physical contact and disarm verified; '
                'landing_result={"status":"landed_on_H","horizontal_error_m":0.02}\n')
            (mission_dir / "last_sortie.json").write_text(json.dumps({
                "run": str(run_dir), "coverage_keys_photographed": [],
                "return_result": {"status": "returned"},
                "landing_result": {"status": "landed_on_H", "horizontal_error_m": 0.02},
            }))
            snapshot = {"runs": [{"run_id": run_dir.name, "path": str(run_dir), "frames": []}]}
            conn = sqlite3.connect(":memory:")
            conn.execute("CREATE TABLE missions (id TEXT, state TEXT)")
            row = {"id": mission_id, "state": "recovery_required",
                   "checkpoint_path": str(mission_dir / "checkpoint.json")}

            def command(args, **kwargs):
                if args[0] == "tmux":
                    return __import__("subprocess").CompletedProcess(args, 1, "", "")
                return __import__("subprocess").CompletedProcess(args, 0, "", "")

            with patch.object(executor, "ROOT", root), \
                 patch.object(executor, "run_snapshot", return_value=snapshot), \
                 patch.object(executor, "_checkpoint_proofs_valid", return_value=(True, 368, 368)), \
                 patch.object(executor.subprocess, "run", side_effect=command):
                result = executor.startup_retry_checks(conn, row, campaign_lock_held=True)
            conn.close()

        self.assertTrue(result["retryable"], result)
        self.assertEqual(result["retry_kind"], "safe_return_no_progress")
        self.assertTrue(next(c for c in result["checks"] if c["name"] == "mission_resumable_state")["passed"])

    def test_known_pre_navigation_mount_failure_can_retry_without_fabricated_landing(self):
        mission_id="c880868e-7eb0-4d77-8a2b-c7fb931100ed"
        run_id="full_inspection_20261127_130636_13869"
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); mission_dir=root/"rosbags/app_missions"/mission_id
            run_dir=root/"rosbags"/run_id
            mission_dir.mkdir(parents=True); run_dir.mkdir(parents=True)
            (run_dir/"run_status.json").write_text(json.dumps({
                "mission":"startup_failed","stop_reason":"navigation_launch_not_started",
                "navigation_failure_reason":"navigation_launch_not_started","exit_code":2,
                "inspection_result":{"completed_points":0,"planned_points":0},
                "return_result":{"status":"pending"},"landing_result":None,
                "disarm_confirmed":False,"export":"not_attempted",
            }))
            (run_dir/"stages.jsonl").write_text(''.join(json.dumps({"stage":name})+"\n"
                for name in ("selected","container_ready","cleanup_started")))
            (run_dir/"lifecycle.jsonl").write_text(
                json.dumps({"event":"launcher_started","started":False})+"\n"+
                json.dumps({"event":"exit_trap_finished","started":False})+"\n")
            (mission_dir/"executor.log").write_text(
                f"Journaux et résultats : {run_dir}\n"
                "python3: can't open file '/home/uas/scripts/simulation/patch_px4_workqueue_diagnostics.py': [Errno 2] No such file\n")
            snapshot={"runs":[{"run_id":run_id,"path":str(run_dir),"frames":[]}]}
            conn=sqlite3.connect(":memory:"); conn.row_factory=sqlite3.Row
            conn.execute("CREATE TABLE missions (id TEXT,state TEXT)")
            row={"id":mission_id,"state":"failed","checkpoint_path":str(mission_dir/"checkpoint.json")}
            completed=__import__("subprocess").CompletedProcess([],0,"","")
            with patch.object(executor,"ROOT",root), \
                 patch.object(executor,"run_snapshot",return_value=snapshot), \
                 patch.object(executor,"_checkpoint_proofs_valid",return_value=(True,700,1628)), \
                 patch.object(executor.subprocess,"run",return_value=completed):
                result=executor.startup_retry_checks(conn,row,campaign_lock_held=True)
            self.assertTrue(result["retryable"],result)
            self.assertEqual(result["retry_kind"],"pre_navigation_setup_failure")
            self.assertIsNone(json.loads((run_dir/"run_status.json").read_text())["landing_result"])

            # The next unarmed startup attempt exposed the second precise
            # setup fault: root-created output directory blocked UID 1000.
            status=json.loads((run_dir/"run_status.json").read_text())
            status["exit_code"]=1
            (run_dir/"run_status.json").write_text(json.dumps(status))
            (run_dir/"stages.jsonl").write_text(''.join(json.dumps({"stage":name})+"\n"
                for name in ("selected","container_ready","assets_ready","cleanup_started")))
            (mission_dir/"executor.log").write_text(
                f"Journaux et résultats : {run_dir}\n"
                f"PermissionError: [Errno 13] Permission denied: '/home/uas/rosbags/{run_id}/px4_startup.sh'\n")
            self.assertTrue(executor._pre_navigation_setup_failure(
                status,run_dir,mission_dir,
                [json.loads(line) for line in (run_dir/"lifecycle.jsonl").read_text().splitlines()],
                {"launcher_started","exit_trap_finished"}))

            (run_dir/"navigation.log").write_text("controller started")
            rejected=executor._pre_navigation_setup_failure(
                json.loads((run_dir/"run_status.json").read_text()),run_dir,mission_dir,
                [json.loads(line) for line in (run_dir/"lifecycle.jsonl").read_text().splitlines()],
                {"launcher_started","exit_trap_finished"})
            self.assertFalse(rejected)


if __name__ == "__main__":
    unittest.main()
