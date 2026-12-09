# Gap note: Unity job throughput, persistent-editor options and unattended operation (Stage 3)

Written 2026-10-15 for the Stage 3 plan (files 03, 05, 06, 07). It changes no repository. The arithmetic script is `scratchpad/calc/throughput.py`.

**Tags.** `[verified Ux]` = I fetched the page today (URL in §7). `[secondary Ux]` = a search summary, forum or third-party page. `[recalled]` = my background knowledge, not checked today. `[inference]` = my own judgement or calculation. `[notes]` = a SceneLab fact from the local notes or sources.

**Bottom line [inference].**
1. Unattended overnight operation is the biggest throughput lever. Moving from 20 to 45 worker-hours a week is a 2.25× gain, more than all the Unity levers together.
2. The warm Library snapshot is the only Unity lever with measured evidence: 150 s → 70 s per job [notes: docs_status S0]. It exists today, but only as an option. Fitting the four real Stage 2 runs gives about 149 s per job (least squares, n = 4). So either production runs skip the snapshot, or about 80 s of per-job overhead sits outside the editor. Measure this first.
3. Faster Unity jobs cannot bring condition F under the 60-min wall cap. Its 70 calls at about 50 s each already take 58 min. The F cap is a model-latency and cap-policy decision.
4. A cold job for a new family breaches `job_timeout_s = 165` at +20 s. New families therefore need assets pre-baked into the template and a warm, shader-complete Library snapshot. The alternative is a larger timeout with a matching rise in `unity_worker_s`.
5. Use a persistent editor only for exploration, through an owned command server with a closed command set and no `eval`. Do not use the beta Unity CLI/Pipeline. Do not use the AI Assistant MCP server, which Unity has deprecated.

---

## 1. Lever table

Baseline facts [notes: stage2_map §1, §6; plan §3]:
- One job is three batch launches: build, then EditMode tests, then PlayMode tests with GPU capture.
- A job takes 149.98 s cold and 70.22 s warm. The warm run used `--warm-library`.
- A warm persistent workspace running only the PlayMode capture takes about 30 s.
- Shader compilation must be synchronous (`m_AsyncShaderCompilation = 0`).
- `run_smoke` fails any launch that changes the `Assets`, `Packages` or `ProjectSettings` hashes. It does not hash Library.

| # | Lever | Saving per job | Evidence | Risk to SceneLab invariants | Confidence |
|---|---|---|---|---|---|
| L1 | **Warm Library snapshot** copied into each disposable workspace | ~80 s (150 → 70); 0 if production already uses it | Measured in S0 [notes]. Library "behaves like a cache folder" [verified U8]. | Library sits outside `template_sha256`, so a stale snapshot could change imports silently. Fix: pin `library_snapshot_sha256` per (template, asset bundle), rebuild it whenever the template changes, and keep it identical across conditions [notes: evaluation_methodology §2.4]. The copy cost on the external SSD is unmeasured. | High (saving); medium (in use) |
| L2 | **Pre-bake admitted assets** (FBX, glTF, textures) into a per-family template, then snapshot its Library | Avoids an unmeasured per-job import, possibly tens of seconds or more [inference] | Imported data lives in Library [verified U8]. An import inside a job writes `Assets`, which `run_smoke` rejects [notes]. | Strengthens the invariants: each bundle version becomes a pinned template hash, and agents pick catalogue IDs instead of importing. | High (policy); low (numbers) |
| L3 | **Shader-complete snapshot**: run each family's reference capture before snapshotting; keep compilation synchronous | 0–30+ s on jobs that meet new variants [inference] | The Editor compiles variants on demand and reuses them from `Library/ShaderCache`; compiling all of them "can take a very long time" [verified U11]. `ShaderVariantCollection.WarmUp` is "fully supported on DX11" [verified U12]. `ShaderUtil.anythingCompiling` exists [verified U13]. | None; it only moves the cost into the bake. | Medium |
| L4 | **Decouple the 30 s episode from wall-clock time**: `Time.captureDeltaTime`, or `Physics.simulationMode = Script` with `Physics.Simulate` | Up to ~15–25 s if the episode runs in real time today [inference] | With `captureDeltaTime` set, `Time.time` advances by that step "regardless of real time" [verified U14]. In Script mode, physics runs "when you call Physics.Simulate" [verified U15]. SceneLab's current stepping is **unknown**. | A change to the evidence contract, so it must land before preregistration. It should improve determinism. | Low until checked |
| L5 | **Fewer launches**: one `-executeMethod` launch that builds, runs the tests through the test-runner API and exits via `EditorApplication.Exit` | 10–25 s per removed launch [inference] | `-executeMethod` runs when the project opens [verified U1]. `-quit` "is not supported while tests are running" [verified U5]. `EnterPlaymode` exists and takes effect after the frame's scripts finish [verified U6, U7]. Combining `-executeMethod` with `-runTests` is **unverified**. The `TestRunnerApi` members are [recalled]. | Same Job Object and workspace. Static state carries over from build to tests, and the NUnit XML and exact-test-name verification must stay unchanged. | Medium (saving); low (mechanism) |
| L6 | **Enter Play Mode options**: domain/scene reload off | ≤ ~5 s per one-shot launch [inference] | The settings exist; domain reload is "time-consuming"; with it off, statics persist [verified U2–U4]. **No page says whether batch PlayMode `-runTests` honours it** [verified absence U2, U5]. | It lives in ProjectSettings, so it must be baked in, never set at runtime. It can leak static state. | Low |
| L7 | **Unity Accelerator** | ~0 on top of L1 [inference] | "a caching proxy agent that keeps copies of a team's imported assets", on one local network [verified U9]. Its flags exist [verified U1]. | Adds an unpinned service and cache outside the runtime lock. | Medium: reject |
| L8 | **Flags to A/B test**: `-noUpm`; `-disable-assembly-updater`; `-standbyWorkerCount 0`; `-nographics` for the build and EditMode launches only | Seconds each [inference] | `-noUpm` "Disables the Unity Package Manager". The assembly updater skip can cause "hard-to-track compile or runtime errors". Standby import workers default to 2. `-nographics` skips GPU initialisation [verified U1]. | `-noUpm` might break package loading, but it also removes egress (helps DEC-4). Never use `-nographics` on capture launches. | Low |
| L8' | **Flag policy**: `-accept-apiupdate` at template bake only; add `-timestamps`; audit `-quitTimeout` | Correctness and measurement, not speed | Without `-accept-apiupdate` the API Updater does not run in batch mode, which "might lead to compiler errors". `-timestamps` adds a timestamp to every log line. `-quit` waits up to 300 s for pending async tasks [verified U1]. | If the updater runs in a job it may rewrite `Assets`, which fails `run_smoke`. | High |
| L9 | **Defender folder exclusions** for the workspace and snapshot folders | Unmeasured [inference] | Exclusions cover real-time scanning only; a process exclusion skips every file the process opens [verified M4]. Dev Drive cannot live on a removable or hot-pluggable SSD and needs ≥ 50 GB [verified M5]. | Security trade: exclude folders, not `Unity.exe`, and scan third-party assets at bake time. | Medium |

**What dominates [inference, §4 model].** At 70 s jobs, Unity is about 40% of campaign time and model calls about 60%. At 150 s, Unity is about 67%. Even with free Unity jobs, D needs ≥ 33 min and F ≥ 58 min. Model-side levers also bind the cap: run the three vision trajectories under the existing concurrency of 2, lower the reasoning effort, cap output tokens.

---

## 2. Persistent-editor assessment

| Option | Status today | Per-iteration time | Containment / reproducibility risk | Verdict |
|---|---|---|---|---|
| **Unity CLI + Pipeline package** | "Unity CLI is free and in beta"; the Pipeline package is "experimental" [verified U17; secondary U19, `0.5.0-exp.1`]. Release 1.0.0-beta.13 shipped on 7 Oct 2026; the installer takes the latest beta "until the CLI has a stable release" [verified U18]. "Controlling an Editor requires an authenticated session" [verified U17]: browser OAuth, keyring storage [secondary U19]. Localhost only, HTTP+JSON [verified U16, U17]. `unity eval` should be treated "like remote code execution" [verified U17]. No Unity AI subscription is needed [verified U16]. **Not stated anywhere:** Unity Personal eligibility, batch-mode support, terms [verified absence]. | ~30–45 s (scene work dominates) [inference] | High. The package changes the template's `Packages` hash. `eval` conflicts with DEC-4. A Unity-account credential would sit on the worker. 13 betas in about two months means churn across a 10-week campaign. | Do not adopt. |
| **AI Assistant MCP server** | **Deprecated**: "Unity has deprecated the MCP server component of the in-editor AI assistant package ... The `unity mcp` command in the Unity CLI replaces the in-Editor server" [verified U16]. It previously needed a Unity Cloud project and an AI subscription [verified U21]. | n/a | n/a | Reject. |
| **Owned command server**: a long-lived `-batchmode -executeMethod ...CommandServer.Start` without `-quit`, GPU on, same Job Object, named pipe ACL'd to the worker account | Built from documented pieces [verified U1–U7]. The Editor stays up without `-quit`, and a blocking loop starves `EditorApplication.update` [secondary U23]. A community MCP bridge disables domain reload during PlayMode tests "to keep the MCP bridge alive" [secondary U22]. | ~30–40 s (the measured 30 s capture plus a rebuild) versus 85 s per warm fenced job; ~10–15 s with L4 [inference] | Medium. State leaks between iterations (statics, scene residue, a warm ShaderCache), so recycle the editor every N iterations. At least 2.8 GB RSS stays resident. Never run it beside a fenced job (RAM, GPU timing, one Personal seat; the seat rule is [recalled]). | Adopt for interactive refinement only. |

**Contradiction resolved.** `prior_work_scene_generation.md` §2.5 summarises the 11 May 2026 blog post, which still shows no deprecation notice [verified U21]. `unity_mechanics.md` §0 reflects the later docs page, which declares the in-Editor server deprecated [verified U16]. Both were right on their own dates; §0 is current. Third-party MCP packages are reported to be unaffected [secondary: search summary of U16].

**Exploration-only protocol [inference].**
1. Use a separate exploration template with its own hash. It adds only the server and the Enter Play Mode setting.
2. Use a closed, typed command set (`apply_spec`, `run_episode(seed)`, `status`, `reset`) built on the same deterministic `SceneBuilder`. No code execution, no YAML.
3. Tag every manifest `evidence_origin = exploratory`. The verifier rejects these for gates, ranking, replay and bundles, as it rejects `simulated = true` today [notes].
4. Re-run the exploratory top-3 as fenced batch jobs. Only fenced evidence enters the tournament, the three-seed replay and the report.
5. Apply the policy to every condition, or preregister it as an explicit "interactive refinement" factor.

---

## 3. Unattended-operation checklist (Windows 11 Home, Legion 5)

- **Power.** Stay on AC in one fixed Lenovo mode. "Performance" assumes the laptop is plugged in, and the mode sets the fan speed limit; switch with Fn+Q or Vantage [verified L1]. Log the mode in `hardware_profile` [inference].
- **Sleep.** Run `powercfg /change standby-timeout-ac 0` and `powercfg /change hibernate-timeout-ac 0`. Audit each night with `/requests`, `/waketimers`, `/lastwake` and `/systemsleepdiagnostics` (admin) [verified M3].
  - Keep the lid open for airflow [inference].
  - Lid action "Do nothing", USB selective suspend off for the external SSD, and a `SetThreadExecutionState` request from the supervisor are [recalled].
- **Windows Update.** Install everything pending, reboot, and re-run S0 and `runtime-lock`. Then pause updates.
  - A pause lasts "up to 35 days", with no automatic restart "until the pause ends" [verified M2].
  - Set active hours over the night window. The maximum span is 18 h, and restarts happen outside it [verified M1].
  - Microsoft does not recommend the registry policy keys [verified M1], and Home lacks Group Policy [recalled].
  - Treat OS or driver drift as a protocol deviation. The lock check on driver 546.30 catches GPU drift [notes]. Turn off NVIDIA driver auto-update [recalled].
- **Thermal.** This RTX 3060 runs at up to 130 W, with loud fans under load [verified L2]. One forum report gives 78/79/87 °C limits that depend on power mode [secondary N2].
  - Log `nvidia-smi --query-gpu=... --format=csv -l 5` [verified N1] and watch SW/HW Thermal Slowdown and SW Power Cap [verified N1]. The exact field name for driver 546.30 is [recalled]; check it with `--help-query-gpu`.
  - The GPU duty is light (0.9 GB VRAM) [notes]. CPU-heavy import and compile are the likelier heat source [inference].
- **Defender and storage.** Add folder exclusions for `E:\SceneLabRuntime\var\ws` and the snapshot folder [verified M4]. Move scheduled scans into the day [recalled]. A Dev Drive would need an internal partition or VHD [verified M5].
- **Memory.** WSL2 defaults to "50% of total memory", which is 8 GB here. Cap it with `memory=4GB` in `%UserProfile%\.wslconfig` [verified M6]. Cold Unity peaks at 4.24 GB [notes].
- **Recovery.** This needs the scheduler/worker daemon, still an "intended future command" [notes: stage2_map §7]. Add a start-at-logon `recover-run`, an orphan check and a morning summary.
- **Night-soak acceptance (week 1)** [inference]:
  - 8 h of burn-in jobs;
  - 0 sleep or restart events;
  - 0 orphan processes;
  - thermal or power-cap reasons in ≤ 5% of samples;
  - p90 job-time drift ≤ 10%;
  - all evidence verifies.

---

## 4. Scenario arithmetic

**Model** [notes: evaluation_methodology §10.2]: wall = jobs × (job_s + 15) + calls × 50 s.

**Per-condition jobs and calls** (§10.2; the control-cell figures are my estimates [inference])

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

**Matrix** [notes: §10.1]:
- Core: 128 runs (32 each of A, B, D, F).
- Controls: 48 runs (8 per cell).
- Burn-in: 32 runs (8 per tier-1 cell).
- Calibration: 72 captures.
- Contingency: +20%.

**Wall cap and weeks.** Runs are capped at 60 min. "No cap" shows the hours if every run finished. Weeks are given at 20 h (attended) and 45 h (unattended) per week.

**Calibration checks [inference].** A least-squares fit to the four real runs gives 149 s per job and 43 s per call, so (i) is the realistic status quo. My 172 h warm figure is above §10.1's 150 h because §10.1 under-counted burn-in and the 15-job control cells.

| Scenario | Job s | Run min (A / D / F / M / B×k) | Hours (cap 60) | No cap | Wk @20 | Wk @45 | Where it binds |
|---|---|---|---|---|---|---|---|
| (i) no change | 150 | 26 / 75 / 100 / 70 / 66 | **200** | 256 | 10.0 | 4.4 | Wall: D, F, M, B×k and the F-variants. D/F worker use 2,475 of 2,700 s. |
| (ii) warm Library | 70 | 18 / 55 / 80 / 50 / 46 | **172** | 190 | 8.6 | 3.8 | Wall: F, F−S |
| (iii) persistent exploration (35 s per iteration) + fenced top-3 and replays at 70 s | 70 | 17 / 49 / 74 / 45 / 42 | **161** | 174 | 8.0 | 3.6 | Wall: F, F−S |
| (iv) warm +20 s | 90 | 20 / 60 / 85 / 55 / 51 | 183 | 206 | 9.2 | 4.1 | Wall: F, F−S; D at the edge |
| (iv) warm +40 s | 110 | 22 / 65 / 90 / 60 / 56 | 191 | 223 | 9.5 | 4.2 | Wall: D, F, M |
| (iv) warm +60 s | 130 | 24 / 70 / 95 / 65 / 61 | 196 | 239 | 9.8 | 4.4 | Wall: D, F, M, B×k; timeout margin 35 s |
| (iv) cold +20/+40/+60 s | 170–210 | 28–32 / 80–90 / 105–115 | 204–211 | 272–305 | 10.2–10.6 | 4.5–4.7 | **Every job exceeds the 165 s timeout**; worker cap 15 × 185 = 2,775 > 2,700 |
| (iii)+(iv) persistent, fenced at 130 s | 130 | 21 / 55 / 80 / 51 / 49 | 179 | 197 | 8.9 | 4.0 | Wall: F |

**Binding rules [inference from DEC-2, notes: plan §3].**
- *Timeout.* Warm jobs reach 165 s only at +95 s. Cold jobs breach it at +15 s.
- *Worker-second reservation.* Each job reserves (timeout + 15) s, and 15 × 180 = 2,700 exactly. A timeout of 180 s leaves room for 10 candidates, 200 s for 9 and 225 s for 8, unless `unity_worker_s` rises with it.
- *Wall cap.* F is cap-bound in every scenario. For cap-bound runs, faster jobs buy candidates, not hours.

**Readings [inference].**
- Even scenario (iii) needs 8 attended weeks. Every scenario fits in 3.6–4.7 unattended weeks.
- Core plus burn-in alone, at warm timings, is about 123 h: 6.2 weeks attended or 2.7 weeks unattended.
- Interleaving two runs, so one run's model calls overlap the other's Unity job, could approach 2×. The raw bound is 71 h against 141 h. It needs a wall-cap definition that excludes worker-queue time, so treat it as a protocol decision.

---

## 5. Recommendations for Stage 3 weeks 1–2 (go/no-go)

| # | Action | Adopt? | Go/no-go test (real worker) |
|---|---|---|---|
| R1 | Add `-timestamps` to every launch. Record launch phases and the out-of-editor overhead in `timing.json`. | Yes, days 1–2 | 10 warm pipe jobs plus 1 reference scene per family explain ≥ 90% of job wall, including the 149 s fit. |
| R2 | Make L1 the default: a shader-complete snapshot per (template, bundle), hashed into `runtime.lock` | Yes | 10 specs × {cold, warm}. Go if H outcomes are identical, PNG/EXR/mask/telemetry hashes are equal (or within a declared tolerance), median warm ≤ 80 s for the pipe and ≤ 110 s for new families, and the copy takes ≤ 10 s. |
| R3 | L2: pre-baked family templates; `-accept-apiupdate` at bake only | Yes | `run_smoke` holds on every reference scene, and a warm job's log shows no shader compilation (the log marker is [inference]). |
| R4 | L4: check the episode stepping; decouple if it runs in real time | Decide in week 1 | The PlayMode launch is ≥ 15 s faster, H is unchanged, and telemetry matches within 1e-6. Must land before preregistration. |
| R5 | L5: prototype 3 → 1 launches | Prototype week 2 | Saves ≥ 15 s with identical XML and test-name verification; failures still yield logs. |
| R6 | L8 flag A/B, 10 jobs each | Adopt per flag on pass | Saves ≥ 3 s with no evidence or hash change. |
| R7 | L6 in fenced jobs; L7 Accelerator | No | Revisit L6 only if R1 shows a PlayMode reload ≥ 10 s. |
| R8 | Owned command server under the §2 protocol | Build in week 2 | 20 specs through both paths: H identical, telemetry within 1e-6, frames within tolerance. Leak test X → Y → X gives identical X evidence. 100-iteration soak with RSS growth ≤ 20%. |
| R9 | §3 checklist | Yes, week 1 | Night-soak acceptance; repeat after any update. |
| R10 | F cap policy | Decide by the end of burn-in, then preregister | Pick one: a 100-min wall cap for all cells, candidate cap 8 for all cells, or model-latency cuts until the F median is ≤ 55 min. Set `job_timeout_s` to the burn-in p99 plus 15%, scaling `unity_worker_s` so 12 candidates remain reservable. |

---

## 6. Open questions

1. Do production runs copy the warm Library? What makes up the roughly 80 s gap between 70 s of editor time and the 149 s effective per-job time?
2. Does the PlayMode episode run in real time?
3. Does UTF 1.6 batch PlayMode honour Enter Play Mode options? Can `-executeMethod` share a launch with `-runTests`?
4. Does the Pipeline server run in batch mode? Is it covered for Unity Personal, and under what terms?
5. Can two editor processes coexist under one Personal activation, and within 16 GB of RAM?
6. What are the real import and first-capture costs of the indoor and outdoor bundles? These set the +20/+40/+60 s scenario.
7. Is the laptop on Windows 11 24H2? Does the external SSD survive overnight USB power management?
8. What are DeepSeek's concurrency and rate limits, if interleaving is considered?

---

## 7. Sources (fetched 2026-10-15 unless marked)

- U1 https://docs.unity3d.com/6000.3/Documentation/Manual/EditorCommandLineArguments.html
- U2 https://docs.unity3d.com/6000.3/Documentation/Manual/configurable-enter-play-mode.html
- U3 https://docs.unity3d.com/6000.3/Documentation/Manual/domain-reloading.html
- U4 https://docs.unity3d.com/6000.3/Documentation/ScriptReference/EditorSettings-enterPlayModeOptions.html
- U5 https://docs.unity.com/en-us/engine/6000.3/manual/programming-environment/test-framework-introduction/reference-command-line
- U6 https://docs.unity3d.com/6000.3/Documentation/ScriptReference/EditorApplication.EnterPlaymode.html
- U7 https://docs.unity3d.com/6000.3/Documentation/ScriptReference/EditorApplication-isPlaying.html
- U8 https://docs.unity3d.com/6000.3/Documentation/Manual/ImportingAssets.html
- U9 https://docs.unity3d.com/6000.3/Documentation/Manual/UnityAccelerator.html
- U11 https://docs.unity3d.com/6000.3/Documentation/Manual/shader-compilation.html
- U12 https://docs.unity3d.com/6000.3/Documentation/ScriptReference/ShaderVariantCollection.WarmUp.html
- U13 https://docs.unity3d.com/6000.3/Documentation/ScriptReference/ShaderUtil-anythingCompiling.html
- U14 https://docs.unity3d.com/6000.3/Documentation/ScriptReference/Time-captureDeltaTime.html
- U15 https://docs.unity3d.com/6000.3/Documentation/ScriptReference/SimulationMode.html
- U16 https://docs.unity.com/en-us/unity-cli/replace-mcp-server-unity-cli
- U17 https://unity.com/resources/unity-pipeline-cli-technical-walkthrough (13 Aug 2026)
- U18 https://docs.unity.com/en-us/unity-cli/release-notes
- U19 https://unity.com/resources/a-beginners-guide-to-unity-cli-and-the-pipeline-package (17 Sep 2026)
- U20 https://discussions.unity.com/t/unity-cli-1-0-0-beta-4-is-rolling-out/1733720 (13 Aug 2026)
- U21 https://unity.com/blog/unity-ai-mcp-how-to-get-started (11 May 2026)
- U22 https://github.com/CoplayDev/unity-mcp/pull/396 (secondary)
- U23 https://community.playfab.com/answers/17106/view.html (secondary; search snippet)
- M1 https://learn.microsoft.com/en-us/windows/deployment/update/waas-restart
- M2 https://support.microsoft.com/en-us/windows/manage-updates-in-windows-643e9ea7-3cf6-7da6-a25c-95d4f7f099fe
- M3 https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/powercfg-command-line-options
- M4 https://support.microsoft.com/en-us/windows/add-an-exclusion-to-windows-security-811816c0-4dfd-af4a-47e4-c301afe13b26
- M5 https://learn.microsoft.com/en-us/windows/dev-drive/
- M6 https://learn.microsoft.com/en-us/windows/wsl/wsl-config
- N1 https://docs.nvidia.com/deploy/nvidia-smi/index.html
- N2 https://forums.developer.nvidia.com/t/rtx-3060-laptop-stuck-at-45watt/283966 (secondary; search snippet)
- L1 https://download.lenovo.com/pccbbs/pubs/legion5_15/html_en/EN/intro_operation_mode_legion.html
- L2 https://www.notebookcheck.com/Lenovos-Gaming-Laptop-Legion-5-15-G6-ueberzeugt-mit-Ryzen-CPU-und-der-schnellsten-RTX-3060.558325.0.html
- Local: `notes/scenelab_stage2_map.md` §1, §6, §7, §9; `notes/unity_mechanics.md` §0, §1, §11; `notes/evaluation_methodology.md` §1, §2.4, §10.1–10.3; `notes/scenelab_stage2_pm_report_2026-10-09.md`; `notes/prior_work_scene_generation.md` §2.5; `sources/scenelab_docs_status.md`; `sources/scenelab_plan.md` §3–§4.1; `sources/scenelab_evidence_summary.json`.
