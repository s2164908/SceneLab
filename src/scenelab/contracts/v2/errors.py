"""Typed rejection codes of the v2 patch protocol (03 §7.3), returned without a Unity job."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import Field

from scenelab.contracts.common import ContractModel
from scenelab.contracts.errors import FieldError, SceneLabError


class V2ErrorCode(StrEnum):
    ACCESS_DENIED = "ACCESS_DENIED"  # pointer not in the role's write map, or immutable
    SPEC_INVALID = "SPEC_INVALID"  # schema or bounds (the FM4 spec-invalid rate)
    UNKNOWN_ASSET = "UNKNOWN_ASSET"  # not in the admitted catalogue
    ID_COLLISION = "ID_COLLISION"  # a new id already names an entity
    DANGLING_REFERENCE = "DANGLING_REFERENCE"  # a reference names no entity
    PROTECTED_ID = "PROTECTED_ID"  # removal or a locked-field change of a protected id
    REPEAT = "REPEAT"  # the child equals an earlier candidate of the run (canonical hash)
    PRECHECK_FAIL = "PRECHECK_FAIL"  # the shared t = 0 pre-check


# Validation steps in the order of 03 §7.6 (``1b`` is the Study 2 zone-scoped access check).
ValidationStep = Literal["1", "1b", "2", "3", "4", "5", "6", "7", "8"]


class PatchRejection(ContractModel):
    """What a proposer receives when its patch (or root) is refused."""

    code: V2ErrorCode
    step: ValidationStep
    message: Annotated[str, Field(min_length=1, max_length=2000)]
    field_errors: Annotated[list[FieldError], Field(max_length=64)]


class PatchRejectedError(SceneLabError):
    def __init__(
        self,
        code: V2ErrorCode,
        step: ValidationStep,
        field_errors: list[FieldError],
        message: str | None = None,
    ) -> None:
        first = field_errors[0] if field_errors else None
        if message is None:
            message = f"{code}: " + (
                f"{first.field}: {first.message}" if first is not None else "rejected"
            )
            if len(field_errors) > 1:
                message += f" (+{len(field_errors) - 1} more)"
        super().__init__(
            message,
            code=code.value,
            retryable=False,
            field=first.field if first else None,
            observed=first.observed if first else None,
            limit=first.limit if first else None,
        )
        self.v2_code = code
        self.step: ValidationStep = step
        self.field_errors = field_errors

    def to_rejection(self) -> PatchRejection:
        return PatchRejection(
            code=self.v2_code,
            step=self.step,
            message=self.message[:2000],
            field_errors=self.field_errors[:64],
        )


def field_error(
    pointer: str, code: str, message: str, *, observed: Any = None, limit: Any = None
) -> FieldError:
    """A :class:`FieldError` for a JSON pointer (``/objects/cart_01/nav`` -> ``objects.cart_01.nav``)."""
    field = pointer.lstrip("/").replace("/", ".") or "$"
    return FieldError(
        field=field, pointer=pointer, code=code, message=message, observed=observed, limit=limit
    )
