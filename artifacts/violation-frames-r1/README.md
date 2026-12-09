# Violation-time frames: stream A's beauty frames on real Unity (r1)

Run on the Linux worker on **2026-10-22 from 22:14 to 22:42 local time**, under the worker lock, by lane C (an AI agent),
on the manager's decisions of the same evening. Environment: Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop
GPU.

- **Commit:** 6915abe (branch `lane-c/violation-frames`, from main 8781b66), in the detached run worktree
  `~/Dev/projects/SceneLab-runs/lanec-beauty`.
- **Suite:** `scripts/unity_v2_suite.py --spec ... --goal ... --catalogue ... --playmode`: the build, the EditMode suite and
  the whole PlayMode assembly in one launch, as the stage 3 dev executor runs a candidate. The first episode is captured.
- **Job script:** `scripts/s3-lanec-beauty-r1.sh` (copy of `~/.local/state/scenelab/lane-notes/e2-jobs/s3-lanec-beauty-r1.sh`).
- **Analysis:** every number below comes from `scripts/beauty_report.py` (copy here), which wrote `report.json`.
- **Kept here:** `frames/<run>.json` (each capture's `frames.json`), `runs/<run>.summary.json` (the suite's summaries), and
  `images/` (beauty frames at t = 6.0, 6.5 and 10.0 s, the probe at 6.0 s and the canonical chase frame at 10 s).

## Why

HANDOFF §7, "Ranker inputs fixed (PR #110)", point 2. The functional critic's and S\*-struct's violation-time frames
(`critic_bundle`) matched canonical times exactly, so a violation at, say, 6.2 s got no frame. The plan gives the vision
critic (in MA) and S\*-struct's push the frames *around* each violation's `t_first`:

- 03 §5.2: "The vision critic sees probe frames around 6.2 s."
- 03 §6.1 and §6.2: the vision critic in MA.
- 03 §6.2 (S\*-struct): its push includes the violation-time frames.
- 03 §10.1: the per-cell visibility rows.
- 04, the worked D3/D7 example: "chase probe frames around 9.5 s and 13.8 s".

The capture recorded stream A (chase, every 0.5 s) and stream B through the **probe renderer only**. Their pixels are the
main light's shadow, the fade and the cascade index (05 §11.1; contract §15), not a view, so there was nothing to show
between the canonical frames at 0, 10 and 20 s. Showing a probe as a frame was ruled out.

**Manager's decisions (22 Oct):**

1. Option A, the Unity side included: stream A also renders a beauty frame per sample.
2. The MA vision critic also gets violation-time frames, at most 4 beside the 9 canonical ones.
3. Each violation is bracketed by the stream-A samples just before and after it, each within one period.

## Runs

| Run | Spec, goal, catalogue | Robot | Build | EditMode | PlayMode | Capture problems |
|---|---|---|---|---|---|---|
| `apt-ref` | `catalogue/apartment_v1/reference/`, `catalogue/apartment_v1/catalogue.json` | Jackal | passed (61.5 s) | 59 of 59 (27.3 s) | 22 of 22 (72.0 s) | none |
| `yard-ref` | `catalogue/street_yard_v1/reference/`, `catalogue/street_yard_v1/catalogue.json` | Jackal | passed (61.1 s) | 59 of 59 (26.9 s) | 22 of 22 (72.5 s) | none |

The PlayMode assembly includes `Episode_AppliesTheEpisodeInputs`, which captures the session's first episode and now asserts:

- every stream's probe count;
- the beauty count of a stream marked `beauty` (stream A: 61) and 0 for the others;
- `/lighting/exposure/fixed_ev` and an image file on every canonical and `beauty_a` sample.

Samples per capture, both runs: `canonical` 9, `canonical_probe` 9, `probe_a` 61, **`beauty_a` 61**, `probe_b` 31.

**The beauty frame is the view, at the canonical frames' exposure.** At t = 10 s, the stream-A beauty frame (640 x 360) and
the canonical chase frame scaled to 640 x 360 differ by 0.83 levels in the apartment and 3.49 in the yard (mean absolute
difference on 0 to 255; the yard's asphalt texture loses detail in the downscale). The probe pass at the same step differs
from the beauty frame by 110 and 123 levels. `images/` shows both.

## Cost

| | `apt-ref` | `yard-ref` | main's code (the perturbed re-validation's captures, median and range) |
|---|---|---|---|
| Capture wall (the capture's own clock, `frames.json` `wall_seconds`) | 14.91 s | 14.99 s | apartment r3 8.11 s (7.54 to 11.77, 69 captures); yard r2 8.85 s (8.60 to 12.16, 30 captures) |
| `beauty_a/` | 12.1 MB (199 KB per frame) | 25.6 MB (420 KB per frame) | none |
| Whole capture directory | 49.2 MB | 69.3 MB | apartment 36.6 MB; yard 43.4 MB |
| Whole job directory | 56.0 MB | 72.4 MB | |

- **Wall.** ~~The beauty stream adds about 6 to 7 s of capture wall per job.~~ **Corrected 23 Oct
  (`artifacts/capture-cost-r1/`): about 4 s per launch (3.4 to 4.7 s, about 65 ms per frame).** The 6 to 7 s compared
  these two captures, each a job's first PlayMode launch, with medians made up mostly of later launches, and a job's first
  launch captures about 3 s slower than its later ones whatever the code. My estimate was about 1 s. It is a real cost
  against T14's 120 s warm-job target (05 §12.2).
  - The comparison captures are the perturbed re-validation's (`artifacts/apartment-validation-r3/` and
    `artifacts/yard-validation-r2/`, their run directories in `~/Dev/projects/SceneLab-runs/reval-run`). They ran one PlayMode test rather than the assembly, but the same capture
    otherwise, so only the capture's own clock is compared, not the PlayMode stage.
  - Not measured, a reading of the code: each beauty frame does an HDR render, a CPU readback, a per-pixel 2^EV and
    sRGB loop and a PNG encode. It also uploads the linear texture again (`SetPixels`/`Apply`), which only the canonical
    triplet's EXR needs. Skipping that upload for beauty frames is a cheap saving if T14 binds. (Measured 23 Oct: it
    saves about 0.3 s per job, with byte-identical PNGs; `artifacts/capture-cost-r1/`.)
  - FB4's first step ("stream A to 1 s") halves the cost, because the beauty frames follow stream A's period.
- **Size.** About 12 to 26 MB more per job. The plan's estimate of 60 to 150 MB per job (05 §12.2) still holds.

## What the roles are shown (on these captures)

`RunEvidence.frames(cid, None, [t])` on each real capture (both runs give the same labels):

| Asked for | Served | Note |
|---|---|---|
| 6.2 s | `chase_t6`, `chase_t6.5` | 640 x 360 beauty frames, `stream` A, `requested_t_s` [6.2] |
| 9.8 s | `chase_t9.5`, `chase_t10` | the 10 s sample is canonical, so the 1280 x 720 canonical chase frame stands for it |
| 13.84 s | `chase_t13.5`, `chase_t14` | |
| 31.0 s | nothing | more than one period after the last sample (30 s); `critic_bundle` says so in `violation_frames` |

The rules, the cell filters (fail-closed on each frame's own time) and the MA vision critic's cap (9 canonical + at most 4)
are in contract §15, "What the roles are shown". The 33 offline tests are in `tests/runs_v2/test_violation_frames.py`.
No prompt changed, so the L-gate reports and the canary were not re-run.

## The capture rule hash

`RULE["stream_a"]` gained `"beauty": true`, and the profile's stream entry `beauty`.

- **Before** (main 8781b66): `rule_sha256` = `d8de49ab6766294c24c2512d47ca8c35eaae28f99ac5786d99e957e3a7904186`
- **After** (this branch): `rule_sha256` = `377d8262078c0dcdca0453c374898803d46137426b094ca9fbc51f1f25228a81`

Capture profiles of these runs: apartment `25c4bdaf…`, yard `dcd438af…` (`runs/*.summary.json`).

`scripts/o7_lint.py hash` (S3-B36's drift check) warns that the capture rule moved from the frozen
`6c29d650…`, and that `contracts/v2/capture.py` changed since the freeze. Main had already drifted from `6c29d650…`
before this change, along with five other dependency files. This change moves no camera and leaves the probes as they
were, so L-sim's shadow-reference camera and DM1's inputs are unchanged. O7's report must still name the rule hash it
ran against.

## Operations note

The job's first launch (21:47) never queued. Tonight the soak daemon's chunks and the yard lane's jobs alternate on the
lock. A job that runs `scripts/worker_yield.py` waits for every `QUEUE` line and writes none of its own, so it would
have waited for ever: the case `yield_to_queued`'s docstring describes.

I stopped it by its exact unit name at 21:54, before it had queued or taken the lock, and relaunched it with
`yield_to_queued(lane, only_earlier=True)`. It then queued at 21:55 and ran at 22:14 (`apt-ref`) and 22:39 (`yard-ref`).

`scripts/worker_yield.py` has no `--only-earlier` flag. Adding one is a small ops follow-up.
