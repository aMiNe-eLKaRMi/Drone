#!/usr/bin/env bash
export FASTRTPS_DEFAULT_PROFILES_FILE=/home/uas/docker/fastdds_udp.xml
source /opt/ros/humble/setup.bash
sleep 5
# MAVROS plugin topics are private to the node name. Naming the root node
# uas1 gives /uas1/local_position/pose, /uas1/state and /uas1/cmd/arming.
# Namespace /uas1 with the default node name mavros adds an unwanted /mavros.
# MAVROS >= 2.17 (apt, Nov. 2026) resolves plugin topics and services relative to
# the node NAMESPACE instead (/local_position/pose with __ns:=/), so the same
# /uas1/... names need __ns:=/uas1 there (observed 7 Dec. 2026 after the
# post-format image rebuild: no /uas1/local_position/pose, launcher waited forever).
MAVROS_NS=/
mavros_version=$(dpkg-query -W -f '${Version}' ros-humble-mavros 2>/dev/null || true)
if [[ -n $mavros_version ]] && dpkg --compare-versions "$mavros_version" ge 2.17; then
  MAVROS_NS=/uas1
fi
echo "[mavros] ros-humble-mavros ${mavros_version:-unknown}: namespace $MAVROS_NS, node uas1"
until ros2 run mavros mavros_node --ros-args -r __ns:=$MAVROS_NS -r __node:=uas1 --params-file /home/uas/docker/mavros_sim_time.yaml -p use_sim_time:=true -p fcu_url:=udp://:14540@127.0.0.1:14580; do
  echo '[mavros] MAVROS exited, restarting in 2s...'
  sleep 2
done
