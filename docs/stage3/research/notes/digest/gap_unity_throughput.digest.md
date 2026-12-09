# DIGEST: gap_unity_throughput.md (Unity job throughput, persistent editor, unattended operation)

Source note written 2026-10-15 for plan files 03, 05, 06, 07. Arithmetic script: `scratchpad/calc/throughput.py`. Tags kept from the note: `[V Ux]` = verified (page fetched 2026-10-15), `[sec]` = secondary/search/forum, `[rec]` = recalled, unchecked, `[inf]` = the note author's judgement or calculation, `[notes]` = SceneLab local notes.

## 0. Bottom line (note, top) [inf]
1. **Unattended overnight operation is the biggest lever.** Going from 20 to 45 worker-h/week is a 2.25x gain, more than all Unity levers combined.
2. **Warm Library snapshot** is the only Unity lever with measured evidence: 150 s -> 70 s/job [notes: docs_status S0]. Today it is only an option. A least-squares fit to the 4 real Stage 2 runs gives **~149 s/job** (and 43 s/call). So either production skips the snapshot, or **~80 s of per-job overhead sits outside the editor**. Measure this first.
3. **F cannot fit the 60-min wall cap through faster Unity jobs.** It makes 70 calls x ~50 s = 58 min. The F cap is a decision about model latency and cap policy.
4. **A cold job for a new family breaches `job_timeout_s = 165`** at +20 s. New families therefore need assets pre-baked into the template plus a warm, shader-complete Library snapshot. The alternative is a larger timeout with a matching rise in `unity_worker_s`.
5. **A persistent editor is for exploration only**, through an owned command server with a closed command set and no `eval`. Do not use the beta Unity CLI/Pipeline. Do not use the AI Assistant MCP server, which is deprecated.

## 1. Baseline facts (note §1) [notes: stage2_map §1, §6; plan §3]
- A job is 3 batch launches: build, then EditMode tests, then PlayMode tests with GPU capture.
- Job time: **149.98 s cold, 70.22 s warm** (warm used `--warm-library`). A warm persistent workspace running only the PlayMode capture takes **~30 s**.
- Shader compilation is synchronous (`m_AsyncShaderCompilation = 0`).
- `run_smoke` fails any launch that changes the `Assets`/`Packages`/`ProjectSettings` hashes. It does **not** hash Library.

## 2. Lever table (note §1)
| # | Lever | Saving/job | Key evidence | Invariant risk / fix | Confidence |
|---|---|---|---|---|---|
| L1 | Warm Library snapshot copied into each disposable workspace | ~80 s (150->70); 0 if production already uses it | Measured S0 [notes]; Library "behaves like a cache folder" [V U8] | Library is outside `template_sha256`, so a stale snapshot could silently change imports. Fix: pin `library_snapshot_sha256` per (template, asset bundle), rebuild it on every template change, keep it identical across conditions [notes: eval_methodology §2.4]. External-SSD copy cost unmeasured | High (saving); medium (whether in use) |
| L2 | Pre-bake admitted assets (FBX, glTF, textures) into a per-family template, then snapshot it | Avoids an unmeasured per-job import, possibly tens of s or more [inf] | Imported data lives in Library [V U8]; an import inside a job writes `Assets`, which `run_smoke` rejects [notes] | Strengthens invariants: each bundle version = pinned template hash; agents choose catalogue IDs instead of importing | High (policy); low (numbers) |
| L3 | Shader-complete snapshot: run each family's reference capture before snapshotting; keep compilation synchronous | 0–30+ s on jobs that hit new variants [inf] | Editor compiles variants on demand and caches them in `Library/ShaderCache`; compiling all "can take a very long time" [V U11]; `ShaderVariantCollection.WarmUp` "fully supported on DX11" [V U12]; `ShaderUtil.anythingCompiling` exists [V U13] | None; moves the cost into the bake | Medium |
| L4 | Decouple the 30 s episode from wall clock: `Time.captureDeltaTime`, or `Physics.simulationMode = Script` + `Physics.Simulate` | Up to ~15–25 s if the episode is real-time today [inf] | With `captureDeltaTime` set, time advances "regardless of real time" [V U14]; Script mode simulates "when you call Physics.Simulate" [V U15]. **SceneLab's current stepping is unknown** | Changes the evidence contract, so it must land **before preregistration**; should improve determinism | Low until checked |
| L5 | Fewer launches: one `-executeMethod` launch that builds, runs tests via the test-runner API, exits via `EditorApplication.Exit` | 10–25 s per launch removed [inf] | `-executeMethod` runs when the project opens [V U1]; `-quit` "is not supported while tests are running" [V U5]; `EnterPlaymode` exists and takes effect after the frame's scripts finish [V U6, U7]. **`-executeMethod` + `-runTests` together is unverified**; `TestRunnerApi` members [rec] | Same Job Object and workspace; statics carry over from build to tests; NUnit XML and exact-test-name verification must stay unchanged | Medium (saving); low (mechanism) |
| L6 | Enter Play Mode options (domain/scene reload off) | <= ~5 s per one-shot launch [inf] | Settings exist; domain reload "time-consuming"; statics persist when off [V U2–U4]. **No page says whether batch PlayMode `-runTests` honours it** [V absence U2, U5] | In ProjectSettings, so bake it in, never set it at runtime; can leak static state | Low |
| L7 | Unity Accelerator | ~0 on top of L1 [inf] | "caching proxy agent that keeps copies of a team's imported assets", one LAN [V U9]; flags exist [V U1] | Adds an unpinned service and cache outside the runtime lock | Medium: **reject** |
| L8 | Flag A/B: `-noUpm`, `-disable-assembly-updater`, `-standbyWorkerCount 0`, `-nographics` (build and EditMode only) | Seconds each [inf] | `-noUpm` disables UPM; skipping the assembly updater can cause "hard-to-track compile or runtime errors"; standby import workers default to 2; `-nographics` skips GPU init [V U1] | `-noUpm` may break package loading but removes egress (helps DEC-4). **Never `-nographics` on capture launches** | Low |
| L8' | Flag policy: `-accept-apiupdate` at template bake only; add `-timestamps`; audit `-quitTimeout` | Correctness and measurement, not speed | Without it the API Updater does not run in batch mode, which "might lead to compiler errors"; `-timestamps` stamps each log line; `-quit` waits up to **300 s** for pending async tasks [V U1] | An updater run inside a job may rewrite `Assets`, which fails `run_smoke` | High |
| L9 | Defender folder exclusions for the workspace and snapshot folders | Unmeasured [inf] | Exclusions cover real-time scanning only; a process exclusion skips every file the process opens [V M4]; Dev Drive cannot be on a removable/hot-pluggable SSD and needs >= 50 GB [V M5] | Security trade: exclude folders, **not `Unity.exe`**; scan third-party assets at bake time | Medium |

**What dominates [inf, §4 model].**
- At 70 s/job, Unity is ~40% of campaign time and model calls ~60%. At 150 s/job, Unity is ~67%.
- Even with free Unity jobs, D needs >= 33 min and F >= 58 min.
- Model-side levers that also bind the cap: run the 3 vision trajectories under the existing concurrency of 2; lower reasoning effort; cap output tokens.

## 3. Persistent-editor assessment (note §2)
| Option | Status | Per-iteration time | Risk | Verdict |
|---|---|---|---|---|
| **Unity CLI + Pipeline package** | "Unity CLI is free and in beta"; Pipeline "experimental" [V U17; sec U19 `0.5.0-exp.1`]. 1.0.0-beta.13 shipped **7 Oct 2026**; installer takes the latest beta "until the CLI has a stable release" [V U18]. Controlling an Editor needs an authenticated session [V U17] (browser OAuth, keyring [sec U19]). Localhost HTTP+JSON [V U16, U17]. `unity eval` should be treated "like remote code execution" [V U17]. No Unity AI subscription needed [V U16]. **Not stated anywhere:** Personal eligibility, batch-mode support, terms [V absence] | ~30–45 s [inf] | High: the package changes the template `Packages` hash; `eval` conflicts with DEC-4; a Unity-account credential sits on the worker; 13 betas in ~2 months means churn across a 10-week campaign | **Do not adopt** |
| **AI Assistant MCP server** | **Deprecated**; the `unity mcp` CLI command replaces the in-Editor server [V U16]. Previously needed a Unity Cloud project and an AI subscription [V U21] | n/a | n/a | **Reject** |
| **Owned command server**: long-lived `-batchmode -executeMethod ...CommandServer.Start` without `-quit`, GPU on, same Job Object, named pipe ACL'd to the worker account | Built from documented pieces [V U1–U7]. Editor stays up without `-quit`; a blocking loop starves `EditorApplication.update` [sec U23]. A community MCP bridge disables domain reload during PlayMode tests "to keep the MCP bridge alive" [sec U22] | ~30–40 s (measured 30 s capture + rebuild) vs 85 s per warm fenced job; ~10–15 s with L4 [inf] | Medium: state leaks between iterations (statics, scene residue, warm ShaderCache), so **recycle the editor every N iterations**; >= **2.8 GB RSS** resident; never run beside a fenced job (RAM, GPU timing, one Personal seat; the seat rule is [rec]) | **Adopt for interactive refinement only** |

**Contradiction resolved.** `prior_work_scene_generation.md` §2.5 summarises the 11 May 2026 blog post (U21), which shows no deprecation. `unity_mechanics.md` §0 reflects the later docs page (U16), which declares the server deprecated. **§0 is current.** Third-party MCP packages are reported unaffected [sec].

**Exploration-only protocol [inf].**
1. Use a separate exploration template with its own hash, adding only the server and the Enter Play Mode setting.
2. Use a closed, typed command set: `apply_spec`, `run_episode(seed)`, `status`, `reset`. It runs on the same deterministic `SceneBuilder`, with no code execution and no YAML.
3. Tag manifests `evidence_origin = exploratory`. The verifier rejects these for gates, ranking, replay and bundles, as it rejects `simulated = true` today [notes].
4. Re-run the exploratory top-3 as fenced batch jobs. Only fenced evidence enters the tournament, the 3-seed replay and the report.
5. Apply this to every condition, **or** preregister it as an explicit "interactive refinement" factor.

## 4. Unattended-operation checklist: Windows 11 Home, Legion 5 (note §3)
- **Power.** Stay on AC in one fixed Lenovo mode. "Performance" assumes AC and the mode sets the fan limit; switch via Fn+Q or Vantage [V L1]. Log the mode in `hardware_profile` [inf].
- **Sleep.**
  - Run `powercfg /change standby-timeout-ac 0` and `hibernate-timeout-ac 0`.
  - Audit nightly with `/requests`, `/waketimers`, `/lastwake`, `/systemsleepdiagnostics` (admin) [V M3].
  - Keep the lid open for airflow [inf].
  - Lid action "Do nothing", USB selective suspend off for the external SSD, and a supervisor `SetThreadExecutionState` call are [rec].
- **Windows Update.**
  - Install all pending updates, reboot, re-run S0 and `runtime-lock`, then pause. A pause lasts "up to 35 days", with no auto-restart until it ends [V M2].
  - Set active hours over the night window (max span 18 h; restarts happen outside it) [V M1].
  - Microsoft does not recommend the registry policy keys [V M1]; Home lacks Group Policy [rec].
  - Treat OS or driver drift as a protocol deviation. The lock check on **driver 546.30** catches GPU drift [notes]. Turn off NVIDIA driver auto-update [rec].
- **Thermal.**
  - The RTX 3060 runs at up to **130 W**, with loud fans under load [V L2]. One forum report gives 78/79/87 °C limits that depend on power mode [sec N2].
  - Log `nvidia-smi --query-gpu=... --format=csv -l 5` and watch SW/HW Thermal Slowdown and SW Power Cap [V N1]. The exact field names for 546.30 are [rec]; check them with `--help-query-gpu`.
  - GPU duty is light (**0.9 GB VRAM**) [notes]; CPU-heavy import and compile are the likelier heat source [inf].
- **Defender and storage.** Add folder exclusions for `E:\SceneLabRuntime\var\ws` and the snapshot folder [V M4]. Move scheduled scans into the day [rec]. Dev Drive would need an internal partition or VHD [V M5].
- **Memory.** WSL2 defaults to 50% of RAM, which is 8 GB here. Cap it with `memory=4GB` in `%UserProfile%\.wslconfig` [V M6]. Cold Unity peaks at **4.24 GB** [notes].
- **Recovery.** Needs the scheduler/worker daemon, still an "intended future command" [notes: stage2_map §7]. Add a start-at-logon `recover-run`, an orphan check and a morning summary.
- **Night-soak acceptance, week 1 [inf]:**
  - 8 h of burn-in jobs;
  - 0 sleep or restart events;
  - 0 orphan processes;
  - thermal or power-cap reasons in <= 5% of samples;
  - p90 job-time drift <= 10%;
  - all evidence verifies.

## 5. Scenario arithmetic (note §4)
**Model** [notes: eval_methodology §10.2]: wall = jobs x (job_s + 15) + calls x 50 s.

**Per-condition jobs and calls** (control-cell figures are [inf] estimates)
| Condition | Jobs | Calls |
|---|---|---|
| A, B | 6 | 12 |
| D | 15 | 40 |
| F | 15 | 70 |
| M | 15 | 35 |
| B×k | 15 | 30 |
| F−S | 15 | 66 |
| F−E | 15 | 40 |
| F−V | 15 | 30 |
| D−V | 15 | 28 |

**Matrix** [notes §10.1]:
- Core: 128 runs (32 each of A/B/D/F).
- Controls: 48 runs (8 per cell).
- Burn-in: 32 runs (8 per tier-1 cell).
- Calibration: 72 captures.
- Contingency: +20%.

**Calibration [inf].** The 4-run LSQ fit (149 s/job, 43 s/call) makes scenario (i) the realistic status quo. The note's 172 h warm figure exceeds §10.1's 150 h because §10.1 under-counted burn-in and the 15-job control cells.

| Scenario | Job s | Run min A/D/F/M/B×k | Hours (cap 60) | No cap | Wk @20 h | Wk @45 h | Where it binds |
|---|---|---|---|---|---|---|---|
| (i) no change | 150 | 26/75/100/70/66 | **200** | 256 | 10.0 | 4.4 | Wall: D, F, M, B×k, F-variants; D/F worker use 2,475 of 2,700 s |
| (ii) warm Library | 70 | 18/55/80/50/46 | **172** | 190 | 8.6 | 3.8 | Wall: F, F−S |
| (iii) persistent exploration 35 s/iter + fenced top-3 and replays at 70 s | 70 | 17/49/74/45/42 | **161** | 174 | 8.0 | 3.6 | Wall: F, F−S |
| (iv) warm +20 s | 90 | 20/60/85/55/51 | 183 | 206 | 9.2 | 4.1 | F, F−S; D at the edge |
| (iv) warm +40 s | 110 | 22/65/90/60/56 | 191 | 223 | 9.5 | 4.2 | D, F, M |
| (iv) warm +60 s | 130 | 24/70/95/65/61 | 196 | 239 | 9.8 | 4.4 | D, F, M, B×k; timeout margin 35 s |
| (iv) cold +20/+40/+60 s | 170–210 | 28–32/80–90/105–115 | 204–211 | 272–305 | 10.2–10.6 | 4.5–4.7 | **Every job exceeds the 165 s timeout**; worker cap 15×185 = 2,775 > 2,700 |
| (iii)+(iv) persistent, fenced at 130 s | 130 | 21/55/80/51/49 | 179 | 197 | 8.9 | 4.0 | F |

**Binding rules [inf from DEC-2; notes: plan §3].**
- **Timeout.** Warm jobs reach 165 s only at +95 s; cold jobs breach it at +15 s.
- **Worker-second reservation.** Each job reserves (timeout + 15) s, and 15 × 180 = 2,700 exactly. A 180 s timeout leaves room for 10 candidates, 200 s for 9, 225 s for 8, unless `unity_worker_s` rises with it.
- **Wall cap.** F is cap-bound in every scenario. For cap-bound runs, faster jobs buy candidates, not hours.

**Readings [inf].**
- Even (iii) needs 8 attended weeks. Every scenario fits in **3.6–4.7 unattended weeks**.
- Core + burn-in alone at warm timings is ~**123 h**: 6.2 weeks attended or 2.7 unattended.
- Interleaving two runs, so one run's model calls overlap the other's Unity job, could approach 2× (raw bound 71 h vs 141 h). It needs a wall-cap definition that excludes worker-queue time, so treat it as a **protocol decision**.

## 6. Recommendations, Stage 3 weeks 1–2, go/no-go (note §5)
| # | Action | Adopt? | Go/no-go test (real worker) |
|---|---|---|---|
| R1 | Add `-timestamps` to every launch; record launch phases and out-of-editor overhead in `timing.json` | Yes, days 1–2 | 10 warm pipe jobs + 1 reference scene per family explain >= 90% of job wall, including the 149 s fit |
| R2 | L1 as default: shader-complete snapshot per (template, bundle), hashed into `runtime.lock` | Yes | 10 specs × {cold, warm}. Go if H outcomes are identical; PNG/EXR/mask/telemetry hashes equal (or within a declared tolerance); median warm <= 80 s (pipe) and <= 110 s (new families); copy <= 10 s |
| R3 | L2 pre-baked family templates; `-accept-apiupdate` at bake only | Yes | `run_smoke` holds on every reference scene; a warm job's log shows no shader compilation (the log marker is [inf]) |
| R4 | L4: check episode stepping; decouple if it is real-time | Decide week 1 | PlayMode launch >= 15 s faster, H unchanged, telemetry within 1e-6; must land before preregistration |
| R5 | L5: prototype 3 → 1 launches | Prototype week 2 | Saves >= 15 s with identical XML and test-name verification; failures still yield logs |
| R6 | L8 flag A/B, 10 jobs each | Per flag, on pass | Saves >= 3 s with no evidence or hash change |
| R7 | L6 in fenced jobs; L7 Accelerator | **No** | Revisit L6 only if R1 shows a PlayMode reload >= 10 s |
| R8 | Owned command server under the §2 protocol | Build week 2 | 20 specs through both paths: H identical, telemetry within 1e-6, frames within tolerance; leak test X→Y→X gives identical X evidence; 100-iteration soak with RSS growth <= 20% |
| R9 | §3 checklist | Yes, week 1 | Night-soak acceptance; repeat after any update |
| R10 | **F cap policy** | Decide by end of burn-in, then preregister | Pick one: (a) 100-min wall cap for all cells; (b) candidate cap 8 for all cells; (c) model-latency cuts until F median <= 55 min. Set `job_timeout_s` = burn-in p99 + 15%, scaling `unity_worker_s` so 12 candidates stay reservable |

## 7. Open questions (note §6)
1. Do production runs copy the warm Library? What makes up the ~80 s gap between 70 s of editor time and the 149 s effective per-job time?
2. Does the PlayMode episode run in real time?
3. Does UTF 1.6 batch PlayMode honour Enter Play Mode options? Can `-executeMethod` share a launch with `-runTests`?
4. Does the Pipeline server run in batch mode? Is it covered for Unity Personal, and under what terms?
5. Can 2 editor processes coexist under one Personal activation and within 16 GB of RAM?
6. What are the real import and first-capture costs of the indoor/outdoor bundles? These set the +20/+40/+60 s scenarios.
7. Is the laptop on Windows 11 24H2? Does the external SSD survive overnight USB power management?
8. What are DeepSeek's concurrency and rate limits, if interleaving is considered?

## 8. Sources (note §7; all fetched 2026-10-15 unless marked)
- **Unity (U1–U15):** Unity 6000.3 manual/script-reference pages.
  - U1 EditorCommandLineArguments
  - U2 configurable-enter-play-mode
  - U3 domain-reloading
  - U4 EditorSettings-enterPlayModeOptions
  - U5 test-framework command-line reference (docs.unity.com)
  - U6 EditorApplication.EnterPlaymode
  - U7 isPlaying
  - U8 ImportingAssets
  - U9 UnityAccelerator
  - U11 shader-compilation
  - U12 ShaderVariantCollection.WarmUp
  - U13 ShaderUtil.anythingCompiling
  - U14 Time.captureDeltaTime
  - U15 SimulationMode
- **Unity CLI and MCP (U16–U23):**
  - U16 https://docs.unity.com/en-us/unity-cli/replace-mcp-server-unity-cli
  - U17 Pipeline/CLI technical walkthrough (13 Aug 2026)
  - U18 CLI release notes
  - U19 CLI beginner's guide (17 Sep 2026)
  - U20 CLI beta-4 forum post (13 Aug 2026)
  - U21 Unity AI MCP blog (11 May 2026)
  - U22 CoplayDev/unity-mcp PR #396 [sec]
  - U23 PlayFab community answer [sec]
- **Microsoft (M1–M6):**
  - M1 waas-restart
  - M2 manage updates
  - M3 powercfg
  - M4 Defender exclusions
  - M5 Dev Drive
  - M6 wsl-config
- **NVIDIA:** N1 nvidia-smi docs; N2 NVIDIA forum [sec].
- **Lenovo / hardware:** L1 Lenovo Legion 5 operation modes; L2 Notebookcheck Legion 5 review.
- Full URLs are in note §7.
- **Local:**
  - `notes/scenelab_stage2_map.md` §1, §6, §7, §9
  - `notes/unity_mechanics.md` §0, §1, §11
  - `notes/evaluation_methodology.md` §1, §2.4, §10.1–10.3
  - `notes/scenelab_stage2_pm_report_2026-10-09.md`
  - `notes/prior_work_scene_generation.md` §2.5
  - `sources/scenelab_docs_status.md`
  - `sources/scenelab_plan.md` §3–§4.1
  - `sources/scenelab_evidence_summary.json`
