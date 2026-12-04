"""Campaign driver retries only proven, unarmed, transient startup failures."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/navigation'))
from saada_sorties import unarmed_startup_retry_reason

ON_H = dict(status='landed_on_H', horizontal_error_m=0.0)


def result(**kw):
    base = dict(flight_attempted=False, landing_result=dict(ON_H), disarm_confirmed=True,
                landing_result_source='verified_exit_trap_contact', coverage_keys_photographed=[],
                navigation_failure_reason=None, stop_reason='startup_OFFBOARD_not_confirmed')
    base.update(kw)
    return base


class UnarmedStartupRetryTests(unittest.TestCase):
    def test_arming_denied_on_h_is_retried(self):
        self.assertTrue(unarmed_startup_retry_reason(result()))
        self.assertTrue(unarmed_startup_retry_reason(result(
            navigation_failure_reason='px4_first_start_failed: ERROR [gz_bridge] timed out waiting for clock message')))

    def test_flight_photo_or_missing_ground_proof_is_not_retried(self):
        self.assertIsNone(unarmed_startup_retry_reason(result(flight_attempted=True)))
        self.assertIsNone(unarmed_startup_retry_reason(result(coverage_keys_photographed=['k'])))
        self.assertIsNone(unarmed_startup_retry_reason(result(disarm_confirmed=False)))
        self.assertIsNone(unarmed_startup_retry_reason(result(landing_result=dict(status='outside_H', horizontal_error_m=3.))))
        self.assertIsNone(unarmed_startup_retry_reason(result(landing_result_source='navigation_summary')))

    def test_deterministic_preflight_rejection_is_not_retried(self):
        self.assertIsNone(unarmed_startup_retry_reason(result(
            navigation_failure_reason='coverage_preflight_failed: No usable inspection tour')))


if __name__ == '__main__':
    unittest.main()


class HostMemoryReserveTests(unittest.TestCase):
    def test_headroom_parses_available_plus_swap(self):
        from safety.battery_reserve import host_memory_headroom_mb
        text = 'MemTotal: 16000000 kB\nMemAvailable: 1024000 kB\nSwapFree: 512000 kB\n'
        self.assertAlmostEqual(host_memory_headroom_mb(text), 1500.0)
        self.assertIsNone(host_memory_headroom_mb('MemTotal: 1 kB\n'))

    def test_memory_return_is_a_planned_return(self):
        from saada_sorties import unarmed_startup_retry_reason
        # Not a startup retry case: the vehicle flew.
        self.assertIsNone(unarmed_startup_retry_reason(result(flight_attempted=True)))


class HomeApproachCentringTests(unittest.TestCase):
    def test_low_but_centred_vehicle_starts_descent(self):
        from flight_gates import HomeApproach
        a = HomeApproach((0., 0., 3.85), contact_z=0.6, now=0.)
        for t in range(0, 40):
            out = a.update((0.03, 0.02, 3.55), (0., 0., 0.), t * .1, .01, .01, True, 'OFFBOARD')
        self.assertEqual(a.phase, 'descending')

    def test_not_centred_or_too_low_stays_centering(self):
        from flight_gates import HomeApproach
        a = HomeApproach((0., 0., 3.85), contact_z=0.6, now=0.)
        for t in range(0, 40):
            a.update((0.3, 0., 3.85), (0., 0., 0.), t * .1, .01, .01, True, 'OFFBOARD')
        self.assertEqual(a.phase, 'centering')
        b = HomeApproach((0., 0., 3.85), contact_z=0.6, now=0.)
        for t in range(0, 40):
            b.update((0., 0., 1.0), (0., 0., 0.), t * .1, .01, .01, True, 'OFFBOARD')
        self.assertEqual(b.phase, 'centering')


def test_ram_reserve_ignores_free_swap():
    """Run 154313: 2.2 GB RAM + 3.5 GB free swap passed the old 2.5 GB guard
    while reclaim already stalled the PX4 stream."""
    from safety.battery_reserve import (host_memory_available_mb, host_memory_headroom_mb,
                                        HOST_MEMORY_AVAILABLE_RETURN_MB, HOST_MEMORY_RETURN_RESERVE_MB)
    text = 'MemTotal: 15967196 kB\nMemAvailable: 2250000 kB\nSwapFree: 3600000 kB\n'
    assert host_memory_headroom_mb(text) > HOST_MEMORY_RETURN_RESERVE_MB          # old guard silent
    assert host_memory_available_mb(text) < HOST_MEMORY_AVAILABLE_RETURN_MB       # new guard returns
    assert host_memory_available_mb('MemTotal: 1 kB\n') is None
