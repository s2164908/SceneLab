"""Typed Stage 3.1 contract errors."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from scenelab.contracts.errors import (
    FieldError,
    SpecInvalidError,
    field_errors_from_validation_error,
)


class V3ErrorCode(StrEnum):
    UNSUPPORTED_CAPABILITY = "UNSUPPORTED_CAPABILITY"
    INVALID_SAFETY_ENVELOPE = "INVALID_SAFETY_ENVELOPE"
    ZERO_CONTACT_COLLIDER = "ZERO_CONTACT_COLLIDER"
    MOTION_AUTHORITY_CONFLICT = "MOTION_AUTHORITY_CONFLICT"
    UNKNOWN_TASK_TRUTH = "UNKNOWN_TASK_TRUTH"


class CapabilityRejection(SpecInvalidError):
    """A typed rejection naming the unsupported kind, value, JSON pointer and supported set."""

    code = V3ErrorCode.UNSUPPORTED_CAPABILITY  # type: ignore[assignment]

    def __init__(
        self,
        kind: str,
        value: Any,
        pointer: str,
        supported: tuple[str, ...] | list[str] | set[str] | frozenset[str],
    ) -> None:
        self.kind = kind
        self.value = value
        self.pointer = pointer
        self.supported = tuple(sorted(str(item) for item in supported))
        message = (
            f"UNSUPPORTED_CAPABILITY{{{kind}={value!r}, pointer={pointer!r}, "
            f"supported={list(self.supported)!r}}}"
        )
        super().__init__(
            [FieldError(field=pointer, pointer=pointer, code=str(self.code), message=message)],
            what="Stage 3.1 capability",
        )

    def to_jsonable(self) -> dict[str, Any]:
        return {
            "code": str(self.code),
            "kind": self.kind,
            "value": self.value,
            "pointer": self.pointer,
            "supported": list(self.supported),
            "message": self.message,
        }


def spec_error(exc: Exception, *, what: str = "Stage 3.1 document") -> SpecInvalidError:
    from pydantic import ValidationError

    if isinstance(exc, ValidationError):
        return SpecInvalidError(field_errors_from_validation_error(exc), what=what)
    field = FieldError(field="$", pointer="", code="invalid", message=str(exc)[:2000])
    return SpecInvalidError([field], what=what)


__all__ = ["CapabilityRejection", "V3ErrorCode", "spec_error"]
