import hashlib
import importlib.util
import json
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "appdrone_executor.py"
SPEC = importlib.util.spec_from_file_location("appdrone_executor_sitl_recovery", SCRIPT)
executor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(executor)


class SitlLossRecoveryTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.mission_id = "c880868e-7eb0-4d77-8a2b-c7fb931100ed"
        self.run_id = "full_inspection_20261119_135114_13067"
        self.mission_dir = self.root / "rosbags" / "app_missions" / self.mission_id
        self.run_dir = self.root / "rosbags" / self.run_id
        self.mission_dir.mkdir(parents=True)
        (self.run_dir / "inspection_frames").mkdir(parents=True)
        self.glb = self.root / "residence_saada.glb"
        self.glb.write_bytes(b"small deterministic test asset")
        (self.run_dir / "world.sdf").write_text("<sdf/>")
        (self.run_dir / "px4_gz.log").write_text("SITL")
        (self.run_dir / "coverage_plan.json").write_text(json.dumps({"sortie": {"selected_keys": ["k1", "k2", "k3"]}}))
        (self.run_dir / "app_mission.json").write_text(json.dumps({"mission_id": self.mission_id, "run_id": self.run_id}))

        image = self.run_dir / "inspection_frames" / "photo.jpg"
        sidecar = self.run_dir / "inspection_frames" / "photo.json"
        image.write_bytes(b"accepted image")
        evidence = {"accepted": True, "image_sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
                    "inspection_context": {"coverage_key": "k1", "mission_id": f"appdrone_{self.mission_id}"}}
        sidecar.write_text(json.dumps(evidence))
        self.checkpoint_path = self.mission_dir / "checkpoint.json"
        self.checkpoint_path.write_text(json.dumps({
            "total_keys": ["k1", "k2", "k3"], "completed": ["k1"],
            "asset_sha256": hashlib.sha256(self.glb.read_bytes()).hexdigest(),
            "observations": [{"coverage_key": "k1", "image": f"/home/uas/rosbags/{self.run_id}/inspection_frames/photo.jpg",
                "sidecar": f"/home/uas/rosbags/{self.run_id}/inspection_frames/photo.json",
                "image_sha256": evidence["image_sha256"],
                "sidecar_sha256": hashlib.sha256(sidecar.read_bytes()).hexdigest(),
                "validation": "accepted_camera_sidecar_and_sha256"}],
        }))
        (self.mission_dir / "live.json").write_text('{"phase":"RETURN_HOME","landing":"unknown"}\n')
        self.live_bytes = (self.mission_dir / "live.json").read_bytes()
        self.original_status = {"mission": "runtime_failed", "return_result": {"status": "pending"},
            "export": "recorder_close_failed", "inspection_result": {"completed_points": 24, "planned_points": 24}}
        (self.run_dir / "run_status.json").write_text(json.dumps(self.original_status))
        self.snapshot = {"runs": [{"run_id": self.run_id, "path": str(self.run_dir),
            "mission_summary": {"return_result": {"status": "pending"}}}]}
        self.row = {"id": self.mission_id, "state": "recovery_required", "checkpoint_path": str(self.checkpoint_path)}
        self.conn = sqlite3.connect(":memory:")
        self.conn.execute("CREATE TABLE missions (id TEXT, state TEXT)")

    def tearDown(self):
        self.conn.close()
        self.temp.cleanup()

    def _check(self, status=None):
        if status is not None:
            (self.run_dir / "run_status.json").write_text(json.dumps(status))
        def fake_run(args, **kwargs):
            if args[0] == "ps": return subprocess.CompletedProcess(args, 0, "", "")
            if args[:2] == ["docker", "info"]: return subprocess.CompletedProcess(args, 0, "server", "")
            if args[:2] == ["docker", "ps"]: return subprocess.CompletedProcess(args, 0, "", "")
            if args[0] == "tmux": return subprocess.CompletedProcess(args, 1, "", "")
            raise AssertionError(args)
        with patch.object(executor, "ROOT", self.root), patch.object(executor, "GLB", self.glb), \
             patch.object(executor, "run_snapshot", return_value=self.snapshot), \
             patch.object(executor, "process_alive", return_value=False), \
             patch.object(executor.subprocess, "run", side_effect=fake_run):
            return executor.sitl_loss_checks(self.conn, self.row, campaign_lock_held=True)

    def test_runtime_failed_unfinalized_run_and_container_paths_are_recoverable(self):
        result = self._check()
        self.assertTrue(result["recoverable"], result)
        self.assertEqual(result["checkpoint_summary"], "1/3 preuves vérifiées; 1 clés déclarées; asset=conforme")
        self.assertTrue(next(c for c in result["checks"] if c["name"] == "old_run_status_is_interruption_eligible")["passed"])

    def test_confirmed_landing_still_blocks_sitl_loss_recovery(self):
        terminal = {**self.original_status, "landing_confirmed": True,
                    "landing_result": {"status": "landed_on_H", "confirmed": True}}
        result = self._check(terminal)
        self.assertFalse(result["recoverable"])
        self.assertFalse(next(c for c in result["checks"] if c["name"] == "old_landing_unconfirmed")["passed"])

    def test_admin_interruption_preserves_original_status_and_live_telemetry(self):
        result = self._check()
        self.assertTrue(result["recoverable"], result)
        with patch.object(executor, "ROOT", self.root):
            decision = executor.record_sitl_loss_interruption(self.row, result, "admin-test")
        backup = self.run_dir / "run_status_before_session_loss.json"
        marker = json.loads((self.run_dir / "run_status.json").read_text())
        self.assertEqual(backup.read_bytes(), json.dumps(self.original_status).encode())
        self.assertEqual(marker["mission"], "interrupted_session_lost")
        self.assertIs(marker["landing_confirmed"], False)
        self.assertEqual(marker["landing_result"]["status"], "unconfirmed")
        self.assertEqual(marker["return_result"]["status"], "unconfirmed")
        self.assertEqual((self.mission_dir / "live.json").read_bytes(), self.live_bytes)
        self.assertIs(decision["landing_confirmed"], False)

    def test_start_interrupted_before_any_flight_is_eligible(self):
        # ISS-38: run full_inspection_20261130_114607_1666, WSL powered off.
        status = {"mission": "startup_failed", "flight_attempted": False, "export": "recorder_close_failed",
                  "return_result": {"status": "not_attempted"}, "landing_result": None, "disarm_confirmed": False}
        result = self._check(status)
        self.assertTrue(next(c for c in result["checks"] if c["name"] == "old_run_status_is_interruption_eligible")["passed"], result)

    def test_px4_lost_in_flight_is_eligible_whatever_the_export(self):
        # ISS-47: launcher watchdog reason; export may have succeeded.
        status = {"mission": "runtime_failed", "navigation_failure_reason": "px4_sitl_lost", "export": "csv_only",
                  "return_result": {"status": "failed"}, "landing_result": None}
        result = self._check(status)
        self.assertTrue(next(c for c in result["checks"] if c["name"] == "old_run_status_is_interruption_eligible")["passed"], result)
        confirmed = dict(status, landing_result={"status": "landed_on_H"})
        self.assertFalse(next(c for c in self._check(confirmed)["checks"] if c["name"] == "old_run_status_is_interruption_eligible")["passed"])

    def test_unconfirmed_exit_trap_landing_makes_an_interrupted_run_eligible(self):
        # px4_kill scenario (30 Nov): run interrupted (operator_stop), the EXIT
        # trap could not confirm any landing, PX4 gone.
        (self.run_dir / "lifecycle.jsonl").write_text(
            '{"event": "landing_requested"}\n{"event": "landing_unconfirmed"}\n{"event": "exit_trap_finished"}\n')
        status = {"mission": "operator_stop", "export": "csv_only", "return_result": {"status": "failed"}, "landing_result": None}
        result = self._check(status)
        self.assertTrue(next(c for c in result["checks"] if c["name"] == "old_run_status_is_interruption_eligible")["passed"], result)
        (self.run_dir / "lifecycle.jsonl").write_text('{"event": "landing_confirmed"}\n{"event": "exit_trap_finished"}\n')
        result = self._check(status)
        self.assertFalse(next(c for c in result["checks"] if c["name"] == "old_run_status_is_interruption_eligible")["passed"])

    def test_start_that_attempted_a_flight_is_not_eligible_through_this_path(self):
        status = {"mission": "startup_failed", "flight_attempted": True, "export": "recorder_close_failed",
                  "return_result": {"status": "not_attempted"}, "landing_result": None}
        result = self._check(status)
        self.assertFalse(next(c for c in result["checks"] if c["name"] == "old_run_status_is_interruption_eligible")["passed"])

    def _close_allowed(self, status, checked):
        snapshot = {"runs": [{"run_id": self.run_id, "path": str(self.run_dir), "run_status": status}]}
        with patch.object(executor, "run_snapshot", return_value=snapshot):
            return executor.never_flown_close_allowed(self.row, checked)

    def test_never_flown_start_can_be_closed_when_the_host_is_clean(self):
        status = {"mission": "startup_failed", "flight_attempted": False, "export": "recorder_close_failed",
                  "return_result": {"status": "not_attempted"}, "landing_result": None}
        checked = self._check(status)
        # Simulate the real case: no plan/world markers and no checkpoint evidence yet.
        for c in checked["checks"]:
            if c["name"] in ("target_sitl_run_identified", "checkpoint_evidence_verified"):
                c["passed"] = False
        self.assertTrue(self._close_allowed(status, checked))

    def test_never_armed_start_with_completed_export_can_be_closed(self):
        # 1 Dec 2026, mission 1642bb81: arming refused by the preflight, export csv_only.
        status = {"mission": "startup_failed", "flight_attempted": False, "export": "csv_only",
                  "stop_reason": "communication_preflight_refused_arming",
                  "return_result": {"status": "not_attempted"}, "landing_result": None}
        checked = self._check(status)
        self.assertFalse(next(c for c in checked["checks"] if c["name"] == "old_run_status_is_interruption_eligible")["passed"])
        self.assertTrue(self._close_allowed(status, checked))

    def test_close_is_refused_if_a_flight_process_remains_or_a_flight_was_attempted(self):
        status = {"mission": "startup_failed", "flight_attempted": False, "export": "recorder_close_failed",
                  "return_result": {"status": "not_attempted"}, "landing_result": None}
        checked = self._check(status)
        dirty = {**checked, "checks": checked["checks"] + [{"name": "host_flight_processes_absent", "passed": False, "detail": "px4"}]}
        self.assertFalse(self._close_allowed(status, dirty))
        self.assertFalse(self._close_allowed({**status, "flight_attempted": True}, checked))
        self.assertFalse(self._close_allowed({**status, "mission": "runtime_failed"}, checked))

    def _grounded_run(self, events=("landing_requested", "landing_confirmed", "recorder_cleanup_finished", "exit_trap_finished"),
                      log="[MISSION] Physical contact and disarm verified; landing_result={\"status\":\"landed\",\"source\":\"sensor_exit_trap\"}"):
        (self.run_dir / "lifecycle.jsonl").write_text("".join(json.dumps({"event": e}) + "\n" for e in events))
        (self.run_dir / "landing.log").write_text(log)
        return {"mission": "navigation_failed", "flight_attempted": True, "export": "csv_only",
                "return_result": {"status": "failed"}, "landing_result": {"status": "unconfirmed",
                "reason": "sensor_height_inconsistent_with_px4_on_ground"}}

    def test_lost_sitl_without_any_recorded_progress_can_be_closed(self):
        # px4_kill run 3 (30 Nov): killed at 2.8 m before any photo.
        status = {"mission": "runtime_failed", "navigation_failure_reason": "px4_sitl_lost", "export": "csv_only",
                  "return_result": {"status": "failed"}, "landing_result": None, "flight_attempted": True}
        checked = self._check(status)
        for c in checked["checks"]:
            if c["name"] == "checkpoint_evidence_verified":
                c["passed"] = False
        self.assertTrue(self._close_allowed(status, checked))
        dirty = {**checked, "checks": checked["checks"] + [{"name": "host_flight_processes_absent", "passed": False, "detail": "px4"}]}
        self.assertFalse(self._close_allowed(status, dirty))

    def test_flown_run_with_verified_ground_contact_can_be_closed(self):
        # Sensor flight 30 Nov (ceb046a0): EXIT trap verified contact + disarm,
        # H verdict unconfirmed. Closing is allowed; it ends failed.
        status = self._grounded_run()
        checked = self._check(status)
        self.assertTrue(self._close_allowed(status, checked), checked)

    def test_flown_run_without_verified_ground_evidence_cannot_be_closed(self):
        status = self._grounded_run(events=("landing_requested", "landing_unconfirmed", "exit_trap_finished"))
        self.assertFalse(self._close_allowed(status, self._check(status)))
        status = self._grounded_run(log="FCU ground flag without settled physical contact; retaining AUTO.LAND")
        self.assertFalse(self._close_allowed(status, self._check(status)))
        status = self._grounded_run()
        checked = self._check(status)
        dirty = {**checked, "checks": checked["checks"] + [{"name": "docker_sitl_processes_absent", "passed": False, "detail": "px4"}]}
        self.assertFalse(self._close_allowed(status, dirty))


if __name__ == "__main__":
    unittest.main()


class StopBetweenSortiesTest(unittest.TestCase):
    def test_previous_sortie_live_state_does_not_block_a_stop(self):
        # 30 Nov 2026, mission 999c16ad: live.json written at ...3604 by sortie 2,
        # sortie 3 started at ...3641; the operator stop was refused.
        live = {"armed": False, "return_result": {"status": "landed_on_H"}, "updated_at": 1796073604.04}
        runs = [{"run_id": "full_inspection_20261130_210929_36150", "started_at": 1796072969.53},
                {"run_id": "full_inspection_20261130_212041_39610", "started_at": 1796073641.64}]
        self.assertFalse(executor.live_proves_terminal_flight(live, runs))

    def test_current_sortie_landed_and_disarmed_still_refuses_a_late_stop(self):
        live = {"armed": False, "return_result": {"status": "landed_on_H"}, "updated_at": 1796073700.0}
        runs = [{"run_id": "full_inspection_20261130_212041_39610", "started_at": 1796073641.64}]
        self.assertTrue(executor.live_proves_terminal_flight(live, runs))
        self.assertFalse(executor.live_proves_terminal_flight(dict(live, armed=True), runs))


class ReconcileRaceTest(unittest.TestCase):
    def test_reconcile_terminal_write_is_compare_and_set(self):
        # ISS-49: a stale reconcile overwrote an operator acknowledgement.
        source = SCRIPT.read_text()
        start = source.index("def reconcile(conn, row):")
        body = source[start:source.index("\ndef ", start + 10)]
        self.assertIn("UPDATE missions SET state=?,updated=?,snapshot=? WHERE id=? AND state=?", body)
        self.assertNotIn("UPDATE missions SET state=?,updated=?,snapshot=? WHERE id=?',", body)

    def test_compare_and_set_keeps_the_operator_decision(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.execute("CREATE TABLE missions (id TEXT, state TEXT, updated REAL, snapshot TEXT)")
        conn.execute("INSERT INTO missions VALUES ('m', 'recovery_required', 0, '')")
        stale = conn.execute("SELECT * FROM missions WHERE id='m'").fetchone()
        conn.execute("UPDATE missions SET state='failed' WHERE id='m'")          # acknowledgement
        cursor = conn.execute("UPDATE missions SET state=?,updated=?,snapshot=? WHERE id=? AND state=?",
                              ("recovery_required", 1., "{}", stale["id"], stale["state"]))
        self.assertEqual(cursor.rowcount, 0)
        self.assertEqual(conn.execute("SELECT state FROM missions").fetchone()[0], "failed")



class ResourcePreflightRefusalTest(unittest.TestCase):
    def test_resource_refusal_before_any_run_releases_the_queue(self):
        # ISS-51: mission 0c9cfa39 refused at 10 434 MB < 10 500 MB, no run.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); mid = "0c9cfa39-d3b7-41e5-bcd9-16bb201c086b"
            mission = root / "rosbags" / "app_missions" / mid
            mission.mkdir(parents=True)
            (mission / "executor.log").write_text(
                '{"ok": false}\n[RESOURCE_PREFLIGHT] ressources insuffisantes : aucun démarrage (voir la ligne JSON ci-dessus).\n')
            with patch.object(executor, "ROOT", root):
                self.assertTrue(executor.safe_preflight_refusal({"id": mid}, {"runs": []}))
                self.assertFalse(executor.safe_preflight_refusal({"id": mid}, {"runs": [{"run_id": "r"}]}))
                (mission / "executor.log").write_text("Ressources insuffisantes avant la sortie 1; aucun décollage; checkpoint inchangé\n")
                self.assertTrue(executor.safe_preflight_refusal({"id": mid}, {"runs": []}))

    def test_missing_host_command_before_any_run_releases_the_queue(self):
        # 5 Dec 2026: tmux absent after a reinstall; the launcher exits before any simulator start.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); mid = "8ea9d2c6-2c95-454a-85bd-578fa8efbc66"
            mission = root / "rosbags" / "app_missions" / mid
            mission.mkdir(parents=True)
            (mission / "executor.log").write_text("[RENDER] UAS_GZ_RENDERER=software\nCommande manquante : tmux\n")
            with patch.object(executor, "ROOT", root):
                self.assertTrue(executor.safe_preflight_refusal({"id": mid}, {"runs": []}))
                self.assertFalse(executor.safe_preflight_refusal({"id": mid}, {"runs": [{"run_id": "r"}]}))
                (mission / "live.json").write_text('{"armed": true}')
                self.assertFalse(executor.safe_preflight_refusal({"id": mid}, {"runs": []}))
