# x4-probe-direct-r3: the X4 probe's direct form, with the workspace reclaim (S3-B07; Mon 26 Oct 2026)

Lane C, an AI agent. `scripts/probe_x4_kill_restart.py --direct` at `lane-c/study2-inventory` f31e4d2f, which includes
`lane-c/recover-workspaces`. It ran as the timer unit `s3-lanec-x4-probe-r3` from a detached run worktree on `:2`,
holding the worker lock from 09:00:00 to 09:05:33. The work was four precompute-only dev Track R slots: real Unity, no
model call, US$0. `var/ws` was emptied first: r2's leftover workspace went to
`SceneLab-runs/archive/2026-10-26/lane-c/`.

**Verdict: P1 and P2 pass again. P3 was not run** (the direct form has no daemon; P3 runs at the Wed 4 Nov rehearsal).
`check.json`, `ledger_rows.json`.

- **P1, live owner.** While attempt `830b845c` was live with its editor running, a second `campaign-v2 run` exited 2,
  naming the owner. Nothing it owned changed.
- **P2, chunk killed.** The chunk (pid 103197) got SIGKILL at 09:02:47, about 2 s in, with its build editor started.
  - No editor survived.
  - The next chunk recorded `f0b17e28` as one `infra_failed`/`worker_fault` row and moved it to `aborted/`. Nothing
    wrote it afterwards.
  - The slot re-ran under `112be4b6` and completed.

**The workspace reclaim works on the worker** (the finding of r2, fixed on `lane-c/recover-workspaces`):

- The killed suite's workspace `ca3cf963` had recorded the attempt in its marker (`"attempt": "f0b17e28-…"`).
- The recovering chunk copied that marker and the workspace's `out/` logs (`editor.log` 6,371 bytes, starting "Unity
  Editor version: 6000.3.25f1"; `build.process.log` empty) into `aborted/f0b17e28-…/workspaces/ca3cf963/`, then
  removed the workspace.
- The row names it: `workspaces_reclaimed: ["ca3cf963"]`, with `evidence_bytes` 6,663 including the copies.
- No workspace was kept (its writer, pid 103227, was gone).
- `var/ws` was empty after the probe. In r2 the killed suite's workspace had stayed behind.

The raw data stays on the worker: `/data/scenelab-evidence/x4-probe-direct-20261026t090000`.
