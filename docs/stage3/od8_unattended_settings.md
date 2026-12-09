# OD-8: the worker's unattended settings (S3-B06)

The exact commands that put the Ubuntu worker into unattended operation, as
[00 §3.3](00_stage2_reconciliation.md#33-linux-worker-operations) lists them and DEC-34 approved them
(OD-8: "E1 prepares the commands, the operator runs sudo"). Prepared on 2026-10-15 by the stage 3 ops
lane, an AI agent, from the worker as it was that day. **The operator runs every `sudo` command in
their own terminal; no agent types a password.** The user-level units are installed by the ops lane
at a booked step (section 4), because the worker is shared with the held-out pilot.

## 1. What the worker looked like on 2026-10-15

| Setting | Found | OD-8 wants |
|---|---|---|
| Unattended upgrades | on (`/etc/apt/apt.conf.d/20auto-upgrades`: lists `"1"`, upgrade `"1"`; `unattended-upgrades.service`, `apt-daily.timer`, `apt-daily-upgrade.timer` enabled) | off |
| Package holds | none (`apt-mark showhold` empty) | NVIDIA driver 595.99.02, kernel 7.0.0-38, Unity Hub held |
| Sleep targets | `static` (not masked) | masked |
| Lid switch | `10-ws-lid.conf`: `HandleLidSwitch=suspend` on battery, `ignore` on external power and docked | ignore everywhere |
| Power profile | `performance` | `performance` (kept by power-profiles-daemon across boots) |
| X11 session | TigerVNC `:2` with XFCE as a **transient** user unit `vnc-xfce.service`, started by hand on Mon 12 Oct: it does not come back after a reboot | a persistent user unit started at boot (`scenelab-x11.service`) |
| Lingering | `Linger=yes` | yes (user units start at boot without a login) |
| Daemon, integrity report, thermal log | none | user units `scenelab-campaign`, `scenelab-integrity.timer`, `scenelab-thermal` |
| PostgreSQL 16, Docker | system services, enabled | unchanged |
| Redis, SearXNG, n8n containers | restart policy `unless-stopped` | unchanged |
| GNOME on `:0` | `sleep-inactive-ac-type 'nothing'`, `sleep-inactive-battery-type 'suspend'` | `'nothing'` on battery too (belt and braces; the masked targets already block it) |

Also found: the `:2` session log `~/.config/tigervnc/<host>:2.log` was 3.4 GB after three days, almost
all of it `Gdk-WARNING ... vkWaitForFences` lines from a `ptyxis` terminal window on the `:2` desktop
(about 1 GB a day). The disk has room (332 GB free on `/`), and the integrity report records the log's
size every day; closing that terminal window on `:2`, or using `xfce4-terminal` there, stops the growth.
That is the operator's call, since a pilot command may be running in it. **25 Oct:** the operator removed TigerVNC to
stop that growth; since its re-install the same day, `scenelab-x11` writes no log file (section 4,
`g1b_soak_runbook.md` §2).

## 2. Elevated commands (the operator, in their own terminal)

Run them on a day the worker is idle or between pilot chunks; none restarts a service the pilot uses.

```bash
# 2.1 Updates off: a drop-in that sorts after 20auto-upgrades, and the timers that run apt.
sudo tee /etc/apt/apt.conf.d/99scenelab-no-auto-upgrades >/dev/null <<'EOF'
// SceneLab stage 3 (OD-8, DEC-34): no unattended package updates on the worker.
APT::Periodic::Update-Package-Lists "0";
APT::Periodic::Unattended-Upgrade "0";
APT::Periodic::Download-Upgradeable-Packages "0";
EOF
sudo systemctl disable --now unattended-upgrades.service apt-daily.timer apt-daily-upgrade.timer
```

```bash
# 2.2 Holds: the NVIDIA driver, the running kernel and its metapackages, and Unity Hub. The editor
# 6000.3.25f1 is a Hub install, so holding the Hub package keeps the Hub from updating itself.
sudo apt-mark hold \
  nvidia-driver-595-open nvidia-utils-595 nvidia-compute-utils-595 nvidia-kernel-common-595 \
  nvidia-kernel-source-595-open nvidia-firmware-595-595.99.02 xserver-xorg-video-nvidia-595 \
  libnvidia-cfg1-595 libnvidia-common-595 libnvidia-compute-595 libnvidia-decode-595 \
  libnvidia-encode-595 libnvidia-extra-595 libnvidia-fbc1-595 libnvidia-gl-595 \
  linux-modules-nvidia-595-open-7.0.0-38-generic linux-modules-nvidia-595-open-generic-hwe-26.04 \
  linux-generic-hwe-26.04 linux-generic-hwe-24.04 linux-image-generic-hwe-26.04 \
  linux-headers-generic-hwe-26.04 linux-image-7.0.0-38-generic linux-headers-7.0.0-38-generic \
  linux-modules-7.0.0-38-generic unityhub
```

```bash
# 2.3 Sleep: mask every sleep target (takes effect at once).
sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target suspend-then-hibernate.target
```

```bash
# 2.4 Lid and idle: a drop-in that sorts after ws-setup's 10-ws-lid.conf. logind reads it at the next
# boot; do not restart systemd-logind to apply it now (that can end the desktop sessions). Until the
# reboot, the masked sleep targets of 2.3 already stop a lid close from suspending the machine.
sudo tee /etc/systemd/logind.conf.d/90-scenelab-unattended.conf >/dev/null <<'EOF'
# SceneLab stage 3 (OD-8, DEC-34): the worker never sleeps on lid close or idle.
[Login]
HandleLidSwitch=ignore
HandleLidSwitchExternalPower=ignore
HandleLidSwitchDocked=ignore
IdleAction=ignore
EOF
```

Two settings need no `sudo` but change the operator's own desktop, so they are the operator's too:

```bash
# 2.5 GNOME on :0: never suspend on battery idle either (AC is already 'nothing').
gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-battery-type 'nothing'
# 2.6 The performance profile, already set; power-profiles-daemon keeps it across boots.
powerprofilesctl set performance
```

## 3. Checks after section 2 (anyone, no `sudo`)

```bash
apt-config dump | grep -E 'APT::Periodic::(Update-Package-Lists|Unattended-Upgrade|Download-Upgradeable-Packages)'   # all "0"
systemctl is-enabled unattended-upgrades.service apt-daily.timer apt-daily-upgrade.timer                            # disabled
apt-mark showhold                                                                                                    # the 25 packages of 2.2
systemctl is-enabled sleep.target suspend.target hibernate.target hybrid-sleep.target suspend-then-hibernate.target   # masked
cat /etc/systemd/logind.conf.d/90-scenelab-unattended.conf
gsettings get org.gnome.settings-daemon.plugins.power sleep-inactive-battery-type                                    # 'nothing'
powerprofilesctl get                                                                                                 # performance
loginctl show-user "$USER" -p Linger                                                                                 # Linger=yes
```

## 4. User units (the ops lane, at a booked step)

`scripts/install_worker_units.py` renders `deploy/systemd/` into `~/.config/systemd/user/` and, with
`--enable`, enables them for the next boot without starting any. It runs from the checkout the daemon
should use (the operator's main checkout once the daemon's pull request is merged, or a campaign
checkout of a build tag).

```bash
uv run --frozen python scripts/install_worker_units.py --dry-run
uv run --frozen python scripts/install_worker_units.py --enable
systemctl --user start scenelab-thermal.service            # GPU log only; safe beside a pilot chunk
```

| Unit | What it does | Started |
|---|---|---|
| `scenelab-x11.service` | `Xtigervnc :2` with XFCE. Since 25 Oct: no log file (the journal), no VNC TCP port, a 0600 Unix socket behind VncAuth, the existing `:2` cookie, XFCE off the GNOME session's Wayland and D-Bus; it leaves a running `:2` alone | at boot |
| `scenelab-campaign.service` | `scenelab daemon run`: boot recovery, then benchmark chunks under the worker lock | at boot; by hand with `systemctl --user start` once a campaign file is in place |
| `scenelab-integrity.timer` | `scenelab integrity-report --verify-evidence` at 07:30 every day | at boot |
| `scenelab-thermal.service` | `nvidia-smi` every 30 s into `~/.local/state/scenelab/daemon/thermal.csv` | at boot, or now |
| `scenelab-mirror.timer` | `scenelab mirror run` every night at 03:30: the evidence mirror to `/data` (S3-B11) | at boot |

The daemon is idle without a campaign file in `~/.local/state/scenelab/daemon/campaigns/`, so enabling it
changes nothing until a campaign is booked. A `PAUSE` file in that directory's parent stops new chunks.

## 5. The G1b soak night

> **Cancelled on 2026-10-27 (DEC-60):** the soak and its 18:30 reboot will not happen. Sections 2 and 3 stay in
> force: they are what keeps the worker awake through Stage 3.1's unattended gate nights.

Booked with the carry-over lane, because the pilot owns W0–W4 nights (runbook rule 3). The pilot does
not run that night (00 §4).

1. **18:30** The operator reboots the worker (`sudo reboot`) after the carry-over lane confirms its last
   chunk ended. This applies 2.4 and proves that the X11 session, the daemon, the timer and the thermal
   log start at boot. After it: `systemctl --user status scenelab-x11 scenelab-campaign scenelab-thermal`
   and `DISPLAY=:2 XAUTHORITY=$HOME/.Xauthority xdpyinfo >/dev/null && echo ok` (a shell or unit that inherits the
   GNOME session's `XAUTHORITY` is refused by `:2`: set both variables, see `linux_setup.md` step 9).
2. **18:45** The manager runs the pre-flight, `scripts/g1b_soak.py preflight` (the runtime lock under the worker lock
   among its checks), and when every check passes enables the soak campaign with `--enable`. The campaign is the
   stage 3 harness (`campaign-v2`, 49 burn-in slots on two dev tasks, one slot per chunk, about US$1.15 of Claude
   Haiku 5.5 calls in the window), defined in `deploy/soak/g1b-2026-11-09/`; the steps are in
   [`g1b_soak_runbook.md`](g1b_soak_runbook.md) §3. (Until 23 Oct this step placed a stage 2 engineering-suite
   campaign on the offline model.)
3. **19:00 to 03:30** Unattended: chunks start until 03:00 and the last ends by about 03:30. S3-B07's kill-and-restart
   probes do not run inside it: they would interrupt chunks and restart the daemon, so they run at the Wed 4 Nov
   rehearsal (`g1b_soak_runbook.md` §2).
4. **Morning** The G1b reading is its own report over the window, written to its own directory
   (`scenelab integrity-report --since <date>T19:00 --until <date+1>T03:30 --verify-evidence --out-dir …`,
   `g1b_soak_runbook.md` §4); the 07:30 daily report holds the 18:30 reboot and fails its restart criterion by design.

## 6. Maintenance windows (Mon 30 Nov, Mon 4 Jan, Mon 8 Feb)

```bash
sudo apt-mark unhold $(apt-mark showhold)
sudo apt update && sudo apt full-upgrade
sudo reboot
```

Then, under the worker lock: the S0 smoke job and `scenelab runtime-lock --graphics-api Vulkan`
([`../linux_setup.md`](../linux_setup.md) step 9); if the lock changed, record new H1a and H2a handoffs.
Re-apply 2.2 with the package names of the new kernel and driver, listed by:

```bash
dpkg-query -W -f='${Package} ${db:Status-Abbrev}\n' | awk '$2=="ii"{print $1}' \
  | grep -E '^(nvidia-|libnvidia-|xserver-xorg-video-nvidia|linux-(image|headers|modules|generic)|unityhub$)'
```

and review the list before holding it. Mon 8 Feb (G7) also takes the disk image (07 §5.1).

## 7. Rollback

```bash
sudo rm /etc/apt/apt.conf.d/99scenelab-no-auto-upgrades
sudo systemctl enable --now apt-daily.timer apt-daily-upgrade.timer unattended-upgrades.service
sudo apt-mark unhold $(apt-mark showhold)
sudo systemctl unmask sleep.target suspend.target hibernate.target hybrid-sleep.target suspend-then-hibernate.target
sudo rm /etc/systemd/logind.conf.d/90-scenelab-unattended.conf
systemctl --user disable --now scenelab-campaign.service scenelab-integrity.timer scenelab-thermal.service scenelab-x11.service
```

`systemctl --user disable --now scenelab-x11.service` stops the `:2` desktop only if that unit started
it; never run it while a pilot chunk uses the display.
