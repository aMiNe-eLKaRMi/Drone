"""Executor liveness: no false exit during exec, zombies are dead."""
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts'))
import appdrone_executor as executor

MISSION = '00000000-0000-4000-8000-000000000000'


class ProcessAliveTests(unittest.TestCase):
    def spawn(self, code):
        env = dict(os.environ, APP_MISSION_ID=MISSION)
        return subprocess.Popen([sys.executable, '-c', code, 'saada_sorties.py'], env=env)

    def test_running_driver_is_alive_and_reaped_zombie_is_not(self):
        child = self.spawn('import time; time.sleep(2)')
        try:
            self.assertTrue(executor.process_alive({'pid': child.pid, 'id': MISSION}))
            self.assertFalse(executor.process_alive({'pid': child.pid, 'id': 'other'}))
        finally:
            child.wait()
        self.assertFalse(executor.process_alive({'pid': child.pid, 'id': MISSION}))

    def test_unreaped_exited_child_is_dead(self):
        child = self.spawn('pass')
        time.sleep(0.5)  # exits, stays a zombie until wait()
        try:
            self.assertFalse(executor.process_alive({'pid': child.pid, 'id': MISSION}, attempts=1))
        finally:
            child.wait()

    def test_exec_from_bash_launcher_is_never_reported_dead(self):
        env = dict(os.environ, APP_MISSION_ID=MISSION)
        launcher = subprocess.Popen(['bash', '-c', f'sleep 0.3; exec {sys.executable} -c "import time; time.sleep(1.5)" saada_sorties.py',
                                     'run_full_inspection.sh'], env=env)
        try:
            deadline = time.monotonic() + 1.2
            while time.monotonic() < deadline:
                self.assertTrue(executor.process_alive({'pid': launcher.pid, 'id': MISSION}))
                time.sleep(0.01)
        finally:
            launcher.wait()


if __name__ == '__main__':
    unittest.main()
