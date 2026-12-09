#!/usr/bin/env bash
# Re-create the manager's timers after mev.done. mgr-go.sh stops them at the rehearsal GO (DEC-139 (7)); the two s31-mgr
# timers are TRANSIENT (systemd-run), so the stop deletes them (S2's review, 31 Oct). Their definitions were captured on
# 31 Oct from /run/user/1000/systemd/transient. scenelab-mirror and scenelab-integrity are unit files: starting their
# timers brings them back. Each step runs even if an earlier one failed; the exit code says whether all of them worked.
set -uo pipefail
rc=0
loadstate() { timeout 30 systemctl --user show "$1" -p LoadState --value 2>/dev/null; }
rearm() {  # <name> <on-calendar> <nice> <command>
  local name=$1 cal=$2 nice=$3 cmd=$4
  if [[ "$(loadstate "$name.timer")" == loaded ]]; then echo "$name.timer is present"; return 0; fi
  # a transient service still loaded (failed, or known to systemd) blocks the name: clear it first (S2's review)
  if [[ "$(loadstate "$name.service")" == loaded ]]; then
    timeout 30 systemctl --user stop "$name.service" 2>/dev/null
    timeout 30 systemctl --user reset-failed "$name.service" 2>/dev/null
  fi
  systemd-run --user --unit="$name" --on-calendar="$cal" --timer-property=AccuracySec=1min -p Nice="$nice" \
    /bin/bash -c "$cmd" || { echo "re-creating $name FAILED"; rc=1; }
}
rearm s31-mgr-hddbackup '*-*-* 04:40:00' 10 '~/.local/state/scenelab/lane-notes/hdd-backup.sh >> /data/scenelab-tmp/mgr/hdd-backup.log 2>&1'
rearm s31-mgr-reap-vbcs '*:0/2' 0 '~/.local/state/scenelab/lane-notes/reap-compiler-servers.sh >> /data/scenelab-tmp/mgr/reap-vbcs.log 2>&1'
timeout 60 systemctl --user start scenelab-mirror.timer scenelab-integrity.timer || { echo "starting the mirror and integrity timers FAILED"; rc=1; }
systemctl --user list-timers --all --no-legend --plain | grep -E 's31-mgr|scenelab-(mirror|integrity)'
exit $rc
