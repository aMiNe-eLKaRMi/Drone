"""ISS-07: the experimental sensor profile differs from the stable one only by
its declared overrides, passes the safety validation and never becomes the
default."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/navigation'))
import make_sensor_profile as m
from safety.config import load_config


def test_profile_is_generated_from_the_stable_one():
    stable = json.loads(m.STABLE.read_text())
    assert json.loads(m.TARGET.read_text()) == m.build(stable)   # regenerate after editing the stable profile
    assert stable['navigation']['ground_truth_navigation'] is True


def test_profile_passes_validation_and_relaxes_no_margin():
    stable, sensor = load_config(m.STABLE), load_config(m.TARGET)
    assert sensor['navigation']['ground_truth_navigation'] is False
    for key in ('tracking_margin', 'map_uncertainty_margin', 'obstacle_clearance'):
        assert sensor['navigation'][key] >= stable['navigation'][key]
    assert sensor['geofence'] == stable['geofence'] and sensor['battery'] == stable['battery']


def test_launcher_default_is_still_the_stable_profile():
    script = (ROOT/'scripts/navigation/environment_config.py').read_text()
    assert 'residence_saada_sensors_experimental' not in script


def test_profile_keeps_the_saada_environment_id():
    # 30 Nov 2026: a renamed id silently disabled the Saada campaign
    # checkpoint, battery simulation, sortie budget and frame alignment
    # (all keyed on environment.id). Only `experimental` marks the profile.
    stable, sensor = load_config(m.STABLE), load_config(m.TARGET)
    assert sensor['environment']['id'] == stable['environment']['id'] == 'residence_saada'
    assert sensor['experimental']['profile'] == 'sensor_navigation'


def test_visual_odometry_profile_is_the_sensor_profile_plus_vo_only():
    """Phase 3: profile 3 changes only the experimental block and the name;
    navigation still never uses ground truth, margins are not relaxed."""
    stable = json.loads(m.STABLE.read_text())
    sensor, vo = m.build(stable), m.build_visual_odometry(stable)
    assert vo['navigation'] == sensor['navigation']
    assert vo['navigation']['ground_truth_navigation'] is False
    assert vo['experimental']['visual_odometry'] is True
    assert vo['environment']['id'] == 'residence_saada'
    assert {k for k in vo if vo[k] != sensor.get(k)} == {'experimental', 'environment'}


def test_executor_default_profile_is_stable_and_vo_is_opt_in():
    import importlib.util
    spec = importlib.util.spec_from_file_location('executor_profile', ROOT/'scripts/appdrone_executor.py')
    executor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(executor)
    assert executor.navigation_profile({}) == 'stable'
    assert executor.navigation_profile({'APPDRONE_NAVIGATION_PROFILE': 'sensors_vo_experimental'}) == 'sensors_vo_experimental'
    import pytest
    with pytest.raises(ValueError):
        executor.navigation_profile({'APPDRONE_NAVIGATION_PROFILE': 'vo'})
