"""The campaign's design sizes and the cells that carry DVC-heldout at each (06 §2.3; S3-B20).

06 §2.3's size table gives each size a number of DVC-heldout cells, and its note says which: "'DVC-heldout
cells: 3' means MA, MA-static and S*-struct; at S-mid, S* is the cell left out".  DVC-heldout is the
secondary outcome of "the selected candidate of each Track G cell" of Study 1 (06 §4.2), so a Track R cell
never carries it and neither does a Study 2 organisation (``Q2-*``; the manager's reading of 23 Oct, since
06 defines it for Study 1's Track G cells only).  The size itself is the operator's (OD-14, signed with
Prereg-1), so every analysis names it; nothing defaults to one.
"""

from __future__ import annotations

from typing import Final, Literal

DesignSize = Literal["S-plus", "S-full", "S-mid", "S-lean", "S-min", "S-min/FB5"]
DESIGN_SIZES: Final[tuple[str, ...]] = ("S-plus", "S-full", "S-mid", "S-lean", "S-min", "S-min/FB5")

_FOUR: Final = frozenset({"MA", "MA-static", "S*-struct", "S*"})
# S* is left out at S-mid and absent from Track G at S-lean and S-min.
_THREE: Final = frozenset({"MA", "MA-static", "S*-struct"})
HELDOUT_CELLS: Final[dict[str, frozenset[str]]] = {
    "S-plus": _FOUR,
    "S-full": _FOUR,
    "S-mid": _THREE,
    "S-lean": _THREE,
    "S-min": _THREE,
    "S-min/FB5": _THREE,
}


def heldout_cells(size: str) -> frozenset[str]:
    """The Track G cells whose selected candidates are replayed on the held-out seeds at ``size``."""
    if size not in HELDOUT_CELLS:
        raise ValueError(f"unknown design size {size!r}; one of {list(DESIGN_SIZES)}")
    return HELDOUT_CELLS[size]


def carries_heldout(size: str, cell: str, track: str) -> bool:
    """Whether a run of ``cell`` on ``track`` carries DVC-heldout at ``size`` (Track G cells only)."""
    return track == "G" and cell in heldout_cells(size)
