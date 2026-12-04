"""Use the repository navigation modules alongside the installed ROS package."""
from pathlib import Path
import sys
root = Path(__file__).resolve().parents[3]
# Run from the colcon workspace (/home/uas/ros2_ws/src/...), parents[3] is the
# workspace, not the repository: 18 tests then failed on missing modules
# (29 Nov). Fall back to the mounted repository in that case.
if not (root/'scripts/navigation').is_dir() and Path('/home/uas/inspection/scripts/navigation').is_dir():
    root = Path('/home/uas/inspection')
sys.path.insert(0, str(root/'scripts/navigation'))
sys.path.insert(0, str(root/'src/uas_earthen_inspection'))
