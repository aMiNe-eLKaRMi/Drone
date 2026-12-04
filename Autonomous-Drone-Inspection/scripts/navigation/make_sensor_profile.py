#!/usr/bin/env python3
"""Build the EXPERIMENTAL sensor-navigation profile from the stable one (ISS-07).

The stable Saada profile navigates on Gazebo ground truth
(`ground_truth_navigation: true`). This profile flies on the PX4 EKF2
estimate (simulated IMU, GPS, barometer, magnetometer) received through
MAVROS `/uas1/local_position/pose`; ground truth is still recorded by the
run for drift measurement, never used for control. Only the keys of
SENSOR_OVERRIDES differ (a test enforces it); margins grow because the
estimate is not exact. Never the default: select it explicitly with
ENVIRONMENT_CONFIG=config/environments/residence_saada_sensors_experimental.yaml
"""
import copy, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STABLE = ROOT/'config/environments/residence_saada.yaml'
TARGET = ROOT/'config/environments/residence_saada_sensors_experimental.yaml'
SENSOR_OVERRIDES = {
    ('navigation', 'ground_truth_navigation'): False,
    ('navigation', 'tracking_margin'): 1.0,          # stable 0.4: EKF2 horizontal error is metre-scale with GPS
    ('navigation', 'map_uncertainty_margin'): 0.5,   # stable 0.2
    ('navigation', 'obstacle_clearance'): 2.5,       # stable 2.0
    ('environment', 'name'): 'Résidence Saada — profil capteurs EXPÉRIMENTAL (EKF2, sans vérité terrain)',
}
# The environment id is deliberately NOT changed (30 Nov 2026): launcher,
# sortie campaign/checkpoint, battery simulation, sortie budget and frame
# alignment are keyed on environment.id == 'residence_saada'. Renaming it
# silently disabled all of them in the first sensor flights. The profile is
# identified by `experimental.profile` and the environment name instead.


def build(stable: dict) -> dict:
    cfg = copy.deepcopy(stable)
    for (section, key), value in SENSOR_OVERRIDES.items():
        cfg[section][key] = value
    cfg['experimental'] = {'profile': 'sensor_navigation', 'source_profile': STABLE.name,
                           'pose_source': 'PX4 EKF2 via MAVROS /uas1/local_position/pose',
                           'not_validated_for': 'production missions'}
    return cfg


def build_visual_odometry(stable: dict) -> dict:
    """Profile 3 (Phase 3): the sensor profile plus RTAB-Map visual odometry
    fused by EKF2 as external vision. Same margins as the sensor profile; the
    vehicle still navigates on the EKF2 estimate only, never on ground truth."""
    cfg = build(stable)
    cfg['environment']['name'] = ('Résidence Saada — profil capteurs + odométrie visuelle '
                                  'EXPÉRIMENTAL (EKF2 + RTAB-Map, sans vérité terrain)')
    cfg['experimental'].update(profile='sensor_navigation_visual_odometry', visual_odometry=True,
                               pose_source='PX4 EKF2 fusing GNSS/baro/IMU/mag and RTAB-Map rgbd_odometry '
                                           '(EKF2_EV_CTRL=4: body velocity only)')
    return cfg


if __name__ == '__main__':
    out = build(json.loads(STABLE.read_text()))
    TARGET.write_text(json.dumps(out, indent=2, ensure_ascii=False)+'\n')
    print(TARGET)
    sys.exit(0)
