#!/bin/bash
# After a WSL/Windows restart, Docker Desktop can start containers before the
# WSL distribution's folders are available: bind mounts then appear empty
# (executor secret, rosbags, scripts) and AppDrone reports "exécuteur hors
# ligne" (observed 28 Nov). Recreate only the affected services, only when a
# mount is actually empty. Never touches volumes or data.
set -u
cd "$(dirname "$0")/.." || exit 1
for i in $(seq 1 60); do docker info >/dev/null 2>&1 && break; sleep 5; done
docker info >/dev/null 2>&1 || { echo "docker unavailable"; exit 1; }
for i in $(seq 1 30); do docker inspect -f '{{.State.Running}}' residia-api-1 2>/dev/null | grep -q true && break; sleep 5; done
ok=1
docker exec residia-api-1 test -s /run/secrets/simulator_executor.secret 2>/dev/null || ok=0
[ "$(docker exec residia-api-1 sh -c 'ls /simulator/rosbags 2>/dev/null | wc -l' 2>/dev/null || echo 0)" -gt 0 ] || ok=0
[ "$(docker exec uas_source_files sh -c 'ls /home/uas/scripts 2>/dev/null | wc -l' 2>/dev/null || echo 0)" -gt 0 ] || ok=0
if [ "$ok" = 1 ]; then echo "mounts ok"; exit 0; fi
echo "empty bind mounts detected; recreating api and simulator-files"
docker compose up -d --no-deps --force-recreate api simulator-files
