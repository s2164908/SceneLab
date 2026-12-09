# DIGEST: gap_single_agent_control.md (strong single-agent control S*, control set, second-family judge)

Source: `notes/gap_single_agent_control.md` (dated 2026-10-15). Tags kept: [V:Sx] = verified (fetched 2026-10-15); [sec] = search summary / local notes; [rec] = recalled, not re-checked; [inf] = note author's judgment/arithmetic. Questions answered: can `deepseek-flash` hold S* (one context seeing up to 12 candidates' evidence)? one consolidated control set? cost of a second-family judge?

## 1. DeepSeek model facts (note §1)

| Item | Fact | Consequence |
|---|---|---|
| Served model | `deepseek-flash` = **DeepSeek-V4.1-Flash** since 2026-09-10 release; V4-Flash and V4-Flash-Vision-Exp retired, legacy names routed to V4.1 [V:S9,S1] | **CONFLICT:** notes say "V4 Flash", but lock (2026-10-05) and all Stage 2 live runs postdate 09-10 -> ran on V4.1-Flash [inf]. Paper must use V4.1 name. Alias can move again [inf] |
| Context/output | 1M context; max output 384K; default `max_tokens` 64K (thinking on), 128K at `max` [V:S1,S8] | Window not binding; SceneLab's own **160k** vision-input policy is [sec: plan §3] |
| Prices | Peak: **US$0.30/M input cache-miss, US$0.006/M cache-hit, US$1.20/M output**; off-peak half. Peak = 01–04 and 06–10 UTC Mon–Fri [V:S1] | Locked rates = today's peak, no conflict. AEDT peak = 12:00–15:00, 17:00–21:00 [inf]. Ledger every run at locked peak rate so time-of-day can't confound cost |
| Image input (Anthropic endpoint) | `image` blocks (base64/url/file w/ Files beta header); JPEG/PNG/GIF/WebP; **≤600 images/request**; ≤8192 px/side (≤4096 if ≥15 images); 32 MiB/image; **48 MiB request body**; images only in `user` messages [V:S3,S2] | 108 frames (12×9) within count; base64 PNGs can exceed 48 MiB earlier -> mask old frames or use `file_id` [inf] |
| Tokens/image | Capped **1,024/image**; >~1300×1300 downscaled, <~544×544 upscaled; no formula; response `usage` authoritative [V:S3,S4] | 1280×720 (0.92 MP) not downscaled -> ≤1,024 tokens; **exact count unverified**. Third-party: 384-token cap for retired Exp model [sec: S30] |
| Tool calling | `tools` (name, description, input_schema) supported; `tool_choice` none/auto/any/tool listed; `disable_parallel_tool_use`, `cache_control` ignored [V:S2] | **CONFLICT:** Chat Completions ref says forced tool choice -> HTTP 400 in thinking mode [V:S8]. Use `auto` |
| Thinking + tools | Supported, but **all previous reasoning must be passed back and is concatenated into context** [V:S7] | S* can't mask own reasoning -> accumulates. Whether passed-back reasoning is billed as input: not stated |
| Effort | Thinking on by default at `high`; levels none/low/high/max; medium->high, xhigh->high; Anthropic format `output_config.effort`; `budget_tokens` ignored [V:S7,S8,S2] | SceneLab high/max valid [inf] |
| Determinism | `temperature` no effect in thinking; `top_p` clamped 0.95–1.0; **no `seed`**, no determinism guarantee [V:S7,S8] | Outputs not replayable; reproducibility rests on recorded responses in bundles [inf] |
| Caching | Automatic, best-effort, prefix units; clears in hours–days; usage reports hit/miss counts; Anthropic `cache_control` ignored; image caching undocumented [V:S6,S2] | Masking rewrites prefix -> lose cache hits; mask in batches [inf] |
| Concurrency | 2,500 concurrent requests/account (flash), 429 above; connection closes if inference not started in 10 min; no RPM/TPM documented [V:S5] | SceneLab concurrency 2 is self-imposed [sec: N-S2 §6] |
| Unsupported | `document`, `search_result`, `redacted_thinking`, MCP blocks; `top_k` ignored; no server-side compaction [V:S2] | Compaction must be client-side |

**Verdict [inf]:** S* feasible within provider limits. Binding constraints: 160k input policy, 48 MiB body, mandatory passed-back reasoning, long-context degradation. Unverified: exact tokens for 1280×720 PNG; image inside `tool_result` accepted?; billing/caching of passed-back reasoning (probes §7).

## 2. S* design (note §2)

### 2.1 Strong-baseline practice -> what S* takes (note §2.1)

| Source | Finding | Adopted |
|---|---|---|
| SWE-agent | ACI design changes performance; 12.5% pass@1 SWE-bench, 87.7% HumanEvalFix [V:S10]; guardrailed edits, collapsed old observations [rec] | Few typed tools, compact outputs; patch tool rejects invalid edits pre-execution |
| CodeAct / OpenHands | Code as action space, up to 20% higher success [V:S12]; OpenHands sandboxed platform, ICLR 2025 [V:S11]; condensers [rec] | **No free-form code**: F's roles have no code execution; SceneLab forbids model-written C# [sec: N-S2 §2] |
| Agentless | Fixed localise->repair->validate: 32.00% SWE-bench Lite at US$0.70 [V:S13] | Non-agentic baseline role filled by B and B×k |
| Anthropic context engineering | "Attention budget"; clearing tool results = lightest compaction; structured notes; lightweight identifiers; minimal toolset [V:S14] | Deterministic clearing, notes field, re-fetchable candidate IDs |
| Anthropic long-running harnesses | Progress file, JSON feature list, one feature at a time; agents "declare victory" early [V:S15] | JSON ledger; verifier-gated stop |
| Cognition | Single-threaded linear agent; long tasks need history-compressing model [V:S16] | **Not adopted**: LLM compression = second context = multi-agent [inf] |
| Lindenbauer et al. | Dropping old observations halves cost, matches LLM summarisation (SWE-agent, SWE-bench Verified) [V:S20] | Supports deterministic masking |
| Kapoor et al. | Control cost; joint cost–accuracy; holdouts [V:S17]; retry baselines match complex agents [sec: N-SAF §1.4] | Mandatory B×k; Pareto plots |
| Tran & Kiela | Equal thinking-token budgets: single agent matches/beats MAS; API budget accounting artifacts; MAS competitive when single-agent context use degrades [V:S18] | Account tokens actually used, not caps; = **H2's mechanism prediction** |
| Kim et al. | SAS: one loop, unified memory, **identical tool APIs**, matched on total reasoning tokens (**mean 4,800/trial**) and max iterations; MAS returns turn negative once SAS accuracy **>45%** [V:S19] | Same tool backends; turn cap = F's call cap; stratify prompts by S*'s first-pass rate |

### 2.2 Tools — deterministic backends shared with F's roles (note §2.2)

| Tool | Returns | Cost |
|---|---|---|
| `list_candidates()` | id, parent, H status, failing checks, key metrics, agent's note | 0 |
| `validate_patch(parent_id\|null, patches\|spec)` | Same allowlisted JSON-pointer patcher + schema check as evolution; errors only | 0 |
| `submit_job(spec_ref, note, best_so_far)` | Immutable candidate, one Unity job (blocks 70–165 s), digest (H pass/fail, failing checks) | 1 execution |
| `read_gate_report(id)` | 14 hard-gate checks observed vs expected = same `HardGateReport` functional critic gets | 0 |
| `read_telemetry_summary(id, cols?, window?)` | Same deterministic summariser as B+ (min/max/mean/percentiles, first-crossing times, contact events) + ≤100 raw rows on request | 0 |
| `view_frames(id, cameras?, times?)` | ≤9 frames + numeric luminance metrics, same labels/order as vision critic; images as `user` block after tool result | ≤9 images |
| `read_mask_stats(id, frame)` | Per-label pixel counts, bboxes, robot visibility | 0 |
| `read_logs(id, kind)` | Compile, test-XML, editor errors, truncated 4k tokens | 0 |
| `search_docs(question)` | **Only in cells matched to E/F**: same allowlist, ≤3 results, ≤2,000-char excerpts, same per-run quota | quota |
| `submit_final(id)` | Rejected unless recomputed H passed | stop |

S* never sees final visual assessor, other runs, or defect fixture files; DEC-9 audit applies to its prompt [inf].

### 2.3 Context policy — deterministic code only (note §2.3)
- **Pinned raw (cacheable prefix):** system prompt from frozen role prompts (planner, critic rubrics, evolution, ranker criteria) with identical rubric text; tool schemas; GoalSpec + hard constraints; caps.
- **Raw while recent:** all tool outputs/frames from **last two candidate cycles**.
- **Digest ~600 tokens per older candidate:** ledger row (observed vs expected), patch summary, agent note; produced by same functions feeding F's critics -> no info advantage.
- **Masked:** older tool outputs + all older images -> `[cleared: call read_*/view_frames(id)]`; masking applied **every third candidate** to preserve cached prefix between.
- **Never in context:** raw telemetry (~114k chars/job ≈ 34–57k tokens [inf: synthetic CSV, 0.3–0.5 tok/char, S4]); any LLM-written summary.
- **Kept regardless:** reasoning (S7). New lock entry `single_agent` hard input cap **256k**; above it mask further, never pinned prefix or ledger.
- **Burn-in variant choice:** native tools vs JSON actions without `tools` (reasoning not re-concatenated, S7); preregister the stronger = charitable baseline [inf].

### 2.4 Stopping & selection (note §2.4)
Stop at first of: (1) `submit_final(id)` on H-passing candidate; (2) any cap binds; (3) turn cap = F's preregistered call cap (~**75**); (4) no-progress rule mirroring F: two consecutive windows of 3 executions with no new H-pass and deterministic numeric improvement <**0.02** [sec: plan T13]. If no submit: harness picks last declared `best_so_far`, else most recent H-passing candidate. All controls get same 3-seed replay + same final H+V assessor [inf].

### 2.5 Caps (note §2.5)
Exactly F's: **12** candidate executions; **45 worker-min** incl. replay reserve; preregistered wall cap (60, or 90–100 if raised for all cells); **US$10** at locked rates; same lock (`deepseek-flash`, effort `high`, **8,192** output tokens/turn). One context -> one call at a time (F may run 2 concurrently). Free lineage, no debug/round structure: structure is F's design, not budget [inf]. S* prompt-engineering hours logged to match F's.

## 3. Consolidated control set (note §3)

Merges [inf]: **M** (push all evidence into one context, N-EM §2.2) = S* with push not pull -> **drop M**. **A-restart** (N-UG §5.2) and **A×k** = R_k at A's info level -> keep only **B×k**. "A+ with gate report" (N-SAF §5.3a) = **S\*_B**. Plan's **A fixed as A1** (N-UG §5.2).

| ID | Organisation | Information | Candidates | Budget | Matrix |
|---|---|---|---|---|---|
| **A (=A1)** | Sequential role-prompt chain | Compile/import errors + *names* of failed tests/gates; no values, telemetry, frames, search | 1 root, ≤2 debug | Equal caps | **Required** (tier 1) |
| **B** | Ladder | + full gate report, telemetry summary | 1 root, ≤2 debug | Equal caps | **Required** |
| **D, F** | Multi-agent | Per ladder (N-S2 §3) | ≤12 | Equal caps | **Required** |
| **S\*_F** | One context + §2 tools | Everything F's roles see, pulled on demand (search only if F has it) | ≤12, free lineage | F's caps; turn cap = F's call cap; tokens reported | **Required** (tier 2, H2) |
| **B×k** | k independent B restarts, fresh seeds, no shared context, no LLM ranker | B's | k roots, each ≤2 debug | **k=4** (≤12 executions); also match median worker-min to F (k up to 6 if B runs shorter); equal wall cap; best-of-k by H then deterministic numeric score | **Required** (H6, Kapoor) |
| S\*_B | One context, B-level tools | Gate report + telemetry summary | ≤3 | B's caps | Optional (independence at low info) |
| A+ | A + one self-review turn, no new evidence | As A | As A | +1 call per debug step | Optional (seeded defects only; H1 null) |
| A0 | Chain | Compiler errors only | As A | Equal caps | Optional (pipe appendix) |
| S\*_F-struct | S* forced into F's tree (3 roots, ≤2 debug, 3 rounds) | As S\*_F | As F | As F | Optional (separates context organisation from search policy) |

Leave-one-out cells (F−S, F−E, F−V, D−V) are not single-agent controls; stay as N-EM §2.2.

**Rules for every cell [inf]:** (1) primary = equal caps; (2) secondary = anytime curves of best-so-far H and Q vs executions, worker-min, cumulative tokens (input hit, input miss, output incl. thinking, all from `usage`), read at matched spend, no extra runs; (3) report per run: calls, executions, worker-min, wall, binding cap, per-turn context length (S*); (4) same model alias, served version string recorded per call; (5) selection must pass H in every cell.

## 4. Second-family judge (note §4)

| Model | Tokens / 1280×720 | US$/M in/out | Compatibility |
|---|---|---|---|
| **Claude Haiku 5.5** `claude-haiku-5-5` | ⌈1280/28⌉×⌈720/28⌉ = **1,196** [V formula: S22] | **0.10/0.50** ≤100k-token prompts (0.50/2.50 above) [V:S21] | Anthropic Messages = SceneLab adapter wire format; vision; 1M context [V:S23] |
| GPT-5.6-luna | 40×23 patches ×1.2 = **1,104** [V formula: S29] | 0.20/1.20 [V:S28] | OpenAI native; needs new adapter |
| Gemini 3.8 Flash | **1,120** default, 560 at `medium` [V:S26] | 0.75/3.75 until 2026-12-31, **doubles 2027-01-01** [V:S24] | OpenAI-compatible endpoint, image_url + tools (beta) [V:S25]; setting resolution via that endpoint unverified |
| DeepSeek (ref) | ≤1,024 | 0.30/1.20 | — |

Per-run cost [inf; per-call token counts assumed: vision call = 9 images + 3k text in, 1.5–2k out; ranker = 6–18 images + 2k text in, 0.4–0.5k out — ranker compares "fixed shared image sets", sec: plan T13]:

| Scenario | Haiku 5.5 | GPT-5.6-luna | Gemini (default/medium) | DeepSeek peak |
|---|---|---|---|---|
| Worst: 36 vision calls (3 traj × 12 cand, 324 images); 18 ranker × 18 images | **0.13** | 0.27 | 0.96/0.68 | 0.34 |
| Typical: 24 vision; 16 ranker × 18 images | 0.09 | 0.18 | 0.66/0.45 | 0.24 |
| Low: 24 vision; 16 ranker × 6 images | 0.07 | 0.14 | 0.50/0.37 | 0.18 |

- Notes' ~US$0.30/run estimate: holds for GPT-5.6-luna; overstates Haiku ~2–4x; understates Gemini 1.2–3x.
- Worst case × 200 runs: US$26 (Haiku) to US$191 (Gemini). 48-bundle judge swap < US$1.
- **Recommendation [inf]:** Haiku 5.5 for H8 and judge swap (cheapest, no adapter). Backup GPT-5.6-luna if non-Anthropic family preferred. Gemini costliest + price rises if campaign slips. Any choice needs operator approval + new locked price table.

## 5. Per-run estimates (note §5, all [inf])

Calibration: observed US$0.0055–0.0075/call (r1-D, r5-F, r6-F; sec: N-S2 §6) matches role model at US$0.0063/call.

| Quantity | F (12 cand) | S\*_F (12 cand) |
|---|---|---|
| Calls/turns | ~71: compiler 1, planner 3, functional critic 4, vision 30, evolution 9, ranker 16, meta-review 3, search 2, assessor 3 | ~52 turns (≈4/candidate + planning + final pick) |
| Peak context/call | ~21k (ranker) | 153k masked; 325k unmasked |
| Total input | ~0.89M | **5.3M masked; 8.7M unmasked** (prefix re-read) |
| Output | ~0.15M | ~0.14M |
| US$ (locked peak) | ~0.45 (0.22 off-peak) | 0.51–1.75 masked; 0.73–2.78 unmasked (80% vs 0% cache hits) |
| Wall, 15 jobs incl. replay | Warm (85 s/job, 50 s/call): 67–80 min; cold (165 s): 87–100 min | Warm 65 min; cold 85 min (50 s/turn); 56–82 min across 40–70 s/turn |

- **Neither fits 60 min** at 50 s/call -> supports N-EM §10.2: preregister 90–100 min cap for all cells, or cut candidate cap to 8–9.
- S* likely uses **6–10x more input tokens than F** (reverse of usual "MAS costs 15x more tokens"); dollars stay small due to cache-hit price (2% of miss). Report tokens and dollars separately.

## 6. Risks & mitigations (note §6)
1. **Alias drift** (changed 2026-09-10): log response model string + request ID per call; interleave cells; change = protocol deviation.
2. **Reasoning accumulation / context rot**: part of hypothesis but may look like weak baseline -> per-turn context logs, JSON-action variant, regression rate vs depth (H5).
3. **>48 MiB body; images in `tool_result`**: frame masking, `file_id`, probes P2/P3.
4. **Unfair-baseline accusations**: frozen role-prompt text, logged engineering hours, charitable variant, identical deterministic summarisers, stratify at 45% threshold (Kim).
5. **Billing artifacts** (Tran & Kiela): use only `usage`; record hits/misses.
6. **Cap asymmetry** (S* 1 call at a time vs F 2): report binding cap; analyse capped runs as censored.
7. **Second-family price changes**: Gemini 2027-01-01; Haiku >100k tier.

## 7. Open questions, probes, decisions (note §7)
Probes (~US$0.10 total, half a day):
- **P1** usage tokens for one 1280×720 PNG on `deepseek-flash`
- **P2** one request with 108 frames: size, latency, acceptance
- **P3** image inside `tool_result` vs following user block
- **P4** multi-turn tools+thinking: passed-back reasoning billed? cache-hit rate?
- **P5** latency at 50k, 150k, 300k context
- **P6** does response report V4.1 version?

Decisions needed:
- S\*_F free vs struct as primary control (**recommended: free**)
- Wall cap 60 vs 90–100 min
- Second family (Haiku 5.5) and roles served: critic, ranker, or both (N-SAF §7 Q5)
- Number of frames ranker sees
- Raise 160k lock to 256k for S* only?

## 8. Sources (note §8)
Verified 2026-10-15: S1 api-docs.deepseek.com/quick_start/pricing; S2 /guides/anthropic_api; S3 /guides/vision; S4 /quick_start/token_usage; S5 /quick_start/rate_limit; S6 /guides/kv_cache; S7 /guides/thinking_mode; S8 /api/create-chat-completion; S9 /updates; S10 arxiv.org/abs/2405.15793 (SWE-agent); S11 arxiv.org/abs/2407.16741 (OpenHands); S12 arxiv.org/abs/2402.01030 (CodeAct); S13 arxiv.org/abs/2407.01489 (Agentless); S14 anthropic.com/engineering/effective-context-engineering-for-ai-agents; S15 anthropic.com/engineering/effective-harnesses-for-long-running-agents; S16 cognition.com/blog/dont-build-multi-agents; S17 arxiv.org/abs/2407.01502 (Kapoor); S18 arxiv.org/abs/2604.02460 (+ html v2) (Tran & Kiela); S19 arxiv.org/html/2512.08296 (Kim); S20 arxiv.org/abs/2508.21433 (Lindenbauer); S21 platform.claude.com/docs/en/about-claude/pricing; S22 …/build-with-claude/vision; S23 …/about-claude/models/overview; S24 ai.google.dev/gemini-api/docs/pricing; S25 …/openai; S26 …/media-resolution; S27 …/image-understanding; S28 developers.openai.com/api/docs/pricing; S29 …/guides/images-vision.
Secondary (not fetched): S30 runtimewire.com/article/deepseek-v4-flash-vision-api-image-billing; ecorpit.com/deepseek-v4-flash-vision-exp-image-token-billing-peak-window-2026/.
Local: N-SAF single_agent_failure_theory.md §1.4, §1.7, §4, §5, §7; N-EM evaluation_methodology.md §2.1–2.3, §5.2, §10.2; N-UG unigen_baseline.md §5.2; N-PW prior_work_scene_generation.md §2.3; N-S2 scenelab_stage2_map.md §2, §3, §6; plan sources/scenelab_plan.md §3, T08, T13.
