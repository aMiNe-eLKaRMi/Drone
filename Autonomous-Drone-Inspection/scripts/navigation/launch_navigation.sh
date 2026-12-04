#!/usr/bin/env bash
# Start the flight controller from the mounted simulator source tree. Keeping
# this in a file avoids nested host/container shell quoting in docker exec.
set -e

log_file=${1:?navigation log path required}
shift
exit_file="${log_file}.exit.json"
launch_started_monotonic=$(python3 -c 'import time; print(time.monotonic_ns())')
launch_started_utc=$(date -u +%Y-%m-%dT%H:%M:%S.%NZ)
write_launch_exit() {
  rc=$?
  trap - EXIT
  python3 - "$exit_file" "$rc" "$$" "$launch_started_utc" "$launch_started_monotonic" <<'PYEXIT'
import json, os, sys, time
path, rc, pid, started_utc, started_mono = sys.argv[1:]
payload = dict(exit_code=int(rc), pid=int(pid), started_utc=started_utc,
               started_monotonic_ns=int(started_mono), ended_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
               ended_monotonic_ns=time.monotonic_ns())
tmp=path+'.tmp'
with open(tmp,'w') as f:
    json.dump(payload,f); f.write('\n'); f.flush(); os.fsync(f.fileno())
os.replace(tmp,path)
PYEXIT
  printf '[navigation-bootstrap] ros2 launch exited rc=%s pid=%s; detail=%s\n' "$rc" "$$" "$exit_file" >&2
  exit "$rc"
}
trap write_launch_exit EXIT
printf '[navigation-bootstrap] container shell pid=%s uid=%s log=%s\n' "$$" "$(id -u)" "$log_file"
if source /opt/ros/humble/setup.bash; then
  printf '[navigation-bootstrap] ROS setup loaded\n'
else
  rc=$?
  printf '[navigation-bootstrap] ROS setup failed rc=%s\n' "$rc" >&2
  exit "$rc"
fi
export PYTHONPATH=${PYTHONPATH:-}:/home/uas/scripts
export PYTHONUNBUFFERED=1
export FASTRTPS_DEFAULT_PROFILES_FILE=/home/uas/docker/fastdds_udp.xml
printf '[navigation-bootstrap] ROS environment ready; enable_slam=%s\n' "${UAS_ENABLE_SLAM:-unset}"
printf '%s\n' "$$" > "${log_file}.pid"
printf '[navigation-bootstrap] controller pid recorded at %s.pid\n' "$log_file"
ros2 launch /home/uas/scripts/navigation/navigation_launch.py \
  has_depth:=true explicit_capture_control:=true land_on_completion:=true \
  "enable_slam:=${UAS_ENABLE_SLAM:-true}" "$@"
rc=$?
exit "$rc"
