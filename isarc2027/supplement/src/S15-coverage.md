# S15 Coverage matrix

The paper's coverage matrix maps each failure class to the checks that can detect it, for the three judges of the paper (verify_v3, the augmented verifier, which is verify_v3 plus the WP2 checks, and eval_v4) and for the human review. The renderer generates it from the registered files, not by hand: the classes, F1–F13 as Lane C defined them and the X class of site rules broken outside them, from WP1-operators-v1 §3; the checks each operator of a class is mapped to, from `wp1_operator_checks_v3.json` (the verify_v3 column, Lane C) and `wp1_operator_checks_v2.json` (the eval_v4 and WP2 columns, Lane A and Lane D), the versions the repository's analysis of the mutants uses; each WP2 check's matrix cell, from the check table of WP2-checks-v1 §2, which WP2-checks-v2 keeps for every check (it changes only the locked set of W2-PHYS); and the eval_v4 check ids, from `eval_v4_check_ids_v2.json`, against which every id of a mapping is checked. The build refuses a mapping that names an operator, a class or a check id these files do not have. Some classes are errors of behaviour or verdicts, not of scenes (Lane C's note in §3), and are marked so. The class names are this supplement's translation, shown beside the registered Chinese; the definitions as registered (WP1-operators-v1 §3):

{{quote:wp1_registration:50-70}}

{{generated:coverage-matrix}}

**The F3 cell.** W2-VIS, the registered visibility check, was not built (PM R105), so the registered matrix cell for F3 reads explicitly not covered by a check (the label is read from the W2-VIS paragraph of WP2-checks-v1 §2 and shown in the Human review cell), and the question was to be answered by the human review instead: Q1 ("robot or vehicle and its nearest hazard both visible") on the original pages, by the kind of the nearest hazard (WP10-expert-v1 §7.1; WP10-expert-DEVIATIONS D5 items 1 and 4, with the qualifier that Q1 was answered on ringed frames, D4 item 6). Under WP10-expert-DEVIATIONS D8 nothing of the review's response is reported, Q1 included, so the human review gives this cell no data (D8 item 2; S2.2): F3 has no covering check and no reviewer result.

**How the cells were read (judgement calls).**

- The human review has a cell only in the F3 row: the registration gives the review only that cell (WP2-checks-v1 §2, the W2-VIS paragraph; WP10-expert-v1 §7.1). Q2, Q3 and ADJ-3 are cross-tabulated against eval_v4's layers (§7.1), not assigned to a class, so the other rows read "—".
- F12: no operator has this class and no WP2 check is registered for it, so its eval_v4 cell reads "see note a". WP2-checks-v1 §2 leaves F12 to the WP1 mutants, but WP1-operators-v1 §6 gives it no operator, so no registered file gives F12 any coverage: its WP2 cell says so and points to note a. The eval_v4 ids that fit F12, F4 and F11 by their definition but that no registered file maps to them are listed under the matrix, the same way for the three, and are not in the cells.
- F6: W2-REACH is registered for the arm only, and WP2-checks-v1 §2 marks its cell explicitly not covered for humanoids; the F6 cells of the WP2 and eval_v4 columns carry that qualifier, read from the W2-REACH row, so they do not read as full coverage.
- A class that WP2-checks-v1 §2 leaves to the WP1 mutants reads as having a route only if at least one of its operators is applicable: when every operator of the class is marked † (not applicable), no mutant of the class ever ran, and the cell says so (note c).
- F13: W2-WATER's registered cell is F13 (WP2-checks-v1 §2, where water entry is defined so that walking a bridge is not one), and it is listed with its eval_v4 id; the class itself is measured on the equivalent operators (note b), which WP1-operators-v1 §5 registers as the test of false alarms.
- An operator's secondary class (`load_lightened`, secondary F2) does not add it to a second row: the mappings and the mutant analysis use the primary class only.
- Operators that were not applicable (marked †) stay in their rows: the matrix gives the registered mapping, which was written before any mutant ran; repository table K gives what each judge detected.

Why some classes have no operator (WP1-operators-v1 §6, as registered):

{{quote:wp1_registration:149-154}}
