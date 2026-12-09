"""Building blocks shared by every SceneLab v1 contract.

Conventions (plan §2): Pydantic ``extra="forbid"``, a ``schema_version="1.0"`` discriminator on
top-level contracts, finite floats only, UUID-string identifiers, ISO-8601 UTC timestamps and
distances in metres.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Annotated, Any, Final, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

SCHEMA_VERSION: Final = "1.0"
SchemaVersion = Literal["1.0"]

# --- scalar aliases -------------------------------------------------------------------------
# ``strict=True`` stops "1.5", true or 1 (for a bool) from being silently coerced; ints are still
# accepted for floats.  ``allow_inf_nan=False`` is the finite-number rule from the plan.
FiniteFloat = Annotated[float, Field(strict=True, allow_inf_nan=False)]
StrictInt = Annotated[int, Field(strict=True)]
StrictBool = Annotated[bool, Field(strict=True)]
StrictStr = Annotated[str, Field(strict=True)]

Sha256Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
SceneId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{1,64}$")]
ShortId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:\-]{0,127}$")]
# A relative upload/logical file name: no "..", no absolute path, no empty segments.
SafeRelativePath = Annotated[
    str,
    StringConstraints(
        pattern=r"^[A-Za-z0-9_][A-Za-z0-9_.\-]*(/[A-Za-z0-9_][A-Za-z0-9_.\-]*){0,7}$",
        max_length=200,
    ),
]


def _require_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware (ISO 8601 UTC)")
    return value.astimezone(UTC)


UtcDatetime = Annotated[datetime, AfterValidator(_require_utc)]

# Generation / episode seeds: non-negative so Python's ``random.Random`` does not alias +n and -n
# and so Unity can hold them in an int.
Seed = Annotated[int, Field(strict=True, ge=0, le=2**31 - 1)]


# --- canonical JSON and hashing -------------------------------------------------------------
def canonical_json_bytes(value: Any) -> bytes:
    """Deterministic UTF-8 JSON: sorted keys, no whitespace, no NaN/Infinity."""
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def sha256_hex(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def hash_json(value: Any) -> str:
    """SHA-256 of the canonical JSON form of a model or JSON-compatible value."""
    return sha256_hex(canonical_json_bytes(value))


def _reject_constant(name: str) -> Any:
    raise ValueError(f"non-finite JSON constant {name!r} is not allowed")


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, val in pairs:
        if key in out:
            raise ValueError(f"duplicate JSON object key {key!r}")
        out[key] = val
    return out


def loads_strict(text: str | bytes) -> Any:
    """``json.loads`` that rejects NaN/Infinity and duplicate object keys."""
    return json.loads(text, parse_constant=_reject_constant, object_pairs_hook=_no_duplicate_keys)


def _no_conflicting_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Model replies: an identical repeated key is formatting noise; a conflicting one is refused."""
    out: dict[str, Any] = {}
    for key, val in pairs:
        if key in out:
            if out[key] != val:
                raise ValueError(f"conflicting duplicate JSON object key {key!r}")
            continue
        out[key] = val
    return out


def loads_model_output(text: str | bytes) -> Any:
    """Parse a model reply; identical duplicate keys are tolerated, ambiguous ones are not."""
    return json.loads(
        text, parse_constant=_reject_constant, object_pairs_hook=_no_conflicting_duplicate_keys
    )


class ContractModel(BaseModel):
    """Base class: unknown fields are forbidden and instances are immutable snapshots."""

    model_config = ConfigDict(extra="forbid", frozen=True, validate_default=True)

    def canonical_json(self) -> bytes:
        return canonical_json_bytes(self)

    def sha256(self) -> str:
        return sha256_hex(self.canonical_json())

    def to_jsonable(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

    @classmethod
    def from_json(cls, data: str | bytes) -> Self:
        return cls.model_validate(loads_strict(data))


_INDEX = re.compile(r"^\d+$")


def loc_to_field(loc: tuple[Any, ...]) -> str:
    """('pipe','centreline',128,'x') -> ``pipe.centreline[128].x``."""
    out = ""
    for part in loc:
        if isinstance(part, int) or (isinstance(part, str) and _INDEX.match(part)):
            out += f"[{part}]"
        else:
            out += ("." if out else "") + str(part)
    return out or "$"


def loc_to_pointer(loc: tuple[Any, ...]) -> str:
    """('pipe','centreline',128,'x') -> ``/pipe/centreline/128/x`` (RFC 6901 escaping)."""
    return "".join("/" + str(p).replace("~", "~0").replace("/", "~1") for p in loc) or ""


def utc_now() -> datetime:
    return datetime.now(UTC)
