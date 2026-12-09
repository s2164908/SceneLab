#!/usr/bin/env bash
# Prepare Stage 3.1 merge train <n>: branch mgr/stage31-train<n> from origin/int/stage31 in its own worktree, merge main in,
# rebuild the release manifest, push, run the CI checks locally, then start the full suite (mgr-fullsuite.sh).
# Then by hand: gh pr create (body file), merge with `gh pr merge --merge` (never --delete-branch) when "Standing checks
# (Linux)" is green, merge main back into int, delete the int-merged remote branches, remove the worktree.
# Usage: mgr-train-prep.sh <n>
set -euo pipefail
n="$1"
export TMPDIR=/data/scenelab-tmp/mgr
wt=/home/user/Dev/projects/SceneLab-worktrees/s31-train$n
cd /home/user/Dev/projects/SceneLab-worktrees/s31-integration
~/.local/state/scenelab/lane-notes/git-retry.sh fetch -q origin
git worktree add -q -b "mgr/stage31-train$n" "$wt" origin/int/stage31
cd "$wt"
if [[ -n "$(git rev-list HEAD..origin/main)" ]]; then
  git merge --no-ff -q -m "Merge main into the Stage 3.1 Train $n branch

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" origin/main
  echo "main merged in"
else
  echo "int already contains main"
fi
uv sync --frozen -q
uv run --frozen python scripts/make_release_manifest.py | tail -1
if [[ -n "$(git status --porcelain artifacts/release-v1.json)" ]]; then
  git add artifacts/release-v1.json
  git commit -q -m "chore: release manifest rebuilt for Stage 3.1 Train $n

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
  echo "release manifest rebuilt"
fi
~/.local/state/scenelab/lane-notes/git-retry.sh push -q -u origin "mgr/stage31-train$n"
echo "pushed $(git log --oneline -1 | cut -c1-80)"
timeout 900 uv run --frozen scenelab verify-release --fetch-assets > "$TMPDIR/train$n-vr.json" 2>&1 || true
python3 -c "
import json, sys; t = open(sys.argv[1]).read(); d = json.loads(t[t.index('{'):]); print('verify-release ok', d.get('ok'), 'failed', d.get('failed'))" "$TMPDIR/train$n-vr.json"
for p in win32 linux darwin; do printf 'mypy %s: ' "$p"; uv run --frozen mypy --platform "$p" src 2>&1 | tail -1; done
uv run --frozen ruff check src tests scripts migrations -q && uv run --frozen ruff format --check src tests scripts migrations -q && echo "ruff ok"
uv run --frozen python scripts/study_shared_modules.py --check | grep -q '"ok": true' && echo "study modules ok"
uv run --frozen python scripts/write_stage31_model_lock.py --check | tail -1
lock_status="$(python3 -I -c 'import json; print(json.load(open("config/stage31.lock.json")).get("status", ""))')"
lock_args=(--check); [[ "$lock_status" == frozen_* ]] && lock_args+=(--allow-unverified)   # DEC-111
uv run --frozen python scripts/stage31_lock.py "${lock_args[@]}" | grep -q '"ok": true' && echo "stage31 lock ok ${lock_args[*]}"
uv run --frozen python scripts/write_grammar_snapshot.py --check
uv run --frozen scenelab export-schemas --check >/dev/null && echo "schemas ok"
sha="$(git rev-parse --short=8 HEAD)"
# MGR_NO_FULLSUITE=1 skips the local full suite (train 5, RC1, DEC-139 (4): CI runs every non-slow test, tests/memory and
# tests/stage31 included; none of the 95 slow tests imports the code changed since RC0; the rehearsal needs a quiet worker).
if [[ -z "${MGR_NO_FULLSUITE:-}" ]]; then
  /home/user/.local/state/scenelab/lane-notes/mgr-fullsuite.sh "$sha"
  echo "full suite started for $sha"
else
  echo "full suite skipped (MGR_NO_FULLSUITE)"
fi
