#!/usr/bin/env bash
# S3-B33 validation slice 3b (2026-10-19, e2-val @ws-b/apartment-validation the ramp goals at the slope height, main f9de90b): the ramp variants (15 and 20 degrees) as clean references, D10b (wheel friction 0.1 on 15 degrees), D10a (payload centre of mass 0.6 m on 20 degrees) and the D10a control (0.15 m), each Build + EditMode once and one fresh PlayMode launch per seed 11, 22, 33 (the episode and the Unity gate mirrors). About 14 minutes.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zy E2-validation-slice-3b (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zy E2-validation-slice-3b" >> "$L/worker-usage.log"
  cd "$RUNS/e2-val" || exit 2
  uv run --frozen python scripts/stage3_apartment_validation.py run --runs var-store_route,apt-d4-seeded,apt-d6-seeded,apt-d3-seeded,apt-d14-seeded --root var/unity-v2/val-s3b || rc=1
  echo "$(date -Is) END s3-e2zy E2-validation-slice-3b rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
