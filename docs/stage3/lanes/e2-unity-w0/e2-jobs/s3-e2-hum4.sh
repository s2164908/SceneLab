#!/usr/bin/env bash
# S3-B26 and S3-B33: the humanoid with the step offset at 0.20 m (the manager approved, 2026-10-20, after 0.25 m left the probe at 2.12 m on the 3 cm threshold under a 2.10 m lintel), 2026-10-20, e2-hum @ws-a/a02-build the head with the 0.20 m step offset (main #82 merged), e2-valhum = scratch merge its scratch merge. ONE short job: (a) the yard canonical fixture with A02 staged: all 19 PlayMode tests (the doorway test now asserts no controller contact, the new 3 cm threshold and 5 cm curb climb test, the replays), (b) A02's radius and foot-skating runs (r_h must stay 0.4004 m, the straight-walk ratio 8.5 percent), (c) the humanoid validation runs again: the clean humanoid on the draft apartment (must be clean on 3 seeds) and D9. About 12 minutes.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zz E2-humanoid-step-offset-020 (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zz E2-humanoid-step-offset-020" >> "$L/worker-usage.log"
  P=/data/scenelab-assets/admitted/unity-starter-assets-thirdperson
  cd "$RUNS/e2-hum" || exit 2
  if [ ! -f var/unity-v2/a02build6-yard/summary.json ]; then rm -rf var/unity-v2/a02build6-yard; uv run --frozen python scripts/unity_v2_suite.py --playmode --spec fixtures/v2/scenes/street_yard_canonical.json --catalogue fixtures/v2/catalogues/street_yard_dev.json --stage $P=Assets/SceneLabV2/Catalogue/A02 --stage-hashes $P.hashes.json --out var/unity-v2/a02build6-yard || rc=1; fi
  if [ ! -f var/unity-v2/a02-t9-after-020/summary.json ]; then rm -rf var/unity-v2/a02-t9-after-020; uv run --frozen python scripts/unity_v2_playmode.py --assembly SceneLab.V2.DiagnosticTests --test-filter A02TurnTests --stage $P=Assets/SceneLabV2/Catalogue/A02 --stage-hashes $P.hashes.json --out var/unity-v2/a02-t9-after-020 || rc=1; fi
  cd "$RUNS/e2-valhum" || exit 2
  uv run --frozen python scripts/stage3_apartment_validation.py run --runs var-humanoid,apt-d9-seeded --root var/unity-v2/val-hum4 || rc=1
  echo "$(date -Is) END s3-e2zz E2-humanoid-step-offset-020 rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
