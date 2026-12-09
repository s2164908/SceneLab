#!/usr/bin/env bash
# The dev apartment's PlayMode at the merged S3-B28 head (e2-apt2 @3904377), rerun (the first rerun script skipped itself: it grepped the nested editmode passed:true of the failed summary): its first launch died in the editor's build backend ("Cannot access a closed pipe") after Build and EditMode had passed (the second occurrence of that editor flake).
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zc E2-dev-apartment-rerun (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zc E2-dev-apartment-rerun" >> "$L/worker-usage.log"
  cd "$RUNS/e2-apt2" || exit 2
  out=var/unity-v2/dev-apartment-r2
  if [ -f "$out/summary.json" ] && ! python3 -c "import json,sys; sys.exit(0 if json.load(open(sys.argv[1]))[\"passed\"] else 1)" "$out/summary.json"; then mv "$out" var/unity-v2/stale-dev-apartment-r2-flake; fi
  if [ ! -f "$out/summary.json" ]; then rm -rf "$out"; uv run --frozen python scripts/unity_v2_suite.py --playmode --spec fixtures/v2/scenes/apartment_canonical.json --catalogue fixtures/v2/catalogues/apartment_dev.json --out "$out" || rc=1; fi
  echo "$(date -Is) END s3-e2zc E2-dev-apartment-rerun rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
