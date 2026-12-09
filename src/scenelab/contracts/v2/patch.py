"""``ScenePatch`` v2 (03 §7.3): typed operations on the id-keyed SceneSpec, and how they apply.

Generic ``replace``/``add``/``remove`` work on allowlisted pointers (see
:mod:`scenelab.contracts.v2.writemap`); objects are added, removed and moved only through the typed
``add_object``/``remove_object``/``move_object`` operations, and motifs are added through
``apply_motif``.  Application is pure: it works on a copy of the parent's JSON form and never
touches the parent.  Reference, protected-id and pre-check rules are judged on the *result*
(:mod:`scenelab.contracts.v2.validate`), so a patch that removes an object and re-points its
referrers in the same patch is accepted, as 03 §7.3 requires.
"""

from __future__ import annotations

import copy
import math
from enum import StrEnum
from typing import Annotated, Any, Final, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, field_validator, model_validator

from scenelab.contracts.common import ContractModel, canonical_json_bytes
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.common import EntityId, SchemaVersionV2
from scenelab.contracts.v2.errors import PatchRejectedError, V2ErrorCode, field_error
from scenelab.contracts.v2.scene import (
    MotifCall,
    MotionSpec,
    NavSpec,
    ObjectTransform,
    PhysicsSpec,
    RenderSpec,
    SupportSpec,
)


class EventKind(StrEnum):
    """Invalidation events (03 §8.3).  The DiffEngine (S3-B09) computes the true events of a
    patch; a mismatch with ``declared_events`` is logged as a conformance failure, never denied."""

    PLACEMENT_CHANGED = "PLACEMENT_CHANGED"
    SHADOW_FLAGS_CHANGED = "SHADOW_FLAGS_CHANGED"
    MATERIAL_CHANGED = "MATERIAL_CHANGED"
    NAV_ROLE_CHANGED = "NAV_ROLE_CHANGED"
    PHYSICS_CHANGED = "PHYSICS_CHANGED"
    ROBOT_PARAMS_CHANGED = "ROBOT_PARAMS_CHANGED"
    MOTION_CHANGED = "MOTION_CHANGED"
    LIGHT_CHANGED = "LIGHT_CHANGED"
    ASSET_CHANGED = "ASSET_CHANGED"
    CAMERA_CHANGED = "CAMERA_CHANGED"


MAX_OPS: Final = 64
MAX_VALUE_BYTES: Final = 32 * 1024

Pointer = Annotated[str, StringConstraints(min_length=1, max_length=256, pattern=r"^/")]


def _finite_json(value: Any, depth: int = 0) -> None:
    if depth > 8:
        raise ValueError("patch value is nested too deeply")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("patch value contains a non-finite number")
    if isinstance(value, list):
        for item in value:
            _finite_json(item, depth + 1)
    elif isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError("patch value object keys must be strings")
            _finite_json(item, depth + 1)
    elif value is not None and not isinstance(value, bool | int | float | str):
        raise ValueError(f"patch value has unsupported type {type(value).__name__}")


class _ValueOp(ContractModel):
    path: Pointer
    value: Any

    @field_validator("value")
    @classmethod
    def _json_value(cls, v: Any) -> Any:
        _finite_json(v)
        if len(canonical_json_bytes(v)) > MAX_VALUE_BYTES:
            raise ValueError("patch value is too large")
        return v


class ReplaceOp(_ValueOp):
    op: Literal["replace"]


class AddOp(_ValueOp):
    """Add a map entry (an id that is not taken) or insert a list element (index or ``-``)."""

    op: Literal["add"]


class RemoveOp(ContractModel):
    op: Literal["remove"]
    path: Pointer


class AddObjectOp(ContractModel):
    """Add an admitted asset; sections not given take the catalogue entry's defaults (motion
    defaults to ``none``)."""

    op: Literal["add_object"]
    id: EntityId
    asset_id: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,63}$")]
    zone_id: EntityId
    transform: ObjectTransform
    support: SupportSpec
    physics: PhysicsSpec | None = None
    render: RenderSpec | None = None
    nav: NavSpec | None = None
    motion: MotionSpec | None = None


class RemoveObjectOp(ContractModel):
    """Denied for protected ids, and while anything still references the id after the patch."""

    op: Literal["remove_object"]
    id: EntityId


class MoveObjectOp(ContractModel):
    """Change pose (and optionally support) only; references to the object are kept."""

    op: Literal["move_object"]
    id: EntityId
    transform: ObjectTransform
    support: SupportSpec | None = None


class ApplyMotifOp(ContractModel):
    op: Literal["apply_motif"]
    id: EntityId
    call: MotifCall


PatchOp = Annotated[
    ReplaceOp | AddOp | RemoveOp | AddObjectOp | RemoveObjectOp | MoveObjectOp | ApplyMotifOp,
    Field(discriminator="op"),
]


class ScenePatch(ContractModel):
    schema_version: SchemaVersionV2 = "2.0"
    parent_id: UUID
    declared_events: Annotated[list[EventKind], Field(max_length=len(EventKind))] = Field(
        default_factory=list
    )
    ops: Annotated[list[PatchOp], Field(min_length=1, max_length=MAX_OPS)]

    @model_validator(mode="after")
    def _unique_events(self) -> ScenePatch:
        if len(set(self.declared_events)) != len(self.declared_events):
            raise ValueError("declared_events must not repeat an event")
        return self


# --- pointer helpers ---------------------------------------------------------------------------
def split_pointer(pointer: str) -> list[str]:
    if pointer == "":
        return []
    return [t.replace("~1", "/").replace("~0", "~") for t in pointer.split("/")[1:]]


def join_pointer(tokens: list[str]) -> str:
    return "".join("/" + t.replace("~", "~0").replace("/", "~1") for t in tokens)


# Entity maps, as token paths into the spec's JSON form.  Their keys share one namespace.
ENTITY_MAPS: Final[tuple[tuple[str, ...], ...]] = (
    ("objects",),
    ("robots",),
    ("zones",),
    ("motifs",),
    ("lighting", "lights"),
    ("shell", "rooms"),
    ("shell", "openings"),
    ("shell", "features"),
)


def doc_entity_ids(doc: dict[str, Any]) -> dict[str, str]:
    """``{id: collection}`` over the entity maps of a raw spec document (first owner wins)."""
    out: dict[str, str] = {}
    for path in ENTITY_MAPS:
        node: Any = doc
        for token in path:
            node = node.get(token) if isinstance(node, dict) else None
        if isinstance(node, dict):
            for key in node:
                out.setdefault(key, "/".join(path))
    return out


def _reject(
    code: V2ErrorCode, pointer: str, message: str, err: str = "bad_op"
) -> PatchRejectedError:
    return PatchRejectedError(code, "2", [field_error(pointer, err, message)])


def _index(token: str, length: int, pointer: str, *, allow_end: bool) -> int:
    if token == "-" and allow_end:
        return length
    if not token.isdigit() or (len(token) > 1 and token.startswith("0")):
        raise _reject(V2ErrorCode.SPEC_INVALID, pointer, f"{token!r} is not a list index")
    idx = int(token)
    if idx > (length if allow_end else length - 1):
        raise _reject(V2ErrorCode.SPEC_INVALID, pointer, f"index {idx} is out of range")
    return idx


def _parent_node(doc: dict[str, Any], tokens: list[str], pointer: str) -> Any:
    node: Any = doc
    for token in tokens[:-1]:
        if isinstance(node, list):
            node = node[_index(token, len(node), pointer, allow_end=False)]
        elif isinstance(node, dict) and token in node:
            node = node[token]
        else:
            raise _reject(
                V2ErrorCode.SPEC_INVALID, pointer, f"path segment {token!r} does not exist"
            )
    return node


def _is_entity_map(tokens: list[str]) -> bool:
    return tuple(tokens[:-1]) in ENTITY_MAPS


def _apply_generic(doc: dict[str, Any], op: ReplaceOp | AddOp | RemoveOp) -> None:
    pointer = op.path
    tokens = split_pointer(pointer)
    node = _parent_node(doc, tokens, pointer)
    last = tokens[-1]
    if isinstance(node, list):
        if op.op == "add":
            node.insert(_index(last, len(node), pointer, allow_end=True), copy.deepcopy(op.value))
        elif op.op == "replace":
            node[_index(last, len(node), pointer, allow_end=False)] = copy.deepcopy(op.value)
        else:
            del node[_index(last, len(node), pointer, allow_end=False)]
        return
    if not isinstance(node, dict):
        raise _reject(V2ErrorCode.SPEC_INVALID, pointer, "parent is not a container")
    if op.op == "add":
        if last in node or (_is_entity_map(tokens) and last in doc_entity_ids(doc)):
            code = V2ErrorCode.ID_COLLISION if _is_entity_map(tokens) else V2ErrorCode.SPEC_INVALID
            raise _reject(code, pointer, f"{last!r} already exists", "id_collision")
        node[last] = copy.deepcopy(op.value)
    elif op.op == "replace":
        if last not in node:
            raise _reject(V2ErrorCode.SPEC_INVALID, pointer, f"cannot replace missing {last!r}")
        node[last] = copy.deepcopy(op.value)
    else:
        if last not in node:
            raise _reject(V2ErrorCode.SPEC_INVALID, pointer, f"cannot remove missing {last!r}")
        del node[last]


def _dump(model: ContractModel | None) -> Any:
    return None if model is None else model.model_dump(mode="json")


def apply_ops(parent_doc: dict[str, Any], ops: list[Any], catalogue: Catalogue) -> dict[str, Any]:
    """Apply ``ops`` in order to a deep copy of ``parent_doc`` (a spec's JSON form).

    Raises :class:`PatchRejectedError` (step 2) for a missing target, an id that is taken
    (``ID_COLLISION``) or an object asset the catalogue does not admit (``UNKNOWN_ASSET``, needed
    here because the asset's defaults fill the new object's sections).
    """
    doc = copy.deepcopy(parent_doc)
    objects = doc.setdefault("objects", {})
    for op in ops:
        if isinstance(op, ReplaceOp | AddOp | RemoveOp):
            _apply_generic(doc, op)
        elif isinstance(op, AddObjectOp):
            pointer = f"/objects/{op.id}"
            if op.id in doc_entity_ids(doc):
                raise _reject(
                    V2ErrorCode.ID_COLLISION, pointer, f"{op.id!r} is taken", "id_collision"
                )
            asset = catalogue.assets.get(op.asset_id)
            if asset is None:
                raise _reject(
                    V2ErrorCode.UNKNOWN_ASSET,
                    pointer + "/asset_id",
                    f"{op.asset_id!r} is not in the admitted catalogue",
                    "unknown_asset",
                )
            objects[op.id] = {
                "asset_id": op.asset_id,
                "zone_id": op.zone_id,
                "transform": _dump(op.transform),
                "support": _dump(op.support),
                "physics": _dump(op.physics) or _dump(asset.default_physics),
                "render": _dump(op.render) or _dump(asset.default_render),
                "nav": _dump(op.nav) or _dump(asset.default_nav),
                "motion": _dump(op.motion) or {"kind": "none", "keyframes": []},
            }
        elif isinstance(op, RemoveObjectOp):
            if op.id not in objects:
                raise _reject(V2ErrorCode.SPEC_INVALID, f"/objects/{op.id}", "no such object")
            del objects[op.id]
        elif isinstance(op, MoveObjectOp):
            if op.id not in objects:
                raise _reject(V2ErrorCode.SPEC_INVALID, f"/objects/{op.id}", "no such object")
            objects[op.id]["transform"] = _dump(op.transform)
            if op.support is not None:
                objects[op.id]["support"] = _dump(op.support)
        elif isinstance(op, ApplyMotifOp):
            pointer = f"/motifs/{op.id}"
            if op.id in doc_entity_ids(doc):
                raise _reject(
                    V2ErrorCode.ID_COLLISION, pointer, f"{op.id!r} is taken", "id_collision"
                )
            doc.setdefault("motifs", {})[op.id] = op.call.model_dump(mode="json")
        else:  # pragma: no cover - the discriminated union admits nothing else
            raise TypeError(f"unknown op {op!r}")
    return doc
