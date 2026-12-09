#!/usr/bin/env bash
# S3-B31 evidence (2026-10-19, e2-named @ws-b/named-tests (the mirror test now reads the first-in-session episode; main 947e9eb merged) = the named EditMode tests that gate, the profile registry, the PlayMode gate mirrors; main ea89c89 merged): Build + EditMode + PlayMode on the draft reference apartment and both dev fixtures, three launches of about 3 minutes.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zm E2-named-tests-evidence (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zm E2-named-tests-evidence" >> "$L/worker-usage.log"
  cd "$RUNS/e2-named" || exit 2
  run() { tag=$1; spec=$2; cat=$3; if [ ! -f var/unity-v2/$tag/summary.json ]; then rm -rf var/unity-v2/$tag; uv run --frozen python scripts/unity_v2_suite.py --playmode --spec $spec --catalogue $cat --out var/unity-v2/$tag || rc=1; fi; }
  run named2-ref catalogue/apartment_v1/reference/scene.json catalogue/apartment_v1/catalogue.json
  run named2-dev-apartment fixtures/v2/scenes/apartment_canonical.json fixtures/v2/catalogues/apartment_dev.json
  run named2-dev-yard fixtures/v2/scenes/street_yard_canonical.json fixtures/v2/catalogues/street_yard_dev.json
  echo "$(date -Is) END s3-e2zm E2-named-tests-evidence rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
