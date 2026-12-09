# The post-gate re-audit (2 Nov 2026): NOT a gate record

After the operator accepted the gate outcome (DEC-150), the defects the gate found were fixed on int (DEC-151,
DEC-152). Lane E then re-ran the gate's checks read-only on the same official evidence, from a clean clone of int at
`7d05abc8`. These files are that re-audit. The gate record `../stage31-gate-v1.json` stands as written.

| File | What it is |
|---|---|
| `REAUDIT.md` | The 17 checks, v1 against the re-audit, the 5 evidence-replay mismatches, and why the 5 cells cannot pass |
| `LABEL.txt` | The label written with the run |
| `post-gate-record.json` | The re-audit's output in the gate-record format (written to a dry-run path, never to the gate directory) |
| `clean-replay.json` | The re-audit's clean-replay report (real `uv sync --frozen`) |
| `readout-final.md` | Lane E's readout of the 81 cells under the fixed code |

**Reading `readout-final.md`.** Its class column is the readout tool's mechanical first reading, not the final
classification. Its "defect 8" is the 5 capability 6 water-entry cells (stored differs from recomputed) plus c01/C/33,
c03/C/22 and c03/C/33. Lane E read those three cell by cell and classed them honest. The final classes are in
[`../official-final-classification.md`](../official-final-classification.md) and in `docs/stage31/gate_report.md` §3.1:
24 honest, 5 verifier false positives, 3 unwinnable.
