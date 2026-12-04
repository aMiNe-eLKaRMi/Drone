"""Use the repository navigation modules alongside the installed ROS package."""
from pathlib import Path
import sys
root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root/'scripts/navigation'))
sys.path.insert(0, str(root/'src/uas_earthen_inspection'))
