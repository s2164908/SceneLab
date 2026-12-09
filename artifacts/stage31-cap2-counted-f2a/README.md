# Counted cap 2, seeds 11/22/33 (lane C, 28 Oct 2026)

Clean checkout of int/stage31 f2a3217f (integration 34: DEC-70 attach rule, joint events with `holder`, NaN fix), the
cap-2 fixture job with the seed and purpose changed, one Unity launch per seed with the seeded perturbation, each
verified by that tree's `scripts/verify_stage31_job.py`. All three: PLACED, passed, no failed predicate;
held error from joint creation 0.3-0.4 mm, relative rotation 0.25-0.60 deg, joint window 7.5-7.8 s,
placement 0.0 m / 0.9-1.0 deg. Compact set per seed (c_seedNN): job, metrics, receipt, contacts, joint events,
build manifest, verification, telemetry/actors.csv. Full bundles (with rotations.csv, logs) stay under
/data/scenelab-tmp/lane-c/f2a-tree/artifacts/stage31-cap2-counted-f2a/seedNN.
