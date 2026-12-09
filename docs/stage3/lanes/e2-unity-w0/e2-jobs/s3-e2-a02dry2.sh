#!/usr/bin/env bash
# A02 preparation, dry run 2 (2026-10-19, e2-a02 @1b854f6): A02TurnTests on the stand-in package again (the first pass found the non-readable-mesh bug; the stand-in controller now has explicit thresholds 0, 2, 6).
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zd E2-a02-dry-run-2 (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zd E2-a02-dry-run-2" >> "$L/worker-usage.log"
  cd "$RUNS/e2-a02" || exit 2
  D=$L/lane-notes/e2-a02-dryrun
  out=var/unity-v2/a02-dry-r2
  if [ ! -f $out/summary.json ]; then rm -rf $out; uv run --frozen python scripts/unity_v2_playmode.py --assembly SceneLab.V2.DiagnosticTests --test-filter A02TurnTests --stage $D/pkg=Assets/SceneLabV2/Catalogue/A02 --stage-hashes $D/hashes.json --out $out || rc=1; fi
  echo "$(date -Is) END s3-e2zd E2-a02-dry-run-2 rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
