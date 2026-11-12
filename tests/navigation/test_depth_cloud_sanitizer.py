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
                                      home_descent_can_use_initialized_map)
import numpy as np


def test_sanitizer_uses_latest_sample_queues_for_large_clouds():
    source = inspect.getsource(depth_cloud_sanitizer.DepthCloudSanitizer.__init__)
    assert depth_cloud_sanitizer.LATEST_SAMPLE_DEPTH == 1
    assert 'QoSProfile(depth=LATEST_SAMPLE_DEPTH)' in source
    assert 'self.create_publisher(' in source and "self.get_parameter('output_topic').value, qos" in source
    assert 'self.create_subscription(' in source and 'self._cb, qos' in source
    assert depth_cloud_sanitizer.CLOUD_DECIMATION == 4


def test_sanitizer_spatially_samples_organized_cloud():
    points = np.zeros((4, 6), dtype=[('x', 'f4'), ('y', 'f4'), ('z', 'f4')])
    points['x'] = np.arange(24).reshape(4, 6)
    sampled = depth_cloud_sanitizer.sample_cloud(points, 4, 6)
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
    assert "'/points_clean', self.depth_cb, 1," in guard
    assert 'callback_group=self.depth_group' in guard


def test_depth_acquisition_freshness_is_checked_at_source_clock():
    assert acquisition_stamp_is_fresh(0.476)
    assert acquisition_stamp_is_fresh(1.212)
    assert acquisition_stamp_is_fresh(-0.05)
    assert not acquisition_stamp_is_fresh(1.251)
    assert not acquisition_stamp_is_fresh(-0.101)


def test_depth_liveness_exemption_is_limited_to_checked_home_descent():
    assert home_descent_can_use_initialized_map(True, 'descending')
    assert not home_descent_can_use_initialized_map(False, 'descending')
    assert not home_descent_can_use_initialized_map(True, 'approach')
    assert not home_descent_can_use_initialized_map(True, None)
