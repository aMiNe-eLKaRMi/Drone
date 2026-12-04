"""Temporal acceptance and fixed-reference regressions, independent of ROS."""
import math
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/navigation'))
from frame_sync import FrameSynchronizer,FrameUnavailable,apply_transform,xyz,heading


def pose(t,x=0.,y=0.,z=0.,yaw=0.):
    sec=int(t)
    return NS(header=NS(stamp=NS(sec=sec,nanosec=round((t-sec)*1e9)),frame_id='odom'),
        pose=NS(position=NS(x=x,y=y,z=z),orientation=NS(x=0.,y=0.,z=math.sin(yaw/2),w=math.cos(yaw/2))))


def paired(sync,t,physical,px4):
    assert sync.add('physical',pose(t,**physical),t,t)
    assert sync.add('px4',pose(t,**px4),t,t)
    return sync.current(t,t)


def test_delayed_and_disordered_acquisition_rejected_without_retiming():
    sync=FrameSynchronizer()
    assert not sync.add('physical',pose(0.),1.,1.)
    assert not sync.add('physical',pose(1.),2.,2.)
    assert sync.add('physical',pose(2.),2.,2.)
    assert not sync.add('physical',pose(1.9),2.,2.01)
    assert not sync.add('physical',pose(2.),2.,2.02)
    assert sync.add('px4',pose(2.3),2.3,2.3)
    with pytest.raises(FrameUnavailable,match='interpolation_bracket'):
        sync.current(2.3,2.3)


def test_missing_interpolation_bracket_reports_target_and_available_sample_range():
    sync=FrameSynchronizer()
    with pytest.raises(FrameUnavailable,match=r'physical:no_acquisition_interpolation_bracket:target=157\.484000,samples=2,range=\[157\.452000,157\.468000\]'):
        sync._interpolate([(pose(157.452),157.46),(pose(157.468),157.48)],157.484,'physical')


def test_reception_does_not_refresh_acquisition_and_pause_does_not_refresh_receipt():
    sync=FrameSynchronizer()
    paired(sync,1.,{},dict(z=10.))
    with pytest.raises(FrameUnavailable,match='no_fresh'):
        sync.current(1.6,1.6)
    with pytest.raises(FrameUnavailable,match='no_fresh'):
        sync.current(1.,4.)


def test_fixed_target_and_normal_motion_never_move_setpoint():
    sync=FrameSynchronizer()
    transform,_=paired(sync,1.,{},dict(x=10.,y=20.,z=30.,yaw=.2))
    goal=pose(1.,x=5.,y=6.,z=7.,yaw=math.pi-.1)
    expected=apply_transform(goal,transform)
    sync.set_armed(True)
    for i in range(1,20):
        t=1.+i*.05;x=i*.01;y=-i*.02;z=i*.03
        tf,_=paired(sync,t,dict(x=x,y=y,z=z),dict(x=10+math.cos(.2)*x-math.sin(.2)*y,
                       y=20+math.sin(.2)*x+math.cos(.2)*y,z=30+z,yaw=.2))
        assert xyz(apply_transform(goal,tf))==pytest.approx(xyz(expected))
        assert heading(apply_transform(goal,tf))==pytest.approx(math.remainder(math.pi+.1,2*math.pi))
        assert xyz(apply_transform(goal,tf))[2]==37.  # ENU up stays up


def test_reference_run_chasing_feedback_is_impossible():
    sync=FrameSynchronizer()
    tf,_=paired(sync,87.,dict(z=2.8),dict(z=4.08))
    sync.set_armed(True)
    target=pose(87.,x=-5.011352,y=-3.594552,z=.956831)
    before=xyz(apply_transform(target,tf))
    # Both streams look fresh but represent different states: fail rather than
    # adopting the live z_px4 + (target_z - stale_truth_z) = negative target.
    sync.add('physical',pose(89.,z=2.97),89.,89.)
    sync.add('px4',pose(89.,z=1.793),89.,89.)
    with pytest.raises(FrameUnavailable,match='frame_discontinuity'):
        sync.current(89.,89.)
    assert xyz(apply_transform(target,sync.reference))==before


def test_explicit_reset_while_armed_invalidates_epoch_until_disarmed():
    sync=FrameSynchronizer()
    paired(sync,1.,{},dict(z=3.))
    sync.estimator_reset(2)
    sync.set_armed(True)
    sync.estimator_reset(3)
    with pytest.raises(FrameUnavailable,match='estimator_reset'):
        sync.current(1.,1.)
    sync.set_armed(False)
    tf,_=paired(sync,2.,{},dict(z=7.))
    assert tf[2]==7.
    assert sync.epoch==1


def test_unannounced_reset_cannot_rebase_recovery_or_return():
    sync=FrameSynchronizer()
    paired(sync,1.,{},dict(z=3.))
    sync.set_armed(True)
    sync.add('physical',pose(1.1),1.1,1.1)
    sync.add('px4',pose(1.1,z=13.),1.1,1.1)
    with pytest.raises(FrameUnavailable,match='frame_discontinuity'):
        sync.current(1.1,1.1)
    assert sync.reference[2]==3.


def test_no_initialization_after_arming_without_reference():
    sync=FrameSynchronizer();sync.set_armed(True)
    sync.add('physical',pose(1.),1.,1.)
    sync.add('px4',pose(1.),1.,1.)
    with pytest.raises(FrameUnavailable,match='armed_without'):
        sync.current(1.,1.)


def test_newest_pair_is_chosen_and_clock_mismatch_never_inferred_from_receipt():
    sync=FrameSynchronizer()
    sync.add('physical',pose(10.),10.,15.)
    assert not sync.add('px4',pose(15.),10.,15.)
    with pytest.raises(FrameUnavailable,match='px4:no_fresh'):
        sync.current(10.,15.)


def test_bridged_clock_callback_may_lag_acquisition_within_declared_skew():
    sync=FrameSynchronizer()
    assert sync.add('physical',pose(10.024),10.,20.)
    assert sync.add('px4',pose(10.024,z=1.),10.,20.)
    tf,info=sync.current(10.,20.)
    assert tf[2]==1.
    assert info['physical_age_s']==pytest.approx(-.024)
    # A future stamp outside the measured clock/transport allowance is rejected.
    assert not sync.add('physical',pose(10.26),10.,20.)


def test_transform_interpolates_both_sources_to_the_same_acquisition_time():
    sync=FrameSynchronizer(position_yaw=0.)
    for t in (1.,1.04):
        assert sync.add('physical',pose(t,x=t-1.),1.06,t)
    for t in (1.02,1.06):
        assert sync.add('px4',pose(t,x=10.+t-1.),1.06,t)
    transform,info=sync.current(1.06,1.06)
    assert transform[:3]==pytest.approx((10.,0.,0.))
    assert info['physical_acquisition_s']==pytest.approx(1.04)
    assert info['px4_acquisition_s']==pytest.approx(1.04)
    assert info['raw_latest_acquisition_skew_s']==pytest.approx(.02)


def test_measured_transport_gap_interpolates_without_relaxing_clock_freshness():
    sync=FrameSynchronizer(max_skew=.1,max_interpolation_gap=.15)
    assert sync.add('physical',pose(1.0),1.08,1.0)
    assert sync.add('physical',pose(1.08,x=.08),1.08,1.08)
    assert sync.add('px4',pose(1.0,z=1.,x=10.),1.08,1.0)
    assert sync.add('px4',pose(1.104,z=1.,x=10.104),1.08,1.104)
    # common acquisition instant is 1.08, bracketed by PX4 samples 104 ms apart
    transform,info=sync.current(1.08,1.104)
    assert transform[:3]==pytest.approx((10.,0.,1.))
    assert info['physical_acquisition_s']==pytest.approx(1.08)
    assert info['px4_acquisition_s']==pytest.approx(1.08)
    # The separate /clock future-stamp gate remains at 100 ms.
    assert not sync.add('physical',pose(1.181),1.08,1.2)


def test_bounded_local_clock_lag_keeps_aligned_pose_pair_fresh():
    sync=FrameSynchronizer(position_yaw=0.)
    assert sync.max_skew==pytest.approx(.25)
    # Gazebo/PX4 stamps are mutually aligned; only the consumer's /clock is
    # 200 ms behind, as measured in the failed Saada run.
    for t in (100.16,100.20):
        assert sync.add('physical',pose(t,x=1.),100.0,10.+t-100.)
        assert sync.add('px4',pose(t,z=1.,x=11.),100.0,10.+t-100.)
    transform,info=sync.current(100.0,10.21)
    assert transform[:3]==pytest.approx((10.,0.,1.))
    assert info['physical_age_s']==pytest.approx(-.20)
    assert info['px4_age_s']==pytest.approx(-.20)

    # The original positive-age freshness bound is not widened.
    with pytest.raises(FrameUnavailable,match='no_fresh_acquisition'):
        sync.current(100.701,10.901)


def test_interpolation_gap_above_measured_bound_fails_closed():
    sync=FrameSynchronizer(max_skew=.1,max_interpolation_gap=.15)
    assert sync.add('physical',pose(1.16),1.32,1.16)
    assert sync.add('px4',pose(.90,z=1.),1.32,.90)
    assert sync.add('px4',pose(1.32,z=1.),1.32,1.32)

    with pytest.raises(FrameUnavailable,
                       match=r'px4:acquisition_support_too_wide:dt=0.420000s,support=0.260000s') as exc:
        sync.current(1.32,1.32)
    assert 'acquisition=[0.900000,1.320000]' in str(exc.value)
    assert 'target=1.160000' in str(exc.value)
    assert 'receipt_gap=0.420000s' in str(exc.value)


def test_measured_bracket_gap_is_accepted_when_common_time_is_supported():
    sync=FrameSynchronizer(max_skew=.1,max_interpolation_gap=.15)
    assert sync.add('physical',pose(314.752,x=1.),314.768,1.)
    assert sync.add('px4',pose(314.616,z=1.,x=10.),314.768,1.)
    assert sync.add('px4',pose(314.768,z=1.,x=10.152),314.768,1.152)
    transform,info=sync.current(314.768,1.152)
    assert info['physical_acquisition_s']==pytest.approx(314.752)
    assert info['px4_acquisition_s']==pytest.approx(314.752)
    assert info['pair_skew_s']==pytest.approx(0.)
    assert transform[:3]==pytest.approx((9.136,0.,1.))


def test_measured_152ms_support_is_accepted_but_over_200ms_is_rejected():
    sync=FrameSynchronizer()
    assert sync.add('physical',pose(300.260,x=0.),300.440,1.0)
    assert sync.add('physical',pose(300.440,x=.180),300.440,1.18)
    assert sync.add('px4',pose(300.288,z=1.,x=10.),300.440,1.028)
    _,info=sync.current(300.440,1.18)
    assert info['physical_acquisition_s']==pytest.approx(300.288)
    assert info['pair_skew_s']==pytest.approx(0.)

    stale=FrameSynchronizer()
    assert stale.add('physical',pose(5.0),5.21,2.0)
    assert stale.add('px4',pose(4.79,z=1.),5.21,2.0)
    assert stale.add('px4',pose(5.21,z=1.),5.21,2.42)
    with pytest.raises(FrameUnavailable,match='acquisition_support_too_wide'):
        stale.current(5.21,2.42)


def test_fixed_physical_target_tracks_gradual_px4_origin_drift_without_vehicle_motion():
    sync=FrameSynchronizer(position_yaw=0.)
    paired(sync,1.,{},dict(x=10.,y=20.,z=30.));sync.set_armed(True)
    goal=pose(1.,x=5.,y=6.,z=7.)
    for i in range(1,121):
        t=1.+i*.05;drift=i*.01
        transform,info=paired(sync,t,{},dict(x=10.+drift,y=20.,z=30.))
        command=apply_transform(goal,transform,info['heading_correction_rad'])
        assert xyz(command)==pytest.approx((15.+drift,26.,37.))
        assert xyz(command)[0]-info['px4_position'][0]==pytest.approx(5.)
        assert info['translation_step_m']==pytest.approx(.01,abs=2e-7)
    assert sync.invalid is None
    assert sync.reference[0]-sync.epoch_reference[0]==pytest.approx(1.2)


def test_mavlink_reset_extension_and_truncated_zero_counter():
    from frame_sync import mavlink_odometry_reset
    payload=bytearray(232);payload[230]=7
    m=NS(msgid=331,framing_status=1,sysid=1,compid=1,len=232,
         payload64=[int.from_bytes(payload[i:i+8],'little') for i in range(0,232,8)])
    assert mavlink_odometry_reset(m)==7
    m.len=230
    assert mavlink_odometry_reset(m)==0
    m.compid=191
    assert mavlink_odometry_reset(m) is None


def odometry_message(t,counter,position=(0.,0.,0.),velocity=(0.,0.,0.),angle=0.):
    import struct
    b=bytearray(232)
    struct.pack_into('<Q',b,0,round(t*1e6));struct.pack_into('<3f',b,8,*position)
    struct.pack_into('<4f',b,20,math.cos(angle/2),0.,0.,math.sin(angle/2))
    struct.pack_into('<3f',b,36,*velocity);b[228]=b[229]=1;b[230]=counter
    return NS(msgid=331,framing_status=1,sysid=1,compid=1,len=232,
        payload64=[int.from_bytes(b[i:i+8],'little') for i in range(0,232,8)])


def test_small_heading_alignment_retains_fixed_target_and_rejects_late_reset_packet():
    from frame_sync import OdometryResetMonitor
    monitor=OdometryResetMonitor();sync=FrameSynchronizer()
    paired(sync,10.,{},dict(z=1.));sync.set_armed(True)
    counter,benign,info=monitor.observe(odometry_message(10.,11,velocity=(0.,0.,-1.)))
    sync.estimator_reset(counter)
    counter,benign,info=monitor.observe(odometry_message(10.032,12,position=(0.,0.,-.032),velocity=(0.,0.,-1.),angle=-.0139))
    assert benign
    sync.estimator_reset(counter,retain_fixed_reference=benign)
    assert sync.current(10.,10.)[0][2]==1.
    assert monitor.observe(odometry_message(10.02,11)) is None
    assert xyz(apply_transform(pose(10.,z=4.5),sync.reference))[2]==5.5


def test_takeoff_velocity_change_does_not_invalidate_continuous_position_frame():
    from frame_sync import OdometryResetMonitor
    monitor=OdometryResetMonitor();sync=FrameSynchronizer()
    paired(sync,10.,{},dict(z=1.));sync.set_armed(True)
    counter,_,_=monitor.observe(odometry_message(10.,11,velocity=(0.,0.,-.4)))
    sync.estimator_reset(counter)
    # Reproduces the ULog-backed takeoff case: the position and attitude frame
    # stay continuous, while vertical velocity changes by 0.2 m/s in 36 ms.
    counter,benign,info=monitor.observe(odometry_message(10.036,12,
        position=(0.,0.,-.0144),velocity=(0.,0.,-.2),angle=.0004))
    assert info['checks']['velocity_continuity'] is False
    assert info['checks']['position_continuity'] is True
    assert info['decision_reason']=='velocity_change_without_frame_discontinuity'
    assert benign is True
    sync.estimator_reset(counter,retain_fixed_reference=benign,evidence=info)
    assert sync.invalid is None
    assert sync.current(10.036,10.036)[0][2]==pytest.approx(1.)


def test_combined_xy_and_velocity_counter_advance_preserves_continuous_frame():
    from frame_sync import OdometryResetMonitor
    monitor=OdometryResetMonitor()
    # Values measured in full_inspection_20261119_152429_52673/px4_reset_audit.json:
    # PX4 advanced its XY and VXY reset counters together. The aggregate MAVLink
    # counter consequently jumped 11 -> 13, while XY correction was zero and
    # the position/yaw transform stayed continuous.
    before_position=(-1.3402118683,-0.6192402840,0.4144970179)
    after_position=(-1.3543084860,-0.6261576414,0.4066864848)
    before_velocity=(-0.3701543808,-0.1809932739,0.0940520391)
    after_velocity=(-0.0101765320,-0.0072217816,0.0924816951)
    counter,benign,_=monitor.observe(odometry_message(
        74.464,11,position=before_position,velocity=before_velocity,angle=-1.536875))
    assert counter==11 and not benign
    counter,benign,info=monitor.observe(odometry_message(
        74.528,13,position=after_position,velocity=after_velocity,angle=-1.5368735))
    assert counter==13 and info['counter_delta']==2
    assert info['checks']['bounded_counter_advance'] is True
    assert info['checks']['position_continuity'] is True
    assert info['checks']['velocity_continuity'] is False
    assert info['decision_reason']=='combined_xy_velocity_counter_advance_without_frame_discontinuity'
    assert benign is True


def test_more_than_two_aggregated_reset_counters_still_fails_closed():
    from frame_sync import OdometryResetMonitor
    monitor=OdometryResetMonitor()
    monitor.observe(odometry_message(10.,11))
    counter,benign,info=monitor.observe(odometry_message(10.032,14))
    assert counter==14 and benign is False
    assert info['checks']['bounded_counter_advance'] is False


def test_fresh_reset_after_measured_208ms_callback_gap_uses_continuity_checks():
    from frame_sync import OdometryResetMonitor
    monitor=OdometryResetMonitor()
    # Captured from full_inspection_20261120_163143_5061. Raw MAVLink ODOMETRY
    # packets were present every 28–72 ms, while the navigation callback
    # observed a 208 ms gap. The reset packet itself was only 12 ms old.
    before_position=(.1021257862,-.2905658782,-1.0681715012)
    after_position=(.0898734406,-.2828005850,-1.2495599985)
    before_velocity=(-.0658695549,.0521537326,-.7360571623)
    after_velocity=(-.0653812736,.0459668301,-.7670525908)
    monitor.observe(odometry_message(77.376,11,position=before_position,
        velocity=before_velocity,angle=-1.6013913),received_monotonic=1.0,received_sim=77.4)
    counter,usable,info=monitor.observe(odometry_message(77.584,12,
        position=after_position,velocity=after_velocity,angle=-1.5930206),
        received_monotonic=1.196,received_sim=77.596)
    assert counter==12 and info['counter_delta']==1
    assert info['interval_s']==pytest.approx(.208)
    assert 0 < 77.596-info['acquisition_s'] <= .025
    assert info['checks']['ordered_interval'] is True
    assert info['checks']['position_continuity'] is True
    assert info['position_step_after_velocity_m']==pytest.approx(.0285,abs=.001)
    assert info['checks']['velocity_continuity'] is True
    assert info['checks']['tilt_continuity'] is True
    assert info['checks']['bounded_heading_reset'] is True
    assert usable is True


def test_reset_observation_gap_above_250ms_still_fails_closed():
    from frame_sync import OdometryResetMonitor
    monitor=OdometryResetMonitor()
    monitor.observe(odometry_message(10.,11))
    counter,usable,info=monitor.observe(odometry_message(10.251,12))
    assert counter==12 and usable is False
    assert info['checks']['ordered_interval'] is False
    assert info['decision_reason']=='ordered_interval'


def test_origin_jump_or_missing_reset_interval_requires_fallback():
    from frame_sync import OdometryResetMonitor
    for t,position in [(10.032,(0.,0.,4.)),(10.5,(0.,0.,0.))]:
        m=OdometryResetMonitor();m.observe(odometry_message(10.,1))
        counter,benign,info=m.observe(odometry_message(t,2,position=position))
        assert not benign
