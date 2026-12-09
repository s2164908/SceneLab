English translation of `WP4-before-DEVIATIONS.md` (sha256 `74d8ba3ae9957af786c144b20b0b60bd2380578a195fb92bd5701aae777846d4`). The Chinese original is authoritative. Translated by an LLM agent; reviewed against the original paragraph by paragraph by a second LLM agent. Internal names are replaced as listed in README.md.

# Deviations from and post-hoc additions to WP4-before (append-only)

Registration: `WP4-before.md`, sha256 `61e13bef3207ace71ee4eee553be2772363c036dad77936621744565501cde70`. Each entry here states: whether it was made before or after seeing the data, why, and what was changed or added. The registration text is not changed.

## D1: §6.5 "the trajectory determines the verdict" gets an additional reading with all arms combined (post-hoc addition, descriptive only)

- **Recorded:** the rerun-and-checking agent, 2026-11-08T10:51:12 (local time) (`date -Iseconds`); the coordinating agent's ruling [decision record].
- **Before or after seeing the data:** after. The 700 launches before the fix had all been run by 11/08 00:05, and the rerun-and-checking agent had looked at all the results; the data-and-pipeline agent found the counterexample below on 11/08 when producing the per-launch table under §6.5.
- **The registered metric is not changed and remains the main result:** §6.5 uses `trajectory_sha256`, i.e. the hash of the hazard arm's `telemetry/actors.csv`, as a proxy for the index order (§4). On this measure:
  - 7 candidates showed both verdicts;
  - of these, 6 have repeated trajectories and can be tested;
  - 5 agree, 1 is a counterexample: `s31-fc7cad059e6014d52013`, rounds 5 and 6.
- **Why it is added:**
  - this only counterexample comes from an arm the registered proxy does not cover. In fc7cad's rounds 5 and 6 the hazard-arm trajectories are the same and the verdicts opposite; the predicates judged false are all predicates of the benign control (`control_*`).
  - besides the hazard arm, a launch may also run a benign-control arm (`evidence/control/`) and a `forced_entry/` arm. Of the 70 candidates, 53 have a control arm, and 6 of those also have a forced_entry arm. The control arm's trajectory also changes between rebuilds, 5–10 trajectories per candidate.
  - in those two launches of fc7cad the control-arm trajectories differ: round 5 PASS, round 6 FAIL. The control trajectory judged FAIL also occurred in round 4, which was likewise judged FAIL.
- **The added reading (descriptive only):** the trajectories of all arms (the `actors.csv` hashes of the hazard arm, the control arm and the forced_entry arm) are combined into one set and tested again:
  - of the 7 candidates that showed both verdicts, 4 have repeated trajectory combinations and can be tested: 0 counterexamples;
  - 3 (fc7cad, `s31-a62121eb0d3b44adfff3`, `s31-cb4c3a0f1b89306db2ce`) have a different combination in every launch and cannot be tested;
  - fc7cad's control arm alone: of 7 distinct trajectories, 3 occur repeatedly, each with only one verdict.
- **How it is reported:** the two readings side by side, the registered one (hazard arm, 6 and 1) first, this one marked "post-hoc addition, descriptive only". Very few candidates can be tested, so the main text must not say "it holds for all 70".
- **Data:** the hashes of each arm are exported read-only from `wp4-before/launches/*/evidence/` by `v4/wp4-before-posthoc/export_arm_hashes.py` and written to `v4/wp4-before-posthoc/wp4_before_arm_hashes.csv`. The sha256 of both are in the next line (added after the export). Held back until 11/15 under [decision record]. [translator's note: as in the original; the sha256 are not in the next line but in the item "Export" two items further on.]
- **Effect on WP4-after:** the `WP4-after.md` draft is not frozen yet; its §6.1 has already been changed to compute over all arms ([decision record]). This is not a deviation from WP4-before.
- **Export (2026-11-08T10:54:31 (local time)):** `export_arm_hashes.py` sha256 `101e1902cf5010b424ecd977811a6c0c96675ca4fd492a30ec2d30a694ab0f2a`; `wp4_before_arm_hashes.csv` sha256 `5a46f56fe8f850a7650a72b7a717f1cc23d91a29fb43ac76b787af9c9e05bd25`.
  - 700 rows; the hazard-arm hash of every row has been checked against `launches.csv`, and the verdict of every row against `launch.json`.
  - recomputed from this CSV: hazard arm only, 6 testable and 1 counterexample; all arms combined, 4 testable and 0 counterexamples.
  - both files have been made read-only, and their sha has also been written into `v4/wp4-before-posthoc/SHA256SUMS`.
