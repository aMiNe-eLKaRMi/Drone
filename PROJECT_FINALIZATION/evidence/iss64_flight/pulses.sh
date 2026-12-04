#!/bin/bash
# Freeze ONLY path_follower for 0.40 s every 12 s once the mission has been
# started 60 s (isolated stack). Reproduces the campaign sortie 8 stall.
E=/home/amine/Project/PROJECT_FINALIZATION/evidence/iss64_flight
until docker exec uas_sim pgrep -f 'navigation/path_follower.py' >/dev/null 2>&1; do sleep 3; done
sleep 60
for i in $(seq 1 14); do
  docker exec uas_sim sh -c 'P=$(pgrep -f navigation/path_follower.py | head -1); [ -n "$P" ] || exit 1; kill -STOP $P; sleep 0.40; kill -CONT $P' || break
  echo "$(date +%s.%N) pulse $i" >> $E/pulses_$1.log; sleep 12
done
