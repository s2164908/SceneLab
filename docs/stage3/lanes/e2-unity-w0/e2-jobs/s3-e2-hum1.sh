#!/usr/bin/env bash
# S3-B26 and S3-B33: A02 as the humanoid's body, third run (2026-10-19, e2-hum @ws-a/a02-build b8f140f; e2-valhum is the scratch merge of it with ws-b/apartment-validation df877a6). The second run (a02build2-*) passed EditMode 50/50 and PlayMode 16 of 17: only Episode_ReplaysAreIdentical failed (pose columns differ by up to 4 mm between runs of a session); the Animator now evaluates once per physics step. (a) the yard canonical fixture with the operator's Starter Assets staged (a02build3-yard: all 17 PlayMode tests incl. the replays), (b) the validation runs of the humanoid: the clean humanoid variant on the draft apartment and D9 (base offset -0.05 m), 3 fresh launches each. About 11 minutes.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zt E2-humanoid-a02-runs (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zt E2-humanoid-a02-runs" >> "$L/worker-usage.log"
  cd "$RUNS/e2-hum" || exit 2
  P=/data/scenelab-assets/admitted/unity-starter-assets-thirdperson
  if [ ! -f var/unity-v2/a02build3-yard/summary.json ]; then rm -rf var/unity-v2/a02build3-yard; uv run --frozen python scripts/unity_v2_suite.py --playmode --spec fixtures/v2/scenes/street_yard_canonical.json --catalogue fixtures/v2/catalogues/street_yard_dev.json --stage $P=Assets/SceneLabV2/Catalogue/A02 --stage-hashes $P.hashes.json --out var/unity-v2/a02build3-yard || rc=1; fi
  cd "$RUNS/e2-valhum" || exit 2
  uv run --frozen python scripts/stage3_apartment_validation.py run --runs var-humanoid,apt-d9-seeded --root var/unity-v2/val-hum1 || rc=1
  echo "$(date -Is) END s3-e2zt E2-humanoid-a02-runs rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
