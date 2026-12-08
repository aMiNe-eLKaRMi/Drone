"""A-03 / A-04 (7 Dec 2026), from mission e9853d94.

Sortie 1 returned on the in-flight memory guard and landed on H; sortie 2 was
refused a few seconds later by the resource preflight (10299 MB < 10500 MB)
and the mission was stored as « failed » with an EMPTY error. Now:
  * the preflight is repeated for a bounded time (threshold unchanged, no
    takeoff while waiting, an operator stop ends the wait);
  * the executor records an operator-readable cause from logged evidence.
"""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/navigation"))
import saada_sorties  # noqa: E402

SCRIPT = ROOT / "scripts" / "appdrone_executor.py"
SPEC = importlib.util.spec_from_file_location("appdrone_executor_failure_reason", SCRIPT)
executor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(executor)

REFUSAL = ('Ressources insuffisantes avant la sortie 2; aucun décollage; checkpoint inchangé (/x/checkpoint.json) : '
           '{"ok": false, "measured": {"mem_available_mb": 10299}, "limits": {"mem_mb": 10500}, '
           '"refusals": ["mémoire disponible 10299 Mo < 10500 Mo"]}')


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class ResourceWaitTest(unittest.TestCase):
    def test_memory_recovering_during_the_wait_allows_the_next_sortie(self):
        clock, codes = FakeClock(), iter([2, 2, 0])
        result = saada_sorties.wait_for_resources(
            {}, wait_s=180, poll_s=15, run=lambda *a, **k: NS(returncode=next(codes), stdout='{}', stderr=''),
            sleep=clock.sleep, clock=clock)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(clock.now, 30)

    def test_wait_is_bounded_and_the_refusal_is_kept(self):
        clock, calls = FakeClock(), []
        result = saada_sorties.wait_for_resources(
            {}, wait_s=60, poll_s=15,
            run=lambda *a, **k: calls.append(1) or NS(returncode=2, stdout='{"ok": false}', stderr=''),
            sleep=clock.sleep, clock=clock)
        self.assertEqual(result.returncode, 2)
        self.assertLessEqual(clock.now, 60)
        self.assertEqual(len(calls), 5)

    def test_operator_stop_ends_the_wait_immediately(self):
        with tempfile.TemporaryDirectory() as tmp:
            stop = Path(tmp) / 'stop.request'
            stop.write_text('stop')
            clock = FakeClock()
            result = saada_sorties.wait_for_resources(
                {}, stop_request=stop, wait_s=600, poll_s=15,
                run=lambda *a, **k: NS(returncode=2, stdout='{}', stderr=''), sleep=clock.sleep, clock=clock)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(clock.now, 0)


class FailureReasonTest(unittest.TestCase):
    def mission_dir(self, log):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / 'executor.log').write_text(log)
        return Path(tmp.name)

    def test_refused_next_sortie_names_the_measured_refusal(self):
        d = self.mission_dir('[SIM] Facteur demandé ×1\n...\n' + REFUSAL + '\n')
        reason = executor.mission_failure_reason(d, {'stop_reason': 'host_memory_reserve: 3172 MB'})
        self.assertIn('refusée avant décollage', reason)
        self.assertIn('mémoire disponible 10299 Mo < 10500 Mo', reason)

    def test_refusal_of_an_earlier_launch_is_not_reused(self):
        d = self.mission_dir('[SIM] Facteur demandé ×1\n' + REFUSAL + '\n[SIM] Facteur demandé ×1\nok\n')
        reason = executor.mission_failure_reason(d, {'navigation_failure_reason': 'map_stale: 141 s'})
        self.assertEqual(reason, 'Arrêt de la sortie : map_stale: 141 s')

    def test_no_evidence_gives_no_invented_reason(self):
        self.assertEqual(executor.mission_failure_reason(self.mission_dir(''), {}), '')
        self.assertEqual(executor.mission_failure_reason(Path('/nonexistent-mission-dir'), None), '')


if __name__ == '__main__':
    unittest.main()
