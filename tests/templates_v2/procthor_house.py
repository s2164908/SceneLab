"""A small synthetic house in ProcTHOR-10K's JSON layout (written for the tests; not ProcTHOR data)."""

from __future__ import annotations

from typing import Any


def _pt(x: float, z: float, y: float = 0.0) -> dict[str, float]:
    return {"x": x, "y": y, "z": z}


def _hole(along: float, up: float) -> dict[str, float]:
    """A hole corner in the wall's frame: x along the wall from its first vertex, y up."""
    return {"x": along, "y": up, "z": 0.0}


def _wall(wid: str, room: str, a: tuple[float, float], b: tuple[float, float]) -> dict[str, Any]:
    return {
        "id": wid,
        "roomId": room,
        "polygon": [_pt(*a), _pt(*b), _pt(b[0], b[1], 2.5), _pt(a[0], a[1], 2.5)],
    }


def house(offset: float = 1.0) -> dict[str, Any]:
    """Two rooms side by side (a 5 x 4 m living room, a 3 x 4 m kitchen) shifted by ``offset``, a
    doorway between them, a window, mapped, unmapped and child objects, a point and a sun light.

    The doorway and the window are 1.3 m wide, a width that is no family constant (they were 1.2 m until
    DEC-49 made 1.2 m the doorways' width, so the admission test's real constants refused them)."""
    o = offset

    def p(x: float, z: float) -> tuple[float, float]:
        return (x + o, z + o)

    return {
        "rooms": [
            {
                "id": "room|3",
                "roomType": "LivingRoom",
                "floorPolygon": [_pt(*p(0, 0)), _pt(*p(0, 4)), _pt(*p(5, 4)), _pt(*p(5, 0))],
            },
            {
                "id": "room|4",
                "roomType": "Kitchen",
                "floorPolygon": [_pt(*p(5, 0)), _pt(*p(5, 4)), _pt(*p(8, 4)), _pt(*p(8, 0))],
            },
        ],
        "walls": [
            _wall("wall|3|shared", "room|3", p(5, 0), p(5, 4)),
            _wall("wall|4|shared", "room|4", p(5, 4), p(5, 0)),
            _wall("wall|3|west", "room|3", p(0, 0), p(0, 4)),
        ],
        "doors": [
            {
                "id": "door|3|4",
                "room0": "room|3",
                "room1": "room|4",
                "wall0": "wall|3|shared",
                "wall1": "wall|4|shared",
                "holePolygon": [_hole(1.45, 0.0), _hole(2.75, 2.1)],
                "assetId": "Doorway_3",
            }
        ],
        "windows": [
            {
                "id": "window|3",
                "room0": "room|3",
                "room1": "room|3",
                "wall0": "wall|3|west",
                "holePolygon": [_hole(0.95, 0.9), _hole(2.25, 2.0)],
            }
        ],
        "objects": [
            {
                "id": "Sofa|3|0",
                "objectType": "Sofa",
                "position": _pt(*p(2.5, 3.2), 0.4),
                "rotation": {"x": 0, "y": 180, "z": 0},
                "children": [{"id": "Pillow|3|1", "objectType": "Pillow"}],
            },
            {"id": "ArmChair|3|2", "position": _pt(*p(1.0, 1.0), 0.4), "rotation": {"y": 45}},
            {"id": "Toilet|3|3", "position": _pt(*p(3.0, 1.0), 0.4), "rotation": {"y": 0}},
            {"assetId": "Fridge_7", "position": _pt(*p(7.4, 3.4), 0.9), "rotation": {"y": 180}},
            {"id": "DiningTable|4|1", "position": _pt(*p(6.5, 1.5), 0.4), "rotation": {"y": 0}},
            {"id": "Chair|4|2", "position": _pt(*p(6.5, 0.6), 0.4), "rotation": {"y": 0}},
        ],
        "proceduralParameters": {
            "lights": [
                {"id": "DirectionalLight", "type": "directional", "rotation": {"x": 60, "y": 30}},
                {
                    "id": "light_2",
                    "type": "point",
                    "position": _pt(*p(2.5, 2.0), 2.3),
                    "intensity": 0.6,
                    "range": 7.0,
                    "shadow": {"type": "Soft"},
                },
            ]
        },
    }
