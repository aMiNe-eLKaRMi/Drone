"""A fixed epoch applies to takeoff, transit, recovery and return alike."""
from test_frame_sync import FrameSynchronizer,paired,pose,xyz,apply_transform


def test_stationary_launch_does_not_chase_estimator_motion():
    sync=FrameSynchronizer()
    tf,_=paired(sync,1.,{},dict(z=.3))
    sync.set_armed(True)
    target=pose(1.,z=4.5)
    assert xyz(apply_transform(target,tf))[2]==4.8
    # Small estimate motion does not move the target, even after takeoff.
    tf,_=paired(sync,1.1,{},dict(z=.4))
    assert xyz(apply_transform(target,tf))[2]==4.8
    tf,_=paired(sync,1.2,dict(z=2.),dict(z=2.4))
    assert xyz(apply_transform(target,tf))[2]==4.8
