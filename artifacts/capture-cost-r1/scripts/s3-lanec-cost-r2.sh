#!/usr/bin/env bash
# Lane C capture-cost r2 (2026-10-23, lane C, an AI agent): the beauty_a PNGs' identity before (6915abe, run worktree lanec-beauty)
# and after (241aad2, lanec-cost) skipping the linear re-upload, on a scene that reproduces across fresh launches: the canonical
# yard with the kinematic A02 humanoid (staged from the operator's admitted set) and no dynamic prop. r1's Jackal pairs differed in
# telemetry at every launch (the articulation's first step), so their frames could not show identity. One nominal launch each
# (--seeds 11), the capturing test only. Yields to the lanes queued before each launch (--only-earlier), queues, then the lock.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
RUNS=/home/user/Dev/projects/SceneLab-runs
OLD=$RUNS/lanec-beauty; NEW=$RUNS/lanec-cost
OUT=var/unity-v2/lanec-cost-r2
FILTER=SceneLab.V2.PlayModeTests.EpisodeTelemetryTests.Episode_AppliesTheEpisodeInputs
CS=fixtures/v2/scenes/street_yard_canonical.json; CG=fixtures/v2/goals/street_yard_canonical.json; CC=fixtures/v2/catalogues/street_yard_dev.json
A02="--stage /data/scenelab-assets/admitted/unity-starter-assets-thirdperson=Assets/SceneLabV2/Catalogue/A02 --stage-hashes /data/scenelab-assets/admitted/unity-starter-assets-thirdperson.hashes.json"
rc=0
launch() {
  local tree="$1" name="$2"; shift 2
  (cd "$NEW" && uv run --frozen python scripts/worker_yield.py --lane s3-lanec-cost --only-earlier) || true
  echo "$(date -Is) QUEUE s3-lanec-cost $name (waiting for the worker lock)" >> "$L/worker-usage.log"
  flock "$L/worker.lock" bash -c '
    L=/home/user/.local/state/scenelab; rc=0; tree="$1"; name="$2"; out="$3"; shift 3
    echo "$(date -Is) START s3-lanec-cost $name" >> "$L/worker-usage.log"
    cd "$tree" && uv run --frozen python scripts/unity_v2_suite.py "$@" --out "$out/$name" --timeout-s 1800 || rc=1
    echo "$(date -Is) END s3-lanec-cost $name rc=$rc" >> "$L/worker-usage.log"
    exit $rc' _ "$tree" "$name" "$OUT" "$@" || return 1
}
launch "$OLD" canon-before --spec $CS --goal $CG --catalogue $CC --seeds 11 --playmode-filter $FILTER $A02 || rc=1
launch "$NEW" canon-after  --spec $CS --goal $CG --catalogue $CC --seeds 11 --playmode-filter $FILTER $A02 || rc=1
echo "$(date -Is) DONE s3-lanec-cost-r2 rc=$rc" >> "$L/worker-usage.log"
exit $rc
