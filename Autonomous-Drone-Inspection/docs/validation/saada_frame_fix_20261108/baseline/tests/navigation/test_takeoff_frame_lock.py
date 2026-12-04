"""Regression for a moving EKF altitude while Gazebo remains on the pad."""
from pathlib import Path
import sys
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/navigation'))
from navigation_frames import NavigationSetpointPublisher


def pose(z):
    return NS(header=NS(frame_id='odom'),pose=NS(position=NS(x=0.,y=0.,z=z),
        orientation=NS(x=0.,y=0.,z=0.,w=1.)))


def check_armed_estimator_motion_does_not_raise_takeoff_setpoint():
    node=NS(pose=pose(-.191419),_local_pose=pose(-.191419),_local_pose_received=1.,
            state=NS(armed=False),_speed=0.,guard=NS(fail=Mock()),get_logger=Mock())
    sink=Mock()
    adapter=NavigationSetpointPublisher(sink,node)
    target=pose(4.288581)
    adapter.publish(target)
    node.state.armed=True
    node._local_pose.pose.position.z=11.441
    adapter.publish(target)
    assert sink.publish.call_args.args[0].pose.position.z == 4.288581
    # Physical ascent must also leave the position target fixed so PX4 brakes.
    node.pose.pose.position.z=4.1
    node._local_pose.pose.position.z=4.1
    adapter.publish(target)
    assert sink.publish.call_args.args[0].pose.position.z == 4.288581
    node.guard.fail.assert_not_called()


class FrameLockTests(unittest.TestCase):
    @patch('navigation_frames.time.monotonic',return_value=1.)
    def test_drift_slew_follows_simulation_even_when_wall_time_is_unchanged(self,clock):
        simulated=[0.]
        node=NS(pose=pose(0.),_local_pose=pose(0.),_local_pose_received=1.,
                _sim_seconds=lambda:simulated[0],state=NS(armed=False),taking_off=False,
                guard=NS(fail=Mock()),get_logger=Mock())
        sink=Mock();adapter=NavigationSetpointPublisher(sink,node)
        adapter.publish(pose(4.5))
        node.state.armed=True;node._local_pose=pose(1.)
        simulated[0]=.1;adapter.publish(pose(4.5))
        self.assertAlmostEqual(adapter.frame_drift[2],.01)
        adapter.publish(pose(4.5))  # Paused simulation cannot advance the slew.
        self.assertAlmostEqual(adapter.frame_drift[2],.01)

    @patch('navigation_frames.time.monotonic',return_value=1.)
    def test_armed_estimator_motion_does_not_raise_takeoff_setpoint(self,clock):
        check_armed_estimator_motion_does_not_raise_takeoff_setpoint()

    @patch('navigation_frames.time.monotonic')
    def test_airborne_target_uses_current_paired_frame_without_carried_trim(self,clock):
        node=NS(pose=pose(0.),_local_pose=pose(0.),_local_pose_received=0.,
                state=NS(armed=False),taking_off=True,_speed=0.,guard=NS(fail=Mock()),get_logger=Mock())
        sink=Mock();adapter=NavigationSetpointPublisher(sink,node)
        clock.return_value=0.;adapter.publish(pose(4.5))
        node.state.armed=True;node.taking_off=False
        node.pose=pose(2.5);node._local_pose=pose(3.25)
        for i in range(1,201):
            clock.return_value=i*.05;node._local_pose_received=i*.05
            adapter.publish(pose(2.5))
            command=sink.publish.call_args.args[0].pose.position.z
            self.assertAlmostEqual(command,3.25)
        # At a target transition no integrated error from the old view is added.
        node._local_pose_received=10.;adapter.publish(pose(4.5))
        self.assertAlmostEqual(sink.publish.call_args.args[0].pose.position.z,5.25)
