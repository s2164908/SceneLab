#!/usr/bin/env bash
# S3-B26: A02 as the humanoid's body in a build, second run (2026-10-19, e2-hum @ws-a/a02-build b4999c3, main f9de90b+): the first run (a02build-yard) built and passed EditMode 50/50 but five episode tests failed on the clips' unreceived OnFootstep events; the build now adds a receiver. Two suites with the operator's Starter Assets staged against the hash record: the yard canonical fixture (a02build2-yard) and the draft apartment's humanoid variant through its 1.0 m door (a02build2-apt-humanoid, spec from e2-val). About 9 minutes.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zr E2-a02-build-verification-2 (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zr E2-a02-build-verification-2" >> "$L/worker-usage.log"
  cd "$RUNS/e2-hum" || exit 2
  P=/data/scenelab-assets/admitted/unity-starter-assets-thirdperson
  V=$RUNS/e2-val/fixtures/v2/apartment_v1/variants/humanoid
  if [ ! -f var/unity-v2/a02build2-yard/summary.json ]; then rm -rf var/unity-v2/a02build2-yard; uv run --frozen python scripts/unity_v2_suite.py --playmode --spec fixtures/v2/scenes/street_yard_canonical.json --catalogue fixtures/v2/catalogues/street_yard_dev.json --stage $P=Assets/SceneLabV2/Catalogue/A02 --stage-hashes $P.hashes.json --out var/unity-v2/a02build2-yard || rc=1; fi
  if [ ! -f var/unity-v2/a02build2-apt-humanoid/summary.json ]; then rm -rf var/unity-v2/a02build2-apt-humanoid; uv run --frozen python scripts/unity_v2_suite.py --playmode --spec $V/scene.json --catalogue catalogue/apartment_v1/catalogue.json --stage $P=Assets/SceneLabV2/Catalogue/A02 --stage-hashes $P.hashes.json --out var/unity-v2/a02build2-apt-humanoid || rc=1; fi
  echo "$(date -Is) END s3-e2zr E2-a02-build-verification-2 rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
