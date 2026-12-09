#!/usr/bin/env bash
# Lane C first-launch r2 (2026-10-23, lane C, an AI agent; run worktree lanec-first at e505374): does a seeded shader cache remove the first
# launch's extra capture wall? r1's first PlayMode launch compiled five shader variants at the capture's first renders (SSAO, URP Lit,
# builtin extra, ShadowProbe, Unlit; Library/ShaderCache), 3.1 s of its 3.95 s warm-up. Here the fresh workspace gets r1's Library/ShaderCache
# and ShaderCache.db (4.1 MB, kept from r1's workspace) before its first launch; the same scene (canonical yard, kinematic A02), one launch
# (--seeds 11), the capturing test. Yields to the lanes queued before it (--only-earlier), queues, then the lock.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
cd /home/user/Dev/projects/SceneLab-runs/lanec-first || exit 2
OUT=var/unity-v2/lanec-first-r2
FILTER=SceneLab.V2.PlayModeTests.EpisodeTelemetryTests.Episode_AppliesTheEpisodeInputs
CS=fixtures/v2/scenes/street_yard_canonical.json; CG=fixtures/v2/goals/street_yard_canonical.json; CC=fixtures/v2/catalogues/street_yard_dev.json
A02="--stage /data/scenelab-assets/admitted/unity-starter-assets-thirdperson=Assets/SceneLabV2/Catalogue/A02 --stage-hashes /data/scenelab-assets/admitted/unity-starter-assets-thirdperson.hashes.json"
SEED="--library-seed var/seed-cache/ShaderCache=ShaderCache --library-seed var/seed-cache/ShaderCache.db=ShaderCache.db"
uv run --frozen python scripts/worker_yield.py --lane s3-lanec-first --only-earlier || true
echo "$(date -Is) QUEUE s3-lanec-first seeded-x1 (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; rc=0
  echo "$(date -Is) START s3-lanec-first seeded-x1" >> "$L/worker-usage.log"
  uv run --frozen python scripts/unity_v2_suite.py --spec "$1" --goal "$2" --catalogue "$3" --out "$4/seeded-x1" --seeds 11 \
    --playmode-filter "$5" --keep-workspace --timeout-s 1800 $6 $7 || rc=1
  echo "$(date -Is) END s3-lanec-first seeded-x1 rc=$rc" >> "$L/worker-usage.log"
  exit $rc' _ "$CS" "$CG" "$CC" "$OUT" "$FILTER" "$A02" "$SEED"
rc=$?
echo "$(date -Is) DONE s3-lanec-first-r2 rc=$rc" >> "$L/worker-usage.log"
exit $rc
