"""Loaders for the WP2 threshold file and the safety parameter file, and the threshold accessor.

Sensitivity files (WP2-sensitivity-v1 section 4.3). A file made by `eval_v4.sensitivity.derive_thresholds` is a
copy of the registered file with exactly one leaf under `checks.<check>.threshold` replaced, plus a top-level
`sensitivity_of` object `{base_sha256, check, key, value}`. The primary loader refuses such a file. Sensitivity
mode (`sensitivity=True`) accepts it, and with `base_path` it re-checks the one-leaf difference against the
registered file, so a tampered derived file cannot be loaded. Sensitivity mode on the registered file itself
behaves exactly as the primary loader (same data, no `sensitivity_of`), which is what lets the regression gate
(section 4.4) compare outputs byte for byte.
"""

import hashlib
import json
import math
import re
from collections.abc import Mapping, Sequence
from pathlib import Path

from eval_v4.jsonio import StrictJSONError, loads_strict

THRESHOLDS_SCHEMA = "eval_v4/wp2_thresholds/v1"
SAFETY_SCHEMA = "eval_v4/safety_params/v1"
DERIVED_KEY = "sensitivity_of"
DERIVED_FIELDS = ("base_sha256", "check", "key", "value")
# The registered thresholds file, wp2_thresholds_v2.json (WP2-checks-v2; WP2-DEVIATIONS D2 makes it the sensitivity base).
# Sensitivity mode checks its `base_path` against this sha256 unless the caller passes another (tests: None).
REGISTERED_THRESHOLDS_SHA256 = "0a22ce6308f18c784e0d93a86a549fd3c5188774f1c5d7f0960ad59309842465"
_SHA256_RE = re.compile(r"[0-9a-f]{64}")


class ThresholdsError(ValueError):
    """A threshold or safety-parameter file is unusable."""


def _read(path: Path | str, schema: str, expected_sha256: str | None) -> dict:
    raw = Path(path).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and sha != expected_sha256:
        raise ThresholdsError(f"{path}: sha256 {sha} differs from expected {expected_sha256}")
    try:
        data = loads_strict(raw)
    except (json.JSONDecodeError, StrictJSONError) as exc:
        raise ThresholdsError(f"{path}: not valid JSON: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema") != schema:
        raise ThresholdsError(f"{path}: schema must be {schema!r}")
    data["_sha256"] = sha
    return data


def pending_checks(data: dict) -> list[str]:
    """Names of checks, or of constants inside a check, marked pending_review."""
    pending = []
    for name, check in (data.get("checks") or {}).items():
        if not isinstance(check, dict):
            continue
        if check.get("pending_review") is True:
            pending.append(name)
        constants = check.get("constants")
        for cname, const in (constants.items() if isinstance(constants, dict) else ()):
            if isinstance(const, dict) and const.get("pending_review") is True:
                pending.append(f"{name}.constants.{cname}")
    return pending


def split_path(path: str | Sequence[str]) -> tuple[str, ...]:
    """A dotted path ("checks.W2-PEN.threshold.depth_max_m") or a sequence of keys, as a tuple of keys.

    A key that itself contains '.' (for example "r_0.3985_pick_max_m") cannot be written in the dotted form;
    pass the keys as a sequence for those."""
    parts = tuple(path.split(".")) if isinstance(path, str) else tuple(path)
    if not parts or any(not isinstance(part, str) or not part for part in parts):
        raise ThresholdsError(f"threshold path {path!r} is empty or has an empty segment")
    return parts


def threshold(data: Mapping, path: str | Sequence[str]):
    """The value at `path` in a loaded threshold file; ThresholdsError if any segment is missing.

    Example: `threshold(data, "checks.W2-PEN.threshold.depth_max_m")`. The value is returned as stored (a number,
    list or dict): callers must not mutate it."""
    parts = split_path(path)
    node = data
    for i, part in enumerate(parts):
        if not isinstance(node, Mapping) or part not in node:
            where = ".".join(parts[:i]) or "<root>"
            raise ThresholdsError(f"no threshold at {'.'.join(parts)!r}: {part!r} is missing under {where}")
        node = node[part]
    return node


def tunable_path(path: str | Sequence[str]) -> tuple[str, str, str]:
    """(check, key, dotted path) of a path of the form checks.<check>.threshold.<key>; ThresholdsError otherwise."""
    parts = split_path(path)
    if len(parts) != 4 or parts[0] != "checks" or parts[2] != "threshold":
        raise ThresholdsError(f"{'.'.join(parts)!r}: only checks.<check>.threshold.<key> can be varied")
    return parts[1], parts[3], ".".join(parts)


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _leaf_diffs(a: object, b: object, prefix: tuple = ()) -> list[tuple]:
    """Paths (tuples of keys, list indices as ints) where two JSON values differ. A type change is a difference
    (1, 1.0 and true are three different leaves); a key present on one side only is a difference at that key."""
    if isinstance(a, Mapping) and isinstance(b, Mapping):
        out: list[tuple] = []
        for key in sorted(set(a) | set(b)):
            if key not in a or key not in b:
                out.append(prefix + (key,))
            else:
                out += _leaf_diffs(a[key], b[key], prefix + (key,))
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [prefix]
        out = []
        for i, (x, y) in enumerate(zip(a, b)):
            out += _leaf_diffs(x, y, prefix + (i,))
        return out
    return [] if (type(a) is type(b) and a == b) else [prefix]


def check_derivation(base: Mapping, derived: Mapping) -> dict:
    """Verify that `derived` is `base` with exactly one threshold leaf replaced plus a `sensitivity_of` field.

    Both arguments come from `load_thresholds`/`_read` (they carry `_sha256`). Raises ThresholdsError when the
    sensitivity_of object is malformed or names another base, when anything other than the named leaf differs,
    when the leaf did not change or changed type, or when sensitivity_of.value is not the leaf's value.
    Returns the (validated) sensitivity_of object."""
    base_sha = base.get("_sha256")
    if not isinstance(base_sha, str) or not _SHA256_RE.fullmatch(base_sha):
        raise ThresholdsError("base thresholds carry no _sha256 (load them with load_thresholds)")
    if DERIVED_KEY in base:
        raise ThresholdsError("the base thresholds are themselves a sensitivity file")
    meta = derived.get(DERIVED_KEY)
    if not isinstance(meta, Mapping) or set(meta) != set(DERIVED_FIELDS):
        raise ThresholdsError(f"{DERIVED_KEY} must be an object with exactly the fields {list(DERIVED_FIELDS)}")
    if meta["base_sha256"] != base_sha:
        raise ThresholdsError(f"{DERIVED_KEY}.base_sha256 {meta['base_sha256']!r} is not the base file's {base_sha}")
    check, _, dotted = tunable_path(meta["key"] if isinstance(meta["key"], str) else ())
    if meta["check"] != check:
        raise ThresholdsError(f"{DERIVED_KEY}.check {meta['check']!r} does not match its key {dotted!r}")
    base_body = {k: v for k, v in base.items() if k != "_sha256"}
    derived_body = {k: v for k, v in derived.items() if k not in ("_sha256", DERIVED_KEY)}
    parts = tuple(dotted.split("."))
    diffs = _leaf_diffs(base_body, derived_body)
    if diffs != [parts]:
        shown = ", ".join(".".join(str(p) for p in d) for d in diffs) or "none"
        raise ThresholdsError(f"derived file must differ from its base in exactly {dotted!r}; it differs in: {shown}")
    old, new = threshold(base_body, parts), threshold(derived_body, parts)
    if not (_is_number(old) and _is_number(new)) or type(old) is not type(new) or not math.isfinite(new):
        raise ThresholdsError(f"{dotted}: the varied leaf must stay a finite number of the same type "
                              f"(base {old!r}, derived {new!r})")
    if type(meta["value"]) is not type(new) or meta["value"] != new:
        raise ThresholdsError(f"{DERIVED_KEY}.value {meta['value']!r} is not the derived leaf value {new!r}")
    return dict(meta)


def load_thresholds(path: Path | str, *, expected_sha256: str | None = None, strict: bool = False,
                    sensitivity: bool = False, base_path: Path | str | None = None,
                    expected_base_sha256: str | None = REGISTERED_THRESHOLDS_SHA256) -> dict:
    """Load a wp2_thresholds file; strict refuses any pending_review entry.

    A file with a `sensitivity_of` field (made by `eval_v4.sensitivity`) is refused unless `sensitivity=True`, and
    then `base_path` (the registered file) is required: the derived file is checked against it with
    `check_derivation`. In sensitivity mode a file without `sensitivity_of` is loaded exactly as in primary mode;
    with `base_path` it must be the base file itself (same sha256). The base file must have the sha256
    `expected_base_sha256` (default: the registered v2 file; None switches the pin off, for synthetic bases in tests)."""
    if base_path is not None and not sensitivity:
        raise ValueError("base_path only applies to sensitivity mode")
    data = _read(path, THRESHOLDS_SCHEMA, expected_sha256)
    if DERIVED_KEY in data:
        if not sensitivity:
            raise ThresholdsError(f"{path}: a sensitivity-derived file ({DERIVED_KEY}); primary runs use the "
                                  f"registered file, sensitivity runs must say so (sensitivity=True)")
        if base_path is None:
            raise ThresholdsError(f"{path}: a sensitivity-derived file needs base_path to verify that only one "
                                  f"leaf differs from the registered file")
        try:
            check_derivation(load_thresholds(base_path, expected_sha256=expected_base_sha256), data)
        except ThresholdsError as exc:
            raise ThresholdsError(f"{path}: {exc}") from exc
    elif sensitivity and base_path is not None:
        base_sha = load_thresholds(base_path, expected_sha256=expected_base_sha256)["_sha256"]
        if data["_sha256"] != base_sha:
            raise ThresholdsError(f"{path}: neither derived from the base thresholds nor the base file itself "
                                  f"(sha256 {data['_sha256']} vs base {base_sha})")
    if strict:
        pending = pending_checks(data)
        if pending:
            raise ThresholdsError(f"{path}: pending_review entries in strict mode: {', '.join(pending)}")
    return data


def load_safety_params(path: Path | str, *, expected_sha256: str | None = None) -> dict:
    """Load a safety_params file (no extension semantics yet)."""
    return _read(path, SAFETY_SCHEMA, expected_sha256)
