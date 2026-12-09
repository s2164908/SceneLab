"""Strict JSON reading for frozen inputs: a duplicate key or NaN/Infinity is an error, not a guess."""

import json


class StrictJSONError(ValueError):
    pass


def _no_duplicates(pairs: list[tuple[str, object]]) -> dict:
    out = {}
    for key, value in pairs:
        if key in out:
            raise StrictJSONError(f"duplicate key {key!r}")
        out[key] = value
    return out


def _no_constant(name: str) -> None:
    raise StrictJSONError(f"non-finite number {name} is not allowed")


def loads_strict(raw: str | bytes) -> object:
    return json.loads(raw, object_pairs_hook=_no_duplicates, parse_constant=_no_constant)
