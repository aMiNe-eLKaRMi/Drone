#!/usr/bin/env bash
export FASTRTPS_DEFAULT_PROFILES_FILE=/home/uas/docker/fastdds_udp.xml
source /opt/ros/humble/setup.bash
sleep 5
# MAVROS plugin topics are private to the node name. Naming the root node
# uas1 gives /uas1/local_position/pose, /uas1/state and /uas1/cmd/arming.
# Namespace /uas1 with the default node name mavros adds an unwanted /mavros.
until ros2 run mavros mavros_node --ros-args -r __ns:=/ -r __node:=uas1 --params-file /home/uas/docker/mavros_sim_time.yaml -p use_sim_time:=true -p fcu_url:=udp://:14540@127.0.0.1:14580; do
  echo '[mavros] MAVROS exited, restarting in 2s...'
  sleep 2
done
