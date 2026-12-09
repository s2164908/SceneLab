# threshold-flip-r1: the Jackal's threshold flip after DEC-47, the follower's step rule, and a 2 cm threshold (operator item 2)

**Who, when, and status.** Lane B (an AI agent), 23 Oct 2026, at the manager's request. This is an **experiment**: the step rule lives only on
this branch (`ws-b/threshold-flip-experiment`, commit `372bb8d`), and nothing merges as behaviour without the operator's decision on item 2.

**Timeline.**
- The runs began at 08:55 and were paused at 09:43 for the audit lane's r4 re-validation, after the first two configurations.
- They resumed at 14:10, once r4 was done, as unit `s3-flip-r1c`.
- The rest ran from 15:42 to 17:25. The worker was shared with lane C through the fair lock, one run per lock hold, yielding
  `--only-earlier`.

**Commits.** Main moved to `7eefb32` meanwhile. It changes no Unity code, fixture, catalogue or validation script since `d54566c`, so every run
here is on `d54566c` (main, DEC-47) or `372bb8d` (`d54566c` plus the rule), and all of them are comparable.

## What was run

| Configuration | Checkout | Fixture | Question |
|---|---|---|---|
| `main (DEC-47)` | `flip-main`, `d54566c` | `var-cart_parks` at revision 2 (`ffdee27`, in `fixture-rev2/`) | Does the revision-2 flip persist on the DEC-47 template? |
| `step rule` | `flip-rule`, `372bb8d` | The same revision-2 files | Does the rule remove it? |
| `main, 2 cm threshold` | `flip-2cm`, `d54566c` | Revision 2 with `thr_living` at 0.02 m | Does a lower threshold remove it? |
| The rule's suite | `rule-run`, `372bb8d` | The apartment reference | The standing suite (Build, EditMode, PlayMode: T4, T5, T7, the follower), plus the doorway-turn diagnostic grid |
| The rule's rows | `rule-run` | Clean fixtures | Six validation rows: apartment `ref`, `var-store_route`, `var-cart_parks`, `apt-d6-seeded`; yard `ref`, `var-gate` |
| Main's rows | `base-run`, `d54566c` | Clean fixtures | The baselines for `apt-d6-seeded` and yard `var-gate` |

The other rows' main baselines are the DEC-47 runs of `jackal-traction-r2`, archived under
`SceneLab-runs/archive/2026-10-23/lane-b/ipf-run/`.

Every row uses the whole EpisodeInputsV2: seeds 11, 22 and 33 are three perturbed episodes. `analyse.py` re-checks every seed with the
rule-run checkout's verifier (main's Python; the rule changes C# only) and reads the telemetry for tilt, in-place turns and the rule's
deferrals (`comparison.md`, `comparison.json`, `checks/`).

**The step rule** (`JackalDriver`, `372bb8d`):
- It finds the scene's steps (thresholds and curbs) when the episode begins.
- A pending stop-and-rotate whose wheel is on a step creeps straight at 0.3 m/s, at most 0.6 m, until the wheels are clear. A wheel is on
  a step when its centre lies within the step's bounds plus its radius plus 0.03 m.
- Each deferral logs `[step-rule]`.
- It changes nothing else of the follower.

## The result for item 2

The revision-2 `cart_parks` fixture, where a replan turns the Jackal in place on the 3 cm living-room threshold:

| Configuration | Flips | Arrival (s), seeds 11 / 22 / 33 | Least `up_y` | In-place turns on the threshold | Rule deferrals | Hard failures |
|---|---|---|---|---|---|---|
| Main (DEC-47) | **3 of 3** | none / none / none | −1.0 | The flip itself, a rotation begun at about 88°/s at t = 3.26–3.30 s with the rear wheels lifting | 0 | `H.dyn_tipover`, `H.dyn_arrival`, `H.dyn_stuck` (+ OB-MOVE on 2 seeds) |
| **Step rule** | **0 of 3** | 15.32 / 15.02 / 13.88 | 0.929 | **none** | 1 per seed | none |
| Main, 2 cm threshold | **0 of 3** | 13.64 / 15.62 / 14.70 | 0.910 | **5**, with the rear wheels airborne up to 0.08 s (36–49°/s) | 0 | none |

What the table says:
- **Both options remove the flip** on these three perturbed episodes.
- **The rule removes its cause.** The turn on the step is deferred, once per seed, at episode t ≈ 3.0 s with the chassis at x ≈ 2.99. The
  Jackal then crosses straight and turns clear of it.
  - Seed 33 tilted to `up_y` 0.929 while crossing the step (0.38 m/s, 41°/s of yaw in the second before), and recovered.
- **The 2 cm threshold keeps the cause and lowers its effect.**
  - The Jackal still turns in place on the step, five times in three seeds, with the rear wheels briefly in the air.
  - Seed 22 tilted to 0.910 after 84°/s, the lowest margin in the table.
  - Three seeds do not show how often a 2 cm turn would still tip under other perturbations.

## The rule elsewhere: clean rows, a defect row, the suite

| Row | Main (DEC-47): flips, arrival s | Step rule: flips, arrival s | Rule deferrals | Gate verdicts |
|---|---|---|---|---|
| Apartment `ref` | 0/3; 7.08 / 7.64 / 7.08 | 0/3; 7.08 / 7.64 / 7.10 | 0 | clean on both |
| Apartment `var-store_route` (D4's control) | 0/3; 14.80 / 16.40 / 19.38 (seed 11: an in-place turn on the threshold, rear airborne 0.14 s, no flip) | 0/3; 15.22 / 15.80 / 15.62 | 1 per seed | clean on both |
| Apartment `var-cart_parks` (current revision) | 0/3; 12.06 / 12.34 / 12.78 | 0/3; 12.88 / 12.76 / 12.46 | 0 | clean on both |
| Apartment `apt-d6-seeded` (D6: the parking cart without carving) | 3/3 tip-overs from driving into the cart at x ≈ 4.19, t ≈ 4.7 s | the same 3/3, same place and time | 0 | identical: `H.dyn_robot_penetration`, `H.dyn_blocked_at_start`, `H.dyn_stuck`, `H.dyn_arrival`, `H.dyn_tipover` |
| Yard `ref` | 0/3; 24.94 / 24.92 / 24.90 | 0/3; 24.94 / 24.92 / 25.00 | 0 | clean on both |
| Yard `var-gate` (RR1's control) | 0/3; 28.64 / 27.78 / 27.84 | 0/3; 27.64 / 27.84 / 27.68 | 0 | clean on both |

What the rows say:
- **No clean row changes its verdict,** and D6 is detected exactly as on main.
- **The rule engages only where a turn would start on a step:** the revision-2 fixture and the store route.
- **Arrival times change by at most a second or two,** except main's store-route seed 33 (19.38 s), whose turn on the threshold the rule
  avoids (15.62 s).
- **One shallow tilt:** in the store route, seed 33 tilted to 0.926 while crossing the step (37°/s of yaw in the second before), and recovered.

**The standing suite with the rule** (`runs/rule-suite-apt/`) passes:
- EditMode: 60 of 60.
- PlayMode: 22 of 22, among them T4 (5 m at 0.5 m/s, a 90° turn, identical replays), T5 (5 cm curb climbed, 12 cm not), T7 (the 0.40 m door
  flagged, the 1.00 m door passed), the follower's doorway test and the held-out controller swap.

**The doorway-turn diagnostic grid with the rule** (`runs/rule-doorway-grid/`) is clean:
- 32 cells: threshold heights from the bare floor up to 3 cm, turns from 0.1 to 0.8 m past the far edge, and two floor meshes. No flip;
  the least `up_y` is 0.973.
- The corner-chain cells: 4 of 4 arrive, none flips.
- There is no main baseline for this grid on the DEC-47 template. The 21 Oct grids ran under patch friction.

## Not covered

- **One launch per configuration,** three perturbed seeds each. The rare-event rate of either option is not measured.
- **The humanoid** is not affected: the rule is in the Jackal's follower.
- **Other Jackal rows were not re-run with the rule.** These include D4 seeded, D10a/D10b, the ramp variants and the yard's curb rows
  (RR1 seeded, RR6). The rule acts only when a turn would begin on a step, but that is not shown for those rows.
- **The 2 cm option was not run on the clean rows.** It changes the template's threshold, and with it D12b's control value: D12b, a
  held-out class, raises `thr_living` from its control value of 0.03 m to 0.12 m.

## Reading for item 2

**The manager's recommendation was "(a), if lane B's remaining rows stay clean". They did:**
- The rule removes the flip (3 of 3 to 0 of 3).
- It leaves no in-place turn on a step.
- It keeps every clean row clean and D6's detection unchanged.
- It passes the standing suite (T4, T5, T7, the follower).

**Its cost:** one deferral per crossing where a turn would start on the step, a creep of at most 0.6 m. It is also a reference-controller
change after T4, which is the operator's to approve.

**The 2 cm threshold (b)** also removes the flip on these seeds. But the turn on the step and the rear wheels' lift remain, with the least
margin seen (0.910). It also changes D12b's control value.

**(c) A documented limitation** would leave the flip on main (3 of 3).

## Files

| File | What |
|---|---|
| `analyse.py` | The analysis |
| `comparison.md`, `comparison.json` | Every row, side and seed |
| `checks/` | The episode checks |
| `fixture-rev2/` | The revision-2 files |
| `runs/<configuration>/` | Per seed: the Jackal's telemetry, the episode receipt and inputs, and the `[step-rule]` lines. Also the suite's XML and the grid's JSON |

The raw run directories stay under `~/Dev/projects/SceneLab-runs/` (`flip-main`, `flip-rule`, `flip-2cm`, `rule-run`, `base-run`).
