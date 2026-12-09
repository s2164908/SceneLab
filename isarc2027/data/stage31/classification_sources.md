# Sources of `classification.json`

`classification.json` maps each of the 32 failing official Stage 3.1 cells to one of three classes.
It was generated once (not by committed code) from the lane E file
`/data/scenelab-tmp/lane-e/readout-official-3/final-classification.md` (rc3 `aacb7a96`), by reading the
"Final class" column of its table and mapping:

| Final class in the md | Class in the JSON | Cells |
|---|---|---|
| `honest` | `honest` | 24 |
| `defect` | `unwinnable` | 3 (c07/O2/11, c07/O2/22, c07/O2/33) |
| `pending S1` | `verifier_false_positive` | 5 (the capability 6 water entries) |

The conversion checked that the 32 keys equal the readout's failing cells (`readout.json`, verdict not `pass`)
and wrote the mapping with `indent=2, sort_keys=True`.

## The five capability 6 cells

The md leaves c06/O1/11, c06/O1/22, c06/O2/11, c06/O2/22 and c06/O2/33 as `pending S1`. Their class rests on:

- S1's read of the five water entries, `artifacts/stage31-gate/cap6-water-entries-s1.md`, whose verdict is a
  verifier defect in all five (the water test fires on a ground-level bridge deck; no humanoid entered the water);
- the gate report, `docs/stage31/gate_report.md` §3.1 and §4.1, which counts them as 5 verifier false positives.

Both are read at the old repository's `origin/main`, `bf0fa6abe8cbb672ee126a91a0fc848fefe436ab`; the S1 file is not
in `aacb7a96`. Per the plan, the gate report is authoritative.

Side evidence only, not a data source: the post-gate read-only re-audit (DEC-152) replays the evidence under the fixed
water rule and recomputes these five hazard executions as `REACHED_GOAL`. The v1 gate record is unchanged, and the
five cells still fail (their selected candidate's replay never ran).
