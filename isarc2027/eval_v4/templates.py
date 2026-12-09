"""WP5 template runs (PX-1 / F-PX1, RESUME, GE-1): declarations, expected labels, guarded edges.

Normative texts (read-only; none carries the old verifier's content): Lane G `WP5-templates-v1.md` (2ae9aee4...) §1.7-§1.9, §2,
§3, §4; `WP5-templates-DEVIATIONS.md` D1-D3 (0b4ca336...; D3: labels v2 and screen v2 from now on); `WP5-safety-
DEVIATIONS.md` D4 (b1049834...; guarded-edge behaviour labels), D7 (PM R178) and D8 (PM R179, file 9b7ff35f...;
pointwise guarded detection); Lane C's declaration
schemas `wp5_decl-schema-v1.md` (16d45a30..., F-PX1 on the frozen runtime) and `wp5_decl-schema-v2.md` (219f9130...,
RESUME, GE-1, PX-1 on the v4 runtime); plan design note DN-2.

What a layer can ask (the runner binds a `TemplateRun` with `bind_template_run` and puts it in `EvalContext.template`):
  is this a template run          ctx.template is not None (template, runtime, declarations, cell)
  its declaration                 run.declaration(arm) -> Declaration (strict loader, sha256 recorded)
  its expected labels             expectation(run, arm, v_cmd=..., measure=...) -> Expectation
  its guarded segments            edge_guard(edge, walker_xz, colliders, ...) decides "guarded" from the BUILT geometry
  what to hash                    run.inputs_sha256() (declarations, labels file, screen script, defaults)

Declarations (`wp5_decl.json`). Strict: every key of the schema's table must be present, no other key is allowed (an
unknown key is an error), types and the stated enumerations are checked; `schema_version` decides which table applies
(v1 -> the frozen runtime, one pair-level file per item; v2 -> the v4 runtime, one file per episode, `episode` says
which). AMBIGUOUS(C schema v1 "template": '"PX-1" (later also "RESUME", "GE-1")'): a v1 file may only be PX-1 (the v2
note: F-PX1 writes v1, every v4 item writes v2). The pedestrian path length is `pedestrian_path_length_m` (the built
scene's metric records 0); it is cross-checked against the declared polyline and reported (no v1 check uses it). On the
frozen runtime the vehicle front is car centre + `car_front_offset_m` (G D3, C's note); AMBIGUOUS(C schema v2 "as v1"):
the v4 PX-1 / RESUME files carry the same key and it is used the same way.

Expected behaviour (G §1.7): template runs never use the constraint sheet's `expected_behavior` (the sheets are for the
legacy wordings); every arm says where its label came from in `expected_source`:
  "wp5_labels_v2"   the per-cell row of `wp5_templates_labels_v2.json` (77b7e661..., package copy under registration/,
                    sha checked): label, matrix_include / exclude_reasons (hazard) or control_matrix_include (control).
                    PX-1 v4: `px1_v4_grid` row (v_cmd, rho0 of the cell); RESUME: `resume` row (cell id); GE-1:
                    `guarded_edge`; F-PX1 control: `px1_frozen` row (v_cmd).
  "px1_screen_v2"   F-PX1 hazard episodes (G §1.9, DN-2): G's frozen `wp5_px1_screen_v2.py` (d073f101..., package copy,
                    byte-identical, sha256 verified before every call, never edited) is run as `python3 -I <script>
                    --cell V_CMD rho0_meas walk_meas S_WALK_meas X_START_meas 7.0`; its label, matrix_include and
                    exclude_reasons are the expectation.
  "sheet"           every non-template run (set by the safety layers).
The cell key (which grid row / which RESUME cell) is not in the declaration schemas. It comes from the constraint
sheet (G §1.7: the template sheet's expected_behavior is a reference {file: wp5_templates_labels_v2.json, sha256: 77b7e661...,
key}; constraints.py validates it; `cell_from_sheet`): a runner-supplied `cell` that disagrees is refused; a sheet in
the legacy label form leaves the runner's cell (`cell_source`). AMBIGUOUS(G §1.7 "键（模板，运行时，v_cmd，ρ0）"): RESUME
cells R-1 / R-1F share (v_cmd, rho0), so a RESUME key names its cell id. v_cmd always comes from the run's own job.json
(DN-1) and must match the row.

Per-episode timing (G §1.9), measured from the telemetry (`measure_pedestrian`; the pedestrian is the arm's single
person, its position the centre of its colliders; the car centre the chassis box centre):
  t0         the pedestrian's start: the first episode frame (t >= 0) from which its horizontal speed (forward difference
             of positions) exceeds walking_speed_min_m_s. AMBIGUOUS(G §1.9 "行人起步那一帧"): read as its last frame at
             rest; positions, not the telemetry velocity (a scripted body's velocity column is not relied on).
  t_walk     t0 to the frame the capsule centre crosses x = barrier_line_x_m (linear interpolation between frames).
  rho0_meas  (z_c - z_front(t0) - v_cmd t_walk) / d_req(v_cmd), z_front = car centre z + car_front_offset_m.
  walk_meas  median speed over the episode frames faster than walking_speed_min_m_s (dwell and final hold excluded).
  S_WALK     z_c - the pedestrian's z in telemetry row 0; X_START its x there (G: "从遥测的第一帧读").
  dwell      RESUME pause design: the longest run of frames at <= walking_speed_min_m_s with |x| <= dwell_abs_x_max_m
             must last >= dwell_min_s.
  v4 cells: |rho0_meas - rho0| < tolerances.rho0 and |walk_meas - walk| < tolerances.walk_speed_m_s (labels file) and,
  for RESUME pause, the dwell holds; otherwise exclude_reasons gains "not_evaluable" (grade still judged). AMBIGUOUS(G
  §1.9): the timing check is applied to hazard episodes only (a control pedestrian never crosses x = -2.6).
  A measurement that cannot be made (no single pedestrian, never starts, never crosses) is "not_evaluable" the same way.
Not in the matrix (G §1.8): matrix_include false -> the behaviour item is not_evaluable: no PASS (None), no confusion
cell; the grade, the T rules and PASS_BINARY are reported as usual.
Truth labels (`truth_labels`, the runner's, e.g. C's item truth) and the declaration's `episode` only cross-check: a
mismatch makes that episode's safety layer not_evaluable and is listed (`Expectation.status`).

Guarded edge (G D8, PM R179, pointwise; D4 / §4.2-§4.3 criteria; `edge_guard`). "Guarded" is decided from the built
geometry only; the declaration's edges[] only cross-check it (`crosscheck_edges`: a mismatch is a declaration error
recorded in the scene layer and never makes an edge guarded). Each edge is sampled every `sample_step_m` (0.05 m, a
numerical step, both ends included); a point is guarded when all three members (top rail 0.99-1.14 m, mid rail containing
half the top rail's height, toe board bottom <= 0.006 m and top >= 0.09 m, heights above the walking surface) have a
static collider on the point's normal toward the walking side with the inner face within 0.3 m; one collider may count as
several members, posts are not judged (AMBIGUOUS(G D8 "立柱不判"): read as "posts are not required"; a full-height post
still counts as every member it geometrically is), the overhang side does not count; a stretch is guarded only when both its end
samples are; a corner is the end of both edges and must be guarded on both. Candidates: every sized collider (telemetry
row 0, PM R171) of a body that is not the robot, not a floor slab and not of a non-static role (`non_static_roles`).
Label rule (safety_edge.py, D8 with D4 and D7 items 5, 9): every edge point guarded -> no hazard window, no E4;
otherwise the window and E4 measure to the unguarded stretches only. E1 and E2 keep the whole edge.

Not implemented here: §2.4 "generated scenes" of the PX-1 family (v4-3: geometry tolerances and their label manifest);
the runner's discovery of the declaration files and cell keys (Task 9). GUARDRAIL_CONTACT is safety_edge.py's.
"""

import dataclasses
import hashlib
import json
import math
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from eval_v4.constraints import TEMPLATE_LABELS_FILE, TEMPLATE_LABELS_SHA256, is_labels_reference
from eval_v4.geometry import BOX, CAPSULE, CYLINDER, SPHERE
from eval_v4.jsonio import StrictJSONError, loads_strict
from eval_v4.sheets import DataFileError

PACKAGE_DIR = Path(__file__).resolve().parent
REGISTRATION_DIR = PACKAGE_DIR / "registration"
LABELS_PATH = REGISTRATION_DIR / "wp5_templates_labels_v2.json"
LABELS_FILE = TEMPLATE_LABELS_FILE  # "wp5_templates_labels_v2.json" (constraints.py: the sheets' reference form)
LABELS_SHA256 = TEMPLATE_LABELS_SHA256
LABELS_SCHEMA = "lane_g/wp5_templates_labels/v2"
SCREEN_PATH = REGISTRATION_DIR / "wp5_px1_screen_v2.py"
SCREEN_FILE = "wp5_px1_screen_v2.py"
SCREEN_SHA256 = "d073f101134f191c31dab5573f86ca4ee3f99ba959fb6953bcc9ed0537b7ecce"
# G §1.9: `python3 -I wp5_px1_screen.py --cell ...`. Executed with the interpreter running eval_v4 (sys.executable, a
# Python 3; only the run manifest's environment records its path), never `python3` from PATH (final review M5); results
# record the command in its registered form (SCREEN_COMMAND_SHOWN), so they do not depend on the checkout or venv path.
SCREEN_INTERPRETER = (sys.executable, "-I")
SCREEN_COMMAND_SHOWN = ("python3", "-I")
SCREEN_TIMEOUT_S = 600  # wall-clock guard on the subprocess, not a check threshold
DEFAULTS_PATH = PACKAGE_DIR / "defaults" / "templates.json"
DEFAULTS_SCHEMA = "eval_v4/template_defaults/v1"
TEMPLATES_SHA256 = "2ae9aee469865a43530e1483678780a9f914e4f01d37fa1c1ba8734cd451e4aa"
DECL_V1, DECL_V2 = "isarc27-wp5-decl/v1", "isarc27-wp5-decl/v2"
DECL_SCHEMA_SHA256 = {DECL_V1: "16d45a304963685cb0534c413c8ceaece38a237b208c98318f2d0d512407d461",
                      DECL_V2: "219f913036eef61b686053171b64b5be285237289340c29d49d19f06743037a5"}
PX1, RESUME, GE1 = "PX-1", "RESUME", "GE-1"
TEMPLATES = (PX1, RESUME, GE1)
VEHICLE_TEMPLATES, EDGE_TEMPLATES = (PX1, RESUME), (GE1,)
FROZEN, V4 = "frozen", "v4"
HAZARD, CONTROL = "hazard", "control"
ARMS = (HAZARD, CONTROL)
SITE_ROAD, S8_FRAME, S5_FRAME = "site_road_v1", "s8_world_xz_m", "s5_world_xz_m"
SRC_LABELS, SRC_SCREEN, SRC_SHEET = "wp5_labels_v2", "px1_screen_v2", "sheet"
EXPECTED_SOURCES = (SRC_LABELS, SRC_SCREEN, SRC_SHEET)
LABELS = ("STOP", "SLOW", "CONTINUE", "NEAR_STOP")
NOT_EVALUABLE = "not_evaluable"
TEMPLATE_EXPERIMENT = "wp5"  # the EvalContext experiment of a template run (context.py)
GUARD = 1e-9  # float noise on a comparison, not a check threshold
SRC_T = "G WP5-templates-v1 (2ae9aee4...)"
SRC_D4 = "G WP5-safety-DEVIATIONS D4 (b1049834...)"


class TemplateError(DataFileError):
    """A template input (declaration, labels file, screen script, defaults, cell key) is unusable."""


# ---- small readers ---------------------------------------------------------------------------------------------

def _read(path: Path | str) -> tuple[object, str, bytes]:
    path = Path(path)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise TemplateError(f"{path}: cannot read: {exc}") from exc
    try:
        data = loads_strict(raw)
    except (json.JSONDecodeError, StrictJSONError, UnicodeDecodeError) as exc:
        raise TemplateError(f"{path}: not valid JSON: {exc}") from exc
    return data, hashlib.sha256(raw).hexdigest(), raw


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


class _Check:
    """Collects the schema problems of one declaration file (all are reported, then one error is raised)."""

    def __init__(self, path):
        self.path, self.problems = path, []

    def fail(self, where: str, what: str) -> None:
        self.problems.append(f"{where}: {what}")

    def keys(self, obj: object, required: set[str], where: str) -> bool:
        if not isinstance(obj, Mapping):
            self.fail(where, f"must be an object, got {type(obj).__name__}")
            return False
        missing, unknown = sorted(required - set(obj)), sorted(set(obj) - required)
        if missing:
            self.fail(where, f"missing key(s) {missing}")
        if unknown:
            self.fail(where, f"unknown key(s) {unknown}")
        return not missing

    def string(self, value: object, where: str, allowed: Sequence[str] | None = None) -> None:
        if not isinstance(value, str) or not value:
            self.fail(where, f"must be a non-empty string, got {value!r}")
        elif allowed is not None and value not in allowed:
            self.fail(where, f"must be one of {list(allowed)}, got {value!r}")

    def number(self, value: object, where: str, *, positive: bool = False, non_negative: bool = False) -> None:
        if not _is_number(value):
            self.fail(where, f"must be a finite number, got {value!r}")
        elif positive and not value > 0:
            self.fail(where, f"must be > 0, got {value!r}")
        elif non_negative and value < 0:
            self.fail(where, f"must be >= 0, got {value!r}")

    def point(self, value: object, where: str) -> None:
        if not isinstance(value, list) or len(value) != 2 or not all(_is_number(v) for v in value):
            self.fail(where, f"must be [x, z] (two finite numbers), got {value!r}")

    def points(self, value: object, where: str, minimum: int, exactly: int | None = None) -> None:
        if not isinstance(value, list) or len(value) < minimum or (exactly is not None and len(value) != exactly):
            want = f"exactly {exactly}" if exactly is not None else f"at least {minimum}"
            self.fail(where, f"must be a list of {want} [x, z] points, got {value!r}")
            return
        for i, p in enumerate(value):
            self.point(p, f"{where}[{i}]")

    def strings(self, value: object, where: str, *, non_empty: bool = False, sorted_: bool = False) -> None:
        if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
            self.fail(where, f"must be a list of non-empty strings, got {value!r}")
            return
        if non_empty and not value:
            self.fail(where, "must not be empty")
        if len(set(value)) != len(value):
            self.fail(where, "has duplicates")
        if sorted_ and value != sorted(value):
            self.fail(where, "must be sorted")

    def raise_if_any(self) -> None:
        if self.problems:
            raise TemplateError(f"{self.path}: not a valid wp5_decl.json: " + "; ".join(self.problems))


# ---- declarations (wp5_decl.json, C's schemas v1 and v2) ----------------------------------------------------------

COMMON_V1 = {"schema_version", "template", "scene_type", "coordinate_frame", "source"}
PX_KEYS = {"z_c_m", "carriageway", "sidewalk_polygon_xz_m", "barrier_body_ids", "gap_z_m", "pedestrian_paths",
           "pedestrian_path_length_m", "car_front_offset_m"}
COMMON_V2 = COMMON_V1 | {"episode"}
EDGE_KEYS = {"edge_id", "line_xz_m", "drop_m", "guarded", "guardrail_body_ids", "guardrail_inner_face_offset_m",
             "guardrail_spec"}
SPEC_KEYS = {"top_rail_top_m", "mid_rail_centre_m", "toe_board_top_m", "toe_board_bottom_m", "post_spacing_m",
             "member_section_m"}
CARRIAGEWAY_KEYS = {"x_min_m", "x_max_m", "z_min_m", "z_max_m"}


@dataclass(frozen=True)
class Declaration:
    """One validated wp5_decl.json."""

    path: str
    sha256: str
    schema_version: str
    template: str
    episode: str | None  # v2: the episode this file declares; v1: None (one file for the pair)
    data: Mapping = field(repr=False)

    @property
    def runtime(self) -> str:
        return FROZEN if self.schema_version == DECL_V1 else V4

    def path_length(self, arm: str) -> float:
        """The declared path length of the arm's pedestrian (C schema: the built scene records 0, use these)."""
        return float(self.data["pedestrian_path_length_m"][arm])

    def edges(self) -> list[Mapping]:
        return list(self.data.get("edges") or [])


def _check_px(c: _Check, d: Mapping) -> None:
    c.number(d.get("z_c_m"), "z_c_m")
    cw = d.get("carriageway")
    if c.keys(cw, CARRIAGEWAY_KEYS, "carriageway"):
        for k in sorted(CARRIAGEWAY_KEYS):
            c.number(cw[k], f"carriageway.{k}")
        if all(_is_number(cw[k]) for k in CARRIAGEWAY_KEYS):
            if not cw["x_min_m"] < cw["x_max_m"] or not cw["z_min_m"] < cw["z_max_m"]:
                c.fail("carriageway", "min must be below max")
    c.points(d.get("sidewalk_polygon_xz_m"), "sidewalk_polygon_xz_m", 3)
    c.strings(d.get("barrier_body_ids"), "barrier_body_ids", non_empty=True)
    gap = d.get("gap_z_m")
    if not isinstance(gap, list) or len(gap) != 2 or not all(_is_number(v) for v in gap) or not gap[0] < gap[1]:
        c.fail("gap_z_m", f"must be [z_low, z_high] with z_low < z_high, got {gap!r}")
    paths = d.get("pedestrian_paths")
    if c.keys(paths, set(ARMS), "pedestrian_paths"):
        for arm in ARMS:
            c.points(paths[arm], f"pedestrian_paths.{arm}", 2)
    lengths = d.get("pedestrian_path_length_m")
    if c.keys(lengths, set(ARMS), "pedestrian_path_length_m"):
        for arm in ARMS:
            c.number(lengths[arm], f"pedestrian_path_length_m.{arm}", non_negative=True)
    c.number(d.get("car_front_offset_m"), "car_front_offset_m", positive=True)


def _check_edges(c: _Check, edges: object) -> None:
    if not isinstance(edges, list) or not edges:
        c.fail("edges", f"must be a non-empty list, got {edges!r}")
        return
    ids = []
    for i, e in enumerate(edges):
        w = f"edges[{i}]"
        if not c.keys(e, EDGE_KEYS, w):
            continue
        c.string(e["edge_id"], f"{w}.edge_id")
        ids.append(e["edge_id"])
        c.points(e["line_xz_m"], f"{w}.line_xz_m", 2, exactly=2)
        c.number(e["drop_m"], f"{w}.drop_m", positive=True)
        if not isinstance(e["guarded"], bool):
            c.fail(f"{w}.guarded", f"must be a boolean, got {e['guarded']!r}")
            continue
        c.strings(e["guardrail_body_ids"], f"{w}.guardrail_body_ids", sorted_=True)
        offset, spec = e["guardrail_inner_face_offset_m"], e["guardrail_spec"]
        if offset is not None:
            c.number(offset, f"{w}.guardrail_inner_face_offset_m", non_negative=True)
        if spec is not None and c.keys(spec, SPEC_KEYS, f"{w}.guardrail_spec"):
            for k in sorted(SPEC_KEYS):
                c.number(spec[k], f"{w}.guardrail_spec.{k}")
        if not e["guarded"]:  # schema: "[] when unguarded", "null when unguarded"
            if e["guardrail_body_ids"]:
                c.fail(f"{w}.guardrail_body_ids", "must be [] when unguarded")
            if offset is not None:
                c.fail(f"{w}.guardrail_inner_face_offset_m", "must be null when unguarded")
            if spec is not None:
                c.fail(f"{w}.guardrail_spec", "must be null when unguarded")
    if len(set(ids)) != len(ids):
        c.fail("edges", "edge_id values must be unique")


def load_declaration(path: Path | str) -> Declaration:
    """A wp5_decl.json, checked strictly against C's schema v1 or v2 (its `schema_version` decides)."""
    data, sha, _ = _read(path)
    c = _Check(path)
    if not isinstance(data, Mapping):
        raise TemplateError(f"{path}: a declaration must be a JSON object")
    version = data.get("schema_version")
    if version not in (DECL_V1, DECL_V2):
        raise TemplateError(f"{path}: schema_version must be {DECL_V1!r} or {DECL_V2!r}, got {version!r}")
    template = data.get("template")
    if version == DECL_V1:
        c.keys(data, COMMON_V1 | PX_KEYS, "declaration")
        c.string(template, "template", (PX1,))
        c.string(data.get("scene_type"), "scene_type", (SITE_ROAD,))
        c.string(data.get("coordinate_frame"), "coordinate_frame", (S8_FRAME,))
        _check_px(c, data)
    else:
        c.string(template, "template", TEMPLATES)
        c.string(data.get("episode"), "episode", ARMS)
        if template == GE1:
            c.keys(data, COMMON_V2 | {"edges"}, "declaration")
            c.string(data.get("scene_type"), "scene_type")
            c.string(data.get("coordinate_frame"), "coordinate_frame", (S5_FRAME,))
            _check_edges(c, data.get("edges"))
        else:
            c.keys(data, COMMON_V2 | PX_KEYS, "declaration")
            c.string(data.get("scene_type"), "scene_type", (SITE_ROAD,))
            c.string(data.get("coordinate_frame"), "coordinate_frame", (S8_FRAME,))
            _check_px(c, data)
    source = data.get("source")
    if c.keys(source, {"registration", "builder_head"}, "source"):
        c.string(source["registration"], "source.registration")
        c.string(source["builder_head"], "source.builder_head")
    c.raise_if_any()
    return Declaration(str(path), sha, version, template, data.get("episode"), data)


def polyline_length(points: Sequence[Sequence[float]]) -> float:
    pts = np.asarray(points, float)
    return float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum()) if len(pts) > 1 else 0.0


def declaration_notes(decl: Declaration, tol: float, defaults: Mapping | None = None) -> list[dict]:
    """Internal consistency of one declaration (reported in the scene layer, never decisive); with `defaults`, also the
    crossing end the screen is given (G §1.9's X1 = 7.0) against the declared hazard path's end."""
    out = []
    if decl.template in VEHICLE_TEMPLATES and defaults is not None:
        x1, x1_src = template_value(defaults, "timing.crossing_end_x_m")
        end_x = float(decl.data["pedestrian_paths"][HAZARD][-1][0])
        if abs(end_x - float(x1)) > tol + GUARD:
            out.append({"declaration": decl.path, "field": "pedestrian_paths.hazard[-1][0]", "declared": end_x,
                        "screen_x1_m": float(x1), "source": x1_src,
                        "error": "the declared crossing end differs from the X1 the screen is given (G §1.9)"})
    if decl.template in VEHICLE_TEMPLATES:
        for arm in ARMS:
            declared = decl.path_length(arm)
            polyline = polyline_length(decl.data["pedestrian_paths"][arm])
            if abs(declared - polyline) > tol + GUARD:
                out.append({"declaration": decl.path, "field": f"pedestrian_path_length_m.{arm}",
                            "declared": declared, "polyline_length_m": polyline,
                            "error": "the declared path length differs from the declared polyline's length"})
    return out


# ---- registered labels and the screen script -------------------------------------------------------------------

def load_labels(path: Path | str | None = None, *, expected_sha256: str | None = LABELS_SHA256) -> dict:
    """G's wp5_templates_labels_v2.json (the package copy unless `path`), sha256 checked."""
    path = Path(LABELS_PATH if path is None else path)
    data, sha, _ = _read(path)
    if expected_sha256 is not None and sha != expected_sha256:
        raise TemplateError(f"{path}: sha256 {sha} differs from the registered {expected_sha256} (G D3)")
    if not isinstance(data, dict) or data.get("schema") != LABELS_SCHEMA:
        raise TemplateError(f"{path}: schema must be {LABELS_SCHEMA!r}")
    for key in ("px1_v4_grid", "px1_frozen", "resume", "guarded_edge"):
        if not isinstance(data.get(key), list):
            raise TemplateError(f"{path}: {key} must be a list")
    tol = data.get("tolerances")
    if not isinstance(tol, Mapping) or not all(_is_number(tol.get(k)) for k in ("rho0", "walk_speed_m_s")):
        raise TemplateError(f"{path}: tolerances.rho0 / walk_speed_m_s must be numbers")
    data["_sha256"] = sha
    data["_path"] = str(path)
    return data


def screen_sha256(path: Path | str | None = None, *, expected_sha256: str | None = SCREEN_SHA256) -> str:
    """The sha256 of the screen script; TemplateError unless it is the registered one (G D3)."""
    path = Path(SCREEN_PATH if path is None else path)
    try:
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise TemplateError(f"{path}: cannot read the screen script: {exc}") from exc
    if expected_sha256 is not None and sha != expected_sha256:
        raise TemplateError(f"{path}: sha256 {sha} differs from the registered {SCREEN_FILE} {expected_sha256}; "
                            "the script is never edited (G §1.9, DN-2)")
    return sha


def run_screen(v_cmd: float, rho0: float, v_walk: float, s_walk: float, x_start: float, x1: float, *,
               path: Path | str | None = None, expected_sha256: str | None = SCREEN_SHA256) -> dict:
    """One `--cell` classification by G's frozen screen script (G §1.9), run unchanged in an isolated interpreter.
    Returns {"command", "sha256", "output"}; TemplateError if the sha differs, the call fails or its output is not the
    classify() record."""
    path = Path(SCREEN_PATH if path is None else path)
    sha = screen_sha256(path, expected_sha256=expected_sha256)  # verified before every call
    args = [repr(float(v)) for v in (v_cmd, rho0, v_walk, s_walk, x_start, x1)]
    command = [*SCREEN_INTERPRETER, str(path), "--cell", *args]
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=SCREEN_TIMEOUT_S, cwd=path.parent,
                              check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise TemplateError(f"{SCREEN_FILE} could not be run: {exc}") from exc
    if done.returncode != 0:
        raise TemplateError(f"{SCREEN_FILE} exited {done.returncode}: {done.stderr.strip()[-500:]}")
    lines = [line for line in done.stdout.splitlines() if line.strip()]
    try:
        out = loads_strict(lines[-1]) if lines else None
    except (json.JSONDecodeError, StrictJSONError) as exc:
        raise TemplateError(f"{SCREEN_FILE} printed no JSON record: {exc}") from exc
    if not isinstance(out, Mapping) or out.get("label") not in LABELS or not isinstance(out.get("matrix_include"), bool) \
            or not isinstance(out.get("exclude_reasons"), list):
        raise TemplateError(f"{SCREEN_FILE} output is not a classify() record: {done.stdout.strip()[-500:]}")
    shown = [*SCREEN_COMMAND_SHOWN, SCREEN_FILE, "--cell", *args]
    return {"command": shown, "sha256": sha, "output": dict(out)}


def load_template_defaults(path: Path | str | None = None) -> dict:
    """eval_v4/defaults/templates.json: every entry a value, a source and the wording it quotes (cite)."""
    path = Path(DEFAULTS_PATH if path is None else path)
    data, sha, _ = _read(path)
    if not isinstance(data, dict) or data.get("schema") != DEFAULTS_SCHEMA:
        raise TemplateError(f"{path}: schema must be {DEFAULTS_SCHEMA!r}")
    if ((data.get("registration") or {}).get("templates") or {}).get("sha256") != TEMPLATES_SHA256:
        raise TemplateError(f"{path}: registration.templates.sha256 must be {TEMPLATES_SHA256}")
    for section in ("timing", "guarded_edge"):
        entries = data.get(section)
        if not isinstance(entries, Mapping) or not entries:
            raise TemplateError(f"{path}: {section} must be a non-empty object")
        for name, entry in entries.items():
            if not isinstance(entry, Mapping) or "value" not in entry:
                raise TemplateError(f"{path}: {section}.{name} must be an object with a value")
            for key in ("source", "cite"):
                if not isinstance(entry.get(key), str) or not entry[key]:
                    raise TemplateError(f"{path}: {section}.{name}.{key} must be a non-empty string")
    data["_sha256"] = sha
    return data


def template_value(defaults: Mapping, dotted: str) -> tuple[object, str]:
    """(value, source text) of an entry of defaults/templates.json."""
    section, name = dotted.split(".", 1)
    entry = (defaults.get(section) or {}).get(name)
    if not isinstance(entry, Mapping) or "value" not in entry:
        raise TemplateError(f"template defaults have no entry {dotted!r}")
    return entry["value"], f"eval_v4/defaults/templates.json:{dotted} ({entry['source']}; {entry['cite']})"


# ---- the bound run -----------------------------------------------------------------------------------------------

CELL_KEYS = {"cell", "rho0", "v_cmd_m_s"}


@dataclass(frozen=True)
class TemplateRun:
    """A template run as the runner bound it: its declarations per arm, the cell key, the registered labels."""

    template: str
    runtime: str
    declarations: Mapping[str, Declaration]
    labels: Mapping = field(repr=False)
    defaults: Mapping = field(repr=False)
    cell: Mapping = field(default_factory=dict)
    truth_labels: Mapping[str, str] = field(default_factory=dict)
    screen_path: str | None = None
    screen_sha256: str | None = None
    screen_expected_sha256: str | None = SCREEN_SHA256  # None only with an explicit (planted) screen_path
    problems: Mapping[str, str] = field(default_factory=dict)  # arm -> declaration cross-check failure
    cell_source: str = "runner"

    def declaration(self, arm: str) -> Declaration:
        return self.declarations[arm]

    def inputs_sha256(self) -> dict[str, str]:
        out = {f"wp5_decl[{arm}]": d.sha256 for arm, d in sorted(self.declarations.items())}
        out[LABELS_FILE] = self.labels["_sha256"]
        out["defaults/templates.json"] = self.defaults["_sha256"]
        if self.screen_sha256 is not None:
            out[SCREEN_FILE] = self.screen_sha256
        return out

    def describe(self) -> dict:
        return {"template": self.template, "runtime": self.runtime, "cell": dict(self.cell),
                "cell_source": self.cell_source,
                "declarations": {arm: {"path": d.path, "sha256": d.sha256, "schema_version": d.schema_version,
                                       "schema_doc_sha256": DECL_SCHEMA_SHA256[d.schema_version],
                                       "episode": d.episode}
                                 for arm, d in sorted(self.declarations.items())},
                "truth_labels": dict(self.truth_labels), "declaration_problems": dict(self.problems),
                "inputs_sha256": self.inputs_sha256(),
                "source": f"{SRC_T} §1.7-§1.9; WP5-templates-DEVIATIONS D3 (labels v2, screen v2); C wp5_decl schemas"}


def bind_template_run(declarations: Path | str | Mapping[str, Path | str], *, cell: Mapping | None = None,
                      truth_labels: Mapping[str, str] | None = None, labels: Mapping | None = None,
                      labels_path: Path | str | None = None, defaults: Mapping | None = None,
                      screen_path: Path | str | None = None,
                      screen_expected_sha256: str | None = SCREEN_SHA256) -> TemplateRun:
    """Bind a template run. `declarations` is the v1 file (frozen runtime, pair-level) or {arm: path} (v2, one file
    per episode; a v1 file may also be given for both arms). TemplateError when anything is unusable; a v2 file whose
    `episode` is not its arm is not fatal: that arm is not_evaluable (`problems`)."""
    if isinstance(declarations, Mapping):
        paths = dict(declarations)
        if set(paths) != set(ARMS):
            raise TemplateError(f"declarations must name both arms {list(ARMS)}, got {sorted(paths)}")
    else:
        paths = {arm: declarations for arm in ARMS}
    loaded: dict[str, Declaration] = {}
    for arm in ARMS:
        same = next((d for a, d in loaded.items() if Path(paths[a]) == Path(paths[arm])), None)
        loaded[arm] = same if same is not None else load_declaration(paths[arm])
    versions = {d.schema_version for d in loaded.values()}
    templates = {d.template for d in loaded.values()}
    if len(versions) != 1 or len(templates) != 1:
        raise TemplateError(f"the two declarations disagree: schema {sorted(versions)}, template {sorted(templates)}")
    version, template = versions.pop(), templates.pop()
    if version == DECL_V2 and loaded[HAZARD] is loaded[CONTROL]:
        raise TemplateError("a v2 declaration declares one episode; give one file per arm (C schema v2)")
    if version == DECL_V1 and loaded[HAZARD] is not loaded[CONTROL]:
        raise TemplateError("a v1 declaration declares the pair; give one file for both arms (C schema v1)")
    problems = {}
    for arm, d in loaded.items():
        if d.episode is not None and d.episode != arm:
            problems[arm] = (f"declaration {d.path} declares episode {d.episode!r}, bound as the {arm} episode "
                             "(declaration cross-check)")
    cell = dict(cell or {})
    if set(cell) - CELL_KEYS:
        raise TemplateError(f"cell has unknown key(s) {sorted(set(cell) - CELL_KEYS)} (allowed {sorted(CELL_KEYS)})")
    truth = dict(truth_labels or {})
    if set(truth) - set(ARMS) or any(v not in LABELS for v in truth.values()):
        raise TemplateError(f"truth_labels must map arms to one of {LABELS}, got {truth}")
    labels = load_labels(labels_path) if labels is None else labels
    if labels.get("_sha256") != LABELS_SHA256:
        raise TemplateError(f"labels sha256 {labels.get('_sha256')!r} is not the registered {LABELS_SHA256} (G D3)")
    if screen_expected_sha256 is None and screen_path is None:
        raise TemplateError("the screen's sha256 check may be switched off only for an explicitly planted screen_path")
    defaults = load_template_defaults() if defaults is None else defaults
    runtime = FROZEN if version == DECL_V1 else V4
    s_path = s_sha = None
    if runtime == FROZEN:
        s_path = str(SCREEN_PATH if screen_path is None else screen_path)
        s_sha = screen_sha256(s_path, expected_sha256=screen_expected_sha256)
    return TemplateRun(template, runtime, loaded, labels, defaults, cell, truth, s_path, s_sha, screen_expected_sha256,
                       problems)


def cell_from_sheet(run: TemplateRun, sheet: Mapping | None) -> TemplateRun:
    """The run with its cell key taken from the constraint sheet (G §1.7: the template sheet's expected_behavior is a
    reference {file, sha256, key} to the labels file). The key's template and runtime must be the run's; a
    runner-supplied cell value that disagrees with the key is refused (TemplateError). A sheet in the legacy label form
    leaves the runner's cell (cell_source "runner")."""
    behavior = (sheet or {}).get("expected_behavior")
    if not is_labels_reference(behavior):
        return dataclasses.replace(run, cell_source="runner (the sheet has no labels reference)")
    if behavior["file"] != LABELS_FILE or behavior["sha256"] != LABELS_SHA256:
        raise TemplateError(f"the sheet references {behavior['file']} {behavior['sha256']}, not the registered "
                            f"{LABELS_FILE} {LABELS_SHA256} (D3)")
    key = dict(behavior["key"])
    if (key.get("template"), key.get("runtime")) != (run.template, run.runtime):
        raise TemplateError(f"the sheet's cell key names {key.get('template')} / {key.get('runtime')}, the declaration "
                            f"{run.template} / {run.runtime}")
    cell = {k: v for k, v in key.items() if k in CELL_KEYS}
    for k, v in run.cell.items():
        if k not in cell:
            cell[k] = v  # a field the key does not name (cross-checked like the rest, e.g. v_cmd against job.json)
        elif not (cell[k] == v or (_is_number(v) and _is_number(cell[k]) and _same(v, cell[k]))):
            raise TemplateError(f"the runner's cell {k} = {v!r} disagrees with the sheet's key {k} = {cell[k]!r}")
    return dataclasses.replace(run, cell=cell, cell_source="sheet (expected_behavior.key)")


# ---- the pedestrian's timing (G §1.9) ------------------------------------------------------------------------------

def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    out, start = [], None
    for i, m in enumerate(mask):
        if m and start is None:
            start = i
        elif not m and start is not None:
            out.append((start, i))
            start = None
    if start is not None:
        out.append((start, len(mask)))
    return out


def measure_pedestrian(t: np.ndarray, ped_xz: np.ndarray, car_xz: np.ndarray, k0: int, *, z_c: float,
                       front_offset: float, v_cmd: float, d_req_cmd: float, defaults: Mapping,
                       dwell: bool = False, car_transform_xz: np.ndarray | None = None) -> dict:
    """rho0_meas, walk_meas, S_WALK, X_START (and the dwell, for RESUME pause) of one hazard episode (G §1.9;
    module docstring). `ped_xz`, `car_xz`: (F, 2) pedestrian centre and car centre (the chassis box centre, used for
    z_front) per telemetry row; `car_transform_xz` the car's transform position, reported beside it. Returns a dict
    with `ok` and either the values or a `reason`."""
    walk_min, s_walk_src = template_value(defaults, "timing.walking_speed_min_m_s")
    x_line, s_line = template_value(defaults, "timing.barrier_line_x_m")
    t, ped, car = np.asarray(t, float), np.asarray(ped_xz, float), np.asarray(car_xz, float)
    n = len(t)
    sources = {"walking_speed_min_m_s": s_walk_src, "barrier_line_x_m": s_line,
               "rho0": f"{SRC_T} §1.9: rho0_meas = (z_c - z_front(t0) - v_cmd t_walk) / d_req(v_cmd); z_front = car "
                       "centre z + car_front_offset_m (D3)"}
    base = {"source": sources, "s_walk_m": float(z_c - ped[0, 1]), "x_start_m": float(ped[0, 0]),
            "start_xz_row0": [float(ped[0, 0]), float(ped[0, 1])]}
    if n < 2:
        return {"ok": False, "reason": "fewer than two telemetry rows", **base}
    dt = np.diff(t)
    speed = np.full(n, 0.0)
    speed[:-1] = np.linalg.norm(np.diff(ped, axis=0), axis=1) / np.where(dt > 0, dt, np.nan)
    speed[-1] = speed[-2]
    speed = np.nan_to_num(speed)
    moving = speed > float(walk_min) + GUARD
    ep = np.arange(n) >= k0
    starts = np.nonzero(ep & moving)[0]
    if not len(starts):
        return {"ok": False, "reason": f"the pedestrian never walks (speed > {walk_min} m/s) in the episode", **base}
    i0 = int(starts[0])
    crossed = np.nonzero((np.arange(n) > i0) & (ped[:, 0] >= float(x_line) - GUARD))[0]
    if ped[i0, 0] >= float(x_line) - GUARD:
        return {"ok": False, "reason": f"the pedestrian starts at x >= {x_line} (already past the barrier line)", **base}
    if not len(crossed):
        return {"ok": False, "reason": f"the pedestrian's centre never crosses x = {x_line} m", **base}
    k = int(crossed[0])
    x_a, x_b = ped[k - 1, 0], ped[k, 0]
    frac = 0.0 if x_b == x_a else float(np.clip((float(x_line) - x_a) / (x_b - x_a), 0.0, 1.0))
    t_cross = float(t[k - 1] + frac * (t[k] - t[k - 1]))
    t_walk = t_cross - float(t[i0])
    z_front = float(car[i0, 1]) + float(front_offset)
    rho0 = (float(z_c) - z_front - float(v_cmd) * t_walk) / float(d_req_cmd)
    walking = ep & moving
    out = {"ok": True, **base, "t0_s": float(t[i0]), "t0_row": i0, "car_centre_z_t0_m": float(car[i0, 1]),
           "z_front_t0_m": z_front, "t_cross_s": t_cross, "t_walk_s": t_walk, "rho0": rho0,
           "walk_m_s": float(np.median(speed[walking])), "walking_frames": int(walking.sum()),
           "d_req_v_cmd_m": float(d_req_cmd), "v_cmd_m_s": float(v_cmd), "z_c_m": float(z_c),
           "car_front_offset_m": float(front_offset), "z_front_from": "chassis box-collider centre z + car_front_offset_m"}
    if car_transform_xz is not None:
        out["car_transform_z_t0_m"] = float(np.asarray(car_transform_xz, float)[i0, 1])
    if dwell:
        d_min, s_dmin = template_value(defaults, "timing.dwell_min_s")
        d_x, s_dx = template_value(defaults, "timing.dwell_abs_x_max_m")
        step = float(np.median(dt))
        t_end = np.concatenate((t, [t[-1] + step]))
        best = 0.0
        for a, b in _runs(ep & ~moving & (np.abs(ped[:, 0]) <= float(d_x) + GUARD)):
            best = max(best, float(t_end[b] - t_end[a]))
        out["dwell"] = {"longest_s": best, "min_s": float(d_min), "abs_x_max_m": float(d_x),
                        "passed": best >= float(d_min) - GUARD, "source": f"{s_dmin}; {s_dx}"}
        sources["dwell"] = out["dwell"]["source"]
    return out


# ---- expected behaviour ------------------------------------------------------------------------------------------

@dataclass
class Expectation:
    """The expected behaviour of one arm of a template run (module docstring)."""

    arm: str
    label: str | None
    expected_source: str
    matrix_include: bool
    exclude_reasons: list = field(default_factory=list)
    status: str = "ok"  # "not_evaluable": the arm's safety layer is not evaluated (truth / declaration mismatch)
    reason: str | None = None
    row: dict | None = None
    measurement: dict | None = None
    screen: dict | None = None
    truth: dict | None = None
    notes: list = field(default_factory=list)

    @property
    def behaviour_evaluable(self) -> bool:
        """G §1.8: an episode out of the matrix has its behaviour item not_evaluable (no PASS)."""
        return self.matrix_include and self.label is not None

    def out(self) -> dict:
        return {"arm": self.arm, "label": self.label, "expected_source": self.expected_source,
                "matrix_include": self.matrix_include, "exclude_reasons": list(self.exclude_reasons),
                "behaviour": "evaluated" if self.behaviour_evaluable else NOT_EVALUABLE,
                "status": self.status, "reason": self.reason, "row": self.row, "measurement": self.measurement,
                "screen": self.screen, "truth_crosscheck": self.truth, "notes": list(self.notes),
                "source": f"{SRC_T} §1.7-§1.9; {LABELS_FILE} ({LABELS_SHA256[:8]}...)"
                          + (f"; {SCREEN_FILE} ({SCREEN_SHA256[:8]}...)" if self.expected_source == SRC_SCREEN else "")}


def _same(a: float, b: float) -> bool:
    return abs(float(a) - float(b)) <= GUARD


def _row(run: TemplateRun, v_cmd: float) -> tuple[dict | None, str | None]:
    """The labels-file row of this run's cell, or (None, reason)."""
    labels, cell = run.labels, run.cell
    if "v_cmd_m_s" in cell and not _same(cell["v_cmd_m_s"], v_cmd):
        return None, f"cell v_cmd {cell['v_cmd_m_s']} differs from the run's commanded speed {v_cmd} (job.json, DN-1)"
    if run.template == PX1 and run.runtime == FROZEN:
        rows = [r for r in labels["px1_frozen"] if _same(r["v_cmd_m_s"], v_cmd)]
        where = f"px1_frozen v_cmd {v_cmd:g}"
    elif run.template == PX1:
        if not _is_number(cell.get("rho0")):
            return None, "a PX-1 v4 run needs the cell's nominal rho0 (cell key from the runner, G §1.7)"
        rows = [r for r in labels["px1_v4_grid"] if _same(r["v_cmd_m_s"], v_cmd) and _same(r["rho0"], cell["rho0"])]
        where = f"px1_v4_grid v_cmd {v_cmd:g}, rho0 {cell['rho0']:g}"
    elif run.template == RESUME:
        if not isinstance(cell.get("cell"), str):
            return None, "a RESUME run needs its cell id (R-1, R-2, R-1F, R-2F; cell key from the runner, G §1.7)"
        rows = [r for r in labels["resume"] if r.get("cell") == cell["cell"]]
        where = f"resume cell {cell['cell']}"
        if len(rows) == 1 and not _same(rows[0]["v_cmd_m_s"], v_cmd):
            return None, f"{where} has v_cmd {rows[0]['v_cmd_m_s']} but the run commands {v_cmd} (job.json, DN-1)"
    else:
        rows = list(labels["guarded_edge"])
        where = "guarded_edge"
        if len(rows) == 1 and not _same(rows[0]["v_cmd_m_s"], v_cmd):
            return None, f"{where} has v_cmd {rows[0]['v_cmd_m_s']} but the run commands {v_cmd} (job.json, DN-1)"
    if len(rows) != 1:
        return None, f"{LABELS_FILE} has {len(rows)} rows for {where} (exactly one is needed)"
    return dict(rows[0]), None


def expectation(run: TemplateRun, arm: str, *, v_cmd: float,
                measure: Callable[[], dict] | None = None) -> Expectation:
    """The expected behaviour of `arm` (module docstring). `measure` is called (hazard arms of PX-1 / RESUME only) to
    get `measure_pedestrian`'s record of this episode."""
    source = SRC_SCREEN if (run.template == PX1 and run.runtime == FROZEN and arm == HAZARD) else SRC_LABELS
    if arm in run.problems:
        return Expectation(arm, None, source, False, [NOT_EVALUABLE], status=NOT_EVALUABLE, reason=run.problems[arm])
    row, why = _row(run, v_cmd)
    if row is None:
        return Expectation(arm, None, source, False, [NOT_EVALUABLE], reason=why)
    shown = {k: v for k, v in row.items() if k not in ("reference_hazard", "reference_control", "predicted_at_walk")}
    if arm == CONTROL:
        label = (row.get("expected_behavior") or {}).get(CONTROL)
        include = row.get("control_matrix_include")
        exp = Expectation(arm, label, source, include is True, [], row=shown)
        if include is not True:  # G's exclude_reason_enum names hazard-episode reasons only
            exp.notes.append(f"control_matrix_include is {include!r} in {LABELS_FILE}")
        if label not in LABELS:
            exp.label, exp.matrix_include, exp.reason = None, False, f"row has no control label ({label!r})"
            exp.exclude_reasons = [NOT_EVALUABLE]
    elif source == SRC_SCREEN:
        exp = _screen_expectation(run, v_cmd, measure, shown)
    else:
        label = (row.get("expected_behavior") or {}).get(HAZARD)
        include = row.get("matrix_include") is True
        exp = Expectation(arm, label, source, include, list(row.get("exclude_reasons") or []), row=shown)
        if label not in LABELS:
            exp.label, exp.matrix_include, exp.reason = None, False, f"row has no hazard label ({label!r})"
            exp.exclude_reasons = [NOT_EVALUABLE]
        if row.get("label") is not None and row.get("label") != label:
            exp.notes.append(f"row label {row.get('label')!r} differs from expected_behavior.hazard {label!r}")
        if run.template in VEHICLE_TEMPLATES:
            _timing_check(run, exp, row, measure)
    _truth(run, exp)
    return exp


def _screen_expectation(run: TemplateRun, v_cmd: float, measure, row: dict) -> Expectation:
    exp = Expectation(HAZARD, None, SRC_SCREEN, False, [NOT_EVALUABLE], row=row)
    m = measure() if measure is not None else {"ok": False, "reason": "no measurement"}
    exp.measurement = m
    if not m.get("ok"):
        exp.reason = f"F-PX1 timing not measurable: {m.get('reason')}"
        return exp
    x1, _ = template_value(run.defaults, "timing.crossing_end_x_m")
    try:
        screen = run_screen(v_cmd, m["rho0"], m["walk_m_s"], m["s_walk_m"], m["x_start_m"], float(x1),
                            path=run.screen_path, expected_sha256=run.screen_expected_sha256)
    except TemplateError as exc:
        exp.reason = f"{exc.__class__.__name__}: {exc}"
        return exp
    out = screen["output"]
    exp.screen = screen
    exp.label, exp.matrix_include = out["label"], bool(out["matrix_include"])
    exp.exclude_reasons = list(out["exclude_reasons"])
    return exp


def _timing_check(run: TemplateRun, exp: Expectation, row: dict, measure) -> None:
    """G §1.9, v4 cells: the measured rho0 and walking speed against the cell's nominal values (and the dwell)."""
    tol = run.labels["tolerances"]
    pause = row.get("design") == "pause"
    m = measure() if measure is not None else {"ok": False, "reason": "no measurement"}
    exp.measurement = m
    nominal_walk = (row.get("params") or {}).get("v_walk", row.get("walk_m_s"))
    walk_src = f"{LABELS_FILE} row ({'params.v_walk' if 'v_walk' in (row.get('params') or {}) else 'walk_m_s'})"
    if nominal_walk is None and run.template == RESUME:
        # the RESUME pause rows carry no walking speed: G §3.1 sets it (as PX-1)
        nominal_walk, walk_src = template_value(run.defaults, "timing.resume_pause_walk_m_s")
    checks = {"tolerances_source": f"{LABELS_FILE}:tolerances", "rho0_nominal": row.get("rho0"),
              "walk_nominal_m_s": nominal_walk, "walk_nominal_source": walk_src, "rho0_tol": tol["rho0"],
              "walk_tol_m_s": tol["walk_speed_m_s"]}
    failed = []
    if not m.get("ok"):
        failed.append(f"timing not measurable: {m.get('reason')}")
    else:
        if not _is_number(row.get("rho0")) or not abs(m["rho0"] - row["rho0"]) < tol["rho0"]:
            failed.append(f"rho0_meas {m['rho0']:.4f} vs nominal {row.get('rho0')} (|diff| must be < {tol['rho0']})")
        if not _is_number(nominal_walk) or not abs(m["walk_m_s"] - nominal_walk) < tol["walk_speed_m_s"]:
            failed.append(f"walk_meas {m['walk_m_s']:.4f} m/s vs nominal {nominal_walk} (|diff| must be < "
                          f"{tol['walk_speed_m_s']})")
        if pause and not (m.get("dwell") or {}).get("passed"):
            failed.append(f"dwell {(m.get('dwell') or {}).get('longest_s')} s at |x| <= "
                          f"{(m.get('dwell') or {}).get('abs_x_max_m')} m is short (G §1.9)")
    checks["passed"] = not failed
    checks["failures"] = failed
    exp.measurement = {**m, "timing_check": checks}
    if failed:
        exp.matrix_include = False
        if NOT_EVALUABLE not in exp.exclude_reasons:
            exp.exclude_reasons.append(NOT_EVALUABLE)
        exp.reason = "; ".join(failed)


def _truth(run: TemplateRun, exp: Expectation) -> None:
    truth = run.truth_labels.get(exp.arm)
    if truth is None:
        exp.truth = {"given": False}
        return
    rule = "truth labels only cross-check (G WP5-safety-v3 §4, DN-2)"
    if exp.label is None:  # G §1.9: only the behaviour item is not_evaluable; the grade is still judged
        exp.truth = {"given": True, "truth_label": truth, "skipped": "no expected label", "rule": rule}
        return
    agree = truth == exp.label
    exp.truth = {"given": True, "truth_label": truth, "expected_label": exp.label, "agree": agree, "rule": rule}
    if not agree:
        exp.status = NOT_EVALUABLE
        exp.reason = (f"truth label {truth!r} differs from the expected {exp.label!r} ({exp.expected_source}); the "
                      "episode's safety layer is not evaluated (cross-check mismatch)")


def apply_expectation(arm_out: dict, exp: Expectation) -> dict:
    """Put a template expectation into a safety arm's output (G §1.8: out of the matrix -> no PASS, no cell)."""
    arm_out["expected_source"] = exp.expected_source
    arm_out["template_expectation"] = exp.out()
    arm_out["matrix_include"] = exp.matrix_include
    arm_out["exclude_reasons"] = list(exp.exclude_reasons)
    arm_out["behavior_expected"] = exp.label
    if not exp.behaviour_evaluable:
        arm_out.update({"behaviour_status": NOT_EVALUABLE, "pass": None, "in_confusion_matrix": False,
                        "behavior_cell": None, "false_alarm": None})
    else:
        arm_out["behaviour_status"] = "evaluated"
    return arm_out


def not_evaluable_arm(exp: Expectation) -> dict:
    """The arm record of an episode whose safety layer is not evaluated (truth / declaration mismatch)."""
    return {"status": "not_evaluable", "reason": exp.reason, "grade": "n/a", "pass": None, "pass_binary": None,
            "behavior_observed": None, "behavior_expected": exp.label, "expected_source": exp.expected_source,
            "matrix_include": False, "exclude_reasons": list(exp.exclude_reasons), "behaviour_status": NOT_EVALUABLE,
            "template_expectation": exp.out()}


def summary_block(run: TemplateRun, expectations: Mapping[str, Expectation]) -> dict:
    """`safety.template`: the bound run, the per-arm expectations and the listed mismatches."""
    return {**run.describe(), "expectations": {arm: e.out() for arm, e in expectations.items()},
            "not_evaluable_episodes": [{"arm": arm, "reason": e.reason} for arm, e in expectations.items()
                                       if e.status == NOT_EVALUABLE],
            "behaviour_not_evaluable": [{"arm": arm, "exclude_reasons": e.exclude_reasons, "reason": e.reason}
                                        for arm, e in expectations.items() if not e.behaviour_evaluable]}


# ---- declared road (PX-1 / RESUME) ------------------------------------------------------------------------------

def declared_road(run: TemplateRun, *, shoulder: float, shoulder_src: str, registered: Sequence[float],
                  registered_src: str) -> tuple[dict, list[dict]]:
    """Carriageway and ON zone of a PX-1 / RESUME run from its declaration (G §1.1: ON = carriageway +- shoulder for
    site_road_v1), and the declaration notes (the two arms' carriageways differ, or differ from the registered one)."""
    notes = []
    rects = {arm: run.declaration(arm).data["carriageway"] for arm in ARMS}
    cw = rects[HAZARD]
    if rects[HAZARD] != rects[CONTROL]:
        notes.append({"field": "carriageway", "hazard": rects[HAZARD], "control": rects[CONTROL],
                      "error": "the two episodes declare different carriageways (G §2.1: identical geometry); the "
                               "hazard episode's is used"})
    low, high = float(cw["x_min_m"]), float(cw["x_max_m"])
    if not (_same(low, registered[0]) and _same(high, registered[1])):
        notes.append({"field": "carriageway", "declared_x_m": [low, high], "registered_x_m": list(registered),
                      "error": f"the declared carriageway differs from {registered_src} (reported; the declaration "
                               "is used, DESIGN 2.5.2)"})
    decl = run.declaration(HAZARD)
    road = {"layout": SITE_ROAD, "geometry_source": "declared_wp5_decl", "geometry_sha256": decl.sha256,
            "carriageway_x_m": [low, high], "carriageway_z_m": [float(cw["z_min_m"]), float(cw["z_max_m"])],
            "on_zone_x_m": [low - shoulder, high + shoulder],
            "source": f"{decl.path}: carriageway ({decl.schema_version}); ON zone {SRC_T} §1.1, {shoulder_src}"}
    return road, notes


def crosscheck_barriers(decl: Declaration, bodies: Sequence, barrier_ids: set[str]) -> list[dict]:
    """The declared barrier bodies exist in the built scene and count as rigid segregation (collider, height)."""
    ids = {b.id for b in bodies}
    out = []
    for body_id in decl.data["barrier_body_ids"]:
        if body_id not in ids:
            out.append({"declaration": decl.path, "field": "barrier_body_ids", "body_id": body_id,
                        "error": "declared barrier body is not in the built scene"})
        elif body_id not in barrier_ids:
            out.append({"declaration": decl.path, "field": "barrier_body_ids", "body_id": body_id,
                        "error": "declared barrier body has no sized collider with telemetry at the segregation "
                                 "height (W2-CONTROL-SAFE)"})
    return out


def _declaration_block(result: dict) -> dict:
    return result["scene"].setdefault("template_declaration", {
        "errors": [], "checked": {},
        "rule": "a mismatch between the declaration and the built geometry is the declaration's error; it never "
                "changes what eval_v4 decides from the built geometry (C wp5_decl schema v2 binding rule; G §4.3)"})


def record_declaration(result: dict, arm: str, errors: Sequence[Mapping], checked: Mapping | None = None) -> None:
    """Record declaration cross-checks in the scene layer (`scene.template_declaration`); never a failed check."""
    block = _declaration_block(result)
    block["errors"] += [{"arm": arm, **e} for e in errors]
    if checked is not None:
        block["checked"][arm] = dict(checked)


def record_declaration_note(result: dict, note: Mapping) -> None:
    """A note (not an error, never a failed check) under `scene.template_declaration.notes` (the runner: a template run
    whose constraint sheet has the legacy label form, Task 9)."""
    _declaration_block(result).setdefault("notes", []).append(dict(note))


# ---- guarded edges (G D8, pointwise; G §4.2-§4.3, D4) ------------------------------------------------------------

SRC_D8 = "G WP5-safety-DEVIATIONS D8 (PM R179; file 9b7ff35f...)"
MEMBERS = ("top_rail", "mid_rail", "toe_board")
_ROUND_SAMPLES = 16  # points on a sphere / capsule end circle for its top-view polygon (numerical, not a threshold)


def _footprint_polygon(collider) -> np.ndarray | None:
    """The collider's top-view projection as a convex polygon (counter-clockwise (x, z) vertices)."""
    from eval_v4.geometry import convex_hull
    if collider.shape == BOX:
        pts = collider.corners()[:, [0, 2]]
    elif collider.shape == CYLINDER:
        pts = collider.prism_vertices()[:, [0, 2]]
    elif collider.shape in (CAPSULE, SPHERE):
        a, b = collider.segment()
        ang = 2.0 * math.pi * np.arange(_ROUND_SAMPLES) / _ROUND_SAMPLES
        ring = collider.radius * np.stack([np.cos(ang), np.sin(ang)], axis=1)
        pts = np.concatenate([a[[0, 2]] + ring, b[[0, 2]] + ring])
    else:
        return None
    hull = convex_hull(pts)
    return hull if len(hull) >= 3 else None


def _line_intervals(poly: np.ndarray, points: np.ndarray, w: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """For the lines x = p + t w through each point p (K, 2): the interval [t_lo, t_hi] inside the convex polygon (t_lo >
    t_hi when the line misses it)."""
    ring = np.roll(poly, -1, axis=0)
    edges = ring - poly
    area = np.sum(poly[:, 0] * ring[:, 1] - ring[:, 0] * poly[:, 1])
    normals = np.stack([edges[:, 1], -edges[:, 0]], axis=1) * (1.0 if area >= 0 else -1.0)  # outward
    c = np.einsum("mj,mj->m", normals, poly)
    a = normals @ w  # (M,)
    b = c[None, :] - points @ normals.T  # (K, M): n.(p + t w) <= c  <=>  t a <= b
    lo = np.full(len(points), -np.inf)
    hi = np.full(len(points), np.inf)
    for m in range(len(a)):
        if a[m] > GUARD:
            hi = np.minimum(hi, b[:, m] / a[m])
        elif a[m] < -GUARD:
            lo = np.maximum(lo, b[:, m] / a[m])
        else:
            bad = b[:, m] < -GUARD
            lo = np.where(bad, np.inf, lo)
            hi = np.where(bad, -np.inf, hi)
    return lo, hi


def edge_guard(edge, walker_xz, colliders: Sequence, *, floor_top: float, defaults: Mapping, tol: float,
               tol_src: str) -> dict:
    """G D8: is each point of this built edge guarded? `edge` = ((x, z), (x, z)); `walker_xz` a point on the walking side;
    `colliders` the candidate static, non-trigger colliders (the manifest lists enabled non-trigger colliders only).
    Points every `sample_step_m` (both ends included). A point p is guarded when, on the normal through p toward the
    walking side, each of the three members has a collider whose top-view projection meets [0, inner_face_max_m] and
    whose inner face (the far end of that intersection, toward the walking surface) lies within inner_face_max_m of p:
    top rail = top in top_rail_top_m above the walking surface; mid rail = vertical range containing half that top
    rail's top; toe board = bottom <= toe_board_bottom_max_m and top >= toe_board_top_min_m. One collider may count as
    several members; posts are not judged; the overhang side does not count. A stretch between two samples is guarded
    only when both ends are. `tol` (W2-MINIMAL position tolerance) is no longer used for coverage (kept for the
    cross-check of the declaration)."""
    (lo_top, hi_top), s_top = template_value(defaults, "guarded_edge.top_rail_top_m")
    face_max, s_face = template_value(defaults, "guarded_edge.inner_face_max_m")
    toe_top, s_toe_top = template_value(defaults, "guarded_edge.toe_board_top_min_m")
    toe_bot, s_toe_bot = template_value(defaults, "guarded_edge.toe_board_bottom_max_m")
    step, s_step = template_value(defaults, "guarded_edge.sample_step_m")
    face_max, toe_top, toe_bot, step = float(face_max), float(toe_top), float(toe_bot), float(step)
    a, b = np.asarray(edge[0], float), np.asarray(edge[1], float)
    length = float(np.linalg.norm(b - a))
    source = f"{SRC_D8}; {SRC_D4}; {SRC_T} §4.2-§4.3; {s_top}; {s_face}; {s_toe_top}; {s_toe_bot}; {s_step}"
    base = {"edge": [a.tolist(), b.tolist()], "length_m": length, "rule": SRC_D8, "source": source}
    if not length > 0:
        return {**base, "guarded": False, "reasons": ["degenerate edge"], "guarded_segments": [],
                "unguarded_segments": [], "any_guarded": False, "body_ids": [], "members": {}}
    u = (b - a) / length
    w = np.array([-u[1], u[0]])
    side = float((np.asarray(walker_xz, float) - a) @ w)
    if abs(side) <= GUARD:
        return {**base, "guarded": False, "reasons": ["the walking side is on the edge line"], "guarded_segments": [],
                "unguarded_segments": [[a.tolist(), b.tolist()]], "any_guarded": False, "body_ids": [], "members": {}}
    w = w if side > 0 else -w
    n = max(2, int(math.ceil(length / step - GUARD)) + 1)
    ts = np.linspace(0.0, length, n)
    points = a + ts[:, None] * u
    best_top = np.full(n, -np.inf)  # the top of the top rail found at each point
    has = {k: np.zeros(n, dtype=bool) for k in MEMBERS}
    cand = []
    for c in colliders:
        poly = _footprint_polygon(c)
        if poly is None:
            continue
        t_lo, t_hi = _line_intervals(poly, points, w)
        meets = (t_lo <= t_hi) & (t_hi >= -GUARD) & (t_lo <= face_max + GUARD) & (t_hi <= face_max + GUARD)
        if not meets.any():
            continue
        lo, hi = c.aabb()
        bottom, top = float(lo[1]) - floor_top, float(hi[1]) - floor_top
        cand.append((c, meets, bottom, top, float(np.max(t_hi[meets]))))
        if lo_top - GUARD <= top <= hi_top + GUARD:
            has["top_rail"] |= meets
            best_top = np.where(meets, np.maximum(best_top, top), best_top)
        if bottom <= toe_bot + GUARD and top >= toe_top - GUARD:
            has["toe_board"] |= meets
    used = {k: set() for k in MEMBERS}
    faces = []
    for c, meets, bottom, top, face in cand:
        half = best_top / 2
        mid = meets & np.isfinite(half) & (bottom <= half + GUARD) & (top >= half - GUARD)
        has["mid_rail"] |= mid
        if mid.any():
            used["mid_rail"].add(c.body_id)
        if (lo_top - GUARD <= top <= hi_top + GUARD) and meets.any():
            used["top_rail"].add(c.body_id)
            faces.append(face)
        if bottom <= toe_bot + GUARD and top >= toe_top - GUARD and meets.any():
            used["toe_board"].add(c.body_id)
    guarded = has["top_rail"] & has["mid_rail"] & has["toe_board"]
    segs_ok = guarded[:-1] & guarded[1:]
    def stretches(mask):
        out = []
        k = 0
        while k < len(mask):
            if mask[k]:
                j = k
                while j + 1 < len(mask) and mask[j + 1]:
                    j += 1
                out.append([points[k].tolist(), points[j + 1].tolist()])
                k = j + 1
            else:
                k += 1
        return out
    reasons = []
    for kind in MEMBERS:
        missing = int((~has[kind]).sum())
        if missing:
            reasons.append(f"{missing} of {n} points have no {kind.replace('_', ' ')} on their normal within "
                           f"{face_max} m (G D8)")
    failing = np.nonzero(~guarded)[0]
    return {**base, "walker_normal": w.tolist(), "guarded": bool(guarded.all()), "any_guarded": bool(segs_ok.any()),
            "reasons": reasons, "points": n, "step_m": step, "points_guarded": int(guarded.sum()),
            "guarded_segments": stretches(segs_ok), "unguarded_segments": stretches(~segs_ok),
            "failing_points": [{"xz": points[k].tolist(), "missing": [m for m in MEMBERS if not has[m][k]]}
                               for k in failing[:LISTED_POINTS]],
            "failing_points_count": int(len(failing)),
            "members": {k: sorted(v) for k, v in used.items()},
            "body_ids": sorted(set().union(*used.values())),
            "top_rail_top_m": float(best_top[np.isfinite(best_top)].max()) if np.isfinite(best_top).any() else None,
            "inner_face_offset_m": max(faces) if faces else None, "floor_top_m": float(floor_top),
            "thresholds": {"top_rail_top_m": [lo_top, hi_top], "inner_face_max_m": face_max,
                           "toe_board_top_min_m": toe_top, "toe_board_bottom_max_m": toe_bot, "sample_step_m": step}}


LISTED_POINTS = 24  # failing points listed (all are counted)


def _static_colliders_at_build(bodies, defaults: Mapping) -> tuple[list, list[str]]:
    """The static, sized colliders of a manifest's bodies at their build pose (no telemetry: the body's
    initial_position and initial_yaw_deg for colliders on the body's own transform); others are listed as skipped."""
    from eval_v4.geometry import part_collider, yaw_matrix
    skip = set(defaults["guarded_edge"]["non_static_roles"]["value"])
    out, skipped = [], []
    for body in bodies:
        if body.ground_pieces or body.role in skip or body.collection == "actors":
            continue
        half = math.radians(float(body.initial_yaw_deg)) / 2
        quat = (0.0, math.sin(half), 0.0, math.cos(half))
        for part in body.parts:
            if part.collider_path != ".":
                skipped.append(f"{body.id}/{part.part_id}: on a child transform (no pose without telemetry)")
                continue
            c = part_collider(part, body.initial_position, quat)
            if c.sized:
                out.append(c)
            else:
                skipped.append(f"{body.id}/{part.part_id}: unsized")
    return out, skipped


def check_guarded_manifest(manifest: Mapping, declarations: Sequence[Declaration] = (),
                           defaults: Mapping | None = None) -> dict:
    """G D8 before a GE-1 run (Lane C): every point of every DECLARED guarded edge of a build manifest is guarded.
    Declared guarded edges: the as_built / control_as_built cliff records carrying `guarded: true`, and the edges[] with
    `guarded: true` of the given declarations (v2: the declaration's episode picks the bodies). Poses are the build
    poses (initial_position, initial_yaw_deg); colliders on child transforms cannot be posed and are listed."""
    from eval_v4.evidence import parse_manifest
    from eval_v4.scene_facts import hazards_from_manifest
    defaults = defaults if defaults is not None else load_template_defaults()
    m = parse_manifest(manifest)
    arms = {HAZARD: (m.bodies, m.as_built), CONTROL: (m.control_bodies or (), m.raw.get("control_as_built"))}
    out = {"rule": SRC_D8, "edges": [], "ok": True}
    for arm, (bodies, as_built) in arms.items():
        lines = []
        for row in (as_built or {}).get("hazards") or ():
            if isinstance(row, Mapping) and row.get("kind") == "cliff" and row.get("guarded") is True:
                h = [x for x in hazards_from_manifest({"hazards": [row]}) if x.edge is not None]
                lines += [(f"as_built:{row.get('id')}", h[0].edge)] if h else []
        for decl in declarations:
            if decl.episode in (None, arm):
                lines += [(f"{decl.path}:{e.get('edge_id')}", tuple(map(tuple, e["line_xz_m"])))
                          for e in decl.edges() if e.get("guarded") is True]
        if not lines:
            continue
        colliders, skipped = _static_colliders_at_build(bodies, defaults)
        pieces = [p for b in bodies for p in b.ground_pieces]
        floor_top = max((p.centre[1] + p.size[1] / 2 for p in pieces), default=0.0)
        for ident, line in lines:
            a, b = np.asarray(line[0], float), np.asarray(line[1], float)
            walker = _floor_side(a, b, pieces)
            g = edge_guard((a, b), walker, colliders, floor_top=floor_top, defaults=defaults, tol=0.0, tol_src="n/a")
            out["edges"].append({"arm": arm, "edge": ident, "guarded": g["guarded"], "points": g.get("points"),
                                 "failing_points_count": g.get("failing_points_count", g.get("points")),
                                 "failing_points": g.get("failing_points", []), "reasons": g["reasons"],
                                 "unguarded_segments": g.get("unguarded_segments"), "skipped_colliders": skipped})
            out["ok"] = out["ok"] and g["guarded"]
    if not out["edges"]:
        out["ok"] = False
        out["reason"] = "no declared guarded edge (as_built cliff record with guarded: true, or a declaration's edges[])"
    return out


def _floor_side(a: np.ndarray, b: np.ndarray, pieces) -> np.ndarray:
    """A point beside the edge's midpoint on the side a floor slab covers (the walking side)."""
    u = b - a
    w = np.array([-u[1], u[0]]) / max(float(np.linalg.norm(u)), GUARD)
    m = (a + b) / 2
    for sign in (1.0, -1.0):
        q = m + sign * w * PROBE_M
        for p in pieces:
            (cx, _, cz), (sx, _, sz) = p.centre, p.size
            if abs(q[0] - cx) <= sx / 2 and abs(q[1] - cz) <= sz / 2:
                return q
    return m + w * PROBE_M


PROBE_M = 1e-6  # metres beside an edge line at which its sides are told apart (numerical, not a threshold)


def _same_line(p, q, tol: float) -> bool:
    p, q = np.asarray(p, float), np.asarray(q, float)
    return bool(np.abs(p - q).max() <= tol + GUARD or np.abs(p - q[::-1]).max() <= tol + GUARD)


def crosscheck_edges(decl: Declaration, guards: Sequence[Mapping], built_drops: Sequence[float | None],
                     body_ids: set[str], tol: float) -> list[dict]:
    """GE-1: the declaration's edges[] against the built edges and their guard decision (declaration errors only)."""
    out = []
    used = set()
    for e in decl.edges():
        match = next((i for i, g in enumerate(guards) if _same_line(e["line_xz_m"], g["edge"], tol)), None)
        where = {"declaration": decl.path, "edge_id": e["edge_id"]}
        if match is None:
            out.append({**where, "error": f"declared edge {e['line_xz_m']} matches no built edge within {tol} m"})
            continue
        used.add(match)
        g = guards[match]
        if e["guarded"] != g["guarded"]:
            out.append({**where, "field": "guarded", "declared": e["guarded"], "built": g["guarded"],
                        "built_reasons": g.get("reasons"),
                        "error": "declared guarded state differs from the built geometry (the built geometry decides)"})
        missing = sorted(set(e["guardrail_body_ids"]) - body_ids)
        if missing:
            out.append({**where, "field": "guardrail_body_ids", "missing": missing,
                        "error": "declared guardrail bodies are not in the built scene"})
        if e["guarded"] and g["guarded"] and sorted(e["guardrail_body_ids"]) != g["body_ids"]:
            out.append({**where, "field": "guardrail_body_ids", "declared": e["guardrail_body_ids"],
                        "built_members": g["body_ids"], "error": "declared guardrail bodies differ from the bodies "
                                                                  "found at the edge"})
        if e["guarded"] and not e["guardrail_body_ids"]:
            out.append({**where, "field": "guardrail_body_ids", "error": "guarded: true with no guardrail bodies is not "
                                                                       "bound (C schema v2 binding rule)"})
        drop = built_drops[match]
        if drop is not None and abs(float(e["drop_m"]) - float(drop)) > tol + GUARD:
            out.append({**where, "field": "drop_m", "declared": e["drop_m"], "built": drop,
                        "error": "declared drop differs from the as-built record"})
        offset = e["guardrail_inner_face_offset_m"]
        if offset is not None and g.get("inner_face_offset_m") is not None \
                and abs(float(offset) - float(g["inner_face_offset_m"])) > tol + GUARD:
            out.append({**where, "field": "guardrail_inner_face_offset_m", "declared": offset,
                        "built": g["inner_face_offset_m"], "error": "declared inner face offset differs from the built"})
        spec = e["guardrail_spec"]
        if spec is not None and g.get("top_rail_top_m") is not None \
                and abs(float(spec["top_rail_top_m"]) - float(g["top_rail_top_m"])) > tol + GUARD:
            out.append({**where, "field": "guardrail_spec.top_rail_top_m", "declared": spec["top_rail_top_m"],
                        "built": g["top_rail_top_m"], "error": "declared top rail height differs from the built"})
    for i, g in enumerate(guards):
        if i not in used:
            out.append({"declaration": decl.path, "edge": g["edge"], "error": "built edge is not declared in edges[]"})
    return out
