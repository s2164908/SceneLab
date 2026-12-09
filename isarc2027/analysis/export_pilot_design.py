"""One-off exporter: design constants of the old repo into data/pilot_v1/ and data/stage31/.

Reads ONLY through ``git -C <old-repo> show <ref>:<path>`` and ``git ls-tree`` (never the old
working tree, never a fetch or any other write to the old repo). ``SPECS`` lists every output: the
old-repo ref (pilot-v1 or Stage 3.1), the source path, how it is read, and the file it becomes.

* ``data/pilot_v1/pilot_config.json`` -- byte copy of ``config/pilot_v1.json``;
* ``data/pilot_v1/design.json`` -- the module-level ``EQUAL_PROFILE`` of
  ``src/scenelab/eval/conditions.py``, extracted with ``ast`` (tuples become lists);
* ``data/pilot_v1/mechanisms.json`` -- ``MECHANISMS`` of ``src/scenelab/orchestration/pipeline.py``:
  a dict of ``Mechanisms(...)`` calls, whose arguments are mapped to the fields of the
  ``@dataclass class Mechanisms`` in the order of its class body (see ``extract_dataclass_calls``);
* ``data/pilot_v1/v_calibration.json`` -- the AI-agent rating files that calibrated V
  (``agent-rater-*.csv`` directly under ``artifacts/vision-calibration-linux/ratings/``) and their count;
* ``data/stage31/design_core.json`` / ``design_compile.json`` / ``design_memory.json`` -- the
  Stage 3.1 constants ``MAX_EXECUTIONS`` and ``STAGE31_SEEDS`` (``core.py``), ``COMPILE_SAMPLES``
  (``compile.py``) and ``MEMORY_ROUNDS`` (``memory_evaluation.py``) of ``src/scenelab/stage31/``;
* ``data/site/design.json`` -- the construction-site task set (``benchmarks/isarc27/site.json``, read
  at the old-repo commit ``SITE_REF``, the site-tasks work now kept under the archive tag
  ``archive/isarc27/site-tasks``; read by sha, never by a branch or tag name): ``set_id``,
  the task list, and per capability the ``parameter`` required elements and ``truth.tolerances``
  (all tasks of a capability must agree; see ``extract_site_design``);
* ``data/site/matrix.json`` -- ``SITE_CAPABILITIES``, ``SITE_TASKS`` and ``STAGE31_SEEDS`` of
  ``src/scenelab/stage31/matrix.py`` (same site ref);
* ``data/site/verifier_thresholds.json`` -- the minimum stop gaps of the site verifier, which are
  literals in ``src/scenelab/verify_v3/predicates.py`` (see ``extract_stop_gap_thresholds``);
* ``data/stage31/reference_cliff.json`` -- the cliff drop of the Stage 3.1 capability-5 reference scene
  in ``benchmarks/stage31/references/C.json`` (see ``extract_reference_cliff``);
* ``data/site/guide_conventions.json`` -- the drop the site compile guide assumes when a request states
  none: ``CONVENTIONS["cliff_drop_m"]`` of ``src/scenelab/stage31/compile_guide.py``, the midpoint of
  ``PARAMETER_RANGES["cliff_drop_m"]`` in ``src/scenelab/contracts/v3/grammar.py`` (see
  ``extract_guide_cliff_drop``);
* ``data/stage31/adversarial_closure.json`` -- the Stage 3.1 adversarial cases of
  ``src/scenelab/verify_v3/closure.py``: ``CASES`` (id, capability row, retained artifact),
  ``SYNTHETIC_CASES`` (id, required class), ``REQUIRED_CASES`` and ``CLOSES``, plus the git tree of
  each retained artifact directory at the Stage 3.1 ref, which must equal its tree at the old-repo tag
  ``stage31-rc0`` (see ``extract_closure`` and ``closure_artifact_trees``).

Every output is computed before any is written, so a failure writes nothing. Deterministic: a
second run rewrites identical files and manifest. Not part of ``make_all`` (a clean clone of this
repo has no old repo); its outputs are committed and manifest-pinned.
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Final, Literal

from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
OLD_REPO_DEFAULT: Final = Path("~/Dev/projects/SceneLab-isarc27")
REPO_SLUG: Final = "s2164908/SceneLab_Prototype"
PILOT_REF: Final = "909c28f9c1dcd24eda751ce6a00893118948e419"  # old-repo tag pilot-v1
STAGE31_REF: Final = "aacb7a9636bc293e814bcfeaf690f107b11ea83c"  # old-repo stage31-rc3
STAGE31_RC0_TAG: Final = "stage31-rc0"  # old-repo tag before the counted runs
STAGE31_RC0: Final = "14c18b42076b1e9f5e0dea363db300d4aa9f1351"  # the commit that tag must resolve to
# Old-repo commit the site design is read at (Task 17's closing commit, an ancestor of the archive tag
# archive/isarc27/site-tasks); pinned by sha because the branch moved and was then deleted.
SITE_REF: Final = "561a38b2e6e88e78ff89760fc8b65bdbc491189f"
METHOD: Final = "ast.literal_eval of the module-level assignment"
DATACLASS_METHOD: Final = (
    "ast: call arguments mapped to the dataclass fields in class-body order, each ast.literal_eval"
)
RATINGS_DIR: Final = "artifacts/vision-calibration-linux/ratings/"
RATER_GLOB: Final = "agent-rater-*.csv"
SITE_DESIGN_METHOD: Final = (
    "json.load; set_id, tasks, per-capability parameter elements and truth.tolerances"
)
THRESHOLD_METHOD: Final = (
    "ast: every `stop_gap >= <number>` comparison inside an `if/elif capability == N` branch, "
    "all equal per capability"
)
THRESHOLD_VARIABLE: Final = "stop_gap"
THRESHOLD_CAPABILITIES: Final = (5, 8)
REFERENCE_CAPABILITY: Final = 5
REFERENCE_METHOD: Final = (
    "json.load; the one reference of the capability, its one cliff hazard's drop_m (scene = goal)"
)
GUIDE_KEY: Final = "cliff_drop_m"
GUIDE_GRAMMAR: Final = "src/scenelab/contracts/v3/grammar.py"
# The guide's convention must be exactly this expression, and _mid exactly this body.
GUIDE_EXPRESSION: Final = f"_mid(PARAMETER_RANGES['{GUIDE_KEY}'])"
GUIDE_MID_BODY: Final = "return round((bounds[0] + bounds[1]) / 2, 2)"
GUIDE_METHOD: Final = (
    f"ast: CONVENTIONS['{GUIDE_KEY}'] must be {GUIDE_EXPRESSION} and _mid must be `{GUIDE_MID_BODY}`; "
    f"PARAMETER_RANGES by ast.literal_eval from the grammar"
)
CLOSURE_SYMBOLS: Final = ("CASES", "SYNTHETIC_CASES", "REQUIRED_CASES", "CLOSES")
CLOSURE_METHOD: Final = (
    "ast: the first 3 (CASES) or 2 (SYNTHETIC_CASES) string constants of each tuple, the literals "
    "REQUIRED_CASES and CLOSES; artifact trees by git rev-parse at the ref and at stage31-rc0, equal"
)
ARTIFACT_DIR: Final = "artifacts/stage31-{}"  # the retained artifact directory of a CASES row

Kind = Literal[
    "copy",
    "constant",
    "constants",
    "dataclass_calls",
    "rater_files",
    "site_design",
    "stop_gaps",
    "reference_cliff",
    "guide_drop",
    "closure",
]


@dataclass(frozen=True)
class Spec:
    output: str  # repo-relative path of the written file, under data/
    ref: Literal["pilot", "stage31", "site"]  # which old-repo ref it is read at
    path: str  # old-repo path read (file, or directory for rater_files); MANIFEST original_path
    kind: Kind
    symbols: tuple[str, ...] = ()
    key: str = ""  # top-level key holding the extracted value
    extra: str = ""  # a second old-repo path the extraction reads (recorded in extracted_from)


SPECS: Final[tuple[Spec, ...]] = (
    Spec("data/pilot_v1/pilot_config.json", "pilot", "config/pilot_v1.json", "copy"),
    Spec(
        "data/pilot_v1/design.json",
        "pilot",
        "src/scenelab/eval/conditions.py",
        "constant",
        ("EQUAL_PROFILE",),
        "equal_profile",
    ),
    Spec(
        "data/pilot_v1/mechanisms.json",
        "pilot",
        "src/scenelab/orchestration/pipeline.py",
        "dataclass_calls",
        ("MECHANISMS",),
        "mechanisms",
    ),
    Spec("data/pilot_v1/v_calibration.json", "pilot", RATINGS_DIR, "rater_files"),
    Spec(
        "data/stage31/design_core.json",
        "stage31",
        "src/scenelab/stage31/core.py",
        "constants",
        ("MAX_EXECUTIONS", "STAGE31_SEEDS"),
        "constants",
    ),
    Spec(
        "data/stage31/design_compile.json",
        "stage31",
        "src/scenelab/stage31/compile.py",
        "constants",
        ("COMPILE_SAMPLES",),
        "constants",
    ),
    Spec(
        "data/stage31/design_memory.json",
        "stage31",
        "src/scenelab/stage31/memory_evaluation.py",
        "constants",
        ("MEMORY_ROUNDS",),
        "constants",
    ),
    Spec("data/site/design.json", "site", "benchmarks/isarc27/site.json", "site_design"),
    Spec(
        "data/site/matrix.json",
        "site",
        "src/scenelab/stage31/matrix.py",
        "constants",
        ("SITE_CAPABILITIES", "SITE_TASKS", "STAGE31_SEEDS"),
        "constants",
    ),
    Spec(
        "data/site/verifier_thresholds.json",
        "site",
        "src/scenelab/verify_v3/predicates.py",
        "stop_gaps",
    ),
    Spec(
        "data/stage31/reference_cliff.json",
        "stage31",
        "benchmarks/stage31/references/C.json",
        "reference_cliff",
    ),
    Spec(
        "data/site/guide_conventions.json",
        "site",
        "src/scenelab/stage31/compile_guide.py",
        "guide_drop",
        extra=GUIDE_GRAMMAR,
    ),
    Spec(
        "data/stage31/adversarial_closure.json",
        "stage31",
        "src/scenelab/verify_v3/closure.py",
        "closure",
    ),
)


class ExportError(ValueError):
    """The old repo does not provide what the exporter needs."""


def _parse(source_text: str) -> list[ast.stmt]:
    try:
        return ast.parse(source_text).body
    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
        raise ExportError(f"cannot parse the source: {error!r}") from None


def _literal(node: ast.expr, what: str) -> object:
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, RecursionError, MemoryError) as error:
        raise ExportError(f"{what} is not a literal: {error!r}") from None


def _assigned_value(body: list[ast.stmt], name: str) -> ast.expr:
    """The value of the single module-level (plain or annotated) assignment to ``name``."""
    values = []
    for node in body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == name for t in node.targets
        ):
            values.append(node.value)
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == name
            and node.value is not None
        ):
            values.append(node.value)
    if not values:
        raise ExportError(f"no module-level assignment to {name}")
    if len(values) > 1:
        raise ExportError(f"more than one module-level assignment to {name}")
    return values[0]


def extract_constant(source_text: str, name: str) -> object:
    """Literal value of the single module-level (plain or annotated) assignment to ``name``."""
    return _literal(_assigned_value(_parse(source_text), name), name)


def _is_dataclass_decorator(node: ast.expr) -> bool:
    target = node.func if isinstance(node, ast.Call) else node
    return (isinstance(target, ast.Name) and target.id == "dataclass") or (
        isinstance(target, ast.Attribute) and target.attr == "dataclass"
    )


def _dataclass_fields(body: list[ast.stmt], cls: str) -> list[tuple[str, ast.expr | None]]:
    """(field, default node or None) of the module-level ``@dataclass class cls``, in body order."""
    classes = [n for n in body if isinstance(n, ast.ClassDef) and n.name == cls]
    if len(classes) != 1:
        raise ExportError(f"expected one module-level class {cls}, found {len(classes)}")
    if not any(_is_dataclass_decorator(d) for d in classes[0].decorator_list):
        raise ExportError(f"class {cls} is not a @dataclass")
    fields = []
    for node in classes[0].body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if "ClassVar" in ast.unparse(node.annotation):
                continue
            fields.append((node.target.id, node.value))
    return fields


def extract_dataclass_calls(source_text: str, name: str) -> dict[object, dict[str, object]]:
    """``name = {key: Cls(...), ...}`` as ``{key: {field: value}}``, fields from ``Cls``'s body.

    Positional arguments map to the dataclass fields in class-body order, keyword arguments by
    name, and omitted fields take their literal default; every argument must be a literal.
    """
    body = _parse(source_text)
    value = _assigned_value(body, name)
    if not isinstance(value, ast.Dict):
        raise ExportError(f"{name} is not a dict literal")
    out: dict[object, dict[str, object]] = {}
    for key_node, call in zip(value.keys, value.values, strict=True):
        if key_node is None:
            raise ExportError(f"{name}: ** unpacking is not supported")
        key = _literal(key_node, f"{name} key")
        where = f"{name}[{key!r}]"
        if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)):
            raise ExportError(f"{where} is not a call of a class name")
        fields = _dataclass_fields(body, call.func.id)
        names = [field for field, _ in fields]
        if len(call.args) > len(fields):
            raise ExportError(f"{where}: too many positional arguments for {call.func.id}")
        given: dict[str, ast.expr] = dict(zip(names, call.args, strict=False))
        for keyword in call.keywords:
            if keyword.arg is None or keyword.arg not in names:
                raise ExportError(f"{where}: unknown keyword {keyword.arg!r} for {call.func.id}")
            if keyword.arg in given:
                raise ExportError(f"{where}: field {keyword.arg} given twice")
            given[keyword.arg] = keyword.value
        entry = {}
        for field, default in fields:
            node = given.get(field, default)
            if node is None:
                raise ExportError(f"{where}: no value for field {field}")
            entry[field] = _literal(node, f"{where}.{field}")
        if key in out:
            raise ExportError(f"{name}: duplicate key {key!r}")
        out[key] = entry
    return out


def _is_number(node: ast.expr) -> bool:
    return (
        isinstance(node, ast.Constant)
        and isinstance(node.value, (int, float))
        and not isinstance(node.value, bool)
    )


def _capability_of(test: ast.expr) -> int | None:
    """N of an ``capability == N`` test (a bare name or an attribute ``.capability``), else None."""
    if not (isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq)):
        return None
    left, right = test.left, test.comparators[0]
    named = (isinstance(left, ast.Name) and left.id == "capability") or (
        isinstance(left, ast.Attribute) and left.attr == "capability"
    )
    if named and isinstance(right, ast.Constant) and type(right.value) is int:
        return right.value
    return None


def extract_stop_gap_thresholds(source_text: str) -> tuple[dict[int, float], dict[int, list[int]]]:
    """Minimum stop gap per capability in ``THRESHOLD_CAPABILITIES`` and the source lines it was read from.

    The thresholds are literals, not named constants: inside the body of each ``if``/``elif
    capability == N`` branch every comparison ``stop_gap >= <number>`` counts. The module may
    contain several such branches for one N (in different functions); every capability needs at
    least one occurrence and all its occurrences must be equal.
    """
    found: dict[int, list[tuple[int, float]]] = {n: [] for n in THRESHOLD_CAPABILITIES}
    for node in ast.walk(ast.Module(body=_parse(source_text), type_ignores=[])):
        if not isinstance(node, ast.If):
            continue
        capability = _capability_of(node.test)
        if capability not in found:
            continue
        for statement in node.body:
            for sub in ast.walk(statement):
                if (
                    isinstance(sub, ast.Compare)
                    and isinstance(sub.left, ast.Name)
                    and sub.left.id == THRESHOLD_VARIABLE
                    and len(sub.ops) == 1
                    and isinstance(sub.ops[0], ast.GtE)
                    and _is_number(sub.comparators[0])
                ):
                    found[capability].append((sub.lineno, sub.comparators[0].value))  # type: ignore[attr-defined]
    values: dict[int, float] = {}
    lines: dict[int, list[int]] = {}
    for capability, hits in found.items():
        if not hits:
            raise ExportError(f"capability {capability}: no `{THRESHOLD_VARIABLE} >= <number>` found")
        distinct = {value for _, value in hits}
        if len(distinct) != 1:
            raise ExportError(
                f"capability {capability}: inconsistent {THRESHOLD_VARIABLE} thresholds "
                f"{sorted(distinct)} at lines {sorted(line for line, _ in hits)}"
            )
        values[capability] = float(distinct.pop())
        lines[capability] = sorted(line for line, _ in hits)
    return values, lines


def extract_site_design(source_text: str) -> dict[str, object]:
    """Site task set, from the parsed ``site.json``: set id, task list, per-capability parameters.

    Per capability: the ``kind == "parameter"`` required elements (``element_id`` -> value and
    tolerance) and the ``truth.tolerances`` dict. Every task of a capability must agree on both.
    """
    try:
        doc = json.loads(source_text)
        set_id = doc["set_id"]
        raw_tasks = doc["tasks"]
    except (ValueError, KeyError, TypeError) as error:
        raise ExportError(f"site.json: missing set_id or tasks: {error!r}") from None
    tasks: list[dict[str, object]] = []
    per_capability: dict[int, dict[str, object]] = {}
    seen: set[str] = set()
    for raw in raw_tasks:
        try:
            task_id, capability, kind = raw["task_id"], raw["capability"], raw["task_kind"]
            elements = raw["truth"]["required_elements"]
            tolerances = raw["truth"]["tolerances"]
        except (KeyError, TypeError) as error:
            raise ExportError(f"site.json: malformed task {raw!r:.80}: {error!r}") from None
        if task_id in seen:
            raise ExportError(f"site.json: duplicate task {task_id}")
        seen.add(task_id)
        parameters: dict[str, object] = {}
        for element in elements:
            if element["kind"] != "parameter":
                continue
            if element["element_id"] in parameters:
                raise ExportError(f"site.json: {task_id}: duplicate parameter {element['element_id']}")
            parameters[element["element_id"]] = {
                "value": element["value"],
                "tolerance": element["tolerance"],
            }
        entry = {"parameters": parameters, "tolerances": tolerances}
        if per_capability.setdefault(capability, entry) != entry:
            raise ExportError(f"site.json: tasks of capability {capability} disagree ({task_id})")
        tasks.append({"task_id": task_id, "capability": capability, "task_kind": kind})
    return {
        "set_id": set_id,
        "tasks": tasks,
        "capabilities": {str(c): per_capability[c] for c in sorted(per_capability)},
    }


def _cliff_drop(hazards: object, where: str) -> float:
    if not isinstance(hazards, list):
        raise ExportError(f"{where}: hazards is not a list")
    cliffs = [h for h in hazards if isinstance(h, dict) and h.get("kind") == "cliff"]
    if len(cliffs) != 1:
        raise ExportError(f"{where}: expected one cliff hazard, found {len(cliffs)}")
    drop = cliffs[0].get("drop_m")
    if isinstance(drop, bool) or not isinstance(drop, (int, float)):
        raise ExportError(f"{where}: cliff drop_m {drop!r} is not a number")
    return float(drop)


def extract_reference_cliff(source_text: str, capability: int = REFERENCE_CAPABILITY) -> dict[str, object]:
    """Cliff drop of the one reference of ``capability`` in a Stage 3.1 references file.

    The reference's scene and goal must each have exactly one cliff hazard, with the same ``drop_m``.
    """
    try:
        references = json.loads(source_text)["references"]
        mine = [r for r in references if r["capability"] == capability]
    except (ValueError, KeyError, TypeError) as error:
        raise ExportError(f"references: malformed: {error!r}") from None
    if len(mine) != 1:
        raise ExportError(f"references: expected one of capability {capability}, found {len(mine)}")
    (reference,) = mine
    try:
        task_id = reference["task_id"]
        scene = _cliff_drop(reference["scene"]["hazards"], f"{task_id} scene")
        goal = _cliff_drop(reference["goal"]["hazards"], f"{task_id} goal")
    except (KeyError, TypeError) as error:
        raise ExportError(f"references: capability {capability}: malformed: {error!r}") from None
    if scene != goal:
        raise ExportError(f"{task_id}: scene drop {scene} differs from the goal's {goal}")
    return {"capability": capability, "task_id": task_id, "drop_m": scene}


def _function(body: list[ast.stmt], name: str) -> ast.FunctionDef:
    found = [n for n in body if isinstance(n, ast.FunctionDef) and n.name == name]
    if len(found) != 1:
        raise ExportError(f"expected one module-level function {name}, found {len(found)}")
    return found[0]


def extract_guide_cliff_drop(guide_text: str, grammar_text: str) -> dict[str, object]:
    """The compile guide's assumed cliff drop: ``CONVENTIONS[GUIDE_KEY]``, checked to be
    ``GUIDE_EXPRESSION`` with ``_mid`` exactly ``GUIDE_MID_BODY``, evaluated on the grammar's
    ``PARAMETER_RANGES[GUIDE_KEY]``."""
    body = _parse(guide_text)
    conventions = _assigned_value(body, "CONVENTIONS")
    if not isinstance(conventions, ast.Dict):
        raise ExportError("CONVENTIONS is not a dict literal")
    entries = [
        value
        for key, value in zip(conventions.keys, conventions.values, strict=True)
        if isinstance(key, ast.Constant) and key.value == GUIDE_KEY
    ]
    if len(entries) != 1:
        raise ExportError(f"CONVENTIONS has {len(entries)} entries {GUIDE_KEY!r}, expected 1")
    if ast.unparse(entries[0]) != GUIDE_EXPRESSION:
        raise ExportError(
            f"CONVENTIONS[{GUIDE_KEY!r}] is {ast.unparse(entries[0])}, expected {GUIDE_EXPRESSION}"
        )
    mid = _function(body, "_mid")
    if [ast.unparse(n) for n in mid.body] != [GUIDE_MID_BODY] or [a.arg for a in mid.args.args] != ["bounds"]:
        raise ExportError(f"_mid is not `{GUIDE_MID_BODY}`")
    ranges = extract_constant(grammar_text, "PARAMETER_RANGES")
    try:
        low, high = ranges[GUIDE_KEY]  # type: ignore[index]
        value = round((low + high) / 2, 2)
    except (KeyError, TypeError, ValueError) as error:
        raise ExportError(f"PARAMETER_RANGES[{GUIDE_KEY!r}] is not a (low, high) pair: {error!r}") from None
    return {GUIDE_KEY: float(value), "range": [float(low), float(high)]}


def _leading_strings(node: ast.expr, name: str, count: int) -> list[list[str]]:
    """The first ``count`` string constants of each tuple of the list or tuple ``name``.

    The tuples may hold calls and names after those (mutators, predicates), so they are read node by
    node and never evaluated; every element must be a tuple that starts with ``count`` plain strings.
    """
    if not isinstance(node, (ast.List, ast.Tuple)):
        raise ExportError(f"{name} is not a list or tuple")
    rows = []
    for index, element in enumerate(node.elts):
        head = element.elts[:count] if isinstance(element, ast.Tuple) else []
        if len(head) != count or not all(
            isinstance(h, ast.Constant) and isinstance(h.value, str) for h in head
        ):
            raise ExportError(f"{name}[{index}] is not a tuple starting with {count} string constants")
        rows.append([h.value for h in head])  # type: ignore[attr-defined]
    return rows


def _duplicates(items: list[str]) -> list[str]:
    return sorted({i for i in items if items.count(i) > 1})


def extract_closure(source_text: str) -> dict[str, object]:
    """The case lists of ``closure.py``: ``cases``, ``synthetic_cases``, ``required_cases``, ``closes``.

    ``CASES`` rows are (case id, capability row as a digit string, artifact, ...) and become
    ``{case_id, row (int), artifact}``; ``SYNTHETIC_CASES`` rows (case id, class, ...) become
    ``{case_id, class}``. Both keep the source order. The ids must be unique and disjoint, every
    ``CLOSES`` key a ``CASES`` id, and every ``CLOSES`` value and synthetic class a required case.
    """
    body = _parse(source_text)
    cases = []
    for case_id, row, artifact in _leading_strings(_assigned_value(body, "CASES"), "CASES", 3):
        if not (row.isascii() and row.isdigit()):
            raise ExportError(f"CASES {case_id}: row {row!r} is not all digits")
        cases.append({"case_id": case_id, "row": int(row), "artifact": artifact})
    synthetic = [
        {"case_id": case_id, "class": cls}
        for case_id, cls in _leading_strings(_assigned_value(body, "SYNTHETIC_CASES"), "SYNTHETIC_CASES", 2)
    ]
    required = _literal(_assigned_value(body, "REQUIRED_CASES"), "REQUIRED_CASES")
    closes = _literal(_assigned_value(body, "CLOSES"), "CLOSES")
    if not (isinstance(required, (list, tuple)) and all(isinstance(r, str) for r in required)):
        raise ExportError("REQUIRED_CASES is not a list of strings")
    if not isinstance(closes, dict) or not all(isinstance(x, str) for kv in closes.items() for x in kv):
        raise ExportError("CLOSES is not a dict of strings")
    required = list(required)
    case_ids = [c["case_id"] for c in cases]
    synthetic_ids = [c["case_id"] for c in synthetic]
    lists = (("CASES", case_ids), ("SYNTHETIC_CASES", synthetic_ids), ("REQUIRED_CASES", required))
    for name, items in lists:
        if _duplicates(items):
            raise ExportError(f"{name}: duplicate {_duplicates(items)}")
    both = sorted(set(case_ids) & set(synthetic_ids))
    if both:
        raise ExportError(f"case ids in both CASES and SYNTHETIC_CASES: {both}")
    if set(closes) - set(case_ids):
        raise ExportError(f"CLOSES keys not in CASES: {sorted(set(closes) - set(case_ids))}")
    classes = set(closes.values()) | {c["class"] for c in synthetic}
    if classes - set(required):
        raise ExportError(f"classes not in REQUIRED_CASES: {sorted(classes - set(required))}")
    return {"cases": cases, "synthetic_cases": synthetic, "required_cases": required, "closes": closes}


def _tree(old_repo: Path, ref: str, path: str) -> str:
    """The tree sha of directory ``path`` at ``ref`` (via ``git ls-tree``); a file or no entry is an error."""
    entry = _git(old_repo, "ls-tree", ref, "--", path).decode().strip()
    meta, _, name = entry.partition("\t")
    if name != path or len(meta.split()) != 3 or meta.split()[1] != "tree":
        raise ExportError(f"{path}: not a directory at {ref} ({entry or 'no entry'})")
    return meta.split()[2]


def closure_artifact_trees(
    old_repo: Path, ref: str, rc0: str, artifacts: list[str]
) -> dict[str, dict[str, str]]:
    """Git tree of each retained artifact directory at ``ref``, required identical at ``rc0``.

    The counted runs came after ``rc0``; a directory with the same tree there holds the bytes the
    adversarial cases were forged from. A missing directory or a different tree is an ``ExportError``.
    """
    trees = {}
    for artifact in sorted(set(artifacts)):
        path = ARTIFACT_DIR.format(artifact)
        tree, early = (_tree(old_repo, c, path) for c in (ref, rc0))
        if tree != early:
            raise ExportError(f"{path}: tree {tree} at {ref} differs at {STAGE31_RC0_TAG} ({early})")
        trees[artifact] = {"tree": tree, "same_tree_at": rc0}
    return trees


def _jsonable(value: object) -> object:
    if isinstance(value, (tuple, list)):
        return [_jsonable(v) for v in value]
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    return value


def _git(old_repo: Path, *args: str) -> bytes:
    result = subprocess.run(["git", "-C", str(old_repo), *args], capture_output=True, check=False)
    if result.returncode:
        raise ExportError(f"git {' '.join(args)} failed: {result.stderr.decode().strip()}")
    return result.stdout


def _git_show(old_repo: Path, ref: str, path: str) -> bytes:
    return _git(old_repo, "show", f"{ref}:{path}")


def _resolve_commit(old_repo: Path, ref: str) -> str:
    """The 40-hex commit sha ``ref`` (tag name, tag object, branch or sha) points to."""
    result = subprocess.run(
        ["git", "-C", str(old_repo), "rev-parse", "--verify", f"{ref}^{{commit}}"],
        capture_output=True,
        check=False,
    )
    if result.returncode:
        raise ExportError(f"cannot resolve {ref!r} to a commit: {result.stderr.decode().strip()}")
    return result.stdout.decode().strip()


def _rater_files(old_repo: Path, ref: str, directory: str) -> list[str]:
    """Sorted ``RATER_GLOB`` files directly in ``directory`` at ``ref`` (via ``git ls-tree``)."""
    listing = _git(old_repo, "ls-tree", "-r", "--name-only", ref, "--", directory).decode()
    parent = PurePosixPath(directory)
    files = sorted(
        name
        for name in listing.splitlines()
        if PurePosixPath(name).parent == parent and fnmatch.fnmatch(PurePosixPath(name).name, RATER_GLOB)
    )
    if not files:
        raise ExportError(f"no {RATER_GLOB} under {directory} at {ref}")
    return files


def _dump(doc: object) -> bytes:
    return (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _render(
    spec: Spec, old_repo: Path, ref: str, rc0: tuple[str, str] = (STAGE31_RC0_TAG, STAGE31_RC0)
) -> bytes:
    """The bytes of ``spec.output``; ``rc0`` is (old-repo ref, commit it must resolve to) for closure."""
    if spec.kind == "rater_files":
        files = _rater_files(old_repo, ref, spec.path)
        return _dump(
            {
                "v_calibration_raters": len(files),
                "rating_files": files,
                "method": f"count of {RATER_GLOB} under {spec.path} at {ref}",
            }
        )
    raw = _git_show(old_repo, ref, spec.path)
    if spec.kind == "copy":
        return raw
    source = raw.decode("utf-8")
    try:
        if spec.kind == "site_design":
            origin = {"path": spec.path, "method": SITE_DESIGN_METHOD}
            return _dump({**extract_site_design(source), "extracted_from": origin})
        if spec.kind == "stop_gaps":
            values, lines = extract_stop_gap_thresholds(source)
            origin = {
                "path": spec.path,
                "method": THRESHOLD_METHOD,
                "lines": {str(c): n for c, n in lines.items()},
            }
            return _dump(
                {"stop_gap_min_m": {str(c): v for c, v in values.items()}, "extracted_from": origin}
            )
        if spec.kind == "reference_cliff":
            origin = {"path": spec.path, "method": REFERENCE_METHOD}
            return _dump({"reference": extract_reference_cliff(source), "extracted_from": origin})
        if spec.kind == "guide_drop":
            grammar = _git_show(old_repo, ref, spec.extra).decode("utf-8")
            origin = {"path": spec.path, "grammar_path": spec.extra, "method": GUIDE_METHOD}
            return _dump({"guide": extract_guide_cliff_drop(source, grammar), "extracted_from": origin})
        if spec.kind == "closure":
            closure = extract_closure(source)
            rc0_sha = _resolve_commit(old_repo, rc0[0])
            if rc0_sha != rc0[1]:
                raise ExportError(f"{rc0[0]!r} resolves to {rc0_sha}, expected {rc0[1]}")
            artifacts = closure_artifact_trees(
                old_repo, ref, rc0_sha, [c["artifact"] for c in closure["cases"]]  # type: ignore[index]
            )
            origin = {
                "path": spec.path,
                "symbols": list(CLOSURE_SYMBOLS),
                "method": CLOSURE_METHOD,
                "rc0": rc0_sha,
            }
            return _dump({**closure, "artifacts": artifacts, "extracted_from": origin})
        if spec.kind == "constant":
            (symbol,) = spec.symbols
            value = extract_constant(source, symbol)
            origin = {"path": spec.path, "symbol": symbol, "method": METHOD}
        elif spec.kind == "constants":
            value = {symbol: extract_constant(source, symbol) for symbol in spec.symbols}
            origin = {"path": spec.path, "symbols": list(spec.symbols), "method": METHOD}
        else:
            (symbol,) = spec.symbols
            value = extract_dataclass_calls(source, symbol)
            origin = {"path": spec.path, "symbol": symbol, "method": DATACLASS_METHOD}
    except ExportError as error:
        raise ExportError(f"{spec.path}: {error}") from None
    return _dump({spec.key: _jsonable(value), "extracted_from": origin})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--old-repo", type=Path, default=OLD_REPO_DEFAULT)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--ref", default=PILOT_REF, help="pilot-v1 ref (default: the pilot-v1 commit)")
    parser.add_argument("--stage31-ref", default=STAGE31_REF, help="Stage 3.1 ref (default: stage31-rc3)")
    parser.add_argument("--site-ref", default=SITE_REF, help="site-tasks commit (default: SITE_REF)")
    parser.add_argument(
        "--rc0-ref", default=STAGE31_RC0_TAG, help="the early ref the artifact trees must equal (default: its tag)"
    )
    parser.add_argument(
        "--rc0-sha", default=STAGE31_RC0, help="the commit --rc0-ref must resolve to"
    )
    args = parser.parse_args(argv)
    old, root = args.old_repo.expanduser(), args.root
    try:
        refs = {
            "pilot": _resolve_commit(old, args.ref),
            "stage31": _resolve_commit(old, args.stage31_ref),
            "site": _resolve_commit(old, args.site_ref),
        }
        rc0 = (args.rc0_ref, args.rc0_sha)
        rendered = [(spec, _render(spec, old, refs[spec.ref], rc0)) for spec in SPECS]
    except ExportError as error:
        print(f"export_pilot_design: {error}", file=sys.stderr)
        return 1
    manifest = root / "data/MANIFEST.json"
    for spec, content in rendered:
        out = root / spec.output
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(content)
        add_entry(manifest, out, repo=REPO_SLUG, ref=refs[spec.ref], original_path=spec.path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
