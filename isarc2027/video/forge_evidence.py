"""Forge a copy of formal Stage 3.1 capability 8 evidence with the paper's "protected actor moved"
recipe and judge it fresh with the counted verifier (task V8b, user decisions U8 and U10).

    uv run --project <rc3 worktree> --frozen python video/forge_evidence.py \\
        --record <record.json> --execution <n|selected> --source <evidence dir> \\
        --out <VIDEO_ROOT>/raw/adversarial/<name>

Run from this clone's root, in the rc3 worktree's environment: the recipe, the copy-and-reseal
pipeline and the verifier are that repository's own code (imported lazily, so the measuring and
checking parts also import in the video venv).

What is done, exactly as the paper's adversarial closure does it (rc3 ``verify_v3/mutations.py``),
except that the case's repair step is left out (U10):

* the task is the frozen one the counted run used (``replay_v3.restore_task``: ``s31-c8`` from
  ``benchmarks/stage31/C.json``, its hashes equal to the job's); the verifier is
  ``scenelab.stage31.verifier.make_verifier()`` pinned to the execution's purpose (the counted
  call, rc3 ``stage31/execute.py``), and must be strict (``require_strict``);
* unforged: ``mutations.baseline`` (copy without ``*.log`` / ``*.xml``, ``align_prompt``,
  ``reseal``) and the verifier;
* forged: ``mutations.run_case`` with ``closure._protected_moved`` alone (every ``pedestrian`` row
  of ``telemetry/actors.csv`` gets ``pose_x + 20``), then ``reseal`` and the verifier. The paper's
  case ``c8-protected-actor-moved`` composes it with ``repair_cap8_control``, a fix-up for the
  retained development run's control episode; on formal evidence that repair itself adds four
  failures, so it is not applied (U10, the controller's offline check).

The source is only read (a sha256 of every file before and after must agree). Each bundle the
verifier judged is copied to ``--out/unforged`` and ``--out/forged`` before it is judged (and
compared after), and ``--out/forgery.json`` records the verdicts, the file and telemetry
differences, the measured shift and where the recipe's code is. The rc3 pipeline's temporary
directory is ``--out/scratch`` (removed afterwards). Nothing is written under ``/data``.

``check_forgery`` is what the clip relies on: the unforged copy passes with the stored predicates
and outcome codes, the forged copy fails exactly ``protected_actor_on_declared_path`` with the
outcome codes unchanged, the two bundles differ only in ``telemetry/actors.csv``, and only the
pedestrian's ``pose_x`` moved, by one shift.

Exit codes: 0 the result is as expected, 3 it is not (``forgery.json`` says why), 2 refused before
anything was forged.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import shutil
import sys
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Final

_CLONE_ROOT = Path(__file__).resolve().parents[1]
if str(_CLONE_ROOT) not in sys.path:  # run as a script from the old repository's environment
    sys.path.insert(0, str(_CLONE_ROOT))

from video import replay_common  # noqa: E402
from video.replay_common import (  # noqa: E402
    EXIT_MATCH,
    EXIT_MISMATCH,
    EXIT_REFUSED,
    require_outside_data,
    require_under_raw,
)

SCHEMA: Final = "isarc27-video-forgery/v1"
CASE_ID: Final = "c8-protected-actor-moved"
CASE_CLASS: Final = "8:protected_removed_or_moved"
EXPECTED_PREDICATE: Final = "protected_actor_on_declared_path"
MOVED_ACTOR: Final = "pedestrian"
MOVED_FIELD: Final = "pose_x"
ACTORS_CSV: Final = "telemetry/actors.csv"
# float noise allowed between the per-row shifts (str(float(x) + 20) is exact to about 1e-14)
SHIFT_TOLERANCE: Final = 1e-9
VERDICT_KEYS: Final = (
    "outcome_code",
    "control_outcome_code",
    "compile_fidelity",
    "control_passed",
    "safety_violation",
    "error",
)
RC3_COMMIT: Final = "aacb7a9636bc293e814bcfeaf690f107b11ea83c"


# =============================================================================================
# measuring (pure)
# =============================================================================================


def _read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with Path(path).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or ()), list(reader)


def telemetry_delta(before: Path, after: Path) -> dict[str, Any]:
    """How ``after`` (an ``actors.csv``) differs from ``before``, row by row: the rows, how many
    changed, which actors and which columns, and the smallest and largest ``pose_x`` shift of a
    changed row. Raises ValueError when the files do not line up (other columns, another number of
    rows, or a row of another time or actor)."""
    fields_a, rows_a = _read_csv(before)
    fields_b, rows_b = _read_csv(after)
    if fields_a != fields_b:
        raise ValueError(f"the columns differ: {fields_a} and {fields_b}")
    if len(rows_a) != len(rows_b):
        raise ValueError(f"{len(rows_a)} and {len(rows_b)} rows")
    actors: set[str] = set()
    fields: set[str] = set()
    shifts: list[float] = []
    for index, (a, b) in enumerate(zip(rows_a, rows_b, strict=True)):
        if a.get("actor_id") != b.get("actor_id") or a.get("t") != b.get("t"):
            raise ValueError(f"row {index} is of another actor or time")
        if a == b:
            continue
        actors.add(str(a.get("actor_id")))
        fields.update(k for k in a if a[k] != b[k])
        shifts.append(float(b[MOVED_FIELD]) - float(a[MOVED_FIELD]))
    return {
        "rows": len(rows_a),
        "rows_changed": len(shifts),
        "actors_changed": sorted(actors),
        "fields_changed": sorted(fields),
        "dx_min": min(shifts) if shifts else None,
        "dx_max": max(shifts) if shifts else None,
    }


def measured_dx(delta: Mapping[str, Any]) -> float:
    """The one shift of the recipe: only the pedestrian's rows changed, only in ``pose_x``, all by
    the same amount (within float noise). ValueError otherwise."""
    if not delta.get("rows_changed"):
        raise ValueError("no row changed")
    if delta.get("actors_changed") != [MOVED_ACTOR]:
        raise ValueError(f"actors changed: {delta.get('actors_changed')}, not [{MOVED_ACTOR!r}]")
    if delta.get("fields_changed") != [MOVED_FIELD]:
        raise ValueError(f"fields changed: {delta.get('fields_changed')}, not [{MOVED_FIELD!r}]")
    low, high = float(delta["dx_min"]), float(delta["dx_max"])
    if not (math.isfinite(low) and math.isfinite(high)) or high - low > SHIFT_TOLERANCE:
        raise ValueError(f"not one shift: {low} .. {high}")
    return (low + high) / 2


def render_dx(dx: float) -> str:
    """The shift as the card writes it: rounded to six decimal places, no trailing zeros (20.0:
    ``20``). The rounding hides float noise, so a caller that burns a fixed number must also compare
    the number itself (``make_adversarial.burn_guard``: |dx - 20| < 1e-6)."""
    if not math.isfinite(dx):
        raise ValueError(f"not a finite shift: {dx!r}")
    return format(round(dx, 6), "g")


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def tree_hashes(root: Path) -> dict[str, str]:
    """``relative path -> sha256`` of every file below ``root``."""
    root = Path(root)
    return {
        p.relative_to(root).as_posix(): file_sha256(p)
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def tree_diff(first: Path, second: Path) -> dict[str, Any]:
    """Which files differ between two directories, by sha256."""
    a, b = tree_hashes(first), tree_hashes(second)
    return {
        "identical": sum(1 for k in a if k in b and a[k] == b[k]),
        "changed": sorted(k for k in a if k in b and a[k] != b[k]),
        "only_in_first": sorted(set(a) - set(b)),
        "only_in_second": sorted(set(b) - set(a)),
    }


# =============================================================================================
# checking (pure)
# =============================================================================================


def false_predicates(verification: Mapping[str, Any]) -> list[str]:
    return sorted(k for k, v in (verification.get("predicates") or {}).items() if v is not True)


def check_forgery(result: Mapping[str, Any]) -> list[str]:
    """What is wrong with a forgery result for the clip (empty: nothing). The unforged copy must
    pass with the stored predicates and verdict fields; the forged copy must fail exactly
    ``EXPECTED_PREDICATE`` (its only predicate that differs from the unforged one), keep the
    stored outcome codes, compile fidelity, benign control, no safety violation and no error; the
    bundles must differ only in ``telemetry/actors.csv`` and both be kept; only the pedestrian's
    ``pose_x`` may have moved, by one shift; the source must be unchanged."""
    problems: list[str] = []

    def need(ok: bool, text: str) -> None:
        if not ok:
            problems.append(text)

    try:
        stored = result["stored_verification"]
        unforged, forged = result["unforged"], result["forged"]
        u, f = unforged["verification"], forged["verification"]
        bundles, telemetry = result["bundles"], result["telemetry"]
    except (KeyError, TypeError) as exc:
        return [f"the result has no {exc}"]

    need(unforged.get("passed") is True, f"the unforged copy passed {unforged.get('passed')!r}")
    need(unforged.get("failed") == [], f"the unforged copy fails {unforged.get('failed')!r}")
    up, sp = u.get("predicates") or {}, stored.get("predicates") or {}
    need(
        bool(sp) and up == sp,
        "the unforged copy's predicates differ from the stored ones: "
        f"{sorted(k for k in set(up) | set(sp) if up.get(k) != sp.get(k))}",
    )
    for key in VERDICT_KEYS:
        need(
            u.get(key) == stored.get(key),
            f"the unforged copy's {key} {u.get(key)!r}, stored {stored.get(key)!r}",
        )

    need(forged.get("passed") is False, f"the forged copy passed {forged.get('passed')!r}")
    need(
        forged.get("failed") == [EXPECTED_PREDICATE],
        f"the forged copy fails {forged.get('failed')!r}, not only {EXPECTED_PREDICATE}",
    )
    need(
        false_predicates(f) == [EXPECTED_PREDICATE],
        f"the forged copy's false predicates are {false_predicates(f)}, not only"
        f" {EXPECTED_PREDICATE}",
    )
    fp = f.get("predicates") or {}
    flipped = sorted(k for k in set(up) | set(fp) if up.get(k) != fp.get(k))
    need(
        flipped == [EXPECTED_PREDICATE],
        f"predicates that differ between the copies: {flipped}, not only {EXPECTED_PREDICATE}",
    )
    for key in VERDICT_KEYS:
        need(
            f.get(key) == stored.get(key),
            f"the forged copy's {key} {f.get(key)!r}, stored {stored.get(key)!r} (the outcome is"
            " not presented as changed)",
        )

    diff = bundles.get("unforged_vs_forged") or {}
    need(
        diff.get("changed") == [ACTORS_CSV]
        and not diff.get("only_in_first")
        and not diff.get("only_in_second"),
        f"the forged bundle differs from the unforged one in other files: {diff}",
    )
    persisted = bundles.get("persisted") or {}
    need(
        persisted.get("unforged") is True and persisted.get("forged") is True,
        f"the judged bundles were not kept intact: {persisted}",
    )
    try:
        measured_dx(telemetry)
    except (ValueError, KeyError, TypeError) as exc:
        problems.append(f"telemetry: {exc}")
    need(result.get("source_unchanged") is True, "the source evidence changed")
    return problems


# =============================================================================================
# forging (the rc3 environment)
# =============================================================================================


def _line_of(path: Path, text: str) -> int:
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if text in line:
            return number
    raise ValueError(f"{text!r} is not in {path}")


def recipe_source() -> dict[str, Any]:
    """Where the recipe is in the rc3 worktree: the case entry, its mutator, the pipeline's
    functions (file relative to the repository, first line, file sha256), the class it closes and
    the predicate the paper's case must fail. Refuses (ValueError) a worktree whose case is not
    the one this tool forges."""
    import inspect

    from scenelab.paths import repo_root
    from scenelab.verify_v3 import closure, mutations

    root = repo_root()

    def where(function: Callable[..., Any]) -> dict[str, Any]:
        path = Path(inspect.getsourcefile(function) or "")
        return {
            "function": function.__name__,
            "file": path.resolve().relative_to(root.resolve()).as_posix(),
            "line": inspect.getsourcelines(function)[1],
            "file_sha256": file_sha256(path),
        }

    entries = [case for case in closure.CASES if case[0] == CASE_ID]
    if len(entries) != 1:
        raise ValueError(f"{len(entries)} entries {CASE_ID!r} in closure.CASES")
    _case_id, row, artifact, task_id, _mutate, expected = entries[0]
    closes = closure.CLOSES.get(CASE_ID)
    if closes != CASE_CLASS or expected != EXPECTED_PREDICATE:
        raise ValueError(f"{CASE_ID} closes {closes!r} and must fail {expected!r}")
    closure_file = Path(inspect.getsourcefile(closure) or "")
    return {
        "case_id": CASE_ID,
        "closes": closes,
        "paper_expected_predicate": expected,
        "paper_case": {
            "plan_row": row,
            "artifact": artifact,
            "task": task_id,
            "mutation": "_compose(repair_cap8_control, _protected_moved)",
        },
        "case_entry": {
            "file": closure_file.resolve().relative_to(root.resolve()).as_posix(),
            "line": _line_of(closure_file, f'"{CASE_ID}",'),
        },
        "mutator": where(closure._protected_moved),
        "repair_cap8_control": {
            **where(closure.repair_cap8_control),
            "applied": False,
            "why": "U10: it repairs the retained development run's control episode; on the formal"
            " evidence it adds four failures, so the forgery is the mutator alone",
        },
        "pipeline": {
            name: where(getattr(mutations, name))
            for name in ("open_bundle", "align_prompt", "reseal", "run_case", "baseline")
        },
        "reseal": where(mutations.reseal),
    }


def _keeping(dest: Path, inner: Callable[..., Any], kept: dict[str, Any]) -> Callable[..., Any]:
    """A verify callable for ``run_case`` / ``baseline`` that first copies the bundle about to be
    judged to ``dest``, then judges it, then checks the copy still equals the bundle."""

    def verify(**arguments: Any) -> Any:
        bundle = Path(arguments["evidence_dir"])
        shutil.copytree(bundle, dest)
        verification = inner(**arguments)
        diff = tree_diff(bundle, dest)
        kept[dest.name] = not (diff["changed"] or diff["only_in_first"] or diff["only_in_second"])
        return verification

    return verify


def _judged(verification: Any) -> dict[str, Any]:
    import dataclasses

    from scenelab.stage31.core import jsonable

    return {
        "verification": jsonable(dataclasses.asdict(verification)),
        "passed": bool(verification.passed),
        "failed": list(verification.failed),
    }


def forge(record: Mapping[str, Any], index: int, source: Path, out: Path) -> dict[str, Any]:
    """Forge and judge a copy of ``source`` (an evidence directory of the record's execution
    ``index``) into ``out``; returns the result (not yet written)."""
    from functools import partial

    from scenelab.contracts.common import loads_strict
    from scenelab.paths import repo_root
    from scenelab.stage31.verifier import make_verifier
    from scenelab.verify_v3 import closure
    from scenelab.verify_v3.mutations import Case, baseline, run_case
    from scenelab.verify_v3.strictness import require_strict

    from video import replay_v3

    source, out = Path(source), Path(out)
    require_under_raw(out)
    execution = record["executions"][index]
    job = loads_strict((source / "job.json").read_bytes())
    for key, want in (
        ("task_id", record.get("task_id")),
        ("candidate_id", execution.get("candidate_id")),
        ("seed", execution.get("seed")),
        ("purpose", execution.get("purpose")),
    ):
        if job.get(key) != want:
            raise ValueError(f"the source's job.json {key} {job.get(key)!r}, the record's {want!r}")
    task = replay_v3.restore_task(record, job, None)
    require_strict("a forged-evidence verdict")
    verifier = partial(make_verifier(), purpose=execution["purpose"])
    recipe = recipe_source()
    case = Case(
        CASE_ID, 8, "protected actor moved, without the repair (U10)", closure._protected_moved
    )

    before = tree_hashes(source)
    out.mkdir(parents=True, exist_ok=False)
    scratch = out / "scratch"
    scratch.mkdir()
    kept: dict[str, Any] = {}
    previous = tempfile.tempdir
    tempfile.tempdir = str(scratch)
    try:
        unforged = baseline(source, task, _keeping(out / "unforged", verifier, kept))
        forged = run_case(case, source, task, _keeping(out / "forged", verifier, kept))
    finally:
        tempfile.tempdir = previous
    scratch.rmdir()  # the pipeline's TemporaryDirectory removed itself
    after = tree_hashes(source)

    result: dict[str, Any] = {
        "schema": SCHEMA,
        "record": {
            "run_id": record.get("run_id"),
            "task_id": record.get("task_id"),
            "task_kind": record.get("task_kind"),
            "cell_seed": record.get("seed"),
            "execution_index": index,
            "execution_purpose": execution.get("purpose"),
            "candidate_id": execution.get("candidate_id"),
            "job_seed": execution.get("seed"),
            "stored_evidence_dir": execution.get("evidence_dir"),
        },
        "source": {
            "dir": str(source),
            "is_the_stored_evidence": str(source) == str(execution.get("evidence_dir")),
            "files": len(before),
            "actors_csv_sha256": before.get(ACTORS_CSV),
            "job_json_sha256": before.get("job.json"),
        },
        "source_unchanged": before == after,
        "task": {
            "task_id": task.task_id,
            "set": replay_v3.TASK_SET_FILES[str(record["task_kind"])],
        },
        "verifier": {
            "factory": "scenelab.stage31.verifier.make_verifier",
            "purpose": execution["purpose"],
            "strict": True,
        },
        "recipe": recipe,
        "rc3_worktree": replay_common.git_head(repo_root(), detail=True),
        "tool": {
            **replay_common.git_head(_CLONE_ROOT, detail=True, untracked=True),
            "script": "video/forge_evidence.py",
            "command": list(sys.argv),
        },
        "stored_verification": {
            k: v for k, v in execution["verification"].items() if k != "metrics"
        },
        "unforged": _judged(unforged),
        "forged": _judged(forged),
        "bundles": {
            "unforged_dir": str(out / "unforged"),
            "forged_dir": str(out / "forged"),
            "unforged_vs_forged": tree_diff(out / "unforged", out / "forged"),
            "source_vs_unforged": tree_diff(source, out / "unforged"),
            "persisted": {name: kept.get(name) is True for name in ("unforged", "forged")},
        },
        "telemetry": telemetry_delta(out / "unforged" / ACTORS_CSV, out / "forged" / ACTORS_CSV),
    }
    if (out / "unforged" / "control" / ACTORS_CSV).is_file():
        result["telemetry_control"] = telemetry_delta(
            out / "unforged" / "control" / ACTORS_CSV, out / "forged" / "control" / ACTORS_CSV
        )
    for name in ("unforged", "forged"):
        result["bundles"][f"{name}_actors_csv_sha256"] = file_sha256(out / name / ACTORS_CSV)
    try:
        dx = measured_dx(result["telemetry"])
        result["dx_m"] = {"value": dx, "rendered": render_dx(dx)}
    except ValueError as exc:
        result["dx_m"] = {"value": None, "problem": str(exc)}
    result["problems"] = check_forgery(result)
    return result


# =============================================================================================
# command line
# =============================================================================================


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="video/forge_evidence.py", description=(__doc__ or "").split("\n")[0]
    )
    parser.add_argument("--record", type=Path, required=True)
    parser.add_argument("--execution", required=True, help="an index or 'selected'")
    parser.add_argument("--source", type=Path, required=True, help="the evidence dir to copy")
    parser.add_argument("--out", type=Path, required=True, help="below VIDEO_ROOT/raw, new")
    return parser


def _refuse(message: str) -> int:
    print(f"forge_evidence: refused: {message}", file=sys.stderr)
    return EXIT_REFUSED


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    out = Path(os.path.abspath(args.out))
    source = Path(os.path.abspath(args.source))
    try:
        require_under_raw(out)
        require_outside_data(out)
    except ValueError as exc:
        return _refuse(str(exc))
    if out.exists():
        return _refuse(f"{out} exists")
    if os.path.commonpath([os.path.realpath(out), os.path.realpath(source)]) == os.path.realpath(
        out
    ):
        return _refuse(f"the source {source} is inside the output {out}")
    try:
        record = json.loads(args.record.read_text(encoding="utf-8"))
        from video.replay_v3 import resolve_execution

        index = resolve_execution(record, args.execution)
    except (OSError, ValueError, replay_common.Refused) as exc:
        return _refuse(str(exc))
    if not (source / "job.json").is_file():
        return _refuse(f"{source} has no job.json")
    try:
        import scenelab  # noqa: F401
    except ImportError:
        return _refuse("scenelab is not importable: run under `uv run --project <rc3 worktree>`")
    try:
        result = forge(record, index, source, out)
    except (OSError, ValueError, KeyError) as exc:
        return _refuse(f"{type(exc).__name__}: {exc}")
    replay_common.write_json(out / "forgery.json", result)
    summary = {
        "unforged": [result["unforged"]["passed"], result["unforged"]["failed"]],
        "forged": [result["forged"]["passed"], result["forged"]["failed"]],
        "dx_m": result["dx_m"],
        "problems": result["problems"],
    }
    print(json.dumps(summary, indent=2))
    return EXIT_MISMATCH if result["problems"] else EXIT_MATCH


if __name__ == "__main__":
    raise SystemExit(main())
