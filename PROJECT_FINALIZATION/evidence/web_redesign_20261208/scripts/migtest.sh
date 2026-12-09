#!/bin/bash
# Fresh restore of the production dump into the isolated migtest-db, migrate, sync.
set -e
B=/home/amine/Project/Drone/PROJECT_FINALIZATION/backups/20261208_web_redesign
S=/home/amine/Project/Drone/Autonomous-Drone-Inspection
docker exec migtest-db psql -U residia -d postgres -qc "drop database if exists residia" -c "create database residia owner residia"
docker exec -i migtest-db pg_restore -U residia -d residia --no-owner < $B/residia.dump
RUN="docker run --rm --network migtest -e DATABASE_URL=postgresql+psycopg://residia:migtest@migtest-db:5432/residia -e SECRET_KEY=migtest-only-0123456789abcdefghijkl -e STORAGE_PATH=/app/data/uploads -v residia_uploads_data:/app/data:ro -v $S/rosbags:/simulator/rosbags:ro -v $S/data/reference_defects:/simulator/reference:ro residia-api:e2e"
$RUN alembic upgrade head 2>&1 | tail -1
time $RUN python -m app.hub.sync
