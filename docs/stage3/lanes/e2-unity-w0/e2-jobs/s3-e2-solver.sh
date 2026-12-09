#!/usr/bin/env bash
# The plan's first fallback for the articulation Jackal's reproducibility (2026-10-18): the Jackal's solver iteration counts 4, 60 and 150 (the head uses 20) on the apartment, two fresh launches each (ws-b/jackal-solver, e2-jm7).
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2p E2-jackal-solver-trial (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2p E2-jackal-solver-trial" >> "$L/worker-usage.log"
  cd "$RUNS/e2-jm7" || exit 2
  for run in s4-r1:4 s4-r2:4 s60-r1:60 s60-r2:60 s150-r1:150 s150-r2:150; do
    tag=${run%%:*}-apartment; n=${run##*:}; out=var/unity-v2/$tag
    if [ ! -f "$out/summary.json" ]; then rm -rf "$out"; uv run --frozen python scripts/unity_v2_suite.py --playmode --jackal-solver $n --spec fixtures/v2/scenes/apartment_canonical.json --catalogue fixtures/v2/catalogues/apartment_dev.json --out "$out" || rc=1; fi
  done
  echo "$(date -Is) END s3-e2p E2-jackal-solver-trial rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
