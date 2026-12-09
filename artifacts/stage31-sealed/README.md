# Stage 3.1 sealed sets (RV, firewalled) — hash index only

Written 2026-10-29 by the firewalled RV session from `docs/stage31/grammar_v1.md`, the frozen
TaskTruthV3 schema and plan §1–§2, against int/stage31 `88ee0054` (K0 freeze). The prompts and
truth records live outside git in `/data/scenelab-stage31/sealed/` (directory 0700, files 0600);
only this prompt-free sha256 index is committed. Operator signing happens at K1 (Mon 2 Nov).

`index.json` holds, for R1, R2, O1, O2 and one spare each, the set hash and the per-task
prompt/truth hash. Check with:

    uv run python scripts/make_stage31_sealed.py --check --index artifacts/stage31-sealed/index.json
    uv run python scripts/check_stage31_sealed.py --directory /data/scenelab-stage31/sealed \
        --index artifacts/stage31-sealed/index.json

The blind check needs the geometry-pin step in `reference_factory.py` (branch
`s31-rv/reference-geometry-pins`): without it the references of capabilities 5–7 keep the
canonical cliff and lake and fail fidelity against any non-canonical pin.

## Saturday 7 Nov checks (RV runs them; the reports hold counts and pass/fail only)

```
uv run python scripts/make_stage31_sealed.py --check
uv run python scripts/check_stage31_sealed.py --directory /data/scenelab-stage31/sealed --index artifacts/stage31-sealed/index.json
uv run python scripts/audit_stage31_sealed_overlap.py --require-ledger --ledger <ledger.jsonl> [--rendered-memory <block.txt> ...]
```

The overlap audit compares every sealed prompt (R1, R2, O1, O2 and their spares) with the public sets,
the ledger records (text, task hash, layout hash, feature vector) and any rendered memory block, using
8-grams. `uv run scenelab memory audit` is not used for sealed prompts: it prints the matching n-grams.
