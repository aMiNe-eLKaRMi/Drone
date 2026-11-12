"""The enclosing native Pose_V stamp survives independent receipt clocks."""
from pathlib import Path
import sys
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest
pytest.importorskip('gz.transport13')
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/simulation'))
from gazebo_pose_bridge import PoseBridge
from gazebo_clock_bridge import ros_clock_from_gazebo
from gz.msgs10.pose_v_pb2 import Pose_V
from gz.msgs10.clock_pb2 import Clock as GzClock


def test_enclosing_acquisition_is_preserved_without_receipt_substitution():
    node=NS(last=-1,pub=Mock(),timing=Mock(),get_clock=lambda:NS(now=lambda:NS(nanoseconds=12_000_000_000)))
    msg=Pose_V();msg.header.stamp.sec=10;msg.header.stamp.nsec=123
    p=msg.pose.add();p.name='x500_depth_0';p.orientation.w=1.
    PoseBridge.receive(node,msg)
    tr=node.pub.publish.call_args.args[0].transforms[0]
    assert tr.header.stamp.sec==10 and tr.header.stamp.nanosec==123
    node.pub.reset_mock();msg.header.stamp.sec=0;msg.header.stamp.nsec=0
    PoseBridge.receive(node,msg)
    node.pub.publish.assert_not_called()


def test_clock_bridge_copies_native_gazebo_sim_stamp_exactly():
    msg=GzClock();msg.sim.sec=62;msg.sim.nsec=64_000_000
    ros=ros_clock_from_gazebo(msg)
    assert (ros.clock.sec,ros.clock.nanosec)==(62,64_000_000)


def test_camera_bridge_does_not_share_clock_with_large_sensor_streams():
    script=(Path(__file__).resolve().parents[2]/'scripts/simulation/camera_bridge_native.sh').read_text()
    assert 'gazebo_clock_bridge.py --topic "$clock_topic"' in script
    assert 'bridge_topic "$clock_topic" "/clock"' in script  # compatibility image only
    # In the Harmonic path /clock is omitted from BRIDGE_ARGS and has its own
    # bridge process, so PointCloud2 conversion cannot queue clock samples.
    assert 'if [[ "$TYPE_PREFIX" == gz ]]' in script
    source=(Path(__file__).resolve().parents[2]/'scripts/simulation/gazebo_clock_bridge.py').read_text()
    assert 'depth=1' in source and 'ReliabilityPolicy.BEST_EFFORT' in source


def test_camera_bridge_isolates_large_point_cloud_conversion_process():
    script=(Path(__file__).resolve().parents[2]/'scripts/simulation/camera_bridge_native.sh').read_text()
    assert 'POINTS_BRIDGE_ARGS=("${BRIDGE_ARGS[@]}")' in script
    assert 'PointCloudPacked is the largest sensor message' in script
    assert 'parameter_bridge "${POINTS_BRIDGE_ARGS[@]}"' in script
    assert '"$POINTS_BRIDGE_PID"' in script
