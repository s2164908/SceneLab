# SceneLab project-manager status review, 09 October 2026 (main @ 68080cf)

Source: `SceneLab_Project_Manager_Report_2026-10-09.pptx` (text extracted to `sources/scenelab_pm_report_2026-10-09_text.txt`). This is the most recent snapshot available and it DEFINES what "Stage 1" and "Stage 2" mean in this project. The Stage 3 plan must assume Stage 2's exit gates X1–X6 are closed.

## Stage definitions (slide 6, "Milestone narrative")
- 05 Oct 2026: hardware baseline — Unity 6.3 + RTX 3060 smoke, reference scene, capture.
- 06 Oct: live agent loop — geometry, lighting, motion and framing repair demonstrated on real Unity.
- 07 Oct: **Stage 1 close** — T00–T20 reviewed, 13 verified / 8 partial.
- 08 Oct: **Stage 2 merges** — workstreams WS1–WS6 fixes merged into main.
- Stage 2 direction (verbatim): "convert a working demonstration into a calibrated, repeatable and independently verified research artifact."

## Stage 2 workstreams (slide 10)
| Lane | Workstream | Merged / evidenced | Next verification | State (09 Oct) |
|---|---|---|---|---|
| WS1 | Visual gate | edge/framing defects fixed; freeze prep | 12-scene remeasure, two raters, exposure decision | BLOCKED: people |
| WS2 | Ownership & callbacks | run lease, cancel, retention, retry repairs merged | real-editor cancellation + Redis/callback branch trials | PARTIAL |
| WS3 | Retrieval | DNS-pinned fetch, model/live canary ports | successful cited retrieval inside a real E/F bundle | PARTIAL |
| WS4 | Evaluation | A/B 24/24 done; D/F mechanism wired | 17 D/F slots remain; repeat under frozen V | SCHEDULED |
| WS5 | Reproducibility | H2a-r3 evidence; release hash plumbing | colleague clean clone; portable demo evidence | BLOCKED: person |
| WS6 | Dev platform | CI YAML authored; fast/slow test partition | enable Actions, PR checks, protect main | BLOCKED: owner |

## Stage 2 exit gates X1–X6 (slide 13)
- X1 Freeze visual gate V from two blinded human raters (DEC-7/8: ratify V amendments, choose an absolute exposure criterion) — OPEN on 09 Oct.
- X2 One accepted real defect-repair bundle (depends on X1; raw evidence must travel) — OPEN.
- X3 Successful cited retrieval inside a real condition-E/F run — OPEN.
- X4 Driver holds the run-ownership lease — CLOSED* (merge + offline tests; live worker checks outstanding).
- X5 Independent clean-clone replay by a second person with GPU access — OPEN.
- X6 Reviewed PR + passing GitHub CI (branch protection, Actions) — OPEN.

## Engineering A/B campaign (slide 7) — 12 real Unity runs per condition, 12 matched blocks
| Metric | A (no execution feedback) | B (execution feedback + up to 6 debug children) |
|---|---|---|
| First-pass hard-gate success | 6/12 | 6/12 |
| Hard-failing geometry/motion runs fixed (designated metric targets reached) | 0/6 | 6/6 |
| Calibrated accepted outcomes | 0 | 0 (V uncalibrated) |
| Model inference cost (total) | US$0.170 | US$0.397 |
Footnote: formal "repaired" count is 0 for both because frozen V is uncalibrated; descriptive evidence only. Four defect classes (geometry, lighting, motion, framing) have each been repaired at least once in real runs.

## Other facts
- 1,201 tests pass (author-reported, Windows), 15 skipped, 0 fail; 32/32 release-manifest checks.
- Architecture (slide 4): Prompt & goal → Agent planner (typed SceneSpec) → Unity worker (builder, tests, render) → Evidence verifier (14 hard gates, hashes) → Critic & evolution (vision, functional, search) → Rank/replay (3 seeds, signed bundle); n8n outer orchestration with signed callbacks; FastAPI + PostgreSQL runs/leases/budget ledger. Design principle: "LLM judgments never override deterministic hard gates; only the owner process writes the active run."
- Boundaries (slide 3): no arbitrary scene families, ROS or full robot dynamics; no unrestricted generated C# (containment disabled); no statistical significance or cross-task generalisation claims; three replay seeds ≠ reliability estimate; all role agents use one DeepSeek model family.
- Search/retrieval: offline/standalone only — "no retrieved citation inside a real run" yet.
- Critical research-validity issues (slides 8, 12): (i) luminance ratios are exposure-invariant (a scene ±3.5 stops off can pass the critic); (ii) **the evolution prompt includes target constants for the seeded defects** (DEC-9: "remove or retain seeded-defect target constants in prompt — defines credibility of 'evidence-driven repair'") — a confound Stage 3 must eliminate; (iii) real cancellation/restart/failure paths untested; (iv) one GPU, one licence, local artifact store.
- Decisions pending (slide 15): DEC-7/8 (V amendments, exposure criterion), U6 (two raters), DEC-9 (target-constant leakage), DEC-10 (budget/GPU booking for 17 remaining D/F slots), DEC-12 (CI/branch protection), DEC-13/X5 (raw evidence storage, independent replayer).
- Proposed sprint 12–23 Oct 2026: enable CI; calibrate V; close live reliability probes; prove one live cited search case; clean-clone replay; freeze V and obtain one real accepted repair. "D/F campaign expansion starts only after DEC-10."

## Implications for Stage 3 [inference]
1. "Stage 2 implemented" should be read as: V frozen and calibrated with two raters (X1), ≥1 accepted real repair bundle (X2), cited retrieval works inside real E/F runs (X3), ownership lease live-verified (X4), independent clean-clone replay (X5), CI + protected main (X6), and the 17 remaining D/F slots of the engineering campaign run under frozen V (WS4). Stage 3 should list these as entry preconditions and name what to do if any is still open.
2. The A-vs-B engineering result (0/6 vs 6/6 hard-failure repairs; first-pass identical) is already a clean, small-n demonstration of ONE single-agent failure mode (no execution feedback → cannot repair). Stage 3 generalises this logic to the other mechanisms (vision critic, tournament, search, meta-review, role decomposition) and to new scene families.
3. DEC-9 (target constants leaked into the evolution prompt) means Stage 3 must adopt a strict "evidence-only" information policy per role and audit prompts for leakage, otherwise reviewers will reject the repair claims.
4. Single DeepSeek model family for all roles is a named limitation; Stage 3 should budget a second model family for at least the critic/judge roles.
