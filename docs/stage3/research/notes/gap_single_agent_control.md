# Gap note: a feasible, budget-matched strong single-agent control (S*) for SceneLab Stage 3

**Scope.** This note answers three questions. Can DeepSeek's `deepseek-flash` hold S* (one context that sees up to 12 candidates' evidence)? What is the one consolidated set of single-agent and baseline controls? What would a second-family judge cost? Date: 2026-10-15.

**Tags.** [verified: Sx] means fetched today; the keys resolve in §8. [secondary: …] covers search summaries and the local planning notes (N-xx keys in §8). [recalled] is training memory that was not re-checked. [inference] is my own judgment or arithmetic.

---

## 1. Verified model facts (DeepSeek, as of 2026-10-15)

| Item | Fact | Conflict / consequence |
|---|---|---|
| **Which model is served** | `deepseek-flash` has been **DeepSeek-V4.1-Flash** since the 2026-09-10 release. V4-Flash and V4-Flash-Vision-Exp are retired, and their legacy names are routed to V4.1 [verified: S9, S1] | **Conflict.** The notes call the model "DeepSeek V4 Flash", but the lock (2026-10-05) and every Stage 2 live run came after 09-10, so they ran on V4.1-Flash [inference]. The paper must use that name. The alias can move again [inference] |
| Context / output | 1M context; max output 384K. Default `max_tokens` is 64K with thinking on, 128K at `max` [verified: S1, S8] | The window does not stop S*; SceneLab's own 160k vision-input policy does [secondary: plan §3] |
| Prices | Peak: US$0.30/M input on a cache miss, **US$0.006/M on a cache hit**, US$1.20/M output. Off-peak is half. Peak hours are 01–04 and 06–10 UTC, Mon–Fri [verified: S1] | The locked rates equal today's peak rates, so there is no conflict. In Sydney time (AEDT) peak is 12:00–15:00 and 17:00–21:00 [inference]. Ledger every run at the locked peak rate so time of day cannot confound cost |
| Image input (Anthropic endpoint) | Supported through `image` blocks (base64, url, or file with the Files beta header). Formats JPEG/PNG/GIF/WebP. Limits: **≤600 images per request**; ≤8192 px per side, or ≤4096 px when a request has ≥15 images; 32 MiB per image; **48 MiB request body**. Images are accepted only in `user` messages [verified: S3, S2] | 108 frames (12×9) is within the count limit. Base64 PNGs can exceed 48 MiB well before that, so S* must mask old frames or use `file_id` [inference] |
| Tokens per image | Capped at **1,024 per image**. Images above about 1300×1300 px are downscaled and images below about 544×544 are upscaled. No formula is published, and the response's `usage` is authoritative [verified: S3, S4] | A 1280×720 frame (0.92 MP) is not downscaled, so it costs at most 1,024 tokens. **The exact count is unverified.** Third-party pages report a 384-token cap for the retired Exp model [secondary: S30] |
| Tool calling | `tools` (name, description, input_schema) are supported. `tool_choice` none/auto/any/tool are listed; `disable_parallel_tool_use` and `cache_control` are ignored [verified: S2] | **Conflict.** The Chat Completions reference says forced tool choice returns a 400 in thinking mode [verified: S8]. Use `auto` |
| Thinking with tools | Thinking mode supports tools, but **all previous reasoning must be passed back and is concatenated into context** [verified: S7] | S* cannot mask its own reasoning, so reasoning tokens accumulate. Whether passed-back reasoning is billed as input is not stated |
| Effort | Thinking is on by default at effort `high`. Levels are `none`/`low`/`high`/`max`, with `medium`→`high` and `xhigh`→`high`. Anthropic format: `output_config.effort`; `budget_tokens` is ignored [verified: S7, S8, S2] | SceneLab's high/max settings are valid levels [inference] |
| Determinism | `temperature` has no effect in thinking mode; `top_p` is clamped to 0.95–1.0. **No `seed` parameter** and no determinism guarantee are documented [verified: S7, S8] | Model outputs are not replayable. Reproducibility rests on the recorded responses in each bundle [inference] |
| Caching | Automatic and best-effort, on prefix units; caches clear within hours to days. Usage reports cache-hit and cache-miss token counts. Anthropic-format `cache_control` is ignored; image caching is undocumented [verified: S6, S2] | Masking old observations rewrites the prefix and forfeits cache hits, so mask in batches [inference] |
| Concurrency / timeouts | 2,500 concurrent requests per account for flash, with HTTP 429 above that. The connection closes if inference has not started within 10 min. No RPM/TPM limits are documented [verified: S5] | SceneLab's concurrency of 2 is self-imposed [secondary: N-S2 §6] |
| Unsupported | `document`, `search_result`, `redacted_thinking` and MCP blocks; `top_k` is ignored. No server-side compaction is listed [verified: S2] | S* compaction must happen client-side |

**Verdict [inference].** S* is feasible within provider limits. The binding constraints are elsewhere: SceneLab's 160k input policy, the 48 MiB request body, the reasoning that must be passed back, and degradation from long contexts. Still unverified: the exact token count of a 1280×720 PNG, whether an image inside a `tool_result` is accepted, and how passed-back reasoning is billed and cached (probes in §7).

---

## 2. S* design

### 2.1 What strong-baseline practice says

| Source | What it shows | What S* takes from it |
|---|---|---|
| SWE-agent | The design of the agent–computer interface (ACI) changes agent performance; 12.5% pass@1 on SWE-bench, 87.7% on HumanEvalFix [verified: S10]. Guardrailed edits and collapsed old observations [recalled] | Few typed tools with compact outputs. The patch tool rejects invalid edits before anything runs |
| CodeAct / OpenHands | Executable code as a single action space, up to 20% higher success [verified: S12]. Sandboxed open platform, ICLR 2025 [verified: S11]. Condensers [recalled] | No free-form code: F's roles get no code execution, and SceneLab forbids model-written C# [secondary: N-S2 §2] |
| Agentless | A fixed localise→repair→validate pipeline reaches 32.00% on SWE-bench Lite at US$0.70 [verified: S13] | The non-agentic baseline role is filled by B and B×k |
| Anthropic, context engineering | Context has an "attention budget". Clearing tool results is the lightest form of compaction. Structured notes; lightweight identifiers; a minimal toolset [verified: S14] | Deterministic clearing of old tool results, a notes field, and candidate IDs that can be re-fetched |
| Anthropic, long-running harnesses | A progress file, a JSON feature list, one feature at a time. Agents "declare victory" too early [verified: S15] | A JSON ledger, plus a stop that is gated on the verifier |
| Cognition | A single-threaded linear agent; long tasks need a model that compresses history [verified: S16] | **Not adopted.** LLM compression would add a second context, which makes S* multi-agent [inference] |
| Lindenbauer et al. | Dropping old observations halves cost and matches LLM summarisation (SWE-agent, SWE-bench Verified) [verified: S20] | Supports deterministic masking |
| Kapoor et al. | Control for cost, jointly optimise cost and accuracy, keep holdout sets [verified: S17]. Retry baselines match complex agents [secondary: N-SAF §1.4] | Mandatory B×k, Pareto plots |
| Tran & Kiela | At equal thinking-token budgets, a single agent matches or beats MAS. API budget accounting has artifacts. MAS becomes competitive when the single agent's context use degrades [verified: S18] | Account for tokens actually used, not caps. This is H2's mechanism prediction |
| Kim et al. | The single-agent system has one loop, unified memory and **identical tool APIs**, and was **matched on total reasoning tokens (mean 4,800 per trial) and maximum iterations**, with more rounds of its own. MAS returns turn negative once single-agent accuracy exceeds 45% [verified: S19] | Same tool backends; a turn cap equal to F's call cap; stratify prompts by S*'s first-pass rate |

### 2.2 Tools (deterministic backends shared with F's roles)

| Tool | Returns | Cost |
|---|---|---|
| `list_candidates()` | Table of candidates: id, parent, H status, failing checks, key metrics, the agent's own note | 0 |
| `validate_patch(parent_id\|null, patches\|spec)` | The same allowlisted JSON-pointer patcher and schema check used for evolution, returning errors only | 0 |
| `submit_job(spec_ref, note, best_so_far)` | Creates an immutable candidate, runs one Unity job (blocks 70–165 s), returns a digest (H pass/fail and failing checks) | 1 execution |
| `read_gate_report(id)` | The 14 hard-gate checks, observed vs expected: the same `HardGateReport` the functional critic gets | 0 |
| `read_telemetry_summary(id, cols?, window?)` | The same deterministic summariser B+ uses (min/max/mean/percentiles, first-crossing times, contact events), plus ≤100 raw rows on request | 0 |
| `view_frames(id, cameras?, times?)` | ≤9 frames and numeric luminance metrics, with the same labels and order as the vision critic. Images arrive as a `user` image block after the tool result | ≤9 images |
| `read_mask_stats(id, frame)` | Per-label pixel counts, bounding boxes, robot visibility | 0 |
| `read_logs(id, kind)` | Compile, test-XML and editor errors, truncated to 4k tokens | 0 |
| `search_docs(question)` | **Only in cells matched to E/F**: the same allowlist, ≤3 results, ≤2,000-character excerpts, and the same per-run quota as E/F | quota |
| `submit_final(id)` | Rejected unless the recomputed H passed | stop |

S* never sees the final visual assessor, other runs, or the defect fixture files (the DEC-9 audit applies to its prompt too) [inference].

### 2.3 Context policy (deterministic code only)

- **Pinned raw, at the cacheable prefix:** a system prompt built from the frozen role prompts (planner, critic rubrics, evolution, ranker criteria) with an identical rubric text, the tool schemas, the GoalSpec with its hard constraints, and the caps.
- **Raw while recent:** every tool output and frame from the **last two candidate cycles**.
- **Deterministic digest (about 600 tokens per older candidate):** the ledger row with observed vs expected values, the patch summary and the agent's note. It is generated by the same functions that feed F's critics, so S* gains no information advantage.
- **Masked:** older tool outputs and all older images, replaced by `[cleared: call read_*/view_frames(id)]`. Masking is applied **every third candidate** so the cached prefix survives in between.
- **Never in context:** raw telemetry, which is about 114k characters per job, or roughly 34–57k tokens [inference: synthetic CSV, 0.3–0.5 tokens per character, S4], and any LLM-written summary.
- **Kept regardless:** reasoning, as DeepSeek requires (S7). Hard input cap: a new lock entry `single_agent` at 256k. Above that cap, mask further but never the pinned prefix or the ledger.
- **Variant chosen at burn-in:** native tools vs. JSON actions without `tools`, where reasoning is not re-concatenated (S7). Preregister whichever is stronger, so the baseline gets the charitable choice [inference].

### 2.4 Stopping rule and selection

S* stops on the first of:
1. `submit_final(id)` on a candidate that passes H;
2. any cap binds;
3. a turn cap equal to F's preregistered call cap (about 75);
4. a no-progress rule that mirrors F's (two consecutive windows of three executions with no new H-pass and a deterministic numeric improvement below 0.02; secondary: plan T13).

If S* stops without submitting, the harness selects its last declared `best_so_far`, or failing that the most recent H-passing candidate. Every control then gets the same 3-seed replay and the same final H+V assessor [inference].

### 2.5 Caps

S* gets F's caps exactly: 12 candidate executions, 45 worker-min including the replay reserve, the preregistered wall cap (60, or 90–100 if raised for all cells), US$10 at locked rates, and the same lock (`deepseek-flash`, effort `high`, 8,192 output tokens per turn). It has one context, so it makes one model call at a time (F may run two concurrently). Lineage is free, with no debug or round structure: the structure is F's design, not its budget [inference]. S*'s prompt-engineering hours are logged to match F's.

---

## 3. Consolidated control set

Duplicates in the notes are merged as follows [inference]:
- **M** (all evidence pushed into one context, N-EM §2.2) is **S\*** with push instead of pull. Drop M.
- **A-restart** (N-UG §5.2) and **A×k** are **R_k** at A's information level. Keep only B×k.
- **"A+ with gate report"** (N-SAF §5.3a) is **S\*_B**.
- The plan's **A** is fixed as **A1** (N-UG §5.2).

| ID | Organisation | Information access | Candidates | Budget rule | Matrix |
|---|---|---|---|---|---|
| **A (=A1)** | Sequential chain of role prompts | Compile/import errors plus the *names* of failed tests and gates; no values, telemetry, frames or search | 1 root, ≤2 debug | Equal caps | **Required** (tier 1) |
| **B** | Ladder | + full gate report and telemetry summary | 1 root, ≤2 debug | Equal caps | **Required** |
| **D, F** | Multi-agent | Per ladder (N-S2 §3) | ≤12 | Equal caps | **Required** |
| **S\*_F** | One context with the §2 tools | Everything F's roles see, pulled on demand (search only if F has it) | ≤12, free lineage | F's caps; turn cap = F's call cap; tokens reported | **Required** (tier 2, H2) |
| **B×k** | k independent B restarts with fresh seeds; no shared context; no LLM ranker | B's | k roots, each ≤2 debug | k=4, giving ≤12 executions; also match median worker-minutes to F's (k up to 6 if B's runs come in shorter); equal wall cap. Select best-of-k by H, then deterministic numeric score | **Required** (H6, Kapoor) |
| S\*_B | One context, tools restricted to B's information | Gate report and telemetry summary | ≤3 | B's caps | Optional (independence at low information) |
| A+ | A plus one self-review turn, no new evidence | As A | As A | +1 call per debug step | Optional (seeded defects only; H1 null) |
| A0 | Chain | Compiler errors only | As A | Equal caps | Optional (pipe appendix) |
| S\*_F-struct | S\* forced into F's tree (3 roots, ≤2 debug, 3 rounds) | As S\*_F | As F | As F | Optional (separates context organisation from search policy) |

Leave-one-out cells (F−S, F−E, F−V, D−V) are not single-agent controls and stay as N-EM §2.2 defines them.

**Rules for every cell [inference]:**
1. **Primary comparison:** equal caps.
2. **Secondary comparison:** anytime curves of best-so-far H and Q against executions, worker-minutes and cumulative tokens (input cache-hit, input cache-miss, output including thinking, all from `usage`). Read them at the matched spend; no extra runs needed.
3. **Report per run:** calls, executions, worker-minutes, wall time, which cap bound, and context length per turn (S\*).
4. **Hold fixed:** the same model alias, with the served version string recorded per call.
5. **Selection:** must pass H in every cell.

---

## 4. Second-family judge: shortlist and cost

Per-image tokens for a 1280×720 frame:

| Model (endpoint) | Tokens / 1280×720 | US$/M in / out | Compatibility |
|---|---|---|---|
| **Claude Haiku 5.5** `claude-haiku-5-5` | ⌈1280/28⌉×⌈720/28⌉ = **1,196** [verified formula: S22] | 0.10 / 0.50 for prompts ≤100k tokens (0.50 / 2.50 above) [verified: S21] | Anthropic Messages, the same wire format as SceneLab's adapter. Vision supported, 1M context [verified: S23] |
| **GPT-5.6-luna** | 40×23 patches ×1.2 = **1,104** [verified formula: S29] | 0.20 / 1.20 [verified: S28] | OpenAI native; needs a new adapter |
| **Gemini 3.8 Flash** | **1,120** (default resolution), 560 at `medium` [verified: S26] | 0.75 / 3.75 until 2026-12-31, **doubling on 2027-01-01** [verified: S24] | OpenAI-compatible endpoint, image_url and tools supported (beta) [verified: S25]. Setting the resolution through that endpoint is unverified |
| *DeepSeek reference* | ≤1,024 | 0.30 / 1.20 | — |

**Cost per run** [inference]: per-call token counts are not in the notes, so these are assumptions. Vision call: 9 images plus 3k text in, 1.5–2k out. Ranker comparison: 6–18 images plus 2k text in, 0.4–0.5k out (it compares "fixed shared image sets"; secondary: plan T13).

| Scenario | Haiku 5.5 | GPT-5.6-luna | Gemini 3.8 Flash (default / medium) | DeepSeek peak |
|---|---|---|---|---|
| Worst: 3 trajectories × 12 candidates = 36 calls (324 images); 18 ranker calls × 18 images | **US$0.13** | US$0.27 | US$0.96 / 0.68 | US$0.34 |
| Typical: 24 vision calls; 16 ranker calls × 18 images | US$0.09 | US$0.18 | US$0.66 / 0.45 | US$0.24 |
| Low: 24 vision calls; 16 ranker calls × 6 images | US$0.07 | US$0.14 | US$0.50 / 0.37 | US$0.18 |

The notes' estimate of about US$0.30 per run holds for GPT-5.6-luna, overstates Haiku 5.5 by about 2–4x, and understates Gemini 3.8 Flash by 1.2–3x. Even the worst case over 200 runs costs US$26 (Haiku) to US$191 (Gemini). The 48-bundle judge swap costs under US$1.

**Recommendation [inference].** Use **Haiku 5.5** for H8 and the judge swap: it is the cheapest and needs no adapter work. Keep GPT-5.6-luna as the backup if a non-Anthropic second family is preferred. Gemini is the costliest and its price rises during a slipped campaign. Each choice needs operator approval and a new locked price table.

---

## 5. Per-run estimates

**Calibration.** The observed cost of US$0.0055–0.0075 per call (r1-D, r5-F, r6-F; secondary: N-S2 §6) matches the role model below at US$0.0063 per call [inference].

| Quantity | F (12 candidates) | S\*_F (12 candidates) |
|---|---|---|
| Model calls / turns | ~71: compiler 1, planner 3, functional critic 4, vision 30, evolution 9, ranker 16, meta-review 3, search 2, assessor 3 | ~52 turns (≈4 per candidate, plus planning and the final pick) |
| Peak context per call | ~21k tokens (ranker) | 153k masked; 325k unmasked |
| Total input tokens | ~0.89M | **5.3M masked; 8.7M unmasked** (re-read prefix) |
| Output tokens | ~0.15M | ~0.14M |
| US$ (locked peak rates) | ~0.45 (0.22 off-peak) | 0.51–1.75 masked; 0.73–2.78 unmasked (80% vs 0% cache hits) |
| Wall time, 15 jobs incl. replay | Warm (85 s per job, 50 s per call): 67–80 min. Cold (165 s): 87–100 min | Warm: 65 min. Cold: 85 min (at 50 s per turn; 56–82 min across 40–70 s per turn) |

All figures are [inference]. Neither condition fits 60 minutes at 50 s per call. This supports N-EM §10.2: preregister a 90–100 min cap for every cell, or lower the candidate cap to 8–9. S\* re-reads its own context, so it is likely to use **6–10x more input tokens than F**, the reverse of the usual "MAS costs 15x more tokens" result. Dollar costs stay small because of DeepSeek's 2% cache-hit price. The paper should report tokens and dollars separately.

---

## 6. Risks

1. **Alias drift.** `deepseek-flash` changed model on 2026-09-10 and could change mid-campaign. Mitigation: log the response model string and request ID per call, interleave the cells, and treat a change as a protocol deviation.
2. **Reasoning accumulation and context rot.** Self-conditioning in S\* is part of the hypothesis, but it can also look like a weak baseline. Mitigation: per-turn context logs, the JSON-action variant, and regression rate against depth (H5).
3. **Request body over 48 MiB, and images inside `tool_result`.** Mitigation: frame masking, `file_id`, and probes P2/P3.
4. **Accusations of an unfair baseline.** Mitigation: frozen role-prompt text, logged engineering hours, the charitable variant choice, identical deterministic summarisers, and stratification at the 45% threshold (Kim).
5. **Billing artifacts** (Tran & Kiela). Mitigation: use only `usage` and record cache hits and misses.
6. **Cap asymmetry.** S\* makes one model call at a time while F makes two. Mitigation: report the binding cap and analyse capped runs as censored.
7. **Second-family pricing changes** (Gemini on 2027-01-01; Haiku's tier above 100k tokens).

---

## 7. Open questions and probes (about US$0.10 in total, half a day)

- **P1:** usage tokens for one 1280×720 PNG on `deepseek-flash`.
- **P2:** one request with 108 frames: size, latency, acceptance.
- **P3:** an image inside a `tool_result` vs. a following user block.
- **P4:** a multi-turn tools+thinking exchange: is passed-back reasoning billed, and how often does the cache hit?
- **P5:** latency at 50k, 150k and 300k tokens of context.
- **P6:** does the response report the V4.1 version?

**Decisions needed:**
- S\*_F free vs. struct as the primary control (recommended: free);
- the wall cap (60 vs. 90–100 min);
- the second family (Haiku 5.5) and which roles it serves (critic, ranker, or both: N-SAF §7 Q5);
- how many frames the ranker sees;
- whether the 160k lock is raised to 256k for S\* only.

---

## 8. Sources

**Verified today:**
- S1 https://api-docs.deepseek.com/quick_start/pricing
- S2 https://api-docs.deepseek.com/guides/anthropic_api
- S3 https://api-docs.deepseek.com/guides/vision
- S4 https://api-docs.deepseek.com/quick_start/token_usage
- S5 https://api-docs.deepseek.com/quick_start/rate_limit
- S6 https://api-docs.deepseek.com/guides/kv_cache
- S7 https://api-docs.deepseek.com/guides/thinking_mode
- S8 https://api-docs.deepseek.com/api/create-chat-completion
- S9 https://api-docs.deepseek.com/updates
- S10 https://arxiv.org/abs/2405.15793
- S11 https://arxiv.org/abs/2407.16741
- S12 https://arxiv.org/abs/2402.01030
- S13 https://arxiv.org/abs/2407.01489
- S14 https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents
- S15 https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents
- S16 https://cognition.com/blog/dont-build-multi-agents
- S17 https://arxiv.org/abs/2407.01502
- S18 https://arxiv.org/abs/2604.02460 and https://arxiv.org/html/2604.02460v2
- S19 https://arxiv.org/html/2512.08296
- S20 https://arxiv.org/abs/2508.21433
- S21 https://platform.claude.com/docs/en/about-claude/pricing
- S22 https://platform.claude.com/docs/en/build-with-claude/vision
- S23 https://platform.claude.com/docs/en/about-claude/models/overview
- S24 https://ai.google.dev/gemini-api/docs/pricing
- S25 https://ai.google.dev/gemini-api/docs/openai
- S26 https://ai.google.dev/gemini-api/docs/media-resolution
- S27 https://ai.google.dev/gemini-api/docs/image-understanding
- S28 https://developers.openai.com/api/docs/pricing
- S29 https://developers.openai.com/api/docs/guides/images-vision

**Secondary (search summaries, not fetched):**
- S30 https://runtimewire.com/article/deepseek-v4-flash-vision-api-image-billing and https://ecorpit.com/deepseek-v4-flash-vision-exp-image-token-billing-peak-window-2026/

**Local notes:**
- N-SAF `notes/single_agent_failure_theory.md` §1.4, §1.7, §4, §5, §7
- N-EM `notes/evaluation_methodology.md` §2.1–2.3, §5.2, §10.2
- N-UG `notes/unigen_baseline.md` §5.2
- N-PW `notes/prior_work_scene_generation.md` §2.3
- N-S2 `notes/scenelab_stage2_map.md` §2, §3, §6
- plan `sources/scenelab_plan.md` §3, T08, T13
