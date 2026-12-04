#!/bin/bash
# Ground-only Gazebo memory experiment (no PX4, no flight, no ROS). Run inside uas_sim.
# usage: gz_memory_experiment2.sh LABEL RATE WIDTH HEIGHT SUBSCRIBE(yes|rgb|depth|no) [ENV=VALUE ...]
# Spawns the x500_depth model (private copy with the requested camera profile)
# in the Saada runtime world, optionally subscribes to the RGB and depth
# streams, then reports the gz-sim server RSS growth over 180 s.
set -u
LABEL=$1; RATE=$2; WIDTH=$3; HEIGHT=$4; SUB=$5; shift 5
for kv in "$@"; do export "$kv"; done
W=custom_inspection_runtime
M=/tmp/gzmem_models_$LABEL
export GZ_SIM_RESOURCE_PATH="$M:/home/uas/PX4-Autopilot/Tools/simulation/gz/models:/home/uas/inspection/gazebo_simulation/models:/home/uas/gz_worlds:$HOME/.gz/models:/usr/share/gz/gz-sim8/models"
rm -rf "$M"; mkdir -p "$M"; cp -r /home/uas/PX4-Autopilot/Tools/simulation/gz/models/x500_depth "$M/"
python3 - "$M/x500_depth/model.sdf" "$RATE" "$WIDTH" "$HEIGHT" <<'PY'
import sys, xml.etree.ElementTree as ET
p, rate, w, h = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
t = ET.parse(p); s = t.find(".//sensor[@name='rgbd_camera']")
s.find('update_rate').text = rate
s.find('camera/image/width').text = w; s.find('camera/image/height').text = h
t.write(p, encoding='unicode')
PY
gz sim -v 2 -r -s --headless-rendering --render-engine-server ogre2 /home/uas/PX4-Autopilot/Tools/simulation/gz/worlds/$W.sdf >/tmp/gzmem_$LABEL.log 2>&1 &
pid=$!
rss(){ ps -o rss= -p $pid | awk '{print int($1/1024)}'; }
until timeout 5 gz topic -e -t /world/$W/clock -n 1 >/dev/null 2>&1; do sleep 2; kill -0 $pid 2>/dev/null || { echo "$LABEL: gz exited"; tail -5 /tmp/gzmem_$LABEL.log; exit 1; }; done
gz service -s /world/$W/create --reqtype gz.msgs.EntityFactory --reptype gz.msgs.Boolean --timeout 20000 \
  --req 'sdf_filename: "model://x500_depth", name: "x500_depth_0", pose: {position: {x: 54, y: -44, z: 0.31}}' >/dev/null 2>&1
sleep 40
s1=; s2=
if [ "$SUB" = yes ] || [ "$SUB" = rgb ]; then
  (gz topic -e -t /rgbd_camera/image > /dev/null 2>&1) & s1=$!
fi
if [ "$SUB" = yes ] || [ "$SUB" = depth ]; then
  (gz topic -e -t /rgbd_camera/depth_image > /dev/null 2>&1) & s2=$!
fi
sleep 30
hz=$(timeout 10 gz topic -e -t /rgbd_camera/image 2>/dev/null | grep -c "^width:")
DURATION=${DURATION:-180}
a=$(rss); c0=$(awk "{print \$14+\$15}" /proc/$pid/stat)
for ((t=60; t<=DURATION; t+=60)); do sleep 60; echo "SAMPLE $LABEL t=${t}s rss=$(rss)MB"; done
b=$(rss); c1=$(awk "{print \$14+\$15}" /proc/$pid/stat)
echo "RESULT $LABEL rate=$RATE ${WIDTH}x${HEIGHT} subscribe=$SUB env=[$*]: $a -> $b MB over ${DURATION} s ($(( (b-a)*60/DURATION )) MB/min); rgb_frames_10s=$hz cpu_cores=$(awk -v a=$c0 -v b=$c1 -v d=$DURATION "BEGIN{printf \"%.2f\", (b-a)/100/d}")"
kill $s1 $s2 2>/dev/null
kill $pid; wait $pid 2>/dev/null
rm -rf "$M"
