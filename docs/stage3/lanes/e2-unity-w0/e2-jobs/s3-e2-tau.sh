#!/usr/bin/env bash
# The Jackal's tau sample (2026-10-18): four more fresh launches of the Jackal head's bytes (b77c409; project bytes = 24d5fa8's) on the apartment, default settings, so that with jackal-r4 there are five (the plan's burn-in count).
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2m E2-jackal-tau-sample (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2m E2-jackal-tau-sample" >> "$L/worker-usage.log"
  cd "$RUNS/e2-jm5" || exit 2
  for tag in tau-r1-apartment tau-r2-apartment tau-r3-apartment tau-r4-apartment; do
    out=var/unity-v2/$tag
    if [ ! -f "$out/summary.json" ]; then rm -rf "$out"; uv run --frozen python scripts/unity_v2_suite.py --playmode --spec fixtures/v2/scenes/apartment_canonical.json --catalogue fixtures/v2/catalogues/apartment_dev.json --out "$out" || rc=1; fi
  done
  echo "$(date -Is) END s3-e2m E2-jackal-tau-sample rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
