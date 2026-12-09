#!/usr/bin/env bash
# S3-B33 validation slice 3c (2026-10-20, e2-val ws-b/apartment-validation a8dfe3f): store_route (fixed doorway, OB-MOVE subject) and D4 again, D16, CAL4. Jackal only, 4 runs x 3 seeds.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zA E2-validation-slice-3c (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zA E2-validation-slice-3c" >> "$L/worker-usage.log"
  cd "$RUNS/e2-val" || exit 2
  uv run --frozen python scripts/stage3_apartment_validation.py run --runs var-store_route,apt-d4-seeded,apt-d16-seeded,apt-cal4-seeded --root var/unity-v2/val-s3c || rc=1
  echo "$(date -Is) END s3-e2zA E2-validation-slice-3c rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
