#!/bin/bash
# ISS-45 validation in the SENSOR profile (EKF2 navigation), isolated stack, L13+L14.
# The temporary drop-in is removed at the end whatever the result.
set -u
E=/home/amine/Project/PROJECT_FINALIZATION/evidence/iss45_flights
D=$HOME/.config/systemd/user/appdrone-executor.service.d
S=/home/amine/Project/PROJECT_FINALIZATION/backups/20261129_phase0/secrets
printf '[Service]\nEnvironment=APPDRONE_NAVIGATION_PROFILE=sensors_experimental\n' > $D/30-navigation-profile.conf
systemctl --user daemon-reload && systemctl --user restart appdrone-executor
sleep 5
docker exec residia-e2e-db-1 sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "delete from login_attempts"' >/dev/null
export DEMO_PASSWORD=$(grep ^DEMO_PASSWORD= $S/e2e.env | cut -d= -f2-)
python3 /home/amine/Project/Autonomous-Drone-Inspection/scripts/analysis/api_mission_validation.py \
  http://127.0.0.1:8001 admin@residia.demo apartments SAADA-PREVIEW-42-B12-E03-A01,SAADA-PREVIEW-42-B12-E03-A02 \
  $E/sensor_profile_result.json > $E/sensor_profile.log 2>&1
echo "exit=$?" >> $E/sensor_profile.log
mv $D/30-navigation-profile.conf $E/30-navigation-profile.conf.used
systemctl --user daemon-reload && systemctl --user restart appdrone-executor
systemctl --user show appdrone-executor -p Environment >> $E/sensor_profile.log
