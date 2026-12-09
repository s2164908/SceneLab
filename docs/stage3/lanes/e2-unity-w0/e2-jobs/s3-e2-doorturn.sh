#!/usr/bin/env bash
# S3-B25 / S3-B33 diagnostic (2026-10-20, e2-pr scratch/s3b33-pr): the Jackal rotating in place just past a doorway threshold, the grid of JackalDoorwayTurnTests (thresholds 0, 1.5, 3, 5 cm x corners 0.1, 0.2, 0.4, 0.8 m past the far edge), THREE fresh launches. About 4 min each.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zI E2-jackal-doorway-turn-diagnostic (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zI E2-jackal-doorway-turn-diagnostic" >> "$L/worker-usage.log"
  cd "$RUNS/e2-pr" || exit 2
  for n in 1 2 3; do
    if [ ! -f var/unity-v2/jackal-doorway-turn-L$n/summary.json ]; then rm -rf var/unity-v2/jackal-doorway-turn-L$n; uv run --frozen python scripts/unity_v2_playmode.py --assembly SceneLab.V2.DiagnosticTests --test-filter JackalDoorwayTurnTests --out var/unity-v2/jackal-doorway-turn-L$n || rc=1; fi
  done
  echo "$(date -Is) END s3-e2zI E2-jackal-doorway-turn-diagnostic rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
