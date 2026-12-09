# Model gateway (T08)

`scenelab.models.gateway.ModelGateway` implements `ModelPort` (`generate_text`, `generate_vision`,
`quote_call`). Every call goes **approved model → idempotency lookup → deadline → quote → reserve →
concurrency slot → send → validate → one repair → settle**.

| Rule | Behaviour |
|---|---|
| Approved models only | Roles map to model ids in the live lock `config/models.v2.lock.json` (DEC-43; `config/models.lock.json` is the held-out pilot's pinned DeepSeek lock, kept as the record); an unknown or unapproved id is `POLICY_DENIED`, and a provider answering with a different model is a policy failure. |
| Reserve before send | A quote bounds the initial call **and** the one schema-repair call (the repair re-sends the input, the previous reply and the repair instruction). A denied reservation makes no provider call. |
| Exact rates | Reported usage is priced at the locked rates; missing usage is charged at the call's upper bound; unusable output is never refunded. |
| Never resend an uncertain call | Timeouts, dropped connections and 5xx are `INDETERMINATE`: the reservation is consumed conservatively and the same idempotency key is not resent. A deliberate new attempt uses a new key. |
| Retry only what was never processed | HTTP 429/529 are retried (max 2, deadline-aware) inside the same reservation. The Anthropic SDK client is built with `max_retries=0` so no hidden retry exists. |
| Idempotent | A duplicate idempotency key returns the stored response without a second call. |
| Concurrency | At most 2 concurrent provider calls (configurable); waiting counts against the deadline. |
| Role limits | Max output tokens: 16384 for every role since DEC-43 (stage 3 planners and S\* turns: 32,768, a DEC-43 amendment after dev run r7) (Claude Haiku 5.5's thinking counts toward the cap; the DeepSeek-calibrated caps stay in the pinned lock); input limits are locked per role and checked before reservation; images follow the locked billing rule or are rejected. |
| Monthly cap | A live gateway (`build_gateway(live=True)`) mirrors every reservation and settlement into the monthly spend guard (`scenelab.models.monthly_budget`, DEC-43): all live API spend on the machine stays within `SCENELAB_MONTHLY_BUDGET_USD` (US$100) per UTC calendar month, and a reservation that would cross it is refused before the run's ledger reserves anything. `scripts/monthly_spend.py` prints the month's total. |
| Live safety | Live providers are refused until `price_source.verified_by_operator=true`; the credential is read from the environment variable named in the adapter, never from the repo. Logs and errors are redacted. |

Notes specific to the locked provider (**Claude Haiku 5.5**, since DEC-43 on 2026-10-21): every role
maps to `claude-haiku-5-5` at `output_config.effort="high"` through Anthropic's own API, with the key in
`ANTHROPIC_API_KEY` (`.env`). Sampling stays at the provider default (the lock records
`temperature=null`; Haiku 5.5 rejects other values), thinking stays adaptive and its blocks are dropped
so only answer text is validated, and thinking tokens count toward `max_tokens` — a role limit that is
too tight shows up as a truncated reply and a `MODEL_SCHEMA_INVALID` after the repair. A request whose
prompt is over 100,000 tokens pays Haiku 5.5's long-context rates for every token (`long_context` in the
lock; the gateway's bounds and costs follow it). Server-side fallbacks stay off because a fallback would
change the model and price. `price_source.verified_by_operator=true` records the rates the operator
verified on 2026-10-15 (DEC-36), re-read on Anthropic's pricing page on 2026-10-21.

Before DEC-43 every role ran on **DeepSeek V4 Flash** (`deepseek-flash`, effort max, through
`https://api.deepseek.com/anthropic`, locked at DeepSeek's peak rates); that table stays byte for byte in
`config/models.lock.json` because the held-out pilot pins it. The visual gate V was calibrated with the
DeepSeek vision critic, so real runs with the Haiku critic report `v_calibrated=false` until V is
calibrated again (S3-B48).

**Status:** the mock-provider behaviour and the live path are verified. The live text canary passed on
2026-10-05 (schema-valid on the first attempt, no repair, USD 0.000152) and a vision transport probe
returned the correct answer for a 1280×720 PNG. The vision canary inside `model-canary` still reports
`not_run` until real verified Unity frames exist.
