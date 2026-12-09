English translation of `WP4-after.md` (sha256 `bf8bffde901874d1f0f6a0056d2cb6e69e79aa434b85a4ec473b9d60a7ecb0af`). The Chinese original is authoritative. Translated by an LLM agent; reviewed against the original paragraph by paragraph by a second LLM agent. Internal names are replaced as listed in README.md.

# WP4 "after the fix" registration: the verdict agreement of the same candidates once the rebuild order is fixed, and the before-after comparison

- **Version:** v1, frozen (2026-11-08T19:46:29 (local time), `date -Iseconds`). The freeze steps follow EXEC-PLAN-v4 §5.2; the sha256 of this file is recorded in `SHA256SUMS` in the same directory.
- **Drafted by:** the rerun-and-checking agent, from 2026-11-08T09:57:46 (local time) (`date -Iseconds`)
- **Reviewed by:**
  - the simulation agent: reviewed the fix, the runtime and the check items of §3; draft `696672c0…` passed. The simulation agent also made three optional suggestions, all adopted before the freeze: add a cap-7 candidate to the smoke; state the manifest and the receipt, and relative paths, in §3.2 item 7; write out in full in §10 the range that was checked.
  - the coordinating agent: reviewed `696672c0…`, passed, and ruled that the C0 report does not block the start of the runs (last row of §3.0).
  - §3.0 was filled in on the evening of 2026-11-08.
- **What it governs:** the 700 launches of WP4 "after the fix" (EXEC-PLAN-v4 §3.2, 11/14–11/15), and their comparison with "before the fix". No API spending, no key loaded, no model called.
- **Freeze deadline:** 11/13; it must be earlier than the first counted launch "after the fix".
- **Deviations after the freeze:** recorded in `WP4-after-DEVIATIONS.md` in the same directory (append-only), stating whether the change was made before or after seeing data after the fix, and reported to the coordinating agent. A change to the text means writing `WP4-after-v2.md`; this file is not touched.

## 0. Files cited (sha256)

| File | sha256 |
| --- | --- |
| `registration/WP4-before.md` (below "the before-the-fix registration") | `61e13bef3207ace71ee4eee553be2772363c036dad77936621744565501cde70` |
| `wp4-before/manifest.json` (the sample, shared by both batches) | `d7d3a7fcd92edd4b9d24a9e1eafde0dba7b9e4bd99c9cc092e413adfb126114b` |
| `wp4-before/summary.json` (the results before the fix) | `33fa998781e37407cd9084921eaba9372c79fe082d02afa625bca0bf9dadf223` |
| `wp4-before/launches.csv` (every attempt before the fix) | `0b53785b1848f79861c7bdd6fbd4be2db593b726bb450c6d7083d4dd4d659f46` |
| `wp4-before/run_info.json` | `1802983b522b01361140a0b6b60c6c33fd4a8e83f3a8e56d167cd1fa7d3c6595` |
| `<path>/investigation-nondet/report.md` (the root cause found by the [decision record] investigation) | `863e99161ad3caa9a5e148e818a31c73dff1b413749accc05afab3ddac55539a` |
| `<agent folder>/review-2026-11-06/EXEC-PLAN-v4.md` | `3620e50075235e4bb4943e6a5ef5538e22ea30517a508ec3bbab62be54669653` |
| `wp4-fix/wp4-fix-design.md` (the simulation agent's fix design) | `64807911bbb0b3cfcccaaebc6a1daee5f35f5e32567054830cd1e161eb810b6b` |
| `patches/v4-wp4fix-04e08683.bundle` (the simulation agent's fix commits) | `224ada2c65083a6936b31f7687d706bfc41027ec452f207a0ec75cfa89e75a48` |
| The fix's patch: the output of `git diff <base>..HEAD` (the same in both checkouts, §3.2 item 6) | `7d11521d4925018b2adc3caf5d3c241e154e9dd934497bf7d3eb61f21c85b4bf` |

All paths are relative to `<path>/v4/`, except those written in full.

**The coordinating agent's ruling:** [decision record] (2026-11-08). The fix is moved onto the two frozen runtimes and run there, not on `isarc27/v4` (§3.1–§3.3), the same way as in v4-1: cherry-picked onto each of the two bases, rc3 and site. lockrun uses the [decision record] version (§3.4).

**Data the drafter has already seen:** all the results before the fix, because I ran the before-the-fix batch myself: 700/700 valid, pooled agreement rate 0.9829; of 70 candidates, 7 had flips, all humanoid; each candidate's 10 scene_sha256 all differ from one another; the number of distinct hazard-arm trajectory hashes is 7–10 for humanoids, 6–10 for vehicles, 1–10 for the others. After drafting on 11/08 I also looked at the trajectories of each arm before the fix (the items at the start of §6.1). There is not yet a single row of counted data after the fix, and the simulation agent's fix had not been written yet when this was drafted. The metrics and comparison methods below were all set before seeing counted data after the fix.

**What I also saw when filling in §3.0 (the evening of 11/08):** in its fix DONE the simulation agent reported 15 diagnostic rebuilds (`v4/wp4-fix/verify/runs/`, not counted, not in any metric of this registration). I looked only at the simulation agent's summary, not at those launches:
- with the switch on, c04 ×4, fc7cad ×2, Jackal ×2, site vehicle ×3, site humanoid ×2: for each candidate the scene, the control scene sha, the trajectory and the verdict were all exactly the same, all PASS;
- the 1 with the switch off was random again, and its trajectory was exactly the FAIL one in the [decision record] investigation's report.

[translator's note: as in the original: the counts listed with the switch on add up to 13, plus 1 with the switch off, while the original says 15 diagnostic rebuilds (also in §10 and in the deviations file, C1).]

This agrees with the result this registration expects after the fix. The metrics, readings and comparison methods of §6 were all set on the morning of 11/08 and were not changed after seeing this summary; when filling in §3.0, only the places in §3.0, §3.2, §3.3, §3.4, §4, §7 and §10 that concern how the fix is actually done were changed.

## 1. The question to answer

The [decision record] investigation established: every launch rebuilds the scene from the spec and saves it as a new `episode.unity`. The order of the objects in the file differs each time; after loading, the order of the humanoid's ArticulationBody indices changes with it, and so does the trajectory. The measurement before the fix (the before-the-fix registration) measured the consequences of this on the frozen runtime.

The simulation agent fixes the rebuild order on the v4 track (plan WP4 item 2). The approach the simulation agent chose: after each save of a scene, rewrite the `.unity` file into a canonical form determined only by its content, and import it again (§3.0). This registration is to answer three things:

1. **Mechanism:** once fixed, are the built scene and the trajectory the same every time when the same candidate is rebuilt 10 times?
2. **Stability:** does the verdict no longer flip between rebuilds? By how much less than before the fix?
3. **Relation to the archive:** once fixed, how many verdicts agree with the archive (all PASS)? The fix fixes one particular order, and that order may happen to be one that fails, so "stable" does not equal "agrees with the archive"; both are reported.

All are descriptive measurements. Only the two paired comparisons of §6.4, and those are descriptive only.

## 2. Sample and order

- **Sample:** exactly the same as before the fix: the 70 candidates in `wp4-before/manifest.json` (`d7d3a7fc…`); each candidate's run_id, job.json, record and archived verdict all follow it, and nothing is selected anew.
- **List:** a separate `wp4-after/manifest-after.json` is written, generated from the one above by `wp4-after/tools/manifest_after.py`:
  - `candidates` copied as they are (identical field by field, which the tool checks);
  - `before_manifest_sha256` set to `d7d3a7fc…`;
  - `worktrees` replaced by the two checkouts after the fix (§3);
  - `plan` reordered: still 10 rounds × 70, rounds first; within a round sorted by sha256("wp4-after:<round>:<run_id>"). The salt is changed so that the same candidate falls in different time periods in the two batches, so that the effect of the time period is not tied to "fixed or not".
- `manifest-after.json` is generated before the first counted launch; its sha256 is computed, reported to the coordinating agent, and written into `run_info.json` and the calendar row. It only turns the rules of §3 of this file into concrete commits and hashes; it does not change the sample.

## 3. Treatment: the runtime after the fix

### 3.0 What was fixed (filled in on 11/08, from the simulation agent's fix DONE, forwarded by the coordinating agent; what is marked "checked by the rerun-and-checking agent" I recomputed myself)

| Item | Value |
| --- | --- |
| Fix | Canonical scene file (F2 in the design). After `SaveScene`, the YAML of the `.unity` is rewritten into a form determined only by its content: the internal fileIDs are reassigned by a traversal that looks only at the content, the blocks are sorted by the new ids, all `{fileID: N}` references are changed accordingly, then it is imported again with `ImportAsset`, and the sha of the three scenes is recomputed from the rewritten bytes. The runtime and PlayMode code are not touched. Design in `wp4-fix/wp4-fix-design.md` (`64807911…`) |
| Fix commits | Branch `isarc27/v4-wp4fix`, from `f72c40bf` of `isarc27/v4`, in order `2381506a3d06f5d75658e9c3a8fe3216462b90b9`, `da8d7ed5fe176fca9f663f38c8d84af1377ffd5f`, `04e0868373ff94d2a674a864383892d81eca55ad`. Bundle `patches/v4-wp4fix-04e08683.bundle` (`224ada2c…`; checked by the rerun-and-checking agent: `git bundle verify` passes, the head is `04e08683`); format-patch in `patches/v4-wp4fix-04e08683/` |
| Review source | The simulation agent's fix DONE (2026-11-08, forwarded by the coordinating agent). Implemented by Sonnet, reviewed by Opus, 2 rounds of fixes, Sonnet's re-reviews all clean. T0 offline 69/69; on rc3-after EditMode 242/242 |
| Scope of the fix (§3.2 item 2) | 5 files, all under `UnityProjectV3/Assets/<system>V3/`: `Editor/BuildEntryV3.cs`; `Editor/Build/SceneFileOrderV3.cs` and `.cs.meta`; `Tests/EditMode/SceneFileOrderV3Tests.cs` and `.cs.meta` |
| `rc3-after` commit | `dcd578c58c2f6d096842464d6bca1f01c99eee96`, local branch `isarc27/wp4-rc3-after`, the three commits `cherry-pick -x`ed in order onto `aacb7a96` (`085a1cb7`, `9519d979`, `dcd578c5`). Built by the rerun-and-checking agent, checked by the rerun-and-checking agent: HEAD clean, `git diff --name-only` is exactly the 5 files above |
| `site-after` commit | `efe7c1afa85bbf5f4a218fa9e6a1887cd703bec8`, local branch `isarc27/wp4-site-after`, cherry-picked the same way onto `561a38b2` (`cbf6fe85`, `4edd6f11`, `efe7c1af`). Built by the rerun-and-checking agent, checked by the rerun-and-checking agent as above |
| `template_sha256` after the fix | rc3-after `477e755fcaf881f6bd5713cd271469e8959f591144018c4596f68d8fa346e4e9`; site-after `e890f6bea31b6a8c36a3ed42e1cbf4d5e0d363209eb1ceccfa4db4a12ba7d517`. Checked by the rerun-and-checking agent: recomputed with `<system>.workers.runtime.template_sha256` over the `UnityProjectV3` of the two checkouts, the same as the simulation agent reported. Recomputing rc3's value before the fix gives `4ea6d984…`, the same as in the `launch.json` of the launches before the fix |
| runtime lock | Unchanged. rc3 `26787548ef1f1a05d5522aa1000885018d8071623cbd0f5fd39bdf4781e8fe79`, site `a69a42c47b9e5c5e3e3293cf9d4a362c4ec8a99d47b42df2e092bb07e48e553d` (checked by the rerun-and-checking agent: `config/runtime.v3.lock.json` of the two checkouts after the fix). WP4 uses `--shader-cache off`; using `locked` on the checkouts after the fix would be refused, because the template hash is not the value in the lock, which is correct |
| Switch | The top-level job field `scene_file_order`. Absent, null or `"unity"` is the v3 behaviour; `"canonical-v1"` turns the fix on; any other value makes the build fail (`InvalidDataException`, rc=1). Every launch after the fix writes `"scene_file_order": "canonical-v1"`, `fix_switch` = `{"scene_file_order": "canonical-v1"}`. When it is on, `build.log` has one line per scene `<system> scene_file_order canonical-v1 <path> <sha before> -> <sha after>` |
| C0 "default equals v3" report | Not yet available at the freeze; C0 is set for 11/12. Under §3.3, once it exists, its path and sha256 are recorded in `manifest-after.json` and `run_info.json`. This measurement does not depend on it: it only concerns the paper's applying the agreement rate after the fix to the v4 runs (§3.3, §10). If it is still not available at the first counted launch, "none" is recorded as it is, and it does not block this measurement |

This section only registers which commit and which hash the rules of §3.1–§3.3 come down to. If the rules and these values do not match, it is not frozen, and the coordinating agent is told first.

### 3.1 Two checkouts, still separated by source

EXEC-PLAN-v4 §1: WP4 is to be run separately on the original runtimes. So after the fix there are still two checkouts, each corresponding to one before the fix:

| Source | Before the fix | After the fix |
| --- | --- | --- |
| Stage 3.1 (49) | `<path>/isarc27-wp4/rc3`, `aacb7a96` (stage31-rc3) | `<path>/isarc27-wp4/rc3-after`, based on `aacb7a96`, plus the simulation agent's fix |
| Site (21) | `<path>/isarc27-wp4/site`, `561a38b2` | `<path>/isarc27-wp4/site-after`, based on `561a38b2`, plus the simulation agent's fix |

Both checkouts after the fix are clean worktrees I created anew from the local repository, without touching the worktrees of the simulation agent or of any other agent; their venvs are built with `uv sync --frozen`.

### 3.2 The checkouts after the fix may differ only by the one change "the fix"

This is the precondition for the before-after comparison to hold. `manifest_after.py` checks item by item when it generates the list, and refuses to generate it if any item is not met:

1. **Commit:** each checkout after the fix is one specific commit, HEAD clean, with no uncommitted changes. The list records the commit, its base (`aacb7a96` or `561a38b2`), and the file list of `git diff --name-only <base>..<commit>`.
2. **Only the files of the fix are changed:** this file list must fall within the scope of the fix the simulation agent declared, i.e. the 5 files listed in §3.0. One more file outside the scope and it refuses.
3. **Template:** both `template_sha256` change, because C# was changed. The list records the values after the fix. At launch, `setup_checks` compares with the archive as before the fix, with one exception: `template_sha256` is not compared with the archive but must instead equal the value after the fix recorded in the list (in the same way as the appearance layer's `template_sha256.redress` in `replay_v3`). The Unity version, the perturbation config, the load watchdog, the job timeout, the shader and library caches, and each stage must still be identical to the archive item by item.
4. **Runtime lock:** the fix did not change `config/runtime*.lock.json` (§3.0). The list checks that the lock sha256 of the two checkouts after the fix equal those before the fix, `26787548…` and `a69a42c4…` respectively; if not, it refuses.
5. **Switch:** the job field `scene_file_order`; every launch after the fix takes `"canonical-v1"`.
   - the only keys in which the job may differ from the archived job are `["scene_file_order", "summary_path"]` as returned by `rv.diff_keys`. This function returns a sorted list, so the comparison is in this order.
   - the archived job has no such field to begin with; the tool checks this.
6. **The same fix:** the sha256 of the `git diff <base>..HEAD` output of both checkouts must be `7d11521d…`, the same as `git diff f72c40bf..04e08683` on the simulation agent's branch (§0; on 11/08 the rerun-and-checking agent checked that the three are the same).
7. **The switch really was on:** after each launch, `build.log` must have, for every saved scene (the hazard arm and, where present, the control arm and the forced_entry arm), a line `<system> scene_file_order canonical-v1 <path> …`, and `<sha after>` must equal the corresponding `scene_sha256`, `control_scene_sha256`, `forced_entry_scene_sha256` in `build_manifest.json` and `build_receipt.json`.
   - the `<path>` in the line is the relative path inside the project; `Assets/<system>V3/Scenes/episode.unity`, `control.unity`, `forced_entry.unity` correspond to the three arms.
   - if a line is missing or does not match, this launch is recorded as `refused`, the batch is stopped under §5, and the coordinating agent is told. Launches with the switch off must not get mixed into the count.

[translator's note: in item 7, as in the "Switch" row of the table in §3.0, the `<path>` of the log line is the original's own placeholder for a path inside the project, not a replaced path.]

### 3.3 Relation to the v4 branch

- The simulation agent's fix is written on `isarc27/v4-wp4fix`, from `f72c40bf` of `isarc27/v4`; `isarc27/v4` is based on `redress-site` `89a2ff5e` and carries the appearance layer and v4's other changes. This measurement does **not** run on v4; instead the three commits of the fix are cherry-picked on their own onto the two frozen runtimes (§3.0, §3.1), and all three moved over cleanly. This way the two batches differ only by the fix itself:
  - the Stage 3.1 candidates do not run on the site runtime in any case;
  - the appearance layer and v4's other changes do not come in, and are not mixed up with the effect of the fix.
- EXEC-PLAN-v4 §5.1 requires this registration to state that "v4's other changes equal v3 under the default options". Under the approach above, this is the job of C0's "default equals v3" check report; this measurement does not test it:
  - the list records that report's path and sha256;
  - when the paper cites the agreement rate after the fix, two things must hold at once: this measurement (the fix itself works) and C0's report (the other parts of v4 do not change the results under the default options).
- If the fix cannot be moved on its own onto the two frozen runtimes (for example because it depends on v4's other changes), that is a deviation from this registration: tell the coordinating agent first, write it into DEVIATIONS; which checkout is used instead is decided by the coordinating agent, before the first counted launch.

### 3.4 Everything else as before the fix

Apart from the points listed in §3.2, everything else is the same as §3 of the before-the-fix registration:
- the job is the archived `job.json`, with only `summary_path` changed, plus the switch `"scene_file_order": "canonical-v1"` (§3.2 item 5); no frames recorded; `--shader-cache off`, as before the fix;
- the command, the environment, the executor settings, the workspace, `scrubbed_environment`, the verifier, the pass rule `candidate_passed` and the strict comparison `verdicts_match` are all as before the fix;
- the tools reuse `wp4-before/tools/`, copied to `wp4-after/tools/`, with only the changes below, each stated in the tool's docstring:
  - `manifest_after.py`: new, see §2 and §3.2;
  - `wp4_launch.py`: reads `manifest-after.json`; the template exception of `setup_checks` (§3.2 item 3); the switch (§3.2 item 5); the switch check of `build.log` (§3.2 item 7); the schema of `launch.json` changed to `isarc27-wp4-after-launch/v1`, recording the extra fields of §4;
  - `wp4_chunk.py`, `driver.sh`, `unit_run.sh`: paths and unit names changed to `wp4-after`;
  - `lockrun.py`: with the QUEUE rule of [decision record] (a QUEUE row is written once the total wait for the lock exceeds 1800 s), as in the version the coordinating agent's review passed;
  - `summarize.py`: the same set of metrics, reading only the launches after the fix; a separate `compare.py` is written for the before-after comparisons of §6.4 and §6.5.
- `run_info.json` records the sha256 of all tools, the commits of the two checkouts after the fix, the sha256 of `manifest-after.json`, and the sha256 of this file.

## 4. What each launch records

The same as §4 of the before-the-fix registration, with these additional fields:
- `fix_commit`: the HEAD of the checkout used this time;
- `fix_switch`: `{"scene_file_order": "canonical-v1"}`;
- `fix_log_lines`: the `<system> scene_file_order canonical-v1` lines of `build.log`, each parsed into (path, sha before, sha after) (§3.2 item 7);
- **the trajectories of each arm (added on 11/08, see §6.1):**
  - `control_trajectory_sha256`: the sha256 of `control/telemetry/actors.csv`;
  - `forced_entry_trajectory_sha256`: the sha256 of `forced_entry/telemetry/actors.csv`;
  - `control_humanoid_step1_sha256`: the sha256 of the first line of `control/humanoid_steps.jsonl`;
  - null where the arm does not exist. The hazard arm's `trajectory_sha256` as before.

`joint_order` is still recorded as null: the runtime after the fix does not expose ArticulationBody.index either. If the simulation agent's fix happens to write it into the evidence as well (for example the joint order recorded in the build receipt), it is recorded as it is, as an additional field, without changing the metrics.

## 5. Timeouts, crashes, interruptions, refusals

Exactly as §5 of the before-the-fix registration:
- only complete counts;
- each slot is attempted at most 3 times; interrupted ones do not count;
- the batch is stopped after 3 consecutive non-complete launches;
- refused stops the whole batch, ERROR is written, and the coordinating agent is told;
- excluded launches are listed by kind, by candidate and by group, and the same sensitivity analysis is done.

## 6. Metrics

Notation as in §6 of the before-the-fix registration: after the fix candidate i has n_i valid launches (target 10), k_i of them with `passed` true. The corresponding quantities before the fix are written n_i⁰, k_i⁰, recomputed from the rows with `counted = True` in `wp4-before/launches.csv` (`0b53785b…`), not copied by hand from the summary.

### 6.1 Mechanism: is the rebuild deterministic

**A launch may run several arms, and the verdict looks at all of them.** When drafting, only the hazard arm's `telemetry/actors.csv` was looked at; on 11/08 the data-and-pipeline agent, listing the per-launch table under §6.5 of the before-the-fix registration, found the counterexample below. Before the freeze I went through all 700 launches before the fix:
- of the 70 candidates, 53 also have a benign-control arm `control/`, and 6 of those also have a `forced_entry/` arm; the other 17 have only the hazard arm;
- the control arm's trajectory also changes between rebuilds: 5–10 distinct control trajectories per candidate;
- in rounds 5 and 6 of `s31-fc7cad059e6014d52013` the hazard-arm trajectories are the same and the verdicts opposite; the predicates judged false are all `control_*` predicates. The control-arm trajectories of the two launches differ; the control trajectory judged FAIL also occurred in round 4, which was likewise judged FAIL;
- looking at the trajectories of all arms together: of the 7 candidates that showed both verdicts, 4 had a repeated trajectory combination and can be tested, with 0 counterexamples. The other 3 (fc7cad, a62121eb, cb4c3a0f) had a different trajectory combination in every launch and cannot be tested.
  - fc7cad's control arm alone: of 7 distinct control trajectories, 3 occurred repeatedly, each with only one verdict.
  - So the evidence for "the trajectory determines the verdict" is thin: only 4 candidates can be tested, and the main text has to say this number; it must not say "it holds for all 70".

These are all data from before the fix, which the drafter had seen anyway; the change was made before seeing any data after the fix and is not a deviation. So the trajectories of §6.1 are computed "over all arms together".

Per candidate:
- **Number of scenes S_i:** the number of distinct (`scene_sha256`, `control_scene_sha256`, `forced_entry_scene_sha256`) combinations, with null for missing arms. If the fix no longer saves scene files (for example if build and run go into the same process), this item is recorded as "not applicable", and only the next item is looked at;
- **Number of trajectories T_i:** the number of distinct (`trajectory_sha256`, `control_trajectory_sha256`, `forced_entry_trajectory_sha256`) combinations, with null for missing arms;
- **By arm:** the numbers of distinct trajectories of the hazard arm, the control arm and the forced_entry arm, written T_i^haz, T_i^ctl, T_i^fe;
- **Humanoid first step:** for humanoids, the numbers of distinct first steps (the first line of `humanoid_steps.jsonl`) of the hazard arm and of the control arm are also reported.

Definition: candidate i is "rebuild-deterministic" if and only if T_i = 1, and S_i = 1 or is not applicable. T_i^haz = 1 from the hazard arm alone is not enough; that is the case of fc7cad.

The values before the fix are computed by `compare.py` directly from the files in `wp4-before/launches/*/evidence/` (read-only, §9), not from the hazard-arm-only `trajectory_sha256` in `launches.csv`. What was found when drafting:
- S_i is 10 for all, so before the fix 0/70 are "rebuild-deterministic";
- only 6 candidates have T_i = 1, all of them candidates in the "other" group with only the hazard arm and only one rigid body.

Reported:
- the number of "rebuild-deterministic" candidates, overall, by group and by source;
- for the non-deterministic candidates, S_i, T_i and the per-arm T listed one by one;
- whether the set of trajectories after the fix is identical, arm by arm and byte by byte, to one of the 10 sets before the fix. Descriptive only, to see whether the fix has fixed one of the orders that occurred already.
- "the trajectory determines the verdict" (§6.5 of the before-the-fix registration): both batches are tested on the trajectories of all arms together.
  - testable candidates: both verdicts occurred within the same candidate, and some set of trajectories occurred repeatedly.
  - report the number of testable candidates and of counterexamples. Before the fix, all arms together give 4 testable and 0 counterexamples; the hazard arm alone gives 6 testable and 1 counterexample (fc7cad). The latter pair is only for comparison with the table the data-and-pipeline agent has already produced; the before-after comparison uses the former pair.
  - if after the fix the rebuild is "deterministic", each candidate has only one set of trajectories, and "the trajectory determines the verdict" cannot be tested and need not be: whether the verdict is stable is seen directly from §6.2.

### 6.2 Stability: agreement with its own majority

- each candidate's self-agreement rate c_i = max(k_i, n_i − k_i) / n_i.
- "has flips": 0 < k_i < n_i.
- reported:
  - the macro-averaged self-agreement rate mean(c_i), its 95% interval by a cluster bootstrap over candidates, 10000 resamples, seed 20261113, percentile;
  - the number and proportion of candidates with flips, with a Wilson 95% interval;
  - the numbers of candidates whose majority verdict is PASS, FAIL, TIE; TIE reported as it is, not broken.

### 6.3 Agreement with the archive (as the primary metric before the fix)

Every item of §6 items 1–3 of the before-the-fix registration is computed again for after the fix:
- a_i = k_i / n_i, the macro-averaged agreement rate with a bootstrap interval (the same seed as above);
- the pooled agreement rate Σk/Σn, with a Wilson interval;
- the number of candidates that agree every time; the number and proportion of candidates with any disagreement;
- the strict agreement rate; the outcome-code agreement rate;
- in the failed launches, how many times each predicate was false;
- reported once each by capability, by group, by humanoid versus non-humanoid, and by source.

Also listed separately: **the candidates whose majority verdict after the fix is FAIL**. For each one: run_id, task, k_i⁰/n_i⁰ and k_i/n_i, the predicates that were false. These candidates consistently fail on the fixed runtime; the paper has to say so as it is, without selecting candidates anew or changing the archived verdicts.

### 6.4 Before-after comparison (paired, by candidate)

Two comparisons, both paired by candidate (the same list, 70 pairs), two-sided, descriptive only, with no multiple-comparison correction:

1. **Flips or not:** a 2×2 table (flips before the fix yes/no × flips after the fix yes/no), reporting the counts of the four cells; with an exact McNemar test (a binomial test on the two discordant cells, p = 0.5).
2. **Difference in agreement rate:** Δa = mean(a_i) − mean(a_i⁰), and Δc = mean(c_i) − mean(c_i⁰). 95% intervals by a paired cluster bootstrap: each resample draws 70 candidates with replacement, drawing a candidate's before and after together; 10000 resamples, seed 20261113, percentile.

### 6.5 Description reported alongside

- the metrics of the two batches side by side in one table, listing every item of §6.1–§6.3.
- by group: humanoid, vehicle, other, each with the number of candidates with flips before and after the fix.
- the 7 candidates with flips before the fix: k/n and T before and after the fix, one by one.
- the non-humanoid candidates (47) were all 10/10 before the fix. If after the fix there is even one failure, they are listed one by one, and the paper writes it as "the fix changed a non-humanoid result", not as noise.

### 6.6 How to read it (a reading written down in advance, not a hypothesis test)

- **The fix works:** all 70 candidates are "rebuild-deterministic" (§6.1), and no candidate has flips (§6.2).
- **The fix partly works:** fewer candidates with flips than before the fix, but not 0; or some candidates are still non-deterministic. Reported as it is; for the non-deterministic ones the reasons are written one by one, only those that can be found.
- **The fix does not work:** the number of candidates with flips is not lower than before the fix.
- Whichever it is, "majority FAIL after the fix" of §6.3 is reported separately; in the paper, "stable" and "agrees with the archive" are written separately.
- "Rebuild-deterministic" only says that 10 rebuilds are the same on this runtime and this machine, not that they are the same on another machine.

## 7. Run procedure

As §7 and §8 of the before-the-fix registration, with only these differences:
- **Output directory:** `<path>/v4/wp4-after/`.
- **Units:** each chunk `isarc27-wp4after-cNNN`, the outer one `isarc27-wp4after-driver`. lockrun's agent name is still `isarc27-wp4`.
- **Chunks:** still at most 14 launches or 30 minutes per chunk, then the lock is released.
- **Smoke (not counted):** the same 2 candidates as before the fix (`s31-4daea7a580b2b69bb719` humanoid, `s31-2b57df4fb9cd441cdcd2` vehicle), plus 1 cap-7 candidate with a forced_entry arm, `s31-686a4a965af6e388ca9c`, 3 runs each. It was added on the simulation agent's suggestion in its review: before the whole batch starts, the forced_entry arm's line of §3.2 item 7 has to be seen on the worker. Output goes to `wp4-after/smoke/`, not into the aggregation. The smoke looks at three things:
  - it starts, and the setup checks pass;
  - the switch really is on: every launch's `build.log` has the lines of §3.2 item 7, and `<sha after>` matches the manifest;
  - the trajectory hashes of the 3 runs of the same candidate. Only recorded and reported to the coordinating agent; this registration is not adjusted because of them.
  - once the smoke passes, report to the coordinating agent and wait for the coordinating agent's go before starting the whole batch.
- **Preconditions (EXEC-PLAN-v4 §3.2, 11/14):** the simulation agent's fix has passed review; `manifest-after.json` has been generated and reported to the coordinating agent; the [decision record] lockrun has passed review. No counted run of `s31*` or `isarc27-*` is running, or the order has been arranged with the coordinating agent.
- **Waking the rerun-and-checking agent:** only when ERROR or DONE is written, or the progress crosses 25%, 50%, 75%.

## 8. Cuts

Item 7 of the cut order of EXEC-PLAN-v4 §8 is "WP4's N down to 5". If it is used (decided by the coordinating agent through the author):
- after the fix, only rounds 1–5 are run. The order is rounds first, so the first 5 rounds give exactly 5 launches per candidate;
- in the before-after comparison, before the fix is reported twice: once with all 10, once with rounds 1–5 only. The paired comparisons (§6.4) use the one with rounds 1–5 only;
- this decision has to be made before the whole batch starts, and is recorded in DEVIATIONS.

## 9. Output: `<path>/v4/wp4-after/`

- `manifest-after.json`; `launches/<run_id>/r<round>-a<attempt>/`; `launches.csv`;
- `summary.json`: the metrics after the fix, with the same structure as before the fix;
- `compare.json`: the before-after comparisons of §6.1, §6.2, §6.4, §6.5, generated by `tools/compare.py`, standard library only. The inputs are the two `launches.csv` and the two lists (both checked by sha256). The trajectory and scene hashes of the control and forced_entry arms before the fix are not in `launches.csv`; `compare.py` computes them read-only from `wp4-before/launches/*/evidence/` and writes the result of each launch into `compare.json`;
- `run_info.json`, `logs/`, `progress.json`, and at the end `DONE` or `ERROR`.
- Handed to the data-and-pipeline agent: the data-and-pipeline agent imports `summary.json`, `compare.json` and `launches.csv` into make_all. The rerun-and-checking agent does not change the paper, nor the data-and-pipeline agent's repository.
- Information isolation ([decision record]): the per-predicate counts of false (§6.3), and the columns `false_predicates`, `predicates_differing` and the full `verification` in `launches.csv`, are details of verify_v3. Before the second-implementation agent tags `eval-v4-v1.0` on 11/15, these do not go into the new repository's main and are not given to the second-implementation agent. The data-and-pipeline agent follows this when importing.

## 10. Known limitations

- The four items of §10 of the before-the-fix registration still apply: the joint order is not measured; 10 draws do not find rare failing orders; the archived verdicts are selected, with a selection bias; the difference between "humanoid" and "vehicle" is confounded with capability, scene and task.
- The fix fixes the order to one particular order. For a candidate, 10/10 agreement after the fix means "stable under this order", not that it also passes under other orders. So the agreement rate after the fix answers "does the verdict still flip", not "was the original PASS luck". The latter question is answered by the data before the fix.
- The trajectory is a proxy for the verdict: the verdict is determined jointly by the trajectories of all arms, and looking only at the hazard arm misses flips caused by the control arm (fc7cad, §6.1). Over all arms together, before the fix only 4 candidates can test "the trajectory determines the verdict"; the evidence is thin. The conclusion after the fix looks at the verdict itself in §6.2 and does not rely on this proxy.
- The fix changes the build, not the physics. If after the fix some candidate consistently fails, that is the physical result of this scene under the fixed order, not a new error introduced by the fix; but this measurement cannot prove that, and can only report it as it is.
- **One Unity behaviour the fix relies on (raised by the simulation agent):** the order of the components inside one GameObject keeps the order in which Unity wrote the file. This relies on Unity assigning consecutive ids to the components of the same GameObject. What has been checked:
   - design §1: 7 c04 archives;
   - the simulation agent's T0: 12 c04 files, i.e. 7 archives plus 5 variants;
   - the simulation agent's diagnostics: 15 rebuilds of 5 candidates; with the switch on, the scene sha was in every case a single value.

  If one day this does not hold, the symptom is S_i still greater than 1 with the switch on, which §6.1 measures directly.
- **The scene open at the end of the build (raised by the simulation agent):** with the switch on, the last scene opened by the build is an empty scene; in v3 it is the last scene built. Within the after-the-fix batch this is a constant shared by all launches and does not affect whether what the before-after comparison compares is "the fix". But it is also a difference the fix brings in, and is stated.
- **The fixed order is not necessarily the archived order (raised by the simulation agent, §1 point 3):** the fix only fixes one order and does not guarantee that it equals the order of the archived run. For example, in the simulation agent's diagnostics c04 lands on the PASS one. WP4-after compares agreement rates and stability, not whether it is byte-identical to the archive.
- The fix moved onto the frozen runtimes and the fix on `isarc27/v4-wp4fix` are the same in C# (§3.2 item 6), but the run environments differ. The agreement rate after the fix applies to the frozen runtimes; for the paper to apply it to the v4 runs, it also depends on C0's report (§3.3).
