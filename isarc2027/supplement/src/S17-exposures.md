# S17 Exposures

What the authors of the operators, of the independent checker and of the new wordings saw before their work was frozen, as the paper summarises it in its Verification section.

**The operators (WP1-operators-v1 §1).** The LLM agent that drafted the operators had read neither the verifier's nor the independent checker's code and saw no verdict of any run. In the feasibility review it saw, unasked, for each operator whether the old repository's contract layer (the gates before Unity) would block it and so whether it could reach execution (PM R118); it changed no operator for that reason, only for missing entries, geometric side effects and syntax or schema ranges (§1, the passively seen check results). It also saw the `safety_policy` section that the reference scenes carry (stop distances and similar values) while reading their structure, and used it to set no operator's magnitude (§1).

**The independent checker (eval_v4; Lane D's exposure record `DEV-EXPOSURE.md`, pinned through its line 8).** Its developer saw the operator list before eval_v4 v1.0 was frozen and, after seeing it, fixed how one measure, `FAITH.distance`, is taken (line 8). Earlier the same day Lane C had told it which operators the verifier does not cover (line 5): `view_occluded`, `sensor_blinded`, `target_too_small`, `target_sunk` and `load_oversized`, all of them X-class operators; the other X-class operators are `road_supergrip` and `truck_featherweight` (WP1-operators-v1 §6). The PM recorded that message as eval_v4 clean-room deviation D1 (PM R116; line 7). The three lines:

{{quote:dev_exposure:5}}

{{quote:dev_exposure:7}}

{{quote:dev_exposure:8}}

**The new wordings (WP17).** Their author saw pass counts per wording group of earlier runs (WP17-D1, recorded under PM R103; WP1-operators-v1 §1 also records that its author, writing WP17, came upon the earlier runs' pass counts per wording group in the ledger and reported it to the PM), and one sealed wording was printed once during a file check (WP17-D2, PM R112). WP17-wordings-DEVIATIONS names both in its header as entries of the PM's ledger and does not copy them (S10).
