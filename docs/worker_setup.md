# The Windows GPU worker (stage 1, retired)

> **Retired on 2026-10-12.** The laptop was reinstalled with Ubuntu, and since DEC-14 (2026-10-14) the
> same machine under Linux is the worker: [`linux_setup.md`](linux_setup.md) step 9 sets it up and
> `config/runtime.lock.json` pins it. This page stays as the record of the stage 1 Windows worker, whose
> lock is kept as `config/runtime.windows-stage1.lock.json`.

The one machine that runs real Unity jobs: what is installed on it, where its state lives, how to
re-create the checkout and how to re-run the real Unity gates. Work that needs no real Unity job does not
need this machine (see [Getting started](../README.md#getting-started); on Linux,
[`linux_setup.md`](linux_setup.md)). How to operate runs here is in
[`operator_guide.md`](operator_guide.md), and what has been verified here is in [`status.md`](status.md).

## The machine

The worker is the operator's Lenovo Legion 5 82JU (Ryzen 7 5800H, 16 GB RAM, NVIDIA RTX 3060 Laptop 6 GB,
driver 546.30) running Windows 11, with every toolchain on the external SSD `E:`. Unity Personal is
activated, Unity 6.3 LTS `6000.3.25f1` is installed and DeepSeek V4 Flash is locked for every model role.
The S0 gate passed here on 2026-10-05, the Windows launcher contains every Unity process tree in a Job
Object, and real frames, telemetry and replays flow through the fenced job path.

The previous host was a MacBook Air M4 with 16 GB RAM (no Unity editor, Docker daemon, n8n instance or
live model credential); its results remain valid as macOS evidence.

## Installed tools

The worker is a native **x86_64 Windows 11** machine (Unity 6.3 supports Windows 10/11) with the NVIDIA
proprietary driver; supported environments are listed in the
[Unity 6.3 system requirements](https://docs.unity3d.com/6000.3/Documentation/Manual/system-requirements.html).
Everything below is installed on the external SSD `E:` and was verified on 2026-10-05; the full record
(versions, paths, verification output) is kept outside Git at `E:\SceneLabRuntime\setup-record.md`.

| Tool/service | Needed for | Setup boundary |
|---|---|---|
| Git, OpenSSH, shell | Clone/publish the private repository | Git for Windows is installed; `ssh -T git@github.com` authenticates as `s2164908`. Git identity is `s2164908 <s2164908@users.noreply.github.com>`. |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) and Python **3.12** | Python development and verification | uv 0.12.23 + CPython 3.12.15 on `E:\tools`; `uv sync --frozen` is done (repo `.venv`). |
| Node.js | Full offline n8n JavaScript verification | Node **24.21.0** on `E:\tools\node` (the repo does not pin a version; this is the recorded one). |
| PostgreSQL **16** | Durable API | Portable PostgreSQL **16.15** on `E:\tools\pgsql\16`, cluster `E:\SceneLabRuntime\pgdata`, loopback 5432, databases `scenelab` and `scenelab_test`; start/stop scripts in `E:\SceneLabRuntime\scripts`. Offline tests also use bundled `pgserver`. |
| Redis **7** | Queue/scheduler hints | Redis **7.4.11** was set up as the Docker container `scenelab-redis` (pinned digest in `.env`), but no container is running (see Docker). Hints then degrade to none and lose no state: PostgreSQL stays authoritative and the scheduler rebuilds them. Tests use fakeredis. |
| Docker Engine + Compose plugin | Optional PostgreSQL/Redis deployment, the SearXNG and sandbox containers | Docker Desktop's CLI (29.8.0) is installed, but its Linux engine was **not running** when checked on 2026-10-07 (the `docker-desktop` WSL distro was stopped, no Docker Desktop process), so no container is up. Start Docker Desktop before relying on Redis, `compose.searxng.yaml` or `compose.sandbox.yaml`. Compose supplies only PostgreSQL/Redis and still requires exact image pins. |
| NVIDIA driver, graphics session, Unity Hub + licensed Unity Editor | Real T00/S0 and scene/evidence work | Driver 546.30. Unity Hub 3.22.2 at `E:\Unity\Hub`; Unity **6000.3.25f1** at `E:\Unity\Editor\6000.3.25f1\Editor\Unity.exe` with an activated **Unity Personal** licence (batch-mode verified 2026-10-05). The owned template pins the editor-shipped URP 17.3.0 and Test Framework 1.6.0. |
| Artifact store | Evidence and bundles | DEC-1: `LocalArtifactStore` under `E:\SceneLabRuntime\var\store` (the default `SCENELAB_VAR_DIR\store`); `scenelab run` writes each run's store under its own `<out>\store` instead. The S3 adapter is exercised through moto only, and Compose starts no artifact service. |
| n8n | T15 control plane | n8n **2.41.6** installed in `E:\tools\npm-global`; data in `E:\SceneLabRuntime\n8n`; launcher `E:\SceneLabRuntime\scripts\n8n-start.cmd` (loads `.env`, allows `crypto` in Code nodes and `$env` access). The SceneLab workflow (`cbb4f33c84765250`) is imported and active (2026-10-06); n8n is started on demand and was not running when checked on 2026-10-07. |
| .NET SDK / Roslyn toolchain | T10 extension validation | .NET SDK **8.0.425** in the repo-local `.tools\dotnet`; `scripts/dotnet.cmd` wraps it on Windows and `tools/ExtensionValidator` (the Roslyn allowlist) is verified end to end. Generated extensions stay disabled until the T10 containment probes pass. |
| Model provider: Claude Haiku 5.5 (DEC-43, 2026-10-21) | All live text/vision model calls | `claude-haiku-5-5` through Anthropic's API; key in the git-ignored `.env` as `ANTHROPIC_API_KEY`; rates (both prompt-length tiers) locked in `config/models.v2.lock.json` and `config/models.stage3.lock.json`; all live spend within US$100 per calendar month (`SCENELAB_MONTHLY_BUDGET_USD`). Until 2026-10-21: DeepSeek V4 Flash (`deepseek-flash`, `DEEPSEEK_API_KEY`), whose lock `config/models.lock.json` the held-out pilot pins. |

FastAPI, SQLAlchemy, Alembic, psycopg, OpenEXR, pytest, Ruff, mypy and other Python dependencies are in
`uv.lock`; do not install them individually. CUDA, cuDNN and PyTorch are not current project
requirements. POSIX runtime process-group supervision is implemented (exercised on macOS and in a Linux
container), and Windows editor launches run inside the Job Object supervisor
(`src/scenelab/workers/windows_job.py`); any other platform fails closed.

## The checkout and storage

The working checkout is `E:\DEV\SceneLab_Prototype` (remote
`git@github.com:s2164908/SceneLab_Prototype.git`, authenticated through the machine owner's SSH identity).
Stage 1 was developed on `feat/windows-worker-m0-m1`, which was merged into `main` on 2026-10-07; keep
the checkout on `main` and do new work on branches from it ([`../CONTRIBUTING.md`](../CONTRIBUTING.md)).
To re-create the environment from scratch:

```powershell
git clone git@github.com:s2164908/SceneLab_Prototype.git E:\DEV\SceneLab_Prototype
cd E:\DEV\SceneLab_Prototype
git rev-parse HEAD
uv python install 3.12
uv sync --frozen
node --version
uv run --frozen scenelab --help
```

Do not copy macOS `.venv`, `.tools`, Python caches or Unity `Library`/`Temp`/`Logs`/`UserSettings`;
regenerate platform dependencies. The lock includes embedded PostgreSQL for Windows x86_64 (`pgserver`);
the tests were re-run on this host and passed.

Record absolute paths for checkout, immutable Unity template, disposable workspaces, evidence store,
caches and temporary files. Allow space for Unity installation/import caches and a separate project copy
per smoke/job. The plan defines no minimum RAM/VRAM/disk capacity; record actual capacity and monitor free
space. Raw evidence is retained for 14 days and accepted bundles until explicit operator deletion. The
explicitly started `scenelab watchdog` applies that retention to the store it is given: its default is
`SCENELAB_VAR_DIR\store`, but `scenelab run` writes to `<out>\store`, so pass `--store <out>\store` for
those runs or retention deletes nothing ([`operator_guide.md`](operator_guide.md) section 5; ledger T17
item 7). Production cleanup has not been exercised.

`SCENELAB_VAR_DIR` relocates mutable state (default `<checkout>/var`); `SCENELAB_HOME` overrides
repository discovery. On this machine the mutable state, uv cache and runtime scripts live outside the
checkout:

```powershell
$env:SCENELAB_VAR_DIR = 'E:\SceneLabRuntime\var'
$env:UV_CACHE_DIR     = 'E:\SceneLabRuntime\uv-cache'
$env:UV_PYTHON_INSTALL_DIR = 'E:\tools\python'
# or, in a fresh shell:  . E:\SceneLabRuntime\scripts\scenelab-env.ps1
```

Git transfers code, plans, configuration templates and sanitized text/JSON evidence. It does **not**
transfer `.env`, licence files, ignored runtime state, database volumes, EXR evidence, artifact `store/` or
`workspaces/`. Before retiring source storage, inventory unique ignored data and copy needed evidence
separately; use a consistent PostgreSQL dump/restore if moving an actual durable database. Embedded test
databases/API samples are disposable test state. Provision secrets through a secure channel or secret
manager, never Markdown or Git.

## Verify the checkout before resuming

Run the checks listed in [`../CONTRIBUTING.md`](../CONTRIBUTING.md) from the repository root, plus the
gateway's offline canary; none of them makes a live model call or needs Unity or a production database:

```powershell
uv run --frozen scenelab model-canary --mock --out var/migration/model-canary
```

Inspect pytest for unexpected skips, especially missing Node. Database tests start bundled PostgreSQL in a
platform temporary directory and create/drop a fresh schema per test; they never use `DATABASE_URL`. If
bundled PostgreSQL cannot run, set `TEST_DATABASE_URL` to a **dedicated disposable** database with schema
create/drop permission, separate from the API database (see [`operator_guide.md`](operator_guide.md)
section 9). The latest recorded result is under "Commands that work today" in [`status.md`](status.md).
Save actual Windows results as new evidence; historical macOS results do not certify this machine.

For fast feedback while editing, select the measured fast group. Run the complementary slow group too
before relying on the split as a full result; the unfiltered command in `CONTRIBUTING.md` remains the
handoff check. CI runs both groups in one required job, even if the fast group fails.

```powershell
uv run --frozen pytest tests -q -m "not slow"
uv run --frozen pytest tests -q -m "slow"
```

Refresh `tests/slow_tests.txt` from a complete run when timing materially changes. The script marks all
parameters of a function if any non-skipped case takes at least two seconds; it never removes tests or
changes existing `slow` annotations. Timing measured on Windows predicts Windows feedback time only.

```powershell
uv run --frozen pytest tests -q --junitxml=var/pytest-timings.xml
uv run --frozen python scripts/list_slow_tests.py var/pytest-timings.xml
```

## Real Unity gates: S0 and the reference capture

S0 passed on this machine (2026-10-05). The owned URP template in `UnityProject/` is baked from the
editor-shipped pins (URP 17.3.0, Test Framework 1.6.0) and is byte-stable under copy, and
`config/runtime.lock.json` was generated by a real probe and passes `verify_runtime`. GPU launches omit
`-nographics`. Check `nvidia-smi` and a graphics session, load the machine environment
(`. E:\SceneLabRuntime\scripts\scenelab-env.ps1`), then:

```powershell
# pin editor, GPU and template (writes the lock and a probe report); add --force to replace a lock
uv run --frozen scenelab runtime-lock --template UnityProject --editor "E:\Unity\Editor\6000.3.25f1\Editor\Unity.exe" --out config\runtime.lock.json --report artifacts\runtime-lock\probe.json
uv run --frozen python scripts\verify_runtime.py --lock config\runtime.lock.json
# S0: one EditMode test, one PlayMode test, a nonblack 1280x720 PNG and a finite float EXR
uv run --frozen python scripts\unity_smoke.py --lock config\runtime.lock.json --out E:\SceneLabRuntime\var\s0-smoke-001
# build the reference scene and run its named EditMode and PlayMode suites
uv run --frozen scenelab unity-tests --runtime-lock config\runtime.lock.json --out E:\SceneLabRuntime\var\reference-build-001
# execute the fixture, capture nine frame triplets and telemetry, then verify them independently
uv run --frozen scenelab execute-fixture --out E:\SceneLabRuntime\var\execution-001
uv run --frozen scenelab verify-evidence --dir E:\SceneLabRuntime\var\execution-001
```

Each gate passes only on executed, passing named tests, nonempty logs, verified frames and telemetry, the
GPU identity from the lock and unchanged pins; an exit code, a skip or a filename alone never counts.
Output directories must be empty or new. Raw EXR frames are git-ignored; the sanitized receipts,
manifests and metrics that back the ledger are committed under `artifacts/` and listed in
[`status.md`](status.md). A skip is never a pass for a gate.
