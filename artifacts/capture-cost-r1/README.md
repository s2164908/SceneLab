# The beauty stream's capture cost: the linear-texture saving, PNG identity, and a corrected cost (r1, r2)

Run on the Linux worker on **2026-10-22 23:07 to 2026-10-23 01:30 local time**, under the worker lock, by lane C (an AI
agent), on the manager's request of 22 Oct. Environment: Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU.

**What changed (commit 241aad2).** `EpisodeCapture.RenderBeauty(keepLinear)` re-uploads the linear readback
(`SetPixels`, `Apply`) only for the canonical triplet, whose EXR needs it. A stream's beauty frame (`beauty_a`) is
encoded from the same pixel array and destroys the readback at once.

- **Before:** 6915abe, the beauty stream as merged in PR #117, in run worktree `~/Dev/projects/SceneLab-runs/lanec-beauty`.
- **After:** 241aad2, in `~/Dev/projects/SceneLab-runs/lanec-cost`.
- **Job scripts:** `scripts/s3-lanec-cost-r1.sh` and `-r2.sh`.
- **Analysis:** `scripts/cost_report.py`, which wrote `report.json`.
- **Suite summaries:** `runs/`.

## Runs

| Run | Commit | Spec | Mode | Build | EditMode | PlayMode |
|---|---|---|---|---|---|---|
| `apt-before-x3`, `apt-after-x3` | before, after | reference apartment (Jackal) | `--seeds 11,22,33`, the capturing test `Episode_AppliesTheEpisodeInputs` | passed | 59 of 59 | passed, 3 launches |
| `apt-after-full` | after | reference apartment | `--playmode`, the whole assembly (as `violation-frames-r1`) | passed | 59 of 59 | 22 of 22 |
| `yard-before-x3`, `yard-after-x3` | before, after | reference yard (Jackal) | as the apartment's | passed | 59 of 59 | passed, 3 launches |
| `yard-after-full` | after | reference yard | `--playmode` | passed | 59 of 59 | 22 of 22 |
| `canon-before`, `canon-after` (r2) | before, after | canonical yard, A02 humanoid staged | `--seeds 11`, the capturing test | passed | 59 of 59 | passed |

Each "before" job ran immediately before its "after" job, to keep the worker's load alike. Every capture has 61
`beauty_a` frames and no problem.

## 1. The saving: about 0.3 s per job, under 2 s

Capture wall is the capture's own clock (`frames.json` `wall_seconds`):

| Pair | Before | After | Saved |
|---|---|---|---|
| apartment, launch 1 / 2 / 3 | 15.089 / 11.805 / 11.720 s | 14.672 / 11.534 / 11.539 s | 0.42 / 0.27 / 0.18 s |
| yard, launch 1 / 2 / 3 | 16.277 / 13.112 / 12.762 s | 15.788 / 12.501 / 12.719 s | 0.49 / 0.61 / 0.04 s |
| apartment, full assembly (before: `violation-frames-r1`) | 14.913 s | 14.914 s | 0.00 s |
| yard, full assembly (before: `violation-frames-r1`) | 14.989 s | 14.927 s | 0.06 s |
| canonical yard, A02 (r2) | 13.245 s | 14.070 s | −0.83 s |

**Skipping the re-upload saves about 0.3 s per job.** The median over the six back-to-back pairs is 0.34 s (mean 0.34 s).
Over all nine pairs the median is 0.18 s, from −0.83 to +0.61 s. That is **under 2 s**, and a single pair cannot
resolve it from launch noise: r2's after-launch was 0.8 s slower.

## 2. PNG identity: byte-identical

r1 could not show identity. In every Jackal pair the robot's telemetry differs from the first pre-roll row (t = −2.0,
13 to 14 columns besides `metric_us`): the articulation's random first physics step (HANDOFF §7). So even the canonical
frames, whose code did not change, differed (0 of 9 identical in the apartment).

r2 used a scene that reproduces across fresh launches: the canonical yard with the kinematic A02 humanoid and no dynamic
prop. Its two launches differ only in `metric_us`, the per-step wall cost. Their frames:

| Kind | Frames | Byte-identical |
|---|---|---|
| `beauty_a` | 61 | **61** |
| `canonical` (PNG) | 9 | 9 |
| `probe_a` | 61 | 61 |

So the `beauty_a` PNGs are **byte-identical** before and after. That was expected by construction: the PNG is encoded
from the same `display` array either way, and only the unused linear texture's upload was dropped.

## 3. Correction: the beauty stream costs about 4 s per launch, not 6 to 7 s

`artifacts/violation-frames-r1/README.md` reported "about 6 to 7 s" per job. That compared r1's two captures, each a job's
**first** PlayMode launch, with medians made up mostly of **later** launches.

Within one job, the first launch's capture is about 3 s slower than the later ones. It is the same in main's captures,
which have no beauty stream (`artifacts/apartment-validation-r3/`, `artifacts/yard-validation-r2/`; run directories in
`~/Dev/projects/SceneLab-runs/reval-run`):

| | First launch (seed 11) | Later launches (seeds 22, 33) |
|---|---|---|
| main's code, apartment (23 jobs) | 11.07 s | 8.01 / 8.03 s |
| main's code, yard (10 jobs) | 11.55 s | 8.72 / 8.71 s |
| beauty stream (before), apartment | 15.09 s (14.91 s in r1) | 11.81 / 11.72 s |
| beauty stream (before), yard | 16.28 s (14.99 s in r1) | 13.11 / 12.76 s |

Like for like, **the beauty stream costs 3.4 to 4.7 s per launch, about 4 s**, or about 65 ms per frame. The
correction is made in the violation-frames README, HANDOFF §7 and the S3-B30 ledger entry.

## 4. A larger lever than the upload

**A job's first launch captures about 3 s slower than later launches, with or without the beauty stream.** A
campaign job is a single launch, so every job pays it.

Not measured here: the later launches of a job reuse the workspace's warm `Library` and editor state from the first.
So the extra 3 s plausibly belongs with the warm-snapshot work (S3-B32, TP2) rather than with the capture code.
The capture's own warm-up (`EpisodeCapture.WarmUp`, one beauty and one probe render per camera at the canonical size)
does not remove it.

Two cheaper levers on the beauty stream itself stay as they were:

- FB4's first step ("stream A to 1 s") halves it.
- The per-pixel 2^EV and sRGB loop (three `LinearToGammaSpace` calls per pixel, 230,400 pixels) is probably the frame's
  largest CPU step (not measured). It could be replaced by a GPU blit or a lookup table, but that is not obviously
  byte-identical (not done).

## Operations note

r1's second launch waited in `worker_yield --only-earlier` from 23:11 to 23:50. The soak daemon re-took the lock after
each chunk without yielding, so a polling dev-run candidate queued at 23:01 never got in, and this job waited behind it.

The manager wrote the daemon's `PAUSE` file at 23:41. The daemon's fair turn (S3-B06, PR #118) fixes the cause.
