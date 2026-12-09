# S3-B35: seed 66 after merging S3-B30's capture work (r3)

**Why it was run.** S3-B35's branch merged `ws-b/capture-rest`, PR #109 at `3587fef`. That PR brought:

* the canonical EXRs and label masks;
* the chase rig (a);
* the URP override (`UrpOverride`, `urp` in the receipt);
* the warm-up render.

Both PRs had changed `EpisodeCapture.cs`, `EpisodeRunner.cs` and `EpisodeTelemetryTests.cs`. The merge (`3ecd19c`) keeps both
lanes' behaviour. The constructor takes both `exposureEv` and `heldOutCamera`, and `WarmUp` looks cameras up in the placed
set, which includes the held-out camera.

**What was run.** The S3-B35 lane (an AI agent) ran this on the Linux worker on **2026-10-22, 13:17 to 13:28 AEDT**, under the
worker lock:

* Unity 6000.3.25f1 on Vulkan, RTX 3060 Laptop.
* The run worktree at `3ecd19c`, job script `e2-jobs/s3-b35-verify.sh`, unit `s3-b35-verify1`.

## The standing suite on the merged tree

`suite-r3`: `scripts/unity_v2_suite.py --playmode` on the reference apartment, with seed-only inputs. The suite passed:

| Stage | Result |
|---|---|
| build | passed (73.8 s) |
| EditMode | 51 of 51 |
| PlayMode | 22 of 22 (72.3 s) |

The PlayMode tests include:

* S3-B35's `Episode_AppliesTheEpisodeInputs` (the nominal form) and `HeldOutSwap_KeepsTheSpecsSpeedLimit_AndArrives`;
* the mover, mirror and replay tests;
* S3-B30's tests.

The receipt's `urp` shows the spec's 25 m and 2 cascades applied. The suite's files stay in the run worktree
(`var/unity-v2/suite-r3/`).

## Seed 66 on the three references

Seed 66 ran with the whole `EpisodeInputsV2` and `--dm1a-promoted`, through `Episode_AppliesTheEpisodeInputs`.

* **Passing.** All three are DVC-valid with no hard failure and no problem, so the controller-swap component is 1 on each.
  Seeds 44 and 55 were not re-run here, so `overall` and `jitter_only` in `heldout_dry_run.json` read "replays missing";
  r2 holds them.
* **Spawns.** Every first pre-roll row stands within 0.2 mm and 0.0005 degrees of `effective_spawn`.
* **Capture.** Each launch has 141 shots: 9 canonical triplets (with #109's EXR and mask), 9 canonical probes, 61 stream-A,
  31 stream-B and **31 held-out** (`probe_heldout`). The URP override applied the spec's shadow distance: 25 m in the
  apartment, 40 m in the yard.

| Reference | Arrival (s) | DM1a on the held-out camera | DM1a on stream B's camera | DM1b, every camera |
|---|---|---|---|---|
| apartment-jackal | 8.00 | unmeasured (walls' shadow) | unmeasured | 0.0 |
| apartment-humanoid | 2.94 | 0.935 (1 measured sample) | 0.940 | 0.0 |
| yard-jackal | 23.34 | 0.966 (5 measured) | 0.965 | 0.0 |

r2's DM1a values (0.45 to 0.77) were measured before #109. Then the shadow distance stayed at the asset's 50 m, the
catalogue's box was the caster proxy, and the Jackal's visual origins were misassigned. With #109 both robots clear the
plan's 0.6 on the held-out camera as on stream B.

## Files

* `heldout_dry_run.json`: the table, as in r2.
* `<reference>/summary.json`.
* `<reference>/seed_66/`:
  * `episode_inputs.json`, `episode_inputs_applied.json`, `episode_receipt.json` and `episode_check.json`;
  * `probe_b_vs_heldout_t10.png`.

`frames.json`, telemetry and probe PNGs stay in the run worktree (`var/unity-v2/heldout-r3/`). With #109's per-sample
caster lists, `frames.json` is 0.8 to 1.2 MB per launch, and r2 keeps a pre-merge copy of the held-out samples' matrices.
