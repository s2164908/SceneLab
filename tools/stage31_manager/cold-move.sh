#!/usr/bin/env bash
# Move cold data from /data to the 2 TB HDD at /mnt/cold (30 Oct 2026, the operator's drive): copy, verify every file by checksum,
# then replace the source with a link to the copy. backup() copies and verifies but keeps the source.
set -euo pipefail
log() { echo "$(date '+%F %T') $*"; }
copy_verified() {
  local src="$1" dst="$2"
  mkdir -p "$(dirname "$dst")"
  log "copy $src -> $dst"
  rsync -aHAX --numeric-ids "$src/" "$dst/"
  log "verify $src by checksum"
  local out
  out="$(rsync -aHAXc --numeric-ids --dry-run --itemize-changes "$src/" "$dst/")"
  if [[ -n "$out" ]]; then log "VERIFY FAILED for $src"; echo "$out" | head -20; exit 1; fi
  log "verified $src"
}
move() {
  local src="$1" dst="$2"
  if [[ -L "$src" ]]; then log "already a link: $src"; return; fi
  copy_verified "$src" "$dst"
  mv "$src" "$src.moving" && ln -s "$dst" "$src" && rm -rf "$src.moving"
  log "moved $src -> $dst ($(du -sh "$dst" | cut -f1)); link left at the old path"
}
backup() {
  copy_verified "$1" "$2"
  log "backup kept: $1 -> $2"
}
move /data/scenelab-mirror /mnt/cold/scenelab-mirror
for d in soak-rehearsal-2026-10-22-b soak-rehearsal-2026-10-22 stage3-burnin-smoke-2026-10-23 stage3-burnin-smoke2-2026-10-23 \
         stage3-burnin-smoke3-2026-10-23 x4-probe-direct-20261025t134540 x4-probe-direct-20261025t183247 \
         x4-probe-direct-20261026t090000 dec9-rerun-r1 tp1-pipe-r1; do
  move "/data/scenelab-evidence/$d" "/mnt/cold/scenelab-evidence/$d"
done
backup /data/scenelab-evidence/pilot-v1 /mnt/cold/scenelab-evidence-backup/pilot-v1
log "ALL DONE; /data: $(df -h /data | tail -1 | awk '{print $4}') free, /mnt/cold: $(df -h /mnt/cold | tail -1 | awk '{print $4}') free"
