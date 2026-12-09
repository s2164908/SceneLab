# Stage 3 v2 fixtures

Generated files; never edit them by hand.

| Directory | Written by | What it holds |
|---|---|---|
| `scenes/`, `goals/`, `catalogues/`, `patches/` | `scripts/make_v2_fixtures.py` | The canonical SceneSpec v2 and GoalSpec v2 pair per family, the development catalogues (`placeholder: true`) and a patch (S3-B08; conventions in [`../../schemas/v2/README.md`](../../schemas/v2/README.md)) |
| `defects/` | `scripts/make_v2_defect_fixtures.py` | Seeded roots and their one-field controls for the 05 §9.2 library on the canonical scenes, as canonical bytes, with `manifest.json` (hashes, injection pointer, lintability class and label) (S3-B13) |

Both scripts take `--check`, which fails when a committed file differs from what they would write.

## Status (S3-B13)

- **Verified offline (2026-10-15):** `test_fixture_regeneration` (two builds give the same bytes and the
  committed fixtures match the manifest's hashes) and the rest of `tests/verify_v2/test_defects.py`: each
  seeded root differs from its control in the one injected field; no defect id reaches a fixture's bytes;
  every non-VIS-0 seeded root passes the shared pre-check, D15 fails it and D9 is labelled
  `needs_t0_evidence`; `compare_replays` reports identical replays, the first divergent step and the
  largest deviation per column; control bands are `[min - tau, max + tau]`.
- **Development fixtures only:** they are bound to the canonical scenes, not to E2's clean references.
  D7 and D11 need reference geometry (a forced hairpin, a planter near a turn vertex) and wait for S3-B33
  and S3-B34; the Track R fixtures are the same tasks bound to those references.
- **Not verified:** determinism on real replay telemetry (burn-in, 05 §13), and the control bands, which
  need the pre-campaign control runs.
