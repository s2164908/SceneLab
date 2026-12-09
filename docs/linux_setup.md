# Linux development setup

How an engineer on Linux goes from a freshly installed machine to a working checkout that passes the
standing checks, and, optionally, to the NVIDIA driver and the Unity editor. It assumes nothing is
installed yet. The commands are written for **Ubuntu 24.04 LTS on x86_64**, the OS the CI workflow
targets and one the Unity 6.3 editor supports, on the same hardware class as the worker (an NVIDIA RTX 3060 Laptop
GPU, see [`worker_setup.md`](worker_setup.md)). The worker itself runs **Ubuntu 26.04.1 LTS**; steps 1, 4
and 7 say where it differs. Another distribution works if it provides the same tools; translate the
`apt` commands.

On the worker, where everything is already installed, a new clone needs only steps 3, 4 (with
`--no-apt`), 5 and 6.

How a change reaches `main` is in [`../CONTRIBUTING.md`](../CONTRIBUTING.md), and what is verified is in
[`status.md`](status.md). Both apply on Linux exactly as on Windows.

## What works on Linux

| Work | On Linux |
|---|---|
| The backend, agents, evaluation code and documents; the checks in `CONTRIBUTING.md`, including the full offline pytest suite | Supported: the code has POSIX paths for everything offline, and `.github/workflows/ci.yml` runs these checks on `ubuntu-24.04` for every pull request (DEC-12). Steps 1 to 5 |
| The n8n Code-node tests and the Roslyn extension validator test | Supported once Node and the repo-local .NET SDK are installed (the setup script does both) |
| The offline pipeline against the simulated executor (`scenelab defect-repair`, `run`, `reference`, `benchmark`) and the API | Needs a local PostgreSQL 16 (step 7). Its output is marked `simulated=true` and is never evidence |
| Real Unity jobs | **The worker since DEC-14 (2026-10-14).** This laptop under Ubuntu runs Unity on Vulkan inside a POSIX process group; `config/runtime.lock.json` pins it, and S0, the reference build and the reference capture passed on it (ledger rows T00, T03 and T04). Step 9 sets it up, or a local lock on another machine |

The first full offline run on Linux (roadmap WS6 item 3) is recorded in the ledger's "Local test
infrastructure" section: on 2026-10-13, Ubuntu 26.04.1 x86_64, after two portability fixes, 1181 passed
and 37 skipped. On 2026-10-14 a fresh clone of `main` on the worker gave 1261 passed and the same 37
skips in 16 minutes; the pass count grows as tests are added, the skips should not. Send any other
difference (a new skip, a failure) to the operator, the repository's owner `s2164908`.

## 1. The operating system

Install Ubuntu 24.04 LTS (desktop) on x86_64 and work as a normal user with `sudo` rights, never as
root. ARM machines are not supported: `pgserver`, the embedded PostgreSQL behind the database tests,
has no Linux arm64 wheel. Ubuntu 26.04 LTS, the worker's OS, works the same way except for PostgreSQL
(step 7).

If you dual-boot the worker laptop itself, keep the Linux checkout on the Linux (ext4) filesystem, not
on the Windows drive, and never copy `.venv`, `.tools`, `var/` or `UnityProject/Library` from Windows:
they are platform-specific and are regenerated below.

## 2. Git and SSH access to GitHub

```bash
sudo apt update
sudo apt install -y git openssh-client curl
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
ssh-keygen -t ed25519 -C "you@example.com"
cat ~/.ssh/id_ed25519.pub
```

Add the printed public key to your GitHub account (Settings, then "SSH and GPG keys"). The repository
is private: ask its owner (`s2164908`) to add your GitHub account as a collaborator. Then check:

```bash
ssh -T git@github.com     # "Hi <you>! You've successfully authenticated ..."
```

Leave `core.autocrlf` unset (the Linux default). `.gitattributes` keeps text files LF on every host,
because the template, fixture and schema hashes are computed from file bytes; the `.cmd` scripts are
CRLF on purpose.

## 3. Clone

Clone with full history: `scenelab verify-release` resolves the release manifest's `source_revision`
with `git cat-file`, so a shallow clone fails that check.

```bash
mkdir -p ~/dev
git clone git@github.com:s2164908/SceneLab_Prototype.git ~/dev/SceneLab_Prototype
cd ~/dev/SceneLab_Prototype
git log --oneline -1
```

## 4. Install the toolchain

[`../scripts/setup_linux.sh`](../scripts/setup_linux.sh) installs everything the offline work needs at
the versions CI pins, then builds the project environment. It asks for `sudo` only for `apt` and is
safe to re-run.

```bash
scripts/setup_linux.sh
```

| It installs | Version | Where | For |
|---|---|---|---|
| `git`, `curl`, `ca-certificates`, `xz-utils`, `libicu-dev` | Ubuntu's | system (`apt`) | downloads; the .NET SDK needs ICU |
| [uv](https://docs.astral.sh/uv/) | 0.12.23 (CI's pin) | `~/.local/bin` | Python, the environment and every command |
| CPython (uv-managed) | 3.12 (`.python-version`) | uv's Python directory | the project; the distribution's Python is never used |
| Node.js | 24.21.0 | `~/.local/opt`, linked into `~/.local/bin` | the n8n Code-node tests (`tests/n8n/`) |
| .NET SDK | 8.0.425 | `.tools/dotnet` in the checkout (git-ignored) | `scripts/dotnet.sh` and the Roslyn validator |
| the project environment | `uv.lock` | `.venv` in the checkout | `uv sync --frozen`, then a build of `tools/ExtensionValidator` |

The worker runs newer or differently placed tools than the table, and that is fine: uv 0.13.0, and
Node 24.21.0 under `~/.local/share/nodejs` (linked into `~/.local/bin`). The script warns about a
different uv and keeps an existing Node 24.

**Every new clone needs its own .NET SDK**, because it lives in the clone's git-ignored `.tools/`. On a
machine whose tools are installed (the worker), run the script without its `apt` step in each new
clone; it installs only the SDK and builds the validator:

```bash
scripts/setup_linux.sh --no-apt
scripts/dotnet.sh --version        # 8.0.425
```

Instead, `SCENELAB_TOOLS` can name a directory that already holds `dotnet/`, and a git worktree uses
its main checkout's `.tools/`.

If a new terminal cannot find `uv` or `node`, log out and back in: Ubuntu puts `~/.local/bin` on
`PATH` at login once the directory exists.

To do the same by hand (for example on another distribution), run the equivalent of:

```bash
curl -LsSf https://astral.sh/uv/0.12.23/install.sh | sh
uv python install 3.12
# Node 24: unpack https://nodejs.org/dist/v24.21.0/node-v24.21.0-linux-x64.tar.xz and put its bin/ on PATH
curl -fsSL https://dot.net/v1/dotnet-install.sh -o /tmp/dotnet-install.sh
bash /tmp/dotnet-install.sh --version 8.0.425 --install-dir .tools/dotnet --no-path
UV_PYTHON_PREFERENCE=only-managed uv sync --frozen
scripts/dotnet.sh build tools/ExtensionValidator --nologo
```

## 5. Verify the checkout

Run the standing checks from the repository root. None of them needs Unity, a database server or a
model key. The list in [`../CONTRIBUTING.md`](../CONTRIBUTING.md#checks-before-a-pull-request) is the
authoritative one; at the time of writing it is:

```bash
uv sync --frozen
uv run --frozen ruff check src tests scripts migrations
uv run --frozen ruff format --check src tests scripts migrations
uv run --frozen mypy --platform win32 src
uv run --frozen mypy --platform linux src
uv run --frozen mypy --platform darwin src
uv run --frozen scenelab export-schemas --check
uv run --frozen scenelab verify-release
uv run --frozen pytest tests -q
```

On a new machine, also run the offline model canary once; it is not one of the pull-request checks:

```bash
uv run --frozen scenelab model-canary --mock --out var/linux/model-canary      # status: mock_only
```

The database tests start a bundled PostgreSQL in a temporary directory and drop it afterwards; they
never read `DATABASE_URL`. While iterating, `uv run --frozen pytest tests -q -m "not slow"` runs the
fast group; run the full suite once before asking for review (it takes about 16 minutes on the worker).

Read every skip in the pytest summary: each states its reason, and a skip never counts as a pass. On
Linux, expect skips for the Windows-only tests (Job Objects, NTFS junctions, Win32 process queries),
the two-worker isolation case and the live-model calibration. A skip saying `node is not installed`, or
`the Roslyn validator is unavailable`, means step 4 did not finish in this clone: run
`scripts/setup_linux.sh --no-apt` (step 4).

## 6. Local configuration (`.env`)

Only the API, migrations, the offline pipeline commands and live model calls read `.env`; the checks
in step 5 do not.

```bash
cp .env.example .env
chmod 600 .env
```

Edit `.env` in an editor: set a local database password and replace each token with its own random
value of at least 16 characters (`openssl rand -hex 24` prints one). The project's model credential
(`ANTHROPIC_API_KEY`, DEC-43) comes from the operator through a secure channel. Never paste a secret into a
command line, a document, a commit or a pull request, and never commit `.env`.

## 7. Optional: PostgreSQL 16 for the offline pipeline and the API

The worker runs PostgreSQL 16. Ubuntu 24.04 packages it (`postgresql`); on another release, including
the worker's Ubuntu 26.04, install `postgresql-16` from the
[PostgreSQL apt repository](https://www.postgresql.org/download/linux/ubuntu/) (PGDG), as the worker
did (`16.15-1.pgdg26.04+2`).

```bash
sudo apt install -y postgresql          # Ubuntu 24.04; elsewhere: postgresql-16 from PGDG
sudo -u postgres createuser --pwprompt scenelab      # enter the password you put in .env
sudo -u postgres createdb --owner scenelab scenelab
pg_isready -h 127.0.0.1 -p 5432         # accepting connections
```

`DATABASE_URL` in `.env` is then
`postgresql+psycopg://scenelab:<that password>@127.0.0.1:5432/scenelab`. Apply the migrations and
start the API as [`operator_guide.md`](operator_guide.md) sections 2 and 9 describe:

```bash
uv run --frozen --env-file .env alembic upgrade head
uv run --frozen --env-file .env uvicorn scenelab.main:app --host 127.0.0.1 --port 8000
```

The service starts with the machine; `sudo systemctl stop postgresql` and `start` control it, and
`pg_isready` (not `systemctl status postgresql`, which reads "active (exited)" either way) tells whether
the cluster is up. Tests
never use this database. To run them against a server instead of the bundled one, create a separate
disposable database and set `TEST_DATABASE_URL` (operator guide section 9).

## 8. Optional: Docker for Redis, SearXNG and the n8n sandbox

Nothing in the checks needs Docker. Redis only carries scheduler hints (PostgreSQL stays
authoritative), SearXNG is the search agent's discovery transport (DEC-18) and also serves the n8n
Assistant with the n8n sandbox; it needs `SCENELAB_SEARXNG_IMAGE` and `SCENELAB_SEARXNG_URL` in `.env`. To use them, install Docker
Engine from [Docker's Ubuntu instructions](https://docs.docker.com/engine/install/ubuntu/), add yourself
to the `docker` group, and follow [`operator_guide.md`](operator_guide.md) section 2: the Compose files
refuse to start until `.env` names exact, approved image tags or digests.

## 9. Optional: the NVIDIA driver and Unity

Read this whole step before starting. Since DEC-14 the single GPU worker is this laptop under Ubuntu;
the plan's stage 1 worker ran Windows.

**The driver.** Install the recommended proprietary NVIDIA driver and reboot. With Secure Boot on, the
installer asks for a password and the next boot asks you to enrol the key (MOK); do it, or the driver
does not load.

```bash
sudo ubuntu-drivers install
sudo reboot
nvidia-smi                     # must list the NVIDIA GeForce RTX 3060 Laptop GPU
```

The laptop has hybrid graphics (the Ryzen's integrated GPU plus the RTX 3060). Make the NVIDIA GPU
render the desktop, either with the firmware's discrete-GPU mode where it has one or with
`sudo prime-select nvidia` and a reboot. Optionally, `glxinfo -B` (package `mesa-utils`, which the
worker does not have) shows the OpenGL renderer; the check that counts is the runtime lock's GPU identity
check below, which a capture on any other device fails.

**The desktop session.** Unity's Linux editor requires an X11 session (check the
[Unity 6.3 system requirements](https://docs.unity3d.com/6000.3/Documentation/Manual/system-requirements.html)):
on the login screen pick "Ubuntu on Xorg" from the gear menu. GPU launches omit `-nographics`, so run
the Unity commands below from a terminal inside an X11 desktop session, not from an SSH shell without
a display. The worker's 2026-10-14 runs were launched from its TigerVNC X11 desktop (display `:2`), and
Vulkan still rendered on the RTX 3060 there. A shell opened some other way may default to `DISPLAY=:0` or
to none; check the display a command will use:

```bash
DISPLAY=:2 XAUTHORITY="$HOME/.Xauthority" xdpyinfo >/dev/null && echo "display :2 ok"
```

The `:2` server has access control on and keeps its cookie in `~/.Xauthority`. A terminal in the GNOME session, and
every user unit (they inherit the user manager's environment), carries `XAUTHORITY=/run/user/<uid>/.mutter-Xwaylandauth.*`
instead, the cookie of GNOME's own Xwayland: `:2` then answers `Invalid MIT-MAGIC-COOKIE-1 key`. So set `XAUTHORITY` with
`DISPLAY` whenever a command or a `systemd-run --user` unit must reach `:2` (the repository's units and `scenelab daemon`
do it themselves).

**Unity Hub and the editor.** Install the Hub from Unity's apt repository
([Unity's instructions](https://docs.unity3d.com/hub/manual/InstallHub.html), if the key or address
below has changed):

```bash
curl -fsSL https://hub.unity3d.com/linux/keys/public | gpg --dearmor | sudo tee /usr/share/keyrings/Unity_Technologies_ApS.gpg >/dev/null
echo "deb [signed-by=/usr/share/keyrings/Unity_Technologies_ApS.gpg] https://hub.unity3d.com/linux/repos/deb stable main" | sudo tee /etc/apt/sources.list.d/unityhub.list
sudo apt update
sudo apt install -y unityhub
```

Open Unity Hub, sign in with your own Unity ID and activate a licence (Preferences, then Licenses).
Install exactly the editor the template pins, **6000.3.25f1**, from the
[Unity download archive](https://unity.com/releases/editor/archive) through the Hub; no extra modules
are needed. The Hub puts it at `~/Unity/Hub/Editor/6000.3.25f1/Editor/Unity`.

**The worker's runtime lock.** Since DEC-14 (2026-10-14) this laptop under Ubuntu is the worker, and
`config/runtime.lock.json` pins it: Unity 6000.3.25f1 from the Hub on Vulkan, the NVIDIA driver and the
template. The stage 1 Windows lock is kept byte for byte as `config/runtime.windows-stage1.lock.json`.
On the worker every Unity command reads the committed lock by default. The lock records the template's
hash and the path of the checkout that generated it; a launch uses its own checkout's `UnityProject`
whenever that hashes to the pinned value, so any clone on the worker with an unchanged template works
with the committed lock and never reads another checkout:

```bash
uv run --frozen python scripts/verify_runtime.py --lock config/runtime.lock.json     # valid: true
# S0: one EditMode test, one PlayMode test, a nonblack 1280x720 PNG and a finite float EXR
uv run --frozen python scripts/unity_smoke.py --lock config/runtime.lock.json --out var/linux/s0-smoke-001
```

**Why Vulkan.** On the editor's default OpenGL Core device Unity names the GPU by its GL renderer string
(`NVIDIA GeForce RTX 3060 Laptop GPU/PCIe/SSE2`), which never equals nvidia-smi's adapter name, so
`runtime-lock` refuses to pin it. On Vulkan it reports the exact name. `--graphics-api Vulkan` pins the
device in the lock (`graphics_api`), every launch then passes `-force-vulkan`, and a capture on any
other device fails the GPU identity check.

**Another Linux machine.** Elsewhere the committed lock refuses to launch (its editor hash, driver or
paths differ). Generate a lock for your machine under the git-ignored `var/` with the same device pin
and pass it to every command explicitly. Always give `--out` under `var/` too: `unity-tests` and
`execute-fixture` otherwise write into committed evidence directories.

```bash
uv run --frozen scenelab runtime-lock --template UnityProject --editor ~/Unity/Hub/Editor/6000.3.25f1/Editor/Unity --graphics-api Vulkan --out var/linux/runtime.lock.json --report var/linux/runtime-probe.json
uv run --frozen python scripts/verify_runtime.py --lock var/linux/runtime.lock.json
uv run --frozen python scripts/unity_smoke.py --lock var/linux/runtime.lock.json --out var/linux/s0-smoke-001
uv run --frozen scenelab unity-tests --runtime-lock var/linux/runtime.lock.json --out var/linux/reference-build-001
uv run --frozen scenelab execute-fixture --runtime-lock var/linux/runtime.lock.json --out var/linux/execution-001
uv run --frozen scenelab verify-evidence --runtime-lock var/linux/runtime.lock.json --dir var/linux/execution-001
```

The rules:

- Regenerate `config/runtime.lock.json` only on the worker, after the editor, the driver or the template
  changes; then re-run S0 and the reference capture and record new H1a and H2a handoffs
  ([`../CONTRIBUTING.md`](../CONTRIBUTING.md#generated-and-pinned-files)).
- Editor output from any Linux machine other than the worker is exploratory: do not record it in the
  ledger or under `artifacts/` as Unity or GPU evidence.
- `normalise_nvidia_driver` in `src/scenelab/workers/gpu.py` keeps a Linux driver version such as
  `580.95.05` as nvidia-smi reports it (fixed 2026-10-13; it used to be recorded as `95.05`).
- The worker does not sample per-stage peak memory or VRAM on Linux yet; `timing.json` records them as
  unavailable.

## Translating the Windows documents

The stage 1 records ([`worker_setup.md`](worker_setup.md) and the command records of the stage 1 ledger) were
written on the Windows worker; the operator guide has been rewritten for Linux. Reading the stage 1 records on Linux:

| Windows documents say | On Linux |
|---|---|
| PowerShell, `scripts\x.py`, `config\runtime.lock.json` | bash, forward slashes: `scripts/x.py`, `config/runtime.lock.json` |
| `. E:\SceneLabRuntime\scripts\scenelab-env.ps1` | nothing to load: uv and Node are on `PATH`, and mutable state defaults to `var/` in the checkout (set `SCENELAB_VAR_DIR` to move it) |
| `scripts\dotnet.cmd` | `scripts/dotnet.sh` |
| `E:\SceneLabRuntime\scripts\pg-start.cmd`, `pg-stop.cmd` | `sudo systemctl start postgresql`, `sudo systemctl stop postgresql` |
| `E:\Unity\Editor\6000.3.25f1\Editor\Unity.exe` | `~/Unity/Hub/Editor/6000.3.25f1/Editor/Unity` |
| Developer Mode for the symlink tests | not needed: symlinks need no privilege on Linux, so those tests run |
| `n8n-start.cmd` | `docker compose -f compose.n8n.yaml up -d`, with `SCENELAB_N8N_IMAGE` in `.env` (n8n 2.41.6 in Docker, data in `~/.n8n`; [`protocol.md`](protocol.md) "n8n prerequisites"). A native n8n also works: `npm install -g n8n@2.41.6` (the worker's version; it lands in the `bin/` of the Node that is first on `PATH`: `~/.local/opt/node-v24.21.0-linux-x64/bin` with the script's Node, `~/.local/share/nodejs/node-v24.21.0-linux-x64/bin` on the worker, so add that to `PATH`), then start `n8n` with `.env` loaded; the workflow is described in [`protocol.md`](protocol.md) |

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `uv: command not found` after the script | `~/.local/bin` is not on `PATH` yet: log out and back in, or `export PATH="$HOME/.local/bin:$PATH"` |
| `verify-release` fails resolving the `source_revision` | the clone is shallow: `git fetch --unshallow` |
| `repo-local .NET SDK not found` | `.tools/dotnet` is missing (for example in a new clone): run `scripts/setup_linux.sh --no-apt` (step 4), or set `SCENELAB_TOOLS` to a directory holding `dotnet/` |
| Database tests fail to start PostgreSQL | point `TEST_DATABASE_URL` at a dedicated disposable database (step 7) and report the `pgserver` error |
| A Unity launch from a unit fails at once with `Invalid MIT-MAGIC-COOKIE-1 key` or `Error opening default X display` | after a login-session change (a reboot and a GNOME login) the user manager's environment carries another session's `XAUTHORITY` (`/run/user/<uid>/.mutter-Xwaylandauth.*`) and every unit inherits it, but the `:2` server uses `~/.Xauthority`: set `XAUTHORITY=$HOME/.Xauthority` with `DISPLAY=:2` in the unit or the `systemd-run --user --setenv=` line (`systemctl --user show-environment` shows what units inherit; the repository's units and `scenelab daemon` do it themselves) |
| Database tests fail with `Disk quota exceeded` | `/tmp` (a small tmpfs) is full of leftover `/tmp/scenelab-pg-*` clusters or `/tmp/pytest-of-*` directories from killed runs: the next run reaps stale clusters itself (`tests/pg_cluster_reaper.py`); to use a disk directory instead, set `SCENELAB_TEST_PG_BASE` (and `--basetemp`) |
| `uv sync` tries to compile a package | you are not on x86_64 or not on CPython 3.12; check `uname -m` and `uv run --frozen python --version` |
| A Unity command reports a `host_os` mismatch | it read a lock for another host, such as `config/runtime.windows-stage1.lock.json` or a lock generated elsewhere: pass `--runtime-lock config/runtime.lock.json` (or `--lock` for the scripts), the committed Linux worker lock |
