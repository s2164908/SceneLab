# Project status

[Home](../README.md) · [How it works](HOW_IT_WORKS.md) · [Visual guide](VISUAL_GUIDE.md) · [New team guide](NEW_TEAM_GUIDE.md) · [FAQ](FAQ.md)

- **Last reviewed:** 26 November 2026
- **Statements:** as of the paper draft of 26 November 2026

This page is a plain-language snapshot. It is reviewed at major project gates, not after every internal change. It states results in words, without counts, until the paper is published.

## In one sentence

The verification study has finished its experiments, and the paper, which tests one scene checker with seeded faults, a census of generated scenes, and rebuilds, is being completed.

## Milestones

| Milestone | State | What it means |
|---|---|---|
| Stages 1 to 3 | Closed · 1 November 2026 | The earlier prototype, its benchmarks, and the retired Stage 3 studies. See the [project history](history/README.md) |
| Registration | Complete | The seeded-fault and rebuild plans were registered before the runs they govern |
| Experiments | Complete | The mutation batch and the rebuilds before and after the object-order fix have run |
| Added analyses | Complete | The split of matched detections by layer and the census of stored generations, both added afterwards |
| Authors' check | Complete | One author checked a sample of the census runs on fixed questions; it is in the paper |
| Paper | Written; not submitted | The project concluded in December 2026 |

## Results so far

All results come from one system, one generation model, and simulation only, and are descriptive.

### RQ1 Seeded faults: which does the checker detect, and at which layer?

- Most seeded faults were caught by the pre-engine checks, before the engine ran. Faults in declared hazards, which delete or move them, make up most of the seeded faults and dominate the score.
- Every seeded scene fault that reached the engine was failed, but often through a check that does not target the fault. None of the faults that move a vehicle off the carriageway was matched.
- Mutants that break general site rules were matched only before the engine; some that reached it passed.
- No equivalent mutant caused a false alarm. This is a weak test, because each is built from the same values as its parent.

### RQ2 Observed faults: why did faults in generated scenes pass?

- The census rules look for two kinds of fault seen in scenes the model generated. In one, the model started the vehicle off the carriageway. In the other, laydown tables kept the template's 8 cm platform height.
- Neither kind was caught. The checker passed the off-carriageway scenes and most of the undersized tables that reached the engine; the rest failed through checks that do not read the table height. It has no predicate on the vehicle's position relative to the carriageway or on an unstated table height, so it misses both by construction.
- The aggregate mutation score did not show these gaps: the carriageway is in neither the planner's input nor the specification, and no operator seeds an unrealistic size.
- One author checked a sample of the census runs on fixed questions, from a top view and a fact table of each run, without seeing the rules' classification. The answers agreed with the rules: a check of the rules' reading of the values shown, not of an independent truth, and mostly on runs in which a rule had found a fault. This was the authors' own check: one rater, not an independent expert, and not blind to the hypotheses.
- Most of the author's other notes hold in the specification or the built scene, and some describe faults that neither census rule looks for. These notes enter no rate.

### RQ3 Rebuild stability: does a verdict stay the same when the scene is rebuilt?

- Before a fix that writes the objects of the scene file in a fixed order, some accepted humanoid scenes changed verdict when rebuilt. After the fix, none did, on this machine and runtime.
- In the one scene investigated, the order of the humanoid's joints in the scene file changed the simulated trajectory.
- Some vehicle scenes still gave different trajectories from identical scene files after the fix. That was not investigated.

## What is still open

- **Final wording.** The statements on this site will be checked against the final paper before publication.

## What is not established

- That a scene which passes the checker is correct. The seeded faults cover one registered batch of fault types, and only some failure classes have scored mutants.
- That the census describes anything beyond this one system.
- That agreement across rebuilds makes a verdict correct. The fix imposes one order; it does not make the verdict right.
- That the results transfer to real robots or real sites.
- That the controllers would behave the same with perception, occlusion, or sensor noise.
- That the scenes look realistic to people. No independent expert adjudicated any run; the authors' check answered fixed questions about a sample of the census runs.
- That several AI agents are better than one. This study does not compare ways of generating scenes.

## Maintenance rule

At each major gate, the project owner or delegate checks this page against the private status record and the paper draft. They update:

- the review date;
- the date of the paper draft the statements come from;
- the milestones;
- any limitation that changes the meaning of a claim.

The site never promises more than the paper. Raw evidence, registration text, unpublished counts, and private repository identifiers stay private.
