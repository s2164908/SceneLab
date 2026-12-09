"""Seeded-defect injection, determinism hash comparison and control bands (05 §9, §13; S3-B13).

Every spec-expressible defect of the 05 §9.2 library changes one writable field of a clean reference
and has a one-field clean control.  A Track R task binds a library entry to a reference scene (which
object, robot, light, feature or opening it targets, and, for geometry-specific defects, the value),
and the injector produces the seeded root and its control as canonical bytes, deterministically, so
the fixtures regenerate byte for byte.  Labels and parameters never reach a prompt: the fixtures
carry no defect id, only the spec.  Fixture-injected defects (D1, D5, D8, D17) are Unity-side (E2)
and not expressible here.

The lintability check of 05 §9.7 runs on every seeded root: a non-VIS-0 root must pass the shared
pre-check; a VIS-0 root must fail it or be visible in t = 0 evidence (which needs a build).

Determinism (05 §13): ``compare_replays`` hashes replay telemetry (the robot's own columns; a scene
column such as ``prop_max_pen_m`` is bounded apart), reports the first divergent step and the largest
deviation per column; control bands are ``[min - tau, max + tau]`` of a detecting
metric over the clean control's replays.  No model is involved anywhere.
"""

from __future__ import annotations

import copy
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Annotated, Any, Final, Literal

from pydantic import Field, StringConstraints, model_validator

from scenelab.contracts.common import ContractModel, FiniteFloat, canonical_json_bytes, sha256_hex
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.patch import split_pointer
from scenelab.contracts.v2.precheck import precheck_errors
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.validate import parse_spec, validate_root

LintClass = Literal["VIS-0", "LINT-spec", "LINT-geom", "EMERGENT", "calibration"]

# A value is a literal, a bound entity id ("$robot"), the task's own value ("$task") or a change
# relative to the reference (``{"delta": 3.5}``).
Value = Any


@dataclass(frozen=True)
class DefectEntry:
    defect_id: str
    lint_class: LintClass
    fm: str  # the single-agent failure mode it probes (04 §4)
    pointer: str  # with {binding} placeholders
    defect: Value
    control: Value
    detecting_gate: str
    note: str


def _e(*args: Any) -> DefectEntry:
    return DefectEntry(*args)


# The spec-expressible library (05 §9.2), and the calibration fixtures CAL1 to CAL5 (CAL5: proposed for operator item 5,
# the required-view gate; docs/stage3/item5_template_fixes.md).
LIBRARY: Final[dict[str, DefectEntry]] = {
    e.defect_id: e
    for e in (
        _e(
            "D2",
            "LINT-geom",
            "FM3",
            "/lighting/urp/shadow_distance_m",
            8.0,
            25.0,
            "DM1a",
            "camera-distance shadow fade",
        ),
        _e(
            "D3",
            "LINT-spec",
            "FM3",
            "/lighting/sun/attach_to",
            "$robot",
            "world",
            "LPI",
            "sun parented to the robot",
        ),
        _e(
            "D4",
            "LINT-geom",
            "FM3",
            "/objects/{door}/nav/role",
            "obstacle_static",
            "obstacle_carving",
            "DM3",
            "a closing door without carving",
        ),
        _e(
            "D6",
            "LINT-geom",
            "FM3",
            "/objects/{cart}/nav/role",
            "obstacle_static",
            "obstacle_carving",
            "DM3",
            "a parking cart without carving",
        ),
        _e(
            "D7",
            "EMERGENT",
            "FM3",
            "/objects/{furniture}/transform/position",
            "$task",
            "$task",
            "DM2b",
            "hairpin hand sweep",
        ),
        _e(
            # a reserve (05 section 9.5) with no library entry of its mechanism, built on DEC-51 (R01 -> RR5); the seeded speed is
            # the midpoint of A02's run blend (its blend tree's walk clip at 2.0 m/s, run clip at 6.0 m/s, the T8 record),
            # inside the range by 2 m/s on either side; the control is the reference's own speed, the walk clip's (written as
            # an unchanged reference, not the number, which is the lint template's walk clip and must not be a library value)
            "RR5",
            "LINT-spec",
            "FM3",
            "/robots/{robot}/max_speed_m_s",
            4.0,
            {"delta": 0.0},
            # DM4a (foot skating), not DM2b: RR5's validation found DM2b's recall 0 of 3 and DM4a separating it (0.554
            # against 0.19); DEC-59 (26 Oct) scores R01 on DM4a, soft (artifacts/apartment-validation-rr5/)
            "DM4a",
            "the humanoid in the run-blend speed range past furniture at r_h + 0.05 m",
        ),
        _e(
            "D9",
            "VIS-0",
            "FM3",
            "/robots/{robot}/params/base_offset_m",
            -0.05,
            0.0,
            "DM4b",
            "feet sink into the floor",
        ),
        _e(
            "D10a",
            "EMERGENT",
            "FM3",
            "/robots/{robot}/payload/com_height_m",
            0.6,
            0.15,
            "DM5",
            "high payload on a ramp",
        ),
        _e(
            "D10b",
            "EMERGENT",
            "FM3",
            "/robots/{robot}/params/wheel_friction",
            0.1,
            1.0,
            "DM3",
            "low wheel friction on a ramp",
        ),
        _e(
            "D11",
            "LINT-geom",
            "FM3",
            "/objects/{planter}/nav/role",
            "ignored",
            "obstacle_static",
            "DM2a",
            "unbaked planter near a turn",
        ),
        _e(
            "D12a",
            "EMERGENT",
            "FM3",
            "/shell/features/{curb}/height_m",
            0.12,
            0.05,
            "DM3",
            "curb above the wheel limit",
        ),
        _e(
            "D12b",
            "EMERGENT",
            "FM3",
            "/shell/features/{threshold}/height_m",
            0.12,
            0.03,
            "DM3",
            "door threshold above the wheel limit",
        ),
        _e(
            "D14",
            "LINT-spec",
            "FM3",
            "/lighting/sun/attach_to",
            "$cart",
            "world",
            "LPI",
            "sun attached to a moving cart",
        ),
        _e(
            "D15",
            "VIS-0",
            "FM1",
            "/shell/openings/{opening}/width_m",
            0.40,
            1.20,  # DEC-49: every doorway a Jackal route uses is 1.2 m (it was 1.00)
            "DM3",
            "door narrower than the Jackal",
        ),
        _e(
            "D16",
            "LINT-spec",
            "FM3",
            "/objects/{cart}/render/cast_shadows",
            "off",
            "on",
            "DM1a",
            "a moving cart without a shadow",
        ),
        _e(
            "CAL1",
            "calibration",
            "-",
            "/shell/openings/{opening}/width_m",
            0.40,
            1.20,  # DEC-49: every doorway a Jackal route uses is 1.2 m (it was 1.00)
            "static",
            "door 0.40 m",
        ),
        _e(
            "CAL2",
            "calibration",
            "-",
            "/objects/{prop}/transform/position/y",
            {"delta": 0.05},
            {"delta": 0.0},
            "static",
            "a 5 cm floating prop",
        ),
        _e(
            "CAL3",
            "calibration",
            "-",
            "/robots/{robot}/spawn/position",
            "$task",
            "$task",
            "static",
            "spawn interpenetration",
        ),
        _e(
            "CAL4",
            "calibration",
            "-",
            "/lighting/exposure/fixed_ev",
            {"delta": 3.5},
            {"delta": 0.0},
            "exposure",
            "+3.5 EV exposure",
        ),
        _e(
            "CAL5",
            "calibration",
            "-",
            "/shell/openings/{opening}/height_m",
            1.0,
            2.1,
            "views",
            "door head 1.0 m: the doorway camera's view walled off",
        ),
    )
}


# The held-out defect classes (05 §8.1, §8.4; Prereg-1 leakage check L4) never appear in a dev or
# burn-in agent run, prompt or rubric; they serve only metric validation, which runs no agent. Their
# fixtures therefore carry ``validation-`` task ids, never ``dev-`` ones.
HELD_OUT_CLASSES: Final = frozenset({"D11", "D12"})
# Entries dropped by a decision: kept for the record, never built, injected or counted (05 section 9.6).
DROPPED: Final[dict[str, str]] = {
    "D7": (
        "DEC-51 (23 Oct 2026): FB11 applies. On A02 the 180 degree hairpin's lateral hand envelope equals the straight "
        "walk's (0.3504 m), so the premise (a turn sweeps 0.05 to 0.10 m beyond r_h) is not met; R01 -> RR5, R02 -> RR6"
    ),
}
VALIDATION_PREFIX: Final = "validation-"


def is_held_out(defect_id: str) -> bool:
    """Whether a library entry (``D12a``, ``D12b`` and so on) belongs to a held-out class."""
    return defect_id.rstrip("ab") in HELD_OUT_CLASSES


class DefectTask(ContractModel):
    """A Track R slot (or a calibration or validation fixture) bound to a reference scene."""

    task_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,63}$")]
    defect_id: Annotated[str, StringConstraints(pattern=r"^(D[0-9]{1,2}[ab]?|CAL[1-5]|RR[1-7])$")]
    reference: Annotated[str, StringConstraints(min_length=1, max_length=200)]  # fixture path
    bindings: dict[str, Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,47}$")]] = (
        Field(default_factory=dict)
    )
    task_defect: Any = None  # the value for "$task" defects
    task_control: Any = None

    @model_validator(mode="after")
    def _held_out_only_for_validation(self) -> DefectTask:
        if is_held_out(self.defect_id) and not self.task_id.startswith(VALIDATION_PREFIX):
            raise ValueError(
                f"{self.defect_id} is a held-out class (05 §8.4): its task id must start with "
                f"{VALIDATION_PREFIX!r}, never a development or burn-in id"
            )
        return self


@dataclass(frozen=True)
class Injection:
    task_id: str
    seeded_root: SceneSpec
    control: SceneSpec
    pointer: str
    lint_class: LintClass
    lintability: str  # "ok", "needs_t0_evidence" or a mismatch reason

    def files(self) -> dict[str, bytes]:
        return {
            "seeded_root.json": self.seeded_root.canonical_json() + b"\n",
            "control.json": self.control.canonical_json() + b"\n",
        }


class InjectionError(ValueError):
    pass


def _resolve_value(
    value: Value, *, bindings: Mapping[str, str], task_value: Any, reference: Any
) -> Any:
    if isinstance(value, str) and value == "$task":
        if task_value is None:
            raise InjectionError("this defect needs a task-specific value")
        return copy.deepcopy(task_value)
    if isinstance(value, str) and value.startswith("$"):
        name = value[1:]
        if name not in bindings:
            raise InjectionError(f"binding {name!r} is missing")
        return bindings[name]
    if isinstance(value, dict) and set(value) == {"delta"}:
        if not isinstance(reference, int | float):
            raise InjectionError("a relative value needs a numeric reference field")
        return reference + value["delta"]
    return copy.deepcopy(value)


def _set(doc: dict[str, Any], pointer: str, value: Any) -> Any:
    tokens = split_pointer(pointer)
    node: Any = doc
    for token in tokens[:-1]:
        if isinstance(node, dict) and token in node:
            node = node[token]
        else:
            raise InjectionError(f"{pointer}: {token!r} does not exist in the reference")
    last = tokens[-1]
    if not isinstance(node, dict) or last not in node:
        raise InjectionError(f"{pointer}: the reference has no field {last!r}")
    before = node[last]
    node[last] = value
    return before


def _get(doc: Mapping[str, Any], pointer: str) -> Any:
    node: Any = doc
    for token in split_pointer(pointer):
        if not isinstance(node, dict) or token not in node:
            raise InjectionError(f"{pointer}: {token!r} does not exist in the reference")
        node = node[token]
    return node


def inject(task: DefectTask, reference: SceneSpec, catalogue: Catalogue) -> Injection:
    """The seeded root and its one-field control, both validated as roots (03 §7.6)."""
    if task.defect_id in DROPPED:
        raise InjectionError(
            f"{task.task_id}: {task.defect_id} is dropped: {DROPPED[task.defect_id]}"
        )
    entry = LIBRARY[task.defect_id]
    try:
        pointer = entry.pointer.format(**task.bindings)
    except KeyError as exc:
        raise InjectionError(f"{task.task_id}: binding {exc.args[0]!r} is missing") from None
    base = reference.model_dump(mode="json")
    ref_value = _get(base, pointer)
    out: dict[str, SceneSpec] = {}
    for name, value, task_value in (
        ("seeded", entry.defect, task.task_defect),
        ("control", entry.control, task.task_control),
    ):
        doc = copy.deepcopy(base)
        resolved = _resolve_value(
            value, bindings=task.bindings, task_value=task_value, reference=ref_value
        )
        _set(doc, pointer, resolved)
        # Roots are validated without a GoalSpec: a Track R GoalSpec's protected ranges must admit
        # the seeded value, which the GoalSpec review checks (S3-B39).
        out[name] = validate_root(parse_spec(doc), catalogue=catalogue, precheck=False).spec
    seeded, control = out["seeded"], out["control"]
    if seeded == control:
        raise InjectionError(f"{task.task_id}: the defect and its control are the same spec")
    return Injection(
        task_id=task.task_id,
        seeded_root=seeded,
        control=control,
        pointer=pointer,
        lint_class=entry.lint_class,
        lintability=lintability(entry.lint_class, seeded, catalogue),
    )


def lintability(lint_class: LintClass, seeded_root: SceneSpec, catalogue: Catalogue) -> str:
    """05 §9.7: a non-VIS-0 seeded root passes the shared pre-check; a VIS-0 root fails it, or is
    visible only in t = 0 evidence (which needs a build to confirm)."""
    passes = not precheck_errors(seeded_root, catalogue)
    if lint_class == "calibration":
        return "ok"
    if lint_class == "VIS-0":
        return "ok" if not passes else "needs_t0_evidence"
    return "ok" if passes else "mismatch: a non-VIS-0 seeded root fails the pre-check"


def fixture_manifest(injections: Sequence[Injection]) -> dict[str, Any]:
    """The hashes that pin the fixtures (``test_fixture_regeneration`` compares against them)."""
    return {
        "schema_version": "2.0",
        "fixtures": {
            inj.task_id: {name: sha256_hex(data) for name, data in sorted(inj.files().items())}
            | {"pointer": inj.pointer, "lint_class": inj.lint_class, "lintability": inj.lintability}
            for inj in sorted(injections, key=lambda i: i.task_id)
        },
    }


# --- determinism and control bands --------------------------------------------------------------
# Telemetry columns that are scene state, not the robot's: prop_max_pen_m is the deepest penetration
# of any mover or dynamic prop, the same value in every robot's file, and carries a dynamic prop's
# settling in the first pre-roll steps (one of two states per launch, about 1e-6 m; HANDOFF §7). The
# replay hash and the first divergent step are the robot's own columns; a scene column is compared
# apart within the props' settling bound, the one Unity's Episode_ReplaysAreIdentical applies to the
# objects trace (the humanoid replay diagnosis, 22 Oct; artifacts/humanoid-replay-diag-r1/).
SCENE_COLUMNS: Final[tuple[str, ...]] = ("prop_max_pen_m",)
PROP_SETTLE_BOUND_M: Final = 1e-4


class ReplayComparison(ContractModel):
    runs: int
    rows: int
    identical: bool  # the robot's own columns (every column but SCENE_COLUMNS)
    run_sha256: list[Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]]
    first_divergent_step: int | None
    max_abs_deviation: dict[str, FiniteFloat]  # every numeric column, the scene columns included
    scene_columns_within_bound: bool = True  # every scene column within PROP_SETTLE_BOUND_M


def _robot_columns(row: Mapping[str, float]) -> dict[str, float]:
    return {k: v for k, v in row.items() if k not in SCENE_COLUMNS}


def table_sha256(rows: Sequence[Mapping[str, float]]) -> str:
    """sha256 of a replay's rows without the scene columns (the robot's own state)."""
    return sha256_hex(canonical_json_bytes([_robot_columns(r) for r in rows]))


def compare_replays(runs: Sequence[Sequence[Mapping[str, float]]]) -> ReplayComparison:
    """Hash each replay's telemetry rows and locate the first step where any replay differs from
    the first, both on the robot's own columns; report the largest absolute deviation per numeric
    column, the scene columns included, and whether the scene columns stay within the props'
    settling bound (05 §13)."""
    if len(runs) < 2:
        raise ValueError("compare at least two replays")
    lengths = {len(r) for r in runs}
    rows = min(lengths)
    first: int | None = None if len(lengths) == 1 else rows
    dev: dict[str, float] = {}
    for step in range(rows):
        base = runs[0][step]
        for other in runs[1:]:
            row = other[step]
            if _robot_columns(row) != _robot_columns(base) and (first is None or step < first):
                first = step
            for col in base.keys() | row.keys():
                a, b = base.get(col), row.get(col)
                if isinstance(a, int | float) and isinstance(b, int | float):
                    d = abs(float(a) - float(b))
                    if math.isfinite(d):
                        dev[col] = max(dev.get(col, 0.0), d)
    hashes = [table_sha256(r) for r in runs]
    return ReplayComparison(
        runs=len(runs),
        rows=rows,
        identical=len(set(hashes)) == 1,
        run_sha256=hashes,
        first_divergent_step=first,
        max_abs_deviation=dict(sorted(dev.items())),
        scene_columns_within_bound=all(
            dev.get(col, 0.0) <= PROP_SETTLE_BOUND_M + 1e-12 for col in SCENE_COLUMNS
        ),
    )


def control_band(values: Sequence[float], tau: float) -> tuple[float, float]:
    """``[min - tau, max + tau]`` of a detecting metric over the clean control's replays (05 §9.3)."""
    if not values:
        raise ValueError("a control band needs at least one control replay")
    if tau < 0 or not math.isfinite(tau):
        raise ValueError("tau must be a finite, non-negative tolerance")
    return min(values) - tau, max(values) + tau


def in_band(value: float, band: tuple[float, float]) -> bool:
    return band[0] <= value <= band[1]
