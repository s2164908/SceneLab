# x4-probe-direct-r2: the X4 probe on the v2 harness, direct form (S3-B07; 25 Oct 2026)

Lane C, an AI agent. `scripts/probe_x4_kill_restart.py --direct` at `lane-c/x4-probe` 1db9e6eb, run as unit
`s3-lanec-x4-probe-r2`. It ran from a detached run worktree, on the restored `:2` display, and held the worker lock from
18:32:47 to 18:39:15. The work was four precompute-only dev Track R slots (`deploy/x4-probe/`): real Unity jobs, no
model call, US$0.

**Verdict: P1 and P2 pass. P3 was not run**, because the direct form has no daemon to kill; P3 is checked in the
daemon form at the Wed 4 Nov rehearsal. This is therefore not yet the G1b X4 check (`check.json`, `ledger_rows.json`).

- **P1, live owner.** While attempt `fb83914a` was live with its editor running, a second `campaign-v2 run` on the
  same campaign exited 2 with "owned by another campaign-v2 run: pid=3137569". The live run stayed in `runs/`,
  `aborted/` stayed empty, and the live run had no ledger row. That attempt then completed (186 s).
- **P2, chunk killed.** The chunk leading its own process group (pid 3147137) got SIGKILL at 18:36:04, about 2 s
  after it started.
  - Its build editor was already running: its `editor.log` starts at 18:36:04 and was last written at 18:36:05. The
    launch guard then stopped it, and no editor survived.
  - The next chunk recorded attempt `f52b24af` as `infra_failed`/`worker_fault` ("interrupted before it was
    recorded") and moved it to `aborted/`. Nothing wrote it afterwards.
  - The slot re-ran under `d396aaef`, which completed in 180 s.

**Finding (not an X4 failure).** The killed suite's Unity workspace (`var/ws/438c7a5c` in the run worktree) was left
behind. It belongs to a dead attempt, nothing writes to it, and the next chunk does not clean it up. On a campaign, a
killed chunk therefore leaves about one workspace on disk.

**The earlier direct run (13:45 the same day) was an environment failure, not a probe result.** The `:2` display had
been removed, so every build exited at once (`artifacts/x11-restore-r1/`).

The raw data stays on the worker: `/data/scenelab-evidence/x4-probe-direct-20261025t183247` (the ledger, the runs,
`aborted/`, the seeded roots and `chunks.log`).
