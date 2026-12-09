#!/usr/bin/env bash
# One-shot: once s3-co-pilot exits on its STOP file (after its running chunk), start it again with the
# current campaign script. Does nothing if it exited for any other reason (ATTENTION, DONE).
set -u
C=/home/user/Dev/projects/SceneLab-runs/pilot-control
L=/home/user/Dev/projects/SceneLab-runs/logs
while systemctl --user is-active -q s3-co-pilot; do sleep 20; done
last=$(tail -1 "$C/campaign.log")
echo "$(date -Is) relaunch helper: s3-co-pilot exited; last log line: $last"
if [[ "$last" == *"STOP file present"* && ! -f "$C/ATTENTION" && ! -f "$C/DONE" ]]; then
  rm -f "$C/STOP"
  systemctl --user reset-failed s3-co-pilot 2>/dev/null || true
  cd /home/user/Dev/projects/SceneLab-runs/pilot-v1 && systemd-run --user --unit=s3-co-pilot --collect --same-dir \
    --setenv=DISPLAY=:2 --setenv=XAUTHORITY=$HOME/.Xauthority -p StandardOutput=append:$L/pilot-campaign.unit.log -p StandardError=append:$L/pilot-campaign.unit.log \
    /usr/bin/python3 /home/user/Dev/projects/SceneLab-runs/bin/pilot-campaign.py
  echo "$(date -Is) relaunch helper: s3-co-pilot restarted with the current script"
else
  echo "$(date -Is) relaunch helper: not restarting (not a STOP exit, or ATTENTION/DONE present)"
fi
