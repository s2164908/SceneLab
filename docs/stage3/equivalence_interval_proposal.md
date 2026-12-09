# The interval for the equivalence reading: a proposal (23 Oct 2026)

**For the operator at Prereg-1.** This file proposes; nothing in the analysis changes until the operator decides.
`eval_v2.stats.newcombe` stays the default. Tango's interval is added beside it as `eval_v2.stats.tango`, unused. This
closes gap 7 of the readiness snapshot ([`prereg1_readiness_2026-10-23.md`](prereg1_readiness_2026-10-23.md)). Lane A (an AI
agent) prepared it at the manager's request, offline, with no model and no Unity.

## The finding

C2's null reading, "no organisational effect of 15 points or more", fires when the 90% interval of the paired DVC
difference lies inside ±0.15 (06 §5.3; 04: "90% interval inside ±15 points"). That is a TOST at α = 0.05 (two one-sided
tests, one at each margin), so at a true difference of exactly 0.15 it should fire at most 5% of the time. 06 §6.2
computed its precision with Newcombe's method 10, and 06 says "equivalence is stated only when attained". The pre-merge
review (HANDOFF §7) found that "Newcombe's method 10 collapses to zero width under near-perfect concordance, so the null
reading … can fire on almost all-concordant data (about 13% at a true 15 pp difference with no discordance the other way,
n = 48)". The code reads it from `Contrast.ci90 = newcombe(p, Z90)` (`eval_v2/confirmatory.py`).

## Method

**Enumeration.** `scripts/equivalence_interval_study.py` enumerates the paired-binary model exactly. The n blocks are
independent, and each is "both pass", "MA only", "comparator only" or "neither" with fixed probabilities. There is no
simulation.

**Grid:**
- n ∈ {24, 32, 40, 48, 56};
- total discordance D ∈ {0.10, 0.20, 0.30}, split p10 = (D + Δ) / 2 and p01 = (D − Δ) / 2;
- true Δ ∈ {0, 0.10, 0.15};
- the review's one-way case (p01 = 0, D = Δ);
- concordant blocks split half both-pass, half both-fail, as the design history's `equiv_newcombe` did, with an 80%
  both-pass sensitivity.

**Checks.** The script reproduces 06 §6.2's Newcombe equivalence table (for example 0.48 / 0.15 / 0.03 at n = 24) and the
review's 13% (0.134), both tested. Results: `artifacts/equivalence-interval-r1/results.json` and `results_both0.8.json`.

**The intervals compared, all at 90%:**
- **Newcombe's method 10:** the plan's (`stats.newcombe`). The cross-check found that it uses φ without Newcombe's own
  correction, so it is not quite the published method; that is the fifth interval below.
- **Tango's (1998) score interval:** every Δ whose score statistic, with the restricted maximum-likelihood p01, stays
  within z. It reads only the discordant counts and n.
- **The exact conditional interval:** Clopper–Pearson on the discordant blocks, scaled by the observed discordance m / n.
- **Agresti and Min's (2005) interval:** a Wald interval after adding ½ to each cell.
- **Newcombe's method 10 as published** (`newcombe_published` in the script, added after the cross-check): the plan's
  arithmetic with Newcombe's correction to φ, whose numerator AD − BC becomes max(AD − BC − N/2, 0) when AD > BC.
  Tables 1–6 predate it and show the plan's arithmetic as "Newcombe 10"; Table 7 sets the two side by side.

A Jeffreys (Bayesian) interval was not computed. It needs a numerical posterior per table, and the intervals above
already separate the candidates.

## Results

**Table 1. False equivalence at a true Δ = 0.15** (the chance the 90% interval lies inside ±0.15; a valid TOST keeps it at or below 0.05)

| n | Setting | Newcombe 10 | Tango | Agresti–Min | Exact conditional |
|---|---|---|---|---|---|
| 24 | D = 0.20 | 0.065 | 0.022 | 0.065 | 0.278 |
| 24 | D = 0.30 | 0.020 | 0.004 | 0.020 | 0.057 |
| 24 | one-way (p01 = 0) | 0.106 | 0.020 | 0.106 | 0.505 |
| 32 | D = 0.20 | 0.084 | 0.045 | 0.084 | 0.228 |
| 32 | D = 0.30 | 0.037 | 0.014 | 0.037 | 0.038 |
| 32 | one-way (p01 = 0) | 0.122 | 0.037 | 0.122 | 0.464 |
| 40 | D = 0.20 | 0.090 | 0.041 | 0.073 | 0.241 |
| 40 | D = 0.30 | 0.051 | 0.029 | 0.043 | 0.053 |
| 40 | one-way (p01 = 0) | 0.130 | 0.049 | 0.130 | 0.432 |
| 48 | D = 0.20 | 0.091 | 0.048 | 0.065 | 0.245 |
| 48 | D = 0.30 | 0.060 | 0.043 | 0.052 | 0.058 |
| 48 | one-way (p01 = 0) | 0.134 | 0.057 | 0.057 | 0.567 |
| 56 | D = 0.20 | 0.082 | 0.044 | 0.068 | 0.241 |
| 56 | D = 0.30 | 0.063 | 0.041 | 0.055 | 0.062 |
| 56 | one-way (p01 = 0) | 0.117 | 0.063 | 0.063 | 0.532 |

**Table 2. Attaining equivalence at a true Δ = 0** (06 §6.2's quantity; Newcombe's column reproduces it)

| n | Setting | Newcombe 10 | Tango | Agresti–Min | Exact conditional |
|---|---|---|---|---|---|
| 24 | D = 0.10 | 0.477 | 0.216 | 0.477 | 0.834 |
| 24 | D = 0.20 | 0.147 | 0.045 | 0.147 | 0.337 |
| 24 | D = 0.30 | 0.033 | 0.005 | 0.033 | 0.068 |
| 32 | D = 0.10 | 0.706 | 0.526 | 0.706 | 0.880 |
| 32 | D = 0.20 | 0.306 | 0.162 | 0.306 | 0.356 |
| 32 | D = 0.30 | 0.085 | 0.028 | 0.085 | 0.058 |
| 40 | D = 0.10 | 0.834 | 0.626 | 0.784 | 0.942 |
| 40 | D = 0.20 | 0.453 | 0.295 | 0.392 | 0.502 |
| 40 | D = 0.30 | 0.172 | 0.101 | 0.144 | 0.125 |
| 48 | D = 0.10 | 0.905 | 0.787 | 0.850 | 0.962 |
| 48 | D = 0.20 | 0.573 | 0.462 | 0.531 | 0.595 |
| 48 | D = 0.30 | 0.283 | 0.209 | 0.230 | 0.222 |
| 56 | D = 0.10 | 0.934 | 0.862 | 0.915 | 0.988 |
| 56 | D = 0.20 | 0.660 | 0.523 | 0.637 | 0.712 |
| 56 | D = 0.30 | 0.384 | 0.284 | 0.328 | 0.299 |

**Table 3. The equivalence reading at a true Δ = 0.10** (inside the margin, so neither an error nor the target)

| n | Setting | Newcombe 10 | Tango | Agresti–Min | Exact conditional |
|---|---|---|---|---|---|
| 24 | one-way (p01 = 0) | 0.292 | 0.080 | 0.292 | 0.786 |
| 24 | D = 0.20 | 0.105 | 0.035 | 0.105 | 0.305 |
| 24 | D = 0.30 | 0.027 | 0.004 | 0.027 | 0.063 |
| 32 | one-way (p01 = 0) | 0.367 | 0.156 | 0.367 | 0.788 |
| 32 | D = 0.20 | 0.179 | 0.098 | 0.179 | 0.282 |
| 32 | D = 0.30 | 0.060 | 0.021 | 0.060 | 0.048 |
| 40 | one-way (p01 = 0) | 0.423 | 0.223 | 0.423 | 0.794 |
| 40 | D = 0.20 | 0.226 | 0.132 | 0.185 | 0.340 |
| 40 | D = 0.30 | 0.102 | 0.060 | 0.087 | 0.086 |
| 48 | one-way (p01 = 0) | 0.467 | 0.280 | 0.280 | 0.898 |
| 48 | D = 0.20 | 0.256 | 0.180 | 0.218 | 0.345 |
| 48 | D = 0.30 | 0.145 | 0.107 | 0.121 | 0.123 |
| 56 | one-way (p01 = 0) | 0.460 | 0.329 | 0.329 | 0.897 |
| 56 | D = 0.20 | 0.265 | 0.180 | 0.247 | 0.400 |
| 56 | D = 0.30 | 0.176 | 0.124 | 0.152 | 0.148 |

**Table 4. 90% coverage across the 45 scenarios** (min, median, max)

| Interval | Min | Median | Max |
|---|---|---|---|
| Newcombe 10 | 0.832 | 0.882 | 0.920 |
| Tango | 0.869 | 0.897 | 0.972 |
| Agresti–Min | 0.832 | 0.906 | 0.979 |
| Exact conditional | 0.396 | 0.901 | 0.996 |

**Table 5. A minimum-discordance rule on Newcombe** (equivalence only with at least k discordant blocks)

| n | False equivalence, Δ = 0.15 one-way: k = 0 / 2 / 4 / 6 | Attainment, Δ = 0, D = 0.20: k = 0 / 2 / 4 / 6 |
|---|---|---|
| 24 | 0.106 / 0.000 / 0.000 / 0.000 | 0.147 / 0.114 / 0.073 / 0.000 |
| 32 | 0.122 / 0.085 / 0.000 / 0.000 | 0.306 / 0.299 / 0.229 / 0.089 |
| 40 | 0.130 / 0.118 / 0.000 / 0.000 | 0.453 / 0.451 / 0.424 / 0.330 |
| 48 | 0.134 / 0.130 / 0.076 / 0.000 | 0.573 / 0.573 / 0.565 / 0.513 |
| 56 | 0.117 / 0.116 / 0.093 / 0.000 | 0.660 / 0.660 / 0.658 / 0.638 |

**Table 6. Sensitivity to how concordant blocks split** (false equivalence at Δ = 0.15 one-way; half vs 80% both-pass)

| n | Newcombe 10 (0.5 / 0.8) | Tango (0.5 / 0.8) | Agresti–Min (0.5 / 0.8) |
|---|---|---|---|
| 24 | 0.106 / 0.095 | 0.020 / 0.020 | 0.106 / 0.106 |
| 32 | 0.122 / 0.085 | 0.037 / 0.037 | 0.122 / 0.122 |
| 40 | 0.130 / 0.064 | 0.049 / 0.049 | 0.130 / 0.130 |
| 48 | 0.134 / 0.060 | 0.057 / 0.057 | 0.057 / 0.057 |
| 56 | 0.117 / 0.063 | 0.063 / 0.063 | 0.063 / 0.063 |

**Table 7. Newcombe's method 10: the plan's arithmetic against the published method** (false equivalence at a true
Δ = 0.15; Tango beside them)

| n | Setting | Plan's (`stats.newcombe`) | As published | Tango |
|---|---|---|---|---|
| 24 | D = 0.20 | 0.065 | 0.064 | 0.022 |
| 24 | D = 0.30 | 0.020 | 0.020 | 0.004 |
| 24 | one-way (p01 = 0) | 0.106 | 0.105 | 0.020 |
| 32 | D = 0.20 | 0.084 | 0.065 | 0.045 |
| 32 | D = 0.30 | 0.037 | 0.025 | 0.014 |
| 32 | one-way (p01 = 0) | 0.122 | 0.118 | 0.037 |
| 40 | D = 0.20 | 0.090 | 0.058 | 0.041 |
| 40 | D = 0.30 | 0.051 | 0.034 | 0.029 |
| 40 | one-way (p01 = 0) | 0.130 | 0.049 | 0.049 |
| 48 | D = 0.20 | 0.091 | 0.062 | 0.048 |
| 48 | D = 0.30 | 0.060 | 0.044 | 0.043 |
| 48 | one-way (p01 = 0) | 0.134 | 0.057 | 0.057 |
| 56 | D = 0.20 | 0.082 | 0.064 | 0.044 |
| 56 | D = 0.30 | 0.063 | 0.050 | 0.041 |
| 56 | one-way (p01 = 0) | 0.117 | 0.063 | 0.063 |

As published, Newcombe's 90% coverage across the 45 scenarios is 0.862 / 0.911 / 0.979 (min / median / max), against the
plan's 0.832 / 0.882 / 0.920. Its one-way false equivalence at 80% both-pass is 0.046 / 0.042 / 0.049 / 0.057 / 0.063 for
n = 24 to 56 (0.105 / 0.118 / 0.049 / 0.057 / 0.063 at half). At Δ = 0 and n = 24 it attains equivalence 0.47 / 0.14 /
0.03 at 10 / 20 / 30% discordance, against 06 §6.2's 0.48 / 0.15 / 0.03, which the plan's arithmetic reproduces.

## Reading the tables

- **Newcombe 10 lets the reading fire too often**, and not only in the review's one-way case. At a true 15-point
  difference the false-equivalence rate is 0.106 to 0.134 one-way and 0.065 to 0.091 at 20% discordance in both
  directions (Table 1), against the 0.05 a TOST promises. It is the narrowest interval, which is why it attains
  equivalence most often at Δ = 0 (Table 2). Its 90% coverage falls to 0.832 (Table 4).
- **Its errors depend on a nuisance parameter:** how concordant blocks split between both-pass and both-fail (Table 6).
  The one-way rate at n = 40 is 0.130 at half both-pass but 0.064 at 80%. The analysis cannot know that split in advance.
- **A minimum-discordance rule does not repair it** (Table 5).
  - Requiring at least 6 discordant blocks removes the one-way false equivalences, because those come from a few
    one-sided discordant blocks. But it also removes attainment at n = 24 (0.147 to 0.000).
  - It leaves the two-way 20%-discordance errors (0.08 to 0.09) untouched, since those tables have many discordant
    blocks.
  - No single k fixes both.
- **The exact conditional interval is unusable for this reading.** Scaling by the observed m / n ignores the discordance's
  own uncertainty, so it collapses with few discordant blocks: 0.23 to 0.57 false equivalence, with coverage down to 0.40.
- **Agresti–Min** is close to nominal at n ≥ 48, but as wrong as Newcombe one-way at n ≤ 40 (0.106 to 0.130).
- **The review's 13% is mostly the plan's arithmetic, not Newcombe's method** (Table 7). With Newcombe's correction to φ
  the one-way rate at n = 48 is 0.057, the same as Tango's, and at n = 40 to 56 one-way it matches Tango.
  - But the published method still fails where the plan's does at small n: 0.105 and 0.118 one-way at n = 24 and 32.
  - It is 0.058 to 0.065 at 20% two-way discordance for every n, where Tango is 0.022 to 0.048.
  - It still depends on the concordant split: 0.105 one-way at n = 24 with half both-pass, 0.046 with 80%.
  - So the correction narrows the gap but does not change the recommendation.
- **Tango's score interval keeps the false-equivalence rate at or below about 0.05 across the grid:**
  - it is 0.004 to 0.049 everywhere except n = 48 and 56 one-way, at 0.057 and 0.063, a small excess from the
    discreteness of the counts;
  - its median coverage is 0.897, against a nominal 0.90;
  - it never has zero width: with every block concordant it is ±z² / (n + z²), ±0.053 at n = 48, where Newcombe's is
    exactly [0, 0];
  - it depends on the discordant counts and n only, so the concordant split cannot move it (Table 6).

## Recommendation (for the operator at Prereg-1)

**E1. The equivalence reading uses Tango's score interval** (90%, both bounds inside ±0.15), with no extra rule. It is the
only candidate whose false-equivalence rate stays near the TOST's 5% across the grid. Its small excess at n = 48 and 56
one-way (0.057, 0.063) is discreteness, not collapse; a k ≥ 2 rule would trim it to 0.053 and 0.062 at almost no cost to
attainment, which is optional.

**The price is a lower chance of attaining equivalence when there is no difference.** At n = 48 it is 0.79 / 0.46 / 0.21
instead of 0.90 / 0.57 / 0.28 at 10 / 20 / 30% discordance. 06 §6.2's equivalence table would be replaced by Table 2's
Tango column, and the null wording stays "inconclusive / no large effect" unless equivalence is attained.

**E2 (optional, my lean is yes): Tango for every reported paired-difference interval.** That covers Table 1's 95%
intervals, C2 by track, the sensitivities and the secondary estimates, so a reader never sees two intervals for one
contrast. The plan's Newcombe arithmetic also under-covers at 90% here (median 0.882, minimum 0.832); Newcombe as
published over-covers instead (median 0.911, maximum 0.979). If the operator declines E2, Newcombe stays for the reported
estimates and Tango is used only for the equivalence decision. The two then disagree only near the margins.

**E3 (new, from the cross-check): if Newcombe stays anywhere, it is Newcombe's method as published.** `stats.newcombe`
omits Newcombe's correction to φ (see the cross-check below), while 06 and the plan call it "Newcombe's method 10". If
the operator keeps Newcombe for the equivalence reading (item 13's other option) or declines E2, I propose correcting
`stats.newcombe` to the published method. That is one function. It moves every reported Newcombe interval slightly, and
06 §6.2's n = 24 table becomes 0.47 / 0.14 / 0.03. The other option is to keep the plan's arithmetic and describe it in
06 and Prereg-1 as Newcombe's square-and-add interval without his correction to φ. With E1 and E2 both accepted,
Newcombe leaves the reported numbers, and E3 only touches 06 §6.2's wording. Item 13 therefore has three readings, not
two: the plan's arithmetic, Newcombe as published, and Tango.

**What does not change:**
- the confirmatory tests (the exact sign test on discordant blocks, Holm);
- the margin (±0.15) and the 90% level;
- DVC.

**Implementing E1** is one line in `eval_v2/confirmatory.py` (`ci90=tango(p, Z90)`), plus the 06 §6.2 and §5.3 text and
a Prereg-1 checklist §4 bullet. E2 also changes `ci95` and the `newcombe` call sites in `analyze.py` and `secondary.py`.
`stats.tango` and its tests are already in place.

## Cross-check of `stats.tango` (before the freeze)

**Checks that passed:**
- **By construction:** the closed form at all-concordant tables, symmetry, and coverage near nominal across the grid
  (tests).
- **An independent implementation agrees on every table of n ≤ 56**, at 90% and at 95%. `scripts/tango_crosscheck.py`
  shares no code with `stats.tango`. It finds the restricted maximum-likelihood p01 by bisection on the derivative of the
  multinomial log-likelihood, not from the closed-form root of the quadratic, writes the variance from its definition,
  and finds the interval by its own bracketing. Over all 32,508 tables of n = 1 to 56 the largest difference in either
  bound is 1.2 × 10⁻¹³ at 90% and 7.0 × 10⁻¹³ at 95%, against the 10⁻⁶ asked
  (`uv run --frozen python scripts/tango_crosscheck.py --max-n 56`, and again with `--z 1.959963984540054`). A not-slow
  test runs it on every table of n ≤ 6.
- **Published values, to the 4 dp printed:**
  - Fagerland, Lydersen and Laake's (2014) airway hyper-responsiveness table (1, 1, 7, 12): −0.5172 to −0.0260, the
    "AS(Tango)" row of the ratesci vignette
    "[4: Paired contrasts](https://archive.linux.duke.edu/cran/web/packages/ratesci/vignettes/paired_contrasts.html)".
  - The Cavo et al. (2012) table of the same authors' book: −0.1240 to −0.0054. The edge tables (0, 3, 0, 0) and
    (0, 0, 3, 0): −0.1230 to 1 and −1 to 0.1230. All three come from the contingencytables package's tests
    ([`tests/testthat/test-ch8.R`](https://github.com/ocbe-uio/contingencytables/blob/master/tests/testthat/test-ch8.R)).
    The test names the data, not the counts. I read them as (59, 6, 16, 80), which gives the package's estimate
    −0.0621. Four methods then match its printed intervals: Tango, Wald, Agresti–Min and Newcombe as published.
  - All of these are pinned as tests. Agresti–Min matches both packages too (−0.4932 to −0.0285; −0.1182 to −0.0045).

**Not obtained:** the papers' own tables. Tango (1998) and Fagerland et al. (2014) are journal articles I could not read,
so the published values above are the two R packages' printed outputs on the papers' example data, not the papers'
tables. The independent implementation stands on its own.

**What the cross-check found: `stats.newcombe` is not Newcombe's method 10 as published.**
- Newcombe's φ estimate replaces AD − BC by max(AD − BC − N/2, 0) when AD > BC. `stats.newcombe` uses AD − BC
  uncorrected, as the plan's arithmetic did.
- On the published tables it gives −0.5017 to −0.0361 (AHR) and −0.1174 to −0.0059 (Cavo), and zero width at
  (1, 0, 0, 1). The published values are −0.5069 to −0.0256, −0.1186 to −0.0046 and −0.5734 to 0.5734. Its AHR interval
  is the ratesci vignette's "MOVER-W" row, "omitting Newcombe's correlation correction".
- The script's `newcombe_published` reproduces all three published values (tests). Table 7 and E3 above give the
  consequences. `stats.newcombe` itself is unchanged, as gap 7 asked.
