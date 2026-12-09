# Next-stage memory: a Recursive Self-Improvement design (DRAFT)

**Status:** an editable design note, drafted by lane A (an AI agent) on 31 Oct 2026 for the manager. It decides nothing. The operator asked that "the memory should follow Recursive Self-Improvement ideas" and chose the **next stage and the paper**, not the current gate (DEC-145). Stage 3.1 keeps its frozen memory: the system's own verified repairs, with the adapter fix of DEC-144. Nothing here may touch the Stage 3.1 lock, the sealed sets or any counted run.

**No result exists for anything below.** Every number is either a Stage 3.1 fact with its source or marked *to decide*.

## 1. Goal, and what changes

**Today (Stage 3.1, [`memory_v1.md`](../stage31/memory_v1.md)).**
- A ledger of validated repairs: each record holds task features, a failure signature, a typed cause, the repair as typed patch operations and the recomputed verdicts before and after. It holds no model text.
- The ledger is frozen once, at RC1, as a hash and a manifest, and is read-only during every counted run. The counted rehearsal and official runs do not use it; only the memory comparison (MEV) does.
- Retrieval is a capability filter, a Jaccard similarity over signatures plus a feature distance, abstention below a threshold and the top four records, rendered into one block placed after the planner's catalogue block and after the evolution step's evidence block.
- It is evaluated once: 18 paired tasks, memory on against memory off, descriptive and non-causal (gate condition 8).

**What this is not:** it does not learn *how to use* its records, it does not abstract them, it does not forget, and it is measured at one point in time.

**The goal of the next stage:** memory that improves itself over **repeated rounds**, where each round (a) is evaluated on a **frozen snapshot**, (b) turns verified repairs into **distilled lessons**, and (c) is steered by a **meta-level** that learns which lessons help. The question the benchmark can then answer is empirical: *does the system get better at repairing failures it has not seen, round after round, without leaking the evaluation and without losing safety?*

**Scope of "recursive" (to decide, see section 6).** The proposal improves the *content and retrieval policy of the memory* from the system's own verified experience. It does not update model weights, and it does not rewrite the pipeline's code or prompts. That separates it from work that rewrites an agent's scaffold or code (STOP, ADAS, Gödel Agent, Darwin Gödel Machine; section 7), and it keeps every round auditable with the benchmark's existing verifier.

## 2. Design

### 2.1 The round
A round `k` starts from the frozen snapshot `S_k` (`S_0` is the Stage 3.1 ledger, or the empty ledger as a control).

1. **Use.** The pipeline runs a *development* task set with `S_k` read-only (retrieval and injection as today).
2. **Harvest.** Every evaluation whose evolution step turned a failing candidate into a passing one yields a repair event. As today, an event is ingested only if its verdicts before and after recompute from raw bytes.
3. **Distil.** A distiller turns events into **lessons** (below). Distillation is a model call with a typed output, never free text.
4. **Validate.** A lesson is admitted only if it passes the *replay test*: applied to the event it came from, it reproduces the repair, and applied to that capability's benign control, it breaks nothing. This is the analogue of the "gates before and after recompute" rule, one level up.
5. **Credit and prune (meta-level, section 2.3).**
6. **Freeze.** The admitted set becomes `S_{k+1}`: an append-only, hash-chained manifest (the hash of the previous snapshot is part of the next), mode 0600, with a leakage audit (section 3) run on it.
7. **Evaluate.** A paired comparison on **fresh** failures (section 4) decides whether `S_{k+1}` is *promoted*; if not, the system stays on `S_k` and the round is recorded as a rejected candidate. A snapshot is never edited after its freeze.

**Online accumulation, per-round freezes.** Within a round the ledger may keep accumulating events (append-only), so nothing is lost, but no evaluation ever reads a growing ledger: evaluation reads only frozen snapshots. This is the one rule that keeps the measurement honest.

### 2.2 From records to lessons
A *record* is what is stored today: a concrete diff for one failing scene. A **lesson** is a bounded generalisation of one or several records:

| Field | Meaning |
|---|---|
| `trigger` | the failure signature (sorted failing predicate ids plus metric bins) it applies to, and the capability |
| `condition` | the scene features under which it applies (a typed predicate over the same normalised features retrieval already uses), and the ones under which it must not |
| `operator` | the repair as a parameterised typed patch (a pointer, an operation and a value *rule*, such as "set /x to the goal value plus a margin"), not a copied value |
| `rationale` | one sentence from a closed vocabulary of causes, no free text |
| `evidence` | the ids of the records that support it, and the replay-test result |
| `scope` | the capabilities and actor families it has been validated on, so that it is never applied beyond them |

Why this matters in Stage 3.1's own terms: 12 of the 14 Stage 3.1 repairs were whole-object diffs of 0.9 to 2.7 kB, which did not fit the rendered block, so the memory-on arm would have shown **empty memory** for most capabilities until the adapter was changed to emit leaf diffs (DEC-144). A lesson is *designed to fit*: it is small by construction, and its fit is tested at admission (section 3.2).

### 2.3 The meta-level: credit assignment and pruning
The meta-level decides which lessons stay. It must work with very little data (tens of events per round), so it is deliberately simple and conservative.

- **Credit.** Each use of a lesson in a round is logged (which lesson was injected into which evaluation). A lesson's credit is built from *paired* outcomes: the same failing candidate repaired with and without the lesson in the block (the MEV pairing, per lesson, on development tasks). Credit is a count of discordant pairs, never a regression coefficient.
- **Prune.** A lesson is dropped when it has been retrieved enough times to be judged and its discordant pairs do not favour it, when a smaller or more general lesson covers the same events, or when the block budget forces a choice (highest credit first, ties broken by hash as today).
- **Merge.** Lessons with the same trigger and operator are merged and their evidence is united.
- **Exploration.** A small share of the block (to decide) may carry lessons with no credit yet, so that new lessons can earn some. Which ones is a seeded, logged choice.
- **What the meta-level never does:** it never reads sealed data, never sees the verifier's thresholds as lesson content, and never changes the retrieval *similarity* or the block order without a pre-registered change (section 4.3).

## 3. Safeguards

### 3.1 The sealed firewall, every round
- **Ingestion rule unchanged.** Records and lessons come only from development tasks (D, D-fail and the next stage's own development sets). Never canonical, rehearsal, official or comparison tasks, never their results, never the Opus reference runs.
- **A fresh evaluation set per round**, written by the isolated author (RV's role) from the grammar page alone, sealed, and revealed only after the round. A set is never reused for a second round's decision.
- **A leakage audit on every snapshot**, run by the holder of the sealed sets, with counts and hashes only. DEC-143's reading is the template: the leakage tests are **identity and wording** (task-hash equality and eight-gram overlap against the sealed sets), and coarse matches (feature vector, layout hash) are *disclosed as counts* and not treated as leakage, because sealed tasks share canonical per-capability scenes (at Stage 3.1's freeze, 152 coarse matches against 0 identity and 0 wording matches). Lessons make the coarse matches likelier, since they generalise; the next stage must therefore decide *in advance*, per round, which coarse matches are tolerated (section 6).
- **Class-held-out evaluation (to decide).** In Stage 3.1 a comparison task is a different *instance* of a failure class the ledger already holds, by design. For a recursive study that is too easy: the evaluation should also include classes the lessons were never distilled from, so that "learned the class" and "learned to repair" can be told apart.

### 3.2 The block budget and retrieval (DEC-144's lesson)
- The rendered block has a hard budget of **600 tokens**, as `memory_v1.md` specifies. The operator approved "Count tokens" under DEC-144, so the renderer enforces tokens; a 600-byte bound is kept only as a recorded fallback.
- **A lesson that cannot be rendered inside the budget is not admitted.** The admission test renders it and counts. A record or lesson that never fits is silently empty memory, which is the failure DEC-144 fixed for the Stage 3.1 records.
- A render audit like the Stage 3.1 one runs on every snapshot: no policy threshold values (such as the cliff stop distance), no identifiers of public tasks, and every block parseable. A reviewed exemption list stays explicit.
- Retrieval keeps its Stage 3.1 form (capability filter, similarity, abstention, top four) in the first rounds. Changing it is a separate, pre-registered experiment, so that a gain cannot be attributed to the wrong change.

### 3.3 Safety and non-regression
- A lesson may only edit planner-owned values, as the evolution step may today. It can never change a safety policy, a goal-bound value or a verifier input; the goal-obligation guard still refuses such a scene before any simulation.
- A snapshot is promoted only if it shows **no safety regression** in its paired comparison (any task where memory-on has a violation that memory-off lacks), and only if it repairs at least as many failures as the previous snapshot on the same fresh tasks. Otherwise the round is rolled back and recorded.
- Snapshots are immutable and hash-chained, so any round can be re-run from its inputs.

### 3.4 Cost
Measured Stage 3.1 figures, to scale from: the Haiku subject costs about US$0.023 per evaluation on average (p95 about US$0.047), the memory comparison of 36 runs is about US$1.2 (p95 about US$2.1), and the cycle's cap is US$100 (lane A's projection of 31 Oct). A round adds *distillation* calls and *per-lesson* paired runs; their cost is **not measured** and is to be estimated in a pilot before pre-registering a round budget. Tokens are accounted as in MEV (every call, retries included, with a worst-case bound for a missing usage record). Worker time is the binding resource, not money: one Unity at a time.

## 4. Evaluation

### 4.1 Per-round paired comparison
Each round runs a MEV-style comparison on fresh tasks: the same frozen failing candidate executed once, then two arms from identical evidence, a seeded coin for the arm order, at most three evolution rounds per arm, stopping at the first pass, and the same definitions of *repair*, *safety regression* and *tokens*. Three arms are worth the cost when affordable: **empty memory**, **the previous snapshot `S_k`**, and **the candidate `S_{k+1}`**. Void tasks are recorded with reasons, never dropped.

### 4.2 Learning curves
Across rounds the study reports, per snapshot: repairs per fresh task, tokens per repair, retrieval hit rate and abstention rate, the number and age of surviving lessons, lessons pruned, and the leakage counts. The curve is the result; a single p-value is not. Rounds are few (the first study may have three to five), so claims stay descriptive and are about the *direction and size* of the change, with the discordant pairs shown.

### 4.3 Pre-registration per round
Before a round's data exist, a short document, hashed and committed, fixes: the snapshot under test and its hash; the fresh task set's hash; the arms; the metrics and the promotion rule (section 3.3); what may change in this round (one thing: distillation, credit rule, pruning rule or retrieval) and what may not; the budget and the stopping rule. A change made after seeing a round's data is a deviation, recorded as such. This is DEC-63's discipline applied per round.

### 4.4 Ablations that make the claim meaningful
Raw records against distilled lessons; pruning on against off; credit-based pruning against random pruning at the same size; a snapshot built from another system's repairs against the system's own. Without these a gain cannot be attributed to the recursive part.

## 5. Staging (a proposal)
1. **Pilot, worker-light.** Distil lessons offline from the 14 Stage 3.1 repair events and the Stage 2 records; check fit, the replay test and the render audit; no new Unity runs.
2. **Round 0.** Evaluate `S_0` (the Stage 3.1 ledger) against the empty ledger on class-held-out fresh tasks: the baseline of the curve.
3. **Rounds 1 to n.** One change per round, each pre-registered.
4. **Report.** The curve, the ablations and the audit counts, in the paper's next version.

## 6. Open questions
1. **What is recursive?** Only the memory's content, or also its retrieval policy, the distiller's prompt and the credit rule? Each extra level multiplies the surface that needs its own audit. This note proposes content first.
2. **Can a model distiller be trusted?** The replay test checks that a lesson reproduces its own repair, not that it generalises. Is a held-out replay (apply it to a *different* event of the same class) required before admission?
3. **Credit with tiny n.** A round gives tens of pairs. How many discordant pairs justify pruning, and how do we avoid pruning a lesson that is rarely retrieved but valuable?
4. **Leakage that generalises.** Lessons are broader than records, so feature-vector matches against sealed sets will rise. What is the tolerated level, and is a lesson-level overlap test (not only task-level) needed?
5. **Non-stationarity.** Fresh task sets per round are written by the same author from the same grammar, so they drift together; how is round-to-round difficulty held fixed?
6. **Over-fitting to the seeded classes.** D-fail classes are finite and hand-made. Is a gain on them a gain at all, or only that the system learned the list?
7. **Cost of a round.** Unmeasured (section 3.4). Is a round affordable more than a few times in one budget cycle, and is worker time or money the limit?
8. **Safety of the loop.** The loop must not be able to turn a verifier threshold into lesson content or learn to fit the fixed phrasing of the evaluation. Is the forbidden-content list enough, or does the distiller need an adversarial check?
9. **Relation to the sealed sets.** Never reusing an evaluation set is expensive; what is the smallest design that keeps rounds independent?
10. **Terminology.** "Recursive self-improvement" often means a system that modifies itself without bound. This design is a bounded, audited, round-by-round version. The paper should say so plainly and claim no more.

## 7. Related work (each checked on its arXiv abstract page or its DOI record on 31 Oct 2026)
- **Reflexion** stores verbal reflections in an episodic memory so that a language agent does better on the next attempt, without weight updates (Shinn et al., NeurIPS 2023).
- **ExpeL** gathers experiences from training tasks, distils them into natural-language insights and uses both at inference, with performance improving as experience accumulates (Zhao et al., AAAI 2024). It is the closest to the *distil* step here.
- **Voyager** keeps a growing library of reusable code skills with an automatic curriculum and an iterative prompting loop (Wang et al., arXiv 2023).
- **STOP** (Self-Taught Optimizer) runs a seed improver program on itself to produce a better improver, with the language model unchanged, so the authors note it is not full recursive self-improvement (Zelikman et al., COLM 2024).
- **ADAS** (Automated Design of Agentic Systems) has a meta agent write new agents in code, using an archive of earlier discoveries (Hu et al., ICLR 2025).
- **Gödel Agent** lets an agent rewrite its own logic from high-level goals (Yin et al., ACL 2025).
- **Darwin Gödel Machine** modifies its own code and keeps changes that an empirical benchmark check supports, in a growing archive (Zhang et al., arXiv 2025).

What these have in common with this design: self-generated experience, an archive, empirical acceptance. What differs: they mostly improve a *scaffold or code*; this design improves a *bounded memory*, and puts the evaluation behind a sealed firewall with a per-round leakage audit and a pre-registered paired comparison, which Stage 3.1 already provides. The bibliography entries are in `paper/overleaf/references_extra.bib` (keys `r-reflexion`, `r-expel`, `r-voyager`, `r-stop`, `r-adas`, `r-godel`, `r-dgm`), each with its source and confidence.
