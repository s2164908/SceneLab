#!/usr/bin/env bash
# S3-B33 validation slice 1 (2026-10-19, e2-val @ws-b/apartment-validation 120b704, main f9de90b): the clean draft reference and four seeded roots (CAL3 spawn interpenetration, CAL2 floating prop, D15 door 0.40 m, D6 cart without carving), each Build + EditMode once and one fresh PlayMode launch per seed 11, 22, 33 (the episode and the Unity gate mirrors). About 14 minutes.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zp E2-validation-slice-1 (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zp E2-validation-slice-1" >> "$L/worker-usage.log"
  cd "$RUNS/e2-val" || exit 2
  uv run --frozen python scripts/stage3_apartment_validation.py run --runs ref,apt-cal3-seeded,apt-cal2-seeded,apt-d15-seeded,apt-d6-seeded --root var/unity-v2/val-s1 || rc=1
  echo "$(date -Is) END s3-e2zp E2-validation-slice-1 rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
