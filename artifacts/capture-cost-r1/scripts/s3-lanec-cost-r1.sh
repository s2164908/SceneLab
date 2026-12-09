#!/usr/bin/env bash
# Lane C capture-cost r1 (2026-10-22, lane C, an AI agent): does skipping the linear re-upload for beauty-only shots save
# capture wall, and are the beauty_a PNGs unchanged? Before = 6915abe (run worktree lanec-beauty, the beauty stream as merged
# in the train), after = 241aad2 (run worktree lanec-cost). Per reference (apartment, yard): before and after back to back,
# each three fresh PlayMode launches (--seeds 11,22,33, nominal episodes, the capturing test Episode_AppliesTheEpisodeInputs
# only), then the after commit's full PlayMode assembly as in r1 (--playmode). Yields to the lanes queued before each launch
# (worker_yield.py --only-earlier), queues, then takes the worker lock. A build that fails with Unity's "closed pipe" error is
# repeated once, unchanged.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
RUNS=/home/user/Dev/projects/SceneLab-runs
OLD=$RUNS/lanec-beauty; NEW=$RUNS/lanec-cost
OUT=var/unity-v2/lanec-cost-r1
FILTER=SceneLab.V2.PlayModeTests.EpisodeTelemetryTests.Episode_AppliesTheEpisodeInputs
AS=catalogue/apartment_v1/reference/scene.json; AG=catalogue/apartment_v1/reference/goal.json; AC=catalogue/apartment_v1/catalogue.json
YS=catalogue/street_yard_v1/reference/scene.json; YG=catalogue/street_yard_v1/reference/goal.json; YC=catalogue/street_yard_v1/catalogue.json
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
built() { python3 -c "import json,sys; sys.exit(0 if json.load(open('$1/$OUT/$2/summary.json')).get('build_success') else 1)" 2>/dev/null; }
run() {
  local tree="$1" name="$2"; shift 2
  launch "$tree" "$name" "$@" || rc=1
  if ! built "$tree" "$name" && grep -rqs "closed pipe" "$tree/$OUT/$name"; then
    echo "$(date -Is) NOTE s3-lanec-cost $name: build system closed pipe, repeating unchanged as $name-repeat" >> "$L/worker-usage.log"
    launch "$tree" "$name-repeat" "$@" || rc=1
  fi
}
X3="--seeds 11,22,33 --playmode-filter $FILTER"
run "$OLD" apt-before-x3  --spec $AS --goal $AG --catalogue $AC $X3
run "$NEW" apt-after-x3   --spec $AS --goal $AG --catalogue $AC $X3
run "$NEW" apt-after-full --spec $AS --goal $AG --catalogue $AC --playmode
run "$OLD" yard-before-x3  --spec $YS --goal $YG --catalogue $YC $X3
run "$NEW" yard-after-x3   --spec $YS --goal $YG --catalogue $YC $X3
run "$NEW" yard-after-full --spec $YS --goal $YG --catalogue $YC --playmode
echo "$(date -Is) DONE s3-lanec-cost rc=$rc" >> "$L/worker-usage.log"
exit $rc
