"""Derive a WP17 constraint sheet (eval_v4 v1.3, i27-s2-w4 ... w10) from the frozen base sheet i27-s2-w1; check one.

A derived sheet is the base sheet field by field (schema, bindings, constraints, locked_physics, allow_unsupported,
expected_behavior, any optional block) with only these replaced: `task_id`, `text`, `text_sha256` (sha256 of the UTF-8
text), the `span` of every constraint that has one in the base, `authored_by`, and `reviewed_by` / `frozen_sha256`,
which are null (the keys stay, last, in the base's order) in a draft as in the unreviewed v1.2 drafts (f03eac2) and set
by --freeze after the reviews as in the frozen v1.2 sheets (3e05b01): frozen_sha256 = eval_v4.constraints.sheet_sha256
of the sheet, reviewed_by inside the hash. The hashing functions are eval_v4's; nothing here copies them.

    derive:  uv run python -I tools/wp17_sheets/derive.py --base eval_v4/constraints/i27-s2-w1.json --task-id i27-s2-wN
                 --text-file TEXT --spans SPANS.json --authored-by "..." --out OUT [--freeze --reviewed-by "..."]
    check:   uv run python -I tools/wp17_sheets/derive.py --check DERIVED --base eval_v4/constraints/i27-s2-w1.json

TEXT is the prompt, UTF-8, read exactly (no stripping: a file with a trailing newline is refused). SPANS.json is
{constraint_id: span}, one entry for each base constraint that has a span, each a verbatim substring of the text.
Refused, nothing written: a span that is not a verbatim substring of the text; a spans key that is not a base
constraint with a span; a base constraint with a span missing from spans; a base that is not frozen (frozen_sha256 null
or not the sheet's hash) or not valid; an existing --out. Every problem is listed at once; exit 2.

--check is at least as strict as deriving (it gates the scorer's input). It lists every field of the derived sheet that
differs from the base, and exits 0 only when: the task id is a valid sheet name other than the base's, the text has no
surrounding whitespace or BOM, only the replaced fields differ, the text_sha256 is the text's, every span is verbatim,
the constraint list, ids and key order are the base's, the sheet is a consistent draft (reviewed_by and frozen_sha256
both null) or frozen (both set, hash right), and the file is in the stored serialisation; else it prints each problem
to stderr and exits 1 (2 when a file cannot be read).

Run it by path, as above: python -I leaves the repository off sys.path, and when this file is run by path it puts the
repository root on sys.path itself. `python -m tools.wp17_sheets.derive` from the repository root works without -I.
"""

import argparse
import copy
import hashlib
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

if __package__ in (None, ""):  # run by path: python -I leaves the working directory and the script's off sys.path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from eval_v4.constraints import _sha256_text as text_sha256  # the function eval_v4 checks text_sha256 with
from eval_v4.constraints import sheet_sha256, validate_sheet
from eval_v4.jsonio import StrictJSONError, loads_strict
from eval_v4.sheets import DataFileError, sheet_path

REPLACED_FIELDS = ("task_id", "text", "text_sha256", "authored_by", "reviewed_by", "frozen_sha256")
SHEET = "<sheet>"
DIFFERS, MISSING, EXTRA, ORDER = "differs", "missing", "extra", "order"


class DeriveError(ValueError):
    """A sheet cannot be derived, frozen or read; the message lists every problem."""

    def __init__(self, problems: str | Sequence[str]):
        problems = [problems] if isinstance(problems, str) else list(problems)
        super().__init__(f"{len(problems)} problem(s):\n" + "\n".join(f"  - {p}" for p in problems))


def _is_str(value: object) -> bool:
    return isinstance(value, str) and value.strip() != ""


def serialise(sheet: Mapping) -> str:
    """The stored sheets' serialisation: indent 2, key order kept, non-ASCII kept, one trailing newline."""
    return json.dumps(sheet, indent=2, ensure_ascii=False) + "\n"


def span_ids(sheet: Mapping) -> list[str]:
    """The ids, in order, of the constraints that have a span."""
    return [item["id"] for item in sheet["constraints"] if "span" in item]


def _base_problems(base: object) -> list[str]:
    if not isinstance(base, Mapping):
        return ["base: must be a JSON object"]
    problems = [f"base: {p}" for p in validate_sheet(base)]
    if not problems:
        frozen = base.get("frozen_sha256")
        if frozen is None:
            problems.append("base is not frozen: frozen_sha256 is null")
        elif frozen != sheet_sha256(base):
            problems.append("base is not frozen: frozen_sha256 is not the sheet's sha256")
    return problems


def require_frozen(base: object) -> None:
    """Raise DeriveError unless the base is a valid sheet with frozen_sha256 set and equal to its sha256."""
    problems = _base_problems(base)
    if problems:
        raise DeriveError(problems)


def _task_id_problems(task_id: object, base: Mapping) -> list[str]:
    try:
        sheet_path(task_id)  # eval_v4's rule for a sheet name
    except DataFileError as exc:
        return [str(exc)]
    return [f"task id {task_id!r} is the base's own"] if task_id == base["task_id"] else []


def _text_problems(text: object) -> list[str]:
    if not _is_str(text):
        return ["text: must be a non-empty string"]
    if text != text.strip() or text.startswith("\ufeff"):
        return ["text: has surrounding whitespace or a BOM; it must be the exact prompt"]
    return []


def _wording_problems(task_id: object, text: object, base: Mapping) -> list[str]:
    """What derive and check both require of a sheet's task id and text (check must not accept what derive refuses)."""
    return _task_id_problems(task_id, base) + _text_problems(text)


def derive(base: Mapping, *, task_id: str, text: str, spans: Mapping, authored_by: str) -> dict:
    """The draft sheet (reviewed_by and frozen_sha256 null) of a new task wording from the frozen base sheet."""
    require_frozen(base)
    problems = _wording_problems(task_id, text, base)
    text_ok = not _text_problems(text)
    if not _is_str(authored_by):
        problems.append("authored_by: must be a non-empty string")
    if not isinstance(spans, Mapping):
        problems.append("spans: must be a JSON object {constraint_id: span}")
        spans = {}
    wanted = span_ids(base)
    ids = {item["id"] for item in base["constraints"]}
    for key in spans:
        if key not in ids:
            problems.append(f"spans key {key!r}: not a constraint of the base")
        elif key not in wanted:
            problems.append(f"spans key {key!r}: the constraint has no span in the base")
    for cid in wanted:
        if cid not in spans:
            problems.append(f"spans: {cid!r} has a span in the base but is missing from spans")
            continue
        span = spans[cid]
        if not isinstance(span, str) or span == "":
            problems.append(f"spans[{cid}]: must be a non-empty string")
        elif text_ok and span not in text:
            problems.append(f"spans[{cid}]: {span!r} is not a verbatim substring of the text")
    if problems:
        raise DeriveError(problems)
    sheet = copy.deepcopy(dict(base))  # assigning to an existing key keeps the base's key order
    sheet["task_id"] = task_id
    sheet["text"] = text
    sheet["text_sha256"] = text_sha256(text)
    for item in sheet["constraints"]:
        if "span" in item:
            item["span"] = spans[item["id"]]
    sheet["authored_by"] = authored_by
    sheet["reviewed_by"] = None
    sheet["frozen_sha256"] = None
    invalid = validate_sheet(sheet)
    if invalid:  # cannot happen when the checks above pass; fail closed rather than write an invalid sheet
        raise DeriveError([f"derived sheet is invalid: {p}" for p in invalid])
    return sheet


def freeze(sheet: Mapping, reviewed_by: str) -> dict:
    """The sheet with reviewed_by set and frozen_sha256 = sheet_sha256 of it (reviewed_by in the hash), as in v1.2."""
    problems = []
    if not _is_str(reviewed_by):
        problems.append("reviewed_by: must be a non-empty string")
    if not isinstance(sheet, Mapping):
        problems.append("sheet: must be a JSON object")
    if problems:
        raise DeriveError(problems)
    frozen = copy.deepcopy(dict(sheet))
    frozen["reviewed_by"] = reviewed_by
    frozen["frozen_sha256"] = sheet_sha256(frozen)
    invalid = validate_sheet(frozen)  # fail closed: an invalid sheet is never frozen
    if invalid:
        raise DeriveError([f"cannot freeze an invalid sheet: {p}" for p in invalid])
    return frozen


# ---- check ----------------------------------------------------------------------------------------------------------


def _walk(derived: object, base: object, path: tuple, out: list) -> None:
    """Append (path, kind) for every place the two JSON values differ; a path is keys and list indices."""
    if isinstance(derived, Mapping) and isinstance(base, Mapping):
        for key in base:
            if key in derived:
                _walk(derived[key], base[key], path + (key,), out)
            else:
                out.append((path + (key,), MISSING))
        out += [(path + (key,), EXTRA) for key in derived if key not in base]
        if set(derived) == set(base) and list(derived) != list(base):
            out.append((path, ORDER))
    elif isinstance(derived, list) and isinstance(base, list):
        if len(derived) != len(base):
            out.append((path, f"length {len(derived)} (derived) != {len(base)} (base)"))
        for index, (d, b) in enumerate(zip(derived, base)):
            _walk(d, b, path + (index,), out)
    elif type(derived) is not type(base) or derived != base:  # type: 1 and 1.0 and true are three JSON values
        out.append((path, DIFFERS))


def _format(path: tuple, base: object) -> str:
    """task_id, bindings.robot.role, constraints[pick_object.mass].span (a constraint by its base id), range[0]."""
    if not path:
        return SHEET
    text, node = "", base
    for part in path:
        if isinstance(part, int):
            label = part
            if isinstance(node, list) and part < len(node):
                node = node[part]
                if isinstance(node, Mapping) and isinstance(node.get("id"), str):
                    label = node["id"]
            else:
                node = None
            text += f"[{label}]"
        else:
            text += ("." if text else "") + part
            node = node.get(part) if isinstance(node, Mapping) else None
    return text


def _is_replaced(path: tuple, kind: str) -> bool:
    if kind != DIFFERS:
        return False
    return path in {(field,) for field in REPLACED_FIELDS} or (
        len(path) == 3 and path[0] == "constraints" and isinstance(path[1], int) and path[2] == "span")


def _differences(derived: object, base: object) -> list[tuple[tuple, str]]:
    out: list = []
    _walk(derived, base, (), out)
    return out


def differences(derived: Mapping, base: Mapping) -> list[str]:
    """The path of every field of the derived sheet that differs from the base (the replaced ones included)."""
    return [_format(path, base) for path, _ in _differences(derived, base)]


def status(sheet: Mapping) -> str:
    return "frozen" if sheet.get("frozen_sha256") is not None else "draft"


def check(derived: object, base: Mapping) -> list[str]:
    """Every problem of a derived sheet against its base; an empty list means it is the base with only the replaced
    fields changed, and a consistent draft or frozen sheet."""
    problems = _base_problems(base)
    if problems:
        return problems
    if not isinstance(derived, Mapping):
        return ["derived sheet: must be a JSON object"]
    problems = [f"invalid sheet: {p}" for p in validate_sheet(derived)]  # text_sha256, verbatim spans, frozen hash
    problems += _wording_problems(derived.get("task_id"), derived.get("text"), base)
    for path, kind in _differences(derived, base):
        where = _format(path, base)
        if _is_replaced(path, kind):
            continue
        problems.append({
            DIFFERS: f"{where}: differs from the base (not a replaced field)",
            MISSING: f"{where}: missing from the derived sheet (the base has it)",
            EXTRA: f"{where}: not in the base",
            ORDER: f"{where}: key order differs from the base",
        }.get(kind, f"{where}: {kind}"))
    if (derived.get("reviewed_by") is None) != (derived.get("frozen_sha256") is None):
        problems.append("reviewed_by and frozen_sha256: both must be null (a draft) or both set (frozen)")
    return problems


# ---- command line ---------------------------------------------------------------------------------------------------


def _read_bytes(path: str, label: str) -> bytes:
    try:
        return Path(path).read_bytes()
    except OSError as exc:
        raise DeriveError(f"{label} {path}: cannot read: {exc}") from exc


def _parse_json(raw: bytes, path: str, label: str) -> object:
    try:
        return loads_strict(raw.decode("utf-8"))
    except (ValueError, StrictJSONError) as exc:  # UnicodeDecodeError, JSONDecodeError are ValueErrors
        raise DeriveError(f"{label} {path}: cannot read as UTF-8 JSON: {exc}") from exc


def _read_json(path: str, label: str) -> object:
    return _parse_json(_read_bytes(path, label), path, label)


def _read_text(path: str) -> str:
    try:
        return Path(path).read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise DeriveError(f"text file {path}: cannot read as UTF-8: {exc}") from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tools/wp17_sheets/derive.py",
        description="Derive a WP17 constraint sheet from the frozen base sheet, or --check one against it.")
    parser.add_argument("--base", required=True, help="the frozen base sheet, eval_v4/constraints/i27-s2-w1.json")
    parser.add_argument("--check", metavar="DERIVED", help="check this derived sheet against --base")
    parser.add_argument("--task-id", help="the new sheet's task id, i27-s2-wN")
    parser.add_argument("--text-file", help="the prompt, UTF-8, read exactly")
    parser.add_argument("--spans", help="JSON {constraint_id: span}, one per base constraint that has a span")
    parser.add_argument("--authored-by", help="authored_by of the new sheet")
    parser.add_argument("--out", help="the sheet file to write (must not exist)")
    parser.add_argument("--freeze", action="store_true", help="also set reviewed_by and frozen_sha256 (after reviews)")
    parser.add_argument("--reviewed-by", help="reviewed_by of a frozen sheet (with --freeze)")
    return parser


def _derive_main(args) -> int:
    base = _read_json(args.base, "base")
    text = _read_text(args.text_file)
    spans = _read_json(args.spans, "spans")
    sheet = derive(base, task_id=args.task_id, text=text, spans=spans, authored_by=args.authored_by)
    if args.freeze:
        sheet = freeze(sheet, args.reviewed_by)
    raw = serialise(sheet).encode("utf-8")
    try:
        with open(args.out, "xb") as handle:  # exclusive: never overwrites (the base included)
            handle.write(raw)
    except FileExistsError:
        raise DeriveError(f"{args.out} exists: refusing to overwrite") from None
    except OSError as exc:
        raise DeriveError(f"cannot write {args.out}: {exc}") from exc
    print(f"wrote {args.out}  sha256 {hashlib.sha256(raw).hexdigest()}  task_id {sheet['task_id']}  {status(sheet)}")
    return 0


def _check_main(args) -> int:
    base = _read_json(args.base, "base")
    raw = _read_bytes(args.check, "derived sheet")  # one read: the bytes checked are the bytes parsed
    derived = _parse_json(raw, args.check, "derived sheet")
    problems = check(derived, base)
    if raw != serialise(derived).encode("utf-8"):
        problems.append("file: not in the stored serialisation (indent 2, key order kept, non-ASCII kept, one trailing "
                        "newline)")
    if problems:
        print(f"check failed: {len(problems)} problem(s) in {args.check}", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    paths = differences(derived, base)
    print(f"ok: {args.check} is {base['task_id']} with only the replaced fields differing ({status(derived)}); "
          f"{len(paths)} field(s) differ:")
    for path in paths:
        print(f"  {path}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    options = {"--task-id": args.task_id, "--text-file": args.text_file, "--spans": args.spans,
               "--authored-by": args.authored_by, "--out": args.out, "--reviewed-by": args.reviewed_by,
               "--freeze": args.freeze or None}
    given = [flag for flag, value in options.items() if value is not None]
    if args.check is not None:
        if given:
            parser.error(f"--check takes only --base, not {', '.join(given)}")
    else:
        missing = [flag for flag in ("--task-id", "--text-file", "--spans", "--authored-by", "--out")
                   if options[flag] is None]
        if missing:
            parser.error(f"deriving needs {', '.join(missing)}")
        if args.freeze != (args.reviewed_by is not None):
            parser.error("--freeze and --reviewed-by go together")
    try:
        return _check_main(args) if args.check is not None else _derive_main(args)
    except DeriveError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
