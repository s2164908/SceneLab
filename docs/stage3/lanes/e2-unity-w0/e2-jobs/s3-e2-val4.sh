#!/usr/bin/env bash
# S3-B33 validation slice 4 (2026-10-20, e2-valapp scratch/val-appendix = the validation line + main with the A02 build (647e466) + D8/D5 hooks): D8 (humanoid at 1.6x with the blend pinned, A02 staged) with its clean control (var-humanoid, run again so that it writes the feet side file), then the A02 hand-reach diagnostic on a 180 degree hairpin (D7's premise). About 8 + 3 min.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zB E2-validation-slice-4-d8-hairpin (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zB E2-validation-slice-4-d8-hairpin" >> "$L/worker-usage.log"
  P=/data/scenelab-assets/admitted/unity-starter-assets-thirdperson
  cd "$RUNS/e2-valapp" || exit 2
  uv run --frozen python scripts/stage3_apartment_validation.py run --runs var-humanoid,unity-d8-seeded --root var/unity-v2/val-hum5 || rc=1
  if [ ! -f var/unity-v2/a02-hairpin/summary.json ]; then rm -rf var/unity-v2/a02-hairpin; uv run --frozen python scripts/unity_v2_playmode.py --assembly SceneLab.V2.DiagnosticTests --test-filter A02TurnTests --stage $P=Assets/SceneLabV2/Catalogue/A02 --stage-hashes $P.hashes.json --out var/unity-v2/a02-hairpin || rc=1; fi
  echo "$(date -Is) END s3-e2zB E2-validation-slice-4-d8-hairpin rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
