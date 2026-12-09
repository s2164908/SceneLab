#!/usr/bin/env bash
# Lane C shader-cache store r1 (2026-10-23, lane C, an AI agent; run worktree lanec-store at b558636): the store's own path on real Unity,
# --shader-cache auto (the default) with the real store /data/scenelab-assets/shader-cache. S1: the apartment reference, its key empty, so it
# compiles and publishes its cache when it passes. S2: apartment D4 (another scene, the same key: template, catalogue, Unity, API), seeded
# from the store before its first launch. One first launch each (--seeds 11, the capturing test), workspaces kept to count what each job
# compiled. Yields (--only-earlier), queues, then the lock.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
cd /home/user/Dev/projects/SceneLab-runs/lanec-store || exit 2
OUT=var/unity-v2/lanec-store-r1
FILTER=SceneLab.V2.PlayModeTests.EpisodeTelemetryTests.Episode_AppliesTheEpisodeInputs
AG=catalogue/apartment_v1/reference/goal.json; AC=catalogue/apartment_v1/catalogue.json
COMMON="--seeds 11 --playmode-filter $FILTER --keep-workspace --timeout-s 1800 --shader-cache auto"
launch() {
  local name="$1"; shift
  uv run --frozen python scripts/worker_yield.py --lane s3-lanec-store --only-earlier || true
  echo "$(date -Is) QUEUE s3-lanec-store $name (waiting for the worker lock)" >> "$L/worker-usage.log"
  flock "$L/worker.lock" bash -c '
    L=/home/user/.local/state/scenelab; rc=0; name="$1"; shift
    echo "$(date -Is) START s3-lanec-store $name" >> "$L/worker-usage.log"
    uv run --frozen python scripts/unity_v2_suite.py "$@" || rc=1
    echo "$(date -Is) END s3-lanec-store $name rc=$rc" >> "$L/worker-usage.log"
    exit $rc' _ "$name" "$@"
}
rc=0
launch S1-apt-ref --spec catalogue/apartment_v1/reference/scene.json --goal $AG --catalogue $AC --out $OUT/S1-apt-ref $COMMON || rc=1
launch S2-apt-d4 --spec fixtures/v2/apartment_v1/defects/apt-d4/seeded_root.json --goal $AG --catalogue $AC --out $OUT/S2-apt-d4 $COMMON || rc=1
echo "$(date -Is) DONE s3-lanec-store-r1 rc=$rc" >> "$L/worker-usage.log"
exit $rc
