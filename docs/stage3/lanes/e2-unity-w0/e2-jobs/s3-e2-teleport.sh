#!/usr/bin/env bash
# The freeze lever (2026-10-18): the Jackal's chassis frozen through the pre-roll (ws-b/jackal-freeze), the apartment in five fresh launches.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2o E2-jackal-teleport (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2o E2-jackal-teleport" >> "$L/worker-usage.log"
  cd "$RUNS/e2-jm6" || exit 2
  for tag in tp-r1-apartment tp-r2-apartment tp-r3-apartment tp-r4-apartment tp-r5-apartment; do
    out=var/unity-v2/$tag
    if [ ! -f "$out/summary.json" ]; then rm -rf "$out"; uv run --frozen python scripts/unity_v2_suite.py --playmode --spec fixtures/v2/scenes/apartment_canonical.json --catalogue fixtures/v2/catalogues/apartment_dev.json --out "$out" || rc=1; fi
  done
  echo "$(date -Is) END s3-e2o E2-jackal-teleport rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
