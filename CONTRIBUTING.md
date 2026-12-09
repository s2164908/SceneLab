# Contributing

How a change reaches `main` now that several people work on SceneLab. What to work on is in
[`docs/stage3_roadmap.md`](docs/stage3_roadmap.md); the technical rules (style, hashes and line endings, Windows test
support, saved traces, the evidence layout) are in [`docs/dev_conventions.md`](docs/dev_conventions.md).
On a Linux machine, start with [`docs/linux_setup.md`](docs/linux_setup.md): it installs everything from
a fresh system up to the checks below.

## Branches and pull requests

- `main` is the integration branch. It always passes the checks below, and changes reach it only through
  a reviewed pull request. Since 2026-10-13 GitHub enforces this (DEC-12): `main` accepts no direct push,
  from anyone, administrators included, and merges a pull request only when its CI run ("Standing checks
  (Linux)") has passed on a branch that is up to date with `main`. GitHub requires no approval, because
  every agent pushes as the owner's account and GitHub does not let a pull request's author approve it;
  the reviewer records the review on the pull request instead.
- Branch from `main` and name the branch after its workstream: `ws<N>/<topic>`, for example
  `ws2/driver-run-lease`. Keep one coherent change per branch and keep branches short-lived; when `main`
  moves, merge it into your branch.
- Stage 3's plan names its workstreams WS-A to WS-H, so their branches are `ws-a/<topic>` to
  `ws-h/<topic>`; the stage 2 items it carries keep `ws7/<topic>` to `ws14/<topic>`
  ([`docs/stage3_roadmap.md`](docs/stage3_roadmap.md#workstreams)).
- Stage 2 ran four long-lived agent lanes (DEC-11): `agent/a1-ws1-visual-gate`,
  `agent/a2-ws2-run-ownership`, `agent/a3-ws3-ws4-search-eval` and `agent/a4-ws5-ws6-release-infra`,
  each worked in its own worktree. Each reached `main` one reviewed increment at a time: the manager
  opened a pull request from the lane at the increment's exact commit, recorded the review on it and
  merged it with a merge commit once CI passed, and the lane merged `main` back before its next
  increment. All four were merged and deleted at the stage 2 close: `main` is the only branch, stage 3
  starts from it, and every change uses a short-lived `ws<N>/<topic>` branch until the operator sets up
  new lanes.
- **Merge pull requests with a merge commit; never squash or rebase them onto `main`.** The ledger, the
  handoff records and `artifacts/release-v1.json` cite commit ids, and those ids must stay in `main`'s
  history.
- Never force-push a branch someone else may have fetched, and never rewrite `main`.
- `feat/windows-worker-m0-m1`, the stage 1 branch, was merged into `main` on 2026-10-07 and deleted at the
  stage 2 close; its history is in `main`.

## Checks before a pull request

Run from the repository root. None of these needs Unity, a production database or a live model:

```bash
uv sync --frozen
uv run --frozen ruff check src tests scripts migrations
uv run --frozen ruff format --check src tests scripts migrations
uv run --frozen mypy --platform win32 src
uv run --frozen mypy --platform linux src
uv run --frozen mypy --platform darwin src
uv run --frozen scenelab export-schemas --check
uv run --frozen python scripts/make_stage31_tasks.py --check
uv run --frozen python scripts/make_stage31_scene_jobs.py --check
uv run --frozen python scripts/make_stage31_references.py --check
uv run --frozen python scripts/stage31_lock.py --check
uv run --frozen python scripts/write_stage31_model_lock.py --check
uv run --frozen python scripts/write_grammar_snapshot.py --check
uv run --frozen pytest tests/contracts_v3 tests/stage31 tests/verify_v3 tests/memory tests/unity_v3 -q
uv run --frozen python scripts/study_shared_modules.py --check
uv run --frozen scenelab verify-release
uv run --frozen pytest tests -q
```

`.github/workflows/ci.yml` runs these commands on Linux for every pull request, and `main` merges a pull
request only when that run passes (DEC-12). `tests/test_ci_workflow.py` fails when this list and the workflow drift apart, so change both
together.

Read every skip in the pytest output. Each one must state its reason, and a skip never counts as a pass.
The full suite takes about 17 minutes on the Linux worker (and about as long in CI); while you iterate, run
the test files of the area you changed, then the full suite once before asking for review.

**Docs fast path in CI.** A pull request that changes only documents and committed evidence that no code
reads (every file under `docs/` or `artifacts/`, or a Markdown file at the root; not `docs/stage3/assets/`,
which scripts read and hash) runs a shorter version of the same required job: ruff, `export-schemas --check`,
`verify-release` and the targeted tests (docs integrity, determinism, release, the workflow and scope tests,
and every test module that names a changed file or evidence directory), without mypy, Node, .NET or the
full suite. `scripts/ci_scope.py` decides it and prints why (the job summary repeats it); a changed file that
code under `src/` or `scripts/` names, a support module that names one, or anything outside those trees
takes the full suite, and so does any doubt: the skipped steps run unless the scope step said exactly
`docs`. Locally, `uv run --frozen python scripts/ci_scope.py --base origin/main` shows the scope of your
branch.

**Slowest tests.** Every CI pytest run prints its slowest tests (`--durations`), and the job summary lists
them; look there first when the suite gets slower, and keep a new test under two seconds (or mark it
`slow` through `tests/slow_tests.txt`).

For quicker feedback during iteration, `pytest -m "not slow"` selects the fast group. The measured list
in `tests/slow_tests.txt` marks an entire function when any parameter takes at least two seconds; existing
`slow` markers also apply. CI runs the fast group and then `pytest -m "slow"` in the same job, and both
must pass. The full command above still runs every test. Refresh timing data from a full run as described
in [`docs/worker_setup.md`](docs/worker_setup.md#verify-the-checkout-before-resuming).

## What a pull request carries

- **Tests.** A fix comes with a test that fails without it. A feature comes with the tests its task names
  in [`plan.md`](plan.md) section 5.
- **The ledger.** Update the task's row in [`docs/status.md`](docs/status.md): what was verified, what was
  not, and the evidence path. Downgrade a status as readily as you upgrade one. Tick a `plan.md` checkbox
  only when the test or artifact it names exists and was observed passing.
- **Evidence.** Results from real Unity, the GPU or a live model go under `artifacts/<name>/` as small,
  sanitised files (receipts, manifests, logs, JSON summaries), with a line in
  [`artifacts/README.md`](artifacts/README.md). Raw frames, workspaces, stores and bundle evidence stay on
  the worker and are git-ignored. Never rename or move a committed evidence directory; a newer run gets a
  new suffix (`-r2`, `-r3`).
- **No secrets.** Credentials live only in the git-ignored `.env`. Never paste a value into a command
  line, a document, a commit or a pull request.

A pull request that changes project state without a ledger update, or claims more than its evidence shows,
is not ready. A simulated, fake or mock result is never recorded as Unity, GPU or live-provider evidence.

## Generated and pinned files

These files are produced by a command. On a merge conflict, never merge them by hand: resolve everything
else, regenerate them, and commit the result as the last change.

| File | Regenerate with | When |
|---|---|---|
| `artifacts/release-v1.json` | `uv run --frozen python scripts/make_release_manifest.py`, then `uv run --frozen scenelab verify-release` | after any change to a file it pins: `README.md`, `plan.md`, `docs/{status,operator_guide,limitations,benchmark,unity_io_contract}.md`, the locks, the policy, the schemas, the benchmarks or the evidence it cites |
| `config/models.stage31.lock.json` | `uv run --frozen python scripts/write_stage31_model_lock.py --write` | after any change to `prompts/v3/`, `stage31/compile_guide.py` (the compiler prompt embeds the rendered grammar) or the model rows; then re-pin `stage31.lock.json` |
| `config/stage31.lock.json` | `uv run --frozen python scripts/stage31_lock.py --write --replace` (a draft lock only; a frozen RC lock is never replaced) | after the task sets, the V3 template, a lock it pins or the infra policy changes |
| `config/grammar_v1.snapshot.json` | `uv run --frozen python scripts/write_grammar_snapshot.py --write` (refuses to record a narrowing) | after the capability grammar is widened |
| `schemas/v1/` | `uv run --frozen scenelab export-schemas` | after an (additive) change to `src/scenelab/contracts/` |
| `artifacts/handoffs/H1b-contracts-v1-r<N>.json` | `uv run --frozen python scripts/record_handoff.py <next id> --owner <name> --file <each pinned file>` | when a pinned fixture, lock or schema changes; `tests/test_determinism.py` fails until then |
| `n8n/scenelab.workflow.json` | `uv run --frozen python scripts/make_n8n_workflow.py` (`--check` reports staleness) | after changing the generator, which is the workflow's source of truth |
| `config/runtime.lock.json` | `scenelab runtime-lock --graphics-api Vulkan` on the worker ([`docs/linux_setup.md`](docs/linux_setup.md) step 9); the stage 1 Windows lock stays as `config/runtime.windows-stage1.lock.json` | after the Unity template, the editor or the driver changes; then re-run S0 and the reference capture and record new H1a and H2a handoffs |
| traces under `artifacts/{callbacks,isolation,leases,recovery,scheduler}/` | the tests that write them, with `SCENELAB_WRITE_TRACES=1` | only on purpose, reviewed and committed on their own |

## Real runs on the worker

There is one GPU worker with one Unity Personal seat, so real Unity jobs run one at a time.

- Book the worker before a real run and tell the others: the machine runs one Unity editor at a time
  ([`docs/operator_guide.md`](docs/operator_guide.md) sections 3 and 7).
- Give every live run a `--budget-usd` cap, so what it can spend is stated before it starts.
- Record each real run in the ledger and commit its sanitised summary, whether it succeeded or failed.
- A live driver owns its run (X4), so `scenelab watchdog` and `scenelab recover-run` refuse to touch it
  (`STALE_LEASE`); never point the watchdog's cleanup roots at a live run's directories.

## Decisions

Thresholds, the visual gate, calibration amendments, spend, the policy and anything that changes what
counts as a result are the operator's decisions. They are listed in
[`docs/stage3_roadmap.md`](docs/stage3_roadmap.md#decisions-to-make-before-stage-3) and recorded in the
ledger when made. A
model, a critic or the n8n Assistant can draft and diagnose, but none of them can mark a task done.

## Commits

One logical change per commit, `type: summary` (`feat`, `fix`, `test`, `docs`, `chore`), with a body
that says why. Stage files by path, never with a blanket `git add -A`.

## Working with Claude Code sessions

Several sessions have worked on this repository at once, each in a git worktree under `.claude/worktrees/`.

- A session works on its own `ws<N>/<topic>` branch and reaches `main` through a pull request, like anyone
  else; a stage 2 agent session works on its lane instead (DEC-11, above).
- Give each worktree its own environment: run `uv sync --frozen` inside it, then check that
  `uv run --frozen python -c "import scenelab; print(scenelab.__file__)"` prints a path inside the
  worktree. A worktree run with the main checkout's `.venv` imports the main checkout's `src`; there,
  prefix Python, pytest, mypy and `scenelab` calls with `PYTHONPATH=<worktree>/src`, or the tests run the
  wrong code.
- Fetch before landing work, and rebuild `artifacts/release-v1.json` after everything else.
