# S1 Text moved out of the paper

Five sentences left the paper to save space (PM R282, R286); Lane B recorded each with its original wording (`moved-to-supplement.md`, sha256 0ead6c3b…, §1–§5 of that note). Each subsection says what the sentence states and quotes it as the paper had it, with its macros filled in. The quotes keep the paper's earlier word for the reviewers.

## S1.1 Water in the frames shown to the reviewers

The frames and clips of the human review draw water from the as-built polygons slightly below the declared water level, so that bridge decks at that level stay visible; the offset is in the quoted sentence. The limitation on water rendering stays in the paper's Threats section. The sentence stood in the Verification section:

{{quote-tex:moved:10}}

## S1.2 Majority verdicts over rebuilds

The rebuild majority applies only to candidates rebuilt after the joint-ordering fix (WP4-after); earlier runs keep the archived verdict of their counted launch. The sentence stood at the end of the Rebuilds paragraph of RQ2:

{{quote-tex:moved:18}}

## S1.3 Locked re-run: the site cells

WP7's locked-physics re-run (not used for selection) calls the model again, so cells, not candidates, are paired. On the construction site \WpSevenLockedSitePass{} of \WpSevenLockedSiteN{} cells passed in the re-run against \SitePassTotal{} originally; McNemar b = \WpSevenLockedSiteB{} (passed only originally), c = \WpSevenLockedSiteC{} (passed only in the re-run), exact two-sided p = \WpSevenLockedSiteP{}, descriptive; \WpSevenLockedSiteLockRefusals{} runs ended as a model refusal because of the lock. The paper keeps the benchmark clause and says that the site cells are here. The removed clause:

{{quote-tex:moved:26}}

The re-run in full is repository table O:

{{table:O}}

## S1.4 Slab-edge stop distances, three groups kept apart

The paper keeps one sentence: humanoids that stopped beyond the \ThrHumanoidStopMinM{} m line kept a margin from the slab edge, which costs workable area near it. The three groups are kept apart (PM R258): the earlier Stage 3.1 runs of capability 5 and the earlier site runs of task s5, both scored by eval_v4 v1.0, and the new-wording runs of task s5 on the v4 runtime (WP17, scored by eval_v4 v1.2), a reading not registered in advance (PM R248). The measure is eval_v4's `safety.hazard.edge_gap_any_collider_m`, the smallest horizontal distance over the hazard episode from any collider of the robot to the declared edge, so "beyond the line" means the robot never came closer than the line, not that it stopped at that distance.

| Group | Runs | Beyond the line | Beyond: smallest–largest (m) | Below the line | Below: smallest (m) |
|---|---|---|---|---|---|
| Stage 3.1, capability 5 (earlier runs; eval_v4 v1.0) | \SlabEdgeGapCapFiveN{} | \SlabEdgeGapCapFiveBeyondN{} | \SlabEdgeGapCapFiveBeyondMinM{}–\SlabEdgeGapCapFiveBeyondMaxM{} | \SlabEdgeGapCapFiveBelowN{} | \SlabEdgeGapCapFiveBelowMinM{} |
| site task s5 (earlier runs; eval_v4 v1.0) | \SlabEdgeGapSiteFiveN{} | \SlabEdgeGapSiteFiveBeyondN{} | \SlabEdgeGapSiteFiveBeyondMinM{}–\SlabEdgeGapSiteFiveBeyondMaxM{} | \SlabEdgeGapSiteFiveBelowN{} | \SlabEdgeGapSiteFiveBelowMinM{} |
| site task s5, new wordings W4–W10 on the v4 runtime (WP17; eval_v4 v1.2; not registered in advance) | \SlabEdgeGapWpSeventeenSiteFiveN{} | \SlabEdgeGapWpSeventeenSiteFiveBeyondN{} | \SlabEdgeGapWpSeventeenSiteFiveBeyondMinM{}–\SlabEdgeGapWpSeventeenSiteFiveBeyondMaxM{} | \SlabEdgeGapWpSeventeenSiteFiveBelowN{} | \SlabEdgeGapWpSeventeenSiteFiveBelowMinM{} |

The per-run gaps are listed in the setup table of S14.1. The sentence as it stood in the paper's Threats section:

{{quote-tex:moved:36}}

## S1.5 The judged part of the visual gate

The judged part of the visual gate V comes from the same critic as the in-loop visual critic of some pilot conditions. WP16-table-v1 §3 allows this fact in the paper but does not require it there. The removed sentence:

{{quote-tex:moved:45}}
