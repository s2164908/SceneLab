#!/usr/bin/env bash
# S3-B41: the DEC-9 clean re-run (DEC-29) on tag v0.1.0-research-prototype, under the worker lock.
# Resumable: rerunning this script skips the ledger's finished slots.
set -u
L=/home/user/.local/state/scenelab
RUN=/home/user/Dev/projects/SceneLab-runs/dec9-v0.1.0
OUT=artifacts/engineering-v1-ab-dec9-r1
cd "$RUN" || exit 2
mkdir -p "$OUT"
echo "$(date -Is) wrapper start (waiting for worker lock)"
echo "$(date -Is) START s3-carryover dec9-rerun-S3-B41" >> "$L/worker-usage.log"
flock "$L/worker.lock" uv run --frozen --env-file /home/user/Dev/projects/SceneLab/.env \
  scenelab benchmark --executor unity --live --conditions A,B \
  --cases eng-geometry-short-pipe,eng-motion-short-route --replicates 3 --budget-usd 1.0 \
  --out "$OUT" >> "$OUT/benchmark.log" 2>&1
rc=$?
echo "$(date -Is) END s3-carryover dec9-rerun-S3-B41 rc=$rc" >> "$L/worker-usage.log"
echo "$(date -Is) wrapper end rc=$rc"
exit $rc
