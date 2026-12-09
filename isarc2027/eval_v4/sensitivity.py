"""Derived threshold files for the WP2 sensitivity analysis (registration WP2-sensitivity-v1, sections 3 and 4).

Section 3 fixes the settings: 7 parameters of 5 checks, 25 settings, 18 of them not the registered value.
Section 4.3: the registered level is run with the registered base file itself (no generated copy); only the 18
other levels are generated, by `derive_thresholds`, from it. The base file is `wp2_thresholds_v2.json` (WP2-checks-v2;
WP2-DEVIATIONS D2 moves the sensitivity base from v1's `wp2_thresholds.json` to v2; the seven swept leaves have the same
values and types in both, and WP2-sensitivity-v1 itself is unchanged). A generated file is
the registered file with exactly one leaf replaced plus a top-level `sensitivity_of` object
`{base_sha256, check, key, value}` (`key` is the full dotted path, so the leaf can be found again); the tool
checks, on the bytes it is about to write, that nothing else differs (`thresholds.check_derivation`).

File name: `<check>.<key>=<value>.json`, `key` being the last segment of the path, for example
`W2-PEN.depth_max_m=0.01.json`. The value text is the shortest decimal that reads back as the same float
(Python `repr`), written in positional notation (never an exponent) and never with trailing zeros beyond the
one that keeps a float a float: 0.0001 -> `0.0001`, 0.10 -> `0.1`, 2 (a float leaf) -> `2.0`. Distinct floats
give distinct text, and the same float always gives the same text, so the name is stable and unambiguous.

The derived value takes the type of the registered leaf: a float leaf stays a float (the table's `2`, `5`,
`10` degrees are written `2.0`, `5.0`, `10.0` in the file), so the file differs from the registered one only
in the number.
"""

import copy
import hashlib
import json
import math
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from eval_v4.jsonio import StrictJSONError, loads_strict
from eval_v4.thresholds import (DERIVED_KEY, REGISTERED_THRESHOLDS_SHA256, ThresholdsError, check_derivation,
                                load_thresholds, threshold, tunable_path)

REGISTRATION_FILE = "v4/registration/WP2-sensitivity-v1.md"
REGISTRATION_SHA256 = "f304d1b20f1f9b8d88fb90ffb2015f8140ec09b11071e123e80d82d818b88921"
# The registered base file, wp2_thresholds_v2.json (WP2-DEVIATIONS D2; WP2-sensitivity-v1 section 0 lists v1's
# wp2_thresholds.json, sha256 667344bd..., which v2 replaces as the base): thresholds.REGISTERED_THRESHOLDS_SHA256.
MANIFEST_SCHEMA = "eval_v4/sensitivity_thresholds/v1"
MANIFEST_NAME = "manifest.json"
_NAME_PART = re.compile(r"[A-Za-z0-9_-]+")


@dataclass(frozen=True)
class Setting:
    """One parameter of section 3: every level to run, and which of them is the registered value."""
    check: str
    key_path: str
    unit: str
    levels: tuple
    registered: float


# Section 3, transcribed verbatim (the starred level of each row is `registered`).
SETTINGS = (
    Setting("W2-PEN", "checks.W2-PEN.threshold.depth_max_m", "m", (0.01, 0.02, 0.03, 0.05), 0.02),
    Setting("W2-FLOAT", "checks.W2-FLOAT.threshold.gap_max_m", "m", (0.01, 0.02, 0.03, 0.05), 0.02),
    Setting("W2-REST", "checks.W2-REST.threshold.displacement_max_m", "m", (0.01, 0.02, 0.05), 0.02),
    Setting("W2-REST", "checks.W2-REST.threshold.final_speed_max_m_s", "m/s", (0.02, 0.05, 0.10), 0.05),
    Setting("W2-REST", "checks.W2-REST.threshold.rotation_max_deg", "deg", (2, 5, 10), 5),
    Setting("W2-WATER", "checks.W2-WATER.threshold.below_ground_top_m", "m", (0.02, 0.05, 0.10, 0.20), 0.05),
    Setting("W2-MINIMAL", "checks.W2-MINIMAL.threshold.position_tol_m", "m", (0.0001, 0.001, 0.01, 0.05), 0.001),
)
TOTAL_SETTINGS = 25
NON_REGISTERED_SETTINGS = 18


def non_registered() -> list[tuple[Setting, float]]:
    """The 18 (setting, value) pairs of section 3 that are not the registered value, in table order."""
    return [(s, v) for s in SETTINGS for v in s.levels if v != s.registered]


def format_value(value: float) -> str:
    """The value text used in file names and nowhere else: shortest round-trip decimal, positional, see the module."""
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{value!r} is not a finite number")
    text = repr(number)
    if "e" in text or "E" in text:
        text = format(Decimal(text), "f")
        if "." not in text:
            text += ".0"
    if float(text) != number:
        raise AssertionError(f"value text {text!r} does not read back as {number!r}")
    return text


def derived_file_name(key_path: str, value: float) -> str:
    """`<check>.<key>=<value>.json` for a path checks.<check>.threshold.<key>."""
    check, key, _ = tunable_path(key_path)
    for part in (check, key):
        if not _NAME_PART.fullmatch(part):
            raise ThresholdsError(f"{part!r} cannot be used in a file name")
    return f"{check}.{key}={format_value(value)}.json"


def _coerce(old: object, value: object, key_path: str) -> int | float:
    """`value` in the type of the registered leaf `old`; refuses bool, NaN/inf, and a non-integer for an int leaf."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ThresholdsError(f"{key_path}: {value!r} is not a finite number")
    if isinstance(old, bool) or not isinstance(old, (int, float)):
        raise ThresholdsError(f"{key_path}: the registered leaf {old!r} is not a number")
    if isinstance(old, int):
        if value != int(value):
            raise ThresholdsError(f"{key_path}: {value!r} is not an integer like the registered {old!r}")
        return int(value)
    return float(value)


def _serialise(data: dict) -> bytes:
    """The byte layout of wp2_thresholds_v2.json itself (indent 2, UTF-8, trailing newline), so that a text diff
    against the registered file shows only the changed number and the sensitivity_of lines."""
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def derive_thresholds(base_path: Path | str, key_path: str, value: float, out_dir: Path | str, *,
                      expected_base_sha256: str | None = None) -> tuple[Path, str]:
    """Write `<check>.<key>=<value>.json` under `out_dir`: the base file with `key_path` set to `value`.

    `key_path` is checks.<check>.threshold.<key>. Adds `sensitivity_of = {base_sha256, check, key, value}` right
    after `schema`, verifies on the bytes to be written that only that leaf differs from the base, and refuses to
    overwrite an existing file. The value must differ from the base's (the registered level uses the registered
    file). Returns (path, sha256 of the written file)."""
    base = load_thresholds(base_path, expected_sha256=expected_base_sha256)
    check, _, dotted = tunable_path(key_path)
    parts = tuple(dotted.split("."))
    old = threshold(base, parts)
    new = _coerce(old, value, dotted)
    if type(new) is type(old) and new == old:
        raise ThresholdsError(f"{dotted}: {new!r} is the registered value; the registered level is run with the "
                              f"registered file, not a generated copy")
    body = copy.deepcopy({k: v for k, v in base.items() if k != "_sha256"})  # base stays what was loaded
    node = body
    for part in parts[:-1]:
        node = node[part]
    node[parts[-1]] = new
    meta = {"base_sha256": base["_sha256"], "check": check, "key": dotted, "value": new}
    derived: dict = {}
    for k, v in body.items():
        derived[k] = v
        if k == "schema":
            derived[DERIVED_KEY] = meta
    if DERIVED_KEY not in derived:
        derived = {DERIVED_KEY: meta, **body}
    raw = _serialise(derived)
    try:  # verify what will be on disk, not what is in memory
        parsed = loads_strict(raw)
        parsed["_sha256"] = hashlib.sha256(raw).hexdigest()
        check_derivation(base, parsed)
    except (StrictJSONError, ThresholdsError) as exc:
        raise ThresholdsError(f"{dotted}={new!r}: derived file failed its own check: {exc}") from exc
    path = Path(out_dir) / derived_file_name(dotted, new)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:  # never overwrite
        handle.write(raw)
    return path, hashlib.sha256(raw).hexdigest()


def generate_sensitivity_set(base_path: Path | str, out_dir: Path | str, *,
                             expected_base_sha256: str | None = REGISTERED_THRESHOLDS_SHA256) -> dict:
    """Write the 18 non-registered settings of WP2-sensitivity-v1 section 3 and a `manifest.json` beside them.

    The base must be the registered file (`expected_base_sha256`, default the registered one; None skips that
    check) and must hold, at every swept parameter, the registered value of the table. Nothing is written when
    anything is wrong or any target file already exists. Returns the manifest (also written)."""
    base = load_thresholds(base_path, expected_sha256=expected_base_sha256)
    for setting in SETTINGS:
        actual = threshold(base, setting.key_path)
        if isinstance(actual, bool) or not isinstance(actual, (int, float)) or actual != setting.registered:
            raise ThresholdsError(f"{setting.key_path}: the base holds {actual!r}, the registered level of "
                                  f"{REGISTRATION_FILE} is {setting.registered!r}")
    plan = []
    for setting, value in non_registered():
        coerced = _coerce(threshold(base, setting.key_path), value, setting.key_path)
        plan.append((setting, coerced, derived_file_name(setting.key_path, coerced)))
    if len(plan) != NON_REGISTERED_SETTINGS or len({name for _, _, name in plan}) != len(plan):
        raise AssertionError("the settings table does not give 18 distinct files")
    out = Path(out_dir)
    existing = [name for name in [n for _, _, n in plan] + [MANIFEST_NAME] if (out / name).exists()]
    if existing:
        raise FileExistsError(f"refusing to overwrite: {', '.join(existing)} already in {out}")
    files = []
    for setting, value, name in plan:
        path, sha = derive_thresholds(base_path, setting.key_path, value, out,
                                      expected_base_sha256=expected_base_sha256)
        assert path.name == name
        files.append({
            "file": name, "check": setting.check, "key_path": setting.key_path,
            "key": setting.key_path.rsplit(".", 1)[1], "value": value, "unit": setting.unit, "sha256": sha,
            "base_sha256": base["_sha256"], "registration_sha256": REGISTRATION_SHA256,
        })
    manifest = {
        "schema": MANIFEST_SCHEMA,
        "registration": {"file": REGISTRATION_FILE, "sha256": REGISTRATION_SHA256},
        "base": {"file": str(base_path), "sha256": base["_sha256"],
                 "registered_sha256": REGISTERED_THRESHOLDS_SHA256,
                 "is_registered": base["_sha256"] == REGISTERED_THRESHOLDS_SHA256},
        "registered_levels_not_generated": [
            {"check": s.check, "key_path": s.key_path, "value": s.registered, "file": "the registered base file"}
            for s in SETTINGS],
        "count": len(files),
        "files": files,
    }
    with (out / MANIFEST_NAME).open("x", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    return manifest
