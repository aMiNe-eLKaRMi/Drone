from pathlib import Path


def test_ros_depth_image_capture_preserves_source_timestamps_and_sensor_qos():
    path = Path(__file__).parents[2] / 'scripts/analysis/capture_ros_depth_image_chain.py'
    source = path.read_text()
    assert "msg.header.stamp" in source
    assert "image_qos = QoSProfile" in source
    assert "ReliabilityPolicy.RELIABLE" in source
    assert "clock_qos = QoSProfile" in source
    assert "ReliabilityPolicy.BEST_EFFORT" in source
    assert "HistoryPolicy.KEEP_LAST, depth=1" in source
    assert "callback_gap_wall_s" in source
    assert "acquisition_age_s" in source
