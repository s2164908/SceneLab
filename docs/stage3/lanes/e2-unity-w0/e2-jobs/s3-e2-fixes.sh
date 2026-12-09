#!/usr/bin/env bash
# The follow-up fixes (2026-10-18): the hinged mover's obstacle on its leaf, the Jackal's light under its chassis, replay report (e2-fixes @754bffb, ws-b/mover-fixes). Both fixtures, EditMode and PlayMode.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2s E2-mover-fixes (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2s E2-mover-fixes" >> "$L/worker-usage.log"
  cd "$RUNS/e2-fixes" || exit 2
  for fx in apartment:apartment_canonical:apartment_dev street_yard:street_yard_canonical:street_yard_dev; do
    IFS=: read -r name scene cat <<< "$fx"
    out=var/unity-v2/fixes-r1-$name
    if [ ! -f "$out/summary.json" ]; then rm -rf "$out"; uv run --frozen python scripts/unity_v2_suite.py --playmode --spec fixtures/v2/scenes/$scene.json --catalogue fixtures/v2/catalogues/$cat.json --out "$out" || rc=1; fi
  done
  echo "$(date -Is) END s3-e2s E2-mover-fixes rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
