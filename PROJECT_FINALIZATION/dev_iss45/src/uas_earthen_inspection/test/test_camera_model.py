"""The camera's SDF placement must agree with the published TF chain."""
from pathlib import Path
import importlib.util
import xml.etree.ElementTree as ET
import rclpy
import pytest


def test_camera_sdf_matches_sensor_tf():
    root = Path('/home/uas/inspection')
    if not root.exists():
        root = Path(__file__).resolve().parents[3]
    model = ET.parse(root/'gazebo_simulation/models/x500_depth/model.sdf')
    link = model.find('.//link[@name="rgbd_camera_link"]')
    pose = link.find('pose')
    assert pose is not None and pose.get('relative_to') == 'base_link'
    offset = list(map(float, pose.text.split()))
    sensor = list(map(float, link.find('sensor/pose').text.split()))
    assert offset[3:] == [0., 0., 0.] and sensor[3:] == [0., 0., 0.]
    spec = importlib.util.spec_from_file_location('tf_bridge', root/'scripts/navigation/tf_bridge_node.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rclpy.init()
    bridge = module.TfBridge()
    try:
        for i, axis in enumerate('xyz'):
            assert bridge.get_parameter('cam_'+axis).value == pytest.approx(offset[i])
            assert bridge.get_parameter('sensor_'+axis).value == pytest.approx(offset[i]+sensor[i])
        assert offset[2]+sensor[2] > .25
    finally:
        bridge.destroy_node()
        rclpy.shutdown()


def test_slow_simulation_rates_remain_fresh_and_missing_pose_fails():
    import time
    from rclpy.parameter import Parameter
    root = Path('/home/uas/inspection')
    if not root.exists():
        root = Path(__file__).resolve().parents[3]
    spec = importlib.util.spec_from_file_location('preflight', root/'scripts/navigation/communication_preflight.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rclpy.init()
    node = module.CommunicationPreflight()
    try:
        node.set_parameters([Parameter('use_sim_time', value=True)])
        now = time.monotonic()
        node._samples['/clock'] = [(now-10+i*.1, int((10+i*.01)*1e9), 'clock') for i in range(101)]
        # /depth/image_heartbeat became a required depth-freshness stream after
        # this test was written; it must be fed like the other sensors.
        for topic in ['/uas1/state', '/uas1/local_position/pose', '/camera/color/image_raw', '/camera/color/camera_info', '/points', '/points_clean', '/octomap_point_cloud_centers', '/depth/image_heartbeat']:
            node._samples[topic] = [(now-i, 1, 'sample') for i in range(18)]
        assert node._rate_failures() == []
        for required in ('/uas1/local_position/pose', '/depth/image_heartbeat'):
            saved = node._samples[required]
            node._samples[required] = []
            assert any(required in failure for failure in node._rate_failures())
            node._samples[required] = saved
    finally:
        node.destroy_node()
        rclpy.shutdown()
