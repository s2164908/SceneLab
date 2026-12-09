# RC1 and gate-week plan: from the data freeze to the signed gate

**Status: decided by the manager (an AI agent) on Fri 30 Oct 2026, under DEC-100 and the operator's goal of 30 Oct ("do not
stop until stage31-plan is fully signed as done and accepted, you should always work ahead of the deadlines and finish faster
as possible"). This is the companion of [`rc0_plan.md`](rc0_plan.md). Every step starts as soon as its inputs exist. The
plan's dates (README §8, gate by Tue 10 Nov) are the latest dates.**

## 0. The finish line

The plan is done when one of two things happens:
- the operator signs `stage31-gate/v1`;
- or nothing is signed, and the operator accepts the demo plus the blocking-failures report (README §6, "If any condition
  fails").

The second is the expected outcome. Capability 3 fails honestly (DEC-90), so gate condition 1 (81 of 81) cannot hold. The
report names it as an accepted failure, and nobody tries to "fix" capability 3 for the gate. Either way the release PR
follows.

## 1. What RC1 is

RC1 is a data-only PR after the `stage31-rc0` tag. After RC0, only these may change:
- `config/` files;
- the lock (`config/stage31.lock.json`);
- **values** in the `THRESHOLDS` table of `src/scenelab/stage31/lock.py`;
- **values** in the role-cap table of `src/scenelab/stage31/model_lock.py` (the output caps, DEC-99 and DEC-119).

The code calls a change of that table "a data-only change of this table". Any other change under `src/` or `UnityProjectV3/`
is a typed deviation the operator decides.

Two manager decisions make this hold:
- **DEC-110:** before RC0, the momentum tolerances, the DEC-93 geometric lookahead and the bridge-lip allowance become
  lock values (lane E). Their defaults keep today's verdicts, so RC1 only sets values.
- **DEC-111:** the frozen lock survives the integration gate (lane A).
  - `stage31_lock.py --write` refuses to rewrite a frozen lock except through RV's full write.
  - An explicit `--check` opt-in lets the gate check a frozen lock without the sealed directory. Lane A names the flag; the
    working name is `--allow-unverified`. `verify-stage31` stays strict.
  - `mgr-integrate.sh` no longer repins a `frozen_*` lock.

**The RC1 PR check (manager):**
1. `git diff --name-only stage31-rc0 <rc1 head> -- src UnityProjectV3` lists at most `src/scenelab/stage31/lock.py` and `src/scenelab/stage31/model_lock.py`.
2. Those diffs change only values inside `THRESHOLDS` and the role-cap table, read line by line.

## 2. Entry criteria

| Input | Owner | Check |
|---|---|---|
| `stage31-rc0` tagged; the re-count and re-verification green except capability 3 (DEC-90) | manager, C, E | `rc0_plan.md` §2 done |
| DEC-110 and DEC-111 on int **before** the RC0 tag | E, A | in the RC0 tree; lock check ok |
| The night unit `scenelab-s31-night` finished: Opus references (at most 2 attempts per capability, US$45 envelope, a hard stop) and the Haiku calibration | C | unit exit 0; per-capability reference validity table |
| S-DET on the final runtime: 9 jobs × 5 launches (about 2 worker-hours) | E | `stage31_determinism.py analyze` report complete |
| Calibration r3 at n = 20 per contact class (DEC-82) | D | every listed class has ≥ 20 rows, or is listed for the family rule |
| The momentum re-derivation set: the RC0 re-count's cap 5/6 bundles plus the D variants and the lip seeds | E | bundle list in E's report |
| The memory sources: `s31-e-dfail-r1` and `s31-e-dev-r1` complete | E | unit logs `done rc 0` |
| RV's leakage inputs: FP.json (72 entries, sha256 `1158d393…`, from the re-signed index `09d7fcab…` after the O1 swap, DEC-140; it was `847450c7…` from `26669def…`) and T.json | RV | RV's counts-only report |

**A capability without a valid Opus reference** goes to the operator before RC1. A reference is valid when its final
selection passes on seeds 11, 22 and 33 and its verdicts hold over 5 fresh launches. The operator chooses:
- **go:** τ is calibrated on its K1 hand-written reference, with a Deviation;
- **stop.**

Capability 3 is already decided (DEC-90) and is not asked again.

## 3. The RC1 data, in order

Each step names its owner, its command, the check that means it passed, and the field it sets.

1. **τ (E).** Run, then check:

   ```bash
   uv run --frozen python scripts/stage31_determinism.py run --jobs <S-DET jobs> --out <S-DET dir> --repeats 5 <9 job names>
   uv run --frozen python scripts/stage31_determinism.py analyze --out <S-DET dir> --write sdet.json
   uv run --frozen python scripts/stage31_tau.py merge --report sdet.json [--report <reference launches>] --write tau.json
   uv run --frozen python scripts/stage31_tau.py check --out <S-DET dir> --tau tau.json
   ```

   - **Expect:** every job passes, with 0 pair failures and 0 verdict flips.
   - `tau.json` is a `stage31-tau/v1` document. `stage31_lock.py --tau` freezes its `tau` map alone, after checking `tau_sha256`
     and refusing any `problems`; `exclusions` (DEC-131) are not pinned by the lock, so `sdet.json` and `tau.json` are committed as RC1
     artifacts. It goes into RV's lock write in step 6.
   - A metric that several capabilities measure takes the largest τ (`rc1_prep_30oct.md` §a).
2. **Thresholds (E, with the manager's approval):**
   - **θ_P per contact class (DEC-82):** `scripts/stage31_contact_calibration.py <r3 bundles> --lock-table table.json`
     writes `table.json`, the data for `unintended_contact_class_theta_ns`; E copies that map into `THRESHOLDS` in
     `src/scenelab/stage31/lock.py` (nothing reads the file by itself) and regenerates the lock. A class with fewer than 20 rows takes its family's strictest value, else
     the floor.
   - **Momentum (DEC-93, DEC-110):** `scripts/stage31_momentum_tolerance.py <bundle dirs> --write momentum.json` sets:
     - the four tolerances;
     - the lookahead rule, which becomes the geometric rule;
     - the lip allowance, with its evidence and what it can hide.

     The detection limit is recorded in the readout.
   - **Output caps (A, DEC-99):** `scripts/stage31_derive_output_caps.py <roots> --out caps.json` on uncensored
     development calls, into `config/models.stage31.lock.json`.
   - **Stabiliser bound:** stays 100 N·m (DEC-105); B's confirmation after S1's cap 6 v8 is recorded. `a_cal`, `t_lat`
     and the watchdog are re-checked only; any change needs a manager DEC with its evidence.
3. **Memory freeze (E, then RV).** The 8 steps of `rc1_prep_30oct.md` §c:
   1. Copy the draft ledger.
   2. Ingest the Stage 3.1 repairs from `dfail-r1` and `dev-r1`.
   3. `scenelab memory audit`.
   4. RV runs the leakage audit with FP.json and T.json and answers in counts.
   5. `scenelab memory freeze` writes `<copy>.freeze.json`. The copy becomes the ledger of record, mode 0600.
   6. The freeze manifest hash goes to the operator in step 7.
4. **Sealed sets (RV).**
   - RV runs the blind sealed check (`scripts/check_stage31_sealed.py`, hashes and pass/fail only). It swaps a spare in
     for any task that fails, and says so as a count.
   - The signed index stays `26669def…` unless a swap changes it, in which case the operator re-signs in step 7.
5. **Switch flips (E).** `REQUIRE_PART_MATERIALS`, `REQUIRE_COVERAGE` and `REQUIRE_CALIBRATED_UNINTENDED_CONTACT` become
   true.
   - The five RC0 switches are already true.
   - `ALLOW_PENDING_ENVELOPES` has been false (strict) since the Jackal envelope was pinned.
   - **Expect:** `verify-stage31 --require-complete` no longer lists a switch among its refusals.
6. **The lock write (RV, the only one who may read the sealed directory), on the RC1 branch:**

   ```bash
   uv run --frozen python scripts/stage31_lock.py --write --replace --status frozen_rc1 --tau tau.json \
     --memory-freeze <freeze.json> --sealed-directory <RV's validated set directory> --code-commit <stage31-rc0 sha>
   uv run --frozen python scripts/stage31_lock.py --check --memory-freeze <freeze.json> --sealed-directory <same>
   ```

   - **Expect:** `"ok": true`, status `frozen_rc1`, and `pending` empty.
   - RV commits only `config/stage31.lock.json`, which holds hashes only, and pushes `s31-rv/rc1-lock`.
7. **The operator signs (one question bar, from the manager).** Two hashes:
   - the frozen lock's canonical sha256 (`lock_sha256`). It pins τ, the thresholds, the bound, the model, runtime, infra
     and perturbation hashes, every task set including the sealed ones, and the memory freeze;
   - the memory freeze manifest hash.

   Plus a new sealed index, if step 4 swapped a task. The answer becomes a DEC row.
8. **The RC1 train (manager).**
   1. Integrate E's, A's and RV's data branches with the §1 diff check. The gate no longer repins: DEC-111.
   2. `mgr-train-prep.sh 5`.
   3. Open the PR to main and merge by hand on a green "Standing checks (Linux)".
   4. Tag the merge commit `stage31-rc1`.
   5. Merge main back into int.

## 4. Gate week (each step the moment its predecessor ends)

All of these run on a **quiet worker** (`rc0_plan.md` §4): no lane units, no lane test runs, and memory and swap recorded
first. Every unit is installed from a **detached run worktree at the last RC tag**:
`scripts/install_stage31_units.py --checkout <run worktree> --install`. The units set `DISPLAY=:2` themselves.

1. **The rehearsal (81 = 9 capabilities × {C, R1, R2} × seeds 11, 22, 33; about 9–12 h).**
   - Run `systemctl --user start scenelab-s31-rehearse`.
   - The unit takes R1 and R2 by name from the sealed directory; R is revealed after it.
   - **Readout (E):** every cell re-verified from raw bytes; a table by capability; each failure classified as honest,
     infrastructure, or a defect.
     One command: `scripts/stage31_gate_readout.py --out <rehearsal raw> --tasks <revealed>/R1.json --tasks <revealed>/R2.json
     --write-json … --write-md …` (`gate_readout.md`); the official run uses the same with O1/O2.
2. **The amendment, only if a defect needs one (DEC-63, at most one).**
   1. Make one general fix, with its provenance recorded openly. R is revealed by then, so nothing is fitted to one task.
   2. Re-run the failed rehearsal evaluations, every row of each capability the fix touched, and the 9 canonical smoke runs.
   3. Replay the touched references' final selections on the worker only, with no new Opus calls, to re-derive τ.
   4. RV's full lock write with `--status frozen_rc2`, a Deviation note, the tag `stage31-rc2`, and the operator told.
3. **The official run (81 = {C, O1, O2}).**
   - Run `systemctl --user start scenelab-s31-official` from a fresh detached run worktree at the last RC tag.
   - No functional re-run. Infrastructure retries stay within `stage31_infra_policy_v1`, each logged as a typed Deviation.
   - O is revealed after the run.
4. **MEV (18 tasks, both arms = 36 runs, about 4.5–6 h).** Run `systemctl --user start scenelab-s31-mev` with the frozen
   ledger (`--memory-ledger`, `--require-complete`).
5. **The reports:**
   - **Adversarial:** `scripts/stage31_adversarial_report.py --write <path>`. **Expect:** `closed 30/30; … failures: 0`,
     as on int 158 today.
   - **The clean-replay report (E):** an agent's replay, labelled as such, written by `scripts/stage31_clean_replay_report.py`
     (step 6.3). `verify-stage31` reads only `"ok": true` from it (no schema, commit or digest is checked), so the operator
     reads the document itself.
   - **The MEV comparison summary:** `<MEV out>/comparison.json`, written once when all 36 results are present (`pending` 0).
     It is the file for `--memory-comparison`. The command's printed JSON is a status, not that document. To see a partial
     status without a model call, run `scenelab stage31 mev … --max-evaluations 0` on a COPY of the out directory
     (resuming appends ledger rows).
6. **Clean-clone verification (E, the manager checks):**
   1. Make a fresh clone of the release candidate, run `uv sync --frozen`, and keep the tree free of untracked files.
   2. Run `scripts/stage31_lock.py --check` with the revealed R and O files and the freeze manifest.
   3. The clean-replay report comes from the clone itself, after a first `verify-stage31` run there with the same flags
      except `--clean-replay-report`, a temporary `--write` and its output saved:

      ```bash
      uv run --frozen python scripts/stage31_clean_replay_report.py --verify-output <saved verify output> \
        --agent-label "<model id>, an AI agent's replay" --write <report>
      ```

      It writes `stage31-clean-replay/v1`: the commit (equal to the lock's `code_commit`, or a descendant with the paths
      changed since listed), the clone's `git status` (must be empty), the `uv sync --frozen` result, the SHA-256 of the
      verify output, the agent label, and `ok`, which is true only when all of them hold. **Stated limit:** the gate check
      reads only `"ok": true` from this file, so the operator reads the document itself; the limit goes in the RC1 readout.
   4. Run `scenelab verify-stage31 --out <official raw> --require-complete --write <gate record>` with:
      - **Rule (manager, 31 Oct): no dry run ever writes to the final gate-record path.** `--write` writes a record even
        when the gate is incomplete or failing (`complete: false`, `signed: false`), and the file is write-once. Dry runs
        use a temporary path; the final path is written once, after MEV, by this clean-clone step.
      - `--tasks` for all nine sets (the four sealed ones are `<revealed dir>/{R1,R2,O1,O2}.json`; the file stem is the
        set name);
      - `--memory-ledger`;
      - `--memory-comparison`;
      - `--adversarial-report`;
      - `--clean-replay-report`.
   5. Check that `freeze_heldout --check`, `lgate --v2 --check` and `study2_lock --check` are unchanged.
7. **The decision.**
   - If all 10 gate conditions hold, the operator signs `stage31-gate/v1`.
   - Otherwise, as expected for capability 3: the gate record lists the blocking failures, the demo is published with the
     report, and the operator accepts it.
   - The release PR follows either way.

**After each gate-week phase** (rehearsal, amendment re-tests, official run, MEV) and before anything reads its output, copy the phase's raw output directory to the external HDD with `rsync -a <phase out>/ /mnt/cold/backups/gate/<phase>/`. Then verify the copy by checksum (`rsync -ac --dry-run --itemize-changes` must print nothing). The nightly `hdd-backup.sh` (lane-notes; timer `s31-mgr-hddbackup`, 04:40) adds a git bundle of every ref, snapshots of the transcripts and state, and the lanes' untracked evidence.

## 5. The fast path (relative to the RC0 tag, D0)

| When | Step | Worker |
|---|---|---|
| D0 night | `scenelab-s31-night` (Opus references and the Haiku calibration) | 4–6 h, quiet |
| D1 | S-DET (about 2 h). Thresholds, memory freeze, leakage, RV's blind check, RV's lock write; the operator signs; the RC1 train | S-DET quiet, the rest none |
| D1 night | Rehearsal | 9–12 h, quiet |
| D2 | Readout; amendment only if needed | smoke runs if amended |
| D2 night (or D3 night if amended) | Official run | 9–12 h, quiet |
| D3 | MEV; reports | 4.5–6 h, quiet |
| D3–D4 | Clean-clone verification, gate record, the operator's decision, release PR | none |

With RC0 on Sun 1 Nov, the gate lands about Thu 5 Nov. With RC0 on Mon 2, it lands about Fri 6.

## 6. Budget (cycle 17 Oct–16 Nov, US$100, CI separate at US$18 per month)

- **Spent:** US$23.89 at 30 Oct 14:40, adding the keys `2026-10` and `--month 2026-10-17` of `scripts/monthly_spend.py`.
- **Expected:**
  - development to RC1, about 8;
  - Opus references and calibration, 14–25 (envelope 45, a hard stop);
  - rehearsal, amendment, official and MEV, about 6 (envelope 10).
- **Total:** about US$52–63 expected, and about US$93 in the worst case.
- **Rule:** before RC1, development spend stays under about US$15 more, so that the worst case keeps the monthly guard (gate
  condition 5).

## 7. The operator's part (moved forward with the calendar)

| When | What |
|---|---|
| Before D0 night | No reboot, no package update, and no desktop log-out or log-in until the gate. A log-in change restarted the GNOME display on 30 Oct at 14:06 and broke units on `:0`; the gate units use `:2` |
| D1, if needed | Go or stop for a capability (other than 3) without a valid Opus reference |
| D1 | Sign the lock hash and the memory freeze manifest hash |
| D2 | Told of any amendment |
| D3–D4 | Sign `stage31-gate/v1`, or accept the demo plus the blocking-failures report |
