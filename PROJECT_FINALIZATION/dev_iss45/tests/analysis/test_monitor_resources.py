import subprocess
import unittest
from unittest.mock import Mock, patch

from scripts.analysis.monitor_resources import build_commands, command


class MonitorResourcesTests(unittest.TestCase):
    def test_resource_sampler_does_not_spawn_gazebo_transport_probe(self):
        commands = build_commands('uas_sim')
        # Per-process memory sampling was added for the Gazebo memory analysis.
        self.assertEqual(set(commands), {'gpu', 'docker', 'docker_all', 'host_processes', 'processes',
                                         'host_memory_processes', 'memory_processes'})
        self.assertFalse(any('gz' in args for args in commands.values()))
        self.assertEqual(commands['docker_all'][:3], ['docker', 'stats', '--no-stream'])
        self.assertEqual(commands['host_processes'][:2], ['ps', '-eo'])

    @patch('scripts.analysis.monitor_resources.os.killpg')
    @patch('scripts.analysis.monitor_resources.subprocess.Popen')
    def test_timeout_kills_the_command_process_group(self, popen, killpg):
        process = Mock(pid=4321)
        process.communicate.side_effect = [subprocess.TimeoutExpired(['probe'], 8), ('', '')]
        process.returncode = -9
        popen.return_value = process

        result = command(['probe'])

        popen.assert_called_once_with(['probe'], text=True, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, start_new_session=True)
        killpg.assert_called_once_with(4321, unittest.mock.ANY)
        self.assertIn('error', result)
        self.assertEqual(process.communicate.call_count, 2)


if __name__ == '__main__':
    unittest.main()
