# Macro requests for Lane A

**Simplest path:** if Lane A adopts the `\PH` names below verbatim as macro names, the swap is one mechanical replacement
`\PH{Name}` → `\Name{}` over `paper/sections/*.tex` and `paper/figures/*.tex`, with no sentence edits.

Written 2026-11-02 at the end of Task 4e, updated in the final-review fix wave and in Task 13a (McNemar names `Mcn*`, decision O3; review fix round 1: A/B failures at V, adversarial detections, MEV safety regressions, V verdicts ahead). `paper/tables/numbers.tex` was matched by meaning
against the placeholders in `paper/`; the swaps already made are listed in the next section. Names under "Remaining placeholders"
are the `\PH{Name}` placeholders still in the text. For each, either a close existing macro is named (rename the request, or add
the missing sibling) or a new macro is requested. Formatting follows Lane A's rules (int >= 10000 thin-space grouped, ids ungrouped,
`\%` and `\$` inside the macro, seed lists as "11, 22 and 33").

## Swaps already made (placeholder → Lane A macro)

| Placeholder | Macro used in the text | numbers.tex comment |
|---|---|---|
| PilotPromptCount (abstract, §4.1) | `\PilotPrompts{}` | Pilot: distinct held-out prompts |
| PhaseOneBlockCount | `\PilotPhaseOneBlocks{}` | Pilot: blocks in phase 1 |
| PhaseTwoBlockCount | `\PilotPhaseTwoBlocks` | Pilot: blocks in phase 2 |
| ReplaySeeds (§3.3 text, Fig. 1) | `\DesignReplaySeedOne, \DesignReplaySeedTwo{} and \DesignReplaySeedThree` | Design: final replay seed 1/2/3 |
| CandidateCap | `\DesignCandidateCap{}` | Design: candidate cap per run |
| ExplorationRoundCap | `\DesignExplorationRounds{}` | Design: exploration rounds |
| PilotRunBudgetUsd | `US\DesignBudgetUsd{}` (macro holds `\$`, prints "US$10") | Design: per-run model-call cap |
| PhysPassTotal (abstract) | `\ExecPass{}` | Stage 3.1: passing cells |
| PhysRunsTotal (abstract, §4.4) | `\ExecCells{}` | Stage 3.1: cells (one run per cell) |
| MevTaskCount (§4.4, §1) | `\MevPairs{}` ("on each of 18 tasks (one memory-on/off pair each)") | MEV: paired cells |
| GenerationSeeds (abstract, §4.1) | `\PilotSeeds{}` used as a count ("with 3 seeds each", "one of 3 generation seeds"); the seed values are no longer printed for the pilot | Pilot: distinct seeds |
| PilotAcceptPctA/D (abstract) | `\PilotAOneRate{}`, `\PilotDOneRate{}` for phase 1; phase 2 requested below | Condition A/D, phase 1: acceptance rate |
| (new, §1) | `\MevRepairedOff{}`, `\MevPairs{}`, `\ExecAfterEvolution{}` | MEV repaired with MEV off; MEV paired cells; Stage 3.1 passed after evolution |

Task 13b swapped the other 40 names (same-name macros, `\Name{}`), and Task 13c swapped 10 more (`HumanItemsPerStratum`, `RatingScale`, and the `Site*` names except `SitePassTotal`); all are listed in `paper/PLACEHOLDERS.md` under "Done". Task 18a (2026-11-03) swapped `SitePassTotal` for `\SitePassTotal{}` (Lane A macro) and added four new placeholders, which fix round 2 swapped for Lane A's same-name macros (`\SiteThreeOneSlabDropM{}`, `\SiteGuideDefaultDropM{}`, `\ExecLaunchStopGapMinM{}`, `\ExecLaunchStopGapMaxM{}`). Task 18b-2 added seven human-check placeholders (§5 RQ3); the four phase-1 Wilson bounds it added for the inline re-run tabular (PM ruling R25) were swapped the same day for Lane A's same-name macros (`RerunPhaseOneCi{Low,High}{A,D}`, 5dfb900). Task 12-B1 added five human-check placeholders (§4: recruitment and exclusion) and corrected the source of `HumanRaterCount`. Task 12-B (2026-11-04) swapped those 13 names for Lane A's same-name macros; no placeholders remain.

## Remaining placeholders

None (Task 12-B, 2026-11-04). The 13 human-check names (`HumanRaterCount`, `HumanAlpha`, `HumanVAgreePct`, `HumanKappa`, `HumanOverturnPassPct`, `HumanOverturnFailPct`, `HumanOverturnAbstainPct`, `HumanTies`, `HumanResponses`, `HumanExcludedResponses`, `HumanExclusionMinSame`, `HumanItems`, `HumanRatersPerVersion`) were swapped for Lane A's same-name macros (`data/derived/human.json` via the numbers block); the four `...Pct` macros contain `\%`.

## Requested ahead for §5.2 (defined in numbers.tex since 5d2e675; not yet in the text)

| Name | Meaning | Proposed derived field and format |
|---|---|---|
| `PilotAVPass`, `PilotAVFail`, `PilotAVAbstain` | V verdicts on condition A's assessed candidates (pass, fail, abstain); backs "mostly abstentions" | `pilot.json: v_verdicts.A.{pass,fail,abstain}` (to be added); integer |
| `PilotBVPass`, `PilotBVFail`, `PilotBVAbstain` | as above, condition B | `pilot.json: v_verdicts.B.{pass,fail,abstain}` (to be added); integer |

## Notes on macros already swapped in

Lane A macros whose formatting or meaning needed care in our sentences (none needed a Lane A change):

- `\DesignBudgetUsd` prints `\$10` (the dollar sign is inside the macro), so the text writes `US\DesignBudgetUsd{}` to get "US$10". Fine as is.
- `\ExecCells` (81) stands for the number of independent physics-benchmark runs (`PhysRunsTotal`); `\ExecPass` (49) for `PhysPassTotal`. They are the same quantities by construction (one run per cell).
- `\DesignReplaySeedOne/Two/Three` are composed in the text as "11, 22 and 33" (`\DesignReplaySeedTwo{} and`, the empty group keeps the space). A single list macro `DesignReplaySeeds` would be simpler.
- Macros ending in a letter swallow the following space, so the text writes `\Macro{}` before a space; this is the usual TeX behaviour, no change needed.
- Lane A macros not yet used in the text (after Task 13c): `DesignEvaluationSeed`, `DesignReplaySeeds`, `DesignReplicates`, `DesignUnityWorkerS`, `DesignWallTimeS`, all `McnDvsAAllB/C/P`, `McnEvsAAllB/C/P`, `McnFvsEAllB/C/P`, `MevTokensOn`, `MevTokensOff`, all `Pilot*AllK` (`PilotAAllK`, `PilotBAllK`, `PilotCAllK`, `PilotDAllK`, `PilotEAllK`, `PilotFAllK`), `PilotAOneK`, `PilotAOneN`, `PilotAOneCpa`, `PilotDOneK`, `PilotDOneN`, `PilotFvsEOneIcer`, and the V verdicts `PilotAVPass/Fail/Abstain`, `PilotBVPass/Fail/Abstain`.
- `\PilotFvsEOneIcer` is the word `dominated`, not a number, and covers phase 1 only; Section 5.1 writes the plain word "dominated" for "in both phases" (Table B), so the macro is not used.
