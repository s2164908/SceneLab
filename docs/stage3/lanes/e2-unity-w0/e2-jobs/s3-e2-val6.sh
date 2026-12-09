#!/usr/bin/env bash
# S3-B33 validation slice 6 (2026-10-20, e2-val ws-b/apartment-validation, the commit of this run is in its summary): store_route revision 4 (the reference's 0.8 m/s, the door closing at 1 to 2 s) as the clean control of D4 and D4's seeded root on it. The third revision's runs (val-s3c) are kept aside. About 8 min.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zE E2-validation-slice-6-store-route-r4 (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zE E2-validation-slice-6-store-route-r4" >> "$L/worker-usage.log"
  cd "$RUNS/e2-val" || exit 2
  uv run --frozen python scripts/stage3_apartment_validation.py run --runs var-store_route,apt-d4-seeded --root var/unity-v2/val-s3d || rc=1
  echo "$(date -Is) END s3-e2zE E2-validation-slice-6-store-route-r4 rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
