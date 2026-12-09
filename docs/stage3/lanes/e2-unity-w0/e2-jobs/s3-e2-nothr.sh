#!/usr/bin/env bash
# S3-B25 doorway observation (2026-10-20, e2-diag scratch/s3b33-diag): the apartment's own store_route control with the living-room doorway's threshold lowered to 2 mm (the one-feature variant), three seeds, and the unchanged store_route control again from the same tree (does the flip repeat?). About 8 min. QUEUE ONLY IF the mesh-floor and corner-sequence grids did not reproduce the flip.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zK E2-doorway-flip-apartment-threshold-removed (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zK E2-doorway-flip-apartment-threshold-removed" >> "$L/worker-usage.log"
  cd "$RUNS/e2-diag" || exit 2
  if [ ! -f var/unity-v2/diag-store-route-nothr/summary.json ]; then rm -rf var/unity-v2/diag-store-route-nothr; uv run --frozen python scripts/unity_v2_suite.py --spec fixtures/v2/apartment_v1/variants/store_route_nothr/scene.json --catalogue catalogue/apartment_v1/catalogue.json --out var/unity-v2/diag-store-route-nothr --seeds 11,22,33 --playmode-filter SceneLab.V2.PlayModeTests.EpisodeTelemetryTests.Episode_UnityGateMirrors_ProduceAVerdictForEveryGateThatApplies --timeout-s 900 || rc=1; fi
  uv run --frozen python scripts/stage3_apartment_validation.py run --runs var-store_route --root var/unity-v2/diag-ref || rc=1
  echo "$(date -Is) END s3-e2zK E2-doorway-flip-apartment-threshold-removed rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
