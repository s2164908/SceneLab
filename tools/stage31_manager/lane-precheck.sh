#!/usr/bin/env bash
# Lane pre-push check. Merges your branch onto the current origin/int/stage31 in a scratch worktree of your own and runs
# the manager gate's checks there: generators, grammar, ruff check + format, mypy, schemas, the lock repin the manager
# would do, and the gate's pytest selection. Nothing is pushed. It catches what stopped integrations 132-134: lint, format,
# mypy, and semantic conflicts with what landed on int after you branched.
# Usage, from your lane worktree: lane-precheck.sh [--static] [ref (default HEAD)]
#   --static  skips pytest (about 1 minute instead of about 7)
set -euo pipefail
# Quiet worker (DEC-139 (7)), enforced rather than remembered: nothing runs while a counted phase does. Only an explicit
# inactive or failed state counts as idle; an empty or timed-out read counts as running.
for u in scenelab-s31-rehearse scenelab-s31-official scenelab-s31-mev; do
  s="$(timeout 30 systemctl --user show "$u.service" -p ActiveState --value 2>/dev/null || true)"
  case "$s" in inactive | failed) ;; *) echo "PRECHECK: $u is '${s:-unreadable}': a counted phase runs on a quiet worker (DEC-139 (7)); retry after mev.done"; exit 1 ;; esac
done
# ...and while the gate chain has a waiter armed: from the GO to the rehearsal start, through the official -> MEV hand-off,
# until mev.done (S2's review, 31 Oct). An unreadable listing counts as armed.
w="$(timeout 30 systemctl --user list-units --state=active,activating --no-legend --plain 's31-gate-chain-*' 2>/dev/null)" || w="unreadable"
if [[ -n "$w" ]]; then
  echo "PRECHECK: a gate-chain waiter is armed ($(awk '{print $1}' <<<"$w" | tr '\n' ' ')): the counted phases are pending (DEC-139 (7)); retry after mev.done"
  exit 1
fi
renice -n 15 -p $$ >/dev/null   # tests yield the CPU to Unity runs, whose timing the watchdogs and τ depend on
# pytest-temp cleanup: tests leave read-only cache entries that pytest cannot remove (11 GB under the gate TMPDIR by 30 Oct)
# only the precheck's own per-lane tmp is cleaned, never an inherited TMPDIR a lane may be using
trap 'case "${TMPDIR:-}" in /data/scenelab-tmp/precheck/*/tmp) if [ -d "$TMPDIR/pytest-of-$USER" ]; then chmod -R u+w "$TMPDIR/pytest-of-$USER" 2>/dev/null || true; rm -rf "$TMPDIR/pytest-of-$USER" 2>/dev/null || true; fi;; esac' EXIT   # never fails: an EXIT trap under set -e would otherwise turn a pass into exit 1
static=0
if [[ "${1:-}" == "--static" ]]; then static=1; shift; fi
ref="$(git rev-parse "${1:-HEAD}")"
lane="$(basename "$(git rev-parse --show-toplevel)")"
base=/data/scenelab-tmp/precheck/$lane
wt=$base/wt
export TMPDIR=$base/tmp
mkdir -p "$TMPDIR"
git fetch -q origin
if [[ ! -d "$wt" ]]; then
  git worktree add -q --detach "$wt" origin/int/stage31
fi
cd "$wt"
git merge --abort 2>/dev/null || true
git checkout -q --detach --force origin/int/stage31
git reset -q --hard origin/int/stage31
git clean -fdq   # untracked files only; the ignored .venv stays, so later runs are fast
int_sha="$(git rev-parse --short origin/int/stage31)"
if ! git -c user.name=precheck -c user.email=precheck@localhost merge -q --no-ff -m "precheck" "$ref"; then
  conflicted="$(git diff --name-only --diff-filter=U | tr '\n' ' ')"
  if [[ "$conflicted" == "config/stage31.lock.json " ]]; then
    git checkout -q --ours config/stage31.lock.json && git add config/stage31.lock.json   # int's side keeps committed values (as the gate)
    git -c user.name=precheck -c user.email=precheck@localhost commit -q --no-edit
  else
    echo "PRECHECK: MERGE CONFLICT with int $int_sha in: $conflicted"; git merge --abort; exit 1
  fi
fi
uv sync --frozen -q
# The RC freeze guard (31 Oct): once stage31-rc0 exists, src/ and UnityProjectV3/ may differ from the tag only in the two
# RC1 data tables (rc1_plan §1). A lane never adds a src module after the tag; scripts/ is the place for tooling.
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
if git rev-parse -q --verify refs/tags/stage31-rc0 >/dev/null; then
  extra="$(rc0_extra)"
  if [[ -n "$extra" ]]; then
    echo "PRECHECK: RC FREEZE — files outside the RC1 data tables changed since stage31-rc0:"; echo "$extra"; exit 1
  fi
fi
if git rev-parse -q --verify refs/tags/stage31-rc1 >/dev/null; then
  extra="$(git diff --name-only stage31-rc1 HEAD -- src UnityProjectV3 scripts || true)"
  if [[ -n "$extra" ]]; then
    echo "PRECHECK: RC1 FREEZE (DEC-138) — src/, UnityProjectV3/ or scripts/ changed since stage31-rc1:"; echo "$extra"; exit 1
  fi
fi
for s in make_stage31_tasks make_stage31_references make_stage31_scene_jobs; do
  uv run --frozen python "scripts/$s.py" --check >/dev/null || { echo "PRECHECK: $s --check failed"; exit 1; }
done
uv run --frozen python scripts/write_grammar_snapshot.py --check >/dev/null || { echo "PRECHECK: grammar snapshot differs"; exit 1; }
uv run --frozen ruff check src scripts tests -q || { echo "PRECHECK: ruff check failed"; exit 1; }
uv run --frozen ruff format --check src scripts tests -q || { echo "PRECHECK: ruff format failed"; exit 1; }
out="$(uv run --frozen mypy src 2>&1)" || { echo "$out" | tail -6; echo "PRECHECK: mypy failed"; exit 1; }
echo "$out" | tail -1
uv run --frozen scenelab export-schemas --check >/dev/null || { echo "PRECHECK: schemas differ"; exit 1; }
# DEC-111: a frozen lock (RC1, RC2) is never repinned, as in the manager's gate (S2's review: the refused write killed the
# precheck silently under set -e); its check below uses --allow-unverified
lock_status="$(python3 -I -c 'import json; print(json.load(open("config/stage31.lock.json")).get("status", ""))')"
if [[ "$lock_status" == frozen_* ]]; then echo "lock is $lock_status: no repin"; else uv run --frozen python scripts/stage31_lock.py --write --replace >/dev/null; fi   # the repin the manager's gate does
if [[ "$static" == 1 ]]; then echo "PRECHECK STATIC PASSED: $(git rev-parse --short "$ref") on int $int_sha"; exit 0; fi
log="$TMPDIR/pytest.log"
# One precheck pytest at a time across lanes (the worker is memory-bound); a second one waits here.
flock /data/scenelab-tmp/precheck/pytest.lock uv run --frozen pytest -q -p no:cacheprovider --timeout=900 tests/stage31 tests/verify_v3 tests/contracts_v3 tests/unity_v3 tests/test_docs_integrity.py tests/eval/test_lgate.py \
  --deselect tests/stage31/test_sealed.py::test_all_seventy_two_sealed_tasks_have_compile_faithful_references >"$log" 2>&1 \
  || { tail -25 "$log"; echo "PRECHECK: TESTS FAILED ($log)"; exit 1; }
tail -1 "$log"
# DEC-111: a frozen lock is checked with --allow-unverified (the precheck cannot see the sealed sets or the memory freeze)
lock_args=(--check); [[ "$lock_status" == frozen_* ]] && lock_args+=(--allow-unverified)
uv run --frozen python scripts/stage31_lock.py "${lock_args[@]}" | grep -q '"ok": true' || { echo "PRECHECK: lock check failed"; exit 1; }
echo "PRECHECK PASSED: $(git rev-parse --short "$ref") on int $int_sha"
