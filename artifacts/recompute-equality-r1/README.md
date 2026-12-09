# Recompute-equality of the analysis on the smokes (r1, 25 Oct 2026)

Lane A (an AI agent), at the manager's request. Dev data, never reported. 06 §14 and 07 §5 ask that `analyze_stage3()`
regenerate every number from the raw records, and that regenerating give byte-identical output: the
"recompute-equality report". This is that check, run early on the three campaign-v2 smokes. The burn-in run of it is
for W5. It is offline: no model and no Unity.

```bash
uv run --frozen python scripts/recompute_equality.py check \
  --case smoke1=/data/scenelab-evidence/stage3-burnin-smoke-2026-10-23/raw,artifacts/analysis-dryrun-r1/thresholds-smoke.json \
  --case smoke2=/data/scenelab-evidence/stage3-burnin-smoke2-2026-10-23/raw,artifacts/analysis-dryrun-r1/thresholds-smoke2.json \
  --case smoke3=/data/scenelab-evidence/stage3-burnin-smoke3-2026-10-23/raw,artifacts/analysis-dryrun-r1/thresholds-smoke3.json \
  --manifest fixtures/v2/defects/manifest.json --out artifacts/recompute-equality-r1/report.json
```

**What is regenerated.** For each smoke, `analysis_dryrun.dry_run` runs with every output kept whole (not the
dry run's two-level summary). That covers:

- each run record's and each derived record's recompute-equality;
- the whole `analyze_stage3()` (its output, or its refusal);
- every section on its own, the derived rows included.

It runs twice, each time in a fresh Python process, under `PYTHONHASHSEED` 0 and 1, so any output that depends on set
or hash order would show. The two outputs are compared byte for byte, with sorted keys.

**Result: identical on all three smokes** (`report.json` gives each output's sha256 and size):

| Smoke | Records | Derived | Output | sha256 (both runs) |
|---|---|---|---|---|
| 1 | 1 (MA, G) | 1 (MA-1shot) | 20,604 bytes | `120298915b00…` |
| 2 | 3 (MA, A, B×3; R) | 1 (B(k = 1)) | 28,836 bytes | `acd1e71145c4…` |
| 3 | 3 (S\*, S\*-struct, the prevalence arm's MA-static) | 0 | 25,007 bytes | `d0e1715fffbd…` |

Every record and derived record recomputes equal. As in `analysis-dryrun-r1`, the whole analysis refuses each smoke
as partial; its refusal message is part of the compared output. Every section, the derived rows included, computes
or names what it lacks.

**The derived rows' columns** (the manager's question). Each column of a derived Table 1 row is re-derived from the
records, with one exception: the replay reports' gate verdicts.

- `recompute_derived` re-derives the selection, the spec, `same_as_parent_selection`, the replays' seeds, inputs and
  receipts, and DVC from the reports. The analysis computes missing blocks, the paired difference and the groups from
  the records.
- The verdicts inside the derived record's stored replay reports are taken as stored. They feed DVC per seed and the
  static-dynamic gap column.
- The threshold self-check (`scripts/stage3_threshold_sensitivity.py`) re-verifies run records' selected replays from
  their stored episodes, but not the derived arms' replays.

**The CI-sized test.** `tests/test_recompute_equality.py` regenerates a small complete synthetic campaign twice: 40
records written as a raw directory, with three MA-1shot derived records. The whole analysis, Table 1 and the derived
rows compute, and the outputs are identical. It is marked slow (two processes, about 5 s).

The stamped S\* fixture case of `analysis-dryrun-r1` (`smoke3-with-fixture.json`) is not repeated here. It replaces a
record in place, while this check reads raw directories as they are.
