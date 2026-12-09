#!/usr/bin/env bash
# Builds artifacts/apartment-validation-r1 from every run root (newest first: the table judges the first root whose run has the current fixture's spec hash). Run from e2-pr after all slices ended.
set -eu
R=/home/user/Dev/projects/SceneLab-runs
cd $R/e2-pr
OUT=artifacts/apartment-validation-r1
mkdir -p $OUT
ROOTS=(
  --root $R/e2-pr/var/unity-v2/val-s3e
  --root $R/e2-pr/var/unity-v2/val-d5b
  --root $R/e2-pr/var/unity-v2/val-hum6
  --root $R/e2-val/var/unity-v2/val-s3d
  --root $R/e2-val/var/unity-v2/val-s3c
  --root $R/e2-val/var/unity-v2/val-s3b
  --root $R/e2-val/var/unity-v2/val-s3a
  --root $R/e2-val/var/unity-v2/val-s2b
  --root $R/e2-val/var/unity-v2/val-s2
  --root $R/e2-val/var/unity-v2/val-s1
  --root $R/e2-valapp/var/unity-v2/val-d5
  --root $R/e2-valapp/var/unity-v2/val-hum5
  --root $R/e2-valhum/var/unity-v2/val-hum4
)
uv run --frozen python scripts/stage3_apartment_validation.py table "${ROOTS[@]}" --tau 0 --out $OUT/validation_apartment.json --appendix $OUT/set_aside_runs.md --determinism $OUT/determinism.md --results $OUT/results.md
uv run --frozen python scripts/stage3_apartment_evidence.py --table $OUT/validation_apartment.json "${ROOTS[@]}" --out $OUT/runs
uv run --frozen python scripts/stage3_apartment_clearance.py "${ROOTS[@]}" --out $OUT/blocked_clearance.json
mkdir -p $OUT/a02_hairpin
cp $R/e2-valapp/var/unity-v2/a02-hairpin/{a02_hairpin.json,a02_turns.json,summary.json,playmode.xml} $OUT/a02_hairpin/
