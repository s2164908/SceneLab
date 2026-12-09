#!/usr/bin/env bash
# Backups to the external HDD at /mnt/cold (30 Oct 2026; the operator: "There is an external HDD been plugging on this
# machine. Take full use of that."). Everything that cannot be regenerated:
#   1. every git ref, lane-local branches and tags included, as one verified bundle (keeps the newest 7);
#   2. hard-linked snapshots (rsync --link-dest; unchanged files cost no space; keeps the newest 14) of the Claude
#      transcripts and memory, the scenelab state (lane notes, board copies, ledgers, worker log), the lanes' write-ups,
#      the main checkout's .claude/ files (the board, the handoff; the lane worktrees under it are excluded), and the
#      Stage 3.1 memory ledger.
# Never touched: /data/scenelab-stage31/sealed (only RV reads it) and .env files (credentials).
# Usage: hdd-backup.sh            (run by the s31-mgr-hddbackup timer, or by hand)
set -uo pipefail
B=/mnt/cold/backups
REPO=/home/user/Dev/projects/SceneLab
log() { echo "$(date '+%F %T') $*"; }
mountpoint -q /mnt/cold || { log "/mnt/cold is not mounted: nothing written"; exit 1; }
stamp=$(date +%F-%H%M)
mkdir -p "$B/git" "$B/snap"
status=0

bundle="$B/git/SceneLab-$stamp.bundle"
if git -C "$REPO" bundle create "$bundle" --all >/dev/null 2>&1 && git -C "$REPO" bundle verify "$bundle" >/dev/null 2>&1; then
  log "git bundle ok: $bundle ($(du -h "$bundle" | cut -f1), $(git -C "$REPO" bundle list-heads "$bundle" | wc -l) refs)"
else
  log "GIT BUNDLE FAILED: $bundle"; rm -f "$bundle"; status=1
fi
ls -1t "$B"/git/SceneLab-*.bundle 2>/dev/null | tail -n +8 | xargs -r rm -f

prev=$(ls -1d "$B"/snap/20* 2>/dev/null | tail -1)
dst="$B/snap/$stamp"
mkdir -p "$dst"
for src in "$HOME/.claude/projects" "$HOME/.local/state/scenelab" "$HOME/.config/Claude/side-session-notes" \
           "$REPO/.claude" /data/scenelab-stage31/memory; do
  [[ -e "$src" ]] || continue
  name=$(echo "${src#/}" | tr '/' '_')
  link=()
  [[ -n "$prev" && -d "$prev/$name" ]] && link=(--link-dest="$prev/$name")
  if rsync -aH --exclude 'worktrees/' --exclude '.env' --exclude '*.env' "${link[@]}" "$src/" "$dst/$name/"; then
    log "snapshot ok: $name"
  else
    log "SNAPSHOT FAILED: $name"; status=1
  fi
done
ls -1d "$B"/snap/20* 2>/dev/null | head -n -14 | xargs -r rm -rf

# 3. Stage 3.1 evidence with no other copy, COPIED AND NEVER DELETED (evidence is kept): every git worktree's untracked
#    artifacts/ files (tracked ones are in the bundle; the main checkout's are in the nightly mirror; RV's worktree is RV's),
#    plus result trees outside worktrees (E's memory runs and S-DET launches, S1's cap 6 runs). No sealed or RV path.
E="$B/evidence"
mkdir -p "$E/worktrees" "$E/trees"   # rsync creates only the last directory level (16:42 failure)
wt_failed=0
while read -r w; do
  case "$w" in "$REPO"|*/s31-rv-*) continue ;; esac
  [[ -d "$w/artifacts" ]] || continue
  name=$(echo "${w#/}" | tr '/' '_')
  if ! git -C "$w" ls-files -o -z -- artifacts | rsync -a --from0 --files-from=- "$w/" "$E/worktrees/$name/"; then
    log "EVIDENCE FAILED: $w"; status=1; wt_failed=$((wt_failed + 1))
  fi
done < <(git -C "$REPO" worktree list --porcelain | awk '/^worktree /{print $2}')
if [[ $wt_failed -eq 0 ]]; then log "evidence ok: worktree artifacts"; else log "EVIDENCE FAILED in $wt_failed worktrees"; fi
for src in /data/scenelab-tmp/lane-e/memory-runs /data/scenelab-stage31/sdet-r1 /data/scenelab-stage31/sdet-probe \
           /data/scenelab-stage31/lanee-sdet /data/scenelab-tmp/s1; do
  [[ -d "$src" ]] || continue
  name=$(echo "${src#/}" | tr '/' '_')
  if rsync -a --exclude 'Library/' --exclude '.venv/' --exclude 'Temp/' --exclude 'wt*/' --exclude '*.lock' \
       --exclude '[0-9a-z][0-9a-z][0-9a-z][0-9a-z][0-9a-z][0-9a-z][0-9a-z][0-9a-z].[0-9a-z][0-9a-z][0-9a-z]/' "$src/" "$E/trees/$name/"; then
    log "evidence ok: $name"
  else
    log "EVIDENCE FAILED: $name"; status=1
  fi
done
log "done (status $status): snapshot $dst; /mnt/cold $(df -h /mnt/cold | tail -1 | awk '{print $4}') free"
exit $status
