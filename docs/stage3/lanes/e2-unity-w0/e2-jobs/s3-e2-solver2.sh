#!/usr/bin/env bash
# The solver-iterations lever, larger sample (2026-10-18): the Jackal's solver iteration counts 150 (three more launches, five with the earlier two) and 400 (three launches), apartment (ws-b/jackal-solver, e2-jm7).
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2q E2-jackal-solver-sample (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2q E2-jackal-solver-sample" >> "$L/worker-usage.log"
  cd "$RUNS/e2-jm7" || exit 2
  for run in s150-r3:150 s150-r4:150 s150-r5:150 s400-r1:400 s400-r2:400 s400-r3:400; do
    tag=${run%%:*}-apartment; n=${run##*:}; out=var/unity-v2/$tag
    if [ ! -f "$out/summary.json" ]; then rm -rf "$out"; uv run --frozen python scripts/unity_v2_suite.py --playmode --jackal-solver $n --spec fixtures/v2/scenes/apartment_canonical.json --catalogue fixtures/v2/catalogues/apartment_dev.json --out "$out" || rc=1; fi
  done
  echo "$(date -Is) END s3-e2q E2-jackal-solver-sample rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
