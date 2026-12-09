# Development conventions

The technical rules for changing the code. How a change reaches `main` (branches, pull requests, the checks
to run, generated files) is in [`../CONTRIBUTING.md`](../CONTRIBUTING.md).

* Python 3.12, `uv`. `uv sync --frozen`, then `uv run ...`. Do not edit `pyproject.toml`/`uv.lock` without
  recording why (new dependencies are an explicit decision).
* Style: `uv run ruff format src tests scripts` and `uv run ruff check src tests scripts` must pass.
* Contracts (`src/scenelab/contracts`) are frozen v1. Changes must be additive; re-run
  `uv run scenelab export-schemas` and `uv run pytest tests/contracts`.
* Every claim of a gate passing must be backed by a test or an artifact. Simulated executor output is
  labelled `hardware_profile.simulated=true` and is never "real Unity evidence".
* Commands are registered by adding a module under `src/scenelab/commands/` (see `commands/contracts.py`).
* .NET: use `scripts/dotnet.sh` on POSIX or `scripts/dotnet.cmd` on Windows (repo-local SDK, caches under
  `.tools/`, works from git worktrees). C# checks that do not involve Unity itself prove syntax/type
  consistency only.
* The worker is the RTX 3060 laptop under Ubuntu since 2026-10-14 (DEC-14; [`linux_setup.md`](linux_setup.md)),
  with Unity 6000.3.25f1 on Vulkan and an activated Personal licence. The S0 gate and the reference capture
  have passed there, as they did on the stage 1 Windows worker; `docs/status.md` records exactly which gates are verified,
  written-only or blocked, and wins over any other document. The earlier macOS host had no editor or GPU.
* Tests that need PostgreSQL use the disposable embedded server fixture or `TEST_DATABASE_URL`; they
  never touch a configured production database.
  The fixture starts one throw-away cluster per run under `/tmp/scenelab-pg-*` (on the worker `/tmp` is a
  7.5 GB tmpfs shared by every session; set `SCENELAB_TEST_PG_BASE` to a disk directory such as `var/test-pg`
  to keep the clusters off it). Each carries `owner.json`, and a run clears the stale ones first (older than
  30 minutes with no live owner: `tests/pg_cluster_reaper.py`; a cluster whose run is alive is never touched),
  stops its own on any normal exit, `atexit` or SIGTERM. A run killed by SIGKILL still leaves its postmaster
  behind until the next run reaps it. Run one full suite at a time on the worker.
* Line endings: `.gitattributes` forces LF for text and marks images/EXR binary, because the Unity template
  hash, the fixture hashes and the schema set are computed from file bytes. Code that writes a file feeding
  a pinned hash must pass `newline="\n"` to `Path.write_text` (it emits CRLF on Windows) or write bytes.
  `tests/test_determinism.py` fails on CRLF in a hash-feeding file and on a handoff that no longer matches
  the files it pins (re-record with `scripts/record_handoff.py`).
* Windows launcher tests use `tests/workers/support.py`: the fake editor is a `.cmd`/Python polyglot in a
  directory with spaces and metacharacters, `pid_alive` replaces `os.kill(pid, 0)` (which *terminates* the
  process on Windows), and symlink tests carry `needs_symlinks` (skipped with the reason when Developer Mode
  is off) next to junction twins that need no privilege. A test that creates an NTFS junction must remove it
  before teardown (the autouse fixture in `tests/workers/conftest.py` does): a dangling junction defeats
  `shutil.rmtree` and every standard delete API.
* Type-check every platform view that the code branches on: `uv run mypy src`, `uv run mypy --platform linux
  src` and `uv run mypy --platform darwin src`. Platform-specific code sits behind `sys.platform` guards that
  mypy understands (see `workers/runtime.py` and `workers/windows_job.py`).
* Saved traces: tests that save a trace for the plan (`artifacts/callbacks`, `isolation`, `leases`,
  `recovery`, `scheduler`) write it to the test's scratch directory through `tests/trace_support.py`, so a
  routine test run never rewrites committed evidence with fresh random ids. Refresh the committed copies on
  purpose with `SCENELAB_WRITE_TRACES=1`, review the diff and commit it as its own change.
* Evidence layout: committed `artifacts/<name>/` directories hold sanitised receipts, manifests, logs and
  small JSON summaries; raw frames (EXR), job workspaces, artifact stores and the evidence inside exported
  bundles stay on the worker and are git-ignored (`.gitignore`). `artifacts/README.md` lists every directory,
  what produced it and whether it is current or superseded. Never rename a committed evidence directory: the
  handoff records pin files by path and hash.
* Documents: `docs/README.md` is the index. `tests/test_docs_integrity.py` guards `plan.md`, `README.md` and
  `docs/*.md` against silent character loss (a writer once stripped every hyphen). A statement about project
  state belongs in `docs/status.md`; other documents link to it instead of repeating numbers.
* Release manifest: `artifacts/release-v1.json` pins the hashes of `README.md`, `plan.md` and
  `docs/{status,operator_guide,limitations,benchmark,unity_io_contract}.md`, and its `source_revision`
  is `HEAD` when it was built. After editing any of those documents, commit the edit, then run
  `uv run --frozen python scripts/make_release_manifest.py` and `uv run --frozen scenelab verify-release`
  (exit 0 means `ok`), and commit the regenerated manifest as its own last change. It was found stale
  on 2026-10-07 (three of 32 checks failing) because later document edits skipped this step.
* Commits: one logical change each, `type: summary` (`feat`, `fix`, `test`, `docs`, `chore`) with a body that
  says why. Stage files by path, never with a blanket `git add -A`.
