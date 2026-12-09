# SceneLab

> **One repository for the whole SceneLab project, as published in December 2026, after the project concluded.**
> It combines the three repositories the project used:
>
> | Path | Contents |
> |---|---|
> | `/` (this level) | The SceneLab prototype and Unity runtime: Stages 1 to 3.1 and the ISARC 2027 v4 runtime. The rest of this README describes it. |
> | [`isarc2027/`](isarc2027/README.md) | The ISARC 2027 paper project: analysis code, imported data, pre-registration pins, the paper ([`isarc2027/overleaf/main.tex`](isarc2027/overleaf/main.tex)) and its supplement. It is its own uv project; run it from that folder. |
> | [`overview/`](overview/README.md) | The plain-language explainer and its Pages site. Publishing stays off while `overview/PUBLISH_HOLD` exists. |
>
> Raw run evidence (Unity workspaces, frames, the evidence store that the `isarc2027/analysis` exporters read) is not part of
> the repository; absolute paths such as `/data/...` in code and records refer to it. Personal and machine identifiers were
> replaced throughout for publication (names, e-mail addresses, home and Windows user paths, host names, network addresses,
> Unity machine IDs); [`REDACTIONS.tsv`](REDACTIONS.tsv) lists every file that changed and its SHA-256 after the change, and
> records that pinned an earlier hash of such a file were updated to match. A few internal documents (planning notes,
> correspondence drafts and a personal proposal PDF) were left out, and the Stage 3.1 paper's split LaTeX sources were merged
> into one `main.tex` per document under `paper/overleaf*/`. The git history starts at this import.

Research prototype that constructs, executes, critiques, branches and repairs Unity scenes from a prompt.
A typed `SceneSpec` drives a deterministic C# builder in Unity; the real compiler, test, telemetry and
render evidence of each run drives independent critics, an evolution step and a ranker; a Python/FastAPI
service owns the run and candidate graph in PostgreSQL; n8n is the outer control plane. The benchmark is a
robot driving through a 20 m pipe, with seeded geometry, lighting, motion and framing defects to repair.

**Stage 1 is closed (2026-10-07) and merged into `main`.** Every task of the six-week MVP (T00 to T20) has
been built and tested at least in part (thirteen are verified, eight partial), and the loop has run end to
end on real Unity with live models, repairing all four seeded defect classes. Stage 1 accepted no result as a research result, because the visual gate V was not
calibrated and, with live critics, abstained or failed on every real replay; stage 2 froze V on
2026-10-14 against two independent AI agent raters (DEC-17), not human raters. The per-task state is in the
[stage 1 close-out](docs/status.md#stage-1-close-out-2026-10-07).

**Stage 2 is closed (2026-10-15).** On a Linux GPU worker (DEC-14) it froze V, accepted real
seeded-defect repairs under it and published one as a release asset that CI re-verifies, retrieved cited
sources inside a real run, made the live driver own its run, froze the held-out A to F set and ran the D/F
engineering comparison; every change reached `main` through a pull request with green checks. The
operator accepted an AI agent's clean-clone replay as the colleague replay (X5, DEC-23), and the release
is tagged `v0.1.0-research-prototype`. The
[stage 2 close-out](docs/status.md#stage-2-close-out-2026-10-15) has the details, and
[`docs/stage3_roadmap.md`](docs/stage3_roadmap.md) planned stage 3's studies, which the operator retired on
2026-10-27 (DEC-60).

**Stage 3.1 is stage 3's one deliverable (since 2026-10-27).** It is a benchmark of physical interaction, safety
behaviour and cross-run experience retrieval: a feature-complete demo on Fri 6 Nov 2026 and a signed, strict
all-pass gate (81 of 81) by Tue 10 Nov 2026. The plan is [`docs/stage31/README.md`](docs/stage31/README.md). Its
scope (new scene shells, an articulated humanoid, a manipulator, dynamic vehicles, water and cliffs) is set by that
plan, not by the global constraints below, which are stage 1's and stage 2's.

**Stage 3.1 closed on Sun 1 Nov 2026 (DEC-150).** The official run passed 49 of 81 evaluations, so the strict gate was
not met and nothing was signed. The operator accepted the demo plus the
[blocking-failures report](docs/stage31/gate_report.md). The gate record and its evidence are in
[`artifacts/stage31-gate/`](artifacts/stage31-gate/README.md).

## Scope

In scope (the plan's Global Constraints):

- one benchmark family: an inspection robot in a straight 20 m pipe, three fixed cameras, nine captured
  frames per job, and seeded defects for the loop to find and repair;
- Unity 6.3 with URP: procedural geometry from a typed spec, a waypoint robot, named EditMode and PlayMode
  tests, and hard gates recomputed independently from the captured bytes;
- the A to F mechanism switches (repair, execution feedback, vision, branching and ranking, targeted
  search, ensemble and meta-review), an engineering A/B comparison, and the preparation of an optional
  held-out A to F pilot;
- one GPU worker with one Unity Personal seat (the RTX 3060 laptop, under Windows in stage 1 and under
  Ubuntu since 2026-10-14, DEC-14), and every model role on DeepSeek V4 Flash under a per-run budget (since
  2026-10-21, DEC-43, on Claude Haiku 5.5, with all API spend capped at US$100 per calendar month).

Out of scope: HDRP, ROS, arbitrary third-party assets, unrestricted model-written code (generated C# stays
disabled until its containment is proved), direct edits of `.unity` YAML, other scene families, and any
claim of statistical significance or generalisation. [`docs/limitations.md`](docs/limitations.md) says what
the results cannot support. The research sources the plan cites (`proposal.tex`, `idea.md`) are not in
this repository; provide them separately for a research review.

## Repository layout

| Path | What it holds |
|---|---|
| `src/scenelab/` | the Python package (below) |
| `UnityProject/` | the owned URP template: the C# scene builder, the runtime robot and recorders, and the EditMode and PlayMode suites |
| `tests/` | pytest suites by area, mirroring `src/scenelab/`, plus the shared `fakes/` |
| `config/` | the runtime lock, the model lock and prices, the policy, the callbacks and the search allowlist |
| `schemas/v1/` | JSON Schemas exported from the contracts (generated; never edit by hand) |
| `prompts/` | the role prompt templates |
| `fixtures/`, `benchmarks/` | the canonical goal and scene and the seeded defects; the engineering, held-out and calibration suites |
| `migrations/` | Alembic migrations (the first one is frozen) |
| `n8n/` | the n8n workflow, generated by `scripts/make_n8n_workflow.py` |
| `scripts/` | operator scripts: the S0 smoke, the runtime check, handoff records, the release manifest, the workflow generator and the .NET wrappers |
| `tools/ExtensionValidator/` | the Roslyn allowlist for generated C# |
| `artifacts/` | the sanitised evidence behind the ledger, indexed in [`artifacts/README.md`](artifacts/README.md) |
| `docs/` | the documentation, indexed in [`docs/README.md`](docs/README.md) |
| `compose.yaml`, `compose.searxng.yaml`, `compose.sandbox.yaml` | optional containers: PostgreSQL and Redis, SearXNG, and the n8n Assistant's sandbox |

Inside `src/scenelab/`: `contracts/` (the typed v1 contracts), `storage/` and `api/` (PostgreSQL and the
run API), `orchestration/` (scheduler, budgets, leases, the run pipeline, exploration, replay, bundles,
recovery and the watchdog), `agents/` (goal compiler, planner, critics, evolution, ranker, meta-review and
search), `models/` (the budgeted model gateway), `workers/` (the Unity launcher, the Windows Job Object,
the simulated executor and extensions), `evidence/` (manifests, verification and metrics), `eval/` (the A
to F harness, calibration and release) and `commands/` (the `scenelab` commands; each module registers its
commands on import).

## Getting started

Work that needs no real Unity job (the backend, the agents, most evaluation code and the documents) can be
done with Python 3.12 and [uv](https://docs.astral.sh/uv/): the tests run against the simulated executor
and the T01 fakes and start a bundled PostgreSQL of their own, so running them needs no database server,
Unity installation or model key. Node is needed for the n8n tests, which otherwise skip with their reason.

```bash
git clone https://github.com/s2164908/SceneLab.git
cd SceneLab
uv sync --frozen
uv run --frozen scenelab --help
uv run --frozen pytest tests -q
```

The full suite runs in CI on Linux for every pull request and on the Linux worker (results in
[`docs/status.md`](docs/status.md)); the stage 1 result from the Windows worker is under "Commands that
work today" there. Offline,
`scenelab defect-repair`, `run`, `reference` and `benchmark` drive the whole pipeline against the
simulated executor, whose output is marked `simulated=true` and is never evidence; unlike the tests, these
commands need a PostgreSQL database in `DATABASE_URL` (or `--database-url`). Real Unity runs need the
GPU worker: [`docs/linux_setup.md`](docs/linux_setup.md) describes the Linux worker of stage 2,
[`docs/worker_setup.md`](docs/worker_setup.md) the retired Windows worker, and
[`docs/operator_guide.md`](docs/operator_guide.md) says how to operate it.

Before proposing a change, read [`CONTRIBUTING.md`](CONTRIBUTING.md): branches, pull requests, the checks
every change must pass, and the rules for the ledger, evidence and generated files.

## Documentation

| Read | For |
|---|---|
| [`docs/status.md`](docs/status.md) | what is verified, partial or blocked, task by task, with the evidence; it wins over every other document |
| [`docs/stage3_roadmap.md`](docs/stage3_roadmap.md) | stage 3: the goal, the entry conditions, the workstreams and the decisions to make first |
| [`docs/roadmap.md`](docs/roadmap.md) | stage 2 (closed): its exit criteria, workstreams and decisions, each marked as it closed |
| [`plan.md`](plan.md) | the specification: architecture, contracts, gates and each task's acceptance steps |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | how a change reaches `main` |
| [`docs/README.md`](docs/README.md) | every other document, by purpose |

## What people still have to supply

Human raters, if the visual-gate calibration is ever to rest on people rather than on the two AI agent
raters that stood in for them (DEC-17), GPU time and spend for further real runs, an administrator for the extension containment probes,
a second GPU worker for the isolation run, and the colleague who replays the reference (X5). The
[stage 3 roadmap](docs/stage3_roadmap.md#decisions-to-make-before-stage-3) says what each one unblocks,
and the [human checklist](docs/human_review_checklist.md) is the form to record them in.
