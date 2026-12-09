# X5 rehearsal, 2026-10-14

**Update 2026-10-15 (DEC-23):** the operator accepted this replay as X5. It is recorded as an AI agent's
replay, not a second person's, so the release keeps a standing `colleague_replay` marker that says so. The
text below is as written on 2026-10-14, when it was still a rehearsal.

An AI agent rehearsed the colleague replay (exit criterion X5) under DEC-22, before the operator does
it. **This is not X5**: the release's `colleague_replay` marker stays until a person replays the
reference from a fresh clone of `main`.

The agent cloned `main` at `7e04cc6` into a new directory on the Linux worker and was told to use only
that clone's documents, with the operator's `.env` copied in and never printed. It ran the standing
checks, then the real reference replay as `docs/operator_guide.md` section 3 gave it, then verified the
result as section 5 gave it.

- [`notes.md`](notes.md): the agent's own record, unedited. It has every step with its command and
  outcome, the run, the spend, and the 20 gaps it found in the documents. Its paths point into the
  rehearsal clone, which is not kept.
- [`logs/`](logs/): the raw command output, numbered by step. The values of `.env` were checked against
  the notes and logs before they were committed, and none appear.

**Outcome.** Run `8f3151df-2289-4d6b-ada9-3850ef590d1d` (condition B) finished ACCEPTED with
`v_calibrated=true` in 9 min 44 s and spent US$0.023008. Its bundle verified with the raw evidence, and
`verify-release` passed 32 of 32 checks. The rehearsal clone, with the run's bundle (392 MB), its store and
its copy of `.env`, was deleted on 2026-10-14 once these notes and logs were on `main` (checked byte for
byte); the run stays recorded in the operator's database.

## What happened to each gap

The numbers are those of `notes.md` section 3. A4-010 made every change below. Ledger row T20 records
it.

| # | Gap | Fix |
|---|---|---|
| 1 | A clean clone's Unity jobs copied the template from the operator's checkout, because the lock pins its path | Code: a launch now uses its own checkout's `UnityProject` when that hashes to the pin (`workers/runtime.py` `resolve_template`). Docs: operator guide section 1, `linux_setup.md` step 9 |
| 2 | `verify-result` and `export-bundle` failed on the run as written: they read `var/store`, and `scenelab` is not on `PATH` | Code: both now default to the store the run recorded, and report it. Docs: the `uv run` prefix (operator guide section 1) and section 5 rewritten |
| 3 | A run started from the command line could not be watched: its id appeared only at the end | Code: `run`, `reference` and `defect-repair` print `{"run_created": ...}` on stderr when the run starts. Docs: operator guide sections 3 and 4 |
| 4 | The reference-replay row said nothing about defaults, outputs, duration, spend, success, `--out` or committing | Docs: "The real reference replay" and "The colleague replay (X5)" in operator guide section 3; `artifacts/**/bundle/` is git-ignored |
| 5 | Nowhere said where a run's spend is recorded, and the run row's counters read zero | Code: the API's run view reads the ledger and the job rows (it reported zero spend for every run). Docs: operator guide section 7 |
| 6 | Each new clone needs its own .NET SDK, and nothing said so | Docs: `linux_setup.md` step 4 (`scripts/setup_linux.sh --no-apt` in each clone); `scripts/dotnet.sh` points there |
| 7 | The Roslyn test passed when the SDK was missing, so nothing reported it | Test: it now skips, with the reason |
| 8 | Nothing said which checkout owns the SearXNG container's settings mount | Docs: operator guide section 2 (the main checkout only, and how to see the mount) |
| 9 | The Redis start command used a variable that only `.env` holds | Docs: operator guide section 2 reads the digest from `.env` |
| 10 | The documented search canary wrote into committed evidence | Docs: `--out var/linux/search-canary` |
| 11 | `systemctl status postgresql` proves little | Docs: `pg_isready` in operator guide section 2 and `linux_setup.md` step 7 |
| 12 | Nothing said whether the API must run for the section 3 commands | Docs: it need not; operator guide sections 2 and 4 |
| 13 | `glxinfo -B` is not installed on the worker | Docs: optional, and the lock's GPU identity check is the one that counts |
| 14 | The job durations were from the Windows worker | Docs: re-measured on Linux, 117 to 122 s |
| 15 | `linux_setup.md` assumed Ubuntu 24.04, while the worker runs 26.04 with PostgreSQL 16 from PGDG | Docs: the introduction and steps 1 and 7 |
| 16 | The tool versions were said to be the worker's, and are not | Docs: they are CI's pins, the worker's are named, and so is the n8n `PATH` |
| 17 | Stale test totals and duration, CI described as not yet run, no named owner, and a check list that differs from CONTRIBUTING's | Docs: `linux_setup.md` "What works on Linux" and step 5 |
| 18 | `docs/README.md` listed the Windows worker document as the worker's setup | Docs: it lists `linux_setup.md` |
| 19 | The ledger's stage 2 next step 7 was stale | Ledger: item 7 rewritten |
| 20 | There was no check that display `:2` is up | Docs: operator guide section 1 and `linux_setup.md` step 9 (`xdpyinfo`) |

Of the agent's other observations, `bundle-summary` now reports an accepted run's reason instead of
null. The bundle's `locks/runtime.lock.json` still names the operator's checkout, because that is what
the lock pins. With the fix to gap 1, a clone whose template matches no longer reads that path.
