"""One-off exporter: the frames and run summaries behind Figure 2 and the launch-to-launch stop gaps
(Task 18, site panels from Task 19b) into ``data/figures/fig2/``.

Site panels (read only from ``/mnt/cold/scenelab-isarc27/site-ref/`` by default), byte copies and one
generated file from Lane C's redressed run ``raw-t19b`` (the three site reference scenes with the Task 19
appearance layer, redress v2: display-only avatars, gripper and platforms, physics unchanged):

* ``fig2-t19b/frames.json`` -> ``frames.json``, the critical frame of each site task (``"n": 2`` in
  ``frames.json``) -> ``<file>`` and ``fig2-t19b/provenance.json`` -> ``provenance-fig2-t19b.json``.
  ``fig2-t19b/SHA256SUMS`` must have the pinned sha256 and every line of it must verify (it lists every
  file copied from ``fig2-t19b``); each frame's sha256 must equal its ``frames.json`` entry;
  ``provenance.json``'s ``site_head`` and ``redress_manifest_sha256`` must be those of ``T19B_REF``.
* ``summary-raw-t19b.json`` (generated): the entries of ``raw-t19b/<task>/launch-<L>/summary.json``,
  unchanged and ordered by task id, for ``L`` the task's ``used_launch`` in ``provenance.json`` (s8 used
  its second launch, the first failed in PlayMode: PM R42), whose path must be the provenance's
  ``summary_json``; its MANIFEST entry lists each source file with its sha256 (``sources``). Each
  source holds exactly one entry, of that task, that passed; each frame's ``evidence`` is
  ``raw-t19b/<task>/launch-<L>/<task>-s<seed>``, the entry's evidence, and the ``stop_gap_m`` of
  ``frames.json`` is the entry's ``stop_gap_m`` to 2 dp.

Launches (Task 17's reference run ``raw-t17b``, outside the 27 site cells; a different build from
``raw-t19b``), byte copies and one generated file:

* ``raw-t17b/summary.json`` -> ``summary-raw-t17b.json`` and ``raw-t17b-repeat/summary.json`` ->
  ``summary-raw-t17b-repeat.json`` (a second launch of its ``i27-s5-w1`` seed-11 cell). The repeat holds
  exactly that one cell, with the same task, seed and outcome as its ``raw-t17b`` entry.
* ``launches.json`` (generated): per launch of that cell, its summary entry and its
  ``build_receipt.json`` spec, goal and scene sha256; the two launches must share the spec and goal
  (the same build input launched twice). The scene file's sha256 is recorded but not required equal:
  each launch writes the Unity scene again, and the two files differ.

Pipe panel (pilot-v1): the deterministic rule of ``select_pipe_bundle`` over the V-judged final-replay
bundles (V verdicts from the offline extract of table ``visual_gate_reports``, as for the human
study; frames under ``/data/scenelab-evidence/pilot-v1/raw``):

1. only bundles of accepted runs (``runs.csv``, checked against ``data/pilot_v1/slots.csv``) that V
   passed;
2. none within the human study's near-duplicate distance (``study.build_items.DEDUPE_THRESHOLD`` MAD
   of the greyscale 3x3 grid) of the unmodified reference scene ``cal-05``: those are the planner's
   fall-backs to the reference pipe, not generated scenes;
3. of the rest, the bundle farthest (largest MAD) from ``cal-05``; ties by run id, then replay seed;
4. its ``chase`` frame at ``t = 10 s`` (a "robot expected" frame), which must show the robot inside
   the pipe: its ``frames.json`` robot z strictly between 0 and the run's pipe length, and at least
   ``MIN_ROBOT_PIXELS`` robot pixels (mask label ``ROBOT_LABEL``).

It writes ``pipe-chase_t10.png`` and ``pipe-frames.json`` (byte copies of the frame and its bundle's
``frames.json``) and ``pipe.json`` (the selection: run, condition, prompt, seeds, job, verdict,
distance, pool counts, the rule and the dump it read). A chosen frame that fails step 4 stops the
export (no fall-through to the next bundle). The pipe inputs include an extract of the dump
(``--vgr-sql``); ``--part site`` exports the site panels and launches alone and leaves the pipe files and
their MANIFEST entries as they are.

Every check runs before anything is written; every file is registered in ``data/MANIFEST.json`` (for
the generated ``summary-raw-t19b.json``, ``launches.json`` and ``pipe.json`` its ``original_path``
lists the inputs). Not part of ``make_all``.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from analysis.export_pilot_design import PILOT_REF, REPO_SLUG
from analysis.export_site_runs import SITE_RUN_REF
from analysis.manifest import add_entry, sha256_file
from analysis.site_reference import FIGURE_RUN, LAUNCH_RUN, PANEL_N

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
OUT_DIR: Final = "data/figures/fig2"
SITE_REF_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/site-ref")
FRAMES_DIR: Final = "fig2-t19b"
SUMS_FILE: Final = "SHA256SUMS"
SUMS_SHA256: Final = "7383143f5dea39dac2bed7483d645738cdd7f08a36abc86b502279beded11c21"  # PM-verified
PROVENANCE_FILE: Final = "provenance.json"
REPEAT_RUN: Final = "raw-t17b-repeat"
# The raw-t17b runs record no code commit; they are Task 17's reference runs, closed by this commit.
SITE_REF_COMMIT: Final = SITE_RUN_REF
# raw-t19b has no commit in this repo (R-A35 precedent, R-A39): the local redress-site head of the site
# runner and the redress delivery's manifest, both checked against fig2-t19b/provenance.json.
T19B_SITE_HEAD: Final = "89a2ff5e409c241039e6357b89f82ee872e64a6a"
T19B_REDRESS_MANIFEST_SHA256: Final = "3d5c96a14101bc2b63d55c8c32d88c85464bee86aaf804dd63d7a4917f8e6188"
T19B_REF: Final = (
    f"site {T19B_SITE_HEAD} (isarc27/redress-site, local, not pushed) + redress v2 "
    f"(manifest sha256 {T19B_REDRESS_MANIFEST_SHA256})"
)

PIPE_CAMERA: Final = "chase"
PIPE_TIME_S: Final = 10
ROBOT_LABEL: Final = 5  # MaskLabel.ROBOT of the pilot-v1 evidence contract
MIN_ROBOT_PIXELS: Final = 1000
PIPE_FRAME: Final = f"{PIPE_CAMERA}_t{PIPE_TIME_S}"
PIPE_RULE: Final = (
    "V-passed final-replay bundles of accepted pilot-v1 runs; drop those within the human study's "
    "near-duplicate MAD of cal-05; take the largest MAD to cal-05 (ties: run id, replay seed); its "
    f"{PIPE_CAMERA} frame at t = {PIPE_TIME_S} s, robot inside the pipe and at least "
    f"{MIN_ROBOT_PIXELS} robot mask pixels"
)


# an output file: its bytes, its MANIFEST original_path and, optionally, extra MANIFEST fields
FileOut = tuple[bytes, str] | tuple[bytes, str, dict]


class ExportError(ValueError):
    """The cold store or the pilot evidence does not hold what Figure 2 needs."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError:
        raise ExportError(f"cannot read {path}") from None


def _json(data: bytes, what: str) -> object:
    try:
        return json.loads(data)
    except ValueError as error:
        raise ExportError(f"{what}: not JSON ({error})") from None


def _dump(doc: object) -> bytes:
    return (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode("utf-8")


# ---------- site panels and launches ----------


def _entry(summary: Sequence[Mapping], task_id: str, what: str) -> Mapping:
    mine = [e for e in summary if e.get("task_id") == task_id]
    if len(mine) != 1:
        raise ExportError(f"{what}: {len(mine)} entries for {task_id}, expected 1")
    return mine[0]


def check_site_frames(
    frames: Mapping,
    summaries: Mapping[str, Sequence[Mapping]],
    run_dirs: Mapping[str, Path],
    capabilities: Mapping[str, int],
) -> list[Mapping]:
    """The critical frames (``n == PANEL_N``), one per site capability (``capabilities``: task id ->
    capability of ``data/site/design.json``), each frame checked against its task's summary
    (``summaries``: task id -> summary entries) and evidence directory (``run_dirs``: task id -> the
    directory its evidence lies in)."""
    panels = [f for f in frames["frames"] if f["n"] == PANEL_N]
    tasks = [f["task_id"] for f in panels]
    shown = sorted(capabilities.get(t, -1) for t in tasks)
    if shown != sorted(set(capabilities.values())):
        raise ExportError(f"frames.json: expected one n = {PANEL_N} frame per site capability, got {tasks}")
    for frame in frames["frames"]:
        where = f"frames.json {frame['file']}"
        task = frame["task_id"]
        if task not in summaries or task not in run_dirs:
            raise ExportError(f"{where}: no {FIGURE_RUN} summary for {task}")
        run_dir = run_dirs[task]
        entry = _entry(summaries[task], task, f"{run_dir}/summary.json")
        if Path(frame["evidence"]) != run_dir / f"{task}-s{entry['seed']}" or Path(entry["evidence"]) != Path(
            frame["evidence"]
        ):
            raise ExportError(f"{where}: evidence {frame['evidence']} is not the summary's in {run_dir}")
        if "stop_gap_m" in frame and frame["stop_gap_m"] != round(entry["stop_gap_m"], 2):
            raise ExportError(
                f"{where}: stop_gap_m {frame['stop_gap_m']} is not the summary's "
                f"{entry['stop_gap_m']} at 2 dp"
            )
    return panels


def check_sums(frames_dir: Path, needed: Sequence[str]) -> None:
    """``SHA256SUMS`` has the pinned sha256, every line of it verifies, and it lists ``needed``."""
    raw = _read(frames_dir / SUMS_FILE)
    if _sha256(raw) != SUMS_SHA256:
        raise ExportError(f"{frames_dir / SUMS_FILE}: sha256 is not the pinned {SUMS_SHA256}")
    listed = set()
    for line in raw.decode("utf-8").splitlines():
        digest, sep, name = line.partition("  ")
        if not sep or not name or "/" in name:
            raise ExportError(f"{SUMS_FILE}: bad line {line!r}")
        if _sha256(_read(frames_dir / name)) != digest:
            raise ExportError(f"{SUMS_FILE}: {name} does not verify")
        listed.add(name)
    missing = sorted(set(needed) - listed)
    if missing:
        raise ExportError(f"{SUMS_FILE}: does not list {missing}")


def check_provenance(provenance: Mapping, site_ref: Path, tasks: Sequence[str]) -> dict[str, Path]:
    """The provenance is of ``T19B_REF`` and covers exactly ``tasks``; task id -> the used launch's
    directory in ``FIGURE_RUN``, whose ``summary.json`` must be the provenance's ``summary_json``."""
    for key, value in (("site_head", T19B_SITE_HEAD), ("redress_manifest_sha256", T19B_REDRESS_MANIFEST_SHA256)):
        if provenance.get(key) != value:
            raise ExportError(f"{PROVENANCE_FILE}: {key} {provenance.get(key)!r} is not {value}")
    if sorted(provenance["tasks"]) != sorted(tasks):
        raise ExportError(f"{PROVENANCE_FILE}: tasks {sorted(provenance['tasks'])} are not the frames' {sorted(tasks)}")
    dirs = {}
    for task in sorted(tasks):
        mine = provenance["tasks"][task]
        used = mine["used_launch"]
        if isinstance(used, bool) or not isinstance(used, int) or used < 1:
            raise ExportError(f"{PROVENANCE_FILE} {task}: used_launch {used!r} is not a launch number")
        dirs[task] = site_ref / FIGURE_RUN / task / f"launch-{used}"
        if Path(mine["summary_json"]) != dirs[task] / "summary.json":
            raise ExportError(
                f"{PROVENANCE_FILE} {task}: summary_json {mine['summary_json']} is not launch {used}'s "
                f"{dirs[task] / 'summary.json'}"
            )
    return dirs


def check_figure_summary(summary: Sequence[Mapping], task_id: str, what: str) -> Mapping:
    """The used launch's summary: exactly one entry, of ``task_id``, that passed."""
    if len(summary) != 1:
        raise ExportError(f"{what}: {len(summary)} entries, expected 1")
    (entry,) = summary
    if entry.get("task_id") != task_id:
        raise ExportError(f"{what}: task_id {entry.get('task_id')!r} is not {task_id}")
    if entry.get("pass") is not True:
        raise ExportError(f"{what}: {task_id} did not pass")
    return entry


def check_launches(summary: Sequence[Mapping], repeat: Sequence[Mapping]) -> Mapping:
    """The one cell of the repeat; the launch run has the same cell with the same outcome."""
    if len(repeat) != 1:
        raise ExportError(f"{REPEAT_RUN}/summary.json: {len(repeat)} entries, expected 1")
    (second,) = repeat
    first = _entry(summary, second["task_id"], f"{LAUNCH_RUN}/summary.json")
    for field in ("seed", "outcome", "pass"):
        if first[field] != second[field]:
            raise ExportError(
                f"launches of {second['task_id']}: {field} {first[field]!r} != {second[field]!r}"
            )
    return first


def _launch(entry: Mapping, receipt: Mapping, summary_file: str) -> dict:
    return {
        "summary": summary_file,
        "evidence": entry["evidence"],
        "task_id": entry["task_id"],
        "seed": entry["seed"],
        "outcome": entry["outcome"],
        "stop_gap_m": entry["stop_gap_m"],
        "build_receipt": {k: receipt[k] for k in ("spec_sha256", "goal_sha256", "scene_sha256")},
    }


def _evidence(run_dir: Path, entry: Mapping) -> Path:
    path = run_dir / f"{entry['task_id']}-s{entry['seed']}"
    if Path(entry["evidence"]) != path:
        raise ExportError(f"summary entry {entry['task_id']}: evidence {entry['evidence']} is not {path}")
    return path


def _collect_figure(site_ref: Path, capabilities: Mapping[str, int]) -> dict[str, FileOut]:
    """The Figure 2 site panels of ``FIGURE_RUN`` (``fig2-t19b`` and the used launches' summaries)."""
    frames_dir = site_ref / FRAMES_DIR
    frames_raw = _read(frames_dir / "frames.json")
    frames = _json(frames_raw, f"{FRAMES_DIR}/frames.json")
    panels = [f for f in frames["frames"] if f["n"] == PANEL_N]
    check_sums(frames_dir, ["frames.json", PROVENANCE_FILE, *(f["file"] for f in panels)])
    provenance_raw = _read(frames_dir / PROVENANCE_FILE)
    provenance = _json(provenance_raw, f"{FRAMES_DIR}/{PROVENANCE_FILE}")
    run_dirs = check_provenance(provenance, site_ref, sorted({f["task_id"] for f in frames["frames"]}))
    summaries, sources = {}, []
    for task, run_dir in sorted(run_dirs.items()):
        path = run_dir / "summary.json"
        raw = _read(path)
        summaries[task] = _json(raw, str(path))
        check_figure_summary(summaries[task], task, str(path))
        sources.append({"path": str(path), "sha256": _sha256(raw)})
    check_site_frames(frames, summaries, run_dirs, capabilities)
    out: dict[str, FileOut] = {
        f"summary-{FIGURE_RUN}.json": (
            _dump([summaries[task][0] for task in sorted(summaries)]),
            " and ".join(s["path"] for s in sources),
            {"sources": sources},
        ),
        "frames.json": (frames_raw, str(frames_dir / "frames.json")),
        f"provenance-{FRAMES_DIR}.json": (provenance_raw, str(frames_dir / PROVENANCE_FILE)),
    }
    for frame in panels:
        data = _read(frames_dir / frame["file"])
        if _sha256(data) != frame["sha256"]:
            raise ExportError(f"{frame['file']}: sha256 differs from frames.json")
        out[frame["file"]] = (data, str(frames_dir / frame["file"]))
    return out


def _collect_launches(site_ref: Path) -> dict[str, tuple[bytes, str]]:
    """Two launches of one build: ``LAUNCH_RUN`` and its repeat, with ``launches.json``."""
    run_dir, repeat_dir = site_ref / LAUNCH_RUN, site_ref / REPEAT_RUN
    summary_raw = _read(run_dir / "summary.json")
    repeat_raw = _read(repeat_dir / "summary.json")
    summary = _json(summary_raw, f"{LAUNCH_RUN}/summary.json")
    repeat = _json(repeat_raw, f"{REPEAT_RUN}/summary.json")
    out = {
        f"summary-{LAUNCH_RUN}.json": (summary_raw, str(run_dir / "summary.json")),
        f"summary-{REPEAT_RUN}.json": (repeat_raw, str(repeat_dir / "summary.json")),
    }
    first = check_launches(summary, repeat)
    (second,) = repeat
    receipts = [
        _json(_read(_evidence(d, e) / "build_receipt.json"), f"{e['evidence']}/build_receipt.json")
        for d, e in ((run_dir, first), (repeat_dir, second))
    ]
    for key in ("spec_sha256", "goal_sha256"):
        if receipts[0][key] != receipts[1][key]:
            raise ExportError(f"launches of {first['task_id']}: build_receipt {key} differs")
    launches = {
        "launches": [
            _launch(first, receipts[0], f"summary-{LAUNCH_RUN}.json"),
            _launch(second, receipts[1], f"summary-{REPEAT_RUN}.json"),
        ],
        "same": "spec_sha256 and goal_sha256 of build_receipt.json",
    }
    out["launches.json"] = (_dump(launches), f"{run_dir} and {repeat_dir} (build_receipt.json, summary.json)")
    return out


# ---------- pipe panel ----------


@dataclass(frozen=True)
class PipeCandidate:
    run_id: str
    replay: int
    mad: float  # to the reference scene


def select_pipe_bundle(candidates: Sequence[PipeCandidate], threshold: float) -> tuple[PipeCandidate, int]:
    """(the chosen bundle, how many were dropped as the reference cluster): largest MAD among those at
    least ``threshold`` from the reference; ties by run id, then replay seed."""
    generated = [c for c in candidates if c.mad >= threshold]
    if not generated:
        raise ExportError(f"no accepted, V-passed bundle is {threshold} MAD or more from the reference")
    best = min(generated, key=lambda c: (-c.mad, c.run_id, c.replay))
    return best, len(candidates) - len(generated)


def check_pipe_frame(frames_doc: Mapping, mask_counts: Mapping[int, int], pipe_length_m: float) -> dict:
    """The chosen frame shows the robot inside the pipe: robot z in (0, pipe length) and at least
    ``MIN_ROBOT_PIXELS`` robot pixels."""
    mine = [
        f
        for f in frames_doc["frames"]
        if f["camera_id"] == PIPE_CAMERA and f["sim_time_s"] == float(PIPE_TIME_S)
    ]
    if len(mine) != 1:
        raise ExportError(f"frames.json: {len(mine)} {PIPE_FRAME} frames, expected 1")
    z = mine[0]["robot_pose"]["z"]
    pixels = mask_counts.get(ROBOT_LABEL, 0)
    if not 0 < z < pipe_length_m:
        raise ExportError(f"{PIPE_FRAME}: robot z {z} is not inside the {pipe_length_m} m pipe")
    if pixels < MIN_ROBOT_PIXELS:
        raise ExportError(f"{PIPE_FRAME}: {pixels} robot pixels, fewer than {MIN_ROBOT_PIXELS}")
    return {"robot_z_m": z, "robot_pixels": pixels}


def _collect_pipe(raw: Path, calibration: Path, vgr_sql: Path, dump: Path, slots_csv: Path) -> dict:
    from PIL import Image

    from study.build_items import (
        DEDUPE_REFERENCE,
        DEDUPE_THRESHOLD,
        DUMP_SHA256,
        _calibration_frames,  # Lane D's calibration-bundle layout, reused read-only
        load_bundles,
        read_copy_table,
    )
    from study.composite import compose_grid, grey_thumbnail, mean_abs_diff
    from study.sample import Bundle

    if sha256_file(dump) != DUMP_SHA256:
        raise ExportError(f"{dump}: sha256 is not the pinned {DUMP_SHA256}")
    with open(raw / "runs.csv", newline="") as f:
        runs = list(csv.DictReader(f))
    with open(slots_csv, newline="") as f:
        slots = {r["run_id"]: r for r in csv.DictReader(f)}
    for run in runs:
        slot = slots.get(run["run_id"])
        if slot is None or slot["accepted"] != run["accepted"]:
            raise ExportError(f"run {run['run_id']}: runs.csv and data/pilot_v1/slots.csv disagree")
    rows = read_copy_table(vgr_sql.read_text(encoding="utf-8"))
    jobs = {(r["run_id"], int(r["seed"])): r["job_id"] for r in rows}
    bundles = load_bundles(rows, runs, raw)
    pool = [b for b in bundles if slots[b.run_id]["accepted"] == "True" and b.verdict == "pass"]
    reference_frames = _calibration_frames(DEDUPE_REFERENCE, calibration)
    reference = grey_thumbnail(compose_grid(Bundle(DEDUPE_REFERENCE, "", "", 0, 0, "pass", reference_frames)))
    candidates = [
        PipeCandidate(b.run_id, b.replay, mean_abs_diff(grey_thumbnail(compose_grid(b)), reference)) for b in pool
    ]
    chosen, dropped = select_pipe_bundle(candidates, DEDUPE_THRESHOLD)
    bundle = next(b for b in pool if (b.run_id, b.replay) == (chosen.run_id, chosen.replay))
    frame = bundle.frames[(PIPE_CAMERA, PIPE_TIME_S)]
    frames_json = frame.parent / "frames.json"
    frames_raw = _read(frames_json)
    with Image.open(frame.parent / f"{PIPE_FRAME}_mask.png") as mask:
        counts = {label: n for n, label in mask.getcolors(mask.width * mask.height)}
    slot = slots[bundle.run_id]
    seen = check_pipe_frame(_json(frames_raw, str(frames_json)), counts, float(slot["winner_pipe_length_m"]))
    selection = {
        "run_id": bundle.run_id,
        "condition": bundle.condition,
        "case_id": bundle.case_id,
        "seed": bundle.seed,
        "replay_seed": bundle.replay,
        "job_id": jobs[(bundle.run_id, bundle.replay)],
        "v_verdict": bundle.verdict,
        "frame": PIPE_FRAME,
        "mad_to_reference": round(chosen.mad, 6),
        **seen,
        "pool": {"bundles": len(pool), "dropped_as_reference": dropped},
        "rule": PIPE_RULE,
        "reference": DEDUPE_REFERENCE,
        "mad_threshold": DEDUPE_THRESHOLD,
        "verdicts_from": {"dump": str(dump), "sha256": DUMP_SHA256, "table": "visual_gate_reports"},
    }
    return {
        "pipe-chase_t10.png": (_read(frame), str(frame)),
        "pipe-frames.json": (frames_raw, str(frames_json)),
        "pipe.json": (_dump(selection), f"{raw}/runs.csv, visual_gate_reports of {dump}, {calibration}"),
    }


def main(argv: list[str] | None = None) -> int:
    from study.build_items import CALIBRATION, DUMP, RAW

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--site-ref", type=Path, default=SITE_REF_DEFAULT)
    parser.add_argument("--raw", type=Path, default=RAW)
    parser.add_argument("--calibration", type=Path, default=CALIBRATION)
    parser.add_argument("--dump", type=Path, default=DUMP)
    parser.add_argument(
        "--vgr-sql", type=Path, help="pg_restore -a -t visual_gate_reports of --dump (required for --part all)"
    )
    parser.add_argument(
        "--part",
        choices=("all", "site"),
        default="all",
        help="site: the site panels and launches only; the pipe files and their MANIFEST entries stay as they are",
    )
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    if args.part == "all" and args.vgr_sql is None:
        parser.error("--vgr-sql is required for --part all")
    try:
        design = json.loads((args.root / "data/site/design.json").read_text(encoding="utf-8"))
        capabilities = {t["task_id"]: t["capability"] for t in design["tasks"]}
        parts = [
            (_collect_figure(args.site_ref, capabilities), T19B_REF),
            (_collect_launches(args.site_ref), SITE_REF_COMMIT),
        ]
        if args.part == "all":
            slots = args.root / "data/pilot_v1/slots.csv"
            parts.append((_collect_pipe(args.raw, args.calibration, args.vgr_sql, args.dump, slots), PILOT_REF))
    except (ExportError, KeyError, TypeError, OSError, ValueError) as error:  # PIL errors are these too
        print(f"export_fig2: {error!r}", file=sys.stderr)
        return 1
    out_dir = args.root / OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = args.root / "data/MANIFEST.json"
    for files, ref in parts:
        for name, (data, original, *extra) in files.items():
            (out_dir / name).write_bytes(data)
            extra_fields = extra[0] if extra else None
            add_entry(manifest, out_dir / name, repo=REPO_SLUG, ref=ref, original_path=original, extra=extra_fields)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
