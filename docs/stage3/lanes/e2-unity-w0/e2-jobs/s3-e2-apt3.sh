#!/usr/bin/env bash
# S3-B28 at the merged head (2026-10-18, e2-apt2 @3904377 = main 309d8b5 + the catalogue bake): the draft reference apartment at door 1.0 m and 1.3 m, and both dev fixtures as a regression check (their catalogues have no sidecar, so no model is placed). Build + EditMode + PlayMode each.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2z E2-apartment-reference-merged (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2z E2-apartment-reference-merged" >> "$L/worker-usage.log"
  cd "$RUNS/e2-apt2" || exit 2
  run() { tag=$1; spec=$2; cat=$3; if [ ! -f var/unity-v2/$tag/summary.json ]; then rm -rf var/unity-v2/$tag; uv run --frozen python scripts/unity_v2_suite.py --playmode --spec $spec --catalogue $cat --out var/unity-v2/$tag || rc=1; fi; }
  run apt-r2 catalogue/apartment_v1/reference/scene.json catalogue/apartment_v1/catalogue.json
  run apt-door13-r2 var/ref-door-1p3/scene.json var/ref-door-1p3/catalogue.json
  run dev-apartment-r2 fixtures/v2/scenes/apartment_canonical.json fixtures/v2/catalogues/apartment_dev.json
  run dev-yard-r2 fixtures/v2/scenes/street_yard_canonical.json fixtures/v2/catalogues/street_yard_dev.json
  echo "$(date -Is) END s3-e2z E2-apartment-reference-merged rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
