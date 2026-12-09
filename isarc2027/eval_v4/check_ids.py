"""The registered check ids (`eval_v4_check_ids_v2.json`, fbe02961...; package copy under registration/, byte-identical,
sha256 checked on load). Every `failed_checks[].check_id` eval_v4 writes must be one of its ids exactly, optionally with
the arm suffix `@hazard` / `@control` the file's `arm_qualifier` allows (global constraint 3; DESIGN 2.2).

The runner records the file's sha256 in `inputs_sha256["check_ids"]` and lists any unregistered id it meets in its run
manifest (`unregistered_check_ids`); nothing here changes a verdict.
"""

import hashlib
from collections.abc import Iterable, Mapping
from pathlib import Path

from eval_v4.jsonio import loads_strict
from eval_v4.sheets import DataFileError

PACKAGE_DIR = Path(__file__).resolve().parent
CHECK_IDS_PATH = PACKAGE_DIR / "registration" / "eval_v4_check_ids_v2.json"
CHECK_IDS_FILE = "eval_v4_check_ids_v2.json"
CHECK_IDS_SHA256 = "fbe02961ba375088fb7251b735167ec8df3d11b0cf68635e7729570a49c10c03"
CHECK_IDS_SCHEMA = "eval_v4/check_ids/v1"
ARM_SUFFIXES = ("@hazard", "@control")  # arm_qualifier of the file


def load_check_ids(path: Path | str | None = None, *, expected_sha256: str | None = CHECK_IDS_SHA256) -> dict:
    """The check-ids file with `_sha256`; DataFileError when its sha256 or schema is not the registered one."""
    path = Path(CHECK_IDS_PATH if path is None else path)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise DataFileError(f"{path}: cannot read: {exc}") from exc
    sha = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and sha != expected_sha256:
        raise DataFileError(f"{path}: sha256 {sha} is not the registered {expected_sha256}")
    data = loads_strict(raw)
    if not isinstance(data, dict) or data.get("schema") != CHECK_IDS_SCHEMA or not isinstance(data.get("layers"), Mapping):
        raise DataFileError(f"{path}: schema must be {CHECK_IDS_SCHEMA!r} with a layers object")
    data["_sha256"] = sha
    return data


def registered_ids(data: Mapping) -> dict[str, frozenset[str]]:
    """layer -> the ids registered for it (scene, execution, safety)."""
    return {layer: frozenset(ids) for layer, ids in data["layers"].items()}


def base_id(check_id: str) -> str:
    """The id without its arm suffix (`S4@control` -> `S4`)."""
    for suffix in ARM_SUFFIXES:
        if check_id.endswith(suffix):
            return check_id[: -len(suffix)]
    return check_id


def unregistered(failed_checks: Iterable[Mapping], data: Mapping) -> list[str]:
    """The `check_id`s of `failed_checks` that are not registered for their layer (sorted, unique)."""
    ids = registered_ids(data)
    bad = set()
    for item in failed_checks:
        cid, layer = item.get("check_id"), item.get("layer")
        if not isinstance(cid, str) or base_id(cid) not in ids.get(layer, ()):
            bad.add(f"{layer}:{cid}")
    return sorted(bad)
