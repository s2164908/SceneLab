#!/usr/bin/env bash
# Lane C first-launch r1 (2026-10-23, lane C, an AI agent; run worktree lanec-first): where does a job's first PlayMode launch spend its
# extra ~3 s of capture wall? The canonical yard with the kinematic A02 (reproducible across launches), three fresh PlayMode launches
# in one job (--seeds 11,22,33, the capturing test only), the capture's per-part timers, and the workspace kept so its Library can be
# read (which caches the first PlayMode launch writes). Yields to the lanes queued before it (--only-earlier), queues, then the lock.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
cd /home/user/Dev/projects/SceneLab-runs/lanec-first || exit 2
OUT=var/unity-v2/lanec-first-r1
FILTER=SceneLab.V2.PlayModeTests.EpisodeTelemetryTests.Episode_AppliesTheEpisodeInputs
CS=fixtures/v2/scenes/street_yard_canonical.json; CG=fixtures/v2/goals/street_yard_canonical.json; CC=fixtures/v2/catalogues/street_yard_dev.json
A02="--stage /data/scenelab-assets/admitted/unity-starter-assets-thirdperson=Assets/SceneLabV2/Catalogue/A02 --stage-hashes /data/scenelab-assets/admitted/unity-starter-assets-thirdperson.hashes.json"
uv run --frozen python scripts/worker_yield.py --lane s3-lanec-first --only-earlier || true
echo "$(date -Is) QUEUE s3-lanec-first diag-x3 (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; rc=0
  echo "$(date -Is) START s3-lanec-first diag-x3" >> "$L/worker-usage.log"
  uv run --frozen python scripts/unity_v2_suite.py --spec "$1" --goal "$2" --catalogue "$3" --out "$4/diag-x3" --seeds 11,22,33 \
    --playmode-filter "$5" --keep-workspace --timeout-s 1800 $6 || rc=1
  echo "$(date -Is) END s3-lanec-first diag-x3 rc=$rc" >> "$L/worker-usage.log"
  exit $rc' _ "$CS" "$CG" "$CC" "$OUT" "$FILTER" "$A02"
rc=$?
echo "$(date -Is) DONE s3-lanec-first-r1 rc=$rc" >> "$L/worker-usage.log"
exit $rc
