# Documentation index

Start with the top-level [`README.md`](../README.md) for what SceneLab is, its scope and how to get
started, then read in this order. [`status.md`](status.md) is the ledger of what is verified, written, or
blocked, and wins over every other document when they disagree. [`stage31/README.md`](stage31/README.md)
is the plan for stage 3.1, stage 3's one deliverable since its studies were retired on 2026-10-27 (DEC-60;
[`stage3_roadmap.md`](stage3_roadmap.md) is the retired stage 3 plan), [`roadmap.md`](roadmap.md) the closed plan of stage 2, and
[`../plan.md`](../plan.md) the specification that every task is accepted against.

## What is true now

| Document | Read it for |
|---|---|
| [`status.md`](status.md) | the stage 1 and stage 2 close-outs, the verified state of every task, handoffs, exact blockers, the decisions already made |
| [`limitations.md`](limitations.md) | what the system and its results cannot support |
| [`../artifacts/README.md`](../artifacts/README.md) | every evidence directory, what produced it and whether it is current |

## What comes next

| Document | Read it for |
|---|---|
| [`stage31/README.md`](stage31/README.md) | stage 3.1, stage 3's one deliverable since 2026-10-27 (DEC-60 to DEC-64): the physical interaction and safety benchmark, its gate, lanes, calendar and budget |
| [`stage3_roadmap.md`](stage3_roadmap.md) | stage 3 (studies retired 2026-10-27, DEC-60): the entry point to the retired plan, the stage 2 items it carried |
| [`stage3/README.md`](stage3/README.md) | the retired stage 3 research plan; [`stage3/00_stage2_reconciliation.md`](stage3/00_stage2_reconciliation.md) says how it was reconciled with the stage 2 close |
| [`roadmap.md`](roadmap.md) | stage 2 (closed): the exit criteria and workstreams, each marked as it closed |
| [`../plan.md`](../plan.md) | the specification: architecture, contracts, gates, and each task's acceptance steps |
| [`human_review_checklist.md`](human_review_checklist.md) | what only a person can supply or decide (raters, credentials, authorisations) |

## Operating it

| Document | Read it for |
|---|---|
| [`linux_setup.md`](linux_setup.md) | the GPU worker since DEC-14 (Ubuntu, Unity on Vulkan) and any Linux development machine: the toolchain, the checks, PostgreSQL, Docker, the NVIDIA driver and Unity |
| [`operator_guide.md`](operator_guide.md) | starting services, running a case, the reference and colleague replays, cancel and recover, failure codes, cost and licence, the API, migrations, disposable test databases and the runtime gate |
| [`worker_setup.md`](worker_setup.md) | the stage 1 Windows worker, retired by DEC-14: kept as the record of how stage 1's evidence was produced |
| [`benchmark.md`](benchmark.md) | the evaluation harness: suites, schedule, ledger, outcomes, admission |

## How it works

| Document | Read it for |
|---|---|
| [`unity_io_contract.md`](unity_io_contract.md) | the Unity launch, the files it must produce, the photometric model, the measurement semantics and the calibration amendments |
| [`unity_io_contract_v2.md`](unity_io_contract_v2.md) | stage 3's builder in `UnityProjectV2/`: SceneSpec v2 launches and outputs (`build_phases.json`, `hierarchy.json`), naming, layers, phases P0 to P9 as built |
| [`model_gateway.md`](model_gateway.md) | the budgeted model gateway and its accounting |
| [`protocol.md`](protocol.md) | the n8n control protocol and its prerequisites |

## Working on it

| Document | Read it for |
|---|---|
| [`linux_setup.md`](linux_setup.md) | a Linux machine from scratch: Git and SSH, the toolchain script, the checks, PostgreSQL, and the NVIDIA and Unity setup of the worker |
| [`../CONTRIBUTING.md`](../CONTRIBUTING.md) | branches, pull requests, the checks, the ledger and evidence rules, generated files |
| [`dev_conventions.md`](dev_conventions.md) | style, hashes and line endings, Windows test support, saved traces, commits |
