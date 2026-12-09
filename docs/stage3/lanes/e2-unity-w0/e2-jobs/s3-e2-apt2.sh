#!/usr/bin/env bash
# The draft reference apartment on the baked catalogue (2026-10-18, S3-B28, e2-apt1 @c77a042): the committed reference (door 1.0 m) and the same layout with 1.3 m doors (the rule's value for the CC0 avatar), Build + EditMode + PlayMode each.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2y E2-apartment-reference-2 (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2y E2-apartment-reference-2" >> "$L/worker-usage.log"
  cd "$RUNS/e2-apt1" || exit 2
  if [ ! -f var/unity-v2/apt-r1/summary.json ]; then rm -rf var/unity-v2/apt-r1; uv run --frozen python scripts/unity_v2_suite.py --playmode --spec catalogue/apartment_v1/reference/scene.json --catalogue catalogue/apartment_v1/catalogue.json --out var/unity-v2/apt-r1 || rc=1; fi
  if [ ! -f var/unity-v2/apt-door13-r1/summary.json ]; then rm -rf var/unity-v2/apt-door13-r1; uv run --frozen python scripts/unity_v2_suite.py --playmode --spec var/ref-door-1p3/scene.json --catalogue var/ref-door-1p3/catalogue.json --out var/unity-v2/apt-door13-r1 || rc=1; fi
  echo "$(date -Is) END s3-e2y E2-apartment-reference-2 rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
