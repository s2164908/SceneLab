#!/usr/bin/env bash
# S3-B33 validation slice 7 (2026-10-20, e2-pr scratch/s3b33-pr 0ce0493: D8 (humanoid at 1.6x with the blend pinned, A02 staged) and its clean control again, with the suite now collecting the feet side file and injection.json (the first run, val-hum5 in e2-valapp, lacked them). About 8 min.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zF E2-validation-slice-7-d8-rerun (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zF E2-validation-slice-7-d8-rerun" >> "$L/worker-usage.log"
  cd "$RUNS/e2-pr" || exit 2
  uv run --frozen python scripts/stage3_apartment_validation.py run --runs var-humanoid,unity-d8-seeded --root var/unity-v2/val-hum6 || rc=1
  echo "$(date -Is) END s3-e2zF E2-validation-slice-7-d8-rerun rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
