"""ISS-48: stopping a simulation session kept after an unconfirmed landing.

Positive cases: PX4 gone, or PX4 reporting fresh "connected, disarmed,
ON_GROUND". Negative cases: anything armed, airborne, stale, silent, unknown,
or a controller/launcher still running. Landing is never confirmed.
"""
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "appdrone_executor.py"
SPEC = importlib.util.spec_from_file_location("appdrone_executor_kept_session", SCRIPT)
executor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(executor)

GROUNDED = dict(state_received=True, extended_received=True, state_age_s=0.2, extended_age_s=0.3,
                connected=True, armed=False, mode='AUTO.LAND', landed_state='ON_GROUND')


def decide(**overrides):
    args = dict(launcher_alive=False, controllers=[], px4_alive=True, vehicle=dict(GROUNDED))
    vehicle = overrides.pop('vehicle', None)
    args.update(overrides)
    if vehicle is not None:
        args['vehicle'] = dict(GROUNDED, **vehicle)
    return executor.kept_session_decision(**args)


class KeptSessionDecisionTest(unittest.TestCase):
    def test_fresh_disarmed_on_ground_allows_stop_without_confirming_landing(self):
        result = decide()
        self.assertTrue(result['allowed'])
        self.assertEqual(result['reason'], 'disarmed_on_ground_now')
        self.assertIs(result['landing_confirmed'], False)

    def test_zero_message_age_is_fresh(self):
        # Seen in flight (1 Dec): age 0.0 was read as "missing" and refused.
        self.assertTrue(decide(vehicle={'state_age_s': 0.0, 'extended_age_s': 0.0})['allowed'])
        self.assertFalse(decide(vehicle={'state_age_s': None})['allowed'])

    def test_px4_absent_allows_stop(self):
        result = decide(px4_alive=False, vehicle={})
        self.assertTrue(result['allowed'])
        self.assertEqual(result['reason'], 'px4_absent')
        self.assertIs(result['landing_confirmed'], False)

    def test_disarmed_alone_is_not_enough(self):
        for landed in ('IN_AIR', 'LANDING', 'TAKEOFF', 'UNDEFINED', None):
            self.assertFalse(decide(vehicle={'landed_state': landed})['allowed'], landed)

    def test_armed_vehicle_keeps_the_simulator_locked(self):
        self.assertFalse(decide(vehicle={'armed': True})['allowed'])
        self.assertFalse(decide(vehicle={'armed': None})['allowed'])

    def test_stale_or_missing_telemetry_is_refused(self):
        self.assertFalse(decide(vehicle={'state_age_s': 5.0})['allowed'])
        self.assertFalse(decide(vehicle={'extended_age_s': 2.5})['allowed'])
        self.assertFalse(decide(vehicle={'state_received': False})['allowed'])
        self.assertFalse(decide(vehicle={'extended_received': False})['allowed'])
        self.assertFalse(executor.kept_session_decision(False, [], True, {})['allowed'])

    def test_disconnected_link_is_refused(self):
        self.assertFalse(decide(vehicle={'connected': False})['allowed'])

    def test_unknown_px4_presence_is_refused(self):
        self.assertFalse(decide(px4_alive=None, vehicle={})['allowed'])

    def test_running_launcher_or_controller_is_refused(self):
        self.assertFalse(decide(launcher_alive=True)['allowed'])
        self.assertFalse(decide(controllers=['123 bash /home/uas/scripts/run_full_inspection.sh'])['allowed'])
        self.assertFalse(decide(px4_alive=False, vehicle={}, controllers=['9 python3 land_and_wait.py'])['allowed'])

    def test_kept_navigation_is_tolerated_only_with_a_grounded_vehicle(self):
        nav = ['2045 ros2 launch /home/uas/scripts/navigation/navigation_launch.py']
        self.assertTrue(decide(kept_navigation=nav)['allowed'])
        self.assertFalse(decide(kept_navigation=nav, vehicle={'armed': True})['allowed'])
        self.assertFalse(decide(kept_navigation=nav, vehicle={'state_received': False})['allowed'])

    def test_every_refusal_names_its_failed_check(self):
        result = decide(vehicle={'armed': True, 'landed_state': 'IN_AIR'})
        failed = {c['name'] for c in result['checks'] if not c['passed']}
        self.assertEqual(failed, {'vehicle_disarmed', 'vehicle_on_ground'})


class KeptSessionProbeTest(unittest.TestCase):
    def test_probe_reports_px4_absent_when_container_is_stopped(self):
        class Done:
            returncode = 1
            stdout = ''
            stderr = 'Error response from daemon: container uas_sim is not running'
        with patch.object(executor, 'process_alive', return_value=False), \
                patch.object(executor.subprocess, 'run', return_value=Done()), \
                patch.object(executor, 'run_snapshot', return_value={'runs': []}):
            result = executor.kept_session_probe({'id': 'x'})
        self.assertTrue(result['allowed'])
        self.assertEqual(result['reason'], 'px4_absent')

    def test_probe_refuses_when_inventory_fails(self):
        with patch.object(executor, 'process_alive', return_value=False), \
                patch.object(executor.subprocess, 'run', side_effect=OSError('docker missing')), \
                patch.object(executor, 'run_snapshot', return_value={'runs': []}):
            result = executor.kept_session_probe({'id': 'x'})
        self.assertFalse(result['allowed'])


class NextSortieRefusalTest(unittest.TestCase):
    """ISS-52: a refused next sortie must not be relaunched every 5 s."""

    def _log(self, text):
        import tempfile
        folder = Path(tempfile.mkdtemp())
        (folder / 'executor.log').write_text(text)
        return folder

    def test_refusal_in_latest_launch_is_detected(self):
        folder = self._log('[SIM] Facteur demandé : ×1\n[CAMPAIGN] sortie=1\nvol...\n'
                           '[SIM] Facteur demandé : ×1\n[CAMPAIGN] sortie=2 completed=2\n'
                           'Ressources insuffisantes avant la sortie 2; aucun décollage; checkpoint inchangé\n')
        self.assertTrue(executor.latest_launch_refused_before_takeoff(folder))

    def test_old_refusal_followed_by_a_real_launch_is_ignored(self):
        folder = self._log('[SIM] Facteur demandé : ×1\nRessources insuffisantes avant la sortie 2; aucun décollage\n'
                           '[SIM] Facteur demandé : ×1\n[CAMPAIGN] sortie=2\nMission terminée\n')
        self.assertFalse(executor.latest_launch_refused_before_takeoff(folder))

    def test_missing_log_is_not_a_refusal(self):
        import tempfile
        self.assertFalse(executor.latest_launch_refused_before_takeoff(Path(tempfile.mkdtemp())))


if __name__ == '__main__':
    unittest.main()


class NoRunCloseTest(unittest.TestCase):
    """ISS-55: a start interrupted before any run directory can be closed
    without a flight, only on a clean host and never if 'armed' was reported."""

    def _checks(self, *failed):
        names = ['mission_launcher_absent', 'host_flight_processes_absent', 'docker_sitl_processes_absent',
                 'target_sitl_run_identified', 'checkpoint_evidence_verified']
        return {'checks': [{'name': n, 'passed': n not in failed} for n in names]}

    def test_no_run_and_clean_host_allows_close(self):
        import tempfile
        root = Path(tempfile.mkdtemp())
        with patch.object(executor, 'run_snapshot', return_value={'runs': []}), patch.object(executor, 'ROOT', root):
            self.assertTrue(executor.never_flown_close_allowed(
                {'id': 'm1'}, self._checks('target_sitl_run_identified', 'checkpoint_evidence_verified')))

    def test_no_run_but_dirty_host_or_armed_is_refused(self):
        import json, tempfile
        root = Path(tempfile.mkdtemp())
        with patch.object(executor, 'run_snapshot', return_value={'runs': []}), patch.object(executor, 'ROOT', root):
            self.assertFalse(executor.never_flown_close_allowed(
                {'id': 'm1'}, self._checks('target_sitl_run_identified', 'docker_sitl_processes_absent')))
            folder = root / 'rosbags/app_missions/m1'; folder.mkdir(parents=True)
            (folder / 'live.json').write_text(json.dumps({'armed': True}))
            self.assertFalse(executor.never_flown_close_allowed(
                {'id': 'm1'}, self._checks('target_sitl_run_identified', 'checkpoint_evidence_verified')))


class StopRequestConsumptionTest(unittest.TestCase):
    """ISS-66: an explicit resume archives (never deletes) the earlier stop request."""

    def test_old_stop_request_is_archived_and_logged(self):
        import tempfile
        folder = Path(tempfile.mkdtemp())
        (folder / 'stop.request').write_text('{"requested_at": 1}')
        archived = executor.consume_previous_stop_request(folder, 'explicit_startup_retry')
        self.assertFalse((folder / 'stop.request').exists())
        self.assertTrue(archived.exists() and archived.read_text() == '{"requested_at": 1}')
        self.assertIn('previous_stop_request_consumed', (folder / 'lifecycle.jsonl').read_text())
        self.assertIsNone(executor.consume_previous_stop_request(folder, 'again'))
