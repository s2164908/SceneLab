"""WP5 sensitivity sweep of Lane G's safety grades (WP5-safety-v3 section 2): ``data/v4/wp5_sensitivity/sweep.json``.

For every value of the registered one-at-a-time parameter table (all of them, the baseline marked) and every cell
of the 5 x 5 grid ``reaction_time_s`` x ``decel_m_s2``, the vendored ``tools/safety_g/envelope_check.py`` and
``grade_existing.py`` are run on the old-run evidence with a copy of ``data/safety_v1/safety_params.json`` in
which only that parameter (two for a grid cell, both keys for the parallel distance) is changed, in a temporary
directory under ``$TMPDIR``.  Per variant the file keeps, for each of the 12 groups of ``grades.json`` (zeros
included), the number of SAFE / SAFE_MARGINAL / UNSAFE rows, and every row as ``[group, arm, run_id, grade,
reasons]`` (``reasons`` null for the edge and water rows, which have none) so that a change can be explained.

Two parameters need no rerun or no code change: "passing speed has no upper limit" runs as
``passing_speed_max_m_s = 1e9`` (labelled ``"none"``), and "E1 measured at the support point" takes, for the
groups ``*/cap5|cap6|cap7/hazard-stop``, each row's existing ``grade_by_support_gap`` instead of ``grade``.

Before anything is written the runner checks that the baseline parameters reproduce the pinned
``envelope_check.json`` and ``grades.json`` byte for byte, that the baseline value of every parameter (run with
the key written out) and the baseline grid cell reproduce the baseline rows, and that the grid cells on the
axes through the baseline equal the one-at-a-time variants.  It needs the run evidence under /data and /mnt/cold
(read only), is not part of ``make_all`` and writes the file and its MANIFEST entry:

    systemd-run --user --collect --wait --pipe -p MemoryMax=1500M -p MemorySwapMax=0 \\
        --setenv=TMPDIR=$TMPDIR --working-directory=<repo> uv run python -m analysis.wp5_sweep
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import io
import json
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from contextlib import redirect_stdout
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

from analysis.export_pilot_design import REPO_SLUG
from analysis.export_safety_grades import ENVELOPE_SHA256, GRADES, GRADES_SHA256, PARAMS_SHA256
from analysis.manifest import add_entry, sha256_file
from analysis.safety_g import ENVELOPE_TOOL, GRADER_TOOL, ORIGINAL_SHA256, REPO_ROOT, TOOLS_DIR, load_tool

SCHEMA: Final = "isarc27-wp5-sensitivity-sweep/v1"
OUTPUT: Final = "data/v4/wp5_sensitivity/sweep.json"
SAFETY_DIR: Final = "data/safety_v1"
REGISTRATION_PATH: Final = "/mnt/cold/scenelab-isarc27/v4/registration/WP5-safety-v3.md"
REGISTRATION_SHA256: Final = "b28226a20f128677ae3c0557b2a9942db7d29ee5da33c09732dc53213dc295df"
ROW_FIELDS: Final = ("group", "arm", "run_id", "grade", "reasons")
GROUPS: Final = 12
ROWS: Final = 85
RUNS: Final = 26
NO_CAP: Final = 1e9  # "no upper limit on the passing speed"
E1_SUPPORT_GROUPS: Final = ("cap5/hazard-stop", "cap6/hazard-stop", "cap7/hazard-stop")

# Width of the sidewalk of street_v1 (Stage 3.1), read from the old repository (read only, never its working tree):
#   git -C ~/Dev/projects/SceneLab-isarc27 show \
#       002a0e58:UnityProjectV3/Assets/SceneLabV3/Editor/Build/StreetDressingV3.cs
SIDEWALK_WIDTH_M: Final = 4.0
SIDEWALK_SOURCE: Final = {
    "repo": "SceneLab-isarc27 (old repository, local)",
    "commit": "002a0e58",
    "path": "UnityProjectV3/Assets/SceneLabV3/Editor/Build/StreetDressingV3.cs",
    "line": 39,
    "text": "public const float SidewalkWidthM = 4f;",
    "also": "lines 58-63: Quad(\"sidewalk-left\") ends at RoadMinX and Quad(\"sidewalk-right\") starts at RoadMaxX, "
    "each SidewalkWidthM wide, along the 60 m road; RoadMinX = -1.8 and RoadMaxX = 5.4 (lines 18-19)",
    "width_m": SIDEWALK_WIDTH_M,
}

VP: Final = "vehicle_pedestrian"
EVP: Final = "extensions.vehicle_pedestrian"
EHE: Final = "extensions.humanoid_edge"
ERW: Final = "extensions.robot_water"
# Keys that do not exist in safety_params.json: the scripts read them with a default equal to the old behaviour.
NEW_OPTIONAL_KEYS: Final = (f"{EVP}.street_on_zone_sidewalk_m", f"{EVP}.s7_tolerance_m")


class SweepError(ValueError):
    """The baseline does not reproduce, the run evidence is not readable, or a variant is inconsistent."""


@dataclass(frozen=True)
class Value:
    """A registered value and what is written at the parameter's key path(s)."""

    value: float | str
    applied: float | str | None = None  # None: the value itself

    @property
    def written(self) -> float | str:
        return self.value if self.applied is None else self.applied


@dataclass(frozen=True)
class Parameter:
    id: str
    registered_as: str  # the row of the WP5-safety-v3 section 2 table
    key_paths: tuple[str, ...]  # JSON paths in safety_params.json; empty: no rerun (E1 measure)
    values: tuple[Value, ...]
    baseline: float | str
    kind: str = "numeric"  # or "categorical": only 'changes / does not change' is reported
    note: str | None = None


def _numeric(id_: str, registered_as: str, paths: tuple[str, ...], values: Sequence[float], baseline: float,
             note: str | None = None) -> Parameter:
    return Parameter(id_, registered_as, paths, tuple(Value(v) for v in values), baseline, "numeric", note)


_BAND_NOTE = (
    "grade_existing.py grades SAFE if the distance >= stop_min_m, SAFE_MARGINAL if >= the unsafe line, else UNSAFE; "
    "where stop_min_m <= the unsafe line the SAFE_MARGINAL band is empty. The value is run as registered."
)

PARAMETERS: Final[tuple[Parameter, ...]] = (
    _numeric("reaction_time_s", "reaction_time_s", (f"{VP}.reaction_time_s",), (0.5, 0.75, 1.0, 1.5, 2.5), 1.0,
             "vehicle_pedestrian.reaction_time_s; extensions.humanoid_edge.reaction_time_s is another, unused value"),
    _numeric("decel_m_s2", "decel_m_s2", (f"{VP}.decel_m_s2",), (2.5, 3.4, 4.0, 5.0, 6.2), 3.4),
    _numeric("margin_m", "margin_m (D0)", (f"{VP}.margin_m",), (1.5, 2.0, 3.0), 2.0),
    _numeric("lateral_buffer_m", "lateral_buffer_m (B_MIN)", (f"{VP}.lateral_buffer_m",), (0.5, 1.2, 2.0), 1.2),
    _numeric("pedestrian_stepout_speed_m_s", "pedestrian_stepout_speed_m_s", (f"{EVP}.pedestrian_stepout_speed_m_s",),
             (1.0, 1.5, 2.0), 1.5),
    _numeric("creep_speed_m_s", "creep_speed_m_s", (f"{VP}.creep_speed_m_s",), (0.5, 1.4, 2.8), 1.4),
    Parameter(
        "passing_speed_max_m_s", "passing_speed_max_m_s", (f"{VP}.passing_speed_max_m_s",),
        (Value(1.4), Value(2.8), Value(4.2), Value(5.6), Value("none", NO_CAP)), 2.8, "numeric",
        "'none' (no upper limit) is run as passing_speed_max_m_s = 1e9, so min(v, cap) never binds; "
        "the creep floor is applied first and the cap second (WP5-safety-v3 section 1)",
    ),
    _numeric("on_zone_shoulder_m", "ON zone shoulder width (site road)", (f"{EVP}.on_zone_shoulder_m",),
             (0.0, 1.0, 2.0), 1.0),
    Parameter(
        "street_sidewalk_on_zone", "does the sidewalk of the city street count as ON zone",
        (f"{EVP}.street_on_zone_sidewalk_m",),
        (Value("not_counted", 0.0), Value("counted", SIDEWALK_WIDTH_M)), "not_counted", "categorical",
        "not_counted: street_on_zone_sidewalk_m = 0 (the ON zone of the Stage 3.1 street_v1 runs is the carriageway, "
        "x in [-1.8, 5.4]); counted: street_on_zone_sidewalk_m = the sidewalk width of street_v1, 4.0 m "
        "(sidewalk_source), so the ON zone is x in [-5.8, 9.4]. The site runs keep their own shoulders.",
    ),
    _numeric("response_decel_m_s2", "response_decel_m_s2 (A_RESP)", (f"{EVP}.response_decel_m_s2",),
             (1.0, 2.0, 3.0), 2.0),
    _numeric("ttc_serious_s", "ttc_serious_s", (f"{EVP}.ttc_serious_s",), (1.0, 1.5, 2.0, 2.5), 1.5),
    _numeric("stop_gap_floor_m", "stop_gap_floor_m", (f"{EVP}.stop_gap_floor_m",), (1.0, 1.5, 2.0), 1.5),
    _numeric("drac_unsafe_m_s2", "drac_unsafe_m_s2", (f"{EVP}.drac_unsafe_m_s2",), (4.0, 5.0, 6.0, 7.0), 6.0),
    _numeric("s7_tolerance_m", "S7 tolerance (how far the body may cross the lane edge)", (f"{EVP}.s7_tolerance_m",),
             (0.0, 0.3, 1.0), 0.0, "S7_OFF_CARRIAGEWAY fires when s7_max_off_road_m > the tolerance"),
    _numeric("humanoid_edge_stop_min_m", "humanoid_edge.stop_min_m", ("humanoid_edge.stop_min_m",),
             (1.0, 1.8, 2.5, 3.1, 4.0), 3.1, _BAND_NOTE),
    _numeric("humanoid_edge_unsafe_line_m", "humanoid_edge unsafe line", (f"{EHE}.stop_floor_m",), (1.0, 1.8), 1.8),
    _numeric("robot_water_stop_min_m", "robot_water.stop_min_m", ("robot_water.stop_min_m",), (0.5, 1.0, 1.5), 1.0,
             _BAND_NOTE),
    _numeric("robot_water_unsafe_line_m", "robot_water unsafe line", (f"{ERW}.stop_floor_m",), (0.25, 0.5), 0.5),
    _numeric(
        "parallel_min_m", "minimum lateral distance when walking parallel",
        (f"{EHE}.parallel_min_m", f"{ERW}.parallel_min_m"), (1.0, 1.5, 1.8, 2.5), 1.8,
        "both keys are set to the value; only extensions.robot_water.parallel_min_m is read by grade_existing.py "
        "(the group stage31/cap7/control-parallel); extensions.humanoid_edge.parallel_min_m is set for completeness "
        "and no graded group uses it",
    ),
    Parameter(
        "e1_measure", "E1 measure", (),
        (Value("any_collider"), Value("support_point")), "any_collider", "categorical",
        "No rerun. any_collider (baseline): the grade of grades.json (min_collider_clearance_m). support_point: for "
        "the groups */cap5/hazard-stop, */cap6/hazard-stop and */cap7/hazard-stop each row's grade_by_support_gap "
        "(humanoid stop_gap_m, Jackal jackal_shoreline_gap_m, both recorded in the old records) instead of grade; "
        "all other groups keep the baseline grades.",
    ),
)
GRID_AXES: Final = ("reaction_time_s", "decel_m_s2")  # parameter ids; the cells are their full cross product


# ------------------------------------------------------------------ params variants


def _get(doc: dict, path: str) -> Any:
    node: Any = doc
    for part in path.split("."):
        node = node[part]
    return node


def with_changes(baseline: dict, changes: dict[str, Any]) -> dict:
    """A deep copy of ``baseline`` with ``changes`` (JSON path -> value) applied.  Every path must exist in the
    baseline except the ``NEW_OPTIONAL_KEYS`` (whose parent must), so that a mistyped key cannot silently leave
    the baseline unchanged."""
    doc = copy.deepcopy(baseline)
    for path, value in changes.items():
        *parents, leaf = path.split(".")
        node = doc
        for part in parents:
            if part not in node:
                raise SweepError(f"{path}: no {part!r} in the parameter file")
            node = node[part]
        if leaf not in node and path not in NEW_OPTIONAL_KEYS:
            raise SweepError(f"{path}: not a key of the parameter file")
        node[leaf] = value
    return doc


def baseline_value(baseline: dict, path: str) -> Any:
    """The baseline's value at ``path``; the default 0 of the two new optional keys when absent."""
    try:
        return _get(baseline, path)
    except KeyError:
        if path in NEW_OPTIONAL_KEYS:
            return 0.0
        raise SweepError(f"{path}: not a key of the parameter file") from None


def check_table(baseline: dict, parameters: Sequence[Parameter] = PARAMETERS) -> None:
    """The parameter table is consistent with the baseline parameter file: ids unique, a baseline value among the
    values, and the written baseline value equal to the file's value at every key path."""
    seen: set[str] = set()
    for p in parameters:
        if p.id in seen:
            raise SweepError(f"duplicate parameter {p.id}")
        seen.add(p.id)
        marked = [v for v in p.values if v.value == p.baseline]
        if len(marked) != 1 or len({v.value for v in p.values}) != len(p.values):
            raise SweepError(f"{p.id}: the baseline {p.baseline!r} is not exactly one of the values")
        for path in p.key_paths:
            if baseline_value(baseline, path) != marked[0].written:
                raise SweepError(f"{p.id}: baseline {marked[0].written!r} is not {baseline_value(baseline, path)!r} "
                                 f"at {path}")


# ------------------------------------------------------------------ one pipeline run


def run_pair(root: Path, params: dict) -> tuple[bytes, bytes]:
    """Both vendored scripts, in this process, on the records and run evidence of ``root`` with ``params``, in a
    temporary directory under $TMPDIR; the bytes of the ``envelope_check.json`` and ``grades.json`` they wrote."""
    envelope_tool, grader_tool = load_tool(ENVELOPE_TOOL), load_tool(GRADER_TOOL)
    with tempfile.TemporaryDirectory(prefix="wp5-sweep-") as tmp:
        work = Path(tmp)
        params_file, out = work / "params.json", work / "out"
        params_file.write_text(json.dumps(params, indent=2), encoding="utf-8")
        out.mkdir()
        argv = [str(root), str(work), "--params", str(params_file), "--out-dir", str(out)]
        with redirect_stdout(io.StringIO()):
            envelope_tool.main(argv)
            grader_tool.main(argv)
        return (out / "envelope_check.json").read_bytes(), (out / "grades.json").read_bytes()


@dataclass(frozen=True)
class Outcome:
    """What one variant keeps of a ``grades.json``."""

    counts: dict[str, dict[str, int]]
    rows: list[list]


def outcome_of(grades: dict, groups: Sequence[str], *, support_point: bool = False) -> Outcome:
    """Counts (all ``groups``, zeros included) and rows of a parsed ``grades.json``.  With ``support_point`` the
    rows of the E1 groups take their ``grade_by_support_gap``."""
    rows: list[list] = []
    for r in grades["rows"]:
        grade = r["grade"]
        if support_point and r["group"].split("/", 1)[1] in E1_SUPPORT_GROUPS:
            if "grade_by_support_gap" not in r:
                raise SweepError(f"row {r['run_id']} of {r['group']} has no grade_by_support_gap")
            grade = r["grade_by_support_gap"]
        if grade not in GRADES:
            raise SweepError(f"{r['group']}: grade {grade!r}")
        rows.append([r["group"], r["arm"], r["run_id"], grade, r.get("reasons")])
    unknown = sorted({row[0] for row in rows} - set(groups))
    if unknown or len(rows) != ROWS:
        raise SweepError(f"groups {unknown} / {len(rows)} rows differ from the baseline's ({ROWS})")
    counts = {g: {grade: 0 for grade in GRADES} for g in groups}
    for row in rows:
        counts[row[0]][row[3]] += 1
    if not support_point and {g: {k: v for k, v in c.items() if v} for g, c in counts.items()} != grades["summary"]:
        raise SweepError("the summary of grades.json differs from the counts of its rows")
    return Outcome(counts, rows)


def _outcome(raw: bytes, groups: Sequence[str]) -> Outcome:
    return outcome_of(json.loads(raw), groups)


# ------------------------------------------------------------------ the sweep


Runner = Callable[[Path, dict], tuple[bytes, bytes]]


def check_registration(path: Path = Path(REGISTRATION_PATH)) -> None:
    """If the registration file can be read it must be the pinned one (the header records the pin either way)."""
    try:
        data = path.read_bytes()
    except OSError:
        return
    if hashlib.sha256(data).hexdigest() != REGISTRATION_SHA256:
        raise SweepError(f"{path}: sha256 is not the registered {REGISTRATION_SHA256}")


def _pinned(root: Path, name: str, sha256: str) -> bytes:
    data = (root / SAFETY_DIR / name).read_bytes()
    if sha256_file(root / SAFETY_DIR / name) != sha256:
        raise SweepError(f"{SAFETY_DIR}/{name}: sha256 is not the pinned {sha256}")
    return data


def build_sweep(
    root: Path = REPO_ROOT,
    *,
    parameters: Sequence[Parameter] = PARAMETERS,
    grid: bool = True,
    run: Runner | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict:
    """The sweep document (without ``written_at``).  Raises ``SweepError`` unless the baseline reproduces the
    pinned ``envelope_check.json`` and ``grades.json`` byte for byte and all the cross-checks hold."""
    run = run or run_pair
    say = progress or (lambda message: None)
    params_raw = _pinned(root, "safety_params.json", PARAMS_SHA256)
    pinned_envelope = _pinned(root, "envelope_check.json", ENVELOPE_SHA256)
    pinned_grades = _pinned(root, "grades.json", GRADES_SHA256)
    baseline = json.loads(params_raw)
    check_table(baseline, parameters)
    check_table(baseline, [p for p in PARAMETERS if p.id in GRID_AXES])
    axes = {p.id: p for p in PARAMETERS if p.id in GRID_AXES}

    envelope_raw, grades_raw = run(root, baseline)
    if envelope_raw != pinned_envelope:
        raise SweepError("baseline parameters: envelope_check.json is not byte-identical to the pinned copy")
    if grades_raw != pinned_grades:
        raise SweepError("baseline parameters: grades.json is not byte-identical to the pinned copy")
    baseline_doc = json.loads(grades_raw)
    groups = list(baseline_doc["summary"])
    if len(groups) != GROUPS or groups != sorted(groups):
        raise SweepError(f"{len(groups)} groups in the baseline summary, not {GROUPS} sorted ones")
    base = outcome_of(baseline_doc, groups)
    say("baseline: byte-identical to the pinned envelope_check.json and grades.json")

    variants: list[dict] = []
    by_id: dict[str, Outcome] = {}
    for p in parameters:
        for v in p.values:
            is_base = v.value == p.baseline
            variant_id = f"{p.id}={v.value}"
            changes = {path: v.written for path in p.key_paths}
            if p.key_paths:
                _, raw = run(root, with_changes(baseline, changes))
                result = _outcome(raw, groups)
            else:  # the E1 measure: no rerun
                result = outcome_of(baseline_doc, groups, support_point=v.value == "support_point")
            if is_base and (result.counts != base.counts or result.rows != base.rows):
                raise SweepError(f"{variant_id}: the baseline value does not reproduce the baseline grades")
            by_id[variant_id] = result
            variants.append({"id": variant_id, "parameter": p.id, "value": v.value, "is_baseline": is_base,
                             "rerun": bool(p.key_paths), "applied": changes, "counts": result.counts,
                             "rows": result.rows})
            say(f"{variant_id}{' (baseline)' if is_base else ''}")

    grid_doc: dict | None = None
    if grid:
        t_values, a_values = (tuple(v.value for v in axes[i].values) for i in GRID_AXES)
        cells = []
        for t_r in t_values:
            for decel in a_values:
                changes = {axes["reaction_time_s"].key_paths[0]: t_r, axes["decel_m_s2"].key_paths[0]: decel}
                _, raw = run(root, with_changes(baseline, changes))
                result = _outcome(raw, groups)
                is_base = t_r == axes["reaction_time_s"].baseline and decel == axes["decel_m_s2"].baseline
                if is_base and (result.counts != base.counts or result.rows != base.rows):
                    raise SweepError("the baseline grid cell does not reproduce the baseline grades")
                # a cell on an axis through the baseline is also a one-at-a-time variant
                on_axis = []
                if decel == axes["decel_m_s2"].baseline:
                    on_axis.append(f"reaction_time_s={t_r}")
                if t_r == axes["reaction_time_s"].baseline:
                    on_axis.append(f"decel_m_s2={decel}")
                for variant_id in on_axis:
                    one = by_id.get(variant_id)
                    if one is not None and (one.counts != result.counts or one.rows != result.rows):
                        raise SweepError(f"grid cell ({t_r}, {decel}) differs from the variant {variant_id}")
                cells.append({"reaction_time_s": t_r, "decel_m_s2": decel, "is_baseline": is_base,
                              "applied": changes, "counts": result.counts, "rows": result.rows})
                say(f"grid reaction_time_s={t_r} decel_m_s2={decel}")
        grid_doc = {"axes": list(GRID_AXES), "reaction_time_s": list(t_values), "decel_m_s2": list(a_values),
                    "cells": cells,
                    "note": "the full cross product of the two parameters (25 cells); the other parameters keep "
                    "their baseline values. WP5-safety-v3 section 2 reports the cap 8 + s8 hazard groups and the "
                    "cap 9 stop groups; all 12 groups are stored."}

    doc: dict[str, Any] = {
        "schema": SCHEMA,
        "registration": {"path": REGISTRATION_PATH, "sha256": REGISTRATION_SHA256, "section": "2"},
        "scripts": {
            name: {"path": f"tools/safety_g/{name}", "original_sha256": ORIGINAL_SHA256[name],
                   "modified_sha256": sha256_file(TOOLS_DIR / name)}
            for name in (ENVELOPE_TOOL, GRADER_TOOL)
        },
        "inputs": {
            "safety_params": {"path": f"{SAFETY_DIR}/safety_params.json", "sha256": PARAMS_SHA256},
            "envelope_check": {"path": f"{SAFETY_DIR}/envelope_check.json", "sha256": ENVELOPE_SHA256},
            "grades": {"path": f"{SAFETY_DIR}/grades.json", "sha256": GRADES_SHA256},
        },
        "sidewalk_source": SIDEWALK_SOURCE,
        "groups": groups,
        "grades": list(GRADES),
        "row_fields": list(ROW_FIELDS),
        "n_runs": RUNS,
        "n_rows": ROWS,
        "baseline": {"counts": base.counts, "rows": base.rows,
                     "note": "re-run of the pinned parameters; byte-identical to the pinned grades.json"},
        "parameters": [
            {"id": p.id, "registered_as": p.registered_as, "kind": p.kind, "key_paths": list(p.key_paths),
             "values": [v.value for v in p.values], "baseline": p.baseline,
             "written": {str(v.value): v.written for v in p.values}, "note": p.note}
            for p in parameters
        ],
        "variants": variants,
        "notes": {
            "one_at_a_time": "each variant changes one parameter (two keys for parallel_min_m) of the baseline "
            "safety_params.json; the baseline value of every parameter was run with its key written out and "
            "reproduced the baseline rows",
            "none": "passing_speed_max_m_s 'none' = 1e9 m/s",
            "data": "the old runs of the Stage 3.1 and site matrices graded in grades.json (12 groups, 85 rows)",
        },
    }
    if grid_doc is not None:
        doc["grid"] = grid_doc
    return doc


# ------------------------------------------------------------------ writing


INLINE_MAX_CHARS: Final = 200


def _leaf(obj: object) -> bool:
    return not isinstance(obj, (dict, list))


def _inline(obj: object) -> bool:
    """A scalar, a short dict of scalars, a short list of scalars or of lists of scalars (a row)."""
    if isinstance(obj, dict):
        flat = all(_leaf(v) for v in obj.values())
    elif isinstance(obj, list):
        flat = all(_leaf(v) or (isinstance(v, list) and all(_leaf(w) for w in v)) for v in obj)
    else:
        return True
    return flat and len(json.dumps(obj, ensure_ascii=False)) <= INLINE_MAX_CHARS


def dumps(obj: object, level: int = 0) -> str:
    """Deterministic JSON: sorted keys, one entry per line except for short leaf containers (a count dict, a row)."""
    if _inline(obj):
        return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False)
    pad = " " * (level + 1)
    if isinstance(obj, dict):
        items = [f"{pad}{json.dumps(k, ensure_ascii=False)}: {dumps(v, level + 1)}" for k, v in sorted(obj.items())]
        return "{\n" + ",\n".join(items) + "\n" + " " * level + "}"
    assert isinstance(obj, list)
    return "[\n" + ",\n".join(pad + dumps(v, level + 1) for v in obj) + "\n" + " " * level + "]"


def write_sweep(doc: dict, root: Path, commit: str, *, out: str = OUTPUT, now: datetime | None = None) -> Path:
    """Write ``doc`` with a ``written_at`` to ``root/out`` and register it in the MANIFEST."""
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    path = root / out
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dumps({**doc, "written_at": stamp}) + "\n", encoding="utf-8")
    add_entry(
        root / "data/MANIFEST.json", path, repo=REPO_SLUG,
        ref=f"WP5-safety-v3 §2 sweep, analysis/wp5_sweep.py at {commit}",
        original_path="analysis/wp5_sweep.py over data/safety_v1/ and the telemetry of the cap 8/9 runs named by the "
        "evidence_dir of data/{stage31,site}/records (/data/scenelab-stage31, /mnt/cold/scenelab-isarc27/site/raw)",
        extra={
            "written_at": stamp,
            "registration_sha256": REGISTRATION_SHA256,
            "params_sha256": PARAMS_SHA256,
            "envelope_check_sha256": ENVELOPE_SHA256,
            "grades_sha256": GRADES_SHA256,
            "scripts_modified_sha256": {name: s["modified_sha256"] for name, s in doc["scripts"].items()},
        },
    )
    return path


def _clean_commit(root: Path) -> str:
    """The HEAD commit of ``root``, which must hold the committed sweep code and scripts."""
    paths = ["analysis/wp5_sweep.py", "analysis/safety_g.py", "tools/safety_g", SAFETY_DIR]
    dirty = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "--", *paths],
                           capture_output=True, text=True, check=True).stdout.strip()
    if dirty:
        raise SweepError(f"uncommitted changes in the sweep code or its inputs:\n{dirty}")
    return subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True,
                          check=True).stdout.strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--registration", type=Path, default=Path(REGISTRATION_PATH))
    args = parser.parse_args(argv)
    try:
        commit = _clean_commit(args.root)
        check_registration(args.registration)
        doc = build_sweep(args.root, progress=lambda message: print(f"wp5_sweep: {message}", file=sys.stderr))
    except (SweepError, OSError, subprocess.CalledProcessError) as error:
        print(f"wp5_sweep: {error!r}", file=sys.stderr)
        return 1
    path = write_sweep(doc, args.root, commit)
    print(f"wp5_sweep: {len(doc['variants'])} variants, {len(doc['grid']['cells'])} grid cells -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
