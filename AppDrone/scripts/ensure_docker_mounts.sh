#!/bin/bash
# After a WSL/Windows restart, Docker Desktop can start containers before the
# WSL distribution's folders are available: bind mounts then appear empty
# (executor secret, rosbags, scripts) and AppDrone reports "exécuteur hors
# ligne" (observed 28 Nov). Recreate only the affected services, only when a
# mount is actually empty. Never touches volumes or data.
set -u
cd "$(dirname "$0")/.." || exit 1
# ISS-67 (3 Dec): Docker Desktop came up after the former 5 min wait; the unit
# failed for good while the API ran with empty mounts. Exit 1 here is now
# retried by systemd (Restart=on-failure) until Docker Desktop is available.
for i in $(seq 1 60); do docker info >/dev/null 2>&1 && break; sleep 5; done
docker info >/dev/null 2>&1 || { echo "docker unavailable"; exit 1; }
# 29 Nov: after a Windows shutdown the containers stayed exited (137) and the
# former "--no-deps" repair restarted api without its database. Bring the
# whole default-profile stack up first; "up -d" does not recreate running,
# unchanged containers, so this step is idempotent. The optional
# container-executor profile is never started here.
docker compose up -d db api web simulator-files 2>&1 | tail -4
for i in $(seq 1 30); do docker inspect -f '{{.State.Running}}' residia-api-1 2>/dev/null | grep -q true && break; sleep 5; done
# Simulator container (other Compose project): start it if it exists and is stopped.
if docker inspect uas_sim >/dev/null 2>&1 && ! docker inspect -f '{{.State.Running}}' uas_sim | grep -q true; then
  echo "starting uas_sim"; docker start uas_sim >/dev/null
fi
ok=1
docker exec residia-api-1 test -s /run/secrets/simulator_executor.secret 2>/dev/null || ok=0
[ "$(docker exec residia-api-1 sh -c 'ls /simulator/rosbags 2>/dev/null | wc -l' 2>/dev/null || echo 0)" -gt 0 ] || ok=0
[ "$(docker exec residia-api-1 sh -c 'ls /simulator/datasum 2>/dev/null | wc -l' 2>/dev/null || echo 0)" -gt 0 ] || ok=0
[ "$(docker exec uas_source_files sh -c 'ls /home/uas/scripts 2>/dev/null | wc -l' 2>/dev/null || echo 0)" -gt 0 ] || ok=0
if [ "$ok" = 1 ]; then
  echo "mounts ok"
else
  echo "empty bind mounts detected; recreating api and simulator-files"
  docker compose up -d --no-deps --force-recreate api simulator-files
fi
# ISS-75 (4 Dec): uas_sim inherits its mounts from uas_source_files
# (volumes_from). When it starts first, its mounts stay empty even after the
# source container is healthy. Restart it only when its mounts are empty AND
# no PX4/Gazebo/ROS process runs in it (never during a mission).
if docker inspect -f '{{.State.Running}}' uas_sim 2>/dev/null | grep -q true; then
  sim_files=$(docker exec uas_sim sh -c 'ls /home/uas/scripts 2>/dev/null | wc -l' 2>/dev/null || echo 0)
  if [ "${sim_files:-0}" -eq 0 ]; then
    if docker exec uas_sim sh -c 'pgrep -f "px4|gz sim|ros2" >/dev/null' 2>/dev/null; then
      echo "uas_sim mounts empty but simulation processes are running: not restarted"
    else
      echo "uas_sim mounts empty; restarting the idle simulator container"
      docker restart uas_sim >/dev/null
    fi
  fi
fi
# Final state, for the journal.
for c in residia-db-1 residia-api-1 residia-web-1 uas_source_files uas_sim; do
  printf '%s %s\n' "$c" "$(docker inspect -f '{{.State.Status}}' "$c" 2>/dev/null || echo absent)"
done
