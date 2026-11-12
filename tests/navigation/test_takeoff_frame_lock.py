"""Physical targets retain the same error as the local estimate moves."""
from test_frame_sync import FrameSynchronizer,paired,pose,xyz,apply_transform


def test_stationary_launch_tracks_local_origin_without_chasing_vehicle_motion():
    sync=FrameSynchronizer()
    tf,_=paired(sync,1.,{},dict(z=.3))
    sync.set_armed(True)
    target=pose(1.,z=4.5)
    assert xyz(apply_transform(target,tf))[2]==4.8
    # The transformed target moves with PX4's origin, preserving the same
    # physical target error in its local frame.
    tf,_=paired(sync,1.1,{},dict(z=.4))
    assert abs(xyz(apply_transform(target,tf))[2]-.4-4.5)<1e-12
    tf,_=paired(sync,1.2,dict(z=2.),dict(z=2.4))
    # physical z=2, so a fixed target at 4.5 remains 2.5 m above the vehicle.
    assert abs(xyz(apply_transform(target,tf))[2]-2.4-2.5)<1e-12
