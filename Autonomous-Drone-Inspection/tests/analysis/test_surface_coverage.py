import math
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts/analysis'))
from surface_coverage import footprint, rasterise

LOOK_X = (-.5, .5, -.5, .5)  # ROS link <- optical
CAMERA = dict(horizontal_fov=math.radians(90), width=1280, height=720)


def test_frontal_photo_covers_the_expected_rectangle():
    # Camera 2 m in front of the plane x=2, optical z looking +x.
    corners = footprint((0., 0., 3.), LOOK_X, CAMERA, 0, 2.)
    t = sorted(c[0] for c in corners); z = sorted(c[1] for c in corners)
    assert np.allclose([t[0], t[-1]], [-2, 2]) and np.allclose([z[0], z[-1]], [3-1.125, 3+1.125])
    gt, gz = np.meshgrid(np.arange(-4.95, 5, .1), np.arange(.05, 6, .1))
    area = rasterise(corners, gt, gz).sum()*.01
    assert abs(area-4*2.25) < .3


def test_plane_behind_the_camera_is_not_seen():
    assert footprint((4., 0., 3.), LOOK_X, CAMERA, 0, 2.) is None
