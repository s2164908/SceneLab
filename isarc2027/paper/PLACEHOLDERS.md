# Number placeholders

Every number in the paper that comes from data or from a frozen configuration is written as `\PH{Name}` (PM ruling R5,
extended 2026-11-02). `\PH` is defined in `paper/placeholders.tex` and prints a red bold `[Name]`. Lane A's
`analysis/paper_numbers.py` generates `paper/tables/numbers.tex`. Placeholders whose number is now there were swapped for the generated
macro (Task 4e, 2026-11-02; Task 13b, 2026-11-02; Task 13c, 2026-11-02; Task 18a, 2026-11-03); **no placeholders remain** (Task 12-B, 2026-11-04: the last 13 names, the human-check numbers of §4 and §5 RQ3, were swapped for Lane A's macros). The swapped names are listed under "Done" at the end. `paper/MACRO_REQUESTS.md` records how each was requested.

Only pure document facts stay literal: years, page counts, section/figure/table numbers, citations, software versions,
model names, identifiers (condition letters A–F, W1–W3, capability indices such as "capability 5", phase labels
"phase 1"/"phase 2", rule ids such as `visual-gate-v1`) and formula constants (the "1" in 1 − (1 − p̂)^m, k = 0, Δk ≤ 0).

Columns: **Source** = where the value lives today (old repo `~/Dev/projects/SceneLab-isarc27` at `origin/main` unless a
branch is named; "Plan" = `docs/2026-11-01-isarc2027-revised-plan.md`). **Proposed derived field** = the field Lane A
should expose and how to format it. Existing `pilot.json` fields: `conditions[A..F]["1"|"2"|"all"] = {n,k,usd,rate,ci,apd,cpa}`,
`comparisons["D_vs_A"|"E_vs_A"|"F_vs_E"]["1"|"2"|"all"] = {delta_k,delta_usd,icer,matched_retry:{m,v}}`,
`phase_1_last_block`, `retry_baseline`. Files marked *(to be added)* or *(future)* do not exist yet.
"Seed list" format: values in ascending order joined as "11, 22 and 33" (comma, final "and").
Ranges use an en dash in TeX: "a--b".

No placeholders remain (Task 12-B, 2026-11-04: the 13 human-check names were swapped for Lane A's macros; see "Done").

## Done

Swapped in Task 13b: each former `\PH{Name}` is now `\Name{}` (the generated macro of the same name in `paper/tables/numbers.tex`). 40 names:

`AdversarialCaseCount`, `AdversarialDetected`, `InitialCandidatesA`, `InitialCandidatesD`, `McnDvsAOneB`, `McnDvsAOneC`, `McnDvsAOneP`, `McnDvsATwoB`, `McnDvsATwoC`, `McnDvsATwoP`, `McnEvsAOneB`, `McnEvsAOneC`, `McnEvsAOneP`, `McnEvsATwoB`, `McnEvsATwoC`, `McnEvsATwoP`, `McnFvsEOneB`, `McnFvsEOneC`, `McnFvsEOneP`, `McnFvsETwoB`, `McnFvsETwoC`, `McnFvsETwoP`, `MevEvolutionRounds`, `MevSafetyRegressionsOff`, `MevSafetyRegressionsOn`, `PhaseOneOnlyAcceptA`, `PhaseOneOnlyRunsA`, `PhysCapabilityCount`, `PhysCompileSamples`, `PhysMaxExecutions`, `PhysSeeds`, `PilotABFailedRuns`, `PilotATwoRate`, `PilotDTwoRate`, `PilotRunsTotal`, `RerunPromptCount`, `StraddlingPromptCount`, `VCalibrationRaterCount`, `VisualCriticsF`, `WilsonLevelPct`.

Swapped in Task 13c: each former `\PH{Name}` is now `\Name{}` (the generated macro of the same name in `paper/tables/numbers.tex`). 10 names:

`HumanItemsPerStratum`, `RatingScale`, `SiteObjectMassKg`, `SiteRunsTotal`, `SiteSlabDropM`, `SiteSlabDropTolM`, `SiteSlabStopDistM`, `SiteTaskCount`, `SiteVehicleSpeedMps`, `SiteWorkerClearanceM`.

`SiteSlabStopDistM` and `SiteWorkerClearanceM` are the verifier's pass thresholds (hard-coded for capabilities 5 and 8 in the old repo's `verify_v3/predicates.py`), not task parameters; Section 4 now says so. The speed, drop, tolerance and mass names stay task/scene parameters.

Swapped in Task 18a (2026-11-03): `SitePassTotal` is now `\SitePassTotal{}` (abstract; comment in §5.3). Added in Task 18a as placeholders and swapped in fix round 2 (2026-11-03) for Lane A's same-name macros: `SiteThreeOneSlabDropM`, `SiteGuideDefaultDropM` (§4.3) and `ExecLaunchStopGapMinM`, `ExecLaunchStopGapMaxM` (§6; the verifier's derived stop gap, two launches of one build).

Swapped in Task 18b-2 (2026-11-03): `RerunPhaseOneCiLowA`, `RerunPhaseOneCiHighA`, `RerunPhaseOneCiLowD`, `RerunPhaseOneCiHighD` (inline re-run tabular, §5 RQ1; Lane A macros of the same name, 5dfb900).

Swapped in Task 12-B (2026-11-04, Lane A macros, `data/derived/human.json` via the numbers block): each former `\PH{Name}` is now `\Name{}` (the generated macro of the same name). 13 names (§4 recruitment and exclusion; §5 RQ3):

`HumanRaterCount`, `HumanAlpha`, `HumanVAgreePct`, `HumanKappa`, `HumanOverturnPassPct`, `HumanOverturnFailPct`, `HumanOverturnAbstainPct`, `HumanTies`, `HumanResponses`, `HumanExcludedResponses`, `HumanExclusionMinSame`, `HumanItems`, `HumanRatersPerVersion`.

The four `...Pct` macros contain `\%`, so the text does not add one. No placeholders remain in the body.
