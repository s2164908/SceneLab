# DeepSeek API probes DP1 to DP6 (S3-B04)

**15 October 2026, E1 lane (an AI agent lane under DEC-30).** Live probes of `deepseek-flash` through the
Anthropic-compatible endpoint SceneLab uses (`https://api.deepseek.com/anthropic`), answering the six
questions backlog item S3-B04 lists ([07 §3.1](../docs/stage3/07_work_plan_timeline_and_risks.md#31-e1-lane-backend-orchestration-agents))
for the single-agent control S\* (S3-B15) and risk RK7. Raw records: [`artifacts/deepseek-probes-r1/`](../artifacts/deepseek-probes-r1/).
Script: [`scripts/deepseek_probes.py`](../scripts/deepseek_probes.py).

## Answers

| Probe | Question | Answer (measured) | Consequence for stage 3 |
|---|---|---|---|
| DP1 | Image tokens | A 1280×720 PNG frame costs **579 input tokens** (the same per frame with two frames, and over 108 frames: 62,532 tokens for 108). 640×360 costs 193 and 1920×1080 costs 969, so the count grows with resolution but less than with pixel count. | The plan's ≤ 1,024 tokens per frame is a safe upper bound; measured, the 9-frame critic bundle is about 5.2k tokens and S\*'s 108 frames about 63k. |
| DP2 | Images inside `tool_result` | **Accepted and seen.** An image block inside a `tool_result` returned HTTP 200 and the model named the frame's colour ("Blue."); an image in a user block after a text `tool_result` also worked. | S\* can return frames from its `view_frames` tool natively; no workaround is needed. |
| DP3 | Reasoning billing | **Reasoning is billed as output; passed-back reasoning is not billed as input.** A one-word answer after reasoning billed 44 to 49 output tokens for 136 to 167 characters of thinking. In a tools exchange, the second turn's input was identical (641 tokens) whether the first turn's 450 characters of thinking (287 output tokens) were passed back or stripped, and the stripped request was accepted. Repeated with a short (99 characters) and a long reasoning turn. | Reasoning does not accumulate in S\*'s billed input on this endpoint, so the plan's "reasoning tokens accumulating in context" risk (RK7) is a context-length question only, not a cost one; the JSON-action variant is not needed to avoid re-billing. Whether the model still *sees* passed-back reasoning was not tested. |
| DP4 | Request body size | **108 real frames in one request were accepted**: a 33.1 MB body, 12.1 s, 62.6k input tokens. Incompressible frames bracket the limit: 44.3 MB (12 frames) was accepted, 51.7 MB (14 frames) was refused with HTTP 413 "Failed to buffer the request body: length limit exceeded", consistent with the documented 48 MiB. | Real Unity frames (130 to 300 KB as PNG) leave S\* far from the limit even unmasked; the 40 MiB masking threshold of RK7 stays as a guard. A 413 is a definite rejection and bills nothing. |
| DP5 | Caching | **The prefix cache hits, for text and for images.** A repeated 54k-token text prefix read 53,888 tokens from the cache 5 s later (billed at US$0.006/M instead of US$0.30/M); a repeated prefix of text plus 6 frames read 8,192 cached tokens and paid full rate for only 148. Cache reads come in 64-token units; a two-turn tools exchange read 256 cached tokens on its second turn. | S\*'s re-read context is mostly billed at the cache rate, as the plan's cost model assumed (≈ 80% hits); masking should rewrite the prefix in batches, as planned, to keep the hits. |
| DP6 | Concurrency | **2, 4 and 8 concurrent requests all succeeded** (HTTP 200, no 429), each in about 0.7 to 1.2 s, the batch of 8 in 1.17 s. | MA's critic concurrency of 2 is far below any limit; concurrency is not a constraint for any cell. |
| Also | Served model version (the research note's P6) | Every response reports the model as `deepseek-flash`, the alias, not a version string. | The alias's underlying version cannot be read from responses; log the alias, the request id and the date, and treat an announced alias change as a protocol deviation (the note's risk 1). |

## Method

- 36 calls on 15 Oct 2026 between 07:57 and 07:59 UTC, through the Anthropic SDK with SDK retries off,
  `output_config.effort` `low` except where reasoning was wanted (`high`). Frames are the nine committed
  stage 2 reference captures (`artifacts/execution-reference/frames/`, 1280×720 PNG from real Unity),
  repeated to 108; the body-size bracket used seeded incompressible noise frames, and DP2 a solid blue frame.
- Token counts are the response's `usage` (`input_tokens` + `cache_read_input_tokens` +
  `cache_creation_input_tokens`); per-image tokens subtract the text-only baseline (46 tokens).
- Every call reserved its worst case against `--budget-usd` before it was sent: US$0.50 for the main run,
  US$0.10 for the DP3 repeat.

## Spend

US$0.0418 in all at the locked peak rates of `config/models.lock.json` (cache reads at the cache rate),
US$0.0625 if every input token were billed at the cache-miss rate: US$0.0409 (32 calls, the main run) and
US$0.0008 (4 calls, the DP3 repeat). This is stage 3 spend under the US$600 cap (DEC-33) and within the
lane's US$2 probe allowance.

## Limits

- One run each, on one day, during DeepSeek's peak hours; latencies are single samples. Concurrency was
  tested only to 8 and with tiny requests.
- DP3 shows passed-back reasoning is not *billed*; it does not show whether the model uses it.
- The probes ran with `effort` `low` or `high`; the locked roles use `max` for planners and evolution.
- DP1's per-image count is for this endpoint and these frames; the resize rule behind it is not documented.
