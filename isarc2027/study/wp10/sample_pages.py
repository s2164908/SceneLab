"""WP10 page sampler (Lane D): the scene pages of the expert form, WP10-expert-v1 section 3.

    uv run python -m study.wp10.sample_pages --renders FILE --verdicts FILE \
        --pages-out F1 --sealed-out F2 --registration-sha256 HEX --sampler-commit SHA \
        --created "$(date)"

Two input files, built after the registration is frozen (W10-1), keep the verdicts away from D
(W10-2).  The renders file is built by D and holds no verdict: every candidate run pre-rendered
and leak-scanned before the draw.  The verdicts file is built by A / the PM.  The PM runs this
script: it joins the two files by run_id (both sides must list exactly the same runs), checks
the population sizes, draws, and writes two files, refusing to overwrite either.
`key_pages.json` is what D may see to build the materials (run, anchor and window, files, and
the sha256 of the renders file; no page kind, stratum or verdict), `key_sealed.json` is for the
PM only (it also records the sha256 of both input files).

Sampling rules (all section numbers are WP10-expert-v1):
- seed "20261120"; every ordering is ascending sha256 hex of a UTF-8 string, one of exactly four
  strings: f"20261120:{run_id}" (inside the P, N and hazard strata), f"20261120:repeat:{run_id}",
  f"20261120:order:{page_id}" (page_id = run_id, or f"{run_id}:repeat" for the repeat page) (3.1);
- population = evaluable candidates; eval_v4 `not_evaluable` and runs with no recorded execution
  are counted and left out; `infeasible_for_robot` counts as not passed (3.2); the table must
  hold 108 `old_run` rows and one `wp1_parent` row for each of the 8 base tasks;
- disagreement pages: layer P (verify_v3 pass, eval_v4 not) then layer N (the reverse), up to 3
  each, the other layer filling up to 6 in total when one is short (3.3 steps 1-3);
- regular pages: site runs (task_id starts with "i27-"), not a disagreement, anchor not
  midpoint, stratified by the nearest hazard at t* (people_vehicle, edge, water; ties in that
  order), taken round-robin until 9 distinct scenes (3.3 step 4); one block (task_id, run_seed)
  is used at most once; a candidate that cannot be rendered is skipped and logged (3.5);
- one repeat page: the selected regular page with the smallest repeat hash (3.3 step 5);
- page order: order hash, first page regular, repeat page ranked among the M order hashes and
  moved until it is not page 1 and at least 4 pages from its original (3.4);
- sealed counts: `over_cap` per disagreement layer = layer size minus the pages taken from it
  (3.3); `order_moves` = |final position - r| on the repeat page, null on every other page (3.4);
- no page at all (M = 0): nothing is written.

Renders file (`wp10-renders/v1`; every key is required, unknown keys are errors, so a verdict
cannot get in):

    {"schema": "wp10-renders/v1", "rows": [row, ...]}

    row = {
      "run_id": str, "task_id": str, "run_seed": int,        # block key = (task_id, run_seed)
      "population": "old_run" | "wp1_parent",
      "execution_role": "selected" | "final" | "gen0" | null,   # null: no recorded execution
      "anchor_rule": "closest" | "midpoint",
      "t_star_s": number | null,                # null iff midpoint (the sampler takes the middle)
      "episode_start_s": number, "episode_end_s": number,
      "hazard_distances_m": {"people_vehicle": n|null, "edge": n|null, "water": n|null},
                            # distances at t*; all null iff midpoint
      "render_status": "ok" | "render_failed" | "leak_scan_failed",
      "render_sha256": {"image_a": hex64, "image_b": hex64, "image_c": hex64, "clip": hex64}
                       | null                                   # non-null iff render_status ok
    }

With `execution_role` null the seven keys from `anchor_rule` on must be null.

Verdicts file (`wp10-verdicts/v1`; every key is required, unknown keys are errors):

    {"schema": "wp10-verdicts/v1",
     "wp1_parent_verify_v3_source": {"filename": str, "sha256": hex64} | null,
     "eval_v4_json_dir": str,
     "rows": [row, ...]}

    row = {
      "run_id": str, "population": "old_run" | "wp1_parent",
      "verify_v3_verdict": "pass" | "fail" | null,          # null only on the two excluded kinds
      "eval_v4_overall": "pass" | "fail" | "infeasible_for_robot" | "not_evaluable"
                         | "no_recorded_execution",
      "eval_v4_json_sha256": hex64 | null,                  # null only for no_recorded_execution
      "eval_v4_disagreement_layer": null | ["scene" | "execution" | "safety", ...],  # description
      "telemetry_behaviour_label": str | null                # description
    }

A row with eval_v4_overall `not_evaluable` or `no_recorded_execution` is not a candidate: its
disagreement layer and label must be null.  `wp1_parent_verify_v3_source` must be given iff some
row has population `wp1_parent`.  `no_recorded_execution` and a null `execution_role` go
together.  Population and run_id must agree in the two files.
"""

import argparse
import hashlib
import json
import math
import os
import re
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

SEED = "20261120"
RENDERS_SCHEMA = "wp10-renders/v1"
VERDICTS_SCHEMA = "wp10-verdicts/v1"

LAYER_QUOTA = 3  # P and N: 3 each before the filling
DISAGREEMENT_CAP = 6
TARGET_SCENES = 9
HAZARD_ORDER = ("people_vehicle", "edge", "water")  # stratum order, and the tie order
CLIP_BEFORE_S = 5.0
CLIP_AFTER_S = 3.0
CLIP_S = CLIP_BEFORE_S + CLIP_AFTER_S
MIN_REPEAT_GAP = 4
EVAL_LAYERS = ("scene", "execution", "safety")  # eval_v4 `layers` keys, canonical order
RENDER_FILES = (  # row key -> file name pattern; kk = page_no, two digits (section 2)
    ("image_a", "p{kk}_a.png"),
    ("image_b", "p{kk}_b.png"),
    ("image_c", "p{kk}_c.png"),
    ("clip", "clip_{kk}.mp4"),
)

POPULATIONS = ("old_run", "wp1_parent")
# 3.2: the 108 dev-set runs, and the unmutated WP1 parents: one run of each of the 8 base tasks.
EXPECTED_OLD_RUNS = 108
PARENT_TASKS = (
    "i27-s2-w1",
    "i27-s5-w1",
    "i27-s8-w1",
    "s31-c2",
    "s31-c5",
    "s31-c6",
    "s31-c7",
    "s31-c8",
)
EXECUTION_ROLES = ("selected", "final", "gen0")
VERDICTS = ("pass", "fail")
EVALUABLE_OVERALL = ("pass", "fail", "infeasible_for_robot")
EXCLUDED_OVERALL = ("not_evaluable", "no_recorded_execution")
ANCHOR_RULES = ("closest", "midpoint")
RENDER_STATUSES = ("ok", "render_failed", "leak_scan_failed")

RENDERS_TOP_KEYS = ("schema", "rows")
VERDICTS_TOP_KEYS = ("schema", "wp1_parent_verify_v3_source", "eval_v4_json_dir", "rows")
EXECUTION_KEYS = (  # null together when there is no recorded execution
    "anchor_rule",
    "t_star_s",
    "episode_start_s",
    "episode_end_s",
    "hazard_distances_m",
    "render_status",
    "render_sha256",
)
RENDERS_ROW_KEYS = (
    "run_id",
    "task_id",
    "run_seed",
    "population",
    "execution_role",
    *EXECUTION_KEYS,
)
VERDICTS_ROW_KEYS = (
    "run_id",
    "population",
    "verify_v3_verdict",
    "eval_v4_overall",
    "eval_v4_json_sha256",
    "eval_v4_disagreement_layer",
    "telemetry_behaviour_label",
)
HEX64 = re.compile(r"[0-9a-f]{64}")
HEX40 = re.compile(r"[0-9a-f]{40}")


class CandidateTableError(ValueError):
    """An input file does not match its schema, or the two files do not fit together."""


class NoPagesError(ValueError):
    """The draw gave no scene page at all (M = 0)."""


class OutputExistsError(OSError):
    """An output path is already taken (or both outputs are the same path)."""


# --------------------------------------------------------------------------------------------
# hashes (section 3.1: these four strings and no others)


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def order_hash(run_id: str) -> str:
    """Inside the P, N and hazard strata."""
    return _sha256_text(f"{SEED}:{run_id}")


def repeat_hash(run_id: str) -> str:
    return _sha256_text(f"{SEED}:repeat:{run_id}")


def page_order_hash(page_id: str) -> str:
    return _sha256_text(f"{SEED}:order:{page_id}")


# --------------------------------------------------------------------------------------------
# the two input files: strict loading, then the join


@dataclass(frozen=True)
class Candidate:
    """One run, renders and verdicts joined."""

    run_id: str
    task_id: str
    run_seed: int
    population: str
    execution_role: str | None
    verify_v3_verdict: str | None
    eval_v4_overall: str
    eval_v4_json_sha256: str | None
    eval_v4_disagreement_layer: tuple[str, ...] | None
    telemetry_behaviour_label: str | None
    anchor_rule: str | None
    t_star_s: float | None  # the middle of the episode for a midpoint anchor
    episode_start_s: float | None
    episode_end_s: float | None
    hazard_distances_m: Mapping[str, float | None] | None
    render_status: str | None
    render_sha256: Mapping[str, str] | None

    @property
    def evaluable(self) -> bool:
        return self.eval_v4_overall in EVALUABLE_OVERALL

    @property
    def block(self) -> tuple[str, int]:
        return (self.task_id, self.run_seed)

    @property
    def verify_passed(self) -> bool:
        return self.verify_v3_verdict == "pass"

    @property
    def eval_passed(self) -> bool:
        return self.eval_v4_overall == "pass"  # infeasible_for_robot counts as not passed

    @property
    def disagreement_layer(self) -> str | None:
        """P (verify_v3 pass, eval_v4 not), N (verify_v3 fail, eval_v4 pass), else None."""
        if not self.evaluable or self.verify_passed == self.eval_passed:
            return None
        return "P" if self.verify_passed else "N"

    @property
    def hazard_family(self) -> str | None:
        """Kind of the nearest hazard at t*; equal distances go people_vehicle, edge, water."""
        if self.hazard_distances_m is None:
            return None
        known = [
            (self.hazard_distances_m[k], i, k)
            for i, k in enumerate(HAZARD_ORDER)
            if self.hazard_distances_m[k] is not None
        ]
        return min(known)[2] if known else None

    @property
    def closest_distance_m(self) -> float | None:
        if self.hazard_distances_m is None:
            return None
        known = [d for d in self.hazard_distances_m.values() if d is not None]
        return min(known) if known else None

    @property
    def is_site_run(self) -> bool:
        return self.task_id.startswith("i27-")


@dataclass(frozen=True)
class RenderRow:
    """A row of the renders file (D's): no verdict anywhere."""

    run_id: str
    task_id: str
    run_seed: int
    population: str
    execution_role: str | None
    anchor_rule: str | None
    t_star_s: float | None
    episode_start_s: float | None
    episode_end_s: float | None
    hazard_distances_m: Mapping[str, float | None] | None
    render_status: str | None
    render_sha256: Mapping[str, str] | None


@dataclass(frozen=True)
class VerdictRow:
    run_id: str
    population: str
    verify_v3_verdict: str | None
    eval_v4_overall: str
    eval_v4_json_sha256: str | None
    eval_v4_disagreement_layer: tuple[str, ...] | None
    telemetry_behaviour_label: str | None


@dataclass(frozen=True)
class Renders:
    rows: tuple[RenderRow, ...]


@dataclass(frozen=True)
class Verdicts:
    wp1_parent_verify_v3_source: Mapping[str, str] | None
    eval_v4_json_dir: str
    rows: tuple[VerdictRow, ...]


@dataclass(frozen=True)
class CandidateTable:
    wp1_parent_verify_v3_source: Mapping[str, str] | None
    eval_v4_json_dir: str
    rows: tuple[Candidate, ...]


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    out: dict = {}
    for key, value in pairs:
        if key in out:
            raise CandidateTableError(f"duplicate key {key!r} in the JSON text")
        out[key] = value
    return out


def _reject_constant(name: str) -> None:
    raise CandidateTableError(f"{name} is not allowed in the input files")


def parse_json(data: bytes, name: str = "input") -> object:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CandidateTableError(f"{name} is not UTF-8: {exc}") from exc
    try:
        return json.loads(
            text, object_pairs_hook=_reject_duplicate_keys, parse_constant=_reject_constant
        )
    except json.JSONDecodeError as exc:
        raise CandidateTableError(f"{name} is not valid JSON: {exc}") from exc
    except CandidateTableError as exc:
        raise CandidateTableError(f"{name}: {exc}") from exc


def _fail(where: str, message: str) -> CandidateTableError:
    return CandidateTableError(f"{where}: {message}")


def _check_keys(obj: object, keys: Sequence[str], where: str) -> dict:
    if not isinstance(obj, dict):
        raise _fail(where, f"expected an object, got {type(obj).__name__}")
    unknown = sorted(set(obj) - set(keys))
    if unknown:
        raise _fail(where, f"unknown field(s) {unknown}")
    missing = [k for k in keys if k not in obj]
    if missing:
        raise _fail(where, f"missing field(s) {missing}")
    return obj


def _string(value: object, where: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise _fail(
            where, f"expected a non-empty string without surrounding whitespace, got {value!r}"
        )
    return value


def _choice(value: object, choices: Sequence[str], where: str) -> str:
    if not isinstance(value, str) or value not in choices:
        raise _fail(where, f"expected one of {list(choices)}, got {value!r}")
    return value


def _hex64(value: object, where: str) -> str:
    if not isinstance(value, str) or not HEX64.fullmatch(value):
        raise _fail(where, f"expected 64 lowercase hex characters, got {value!r}")
    return value


def _number(value: object, where: str, *, minimum: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise _fail(where, f"expected a finite number, got {value!r}")
    if minimum is not None and value < minimum:
        raise _fail(where, f"expected a number >= {minimum}, got {value!r}")
    return float(value)


def _parse_distances(value: object, where: str) -> dict[str, float | None]:
    obj = _check_keys(value, HAZARD_ORDER, where)
    return {
        k: None if obj[k] is None else _number(obj[k], f"{where}.{k}", minimum=0.0)
        for k in HAZARD_ORDER
    }


def _parse_render_sha(value: object, where: str) -> dict[str, str]:
    obj = _check_keys(value, [k for k, _ in RENDER_FILES], where)
    return {k: _hex64(obj[k], f"{where}.{k}") for k, _ in RENDER_FILES}


def _parse_layers(value: object, where: str) -> tuple[str, ...] | None:
    if value is None:
        return None
    if not isinstance(value, list) or not value:
        raise _fail(where, f"expected null or a non-empty list of layers, got {value!r}")
    layers = [_choice(v, EVAL_LAYERS, f"{where}[{i}]") for i, v in enumerate(value)]
    if layers != sorted(set(layers), key=EVAL_LAYERS.index):
        raise _fail(where, f"layers must be distinct and in the order {list(EVAL_LAYERS)}")
    return tuple(layers)


def _parse_run_id_and_population(row: dict, where: str) -> tuple[str, str]:
    return (
        _string(row["run_id"], f"{where}.run_id"),
        _choice(row["population"], POPULATIONS, f"{where}.population"),
    )


def _parse_render_row(raw: object, where: str) -> RenderRow:
    row = _check_keys(raw, RENDERS_ROW_KEYS, where)
    run_id, population = _parse_run_id_and_population(row, where)
    task_id = _string(row["task_id"], f"{where}.task_id")
    run_seed = row["run_seed"]
    if isinstance(run_seed, bool) or not isinstance(run_seed, int):
        raise _fail(f"{where}.run_seed", f"expected an integer, got {run_seed!r}")
    role = row["execution_role"]
    if role is None:  # no recorded execution: nothing to anchor or render
        for key in EXECUTION_KEYS:
            if row[key] is not None:
                raise _fail(f"{where}.{key}", "must be null when execution_role is null")
        return RenderRow(
            run_id, task_id, run_seed, population, None, None, None, None, None, None, None, None
        )
    _choice(role, EXECUTION_ROLES, f"{where}.execution_role")

    anchor = _choice(row["anchor_rule"], ANCHOR_RULES, f"{where}.anchor_rule")
    start = _number(row["episode_start_s"], f"{where}.episode_start_s")
    end = _number(row["episode_end_s"], f"{where}.episode_end_s")
    if not end > start:
        raise _fail(where, f"episode_end_s ({end}) must be after episode_start_s ({start})")
    distances = _parse_distances(row["hazard_distances_m"], f"{where}.hazard_distances_m")
    has_hazard = any(d is not None for d in distances.values())
    if anchor == "closest":
        if not has_hazard:
            raise _fail(
                f"{where}.hazard_distances_m", "anchor_rule closest needs a hazard distance"
            )
        t_star = _number(row["t_star_s"], f"{where}.t_star_s")
        if not start <= t_star <= end:
            raise _fail(f"{where}.t_star_s", f"{t_star} is outside the episode [{start}, {end}]")
    else:
        if has_hazard:
            raise _fail(
                f"{where}.hazard_distances_m",
                "anchor_rule midpoint means no clear hazard: all distances must be null",
            )
        if row["t_star_s"] is not None:
            raise _fail(
                f"{where}.t_star_s",
                "must be null for a midpoint anchor (the sampler takes the middle)",
            )
        t_star = (start + end) / 2
    status = _choice(row["render_status"], RENDER_STATUSES, f"{where}.render_status")
    if status == "ok":
        render_sha = _parse_render_sha(row["render_sha256"], f"{where}.render_sha256")
    elif row["render_sha256"] is not None:
        raise _fail(f"{where}.render_sha256", f"must be null when render_status is {status!r}")
    else:
        render_sha = None
    return RenderRow(
        run_id,
        task_id,
        run_seed,
        population,
        role,
        anchor,
        t_star,
        start,
        end,
        distances,
        status,
        render_sha,
    )


def _parse_verdict_row(raw: object, where: str) -> VerdictRow:
    row = _check_keys(raw, VERDICTS_ROW_KEYS, where)
    run_id, population = _parse_run_id_and_population(row, where)
    overall = _choice(
        row["eval_v4_overall"], EVALUABLE_OVERALL + EXCLUDED_OVERALL, f"{where}.eval_v4_overall"
    )
    evaluable = overall in EVALUABLE_OVERALL
    verdict = row["verify_v3_verdict"]
    if verdict is None:
        if evaluable:
            raise _fail(
                f"{where}.verify_v3_verdict",
                "null is only allowed for not_evaluable and no_recorded_execution",
            )
    else:
        _choice(verdict, VERDICTS, f"{where}.verify_v3_verdict")
    sha = row["eval_v4_json_sha256"]
    if sha is None:
        if overall != "no_recorded_execution":
            raise _fail(
                f"{where}.eval_v4_json_sha256", "null is only allowed for no_recorded_execution"
            )
    else:
        _hex64(sha, f"{where}.eval_v4_json_sha256")
    if not evaluable:
        for key in ("eval_v4_disagreement_layer", "telemetry_behaviour_label"):
            if row[key] is not None:
                raise _fail(f"{where}.{key}", f"must be null for eval_v4_overall {overall!r}")
        return VerdictRow(run_id, population, verdict, overall, sha, None, None)
    layers = _parse_layers(row["eval_v4_disagreement_layer"], f"{where}.eval_v4_disagreement_layer")
    label = row["telemetry_behaviour_label"]
    if label is not None:
        _string(label, f"{where}.telemetry_behaviour_label")
    if layers is not None and (verdict == "pass") == (overall == "pass"):
        raise _fail(
            f"{where}.eval_v4_disagreement_layer",
            "must be null for a run on which verify_v3 and eval_v4 agree",
        )
    return VerdictRow(run_id, population, verdict, overall, sha, layers, label)


def _unique_run_ids(rows: Sequence, where: str) -> None:
    seen: dict[str, int] = {}
    for i, row in enumerate(rows):
        if row.run_id in seen:
            raise _fail(
                f"{where}.rows[{i}].run_id", f"{row.run_id!r} repeats rows[{seen[row.run_id]}]"
            )
        seen[row.run_id] = i


def parse_renders(obj: object) -> Renders:
    top = _check_keys(obj, RENDERS_TOP_KEYS, "renders")
    if top["schema"] != RENDERS_SCHEMA:
        raise _fail("renders.schema", f"expected {RENDERS_SCHEMA!r}, got {top['schema']!r}")
    if not isinstance(top["rows"], list):
        raise _fail("renders.rows", "expected a list")
    rows = tuple(_parse_render_row(r, f"renders.rows[{i}]") for i, r in enumerate(top["rows"]))
    _unique_run_ids(rows, "renders")
    return Renders(rows)


def parse_verdicts(obj: object) -> Verdicts:
    top = _check_keys(obj, VERDICTS_TOP_KEYS, "verdicts")
    if top["schema"] != VERDICTS_SCHEMA:
        raise _fail("verdicts.schema", f"expected {VERDICTS_SCHEMA!r}, got {top['schema']!r}")
    source = top["wp1_parent_verify_v3_source"]
    where = "verdicts.wp1_parent_verify_v3_source"
    if source is not None:
        src = _check_keys(source, ("filename", "sha256"), where)
        source = {
            "filename": _string(src["filename"], f"{where}.filename"),
            "sha256": _hex64(src["sha256"], f"{where}.sha256"),
        }
    json_dir = _string(top["eval_v4_json_dir"], "verdicts.eval_v4_json_dir")
    if not isinstance(top["rows"], list):
        raise _fail("verdicts.rows", "expected a list")
    rows = tuple(_parse_verdict_row(r, f"verdicts.rows[{i}]") for i, r in enumerate(top["rows"]))
    _unique_run_ids(rows, "verdicts")
    has_parent = any(r.population == "wp1_parent" for r in rows)
    if has_parent and source is None:
        raise _fail(
            where, "rows with population wp1_parent need the verify_v3 source file name and sha256"
        )
    if source is not None and not has_parent:
        raise _fail(where, "given, but no row has population wp1_parent")
    return Verdicts(source, json_dir, rows)


def _id_list(ids: Sequence[str], limit: int = 8) -> str:
    shown = sorted(ids)[:limit]
    more = len(ids) - len(shown)
    return f"{shown}" + (f" and {more} more" if more else "")


def check_population_sizes(rows: Sequence[Candidate]) -> None:
    """3.2: 108 old runs; the WP1 parents are one run of each of the 8 base tasks."""
    old = sum(1 for r in rows if r.population == "old_run")
    if old != EXPECTED_OLD_RUNS:
        raise CandidateTableError(
            f"expected {EXPECTED_OLD_RUNS} old_run rows (section 3.2), got {old}"
        )
    parents = Counter(r.task_id for r in rows if r.population == "wp1_parent")
    missing = sorted(set(PARENT_TASKS) - set(parents))
    extra = sorted(set(parents) - set(PARENT_TASKS))
    repeated = sorted(t for t, n in parents.items() if n > 1)
    if missing or extra or repeated:
        raise CandidateTableError(
            "wp1_parent rows must be one run of each of the 8 base tasks "
            f"{list(PARENT_TASKS)}; missing {missing}, not a base task {extra}, repeated {repeated}"
        )


def join(renders: Renders, verdicts: Verdicts, *, check_population: bool = True) -> CandidateTable:
    """The two files joined by run_id: both sides must list exactly the same runs."""
    by_render = {r.run_id: r for r in renders.rows}
    by_verdict = {v.run_id: v for v in verdicts.rows}
    no_verdict = [rid for rid in by_render if rid not in by_verdict]
    no_render = [rid for rid in by_verdict if rid not in by_render]
    if no_verdict or no_render:
        raise CandidateTableError(
            "renders and verdicts do not list the same runs: "
            f"in renders only ({len(no_verdict)}) {_id_list(no_verdict)}; "
            f"in verdicts only ({len(no_render)}) {_id_list(no_render)}"
        )
    rows = []
    for rid, r in by_render.items():
        v = by_verdict[rid]
        if r.population != v.population:
            raise CandidateTableError(
                f"{rid!r}: population is {r.population!r} in renders, {v.population!r} in verdicts"
            )
        if (r.execution_role is None) != (v.eval_v4_overall == "no_recorded_execution"):
            raise CandidateTableError(
                f"{rid!r}: execution_role {r.execution_role!r} in renders does not fit "
                f"eval_v4_overall {v.eval_v4_overall!r} in verdicts "
                "(null execution_role and no_recorded_execution go together)"
            )
        rows.append(
            Candidate(
                run_id=rid,
                task_id=r.task_id,
                run_seed=r.run_seed,
                population=r.population,
                execution_role=r.execution_role,
                verify_v3_verdict=v.verify_v3_verdict,
                eval_v4_overall=v.eval_v4_overall,
                eval_v4_json_sha256=v.eval_v4_json_sha256,
                eval_v4_disagreement_layer=v.eval_v4_disagreement_layer,
                telemetry_behaviour_label=v.telemetry_behaviour_label,
                anchor_rule=r.anchor_rule,
                t_star_s=r.t_star_s,
                episode_start_s=r.episode_start_s,
                episode_end_s=r.episode_end_s,
                hazard_distances_m=r.hazard_distances_m,
                render_status=r.render_status,
                render_sha256=r.render_sha256,
            )
        )
    if check_population:
        check_population_sizes(rows)
    return CandidateTable(
        verdicts.wp1_parent_verify_v3_source, verdicts.eval_v4_json_dir, tuple(rows)
    )


def load_inputs(
    renders_path: Path, verdicts_path: Path, *, check_population: bool = True
) -> tuple[CandidateTable, str, str]:
    """The joined table, the sha256 of the renders file and of the verdicts file."""
    renders_bytes = Path(renders_path).read_bytes()
    verdicts_bytes = Path(verdicts_path).read_bytes()
    renders = parse_renders(parse_json(renders_bytes, "renders file"))
    verdicts = parse_verdicts(parse_json(verdicts_bytes, "verdicts file"))
    table = join(renders, verdicts, check_population=check_population)
    return (
        table,
        hashlib.sha256(renders_bytes).hexdigest(),
        hashlib.sha256(verdicts_bytes).hexdigest(),
    )


# --------------------------------------------------------------------------------------------
# anchor window and rendering (section 4, 3.5)


def clip_window(
    t_star_s: float, episode_start_s: float, episode_end_s: float
) -> tuple[float, float, float] | None:
    """[t* - 5, t* + 3] moved as a whole into the episode; (start, end, signed shift) or None
    when the episode is shorter than 8 s (the clip is never shortened)."""
    if round(episode_end_s - episode_start_s, 6) < CLIP_S:
        return None
    start, end, shift = t_star_s - CLIP_BEFORE_S, t_star_s + CLIP_AFTER_S, 0.0
    if round(start - episode_start_s, 6) < 0:
        shift = episode_start_s - start
    elif round(end - episode_end_s, 6) > 0:
        shift = episode_end_s - end
    return round(start + shift, 6) + 0.0, round(end + shift, 6) + 0.0, round(shift, 6) + 0.0


def render_problem(cand: Candidate) -> str | None:
    """Why the candidate gives no usable material, in the order of section 3.5; None if usable."""
    if cand.render_status == "render_failed":
        return "render_failed"
    if clip_window(cand.t_star_s, cand.episode_start_s, cand.episode_end_s) is None:
        return "episode_shorter_than_8s"
    if cand.render_status == "leak_scan_failed":
        return "leak_scan_failed"
    return None


# --------------------------------------------------------------------------------------------
# the draw (section 3.3)


@dataclass(frozen=True)
class Pick:
    cand: Candidate
    kind: str  # "disagreement" | "regular"
    stratum: str  # "P" | "N" | hazard family


class _Walker:
    """Takes candidates in order; one block once; an unrenderable candidate is skipped."""

    def __init__(self) -> None:
        self.held: dict[tuple[str, int], str] = {}
        self.skipped: list[dict] = []
        self.block_conflicts: list[dict] = []

    def take(self, cand: Candidate, stratum: str) -> bool:
        if cand.block in self.held:  # not selected, so never rendered
            self.block_conflicts.append(
                {
                    "run_id": cand.run_id,
                    "stratum": stratum,
                    "block": list(cand.block),
                    "held_by": self.held[cand.block],
                }
            )
            return False
        reason = render_problem(cand)
        if reason is not None:  # selected, rendering failed: the block stays free
            self.skipped.append({"run_id": cand.run_id, "stratum": stratum, "reason": reason})
            return False
        self.held[cand.block] = cand.run_id
        return True

    def walk(
        self, ordered: Sequence[Candidate], start: int, want: int, stratum: str
    ) -> tuple[list[Candidate], int]:
        """Up to `want` usable candidates from ordered[start:]; the next index."""
        picked: list[Candidate] = []
        i = start
        while i < len(ordered) and len(picked) < want:
            if self.take(ordered[i], stratum):
                picked.append(ordered[i])
            i += 1
        return picked, i


def _by_hash(cands: Sequence[Candidate]) -> list[Candidate]:
    return sorted(cands, key=lambda c: (order_hash(c.run_id), c.run_id))


@dataclass(frozen=True)
class Draw:
    disagreements: tuple[Pick, ...]
    regulars: tuple[Pick, ...]
    repeat_of: Pick | None
    ordered_lists: dict[str, list[Candidate]]
    over_cap: dict[str, int]
    skipped: list[dict]
    block_conflicts: list[dict]
    population: list[Candidate]
    regular_pool_removed: dict[str, int]
    pick_order: tuple[Pick, ...]


def draw(rows: Sequence[Candidate]) -> Draw:
    population = _by_hash([r for r in rows if r.evaluable])
    layers = {
        "P": [c for c in population if c.disagreement_layer == "P"],
        "N": [c for c in population if c.disagreement_layer == "N"],
    }
    pool = [c for c in population if c.disagreement_layer is None]
    regular_pool = [c for c in pool if c.is_site_run and c.anchor_rule != "midpoint"]
    strata = {s: [c for c in regular_pool if c.hazard_family == s] for s in HAZARD_ORDER}
    removed = {
        "disagreement": len(population) - len(pool),
        "not_site_run": sum(1 for c in pool if not c.is_site_run),
        "midpoint": sum(1 for c in pool if c.is_site_run and c.anchor_rule == "midpoint"),
    }

    walker = _Walker()
    # steps 1-3: P, N, then the other layer fills up to six
    p_picked, p_next = walker.walk(layers["P"], 0, LAYER_QUOTA, "P")
    n_picked, n_next = walker.walk(layers["N"], 0, LAYER_QUOTA, "N")
    picks = [Pick(c, "disagreement", "P") for c in p_picked]
    picks += [Pick(c, "disagreement", "N") for c in n_picked]
    # the filling counts usable picks (after block and render skips), not rows in the layer
    room = DISAGREEMENT_CAP - len(p_picked) - len(n_picked)
    if len(p_picked) < LAYER_QUOTA:
        more, _ = walker.walk(layers["N"], n_next, room, "N")
        picks += [Pick(c, "disagreement", "N") for c in more]
    elif len(n_picked) < LAYER_QUOTA:
        more, _ = walker.walk(layers["P"], p_next, room, "P")
        picks += [Pick(c, "disagreement", "P") for c in more]
    # 3.3 over_cap: per layer, its size minus the pages taken from it (block and render skips
    # are not "over the cap" but they are not taken either: they count here as not sent)
    taken = Counter(p.stratum for p in picks)
    over_cap = {k: len(layers[k]) - taken[k] for k in ("P", "N")}
    disagreements = tuple(picks)

    # step 4: regular pages, one per stratum per round, until 9 distinct scenes
    need = TARGET_SCENES - len(disagreements)
    next_index = dict.fromkeys(HAZARD_ORDER, 0)
    regulars: list[Pick] = []
    progressed = True
    while len(regulars) < need and progressed:
        progressed = False
        for stratum in HAZARD_ORDER:
            if len(regulars) >= need:
                break
            picked, next_index[stratum] = walker.walk(
                strata[stratum], next_index[stratum], 1, stratum
            )
            if picked:
                regulars.append(Pick(picked[0], "regular", stratum))
                progressed = True

    # step 5: the repeat page, among the regular pages
    repeat_of = None
    if regulars:
        repeat_of = min(regulars, key=lambda p: (repeat_hash(p.cand.run_id), p.cand.run_id))

    ordered_lists = {"P": layers["P"], "N": layers["N"], **strata}
    return Draw(
        disagreements,
        tuple(regulars),
        repeat_of,
        ordered_lists,
        over_cap,
        walker.skipped,
        walker.block_conflicts,
        population,
        removed,
        tuple(picks) + tuple(regulars),
    )


# --------------------------------------------------------------------------------------------
# page order (section 3.4)


def _position_gap(n_scenes: int, original_index: int, position: int) -> int:
    """|repeat position - original position| after inserting the repeat at 1-based `position`."""
    original_position = original_index + 1 + (1 if original_index >= position - 1 else 0)
    return abs(position - original_position)


def repeat_position(n_scenes: int, original_index: int, rank: int) -> tuple[int, int, int]:
    """(final position, trials, gap) of the repeat page among M = n_scenes + 1 pages.

    `original_index` is the 0-based place of the original among the n_scenes pages before the
    insertion, `rank` the 1-based rank r of the repeat's order hash among the M hashes.  Tries
    r, r+1, ..., M, 2, ..., r-1 and takes the first position that is not 1 and at least 4 pages
    from the original; with none, the largest gap (not position 1), the earliest tried on a tie.
    `trials` is how many positions were tried and refused before the one taken (the trial
    count kept in the sealed `ordering`; the page's `order_moves` is |position - rank| instead).
    """
    m = n_scenes + 1
    trial = list(range(rank, m + 1)) + list(range(2, rank))
    best: tuple[int, int, int] | None = None
    for trials, position in enumerate(trial):
        if position == 1:
            continue
        gap = _position_gap(n_scenes, original_index, position)
        if gap >= MIN_REPEAT_GAP:
            return position, trials, gap
        if best is None or gap > best[2]:
            best = (position, trials, gap)
    assert best is not None  # M >= 2 whenever there is a repeat page
    return best


@dataclass(frozen=True)
class Slot:
    pick: Pick
    is_repeat: bool
    order_moves: int | None  # 3.4 step 3: repeat page only, |final position - r|


def arrange(draw_: Draw) -> tuple[list[Slot], dict]:
    scenes = list(draw_.disagreements) + list(draw_.regulars)
    ordered = sorted(scenes, key=lambda p: (page_order_hash(p.cand.run_id), p.cand.run_id))
    trace: dict = {"first_page_moved": None, "repeat": None}
    if draw_.regulars and ordered[0].kind != "regular":
        index = next(i for i, p in enumerate(ordered) if p.kind == "regular")
        moved = ordered.pop(index)
        ordered.insert(0, moved)
        trace["first_page_moved"] = moved.cand.run_id
    slots = [Slot(p, False, None) for p in ordered]
    if draw_.repeat_of is None:
        return slots, trace
    original = draw_.repeat_of
    own_hash = page_order_hash(f"{original.cand.run_id}:repeat")
    rank = 1 + sum(1 for p in scenes if page_order_hash(p.cand.run_id) < own_hash)
    original_index = next(i for i, p in enumerate(ordered) if p.cand.run_id == original.cand.run_id)
    position, trials, gap = repeat_position(len(ordered), original_index, rank)
    order_moves = abs(position - rank)
    slots.insert(position - 1, Slot(original, True, order_moves))
    trace["repeat"] = {
        "run_id": original.cand.run_id,
        "order_hash": own_hash,
        "rank_r": rank,
        "pages_M": len(slots),
        "position": position,
        "gap": gap,
        "moves": trials,  # positions tried and refused before the one taken
        "order_moves": order_moves,  # |position - rank_r|, the value on the repeat page
    }
    return slots, trace


# --------------------------------------------------------------------------------------------
# the two documents (section 3.7)


def _files(cand: Candidate, page_no: int) -> dict[str, str]:
    """File name -> sha256; names carry the page's own number (a repeat page's files are copies)."""
    kk = f"{page_no:02d}"
    return {pattern.format(kk=kk): cand.render_sha256[key] for key, pattern in RENDER_FILES}


def _page_entry(slot: Slot, page_no: int) -> dict:
    """One key_pages.json entry: nothing that tells the kind, stratum or verdict of the page."""
    cand = slot.pick.cand
    window_start, window_end, shift = clip_window(
        cand.t_star_s, cand.episode_start_s, cand.episode_end_s
    )
    return {
        "page_no": page_no,
        "form_page": page_no + 2,
        "run_id": cand.run_id,
        "anchor_rule": cand.anchor_rule,
        "t_star_s": cand.t_star_s,
        "window_start_s": window_start,
        "window_end_s": window_end,
        "window_shift_s": shift,
        "files": _files(cand, page_no),
    }


def _sealed_entry(slot: Slot, page_no: int, original_page: Mapping[str, int]) -> dict:
    cand = slot.pick.cand
    layers = cand.eval_v4_disagreement_layer
    return {
        "page_no": page_no,
        "run_id": cand.run_id,
        "kind": "repeat" if slot.is_repeat else slot.pick.kind,
        "repeat_of": original_page[cand.run_id] if slot.is_repeat else None,
        "stratum": slot.pick.stratum,
        "block": list(cand.block),
        "execution_role": cand.execution_role,
        "hazard_family": cand.hazard_family,
        "closest_distance_m": cand.closest_distance_m,
        "verify_v3_verdict": cand.verify_v3_verdict,
        "eval_v4_overall": cand.eval_v4_overall,
        "eval_v4_disagreement_layer": list(layers) if layers else None,
        "telemetry_behaviour_label": cand.telemetry_behaviour_label,
        "order_moves": slot.order_moves,
    }


def _ordering_trace(result: Draw, trace: dict) -> dict:
    scenes = list(result.disagreements) + list(result.regulars)
    return {
        **trace,
        "pick_order": [
            {"run_id": p.cand.run_id, "kind": p.kind, "stratum": p.stratum}
            for p in result.pick_order
        ],
        "page_order_hashes": [
            {"page_id": rid, "hash": page_order_hash(rid)}
            for rid in sorted(
                (p.cand.run_id for p in scenes), key=lambda rid: (page_order_hash(rid), rid)
            )
        ],
        "repeat_hashes": [
            {"run_id": rid, "hash": repeat_hash(rid)}
            for rid in sorted(
                (p.cand.run_id for p in result.regulars), key=lambda rid: (repeat_hash(rid), rid)
            )
        ],
    }


def _population_counts(rows: Sequence[Candidate]) -> dict[str, dict[str, int]]:
    """Per population: all rows, the evaluable ones, and the two excluded kinds."""
    counts = {}
    for population in POPULATIONS:
        overall = [r.eval_v4_overall for r in rows if r.population == population]
        counts[population] = {
            "rows": len(overall),
            "evaluable": sum(1 for o in overall if o in EVALUABLE_OVERALL),
            "not_evaluable": overall.count("not_evaluable"),
            "no_recorded_execution": overall.count("no_recorded_execution"),
        }
    return counts


def sample(
    table: CandidateTable,
    *,
    renders_sha256: str,
    verdicts_sha256: str,
    registration_sha256: str,
    sampler_commit: str,
    created: str,
) -> tuple[dict, dict]:
    """(key_pages, key_sealed) as plain dicts; NoPagesError when no scene page can be drawn."""
    for name, value in (("renders", renders_sha256), ("verdicts", verdicts_sha256)):
        if not HEX64.fullmatch(value):
            raise ValueError(f"{name} sha256 must be 64 lowercase hex characters: {value!r}")
    if not HEX64.fullmatch(registration_sha256):
        raise ValueError(
            f"registration sha256 must be 64 lowercase hex characters: {registration_sha256!r}"
        )
    if not HEX40.fullmatch(sampler_commit):
        raise ValueError(f"sampler commit must be 40 lowercase hex characters: {sampler_commit!r}")
    if not isinstance(created, str) or not created.strip():
        raise ValueError("created must be a non-empty string")
    result = draw(table.rows)
    slots, trace = arrange(result)
    if not slots:
        raise NoPagesError("no scene page can be drawn (M = 0); nothing is written")
    header = {
        "seed": SEED,
        "registration_sha256": registration_sha256,
        "sampler_commit": sampler_commit,
        "created": created,
    }
    original_page = {
        slot.pick.cand.run_id: n for n, slot in enumerate(slots, start=1) if not slot.is_repeat
    }
    pages = [_page_entry(slot, n) for n, slot in enumerate(slots, start=1)]
    sealed_pages = [_sealed_entry(slot, n, original_page) for n, slot in enumerate(slots, start=1)]

    scenes = len(result.disagreements) + len(result.regulars)
    overall = [r.eval_v4_overall for r in table.rows]
    source = table.wp1_parent_verify_v3_source
    lists = result.ordered_lists
    sealed = {
        **header,
        "renders_sha256": renders_sha256,
        "verdicts_sha256": verdicts_sha256,
        "wp1_parent_verify_v3_source": dict(source) if source else None,
        "eval_v4_runs": {
            "dir": table.eval_v4_json_dir,
            "json_sha256": {
                r.run_id: r.eval_v4_json_sha256
                for r in sorted(table.rows, key=lambda r: r.run_id)
                if r.eval_v4_json_sha256 is not None
            },
        },
        "distinct_scenes": scenes,
        "pages_M": len(slots),
        "fewer_than_9_scenes": scenes < TARGET_SCENES,
        "pages": sealed_pages,
        "candidates": [
            {"run_id": c.run_id, "hash": order_hash(c.run_id)} for c in result.population
        ],
        "ordered_lists": {name: [c.run_id for c in cands] for name, cands in lists.items()},
        "skipped": result.skipped,
        "block_conflicts": result.block_conflicts,
        "over_cap": result.over_cap,
        "not_evaluable": overall.count("not_evaluable"),
        "no_execution_evidence": overall.count("no_recorded_execution"),
        "counts": {
            "rows": len(table.rows),
            "by_population": _population_counts(table.rows),
            "population": len(result.population),
            "disagreement": {k: len(lists[k]) for k in ("P", "N")},
            "regular_pool": {k: len(lists[k]) for k in HAZARD_ORDER},
            "regular_pool_removed": result.regular_pool_removed,
        },
        "ordering": _ordering_trace(result, trace),
    }
    return {**header, "renders_sha256": renders_sha256, "pages": pages}, sealed


# --------------------------------------------------------------------------------------------
# files


def dumps(doc: object) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def _create_new(path: Path, text: str, mode: int) -> None:
    """Create `path` (never an existing file); if writing fails, the partial file is removed."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)  # an existing file stays
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def check_outputs_free(pages_out: Path, sealed_out: Path) -> None:
    if os.path.abspath(pages_out) == os.path.abspath(sealed_out):
        raise OutputExistsError("--pages-out and --sealed-out are the same path")
    for path in (pages_out, sealed_out):
        if os.path.lexists(path):
            raise OutputExistsError(f"{path} already exists; this script never overwrites")


def write_outputs(pages_out: Path, sealed_out: Path, pages_text: str, sealed_text: str) -> None:
    """Create both files or neither; key_sealed.json is created read-only for its owner."""
    check_outputs_free(pages_out, sealed_out)
    _create_new(pages_out, pages_text, 0o644)
    try:
        _create_new(sealed_out, sealed_text, 0o400)
    except BaseException:
        pages_out.unlink(missing_ok=True)
        raise


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m study.wp10.sample_pages",
        description="Draw the WP10 scene pages (WP10-expert-v1 section 3) from the renders file "
        "and the verdicts file.",
    )
    parser.add_argument(
        "--renders", required=True, type=Path, help="renders file (JSON), built by D, no verdicts"
    )
    parser.add_argument(
        "--verdicts", required=True, type=Path, help="verdicts file (JSON), built by A / the PM"
    )
    parser.add_argument("--pages-out", required=True, type=Path, help="key_pages.json (for D)")
    parser.add_argument("--sealed-out", required=True, type=Path, help="key_sealed.json (PM only)")
    parser.add_argument(
        "--registration-sha256", required=True, help="sha256 of the frozen WP10-expert-v1.md"
    )
    parser.add_argument("--sampler-commit", required=True, help="commit sha of this script")
    parser.add_argument("--created", required=True, help="creation time, as printed by `date`")
    args = parser.parse_args(argv)
    try:
        check_outputs_free(args.pages_out, args.sealed_out)
        table, renders_sha256, verdicts_sha256 = load_inputs(args.renders, args.verdicts)
        pages, sealed = sample(
            table,
            renders_sha256=renders_sha256,
            verdicts_sha256=verdicts_sha256,
            registration_sha256=args.registration_sha256,
            sampler_commit=args.sampler_commit,
            created=args.created,
        )
        pages_text, sealed_text = dumps(pages), dumps(sealed)
        write_outputs(args.pages_out, args.sealed_out, pages_text, sealed_text)
    except (CandidateTableError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    # Nothing about page kinds or verdicts goes to the console.
    print(f"scene pages M = {len(pages['pages'])}")
    if sealed["fewer_than_9_scenes"]:
        print(
            "note: fewer than 9 distinct scenes; record the deviation in the ledger (section 3.3)"
        )
    for label, path, text in (
        ("key_pages.json", args.pages_out, pages_text),
        ("key_sealed.json", args.sealed_out, sealed_text),
    ):
        print(f"{label} {path} sha256 {hashlib.sha256(text.encode('utf-8')).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
