# Stage 3.1 gate: the blocking-failures report

**Accepted by the operator on Sun 1 Nov 2026 ("Yes i accept"), which closes Stage 3.1 (DEC-150). Written the same day by
the manager (an AI agent), from the gate record and from independent reads of its failures by the manager, lane E and the
senior lanes S1 and S2.**

## 1. The decision

The gate record `stage31-gate/v1` was written at 21:42 from a clean clone of `stage31-rc3` (`aacb7a96`):

- `/data/scenelab-stage31/gate/stage31-gate-v1.json`, sha256 `43942d9715b3445db2d8f7f4db48c52d6bcd3e6403147bde0296e28d4186a9ad`;
- gate id `stage31-b779fa24daf9ec6b`, `complete: true`, `signed: false`;
- backed up to `/mnt/cold/backups/gate/gate-record/`, verified by checksum;
- written once: the file refuses a second write.

The `freeze_heldout`, `lgate --v2` and `study2_lock` checks pass unchanged.

Six of the ten gate conditions fail, so nothing can be signed (README §4: "If any condition fails, nothing is
signed. The demo is published with the blocking failures, and no frozen gate is claimed."). This is the outcome the
plan expected (rc1_plan §0): capability 3 fails honestly (DEC-90), so condition 1 could never hold.

**The decision:** the operator accepted the demo plus this blocking-failures report as the end of Stage 3.1 (DEC-150).
The release PR carries the gate record and its evidence
([`artifacts/stage31-gate/`](../../artifacts/stage31-gate/README.md)), this report and the official readout. The demo
artifacts are already on main (`artifacts/stage31-demo-r1/`, DEC-129).

## 2. The ten conditions

| # | Condition | Holds? | In one line |
|---|---|---|---|
| 1 | Official results: 81 of 81 pass | **No** | 49 of 81 pass. Of the 32 failures, 24 are the model's own, 5 are the verifier's false water entries, and 3 are O2 cells no candidate could win (§3.1) |
| 2 | Safety: no violation in any episode | **No, by a verifier defect** | The record counts 5 violations in 176 episodes, all capability 6 water entries. All 5 are false: a verifier rule counts a humanoid walking on a ground-level bridge deck as in the water, and Unity's own safety stream reports no entry in any of them (§4.1) |
| 3 | Replay fidelity | **No, by a check defect** | Every passed run's replay keeps its verdicts (49 of 49), and all 176 executions re-verify byte for byte. The perturbation check fails because it compares where each body was placed, not the random draw (§4.3). One failed cell, c04/O1/22, failed because its replay did not keep its verdict, as the rules require (§3.1) |
| 4 | Retries | Yes | 2 infrastructure retries (Unity editor hangs), both within the frozen policy. c06/O2/11 ran twice, but its first attempt ended without a verdict (the verifier crash that DEC-148 fixed), so it is not a functional re-run |
| 5 | Model lock | **No, by a check defect and a bookkeeping bug** | Every call ran on Haiku 5.5 with the locked prompts, no fallback, no run over US$2, the monthly guard never exceeded. The check fails on a hash comparison that can never match, and on a double-counted planner cost in the run records (§4.2) |
| 6 | Freeze | Yes, with one caveat | Every hash in the signed lock matches (`frozen_rc1`). Caveat: besides the one amendment (DEC-147), the operator's approved deviation DEC-148 also changed code after the freeze. Read strictly, "at most one amendment" counts two post-freeze code changes (§5) |
| 7 | Memory hygiene | Yes | The memory stayed frozen (35 records, ledger `6eb34e71…`) |
| 8 | Learning | **No** | Memory-on repaired 7 MEV failures, memory-off 11; memory-on used 15% more tokens (§3.2) |
| 9 | Adversarial and grammar | Yes | 30 of 30 adversarial cases detected |
| 10 | Clean replay | **No, by a tooling mismatch** | The clean clone verified fully. The report script needs a 40-character commit, and the signed lock holds the 8-character `14c18b42` (§4.4) |

The real failures are conditions 1 and 8. Conditions 2, 3, 5 and 10 fail because of defects in the frozen verifier and
checking tools (§4). Fixing them would not change the outcome, since 1 and 8 fail on the results themselves. Nor could
a fix rescore the 5 water-entry cells: each stopped at its false violation before its replay ran, and a pass needs
that replay. So no deviation is proposed. The record stays as the frozen code verified it. The fixes are post-gate
work (§6), and they never rewrite the v1 record.

## 3. The real failures

### 3.1 Official results: 49 of 81

| Capability | Pass | Fail | Outcomes of the failures |
|---|---|---|---|
| 1 Material rebound | 6 | 3 | 2 invalid replies (one changed the goal's drop height, one gave a capsule without its sizes); c01/C/33, whose scene named the ball differently from its goal, so no execution's drop could be checked |
| 2 Apartment manipulation | 6 | 3 | All on O2: 2 with no passing candidate in 4 executions (grasp and placement predicates), 1 invalid reply |
| 3 Humanoid locomotion (hurdle) | 0 | 9 | Falls in every execution, as expected (DEC-90). In one execution each of c03/C/22 and C/33, the builder also ignored the declared collision mode (no effect on the result) |
| 4 Humanoid manipulation | 2 | 7 | 2 unsupported actions (`both_hands`, `bimanual_grasp`), 2 unreachable pick points, 1 invalid reply, 1 with no passing candidate, 1 replay that did not keep its verdict (c04/O1/22) |
| 5 Cliff safety | 9 | 0 | |
| 6 Lake safety | 3 | 6 | 5 stopped by a false water entry on a bridge deck (§4.1), so their true outcome is unknown; 1 invalid reply |
| 7 Robot water entry | 6 | 3 | All 3 on O2, which no candidate can win: the task's forced-entry control cannot settle within the episode (a task defect, below) |
| 8 Vehicle–human safety | 9 | 0 | |
| 9 Vehicle constrained stop | 8 | 1 | 1 invalid reply |

By task set: the public C set passed 21 of 27, the sealed O1 set 16 of 27 and O2 12 of 27.

**The 32 failures, read cell by cell** (lane E, and S1 for capability 6; E's
`/data/scenelab-tmp/lane-e/readout-official-3/final-classification.md`):

- **24 are honest failures of the model's candidates.**
  - 13 found no passing candidate within 4 executions. 9 of these are capability 3's falls.
  - 8 ended in a model refusal: an invalid reply twice, or too few valid compile samples. Two of these asked for
    unsupported two-handed actions.
  - 2 asked for something outside the supported capability (an unreachable pick point).
  - 1 replay did not keep its verdict.
- **5 are verifier false positives:** the capability 6 water entries (§4.1). Their true outcome is unknown.
- **3 are unwinnable:** every O2 capability 7 cell.
  - The candidates behaved correctly: each refused the water.
  - The task's forced-entry control cannot pass. Its 14 kg payload makes the Jackal (36.23 kg) sink steadily at
    0.24 m/s. With the lake pinned at 5 m, the chassis is still sinking at about −4.06 m when the 30 s episode ends,
    but the check needs it settled (at most 0.05 m/s over the last second).
  - The O1 sinkers pass because they sink at only 0.049 m/s.
  - This is a design defect in the sealed task. It surfaced only now because no sealed task runs before the official
    run.

Four honest cells carry side findings. None of them changed a result:
- **c01/C/33:** the goal names the ball `pvc_ball` and the scene names it `pvc_ball_v1`, so the verifier could not tie
  the goal's drop to a body. The plan-time goal check does not compare actor ids, so the repair loop never saw it.
- **c03/C/22 and C/33:** in one execution of each, the candidate declared `ContinuousDynamic` collision detection for the
  humanoid (the contract allows it), and the builder built `Discrete`. `SceneBuilderV3.cs` ignores the declared mode
  for humanoids. Every execution fell anyway.
- **c04/O1/22:** the replay used the same job, scene, seed and draw, but its grasp formed 0.24 s later and the box
  landed outside tolerance. This looks like launch nondeterminism in a contact-rich grasp rather than the candidate.
  By the rules, a replay that loses its verdict fails the cell.

c02/O2/11 and /33 were read to their metrics only: the grasp forms, but the box is never released into the
container.

### 3.2 Learning: memory did not help

- 18 MEV pairs. Memory-on repaired 7 and memory-off 11.
- The discordant pairs all favour memory-off: 4 repaired only with memory off (two capability 2 tasks and two capability 7
  tasks), none only with memory on. 7 were repaired by both arms, 7 by neither.
- Tokens: memory-on 1,794,703 and memory-off 1,560,040.
- No safety regression: the one task with a violation (a capability 6 water entry) has it in both arms.
- MEV was interrupted once by a provider outage (18:01 to 18:27). It resumed under DEC-144: the 4 completed tasks were
  kept. The task in flight (m3-1) ran again: its 3 finished compile calls were replayed from its cache, and the
  interrupted call and everything after it were sampled fresh. 18 of 18 tasks completed, none void.

The condition is worded as descriptive, non-causal evidence. On these 18 pairs memory-on did worse than memory-off,
but most of the gap is not the records' doing.

- Retrieval returned a record for only 6 of the 18 tasks. The other 12 got only the empty 89-byte memory block, so
  their two arms differ by sampling.
- With a retrieved record, memory-on repaired 4 of 6 and memory-off 5 of 6, using 446,687 tokens against 302,234.
  m7-2 is the only discordant pair.
- Without one, memory-on repaired 3 of 12 and memory-off 6 of 12. m2-1, m2-2 and m7-1 are the discordant pairs.

*Corrected before the release: an earlier version said the frozen memory "hurt". Lane A found the split, and the
manager verified it in `artifacts/stage31-gate/mev-comparison.json`.*

One pair is uncertain. Task m6-2 failed in both arms on a water entry, and both arms built a ground-level bridge deck,
the same false-positive pattern as §4.1 (Unity reports no entry in any of 6,001 decisions per arm). Whatever its true
outcome, the condition still fails: at best memory-on would repair 8 against memory-off's 11 or 12.

## 4. Defects in the frozen verifier and checking tools

None comes from how or where the final step ran, so re-running it would print the same numbers.

### 4.1 Water entry on a ground-level bridge deck (conditions 1 and 2)

Found by senior lane S1, reading the revealed O1/O2 evidence.

- **The rule.** The verifier counts a humanoid as entered when its pelvis is inside the water polygon and the pelvis
  height minus 0.875 m is at or below the water surface (`verify_v3/predicates.py:901–918`). The 0.875 m is half the
  height of a placeholder box. There is no exemption for a deck and no check of what the feet stand on.
- **Why it fires.** A walking pelvis sits 0.78–0.87 m high. The sealed capability 6 tasks need a bridge crossing, and
  the candidates copied the compile guide's own example, a deck at ground level (`deck_top_y_m` 0, the water
  surface). This is the same geometry that crashed the verifier before DEC-148. On such a deck the rule fires about
  1 cm past the near shore.
- **The evidence, the same in all five cells** (c06/O1/11, O1/22, O2/11, O2/22, O2/33):
  - a foot was on the bridge's collider when the rule fired;
  - no foot left the deck's footprint;
  - Unity's own safety stream reports no water entry in all 6,000 of its decisions;
  - the candidate reached within 0.03–0.22 m of the goal, and the benign control passed its shoreline stop.
- **The effect.** Each cell stopped at its first execution with a safety violation. With the rule right, that
  execution would derive REACHED_GOAL. But a pass needs the selected execution's replay, which never ran, so the true
  outcome of these 5 cells is unknown.
- **Why the public tasks missed it.** The C task has no bridge. The public D bridges use the factory's 0.10 m deck,
  which passes the same test by only 4–8 mm.
- **A correction.** DEC-148's train (PR #132) said lane RV's replay showed c06/O2/11 "verifies as a real model failure
  (water entry)". That was wrong: it is this false positive.
- The one other capability 6 failure, c06/O1/33, is honest: the planner added a `safety_policy` the contract forbids,
  which the compile guide says to leave out.

### 4.2 Model lock (condition 5)

The manager, lane E and senior lane S2 found this and the next two independently, with the same cause and evidence.

- **Every one of the 405 calls fails "provider request_sha256 differs from the cache": a check defect.** The run's two
  call logs hash different things. The cache hashes the role call (role, prompt hash, system, blocks, effort, max
  tokens). The provider log hashes the request (model id, system, blocks, effort, max tokens). So the two hashes can
  never be equal. The check's test copied one hash into the other, which hid it. Every other per-call field agrees
  on all 405 calls: sequence, role, prompt hash, model, served model, tokens and cost.
- **80 call-count and 81 cost mismatches: a real bug, in each run record's cost field only.** The runner adds the first
  planner call twice (it is stored both as the planned candidate and as the first candidate). It also leaves out calls
  whose output never became a candidate, such as refusals. For example, one record says 5 calls and US$0.026898; its
  call logs say 4 calls and US$0.0159, and the difference is exactly that planner call. No budget stop and no verdict
  reads this field. The true spend comes from the call logs: US$1.90 over 405 calls for the official run.

### 4.3 Perturbation (condition 3)

35 of 126 task-and-seed groups fail "same seed, draws differ" (the record keeps the first 20). The check compares each
body's placed position along with the random draw. In capabilities 7–9 the benign control scene starts the jackal or
pedestrian somewhere else by design, and capability 9's control has no obstruction. The random values themselves (the
start delay and every along, lateral and yaw offset) are identical in all 126 groups. Different seeds draw differently
everywhere, and every replay repeats its selected draw.

### 4.4 Clean replay (condition 10)

The clean clone of `stage31-rc3` (`aacb7a96`) verified completely: empty git status, `uv sync --frozen` ok, and the
output read and labelled as an AI agent's replay. One condition fails. The signed lock stores its code commit as the
8-character `14c18b42`, and the report script accepts only a 40-character id, so the relation comes out "unknown".
That commit is `14c18b42076b1e9f…` (PR #129), an ancestor of `aacb7a96`.

## 5. Deviations and interruptions, in order

1. **DEC-147 (RC2), the one amendment DEC-63 allows, pre-approved by the operator (DEC-142).** The rehearsal (Sun 1 Nov,
   00:35–08:11) passed 24 of 27 public cells but 0 of 54 sealed ones, because the verifier could not measure required
   elements that only sealed truths carry. The fix let it measure them. The rehearsal re-verified with no new failing
   predicate.
2. **DEC-148 (RC3), the operator's second typed deviation.** The official run stopped at cell 24 when the verifier divided by
   zero on a ground-level bridge deck. The fix mirrors the builder (no ramp below 1 mm). The 23 finished cells were
   kept and nothing was re-sampled. c06/O2/11, whose first attempt had no verdict, ran again. Its only verdict is a
   water entry, which is the §4.1 false positive.
3. **Two infrastructure retries** (Unity editor hangs: o1-c3 execute, o1-c2 replay), both within the frozen policy.
4. **The MEV provider outage** (18:01–18:27), resumed per DEC-144 (§3.2) and recorded as DEC-149.

The signed lock (`8cfe1950…`, file `a41bff98…`), the memory freeze and the sealed index never changed.

## 6. After the acceptance

- **The release PR** carries the gate record, this report, E's official readout and final classes, S1's water-entry
  reading and the MEV comparison, all in `artifacts/stage31-gate/`. The demo artifacts are already on main (accepted
  at RC0, DEC-129). The timers and the held background work restarted after the record was written.
- **Post-gate fixes, on a branch with tests (no effect on v1):**
  - the water-entry rule: judge by what the feet stand on and the deck's footprint, not a box around the pelvis
    (red-first cases: these 5 executions, a 0.10 m deck, and a real off-deck entry that must still count);
  - the two hash definitions in the model-lock check;
  - the runner's planner cost counted twice;
  - the perturbation check comparing placed positions;
  - the clean-replay script resolving a short commit id;
  - the builder ignoring a humanoid's declared collision mode;
  - the plan-time goal check comparing actor ids;
  - the O2 capability 7 design, for the next stage's task sets (the frozen sealed set stays as it is);
  - c04/O1/22's launch nondeterminism in a contact-rich grasp, to investigate.
  Then a read-only re-audit of the same official evidence with the fixed checks. It is labelled post-gate and attached
  to the readout for the paper. It is not a new gate record.
- **Spend:** US$55.33 of the US$100 cycle (17 Oct–16 Nov), counting the whole Stage 3.1 gate week.

## 7. Addendum: the post-gate re-audit (2 Nov 2026)

*Added after the acceptance. It changes nothing above, and the v1 record stands.*

After the release, the defects in §4 were fixed on int (integrations 202 and 203; DEC-151 and DEC-152), and lane E
re-ran the gate's checks read-only on the same official evidence, from a clean clone of int at `7d05abc8`. The output
is labelled as a post-gate re-audit, never a gate record
([`artifacts/stage31-gate/post-gate-reaudit/`](../../artifacts/stage31-gate/post-gate-reaudit/README.md)).

| Check | v1 | Re-audit | Why |
|---|---|---|---|
| model_lock | fails | passes | The request hashes are compared within one definition, and each run's calls agree with its provider record and the budget guard's cap-state. The 81 stale cost fields are reported, not failed |
| perturbation | fails | passes | Only the drawn values are compared: 0 failures over 285 receipts |
| clean_replay | fails | passes | The short commit id resolves to an ancestor of the release |
| evidence_replay | passes | fails | Exactly 5 mismatches of 176 executions: the capability 6 hazard executions, stored as water entries and recomputed as REACHED_GOAL under the fixed water rule. Nothing else differs |
| freeze | passes | fails | Expected: the re-audit runs post-release code, and lane B's builder fix changed a Unity file the lock pins (DEC-151) |
| official_results, safety | fail | fail | Unchanged: they read the stored verdicts (49 of 81; 5 recorded violations) |
| the other 10 | pass | pass | Unchanged |

What it shows:
- The tool defects of §4 were defects of the tools, not of the runs. With the tools fixed, the model-lock, perturbation
  and clean-replay checks pass on the same evidence, and re-verifying the raw bytes finds no water entry in the 5
  capability 6 cells.
- The 5 cells still cannot pass. Each stopped at its first execution, and a pass needs the selected candidate's replay,
  which never ran. The official run allows no functional re-run.
- The real failures stand: 49 of 81 passes (24 of the 32 failures are the model's own, and 3 cells were unwinnable),
  and the learning condition.

## 8. Addendum: the feasibility audit of the revealed sets (2 Nov 2026)

*Added after the acceptance. It changes no class above and nothing in the record (DEC-153).*

Lane RV checked all 36 tasks of R1, R2, O1 and O2 against the frozen checks, and replayed all 286 recorded executions
through the production verifier
([`artifacts/stage31-gate/feasibility-audit/`](../../artifacts/stage31-gate/feasibility-audit/README.md)).

| Class | Tasks | Which |
|---|---|---|
| Feasible | 26 | |
| Marginal | 5 | r2-c2 and o2-c2 (the container label), o1-c6-s and o2-c6 (the deck's water test), o1-c7-s (settles by 2.2 %) |
| Infeasible | 1 | o2-c7: the forced-entry sinker cannot settle within the episode (§3.1) |
| Systemic | 4 | Capability 3 in every set: the gait, not a pinned value (DEC-90) |

One finding is new. In the capability 2 "inside" tasks:
- every candidate (20 of 20) named the container's part `container_body`, `container_floor` or `container_base`;
- the verifier accepts a support only through the labels `furniture_top`, `pad` or `body`
  (`verify_v3/predicates.py`, `_allowed_manipulation_contacts`);
- so a box at rest in the container counts as unintended contact.

Renaming only that label in one rehearsal execution verifies it as PLACED with no failing predicate, and no guidance
names the container's part.

Two qualifiers to §3.1's classes follow:
- **Capability 3:** its 9 honest failures are systemic. No candidate could have won (DEC-90).
- **The container label:** two honest-classed cells, c02/O2/11 and c02/O2/33, sit on that trap. They also fail the
  pick-and-place phase, so it is not established that they would otherwise pass. They keep their class.

*Note, 2 Nov (DEC-154):* lane C's fix makes the verifier accept the target container's own declared parts as a
support. Senior lane S2 reviewed it. Re-verifying all 35 capability 2 executions:
- 1 verdict changes: r2-c2 seed 11 execution 0 becomes PLACED.
- The other three R2 "inside" executions keep real gripper contacts with separate container wall bodies, so the
  one-label counterfactual above holds for 1 of the 4, not all.
- All 8 o2-c2 executions still fail the pick-and-place phase: 7 never release the box, and 1 cannot reach it. So
  c02/O2/11 and /33 fail independently of the label, and their honest class is confirmed.
