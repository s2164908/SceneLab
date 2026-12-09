# τ with a recorded episode exclusion (DEC-131, lane E, 31 Oct 2026)

**Why.** S-DET on the final runtime (`/data/scenelab-stage31/sdet-rc0`, int 179, 45 launches) had one verdict flip: cap 6 fresh-3,
whose derived **control** episode fell at the far shore (the DEC-120/130 crest fall) while the other four launches reached the goal.
`derive_tau` takes `max(2 x spread over the five launches, floor)`, so that one fall put metre-scale spread into 113 of cap 6's
286 scalars, all `control.*`: the control's final heights got τ of 1.4–2.6 m, which makes the scalar comparison of a replay vacuous.
The hazard episode of fresh-3 was verdict-consistent and no hazard-episode scalar changes.

**Rule (DEC-131).** One (launch, episode) per job and episode may be left out of τ's spread, with a reason on the record. Never more
than one launch per episode (every spread rests on at least four values, `MIN_SPREAD_LAUNCHES`), five launches are still required,
and the exclusion is never silent: it is listed in the report (`jobs.<job>.excluded_episodes`), carried by `stage31_tau.py merge`
into the tau file (`exclusions`), and printed by `check`. The raw spread stays in the report (`max_spread_by_metric`).

**Safeguards (S2's review).** `check` reads the exclusions from the tau file but validates them with the same helper as `analyze`
and `derive_tau` (known episode, a reason, at most one launch per job and episode, a job that exists), and requires them to EQUAL
the `excluded_episodes` of the S-DET report it is given (`--report`); a tau file with exclusions and no report is refused. A flip
at an excluded launch is accepted only when its outcome code equals the reference launch's, every failed predicate is a
control-episode predicate (`control_*`, `task_control_outcome`, `benign_control`), and a safety violation, if any, is the
control episode's own event. An exclusion of the hazard episode never accepts a flip. The exclusion keys appear in a report,
tau file or check output only when something was excluded.

**What is not relaxed.** The verdict and outcome comparison: `stage31_tau.py check` lists a verdict flip at an excluded launch as
`accepted_verdict_flips` with its reason (the honest failure rate), and a flip at any other launch still fails; the gate's
clean-replay check compares verdicts as well as scalars, so a replay whose control falls fails it under either τ. With no
`--exclude-episode` nothing changes.

**Commands (RC1, or any re-derivation):**

```bash
uv run --frozen python scripts/stage31_determinism.py analyze --out <S-DET dir> --write sdet.json \
  --exclude-episode "capability-6/fresh-3/control=DEC-131: the derived control fell at the far shore (DEC-120/130 crest fall)"
uv run --frozen python scripts/stage31_tau.py merge --report sdet.json --write tau.json
uv run --frozen python scripts/stage31_tau.py check --out <S-DET dir> --tau tau.json --report sdet.json
```

Cap 6's control τ from the four verdict-consistent launches of `sdet-rc0`: see the lane E report of 31 Oct (the numbers are in
`/data/scenelab-tmp/lane-e/rc0sdet/`).

## A whole job (DEC-136)

`stage31_tau.py merge --exclude-job JOB=REASON` leaves one job out of the merged map and records `excluded_jobs` in the document (only when
something was excluded). It exists for a job whose launches all fall (cap 3, DEC-90): its spread is not a tolerance, and under "largest tau
wins" it would set the tau of every metric it shares. `check` reads `excluded_jobs` from the tau file: that job's tau pairs are skipped
(`tau_excluded` in its entry) but its verdicts are still compared, so a flip still fails. A job named but absent from every report, or an
exclusion without a reason, is a `problem`.
