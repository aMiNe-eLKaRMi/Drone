"""Startup failure detection without Docker or Gazebo."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / 'scripts/simulation/check_gazebo_health.sh'


class GazeboHealthTests(unittest.TestCase):
    def test_container_startup_script_parses_as_received_by_docker(self):
        # Validate the actual stdin sent to docker, not only the outer shell.
        script = SCRIPT.with_name('run_obstacle_flight.sh')
        with tempfile.TemporaryDirectory() as directory:
            docker = Path(directory)/'docker'
            docker.write_text('#!/bin/bash\nif [[ "$*" != *"bash -s"* ]]; then exit 99; fi\nbash -n\n')
            docker.chmod(0o755)
            env = dict(os.environ, PATH=directory+os.pathsep+os.environ['PATH'])
            env.pop('UAS_RUN_LOG_DIR', None)
            result = subprocess.run(['bash', str(script)], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_wrapper_syntax_failure_interrupts_camera_wait(self):
        with tempfile.TemporaryDirectory() as directory:
            startup = Path(directory)/'px4_gz.log'
            startup.write_text('must: -c: line 95: syntax error: unexpected end of file\n')
            result = subprocess.run(['bash', str(SCRIPT), '/dev/null', '/dev/null', str(startup)],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('attente caméra interrompue', result.stderr)

    def check_health(self, content, pid):
        with tempfile.TemporaryDirectory() as directory:
            log, pid_file = Path(directory)/'server.log', Path(directory)/'server.pid'
            log.write_text(content)
            pid_file.write_text(str(pid))
            return subprocess.run(['bash', str(SCRIPT), str(log), str(pid_file)],
                                  capture_output=True, text=True)

    def test_live_server_with_warnings_is_healthy(self):
        self.assertEqual(self.check_health('[Wrn] No robotNamespace set', os.getpid()).returncode, 0)

    def test_gpu_device_loss_is_immediate_failure_even_with_live_wrapper(self):
        result = self.check_health('D3D12: Removing Device.\nSegmentation fault', os.getpid())
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('fatale', result.stderr)

    def test_dead_server_fails(self):
        self.assertNotEqual(self.check_health('', 2147483647).returncode, 0)

    def test_malformed_pid_fails(self):
        self.assertNotEqual(self.check_health('', 'invalid').returncode, 0)


if __name__ == '__main__':
    unittest.main()
