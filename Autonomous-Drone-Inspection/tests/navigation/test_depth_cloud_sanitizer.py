import inspect
import sys
from pathlib import Path


_PARENTS = Path(__file__).resolve().parents
ROOT = _PARENTS[2] if len(_PARENTS) > 2 else Path.cwd()
NAVIGATION = Path('/home/uas/scripts/navigation')
if not NAVIGATION.is_dir():
    NAVIGATION = ROOT / 'scripts' / 'navigation'
if not (ROOT / 'config' / 'environments').is_dir() and Path('/home/uas/inspection/config/environments').is_dir():
    ROOT = Path('/home/uas/inspection')
sys.path.insert(0, str(NAVIGATION))

import depth_cloud_sanitizer
from safety.obstacle_freshness import (acquisition_stamp_is_fresh,
                                      live_obstacle_failure_reason,
                                      home_descent_can_use_initialized_map,
                                      depth_stream_required)
import numpy as np


def test_sanitizer_uses_latest_sample_queues_for_large_clouds():
    source = inspect.getsource(depth_cloud_sanitizer.DepthCloudSanitizer.__init__)
    assert depth_cloud_sanitizer.LATEST_SAMPLE_DEPTH == 1
    assert 'output_qos = SENSOR_QOS' in source
    assert depth_cloud_sanitizer.SENSOR_QOS.depth == 1
    assert depth_cloud_sanitizer.SENSOR_QOS.reliability == depth_cloud_sanitizer.ReliabilityPolicy.BEST_EFFORT
    assert depth_cloud_sanitizer.SENSOR_QOS.history == depth_cloud_sanitizer.HistoryPolicy.KEEP_LAST
    assert depth_cloud_sanitizer.SENSOR_QOS.durability == depth_cloud_sanitizer.DurabilityPolicy.VOLATILE
    assert 'self.create_publisher(' in source and "self.get_parameter('output_topic').value, output_qos" in source
    assert 'self.create_subscription(' in source and "self.get_parameter('input_topic').value, self._cb, input_qos" in source
    assert depth_cloud_sanitizer.CLOUD_DECIMATION == 1


def test_sanitizer_spatially_samples_organized_cloud():
    points = np.zeros((4, 6), dtype=[('x', 'f4'), ('y', 'f4'), ('z', 'f4')])
    points['x'] = np.arange(24).reshape(4, 6)
    sampled = depth_cloud_sanitizer.sample_cloud(points, 4, 6, decimation=4)
    assert sampled.shape == (2,)
    assert sampled['x'].tolist() == [0, 4]


def test_sanitizer_restores_flat_organized_layout_before_spatial_sampling():
    points = np.zeros(24, dtype=[('x', 'f4'), ('y', 'f4'), ('z', 'f4')])
    points['x'] = np.arange(24)
    sampled = depth_cloud_sanitizer.sample_cloud(points, 4, 6, decimation=2)
    assert sampled['x'].tolist() == [0, 2, 4, 12, 14, 16]


def test_change_published_map_uses_fresh_depth_liveness_without_bypassing_map_presence():
    assert live_obstacle_failure_reason(False, 0.01) == 'Live obstacle map absent'
    assert live_obstacle_failure_reason(True, 1.876) is None
    assert live_obstacle_failure_reason(True, 2.501).startswith('Depth cloud stale:')
    assert live_obstacle_failure_reason(True, None).startswith('Depth cloud stale:')


def test_depth_liveness_subscription_has_independent_callback_group():
    guard = (NAVIGATION / 'safety' / 'ros_guard.py').read_text()
    assert 'self.depth_group = MutuallyExclusiveCallbackGroup()' in guard
    assert "'/depth/image_heartbeat', self.depth_cb, depth_qos," in guard
    assert 'ReliabilityPolicy.BEST_EFFORT' in guard
    assert 'callback_group=self.depth_group' in guard


def test_preflight_clean_cloud_subscription_matches_sensor_qos():
    preflight = (NAVIGATION / 'communication_preflight.py').read_text()
    assert "'/points_clean', self._clean_cloud_cb, qos_cloud" in preflight


def test_fresh_image_liveness_is_separate_from_obstacle_cloud():
    source = inspect.getsource(depth_cloud_sanitizer.DepthCloudSanitizer._cb)
    assert "reason='no_finite_points'" in source
    assert 'self._trace_event(\'output_published\'' in source
    assert 'self.pub.publish(out)' in source
    projector = (NAVIGATION / 'depth_image_to_points.py').read_text()
    assert "Header, '/depth/image_heartbeat', SENSOR_QOS" in projector
    assert 'self.liveness_pub.publish(heartbeat)' in projector
    assert 'heartbeat.stamp = msg.header.stamp' in projector
    assert 'finite_positive_depth_pixels' in projector
    assert 'positive_infinity_pixels' in projector


def test_preflight_requires_fresh_image_heartbeat_as_well_as_obstacle_map():
    preflight = (NAVIGATION / 'communication_preflight.py').read_text()
    assert "'/depth/image_heartbeat': 'std_msgs/msg/Header'" in preflight
    assert "Header, '/depth/image_heartbeat'" in preflight
    assert "'/depth/image_heartbeat': (1, 1)" in preflight
    assert "'/depth/image_heartbeat': 1.0" in preflight
    assert "'/octomap_point_cloud_centers': (1, 1)" in preflight
    assert "stamp = getattr(msg, 'stamp', None)" in preflight
    guard_cb = inspect.getsource(__import__('safety.ros_guard', fromlist=['NavigationGuard']).NavigationGuard.depth_cb)
    assert "header = msg.header if hasattr(msg, 'header') else msg" in guard_cb
    assert "header.stamp.sec + header.stamp.nanosec" in guard_cb


def test_depth_acquisition_freshness_is_checked_at_source_clock():
    assert acquisition_stamp_is_fresh(0.476)
    assert acquisition_stamp_is_fresh(1.212)
    assert acquisition_stamp_is_fresh(-0.05)
    # Measured local /clock callback lag during the failing run was 200 ms.
    assert acquisition_stamp_is_fresh(-0.20)
    assert not acquisition_stamp_is_fresh(1.251)
    assert not acquisition_stamp_is_fresh(-0.251)


def test_depth_liveness_exemption_is_limited_to_checked_home_descent():
    assert home_descent_can_use_initialized_map(True, 'descending')
    assert not home_descent_can_use_initialized_map(False, 'descending')
    assert not home_descent_can_use_initialized_map(True, 'approach')
    assert not home_descent_can_use_initialized_map(True, None)


def test_depth_timeout_requests_return_once_then_checked_return_uses_initialized_map():
    assert depth_stream_required(False, None)
    assert live_obstacle_failure_reason(True, 2.502).startswith('Depth cloud stale:')
    assert not depth_stream_required(True, None)
    assert live_obstacle_failure_reason(True, 0.0) is None
    # Missing obstacle map remains a fail-closed condition during return.
    assert live_obstacle_failure_reason(False, 0.0) == 'Live obstacle map absent'
