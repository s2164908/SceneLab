#!/usr/bin/env bash
# A02 preparation at the PR's merged head (2026-10-19, e2-a02-run @91fb732 = main d00ea12 + the A02 test and the staging option): the A02 dry run on the stand-in package once more and the A03 regression, so that the evidence is at the project bytes the PR carries.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2ze E2-a02-merged-head (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2ze E2-a02-merged-head" >> "$L/worker-usage.log"
  cd "$RUNS/e2-a02-run" || exit 2
  D=$L/lane-notes/e2-a02-dryrun
  if [ ! -f var/unity-v2/a02-dry-r3/summary.json ]; then rm -rf var/unity-v2/a02-dry-r3; uv run --frozen python scripts/unity_v2_playmode.py --assembly SceneLab.V2.DiagnosticTests --test-filter A02TurnTests --stage $D/pkg=Assets/SceneLabV2/Catalogue/A02 --stage-hashes $D/hashes.json --out var/unity-v2/a02-dry-r3 || rc=1; fi
  if [ ! -f var/unity-v2/a03-regress-r2/summary.json ]; then rm -rf var/unity-v2/a03-regress-r2; uv run --frozen python scripts/unity_v2_playmode.py --assembly SceneLab.V2.DiagnosticTests --test-filter A03TurnTests --out var/unity-v2/a03-regress-r2 || rc=1; fi
  echo "$(date -Is) END s3-e2ze E2-a02-merged-head rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
