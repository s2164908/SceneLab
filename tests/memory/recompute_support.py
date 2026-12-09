from __future__ import annotations

from typing import Any


def recorded(item: Any) -> tuple[Any, Any]:
    """The test CLI's independent-verifier stand-in, returning already recomputed verdicts."""
    return item.gates_before, item.gates_after
