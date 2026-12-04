#!/bin/bash
# ISS-64 validation: one apartment, stable profile, isolated stack.
# BURN=n adds n niced-0 CPU burners inside the simulator host after take-off.
E=/home/amine/Project/PROJECT_FINALIZATION/evidence/iss64_flight; T=${1:?tag}; REF=${2:-SAADA-PREVIEW-42-B12-E03-A01}
export DEMO_PASSWORD=$(grep ^DEMO_PASSWORD= /home/amine/Project/PROJECT_FINALIZATION/backups/20261129_phase0/secrets/e2e.env | cut -d= -f2-)
PIDS=()
if [ "${BURN:-0}" -gt 0 ]; then (sleep 150; for i in $(seq $BURN); do timeout 900 sh -c 'while :; do :; done' & done; wait) & PIDS+=($!); fi
python3 /home/amine/Project/Autonomous-Drone-Inspection/scripts/analysis/api_mission_validation.py http://127.0.0.1:8001 admin@residia.demo apartments $REF $E/$T.json > $E/$T.log 2>&1
echo exit=$? >> $E/$T.log
