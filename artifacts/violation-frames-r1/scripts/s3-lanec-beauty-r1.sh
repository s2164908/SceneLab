#!/usr/bin/env bash
# Lane C beauty-a r1 (2026-10-22, lane C, an AI agent; commit 6915abe in the detached run worktree lanec-beauty): stream A's beauty
# frames (beauty_a, violation-time frames) on real Unity: the reference apartment and the reference yard, one --playmode job each with
# its GoalSpec (the full PlayMode assembly, as the dev executor runs it; the build and EditMode run in every job). Yields to queued
# lanes queued before it (only_earlier), queues, then takes the worker lock. A build that fails with Unity's "closed pipe" build-system error is repeated once, unchanged.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
cd /home/user/Dev/projects/SceneLab-runs/lanec-beauty || exit 2
OUT=var/unity-v2/lanec-beauty-r1
AS=catalogue/apartment_v1/reference/scene.json; AG=catalogue/apartment_v1/reference/goal.json; AC=catalogue/apartment_v1/catalogue.json
YS=catalogue/street_yard_v1/reference/scene.json; YG=catalogue/street_yard_v1/reference/goal.json; YC=catalogue/street_yard_v1/catalogue.json
rc=0
launch() {
  local name="$1" spec="$2" goal="$3" cat="$4"
  # yield to the lines queued now, then queue: the soak daemon and the yard lane alternate on the lock tonight, and a job
  # that yields to every QUEUE line writes none of its own, so it would wait for ever (yield_to_queued, only_earlier)
  uv run --frozen python -c "from scenelab.ops.worker_lock import yield_to_queued; print(yield_to_queued('s3-lanec-beauty', only_earlier=True))" || true
  echo "$(date -Is) QUEUE s3-lanec-beauty $name (waiting for the worker lock)" >> "$L/worker-usage.log"
  flock "$L/worker.lock" bash -c '
    L=/home/user/.local/state/scenelab; rc=0
    echo "$(date -Is) START s3-lanec-beauty $1" >> "$L/worker-usage.log"
    uv run --frozen python scripts/unity_v2_suite.py --spec "$2" --goal "$3" --catalogue "$4" --out "$5/$1" --playmode --timeout-s 1800 || rc=1
    echo "$(date -Is) END s3-lanec-beauty $1 rc=$rc" >> "$L/worker-usage.log"
    exit $rc' _ "$name" "$spec" "$goal" "$cat" "$OUT" || return 1
}
built() { python3 -c "import json,sys; sys.exit(0 if json.load(open('$OUT/$1/summary.json')).get('build_success') else 1)" 2>/dev/null; }
run() {
  local name="$1"; shift
  launch "$name" "$@" || rc=1
  if ! built "$name" && grep -rqs "closed pipe" "$OUT/$name"; then
    echo "$(date -Is) NOTE s3-lanec-beauty $name: build system closed pipe, repeating unchanged as $name-repeat" >> "$L/worker-usage.log"
    launch "$name-repeat" "$@" || rc=1
  fi
}
run apt-ref  $AS $AG $AC
run yard-ref $YS $YG $YC
echo "$(date -Is) DONE s3-lanec-beauty rc=$rc" >> "$L/worker-usage.log"
exit $rc
