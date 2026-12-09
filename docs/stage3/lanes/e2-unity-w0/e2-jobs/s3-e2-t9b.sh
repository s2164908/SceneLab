#!/usr/bin/env bash
# S3-B26 T9 (2026-10-19, e2-t9 @ws-a/a02-t9): the foot-skating ratio (DM4a) on a straight walk, A02 (the operator's Starter Assets, staged with its hash record) and A03 (the committed CC0 fallback) as a baseline, plus the r_h tests again on both. Two PlayMode launches of about 1.5 minutes (second run: raw foot traces, A02 run clip; main #80 merged).
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zo E2-t9-foot-skating (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zo E2-t9-foot-skating" >> "$L/worker-usage.log"
  cd "$RUNS/e2-t9" || exit 2
  P=/data/scenelab-assets/admitted/unity-starter-assets-thirdperson
  if [ ! -f var/unity-v2/a02-t9-002/summary.json ]; then rm -rf var/unity-v2/a02-t9-002; uv run --frozen python scripts/unity_v2_playmode.py --assembly SceneLab.V2.DiagnosticTests --test-filter A02TurnTests --stage $P=Assets/SceneLabV2/Catalogue/A02 --stage-hashes $P.hashes.json --out var/unity-v2/a02-t9-002 || rc=1; fi
  if [ ! -f var/unity-v2/a03-t9-002/summary.json ]; then rm -rf var/unity-v2/a03-t9-002; uv run --frozen python scripts/unity_v2_playmode.py --assembly SceneLab.V2.DiagnosticTests --test-filter A03TurnTests --out var/unity-v2/a03-t9-002 || rc=1; fi
  echo "$(date -Is) END s3-e2zo E2-t9-foot-skating rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
