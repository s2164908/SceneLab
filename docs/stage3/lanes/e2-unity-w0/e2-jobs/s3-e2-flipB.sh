#!/usr/bin/env bash
# S3-B25 doorway observation (2026-10-20, e2-diag scratch/s3b33-diag 3bb3775): the apartment's own store_route control (UNCHANGED, "c") and the same scene with only the living-room doorway's threshold lowered to 2 mm ("v"), each run = Build, EditMode and three fresh PlayMode launches (seeds 11, 22, 33); this job runs: flip-v2:store_route_nothr flip-c3:store_route flip-v3:store_route_nothr. The manager asked for at least 3 repeats of the unchanged control per seed with the first-step state recorded. About 10 min.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zN E2-doorway-flip-repeat-s3-e2-flipB (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zN E2-doorway-flip-repeat-s3-e2-flipB" >> "$L/worker-usage.log"
  cd "$RUNS/e2-diag" || exit 2
  run() { # label variant dir
    if [ ! -f var/unity-v2/$1/summary.json ]; then rm -rf var/unity-v2/$1; uv run --frozen python scripts/unity_v2_suite.py --spec fixtures/v2/apartment_v1/variants/$2/scene.json --catalogue catalogue/apartment_v1/catalogue.json --out var/unity-v2/$1 --seeds 11,22,33 --playmode-filter SceneLab.V2.PlayModeTests.EpisodeTelemetryTests.Episode_UnityGateMirrors_ProduceAVerdictForEveryGateThatApplies --timeout-s 900 || rc=1; fi
  }
  run flip-v2 store_route_nothr
  run flip-c3 store_route
  run flip-v3 store_route_nothr
  echo "$(date -Is) END s3-e2zN E2-doorway-flip-repeat-s3-e2-flipB rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
