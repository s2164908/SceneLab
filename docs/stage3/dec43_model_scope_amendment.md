# DEC-43 model-scope amendment: a proposal (23 Oct 2026)

**For the operator's approval at Prereg-1.** This file only proposes. The plan documents (01, 03, 04, 06, 07 and 08) are
edited after the operator's yes, and not before. It closes gap 1 of the readiness snapshot
([`prereg1_readiness_2026-10-23.md`](prereg1_readiness_2026-10-23.md)). Lane A (an AI agent) drafted it at the manager's
request.

## Why

The plan scopes every claim "with DeepSeek-V4.1-Flash" (01 KD13, decided at OD-1). Two later decisions changed that:

- **DEC-43 (21 Oct)** moved every model call to Claude Haiku 5.5 (`claude-haiku-5-5`, effort high; output caps 16,384, or
  32,768 for the planners and every S\* and S\*-struct turn), under a US$100-a-month guard. It supersedes DEC-38 and
  amends DEC-33, DEC-36 and DEC-41.
- **DEC-44 (21 Oct)** froze `visual-gate-v2`, calibrated on the Haiku critic.

DEC-43 records these consequences:

- V had to be calibrated again (now V2, same-family).
- The agent raters (Claude sessions) are now the generator's family.
- The offline judge and the FM annotator run on the generator's own model.
- Stage 2, the DEC-9 re-run and the held-out pilot ran on DeepSeek, so they are not like-for-like with stage 3.
- DEC-41's change policy moves to Anthropic.

HANDOFF §6 item 12: "Prereg-1 must name the model change against stage 2 and the pilot". Prereg-1 item 1 freezes the
readings that still name DeepSeek.

## 1. The claim-scope sentence (KD13 as it should read)

> **KD13 Model scope.** Every model role in every cell, construction and verification alike, uses Claude Haiku 5.5
> (`claude-haiku-5-5`, effort high), so a comparison between cells is never a comparison of models (DEC-43). Every claim
> is scoped "with Claude Haiku 5.5". The served model string and request id are logged per call. A version, deprecation
> or price change of `claude-haiku-5-5` during the campaign is a stop-and-decide event for the operator (DEC-43, amending
> DEC-41). No second model family judges the runs, so the judge and annotator agreements and V2's calibration are
> same-family. A second-family generator replication (EXT-0) runs only if the operator restores a second family
> (decision D2 below).

The short form, for every reading and the abstract: **"(with Claude Haiku 5.5)"**.

## 2. Every passage that names DeepSeek as the study model

Each line number is as of commit `e45a31c`. The quotes are excerpts of the line, and each proposed replacement
changes only the quoted words.

### 01 (research framing)

| Where | Current text | Proposed |
|---|---|---|
| 01:36 (Model scope) | "Every construction role in every confirmatory run uses one model, served through the alias `deepseek-flash`, which has served DeepSeek-V4.1-Flash since 2026-09-10 … Every claim is therefore scoped "with DeepSeek-V4.1-Flash" (key decision KD13). The served version and request id are logged per call, and an alias change is a recorded deviation. A second model family, Claude Haiku 5.5, is used only for offline judging, failure-mode annotation and the first capacity-triggered extension, EXT-0, which replicates the organisation contrast with Haiku as generator." | "Every model role in every confirmatory run, construction and verification alike, uses one model: Claude Haiku 5.5 (`claude-haiku-5-5`, effort high; DEC-43, 21 Oct 2026, which replaced DeepSeek-V4.1-Flash before any Study 1 run). Every claim is therefore scoped "with Claude Haiku 5.5" (key decision KD13). The served model string and request id are logged per call, and a provider-side change of the model is a stop-and-decide event for the operator. No second model family judges the runs: the offline judge, the failure-mode annotator and V2's critic run on the same model, and the agent raters are the same family (06 §15). Stage 2, the DEC-9 re-run and the held-out pilot ran on DeepSeek-V4.1-Flash and are not like-for-like with stage 3." |
| 01:257 (what is new) | "one generator family (DeepSeek-V4.1-Flash) for every confirmatory run; a second family (Claude Haiku 5.5) for offline judging, failure-mode annotation and the EXT-0 replication" | "one model (Claude Haiku 5.5) for every role in every confirmatory run, with judging, annotation and V calibrated on the same family (a second family only if the operator restores one, EXT-0)" |
| 01:268 (out of scope) | "claims … beyond DeepSeek-V4.1-Flash" | "claims … beyond Claude Haiku 5.5" |
| 01:313 (KD13 row) | "DeepSeek-V4.1-Flash for all construction roles; every claim scoped to it; EXT-0 first in the extension order" \| OD-1 | "Claude Haiku 5.5 for every model role (DEC-43); every claim scoped to it; a provider-side change is stop-and-decide; EXT-0 as decided at D2" \| OD-1, DEC-43 |
| 01:408 (EXT-0 in the glossary) | "EXT-0 Claude Haiku 5.5 as generator (MA vs S\*-struct, 16 Track G blocks)" | per D2: "EXT-0 a second-family generator (…) (MA vs S\*-struct, 16 Track G blocks)", or "EXT-0 retired (DEC-43 made Haiku the study model)" |
| 01:388 (DP1–DP6) | "DeepSeek API probes in W0" | Unchanged, as history; add "(superseded by DEC-43's adapter and live checks, S3-B47)". |

### 03 (agent architecture)

| Where | Current text | Proposed |
|---|---|---|
| 03:240 (role catalogue lead) | "All model roles, including Study 2's construction roles and the scouts, use `deepseek-flash`, served as DeepSeek-V4.1-Flash since 2026-09-10, with tool choice `auto` (forced tool choice is rejected in thinking mode …). Stage 2's per-role settings are identical in every cell: effort `high` and 8,192 output tokens, except the functional critic (4,096) and the ranker (effort `max`, 1,024) … every claim is scoped "with DeepSeek-V4.1-Flash" (KD13). Claude Haiku 5.5 is used only offline (judge swap, failure-mode annotation) and as generator in extension EXT-0." | "All model roles, including Study 2's construction roles and the scouts, use Claude Haiku 5.5 (`claude-haiku-5-5`, DEC-43) at effort `high`, identical in every cell: 16,384 output tokens, and 32,768 for the planners and every S\* and S\*-struct turn (the stage 3 lock, `config/models.stage3.lock.json`). Thinking counts toward each cap. Served model string, request id, and input and output tokens are logged per call; every claim is scoped "with Claude Haiku 5.5" (KD13). The offline judge and the failure-mode annotator use the same model (DEC-43)." The tool-choice clause is to be re-checked against the Claude adapter. |
| 03:259 (Asset Scout row) | "`deepseek-flash`, high / 8,192" | "`claude-haiku-5-5`, high / 16,384" (Study 3a, Prereg-2) |
| 03:196 (Study 2 caps) | "four times the DeepSeek-era 500k and 80k" | Unchanged: it records why DEC-45 raised the caps. |

### 04 (failure modes and ablations)

| Where | Current text | Proposed |
|---|---|---|
| 04:69 (Model scope row) | "Every LLM role in every cell uses `deepseek-flash`, served as DeepSeek-V4.1-Flash, and every claim is scoped to it (key decision KD13); Claude Haiku 5.5 is used only offline and in extension EXT-0" | "Every LLM role in every cell uses Claude Haiku 5.5 (DEC-43), and every claim is scoped to it (key decision KD13); judging and annotation are same-model, rating is same-family" |
| 04:202 (C2 claim) | ""Context separation adds Δ (with DeepSeek-V4.1-Flash)"" | ""Context separation adds Δ (with Claude Haiku 5.5)"" |
| 04:466 (priors row) | "EXT-0 tests generator dependence only if capacity allows" | per D2: unchanged with a second family, or "generator dependence is untested (one family; DEC-43)" |

### 05 (environments, assets and benchmarks)

No passage names DeepSeek as the study model. 05:48 lists "EXT-0..EXT-8" by name only.

### 06 (evaluation protocol)

| Where | Current text | Proposed |
|---|---|---|
| 06:66 (Model scope) | "Every agent role uses the `deepseek-flash` alias, serving **DeepSeek-V4.1-Flash** since 2026-09-10 …; every claim is scoped to that model (key decision KD13 …). Claude Haiku 5.5 is the second model family: offline judging, failure annotation and an optional generator replication." | "Every agent role uses **Claude Haiku 5.5** (`claude-haiku-5-5`, effort high; DEC-43, 21 Oct 2026); every claim is scoped to that model (key decision KD13 …). There is no second model family in the study: the offline judge, the failure annotator and V2's critic are the same model, and the agent raters the same family. The held-out pilot and stage 2 ran on DeepSeek-V4.1-Flash." |
| 06:297 (§5.3 reading, C1 rejects) | ""Motion-time evidence is needed for hazard-dense robot prompts (with DeepSeek-V4.1-Flash)"" | ""… (with Claude Haiku 5.5)"" |
| 06:391 (banned wordings) | "claims beyond the two families, hazard-dense prompts and DeepSeek-V4.1-Flash" | "… and Claude Haiku 5.5" |
| 06:496 (§9.3 self-preference) | "Generator, critics and ranker share the DeepSeek family, so offline study O3 re-judges with Claude Haiku 5.5 (operator decision OD-12), and failure annotation uses Haiku 5.5" | "Generator, critics, ranker, the offline judge and the failure annotator are all Claude Haiku 5.5 (DEC-43), and the agent raters are Claude sessions: self-preference cannot be separated from quality. Every judge, annotator and rater agreement is reported as same-family; O3 re-judges with a second family only per D3." |
| 06:518 (O1 items and model) | "DeepSeek vision critic, S\*, Haiku 5.5" | "the Haiku 5.5 vision critic, S\*; a second family per D3" |
| 06:521 (O4) | "DeepSeek vision critic and Haiku 5.5" | "the Haiku 5.5 vision critic (a second family per D3)" |
| 06:525 (O8) | "DeepSeek vision critic" | "the Haiku 5.5 vision critic" |
| 06:602 (§14 bundle) | "DeepSeek offers no sampling seed, so behaviour is reproduced from recorded responses" | "The provider offers no sampling seed, so behaviour is reproduced from recorded responses" (to be checked against Anthropic's API reference when the edit is made) |
| 06:616 (§15 threats) | "One generator family; alias drift \| Claims scoped to DeepSeek-V4.1-Flash; served version logged; EXT-0; O3" | "One model for every role, and same-family judging and rating \| Claims scoped to Claude Haiku 5.5; served model and request id logged; a provider-side change is stop-and-decide (DEC-43); same-family labels on V2 and every agreement; EXT-0 and O3 per D2 and D3" |
| 06:626 (§15 threats) | "One stochastic run per block × cell (DeepSeek has no seed)" | "One stochastic run per block × cell (the provider has no seed)" |

### 07 (work plan)

| Where | Current text | Proposed |
|---|---|---|
| 07:668 (OD-1 row) | "Adopt KD1–KD4 and KD13 (… scope DeepSeek-V4.1-Flash)" | "Adopt KD1–KD4 and KD13 (… scope Claude Haiku 5.5, DEC-43)" |
| 07:679 (OD-12 row) | "Claude Haiku 5.5 as second model family (offline judging, FM annotation, EXT-0 generator); locked prices" | "Superseded: DEC-38 then DEC-43 (Haiku 5.5 is the study model); the second-family question is D2 and D3" |
| 07:595–612 (§6.6 dollars) | Already carries "**DEC-43 (2026-10-21) amends this section**", and keeps the DeepSeek table "as written". | Unchanged. |
| 07:71, 07:159, 07:179 (DP1–DP6, S3-B04) | "DeepSeek API probes", "DeepSeek probes DP1–DP6" | Unchanged, as history; note S3-B47 as their successor. |

### Also in 08 (paper plan), which carries the claim wording into the paper

| Where | Current text | Proposed |
|---|---|---|
| 08:123, 08:127 (abstract drafts) | "with every agent using DeepSeek-V4.1-Flash"; "(all agents DeepSeek-V4.1-Flash; …)" | "with every agent using Claude Haiku 5.5"; "(all agents Claude Haiku 5.5; …)" |
| 08:234 (§ ethics and AI use) | "DeepSeek-V4.1-Flash for agents, Claude Haiku 5.5 for judging" | "Claude Haiku 5.5 for every agent and for judging (same model; DEC-43)" |
| 08:250 (Story-1) | ""… (with DeepSeek-V4.1-Flash)"" | ""… (with Claude Haiku 5.5)"" |
| 08:285 (EXT-0 ran) | "MA vs S\*-struct with Claude Haiku 5.5 as generator" | per D2 |
| 08:301 (language-model use statement) | "All agent roles … used DeepSeek-V4.1-Flash; Claude Haiku 5.5 was used only for offline judging and failure-mode annotation [and the generator replication]" | "All agent roles … and the offline judge and failure-mode annotator used Claude Haiku 5.5; the agent raters were Claude sessions [and the generator replication used …]" |
| 08:366 (review checklist) | "Every claim scoped "with DeepSeek-V4.1-Flash" (the lock's "V4 Flash" label corrected)" | "Every claim scoped "with Claude Haiku 5.5"" |

## 3. What changes in the threats and limitations

1. **Same family everywhere.** DEC-31 promised raters "from a model family that no stage 3 run role uses, never Claude
   Haiku 5.5". Under DEC-43, the agent raters (Claude Code sessions) are the generator's family, though not its model.
   - The offline judge and the FM annotator run on the generator's own model.
   - V2 is calibrated by a Haiku critic against Claude raters (DEC-44).
   - Every rater–critic, rater–judge and judge agreement, and V2 itself, is labelled same-family, and self-preference
     (06 §9.3) cannot be separated from quality.
   - DVC and every confirmatory test are untouched, because they are rater-free and model-free (non-model code
     computes them from engine output). This should be said in the same sentence.
2. **Not like-for-like with the past.**
   - Stage 2, the DEC-9 re-run and the held-out pilot ran on DeepSeek-V4.1-Flash; the pilot spans DEC-41's two provider
     epochs, V4.1-Flash and V4.1-Flash-1017.
   - Stage 3 numbers are not compared with stage 2's or the pilot's as if one model produced both.
   - V1 stays the reference for stage 2 and the pilot; V2 for stage 3.
3. **The served-model policy moves to Anthropic.**
   - The lock pins `claude-haiku-5-5` at effort high with its output caps and locked prices.
   - Every call logs the served model string and request id.
   - A version, deprecation or price change during the campaign is a stop-and-decide event (DEC-43), and a change is a
     typed deviation creating a new study version (06 §8.4).
   - DEC-41's DeepSeek epochs remain the pilot's limitation only.
4. **One model, one family.** The claims hold for one model of one family. Generator dependence is untested unless D2
   restores a second family, and a null is not evidence about other models.
5. **Budget.**
   - The US$100-a-month guard can stop a run on spend; a guard refusal is ATTENTION, not an outcome (checklist §6 (f)).
   - The per-run caps are unchanged.
   - Haiku's long-prompt rate (over 100,000 prompt tokens) makes S\* and S\*-struct costlier per run than MA. That is
     reported in the cost table, not matched (KD7).

## 4. Operator decisions inside this amendment

- **D1:** adopt §1's KD13 sentence and §2's replacements (OD-1 re-decided under DEC-43).
- **D2: EXT-0.** Its premise ("Claude Haiku 5.5 as generator") became the study itself. Proposed: **retire EXT-0** and
  state generator dependence as a limitation, unless the operator restores a second family, for example DeepSeek-V4.1-Flash
  with its own key after the pilot's `DONE`, within the monthly cap. Then EXT-0 is "MA vs S\*-struct with the second
  family as generator, 16 Track G blocks", as before.
- **D3: O3, the judge-family swap, and O1, O4 and O8's second vision model.** Proposed: **same-family only** (O3 reported
  as a same-model re-judge, which tests nothing about self-preference and is labelled so), unless D2 restores a second
  family. In that case O3 re-judges with it and O1, O4 and O8 add it beside the Haiku critic.
- **D4: DEC-31's rater-independence sentence.** Restate it as "agent raters are Claude sessions, never `claude-haiku-5-5`
  itself, so they are the generator's family but not its model; every rater result is labelled agent-rated and
  same-family". Booked human raters (OD-7) would restore independence.

## 5. The checklist row Prereg-1 needs

Proposed as a new row 15 in [`prereg1_checklist.md`](prereg1_checklist.md) §1 (the operator adds it with D1):

| # | Item frozen in Prereg-1 | Source in the plan | Owner | Artifact | Ready by |
|---|---|---|---|---|---|
| 15 | Model scope under DEC-43: the claim scope "with Claude Haiku 5.5" (KD13 as amended); the model change against stage 2 and the pilot (DeepSeek-V4.1-Flash, DEC-41's epochs); same-family judging, annotation, rating and V2 (DEC-43, DEC-44); the served-model change policy; EXT-0 and O3 as decided at D2 and D3 | 01 KD13; 06's model-scope paragraph (line 66), §5.3, §9.3, §15; DEC-43, DEC-44; [this file](dec43_model_scope_amendment.md) | E1 (this draft); operator approves D1 to D4 | Prereg text and the amended plan files | W6 Thu |
