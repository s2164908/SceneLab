#!/usr/bin/env bash
# The catalogue bake's editor half (2026-10-18, S3-B28): import settings and probe for the A05 and A10 to A13 models (e2-bake1 @063ee67).
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2r E2-catalogue-bake (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2r E2-catalogue-bake" >> "$L/worker-usage.log"
  cd "$RUNS/e2-bake1" || exit 2
  out=var/unity-v2/catalogue-bake-r1
  if [ ! -f "$out/summary.json" ]; then rm -rf "$out"; uv run --frozen python scripts/unity_v2_catalogue_bake.py --out "$out" || rc=1; fi
  echo "$(date -Is) END s3-e2r E2-catalogue-bake rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
