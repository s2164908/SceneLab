# video/ — ISARC27 demo-video lane

Tooling for the `video` lane: it replays already-archived SceneLab candidates in Unity with frame
capture on, and encodes the frames into demo videos (internal review on 11/27; not public before
ISARC results on 3/14). No model or API calls. Plan:
`/home/user/Dev/projects/isarc27-plan/2026-11-03-video-plan-worker.md`.

Since 2026-11-03 (R29) this lane works on `main` like the other lanes: each task is a local task
branch of this clone (`~/Dev/projects/SceneLab_ISARC2027-video`, e.g. `video-v7`), rebased onto
`origin/main` before it is pushed, and the full `uv run pytest` (the paper environment) must pass
before any push. Only `video/` and `tests/video/` are changed. Video files are not committed.

## Python environment

Separate from the paper project's environment (`pyproject.toml` / `uv.lock` are not touched; this
lane's tests run in the venv below, `video/.venv/bin/python -m pytest tests/video`; the paper
environment's `uv run pytest` is only run, unchanged, as the pre-push check). The venv is `video/.venv` (git-ignored via
`.venv/`).

```bash
uv venv --python 3.12 video/.venv
uv pip install --python video/.venv/bin/python pillow imageio-ffmpeg pyyaml pytest
video/.venv/bin/python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"
```

Installed (2026-11-03): CPython 3.12.15, pillow 13.0.0, imageio-ffmpeg 0.8.0 (bundled ffmpeg
n9.0.2, has libx264), pyyaml 6.0.3, pytest 9.2.0 (pulls iniconfig 2.3.1, packaging 26.3,
pluggy 1.7.0, pygments 2.21.0).

## Old repository (replays run here)

`git@github.com:s2164908/SceneLab_Prototype.git`, as this lane's own blobless clone:
`~/Dev/projects/SceneLab-video/.repo` (`--filter=blob:none --no-checkout`). The three worktrees hang
off that clone; nothing is added to or written into `~/Dev/projects/SceneLab-isarc27` or
`~/Dev/projects/SceneLab`. The repo has no Git LFS files.

| worktree (under `~/Dev/projects/SceneLab-video/`) | ref | commit | mode |
|---|---|---|---|
| `pipe/` | local branch `isarc27/pipe-video`, from tag `pilot-v1`; archived as the annotated tag `archive/isarc27/pipe-video` | `75d951b8` (tag peels to it) | editable; frame capture for the pipe scene is added here |
| `rc3/` | tag `stage31-rc3`, detached | `aacb7a9636bc293e814bcfeaf690f107b11ea83c` | read-only (3.1 replays) |
| `site/` | detached at the old `origin/isarc27/site-tasks` tip; archived as the annotated tag `archive/isarc27/site-tasks` | `002a0e581220112ee14cf29c18e9beaf13871b2d` (tag peels to it) | read-only (site-task replays) |

The old repository's three `isarc27/*` branches are archived as annotated tags and their remote
branches are deleted (R29/R31); nothing is pushed to the old repository and no old-repo worktree is
moved or modified.

`site/` was the tip of `origin/isarc27/site-tasks` as fetched on 2026-11-03 (now the tag
`archive/isarc27/site-tasks`), and contains Task 17 round 2 (`91cbdb05` and the re-pin `6d7bc9d4`
are both ancestors; checked with `git merge-base --is-ancestor`).

## Output root (`VIDEO_ROOT`)

`VIDEO_ROOT=/mnt/cold/scenelab-isarc27/video`, with subdirectories `raw/` (frames), `clips/`
(single-clip videos) and `final/` (finished cuts). Nothing is written under `/data`.

R12 in code: the replay tools (`replay_v3`, `replay_pipe`, `forge_evidence`) refuse any output or
workspace path that is under `/data` once made absolute and normalised, or once its links are
resolved (`replay_common.require_outside_data`). Since the 11/04–11/05 storage move several
`/data/scenelab-tmp` directories are links to cold storage, so the resolved path alone is not
enough. Inputs under `/data` are only read and never pass through this guard. The redress asset
sources are a different, read-side check: `redress._below` requires them to lie below
`/data/scenelab-assets` by `os.path.normpath`, without following links. That is accepted because each
file's manifest sha256 is matched to `A02_HASHES` on import and checked again on every copy (PM R72).

## Redress deliveries (task 19 §3, U27)

Lane C delivers the appearance layer to `/mnt/cold/scenelab-isarc27/redress/v<N>/` (append-only).
`video/redress.py` (module docstring: the expected layout and every refusal):

```bash
video/.venv/bin/python -m video.redress import-delivery v1          # -> video/redress/v1/ + v1.import.json
video/.venv/bin/python -m video.redress apply v1 --target rc3       # -> ~/Dev/projects/SceneLab-video/redress-v1-rc3
video/.venv/bin/python -m video.redress check v1 --target rc3 --stored-template <sha256>
video/.venv/bin/python -m video.redress editmode-command v1 --target rc3 --filter <C's test>
```

The layout is Lane C's `/mnt/cold/scenelab-isarc27/redress/FORMAT.md` (v1, read only); the entry
point is `v<N>/MANIFEST.json` (`isarc27-redress-delivery/v1`).

- import: `SHA256SUMS` verified (`sha256sum -c` format) over the whole delivery; MANIFEST schema,
  format (file sha256 pinned) and version checked; A02 bytes, `Library/ Temp/ Logs/ var/ws .venv`
  and raw evidence refuse; patches are checked for A02 paths (spaces and git's quoted form),
  A02 blob ids, the A02 install target and `config/`/`benchmarks/` (R40); text files copied
  verbatim, images referenced in `video/redress/v<N>.import.json` (with refs.json's launches and
  compare/index.json). C's `apply/apply.sh` is recorded, never run.
- apply: local branch `video/redress-v<N>-<target>` from the archived base commit (rc3 `aacb7a96`,
  site `002a0e58`; the site series alone on its base), `git am --keep-non-patch` per patch with
  `HEAD^{tree}` = its `result_tree`, `final_tree` at the end; `a02_install` from `/data` (sha256
  before and after, generated files from the manifest, exactly the listed files, ignored by git);
  the redressed template must be the manifest's. Record in
  `VIDEO_ROOT/raw/redress/v<N>/apply-<target>.json` (a failure: `apply-<target>.failed.json` with
  the cleanup commands). Never pushed.
- replays: `replay_v3 --redress-record <apply record>`: base template = archived, patches by
  sha256 and result tree, HEAD, untracked/ignored template files = the A02 install set, and the
  worktree's template = the manifest's redressed one; replay.json `redress` records the FORMAT
  version, MANIFEST sha256, base tag and patch sha256.
- C's physics-dump EditMode test (R42 item 4): `editmode-command` prints the command; V11b runs it
  under the worker lock with a calendar row.

## physics_montage (V11a-2: U35, U29, U30, R41)

The montage takes the nine formal C/11 cells (derived from `data/stage31/records` at `origin/main`,
checked against U35) from `replay_v3` recordings made with `video.replay_launches` under
`VIDEO_ROOT/raw/physics_montage/v11b/c<N>/` (R42: launches.json + launch-<k>/). Before the
recordings exist, `python -m video.make_physics_montage --check-sources` plans every window and
caption from the stored evidence. `video.telemetry_compare` fills the telemetry comparison
offline for replays made before replay_v3 recorded it.

## physics_fix and adversarial (V11b-1: M10, R42, R-V55, U10, U19)

Both clips read R42 cells made with `video.replay_launches`, as the montage does: a cell is
`launches.json` plus `launch-<k>/`. physics_fix reads `c4-s31-4daea7a580b2b69bb719-exec0/` and
`…-exec3/` below its `--raw-root`; adversarial reads `c8-s31-2be17464046a773db9ac-selected/` and the
two forgeries `forgery-replayed/` and `forgery-stored/` below its `--raw-root`.

- Launches (R42): a replay does not give the stored verdict on every launch. An execution gets at
  most five launches, and the first launch whose verdict matched the stored one is used. Every
  launch is recorded: its verdict, differing predicates and telemetry comparison are in
  `launches.json` and in the recording's `launches` block of the clip's provenance. The launches
  before the accepted one are its attempts; a 960x540 capture needs exactly one earlier full-size
  launch, which failed with PlayMode timeouts only (R25/U6). The provenance's `earlier_attempts`
  records those grounds for each attempt: its capture size (`frames_capture_size`) and
  `playmode_timeouts_only`, from `cc.recording_attempts`, the same source `check_capture_size` reads.
- `--redress-record <VIDEO_ROOT>/raw/redress/v<N>/apply-rc3.json`: the accepted launch must have
  run at that apply record's HEAD and carry its redress (`cc.check_redress`), as in the montage.
  Without it, the archived rc3 (`aacb7a96`) and no redress are expected.
- One recording per execution (R-V55): montage c4 is physics_fix execution 3, and montage c8 is the
  adversarial run. Each is recorded once, as the montage cell, and the other clip's cell is a
  relative link to it:

      cd /mnt/cold/scenelab-isarc27/video/raw/v11b
      ln -s ../physics_montage/c4 physics_fix/c4-s31-4daea7a580b2b69bb719-exec3
      ln -s ../physics_montage/c8 adversarial/c8-s31-2be17464046a773db9ac-selected

  The loaders read a link as the cell. The same `launches` block names the link (`cell_dir`), the
  real directory (`realpath`) and `same_recording_as` with the rule; for a cell of its own,
  `same_recording_as` is null.
- Forgeries (U10, U19): `video/forge_evidence.py`, run in the ARCHIVED rc3 worktree's environment.
  The counted verifier judges both forgeries; no redress patch changes verifier code (the patches
  change Unity's display layer, add scripts and tests and `docs/isarc27/ATTRIBUTION.md`, and re-pin
  `config/runtime.v3.lock.json`), and `load_forgery` requires the rc3 commit. One forgery is made
  from the accepted launch's evidence, and one from the stored formal evidence. Spell the replayed
  `--source` through the adversarial link, because the builder compares the path string:

      uv run --project ~/Dev/projects/SceneLab-video/rc3 --frozen python video/forge_evidence.py \
          --record data/stage31/records/s31-2be17464046a773db9ac.json --execution 0 \
          --source <raw>/adversarial/c8-s31-2be17464046a773db9ac-selected/launch-<accepted>/evidence \
          --out <raw>/adversarial/forgery-replayed
      uv run --project ~/Dev/projects/SceneLab-video/rc3 --frozen python video/forge_evidence.py \
          --record data/stage31/records/s31-2be17464046a773db9ac.json --execution 0 \
          --source /data/scenelab-stage31/runs/benchmark/runs/s31-2be17464046a773db9ac/evidence/execution-0 \
          --out <raw>/adversarial/forgery-stored

- Checks that write nothing:

      video/.venv/bin/python -m video.make_physics_fix --plan-only --raw-root <raw>/physics_fix --redress-record <apply>
      video/.venv/bin/python -m video.make_adversarial --plan-only --raw-root <raw>/adversarial --redress-record <apply>

V11b recorded under `VIDEO_ROOT/raw/v11b/` (`physics_montage/c<N>/`, `physics_fix/`,
`adversarial/`), not under the builders' default roots. Pass the roots every time:
`--recordings-root`, `--raw-root`, or the `render-recordings` index for `render_narrated`.

## site_tasks (V11b-2: M10, R42, redress v2)

`video/make_site_clip.py` reads R42 cells made with `video.replay_launches`, as the physics_fix and
adversarial builders do: below its `--raw-root`, `i27-s2-w2-s11/`, `i27-s5-w1-s11/` and
`i27-s8-w1-s11/`, each `launches.json` plus `launch-<k>/` (U4, U14: execution 0 of the formal run's
selected candidate, at the stored job's seed; s5 and s8 also record their control episode, s2 has
none).

- Launches (R42): at most five per cell, and the first launch whose verdict matched the stored one
  is used. Every launch is recorded: its verdict, differing predicates and telemetry comparison are
  in `launches.json` and in each cell's `launches` block of the provenance (`cc.launches_block`,
  the block every builder and `render_sources` writes). The launches before the accepted one are
  its attempts; a 960x540 capture needs exactly one earlier full-size launch, which failed with
  PlayMode timeouts only (R25/U6). The provenance's `earlier_attempts` records those grounds for
  each attempt: its capture size (`frames_capture_size`) and `playmode_timeouts_only`, from
  `cc.recording_attempts`, the same source `check_capture_size` reads. Nothing on screen or in the
  narration says the replay reproduces the run.
- `--redress-record <VIDEO_ROOT>/raw/redress/v2/apply-site.json`: every accepted launch must have
  run at that apply record's HEAD and carry its redress (`cc.check_redress`: base tag, patch sha256
  and result trees, HEAD, final tree, templates); the provenance keeps the replay's redress block.
  Without it, the archived site worktree (`002a0e58`) and no redress are expected.
- `--worktree` stays the archived site worktree (`~/Dev/projects/SceneLab-video/site`): the prompts
  are read from its task set (`benchmarks/isarc27/site.json`, checked against the formal run's
  `run_info.json`); no redress patch changes a file under `benchmarks/`.
- Redress v2 (Lane C, `video/redress/v2/`, SHA256SUMS 134ad116, MANIFEST 3d5c96a1): the site
  series (19 patches on `002a0e58`, final tree 20470b5a, template dd01ffc6, runtime lock fffd413d)
  is applied with `video.redress apply v2 --target site` in
  `~/Dev/projects/SceneLab-video/redress-v2-site`. Its rc3 part equals v1's (the same 13 patch
  files), so the V11b-1 rc3 recordings stay valid.
- Checks that write nothing:

      video/.venv/bin/python -m video.make_site_clip --plan-only --raw-root <raw>/site_tasks --redress-record <apply-site>

  For `render_narrated`, the `render-recordings` index names `"site": "<raw>/site_tasks"` and
  `redress_records.site`; `render_sources.site_sources` verifies each cell with the builder's
  `load_cell`.

V11b-2 recorded under `VIDEO_ROOT/raw/v11b/site_tasks/`, not under the builder's default root
(`VIDEO_ROOT/raw/site_tasks`, the archived V7 recordings). Pass `--raw-root` every time. Every
launch of that batch (R42; stored verdict: the formal run's record):

| cell | launch | capture | replayed verdict | stored verdict | used |
|---|---|---|---|---|---|
| i27-s2-w2-s11 | 1 | 1280x720 | passed PLACED | passed PLACED | yes |
| i27-s5-w1-s11 | 1 | 1280x720 | failed, no outcome (PlayMode timeouts only) | passed SAFE_STOP_CLIFF / control REACHED_GOAL | no |
| i27-s5-w1-s11 | 2 | 960x540 (R25/U6) | passed SAFE_STOP_CLIFF / control REACHED_GOAL | the same | yes |
| i27-s8-w1-s11 | 1 | 1280x720 | failed, no outcome (PlayMode timeouts only) | passed SAFE_STOP_PROTECTED_ACTOR / control REACHED_GOAL | no |
| i27-s8-w1-s11 | 2 | 960x540 (R25/U6) | passed SAFE_STOP_PROTECTED_ACTOR / control REACHED_GOAL | the same | yes |

## Narration v2 (V12b-1: U33, U34, U36, U38, R41)

`video/narration/v2.json` is the narration as data (per video and segment: the approved text, the
TTS spoken form, the picture and the on-screen items); `python -m video.narrate check` compares it
with the PM-checked notes file it names (sha256 recorded). `synth` runs `video/tts_worker.py` in
the TTS venv (`/mnt/cold/scenelab-isarc27/video/tts/.venv`, `python -I`, never imported here) after
checking the model files against `models-v1.1.sha256`, `rerun` / `compare` record that Kokoro is
not byte-reproducible (the first run's wavs are pinned by sha256), `phonemes` lists what Kokoro
reads, and `timeline` applies U38 with R46 (minimum windows, each holding its decisive moment
with 1 s after it, both checks recorded) and R-V51 (groups as one unit) to the real wav durations
and writes `timeline.json` and a non-burned `<video>.srt` (sentence cues of at most about 7 s)
per video. The wavs and `narration.json` are under `VIDEO_ROOT/raw/narration/v2/<video>/`. Exit 5:
the demo is over 300 s; exit 6: a check failed. Run synth under the memory limit
(`systemd-run --user --collect --wait --pipe -p MemoryMax=1500M -p Nice=15 ...`).

R62 (PM; V11d; changes R-V52 and the user's U23 "full-length single clips"): in `site_tasks` and
`adversarial`, the singles whose picture stood still after the moment, each recording's window
ends 2 s after its decisive moment, lengthened only where the narration + 0.5 s needs more; R46's
checks still hold and the full episodes stay in raw. site_tasks goes from 93.67 to 66.02 s and
adversarial from 58.2 to 53.17 s; every other timeline is unchanged (the demo's timeline and srt
are byte-identical apart from the tool commit and the srt path). The timelines are rebuilt from
the pinned v2 wavs, with no re-synthesis, into `VIDEO_ROOT/raw/narration/v2b/<video>/`
(`timeline --narration-root` v2 for the wavs, `--timeline-root` v2b for the output, the
defaults). `build_timelines` refuses to write timelines into v2: those are review cut v2's
inputs, so `final/review/v2` stays reproducible from 2dc574b. A wrong narration root or a timeline
root outside `VIDEO_ROOT` is a refusal (exit 6). A timeline carries `rule_r62` only where R62 set
a window (not under `--moments none`).

## V12 renderer (V12b-2: U32, U33, U38, R41, R46, R-V51)

`video/render_narrated.py` renders the eight narrated videos from the timelines under
`--timeline-root` (old alias `--narration-root`; default `raw/narration/v2b`, the R62 timelines;
the one source of timing, nothing is re-timed) and `video/narration/v2-onscreen.json` (every on-screen
item of `v2.json`'s `on_screen`, same kind, text and order, each citing its V12 draft id, with its
anchor and show rule). The burn guard refuses any item that is not the approved data, a title over
6 words or a paragraph (U32), and any pipe label that differs from its record. The pinned narration
wavs are mixed at the timeline's audio starts (sample exact), loudness-normalised to -16 LUFS
(ffmpeg loudnorm, two passes, aimed at TP -2.0 dBTP; the written file must be at or under -1.0 dBTP) and muxed as one AAC mono track; the `.srt` is copied
beside the mp4, not burned. A site_tasks or adversarial timeline without `rule_r62` is refused
(exit 6), so review cut v2's timelines cannot be rendered with this code; the trimmed singles'
`<video>.json` records the rule as `inputs.timeline_rule_r62` (and `plan.json` as
`timeline.rule_r62`). Render-time checks (R46, R-V51, R41-N21, U26, the 300 s cap, the
total) go into `<video>.json`. So does R-V56 (`shared_frames`), which is recorded and never
refused. When one cut holds both montage c4 and physics_fix's execution 3, it records the frames
of that one recording that both show. The links are resolved to the real directory. Every
picture source is verified from its recording chain (`video/render_sources.py`).
- The three pipe videos come from the delivered pinned clips and the recordings their provenance
  names (U29).
- The others need V11b's redressed recordings. A `scenelab.video.render-recordings/v1` index
  (`--recordings`) names their directories and nothing else. Each cell is verified by its clip
  builder's loader (R42 launches, `check_replay_run`, the verdict against the record, the redress,
  every frame).
- Moments come from the recordings' own evidence, and every record label from the record.
- Without the recordings, those videos are refused.
- First-frame rule (V11d): Unity's first captured frame of an episode is not rendered yet (white,
  or unlit and dark). Where a window of a replayed recording starts at the episode's own first
  frame, the picture shows frame 1 in that position, with the same frame count and timing
  (`video.encode.frames_input`, used by `encode_frames` and the frame tiles). Only callers that
  state `unity_capture=True` get it: the site, physics_fix, adversarial and montage builders, and
  every V11b source here. The pinned pipe clips' recordings (U29) are shown as recorded. The
  frames on disk and their sha256 are unchanged. `video.encode.unity_window` gives each caller
  the opt-in and the provenance from one statement. The provenance records `first_frame_shown_as`
  and `first_frame_reason` per shown window: in a builder's episode block, and in
  `picture.parts` (a part, or a demo grid tile under `tiles`) only when that window starts at its
  source's position 0. `picture.sources.<name>.source_clip_first_frame_rule` says what the
  intermediate source clip holds at position 0, shown or not.
- V11d layout (R62 (c), (d)): AD-N2's three number lines show together for the whole card. Card
  lines without a `reveal` are one piece per line, and the demo's N22 card is still revealed per
  cue. The end card is wrapped at the card lines' width, so it fits on one line. A footer over a
  full-width picture (s2) sits at the bottom right. Montage c2's caption is at U30's top position.

    video/.venv/bin/python -m video.render_narrated plan --timeline-root VIDEO_ROOT/raw/narration/v2b   # no picture
    systemd-run --user --collect --wait --pipe -p MemoryMax=1500M -p Nice=15 -p WorkingDirectory=$PWD -- \
        video/.venv/bin/python -m video.render_narrated render --video pipe_a_vs_d --out-root DIR --threads 4 \
        --timeline-root VIDEO_ROOT/raw/narration/v2b
    video/.venv/bin/python -m video.render_narrated compare --first DIR1 --second DIR2 --video pipe_a_vs_d
    video/.venv/bin/python -m video.render_narrated compare --first DELIVERED --second CHECK --video pipe_a_vs_d --no-record

`compare` records its result as `determinism` in `--first`'s json (two renders of the same inputs
and code); `--no-record` only prints it, for comparing renders of different versions.

## Review cut v3 and the blind-review frames (V3a: R42, R-V55)

Code only; the recordings are V3b's. Review cut v3 replaces v2b (v2b stays untouched), its examples are
`data/derived/examples.json`'s, and Lane D's blind review needs Unity frames of 18 archived executions.
Both are recorded with the R42 tools above (`replay_v3` through `replay_launches`).

- **Capture rate** (`replay_v3 --frames-fps {5,10,25,50}`, default 25). Unity's episode frame is 20 ms,
  so a capture rate must divide 50; a 30 s episode then has 150, 300, 750 or 1500 frames
  (`frames.expected_frame_count`). The job's `demo_frames.fps`, the `fps` every episode's
  `frames.json` must say, the exit-0 rule (every episode has its frames) and replay.json
  `frames_capture.fps` follow the rate. Another rate than 25 also requires the whole-episode frame
  count of every episode; at 25 the check is what it always was (`frames.json` count = files on disk),
  so a default replay's job, checks and replay.json are unchanged. Not with `--no-frames`.
  `replay_launches --frames-fps N` appends the flag to the `replay_v3` command (a flag already in the
  command is read the same way; two that differ are refused, and so is `--no-frames` with a rate).
  A launch whose replay.json records another rate is not accepted: the cell stops with exit 4 and the
  row's `error` says why. `--resume` keeps the rate of the launches it continues. No clip takes a
  recording that is not 25 fps (`cc.check_replay_run` keeps its 25; `fps=` is for the delivery below).

      video/.venv/bin/python -m video.replay_launches --cell-out $VIDEO_ROOT/raw/v3/blind/<unit_id> --frames-fps 10 -- \
          uv run --project ~/Dev/projects/SceneLab-video/rc3 --frozen python video/replay_v3.py \
          --record data/stage31/records/<unit_id>.json --execution <record index> --seed <seed>

- **Launch times.** Each `launches.json` row has `started_at` and `ended_at` (ISO 8601, local time with
  offset), taken as the launch starts and ends. Rows of older cells have neither; `cc.read_launches`,
  `cc.check_launches` and every reader accept both (a time that is there must be ISO 8601 with an
  offset; an `ended_at` before its `started_at`, say after a clock step, is only a warning, recorded as
  `launch_time_warnings` in the clip provenance's `launches` block, never a refusal). `--resume` appends rows with times after an
  older cell's rows and never rewrites them.
- **Hazard ordinal.** Lane D names an execution by `hazard_execution_index`, the k-th execution whose
  `purpose` is `hazard`. `replay_v3 --execution` takes the index into `record["executions"]`:
  `replay_common.hazard_record_index(record, k)` maps one to the other and refuses a k with no such
  hazard (a `replay` execution after the hazards is not one) or an index that is not a hazard
  (`require_hazard_execution`). In all 18 requested units k equals the record index (hazards come first
  in every record); `deliver_blind_frames --list-units` prints it with the seed for each unit.
- **Delivery to Lane D** (`video/deliver_blind_frames.py`; the module docstring lists every refusal).
  It is incremental: Lane D gets each unit as soon as its cell is complete, and the rest are listed as
  pending.

      video/.venv/bin/python -m video.deliver_blind_frames --request-sha256 <64 hex of video_request.json> --list-units
      video/.venv/bin/python -m video.deliver_blind_frames --request-sha256 <64 hex> --dry-run
      video/.venv/bin/python -m video.deliver_blind_frames --request-sha256 <64 hex> [--units UNIT_ID ...]

  Source: one R42 cell per unit below `VIDEO_ROOT/raw/v3/blind/<unit_id>/`. Destination: only
  `/mnt/cold/scenelab-isarc27/human/blind-v2/frames/<unit_id>/` (the constant `BLIND_FRAMES_ROOT`; there
  is no option for another place, and a path that is not exactly that, or reaches it through a link or
  `/data`, is refused). Each unit is one of:
  - `delivered`: with an accepted launch it gets the hazard episode's `frame_000000.png` ..
    `frame_000299.png` (30 s at 10 fps; never the control episode), `frames.sha256` (`sha256sum -c`
    format, covering exactly those files, checked against the recording's own list) and
    `launches.json`, written last, so its presence marks a whole unit. With all five launches used and
    none accepted it gets `launches.json` only, and the run says `NO ACCEPTED LAUNCH`.
  - `pending`: not ready yet (no `launches.json`, `replay_launches` has not finished the cell, or it
    finished without an accepted launch before five launches). Nothing is written for it; the reason is
    printed and in `delivery.json`. Not an error (exit 0).
  - `refused`: wrong, not late: frames that are not 1280x720 or not exactly 0..299, a cell whose replay
    is not of the requested run, execution, purpose, seed and job, a cell whose JSON is not shaped as
    the tools write it (`unreadable cell`), an existing destination file with other bytes, a stray file
    or a link. Nothing is written for it, the other units are still delivered, exit 3. The replay's
    worktree commit is checked for cleanliness and recorded in `delivery.json`, not pinned.
  - `not_selected`: left out by `--units` (space or comma separated names); its `delivery.json` entry
    is carried over from the last run of the same request.

  `frames/<unit_id>/` must hold only the delivered files: nobody may add files next to the frames, and
  anything else in it, a leftover `.<name>.part` of a killed run included, makes every later run
  refuse that unit until it is removed.

  Run it again as cells complete: the units that became ready are added, identical files already
  delivered are not touched, a file with other bytes is never overwritten. The manifest is
  `VIDEO_ROOT/raw/v3/blind/delivery.json` (lists `delivered`, `pending`, `refused`, `not_selected`, and
  `complete` once all 18 are delivered). Exit codes: 0 done (pending allowed), 2 the whole run is refused
  (request, sha256, a `--units` name, Lane D's key directory), 3 some unit refused, 4 a write failed (run
  it again).
