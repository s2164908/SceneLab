#!/usr/bin/env bash
# The headlamp apartment at the follow-up PR's final head (e2-fixes @dacae65), rerun: its first PlayMode launch died in the editor's build backend ("Cannot access a closed pipe"), after Build and EditMode had passed.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2x E2-headlamp-rerun (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2x E2-headlamp-rerun" >> "$L/worker-usage.log"
  cd "$RUNS/e2-fixes" || exit 2
  out=var/unity-v2/final-headlamp
  if [ ! -f "$out/summary.json" ]; then rm -rf "$out"; uv run --frozen python scripts/unity_v2_suite.py --playmode --spec fixtures/v2/scenes/apartment_headlamp.json --catalogue fixtures/v2/catalogues/apartment_dev.json --out "$out" || rc=1; fi
  echo "$(date -Is) END s3-e2x E2-headlamp-rerun rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
