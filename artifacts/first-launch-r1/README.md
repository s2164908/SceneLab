# A job's first PlayMode launch: where its extra capture wall goes, and a byte-identical fix (r1 to r3)

Run on the Linux worker on **2026-10-23 from 01:51 to 03:05 local time**, under the worker lock, by lane C (an AI agent),
on the manager's request after `artifacts/capture-cost-r1/` found that a job's first PlayMode launch captures about 3 s
slower than its later launches, and that every campaign job is a first launch. Environment: Unity 6000.3.25f1, Vulkan,
NVIDIA GeForce RTX 3060 Laptop GPU.

- **Commits:** 6cf1ebc adds the capture's per-part timers (`frames.json` `wall_seconds_by_part` and
  `first_seconds_by_part`: the warm-up, the casters, each sample kind, and inside a canonical triplet its EXR encode and
  label mask; no image byte changes) and the suite's `--library-seed SRC=REL`. e505374 lets that option copy files.
  b902ee7 adds the option's tests.
- **Run worktree:** `~/Dev/projects/SceneLab-runs/lanec-first`.
- **Job scripts:** `scripts/s3-lanec-first-r1.sh` to `-r3.sh`.
- **Analysis:** `scripts/first_report.py`, which wrote `report.json`.
- **Timers:** `frames/*.timers.json`, the timer and problem fields of each capture's `frames.json`.
- **r1's shader cache:** `r1_shadercache_files.txt`, every file of the kept workspace's `Library/ShaderCache` with its
  mtime and size.

## 1. Where the 3 s goes: the capture's warm-up compiles five shader variants

**r1.** The canonical yard with the kinematic A02 humanoid (reproducible across launches, `artifacts/capture-cost-r1/`
§2), three fresh PlayMode launches in one job (`--seeds 11,22,33`, the capturing test `Episode_AppliesTheEpisodeInputs`),
and the workspace kept. Build passed, EditMode 59 of 59, PlayMode passed.

| Part (seconds) | Launch 1 | Launch 2 | Launch 3 |
|---|---|---|---|
| **capture wall** | **14.505** | **11.150** | **11.063** |
| **warm-up** (one beauty and one probe render per camera, before the first kept shot) | **3.947** | 0.848 | 0.820 |
| canonical (9 triplets; includes the EXR and mask below) | 3.746 | 3.556 | 3.536 |
| of which EXR encode | 1.342 | 1.352 | 1.327 |
| of which label mask (first mask render) | 0.696 (**0.216**) | 0.540 (0.064) | 0.539 (0.064) |
| beauty_a (61) | 3.025 | 2.964 | 2.952 |
| probe_b (31) | 2.054 | 2.041 | 2.024 |
| probe_a (61) | 1.134 | 1.141 | 1.142 |
| canonical_probe (9) | 0.589 | 0.590 | 0.580 |
| casters | 0.006 | 0.006 | 0.006 |

Of the first launch's extra 3.4 s, **3.1 s is in the warm-up** and 0.15 s in the first label-mask render. Every other
part costs the same in all three launches.

**Why.** Every job copies only `Assets`, `Packages` and `ProjectSettings` into a fresh workspace
(`workers/unity_cli.prepare_workspace`). It has **no `Library`**, so the editor compiles every shader variant it needs on
first use and caches it in the workspace's `Library/ShaderCache`.

In r1 the A02 import launch wrote 324 of the cache's 330 files (01:52:42 to 01:53:02). The first PlayMode launch wrote
five, at the capture's first renders, and the last launch rewrote `EditorEncounteredVariants`:

| Written | Shader (variant file) | Size |
|---|---|---|
| 01:54:17.7 | `ScreenSpaceAmbientOcclusion` | 19 KB |
| 01:54:20.4 | URP `Lit`, about 2.7 s after the SSAO entry: the bulk of the cost | 50 KB |
| 01:54:20.5 | `unity_builtin_extra` | 8 KB |
| 01:54:20.7 | `ShadowProbe` (the probe renderer) | 12 KB |
| 01:54:21.3 | `Unlit` (the label mask's passes) | 4 KB |

The import, build and EditMode launches never render with the beauty renderer's runtime keyword set (main-light shadows,
SSAO), the probe renderer or the mask material. The launch logs say nothing of it: the three launches' logs are the same
length and name no shader. The later launches of the same job find the five in the workspace's cache.

## 2. The fix: seed the workspace's shader cache (byte-identical)

**r2.** The same scene and test, one first launch, in a fresh workspace given r1's `Library/ShaderCache` and
`ShaderCache.db` (4.1 MB, 330 files) before its first launch (`--library-seed`). Build passed, EditMode 59 of 59, PlayMode
passed.

| | r1 launch 1 (unseeded) | r1 launches 2 and 3 | **r2 launch 1 (seeded)** |
|---|---|---|---|
| capture wall | 14.505 s | 11.150 / 11.063 s | **10.999 s** |
| warm-up | 3.947 s | 0.848 / 0.820 s | **0.824 s** |
| first label mask | 0.216 s | 0.064 s | 0.073 s |

- **Output.** All **189 of 189** images (canonical PNGs, EXRs and masks, `canonical_probe`, `probe_a`, `beauty_a`,
  `probe_b`) are **byte-identical** to r1's first launch. The telemetry differs only in `metric_us`, the per-step wall cost.
- **Nothing compiled.** The seeded job compiled no shader in any launch: the only cache file it wrote was
  `EditorEncounteredVariants`.
- **A further saving, approximate.** r1's import launch had compiled 324 files. The seeded job's import-to-first-launch
  span was about 11 s shorter than r1's (job wall less the logged stages, which are rounded to about 5 s). That saving
  would land in the build launch of a job that stages nothing.

## 3. The campaign-like case: the reference apartment (r3)

**r3.** The reference apartment: the Jackal, nothing staged, so the build launch does the import, as in a campaign job.
Two jobs, each one first launch of the capturing test:

1. **Unseeded,** the workspace kept.
2. **Seeded** with that workspace's own `Library/ShaderCache` and `ShaderCache.db`.

Both: build passed, EditMode 59 of 59, PlayMode passed.

| | Unseeded | **Seeded** | Difference |
|---|---|---|---|
| capture wall | 14.022 s | **11.602 s** | **−2.42 s** |
| warm-up | 3.552 s | 0.843 s | −2.71 s |
| first label mask | 0.201 s | 0.063 s | −0.14 s |
| every other part | | | within ±0.1 s |
| build launch (rounded to about 5 s) | 61.7 s | 56.2 s | about −5 s |
| EditMode and PlayMode launches | 27.0 and 41.8 s | 27.0 and 41.9 s | none |
| shader cache files compiled during the job | 331 | **0** (only `EditorEncounteredVariants` rewritten) | |

On a campaign-like job the seeded cache saves about **2.4 s of capture wall plus about 5 s of the build launch**, roughly
7 s per job. The build-launch figure is uncertain to about 5 s.

PNG identity cannot be measured on the Jackal, whose first physics step differs between fresh launches
(`artifacts/capture-cost-r1/` §2). r2 measured it on the A02 yard: 189 of 189 byte-identical. A cached variant is the
same compiled program, so the renders are the same.

**Not tested:** a cache seeded from a different scene of the same family. In r2 and r3 each cache came from the same
scene. A family snapshot built from one reference job may leave a few variants that other scenes' materials use to be
compiled on first use (a partial saving, never a wrong image).

## 4. Proposal, and how it relates to S3-B32

**There is no byte-safe template-side fix that saves the time.** A larger warm-up or a `ShaderVariantCollection`
prewarm only compiles the same variants earlier in the same launch, in a workspace that still has no cache. Dropping
variants (SSAO in the beauty renderer, say) changes the images.

**The cheapest fix is on the job side: seed each job's workspace with a shader cache** (`Library/ShaderCache` and
`ShaderCache.db`, about 4 MB) taken from a reference job of the same template and catalogue bundle. The 3 s is the
"shader-complete" half of S3-B32's warm snapshot (05 §12.2: "a warm, shader-complete Library snapshot per (template,
bundle), identical across cells, is mandatory"). It is **separable** from the full snapshot:

| | Shader cache only | Full warm `Library` (S3-B32) |
|---|---|---|
| Size and copy time | 4 MB, negligible | 1.75 GB, 4.5 to 12.4 s (S3-B03) |
| Saves | the capture's 2.4 to 3.5 s, plus the import's shader compiles (r3 about 5 s in the build launch; r2 about 11 s) | that, plus the asset import in every build launch |
| Risk | a stale cache recompiles; it does not break | the same, plus `Library` state beyond shaders |

Either way the cache must be keyed like a snapshot: Unity version, graphics API, the template and the catalogue bundle.
Its hash belongs in `runtime.lock` (S3-B32's acceptance), and it is rebuilt when one of them changes. Unity validates
cache entries by shader hash, so a cache that no longer matches costs only a recompile.

**What is in this branch.**

- **Template:** only the timers. They are diagnostic and never read by a gate. I propose keeping them, because they let
  every capture state its own cost; they need your OK.
- **Suite:** the trial option `--library-seed`.
- **Not done:** no change to `UnityV2Executor` or the campaign runner. Where the seed comes from (a reference job per
  family, kept with the snapshot) is S3-B32's design.

**A smaller lever, not taken.** Even a warm launch spends about 0.8 s in the warm-up: six renders with full readbacks,
added on 22 Oct because the session's first render by request came out dark. A warm-up without readbacks may keep the
fix and save part of that. That is not byte-safe without a test of the first frame, so it is not done here.
