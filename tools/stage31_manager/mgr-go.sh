#!/usr/bin/env bash
# The manager's rehearsal GO (gate-week-fast-path.md section 2; DEC-139 (7), a quiet worker enforced rather than remembered).
#
#   mgr-go.sh check <tag>   read-only: lists everything that would stop the GO (exit 1 if anything does)
#   mgr-go.sh go <tag>      the same checks; then stop the four timers and E's dev units, re-verify a quiet worker, run C's
#                           setup for rehearse, official and mev at <tag>, and arm the rehearsal and official waiters.
#   mgr-go.sh start <tag> rehearse|official
#                           the last probe right before a counted start (no Unity, pytest or bulk chain; no non-waiter
#                           unit; the timers stopped; that phase's waiter armed; official also needs rehearsal.done), then
#                           start that one unit and confirm it runs (S2's review: nothing may slip in after the GO).
#
# check and go start NOTHING. After RV's sealed `lock --check` on the tag: mgr-go.sh start <tag> rehearse.
# Every systemctl read is explicit: an empty, timed-out or unreadable answer is never "inactive" or "nothing active"
# (memory waiters-and-memory-in-quiet-steps; S2's review, 31 Oct). The two s31-mgr timers are TRANSIENT: stopping them
# deletes them, and mgr-timers-rearm.sh re-creates all four timers after mev.done.
set -uo pipefail
mode=${1:?usage: mgr-go.sh check|go <tag>}; tag=${2:?usage: mgr-go.sh check|go <tag>}
[[ $mode == check || $mode == go || $mode == start ]] || { echo "mode must be check, go or start" >&2; exit 2; }
S=$HOME/.local/state/scenelab/lane-notes
REPO=/home/user/Dev/projects/SceneLab
RUNS=/data/scenelab-stage31/runs
MARKERS=/data/scenelab-stage31/gate-markers
TIMERS=(scenelab-mirror.timer scenelab-integrity.timer s31-mgr-hddbackup.timer s31-mgr-reap-vbcs.timer)
TRANSIENT_RE='^s31-mgr-.*\.timer$'
DEV_RE='^s31-e-mev-.*\.service$'   # lane E's MEV dev units (trials, baselines): stopped at the GO, never counted
# the same allow-list as s31-gate-chain.sh: waiters and readouts are not worker load
ALLOW='^(s31-gate-chain-.*|.*-wait|.*-waiter|s31-e-readout-.*|s31-e-final-step|s31-rv-reveal-.*)\.service$'
problems=(); fixes=()

prop() { timeout 30 systemctl --user show "$1" -p "$2" --value 2>/dev/null; }
state() {  # unit -> "LoadState/ActiveState", read twice 5 s apart; "unknown" unless both reads are complete and agree
  local a b
  a="$(prop "$1" LoadState)/$(prop "$1" ActiveState)"; sleep 5
  b="$(prop "$1" LoadState)/$(prop "$1" ActiveState)"
  if [[ $a =~ ^[a-z-]+/[a-z-]+$ && $a == "$b" ]]; then echo "$a"; else echo unknown; fi
}
active_units() {  # <pattern>...: the active units, or exit 1 when the listing cannot be read
  timeout 30 systemctl --user list-units --state=active,activating,deactivating --no-legend --plain "$@" | awk '{print $1}'
  return "${PIPESTATUS[0]}"
}

check_tag() {
  git -C "$REPO" fetch -q origin --tags || problems+=("git fetch failed")
  local commit lock status freeze have
  commit=$(git -C "$REPO" rev-parse -q --verify "refs/tags/$tag^{commit}") || { problems+=("the tag $tag is missing (merge the RC train, then tag its merge commit)"); return; }
  git -C "$REPO" merge-base --is-ancestor "$commit" origin/main || problems+=("$tag (${commit:0:8}) is not on origin/main (tag the train's merge commit)")
  lock=$(git -C "$REPO" show "$commit:config/stage31.lock.json") || { problems+=("no lock at $tag"); return; }
  status=$(python3 -c 'import json,sys; print(json.load(sys.stdin).get("status"))' <<<"$lock")
  freeze=$(python3 -c 'import json,sys; print(json.load(sys.stdin).get("memory_freeze_sha256"))' <<<"$lock")
  [[ $status == frozen_rc[0-9]* ]] || problems+=("the lock at $tag has status $status, not frozen_rc*")
  [[ -f $RUNS/memory-freeze.jsonl ]] || problems+=("$RUNS/memory-freeze.jsonl is missing")
  have=$(sha256sum "$RUNS/memory-freeze.jsonl.freeze.json" 2>/dev/null | awk '{print $1}')
  [[ -n $have && $have == "$freeze" ]] || problems+=("the installed freeze manifest (${have:-missing}) differs from the lock's (${freeze})")
  echo "tag $tag = ${commit:0:8}; lock status $status; memory_freeze_sha256 ${freeze:0:8}…"
}

check_retry_state() {  # what would make `go` fail halfway, or make a start resume an old ledger (S2's review)
  local d m w
  for d in rehearse benchmark mev; do
    [[ -e $RUNS/$d ]] && problems+=("$RUNS/$d exists: a start would RESUME its old ledger, and the chain would count its cells")
  done
  for m in "$MARKERS"/{rehearsal,official,mev}.*; do  # the step markers only (dotfiles and archive/ are the chain's own)
    [[ -e $m ]] && problems+=("a gate marker exists: $m (s31-gate-chain.sh clear <step> moves it to the archive)")
  done
  if ! w=$(timeout 30 systemctl --user list-units --all --no-legend --plain 's31-gate-chain-*' | awk '{print $1}'); then
    problems+=("cannot list the gate-chain waiters (unreadable counts as present)")
  elif [[ -n $w ]]; then
    problems+=("a gate-chain waiter already exists: $(tr '\n' ' ' <<<"$w")")
  fi
}

check_worker() {  # $1 = check|go; in check mode the timers and E's dev units are listed as what the GO will stop
  local u s listing
  pgrep -x Unity >/dev/null && problems+=("a Unity editor is running ($(pgrep -x Unity | tr '\n' ' '))")
  pgrep -f 'bin/pytest |-m pytest' >/dev/null && problems+=("pytest is running: $(pgrep -af 'bin/pytest |-m pytest' | cut -c1-90 | head -3 | tr '\n' ';')")
  pgrep -f '/data/scenelab-tmp/mgr/bulk-chain.sh' >/dev/null && problems+=("the bulk chain is running")
  if ! listing=$(active_units 's31-*.service' 'scenelab-s31-*.service'); then
    problems+=("cannot list the active s31 units (unreadable counts as busy)")
  fi
  for u in $listing; do
    if [[ $u =~ $DEV_RE ]]; then  # tested before the allow-list, so an E dev unit named *-wait is still stopped
      if [[ $1 == check ]]; then fixes+=("stop $u (E's dev unit)"); else problems+=("E's dev unit $u is still active"); fi
      continue
    fi
    [[ $u =~ $ALLOW ]] && continue
    problems+=("unit $u is active")
  done
  for u in scenelab-mirror.service scenelab-integrity.service; do  # not s31-*, so check them by name
    s=$(state "$u")
    case $s in loaded/inactive | loaded/failed) ;; *) problems+=("$u is $s (wait for it to end, or check its name)") ;; esac
  done
  for u in "${TIMERS[@]}"; do
    s=$(state "$u")
    case $s in
      loaded/active) if [[ $1 == check ]]; then fixes+=("stop $u"); else problems+=("$u is still active"); fi ;;
      loaded/inactive) ;;
      not-found/inactive)
        [[ $u =~ $TRANSIENT_RE ]] || problems+=("$u is not found (a unit file timer: check its name)")
        [[ $1 == check && $u =~ $TRANSIENT_RE ]] && fixes+=("(note) $u is already absent; mgr-timers-rearm.sh re-creates it after mev.done") ;;
      *) problems+=("cannot read $u ($s)") ;;
    esac
  done
  local avail swap datafree
  avail=$(free -m | awk '/^Mem:/{print $7}'); swap=$(free -m | awk '/^Swap:/{print $3}')
  datafree=$(df -BG --output=avail /data | tail -1 | tr -dc 0-9)
  (( avail >= 4000 )) || problems+=("only ${avail} MB available")
  (( datafree >= 40 )) || problems+=("only ${datafree} GB free on /data")
  echo "memory ${avail} MB available, swap ${swap} MB used; /data ${datafree} GB free"
}

report() {
  local f p
  for f in "${fixes[@]}"; do echo "  GO WILL: $f"; done
  for p in "${problems[@]}"; do echo "  PROBLEM: $p"; done
  (( ${#problems[@]} == 0 ))
}

if [[ $mode == start ]]; then
  phase=${3:?usage: mgr-go.sh start <tag> rehearse|official}
  case $phase in
    rehearse) unit=scenelab-s31-rehearse.service; waiter='s31-gate-chain-rehearsal-*' ;;
    official) unit=scenelab-s31-official.service; waiter='s31-gate-chain-official-*' ;;
    *) echo "phase must be rehearse or official" >&2; exit 2 ;;
  esac
  check_tag
  check_worker go
  if ! w=$(active_units "$waiter"); then problems+=("cannot list the $phase waiter"); elif [[ -z $w ]]; then problems+=("no $phase waiter is armed"); fi
  [[ $phase == official && ! -e $MARKERS/rehearsal.done ]] && problems+=("rehearsal.done is missing")
  s=$(state "$unit"); [[ $s == loaded/inactive ]] || problems+=("$unit is $s, not loaded/inactive")
  report || { echo "start: refused, nothing started"; exit 1; }
  timeout 60 systemctl --user start --no-block "$unit" || { echo "systemctl start $unit failed"; exit 1; }
  sleep 10; s=$(state "$unit"); echo "$unit: $s"
  [[ $s == loaded/active || $s == loaded/activating ]] || { echo "$unit is not running after the start"; exit 1; }
  echo "STARTED $unit at $(date +%H:%M)"; exit 0
fi
check_tag
check_retry_state
check_worker check
if [[ $mode == check ]]; then
  report && { echo "check: the GO can run"; exit 0; } || { echo "check: the GO cannot run yet"; exit 1; }
fi
report || { echo "go: refused, nothing changed"; exit 1; }

echo "== $(date +%H:%M) stopping the timers and E's dev units"
# the reaper's unit is Type=simple (start returns at once and it may still look active), so run its script directly, once
timeout 120 "$S/reap-compiler-servers.sh" >> /data/scenelab-tmp/mgr/reap-vbcs.log 2>&1 || echo "  the reaper's last run failed (continuing)"
timeout 120 systemctl --user stop "${TIMERS[@]}" || { echo "stopping the timers failed (re-arm any stopped one with mgr-timers-rearm.sh)"; exit 1; }
echo "  stopped ${TIMERS[*]} (the two s31-mgr timers are now deleted; mgr-timers-rearm.sh after mev.done)"
if ! devs=$(active_units 's31-e-mev-*.service'); then
  echo "cannot list E's dev units; stopped here. The timers ARE stopped (mgr-timers-rearm.sh); nothing else was set up"; exit 1
fi
for u in $devs; do
  [[ $u =~ $DEV_RE ]] || continue
  timeout 180 systemctl --user stop "$u" || { echo "stopping $u failed; the timers ARE stopped (mgr-timers-rearm.sh)"; exit 1; }
  echo "  stopped $u"
done
problems=(); fixes=()
check_worker go
report || { echo "go: the worker is not quiet after the stops. The timers ARE stopped (mgr-timers-rearm.sh); nothing else was set up"; exit 1; }

echo "== $(date +%H:%M) C's setup for rehearse, official and mev at $tag"
for phase in rehearse official mev; do
  "$S/s31-gate-run-setup.sh" "$tag" "$phase" || { echo "setup $phase failed; stopped (the timers ARE stopped; the waiters are NOT armed)"; exit 1; }
done
echo "== $(date +%H:%M) arming the waiters"
"$S/s31-gate-chain.sh" arm rehearsal "$tag" || { echo "arming the rehearsal waiter failed (nothing armed)"; exit 1; }
"$S/s31-gate-chain.sh" arm official "$tag" || { echo "arming the official waiter failed: the REHEARSAL waiter IS armed (s31-gate-chain.sh status)"; exit 1; }
"$S/s31-gate-chain.sh" status
echo "READY. Next: RV's sealed lock --check on $tag, then: mgr-go.sh start $tag rehearse"
