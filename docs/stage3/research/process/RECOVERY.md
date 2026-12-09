> **Historical record (completed 15 Oct 2026, 15:25).** The plan was delivered and this guide is no longer needed. Paths below refer to the former `_working/` folder: `notes/` is now `research/notes/`, `design/` is `research/design_history/`, `out/reviews/` is `research/design_history/file_reviews/`, `out/_snapshots/` is `research/design_history/file_snapshots/`, `workflows/` is `research/process/`, and the delivered plan files sit at the top of `Stage 3 Plan/`.

# Recovery guide: resuming the Stage 3 plan after an interruption

Use this when a session ends or a usage limit stops work. It says where everything is, how to tell what finished, and how to restart only the unfinished part. Everything needed lives in this `_working/` folder. Nothing here depends on `/private/tmp`, which may be cleared.

## Pipeline and where each stage writes

| # | Stage | Output (durable) | Status on 15 Oct 2026, 15:30 |
|---|---|---|---|
| 1 | Research notes | `notes/*.md` (18 notes) | Done |
| 2 | Digests | `notes/digest/*.digest.md` | Done |
| 3 | Four independent plan drafts | `design/draft_*.md` | Done |
| 4 | Three judges score the drafts | `design/judging_and_progress.md` | Done |
| 5 | Synthesis into one spine | `design/spine_v1.md` (plus `spine_p*.md` parts) | Done (128 KB) |
| 6 | Three adversarial reviews of the spine | `design/review_<lens>.md` (each ends with `<!-- review complete -->`) | Done, locked read-only |
| 7 | Revised spine | `design/spine_v2.md` (ends with `<!-- spine v2 complete -->`) | Done (41k words), locked read-only |
| 8 | Expand spine into the 10 plan files | `out/*.md` with a status line; per-file reviews in `out/reviews/` | All 8 files revised (111k words), all 16 reviews saved and locked. Revised versions snapshotted read-only in `out/_snapshots/revised/`. Consistency pass, references, README and final checks running |
| 9 | Deliver | Plan files at the top of `Stage 3 Plan/`; notes and history moved to `research/` | Pending |

Stages 5 to 7 run in the design workflow, run id `wf_0203017b-49b`. Stage 8 runs in the write workflow, saved at [`workflows/stage3-write-files.md`](workflows/stage3-write-files.md).

## Lesson learned: do not use `resumeFromRunId` on the original design workflow

At 08:50 a resume of `wf_0203017b-49b` replayed the research digests from cache but started the four drafts again live. Resume replays only the longest unchanged prefix of agent calls in launch order, and that run's parallel stages launch in a different order each time. It was stopped within two minutes, before any draft was overwritten. Resume instead with the file-based workflows in `workflows/`, which skip finished work using markers in the files:

- **Spine review:** [`workflows/stage3-spine-review.md`](workflows/stage3-spine-review.md). Relaunch with `args.skip` listing lenses whose `design/review_<lens>.md` ends with `<!-- review complete -->`. If all three are done and `spine_v2.md` lacks its end marker, relaunch with all three skipped so only the reviser runs.
- **Plan files:** [`workflows/stage3-write-files.md`](workflows/stage3-write-files.md), resumed with `args.state` as in Step 3.

The background sync loop was stopped at 08:53. Every remaining workflow reads and writes this durable folder directly, so no sync is needed and /tmp is no longer used.

## Safeguards (in force since 15 Oct 2026, 09:05)

- **Never** use `resumeFromRunId`. Relaunch only the file-based workflows in `workflows/`.
- **Dry run first.** Every relaunch starts with `args.dryRun: true`. That run spawns no agents and returns the exact list of what would run. Check that nothing finished is in the list, then launch for real with the same args.
- **Finished work is read-only:** the research notes, digests, brief, four drafts, judge verdicts and spine v1 (`chmod a-w`). An agent that tries to overwrite them gets "permission denied". New outputs (reviews, spine v2, `out/`) are written to new files. Lock each one with `chmod a-w` once its completion marker is present.

## Step 1: find out what finished

- **Spine v2 exists?** Look for `design/spine_v2.md` of more than about 50 KB. Then check that its final section, "S11 Review resolution", resolves findings from all three review lenses: question coverage, reviewer two, and feasibility and facts. A usage-limit stop can leave some reviewers empty. If all three appear, skip to Step 3. If one is missing, rerun only that reviewer on `spine_v1.md` and fold its findings into `spine_v2.md` (Step 2, new-session route).
- **Plan file stages:** run the command below. Files with no status line have not been written.

```bash
grep -H -m1 'stage3-status:' "/Users/user/Desktop/Stage 3 Plan/_working/out/"*.md
```

## Step 2: finish the spine (only if `spine_v2.md` is missing or lacks its end marker)

Relaunch [`workflows/stage3-spine-review.md`](workflows/stage3-spine-review.md) with the Workflow tool. Set `args.skip` to the lenses whose `design/review_<lens>.md` already ends with `<!-- review complete -->`. The lens keys are `question_coverage`, `reviewer_two` and `feasibility_and_facts`. With all three skipped, only the reviser runs. It reads the three review files and writes `design/spine_v2.md`. Do not resume the original design workflow (see the lesson above).

If time is short, the write workflow can run on `spine_v1.md` by passing `args.spine`.

## Step 3: write the plan files (resumable)

Launch the script in [`workflows/stage3-write-files.md`](workflows/stage3-write-files.md) with the Workflow tool. Build `args` from Step 1:

- `state` maps each file name to the status in its first line: `written`, `revised` or `consistent`. Files without a status line are left out.
- Set `consistencyDone: true` once every file 01 to 08 shows `consistent`.
- Set `refsDone: true` or `readmeDone: true` once `09_references.md` or `README.md` shows `final`.
- Set `factDone` and `coverageDone` only if those final checks are known to have finished. Otherwise rerun them; they are cheap.
- Optional `spine` overrides the spine path.

For example, a resume where 01 to 04 were revised and 05 was only written:

```json
{"state": {"01_research_framing.md": "revised", "02_inspirations_nature_papers.md": "revised", "03_agent_architecture.md": "revised", "04_single_agent_failure_modes_and_ablations.md": "revised", "05_environments_assets_and_benchmarks.md": "written"}}
```

The script then skips finished stages. Revised files are not rewritten. Written-only files are reviewed and revised. Missing files are written from scratch.


- **Snapshot of consistent files.** `out/_snapshots/consistent/` holds read-only copies of all eight files after the cross-file consistency fixes (status `consistent`). On a relaunch after this point, pass `consistencyDone: true`.
- **Snapshot of revised files.** `out/_snapshots/revised/` holds read-only copies of all eight files as they were when they reached `revised`. If a later step damages a file, restore it from there and set its status line to `revised`.
- **Per-file reviews are files.** Each review is saved to `out/reviews/<file>.<lens>.md`, with lens `accuracy` or `quality`, ending with `<!-- review complete -->`. Build `args.reviewsDone` from those files, for example `{"02_inspirations_nature_papers.md": ["accuracy", "quality"]}`. The relaunch then runs only the missing reviews. Revisers read the findings from these files.
- **Partial files from the 10:50 run.** That run's writers set `written` when they create a file, not when they finish. So a file whose writer was cut off can show `written` while incomplete. Before building `args.state`, check the journal at `~/.claude/projects/-Users-user-Desktop-Stage-3-Plan/23ec46f3-b9a4-4b69-baa7-7a6e755b2b91/subagents/workflows/wf_fd055f93-242/journal.jsonl`. A file counts as `written` only if its `write:<file>` agent has a `result` line; otherwise leave it out of `state`. Later runs use a `writing` status while drafting, so no journal check is needed.

## Step 4: deliver

1. Strip the status lines:

   ```bash
   sed -i '' '/<!-- stage3-status:/d' "/Users/user/Desktop/Stage 3 Plan/_working/out/"*.md
   ```

2. Copy `out/*.md` to the top of `Stage 3 Plan/`. The copied `README.md` replaces the temporary checkpoint README.
3. Move `_working/notes` to `research/notes`, `_working/BRIEF.md` to `research/BRIEF.md`, and the drafts, spines and `judging_and_progress.md` to `research/design_history/`. The plan files already link to `research/notes/...`.
4. Check that no link points into `_working/`.
5. Optionally keep `_working/workflows` and this guide under `research/`.

## Background sync

A background loop copies new scratchpad output (notes, design) into this folder every minute for up to 12 hours. It does not use the model, so usage limits do not stop it. If the session ends, it may stop too. The write workflow writes straight into `out/`, so it does not depend on the loop.
