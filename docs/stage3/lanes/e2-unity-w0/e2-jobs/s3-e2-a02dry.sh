#!/usr/bin/env bash
# A02 preparation, dry run (2026-10-18, e2-a02 @ws-a/a02-measure): A02TurnTests on a stand-in package laid out like Starter Assets (A03's FBX renamed Armature_Mesh.fbx, no .meta, a generated "Idle Walk Run Blend" controller with Speed thresholds 0, 2, 6), staged with a hash record, and A03TurnTests unchanged as a regression of the refactor.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zb E2-a02-dry-run (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zb E2-a02-dry-run" >> "$L/worker-usage.log"
  cd "$RUNS/e2-a02" || exit 2
  D=$L/lane-notes/e2-a02-dryrun
  if [ ! -f var/unity-v2/a02-dry-r1/summary.json ]; then rm -rf var/unity-v2/a02-dry-r1; uv run --frozen python scripts/unity_v2_playmode.py --assembly SceneLab.V2.DiagnosticTests --test-filter A02TurnTests --stage $D/pkg=Assets/SceneLabV2/Catalogue/A02 --stage-hashes $D/hashes.json --out var/unity-v2/a02-dry-r1 || rc=1; fi
  if [ ! -f var/unity-v2/a03-regress-r1/summary.json ]; then rm -rf var/unity-v2/a03-regress-r1; uv run --frozen python scripts/unity_v2_playmode.py --assembly SceneLab.V2.DiagnosticTests --test-filter A03TurnTests --out var/unity-v2/a03-regress-r1 || rc=1; fi
  echo "$(date -Is) END s3-e2zb E2-a02-dry-run rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
