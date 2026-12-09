#!/bin/bash
# Manager: run the full pytest suite on a commit in the frozen worktree, refusing if a previous run is active.
set -euo pipefail
H=${1:?commit}
R=/home/user/Dev/projects/SceneLab-runs/s31-mgr-suite
if systemctl --user list-units --type=service --state=active --no-legend 's31-mgr-fullsuite-*' | grep -q .; then
  echo "refusing: a manager full-suite unit is still active"; systemctl --user list-units --type=service --state=active --no-legend 's31-mgr-fullsuite-*'; exit 1
fi
git -C $R checkout -q --detach "$H"
L=/home/user/.local/state/scenelab/s31-int-fullsuite-$H.log
systemd-run --user --nice=15 --unit=s31-mgr-fullsuite-$H --working-directory=$R --setenv=PYTHONPATH=$R/src --setenv=TMPDIR=/data/scenelab-tmp/mgr /bin/bash -lc "uv run --frozen pytest tests -q -p no:cacheprovider --timeout=900 > $L 2>&1"
echo "log: $L"
