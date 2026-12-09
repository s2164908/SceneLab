# Human setup and review checklist

Fill in the **immediate unblockers** first. The remaining sections can be completed when their
upstream evidence is ready. This document records human decisions, access, account actions and
human reviews; automation can perform implementation, installation where authorized, tests,
capture, verification, recovery and reporting after those prerequisites are supplied.

Use `TODO`, `READY`, `BLOCKED`, or `DECLINED` for setup items. A gate is `PENDING`, `PASS`, or `FAIL`
only after its evidence exists. Fill in an owner, date and a sanitized evidence path or ticket for
each completed item. A checked box alone does not prove a gate passed.

**Secret handling:** enter secret-manager references or environment-variable names here, never
API keys, passwords, bearer tokens, licence serials, private keys or credential-bearing URLs.
Provision values directly in an untracked `.env`, the service environment, n8n's credential store
or the chosen secret manager. Human access can use an existing secure channel; secrets should not
be sent in chat or committed Markdown.

**Current target (filled 2026-10-05):** the operator's Windows 11 workstation — Lenovo Legion 5
82JU, Ryzen 7 5800H, 16 GB RAM, NVIDIA RTX 3060 Laptop 6 GB (driver 546.30), external SSD `E:`.
Unity Hub 3.22.2, Unity 6.3 LTS `6000.3.25f1` with an activated Unity Personal licence, PostgreSQL
16.15, Redis 7.4.11 (Docker), n8n 2.41.6, Node 24.21.0, Python 3.12.15 (uv) and .NET SDK 8.0.425 are
installed; the model gateway runs on DeepSeek V4 Flash (`deepseek-flash`, with each role's effort calibrated in `config/models.lock.json`) with a live
text canary and vision transport verified. S0 and the real Unity gates have since passed on this
machine (from 2026-10-05). Use `docs/status.md` and actual gate artifacts for current code status,
and [`roadmap.md`](roadmap.md#decisions-and-human-inputs) for what each open item below unblocks.

## 1. Immediate unblockers

### U1 — Provide one accessible native Unity worker (T00, S0/H1a)

- [x] Confirm the selected workstation is supported with a working GPU
  graphics device for **native Unity Editor execution**. Python service containers do not prove
  Unity GPU compatibility. Check
  the target against the [Unity 6.3 system requirements](https://docs.unity3d.com/6000.3/Documentation/Manual/system-requirements.html).
  The plan does not prescribe a VRAM/RAM/disk minimum beyond a supported runtime; record actual
  capacity rather than assuming the development laptop or a generic cloud GPU is suitable.
- [x] Provide connection details and authorize the implementation team/automation to access the
  selected account, install the approved runtime if needed, copy the owned project, create/delete
  disposable job workspaces, run batch tests and render frames on this worker.
- [ ] Reserve usable worker time and scratch/output space. Confirm a GPU rendering session works
  for batch execution and record display/driver setup the operator must perform. The migration
  README now records this Windows 11 workstation; scratch space is reserved, while the GPU render
  session still has to be proven by S0 after the Windows supervisor lands.

**Current launch support:** macOS/Linux use owned process-group supervision. Windows launches
deliberately fail closed until a verified Job Object supervisor exists; the Windows worker therefore
requires that implementation/verification first, even though the editor, GPU and licence are ready.

| Information to provide | Editable value |
|---|---|
| Worker ID and hardware/provider | `Legion-5-82JU (local operator workstation, no cloud provider)` |
| Hostname or connection target; VPN/jump-host requirement | `Local machine; no VPN or jump host` |
| Access method, account name, secure credential reference | `Local Windows account 'user'; operator authorized automation on 2026-10-05 (no remote credential)` |
| OS name/version and CPU architecture | `Windows 11 Home 10.0.22631, x86_64` |
| CPU / RAM / GPU model / GPU driver version | `Ryzen 7 5800H (8C/16T) / 15.9 GB RAM / RTX 3060 Laptop 6 GB (6144 MiB) / driver 546.30, CUDA 12.3` |
| Available scratch disk and artifact disk capacity | `E: NTFS "ExternalSSD", 931.5 GB total, ~912 GB free on 2026-10-05` |
| Absolute checkout/template/workspace/cache/temp/output paths | `checkout E:\DEV\SceneLab_Prototype; tools E:\tools; runtime E:\SceneLabRuntime (var, tmp, pgdata, logs); Unity E:\Unity; smoke output E:\SceneLabRuntime\var\s0-smoke-windows-001; owned template E:\DEV\SceneLab_Prototype\UnityProject` |
| Installed editor absolute executable path, or installation authorization | `E:\Unity\Editor\6000.3.25f1\Editor\Unity.exe` |
| Available dates, hours and maximum worker/hosting spend | `Local machine, unlimited availability; no hosting spend; per-run Unity worker budget 2700 s from config/policy.yaml` |
| Status / human owner / date / evidence or access ticket | `READY / s2164908 / 2026-10-05 / E:\SceneLabRuntime\setup-record.md; docs/status.md` |

### U2 — Activate and confirm the Unity licence and real runtime pins (T00–T04)

- [x] The account/licence owner selects an entitlement appropriate to the intended worker and
  batch/editor use, accepts any required account terms and performs interactive activation where
  necessary. Supply a **non-secret** entitlement/activation confirmation and allowed concurrent
  execution count. There is no licence bypass.
- [x] Prefer Unity **6.3 LTS**, but select an exact installed stable patch only on the target worker.
  Supply the installed patch/path and exact URP and Unity Test Framework package versions, or
  authorize automation to discover/import them. Do not fill these with family names, guesses, or
  the synthetic `6000.3.999f1` / `99.8.x` versions from runtime tests.
- [x] Confirm that the owned primitive robot, materials and template may be used, copied to
  disposable workspaces and included in the internal research bundle. Any new third-party asset
  requires its owner's permission and licence record; none is required by the planned MVP.

| Information to provide | Editable value |
|---|---|
| Licence owner; mode (`personal`, `pro`, `enterprise`, `build_server`) | `s2164908; personal (Unity Personal)` |
| Non-secret activation/entitlement evidence; renewal/expiry constraints | `Batch-mode launch on 2026-10-05 resolved the entitlement ("Product: Unity Personal"), updated the licence and created a project; log E:\SceneLabRuntime\logs\unity-licence-check.log. Renewal/expiry date not yet recorded.` |
| Entitled concurrent worker allowance (1 initially; 2 only if entitled) | `1 (single named machine; a second worker stays deferred)` |
| Exact editor patch / absolute executable path | `6000.3.25f1 (revision e1dba0a9aba4) / E:\Unity\Editor\6000.3.25f1\Editor\Unity.exe` |
| Exact URP / Test Framework versions; owned template path | `URP 17.3.0 and Test Framework 1.6.0, the editor-shipped versions, are baked into the owned template UnityProject/ (template_sha256 057f24d7...; pinned in config/runtime.lock.json, verified 2026-10-05, re-pinned 2026-10-06)` |
| Asset/template rights confirmation or licence record | `Owned primitive robot, materials and template only; no third-party assets planned; internal research-bundle use confirmed by the operator on 2026-10-05` |
| Status / human owner / date / evidence | `PASS (licence + editor installed) / s2164908 / 2026-10-05 / E:\SceneLabRuntime\logs\unity-licence-check.log; E:\SceneLabRuntime\setup-record.md` |

**Automation after U1/U2:** prepare the owned smoke/template sources, compute executable/package/
template hashes, and run import, compilation, named EditMode/PlayMode tests and GPU smoke. The
runtime lock records `editor_version`, `editor_path`, `editor_sha256`, `host_os` (`Darwin`, `Linux`
or `Windows`), `gpu_name`, `gpu_driver_version`, `urp_version`, `test_framework_version`,
`packages_lock_sha256`, `template_path`, `template_sha256`, `render_mode="gpu"`, `licence_mode`
and `concurrent_worker_allowance`. It contains no licence key. Publish final pins only after the
real worker checks; an identity-verification report alone does not prove activation/rendering.

The S0 evidence must retain `runtime.json`, editor/test logs, executed passing EditMode/PlayMode
XML, a nonblack 1280×720 RGB frame, a valid linear HDR frame and `smoke.json` in a recorded
artifact-store location. The README uses fresh local scratch `var/s0-smoke-windows-001`; archive
the outputs to durable storage and record the destination/hashes here, rather than depending
on ignored scratch surviving the next move. A licence/import/render failure remains a blocker.
Humans provide access and activation; automation builds sources and evaluates these gates.

### U3 — Provide service deployment and network information (T02, T05–T06)

- [x] Select the service host and grant deployment access. Choose approved **exact PostgreSQL 16
  and Redis 7 image tags/digests** on a Docker-capable host, or identify existing managed/native
  services with exact versions. The current Compose scaffold covers PostgreSQL/Redis only.
- [x] Identify a production database, a separate disposable test database if using one, and the
  artifact store. Done: `scenelab` and `scenelab_test` on the native PostgreSQL, and the local
  filesystem store (`LocalArtifactStore`, DEC-1 in `plan.md` section 0.3) because there is one worker;
  an S3-compatible bucket is needed only if a second host is added. Initial migrations were
  authorized on 2026-10-05. Test runs must never use the production database.
- [x] Provide endpoint reachability between API, scheduler, worker, Redis, artifact store and n8n.
  Specify service-manager environment injection, DNS/TLS or private-network routing and the
  applicable access rules. Current localhost defaults do not connect separate machines.
- [ ] Confirm where raw evidence is retained for 14 days and accepted bundles are retained until
  explicit operator deletion. State any different storage/retention constraint before runs.

| Information to provide | Editable value |
|---|---|
| Deployment environment, host/access reference, deployment owner | `Single host (this Windows workstation), deployment owner s2164908; no remote access needed` |
| API base URL as reached by worker / scheduler / n8n | `http://127.0.0.1:8000 (loopback only; no TLS yet — remote topology still open)` |
| PostgreSQL endpoint/database; exact version or image digest | `127.0.0.1:5432; native PostgreSQL 16.15; databases scenelab (API) and scenelab_test (disposable); data E:\SceneLabRuntime\pgdata` |
| Redis endpoint; exact version or image digest | `127.0.0.1:6379; container scenelab-redis, redis 7.4.11 pinned as redis@sha256:c6eabf748fc7a61dbb5a705c78bcf3d6377b1127a97d0ce965c11c44ba46896f` |
| Disposable test DB / Redis target, or permission to create local temporary services | `scenelab_test (live now) plus bundled pgserver per-test schemas; fakeredis for tests with a real Redis available for integration` |
| Artifact endpoint / region / bucket / prefix / path-style requirement | `N/A — local filesystem store at E:\SceneLabRuntime\var\store (DEC-1, 2026-10-05); no S3 endpoint unless a second host is added` |
| Artifact authentication mode and secret/identity reference | `N/A — the local filesystem store needs no credential; the S3 adapter stays tested through moto` |
| Trusted upload identity; scoped bucket access; retention/storage owner | `TODO — retention owner s2164908 to confirm; policy default is 14 days raw evidence, accepted bundles until explicit deletion` |
| Network/TLS/DNS/environment-injection details; relevant access ticket | `All services bind loopback on one machine; environment injected via .env with uv --env-file / scripts; no DNS or TLS needed for local development` |
| Migration/deployment authorization scope; service/storage spend cap | `Operator authorized local migration + service startup on 2026-10-05; no cloud spend` |
| Status / human owner / date / evidence | `PARTIAL (services running; artifact store decided — local filesystem, DEC-1; retention owner to confirm) / s2164908 / 2026-10-05 / E:\SceneLabRuntime\setup-record.md; alembic_version=0001_core` |

**Automation after U3:** configure the chosen transports, apply authorized migrations, start
services, exercise idempotent API and durable state/lease/outbox behavior, and retain sanitized
traces. Selecting endpoints is a human prerequisite; passing service tests is an automated gate.

### U4 — Enable a provider account, confirm rates and authorize live spend (T01, T08)

- [x] Identify the billing owner, provider/account/project, permitted endpoint/region and approved
  model access. The operator selected **DeepSeek** and provisioned `DEEPSEEK_API_KEY` in the
  git-ignored project `.env` (billing owner s2164908). A new `DeepSeekAdapter` speaks the
  Anthropic-compatible Messages API at `https://api.deepseek.com/anthropic`; no other provider
  credential is configured.
- [x] Review the official price evidence below and confirm it applies to the configured billing
  route and settings. The [official DeepSeek pricing page](https://api-docs.deepseek.com/quick_start/pricing)
  was fetched on **2026-10-05**; on the operator's instruction the peak rates are recorded and
  `price_source.verified_by_operator=true` is set in `config/models.lock.json`.
- [x] Confirm image billing, context/output limits, cache handling and any endpoint/region/fast-
  mode modifier used by the actual adapter. Role mappings are frozen to `deepseek-flash` at
  `effort=max`; sampling stays at provider default (`temperature=null`) and server-side fallback
  stays disabled. Vision is supported on the flash model and was verified by a transport probe.

The [official DeepSeek pricing page](https://api-docs.deepseek.com/quick_start/pricing) was fetched
on **2026-10-05** (model list confirmed against `GET https://api.deepseek.com/models`). The lock
records the **peak** rates so reservations never under-count the off-peak discount:

| Locked model ID | Input (cache miss) USD / Mtok | Input (cache hit) USD / Mtok | Output USD / Mtok |
|---|---:|---:|---:|
| `deepseek-flash` (DeepSeek-V4.1-Flash), peak | 0.30 | 0.006 | 1.20 |
| `deepseek-flash`, off-peak (informational) | 0.15 | 0.003 | 0.60 |

Context 1,048,576 tokens; max output 384K (393,216); vision supported; effort levels
`low`/`high`/`max` with `high` as the provider default. The `claude-*` entries remain in the lock
for reference only — no role references them and no Anthropic credential is configured.
`claude-fable-5-1` remains unapproved and `mock-model-v1` is test-only. Automation re-fetches
official sources, calculates the table hash, quotes/reserves calls and records actual usage; the
operator owns billing approval and the live-enable confirmation.

| Required human decision | Editable value |
|---|---|
| Billing owner / provider account-project / endpoint-region | `s2164908 / DeepSeek / first-party api.deepseek.com (global)` |
| Credential or identity installed; secret reference (no value) | `DEEPSEEK_API_KEY in E:\DEV\SceneLab_Prototype\.env (git-ignored); also exported to n8n by the launcher script` |
| Approved exact IDs and rate/route confirmation; verifier/date/evidence | `deepseek-flash (DeepSeek-V4.1-Flash) via /anthropic; peak rates 0.30/1.20 USD per Mtok locked; fetched 2026-10-05; table sha256 recorded in canary.json; operator confirmed` |
| Live canary authorized? Total cap USD / expiry / owner | `yes / 0.50 USD per canary run / no expiry recorded / s2164908` |
| Subsequent runs authorized? Conditions, run count, total inference cap USD | `yes — under config/policy.yaml per-run ceiling (USD 10 inference, 12 candidates, 2 concurrency); operator may lower per run` |
| Worker/hosting/storage cap and usable run window for those runs | `Local worker only, 45 Unity worker-minutes per run including replay; no hosting spend; storage bounded by the 931 GB SSD` |
| Any lower per-run limits or changed operator ceiling requested | `None requested; policy defaults apply` |
| Status / human owner / date / evidence | `PASS (live) / s2164908 / 2026-10-05 / artifacts/model-canary/live-canary.json` |

**Canary scope:** one live text and one live vision canary on real verified reference frames, with
at most one schema repair each (up to four provider sends). Record an explicit total USD cap;
credentials or a CLI default are not spend authorization. Automation must quote/reserve within
that cap before sending and save redacted usage/schema/model/price-hash evidence. Missing verified
frames leaves the vision check incomplete. Any deliberate retry of an `INDETERMINATE` call requires
a new invocation key and consumes the authorized envelope; recovery must not automatically resend it.

**Canary status (2026-10-05):** the live text canary passed (`deepseek-flash`, 222 input / 71 output
tokens, USD 0.000152, schema-valid on the first attempt, no repair), and a direct adapter probe
carried a 1280×720 PNG to the model and received the correct answer. The vision canary in
`model-canary` remains `not_run` until a real verified Unity frame exists, so the formal T08 vision
canary is still open.

**Run scope:** defaults are 12 candidates, 2 debug descendants per initial lineage, 3 exploration
rounds, 60 minutes wall time, USD 10 inference, 45 Unity worker-minutes including replay, and at most
2 simultaneous model calls. USD 10 is an envelope assumption, not a guarantee of a number of calls.
Record a batch's total cap separately; increases to `config/policy.yaml` ceilings require an
operator decision. Once authorized, routine refinements and budgeted tests run autonomously.

### U5 — Provide a running n8n instance and credential setup (T15)

- [x] Provide the exact n8n release/version and instance URL, administrative/import access, an
  import/activation window and any deployment spend authorization. **n8n 2.41.6** is installed on
  this machine (`E:\tools\npm-global`), user folder `E:\SceneLabRuntime\n8n`, URL
  `http://127.0.0.1:5678`; the operator owns administration. No hosting spend (local only).
- [x] Create an HTTP Header Auth credential named **`SceneLab API token (n8n role)`**, referenced
  in the workflow template by ID **`scenelab-api-token`**, with header
  `Authorization: Bearer <n8n-role token>`. Record the actual credential ID and ensure the imported
  workflow reference maps to that provisioned credential. Provision the value in n8n's credential
  store and `SCENELAB_N8N_TOKEN` in the API environment. **Done 2026-10-06** from the operator `.env`
  token (`artifacts/callbacks/n8n-mock-run.json` records the credential id and shape, never the value).
- [x] Provision the independent `SCENELAB_CALLBACK_SECRET_N8N` in both API/dispatcher and n8n
  environments. Permit the workflow Code node to use `crypto` with
  `NODE_FUNCTION_ALLOW_BUILTIN=crypto` and the required `$env` access on this exact deployment.
  Authorize those settings explicitly if the instance administrator must change them.
- [ ] Supply the production terminal webhook URL and API base URL visible from n8n. Keep the
  registered callback ID `n8n_terminal`; automation updates `config/callbacks.yaml` and workflow
  Config nodes to those concrete endpoints. The current callback URL
  `http://127.0.0.1:5678/webhook/scenelab-terminal` is a local default.
- [ ] Authorize import of `n8n/scenelab.workflow.json` into the selected instance (imports inactive)
  and activation for the named test/run window. Provide the intended caller access mechanism for
  run/cancel webhooks and confirm callback reachability and clock synchronization. **The import and
  activation already happened on 2026-10-06** (workflow `cbb4f33c84765250`, local webhooks only), but
  no authorization is recorded in this repository: the operator should confirm it here.

| Information to provide | Editable value |
|---|---|
| n8n exact version / instance URL / instance administrator | `2.41.6 / http://127.0.0.1:5678 / s2164908 (local, single-user)` |
| API base URL from n8n / production terminal webhook URL | `http://127.0.0.1:8000 (local default) / http://127.0.0.1:5678/webhook/scenelab-terminal (local default; callback id n8n_terminal)` |
| Credential created and mapped ID; callback secret reference | `READY (2026-10-06) — credential 'SceneLab API token (n8n role)' (id scenelab-api-token, httpHeaderAuth) created with the SCENELAB_N8N_TOKEN value; callback secret reference: SCENELAB_CALLBACK_SECRET_N8N in .env` |
| Code-node `crypto` and `$env` settings authorized/configured | `Linux worker (2026-10-14): set in the n8n process environment (NODE_FUNCTION_ALLOW_BUILTIN=crypto, N8N_BLOCK_ENV_ACCESS_IN_NODE=false, the signing secret and token from the operator's environment); stage 1: E:\SceneLabRuntime\scripts\n8n-start.cmd; operator authorization recorded 2026-10-05` |
| Import/activation authorization and caller/network setup | `AUTHORIZED 2026-10-14 by s2164908 (DEC-20): import and activation of workflow cbb4f33c84765250 in a local n8n on the Linux worker, local webhooks only; this also covers the 2026-10-06 Windows import` |
| Status / human owner / date / evidence | `PARTIAL (installed, configured, imported, active; authorization sign-off outstanding) / s2164908 / 2026-10-06 / artifacts/callbacks/n8n-mock-run.json; artifacts/callbacks/n8n-unity-run.json; E:\SceneLabRuntime\scripts\n8n-start.cmd` |

**Automation after U5:** the import, signed callbacks, the authoritative result fetch and one run
each on the simulated and the real executor are done (accepted branch only; see
[`protocol.md`](protocol.md)). Still to run live: the failed, stopped and operator branches and
cancellation. The real accepted branch waits for a genuine T16 H+V replay bundle. Workflow import or
a mock callback does not establish an accepted Unity run.

### U6 — Book the human calibration session now (T11, S4/H4b)

- [ ] Name **two human raters** and book attendance after real calibration captures are ready
  (the sprint plan schedules the session at S4 D2). Provide rating-session dates, reviewer access
  to blinded bundles and any compensation/time authorization. The implementation team will
  prepare the bundle set, rubric, randomization and rating sheet.

| Information to provide | Editable value |
|---|---|
| Rater 1 / rater 2; session date and time; timezone | `REPLACED BY DEC-17 (2026-10-14) — no human raters were available; two independent, blinded AI agent raters (agent-rater-1: Opus 5.5, agent-rater-2: Sonnet 5.5, one fresh session per scene) rated the twelve Linux captures on 2026-10-14. No person has rated them; this row stays open for human raters if the calibration is ever to rest on people` |
| Bundle delivery/access method; time/compensation allowance | `DONE (2026-10-14) — each agent rater worked on its own copy of artifacts/vision-calibration-linux/rating-package outside the repository and saw only the guide, the frame sheet and the frames; the ratings and their audit are in artifacts/vision-calibration-linux/ratings/` |
| Calibration owner / status / evidence | `s2164908 (owner) / DONE with agent raters (X1, DEC-17) — artifacts/vision-calibration-linux/report.json; human calibration not done` |

## 2. Secret provisioning inventory

Record only provisioning status and reference names. Generate distinct random API service tokens
of at least 16 ASCII characters; API roles must not share values. The service does not automatically
source `.env`: inject the environment through the chosen service manager or explicit startup.

| Environment / store name | Purpose and human provisioning action | Status / secret-manager reference |
|---|---|---|
| `DATABASE_URL` | Production PostgreSQL DSN; provision privately, never paste its password-bearing value here | `READY / E:\DEV\SceneLab_Prototype\.env (git-ignored); native PostgreSQL 16.15, database scenelab` |
| `POSTGRES_PASSWORD` | Database password if using the supplied Compose deployment; `POSTGRES_USER` and `POSTGRES_DB` are non-secret configuration | `READY / .env (generated 32-char random password for the native cluster; Compose not used)` |
| `TEST_DATABASE_URL` (optional) | A separate disposable database only; omit to use supported temporary test infrastructure | `READY / .env → scenelab_test; bundled pgserver also passes on Windows` |
| `SCENELAB_N8N_TOKEN` | n8n API caller token; also provision in n8n Header Auth credential `scenelab-api-token` | `READY / .env (40-char random); the n8n credential scenelab-api-token was created from it (2026-10-06, artifacts/callbacks/n8n-mock-run.json)` |
| `SCENELAB_OPERATOR_TOKEN` | Operator API caller token | `READY / .env (40-char random); used by the API smoke test on 2026-10-05` |
| `SCENELAB_WORKER_TOKEN` | Worker API caller token when worker service is deployed | `TODO / not provisioned — worker service not deployed yet` |
| `SCENELAB_SCHEDULER_TOKEN` | Scheduler API caller token when scheduler service is deployed | `TODO / not provisioned — scheduler not implemented yet` |
| `SCENELAB_CALLBACK_SECRET_N8N` | Independent HMAC callback signing secret; same value on both callback endpoints | `READY / .env (48-char random); n8n loads it through E:\SceneLabRuntime\scripts\n8n-start.cmd` |
| `ANTHROPIC_API_KEY` | Default credential variable of the implemented live Anthropic adapter; alternatively document a working supported identity method | `N/A — provider switched to DeepSeek on 2026-10-05; no Anthropic credential is configured` |
| `DEEPSEEK_API_KEY` | Project-wide live model credential for the DeepSeek adapter (Anthropic-compatible endpoint), the canary and n8n | `READY / E:\DEV\SceneLab_Prototype\.env (git-ignored); live text canary + vision transport verified 2026-10-05` |
| Worker login / Unity account / licence activation | Secure host/account access; licence serials and account credentials stay outside runtime locks | `READY / local Windows account; Unity Personal activated 2026-10-05 (no serial recorded anywhere)` |
| Artifact-store credential/identity | Provide scoped trusted uploader access; exact runtime environment names remain to be agreed when the chosen store is wired | `N/A / local filesystem store (DEC-1); add scoped credentials only if an S3-compatible store is adopted` |
| Redis service credential, if the chosen deployment uses one | Secure Redis connectivity; exact production binding remains to be agreed with deployment | `N/A / local loopback container without a password; add one before any non-loopback binding` |

`SCENELAB_POSTGRES_IMAGE` and `SCENELAB_REDIS_IMAGE` hold **non-secret exact image pins**.
`TEST_REDIS_URL` selects a real disposable Redis in tests. No production artifact/Redis environment
binding is asserted by the current `.env.example`; automation must document actual names before
deployment rather than asking reviewers to guess them.

## 3. Later human gates and decisions

### G1 — Fix operator scope; keep optional execution disabled unless proved (T06, T10, T12)

- [ ] Confirm the named operator and execution/billing scope from U1–U5. Keep
  `extensions_enabled=false`, `allow_simulated_evidence=false`, `concurrent_unity_jobs=1`, fixed
  H/V thresholds, `[11,22,33]` replay seeds and the configured resource ceilings unless the
  responsible operator explicitly changes a permitted policy. Generated text cannot change policy.
- [ ] If bounded generated C# execution is wanted, explicitly opt in to that experiment and grant
  the host administrator authority to configure the supported OS/VM containment mechanism.
  Require actual no-network-egress, no home/credentials/source mounts, and writes limited to the
  disposable workspace/output, with trusted upload outside that process.
- [ ] Automation must first save containment probes demonstrating denied sockets and denied
  read/write outside the permitted boundary **while real Unity rendering succeeds**. Roslyn
  allowlists or validator tests alone do not pass this gate. Enable extensions only after reviewed
  host evidence; if containment cannot be demonstrated, leave them disabled and continue typed
  SceneSpec execution. This optional experiment does not waive required MVP gates.
- [ ] Only if an additional retrieval domain is needed, the operator decides the precise domain
  allowlist change and records the reason. Initial official Unity/n8n/reference repositories remain
  the default; neither search text nor critics may authorize expansion.

Status/owner/date: `PENDING / ______ / ______`

Requested exception or optional opt-in: `________________`

Policy/hash and containment evidence; allowed scope: `________________`

Mandatory H remains: successful compilation; zero missing scripts; required objects/components;
executed passing EditMode/PlayMode tests; pipe length `20.0 ±0.05 m`; robot `z>=20.5 m` within
30 simulated seconds; zero wall contacts; penetration `<=0.01 m`; conservative clearance
`>=0.05 m`; zero unhandled exceptions; complete verified evidence. Timestep is `0.02 s`.
The evidence profile is chase/interior-fixed/exterior-fixed at t0/10/20: nine 1280×720 RGB frames
with aligned linear HDR and object-mask companions, fixed exposure and recorded camera/seed/pose
metadata. Humans cannot approve a scene around a failed hard gate or accept simulated evidence.

### G2 — Rate 12 bundles and freeze the visual rule (T11; S4/H4b)

- [ ] Each of the two booked humans independently scores the **12 blinded calibration bundles**:
  4 passing reference bundles, 4 lighting defects and 4 camera/exposure defects, prepared from
  real verified evidence. Score prompt adherence, expected-view robot visibility, composition and
  material plausibility from 1–5 with cited frame IDs; record time, uncertainties and disagreements.
- [ ] The calibration owner reviews ordinal agreement/systematic errors with the team and confirms
  the frozen prompt/model/sampling/rubric version **before experiments**. Any revised rubric or
  threshold becomes a recorded new calibration version; no unrecorded tuning is permitted.
- [ ] Confirm reference frames meet V, including exterior robot visibility at t20. Frozen V requires
  verified complete evidence; interior-fixed masked linear-HDR median exit/mid `>=4.0` and
  near-opening/mid `>=1.5` over t0/10/20; prompt adherence and expected-view visibility `>=3/5`;
  medium/high evidence sufficiency and frame citations; no unresolved visual acceptance disagreement
  or abstention. H is calculated independently. A low-confidence bundle permits at most one separately
  reserved reassessment. The same final H+V verifier applies to A–F; A/B cannot receive visual feedback
  during generation.

Status/owner/date: `PENDING / ______ / ______`

Two rating sheets, time log, disagreement record, frozen rubric/model/prompt hashes: `________________`

Automation captures/binds bundles, calculates luminance and agreement, archives ratings and checks
the frozen rule. Humans supply the actual judgments and calibration review. These ratings are
calibration effort; routine runs do not need a human to approve every image or edit each scene.

### G3 — Authorize controlled recovery tests; optionally add a second worker (T05–T06, T16–T17)

- [ ] Name a disposable staging environment and a window in which workers/API/scheduler may be
  terminated or restarted, **test** Redis may be lost/reset, and artifact/provider outages and
  cancellation may be induced. Identify the service owner and any unrelated workloads that must
  be excluded. This is operational fault-injection authorization, not a manual substitute for tests.
- [ ] Reserve worker/model capacity for required final replay and recovery within the run/batch
  envelopes. Final replay runs fresh workspaces with seeds `[11,22,33]`, the immutable winner hashes
  and EpisodeProtocol v1. Every episode must pass H and frozen V; a person cannot waive a missing or
  failed replay, change the selected scene by hand, or label best-effort artifacts accepted.
- [ ] **Only if throughput on two workers is wanted:** supply `unity-02` access/hardware/native runtime
  pins, confirm the licence permits the additional execution, reserve its cost/time, and authorize
  simultaneous distinguishable-fixture/cross-kill isolation tests. Concurrency stays 1 until automation
  proves separate workspaces/cache/temp/output, leases/artifact keys and no project lock/evidence mixing.
  If unavailable, keep one worker; the parallel experiment remains incomplete and A–F can still use one.

Status/owner/date: `PENDING / ______ / ______`

Staging targets, allowed fault actions, time window and budget: `________________`

Recovery/replay artifact paths: `________________`

Worker-2 opt-in / entitlement / access / reservation / isolation evidence: `no / ______ / ______ / ______ / ______`

### G4 — Authorize the engineering run envelope and preserve autonomous outcomes (T07–T09, T13–T14, T18–T19)

- [ ] The billing/worker owner confirms the scoped live repair/branch/ensemble demonstrations and
  engineering A/B batch in U4, including canaries, final assessor, failed calls, retries and replay.
  The three F seeded-defect demos are separate from the A/B engineering comparison; allocate their
  envelopes explicitly rather than counting them as free work.
- [ ] For T19, reserve **up to 24 A/B runs** (4 engineering fixtures × 3 generation seeds × A/B),
  up to **USD 240 model envelopes**, **24 summed run-hours** under the wall cap, and **18 worker-hours**
  at the 45-minute per-run worker cap. These are maximum envelopes, not predicted costs or elapsed
  duration. Include service/storage costs separately. Smaller budgets must be recorded before runs.
- [ ] Confirm who records any human runtime/licence/per-run intervention and its duration. A manual
  scene edit cannot count as autonomous completion. Failed, stopped, operator-required and unsuccessful
  repairs remain in the ledger; no human approval is needed for each candidate mutation within policy.

Status/owner/date: `PENDING / ______ / ______`

Approved demo/batch counts, total USD/worker-hours/window and intervention recorder: `________________`

Engineering input freeze / all-run ledger / admission timing evidence: `________________`

Automation runs typed goal/candidate creation, objective critics, immutable branching/ranking,
ensemble/meta-review, defect repair and A/B accounting. There is no extra human gate for T01 schema
tests, T02 persistence tests, T07 planning tests, T09 child creation, T13 ranking or T14 decisions.

### G5 — Independent colleague replay and internal release (T20; G6)

- [ ] Name a colleague who can follow the clean reference-replay instructions on the licensed GPU
  worker and book their time/access. Supply the release candidate revision and bundle location.
  They perform the documented workflow and record commands, output and undocumented steps/blockers.
- [ ] Confirm rights to export owned assets/evidence and the intended internal release audience,
  location and tag authorization. Accepted bundles are retained until explicit operator deletion.
- [ ] Review actual release evidence and limitations: simple kinematic motion, URP entry-light proxy,
  one benchmark family, and limited statistical generalization. Require resolvable lock/hash references,
  no exported credentials, real smoke/reference evidence and three H+V replays for each accepted demo.
  A verification deadline does not convert an unexecuted check into a pass.

Status/colleague/date: `DONE by an agent replay (DEC-23) / an AI agent, from a clean clone of 7e04cc6 / 2026-10-14, accepted 2026-10-15`

Colleague access/session and clean replay evidence/blockers: `________________`

Release audience/location/tag authorization and licence record: `________________`

Final automated release-verification evidence: `________________`

## 4. Optional S7–S8 pilot — separate opt-in after the engineering release

The six-week engineering release does not authorize or claim a held-out A–F pilot. Leave this
section `DECLINED` or `PENDING` unless the study owner explicitly opts in.

- [ ] **Study owner:** opt in to the additional two-week study and name two full-time engineers
  (E1/E2 staffing roles) or a recorded revised staffing schedule. Each optional week allocates
  8 planned person-days plus 2 reserve; GPU/model execution and rater/colleague time are separate
  capacity commitments. Do not treat overnight jobs as extra staff capacity.
- [ ] **Billing/capacity owner:** book actual worker-hours, time window and model/service/storage
  envelopes. The planned two eligible workers provide a combined 80 worker-hours/week, 160 across
  S7–S8, subject to licence/isolation. One worker is valid if admission fits its measured capacity.
  The 180-run ceiling is USD 1,800 and 180 summed run-hours (135 capped worker-hours); the preregistered
  90-run fallback is USD 900 and 90 summed run-hours (67.5 capped worker-hours). Add separately reserved
  extra assessment/reproduction tasks and hosting costs. None is a prediction or launch permission.
- [ ] **Preregistration reviewer:** before any held-out outcome, freeze ten exact unused prompt IDs/
  texts, all A–F mechanisms, model/rates/runtime/hardware/policy/rubric/prompt/dataset hashes,
  generation seeds `[11,22,33]`, separate replay inputs, balanced-subset rating/replay selection,
  analysis formulas and randomized order seed `20261004`. Use S6 measured p90 worker/wall demand with
  20% contingency. Sign admission for 180 runs (10×3×6), or the first **five fixed prompt IDs** ×3×6
  (90), or explicitly funded extra capacity; do not choose fallback after inspecting outcomes.
- [ ] **Worker/licence owner:** confirm reference H+V on every booked worker and its separate
  workspace/licence/GPU capability before H7b launch. Keep one Unity job per run and equal per-run
  resource caps; additional workers change throughput between runs.
- [ ] **Rater/reproduction owner:** book blinded human ratings of the preregistered balanced final-
  evidence subset and fresh-workspace reproduction for each completed condition. Use one accepted
  candidate when that condition has any; otherwise replay its preregistered failed/best-effort example
  and retain unsuccessful status. Rating time/headcount/access/compensation are explicit blanks below;
  the plan does not prescribe a numeric subset size. Findings can define a future calibration version,
  not rewrite this pilot's rule.
- [ ] **Publication owner:** authorize the intended report export/publication location and audience
  after final ledger, analysis and required ratings/replays. Every admitted run must have a result or
  explicit not-run record. Incomplete blocks, failures and indeterminate provider outcomes stay visible.

| Pilot decision / commitment | Editable value |
|---|---|
| Opt-in status / study owner / approval date | `PENDING / ______ / ______` |
| E1 / E2 / staffed dates and available person-days | `________________` |
| Worker IDs / booked hours / licence-isolation evidence / job window | `________________` |
| Approved admission (180 / 90 / deferred); p90+20% capacity evidence | `________________` |
| Total model USD cap / extra assessment-replay cap / hosting-storage cap | `________________` |
| Preregistered prompt IDs/hash, lock/hash set, signature/date before outcomes | `________________` |
| Balanced rating subset / raters/headcount / time and compensation / access | `________________` |
| Fresh reproduction owner/time/cost reservation | `________________` |
| Publication owner/audience/location/authorization | `________________` |

Automation executes the admitted resumable blocks, verifies caps/coverage, checkpoints exact
remaining runs, recomputes analyses and exports reports. Human commitment/signoff is required for
opt-in, billing/capacity, preregistration and actual ratings/reproduction—not each scheduler tick.

| Optional gate | Evidence required; human contribution | Status / owner / evidence |
|---|---|---|
| H7a | Signed admission/preregistration before outcomes | `PENDING / ______ / ______` |
| H7b | Real host/reference gates and licensed booked capacity; launch within approved scope | `PENDING / ______ / ______` |
| H7c / G7 | Balanced completed blocks plus exact remaining-run checkpoint/handoff | `PENDING / ______ / ______` |
| H8a | Frozen full admitted ledger with results or explicit not-run status | `PENDING / ______ / ______` |
| H8b | Every plotted/table value equals raw-ledger recomputation | `PENDING / ______ / ______` |
| H8c | Actual blinded ratings and required fresh reproductions completed | `PENDING / ______ / ______` |
| G8 | Final report/provenance export within publication authorization; incomplete work labeled | `PENDING / ______ / ______` |

## 5. Quick fill-in response

Return the following non-secret information to unblock work. `Later` is acceptable for gates whose
evidence is not ready. Provision credentials privately and report only the reference/status.

```text
Setup owner/contact: s2164908 <s2164908@users.noreply.github.com>
Unity worker ID, connection method/account, secure access reference: Legion-5-82JU (local Windows 11 machine, account "user"); no remote access needed
Worker OS/architecture, GPU/driver, RAM, scratch space, available hours: Windows 11 Home 10.0.22631 x86_64; RTX 3060 Laptop 6 GB, driver 546.30; 15.9 GB RAM; E: 931.5 GB total / ~912 GB free; local machine, unlimited availability
Unity licence mode/owner, activated?, concurrent entitlement evidence: Unity Personal / s2164908; activated and verified 2026-10-05 (E:\SceneLabRuntime\logs\unity-licence-check.log); 1 concurrent worker
Exact installed editor/path and URP/Test Framework versions (or install/discovery authorized): 6000.3.25f1 (e1dba0a9aba4) at E:\Unity\Editor\6000.3.25f1\Editor\Unity.exe; URP 17.3.0 / Test Framework 1.6.0 pinned in config/runtime.lock.json
Checkout/template/workspace/output paths and permitted worker operations: checkout E:\DEV\SceneLab_Prototype; tools E:\tools; runtime E:\SceneLabRuntime (var, tmp, pgdata, logs); Unity E:\Unity; smoke out E:\SceneLabRuntime\var\s0-smoke-windows-001; template E:\DEV\SceneLab_Prototype\UnityProject; workspace/test/render operations authorized 2026-10-05
Service host/access; API/DB/Redis endpoints; exact DB/Redis versions/images: single host (this machine); API http://127.0.0.1:8000; PostgreSQL 16.15 at 127.0.0.1:5432 (scenelab, scenelab_test); Redis 7.4.11 at 127.0.0.1:6379 (redis@sha256:c6eabf748fc7a61dbb5a705c78bcf3d6377b1127a97d0ce965c11c44ba46896f)
Artifact endpoint/bucket/region/prefix; secret/identity reference; storage/retention owner: DECIDED (DEC-1) — local filesystem store only (E:\SceneLabRuntime\var\store), no S3 endpoint or credential; retention owner s2164908; policy default 14 days raw evidence
Service-role tokens provisioned? references only; deployment/migration scope: operator + callback secrets in .env; n8n token provisioned and entered as the n8n credential (2026-10-06); worker/scheduler tokens not yet; migration 0001_core applied locally; local deployment only
Provider/account/endpoint; credential reference; approved IDs/rate-route confirmation: DeepSeek / first-party api.deepseek.com (Anthropic-compatible /anthropic) / DEEPSEEK_API_KEY in .env / deepseek-flash at peak rates 0.30 in + 1.20 out USD per Mtok, fetched 2026-10-05
Live text+vision canary authorized? total USD cap, expiry, verified reference evidence path: text canary authorized and passed (USD 0.000152, cap USD 0.50 per run, no expiry); the vision critic has since run live on real Unity frames (artifacts/vision-calibration/report.json and the real runs listed in artifacts/README.md); evidence artifacts/model-canary/live-canary.json
Demo/run batch authorized? conditions/count, total model USD, worker-hours, window: policy defaults per run (12 candidates, USD 10 inference, 45 Unity worker-minutes, 2 model calls); stage 2 as a whole was capped at USD 20 (DEC-15, 2026-10-14); stage 3 needs its own envelope (the pilot opt-in)
n8n exact version/URL/admin; API URL/webhook URL; credential and callback-secret status: 2.41.6 / http://127.0.0.1:5678 / s2164908; API http://127.0.0.1:8000; webhook http://127.0.0.1:5678/webhook/scenelab-terminal; callback secret ready in .env; Header Auth credential `scenelab-api-token` created (2026-10-06)
n8n import/activation plus crypto/$env settings authorized?: authorized 2026-10-14 on the Linux worker (DEC-20: 127.0.0.1 webhooks only, secrets from the operator's environment); the workflow's accepted, stopped, cancelled and failed branches ran live there (T15); the stage 1 import on Windows was done 2026-10-06 (workflow cbb4f33c84765250)
Two calibration raters/session/access/time allowance: not booked; two AI agent raters stood in for X1 (DEC-17), and stage 3 keeps the agent-calibrated V (DEC-25); people are optional (stage 3 WS7, and the soft-quality subset, WS12)
Recovery staging/window/actions; worker-2 opt-in/access/licence (or leave one worker): one worker only (default); recovery window/actions not yet scheduled
Independent colleague replay owner/session; internal release destination/tag scope: an AI agent's clean-clone replay of 2026-10-14 (artifacts/x5-rehearsal-2026-10-14/), accepted as X5 by the operator on 2026-10-15 (DEC-23); the release is the git tag v0.1.0-research-prototype on main, internal; a replay by a person would remove the standing colleague_replay marker
Optional S7–S8 pilot opt-in (yes/no/later), owner, staffing/capacity/spend commitment: yes, the full 180-run schedule in stage 3 (DEC-24, 2026-10-15), within the policy cap of USD 10 per run; worker time to be booked per batch
Outstanding blocker and next human action/date: none for stage 3's start (2026-10-15): stage 2 is closed and tagged; the operator decided the full held-out pilot (DEC-24), the agent-calibrated V (DEC-25) and containment elevation with no second worker (DEC-26) and the callback acknowledgement design, n8n replying after processing with automatic retry (DEC-27); no decision is open
```

## Sources and evidence locations

This checklist derives from `plan.md` (Global Constraints, T00–T20 and S7/S8),
`docs/status.md`, `config/policy.yaml`, `config/models.lock.json`, `config/callbacks.yaml`,
`.env.example`, `docs/operator_guide.md`, `docs/model_gateway.md`, `docs/protocol.md` and
`docs/unity_io_contract.md`. The durable host-side verification record is
[`artifacts/migration/verification.md`](../artifacts/migration/verification.md) (synthetic runtime
checks and real disposable PostgreSQL on macOS); the Windows host record added 2026-10-05 lives
outside Git at `E:\SceneLabRuntime\setup-record.md`, with live model evidence at
`artifacts/model-canary/live-canary.json` (working copy under `E:\SceneLabRuntime\var`) and the licence log at
`E:\SceneLabRuntime\logs\unity-licence-check.log`. Record source revision and actual artifact hashes
with completed gates. Only official pricing/support pages are linked above. Still to be proved:
calibration with two human raters, the extension-containment probes, the colleague replay and the
later research gates; the S0 render gate, the n8n import and the real engineering A/B are done (see
`docs/status.md`).
