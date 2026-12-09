"""Deterministic motif expansion (03 §5.1, §7.3): the Python reference the C# builder mirrors.

A motif call never carries member coordinates; members are computed here from the call, the anchor
room's polygon and the catalogue's asset boxes.  Member ids are ``<motif_id>/<k>`` and members are
read-only; a blame-map hint that lands on one is redirected to ``/motifs/<motif_id>/params``.  The
v2.0 motifs use no randomness, so the episode seed does not change an expansion.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.geometry import edge_length, heading, inward_normal, right_of
from scenelab.contracts.v2.scene import (
    AgainstWallMotif,
    RoomShellSpec,
    RowMotif,
    SceneSpec,
    TileGridMotif,
)


class MotifError(ValueError):
    """A motif call that cannot be expanded (out-of-range edge, members overrun the wall)."""


@dataclass(frozen=True)
class Member:
    id: str
    motif_id: str
    asset_id: str
    x: float
    y: float
    z: float
    yaw_deg: float


def member_id(motif_id: str, k: int) -> str:
    return f"{motif_id}/{k}"


def expand_motif(
    motif_id: str,
    call: RowMotif | AgainstWallMotif | TileGridMotif,
    spec: SceneSpec,
    catalogue: Catalogue,
) -> list[Member]:
    if isinstance(call, RowMotif):
        p = call.params
        dx, dz = heading(p.direction_yaw_deg)
        return [
            Member(
                member_id(motif_id, k),
                motif_id,
                p.asset_id,
                p.start.x + k * p.spacing_m * dx,
                p.start.y,
                p.start.z + k * p.spacing_m * dz,
                p.member_yaw_deg,
            )
            for k in range(p.count)
        ]
    if isinstance(call, TileGridMotif):
        tp = call.params
        ax, az = right_of(tp.yaw_deg)
        fx, fz = heading(tp.yaw_deg)
        out = []
        for r in range(tp.rows):
            for c in range(tp.cols):
                u, v = c * tp.spacing_x_m, r * tp.spacing_z_m
                out.append(
                    Member(
                        member_id(motif_id, r * tp.cols + c),
                        motif_id,
                        tp.asset_id,
                        tp.origin.x + u * ax + v * fx,
                        tp.origin.y,
                        tp.origin.z + u * az + v * fz,
                        tp.yaw_deg,
                    )
                )
        return out
    # AgainstWall: along an edge of the anchor room, backs to the wall, facing into the room.
    wp = call.params
    shell = spec.shell
    if not isinstance(shell, RoomShellSpec) or call.anchor_ref not in shell.rooms:
        raise MotifError("AgainstWall needs a room of the shell as its anchor")
    poly = [(v.x, v.z) for v in shell.rooms[call.anchor_ref].polygon]
    if wp.edge >= len(poly):
        raise MotifError(f"edge {wp.edge} is out of range for room {call.anchor_ref!r}")
    a = poly[wp.edge]
    length = edge_length(poly, wp.edge)
    b = poly[(wp.edge + 1) % len(poly)]
    ux, uz = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    nx, nz = inward_normal(poly, wp.edge)
    yaw = math.degrees(math.atan2(nx, nz))  # forward (+z local) points into the room
    out = []
    s = wp.start_offset_m
    for k, asset_id in enumerate(wp.asset_ids):
        asset = catalogue.assets.get(asset_id)
        if asset is None:
            raise MotifError(f"asset {asset_id!r} is not admitted")
        width, depth = asset.size_m.x, asset.size_m.z
        centre = s + width / 2
        if s + width > length + 1e-9:
            raise MotifError(f"AgainstWall members overrun edge {wp.edge} ({length:.2f} m)")
        inset = wp.wall_clearance_m + depth / 2
        out.append(
            Member(
                member_id(motif_id, k),
                motif_id,
                asset_id,
                a[0] + centre * ux + inset * nx,
                0.0,
                a[1] + centre * uz + inset * nz,
                yaw,
            )
        )
        s += width + wp.gap_m
    return out


def expand_all(spec: SceneSpec, catalogue: Catalogue) -> list[Member]:
    out: list[Member] = []
    for motif_id in sorted(spec.motifs):
        out.extend(expand_motif(motif_id, spec.motifs[motif_id], spec, catalogue))
    return out
