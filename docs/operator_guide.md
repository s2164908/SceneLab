# Operator guide

How to run, watch, stop, recover and replay SceneLab on the worker, what the failure codes mean, and what
a run costs. Since 2026-10-14 (DEC-14) the worker is an RTX 3060 laptop under Ubuntu, set up as
[`linux_setup.md`](linux_setup.md) describes: Unity 6000.3.25f1 on Vulkan from the Unity Hub, an X11
desktop session, the system PostgreSQL 16 on loopback, Redis and SearXNG in Docker, and the checkout's
git-ignored `.env`. Stage 1 ran on the same laptop under Windows ([`worker_setup.md`](worker_setup.md));
its commands appear here only where they are history. Read [`limitations.md`](limitations.md) before
quoting a result, and treat [`status.md`](status.md) as the record of what has actually been verified.

## 1. Before anything else

Open a terminal in the repository and make sure its environment is current:

```bash
uv sync --frozen
uv run --frozen python -c "import scenelab; print(scenelab.__file__)"   # a path inside this checkout
```

Secrets live in the git-ignored `.env` (database URL, API tokens, `ANTHROPIC_API_KEY` since DEC-43, the
SearXNG settings; the names are in `.env.example`). All live API spend is capped at
`SCENELAB_MONTHLY_BUDGET_USD` (US$100) per calendar month by the monthly spend guard
(`uv run --frozen --env-file .env python scripts/monthly_spend.py` shows the month's total). Never paste them into a command line, a document or a commit;
pass the file with `uv run --frozen --env-file .env ...`.

`scenelab` is not on `PATH`: every `scenelab ...` in this guide runs as
`uv run --frozen --env-file .env scenelab ...` from the repository root (the tables below write the short
form). A command that reads the database fails with "DATABASE_URL is required" without `--env-file .env`.

Real Unity runs need the X11 desktop session ([`linux_setup.md`](linux_setup.md) step 9): run them from a
terminal inside it, or point `DISPLAY` at it. The worker's TigerVNC desktop is `:2`; a shell opened some
other way may default to `:0` (the GNOME session) or to no display at all, so set it explicitly. Check
the worker before a real run:

```bash
export DISPLAY=:2 XAUTHORITY="$HOME/.Xauthority"   # :2's cookie; the GNOME session's XAUTHORITY is refused by :2
xdpyinfo >/dev/null && echo "display ok"                                            # the X11 desktop answers
uv run --frozen python scripts/verify_runtime.py --lock config/runtime.lock.json   # valid: true
nvidia-smi                                                                          # GPU visible, no Unity process
```

The lock pins the template by hash and by the path of the checkout that generated it (`template_path`).
A launch uses the template of the checkout it runs from whenever that `UnityProject` hashes to the pinned
value, so a second clone on the worker (the colleague replay, for one) needs no lock of its own and never
reads the operator's checkout; any other checkout falls back to the pinned path, and every launch checks
the hash of the template it copies.

`config/runtime.lock.json` pins this worker (Linux, Vulkan, the NVIDIA driver and the template); the
stage 1 Windows lock is kept as `config/runtime.windows-stage1.lock.json`. If the Unity template, the
editor or the driver changed, the lock refuses to launch: re-probe and re-run S0 as
[`linux_setup.md`](linux_setup.md) step 9 shows before trusting anything else, and commit the new lock with
its evidence.

## 2. Services

| Service | Start | Check | Stop |
|---|---|---|---|
| PostgreSQL 16 (system service, loopback 5432) | `sudo systemctl start postgresql` | `pg_isready -h 127.0.0.1 -p 5432` ("accepting connections"; `systemctl status postgresql` reads "active (exited)" even when the cluster is down) | `sudo systemctl stop postgresql` |
| Redis 7 (Docker, pinned digest; restarts with Docker) | `docker start scenelab-redis`, or once: `docker run -d --name scenelab-redis --restart unless-stopped -p 127.0.0.1:6379:6379 "$(sed -n 's/^SCENELAB_REDIS_IMAGE=//p' .env)"` (the digest from `.env`) | `docker exec scenelab-redis redis-cli PING` | `docker stop scenelab-redis` |
| SearXNG (Docker, the DEC-18 digest; the search agent's discovery transport) | `docker compose -f compose.searxng.yaml up -d --pull never`, from the operator's main checkout only (below) | the `curl` below | `docker compose -f compose.searxng.yaml down` |
| API (not needed by the section 3 commands, which drive runs themselves) | on the worker the user service `scenelab-api` (below) starts it at boot; by hand: `uv run --frozen --env-file .env uvicorn scenelab.main:app --host 127.0.0.1 --port 8000` | `http://127.0.0.1:8000/docs`; `systemctl --user status scenelab-api`; its log: `journalctl --user -u scenelab-api` | `systemctl --user stop scenelab-api` (by hand: Ctrl+C) |
| n8n (Docker, pinned digest; restarts with Docker; optional) | `docker compose -f compose.n8n.yaml up -d` (the digest in `.env` as `SCENELAB_N8N_IMAGE`; its data, credentials and encryption key stay in `~/.n8n`); the workflow and its credential are in [`protocol.md`](protocol.md) | its UI at `http://127.0.0.1:5678`, or `GET /healthz/readiness` | `docker compose -f compose.n8n.yaml down` |

**The API as a user service.** On the worker the API runs as the systemd user service `scenelab-api`
(since 2026-10-14; unit `~/.config/systemd/user/scenelab-api.service`, enabled, with lingering on so it
starts at boot). It runs the command in the table from the operator's main checkout and reads `.env`
when it starts; the unit holds no secret. It serves the code of whatever that checkout has checked out, so
restart it after `main` moves or `.env` changes: `systemctl --user restart scenelab-api`. On another
machine, write the unit below (`%h` is your home directory; adjust the checkout path), then run
`systemctl --user daemon-reload`, `systemctl --user enable --now scenelab-api`, and `loginctl enable-linger`
to start it at boot:

```ini
[Unit]
Description=SceneLab API (FastAPI on 127.0.0.1:8000, the operator's checkout)

[Service]
Type=simple
WorkingDirectory=%h/Dev/projects/SceneLab
ExecStart=%h/.local/bin/uv run --frozen --env-file .env uvicorn scenelab.main:app --host 127.0.0.1 --port 8000
Restart=on-failure
RestartSec=10
KillSignal=SIGINT
TimeoutStopSec=30
NoNewPrivileges=yes

[Install]
WantedBy=default.target
```

Apply migrations explicitly with `uv run --frozen --env-file .env alembic upgrade head`; the API never
migrates on its own. Redis only carries hints: losing it loses no state, because the scheduler rebuilds
its hints from PostgreSQL. Section 9 covers the API, its tokens, migrations and the disposable test
databases in detail.

**n8n Assistant code sandbox (optional).** This is the sandbox behind n8n's built-in Assistant and
Agents, not the runner for the SceneLab workflow's Code nodes, and nothing in a SceneLab run depends on
it. It is the n8n sandbox service in [`../compose.sandbox.yaml`](../compose.sandbox.yaml): a certificate
bootstrap, an API on `127.0.0.1:3200` (key in the `X-API-Key` header) and a **privileged**
Docker-in-Docker runner, so start it only while you use the Assistant and stop it afterwards:

```bash
docker compose -f compose.sandbox.yaml up -d       # start
docker compose -f compose.sandbox.yaml down        # stop (add -v to drop the runner's image storage)
```

The three secrets and the `N8N_INSTANCE_AI_SANDBOX_*` and `N8N_SANDBOX_SERVICE_*` settings live in the
git-ignored `.env` (names in `.env.example`); `compose.n8n.yaml` passes them to n8n, so apply a change with
`docker compose -f compose.n8n.yaml up -d`. The runner reports itself unhealthy, and the API answers "no sandbox runners are registered or
available", until the sandbox image (about 1.3 GB) exists inside it. The runner pulls it from `ghcr.io`
by itself on first start, which can take hours on a slow link. To seed it without the network, stop the
runner and copy the Docker data of an existing runner's volume into `scenelab-sandbox_sandbox-runner-docker`
(`tar` from a read-only mount into the new volume), then start it again. That image is a floating tag,
unlike the two service images, which are pinned by digest. To check the whole chain, create a sandbox
with n8n's own `@n8n/sandbox-client` (package under n8n's `node_modules`), run `echo ok` in it and
delete it.

**SearXNG: the search agent's discovery transport and the n8n Assistant's web search (optional).**
Self-hosted SearXNG from [`../compose.searxng.yaml`](../compose.searxng.yaml), on `127.0.0.1:8888`,
with its settings in `config/searxng-settings.yml` (JSON results on, the bot-checking limiter off).
DEC-18 lets it run on the worker as the search agent's discovery transport; the agent tries it before
DuckDuckGo, and every page it proposes still passes the allowlist, address and redirect checks. It
needs no API key and is unprivileged. Put four values in the git-ignored `.env` (their names and the
last known digest are in `.env.example`):

- `SCENELAB_SEARXNG_IMAGE`: an exact `searxng/searxng@sha256:...` digest. Compose refuses to start
  without it, as `compose.yaml` does for its images.
- `SEARXNG_SECRET`: a random value, for example from `openssl rand -hex 32`.
- `SCENELAB_SEARXNG_URL=http://127.0.0.1:8888`: the search agent reads it, so every
  `uv run --env-file .env` command with `--search`, and `search-canary`, uses SearXNG.
- `N8N_INSTANCE_AI_SEARXNG_URL=http://127.0.0.1:8888`, for n8n only; restart n8n after it changes.

On the Linux worker Docker Engine is installed as an enabled system service and the operator's
account is in the `docker` group; SearXNG has run there since 2026-10-14 (the canaries and the
real E run `run-r4-E-search`). The container's name is fixed (Compose project `scenelab-searxng`), and it
bind-mounts `config/searxng-settings.yml` from the checkout that started it. Start or recreate it only
from the operator's main checkout: `up` from another clone or a worktree recreates the one container
against that copy, and deleting the copy breaks the container's next restart. `docker inspect --format
'{{range .Mounts}}{{println .Source}}{{end}}' scenelab-searxng-searxng-1` lists what it mounts. A host
that has never pulled the pinned digest must pull it before the first start, because the start command
never pulls:

```bash
docker compose -f compose.searxng.yaml pull                    # once per pinned digest
docker compose -f compose.searxng.yaml up -d --pull never      # start; it restarts with Docker
docker inspect --format '{{.Config.Image}}' scenelab-searxng-searxng-1   # the digest to record
curl -fsS "http://127.0.0.1:8888/search?q=site%3Adocs.unity3d.com+camera+targetTexture&format=json" | head -c 400; echo
uv run --frozen --env-file .env scenelab search-canary --question "Which URP API captures a camera frame to a texture?" --out var/linux/search-canary
docker compose -f compose.searxng.yaml down                    # stop
```

The `curl` must print JSON with a `results` list. A 403 means the JSON format is off (the settings file
did not mount); a refused connection means the container is not up
(`docker compose -f compose.searxng.yaml logs searxng`). The canary above spends nothing: it sends the
question text as the query. Give a check like this an `--out` under `var/`; the committed canaries in
`artifacts/search-canary/` are evidence, and a new one gets a new directory. Its report's `search.discovery.backend` reads `searxng+duckduckgo` when
`SCENELAB_SEARXNG_URL` was set, and `detail.discovery` lists each discovery request (transport,
domain, HTTP status, links returned and accepted), so it shows whether SearXNG or the DuckDuckGo
fallback found the sources. SearXNG sends each query to public search engines from this machine's
address, so what the agent and the Assistant search for leaves the machine. n8n's setup page reads
both optional services as "Found in server configuration" once `.env` carries their settings.

## 3. Running things

Nothing runs a scheduler loop. The API records runs; the commands below drive them.

| Goal | Command |
|---|---|
| Rehearse the whole mechanism offline (simulated evidence, no Unity, no spend) | `scenelab defect-repair --condition F --out artifacts/mvp-demo-offline` |
| Replay and bundle the reference scene offline | `scenelab reference --out artifacts/reference-offline` |
| Take a prompt through the whole pipeline offline (the planner is replaced by recorded fallbacks) | `scenelab run --condition D --out artifacts/run-offline` |
| Real run of a prompt, live planner and critics, capped spend (`--search` adds the cited search for E and F) | `scenelab run --executor unity --live --condition F --budget-usd 3.0 --out artifacts/run-NN` |
| Real seeded-defect repair, live models, capped spend | `scenelab defect-repair --executor unity --live --defects geometry_short_pipe --condition F --budget-usd 1.0 --out artifacts/mvp-demo-NN` |
| Real reference replay (the next subsection says what it does and what to expect) | `scenelab reference --executor unity --live --budget-usd 1.0 --out var/linux/reference-01` |
| Engineering A/B, offline | `scenelab benchmark --conditions A,B --replicates 3 --out artifacts/engineering-v1-offline` |
| Engineering A/B, real (expensive) | `scenelab benchmark --executor unity --live --conditions A,B --replicates 3 --budget-usd 1.0 --out artifacts/engineering-v1` |
| Check retrieval alone: the question text as the query (no model, no database, no spend) | `scenelab search-canary --question "..." --out artifacts/search-canary/rNN` |
| The same with the locked search role writing the query (spends; its spend is recorded in the database ledger) | `scenelab search-canary --live --budget-usd 0.50 --question "..." --out artifacts/search-canary-live-rNN` |
| Compile the benchmark goal and plan a scene | `scenelab plan --fixture pipe20` |
| Build the reference scene and run its suites | `scenelab unity-tests --runtime-lock config/runtime.lock.json --out ...` |

`--search` sends each concrete clarification question to a public search engine and restricts the fetch
to the operator allowlist (`config/search_domains.yaml`). Each fetched host is also resolved and refused
if any of its addresses is private, loopback or otherwise not public, so behind a DNS-rewriting proxy
every fetch is refused. `SCENELAB_SEARXNG_URL` (see `.env.example`) makes the agent try your own SearXNG
first; it is trusted configuration and is not checked to be loopback, but it must be an http(s) URL with
a host and no credentials, query or fragment, or SearXNG is skipped with a warning that omits the value.
`benchmark --search` freezes the search setup, the SearXNG endpoint included, in its ledger header, so
change `SCENELAB_SEARXNG_URL` only between campaigns. Retrieval first succeeded inside a real run on
2026-10-14 (`artifacts/run-r4-E-search/`, X3; `docs/status.md` row T12). A failed
retrieval is recorded as `SEARCH_UNAVAILABLE` with what was sent and what answered: the search task row's
`error.detail` (and `detail` in a `scenelab search-canary` report) holds the query, each discovery
request's HTTP status or exception class with the links it returned, and why each proposed page was not
used. A DuckDuckGo `202` with no links means that endpoint is throttling. The final
callback of a run that names one is delivered only when `SCENELAB_API_BASE_URL` is set for the process
that finalizes it, and a failed delivery is not retried automatically (`docs/protocol.md`).

Run each with `uv run --frozen --env-file .env` in front. Simulated runs need `DATABASE_URL` (or
`--database-url`); they are rehearsals and every report says so. A real run occupies the GPU and the
single Unity seat for minutes per editor launch: do not open the same project in the editor, and
close other GPU-heavy programs. `run`, `reference` and `defect-repair` print `{"run_created": "<uuid>"}`
on stderr as soon as the run exists, and their JSON report on stdout only when they end. Give every
`--out` a new directory: under `var/` for a check, or a new `artifacts/...-NN` only for evidence you
mean to commit (`<out>/store`, `<out>/workspaces` and `<out>/bundle` are git-ignored there; the summary
JSON is not).

**The real reference replay.** `scenelab reference --executor unity --live --budget-usd 1.0 --out <dir>`
replays the committed reference scene (`fixtures/scenes/pipe20.json`, condition B unless `--condition`
says otherwise) with no generation: one reference job on seed 11, then the three final replays on seeds
11, 22 and 33, judged by H and the frozen V. On the worker it takes about 10 minutes (four editor jobs
of about two minutes each, one at a time, then about a minute and a half of vision critique) and spends
about US$0.02 (three `vision_critic` calls). It writes about 1.3 GB:

- `<out>/reference-summary.json`: the run id, the status, `accepted`, `v_calibrated`, the bundle path and
  its `bundle_sha256`, and whether the bundle verified;
- `<out>/bundle`: the run's bundle with its raw evidence, already exported and verified by the command;
- `<out>/store` (the run's evidence store, which the run records) and `<out>/workspaces` (copied
  evidence per job).

It succeeded when it exits 0: the run is `ACCEPTED` with `v_calibrated=true`, and `bundle_ok` is true.
Any other outcome exits non-zero with the same summary. Then follow section 5's verification and
`scenelab bundle-summary --dir <dir>/bundle` for what it spent (section 7).

**The colleague replay (X5).** A colleague who has not worked on SceneLab does the reference replay from
a fresh full clone of `main` on the worker, using only [`linux_setup.md`](linux_setup.md) and this guide,
with the operator's `.env` copied in (never printed). They record the commit they cloned, every command
with its outcome, and every place the documents were not enough, then verify the bundle as section 5
says. Their notes and the replay's `reference-summary.json` go to `artifacts/x5-replay-<date>/` (the
bundle stays on the worker; it is 400 MB), and the operator records the result in
[`human_review_checklist.md`](human_review_checklist.md) G5 and the ledger. An AI agent replayed it this way
on 2026-10-14 (`artifacts/x5-rehearsal-2026-10-14/`), and on 2026-10-15 the operator accepted that replay as
X5 (DEC-23), recorded as an agent's. A replay by a person, following these steps, would remove the release's
standing `colleague_replay` marker.

Conditions D to F explore: after the first round a case ranks its candidates and may request up to
three children per round for up to three rounds, so a real case costs minutes and cents per
candidate. Measured here: a condition-F case with one exploration round (two candidates, three
replays) took 21 minutes and US$0.13; a full three-round case can reach twelve candidates, which is
roughly 40 to 50 minutes of editor time. Give such runs a deliberate `--budget-usd` (for example 3.0).

`--budget-usd` lowers the run's inference cap below the US$10 policy ceiling. Use it for every live
run so the most it can spend is stated before it starts. A run that reaches the cap ends
`STOPPED_BUDGET` and is recorded, not retried.

**Visual engineering review.** At the operator's request, Codex vision reviewed all twelve calibration
scenes and all three latest F replays. The latest winner fails because the fixed exterior view crops
the pipe exit and emerging robot. The completed assessment and frame hashes are in
[the AI review](../artifacts/ai-visual-review-2026-10-06/review.md). This unblinded AI assessment
completes the requested engineering check; the separate research calibration below still requires
independent ratings.

**Calibrating the vision critic for research (T11).** The twelve calibration scenes are in
`benchmarks/vision_calibration.jsonl`: four acceptable variations of the reference scene, four lighting
defects and four camera or exposure defects. On the Linux worker (DEC-14) the captures live in
`artifacts/vision-calibration-linux/`; the stage 1 Windows captures in `artifacts/vision-calibration/`
were lost with that worker, and `capture-calibration` skips every scene its `captures.json` already
lists, so never point it at the old directory. Everything except the ratings is automated:

```bash
uv run --frozen --env-file .env scenelab capture-calibration --executor unity --out artifacts/vision-calibration-linux
uv run --frozen scenelab rating-package --captures artifacts/vision-calibration-linux
# give each rater a copy of artifacts/vision-calibration-linux/rating-package (never the repository,
# whose answer key and blinding seed reveal the order); keep answer-key.json to yourself
uv run --frozen --env-file .env scenelab calibrate-vision --captures artifacts/vision-calibration-linux --live --budget-usd 1.0 \
    --ratings rater-1.csv rater-2.csv --rater-kind agent --key artifacts/vision-calibration-linux/answer-key.json \
    --exposure-window 0.060 0.965 0.00059 0.0094
```

Capture is resumable (a scene already captured is skipped) and records a failed capture instead of
stopping; it needs the editor for about two minutes per scene and no models. The package holds nine
frames per scene under blinded ids, a rating page (open `index.html`: it carries the rubric, saves in the
browser and downloads the rater's CSV), a CSV template and a guide; simulated captures are refused.
`calibrate-vision` without `--ratings` reports the critic alone; with them it needs `--rater-kind`
(`human`, or `agent` for DEC-17's AI agent raters) and adds the raters' agreement, the critic's bias
against their consensus, V on every scene under the interim rule, under amendment 2 and under amendment 2
with the DEC-8 window, and each rule's verdict against the raters scene by scene (`v_vs_raters`). It
writes `report.json` and never a frozen V.

**The frozen V (X1, 2026-10-14).** V was frozen from DEC-7 and DEC-8 against the agent-rated calibration
in `artifacts/vision-calibration-linux/` (DEC-17: two independent AI agent raters, not people). The rule
is `config/visual_gate_v1.json` and the calibration is that directory's `report.json`; their SHA-256
values are the rubric and calibration hashes in `agents/visual_gate.py`, `artifacts/release-v1.json` and
every real run's visual-gate reports. Real runs (a policy that refuses simulated evidence) are judged by
it and report `v_calibrated=true`; simulated rehearsals keep the interim rule. Changing anything the rule
records (the critic prompt or its model settings, a threshold, the exposure window, the framing frames or
the predicate's code) fails `tests/agents/test_visual_gate.py`: a different V is a new freeze, which is an
operator decision with a new calibration, not an edit.

## 4. Watching a run

* A run started from the command line names its id on stderr when it starts (`{"run_created": ...}`).
  There is no route that lists runs: keep that id.
* `GET /v1/runs/{run_id}` (status, revision, and `budget_usage`: what the run has spent and holds),
  `/candidates`, `/events?after_revision=N`, and `/result` once terminal (`409 RESULT_NOT_READY` before
  that). These need the API running (section 2) and an `operator` or `n8n` bearer token; the run itself
  does not need the API.
* Statuses: `CREATED`, `PLANNING`, `EXPLORING`, `REPLAYING`, then one terminal state: `ACCEPTED`,
  `FAILED`, `STOPPED_BUDGET`, `CANCELLED`, `NEEDS_OPERATOR`.
* The command output is JSON; the `steps` list in a defect-repair case reads like a log: `plan`,
  `generate`, `job-requested`, `execute:reference`, `critique:eligible`, `debug-child-requested`,
  `replay-scheduled`, `execute:final_replay`, `vision-gate:pass|fail`, `finalize:ACCEPTED|FAILED`.
  `feedback-withheld:A` marks condition A not being shown a failed functional test.
* `ACCEPTED` means three replay episodes passed the recomputed hard gates **and** the visual gate. A real
  run is judged by the frozen V and says `v_calibrated=true`: a calibrated acceptance, calibrated against
  agent raters, not people (DEC-17; see the limitations). A simulated rehearsal keeps the interim rule and
  says `v_calibrated=false`: a pipeline outcome only.

## 5. Cancel, restart, recover, replay

**Cancel.** `POST /v1/runs/{run_id}/cancel` with an `Idempotency-Key` and `{"reason": "..."}` records the
request and an event. The driver checks cancellation and the wall-time deadline between phases and
jobs. During a Unity launch, bounded cancellation and ownership checks can terminate the owned
process tree; partial logs are stored before workspace cleanup. Transient database errors do not kill
the editor. The driver finalizes `CANCELLED` and attempts its configured terminal callback. Every
command that drives Unity (`run`, `reference`, `defect-repair`, `benchmark`) reaches the running editor
this way; until 2026-10-14 their timing wrapper hid the editor from the check, so a cancelled editor
ran to its stage timeout. On POSIX hosts a guard process beside each launch also stops the editor's
process group when the driver itself is killed (`kill -9`, the OOM killer or a `SIGTERM`), as the Job
Object does on Windows (the guard has been exercised on Linux only); a launch whose guard cannot start is
refused. Cancelling a real editor this way, and losing
its driver, were verified on the Linux worker on 2026-10-14 (ledger rows T04 and T17).

**Restart or crash.** Every phase is idempotent and re-reads PostgreSQL. After a restart, or if a run
looks stuck:

```bash
uv run --frozen --env-file .env scenelab recover-run --run-id <uuid> --out artifacts/recovery/<uuid>.json
```

It re-leases the run, reapplies only events that were not already applied, reaps expired job leases
(one automatic retry, then `WORKER_LOST`), marks model calls that were sent but never answered as
`INDETERMINATE` (counted as spent, never resent), reconciles finished jobs and rebuilds the Redis hints.
Recovery is scoped to that run and refuses an unexpired lease held by a different scheduler with
`STALE_LEASE`; it makes no recovery changes before obtaining ownership. A terminal run is a no-op.
Its report, and the `--out` file, also lists every job of the run as the pass found it and as it left
it (`jobs_before`, `jobs_after`: status, attempt, fencing token, lease owner and expiry, error code and
manifest hash), so a recovery is recorded evidence rather than a hand-written note.
Cancellation and the wall-time deadline are reconciled before pending child requests are applied.
A run that `scenelab run` is driving holds such a lease: the driver takes the run's scheduler lease at
its first step, renews it every 5 s, including while a Unity job or a model call is in flight, and
releases it when it stops, however it stops. So `recover-run`, `run --resume` and the HTTP route are
refused with `STALE_LEASE`, and the watchdog skips the run, for as long as a driver is alive. A driver
that was killed outright cannot release its lease, which lapses within 30 s; recover or resume after
that.
It only repairs the
bookkeeping; to drive a run that `scenelab run` started, continue it with

```bash
uv run --frozen --env-file .env scenelab run --resume <uuid> --out <the same directory> [--executor unity --live]
```

which runs the same recovery and then lets the pipeline pick up where it stopped (finished jobs and
critiques are not repeated). Repeat `--search` when the resumed E/F run still needs retrieval:
that flag constructs the live port; already completed search receipts are reused. The run keeps its prompt, condition, seed and caps, so flags that would
change them are refused, and the wall and worker seconds in the report cover the resumed session only. A
job whose lease has not expired yet cannot be claimed: wait for the lease to lapse, then resume.

**Replay and verification.** Replays are part of every run: three jobs on seeds 11, 22 and 33 with the
EpisodeProtocol v1 perturbations. Check a finished run and package it:

```bash
uv run --frozen --env-file .env scenelab verify-result --run-id <uuid> --require-replay-seeds 11,22,33
uv run --frozen --env-file .env scenelab export-bundle --run-id <uuid> --out var/bundles/<uuid>
uv run --frozen scenelab verify-bundle --dir var/bundles/<uuid>
```

`verify-result` and `export-bundle` read the evidence from the store the run recorded when it started
(`<out>/store` for `run`, `reference` and `defect-repair`), and report it as `store`; `--store` overrides
it, and a run older than migration `0005` needs it (its default is `SCENELAB_VAR_DIR/store`).
`--evidence-dir <workspace>` exports a run whose evidence survives only in per-job workspaces. The
commands that drive runs have already exported and verified a bundle for each run they drove
(`reference` in `<out>/bundle`; `run`, and `defect-repair` with `--executor unity` or `--bundle`, in
`<out>/bundles/<uuid>`): for those, `verify-bundle --dir` on it is enough, and a second export gives the
same `bundle_sha256`. `verify-bundle` needs neither the database nor `.env`.

`verify-bundle` re-derives every file hash, checks that the replays ran the winner's spec on the
protocol's inputs, and recomputes the hard gates from the raw evidence. Simulated bundles verify only
with `--allow-simulated` and can never back a release.

**Recovery over HTTP.** With the operator service token, use `POST /v1/runs/{run_id}/recover` for the
same typed recovery summary. `GET /v1/workers/{worker_id}/capabilities` and
`GET /v1/workers/isolation?workers=unity-01,unity-02` expose diagnostics under the operator role.
The n8n and worker tokens cannot invoke these operations. Registering two worker names does not prove
licensing or isolation; concurrency remains 1 until the independent experiment is verified.

**Watchdog and cleanup.** Run a separate watchdog process explicitly; the API does not start one.
Check one bounded cycle or run it periodically:

```bash
uv run --frozen --env-file .env scenelab watchdog --once
uv run --frozen --env-file .env scenelab watchdog --interval-seconds 60
# If the worker/store roots were configured elsewhere, use their actual locations:
uv run --frozen --env-file .env scenelab watchdog --once --workspaces <worker-var>/ws --store <out>/store --diagnostics <out>/diagnostics
```

The workspace and diagnostics defaults are `SCENELAB_VAR_DIR/ws` and
`SCENELAB_VAR_DIR/diagnostics/workspaces`. Retention selects each run's canonical local store root
recorded by its driver (migration `0005`); old runs without that metadata fall back to
`SCENELAB_VAR_DIR/store`, or the explicit `--store` override. Use `--database-url` and optionally `--redis-url` to override
`DATABASE_URL` and `REDIS_URL`. `--max-runs`, `--max-workspaces` and `--max-artifacts` each default to 100
per cycle; repeated cycles rotate through entries rather than letting a retained first entry starve
later work. The positions are kept in `SCENELAB_VAR_DIR/watchdog-state.json` (`--state`), so repeated
`--once` invocations rotate too. The command emits sanitized JSON summaries and continues independent work after an
individual failure. A run that another owner holds (a live `scenelab run`, or another recovery pass) is
listed under `runs_skipped` with `STALE_LEASE` and left alone; that is not an error. Stop a periodic
process with Ctrl+C; `--once` returns a failure exit code if its cycle reports errors.

Raw evidence retention defaults to 14 days (`--retention-days`). It reads saved manifests and
`error_json` log/XML references, preserves their metadata, and protects bytes shared with accepted, active or recent evidence.
Cleanup defers while a live job lease may be uploading evidence, and leaves the batch to the next cycle
when a job claim, heartbeat, commit, failure or reap is still in progress after one second. A deletion
batch holds an exclusive lock on the jobs table, so new claims, heartbeats and commits wait for it;
storage latency can lengthen that pause. Owned, stopped Unity workspaces
past the 24-hour grace period (`--retention-hours`) are archived to diagnostics before removal.
Unknown, active, linked/reparse or unsafe workspaces stay retained; older workspaces without the new
ownership metadata need manual review. An incomplete or failed archive prevents deletion. Diagnostic
archives and accepted bundles remain until explicit operator deletion, so reserve disk space for them.
Disk fills quickly: a real case leaves several hundred megabytes under its workspace root.
The per-run `<out>/workspaces` directory holds copied evidence, not the owned Unity projects in
`SCENELAB_VAR_DIR/ws`; do not substitute it for the watchdog's owned-workspace root.

For legacy runs without a recorded store root, pass `--store <out>/store`. New runs record
`<out>/store` and reject a resume using a different root. Fixed since the audit: retention can no longer delete bytes that an in-flight commit or
failure diagnostic is about to reference; a recovery or watchdog pass releases its scheduler lease when it
ends, so `scenelab run --resume` works right after one; and the driver owns its run (roadmap X4, above),
so `scenelab watchdog` and `scenelab recover-run` are safe beside a run that `scenelab run` is driving.
A driver's refusal of recovery while it lives is tested offline; recovery after a real driver died was
exercised on the worker on 2026-10-14 (roadmap WS2 items 8 and 9, ledger rows T05 and T17).

## 6. Failure codes and what to do

| Code | Meaning | Action | Retry |
|---|---|---|---|
| `SPEC_INVALID` | a spec, patch or request failed validation | read the message; fix the input, never edit the stored spec | no |
| `BUDGET_EXHAUSTED` | a cap (candidates, rounds, wall time, worker seconds, US$) was reached | recorded as `STOPPED_BUDGET`; raise a cap only by operator decision | no |
| `MODEL_SCHEMA_INVALID` | a model reply failed its schema after one repair | check for truncation at the role's token cap before blaming the prompt | no |
| `MODEL_PROVIDER_ERROR` | the provider failed or timed out | check the key and the provider's status; the call is not resent when its outcome is unknown | yes |
| `SEARCH_UNAVAILABLE` | targeted retrieval failed | the run continues without search and records it | yes |
| `POLICY_DENIED` | an allowlist, ceiling or security rule refused the action | do not work around it; change policy deliberately or change the request | no |
| `UNITY_LICENSE_ERROR` | the editor could not obtain its licence | open Unity Hub, sign in, confirm the Personal licence, then rerun | no |
| `UNITY_IMPORT_ERROR` | the project failed to import | read the editor log in the evidence; check disk space and the template hash | no |
| `UNITY_COMPILE_ERROR` | C# did not compile | the repair loop may patch it; see the log | no |
| `UNITY_TEST_FAILURE` | a named EditMode or PlayMode test failed | this is the normal signal of a seeded defect; the critic cites the test | no |
| `UNITY_TIMEOUT` | a Unity stage exceeded its 300 s limit | check for a second editor or a stalled GPU; rerun once | yes |
| `WORKER_LOST` | a lease expired twice | check the machine and processes, then `recover-run` | yes |
| `STALE_LEASE` | a worker acted after its lease was fenced off | harmless; the late result is rejected | no |
| `ARTIFACT_INVALID` | evidence failed hash, shape or content checks | never trust the files; keep them for diagnosis and rerun the job | no |
| `ARTIFACT_STORE_UNAVAILABLE` | the evidence store could not be read or written | check the disk and the store path | yes |
| `RESULT_CONFLICT` | a second, different result for the same job | investigate; the first committed result stands | no |
| `REPLAY_FAILURE` | a replay seed failed H or V | a recorded failure with the failing seeds; look at the visual-gate reports | no |
| `CANCELLED` | the run was cancelled | none | no |
| `INTERNAL_ERROR` | a bug | keep the trace id, the run id and the logs; report it | no |

## 7. Cost and licence assumptions

* Per-run caps (defaults and ceiling in `config/policy.yaml`): 12 candidates, 2 debug descendants per
  root, 3 exploration rounds, 3,600 s wall time, 2,700 worker-seconds, 2 concurrent model calls and
  US$10 of inference. Worker time is budgeted at 165 s per job plus a 15 s termination grace (the
  three replays reserve 180 s each, so the reservation fits the 2,700 s worker cap exactly). The executor
  itself limits each Unity stage (build, EditMode, PlayMode) to 300 s. Measured on this laptop under
  Linux (2026-10-14), a whole job takes about 117 to 122 s (build about 60 s, EditMode about 20 s,
  PlayMode about 37 s); under Windows in stage 1 it took 154 to 167 s. Worker time is charged at each
  job's reservation, not its measured time; treat a slower machine or a busy GPU as a reason to expect
  `STOPPED_BUDGET` on the worker cap.
* All roles use DeepSeek V4 Flash at the rates locked in `config/models.lock.json` (operator-verified).
  Spend is reserved before each call and settled afterwards, and a call whose outcome is unknown is
  charged, not retried. Measured so far: a ten-call live planner calibration cost about US$0.05, a real
  reference replay about US$0.023 (three vision critiques); the measured cost of one real repair case is
  in [`status.md`](status.md).
* **Where a run's spend is recorded.** The ledger (`agent_invocations`) holds every model call and the job
  rows hold worker time. Read them with `scenelab bundle-summary --dir <bundle>` (`model_usage`: calls,
  US$ and tokens, by role), in a result's `budget_usage`, or through `GET /v1/runs/{run_id}`. The run
  row's own counters (`inference_spent_usd`, `worker_spent_s` and their reservations, also in a bundle's
  `run.json`) are never written and read zero.
* Unity Personal: one seat, one machine, one editor at a time. Concurrency stays at 1. A second worker
  needs a second licensed seat and a second GPU, and the isolation experiment would have to pass first.

## 8. Reading outcomes honestly

* An **autonomous completion** is a run that reached `ACCEPTED` with no human touching the scene.
  A **completed attempt** is any run that reached a terminal state, including `FAILED` ones; both are
  recorded and both count in the denominators.
* **Human-calibration effort** (two raters scoring blinded bundles once, to freeze V) is a one-off
  cost of the method. **Per-scene manual intervention** (anyone editing a scene or re-running until a
  run looks good) invalidates a result and must be recorded as an operator-required outcome.
* The engineering A/B comparison is a baseline sanity check on four fixtures; the A to F comparison is
  an optional, preregistered pilot that has not run. See [`benchmark.md`](benchmark.md).

## 9. The API, the database and the tests

The durable run API and PostgreSQL schema (T02), the fenced job endpoints (T05), the budgeted scheduler
and run pipeline (T06) and the real Unity gates (S0, T03, T04) are implemented; [`status.md`](status.md)
says what is verified.

### Configuring the services

1. Copy `.env.example` to `.env`, set a local database password, and replace the API tokens with
   distinct random secrets of at least 16 ASCII characters. `.env` is ignored by Git (on POSIX, also
   `chmod 600 .env`). Configure only the caller roles you need: the API refuses to start without a token
   registry and `DATABASE_URL`, which must match the PostgreSQL account, database and password.
2. On a host with Docker, select approved **exact** PostgreSQL 16 and Redis 7 image tags or digests in
   `SCENELAB_POSTGRES_IMAGE` and `SCENELAB_REDIS_IMAGE` (empty values refuse startup on purpose), then run
   `docker compose up -d --wait` and inspect the services' health. Both ports bind to loopback and
   PostgreSQL persists in a named volume; Compose does not start the API, n8n, artifact storage or Unity.
   The Compose file has been parsed statically; container startup has not been verified (the worker
   runs the system PostgreSQL and Redis as the standalone pinned container `scenelab-redis`).
3. The application does not source `.env` itself: supply the environment through your service manager,
   your shell or `uv run --env-file .env`. Application startup never creates tables or applies
   migrations, and `DATABASE_URL` is used only by explicitly started production services or
   operator-run migrations. The migration is frozen SQL, later schema changes need new revisions, and
   automatic destructive downgrades are disabled.
4. Apply the migration and start the API with the commands in section 2, then open the local OpenAPI UI
   at `http://127.0.0.1:8000/docs`. A remote topology, TLS and access control need the owner's
   configuration. Verify create, idempotency and restart behaviour before treating a new service
   deployment as verified.

### Callback delivery

Result finalization makes one signed POST, with a 10 s timeout and no retry sleeps. HTTP 2xx marks
delivery complete under the imported n8n agreement. A failure leaves the terminal result unchanged.
When the receiver does not accept the attempt, a warning names the retry command below, because nothing
retries it automatically; when the attempt itself raises (for example for an unregistered callback id),
the warning names only the error class.
Missing `SCENELAB_API_BASE_URL` warns and records a failed delivery so it can be retried after the
configuration is restored. Set that variable and the registered callback's signing secret before retry:

```bash
uv run --frozen --env-file .env scenelab watchdog --retry-callback <run_id>
```

This explicit operator action retries the run's configured callback, reusing its delivery id, then
exits. Retries use 5, 30 and 120 s delays outside result finalization. A delivered callback is not sent
again. The acknowledgement redesign is stage 3 work (WS13) under DEC-27: n8n will answer only after its
flow has processed a callback, and SceneLab will retry a failed delivery automatically; the workflow is
unchanged until then. HTTP success does not prove n8n saved an execution across a restart, and delivery
across an n8n restart is unverified. The accepted, stopped, cancelled and failed branches ran live on the
worker on 2026-10-14 (DEC-20, `artifacts/callbacks/n8n-linux-branches/`); nothing in the pipeline
produces `NEEDS_OPERATOR`, so a real run cannot reach the operator branch.

### Using the API

Use a bearer token for `n8n` or `operator` to create a run with `POST /v1/runs`, sending
`Idempotency-Key` plus the `RunRequest` fields (`prompt`, `condition`, `seed`, an optional lower
budget, an optional registered `callback_id`). A repeated caller, key and body returns the same run; a
conflicting body returns HTTP 409. The returned run ID works with:

* `GET /v1/runs/{run_id}`
* `GET /v1/runs/{run_id}/candidates`
* `GET /v1/runs/{run_id}/events?after_revision=0` (up to 100 events; continue from the last revision)
* `POST /v1/runs/{run_id}/cancel` with a new idempotency key and `{"reason":"operator requested"}`

Cancellation records `cancel_requested=true` and an event and outbox message atomically; the endpoint
does not claim a process was stopped (section 5 says what stops a real run). Worker tokens cannot
inspect or create runs. n8n callers can inspect only their own runs, operators and schedulers can
inspect all runs, and only n8n and operator can cancel.

Event payloads and outbox diagnostics redact credential fields and credential-shaped strings. Outbox
transports must use bounded network timeouts. Publication is at least once: a lost delivery
acknowledgement can send the same event ID again, so a consumer must apply each event ID once.

### Disposable tests

```bash
uv run --frozen pytest tests/storage/test_runs.py tests/api/test_runs.py tests/workers/test_runtime_lock.py -q
uv run --frozen pytest tests -q
uv run --frozen ruff check src tests scripts migrations
uv run --frozen ruff format --check src tests scripts migrations
uv run --frozen mypy src
```

Without `TEST_DATABASE_URL`, the tests start a bundled `pgserver` PostgreSQL in a temporary directory
and remove it afterwards. Each test migrates a fresh, randomly named schema and then drops it.
`DATABASE_URL` is **never** used by test fixtures. An explicitly supplied `TEST_DATABASE_URL` may point
at a dedicated disposable test database, and the tests still use isolated schemas there. On the earlier
macOS host, sandbox process inspection could block `pgserver`; on the Linux worker it runs without
escalation.

### The runtime gate

`config/runtime.lock.json` pins the editor, the URP and Test Framework versions, the owned template
hash and the observed GPU and driver of the licensed worker. It was generated by a real probe
(`scenelab runtime-lock`, which also writes `artifacts/runtime-lock/probe.json`) and must be
regenerated when the template or the editor changes. The commands are in section 1 and in
[`linux_setup.md`](linux_setup.md) step 9; `scenelab unity-tests --runtime-lock
config/runtime.lock.json --out var/reference-build-001` builds the reference scene and runs its suites.

Runtime validation rejects family-only versions, editor, template and package hash mismatches, and an
invalid worker configuration. Launch supervision uses owned process groups on macOS and Linux, each
with a guard that stops the group if the supervising process dies (exercised on Linux only), and a Job Object on Windows
(kill-on-close, no breakaway, orphan check); any other platform fails closed. Test
executable fixtures verify the launcher and the evidence checks, not Unity compilation or rendering. Use
fresh or empty output directories outside the immutable template and archive real outputs to durable
artifact storage.

## 10. Unattended operation (stage 3)

Stage 3 runs campaigns unattended on the worker (S3-B06). The settings and units are listed command by
command in [`stage3/od8_unattended_settings.md`](stage3/od8_unattended_settings.md) (OD-8, DEC-34): the
operator runs the `sudo` steps, and `scripts/install_worker_units.py --enable` installs four user units
that start at boot through lingering:

| Unit | Does |
|---|---|
| `scenelab-x11` | the TigerVNC `:2` desktop that real captures need |
| `scenelab-campaign` | `scenelab daemon run`: recovery at start, then benchmark chunks |
| `scenelab-integrity.timer` | `scenelab integrity-report --verify-evidence` every day at 07:30 |
| `scenelab-thermal` | `nvidia-smi` every 30 s into `~/.local/state/scenelab/daemon/thermal.csv` |
| `scenelab-mirror.timer` | `scenelab mirror run` every night at 03:30: the evidence mirror on `/data` (below) |

**The worker lock.** Every Unity launch takes `flock ~/.local/state/scenelab/worker.lock` and writes
a `START` and an `END` line to `worker-usage.log` beside it, and a `QUEUE` line first when it has to wait,
because `flock` serves waiters in no order. A job that takes the lock again and again first lets the lanes
already queued go (`scripts/worker_yield.py --lane <lane> --only-earlier`, `yield_to_queued(only_earlier=True)`), then writes its own `QUEUE` line
and waits for the lock. The daemon does the same before every chunk: it writes its `QUEUE` line, waits until
every lane queued before it has started (a line is stale once the lock has sat free for two minutes, and
abandoned after six hours), then takes the lock for one chunk, so other work fits between chunks and a chunk
that has just ended cannot take the lock again ahead of a lane that queued during it. A `PAUSE` file or a stop
while it waits starts no chunk (it writes a `CANCEL` line). The stage 3 dev executor (`UnityV2Executor`, used by
`stage3_dev_run.py`, `study2_dev_run.py` and `study3_dev_run.py`) takes the same fair turn before every execution and
every replay suite call (`scenelab.ops.worker_lock.fair_worker_lock`), and `scenelab.ops.worker_lock` offers the
pattern to any Python job.

**A campaign** is a JSON file in `~/.local/state/scenelab/daemon/campaigns/` (a stage 3 campaign adds `"harness": "v2"` and names `--config` and `--out` in its args: the daemon runs `scenelab campaign-v2 run` one slot per chunk, gives the child `SCENELAB_WORKER_LOCK_HELD`, and on the harness's exit 3 pauses the campaign and writes `ATTENTION`; see `docs/stage3/campaign_v2.md`). It holds the
`scenelab benchmark` arguments (which must name `--out`, and `--budget-usd` when `--live`; the daemon
adds `--max-runs`; pass `--keep-evidence` so the integrity report can re-hash the evidence), the checkout to run from, the `.env` to load, the runs per chunk and, optionally,
the local hours in which a chunk may start:

```json
{
  "campaign_id": "soak-2026-11-09",
  "checkout": "/home/user/Dev/projects/SceneLab",
  "env_file": "/home/user/Dev/projects/SceneLab/.env",
  "benchmark_args": ["--suite", "benchmarks/engineering_v1.jsonl", "--conditions", "A,B,D,F",
                     "--executor", "unity", "--runtime-lock", "config/runtime.lock.json",
                     "--out", "var/soak-2026-11-09", "--keep-evidence"],
  "chunk_runs": 2,
  "window": {"start": "19:00", "end": "07:00", "margin_min": 30}
}
```

The benchmark ledger makes chunks safe: each chunk appends only finished slots and the next one
resumes. Before every chunk the daemon opens the campaign's display (`xdpyinfo`, with the chunk's own
environment, `XAUTHORITY` included); if it will not open, it starts nothing, journals `display_unavailable`
once and tries again each poll, so a refused display costs no runs. The daemon records everything in `daemon/journal.jsonl`, and each chunk's log in
`daemon/logs/`. It never reads an outcome, only the exit code and the `runs` and `remaining` counts.

| Goal | Command |
|---|---|
| See what it is doing | `scenelab daemon status` |
| Stop new chunks, let the running one finish | `touch ~/.local/state/scenelab/daemon/PAUSE` (remove it to resume) |
| Stop the daemon | `systemctl --user stop scenelab-campaign` (a running chunk gets 10 minutes, then is interrupted) |
| Skip a campaign | `"enabled": false` in its file; a chunk that fails on its arguments pauses its campaign with a marker in `daemon/paused/` until you remove it |
| Write a report for a window | `scenelab integrity-report --since 2026-11-09T19:00 --until 2026-11-10T07:00 --verify-evidence` |
| Put a new daemon version, or a changed unit file, into effect | merge it, update the main checkout, run `uv run --frozen python scripts/install_worker_units.py --force` from it (the script is not on `PATH`; it writes the units for the checkout it sits in), `systemctl --user daemon-reload`, then `systemctl --user restart scenelab-campaign` while no chunk runs (after the pilot's `DONE` file, or before the first campaign is registered). **The running service keeps the code and the environment it started with**: the display check before each chunk and the `XAUTHORITY` of `:2` take effect only after that restart. |

**Recovery at boot.** A chunk with a `chunk_start` and no end was interrupted (a crash, a kill, a
reboot). When the daemon starts it marks such a chunk interrupted and runs `scenelab recover-run`
(section 5) on every run created since that chunk began that is still not terminal, saving each report
in `daemon/recovery/`. `recover-run` refuses a run that a live driver owns, so this never touches
another lane's run. The slot is run again by the next chunk, because the ledger never recorded it. A
chunk whose benchmark dies while the daemon lives (a signal, the OOM killer) is recovered the same way as
soon as it ends, once the dead driver's lease has lapsed (35 s).

**The integrity report** (`daemon/integrity/integrity_report_<date>.json`, with a short
`morning_summary_<date>.md`) is pooled and outcome-blind: it reads only the ledger fields it needs
(status, error, jobs and times). It gives each night-soak criterion of G1b a verdict: no sleep or
restart, the X11 session survived, no orphaned Unity process, the runtime lock still matches, at most 5%
of GPU samples throttled, p90 job-time drift within 10%, every succeeded job's evidence re-hashing to its
manifest, and no interrupted chunk. It also records the duty factor (the share of the window with a
chunk running), free disk and the size of the `:2` session log. Next to the runtime-lock verdict it prints
the kernel and the GPU driver as observed (so an update shows), and a line comparing the user manager's
`XAUTHORITY` with `~/.Xauthority` (they differ after a GNOME login; units reaching `:2` must set it
themselves, and the repository's do). The runtime-lock and orphan checks take
the worker lock, so they wait for a running job, or are reported `unchecked` after five minutes.

**The evidence mirror** (S3-B11, OD-9, DEC-34). `scenelab mirror run --dest /data/scenelab-mirror
--postgres --source NAME=PATH ...` copies each source into `/data/scenelab-mirror/NAME/` with `rsync -a` at
idle priority and never deletes from the mirror, so evidence that retention or a mistake removes from
the source stays there. It skips what a checkout rebuilds (`.git`, `.venv`, `.tools`, Unity `Library` and
`Temp`) and, with `--postgres`, writes a `pg_dump` of the run database into `postgres/` (the newest 14
are kept). The timer mirrors the main checkout's `artifacts/` and `var/`, `~/Dev/projects/SceneLab-runs`
and `~/.local/state/scenelab`. Every run and restore appends a line to `mirror-log.jsonl` there. To check
that the mirror restores, `scenelab mirror restore-test --dest /data/scenelab-mirror --bundle <a bundle
directory in the mirror>` copies it into `/data/scenelab-restore/`, compares every file and runs
`verify-bundle` on the copy. To restore the database, `pg_restore --clean --dbname scenelab <dump>` into a
stopped API's database, after asking every lane. The mirror is on the same machine: it survives a lost or
reinstalled system disk, not the loss of the laptop (RK13 stays partly open).

**The small set of the pilot's and the DEC-9 re-run's evidence** (S3-B11, F1). Their raw run workspaces
(about 2 GB a run, under `/data/scenelab-evidence/`) keep one copy, which the operator accepted under RK13
on 2026-10-16. Their small set is copied twice, by the same nightly unit (`--small-set NAME=PATH` and
`--system-dest`): to `/data/scenelab-mirror/small-sets/NAME/` and to `~/.local/state/scenelab/small-sets/NAME/`
on the system disk, which is another device (the command refuses a system copy on the evidence's device).
The small set is the ledger, `runs.csv`, `summary.json`, `summary.md` and `benchmark.log`, every `*.json`,
`*.csv` and `*.xml` under `workspaces/`, and `workspace-hashes.jsonl`, the size and sha256 of every file under
`workspaces/`. Nothing is deleted from a copy; `changes.jsonl` records a file that vanished or changed. The
held-out pilot is blind, so the command copies by path and checks by hash and never reads a file for meaning;
do not open the copies' ledgers before the pilot ends either. To test a copy,
`scenelab mirror small-set-restore-test --name pilot-v1` restores both copies into `/data/scenelab-restore/`
and compares them by hash.
