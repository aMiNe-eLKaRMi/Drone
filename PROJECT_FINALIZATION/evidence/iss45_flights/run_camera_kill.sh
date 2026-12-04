#!/bin/bash
cd /home/amine/Project/AppDrone/frontend
export DEMO_PASSWORD=$(grep ^DEMO_PASSWORD= /home/amine/Project/PROJECT_FINALIZATION/backups/20261129_phase0/secrets/e2e.env | cut -d= -f2-)
FAULT=camera_kill FAULT_EVIDENCE_DIR=/home/amine/Project/PROJECT_FINALIZATION/evidence/iss45_flights npx playwright test e2e/saada-failure-injection.spec.ts --reporter=line > /home/amine/Project/PROJECT_FINALIZATION/evidence/iss45_flights/camera_kill.log 2>&1
echo exit=$? >> /home/amine/Project/PROJECT_FINALIZATION/evidence/iss45_flights/camera_kill.log
