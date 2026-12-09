#!/usr/bin/env bash
# The real A02 measurement (2026-10-19, e2-a02m @ws-a/a02-measurement the commit after it (animation event receiver)): the Unity Starter Assets third-person package the operator admitted (Tier 2, outside git), staged into the template project's Assets/SceneLabV2/Catalogue/A02 for the run with its hash record checked; the A02TurnTests measure the walk clip on straight, 45 and 90 degree routes. One launch of about 3 minutes.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zk E2-a02-real-measurement (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zk E2-a02-real-measurement" >> "$L/worker-usage.log"
  cd "$RUNS/e2-a02m" || exit 2
  P=/data/scenelab-assets/admitted/unity-starter-assets-thirdperson
  if [ ! -f var/unity-v2/a02-turns-002/summary.json ]; then rm -rf var/unity-v2/a02-turns-002; uv run --frozen python scripts/unity_v2_playmode.py --assembly SceneLab.V2.DiagnosticTests --test-filter A02TurnTests --stage $P=Assets/SceneLabV2/Catalogue/A02 --stage-hashes $P.hashes.json --out var/unity-v2/a02-turns-002 || rc=1; fi
  echo "$(date -Is) END s3-e2zk E2-a02-real-measurement rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
