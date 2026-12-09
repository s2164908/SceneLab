#!/usr/bin/env bash
# The follow-up PR's evidence at its final project head (2026-10-18, rerun after the NavRole test fix, e2-fixes @dacae65, ws-b/mover-fixes): the solver at 150, the hinge obstacle and the attached light fixes with their PlayMode tests.
# Five fresh launches of the apartment (the plan's burn-in count, tau at 150), the headlamp apartment once (the attached-light test has something to check) and the yard once (the gate's hinge).
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2v E2-solver150-final-evidence (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2v E2-solver150-final-evidence" >> "$L/worker-usage.log"
  cd "$RUNS/e2-fixes" || exit 2
  for fx in final-r1-apartment:apartment_canonical:apartment_dev final-headlamp:apartment_headlamp:apartment_dev final-r2-apartment:apartment_canonical:apartment_dev final-r3-apartment:apartment_canonical:apartment_dev final-r4-apartment:apartment_canonical:apartment_dev final-r5-apartment:apartment_canonical:apartment_dev final-yard:street_yard_canonical:street_yard_dev; do
    IFS=: read -r tag scene cat <<< "$fx"
    out=var/unity-v2/$tag
    if [ ! -f "$out/summary.json" ]; then rm -rf "$out"; uv run --frozen python scripts/unity_v2_suite.py --playmode --spec fixtures/v2/scenes/$scene.json --catalogue fixtures/v2/catalogues/$cat.json --out "$out" || rc=1; fi
  done
  echo "$(date -Is) END s3-e2v E2-solver150-final-evidence rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
