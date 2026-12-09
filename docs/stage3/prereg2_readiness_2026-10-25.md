# Prereg-2 readiness: the refresh of Sun 25 Oct 2026

**Aimed at G3b, Fri 8 Jan 2027.** This page re-checks every finding of the 23 Oct snapshot
([`prereg2_readiness_2026-10-23.md`](prereg2_readiness_2026-10-23.md)) against `main` at a56747e3, after the handoff
train (e) (PR #122) merged the Study 2 and 3b runners, the Study 2 and 3 analysis and the Prereg-2 package. Lane E (an
AI agent) wrote it. It is read-only: nothing below was changed to make a finding close.

The checklist ([`prereg2_checklist.md`](prereg2_checklist.md)) stays the place where each frozen item's state is kept,
and the ledger ([`../status.md`](../status.md)) wins on any disagreement.

## 1. The package today

`uv run --frozen python scripts/prereg2_package.py --check` passes (no problems; the tree is consistent) and reports
**4 of 21 items ready**: item 1 (RoleWriteMap), item 6 (caps), L1 (L-gate v2 over Study 2's and 3's surfaces,
verdict pass) and L3 (the Study 2 lock is what the files give).

The 17 not ready, with what each lacks and who closes it:

| Item | What is missing | Owner |
|---|---|---|
| 2 | The signed Study 2 build tag | E1 (lane C) with the operator, Fri 8 Jan |
| 3 | The information rule's statement in the Prereg-2 text | E1 (the text has no draft yet; see §4) |
| 4 | The Z1–Z3 partition of each base prompt | Lane E drafts (DEC-53, 25 Oct); the operator signs |
| 5 | The Study 2 task set (3 base prompts × N ∈ {5, 30}, root seeds) and its hashes | As item 4 |
| 7 | The 4 burn-in configurations (D10); the wall from the burn-in (Tue 12 Jan) | Configurations: as item 4 (P2-a names them); the wall: the burn-in itself |
| 8 | The Q2 hypotheses' and OC1's statement in the Prereg-2 text | E1 (text, §4) |
| 9 | OC4's MAST codes (P2-N6) | E1 (lane A) after the agent coders (DEC-31) |
| 10 | E2's content review of the 17 Study 2 role prompts (D8) | E2 (lane D) |
| 11 | The operator's logged search certifying the 10 unsatisfiable needs (D2, P2-b); Study 3a's run tool (H4) | Operator (P2-b); the run tool is lane E's item 3 |
| 12 | The pools rebuilt `--strict` after the catalogue and constants freeze (D12) | E1, after G2a and Prereg-1 |
| 13 | The model-scope decision and its wording (D13, P2-e) | Operator, with item 11 of the Prereg-1 decisions |
| 14 | Item 13's interval decision (D14) | Operator (item 13); the code already calls the seam |
| L2 | `exemplar_pools` set in `config/lgate_v2.json` at the freeze (D3, D12) | E1 at the freeze, after P2-c |
| S1 | The operator's signatures on the Study 2 base prompts, partitions and GoalSpecs | Operator |
| S2 | The operator's signature on Prereg-2 | Operator, Fri 8 Jan |
| S3 | The OSF registration and the anonymised deposit | Operator, from the package |
| S4 | The signed Study 2 build tag pushed | E1 with the operator |

So, before the operator's own steps, the agent-side work left is: the task set (4, 5, 7's configurations), the Prereg-2
text (3, 8), the Study 3a run tool (11), E2's prompt review (10) and OC4 (9, which waits for coded inputs).

## 2. The 23 Oct findings, one by one

**Closed** means the code or document the finding asked for is in `main`; it does not mean the item is frozen.

### 2.1 What Prereg-2 freezes (the snapshot's §1)

| Snapshot row | 25 Oct |
|---|---|
| RoleWriteMap (Hi-obj with 6 owners against 03's N = 5) | **Closed.** D6 settled: five owners, `HI_OBJ_OWNERS = 5`, refused otherwise (`runs_v2/study2.py`) |
| Events | Unchanged: built, frozen with Study 1's lock at G3 |
| Orchestrators and build tag | Orchestrators built and D7's fixes merged (f6411a4f, fe4c709d). **No Study 2 tag yet** (item 2, Fri 8 Jan) |
| Information rule | In code; D7's findings that touched it are fixed or kept as stated design judgments (checklist §3.2). Its Prereg-2 wording is open (item 3) |
| Zone partitions Z1–Z3 | **Open.** The write check is in code (`Study2Roles._rezoned`); the partitions are not (item 4) |
| Wall rule (no code) | **Closed in code.** `campaign.study2_wall` (lane C) and `eval_v2.study2.study2_wall` (lane A) compute the same rule, pinned by a test. The configurations (D10) and the burn-in itself are open |
| Q2 hypotheses, single primary estimate (no code, no OC1 rule) | **Closed in code.** D4 settled (checklist §3.1); `eval_v2/oc1.py` and `analyze_study2` compute OC1 and Q2-H1. Its Prereg-2 wording is open (item 8) |
| Study 3a: no scoring code | **Closed in code** (`eval_v2/study3.py`, `score_3a`). The needs certification (D2) and the run tool (H4) are open |
| Study 3b: no analysis | **Closed in code** (`analyze_3b`: validity, the canary, the near-duplicate rate). The pools' strict rebuild (D12) is open |
| Package: runners TODO, no 3a run tool, no Prereg-2 checklist or manifest | Runners **closed** (`study2_runner`, `study3b_runner` in `campaign_runners.py`; no `TODO(Prereg-2)` is left in `src/` or `scripts/`). Checklist and manifest **closed** (`prereg2_checklist.md`, `scripts/prereg2_package.py`). **Study 3a's run tool is still open** (H4) |

### 2.2 Code gaps in the analysis (the snapshot's §2)

| Finding | 25 Oct |
|---|---|
| P2-N1 OC1 and Q2-H1 | **Closed** (`eval_v2/oc1.py`, `eval_v2/study2.py::q2_h1`). One part stays open by design: DM1b's occluder is not recovered (`oc1.py`'s `ghost_occluder`), so a DM1b failure is unattributed until it is; this matters only if DM1b is promoted |
| P2-N2 OC3 | **Closed** (`study2.oc3`) |
| P2-N3 OC5 and Q2-H3 | **Closed** (`study2.oc5`, `q2_h3`; seed 0 only, settled in checklist §3.1) |
| P2-N4 Q2-H2, Q2-H4, Q2-H5 | **Closed** (`q2_h2`, `q2_h4`, `q2_h5`) |
| P2-N5 Table 2; lane A's `primary_records` bug | **Closed** (`study2.table2`; `versions.primary_records` keeps Study 1 version 1 only, and Study 2 has its own entry point, `analyze_study2`) |
| P2-N6 OC4 | **Open.** No code joins MAST codes to runs; it needs the agent coders' output (item 9) |
| P2-N7 the wall rule | **Closed** (see §2.1). Lane A's handoff note to switch `eval_v2.study2`'s wall to `campaign.study2_wall` is not done; the test that pins the two together makes it a tidy-up, not a gap |
| P2-N8 OC2's spec-hash ambiguity | **Closed:** an ambiguous hash is counted and kept out of the split (10df2325's test) |
| P3-N1 3a scoring | **Closed** (`score_3a`) |
| P3-N2 3b analysis | **Closed** (`analyze_3b`) |
| P3-N3 item 13's interval for 3a | **Closed in code** (the seam `confirmatory.paired_interval`, Newcombe's today); the decision is the operator's item 13 (D14) |

### 2.3 Harness, task set and burn-in (the snapshot's §3)

| Finding | 25 Oct |
|---|---|
| H1 Study 2 and 3b runners | **Closed** (both runners; the schedule still refuses Study 2 and 3 blocks without `prereg2_sha256`) |
| H2 Study 2's task set | **Open.** No base prompts, partitions or task records in the repository. N = 30 feasibility is now shown on a dev instance (`artifacts/study2-n30-dev-r1/`: Hi and Hy ended on MA's stop rule at 640k, no cap bound). Who writes them was P2-a: **decided 25 Oct (DEC-53)**, lane E drafts them under DEC-48's terms for the operator's signature |
| H3 Study 2's burn-in | Partly closed. The runner and the wall code exist, and `study2_blocks` builds burn-in blocks from given configurations. The 4 configurations (D10) are open. The lock-wait risk (`fn-r3`) is closed by definition: the wall reads the runs' in-loop walls, which leave a lock wait outside (`campaign.timing_report`'s docstring). Whether the burn-in runs under the daemon (D9's held-lock statement) is still to be written in the text |
| H4 Study 3a's run tool | **Open.** Only `scripts/study3_dev_run.py`, with no Prereg-2 refusal (lane E's item 3) |
| H5 3b in the campaign | Runner **closed**; the job count per 3b slot is in `projected_jobs`. Still open: nothing generates the 3b blocks (24 Track G prompts, 12 at S-mid and below) from the Track G order; they must be given to the schedule. This waits for RA's signed prompts and the size decision at G3 |

### 2.4 Decisions (the snapshot's §4)

The checklist's §4 carries their status. The one change since it was written: D5's author is decided (P2-a,
**DEC-53**, 25 Oct: lane E drafts the base prompts, Z1–Z3, the instance manifest and the burn-in configurations; the
operator signs).

- **Settled:** D1 (640k), D4 (OC1's rule), D6 (five owners), D7 (fixed in `main`, three findings kept as design
  judgments).
- **Open for the operator:** D2 (P2-b), D3 (P2-c), D11 (P2-d), D13 (P2-e), D14 (item 13), and the signatures on D5's
  drafts.
- **Open for agents:** D5 and D10 (lane E's drafts), D8 (E2's review), D9 (the held-lock wording), D12 (the strict
  rebuild, after the freezes).

## 3. The gaps that matter most now

1. **Study 2's task set** (H2, D5, D10; package items 4, 5, 7): the only Study 2 input with no draft. DEC-53 (25 Oct)
   gives the drafting to lane E; the operator signs.
2. **Study 3a's run tool** (H4; item 11): lane E builds it next.
3. **The Prereg-2 text** (items 3, 8, and the statements D9, D13 and D14 feed): no draft exists. Prereg-1's
   (`prereg1/prereg1_text.md`) is the template.
4. **E2's review of the 17 Study 2 role prompts** (D8; item 10).
5. **OC4** (P2-N6; item 9), which waits for the agent coders.
