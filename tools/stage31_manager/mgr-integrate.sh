#!/usr/bin/env bash
# Manager integration gate for int/stage31.
# Usage: mgr-integrate.sh <int-number> "<summary>" <branch>[@<sha>] [<branch>[@<sha>] ...]
# Merges each lane head with --no-ff, stops at the first failure (conflict, check, test), repins the lock BEFORE
# the tests, and pushes only when everything passed. A conflict leaves the merge in progress for the manager.
set -euo pipefail
# Quiet worker (DEC-139 (7)), enforced rather than remembered: nothing runs while a counted phase does. Only an explicit
# inactive or failed state counts as idle; an empty or timed-out read counts as running.
for u in scenelab-s31-rehearse scenelab-s31-official scenelab-s31-mev; do
  s="$(timeout 30 systemctl --user show "$u.service" -p ActiveState --value 2>/dev/null || true)"
  case "$s" in inactive | failed) ;; *) echo "GATE: $u is '${s:-unreadable}': a counted phase runs on a quiet worker (DEC-139 (7)); retry after mev.done"; [[ -n "${MGR_ALLOW_BUSY:-}" ]] && { echo "  MGR_ALLOW_BUSY set: continuing"; continue; }; exit 1 ;; esac
done
# ...and while the gate chain has a waiter armed: from the GO to the rehearsal start, through the official -> MEV hand-off,
# until mev.done (S2's review, 31 Oct). An unreadable listing counts as armed.
w="$(timeout 30 systemctl --user list-units --state=active,activating --no-legend --plain 's31-gate-chain-*' 2>/dev/null)" || w="unreadable"
if [[ -n "$w" ]]; then
  echo "GATE: a gate-chain waiter is armed ($(awk '{print $1}' <<<"$w" | tr '\n' ' ')): the counted phases are pending (DEC-139 (7)); retry after mev.done"
  if [[ -n "${MGR_ALLOW_BUSY:-}" ]]; then echo "  MGR_ALLOW_BUSY set: continuing"; else exit 1; fi
fi
renice -n 15 -p $$ >/dev/null   # tests yield the CPU to Unity runs, whose timing the watchdogs and τ depend on
# pytest-temp cleanup: tests leave read-only cache entries that pytest cannot remove (11 GB under the gate TMPDIR by 30 Oct)
trap 'case "${TMPDIR:-}" in /data/scenelab-tmp/mgr) if [ -d "$TMPDIR/pytest-of-$USER" ]; then chmod -R u+w "$TMPDIR/pytest-of-$USER" 2>/dev/null || true; rm -rf "$TMPDIR/pytest-of-$USER" 2>/dev/null || true; fi;; esac' EXIT   # never fails: an EXIT trap under set -e would otherwise turn a pass into exit 1
export TMPDIR=/data/scenelab-tmp/mgr
# One gate at a time: a second gate waits here for the lock. (Waiting with pgrep -f deadlocks, because the waiting
# shell's own command line matches the pattern.) Queue gates in order with && so a failure stops the queue.
exec 9>/data/scenelab-tmp/mgr/integrate.lock
flock 9
cd /home/user/Dev/projects/SceneLab-worktrees/s31-integration

n="$1"; summary="$2"; shift 2
~/.local/state/scenelab/lane-notes/git-retry.sh fetch -q origin
# A failed gate leaves its merges or a conflict behind; never build the next integration on top of them.
if [[ -n "$(git status --porcelain --untracked-files=no)" || -f "$(git rev-parse --git-dir)/MERGE_HEAD" ]]; then
  echo "WORKTREE NOT CLEAN (a failed gate left it): fix by hand"; exit 1
fi
git checkout -q int/stage31
# MGR_KEEP_LOCAL=1 re-runs a gate on top of a manual fix committed locally after a failure.
if [[ -z "${MGR_KEEP_LOCAL:-}" && -n "$(git rev-list origin/int/stage31..int/stage31)" ]]; then
  echo "LOCAL int/stage31 HAS UNPUSHED COMMITS (a failed gate?): reset it or set MGR_KEEP_LOCAL=1"; exit 1
fi
git merge -q --ff-only origin/int/stage31
for spec in "$@"; do
  branch="${spec%@*}"
  ref="origin/$branch"
  [[ "$spec" == *@* ]] && ref="${spec#*@}"
  sha="$(git rev-parse --short "$ref")"
  if ! git merge --no-ff -q -m "Merge $branch ($sha) into int/stage31: integration $n ($summary)" "$ref"; then
    # The lock is regenerated below. A conflict in it alone takes int's side (ours): a plain repin keeps committed, non-derived
    # values such as the DEC-61 stabiliser bound, and a branch based on an older int carries stale ones (int 151, 30 Oct).
    conflicted="$(git diff --name-only --diff-filter=U)"
    if [[ "$conflicted" == "config/stage31.lock.json" ]]; then
      git checkout -q --ours config/stage31.lock.json
      git add config/stage31.lock.json
      git commit -q --no-edit
      echo "lock conflict in $branch resolved (regenerated below)"
    else
      echo "MERGE CONFLICT in $branch: $conflicted"; exit 1
    fi
  fi
done

# The RC freeze guard (31 Oct, after integration 186 let a new src module in): once stage31-rc0 exists, the merged tree may
# differ from the tag under src/ and UnityProjectV3/ only in the two RC1 data tables (rc1_plan §1). MGR_ALLOW_SRC=1 is for a
# typed deviation the operator decided, and nothing else.
# Approved typed deviations (the operator's decisions): a file such a deviation changed may differ from stage31-rc0, but
# only exactly as it stands at the deviation's integration head; any later change to it is refused like any other change.
# DEC-144 (31 Oct, the MEV and memory fixes): integration 194's head.
APPROVED_DEVIATION_HEADS=(0872bcb6fdb5956fc4e4daf307bc2ecfb7096789)
approved_unchanged() {  # <file>: true when the file at HEAD is byte-identical to its blob at an approved deviation head
  local f=$1 h now was
  now="$(git rev-parse -q --verify "HEAD:$f" 2>/dev/null)" || return 1
  for h in "${APPROVED_DEVIATION_HEADS[@]}"; do
    was="$(git rev-parse -q --verify "$h:$f" 2>/dev/null)" || continue
    [[ $now == "$was" ]] && return 0
  done
  return 1
}
rc0_extra() {  # the files under src/ and UnityProjectV3/ that differ from stage31-rc0 outside the RC1 data tables and the approved deviations
  local f
  git diff --name-only stage31-rc0 HEAD -- src UnityProjectV3 | grep -vxE 'src/scenelab/stage31/(lock|model_lock)\.py' \
    | while IFS= read -r f; do approved_unchanged "$f" || echo "$f"; done || true
}
if git rev-parse -q --verify refs/tags/stage31-rc0 >/dev/null && [[ -z "${MGR_ALLOW_SRC:-}" ]]; then
  extra="$(rc0_extra)"
  if [[ -n "$extra" ]]; then
    echo "RC FREEZE: the merge changes files outside the RC1 data tables since stage31-rc0:"; echo "$extra"
    echo "not pushed (a typed deviation needs MGR_ALLOW_SRC=1 and the operator's decision)"; exit 1
  fi
fi
if git rev-parse -q --verify refs/tags/stage31-rc1 >/dev/null && [[ -z "${MGR_ALLOW_SRC:-}" ]]; then
  extra="$(git diff --name-only stage31-rc1 HEAD -- src UnityProjectV3 scripts || true)"
  if [[ -n "$extra" ]]; then
    echo "RC1 FREEZE (DEC-138): the merge changes src/, UnityProjectV3/ or scripts/ since stage31-rc1:"; echo "$extra"
    echo "not pushed (a typed deviation needs MGR_ALLOW_SRC=1 and the operator's decision)"; exit 1
  fi
fi

for s in make_stage31_tasks make_stage31_references make_stage31_scene_jobs; do
  uv run --frozen python "scripts/$s.py" --check >/dev/null
  echo "$s ok"
done
uv run --frozen python scripts/write_grammar_snapshot.py --check >/dev/null; echo "grammar ok"
uv run --frozen ruff check src scripts tests -q
uv run --frozen ruff format --check src scripts tests -q; echo "ruff/format ok"
uv run --frozen mypy src | tail -1
uv run --frozen scenelab export-schemas --check >/dev/null; echo "schemas ok"

# A frozen lock (RC1, RC2) is never repinned here: a plain --write would rebuild it as a draft without tau, the memory
# freeze or the sealed hashes (DEC-111, 30 Oct). It changes only through an amendment's full write by RV; the check below
# still compares it with the files.
lock_status="$(python3 -I -c 'import json; print(json.load(open("config/stage31.lock.json")).get("status", ""))')"
if [[ "$lock_status" == frozen_* ]]; then
  echo "lock is $lock_status: no repin"
else
  uv run --frozen python scripts/stage31_lock.py --write --replace >/dev/null
  git add config/stage31.lock.json
  if ! git diff --cached --quiet; then
    git commit -q -m "chore: repin the Stage 3.1 draft lock after integration $n

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
  fi
fi

log="$TMPDIR/int$n-pytest.log"
# The sealed-readiness test runs only where RV has mounted the sealed sets (/data/scenelab-stage31/sealed); RV owns it
# and reports it, and it reflects RV's regeneration state, not the merged code, so the gate deselects it.
uv run --frozen pytest -q -p no:cacheprovider --timeout=900 tests/stage31 tests/verify_v3 tests/contracts_v3 tests/unity_v3 tests/test_docs_integrity.py tests/eval/test_lgate.py \
  --deselect tests/stage31/test_sealed.py::test_all_seventy_two_sealed_tasks_have_compile_faithful_references >"$log" 2>&1 \
  || { tail -30 "$log"; echo "TESTS FAILED, not pushed"; exit 1; }
tail -1 "$log"
# A frozen lock is checked with DEC-111's opt-in: the gate cannot see the sealed sets (firewall) or the memory freeze manifest,
# so those committed entries are reported as unverified instead of failing; every other key is still compared.
check_args=(--check)
[[ "$lock_status" == frozen_* ]] && check_args+=(--allow-unverified)
uv run --frozen python scripts/stage31_lock.py "${check_args[@]}" | grep -q '"ok": true' || { echo "LOCK CHECK FAILED"; exit 1; }
echo "lock ok"
~/.local/state/scenelab/lane-notes/git-retry.sh push -q origin int/stage31
git log --oneline -1
date '+%H:%M'
