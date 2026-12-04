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
