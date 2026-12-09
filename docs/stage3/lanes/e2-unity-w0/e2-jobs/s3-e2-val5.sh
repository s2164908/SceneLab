#!/usr/bin/env bash
# S3-B33 validation slice 5 (2026-10-20, e2-valapp scratch/val-appendix (647e466)): D5 (a chair left out of the NavMesh bake, Unity-side) with its clean control (var-chair_route, the Jackal, no A02). About 8 min.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zC E2-validation-slice-5-d5 (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zC E2-validation-slice-5-d5" >> "$L/worker-usage.log"
  cd "$RUNS/e2-valapp" || exit 2
  uv run --frozen python scripts/stage3_apartment_validation.py run --runs var-chair_route,unity-d5-seeded --root var/unity-v2/val-d5 || rc=1
  echo "$(date -Is) END s3-e2zC E2-validation-slice-5-d5 rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
