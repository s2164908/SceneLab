#!/usr/bin/env bash
# S3-B26 and S3-B33: A02 as the humanoid's body, fourth run (2026-10-19, e2-hum @ws-a/a02-build 258e225; e2-valhum is the scratch merge b9fc9c3). The third run (a02build3-yard) still failed Episode_ReplaysAreIdentical (pose columns differ by up to 4 mm between runs of a session, already at the first row): an episode now starts every robot's Animator from the clips' first frame. (a) the yard canonical fixture with A02 staged (a02build4-yard, all 17 PlayMode tests), (b) the clean humanoid on the draft apartment with the PLACEHOLDER rig, one seed, to tell whether the clean humanoid's contact with the doorway lintel (wall:1) in the A02 run (11 steps, speed dip) is the scene or the body, (c) the humanoid validation runs again at this head: clean humanoid and D9, 3 fresh launches each. About 13 minutes.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zv E2-humanoid-a02-runs-2 (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zv E2-humanoid-a02-runs-2" >> "$L/worker-usage.log"
  P=/data/scenelab-assets/admitted/unity-starter-assets-thirdperson
  cd "$RUNS/e2-hum" || exit 2
  if [ ! -f var/unity-v2/a02build4-yard/summary.json ]; then rm -rf var/unity-v2/a02build4-yard; uv run --frozen python scripts/unity_v2_suite.py --playmode --spec fixtures/v2/scenes/street_yard_canonical.json --catalogue fixtures/v2/catalogues/street_yard_dev.json --stage $P=Assets/SceneLabV2/Catalogue/A02 --stage-hashes $P.hashes.json --out var/unity-v2/a02build4-yard || rc=1; fi
  cd "$RUNS/e2-valhum" || exit 2
  if [ ! -f var/unity-v2/hum-placeholder/summary.json ]; then rm -rf var/unity-v2/hum-placeholder; uv run --frozen python scripts/unity_v2_suite.py --spec fixtures/v2/apartment_v1/variants/humanoid/scene.json --catalogue catalogue/apartment_v1/catalogue.json --seeds 11 --playmode-filter SceneLab.V2.PlayModeTests.EpisodeTelemetryTests.Episode_UnityGateMirrors_ProduceAVerdictForEveryGateThatApplies --out var/unity-v2/hum-placeholder || rc=1; fi
  uv run --frozen python scripts/stage3_apartment_validation.py run --runs var-humanoid,apt-d9-seeded --root var/unity-v2/val-hum2 || rc=1
  echo "$(date -Is) END s3-e2zv E2-humanoid-a02-runs-2 rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
