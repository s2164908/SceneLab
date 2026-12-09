# Editor hangs in stage 3, 16 to 23 Oct 2026 (r1)

Lane C, an AI agent, at the manager's request (23 Oct, after burn-in smoke 3 and lane B's flip runs). It is OD-14's
capacity evidence and the source of HANDOFF §7's hang figures. `summary.json` was written by
`scripts/editor_hang_scan.py` on 23 Oct at about 18:00, after lane B's flip runs ended (17:25).

## Method

- **Logs:** every Unity `editor.log` (build), `editmode.log` and `playmode.log` modified on or after 16 Oct under
  `~/Dev/projects/SceneLab-runs`, `/data/scenelab-evidence` and the session worktrees. Copies count once (by
  content), so a hung workspace's log saved into an aborted attempt's evidence is not counted twice.
- **The rule:** the suite's own (`scripts/unity_v2_suite.py`, `hung_before_load`).
  - A launch that did not exit normally is a **hang** when its log stalls at start-up: nothing after the last
    "Unloading N Unused Serialized files" but the kill's shutdown noise.
  - A test launch must also lack the load marker "[Project] Loading completed".
  - A launch that exited on its own (for example on "Scripts have compiler errors") is counted as abnormal, not as a
    hang.
- **Intervals:** exact (Clopper–Pearson) 95 %.
- **Split:** before and after 22 Oct 12:00, where the first scan placed the onset.

## Counts

6 hangs in 7,337 launches.

| Type | Before 22 Oct 12:00 | After |
|---|---|---|
| All | 1 / 5,579 = 0.018 % [0.000, 0.10] | 5 / 1,758 = 0.28 % [0.09, 0.66] |
| EditMode | 1 / 1,768 = 0.057 % [0.001, 0.32] | 1 / 490 = 0.20 % [0.005, 1.13] |
| PlayMode | 0 / 2,032 [0, 0.18] | 3 / 777 = 0.39 % [0.08, 1.12] |
| Build | 0 / 1,779 [0, 0.21] | 1 / 491 = 0.20 % [0.005, 1.13] |

The hangs:

| When | Type | Where |
|---|---|---|
| 18 Oct 15:27 | EditMode | E2's jm6 job (`SceneLab-runs/archive/2026-10-21/e2-jm6`) |
| 22 Oct 17:17 | EditMode | the audit lane's r3, apartment var-ramp15 |
| 23 Oct 09:46 | PlayMode | burn-in smoke 2, S\* |
| 23 Oct 11:06 | PlayMode | burn-in smoke 2 |
| 23 Oct 12:51 | Build | the audit lane's r4, yard var-humanoid (stopped by the 15-minute backstop) |
| 23 Oct 13:47 | PlayMode | r4, yard d2-control |

The 22 Oct 17:17 hang's own workspace was removed; it is counted from its saved copy, written at 17:35.

## Reading

- **Higher since 22 Oct noon, by about 15 times.** Given 6 hangs and equal rates, the window after noon, which holds
  24 % of the launches, would get 5 or more with probability 0.004. The split was chosen after seeing the hangs, so
  that p is optimistic.
- **Flat inside that window, not rising.**
  - Half-days: 22 Oct pm 1 of 678, 23 Oct am 2 of 857, 23 Oct pm 2 of 223.
  - Two or more of the 5 falling in the last half-day under a flat rate has probability 0.12.
  - There were none in the 128 launches after 13:47 (the 54 logs a train run copied since are counted once,
    under their originals).
  - Five events cannot show a trend either way.
- **By lane, after noon** (`groups_after_onset`):
  - the audit lane's re-validations: 3 of 465;
  - smoke 2: 2 of 82;
  - everything else: 0 of 1,211, including the 22 Oct soak rehearsals' 702.

  Too few to pin on a lane or a workload. The r3 and r4 hangs each followed that lane's own job, not a hand-over
  between lanes.
- **Every hung job passed when re-run.** No cause is identified. The rule (a hang before load is infrastructure and
  is re-run; ATTENTION when it repeats) and the load watchdog (EditMode 215 s, PlayMode 90 s) cover test launches.
  After this scan, builds got their own watchdog (the manager's option A): at 123 s, p99.9 × 1.5 of the 564 healthy
  builds' whole launch time since 16 Oct (p50 61.6 s, p99 73.1 s, p99.9 81.8 s), a build whose log still ends on its
  start-up unload is stopped as a hang (`LOAD_WATCHDOG_DERIVATION`, checklist §6 (r)).
- **For burn-in:** the projection's 0.22 to 0.5 % per test launch covers the measured rate. Builds add about 0.2 %,
  or about 0.3 more expected re-runs.

## Caveat on the denominators

They count only launches whose logs were kept. A workspace removed without a copy of its logs is not counted; hung
launches' logs are kept by the harness and by the lanes' re-run evidence. So the rates are, if anything, slightly
high.

## Reproduce

```bash
uv run --frozen python scripts/editor_hang_scan.py --out /tmp/summary.json
```

The output changes as runs are added or archives removed. This artifact is the 23 Oct state.
