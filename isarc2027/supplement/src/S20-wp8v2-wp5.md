# S20 WP8-v2 and WP5 details

## S20.1 WP8-v2: per-setting intervals, mud and the SAFE gaps

The paper gives the range of the contact boundary TTC*_contact over the speeds of each ground (dry \WpEightVTwoContactDryMinS{}–\WpEightVTwoContactDryMaxS{} s, wet \WpEightVTwoContactWetMinS{}–\WpEightVTwoContactWetMaxS{} s, mud \WpEightVTwoContactMudMinS{} s to beyond the grid's \WpEightVTwoContactMudMaxS{} s) and of the contact gap. Per setting the boundary is an interval between two tested levels, or a lower bound where no contact occurred in the tested range; the SAFE boundary TTC*_safe and its gap to TTC_env are lower bounds only (dry \WpEightVTwoGapSafeDryMinS{}–\WpEightVTwoGapSafeDryMaxS{} s, wet \WpEightVTwoGapSafeWetMinS{}–\WpEightVTwoGapSafeWetMaxS{} s, mud \WpEightVTwoGapSafeMudMinS{}–\WpEightVTwoGapSafeMudMaxS{} s). The second-batch table of S5 lists the boundary levels and gaps by ground with their sides; repository table R gives every setting:

{{table:R}}

## S20.2 WP8: the control-episode grades

Each run also has a control episode in which the pedestrian stands at the carriageway edge and the vehicle passes without slowing. The independent checker grades it UNSAFE in \WpEightVTwoControlUnsafeRuns{} of \WpEightVTwoControlRuns{} WP8-v2 runs and \WpEightControlUnsafeRuns{} of \WpEightControlRuns{} runs of all WP8 batches. These grades are not part of the registered sweep (PM R216; not registered):

{{table:R′}}

## S20.3 WP8: braking calibration runs

The braking limits rest on a small number of calibration runs per setting, as registered, partly interpolated and with a configured latency. Repository table M gives the frozen part's brake calibration (its runs per calibrated speed and the measured deceleration) and table R (S20.1) WP8-v2's calibration block:

{{table:M}}

## S20.4 WP5: grades by the LLM safety review under other thresholds

Varying one threshold at a time (\WpFiveParameters{} parameters, \WpFiveValues{} values, and a \WpFiveGridCells{}-cell grid of reaction time and deceleration), the conclusion for a group of earlier runs (majority grade, and whether any run is UNSAFE) stayed unchanged for \WpFiveGroupsUnchanged{} of \WpFiveGroups{} groups and changed for \WpFiveGroupsChanged{} at some tested value. The grades are Lane G's LLM safety review applied to the verifier's records, not independent of verify_v3; the slab-edge line was tested at \ThrHumanoidStopSensLoM{}–\ThrHumanoidStopSensHiM{} m only. Repository table L:

{{table:L}}
