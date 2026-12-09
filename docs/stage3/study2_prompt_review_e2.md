# Study 2 role prompts: E2's content review (Prereg-2 package item 10, readiness D8)

**Reviewer:** lane D, an AI agent acting as E2; agent-reviewed. **Date:** Sun 25 Oct 2026.

**Scope:** the 17 construction-role prompts in `prompts/v2/study2/`, which the manager lane drafted on E2's behalf. L-gate v2's
scan had already passed; this review is the content half. The prompts are read together with what each role is actually
sent and allowed to write:

- `runs_v2/study2.py` (the stages, the context blocks, the request and notification rules);
- `contracts/v2/writemap.py` (the write maps);
- the shared preamble `prompts/v2/_shared.md`;
- 03 §4.4–§4.5 and §7.4.

**Offline only.** No model was called, and Unity is held by the operator.

**What changed:**

- the 17 prompts and their README, on branch `ws-e/study2-prompt-review`;
- `config/study2.lock.json` (rebuilt: DRAFT, 17 prompts, L-gate v2 pass);
- `reports/lgate_v1.json` and `reports/lgate_v2.json` (both re-run: pass).

`_shared.md` is Study 1's preamble too, so it was **not** touched.

## Method

For every prompt, five checks:

1. **Write scope:** what the prompt says the role owns, against the role's write classes.
2. **Stages:** every stage the orchestrator can send the role is explained, and no stage the role never receives is
   described.
3. **Context:** every block the prompt names exists in the call, and nothing it relies on is missing.
4. **Leakage:** no defect, gate constant, threshold or study hypothesis. The existing test forbids any digit and the
   words *defect*, *seeded*, *hypothesis* and *threshold*. L-gate v1 and v2 both pass.
5. **Parity:** the same responsibility gets the same guidance in every organisation, so that prompt wording is not a
   confound of the organisation contrast.

## Findings

| # | Finding | Evidence | Resolution |
|---|---|---|---|
| F1 | **The zones are frozen, but four prompts said the role plans or changes them.** Fn Layout ("the zones and their membership"), the Hi Supervisor ("plan … the zones", "settle conflicts by changing zones"), the Hi-obj Supervisor ("the zones and membership") and Hy Composition ("the zones and what each should hold"). | `Study2Roles._rezoned`: any change to `/zones`, or an object moved to another zone, is `ACCESS_DENIED` in every organisation (03 §7.4 item 2: "membership comes from each prompt's frozen reference partition"; dev run hi-r3's Supervisor re-zoned and was refused). A role following its prompt wastes a call on a refused write. | **Fixed.** Each of the five roles holding the layout class (these four and SC) now says: "The zones and which zone each object belongs to are the instance's fixed partition, given in the draft: keep them as they are." 03's Hi row ("The Supervisor arbitrates by changing zones") contradicts §7.4; it is question Q2. |
| F2 | **Owners were told to draft from a plan or corridor they never see.** Hi and Hi-obj owners "from your plan" / "the Supervisor's plan"; Hy owners "the corridor Composition published"; the Hy lighting service "you publish the lighting the scene needs". | A role's reply is `rationale` + `ops` + at most one request. `rationale` is never sent to another role, and the parallel owners receive only `draft_spec` (no `plan` or `corridor` block; no SceneSpec field holds a corridor). | **Fixed in the prompts:** the top role "writes its own prefixes … the owners then draft from the draft you leave (they see the draft, not your rationale)". Owners keep "the robot's route between the GoalSpec's start and goal regions" clear. The design gap behind it (03 §4.4 promises every owner a read-only route corridor; 03's Hy row has services that "publish constraints") is question Q1. |
| F3 | **No prompt explained `child_kind`.** | `_ask` adds `stage.child_kind` (debug or refine) at every child. A refine child is routed only advisory findings, and with none it goes to the top role with `live_findings: []`. Every prompt said "change what they name, or acknowledge", so a refine child with no findings invites an `ack` and an empty child. | **Fixed:** every prompt now carries one sentence, following Study 1's evolution prompt: "a debug child repairs what the live findings name; a refine child improves a parent that passes every gate you can see, guided by its advisory findings when there are any, and keeps what passes." |
| F4 | **Hy roles were not told how to answer a `request`.** | In Hy and Hy-inv a typed request is delivered (`_requests`, its own budget of 2 per unit) as the stage `request`. The Fn prompts explain that stage; the four Hy prompts did not. | **Fixed:** "On `request`, another role asks you to change a prefix you own: change it if the reason holds, otherwise acknowledge." |
| F5 | **Hy-inv runs Hy's prompts, which promised notifications.** Composition's "every role hears of the changes that affect it" is false in Hy-inv, which sends none. | `_notify`: Hy-inv logs events and sends nothing; the prompts are shared by design (`prompt_name`), so the two cells differ only in notifications. | **Fixed by neutral wording that is true in both cells:** "a role may be notified of the changes that affect it". The `notify` stage descriptions stay: they describe a stage that Hy-inv simply never sends. The prompts stay identical across the two cells. |
| F6 | **Fn Layout described a `plan` stage it never receives.** | `_fn_chain` sends only `draft`, `bounce` and `request` to Fn roles. | **Fixed:** "On `draft`". |
| F7 | **SC's "draft with no `draft_spec`" branch was dead.** | Every unit starts from a document: a root from the instance's seed, a child from its parent (`_Unit(..., doc=seed or parent)`). | **Fixed:** "On `draft` at a root, the `draft_spec` is the instance's seed: turn it into the scene …; at a child it is the parent: change it." |
| F8 | **SC's `revise` was said to follow "the shared pre-check".** | `_sc_revise` runs the whole validator (`validate_root` / `validate_patch`), not the pre-check alone. | **Fixed:** "the shared check (the validator every candidate goes through)". |
| F9 | **The review stages did not mention the `rejection` they can carry.** | The Hi and Hi-obj `review` context carries `rejection` when the full check refused the merge. | **Fixed** in both Supervisors. |
| F10 | **Parity: route guidance existed only in some organisations.** It was in Fn Layout ("leaving room for the route") and Hy Composition (a corridor), and absent for the Hi and Hi-obj Supervisors. | Prompt text. | **Equalised:** every role that holds the layout class except SC (whose root sentence already places the spawn and goal) now has the same clause, "leaving the robot's route between the GoalSpec's start and goal regions clear". |
| F11 | **Parity: lighting guidance existed only in some organisations.** It was in the Hi lights owner and the Hy lighting service ("so that what the GoalSpec asks to see is lit and its shadows read"), and absent for Fn Lighting, SC and the Hi-obj Supervisor, which also hold the lighting class. | Prompt text. | **Equalised:** the same clause in every role holding the lighting class. |
| F12 | The spawn and goal guidance ("inside the regions it gives") is repeated in SC, the Hi robot owner and the Hy robot owner. | `_shared.md` already says it to every role. | **Left as is:** redundant, not unequal (every role reads the preamble). |

**Write scopes (check 1) match the write maps in every prompt.** These were checked class by class against
`WRITE_MAPS`:

- **Fn:** Physics holds the objects' physics and the robots' parameters and payloads. Lighting holds the lighting plus
  every shadow flag and the robots' render settings.
- **Hi:** the robot owner holds the robot render settings. The zone owners hold the object shadow flags.
- **Hy:** the lighting service holds all shadow flags and the robot render settings. The zone and robot owners hold
  none.
- **Hi-obj:** the Supervisor holds the lighting and every robot class.

**Leakage (check 4):** no prompt names a defect, a gate, a threshold, a number or a study hypothesis. The prompts name
the stages, the context blocks and the roles only. L-gate v1 and v2 pass after the edits. The existing prompt test
(`tests/runs_v2/test_study2_prompts.py`) passes.

## Questions for the manager (answered 25 Oct: Q1 (a), Q2 as recommended)

- **Q1. The route corridor and the plan channel (03 §4.4 against the code).** 03 §4.4 says "every owner reads, read-only,
  the route corridor, all light poses and all other objects' boxes". 03's Hy row says services "publish constraints
  (corridor, light requirements) that owners must satisfy". The code gives every role the whole draft (light poses and
  boxes are in it) but no corridor and no plan text. Options:
  - **(a) [recommended]** Keep the code; record a dated note in 03 that the "corridor" is the GoalSpec's start and goal
    regions plus whatever the draft holds (robot waypoints), with nothing published beyond the draft. This equalises
    information by construction. The prompts already say so.
  - **(b)** Compute a read-only corridor block deterministically (for example the straight segment between the region
    centres, widened by the robot's half-width) and send it to every role in every organisation.
  - **(c)** Forward the top role's `rationale` to the owners as a `plan` block. This adds a channel that Fn and SC lack,
    so it is a new asymmetry.

  This blocks nothing in the prompts. It changes 03's text, and under (b) or (c) the orchestrator and the prompts again.
- **Q2. 03's Hi row "The Supervisor arbitrates by changing zones"** contradicts §7.4 item 2 and the code (zones frozen).
  Recommendation: amend the row to "arbitrates through its own prefixes; the validator rejects out-of-zone placements",
  with a dated note. This is a manager or operator document edit, so it is not made here.

## Not covered

- **No live call was made**, so the effect of the edits on behaviour (fewer `access_denied`, fewer empty refine
  children) is untested. The Study 2 dry runs (`scripts/study2_dev_run.py`) are the place to see it. They need Unity, so
  they wait for the operator's hold to lift.
- The lock stays **DRAFT**. Prereg-2 freezes it after the manager's answers to Q1 and Q2 (an answer other than Q1 (a)
  changes the prompts again).

**Answers (manager, 25 Oct):** Q1 (a): a dated note in 03 §4.4 and the Prereg-2 checklist's §3.2 item 6 (a design
judgment for the operator's approval). Q2: 03's Hi row now reads "arbitrates through its own prefixes", with a dated
note. The lock can be frozen at Prereg-2 as it stands.
