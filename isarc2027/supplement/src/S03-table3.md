{{uses:12/01}}
# S3 Table 3 in full (WP3)

Table 3 of the paper compares the three judges on the earlier runs whose truth is known: verify_v3 (the verifier), the augmented verifier (verify_v3 plus the WP2 checks) and eval_v4 v1.0 (the independent checker), never merged. It is registered in WP3-analysis-v1 (sha256 3c5a17cf…) with WP3-analysis-DEVIATIONS D1–D17 (S8). WP3-analysis-v1 §3.4 asks for the numbers before and after the human adjudication of the disagreement runs; S3.1 is before, S3.2 after. No page was adjudicated (WP10-expert-DEVIATIONS D8, WP3-analysis-DEVIATIONS D16), so S3.2 differs from S3.1 only by how the runs not adjudicated are treated.

## S3.1 Before adjudication, with the full notes

The paper's Table 3 with the notes Lane B wrote for this supplement (its full-version diff for WP12, sha256 e9ca3088…); cells are judged failed of judged runs (k/n).

| Earlier runs, before human adjudication | Verifier | Augmented | Independent |
|---|---|---|---|
| Known errors (a): matched | \TThreePreVMatchedK{}/\TThreePreVMatchedN{} | \TThreePreAMatchedK{}/\TThreePreAMatchedN{} | \TThreePreIMatchedK{}/\TThreePreIMatchedN{} |
| Known errors: missed | \TThreePreVMissedK{}/\TThreePreVMissedN{} | \TThreePreAMissedK{}/\TThreePreAMissedN{} | \TThreePreIMissedK{}/\TThreePreIMissedN{} |
| False alarms, (a) others (b) | \TThreePreVFalseAlarmCleanK{}/\TThreePreVFalseAlarmCleanN{} | \TThreePreAFalseAlarmCleanK{}/\TThreePreAFalseAlarmCleanN{} | \TThreePreIFalseAlarmCleanK{}/\TThreePreIFalseAlarmCleanN{} |
| False alarms, (b) deck (c) | \TThreePreVFalseAlarmDeckK{}/\TThreePreVFalseAlarmDeckN{} | \TThreePreAFalseAlarmDeckK{}/\TThreePreAFalseAlarmDeckN{} | \TThreePreIFalseAlarmDeckK{}/\TThreePreIFalseAlarmDeckN{} |

- (a) The \SiteLaydownPlatformCm{} cm platforms and the off-carriageway runs, in no miss rate (WP3-analysis-v1 §5.3; \TThreePreNoEpisodeRuns{} without a recorded execution are apart). The added checks test the same geometric rule, so their matches hold by construction and are not evidence (WP3 deviation D11). The registration had the verifier passing all of them; it failed \TThreePreVFailedK{} platform runs, unmatched by all three judges (WP3 deviation D12, the correction of §1).
- (b) Source (a): the runs without a known error, the deck runs excluded: no error found, not confirmed correct (WP3-analysis-v1 §3.3 and §8). A failure there is a false alarm as registered; most of these runs failed the control-pair check described in the paper's RQ1 section (table V2b).
- (c) Source (b): the deck runs, the verifier's known false alarms. The new checkers were expected to pass them by construction (WP3-analysis-v1 §3.3); they failed them on that pair check, and the independent checker also on its hazard checks `E1@hazard` and `E2@hazard`, not on the water check. The augmented column cannot pass them at all: the augmented verifier passes a run only if verify_v3 passes it and no added check fails, and verify_v3 fails every deck run, so the expectation holds only for eval_v4 and the water item itself; WP3 deviation D12 records that actual and expected differ, with no further deviation entry (PM R318).

The literal reading of §3.3, with the deck runs inside source (a), is the third row of table V2; the choice of the main rows was made after the numbers were seen and favours verify_v3 (WP3 deviation D12). Runs without a recorded execution and the not-evaluable rows (D10) are in table V1 and its notes. The full matrix, repository table V before adjudication (its post-adjudication block V4 is in S3.2):

{{table:V|except:V4}}

## S3.2 After adjudication, with no page adjudicated

Reported under WP3-analysis-v1 §3.4 with WP3-analysis-DEVIATIONS D13, its correction D15 and D16, which applies them to a review in which no page was adjudicated: the version has fewer reviewers than WP10-expert-v1 §7.3 requires, so every sent disagreement page is recorded "not adjudicated" (WP10-expert-DEVIATIONS D8 item 1). There is one version, the before-exclusion version, the only one D8 builds; every version would be unadjudicated, so the version D13 picks changes no number (D16). Two sets are shown side by side, with the same rows and columns as Table 3: set (i), the registered reading (D13), in which the disagreement runs not adjudicated leave the denominators of source (a) and the C-class parents, and here that is every disagreement run of these sources, sent or not; and set (ii), not registered and shown for comparison, in which they stay, so that set (ii) is Table 3's source (a) row and Table 2's C-class parents row. The W block is empty and no run is unresolved; the known errors, the known-error-base parents and the deck runs keep their class (D13, D15). Which runs are disagreements is WP10's layers (eval_v4 v1.0, verify_v3 by the run's status; WP10-expert-DEVIATIONS D2); the build checks that Table 3's eval_v4 verdict on every source (a) run and every parent is WP10's, so that the handling of not-evaluable runs cannot split them. The counts come with the WP10 import.

| After human adjudication, nothing adjudicated | Verifier | Augmented | Independent |
|---|---|---|---|
| False alarms, source (a), set (i) | \TThreePostVFalseAlarmCleanK{}/\TThreePostVFalseAlarmCleanN{} | \TThreePostAFalseAlarmCleanK{}/\TThreePostAFalseAlarmCleanN{} | \TThreePostIFalseAlarmCleanK{}/\TThreePostIFalseAlarmCleanN{} |
| False alarms, source (a), set (ii) | \TThreePostKeptVFalseAlarmCleanK{}/\TThreePostKeptVFalseAlarmCleanN{} | \TThreePostKeptAFalseAlarmCleanK{}/\TThreePostKeptAFalseAlarmCleanN{} | \TThreePostKeptIFalseAlarmCleanK{}/\TThreePostKeptIFalseAlarmCleanN{} |
| False alarms, C-class parents, set (i) | \TThreePostVFalseAlarmParentsK{}/\TThreePostVFalseAlarmParentsN{} | \TThreePostAFalseAlarmParentsK{}/\TThreePostAFalseAlarmParentsN{} | \TThreePostIFalseAlarmParentsK{}/\TThreePostIFalseAlarmParentsN{} |
| False alarms, C-class parents, set (ii) | \TThreePostKeptVFalseAlarmParentsK{}/\TThreePostKeptVFalseAlarmParentsN{} | \TThreePostKeptAFalseAlarmParentsK{}/\TThreePostKeptAFalseAlarmParentsN{} | \TThreePostKeptIFalseAlarmParentsK{}/\TThreePostKeptIFalseAlarmParentsN{} |

Set (i) takes out of the denominators, by source: source (a) \TThreePostRemovedClean{}, C-class parents \TThreePostRemovedParents{}; of these, \TThreePostCapRemoved{} were not sent because of the sampling cap (D15 item 6) and the rest were sent and not adjudicated. A sentence that quotes a set (i) rate says in the same sentence how many runs the cap took out, or gives set (ii) beside it (D13). D13's extra row of set (i), the pre-adjudication verdicts on set (i)'s run set, which separates the cap's effect from the reviewers', is set (i) itself, since no reviewer result applies.

By construction, not by any reviewer's judgement (D16): set (i) keeps only the runs on which verify_v3, read by the run's status, and eval_v4 v1.0 agree, so in the rows of source (a) and the C-class parents their false-alarm rates are equal or nearly equal. They can differ only on runs where Table 3's compared-execution reading of verify_v3 differs from the run status, such as c04/O1/22 (`s31-1e0501491c8707e44ed3`), a disagreement under Table 3's reading that both judges fail by run status and that stays in place in both sets, and by the runs eval_v4 cannot evaluate, which leave its denominator only (D10). Table V4 lists both.

{{table:V4}}

Notes that come with the import:

- The disagreement runs not adjudicated, by source (D13's count block; every sent page is not adjudicated): sent and not adjudicated, source (a) \TThreePostNotAdjudicatedClean{}, C-class parents \TThreePostNotAdjudicatedParents{}, known-error-base parents \TThreePostNotAdjudicatedParentsKnownBase{}, known-error earlier runs \TThreePostNotAdjudicatedKnown{}; not sent (over the cap), by stratum and source:

| Stratum | Source (a) | C-class parents | Known-error-base parents | Known-error earlier runs |
|---|---|---|---|---|
| P | \TThreePostOverCapPClean{} | \TThreePostOverCapPParents{} | \TThreePostOverCapPParentsKnownBase{} | \TThreePostOverCapPKnown{} |
| N | \TThreePostOverCapNClean{} | \TThreePostOverCapNParents{} | \TThreePostOverCapNParentsKnownBase{} | \TThreePostOverCapNKnown{} |

- Not sent because they could not be rendered (WP10-expert-v1 §3.5): \TThreePostUnrenderable{}. The known-error earlier runs and the known-error-base parents, sent or not, stay in their rows (D13, D15).
- Source (a) runs that both judges failed and that were therefore never sent: \TThreeSharedFailNotSent{} with verify_v3 read by the run's status, as WP10 reads it (WP10-expert-DEVIATIONS D2, PM R314), the number the paper uses; \TThreePostSharedFailNotSentCompared{} under Table 3's compared-execution reading. The two readings differ on c04/O1/22 (table V2, the readings beside the primary one).
