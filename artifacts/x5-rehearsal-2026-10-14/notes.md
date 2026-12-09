# X5 colleague-replay rehearsal (AI agent, DEC-22): notes

This is a **rehearsal**, recorded as such under DEC-22. It is not X5: the `colleague_replay` marker
stays until the operator's own replay. An AI agent did the work on 2026-10-14, between 15:54 and 16:35
AEDT, on the Linux GPU worker (Ubuntu 26.04.1 LTS, x86_64, RTX 3060 Laptop GPU, driver 595.99.02).

- **Commit cloned:** `7e04cc6c0b4ccb6259e47a668daf2d2f52876da7` ("Merge pull request #9 from
  s2164908/agent/a4-ws5-ws6-release-infra", 2026-10-14 15:21 +11:00). This was a full clone, not a
  shallow one: 343 commits.
- **Clone:** `/home/user/x5-rehearsal/SceneLab`. Raw command output is in
  `/home/user/x5-rehearsal/logs/`, numbered by step.
- **The rule:** I used only the documents in the clone. The one exception was the operator's `.env`,
  which I copied without printing it. **One deviation that I did not choose:** the documented commands
  read the Unity template from the original checkout, because the committed runtime lock pins that
  path. Gap 1 explains this.
- **Result:** run `8f3151df-2289-4d6b-ada9-3850ef590d1d` finished **ACCEPTED** with
  `v_calibrated=true`. Its bundle verifies, `verify-release` is ok, and the run spent **US$0.023008**.

## 1. Steps taken, with commands and outcomes

All commands ran from `/home/user/x5-rehearsal/SceneLab` unless stated otherwise.

| # | Guide step | Command | Outcome |
|---|---|---|---|
| 1 | task step 1 | `gh repo clone s2164908/SceneLab_Prototype /home/user/x5-rehearsal/SceneLab` | ok. HEAD is `7e04cc6c…`, the remote is SSH (`git@github.com:s2164908/SceneLab_Prototype.git`), and `git rev-parse --is-shallow-repository` returns `false` |
| 2 | linux_setup 1 | `uname -m`, `/etc/os-release` | x86_64. The OS is **Ubuntu 26.04.1 LTS**, but the guide is written for 24.04 (gap 15) |
| 3 | linux_setup 2 | `ssh -o BatchMode=yes -T git@github.com`; `git config --get core.autocrlf` | "Hi s2164908! You've successfully authenticated…" (exit 1 is normal here); autocrlf is unset |
| 4 | linux_setup 3 | `git log --oneline -1`; shallow check | ok; full history |
| 5 | linux_setup 4 | did not run `scripts/setup_linux.sh`, because the tools are installed and the rehearsal forbids installs. Checked versions instead | uv **0.13.0** (the guide pins 0.12.23); uv-managed CPython 3.12.15; Node v24.21.0 from `~/.local/share/nodejs` (fnm), not `~/.local/opt`; **no `.tools/dotnet` in the clone**, so `scripts/dotnet.sh --version` exits 127 with "repo-local .NET SDK not found" (gaps 6, 7, 16) |
| 6 | linux_setup 5 / operator 1 | `uv sync --frozen` | ok in 0.8 s, all from the uv cache |
| 7 | operator 1 | `uv run --frozen python -c "import scenelab; print(scenelab.__file__)"` | `/home/user/x5-rehearsal/SceneLab/src/scenelab/__init__.py` (inside the clone, as the guide requires) |
| 8 | README | `uv run --frozen scenelab --help` | ok |
| 9 | linux_setup 5 | `uv run --frozen ruff check src tests scripts migrations` | "All checks passed!" |
| 10 | linux_setup 5 | `uv run --frozen ruff format --check src tests scripts migrations` | "232 files already formatted" |
| 11 | linux_setup 5 | `uv run --frozen mypy --platform {win32,linux,darwin} src` | all three: "Success: no issues found in 111 source files" |
| 12 | linux_setup 5 | `uv run --frozen scenelab export-schemas --check` | `{"stale": []}` |
| 13 | linux_setup 5 | `uv run --frozen scenelab verify-release` (before the run) | `ok: true`, 32 of 32 checks passed |
| 14 | linux_setup 5 | `uv run --frozen pytest tests -q` | **1261 passed, 37 skipped, 0 failed in 966.88 s** (16 min 07 s). The skips are the Windows Job Object, NTFS junction and Win32 cases, the two-worker isolation case and the live calibration (`SCENELAB_LIVE_MODEL_BUDGET_USD`). None mentions .NET, although the SDK is absent (gap 7) |
| 15 | linux_setup 5 | `uv run --frozen scenelab model-canary --mock --out var/linux/model-canary` | `status: mock_only`, exit 0 |
| 16 | linux_setup 6 | `cp /home/user/Dev/projects/SceneLab/.env .env && chmod 600 .env` | mode 600; git ignores it (`.gitignore:22`). Only the variable names were listed, never the values |
| 17 | linux_setup 7 / operator 2 | `uv run --frozen --env-file .env alembic heads` / `alembic current` | both `0005_run_artifact_store_root (head)` |
| 18 | linux_setup 7 / operator 2 | `uv run --frozen --env-file .env alembic upgrade head` | exit 0; a no-op, because the database was already at head |
| 19 | linux_setup 7 / operator 2 | `uv run --frozen --env-file .env uvicorn scenelab.main:app --host 127.0.0.1 --port 8000`, then Ctrl+C (SIGINT) | `/docs` returned 200 and `/openapi.json` 200; a run route without a token returned 401 `UNAUTHENTICATED`. I stopped the API, and it was not running during the replay (gap 12) |
| 20 | operator 2 | `systemctl status postgresql` (plus `pg_lsclusters`, `pg_isready -h 127.0.0.1`) | the umbrella unit reports "active (exited)"; cluster 16/main is online, and port 5432 accepts connections (gap 11) |
| 21 | operator 2 | `docker exec scenelab-redis redis-cli PING` | `PONG`. The image is the `redis@sha256:c6eabf74…` digest, which matches `SCENELAB_REDIS_IMAGE` in `.env` (compared without printing it) |
| 22 | operator 2 | `docker inspect --format '{{.Config.Image}}' scenelab-searxng-searxng-1`; the documented `curl …format=json` | the digest is `e0e05576…` and matches `.env`; the curl printed JSON with a `results` list. The settings bind mount comes from an agent worktree (gap 8). I did **not** run the documented `search-canary`, because its `--out` points at committed evidence (gap 10) |
| 23 | operator 2 | `curl http://127.0.0.1:5678/healthz/readiness` | n8n is not running (optional); I left it that way |
| 24 | operator 1 | `uv run --frozen python scripts/verify_runtime.py --lock config/runtime.lock.json` | `valid: true`. All 11 checks passed (host_os, process_containment, editor sha256 and version 6000.3.25f1, project and package pins, template_sha256 `057f24d7…`) |
| 25 | operator 1 | `nvidia-smi` | NVIDIA GeForce RTX 3060 Laptop GPU, driver 595.99.02 (equal to the lock), 484 MiB used, no Unity process |
| 26 | linux_setup 9 | `glxinfo -B` | **not run**: `glxinfo` is not installed (mesa-utils is absent), and installing it is not allowed here (gap 13) |
| 27 | linux_setup 9 / operator 1 | `DISPLAY=:2 xdpyinfo` | display :2 (Xtigervnc, 1600x900) answers. The agent's default shell had `DISPLAY=:0` (gap 19) |
| 28 | linux_setup 9 | S0 (`scripts/unity_smoke.py`), `unity-tests`, `execute-fixture` | **not run**: they launch Unity, and the rehearsal allows only one real replay |
| 29 | operator 3 | `export DISPLAY=:2; uv run --frozen --env-file .env scenelab reference --executor unity --live --budget-usd 1.0 --out artifacts/reference-01` | **exit 0** after 9 min 44 s (16:14:39 to 16:24:23). There was no output until the end (gap 3). Section 2 has the details |
| 30 | (watching) | a read-only SQL query on `runs` and `jobs`, through a small script with `--env-file .env` | the only way I found to learn the run id while the run was going (gap 3) |
| 31 | operator 5 | `uv run --frozen scenelab verify-bundle --dir artifacts/reference-01/bundle` | **ok: true**, `evidence_checked: true`, accepted, `v_calibrated: true`, seeds [11, 22, 33], `problems: []` |
| 32 | operator 5 | `scenelab verify-result --run-id 8f3151df-… --require-replay-seeds 11,22,33` as written | bare `scenelab` is not on PATH. With `uv run --frozen`, it fails with "DATABASE_URL is required". With `--env-file .env`, it exits 1 with `ArtifactInvalidError: artifact cas/sha256/13/133c… is missing` (gap 2) |
| 33 | operator 5 | the same, plus `--store artifacts/reference-01/store` | **exit 0**: accepted; `hard_gate_passed` and `visual_gate_passed` are true for 11, 22 and 33; template `057f24d7…` on every seed; `failures: []` |
| 34 | operator 5 | `uv run --frozen --env-file .env scenelab export-bundle --run-id 8f3151df-… --out artifacts/bundles/8f3151df-…` as written | exit 1: `ARTIFACT_INVALID: cannot export an accepted bundle: evidence is unreadable` (gap 2) |
| 35 | operator 5 | the same, plus `--store artifacts/reference-01/store`, then `verify-bundle` on it | export ok (17 files, 97 evidence files, none missing). It gives the **same `bundle_sha256` `f94babb0…`** as the bundle that `reference` wrote, so the export is deterministic. verify-bundle: ok |
| 36 | linux_setup 5 | `uv run --frozen scenelab verify-release` (after the run) | **ok: true**, 32 of 32 checks passed, `complete: false` with five incomplete markers: `colleague_replay`, `held_out_pilot`, `extension_containment`, `human_calibration` and `accepted_demonstrations` (as expected under DEC-22) |
| 37 | (not in the guide) | `uv run --frozen scenelab bundle-summary --dir artifacts/reference-01/bundle` | found through `scenelab --help`; it is the only command that reports the spend (gap 5) |
| 38 | (my own check) | grep every `.env` secret value, `DATABASE_URL` and its password through the run outputs and these logs, printing only counts | 0 matches |
| 39 | (my own check) | no editor process left, GPU idle, `var/ws` empty after the run | clean |

## 2. The real reference replay

| | |
|---|---|
| Command | `DISPLAY=:2 uv run --frozen --env-file .env scenelab reference --executor unity --live --budget-usd 1.0 --out artifacts/reference-01` |
| Run id | `8f3151df-2289-4d6b-ada9-3850ef590d1d` (condition **B**, the command's undocumented default) |
| Status | **ACCEPTED**; `accepted: true`, `simulated: false`, **`v_calibrated: true`** |
| Terminal reason | "three seed replays satisfied H and frozen V" |
| Note printed | "real executor evidence; V here is the frozen visual gate (visual-gate-v1), calibrated against two independent AI agent raters (DEC-17), not human raters" |
| Bundle | `/home/user/x5-rehearsal/SceneLab/artifacts/reference-01/bundle` (392 MB with evidence). `bundle_sha256` `f94babb0afe7c3752f7e96b3dd4b2257295a73badc6e2d4114f7163bca4e7a8e`. The command printed `bundle_ok: true` |
| Second export (guide section 5) | `/home/user/x5-rehearsal/SceneLab/artifacts/bundles/8f3151df-2289-4d6b-ada9-3850ef590d1d`; same `bundle_sha256` |
| Summary file | `artifacts/reference-01/reference-summary.json` |
| Jobs | the reference job on seed 11 (121.6 s), then the `final_replay` jobs on seeds 11 (121.4 s), 22 (121.2 s) and 33 (117.1 s), one at a time; every attempt 1, all SUCCEEDED. Each job was a build (about 60 s), EditMode (about 20 s), then PlayMode (about 37 s) |
| Visual gate | `pass` on seeds 11, 22 and 33. Evidence sufficiency was high on all three; exit/mid was 102.7, 103.8 and 102.8, and near/mid 67.7, 68.5 and 67.8. The rubric sha256 `1756d302…` equals `config/visual_gate_v1.json`, and the calibration sha256 `5349fed2…` equals `artifacts/vision-calibration-linux/report.json`; both appear in `artifacts/release-v1.json` |
| Verification | `verify-bundle` ok (with evidence); `verify-result --store …` ok; `verify-release` ok (32 of 32; the `colleague_replay` marker remains) |
| Spend | **US$0.023008** of the US$1.00 cap: three `vision_critic` calls on `deepseek-flash`, with 22,870 input and 13,455 output tokens; US$0.104065 was reserved and all of it released. Unity worker time was 675 of 2,700 s, and wall time 579 of 3,600 s (`result_json.budget_usage`) |
| Disk | `artifacts/reference-01` holds 1.3 GB (`bundle` 392 MB, `store` 392 MB, `workspaces` 521 MB). `var/ws` was cleaned |
| Database | the run is recorded in the operator's `scenelab` database, which `DATABASE_URL` points at. The operator may want to label run `8f3151df…` as a rehearsal |

## 3. Gaps, ambiguities and errors in the documents

Severity: **H** blocks or undermines X5, **M** makes a colleague guess or read code, **L** is stale or
cosmetic.

1. **(H) The committed runtime lock makes a "clean clone" replay read the operator's checkout.**
   `config/runtime.lock.json` pins `template_path: /home/user/Dev/projects/SceneLab/UnityProject`.
   `UnityExecutor.execute` builds each job's workspace from `lock.template_path`. As a result, both
   `verify_runtime.py` and the replay hashed and copied the original checkout's `UnityProject`, not the
   clone's. That checkout was on branch `agent/a1-ws1-visual-gate`, not `main`, at the start of this
   session.
   - **What the documents say:** linux_setup.md step 9 says "On the worker every Unity command reads
     the committed lock by default", and step 3 clones to `~/dev/SceneLab_Prototype`. Neither
     linux_setup.md nor operator_guide.md mentions `template_path`.
   - **What I checked:** the clone's own `UnityProject` hashes to the same pinned `057f24d7…`, so the
     bytes were identical. The executor's before-and-after hash guard held on all four jobs, so nothing
     in the original checkout changed.
   - **Why it matters:** the replay is not independent of the operator's working checkout. If that
     checkout is moved, deleted or on a branch with another template, a clean clone fails or depends on
     it.
   - **Suggested fix:** resolve the template from the checkout that runs the command, so the lock pins
     only the hash. Otherwise, document that a second clone on the worker must use a local lock under
     `var/`, and say where the X5 clone must live.
2. **(H) operator_guide.md section 5, "Replay and verification": the commands fail as written for a run
   made by `reference` (and by `run` and `defect-repair`).**
   - `verify-result` and `export-bundle` default their store to `SCENELAB_VAR_DIR/store` (`var/store`,
     which is empty). The run's evidence is in `<out>/store`, which the run also records as
     `artifact_store_root`. The errors ("artifact … is missing" and "evidence is unreadable") never
     mention `--store`.
   - The commands are written as bare `scenelab …`, which is not on PATH. They need
     `uv run --frozen --env-file .env` in front; without the env file the error is "DATABASE_URL is
     required".
   - `reference` already exports and verifies a bundle at `<out>/bundle`, whereas the guide shows
     `artifacts/bundles/<uuid>`.
   - **What I did:** added `--store artifacts/reference-01/store` (and the prefix); then both passed.
   - **Suggested fix:** default `--store` to the run's recorded `artifact_store_root`, or document
     `--store <out>/store` and the prefix. Say that `reference` has already written and verified
     `<out>/bundle`.
3. **(M) operator_guide.md sections 3 and 4: a run driven from the command line cannot be watched as
   documented.**
   - `scenelab reference` prints nothing until it ends, and the run id appears only in that final JSON.
   - Section 4 needs `GET /v1/runs/{run_id}`, a running API and an operator token, and the API has no
     route that lists runs.
   - **What I did:** found the run id and its job states with a read-only SQL query on `runs` and
     `jobs`.
   - **Suggested fix:** print the run id to stderr when the run starts, or give a list route or a
     `scenelab` status command, or document the query.
4. **(M) operator_guide.md section 3, the "Real reference replay" row, says nothing about what the
   command does or what to expect.**
   - **Defaults that are not stated:** condition B; spec `fixtures/scenes/pipe20.json`; seeds
     11, 22 and 33; default out `artifacts/reference-run`.
   - **Outputs that are not described:** `<out>/bundle` (already verified),
     `<out>/reference-summary.json`, `<out>/store` and `<out>/workspaces`, about 1.3 GB in all.
   - **Duration and spend that are not stated:** about 10 minutes (four Unity jobs of about 2 minutes
     each, then about 1.5 minutes of vision critique), and about US$0.02.
   - **No success criterion:** exit 0 only when ACCEPTED and the bundle verifies; expect `ACCEPTED`
     and `v_calibrated=true`.
   - **`--out artifacts/reference-NN` is undefined:** there is no `artifacts/reference-*` directory to
     continue from. I used `reference-01`.
   - **Committing is not covered:** the guide does not say whether to commit the output. The 18
     files of `<out>/bundle` outside `evidence/`, plus `reference-summary.json`, are **not**
     git-ignored, because `.gitignore` covers `**/bundles/` and not `bundle/`. `git add -A` would
     commit them.
   - **The X5 hand-off is not covered:** the guide does not say where the colleague's bundle and notes
     go for X5 (DEC-13 release asset? `human_review_checklist.md` G5?).
   - **Suggested fix:** document all of the above in the row or a short subsection.
5. **(M) operator_guide.md sections 3 and 7: nowhere says where to read what a run actually spent.**
   - The `reference` JSON has no spend field.
   - `bundle/run.json` has top-level `inference_spent_usd: "0E-8"` and `worker_spent_s: "0.0000"`, and
     so does the `runs` row in the database. Yet US$0.023008 was spent, as `agent_invocations`,
     `usage.json` and `result_json.budget_usage` show.
   - `scenelab bundle-summary --dir <bundle>` reports the spend (`model_usage.usd`), but the guide never
     mentions it.
   - **What I did:** read `usage.json` and `result_json.budget_usage`, and ran `bundle-summary`.
   - **Suggested fix:** document `bundle-summary` for spend, and either fill or explain the zero
     counters.
6. **(M) linux_setup.md step 4 (and `scripts/dotnet.sh`): the repo-local .NET SDK has to be installed
   in every clone, and the guide does not say so.**
   - A fresh clone on the provisioned worker has no `.tools/dotnet`. The guide does not say that a new
     clone needs `scripts/setup_linux.sh --no-apt`, and the `--no-apt` option is documented only in the
     script's header.
   - `dotnet.sh` says "see docs/dev_conventions.md", which has no install steps.
   - **What I did:** I did not download the SDK (no installs or downloads in the rehearsal), so the
     Roslyn validator could not be exercised.
   - **Suggested fix:** in step 4, say "on an already provisioned machine, run
     `scripts/setup_linux.sh --no-apt` in each new clone, or set `SCENELAB_TOOLS`". Point the
     `dotnet.sh` message at linux_setup.md step 4.
7. **(M) linux_setup.md step 5 relies on a report that never appears.** It says "a Roslyn validator
   reported as unavailable … means step 4 did not finish", but nothing reports it:
   `tests/workers/test_extensions.py::test_roslyn_validator_runs_or_reports_unavailable` **passes** when
   the SDK is missing, so the summary (1261 passed, 37 skipped) gives no hint. **Suggested fix:** make
   that test skip with a reason when `roslyn == "unavailable"`, or give `scripts/dotnet.sh --version` as
   the check.
8. **(M) operator_guide.md section 2 (services): it does not say which checkout owns the long-running
   SearXNG container.**
   - The running container (compose project `scenelab-searxng`, fixed by `name:`) bind-mounts
     `/home/user/Dev/projects/SceneLab/.claude/worktrees/a3/config/searxng-settings.yml`, a file in an
     agent worktree.
   - Running the documented `docker compose -f compose.searxng.yaml up -d` from another clone recreates
     the container against that clone.
   - Cleaning up the `a3` worktree breaks the container's next restart.
   - **What I did:** left the container untouched.
   - **Suggested fix:** document that the operator's main checkout (or a stable copy of the settings)
     owns the services, and recreate the container from it.
9. **(M) operator_guide.md section 2, the Redis "once" start, uses a variable the shell does not
   have.** `docker run … "$SCENELAB_REDIS_IMAGE"` needs a value that lives only in `.env`. The guide
   forbids pasting secrets but does not say how to load it, so the command would run with an empty
   image name. I did not exercise this, because Redis was running. **Suggested fix:**
   `set -a; . ./.env; set +a` first, or a Compose service for Redis.
10. **(M) operator_guide.md section 2 (SearXNG block): the canary overwrites committed evidence.**
    `scenelab search-canary … --out artifacts/search-canary/linux-r1` writes into a tracked directory
    (`artifacts/search-canary/linux-r1/search-canary.json` is committed). I did not run it; the `curl`
    check alone confirmed the service. **Suggested fix:** use `--out var/linux/search-canary` (or a new
    `rNN`) for a check.
11. **(L) operator_guide.md section 2: the PostgreSQL check proves little.** `systemctl status
    postgresql` shows the umbrella unit as "active (exited)" whether or not the cluster is up. I used
    `pg_lsclusters` and `pg_isready -h 127.0.0.1 -p 5432`. **Suggested fix:** document one of those, or
    `systemctl status postgresql@16-main`.
12. **(L) operator_guide.md sections 2 and 3: the guide does not say whether the API must be running for
    the section 3 commands.** It need not be: the replay ran without it. **Suggested fix:** say so. I
    started the API once to check `/docs` and stopped it.
13. **(L) linux_setup.md step 9 asks for `glxinfo -B`, which is not installed.** The worker has no
    mesa-utils (and no `vulkaninfo`). Unity uses Vulkan, and the lock's GPU identity check already
    proves the device. **Suggested fix:** drop the step or mark it optional, or name a tool that the
    worker has.
14. **(L) operator_guide.md section 7 states job durations that this run did not match.** It gives
    "about 154 to 167 s" for a whole job; this run's jobs took 117 to 122 s. **Suggested fix:**
    re-measure on Linux.
15. **(L) linux_setup.md (intro, steps 1 and 7) is written for an OS the worker does not run.** It
    targets Ubuntu 24.04 and says Ubuntu packages PostgreSQL 16, "the version the worker runs". The
    worker runs **Ubuntu 26.04.1** with PostgreSQL 16 from the **PGDG** repository
    (`16.15-1.pgdg26.04+2`), and 26.04 has no instructions. **Suggested fix:** document the 26.04 path,
    including the PGDG repository for 16.
16. **(L) linux_setup.md step 4 table: the versions are said to be the worker's, but they are not.** It
    gives uv 0.12.23 and Node in `~/.local/opt`. The worker has uv 0.13.0 and Node under
    `~/.local/share/nodejs` (fnm). The n8n row in "Translating the Windows documents" therefore points
    at the wrong PATH (`~/.local/opt/node-v24.21.0-linux-x64/bin`). **Suggested fix:** update the
    versions or say they are the minimum.
17. **(L) linux_setup.md ("What works on Linux" and step 5) is stale and unspecific.**
    - The baseline is 1181 passed and 37 skipped (2026-10-13); today it is 1261 passed with the same 37
      skips.
    - "About 14 minutes" is stated; this run took 16 min 07 s.
    - It says CI is "written, not yet run on GitHub", which contradicts README and CONTRIBUTING (CI
      gates every pull request, DEC-12).
    - "Send any difference to whoever maintains the ledger" names nobody.
    - Step 5 calls CONTRIBUTING's list authoritative, then adds `model-canary --mock`, which is not in
      it.
    - **Suggested fix:** refresh the numbers, name the owner, and align the lists.
18. **(L) docs/README.md ("Operating it" and "Working on it") points to the wrong worker document.** It
    lists `worker_setup.md` (the retired Windows worker) as the worker document, and describes
    linux_setup.md as "the unverified NVIDIA and Unity path". That contradicts README and linux_setup.md
    (Linux has been the worker since DEC-14, and S0 and the reference passed on it). **Suggested fix:**
    list linux_setup.md as the worker setup.
19. **(L) docs/status.md, stage 2 next steps, item 7, is stale.** It says operator_guide.md and
    worker_setup.md "still describe the Windows worker; rewrite them for Linux". The operator guide was
    rewritten on 2026-10-14 (roadmap WS5 item 2), and status.md says it wins over every other document.
    **Suggested fix:** update item 7.
20. **(L) operator_guide.md section 1 and linux_setup.md step 9 give no check that display :2 is up, or
    what a missing display looks like.** The agent's shell defaulted to `DISPLAY=:0` (the GNOME
    session). **Suggested fix:** add `DISPLAY=:2 xdpyinfo >/dev/null && echo ok`.

## 4. Other observations (not documentation gaps)

- The bundle's `locks/runtime.lock.json` records the operator's checkout path (gap 1).
- `bundle-summary` reports `terminal_reason: null`, while `run.json` `result_json.terminal_reason` is
  "three seed replays satisfied H and frozen V".
- Unity Hub and its licensing client were running. The batch editor got its licence without any action.
- `artifacts/reference-01` and `artifacts/bundles/` were left in the clone for inspection; nothing was
  committed or pushed. To free the 1.3 GB plus 392 MB, delete
  `/home/user/x5-rehearsal/SceneLab/artifacts/reference-01` and
  `/home/user/x5-rehearsal/SceneLab/artifacts/bundles` when they are no longer needed.
- No secrets appear in these notes, the logs or the run outputs (checked by value, printing counts
  only).
