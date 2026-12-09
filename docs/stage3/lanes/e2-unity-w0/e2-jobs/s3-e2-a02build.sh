#!/usr/bin/env bash
# S3-B26: A02 as the humanoid's body in a build (2026-10-19, e2-hum @ws-a/a02-build 3567f59, main f9de90b): the yard canonical fixture (its humanoid) with the operator's Starter Assets staged against the hash record: import, Build, EditMode and PlayMode (the replays-identical test runs in it). About 4 minutes.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zq E2-a02-build-verification (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zq E2-a02-build-verification" >> "$L/worker-usage.log"
  cd "$RUNS/e2-hum" || exit 2
  P=/data/scenelab-assets/admitted/unity-starter-assets-thirdperson
  if [ ! -f var/unity-v2/a02build-yard/summary.json ]; then rm -rf var/unity-v2/a02build-yard; uv run --frozen python scripts/unity_v2_suite.py --playmode --spec fixtures/v2/scenes/street_yard_canonical.json --catalogue fixtures/v2/catalogues/street_yard_dev.json --stage $P=Assets/SceneLabV2/Catalogue/A02 --stage-hashes $P.hashes.json --out var/unity-v2/a02build-yard || rc=1; fi
  echo "$(date -Is) END s3-e2zq E2-a02-build-verification rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
