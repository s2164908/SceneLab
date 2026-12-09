# Study 2 analysis dry run on the dev records (r1, 25 Oct 2026)

Lane A (an AI agent). Dev data, never reported. `scripts/study2_analysis_dryrun.py` runs Study 2's per-run analysis
on every committed Study 2 dev run record: the 16 dry runs (`artifacts/study2-dry-runs-r1/`) and the two N = 30
dev runs (`artifacts/study2-n30-dev-r1/`). It is offline: no model and no Unity.

```bash
uv run --frozen python scripts/study2_analysis_dryrun.py --out artifacts/study2-analysis-dryrun-r1/report.json --check
```

`report.json` holds, per record: recompute-equality (`recompute`, not final), OC1 by D4's rule with
`catalogue/apartment_v1/catalogue.json`, `run_metrics`' OC2, and OC4's MAST proxies. The report is deterministic, and
`tests/test_study2_analysis_dryrun.py` checks that it regenerates byte for byte.

**What it shows:**

- **Recompute-equality** holds on all 18 records.
- **OC1** computes on every record:
  - no candidate failed a hard M1 gate, so there are no conflicts and nothing is unattributed;
  - SC's OC1 is not applicable.
  - The committed candidates keep only their spec and gate report, so no stored trace or capture is read: the
    stuck-blocker, pusher and DM1b-occluder recoveries are not exercised here.
- **OC2:** no misses.
- **OC4's proxies:**
  - MAST-1.2 (denied out-of-prefix writes) in hi-r3 (1), sc-r2 (2), sc-r3 (2), sc-r5 (1) and hy-n30-r1 (2);
  - MAST-1.3 (denied repeats) in sc-r2 and sc-r5 (1 each);
  - MAST-2.5 is 0 on the three Hy records and `n/a (structural)` elsewhere (relabelled 25 Oct, from `n/a`);
  - MAST-2.6 is not run on the 16 dry runs (their children declare no events) and is 0 on the two N = 30 runs.

**Not run:** `analyze_study2()` refuses these records as not final, because the dev runs made no DVC replays.
Table 2, OC3, OC5 and Q2-H1 to Q2-H5 therefore wait for final records (burn-in).
