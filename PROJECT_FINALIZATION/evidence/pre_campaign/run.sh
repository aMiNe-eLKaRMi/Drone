#!/bin/bash
export DEMO_PASSWORD=$(grep ^DEMO_PASSWORD= /home/amine/Project/PROJECT_FINALIZATION/backups/20261129_phase0/secrets/e2e.env | cut -d= -f2-)
python3 /home/amine/Project/Autonomous-Drone-Inspection/scripts/analysis/api_mission_validation.py http://127.0.0.1:8001 admin@residia.demo apartments SAADA-PREVIEW-42-B12-E03-A01 /home/amine/Project/PROJECT_FINALIZATION/evidence/pre_campaign/result.json > /home/amine/Project/PROJECT_FINALIZATION/evidence/pre_campaign/flight.log 2>&1
echo exit=$? >> /home/amine/Project/PROJECT_FINALIZATION/evidence/pre_campaign/flight.log
