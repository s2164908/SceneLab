# The keyed shader-cache store: S3-B32's shader-complete half, cross-scene validity, and the lock (r1)

Built and run on the Linux worker on **2026-10-23 from 03:15 to 05:12 local time**, under the worker lock, by lane C (an AI
agent), on the manager's request after `artifacts/first-launch-r1/` (every job's workspace starts without a `Library`, so
it compiles about 330 shader variants: about 3 s of capture warm-up and about 5 s of build launch). Environment:
Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU.

- **Code (b558636):**
  - `src/scenelab/workers/shader_cache.py`: key, `lookup` with a manifest check, `seed`, and publish-once.
  - `scripts/unity_v2_suite.py --shader-cache auto|off` (default `auto`) and `--shader-cache-store`.
  - Tests: `tests/workers/test_shader_cache.py` and `tests/unity_v2/test_suite_shader_cache.py`. The tests' store is
    isolated in `tests/conftest.py`.
- **Code (next commit):** `scripts/shader_cache_store.py list|verify`, with a test.
- **Run worktrees:** `lanec-cache` at a7c0165, for the cross-scene runs through `--library-seed`; `lanec-store` at
  b558636, for the store's own path.
- **Job scripts:** `scripts/s3-lanec-cache-r1.sh` and `s3-lanec-store-r1.sh`.
- **Analysis:** `scripts/cache_report.py`, which wrote `report.json`.
- **Per run:** `runs/*.summary.json` and `frames/*.timers.json`.
- **The store's entry:** `store_entry_bc1f2d2a.json`.

## 1. The store

**Key** (`CacheKey`). One cache per combination of:

- the Unity version and graphics API (from the runtime lock);
- the workspace's template hash as the first launch sees it (`template_sha256`, with any staged bytes copied in);
- the catalogue's hash (the bundle; one catalogue per family).

`key_id` is the first 32 hex digits of the key's canonical sha256.

**Storage.** `/data/scenelab-assets/shader-cache/<key_id>/` holds `entry.json` (the key, `cache_sha256` = the sha256 of
the file manifest, the manifest itself, and where and when it was built), `ShaderCache/` and `ShaderCache.db`.
`SCENELAB_SHADER_CACHE_STORE` overrides the location. Files are mode 0444 and directories 0555.

**Use.** With `--shader-cache auto` (the default), the suite seeds the fresh workspace's `Library` before its first
launch, the A02 import included.

- `lookup` recomputes the manifest every time; an entry whose files changed is not used.
- The first job of a key that passes publishes its workspace's cache: copied beside the entry's final place, renamed
  into it, then made read-only. An entry is never rewritten.
- The summary's `shader_cache` records the mode, key, `key_id`, store and whether the job was seeded, with
  `cache_sha256` or why not, and what it published.
- `UnityV2Executor` runs the suite with its defaults, so dev runs use the store with no change of their own. The
  campaign runner will call the same function.

**Never a failure.** A missing key, an entry that fails its manifest, a store that cannot be read or written, or any
error in the store code leaves the job unseeded, as before; the reason is recorded. `--library-seed` takes precedence,
and `off` neither reads nor writes. The tests cover each case.

## 2. Cross-scene validity: the key does not need the scene

Each run is a job's first PlayMode launch (`--seeds 11`, the capturing test `Episode_AppliesTheEpisodeInputs`), with the
workspace kept. "Compiled" counts the `Library/ShaderCache` files the job added beyond its seed (`EditorEncounteredVariants`
excluded). Every run: build passed, EditMode 59 of 59, PlayMode passed, no capture problem.

| Run | Scene (robot) | Seeded from | Compiled | Capture wall | Warm-up | Build launch |
|---|---|---|---|---|---|---|
| A | yard reference (Jackal) | nothing | 329 | 15.022 s | 3.543 s | 62.9 s |
| **B** | **yard D16** (Jackal) | A's cache | **0** | 12.102 s | 0.760 s | 56.4 s |
| **C** | **apartment D6** (Jackal) | the apartment reference's cache (`artifacts/first-launch-r1/` r3, same template) | **0** | 11.111 s | 0.790 s | 56.1 s |
| E | yard humanoid variant (A02 staged) | nothing | 329 | 14.899 s | 3.430 s | 16.9 s (+ the import launch) |
| **D** | **yard humanoid variant** (A02 staged) | **A's cache: another scene, another robot, unstaged** | **0** | 12.091 s | 0.769 s | 17.6 s (+ import) |
| S1 | apartment reference (Jackal), store `auto` | nothing: **published** `bc1f2d2a…` | 330 | 13.919 s | 3.522 s | 60.9 s |
| **S2** | **apartment D4** (Jackal), store `auto` | **the store** (`hit`) | **0** | 10.782 s | 0.801 s | 56.2 s |

- **No cross-scene seed compiled a single variant.** That covers B and C (another defect scene of the family), S2 (the
  same, through the store) and D (another scene and robot, from an unstaged workspace into a staged one). The key does
  not need the scene.
- **Byte identity, cross-scene (D against E).** On the kinematic A02, D's 189 images (canonical PNGs, EXRs and masks,
  `canonical_probe`, `probe_a`, `beauty_a`, `probe_b`) are **byte-identical** to the unseeded E's. The telemetry differs
  only in `metric_us`. On the Jackal scenes identity cannot be measured: the articulation's first physics step differs
  between fresh launches (`artifacts/capture-cost-r1/` §2).
- **The family, and so the catalogue, matters by one variant.** The yard reference compiles the same set as the apartment
  reference except one URP `Lit` variant: 10 in the yard, 11 in the apartment, from the apartment catalogue's materials.
  A cross-family seed would compile that one variant. The catalogue in the key already separates the families, so the
  family adds nothing to the key.
- **The staged avatar adds no variant** (E compiled the same 329 as A), so keying on the staged workspace's hash is
  conservative. A staged job's first run of its key compiles once and publishes. Keying on the template's own hash would
  let it hit the family's entry instead; a different staged asset could then compile a few variants (a partial saving,
  never a wrong image). I kept the conservative key.
- **The saving per job:**
  - capture wall about 2.8 to 3.1 s (seeded 10.8 to 12.1 s against 13.9 to 15.0 s);
  - build launch about 5 to 6 s on unstaged jobs (56.1 to 56.4 s against 60.9 to 62.9 s; launch times are rounded to
    about 5 s);
  - in all about 8 s per campaign job. The A02 jobs' import launch is not in the logged stages.

## 3. What the store holds now

`scripts/shader_cache_store.py verify` reports one entry, **ok**:

- `key_id` `bc1f2d2a56fb64431b85fbc96b343291`;
- key: Unity 6000.3.25f1, Vulkan, template `6742505b…` (UnityProjectV2 at b558636), apartment catalogue `c0ec94cc…`;
- `cache_sha256` `c5156cdc032a76510b0903e9ac2d93d4fe531bb2398c854ab493510965cac052`, 332 files;
- built from S1.

The yard's key fills on its next passing job. Every change to `UnityProjectV2/` is a new template hash and so a new key:
one compile, then hits. Old entries are never read again. A sweep can remove them when that matters; they are about 4 MB
each.

## 4. The lock: a proposal (nothing edited)

07 lists S3-B32's output as "Snapshot hashes in runtime.lock". **`config/runtime.lock.json` must not carry them:**

- Its sha256 (`1f2985d0…`) is the `runtime_lock_sha256` that `benchmarks/heldout_v1.lock.json` pins. Any edit breaks
  `freeze_heldout --check` and the pilot's provenance.
- `RuntimeLock` forbids extra keys (`extra="forbid"`), so older readers would reject a new one: the `pilot-v1` tag's code
  and stage 2's `verify-evidence`.
- It pins the stage 2 template (`UnityProject`), not `UnityProjectV2`.

**Proposed: a stage 3 runtime lock `config/runtime.v2.lock.json`**, as `models.v2.lock.json` sits beside the pinned
`models.lock.json`. It would be a new contract, written by a command, and it would hold:

- the facts the v2 suite already checks against `runtime.lock.json` (editor version and hash, GPU, driver, graphics API,
  packages lock);
- `UnityProjectV2`'s template hash;
- **`shader_caches`:** a list of `{key_id, key, cache_sha256}`, one per family key (and per staged set) the campaign uses;
- later, the full warm-`Library` snapshot hashes (the rest of S3-B32).

**Campaign mode (`--shader-cache locked`).** Seed only from an entry whose `cache_sha256` equals the pinned one, and
never publish. The reason is equal budgets across cells, not outputs: the outputs are byte-identical either way.

A job that compiles costs about 8 s more of worker wall, and KD7's per-cell worker-second caps and timeouts are measured
in it. So a missing or damaged pinned entry should be a stop-and-decide event (the daemon's `ATTENTION`) rather than a
silent compile. Dev runs and validations stay on `auto`.

The lock is written once the template and catalogues freeze (G1c, then G3 for Prereg-1). Every template change before
then is a new key, built by the next job.

**A smaller alternative** is `config/shader_cache.lock.json` alone, for the caches only, if the operator prefers not to
open a v2 runtime lock before the full snapshot exists.

## 5. Not done

- The full warm-`Library` snapshot, the rest of S3-B32 (1.75 GB, a copy of 4.5 to 12.4 s), which would also save the
  build launch's asset import.
- A `locked` mode, pending the lock decision.
- A sweep of old keys.
- The campaign runner's call. It does not run stage 3 jobs yet, and will call the suite or `shader_cache.seed`.
