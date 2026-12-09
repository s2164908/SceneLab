#!/usr/bin/env bash
# Lane C shader-cache r1 (2026-10-23, lane C, an AI agent; run worktree lanec-cache at a7c0165): is a shader cache built from one scene
# valid for another scene of the same family? Every launch is a job's first PlayMode launch (--seeds 11, the capturing test), workspace
# kept so the variants compiled in the job can be counted. A: yard reference unseeded, its cache extracted. B: yard D16 seeded from A's
# cache. C: apartment D6 seeded from the apartment reference's cache (first-launch r3, same template). E: the yard humanoid variant (A02
# staged) unseeded. D: the same variant seeded from A's Jackal cache (another scene and robot; byte identity against E, A02 being
# kinematic and the yard having no dynamic prop). Yields (--only-earlier), queues, then the lock.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
cd /home/user/Dev/projects/SceneLab-runs/lanec-cache || exit 2
OUT=var/unity-v2/lanec-cache-r1
FILTER=SceneLab.V2.PlayModeTests.EpisodeTelemetryTests.Episode_AppliesTheEpisodeInputs
YS=catalogue/street_yard_v1/reference/scene.json; YG=catalogue/street_yard_v1/reference/goal.json; YC=catalogue/street_yard_v1/catalogue.json
AG=catalogue/apartment_v1/reference/goal.json; AC=catalogue/apartment_v1/catalogue.json
A02="--stage /data/scenelab-assets/admitted/unity-starter-assets-thirdperson=Assets/SceneLabV2/Catalogue/A02 --stage-hashes /data/scenelab-assets/admitted/unity-starter-assets-thirdperson.hashes.json"
COMMON="--seeds 11 --playmode-filter $FILTER --keep-workspace --timeout-s 1800"
launch() {
  local name="$1"; shift
  uv run --frozen python scripts/worker_yield.py --lane s3-lanec-cache --only-earlier || true
  echo "$(date -Is) QUEUE s3-lanec-cache $name (waiting for the worker lock)" >> "$L/worker-usage.log"
  flock "$L/worker.lock" bash -c '
    L=/home/user/.local/state/scenelab; rc=0; name="$1"; shift
    echo "$(date -Is) START s3-lanec-cache $name" >> "$L/worker-usage.log"
    uv run --frozen python scripts/unity_v2_suite.py "$@" || rc=1
    echo "$(date -Is) END s3-lanec-cache $name rc=$rc" >> "$L/worker-usage.log"
    exit $rc' _ "$name" "$@"
}
seedargs() { echo "--library-seed $1/ShaderCache=ShaderCache --library-seed $1/ShaderCache.db=ShaderCache.db"; }
rc=0
launch A-yard-ref --spec $YS --goal $YG --catalogue $YC --out $OUT/A-yard-ref $COMMON || rc=1
WS=$(python3 -c "import json;print(json.load(open('$OUT/A-yard-ref/summary.json'))['workspace'])") || exit 3
mkdir -p var/seed-yard-ref && cp -a "$WS/Library/ShaderCache" var/seed-yard-ref/ShaderCache && cp -a "$WS/Library/ShaderCache.db" var/seed-yard-ref/ShaderCache.db || exit 4
launch B-yard-d16 --spec fixtures/v2/street_yard_v1/defects/yard-d16/seeded_root.json --goal $YG --catalogue $YC --out $OUT/B-yard-d16 $COMMON $(seedargs var/seed-yard-ref) || rc=1
launch C-apt-d6 --spec fixtures/v2/apartment_v1/defects/apt-d6/seeded_root.json --goal $AG --catalogue $AC --out $OUT/C-apt-d6 $COMMON $(seedargs var/seed-apt-ref) || rc=1
HV=fixtures/v2/street_yard_v1/variants/humanoid
launch E-yard-hum-unseeded --spec $HV/scene.json --goal $HV/goal.json --catalogue $YC --out $OUT/E-yard-hum-unseeded $COMMON $A02 || rc=1
launch D-yard-hum-seeded --spec $HV/scene.json --goal $HV/goal.json --catalogue $YC --out $OUT/D-yard-hum-seeded $COMMON $A02 $(seedargs var/seed-yard-ref) || rc=1
echo "$(date -Is) DONE s3-lanec-cache-r1 rc=$rc" >> "$L/worker-usage.log"
exit $rc
