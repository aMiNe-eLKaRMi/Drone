"""Exercise ROS launch conversion, including integer-looking profile coordinates."""
import ast
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/navigation'))
from safety.config import load_config


class CallbackIsolationTests(unittest.TestCase):
    def test_velocity_feedback_is_not_queued_behind_mavlink_reset_monitor(self):
        source=(ROOT/'scripts/navigation/path_follower.py').read_text()
        tree=ast.parse(source)
        groups={}
        for node in ast.walk(tree):
            if not isinstance(node,ast.Call) or not isinstance(node.func,ast.Attribute):
                continue
            if node.func.attr!='create_subscription' or len(node.args)<2:
                continue
            topics={item.value for item in ast.walk(node.args[1])
                    if isinstance(item,ast.Constant) and isinstance(item.value,str)}
            topic=next((name for name in ('/uas1/mavlink_source','/navigation/vehicle_velocity')
                        if name in topics),None)
            if topic is None:
                continue
            group=next((kw.value for kw in node.keywords if kw.arg=='callback_group'),None)
            groups[topic]=ast.unparse(group)
        self.assertEqual(groups['/uas1/mavlink_source'],'self.reset_monitor_group')
        self.assertEqual(groups['/navigation/vehicle_velocity'],'self.velocity_group')
        self.assertNotEqual(groups['/uas1/mavlink_source'],groups['/navigation/vehicle_velocity'])

try:
    import rclpy
    from rclpy.node import Node
    from rclpy.parameter import Parameter
    from launch import LaunchContext
    from launch_ros.utilities import evaluate_parameters, normalize_parameters
except ImportError:
    rclpy = None


@unittest.skipUnless(rclpy, 'requires ROS Humble (run in uas/sim_stack)')
class LaunchParameterTests(unittest.TestCase):
    def test_profiles_and_integer_cli_overrides_match_node_types(self):
        spec = importlib.util.spec_from_file_location('navigation_launch', ROOT / 'scripts/navigation/navigation_launch.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        captured = []
        def capture(**kwargs):
            captured.append(kwargs)
            return SimpleNamespace(**kwargs)
        with patch.object(module, 'Node', side_effect=capture):
            module.generate_launch_description()
        follower = next(n for n in captured if n['name'] == 'path_follower')
        coverage = next(n for n in captured if n['name'] == 'coverage_planner')
        planner = next(n for n in captured if n['name'] == 'planner_3d')
        rclpy.init()
        try:
            for path in sorted((ROOT / 'config/environments').glob('*.yaml')):
                cfg = load_config(path)
                for takeoff in (cfg['mission']['takeoff'], [0, 0, 4]):
                    with self.subTest(profile=path.stem, takeoff=takeoff):
                        context = LaunchContext()
                        values = dict(environment_config=str(path), environment_glb='',
                                      require_preflight='true', queue_planned_paths='true',
                                      land_on_completion='true', max_flight_z_m='7', explicit_capture_control='false',
                                      diagnostic_no_arm='false')
                        values.update(zip(('takeoff_x', 'takeoff_y', 'takeoff_z'), map(str, takeoff)))
                        values.update({k: str(cfg['mission'][k]) for k in ('facade_x_min', 'facade_x_max', 'alt_min', 'alt_max', 'wall_y')})
                        values['standoff_d'] = str(cfg['navigation']['inspection_distance'])
                        context.launch_configurations.update(values)
                        for definition in (follower, coverage, planner):
                            params = evaluate_parameters(context, normalize_parameters(definition['parameters']))[0]
                            overrides = [Parameter(k, value=v) for k, v in params.items()]
                            node = Node('parameter_regression', parameter_overrides=overrides, start_parameter_services=False)
                            try:
                                for key, value in params.items():
                                    default = (False if isinstance(value, bool) else '' if isinstance(value, str) else 0.0)
                                    if not node.has_parameter(key):
                                        node.declare_parameter(key, default)
                                for key in ('takeoff_x', 'takeoff_y', 'takeoff_z'):
                                    if key in params:
                                        self.assertIs(type(params[key]), float)
                            finally:
                                node.destroy_node()
        finally:
            rclpy.shutdown()


@unittest.skipUnless(rclpy, 'requires ROS Humble (run in uas/sim_stack)')
class PoseFrameTests(unittest.TestCase):
    def test_mavros_map_alias_and_odom_are_observed_but_unknown_frame_is_rejected(self):
        from unittest.mock import Mock
        from geometry_msgs.msg import PoseStamped
        from safety.ros_guard import NavigationGuard
        guard = NavigationGuard.__new__(NavigationGuard)
        guard.config = {'frame_id': 'odom', 'navigation': {}}
        guard.node = Mock()
        guard.visuals = Mock()
        guard.pose_time = None
        guard.fence = Mock()
        guard.map = Mock()
        guard.travelled = []
        pose = PoseStamped()
        for frame in ('map', 'odom'):
            pose.header.frame_id = frame
            self.assertTrue(guard.observe(pose))
            self.assertIsNotNone(guard.pose_time)
        for frame in ('', 'base_link', 'unrelated_map'):
            pose.header.frame_id = frame
            self.assertFalse(guard.observe(pose))
        self.assertEqual(guard.visuals.observe.call_count, 2)


@unittest.skipUnless(rclpy, 'requires ROS Humble (run in uas/sim_stack)')
class MissionResultTests(unittest.TestCase):
    def test_failed_takeoff_is_never_reported_as_complete(self):
        from unittest.mock import Mock
        from builtin_interfaces.msg import Time
        from path_follower import PathFollower
        for fault, started, expected in ((True, False, 'MISSION_INCOMPLETE'),
                                          (True, True, 'MISSION_INCOMPLETE'),
                                          (False, False, 'MISSION_INCOMPLETE'),
                                          (False, True, 'MISSION_COMPLETE')):
            with self.subTest(fault=fault, started=started):
                node = Mock()
                node.get_clock.return_value.now.return_value.to_msg.return_value = Time()
                node.current_status = 'LANDING'
                node._last_heartbeat = 0.
                node.landing = node.landed = True
                node.state.armed = False
                node.guard = None
                node.environment_config = None
                node.pose = None
                node._failed_captures = []
                node._work = None
                node._landing_result = None
                node._app_stop_file = None  # no AppDrone stop marker in this scenario
                node.diagnostic_no_arm = False  # normal flight, not a ground diagnostic
                node.fault, node.startup_complete = fault, started
                PathFollower._timer_cb(node)
                node._publish_status.assert_called_once_with(expected)


@unittest.skipUnless(rclpy, 'requires ROS Humble (run in uas/sim_stack)')
class GroundTruthMappingTests(unittest.TestCase):
    def test_camera_ground_stays_fixed_despite_estimator_drift(self):
        from unittest.mock import Mock
        from geometry_msgs.msg import PoseStamped, TransformStamped
        from tf2_msgs.msg import TFMessage
        from tf_bridge_node import TfBridge
        node = Mock()
        node.world_offset = (.1, -.2, 1.2)
        node.truth_navigation = False
        node.get_parameter.side_effect = lambda key: SimpleNamespace(value={
            'model_name': 'x500_depth_0', 'odom_frame': 'odom', 'base_frame': 'base_link'}[key])
        source = TransformStamped()
        source.child_frame_id = 'x500_depth_0'
        source.header.stamp.sec = 15
        source.transform.rotation.w = 1.
        source.transform.translation.z = -.01
        TfBridge._ground_truth_cb(node, TFMessage(transforms=[source]))
        transform = node.tf_broadcaster.sendTransform.call_args.args[0]
        self.assertEqual(transform.header.stamp.sec, 15)
        self.assertEqual(transform.header.frame_id, 'odom')
        self.assertAlmostEqual(transform.transform.translation.z, 1.43)
        raw_ground_z = -(-.01+.24+.26078)
        self.assertAlmostEqual(transform.transform.translation.z+.26078+raw_ground_z, 1.2)
        for drift in (-1., 0., 1., 2.):
            pose = PoseStamped()
            pose.pose.position.z = 1.43+drift
            TfBridge._pose_cb(node, pose)
        node.tf_broadcaster.sendTransform.assert_called_once()
        from builtin_interfaces.msg import Time
        source.header.stamp = Time()
        node.get_clock.return_value.now.return_value.to_msg.return_value = Time(sec=20)
        TfBridge._ground_truth_cb(node, TFMessage(transforms=[source]))
        # Missing acquisition is rejected, never replaced by current clock.
        node.tf_broadcaster.sendTransform.assert_called_once()
        self.assertEqual(node.tf_broadcaster.sendTransform.call_args.args[0].header.stamp.sec, 15)


if __name__ == '__main__':
    unittest.main()
