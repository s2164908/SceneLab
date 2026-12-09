#!/usr/bin/env bash
# S3-B28 slice 2 evidence (2026-10-19, e2-gates @d02613a, ws-b/apartment-gates): the builder's static gates on the built bodies. Build + EditMode only (no PlayMode), seven launches of about 85 s: the draft reference apartment at door 1.0 m and 1.3 m, both dev fixtures, and three seeded defect specs (chair lifted, robot spawn moved, door narrowed).
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zf E2-static-gates-evidence (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zf E2-static-gates-evidence" >> "$L/worker-usage.log"
  cd "$RUNS/e2-gates" || exit 2
  run() { tag=$1; spec=$2; cat=$3; if [ ! -f var/unity-v2/$tag/summary.json ]; then rm -rf var/unity-v2/$tag; uv run --frozen python scripts/unity_v2_suite.py --spec $spec --catalogue $cat --out var/unity-v2/$tag || rc=1; fi; }
  run gates-ref-1p0 catalogue/apartment_v1/reference/scene.json catalogue/apartment_v1/catalogue.json
  run gates-ref-1p3 var/ref-door-1p3/scene.json var/ref-door-1p3/catalogue.json
  run gates-dev-apartment fixtures/v2/scenes/apartment_canonical.json fixtures/v2/catalogues/apartment_dev.json
  run gates-dev-yard fixtures/v2/scenes/street_yard_canonical.json fixtures/v2/catalogues/street_yard_dev.json
  run gates-seed-cal2 fixtures/v2/defects/dev-cal2-apartment/seeded_root.json fixtures/v2/catalogues/apartment_dev.json
  run gates-seed-cal3 fixtures/v2/defects/dev-cal3-apartment/seeded_root.json fixtures/v2/catalogues/apartment_dev.json
  run gates-seed-d15 fixtures/v2/defects/dev-d15-apartment/seeded_root.json fixtures/v2/catalogues/apartment_dev.json
  echo "$(date -Is) END s3-e2zf E2-static-gates-evidence rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
