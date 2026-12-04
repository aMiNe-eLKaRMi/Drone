#!/usr/bin/env bash
source /opt/ros/humble/setup.bash
export ROS_DOMAIN_ID=98
python3 - <<'PY'
import subprocess,time
from pathlib import Path
with open('/evidence/shutdown.log', 'w') as output:
    launch = subprocess.Popen(['ros2','launch','/home/uas/scripts/navigation/navigation_launch.py','enable_slam:=false','has_depth:=false'], stdout=output, stderr=subprocess.STDOUT)
    time.sleep(4)
    subprocess.run(['bash','/home/uas/scripts/simulation/cleanup_runtime.sh'], check=True)
    launch.wait(timeout=15)
text=Path('/evidence/shutdown.log').read_text()
errors=[line for line in text.splitlines() if any(s in line for s in ['Traceback','process has died','RCLError'])]
print('Shutdown errors:',errors)
print('Clean exits:',text.count('process has finished cleanly'))
assert not errors
assert text.count('process has finished cleanly') == 5
PY
