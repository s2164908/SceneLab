# Stage 3 roadmap

> **Retired on 2026-10-27 (DEC-60).** The operator retired Studies 1–3, Prereg-1 and Prereg-2. This page is kept
> as the record of the retired plan; nothing in it is still due. Stage 3's one deliverable is now the Stage 3.1
> physical interaction and safety benchmark: [`stage31/README.md`](stage31/README.md).

Stage 2 closed on 2026-10-15. The ledger's [stage 2 close-out](status.md#stage-2-close-out-2026-10-15) records
what it established. Stage 3 is planned in [`stage3/`](stage3/README.md), a research plan merged into this
repository on 2026-10-15 and reconciled with the real stage 2 close. This page is its entry point. Like the
stage 2 roadmap before it, the plan is a plan, not a record:

- [`status.md`](status.md) is the ledger of what is verified, and it wins on any disagreement.
- [`../plan.md`](../plan.md) stays the specification of the stage 1 and stage 2 system.
- [`../CONTRIBUTING.md`](../CONTRIBUTING.md) says how a change reaches `main`.

The closed stage 2 plan stays in [`roadmap.md`](roadmap.md).

## Where stage 2 ended


Stage 2 turned the loop into calibrated, reproducible results on a Linux worker, which replaced the
retired Windows one (DEC-14):

- **V is frozen** (X1, `config/visual_gate_v1.json`). Two blinded AI agent raters calibrated it, not
  people (DEC-17). The operator re-ratified it after the raters reopened DEC-7 (DEC-19).
- **Seeded-defect repairs are accepted under the frozen V** (X2). One is published as a release asset,
  which CI fetches and re-verifies with its raw evidence (DEC-13).
- **The plan's standalone two-defect run under condition B** repaired both measured gates through debug
  children. Geometry was accepted. The motion child's robot did not reach the goal on one perturbed
  replay, so the replays rejected a fragile repair (T09).
- **Retrieval has worked inside a real run** (X3), but the pages it cited barely answered the question.
- **The live driver owns its run** (X4). Cancelling a real editor run, losing its driver, restarting it
  before commit and restarting Redis under it are all verified on the worker. The n8n workflow's
  accepted, stopped, cancelled and failed branches ran live. n8n now runs on the worker as a pinned
  container (`compose.n8n.yaml`), with the workflow published and its credentials set by the operator.
- **Every change reaches `main` through a pull request with green checks** (X6).
- **The held-out A to F set was frozen** before any held-out outcome (`benchmarks/heldout_v1.lock.json`).
- **The D/F engineering comparison** ran on the Linux worker (`artifacts/engineering-v1-df-r2/`). D
  accepted 11 of 12 runs and F 10 of 12 under the frozen V. F cost about 60% more for one acceptance
  fewer, on four fixtures that support no claim either way.
- **An AI agent rehearsed the colleague replay** from a clean clone of `main`
  (`artifacts/x5-rehearsal-2026-10-14/`). The 20 gaps it found were fixed (A4-010).

One item was open at the close: the colleague replay (X5). On 2026-10-15 the operator accepted the agent's
clean-clone replay as X5 (DEC-23), so every stage 2 criterion holds, and the release is tagged
`v0.1.0-research-prototype`.

**Taking over stage 3?** Start with [`stage3/HANDOFF.md`](stage3/HANDOFF.md): the current state, open branches, what runs
on the worker, the rules and the next steps.

## The stage 3 plan

**Question.** Why should several cooperating agents beat one capable agent at building valid Unity robot
scenes? Stage 3 separates two explanations: motion-time evidence (a scene can be valid when planned and
fail once things move) and context separation (separate agents with equal tools, evidence and budget).
It tests both on two new scene families, an indoor apartment and an outdoor street yard, each with a
Clearpath Jackal and a kinematic humanoid avatar. Validity is always recomputed by code.

**Calendar.** Plan weeks W0 (Mon 2026-10-26) to W17, with submission to IROS 2027 on Fri 2027-02-26.
Build W0 to W6, campaign W7 to W13 on the one worker, analysis and writing W14 to W17.

| Read | For |
|---|---|
| [`stage3/README.md`](stage3/README.md) | the summary, key decisions, where each research question is answered, the first operator decisions |
| [`stage3/00_stage2_reconciliation.md`](stage3/00_stage2_reconciliation.md) | **start here:** what the plan assumed about stage 2, what stage 2 delivered, and the stage 3 work that closes each gap |
| [`stage3/01_research_framing.md`](stage3/01_research_framing.md) to [`stage3/08_paper_plan.md`](stage3/08_paper_plan.md) | the framing, inspirations, architecture, failure modes, environments, evaluation protocol, work plan and paper plan |
| [`stage3/07_work_plan_timeline_and_risks.md`](stage3/07_work_plan_timeline_and_risks.md) | the backlog (S3-B01 to S3-B46), the weekly plan, gates G0 to G8, budgets, operator decisions OD-1 to OD-20, risks and fallbacks |
| [`stage3/09_references.md`](stage3/09_references.md) and [`stage3/research/`](stage3/research/BRIEF.md) | every source, the research notes and the design history |

## Entry conditions

The three entry conditions this page set before the merge all held on 2026-10-15: X5 and the release tag
(DEC-23, `v0.1.0-research-prototype`), the opt-in to the held-out pilot (DEC-24), and the agent-calibrated
V (DEC-25). The plan adds its own entry audit in week W0, signed at gate G0 on Fri 2026-10-30
([`stage3/07_work_plan_timeline_and_risks.md`](stage3/07_work_plan_timeline_and_risks.md#13-w0-entry-checklist-s3-b01-signed-at-g0)).

## Workstreams

The plan's workstreams are WS-A to WS-H
([`stage3/07_work_plan_timeline_and_risks.md`](stage3/07_work_plan_timeline_and_risks.md#23-workstreams)):
environments and robots, motion-time evidence, contracts and verification, agents and cells, operations,
procurement, evaluation, and paper and video.

The stage 2 items still open at the close keep their workstream numbers. They are carried in the plan's
workstream WS-CO, scheduled around stage 3, and never delay a stage 3 gate
([`stage3/00_stage2_reconciliation.md`](stage3/00_stage2_reconciliation.md#5-the-repositorys-stage-3-workstreams-ws7ws14-in-this-plan)):

| WS | Workstream | Plan item | When | Done when |
|---|---|---|---|---|
| WS7 | Human calibration of V (optional since DEC-25) | S3-B44 | weeks W3 to W4, if human raters are booked (OD-19) | the human ratings confirm the frozen V, or a new rule version is frozen with its own calibration |
| WS8 | Held-out A to F pilot (DEC-24) | S3-B42, S3-B43 | the carry-over window (2026-10-16 to 2026-10-25), then W0 to W4 nights and after G7; analysis in W14 to W15 | the preregistered schedule (or its fallback) has run under the frozen V and the analysis is written, including null results |
| WS9 | Extension containment (DEC-26) | S3-B45 | after G7 (2027-02-08) | `scenelab containment-check` exists and its probes pass on the worker; generated C# stays off in every stage 3 cell |
| WS10 | Two-worker isolation (parked: no second worker, DEC-26) | parked | none | the plan's isolation experiment passes |
| WS11 | Retrieval relevance | S3-B45 | after G7 or after submission | cited sources answer the clarification question they were retrieved for, on a fixed question set |
| WS12 | Soft-quality rating (optional since DEC-25) | S3-B45 | after submission | a balanced subset is rated and reported |
| WS13 | Callback acknowledgement (DEC-27) | S3-B45 | after G7 or after submission | receiver acknowledgement, automatic retry and delivery across an n8n restart are built and verified live |
| WS14 | Portability | S3-B46 | before W0 | the offline suite passes on a fresh macOS clone |

The DEC-9 clean re-run of the engineering A/B (S3-B41) also runs in the carry-over window, on the stage 2
tag and the Linux runtime lock.

**Branch names.** Work for the plan's workstreams uses `ws-a/<topic>` to `ws-h/<topic>`; carried items keep
`ws7/<topic>` to `ws14/<topic>` ([`../CONTRIBUTING.md`](../CONTRIBUTING.md)).

## Decisions to make before stage 3

DEC-24 to DEC-27 were made on 2026-10-15 and are recorded in the ledger's decisions table. They resolved
the pilot opt-in (DEC-24), the agent-calibrated V (DEC-25), containment elevation and the second worker
(DEC-26), and the callback acknowledgement design (DEC-27). The plan's own operator decisions OD-1 to
OD-20 are dated in
[`stage3/07_work_plan_timeline_and_risks.md`](stage3/07_work_plan_timeline_and_risks.md#7-operator-decisions-and-deadlines).
The first are due before W0 or at G0 (Fri 2026-10-30):

| ID | Decision | Due |
|---|---|---|
| OD-20 | the stage 2 carry-over calendar: the DEC-9 re-run and the held-out pilot in the carry-over window | before W0 (recommended) |
| OD-3 | confirm the DEC-9 removal (done on 2026-10-13) and approve the clean re-run on the stage 2 tag | before W0, at the latest G0 |
| OD-19 | the staffing route: people as the plan assumes, or AI agents as in stage 2 (DEC-11, DEC-17, DEC-23) | G0 |
| OD-1, OD-2, OD-4 to OD-6, OD-17 | the confirmatory design, caps, budget, Unity licences, ethics query and the single-agent input cap | G0 |

Like the decisions of stage 2, each is recorded in the ledger when it is made.

Decided on 2026-10-15: OD-20 (DEC-28, the carry-over window runs the DEC-9 re-run and then the pilot), OD-3
(DEC-29, the clean re-run is approved) and OD-19 for the engineer roles (DEC-30, E1 and E2 are AI agent lanes
that start before W0), and OD-19 for the human roles (DEC-31: AI agents first under FB12, labelled
agent-rated; human raters are the one step left, with S3-B44). The same day the operator also decided OD-1, OD-2 and OD-17
(DEC-32), OD-4 and OD-5 (DEC-33), OD-8 and OD-9 (DEC-34), OD-10 and OD-11 (DEC-35) and OD-12 (DEC-36, superseded by DEC-38: no Anthropic model in stage 3; the second-model roles use DeepSeek). The asset admissions are DEC-37.

## Out of scope for stage 3

The plan's non-goals
([`stage3/01_research_framing.md`](stage3/01_research_framing.md#out-of-scope-non-goals)) replace the list
this page held before the merge:

- ROS, training controllers, HDRP, and physical humanoid robots in any confirmatory claim.
- Model-written C# (DEC-4) in any stage 3 cell, whatever the containment probes show.
- Direct edits to `.unity` YAML.
- Asset Store EULA assets in scenes or bundles, and any agent querying the Asset Store.
- Live web search in confirmatory runs.
- A persistent Unity editor in the evidence path, and cross-machine determinism.
- Any claim of statistical significance beyond the preregistered tests.

The robot-in-pipe family is no longer the only family. It stays outside stage 3's studies and is used
only by the stage 2 carry-over runs. The released prototype's scope (`v0.1.0-research-prototype`;
[`../README.md`](../README.md#scope), [`limitations.md`](limitations.md)) describes stages 1 and 2 and
is unchanged until stage 3 results exist.
