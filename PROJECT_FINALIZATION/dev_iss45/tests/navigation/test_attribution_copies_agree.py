"""AppDrone's saada_surfaces.py is a port of apartment_surfaces.py (ISS-20).
Both must give identical footprints, shares and point locations."""
import importlib.util
import math
import random
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
APP = Path('/home/amine/Project/AppDrone/backend/app/saada_surfaces.py')
sys.path.insert(0, str(ROOT/'scripts/navigation'))
import apartment_surfaces as sim


@pytest.mark.skipif(not APP.is_file(), reason='AppDrone checkout not present next to the simulator')
def test_appdrone_port_matches_simulator():
    spec = importlib.util.spec_from_file_location('saada_surfaces', APP)
    app = importlib.util.module_from_spec(spec); spec.loader.exec_module(app)
    assert (app.PLANE_TOLERANCE_M, app.PRIMARY_SHARE) == (sim.PLANE_TOLERANCE_M, sim.PRIMARY_SHARE)
    rng = random.Random(11)
    facade = dict(reference='F', axis=1, sign=-1, plane=10., tangent=(-8., 8.), z=(0., 9.))
    zones = [dict(facade_ref='F', axis=1, sign=-1, plane=10., kind='apartment', apartment_ref='A1', tangent=[-8., -.25], z=[3.2, 5.9]),
             dict(facade_ref='F', axis=1, sign=-1, plane=10., kind='apartment', apartment_ref='A2', tangent=[.25, 8.], z=[3.2, 5.9]),
             dict(facade_ref='F', axis=1, sign=-1, plane=10., kind='separation', tangent=[-.25, .25], z=[3.2, 5.9], between=['A1', 'A2']),
             dict(facade_ref='F', axis=1, sign=-1, plane=10., kind='common', tangent=[-1., 1.], z=[0., 2.4], label='entrée')]
    camera = dict(horizontal_fov=math.radians(75), width=1280, height=720)
    for _ in range(300):
        pos = (rng.uniform(-6, 6), rng.uniform(6, 9), rng.uniform(2, 7))
        yaw = math.pi/2 + rng.uniform(-.2, .2)
        a, b = sim.footprint_level(pos, yaw, facade, camera), app.footprint_level(pos, yaw, facade, camera)
        assert a == b
        assert sim.classify(a, zones, 'F', 'A1') == app.classify(b, zones, 'F', 'A1')
        q = (-math.sqrt(.5), rng.uniform(-.02, .02), rng.uniform(-.02, .02), math.sqrt(.5))
        assert sim.footprint_optical(pos, q, facade, camera) == app.footprint_optical(pos, q, facade, camera)
        p = (rng.uniform(-9, 9), 10. + rng.uniform(-.8, .8), rng.uniform(0, 7))
        assert sim.locate_point(p, zones) == app.locate_point(p, zones)
