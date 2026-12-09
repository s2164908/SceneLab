# TP1 memo (S3-B03, the ops half): where a Linux pipe job's 117 seconds go

Written 2026-10-16 by the stage 3 ops lane (an AI agent). The measurements are the ten jobs of the batch `s3-ops-tp1-r1`, run on the Linux worker the same afternoon, one lock hold, 14:16 to 14:38 AEDT. Nothing here depends on a rater or on V.

## Verdict

**TP1's acceptance is met.** Named phases explain at least 90% of job wall in every one of the ten measured jobs. **Only the fine reading tests the target:** the coarse reading is 100% by construction, because the recorder wraps every step of the job and nothing can fall between phases, so it checks the instrumentation, not the 90%. The fine reading asks how much of each editor launch the editor's own log accounts for:

| Reading | What counts as explained | Lowest job | Mean | Threshold |
|---|---|---|---|---|
| **coarse** (by construction; checks the instrumentation) | the wall inside a recorded phase (an editor launch is one phase) | 100.0% | 100.0% | 90% |
| **fine** (the one that tests the target) | each launch split by its own timestamped log; time the log does not place is unexplained | **94.5%** | **94.7%** | 90% |

The jobs average **117.7 s** of worker wall (sd 1.5 s, range 116.7 to 121.9 s; 117.5 s without the probe's own directory sizing, which is 1.0125 times the plan's reference of about 116 worker-seconds per real Linux job), and within 1% of the 117.0 s the DEC-9 re-run's 36 jobs averaged ([`dec9_rerun_review.md`](../../docs/stage3/dec9_rerun_review.md)). So the probe measures the same thing the reference did, and the ≈ 149 s planning figure (a Windows fit) is not the Linux number.

## What was run

- **A job** is what a pilot run's job is: `UnityExecutor.execute` on the pipe reference scene (`fixtures/scenes/pipe20.json`), from the template hash to the removal of the workspace: copy the template, three editor launches (build, EditMode tests, PlayMode tests with the capture), verify the capture, copy the evidence out, build the manifest, delete the workspace. Wall is taken around that call, as the harness's `TimedExecutor` takes `worker_seconds`.
- **The hooks.** `-timestamps` on every launch, and a recorder around every step (`src/scenelab/workers/phases.py`, `unity_cli.py`, `unity_executor.py`). Both are opt-in: a production job passes neither and runs as before. The probe is `scripts/tp1_timing_probe.py`; it ran from a detached checkout of commit `62d577e` as the unit `s3-ops-tp1-r1`.
- **Ten measured jobs after one discarded warm-up job,** seeds 11, 22 and 33 in rotation (the seed changes the episode, not the scene), under one hold of the worker lock (the pilot waited; it never ran beside the batch). **"Warm"** means a warmed worker (the editor binary, the page cache, the Vulkan pipeline cache). The production path copies **no Library**, so every job imports from empty, exactly as the pilot's do; a Library snapshot is S3-B32's R2 test, not this one.
- **Before each job** (outside its wall) the probe sampled `nvidia-smi` and the load average. The GPU was at 50 to 51 °C with the only clock-event reason "idle" in all eleven; the load average was 2.0 to 3.0, from other sessions on the machine.

## Where the 117.7 seconds go

The three launches are 115.8 s, 98.6% of the production wall. Everything outside the editor is 1.7 s.

| Phase | Mean (s) | sd | Share of production wall |
|---|---|---|---|
| launch: build | 56.16 | 0.17 | 47.8% |
| launch: EditMode tests | 22.08 | 0.25 | 18.8% |
| launch: PlayMode tests and capture | 37.54 | 1.55 | 32.0% |
| manifest build | 0.58 | 0.01 | 0.5% |
| workspace cleanup | 0.77 | 0.07 | 0.7% |
| capture verification | 0.24 | 0.01 | 0.2% |
| evidence copy, the two template hashes, template resolve, workspace copy | 0.08 | | 0.1% |
| *the probe's own directory sizing (not in a production job)* | *0.29* | | |

"Production wall" is the wall minus the probe's own sizing: 117.45 s on average.

## Inside the launches

From each launch's timestamped editor log (`src/scenelab/ops/tp1.py`). The labels use the editor's own markers: the durations it reports for a package resolve, an asset refresh and a domain reload; script compilation from its request to the next reload; a test run from the runner's start to its saving of results; startup to the end of engine boot; shutdown from the first teardown line to the process exit. Where intervals overlap, the more specific label wins.

| Label | Build (s) | EditMode (s) | PlayMode (s) | All three (s) | Share of production wall |
|---|---|---|---|---|---|
| asset import | 28.18 | 5.70 | 6.05 | 39.92 | 34.0% |
| domain reload | 6.07 | 9.40 | 12.14 | 27.61 | 23.5% |
| test run (the tests themselves) | 0 | 1.29 | 11.41 | 12.70 | 10.8% |
| package resolve | 9.54 | 0.22 | 0.21 | 9.96 | 8.5% |
| script compile | 7.74 | 0.51 | 0.51 | 8.77 | 7.5% |
| shutdown | 2.25 | 2.23 | 4.10 | 8.58 | 7.3% |
| startup (to the end of engine boot) | 0.71 | 0.64 | 0.63 | 1.98 | 1.7% |
| **not placed by the log** | 1.67 | 2.10 | 2.51 | **6.28** | **5.3%** |

Three things the numbers say, and no more:

1. **The "gap" of the Windows-era planning note is not outside the editor on Linux.** The note asked what made up about 80 s between 70 s of editor time and 149 s per job. Here the editor launches are 98.6% of the production wall and the out-of-editor steps 1.4%.
2. **The tests themselves are about a tenth of a job.** About 12.7 s of 117 s runs tests (1.3 s EditMode, 11.4 s PlayMode). The rest is editor start-up and import in three separate launches: 40 s of asset import (28 s of it in the build launch, which starts from an empty Library), 28 s of domain reloads (9.4 s and 12.1 s in the second and third launches, each of which repeats start-up work the build launch already did), 10 s of package resolve, 9 s of compile.
3. **A job is stable.** The standard deviation is 1.5 s; the one slow job (job-08, 121.9 s) owes its extra time to one PlayMode domain reload (16.5 s against about 11.7 s in the other nine).

This is a measurement, not a saving. What a Library snapshot, fewer launches or an Enter Play Mode setting would remove is for R2, R5 and R6 of the throughput note to test; none was tried here.

## Why the fine reading stops at about 95%

6.3 s a job is time the log does not place: many gaps of 0.02 to 1.1 s, none longer. The largest in job-01 are 0.59 s after a small asset refresh, 0.49 s after the main one and 1.03 s between the end of the main refresh and the next marker in the EditMode launch. The EditMode launch alone is at 90.3% and the PlayMode launch at 93.4%; the 90% criterion is on the job, where the build launch (97.1%) and the out-of-editor steps (100%) lift it to 94.7%. The labels were fixed from one trial job before the batch ran, and were not changed afterwards.

## E2's reading of the logs (S3-B03, E2's half)

The E2 lane (an AI agent) applied these labels unchanged to the ten jobs and reproduced the 6.28 s a job; its memo is [`e2-log-reading.md`](e2-log-reading.md). Its three findings, which the ops lane spot-checked against one job's raw log (3,812 per-asset import lines summing 14.2 s, a 39.3 s initial refresh, a 9.1 s package resolve):

1. **The unplaced 6.3 s is about 20 small, repeatable editor transitions, identical in every job and none outside the editor** (the largest single gap is 1.1 s): 2.16 s after the initial asset refresh before the next refresh or first import, 1.43 s of start-up before the assemblies load, 0.99 s from saving test results to teardown, 0.91 s from the last refresh to teardown, 0.78 s of the rest. That is about 2.1 s a launch, so it scales with the number of launches, not with the scene.
2. **In the build launch the per-asset import times account for only 14.0 s of the 40.7 s initial refresh** (3,812 assets: script importers 5.9 s, textures 3.7 s, shaders 2.1 s); the log does not itemise the other 26.7 s.
3. **Every later launch re-imports the same 68 package assets (about 3.5 s) even with a full Library**, in all ten jobs. A Library snapshot (S3-B32's R2) could remove the build launch's empty-Library refresh and package resolve, about 43 s a job read off the logs (about 33 s net of the 10 s cold copy; an upper bound), but not those 3.5 s per launch. This is a reading of logs, not a test.

## Bytes per job

| What | Mean per job | Spread |
|---|---|---|
| Evidence written to the run's output directory (41 files; the editor logs are 1.51 MB for the build launch, 0.15 MB for EditMode and 0.16 MB for PlayMode) | 136.70 MB | sd 2 kB |
| Objects the manifest added to the content-addressed store (33 files) | 136.37 MB | sd 2 kB |
| The disposable workspace at its peak, before cleanup (28,527 files, of which the Library is 1.74 GB) | 1.879 GB | sd 82 kB |

The workspace is deleted at the end of every job. A run that keeps its evidence (`--keep-evidence`, always on for the pilot) holds the output directory and the store, which carry the same bytes, so a job costs about 0.27 GB on disk. That fits the pilot's first runs (57 GB for 31 runs, about 1.8 GB a run, with several jobs a run); it is a per-job figure for the pipe reference scene, and the Stage 3 families will differ.

## Limits

- All ten jobs are the pipe reference scene. A pilot run's jobs are scenes an agent wrote, so their wall varies with the scene; the batch agrees with the reference on average, but it cannot show that variance.
- The "fine" labels are the editor's own self-reports. The 94.5% is a statement about what the log places, not an independent clock on each second.
- One job of an earlier revision of the probe, run first after a pilot chunk, took 130.6 s; the batch's warm-up job took 117.3 s. That single observation is not explained (the cold file cache after two hours of pilot work is a guess) and no batch job reproduced it. The timings above are for a worker that has just run Unity.
- Other sessions on the machine ran code during the batch (load average 2 to 3); the spread of 1.5 s says they did not matter.

## What it changes in the plan

- **G0:** the TP1 exit item closes. The 200 s planning scenario of 07 §1.3 row 4 is not needed for the pipe; the size rule is unchanged (it uses the burn-in p50).
- **E2's half** is done: the warm-Library snapshot check (`artifacts/tp1-snapshot-check-r1/`, `-r2/`) and the reading of these logs ([`e2-log-reading.md`](e2-log-reading.md)). The raw logs of every job stay on the worker, outside git.
- **Repeat:** the probe takes one command and reuses no state, so the W1 repeat (and one under the daemon during the soak) is cheap; TP2 and TP3 and one reference scene per family are S3-B32's.

## Files

- `job-01/` to `job-10/`, `warmup-01/`: `timing.json` per job: every phase with its start time and seconds, the coarse and fine explained shares, the launch segments, the bytes, the GPU and load samples.
- `summary.json`: the batch's statistics and verdict.
- **Not in git:** the raw evidence of all eleven jobs (editor logs, frames, the store; 2.8 GB) under `/data/scenelab-evidence/tp1-pipe-r1/job-NN/out/` on the worker.
