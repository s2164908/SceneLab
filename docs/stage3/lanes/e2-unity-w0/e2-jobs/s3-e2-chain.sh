#!/usr/bin/env bash
# S3-B25 doorway observation (2026-10-20, e2-diag scratch/s3b33-diag): the apartment's own doorway corner chain (JackalDoorwayTurnTests.Jackal_ApartmentDoorwayCornerChain_Grid: partition wall with a 1.0 m door, the 3 cm threshold or none, box or room-mesh floors, the NavMesh plans the corners around the jamb), THREE fresh launches. QUEUE ONLY IF the mesh-floor grid (s3-e2zJ) did not reproduce the flip. About 2 min each.
set -u
L=/home/user/.local/state/scenelab
export DISPLAY=:2
export XAUTHORITY=/home/user/.Xauthority
echo "$(date -Is) QUEUE s3-e2zL E2-jackal-doorway-corner-chain (waiting for the worker lock)" >> "$L/worker-usage.log"
flock "$L/worker.lock" bash -c '
  L=/home/user/.local/state/scenelab; RUNS=/home/user/Dev/projects/SceneLab-runs; rc=0
  echo "$(date -Is) START s3-e2zL E2-jackal-doorway-corner-chain" >> "$L/worker-usage.log"
  cd "$RUNS/e2-diag" || exit 2
  for n in 1 2 3; do
    if [ ! -f var/unity-v2/jackal-doorway-chain-L$n/summary.json ]; then rm -rf var/unity-v2/jackal-doorway-chain-L$n; uv run --frozen python scripts/unity_v2_playmode.py --assembly SceneLab.V2.DiagnosticTests --test-filter JackalDoorwayTurnTests.Jackal_ApartmentDoorwayCornerChain_Grid --out var/unity-v2/jackal-doorway-chain-L$n || rc=1; fi
  done
  echo "$(date -Is) END s3-e2zL E2-jackal-doorway-corner-chain rc=$rc" >> "$L/worker-usage.log"
  exit $rc'
