#!/bin/bash
E=/home/amine/Project/PROJECT_FINALIZATION/evidence/iss48_kept_session
S=/home/amine/Project/PROJECT_FINALIZATION/backups/20261129_phase0/secrets
docker exec residia-e2e-db-1 sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "delete from login_attempts"' >/dev/null
export DEMO_PASSWORD=$(grep ^DEMO_PASSWORD= $S/e2e.env | cut -d= -f2-)
FAULT=mavros_kill_permanent FAULT_MIN_HEIGHT=3 python3 /home/amine/Project/Autonomous-Drone-Inspection/scripts/analysis/api_mission_validation.py \
  http://127.0.0.1:8001 admin@residia.demo apartments SAADA-PREVIEW-42-B12-E03-A01 $E/flight_result.json > $E/flight.log 2>&1
echo "exit=$?" >> $E/flight.log
