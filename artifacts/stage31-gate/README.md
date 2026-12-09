# Stage 3.1 gate record and its evidence (1 Nov 2026)

The gate record `stage31-gate/v1` was written once at 21:42 AEDT on Sun 1 Nov 2026 by `scenelab verify-stage31
--require-complete`, run from a clean clone of `stage31-rc3` (`aacb7a96`). It is complete and unsigned. Six of the ten gate
conditions fail, so nothing was signed. The operator accepted the demo plus the blocking-failures report as the end of
Stage 3.1 (DEC-150). The report is [`docs/stage31/gate_report.md`](../../docs/stage31/gate_report.md).

| File | What it is |
|---|---|
| `stage31-gate-v1.json` | A byte copy of the record. The original is `/data/scenelab-stage31/gate/stage31-gate-v1.json`, backed up to `/mnt/cold/backups/gate/gate-record/` |
| `clean-replay.json` | The clean-replay report (`stage31-clean-replay/v1`), an AI agent's replay, labelled as such |
| `adversarial.json` | The adversarial closure report, 30 of 30 cases closed |
| `final-step.summary.json` | Each step of the clean-clone final step, with its exit code and duration |
| `mev-comparison.json` | MEV's 18 memory on/off pairs (`stage31-memory-comparison/v1`) |
| `official-readout.md` | Lane E's readout of the 81 official cells (the classes in it are a mechanical first reading) |
| `official-final-classification.md` | Lane E's final class for each of the 32 failing cells, read cell by cell |
| `cap6-water-entries-s1.md` | Senior lane S1's reading of the 5 capability 6 water entries, a verifier false positive |
| `post-gate-reaudit/` | The post-gate re-audit of 2 Nov (DEC-152): the same evidence re-checked with the fixed tools. It is NOT a gate record |
| `feasibility-audit/` | Lane RV's post-gate feasibility audit of the 36 revealed tasks (DEC-153) |

The official run's raw evidence stays on `/data/scenelab-stage31/runs/` and on the external HDD. `SHA256SUMS` pins
the files above.
