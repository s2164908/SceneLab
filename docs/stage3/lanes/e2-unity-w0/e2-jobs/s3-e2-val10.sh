#!/usr/bin/env bash
# S3-B33 validation slice 10 (2026-10-21, e2-pr scratch/s3b33-pr): store_route revision 6 (the goal moves to (1.5, 4.4), out of the box squeeze) as the clean control of D4 and the seeded root on it. The revision-5 runs (val-s3e) are kept aside. About 8 min.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zO E2-validation-slice-10-store-route-r6 (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zO E2-validation-slice-10-store-route-r6" >> "$L/worker-usage.log"
  cd "$RUNS/e2-pr" || exit 2
  uv run --frozen python scripts/stage3_apartment_validation.py run --runs var-store_route,apt-d4-seeded --root var/unity-v2/val-s3f || rc=1
  echo "$(date -Is) END s3-e2zO E2-validation-slice-10-store-route-r6 rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
