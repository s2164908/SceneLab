# G1b night soak: runbook (Mon 9 Nov 2026)

> **Cancelled on 2026-10-27 (DEC-60).** The soak, its 18:30 reboot and the 4 Nov rehearsal will not happen: they
> served Study 1's campaign, which is retired. The page is kept as the record. The unattended settings it relied on
> are already in effect (lid and idle `ignore` since the reboots of 17 and 18 Oct; checked again on 27 Oct).

Lane C, an AI agent, at the manager's request (23 Oct). This page covers S3-B06's acceptance (07 §4.1: "8 h night soak
passes the G1b criteria, including an X11 session that survives the night and a matching runtime lock in the morning")
and the G1b row of 07 §5.2. The 22 Oct rehearsal is the model: two daemon campaigns of the stage 2 harness, 702
launches, US$0. This soak runs the stage 3 harness, `scenelab campaign-v2`, under the same daemon.

**Who does what:**
- the operator reboots at about 18:30;
- the manager runs the pre-flight and enables the campaign;
- nobody touches the worker until morning.

**Fallback:** the soak can be repeated Wed 11 Nov, which is blocked in the pilot's nights too. If it cannot be made to
pass, FB6, attended operation (07 §1.3 row 2, RK20).

## 1. What runs

The definition is in `deploy/soak/g1b-2026-11-09/`, written by `scripts/g1b_soak.py build` and checked against the
script by a test. Its parts:

- **`campaign.json`, the daemon's campaign.** It is disabled until the pre-flight passes, and its settings are:
  - harness `v2`;
  - checkout `/home/user/Dev/projects/SceneLab`, the operator's main checkout, which the units run;
  - lane `s3-soak`;
  - display `:2`;
  - one slot per chunk;
  - window 19:00 to 03:30 with a 30-minute margin, so chunks start from 19:00 to 03:00 (8 h), and the chunk running at
    03:00 ends by about 03:30;
  - evidence and ledger in `/data/scenelab-evidence/g1b-soak-2026-11-09/raw`.
- **`config.json`.** Burn-in mode, so development tasks only, and the suite's `--shader-cache auto`. The design size is
  burn-in, and the served model must be `claude-haiku-5-5` (any other is ATTENTION).
- **`task_set.json` and `order.json`.** Two dev tasks, smoke 2's proven inputs: the dev Track R variant D15 on the
  canonical apartment, and the dev Track G apartment prompt. Seven pairs of blocks alternate:
  - a Track R block: precompute, A, B×3, MA-verdict, then B(k = 1);
  - a Track G block: MA, with its capture, the vision critic and six replays, then MA-1shot.

  That makes 49 slots. The same two tasks all night keep job times comparable, which the p90 drift criterion needs.
- **What the harness brings:**
  - the load watchdog for test launches and for builds;
  - the hang rule (a hang before load is infrastructure and is re-run; one that repeats is ATTENTION);
  - pid-tokened `QUEUE` lines;
  - the study-version stamp on every attempt row;
  - the daemon's held lock;
  - exit 3 as ATTENTION: the daemon pauses the campaign and writes `ATTENTION`.

**Projection** (`projection.json`, at the measured job times of smokes 1 to 3):

| | |
|---|---|
| Work queued | 11.2 h of lock-held time, so the queue outlasts the 8 h window and never empties (needed for the duty factor) |
| Jobs | 260 for all slots |
| Evidence | 13.3 GB for all slots |
| Model calls | 294 for all slots, US$1.62; **about US$1.15 inside the window** |

The spend is within the monthly guard under DEC-45. It still needs the manager's go when the campaign is enabled,
because model calls need it.

**Not in the soak.** Neither of these can share the worker with the soak:
- E2's warm-Library copy timing, asked for on the quiet soak night (HANDOFF row E3);
- the X4 probe (§4).

## 2. Before the evening

- **The main checkout is at main, with train (e) or later** (train (e) merged on 23 Oct as `a56747e3`). That brings the
  build watchdog, the Study 2 and 3b runners and this runbook, including §3's integrity fixes. It must also have
  `lane-c/g1b-soak-review`'s `scenelab-x11` unit (25 Oct). The installed unit comes from that branch, and the
  pre-flight's `units` check compares it with the main checkout's `deploy/systemd/`.
- **The campaign daemon is enabled and running** (`systemctl --user enable --now scenelab-campaign`, the manager's
  step before the Wed 4 Nov rehearsal). It has been disabled since the worker maintenance of 25 Oct (below), and the
  pre-flight's `units` check fails until it is active. `preflight --enable` does not start it: it only writes the
  campaign file.
- **The X4 probe has run at the Wed 4 Nov rehearsal** (S3-B07), with the worker booked and the daemon running from a
  checkout that has the harness's owner lock and `deploy/x4-probe/`. The run takes about 30 to 45 minutes (an estimate).
  It kills chunks and the daemon, so it never runs inside the soak's window:

  ```bash
  uv run --frozen python scripts/probe_x4_kill_restart.py --out artifacts/x4-under-daemon-2026-11-04
  ```

  Read `check.json`: `pass` is true when P1 (a second `campaign-v2 run` on a live campaign is refused, exit 2, and
  changes nothing), P2 (a chunk killed with SIGKILL: a `worker_fault` row, evidence in `aborted/`, the slot re-run) and
  P3 (the daemon's unit killed: the same, plus its `boot_recovery` event) all pass. Commit `check.json` under that
  directory and update the S3-B07 row. A failure means G1b is not signed. `--direct` runs P1 and P2 without the daemon
  and records P3 as not run; that is the first-run form, not the G1b check.
- **The pilot has no night left** (it finished 21 Oct), and no other daemon campaign is enabled. The pre-flight checks
  this.

**The worker maintenance of Sun 25 Oct and the restore of `:2` (lane C, an AI agent).**

- **13:19, the maintenance (the operator's ssh session):**
  - stopped and disabled `scenelab-campaign` and `scenelab-integrity.timer`;
  - stopped `scenelab-x11` (`:2`) and `remote-desktop-vnc` (`:3`) and removed their unit files;
  - purged TigerVNC, because `tigervncserver`'s log files grew on the root disk (F6 in the entry audit: 3.4 GB in three
    days), and with it `~/.config/tigervnc` (the VNC password file and `xstartup`);
  - moved `~/Unity` and `~/Backups` to `/data/home/user`, leaving symlinks. The runtime lock still verifies.
- **The effect:** every Unity launch exited 1 at the build in about 0.3 s. Lane B's job hit it at 13:42, and lane C's X4
  direct probe at 13:45: 3 `unity_crash` failures, then ATTENTION. That run is an environment failure, not a probe
  result. The pre-flight, run read-only, failed `units` and `gpu_display` and passed the other eight checks.
- **The restore (about 14:10, the operator's answer relayed by the manager):** the operator re-installed TigerVNC
  1.15.0+dfsg-2build1. Lane C then installed the new `scenelab-x11` unit (`install_worker_units.py --force`, without
  `--enable`), enabled and started it, and re-enabled `scenelab-integrity.timer`. `scenelab-campaign` stays disabled,
  and `:3` is the operator's. The unit:
  - runs `Xtigervnc :2` in the foreground. Its log and XFCE's output go to the user journal, which journald caps. No
    file is written.
  - opens no VNC TCP port (`-rfbport -1`) and no X TCP listener. The only viewer path is a Unix socket in the private
    runtime directory, mode 0600, behind VncAuth. No password file exists, and none was created.
  - uses the existing `:2` cookie in `~/.Xauthority`, and refuses to start without one.
  - keeps XFCE off the GNOME session's Wayland display and D-Bus. The first start showed XFCE's panel trying to attach
    to them.
- **Checks after the restore:**
  - `xdpyinfo` on `:2` answers with the home cookie and is refused without it;
  - `scripts/verify_runtime.py --lock config/runtime.lock.json` reports `valid: true`, run under the worker lock;
  - one Unity smoke job ran under the lock (`s3-lanec-x11-smoke-r1`; result in the S3-B06 ledger row).

**To restore `:2` again** (the same steps; only step 1 needs `sudo`):

1. The operator, in their own terminal:
   `sudo apt-get install -y tigervnc-standalone-server tigervnc-common tigervnc-tools`.
2. From a checkout with this unit, without `--enable` (which would also enable the campaign daemon):
   `uv run --frozen python scripts/install_worker_units.py --checkout /home/user/Dev/projects/SceneLab --force`.
3. `systemctl --user daemon-reload && systemctl --user enable --now scenelab-x11 scenelab-integrity.timer`.
4. `DISPLAY=:2 XAUTHORITY=$HOME/.Xauthority xdpyinfo | head -1` answers, and the same command with `XAUTHORITY=/dev/null`
   is refused.
5. `scripts/verify_runtime.py --lock config/runtime.lock.json` under the worker lock, then one short Unity suite
   under the lock.

## 3. Mon 9 Nov, evening

1. **About 18:30, the operator reboots.** This puts the logind drop-in into effect: lid and idle `ignore`. It also
   proves the boot start of `scenelab-x11`, `scenelab-campaign` and `scenelab-thermal`.
2. **The manager runs the pre-flight, read-only,** from the main checkout:

   ```bash
   cd /home/user/Dev/projects/SceneLab && uv run --frozen python scripts/g1b_soak.py preflight
   ```

   Every check must say `ok: true`:

   | Check | What it confirms | If it fails |
   |---|---|---|
   | `checkout` | It runs from the units' checkout, the harness has the build watchdog, and the definition files are there | Update main to train (e), then `uv sync` |
   | `harness` | The soak's schedule builds, and every slot has its runner | Read the error; the definition or the harness changed |
   | `units` | Every unit in `deploy/systemd/` is installed and identical to its rendering (`install_worker_units.py`). The boot units are enabled; x11, the daemon and the thermal log are active | `install_worker_units.py --force --enable`, then restart the unit |
   | `xauthority` | `XAUTHORITY=/home/user/.Xauthority` is in the campaign and integrity units' environment | Reinstall the units; `:2` refuses the GNOME session's cookie |
   | `logind` | The drop-in exists and the machine booted after it was written. logind reports `HandleLidSwitch`, `HandleLidSwitchExternalPower` and `IdleAction` as `ignore`. The five sleep targets are masked | Not valid without it. Ask the operator (OD-8) |
   | `gpu_display` | `nvidia-smi -L` lists the GPU, and `:2` answers with the home cookie | Restart `scenelab-x11`; check the driver |
   | `disk` | `/data` has the 50 GB floor plus the soak's 13.3 GB free | Free space first |
   | `queue` | No lane has an open `QUEUE` line, and the worker lock is free | Wait for, or ask, the lane named |
   | `daemon` | No `PAUSE` or `ATTENTION` file, the soak isn't paused, no other enabled campaign is unfinished, and `--out` has no ledger yet | Clear or answer each one; choose a new `--out` for a repeat |
   | `worker` | The integrity report's own checks, made under a fair turn on the worker lock: `config/runtime.lock.json` verifies (`Unity -version`), and no Unity process is running | Fix the runtime before the soak; the morning reading repeats this check |

3. **When every check passes,** the manager enables the campaign:

   ```bash
   uv run --frozen python scripts/g1b_soak.py preflight --enable
   ```

   The command repeats the checks, then writes the campaign, enabled, to
   `~/.local/state/scenelab/daemon/campaigns/g1b-soak-2026-11-09.json`. It never replaces an existing file without
   `--force`. The running daemon starts the first chunk at 19:00.

4. **About 19:10, look once.** These lines should appear: a `chunk_start` in `daemon/journal.jsonl`, `QUEUE` then
   `START s3-soak` in `worker-usage.log`, and the first attempt in the ledger. Then leave the worker alone.

## 4. Tue 10 Nov, morning: the G1b reading

The 07:30 timer writes the daily report over the 24 h before it, and that window holds the 18:30 reboot. Its "no
sleep or restart" criterion therefore fails by design. **The G1b reading is a separate report over the soak's
window**, written to its own directory so it doesn't overwrite the daily one:

```bash
cd /home/user/Dev/projects/SceneLab && uv run --frozen scenelab integrity-report \
  --since 2026-11-09T19:00:00+11:00 --until 2026-11-10T03:30:00+11:00 --verify-evidence \
  --out-dir ~/.local/state/scenelab/daemon/integrity/g1b-2026-11-10
```

Then **disable the soak.** About 3 h of slots are left by design, and the daemon would resume them the next night. Set
`"enabled": false` in its campaign file, or remove it.

**Which G1b criteria the report checks, and which need a person** (07 §5.2, G1b):

| G1b criterion | How | In the report |
|---|---|---|
| No OS sleep or restart events | **Automatic:** `journalctl` boots and sleep entries in the window | `criteria.no_sleep_or_restart` |
| No orphaned Unity processes | **Automatic:** a fair turn on the worker lock, then the editor's processes | `criteria.no_orphaned_unity` |
| ≤ 5 % throttled thermal samples | **Automatic:** `daemon/thermal.csv`, HW slowdown and thermal reasons | `criteria.thermal_throttle_le_5pct` |
| p90 job-time drift ≤ 10 % | **Automatic:** the first against the last third of the window's runs (at least 6; about 20 are expected) | `criteria.p90_drift_le_10pct` |
| All evidence verifies | **Automatic,** since this branch: each completed v2 attempt's run record re-hashes to the sha256 its ledger row recorded. Every record also recomputed when its slot ended, or the slot failed as `harness_defect` | `criteria.evidence_verifies` (`evidence.v2_records`) |
| The X11 session survives the night | **Automatic:** `:2` answers, and its server was running when the window opened | `criteria.x11_survived` |
| The runtime lock matches in the morning | **Automatic:** `verify_runtime` on `config/runtime.lock.json` under the lock | `criteria.runtime_lock_matches` |
| (No chunk interrupted) | **Automatic:** the daemon's journal | `criteria.no_interrupted_chunk` |
| X4 re-checked under the daemon | **A person:** lane C's `scripts/probe_x4_kill_restart.py` at the Wed 4 Nov rehearsal (§2), never inside the window. Not in the report | `check.json` in `artifacts/x4-under-daemon-2026-11-04/` |
| First duty-factor reading u | **Automatic figure, recorded by a person:** `daemon.duty_factor` over the window. The queue outlasts the window, so no empty-queue time needs excluding. The manager records it at G1b (07 §6.3) | `daemon.duty_factor` |
| Each engineer's velocity ≥ 70 % | **A person:** not the soak (07 §4.3) | — |

**Also read, and record in the G1b note:**
- the v2 section's infrastructure failures by reason, editor hangs per attempt, and ATTENTION count (`campaigns[0]`).
  Hangs are infrastructure and are re-run; the soak's criteria do not require zero. Lane C's trend runs about 0.3 % a
  launch (`artifacts/editor-hangs-r1/`), so one or two are expected in the night's roughly 600 launches;
- the morning summary (`morning_summary_2026-11-10.md`);
- the spend, `scripts/monthly_spend.py`.

**Before this branch,** a v2 campaign broke the reading in two ways. The morning summary raised `KeyError` on a v2
section, which has no cap-bound rate. And "evidence verifies" passed vacuously, because v2 runs are not in the stage 2
database whose jobs it re-hashed. Both are fixed and tested (`tests/ops/test_integrity.py`).

## 5. If something goes wrong in the night

- **ATTENTION** (exit 3, or a repeated infrastructure failure): the daemon pauses the soak and writes
  `~/.local/state/scenelab/daemon/ATTENTION`. The night's figures still count up to that point. The G1b reading notes
  the cause; a pause for a model or infrastructure reason means a repeat on Wed 11 Nov.
- **A reboot or sleep in the window:** the criterion fails, and the soak repeats on Wed 11 Nov after the cause is
  fixed.
- **Nothing ran:** check `campaigns/`, `paused/` and `PAUSE`, and the daemon's log
  (`journalctl --user -u scenelab-campaign`).
