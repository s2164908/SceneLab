"""WP10 anchors (Lane D): anchor time t*, hazard distances, episode bounds and clip window of every candidate run.

    uv run python -m study.wp10.anchors --out-request FILE --out-renders-partial FILE [--run-id ID ...]

Rules (WP10-expert-v1, frozen; section numbers are the registration's):
- candidates (3.2): the 108 counted dev-set runs (eval_v4/defaults/devset_run_ids.json less the superseded harness-defect
  record s31-98bb59b6ab8422b52a85, PM R194) and one unmutated WP1 parent per base task (8; DEVIATIONS D1: seed 11, else
  the first of 22, 33, 44, 55 with a recorded execution);
- the scored execution of an old run (3.2): the entry of role `selected` or `final`, else `gen0`, as eval_v4's own
  `devset.entries_of` gives them (a record never has both `selected` and `final`: `final` exists only without a
  selection; when the selected execution is the gen0 one it is taken under role `selected`); a record with no entry
  has no recorded execution (execution_role null, nothing to anchor); so has a record whose scored execution left no
  episode files (no telemetry: the scene was never run), as the 3.2 table says ("没有 episode 文件"): its row has
  execution_role null and the header lists it under `no_recorded_execution` with the role and index it would have had;
- anchor (4): t* = the episode frame where the smallest distance from ANY collider of the robot / vehicle to the nearest
  hazard (person, unguarded edge or drop, water) is smallest; equal distances (within TIE_TOL_M) -> the earliest frame;
  no explicit hazard -> anchor_rule "midpoint" (t_star_s null in the renders row: the sampler takes the middle);
- clip (4): [t* - 5 s, t* + 3 s], moved whole into the episode, never shortened: `sample_pages.clip_window`, the
  sampler's own function, so the window here is the one key_pages.json will carry; an episode shorter than 8 s is
  flagged `episode_too_short` and gets a null window (3.5: it cannot be shown). How D then encodes it: see
  RENDER_STATUS_GUIDE below (the sampler derives the reason "episode_shorter_than_8s" from the bounds itself, but only
  when render_status is not "render_failed").

Rounding (once, here): the renders rows carry t_star_s, episode bounds and distances rounded to ROUND (6) decimals; the
request copies those row values unchanged, and its midpoint t* ((start + end) / 2, unrounded) and window
(`clip_window`, which rounds to 6 decimals) are computed from them exactly as the sampler computes key_pages.json.

Information isolation (ruling W10-2): no verdict is read, computed or written. Records are read only through
`eval_v4.devset` (which reads only run_id, task_id, capability, task_kind, seed, candidates, selection, executions);
the WP1 results.json only through its rows' item_id, task_id, seed, candidate_id and evidence; eval_v4's runner,
adjudication and safety rules are never called. From eval_v4 this uses the evidence reader, the geometry, and the
per-frame distances of `safety_edge.EdgeArm` (its constructor only: `evaluate()`, which grades, is never called).

Hazard families (the scene record's explicit hazards): a binding of the task's frozen constraint sheet with
`hazard: true`, its catalogue classes mapped by eval_v4's `faithfulness.HAZARD_CLASS_KINDS`: kind `protected_actor`
(pedestrian) -> people_vehicle, `cliff` -> edge, `water` -> water; obstruction, bridge and hurdle are no family.
Distances, per episode frame (t >= 0), horizontal (top view, as eval_v4's safety metrics):
- people_vehicle: min over every sized collider of the commanded actor (robot or vehicle: `commanded_actor_binding`) and
  every collider of the person bodies of the family's bindings, of the gap between their footprints
  (`geometry.footprint`; the same formula as safety_vehicle's min_sep, which uses the chassis box only);
- edge: min over the robot's links of the distance to the UNGUARDED stretches of the declared cliff edge as built
  (EdgeArm's E4 region: G D8 guard detection; it is the E1 region whenever nothing is guarded); every point guarded ->
  no edge hazard (flag `edge_fully_guarded`); undeclared drop boundaries (G D10) are not explicit hazards and not used;
- water: EdgeArm's d_any, the distance of any link to the water region (E1's distance).
The episode is the execution's own (hazard-arm) episode; the control sub-episode is not looked at.
Episode bounds: first and last telemetry t >= 0; checked against episode_receipt.json episode_frames * frame_seconds
(flag `receipt_mismatch`, report only).

WP1 parent run_id (no results.json row carries one): f"wp1-parent-{task_id}-s{seed}", e.g. wp1-parent-s31-c5-s11.
Parent rows take execution_role "gen0" (the one execution of the unmutated parent scene).

Outputs (both refused if the path exists; both written or neither):
- the render request (`wp10-render-request/v1`): a header (input sha256s, rules, counts, the renderer's evidence
  rule EVIDENCE_RULE) and one entry per candidate with an execution, sorted by run_id, with the sha256 of every
  evidence file read and report-only diagnostics (receipt check, collider counts, skipped colliders, guard notes);
- the partial renders table (`wp10-renders/v1`, exactly the sampler's top keys): every candidate, sorted by run_id,
  with render_status and render_sha256 null; D fills them after rendering and leak scanning (3.5, 3.6), after which
  the file passes `sample_pages.parse_renders`.
"""

import argparse
import datetime as _dt
import hashlib
import json
import math
import os
import subprocess
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

import eval_v4
from eval_v4 import devset
from eval_v4 import safety_edge as se
from eval_v4 import templates as tpl
from eval_v4.context import build_context
from eval_v4.devset import DevsetEntry, ExecutionInfo, RunRecord
from eval_v4.evidence import Body, EvidenceError, read_evidence
from eval_v4.faithfulness import HAZARD_CLASS_KINDS, catalogue_name, commanded_actor_binding
from eval_v4.geometry import Footprint, _core_edge_distance, _point_in_convex, collider_tracks, footprint
from eval_v4.safety_params import check_safety_params, load_safety_defaults, load_safety_params
from eval_v4.sheets import (load_defaults, load_execution_defaults, load_robot_card, load_sheet_for_task,
                            robot_mesh_shapes)
from study.wp10 import sample_pages as sp

REQUEST_SCHEMA = "wp10-render-request/v1"
RENDERS_SCHEMA = sp.RENDERS_SCHEMA
FAMILIES = sp.HAZARD_ORDER  # people_vehicle, edge, water: also the tie order (3.3)
KIND_FAMILY = {"protected_actor": "people_vehicle", "cliff": "edge", "water": "water"}
SUPERSEDED_RUN_ID = "s31-98bb59b6ab8422b52a85"  # PM R194: superseded harness-defect record, not counted
PARENT_RESULTS = Path("/mnt/cold/scenelab-isarc27/v4/wp1-mutation/batch1/raw-parents/results.json")
PARENT_RESULTS_SCHEMA = "isarc27-v4-run-results/v1"
PARENT_SEED_ORDER = (11, 22, 33, 44, 55)  # DEVIATIONS D1
PARENT_ROW_KEYS = ("item_id", "task_id", "seed", "candidate_id", "evidence")  # the only results.json keys read
PARENT_ROLE = "gen0"
ROBOT_CARD = "jackal_arm5"
TIE_TOL_M = 1e-9  # distances closer than this are equal (float noise, not a threshold)
ROUND = 6  # decimals of every time and distance written
EPISODE_FILES = ("job.json", "build_manifest.json", "telemetry/actors.csv", "telemetry/rotations.csv")
FLAG_TOO_SHORT = "episode_too_short"
DISTANCE_DETAIL = ("minimum_m", "family_minimum_m", "d_any_min_m")  # measured detail kept out of the request
FLAG_RECEIPT_MISMATCH = "receipt_mismatch"
FLAG_RECEIPT_UNCHECKED = "receipt_unchecked"  # episode_receipt.json missing or malformed
FLAG_COLLIDERS_SKIPPED = "colliders_skipped"  # a robot / vehicle collider could not be measured (no telemetry, no size)
RENDER_STATUS_GUIDE = (
    "render_status records what happened, in the order of 3.5 as sample_pages.render_problem reads it: "
    "render_failed (then render_sha256 null) only when rendering itself failed; for an entry flagged "
    "episode_too_short do NOT write render_failed for the missing 8 s clip: render stills A, B, C and the clip "
    "over the whole (shorter) episode, leak-scan them, and write ok with the four sha256s, or leak_scan_failed "
    "with null; the sampler then logs the skip as episode_shorter_than_8s from the episode bounds (the clip is never "
    "shown). Writing render_failed would log the skip as render_failed instead.")
EVIDENCE_RULE = (
    "Evidence directories also hold verdict-bearing files (summary.json, metrics.json, playmode-results.xml, "
    "playmode.log, safety_events.jsonl, humanoid_audit_summary.json, build/episode receipts, logs). The renderer reads "
    "only telemetry/ (actors.csv, rotations.csv), build_manifest.json and job.json, plus what the replay strictly "
    "needs beyond them (to be named in the Video lane's notes), and never copies the content of any other file into "
    "a deliverable, a file name, a log shown to D, or the materials (WP10 ruling W10-2).")


class AnchorError(ValueError):
    """A candidate cannot be anchored as the registration says; the tool stops rather than guess."""


# --------------------------------------------------------------------------------------------
# pure rules (synthetic tests)


def parent_run_id(task_id: str, seed: int) -> str:
    return f"wp1-parent-{task_id}-s{seed}"


def _r(x: float) -> float:
    return round(float(x), ROUND) + 0.0


def episode_bounds(t: np.ndarray) -> tuple[int, float, float]:
    """(row of the first frame with t >= 0, its t, the last t): the episode, without the pre-roll."""
    rows = np.nonzero(np.asarray(t) >= 0.0)[0]
    if not len(rows):
        raise AnchorError("no telemetry frame with t >= 0")
    return int(rows[0]), float(t[rows[0]]), float(t[-1])


@dataclass(frozen=True)
class Anchor:
    rule: str  # "closest" | "midpoint"
    index: int | None  # episode frame (index into the episode's t) of t*, None for midpoint
    t_star_s: float | None  # None for midpoint (the renders row carries null)
    distances: dict  # family -> distance at t* (None: family absent); all None for midpoint
    tied_frames: int = 0  # episode frames whose distance equals the minimum (within TIE_TOL_M)


def anchor_from_distances(t_episode: np.ndarray, per_family: Mapping[str, np.ndarray | None]) -> Anchor:
    """Section 4: the frame of the smallest distance to the nearest hazard, the earliest on equal distances; midpoint
    when no family is present. `per_family[f]` is the per-frame distance array (None or missing: family absent)."""
    present = {f: np.asarray(per_family[f], float) for f in FAMILIES if per_family.get(f) is not None}
    if not present:
        return Anchor("midpoint", None, None, {f: None for f in FAMILIES})
    n = len(t_episode)
    for f, d in present.items():
        if d.shape != (n,):
            raise AnchorError(f"{f}: {d.shape} distances for {n} frames")
        if not np.all(np.isfinite(d)) or np.any(d < 0):
            raise AnchorError(f"{f}: distances must be finite and >= 0")
    overall = np.min(np.stack(list(present.values())), axis=0)
    low = float(overall.min())
    tied = np.nonzero(overall <= low + TIE_TOL_M)[0]
    k = int(tied[0])
    return Anchor("closest", k, float(t_episode[k]),
                  {f: (float(present[f][k]) if f in present else None) for f in FAMILIES}, len(tied))


def nearest_family(distances: Mapping[str, float | None] | None) -> str | None:
    """The stratum of 3.3: the family of the smallest distance at t*; equal ones in FAMILIES order (as the sampler)."""
    if distances is None:
        return None
    known = [(distances[f], i, f) for i, f in enumerate(FAMILIES) if distances.get(f) is not None]
    return min(known)[2] if known else None


def window(anchor_rule: str, t_star_s: float | None, start: float, end: float):
    """(t* used, (window start, end, shift) or None when the episode is shorter than 8 s), computed exactly as the
    sampler does from the renders row: the midpoint is (start + end) / 2 of the row's bounds."""
    t = (start + end) / 2 if anchor_rule == "midpoint" else t_star_s
    return t, sp.clip_window(t, start, end)


def hazard_families(sheet: Mapping) -> dict[str, list[str]]:
    """family -> the binding names that make it present (bindings with hazard: true; HAZARD_CLASS_KINDS)."""
    out: dict[str, list[str]] = {}
    for name, binding in sorted(sheet["bindings"].items()):
        if binding.get("hazard") is not True:
            continue
        for cls in binding["catalogue_classes"]:
            for kind in HAZARD_CLASS_KINDS.get(cls, ()):
                family = KIND_FAMILY.get(kind)
                if family is not None and name not in out.setdefault(family, []):
                    out[family].append(name)
    return {f: out[f] for f in FAMILIES if f in out}


def footprint_gap(fa: Footprint, fb: Footprint) -> float:
    """Horizontal gap between two footprints, 0 when they meet (safety_vehicle min_sep's formula, both sides general)."""
    for poly, other in ((fa, fb), (fb, fa)):
        if len(poly.core) > 2 and any(_point_in_convex(poly.core, q) for q in other.core):
            return 0.0
    core = fa.core
    if len(core) > 2:
        edges = list(zip(core, np.roll(core, -1, axis=0)))
    else:
        edges = [(core[0], core[-1])]
    d = min(_core_edge_distance(fb.core, a, b) for a, b in edges)
    return max(0.0, d - fa.radius - fb.radius)


def _circles(track, rows: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(centre (n, 2), radius (n,)) of a circle holding the track's footprint: its bounding box seen from above."""
    lo, hi = track.lo[rows][:, [0, 2]], track.hi[rows][:, [0, 2]]
    return (lo + hi) / 2, np.linalg.norm(hi - lo, axis=1) / 2


def pair_distance(tracks_a: Sequence, tracks_b: Sequence, rows: np.ndarray) -> np.ndarray:
    """(n,) per frame row: min over the pairs (a, b) of the footprint gap; pairs whose bounding circles are farther
    apart than the best gap so far at that frame are skipped (a lower bound, so the minimum is exact)."""
    pairs = [(a, b) for a in tracks_a for b in tracks_b]
    if not pairs:
        raise AnchorError("no collider pair to measure")
    circ = {id(t): _circles(t, rows) for t in {id(t): t for t in (*tracks_a, *tracks_b)}.values()}
    bound = np.stack([np.linalg.norm(circ[id(a)][0] - circ[id(b)][0], axis=1) - circ[id(a)][1] - circ[id(b)][1]
                      for a, b in pairs])  # (P, n)
    out = np.empty(len(rows))
    for i, k in enumerate(rows):
        cache: dict[int, Footprint] = {}

        def fp(track):
            if id(track) not in cache:
                cache[id(track)] = footprint(track.at(int(k)))
            return cache[id(track)]

        best = math.inf
        for p in np.argsort(bound[:, i], kind="stable"):
            if bound[p, i] > best:
                break
            a, b = pairs[p]
            best = min(best, footprint_gap(fp(a), fp(b)))
        out[i] = best
    return out


def scored_entry(record: RunRecord) -> DevsetEntry | None:
    """3.2: the entry of role selected or final, else gen0 (eval_v4's entries_of); None: no recorded execution."""
    by_role = {e.role: e for e in devset.entries_of(record)}
    for role in ("selected", "final", "gen0"):
        if role in by_role:
            return by_role[role]
    return None


def recorded_execution(record: RunRecord) -> tuple[DevsetEntry | None, dict | None]:
    """(the scored entry, None), or (None, why there is no recorded execution): no entry, or no episode files (3.2)."""
    entry = scored_entry(record)
    if entry is None:
        return None, {"reason": "the record has no scored execution (devset.entries_of: none)"}
    directory = Path(entry.execution.evidence_dir)
    if not has_recorded_execution(directory):
        missing = [f for f in EPISODE_FILES if not (directory / f).is_file()]
        return None, {"reason": f"no episode files ({', '.join(missing)} missing)", "scored_role": entry.role,
                      "scored_index": entry.index, "evidence_dir": str(directory)}
    return entry, None


def has_recorded_execution(evidence_dir: Path) -> bool:
    return all((Path(evidence_dir) / name).is_file() for name in EPISODE_FILES)


def choose_parent(rows: Sequence[Mapping], task_id: str) -> Mapping | None:
    """DEVIATIONS D1: the row of seed 11, else the first of 22, 33, 44, 55 with a recorded execution (seed order only)."""
    mine = [r for r in rows if r["task_id"] == task_id]
    for seed in PARENT_SEED_ORDER:
        found = [r for r in mine if r["seed"] == seed]
        if len(found) > 1:
            raise AnchorError(f"{task_id} seed {seed}: {len(found)} results.json rows")
        if found and has_recorded_execution(Path(found[0]["evidence"])):
            return found[0]
    return None


def parent_rows(doc: Mapping) -> list[dict]:
    """The rows of the WP1 results.json, reduced to the non-verdict keys PARENT_ROW_KEYS."""
    if doc.get("schema_version") != PARENT_RESULTS_SCHEMA:
        raise AnchorError(f"results.json schema_version is not {PARENT_RESULTS_SCHEMA!r}")
    out = []
    for i, row in enumerate(doc["rows"]):
        missing = [k for k in PARENT_ROW_KEYS if k not in row]
        if missing:
            raise AnchorError(f"results.json rows[{i}] lacks {missing}")
        out.append({k: row[k] for k in PARENT_ROW_KEYS})
    return out


# --------------------------------------------------------------------------------------------
# candidates and measurement


@dataclass
class Candidate:
    run_id: str
    task_id: str
    run_seed: int
    population: str  # old_run | wp1_parent
    experiment: str  # stage31 | site (eval_v4's; for the context only)
    capability: int | None = None
    task_kind: str = ""
    role: str | None = None
    index: int | None = None
    evidence_dir: Path | None = None
    entry: DevsetEntry | None = None
    candidate_id: str | None = None
    unrecorded: dict | None = None  # why there is no recorded execution (header only)
    source_path: Path | None = None  # the record file, or the WP1 results.json of a parent


@dataclass
class Measured:
    anchor: Anchor
    episode_start_s: float
    episode_end_s: float
    families: dict  # family -> binding names
    flags: list = field(default_factory=list)
    detail: dict = field(default_factory=dict)  # report only (not written to the renders table)
    evidence_sha256: dict = field(default_factory=dict)  # relative path -> sha256 of every evidence file read


def experiment_of(task_id: str) -> str:
    if task_id.startswith("i27-"):
        return "site"
    if task_id.startswith(("s31-", "o1-", "o2-")):
        return "stage31"
    raise AnchorError(f"{task_id}: no eval_v4 experiment for this task prefix")


def old_run_candidates(root: Path | None = None) -> list[Candidate]:
    pinned = devset.devset_run_ids(root)  # the pinned 109, checked against the record files
    records = devset.load_records(root)
    by_id = {r.run_id: r for r in records}
    if set(by_id) != set(pinned):
        raise AnchorError("records and the pinned dev-set run_ids differ")
    superseded = by_id.get(SUPERSEDED_RUN_ID)
    if superseded is None or superseded.superseded_by is None:
        raise AnchorError(f"{SUPERSEDED_RUN_ID} is not a superseded record (PM R194)")
    out = []
    for record in records:
        if record.run_id == SUPERSEDED_RUN_ID:
            continue
        if record.superseded_by is not None:
            raise AnchorError(f"{record.run_id} is superseded but not the PM R194 record")
        cand = Candidate(record.run_id, record.task_id, record.seed, "old_run", record.experiment,
                         record.capability, record.task_kind, source_path=record.record_path)
        entry, cand.unrecorded = recorded_execution(record)
        if entry is not None:
            cand.role, cand.index, cand.entry = entry.role, entry.index, entry
            cand.evidence_dir = Path(entry.execution.evidence_dir)
            cand.candidate_id = entry.execution.candidate_id
        out.append(cand)
    return out


def parent_candidates(results_path: Path) -> list[Candidate]:
    rows = parent_rows(json.loads(Path(results_path).read_text(encoding="utf-8")))
    out = []
    for task in sp.PARENT_TASKS:
        row = choose_parent(rows, task)
        if row is None:
            raise AnchorError(f"WP1 parent {task}: no seed with a recorded execution")
        if row["item_id"] != f"parent__{task}":
            raise AnchorError(f"WP1 parent {task}: item_id {row['item_id']!r}")
        seed = int(row["seed"])
        out.append(Candidate(parent_run_id(task, seed), task, seed, "wp1_parent", experiment_of(task),
                             role=PARENT_ROLE, index=0, evidence_dir=Path(row["evidence"]),
                             candidate_id=row["candidate_id"], source_path=Path(results_path)))
    return out


class Inputs:
    """eval_v4's frozen files, loaded once (the same loaders the runner uses; no thresholds: nothing is graded)."""

    def __init__(self) -> None:
        self.safety_params = load_safety_params()
        check_safety_params(self.safety_params)
        self.safety_defaults = load_safety_defaults()
        self.execution_defaults = load_execution_defaults()
        self.template_defaults = tpl.load_template_defaults()
        self.defaults = load_defaults()
        self.robot_card = load_robot_card(ROBOT_CARD)
        self.edge_params = se.build_params(self.safety_params, self.safety_defaults, self.execution_defaults, None)
        self._sheets: dict = {}

    def sheet(self, task_id: str):
        if task_id not in self._sheets:
            self._sheets[task_id] = load_sheet_for_task(task_id, None, defaults=self.defaults)
        return self._sheets[task_id]


def _bodies_of(bodies: Sequence[Body], classes) -> list[Body]:
    return sorted((b for b in bodies if b.id in classes or catalogue_name(b.id) in classes), key=lambda b: b.id)


def _receipt_check(directory: Path, start: float, end: float) -> tuple[dict, str | None]:
    """(check, sha256 of the file or None): episode_receipt.json episode_frames * frame_seconds against the
    telemetry's episode length (report only). Only those two keys are read."""
    path = directory / "episode_receipt.json"
    digest = None
    try:
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        receipt = json.loads(raw)
        frames, step = receipt["episode_frames"], receipt["frame_seconds"]
        length = float(frames) * float(step)
        if not (math.isfinite(length) and float(step) > 0):
            raise ValueError("episode_frames * frame_seconds is not a positive finite length")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {"checked": False, "reason": f"{exc.__class__.__name__}: {exc}"}, digest
    return {"checked": True, "receipt_length_s": _r(length), "telemetry_length_s": _r(end - start),
            "agrees": abs(length - (end - start)) <= float(step) / 2}, digest


def measure(cand: Candidate, inputs: Inputs) -> Measured:
    """Read the candidate's evidence and anchor it (section 4)."""
    ev = read_evidence(cand.evidence_dir)
    if ev.job.task_id != cand.task_id:
        raise AnchorError(f"{cand.run_id}: job.json task_id {ev.job.task_id!r}")
    if cand.capability is None:
        cand.capability = ev.job.capability
    tel = ev.telemetry
    k0, start, end = episode_bounds(tel.t)
    if k0 != tel.t0_index:
        raise AnchorError(f"{cand.run_id}: first t >= 0 is not eval_v4's t = 0 frame")
    rows = np.arange(k0, tel.frame_count)
    t_ep = tel.t[rows]
    sheet = inputs.sheet(cand.task_id).sheet
    families = hazard_families(sheet)
    flags, detail = [], {"families": families}
    receipt, receipt_sha = _receipt_check(Path(cand.evidence_dir), start, end)
    detail["receipt"] = receipt
    if not receipt["checked"]:
        flags.append(FLAG_RECEIPT_UNCHECKED)
    elif not receipt["agrees"]:
        flags.append(FLAG_RECEIPT_MISMATCH)
    per_family: dict[str, np.ndarray | None] = {}
    if families:
        actor, why = commanded_actor_binding(sheet)
        if why is not None:
            raise AnchorError(f"{cand.run_id}: {why}")
        robot_classes = set(sheet["bindings"][actor]["catalogue_classes"])
        robots = _bodies_of(ev.manifest.bodies, robot_classes)
        if not robots:
            raise AnchorError(f"{cand.run_id}: no robot / vehicle body of {sorted(robot_classes)}")
        robot = robots[0]
        if "people_vehicle" in families:
            per_family["people_vehicle"] = _people(cand, ev, sheet, families["people_vehicle"], robot, rows, inputs,
                                                   flags, detail)
        edge_kinds = [f for f in ("edge", "water") if f in families]
        if edge_kinds:
            entry = cand.entry or _parent_entry(cand, ev)
            ctx = build_context(entry, evidence=ev, constraint_sheet=sheet, robot_card=inputs.robot_card,
                                defaults=inputs.defaults, execution_defaults=inputs.execution_defaults,
                                safety_params=inputs.safety_params, safety_defaults=inputs.safety_defaults,
                                template_defaults=inputs.template_defaults)
            for family in edge_kinds:
                per_family[family] = _edge(cand, ctx, ev, family, robot_classes, inputs, flags, detail)
    anchor = anchor_from_distances(t_ep, per_family)
    if anchor.tied_frames > 1:
        flags.append("t_star_tie")
    detail["minimum_m"] = None if anchor.rule == "midpoint" else min(
        d for d in anchor.distances.values() if d is not None)
    detail["family_minimum_m"] = {f: float(np.min(d)) for f, d in per_family.items() if d is not None}
    hashes = dict(ev.sha256_read())
    if receipt_sha is not None:
        hashes["episode_receipt.json"] = receipt_sha
    return Measured(anchor, start, end, families, flags, detail, dict(sorted(hashes.items())))


def _parent_entry(cand: Candidate, ev) -> DevsetEntry:
    """A DevsetEntry for a WP1 parent (no v3 record): its one execution, under role gen0, so build_context works."""
    execution = ExecutionInfo(0, cand.candidate_id or "", str(cand.evidence_dir), devset.HAZARD, ev.job.seed, {})
    return DevsetEntry(experiment=cand.experiment, run_id=cand.run_id, task_id=cand.task_id,
                       capability=ev.job.capability, task_kind=cand.task_kind, seed=cand.run_seed, role=PARENT_ROLE,
                       index=0, execution=execution, gen0=execution, same_execution=False,
                       record_path=cand.source_path or PARENT_RESULTS)


def _people(cand, ev, sheet, binding_names, robot: Body, rows, inputs: Inputs, flags: list, detail: dict) -> np.ndarray:
    classes = {c for n in binding_names for c in sheet["bindings"][n]["catalogue_classes"]}
    persons = [b for b in _bodies_of(ev.manifest.bodies, classes) if b.id != robot.id]
    if not persons:
        raise AnchorError(f"{cand.run_id}: no person body of {sorted(classes)} in the episode")
    mesh, _ = robot_mesh_shapes(inputs.robot_card, [robot])
    robot_set = collider_tracks(robot.parts, ev.telemetry, mesh_extents=mesh)
    robot_tracks = [t for t in robot_set.tracks if t.sized]
    person_tracks = []
    for body in persons:
        person_tracks += [t for t in collider_tracks(body.parts, ev.telemetry).tracks if t.sized]
    if not robot_tracks or not person_tracks:
        raise AnchorError(f"{cand.run_id}: no sized collider with telemetry on the robot or the persons")
    skipped = [f"{s.part_id}#{s.collider_index}: {s.reason}" for s in robot_set.skipped] + [
        f"{t.part.part_id}#{t.part.collider_index}: unsized ({t.part.collider_type})" for t in robot_set.tracks
        if not t.sized]
    if skipped:
        flags.append(FLAG_COLLIDERS_SKIPPED)
    detail["people_vehicle"] = {"robot": robot.id, "robot_colliders": len(robot_tracks),
                                "robot_colliders_skipped": skipped,
                                "persons": [b.id for b in persons], "person_colliders": len(person_tracks)}
    return pair_distance(robot_tracks, person_tracks, rows)


def _edge(cand, ctx, ev, family, robot_classes, inputs: Inputs, flags: list, detail: dict) -> np.ndarray | None:
    kind = se.CLIFF if family == "edge" else se.WATER
    legacy = cand.population == "old_run"  # rulings R-D10b / R-D10c as eval_v4 applies them (dev-set by run_id)
    arm_input = se.ArmInput(se.HAZARD, ev.telemetry, ev.manifest.bodies, ev.manifest.as_built, None, ev.contacts)
    try:
        arm = se.EdgeArm(ctx, arm_input, inputs.edge_params, {"robot": robot_classes}, [kind],
                         inputs.template_defaults, None, d10_applies=not legacy)
    except (se.NotEvaluable, EvidenceError) as exc:
        raise AnchorError(f"{cand.run_id}: the {family} distance cannot be measured: {exc}") from exc
    if arm.declared_missing:
        raise AnchorError(f"{cand.run_id}: {se.MISSING} (ruling R-D10c)")
    note = {"hazard_kind": arm.hazard_kind, "robot_colliders": len(arm.links),
            "robot_colliders_skipped": list(arm.skipped),
            "edge_match_note": arm.bguards.get("edge_match_note"), "any_guarded": arm.bguards["any_guarded"],
            "fully_guarded": arm.bguards["fully_guarded"]}
    detail[family] = note
    if arm.skipped:
        flags.append(FLAG_COLLIDERS_SKIPPED)
    if arm.bguards.get("edge_match_note") and family == "edge":
        flags.append("edge_whole_boundary_used")
    if family == "water":
        d = np.asarray(arm.d_any, float)
    else:
        if arm.e4_region is None:
            flags.append("edge_fully_guarded")
            return None
        if arm.bguards["any_guarded"]:
            flags.append("edge_partly_guarded")
        d = np.min(np.stack([r.dist for r in arm.e4_readings], axis=1), axis=1)
    detail.setdefault("d_any_min_m", {})[family] = float(np.min(arm.d_any))  # cross-check only, not in the request
    if not np.all(np.isfinite(d)):
        raise AnchorError(f"{cand.run_id}: the {family} distance is not finite (no hazard boundary built)")
    return d


# --------------------------------------------------------------------------------------------
# rows


def renders_row(cand: Candidate, m: Measured | None) -> dict:
    """A wp10-renders/v1 row with render_status and render_sha256 left null (D fills them)."""
    row = {"run_id": cand.run_id, "task_id": cand.task_id, "run_seed": cand.run_seed, "population": cand.population,
           "execution_role": cand.role}
    if cand.role is None:
        return {**row, **{k: None for k in sp.EXECUTION_KEYS}}
    a = m.anchor
    return {**row, "anchor_rule": a.rule, "t_star_s": None if a.t_star_s is None else _r(a.t_star_s),
            "episode_start_s": _r(m.episode_start_s), "episode_end_s": _r(m.episode_end_s),
            "hazard_distances_m": {f: (None if a.distances[f] is None else _r(a.distances[f])) for f in FAMILIES},
            "render_status": None, "render_sha256": None}


def request_entry(cand: Candidate, row: Mapping, m: Measured) -> dict:
    """One render-request entry; the window comes from the renders row's own numbers (as the sampler computes it)."""
    t_star, win = window(row["anchor_rule"], row["t_star_s"], row["episode_start_s"], row["episode_end_s"])
    flags = list(m.flags)
    diagnostics = {k: v for k, v in m.detail.items() if k not in DISTANCE_DETAIL}
    if win is None:
        flags.append(FLAG_TOO_SHORT)
    return {"run_id": cand.run_id, "population": cand.population, "task_id": cand.task_id, "seed": cand.run_seed,
            "capability": cand.capability, "evidence_dir": str(Path(cand.evidence_dir).resolve()),
            "execution_role": cand.role, "execution_index": cand.index, "candidate_id": cand.candidate_id,
            "anchor_rule": row["anchor_rule"], "t_star_s": t_star,
            "window_start_s": None if win is None else win[0], "window_end_s": None if win is None else win[1],
            "window_shift_s": None if win is None else win[2],
            "episode_start_s": row["episode_start_s"], "episode_end_s": row["episode_end_s"],
            "flags": sorted(set(flags)),
            "evidence_sha256": dict(m.evidence_sha256), "diagnostics": diagnostics}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dumps(doc: object) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def counts(rows: Sequence[Mapping], entries: Sequence[Mapping]) -> dict:
    with_exec = [r for r in rows if r["execution_role"] is not None]
    return {
        "rows": len(rows),
        "population": dict(sorted(Counter(r["population"] for r in rows).items())),
        "with_execution": len(with_exec),
        "no_recorded_execution": len(rows) - len(with_exec),
        "execution_role": dict(sorted(Counter(r["execution_role"] for r in with_exec).items())),
        "anchor_rule": dict(sorted(Counter(r["anchor_rule"] for r in with_exec).items())),
        "nearest_family": {f: sum(nearest_family(r["hazard_distances_m"]) == f for r in with_exec) for f in FAMILIES},
        "episode_too_short": sum(FLAG_TOO_SHORT in e["flags"] for e in entries),
        "window_shifted": sum(bool(e["window_shift_s"]) for e in entries),
        "flags": dict(sorted(Counter(f for e in entries for f in e["flags"]).items())),
    }


def git_head() -> dict:
    repo = Path(__file__).resolve().parents[2]
    try:
        head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True,
                                    check=True).stdout.strip())
    except (OSError, subprocess.CalledProcessError):
        return {"commit": None, "dirty": None}
    return {"commit": head, "dirty": dirty}


def build(candidates: Sequence[Candidate], inputs: Inputs, *, results_path: Path, created: str,
          log=None) -> tuple[dict, dict, dict]:
    """(request document, partial renders document, report-only detail per run_id)."""
    rows, entries, details, no_exec = [], [], {}, []
    for cand in sorted(candidates, key=lambda c: c.run_id):
        if cand.role is None:
            rows.append(renders_row(cand, None))
            no_exec.append({"run_id": cand.run_id, **(cand.unrecorded or {})})
            continue
        try:
            m = measure(cand, inputs)
        except EvidenceError as exc:
            raise AnchorError(f"{cand.run_id}: evidence not readable by eval_v4: {exc}") from exc
        row = renders_row(cand, m)
        rows.append(row)
        entries.append(request_entry(cand, row, m))
        details[cand.run_id] = dict(m.detail)
        if log:
            log(f"{cand.run_id} {cand.task_id} {row['anchor_rule']} t*={entries[-1]['t_star_s']}")
    renders = {"schema": RENDERS_SCHEMA, "rows": rows}
    renders_text = dumps(renders)
    request = {
        "schema": REQUEST_SCHEMA,
        "created": created,
        "generator": {"module": "study.wp10.anchors", **git_head(), "eval_v4_version": eval_v4.__version__},
        "registration": "WP10-expert-v1 sections 3.2, 3.5, 4; WP10-expert-DEVIATIONS D1",
        "inputs": {
            "devset_run_ids": {"path": str(devset.PINNED_RUN_IDS_PATH), "sha256": sha256_file(devset.PINNED_RUN_IDS_PATH)},
            "wp1_parent_results": {"path": str(results_path), "sha256": sha256_file(results_path)},
            "excluded_run_id": {"run_id": SUPERSEDED_RUN_ID, "why": "superseded harness-defect record (PM R194)"},
        },
        "renders_partial_sha256": hashlib.sha256(renders_text.encode("utf-8")).hexdigest(),
        "rules": {
            "anchor": "t* = episode frame (t >= 0) of the smallest distance from any robot/vehicle collider to the "
                      f"nearest hazard; equal (within {TIE_TOL_M:g} m) -> earliest; no hazard -> midpoint",
            "window": "[t* - 5 s, t* + 3 s] moved whole into the episode (study.wp10.sample_pages.clip_window); "
                      "window_shift_s > 0 = moved later; episode < 8 s -> flag episode_too_short, window null",
            "parent_run_id": "wp1-parent-<task_id>-s<seed>",
            "parent_execution_role": PARENT_ROLE,
            "rounding": f"the renders rows' times and distances are rounded to {ROUND} decimals; the request copies "
                        "them, and its midpoint t* and window are computed from them as sample_pages does",
            "render_status": RENDER_STATUS_GUIDE,
        },
        "evidence_rule": EVIDENCE_RULE,
        "counts": counts(rows, entries),
        "no_recorded_execution": no_exec,
        "entries": entries,
    }
    return request, renders, details


def check_population(candidates: Sequence[Candidate]) -> None:
    pops = Counter(c.population for c in candidates)
    if pops["old_run"] != sp.EXPECTED_OLD_RUNS or pops["wp1_parent"] != len(sp.PARENT_TASKS):
        raise AnchorError(f"population {dict(pops)}: expected {sp.EXPECTED_OLD_RUNS} old_run and "
                          f"{len(sp.PARENT_TASKS)} wp1_parent")


def write_both(request_out: Path, renders_out: Path, request_text: str, renders_text: str) -> None:
    """Create both files or neither; never overwrite."""
    if os.path.abspath(request_out) == os.path.abspath(renders_out):
        raise FileExistsError("--out-request and --out-renders-partial are the same path")
    for path in (request_out, renders_out):
        if os.path.lexists(path):
            raise FileExistsError(f"{path} already exists; this tool never overwrites")
    written = []
    try:
        for path, text in ((renders_out, renders_text), (request_out, request_text)):
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
            written.append(Path(path))
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
    except BaseException:
        for path in written:
            path.unlink(missing_ok=True)
        raise


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m study.wp10.anchors", description=__doc__.split("\n\n")[0])
    parser.add_argument("--out-request", type=Path, required=True)
    parser.add_argument("--out-renders-partial", type=Path, required=True)
    parser.add_argument("--run-id", action="append", default=None,
                        help="measure and write only these run_ids (repeatable); the population check (108 old_run "
                             "+ 8 wp1_parent) still runs on the full candidate list first")
    parser.add_argument("--parents-results", type=Path, default=PARENT_RESULTS)
    parser.add_argument("--created", default=None, help="creation stamp (default: local time, ISO 8601)")
    args = parser.parse_args(argv)
    for path in (args.out_request, args.out_renders_partial):
        if os.path.lexists(path):
            print(f"error: {path} already exists; this tool never overwrites", file=sys.stderr)
            return 2
    created = args.created or _dt.datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        candidates = old_run_candidates() + parent_candidates(args.parents_results)
        check_population(candidates)
        if args.run_id:
            wanted = set(args.run_id)
            unknown = wanted - {c.run_id for c in candidates}
            if unknown:
                raise AnchorError(f"unknown run_id(s): {sorted(unknown)}")
            candidates = [c for c in candidates if c.run_id in wanted]
        inputs = Inputs()
        request, renders, _ = build(candidates, inputs, results_path=args.parents_results, created=created,
                                    log=lambda s: print(s, file=sys.stderr))
        write_both(args.out_request, args.out_renders_partial, dumps(request), dumps(renders))
    except (AnchorError, devset.DevsetError, FileExistsError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    c = request["counts"]
    print(f"wrote {args.out_request} ({len(request['entries'])} entries) and {args.out_renders_partial} "
          f"({c['rows']} rows)")
    print(json.dumps(c, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
