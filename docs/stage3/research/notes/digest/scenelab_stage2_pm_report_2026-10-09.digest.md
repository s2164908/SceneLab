# DIGEST: SceneLab PM status review, 09 Oct 2026 (main @ 68080cf)
Full note: `notes/scenelab_stage2_pm_report_2026-10-09.md`. Source: `SceneLab_Project_Manager_Report_2026-10-09.pptx` (text in `sources/scenelab_pm_report_2026-10-09_text.txt`). Most recent snapshot; DEFINES "Stage 1"/"Stage 2". Stage 3 must assume X1-X6 closed.
Labels: [V] = stated in the PM deck (author-reported); [I] = inference made in the note; [D] = my digest remark.

## 1. Timeline (note "Stage definitions", slide 6) [V]
| Date | Milestone |
|---|---|
| 05 Oct 2026 | Hardware baseline: Unity 6.3 + RTX 3060 smoke, reference scene, capture |
| 06 Oct | Live agent loop: geometry, lighting, motion and framing repair shown in real Unity |
| 07 Oct | **Stage 1 close**: T00-T20 reviewed, 13 verified / 8 partial |
| 08 Oct | **Stage 2 merges**: WS1-WS6 fixes merged into main |
| 12-23 Oct | Proposed Stage 2 sprint (slide 15) |
- Stage 2 direction (verbatim): "convert a working demonstration into a calibrated, repeatable and independently verified research artifact."
- [D] T00-T20 is 21 items; 13 + 8 = 21.

## 2. Workstreams WS1-WS6 (slide 10) [V], state as of 09 Oct
| WS | Name | Merged / evidenced | Next verification | State |
|---|---|---|---|---|
| WS1 | Visual gate | edge/framing defects fixed; freeze prep | 12-scene remeasure, two raters, exposure decision | BLOCKED: people |
| WS2 | Ownership & callbacks | run lease, cancel, retention, retry repairs | real-editor cancellation + Redis/callback branch trials | PARTIAL |
| WS3 | Retrieval | DNS-pinned fetch, model/live canary ports | cited retrieval inside a real E/F bundle | PARTIAL |
| WS4 | Evaluation | A/B 24/24 done; D/F mechanism wired | **17 D/F slots remain**; repeat under frozen V | SCHEDULED |
| WS5 | Reproducibility | H2a-r3 evidence; release hash plumbing | colleague clean clone; portable demo evidence | BLOCKED: person |
| WS6 | Dev platform | CI YAML authored; fast/slow test partition | enable Actions, PR checks, protect main | BLOCKED: owner |

## 3. Exit gates X1-X6 (slide 13) [V]
| Gate | Requirement | 09 Oct status |
|---|---|---|
| X1 | Freeze visual gate V from two blinded human raters (DEC-7/8: ratify V amendments, choose absolute exposure criterion) | OPEN |
| X2 | One accepted real defect-repair bundle (depends on X1; raw evidence must travel) | OPEN |
| X3 | Successful cited retrieval inside a real condition-E/F run | OPEN |
| X4 | Driver holds run-ownership lease | CLOSED* (merge + offline tests; live worker checks outstanding) |
| X5 | Independent clean-clone replay by a second person with GPU access | OPEN |
| X6 | Reviewed PR + passing GitHub CI (branch protection, Actions) | OPEN |

## 4. Engineering A/B campaign (slide 7) [V]
Design: 12 real Unity runs per condition, 12 matched blocks (24 runs).
| Metric | A (no execution feedback) | B (execution feedback + up to 6 debug children) |
|---|---|---|
| First-pass hard-gate success | 6/12 | 6/12 |
| Hard-failing geometry/motion runs fixed (designated metric targets reached) | 0/6 | 6/6 |
| Calibrated accepted outcomes | 0 | 0 (V uncalibrated) |
| Model inference cost (total) | US$0.170 | US$0.397 |
- Formal "repaired" count = 0 for both (frozen V uncalibrated) -> descriptive evidence only.
- All four defect classes (geometry, lighting, motion, framing) repaired at least once in real runs.
- [D] B costs ~2.3x A in inference (US$0.397 vs 0.170 per 12 runs, i.e. ~US$0.033 vs ~0.014 per run) - far below the US$10/run cap.
- Caveat: B's repairs are confounded by DEC-9 (section 6 ii).

## 5. System facts (note "Other facts") [V]
- Tests: 1,201 pass (author-reported, Windows), 15 skipped, 0 fail; 32/32 release-manifest checks.
- Architecture (slide 4): Prompt & goal -> Agent planner (typed SceneSpec) -> Unity worker (builder, tests, render) -> Evidence verifier (**14 hard gates**, hashes) -> Critic & evolution (vision, functional, search) -> Rank/replay (**3 seeds**, signed bundle). n8n outer orchestration with signed callbacks; FastAPI + PostgreSQL holds runs/leases/budget ledger.
- Design principles (verbatim): "LLM judgments never override deterministic hard gates; only the owner process writes the active run."
- Declared boundaries / non-claims (slide 3): no arbitrary scene families; no ROS or full robot dynamics; no unrestricted generated C# (containment disabled); no statistical-significance or cross-task-generalisation claims; 3 replay seeds != reliability estimate; all role agents use one DeepSeek model family.
- Search/retrieval: offline/standalone only; "no retrieved citation inside a real run" yet.

## 6. Critical research-validity issues (slides 8, 12) [V]
| # | Issue | Stage 3 consequence |
|---|---|---|
| i | Luminance ratios are exposure-invariant: a scene +/-3.5 stops off can pass the critic | Needs absolute exposure criterion (DEC-7/8, X1) |
| ii | **DEC-9: evolution prompt contains target constants for seeded defects** ("defines credibility of 'evidence-driven repair'") | Confound Stage 3 must eliminate; repair claims otherwise rejectable |
| iii | Real cancellation/restart/failure paths untested | Reliability probes (WS2) |
| iv | One GPU, one licence, local artifact store | Throughput + X5/DEC-13 storage risk |

## 7. Pending decisions (slide 15) [V]
| ID | Decision |
|---|---|
| DEC-7/8 | Ratify V amendments; choose absolute exposure criterion |
| U6 | Recruit/assign two raters |
| DEC-9 | Remove or retain seeded-defect target constants in prompt |
| DEC-10 | Budget/GPU booking for 17 remaining D/F slots |
| DEC-12 | CI / branch protection |
| DEC-13 / X5 | Raw evidence storage; independent replayer |
- Sprint 12-23 Oct goals: enable CI; calibrate V; close live reliability probes; prove one live cited search case; clean-clone replay; freeze V and obtain one real accepted repair. "D/F campaign expansion starts only after DEC-10."

## 8. Implications for Stage 3 [I - note's own inference]
1. **Entry preconditions** = "Stage 2 implemented": X1 V frozen/calibrated with two raters; X2 >=1 accepted real repair bundle; X3 cited retrieval in real E/F runs; X4 lease live-verified; X5 independent clean-clone replay; X6 CI + protected main; WS4's 17 remaining D/F slots run under frozen V. Plan must also say what to do if any is still open.
2. A-vs-B (0/6 vs 6/6 hard-failure repairs; identical 6/12 first-pass) is a clean small-n demonstration of ONE single-agent failure mode (no execution feedback -> cannot repair). Stage 3 generalises the logic to other mechanisms (vision critic, tournament, search, meta-review, role decomposition) and new scene families.
3. DEC-9 -> strict per-role "evidence-only" information policy plus prompt leakage audits, else reviewers reject repair claims.
4. Single DeepSeek family is a named limitation -> budget a second model family for at least critic/judge roles.

## 9. Open questions for drafters [D]
- Will X1/X2/X3/X5/X6 actually close by 23 Oct (WS1, WS5, WS6 were BLOCKED on people/owner on 09 Oct)? Fallback plan needed per gate.
- DEC-9 outcome unknown: was the 24-run A/B (esp. B's 6/6) run with leaked constants? If so, re-run under evidence-only policy in Stage 3.
- Which absolute exposure criterion was chosen (DEC-7/8)? Determines lighting metrics.
- DEC-10 GPU booking for D/F slots: affects remaining worker-time for Stage 3 on the single RTX 3060.
- Where raw evidence is stored (DEC-13) affects bundle portability and replay.
- Boundaries (no ROS/full dynamics; no generated C#; one scene family) conflict with Q5 (humanoid/wheeled robots, new environments): Stage 3 must state which boundaries it lifts.
