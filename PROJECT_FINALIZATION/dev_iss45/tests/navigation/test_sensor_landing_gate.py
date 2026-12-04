"""ISS-29: landing verdict of the sensor-only (EKF2) profile.

Values come from the 30 Nov 2026 sensor flights:
- full_inspection_20261130_041954_42593: EKF2 height on the H before arming
  0.78–0.94 m, after landing 0.65–0.81 m; landed_state=ON_GROUND at 1848.2 s,
  disarm at 1851.0 s; true final position 0.020 m from the H centre;
- full_inspection_20261130_201237_21168 (6 inspection points): EKF2 0.56–0.71 m
  below its pre-takeoff height while truly on the H (0.071 m from centre).
"""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/navigation'))
from flight_gates import sensor_disarm_ready, sensor_home_landing

GROUND = (0.0, 0.0, 0.86)          # EKF estimate on the H before takeoff
ON_PAD = (0.08, -0.05, 0.73)       # EKF estimate after landing (measured drift)


def verdict(**changes):
    args = dict(position=ON_PAD, ground_reference=GROUND, landed_on_ground=True, landed_age=0.2,
                armed=False, state_age=0.3, pose_age=0.05, speed=0.03, velocity_age=0.05)
    args.update(changes)
    return sensor_home_landing(**args)


class SensorLandingGateTest(unittest.TestCase):
    def test_measured_flight_is_confirmed_on_the_h(self):
        result = verdict()
        self.assertEqual(result['status'], 'landed_on_H')
        self.assertLess(result['horizontal_error_m'], 0.5)
        self.assertAlmostEqual(result['height_vs_ground_reference_m'], -0.13, places=2)
        self.assertEqual(result['source'], 'sensor_profile')

    def test_disarmed_alone_is_not_a_landing(self):
        # Disarmed but PX4 does not report ON_GROUND.
        self.assertEqual(verdict(landed_on_ground=False)['reason'], 'px4_landed_state_not_on_ground_or_stale')

    def test_stale_land_detector_is_refused(self):
        self.assertEqual(verdict(landed_age=3.0)['status'], 'unconfirmed')
        self.assertEqual(verdict(landed_age=None)['status'], 'unconfirmed')

    def test_still_armed_or_stale_state_is_refused(self):
        self.assertEqual(verdict(armed=True)['reason'], 'disarm_not_confirmed')
        self.assertEqual(verdict(state_age=5.0)['reason'], 'disarm_not_confirmed')

    def test_stale_or_missing_estimate_is_refused(self):
        self.assertEqual(verdict(pose_age=2.5)['reason'], 'sensor_pose_stale_or_unavailable')
        self.assertEqual(verdict(position=None)['reason'], 'sensor_pose_stale_or_unavailable')

    def test_moving_vehicle_is_refused(self):
        self.assertEqual(verdict(speed=0.6)['reason'], 'sensor_motion_not_settled')
        self.assertEqual(verdict(velocity_age=4.0)['reason'], 'sensor_motion_not_settled')

    def test_on_ground_claim_contradicted_by_the_estimator_is_detected(self):
        # PX4 says ON_GROUND but the estimate is 1.4 m above the pre-takeoff
        # ground height (e.g. a false land detection while hovering).
        result = verdict(position=(0.05, 0.0, 2.26))
        self.assertEqual(result['status'], 'unconfirmed')
        self.assertEqual(result['reason'], 'sensor_height_inconsistent_with_px4_on_ground')

    def test_second_sensor_flight_measured_drift_is_confirmed(self):
        # Run full_inspection_20261130_201237_21168: truly on the H (0.071 m,
        # ground truth), EKF2 0.56-0.71 m BELOW its pre-takeoff estimate.
        result = verdict(position=(0.07, -0.18, GROUND[2] - 0.71))
        self.assertEqual(result['status'], 'landed_on_H')

    def test_gross_estimator_failure_below_ground_is_refused(self):
        result = verdict(position=(0.05, 0.0, GROUND[2] - 1.8))
        self.assertEqual(result['reason'], 'sensor_height_inconsistent_with_px4_on_ground')

    def test_landing_away_from_the_h_is_reported_outside(self):
        self.assertEqual(verdict(position=(0.7, 0.1, 0.80))['status'], 'outside_H')

    def test_missing_ground_reference_is_refused(self):
        self.assertEqual(verdict(ground_reference=None)['reason'], 'sensor_ground_reference_missing')

    def test_disarm_requires_fresh_ground_flag_settled_motion_and_consistent_height(self):
        ready = dict(position=ON_PAD, ground_reference=GROUND, landed_on_ground=True, landed_age=0.2,
                     pose_age=0.05, speed=0.03, velocity_age=0.05)
        self.assertTrue(sensor_disarm_ready(**ready))
        self.assertFalse(sensor_disarm_ready(**{**ready, 'landed_on_ground': False}))
        self.assertFalse(sensor_disarm_ready(**{**ready, 'landed_age': 2.5}))
        self.assertFalse(sensor_disarm_ready(**{**ready, 'speed': 0.5}))
        self.assertFalse(sensor_disarm_ready(**{**ready, 'position': (0.0, 0.0, 2.0)}))
        self.assertFalse(sensor_disarm_ready(**{**ready, 'ground_reference': None}))


if __name__ == '__main__':
    unittest.main()


class SensorExitTrapEvidenceTest(unittest.TestCase):
    def _run(self, events, log):
        import json, tempfile
        tmp = Path(tempfile.mkdtemp())
        (tmp / 'lifecycle.jsonl').write_text(''.join(json.dumps({'event': e}) + '\n' for e in events))
        (tmp / 'landing.log').write_text(log)
        return tmp

    def test_sensor_exit_trap_contact_is_recognised_only_when_complete(self):
        sys.path.insert(0, str(ROOT / 'scripts/analysis'))
        from write_run_status import verified_sensor_exit_contact
        good = '[MISSION] Physical contact and disarm verified; landing_result={"status":"landed","source":"sensor_exit_trap"}'
        self.assertTrue(verified_sensor_exit_contact(self._run(['landing_requested', 'landing_confirmed'], good)))
        self.assertFalse(verified_sensor_exit_contact(self._run(['landing_requested', 'landing_unconfirmed'], good)))
        self.assertFalse(verified_sensor_exit_contact(self._run(['landing_confirmed'], 'FCU ground flag without settled physical contact')))
        truth = good.replace('"source":"sensor_exit_trap"', '"source":"fcu_flags"')
        self.assertFalse(verified_sensor_exit_contact(self._run(['landing_confirmed'], truth)))


class PreflightRefusalClassificationTest(unittest.TestCase):
    def test_arming_refused_by_preflight_is_a_start_failure_not_a_landing_failure(self):
        import tempfile
        sys.path.insert(0, str(ROOT / 'scripts/analysis'))
        import write_run_status as w
        run = Path(tempfile.mkdtemp())
        (run / 'navigation.log').write_text(
            '[path_follower]: [Startup] Waiting for communication preflight...\n'
            '[path_follower]: [Startup] Communication preflight did not pass; refusing to arm.\n'
            '[path_follower]: [MISSION] Stopping because: operator_or_shutdown_abort\n'
            '[path_follower]: [LANDING_RESULT] {"status": "unconfirmed", "reason": "physical landing did not settle within 5 seconds"}\n')
        result = w.summarize(run, 1, 'csv_only')
        self.assertEqual(result['mission'], 'startup_failed')
        self.assertEqual(result['stop_reason'], 'communication_preflight_refused_arming')
        self.assertIs(result['flight_attempted'], False)
        self.assertEqual(result['return_result']['status'], 'not_attempted')


class SensorSettlingTest(unittest.TestCase):
    """EKF2 ground velocity measured on 4 sensor landings (true speed 0):
    horizontal <= 0.081 m/s, vertical barometric drift up to 0.20 m/s."""

    def test_barometric_vertical_drift_on_the_ground_is_not_motion(self):
        self.assertEqual(verdict(velocity=(0.04, -0.03, 0.20))['status'], 'landed_on_H')

    def test_horizontal_motion_or_real_descent_is_refused(self):
        self.assertEqual(verdict(velocity=(0.30, 0.20, 0.0))['reason'], 'sensor_motion_not_settled')
        self.assertEqual(verdict(velocity=(0.0, 0.0, -0.7))['reason'], 'sensor_motion_not_settled')
        self.assertEqual(verdict(velocity=(0.0, 0.0, 0.0), velocity_age=3.0)['reason'], 'sensor_motion_not_settled')

    def test_disarm_ready_uses_the_same_split_criterion(self):
        ready = dict(position=ON_PAD, ground_reference=GROUND, landed_on_ground=True, landed_age=0.2,
                     pose_age=0.05, speed=0.9, velocity_age=0.05)
        self.assertTrue(sensor_disarm_ready(**ready, velocity=(0.05, 0.0, 0.2)))
        self.assertFalse(sensor_disarm_ready(**ready, velocity=(0.4, 0.0, 0.0)))
