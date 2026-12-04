"""One executor per mission folder (27 Nov: host service + container profile ran together)."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts'))
import appdrone_executor as executor


class SingleInstance(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(); self.addCleanup(self.folder.cleanup)
        self.dir = Path(self.folder.name)

    def test_second_executor_on_same_kernel_is_refused_by_the_lock(self):
        lock, lease, instance = executor.acquire_single_instance(self.dir)
        self.addCleanup(lock.close)
        with self.assertRaises(SystemExit) as caught:
            executor.acquire_single_instance(self.dir)
        self.assertIn('executor.lock', str(caught.exception))

    def test_live_lease_from_another_host_is_refused(self):
        (self.dir/'executor.instance.json').write_text(json.dumps(dict(
            instance='container', hostname='docker-container', pid=7, heartbeat=time.time(), released=False)))
        with self.assertRaises(SystemExit) as caught:
            executor.acquire_single_instance(self.dir, hostname='wsl-host')
        self.assertIn('renewed its lease', str(caught.exception))

    def test_expired_released_or_dead_same_host_lease_is_taken_over(self):
        cases = [dict(hostname='other', pid=7, heartbeat=time.time()-executor.EXECUTOR_LEASE_S-1, released=False),
                 dict(hostname='other', pid=7, heartbeat=time.time(), released=True),
                 dict(hostname='wsl-host', pid=999999999, heartbeat=time.time(), released=False)]
        for lease in cases:
            with self.subTest(lease=lease):
                (self.dir/'executor.instance.json').write_text(json.dumps(dict(lease, instance='old')))
                lock, path, instance = executor.acquire_single_instance(self.dir, hostname='wsl-host')
                self.assertEqual(json.loads(path.read_text())['instance'], instance)
                executor.release_single_instance(path, instance)
                self.assertTrue(json.loads(path.read_text())['released'])
                lock.close()

    def test_default_listen_address_is_loopback(self):
        source = (ROOT/'scripts/appdrone_executor.py').read_text()
        self.assertIn("parser.add_argument('--host',default='127.0.0.1')", source)


if __name__ == '__main__':
    unittest.main()
