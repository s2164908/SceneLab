#!/usr/bin/env bash
# S3-B33 validation slice 8 (2026-10-20, e2-pr scratch/s3b33-pr 0ce0493): D5 again (the first run, val-d5, lacked injection.json: the collector gap) and CAL1 (door 0.40 m, new in this tree). About 8 min.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zG E2-validation-slice-8-d5-rerun-cal1 (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zG E2-validation-slice-8-d5-rerun-cal1" >> "$L/worker-usage.log"
  cd "$RUNS/e2-pr" || exit 2
  uv run --frozen python scripts/stage3_apartment_validation.py run --runs unity-d5-seeded,apt-cal1-seeded --root var/unity-v2/val-d5b || rc=1
  echo "$(date -Is) END s3-e2zG E2-validation-slice-8-d5-rerun-cal1 rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
