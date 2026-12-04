"""Phase 4: reading the exported OctoMap PLY and measuring distances to the reference volumes."""
import importlib.util
import struct
import tempfile
from pathlib import Path

import numpy as np

SPEC = importlib.util.spec_from_file_location('map_quality', Path(__file__).resolve().parents[2] / 'scripts/analysis/map_quality.py')
mq = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mq)


def test_reads_binary_ply_with_colour_and_measures_box_distance():
    points = [(0.0, 0.0, 1.0), (2.5, 0.0, 1.0), (1.0, 1.0, 1.0)]
    header = ('ply\nformat binary_little_endian 1.0\nelement vertex 3\nproperty float x\nproperty float y\n'
              'property float z\nproperty uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n').encode()
    body = b''.join(struct.pack('<fffBBB', *p, 10, 20, 30) for p in points)
    path = Path(tempfile.mkdtemp()) / 'octomap.ply'
    path.write_bytes(header + body)
    read = mq.read_ply(path)
    assert read.shape == (3, 3) and np.allclose(read, points)
    d = mq.box_distance(read, np.array([0.0, 0.0, 0.0]), np.array([2.0, 2.0, 2.0]))
    assert np.allclose(d, [0.0, 0.5, 0.0])
