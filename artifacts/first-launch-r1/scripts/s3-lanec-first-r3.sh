#!/usr/bin/env bash
# Lane C first-launch r3 (2026-10-23, lane C, an AI agent; run worktree lanec-first at e505374): the campaign-like case. The reference
# apartment (Jackal, nothing staged, so the build launch does the import), one first launch each: (a) unseeded, the workspace kept;
# (b) its Library/ShaderCache and ShaderCache.db seeded into a fresh workspace. Capture wall and the build launch's time; the Jackal's
# launch-to-launch first step makes PNG identity unmeasurable here (r2 measured it on the A02 yard). Yields (--only-earlier), queues, locks.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
cd /home/user/Dev/projects/SceneLab-runs/lanec-first || exit 2
OUT=var/unity-v2/lanec-first-r3
FILTER=SceneLab.V2.PlayModeTests.EpisodeTelemetryTests.Episode_AppliesTheEpisodeInputs
AS=catalogue/apartment_v1/reference/scene.json; AG=catalogue/apartment_v1/reference/goal.json; AC=catalogue/apartment_v1/catalogue.json
launch() {
  local name="$1"; shift
  uv run --frozen python scripts/worker_yield.py --lane s3-lanec-first --only-earlier || true
  echo "$(date -Is) QUEUE s3-lanec-first $name (waiting for the worker lock)" >> "$L/worker-usage.log"
  flock "$L/worker.lock" bash -c '
    L=/home/user/.local/state/scenelab; rc=0; name="$1"; shift
    echo "$(date -Is) START s3-lanec-first $name" >> "$L/worker-usage.log"
    uv run --frozen python scripts/unity_v2_suite.py "$@" || rc=1
    echo "$(date -Is) END s3-lanec-first $name rc=$rc" >> "$L/worker-usage.log"
    exit $rc' _ "$name" "$@"
}
rc=0
launch apt-unseeded --spec $AS --goal $AG --catalogue $AC --out $OUT/apt-unseeded --seeds 11 --playmode-filter $FILTER --keep-workspace --timeout-s 1800 || rc=1
WS=$(python3 -c "import json;print(json.load(open('$OUT/apt-unseeded/summary.json'))['workspace'])") || exit 3
mkdir -p var/seed-cache-apt && cp -a "$WS/Library/ShaderCache" var/seed-cache-apt/ShaderCache && cp -a "$WS/Library/ShaderCache.db" var/seed-cache-apt/ShaderCache.db || exit 4
launch apt-seeded --spec $AS --goal $AG --catalogue $AC --out $OUT/apt-seeded --seeds 11 --playmode-filter $FILTER --keep-workspace --timeout-s 1800 \
  --library-seed var/seed-cache-apt/ShaderCache=ShaderCache --library-seed var/seed-cache-apt/ShaderCache.db=ShaderCache.db || rc=1
echo "$(date -Is) DONE s3-lanec-first-r3 rc=$rc" >> "$L/worker-usage.log"
exit $rc
