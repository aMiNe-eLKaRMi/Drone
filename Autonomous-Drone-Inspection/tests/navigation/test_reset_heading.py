"""Regression for the real Saada 183941 in-flight magnetometer heading reset."""
import math
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/navigation'))
from frame_sync import FrameSynchronizer,OdometryResetMonitor,apply_transform,heading,xyz,FrameUnavailable
from test_frame_sync import pose,paired,odometry_message


def test_2_313_degree_reset_preserves_position_and_physical_heading_error():
    sync=FrameSynchronizer(position_yaw=0.)
    ref,_=paired(sync,74.,dict(x=1.,y=2.,z=3.,yaw=.1),dict(x=11.,y=22.,z=33.,yaw=.08))
    sync.estimator_reset(11);sync.set_armed(True)
    goal=pose(74.,x=5.,y=7.,z=9.,yaw=.6)
    before=apply_transform(goal,ref,sync.heading_correction)
    monitor=OdometryResetMonitor()
    monitor.observe(odometry_message(74.384,11,velocity=(0.,0.,-1.)))
    delta_ned=-.0403767228
    counter,usable,info=monitor.observe(odometry_message(74.416,12,position=(0.,0.,-.032),velocity=(0.,0.,-1.),angle=delta_ned))
    assert usable and info['decision']=='heading_reset'
    assert info['heading_delta_enu_rad']==pytest.approx(-delta_ned,abs=1e-6)
    sync.estimator_reset(counter,retain_fixed_reference=usable,evidence=info)
    after=apply_transform(goal,ref,sync.heading_correction)
    assert xyz(after)==xyz(before)
    measured_before=.08;measured_after=measured_before-delta_ned
    assert math.remainder(heading(after)-measured_after,2*math.pi)==pytest.approx(
        math.remainder(heading(before)-measured_before,2*math.pi),abs=1e-6)


def test_heading_bias_does_not_rotate_common_enu_position_axes():
    sync=FrameSynchronizer(position_yaw=0.)
    ref,info=paired(sync,1.,dict(yaw=.5),dict(x=10.,y=20.,z=30.,yaw=.7))
    output=apply_transform(pose(1.,x=1.,y=2.,z=3.,yaw=1.),ref,info['heading_correction_rad'])
    assert xyz(output)==pytest.approx((11.,22.,33.))
    assert heading(output)==pytest.approx(1.2)


def test_unsupported_position_reset_has_specific_controlled_fallback():
    monitor=OdometryResetMonitor()
    monitor.observe(odometry_message(10.,11))
    counter,usable,info=monitor.observe(odometry_message(10.04,12,position=(4.,0.,0.)))
    assert not usable and 'position_continuity' in info['decision_reason']
    sync=FrameSynchronizer();paired(sync,10.,{},{});sync.estimator_reset(11);sync.set_armed(True)
    sync.estimator_reset(counter,evidence=info)
    with pytest.raises(FrameUnavailable,match='position_continuity'):
        sync.current(10.,10.)


def test_ground_window_refuses_physical_motion_and_latches_drifting_local_origin():
    sync=FrameSynchronizer(position_yaw=0.)
    for i in range(125):
        t=1+i*.05;paired(sync,t,{},dict(x=10.,y=20.,z=30.))
    assert sync.ground_reference(t,latch=True)['ready']
    ref=sync.reference
    # A synchronized origin change translates the numeric PX4 setpoint equally;
    # the command error relative to the estimated vehicle remains unchanged.
    updated,info=paired(sync,t+.05,{},dict(x=10.1,y=20.,z=30.))
    assert updated[0]==pytest.approx(ref[0]+.1)
    assert info['translation_step_m']==pytest.approx(.1)
    moving=FrameSynchronizer(position_yaw=0.)
    for i in range(125):
        t=1+i*.05;paired(moving,t,dict(z=i*.002),dict(z=i*.002))
    assert not moving.ground_reference(t)['ready']
    assert not sync.ground_reference(t+1.)['ready']


def test_ground_reference_accepts_bounded_estimator_drift_for_synchronized_tracking():
    sync=FrameSynchronizer(position_yaw=0.)
    for i in range(125):
        t=1+i*.05;paired(sync,t,{},dict(z=i*.0015))
    evidence=sync.ground_reference(t,latch=True)
    assert evidence['ready']
    assert .18<evidence['translation_span_m']<.19
    assert sync.ground_latched


def test_archived_runtime_packet_pair_with_missing_intermediate_packet():
    import json
    from types import SimpleNamespace
    fixture=json.loads((Path(__file__).parent/'fixtures/saada_183941_reset.json').read_text())
    assert len(fixture['packets'])==2
    monitor=OdometryResetMonitor()
    for packet in fixture['packets']:
        counter,usable,info=monitor.observe(SimpleNamespace(**packet))
    assert counter==12 and usable
    assert info['interval_s']==pytest.approx(.096)
    assert info['position_step_after_velocity_m']==pytest.approx(.01848871970604984)
    assert info['heading_delta_enu_rad']==pytest.approx(-fixture['native_heading_delta_ned_rad'],abs=.001)
    assert info['decision']=='heading_reset'


def test_delayed_heading_reset_packet_during_takeoff_uses_bounded_continuity_window():
    monitor=OdometryResetMonitor()
    monitor.observe(odometry_message(73.628,11,
        position=(-.21129033,.23132284,-1.84542584),
        velocity=(.03780943,.07803921,-.78689283)))
    counter,usable,info=monitor.observe(odometry_message(73.756,12,
        position=(-.20791903,.23884793,-1.96777666),
        velocity=(.03771142,.06977628,-.80310035),angle=.0064193))
    assert counter==12 and usable
    assert info['interval_s']==pytest.approx(.128)
    assert info['position_step_after_velocity_m']==pytest.approx(.021818,abs=1e-5)
    assert info['checks']['ordered_interval'] and info['checks']['position_continuity']
    assert info['decision']=='heading_reset'


def test_archived_20261115_heading_only_reset_accepts_measured_33mm_residual():
    """PX4 ULog had heading counter +1 and no XY reset at t=82.356 s."""
    monitor=OdometryResetMonitor()
    monitor.observe(odometry_message(82.292,11,
        position=(.1503483951,-.1916926503,-.9824358225),
        velocity=(-.0868508741,.1331271231,-.7012012005)))
    counter,usable,info=monitor.observe(odometry_message(82.38,12,
        position=(.1531994194,-.1837189645,-1.0755875111),
        velocity=(-.0874293223,.1340947151,-.7159513831),angle=-.0143307127))
    assert counter==12 and usable
    assert info['position_step_after_velocity_m']==pytest.approx(.03336,abs=.0001)
    assert info['position_continuity_limit_m']==.05
    assert info['decision']=='heading_reset'


def test_20261121_takeoff_heading_reset_accepts_measured_observation_gap():
    """ULog confirms heading-only reset; position residual came from takeoff dynamics."""
    monitor=OdometryResetMonitor()
    monitor.observe(odometry_message(131.024,11,
        position=(.1492645741,.0662043765,-1.9820069075),
        velocity=(.0337286443,.0280811954,-.813962698)))
    counter,usable,info=monitor.observe(odometry_message(131.392,12,
        position=(.1535296887,.0667023435,-2.236173868),
        velocity=(.0253094956,.0174759906,-.8499121666),angle=-.0072497504))
    assert counter==12 and usable
    assert info['interval_s']==pytest.approx(.368)
    assert info['position_step_after_velocity_m']==pytest.approx(.04713465,abs=1e-5)
    assert info['checks']['ordered_interval'] and info['checks']['position_continuity']
    assert info['observation_interval_limit_s']==.4
    assert info['position_continuity_limit_m']==.05
    assert info['decision']=='heading_reset'


def test_small_heading_signature_does_not_admit_large_xy_reset():
    monitor=OdometryResetMonitor()
    monitor.observe(odometry_message(82.292,11,velocity=(0.,0.,0.)))
    counter,usable,info=monitor.observe(odometry_message(82.38,12,
        position=(.1,0.,0.),velocity=(0.,0.,0.),angle=-.0143307))
    assert counter==12 and not usable
    assert not info['checks']['position_continuity']
    assert info['position_continuity_limit_m']==.05
