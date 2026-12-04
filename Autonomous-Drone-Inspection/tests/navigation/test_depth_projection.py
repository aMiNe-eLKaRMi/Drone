import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts' / 'navigation'))

from depth_projection import depth_array_from_image, project_depth, xyz_to_bytes


def image(encoding, values, *, bigendian=False, row_padding=0):
    dtype = np.dtype(('>' if bigendian else '<') + ('f4' if encoding == '32FC1' else 'u2'))
    rows, cols = values.shape
    step = cols * dtype.itemsize + row_padding
    data = bytearray(step * rows)
    for row in range(rows):
        raw = np.asarray(values[row], dtype=dtype).tobytes()
        data[row * step:row * step + len(raw)] = raw
    return SimpleNamespace(encoding=encoding, is_bigendian=bigendian,
                           width=cols, height=rows, step=step, data=data)


class DepthProjectionTest(unittest.TestCase):
  def test_float_depth_respects_padding_and_projects_with_optical_axes(self):
    msg = image('32FC1', np.array([[1, 2, 3, 4], [5, 6, 7, 8]], dtype=np.float32), row_padding=8)
    depth = depth_array_from_image(msg)
    xyz = project_depth(depth, fx=2, fy=2, cx=1, cy=0, stride=1)
    self.assertEqual(xyz.shape, (2, 4, 3))
    np.testing.assert_allclose(xyz[0, 0], [-0.5, 0.0, 1.0])
    np.testing.assert_allclose(xyz[1, 2], [3.5, 3.5, 7.0])


  def test_uint16_depth_is_converted_from_millimeters_and_big_endian(self):
    msg = image('16UC1', np.array([[1000, 2500]], dtype=np.uint16), bigendian=True)
    depth = depth_array_from_image(msg)
    np.testing.assert_allclose(depth, [[1.0, 2.5]])


  def test_same_four_by_four_sampling_density_as_old_cloud_filter(self):
    depth = np.ones((8, 12), dtype=np.float32)
    xyz = project_depth(depth, fx=10, fy=10, cx=6, cy=4, stride=4)
    self.assertEqual(xyz.shape, (2, 3, 3))
    self.assertEqual(len(xyz_to_bytes(xyz)), 2 * 3 * 12)


  def test_invalid_depths_are_nan_and_bad_formats_fail_closed(self):
    xyz = project_depth(np.array([[1.0, 0.0, np.nan]]), 1, 1, 0, 0, stride=1)
    self.assertTrue(np.isfinite(xyz[0, 0]).all())
    self.assertTrue(np.isnan(xyz[0, 1:]).all())
    with self.assertRaisesRegex(ValueError, 'unsupported depth encoding'):
      depth_array_from_image(image('rgb8', np.ones((1, 1), dtype=np.uint16)))


if __name__ == '__main__':
    unittest.main()
