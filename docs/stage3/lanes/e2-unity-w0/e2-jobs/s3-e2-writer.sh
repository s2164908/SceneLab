#!/usr/bin/env bash
# S3-B33 follow-up: the toe-column writer (HumanoidTelemetry.Fill) on real Unity (2026-10-20, e2-writer ws-a/toe-writer 243cbd5 = main 3dc7beb + the writer): the yard suite with A02 staged (Build, EditMode, PlayMode incl. Episode_ToeColumns_AreFilledExactlyForAHumanoidWithToeBones), then the same suite on the placeholder (no A02) so that the cells are shown empty there. About 5 min each.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zD E2-toe-writer-yard-suite (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zD E2-toe-writer-yard-suite" >> "$L/worker-usage.log"
  P=/data/scenelab-assets/admitted/unity-starter-assets-thirdperson
  cd "$RUNS/e2-writer" || exit 2
  if [ ! -f var/unity-v2/writer-yard-a02/summary.json ]; then rm -rf var/unity-v2/writer-yard-a02; uv run --frozen python scripts/unity_v2_suite.py --playmode --spec fixtures/v2/scenes/street_yard_canonical.json --catalogue fixtures/v2/catalogues/street_yard_dev.json --stage $P=Assets/SceneLabV2/Catalogue/A02 --stage-hashes $P.hashes.json --out var/unity-v2/writer-yard-a02 || rc=1; fi
  if [ ! -f var/unity-v2/writer-yard-placeholder/summary.json ]; then rm -rf var/unity-v2/writer-yard-placeholder; uv run --frozen python scripts/unity_v2_suite.py --playmode --spec fixtures/v2/scenes/street_yard_canonical.json --catalogue fixtures/v2/catalogues/street_yard_dev.json --out var/unity-v2/writer-yard-placeholder || rc=1; fi
  echo "$(date -Is) END s3-e2zD E2-toe-writer-yard-suite rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
