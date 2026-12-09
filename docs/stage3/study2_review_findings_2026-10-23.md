# Study 2: the pre-merge review's open findings, fixed or stated for Prereg-2 (23 Oct 2026)

Lane C, an AI agent, at the manager's request. It covers Prereg-2 readiness D7 (`prereg2_readiness_2026-10-23.md` §4,
from HANDOFF §7). The fixes are on the orchestration side only: `runs_v2/study2.py`, which E1 built. Lane A's Study 2
analysis is untouched; lane A was told which functions changed.

**The one that mattered.** Hy's event snapshot was taken after the top-level plan, so Composition's own repairs
notified nobody. That confounded Hy against Hy−inv, the contrast of Q2-H2. It is fixed.

**Counts.** Of the eleven findings:

- seven are fixed here: 2, 4, 5, 6, 7 (sender exclusion), 8, and 9 (for Study 2);
- two were already fixed in main: 9 for SceneSpec's schema, and 11;
- three are kept as design judgments with their Prereg-2 statement: 1, 3, and 7 (role order).

## The findings

| # | Finding | Status | What changed, or what Prereg-2 states |
|---|---|---|---|
| 1 | A refine child receives only advisory findings | **Kept** (design judgment) | A refine child's parent passes every hard gate its organisation sees, so `live_findings` has already dropped its blocking findings as resolved; the advisory ones are what a refine acts on. The rule is the same in all six organisations, so it cannot confound a Q2 contrast. |
| 2 | The organisations are not told whether a child is a refine | **Fixed** | Every role call of a child carries `child_kind` (`debug` or `refine`) in its stage block. All organisations get it alike; roots carry none. |
| 3 | `_can_call` compares loosely against the cap | **Kept** (design judgment) | Neither the budget nor `_can_call` changed. The construction budget is checked before each call, and a call's tokens are unknown until it returns. So the last call may end over the budget by at most one call (output ≤ 32,768 tokens). This is the same in every organisation. Reported construction tokens can exceed the cap by that much, and "the budget bound" means a `no_budget` step. |
| 4 | `RunScheduler.roots` defaults to 3 | **Fixed** | `Study2Roles.roots` refuses more than `ROOTS_PER_RUN` (2), so a scheduler left at MA's default fails at once. The campaign runner and the dev script pass 2. |
| 5 | Nothing checks that the caps' cell is the organisation's | **Fixed** | `Study2Roles` refuses a budget, or a verifier, of another cell. |
| 6 | Hy and Hy−inv spend the same two-call event budget on draft-stage requests | **Fixed** | Typed requests in Hy and Hy−inv have a budget of their own (`REQUEST_CALLS` = 2 per unit, as before). Hy's notifications keep theirs (`EVENT_CALLS` = 2). A request can no longer use up Hy's notifications, so Hy−inv differs from Hy by the notifications alone. |
| 7 | Notifications go in role order and never exclude the sender | **Fixed** (sender); **kept** (order) | A role is never notified of an event that only its own changes in the unit raised (`_senders`: the roles whose changes touched the event's pointers). Hy−inv logs the same set. The order of the at most two notified roles stays the role order (top-level role, then owners in merge order). That is deterministic and the same for every instance, and Prereg-2 states it. With the sender excluded, Composition no longer takes a notification slot for its own change. |
| 8 | The snapshot is taken after the top-level plan, so Composition's own repairs notify nobody (confounds Hy against Hy−inv) | **Fixed** | A child's events are its whole change from its parent, Composition's repairs included. In the scripted child, Composition's carve of the cart raises NAV_ROLE_CHANGED, the robot owner is notified, and Composition, the sender, is not. A root's events stay the owners' merge after the plan: every owner drafts after seeing Composition's plan at a root, and 03 §4.5 says "the DiffEngine's events on the merge". |
| 9 | No SceneSpec or ScenePatch schema is sent to the planners, evolution or the Study 2 roles | **Fixed** for Study 2; Study 1 noted | **Study 2:** its roles have seen SceneSpec v2's schema since 22cd7f31. They now also see ScenePatch v2's (`PATCH_SCHEMA`), the shapes of the operations they reply with. **Study 1 (not changed here):** its planners see SceneSpec's schema inside `PlannerReply`, and evolution sees it beside `EvolutionDraft`, but evolution is not shown ScenePatch's op schema either. That is Study 1's role text, which the L-gate scans and G3's lock freezes, so it is the manager's call. |
| 10 | The Study 2 catalogue block omits `physics_materials` and `tiles` | **Fixed** | The block now carries both, as Study 1's planners' does. |
| 11 | The evolution prompt promises a pointer allowlist `child()` never sends | **Already fixed** in main | `MARoles._evolution_blocks` sends `pointer_allowlist` (03 §7.4, the same list S\* and S\*-struct get). Study 2 has no evolution role. |

Also on HANDOFF §7's list, but not code:

- the 17 Study 2 prompts now exist, and E2's review is D8;
- Hi-obj's owners per seed object, against 03's N = 5, are D6.

## Added after the first pass (23 Oct, same branch)

- **The frozen zone partition** (lane A's design check, `ws-g/study2-design` 2f75d7af). In dev run hi-r3 the
  Supervisor re-zoned away from the seed's partition, and the write check allowed it.
  - 03 §7.4 lets the Supervisor (Hi, Hi-obj) and Composition (Hy) write zone fields, but adds: "in Study 2 membership
    comes from each prompt's frozen reference partition". Nothing in 03 lets a role re-zone, so the check now refuses
    it.
  - The rule is in `Study2Roles._rezoned`, in every organisation. A write is refused, as `access_denied`, when it
    adds, removes or redraws a zone (region or owner) against the instance's root seed, or when it moves an object
    already in the draft to another zone.
  - An added object takes an existing zone (a zone owner's must be its own, step 1b), and once added it keeps it.
  - Without the check, the scripted Supervisor's move of the chair to `z_hall` is applied, as in hi-r3. With it, the
    move is refused.
- **D1, approved:** `CONSTRUCTION_OUTPUT_TOKENS` is 640,000, in every organisation; input stays at 2M. The worst case
  is about US$0.57 a run, about US$31 for Study 2's 55 runs. Lane A's N = 30 dev runs of Hi and Hy confirm it before
  the Study 2 tag.
- **D6, approved:** Hi-obj has five object owners, one per object (`HI_OBJ_OWNERS`), and refuses an instance whose
  partition gives another number. The dev seed's six objects give six owners, so Hi-obj on the canonical apartment is
  refused, including from `scripts/study2_dev_run.py`. Its tests use the apartment without its shelf, which nothing
  names.

## Tests

`tests/runs_v2/test_study2_review_fixes.py`:

- Composition's repair raises NAV_ROLE_CHANGED, which notifies the robot owner, not Composition. Hy sends it and Hy−inv
  logs the same.
- A role is notified of another role's change, never of its own.
- Hy's and Hy−inv's requests are delivered after the notifications' budget is spent, and stop at `REQUEST_CALLS`.
- A child's role calls carry its kind, and the catalogue block carries physics materials and tiles.
- Another cell's caps or verifier is refused, and so are 3 roots.
- No role re-zones: the Supervisor (Hi) and Composition (Hy) are refused when they redraw a zone, move an object to
  another zone, or add a zone.
- Hi-obj runs with five owners only.

E1's existing Study 2 tests pass unchanged, except one: the schema test now checks that the system text holds
SceneSpec's schema and ends with ScenePatch's.

## For Prereg-2's text

- **The construction budget** is checked before each call (finding 3).
- **A refine child** gets its parent's live advisory findings, and every child's roles are told its kind (findings 1
  and 2).
- **Hy's events:**
  - a root's are the owners' merge after the plan;
  - a child's are the whole change from its parent;
  - a role is never notified of its own change;
  - the at most two notified roles follow the role order;
  - requests have their own budget in Hy and Hy−inv (findings 6 to 8).
