# S19 The pilot (WP16)

## S19.1 Final replays and the one-shot condition

In the pilot (a single pipe task, the cumulative generation conditions A–F, \PilotRunsPerCondition{} runs each) the paper says that only some conditions have runs that never completed a final replay, for different reasons. The conditions, their counts and the reasons are generated from table J's counts (`review_v1.json`, the WP16 table): a run's H class is none when no final replay was scheduled, and fail when a scheduled one failed to execute or failed the hard gates.

{{generated:pilot-final-replays}}

Table C gives the runs that reached a final replay by phase, table J by condition with the mechanism each condition adds. The paper also says that the one-shot condition's feedback never fired. That condition is B: it adds feedback on failed tests to A's single candidate (table J's mechanism column, "+ rich feedback"; `rich_feedback` in `data/pilot_v1/mechanisms.json`), while A has no feedback, so A and B are in effect one-shot generation as long as no test fails (PM R255 W1, W2).

{{generated:pilot-one-shot}}

Lane E checked this sentence of the paper against the code and the data (`<store>/v4/lane-e-checks/WP16-paragraph-check-E-H5.md`, sha256 c91c425e…, §7, the source of R255 W2).

{{table:C}}

## S19.2 The human check of the visual gate

A blind check of V's verdicts by raters (the pilot's human check, registered in WP16-table-v1 §4, weighted by the V-verdict strata of the final-replay units): \HumanItems{} scenes, \HumanItemsPerStratum{} per V verdict; \HumanResponses{} responses, of which \HumanExcludedResponses{} were excluded by a rule set after the data were seen (the same answers on at least \HumanExclusionMinSame{} scenes), leaving \HumanRaterCount{} raters (\HumanRatersPerVersion{} per form version). Weighted agreement of V with the raters' majority \WpSixteenAgreeWeighted{} (conservative 95% interval \WpSixteenAgreeLo{}–\WpSixteenAgreeHi{}); unweighted \HumanVAgreePct{} of the scenes; Cohen's kappa \HumanKappa{}; V's abstention counts as a reject and ties are excluded (\HumanTies{}). With all \HumanResponses{} responses the weighted agreement is \WpSixteenAgreeWeightedAll{} (interval \WpSixteenAgreeLoAll{}–\WpSixteenAgreeHiAll{}), unweighted \WpSixteenAgreeUnweightedAll{}, kappa \WpSixteenKappaAll{}. Krippendorff's alpha of the raters: accept overall \HumanAlpha{}, prompt adherence \HumanAlphaAdherence{}, robot visibility \HumanAlphaVisibility{}. Sampling limits: \HumanItemsPerStratum{} scenes per stratum from a population of \WpSixteenPopulation{} final-replay units (pass \WpSixteenPassN{}, fail \WpSixteenFailN{}, abstain \WpSixteenAbstainN{}), scenes near the reference or near a chosen scene skipped, raters shown each scene as a small grid of frames; the raters were asked about Unity or computer-graphics experience (\WpSixteenBackgroundYes{} yes), not about construction. This check is supporting evidence only; the human review (S2) was registered as the formal evaluation, and under WP10-expert-DEVIATIONS D8 nothing of its response is reported.

{{doc:human_table}}

## S19.3 Table 4: how the pilot's verdicts depend on the gate

The paper's former Table 4 (PM R269): with the code gate H alone \WpSixteenHOnlyRange{} of \PilotRunsPerCondition{} runs per condition pass; with H and the visual gate V together \WpSixteenAcceptedRange{}. Repository table J, with the weighted human check of S19.2:

{{table:J}}
