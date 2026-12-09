"""Synthetic manipulation evidence for adversarial cases that have no retained Unity artifact yet.

These streams are written by hand (never by Unity) and labelled ``synthetic`` in the closure
report.  They exercise exactly the same recomputation as real bytes: contact-gated grasp, hand
tracking, placement, release and stability, with the telemetry continuity check on parse.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from scenelab.verify_v3.contacts import ContactStream
from scenelab.verify_v3.predicates import PredicateInputs, PredicateResult, verify_predicates
from scenelab.verify_v3.telemetry import Telemetry, TelemetryError

HEADER = "frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"


def _contact(
    event: str,
    t: float,
    a: tuple[str, str],
    b: tuple[str, str],
    *,
    point: list[float] | None = None,
    normal: list[float] | None = None,
) -> dict[str, Any]:
    return {
        "type": "contact",
        "event": event,
        "t": t,
        "actor_a": a[0],
        "part_a": a[1],
        "actor_b": b[0],
        "part_b": b[1],
        "material_a": "rubber",
        "material_b": "wood",
        "normal_speed_before": -1.0,
        "normal_speed_after": 0.0,
        "restitution": 0.0,
        "point": point if point is not None else [0, 0, 0],
        "normal": normal if normal is not None else [0, 1, 0],
        "impulse": 1.0,
        "relative_speed": 1.0,
        "separation_m": 0.0,
    }


def manipulation_inputs(
    directory: Path,
    *,
    capability: int = 2,
    start_x: float = 2.0,
    target_x: float = 4.0,
    carry: bool = True,
    pad_contacts: bool = True,
    attached_from_start: bool = False,
    delete_object_after_s: float | None = None,
    teleport_hand_at_s: float | None = None,
    support_end_s: float | None = None,
    support_normal: list[float] | None = None,
    support_point: list[float] | None = None,
    pad_touches_again_s: float | None = None,
    joint_created_s: float | None = None,
    joint_removed_s: float | None = None,
    slip_m: float = 0.0,
    slide_m: float = 0.0,
    recatch_s: tuple[float, float] | None = None,
    target_id: str = "counter",
    target_size: tuple[float, float, float] = (1.2, 0.75, 1.2),
    relation: str = "on",
    frames: int = 230,
    hop_at_s: float | None = None,
    pad_separation_m: float | None = 0.0,
) -> PredicateInputs:
    """A pick-and-place episode: grasp at 1 s, carry to the target at 2 s, release, rest 2 s.

    ``start_x``/``target_x`` set the spawn and the target; ``carry=False`` leaves the object where
    it spawned; ``attached_from_start`` moves the object with the hand from the first frame
    without a pad contact; ``delete_object_after_s`` stops the object's telemetry;
    ``teleport_hand_at_s`` jumps the pads 1 m in one frame.
    """
    telemetry_dir = directory / "telemetry"
    telemetry_dir.mkdir(parents=True, exist_ok=True)
    direction = 1.0 if target_x >= start_x else -1.0
    distance = abs(target_x - start_x)
    speed = distance / 1.0 if distance else 0.0
    rows = [HEADER]
    for frame in range(1, frames + 1):
        t = frame * 0.02
        if not carry:
            x, vx = start_x, 0.0
        elif attached_from_start:
            progress = min(t, 2.0) / 2.0
            x = start_x + direction * distance * progress
            vx = direction * distance / 2.0 if t <= 2.0 else 0.0
        elif t <= 1.0:
            x, vx = start_x, 0.0
        elif t <= 2.0:
            x, vx = start_x + direction * speed * (t - 1.0), direction * speed
        else:
            x, vx = target_x, 0.0
        object_x = x + (slip_m if 1.5 <= t < 2.0 else 0.0)
        object_y = 0.925 - (slide_m if 1.5 <= t < 2.0 else 0.0)
        object_vy = 0.0
        if hop_at_s is not None and hop_at_s <= t < hop_at_s + 0.2:
            # a 6 mm hop in 0.1 s up and 0.1 s down: no planar motion, no net drift
            rising = t < hop_at_s + 0.1
            object_vy = 0.06 if rising else -0.06
            object_y += 0.006 * ((t - hop_at_s) / 0.1 if rising else (hop_at_s + 0.2 - t) / 0.1)
        if delete_object_after_s is None or t <= delete_object_after_s:
            rows.append(
                f"{frame},{t:.2f},pick_box,body,dynamic_actor,{object_x:.6f},{object_y:.6f},2,{vx:.6f},{object_vy:.6f},0,0,0,0,active"
            )
        hand_y, hand_vy = (0.925, 0.0) if t <= 2.0 else (0.925 + 0.2 * (t - 2.0), 0.2)
        shift = 1.0 if teleport_hand_at_s is not None and t > teleport_hand_at_s else 0.0
        # the wrist link sits behind the pads (along -z): it fixes the gripper frame
        rows.append(
            f"{frame},{t:.2f},jackal_arm_v1,arm_link_4,robot,"
            f"{x + shift:.6f},{hand_y:.6f},1.9,{vx:.6f},{hand_vy:.6f},0,0,0,0,active"
        )
        for part, offset in (("left_pad", -0.0275), ("right_pad", 0.0275)):
            rows.append(
                f"{frame},{t:.2f},jackal_arm_v1,{part},robot,"
                f"{x + offset + shift:.6f},{hand_y:.6f},2,{vx:.6f},{hand_vy:.6f},0,0,0,0,active"
            )
    (telemetry_dir / "actors.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")

    pick = ("pick_box", "body")
    contacts = [_contact("begin", 0.02, pick, ("table", "furniture_top"))]
    if carry and not attached_from_start:
        contacts.append(_contact("end", 1.0, pick, ("table", "furniture_top")))
    if pad_contacts and carry and not attached_from_start:
        for pad in ("left_pad", "right_pad"):
            begin = _contact("begin", 1.0, ("jackal_arm_v1", pad), pick)
            if pad_separation_m is None:
                del begin["separation_m"]
            else:
                begin["separation_m"] = pad_separation_m
            contacts.append(begin)
            contacts.append(_contact("end", 2.0, ("jackal_arm_v1", pad), pick))
    if carry:
        # The row where the counter is actor A points down at the object: the up-normal is -y.
        support = (target_id, "furniture_top")
        point = support_point if support_point is not None else [target_x, 0.75, 2.0]
        normal = support_normal if support_normal is not None else [0.0, -1.0, 0.0]
        contacts.append(_contact("begin", 2.0, support, pick, point=point, normal=normal))
        if support_end_s is not None:
            contacts.append(
                _contact("end", support_end_s, support, pick, point=point, normal=normal)
            )
    if pad_touches_again_s is not None:
        contacts.append(_contact("begin", pad_touches_again_s, ("jackal_arm_v1", "left_pad"), pick))
    contacts.sort(key=lambda row: row["t"])
    contact_path = directory / "contacts.jsonl"
    contact_path.write_text(
        json.dumps({"type": "header", "schema_version": "stage31-contacts/v1", "seed": 11})
        + "\n"
        + "\n".join(json.dumps(row) for row in contacts)
        + "\n",
        encoding="utf-8",
    )
    telemetry = Telemetry.parse(telemetry_dir / "actors.csv")
    stream = ContactStream.parse(contact_path)
    from scenelab.verify_v3.joint import JointEvents

    # The joint log always exists (Unity writes it for every capability 2 and 4 episode).  By
    # default the grasp joint is created when both pads touch (1 s) and removed at release (2 s);
    # an object attached from the first frame has its joint at t = 0; an object left where it
    # spawned has no joint at all.
    if joint_created_s is None and carry:
        joint_created_s = 0.0 if attached_from_start else (1.0 if pad_contacts else None)
        if joint_created_s is not None and joint_removed_s is None:
            joint_removed_s = 2.0
    lines = [json.dumps({"type": "header", "schema_version": "stage31-joint-events/v1"})]
    if joint_created_s is not None:
        lines.append(
            json.dumps(
                {"type": "joint", "event": "created", "t": joint_created_s, "object_id": "pick_box"}
            )
        )
        if joint_removed_s is not None:
            lines.append(
                json.dumps(
                    {
                        "type": "joint",
                        "event": "removed",
                        "t": joint_removed_s,
                        "object_id": "pick_box",
                    }
                )
            )
        if recatch_s is not None:
            for event, when in (("created", recatch_s[0]), ("removed", recatch_s[1])):
                lines.append(
                    json.dumps(
                        {"type": "joint", "event": event, "t": when, "object_id": "pick_box"}
                    )
                )
    (directory / "joint_events.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    joint_events = JointEvents.parse(directory / "joint_events.jsonl")

    def body(body_id: str, x: float, y: float, size: list[float], kind: str) -> dict[str, Any]:
        return {
            "body_id": body_id,
            "body_kind": kind,
            "pose": {"position": {"x": x, "y": y, "z": 2.0}, "yaw_deg": 0.0},
            "colliders": [{"kind": "box", "size_m": size}],
        }

    return PredicateInputs(
        task_id=f"s31-c{capability}",
        capability=capability,
        truth={
            "capability": capability,
            "expected_outcome": "PLACED",
            "tolerances": {"placement_m": 0.05, "stability_s": 2.0},
        },
        metrics={},
        telemetry=telemetry,
        contacts=stream,
        joint_events=joint_events,
        scene={
            "actors": [{"actor_id": "jackal", "actor_kind": "jackal"}],
            "bodies": [
                body("pick_box", start_x, 0.925, [0.35, 0.35, 0.35], "dynamic"),
                body("table", 2.0, 0.375, [1.2, 0.75, 1.2], "static"),
                # The target's top face is at 0.75 m whatever its thickness.
                body(target_id, target_x, 0.75 - target_size[1] / 2, list(target_size), "static"),
            ],
            "ground": [{"ground_id": "ground"}],
            "safety_policy": {
                "stability_window_s": 2.0,
                "stability_speed_m_s": 0.01,
                "stability_angular_speed_rad_s": 0.05,
                "stability_drift_m": 0.005,
                "max_unintended_contact_impulse_ns": 0.05,
            },
        },
        goal={
            "interactions": [
                {
                    "action": "pick",
                    "object_id": "pick_box",
                    "target_id": target_id,
                    "relation": relation,
                    "tolerance_m": 0.05,
                }
            ]
        },
    )


def evaluate_synthetic(**kwargs: Any) -> tuple[PredicateResult | None, str | None]:
    """Run the manipulation verifier; a telemetry-contract error is itself a rejection."""
    with tempfile.TemporaryDirectory(prefix="s31-synthetic-") as workspace:
        try:
            inputs = manipulation_inputs(Path(workspace), **kwargs)
        except TelemetryError as exc:
            return None, f"TelemetryError: {exc}"
        return verify_predicates(inputs), None


def forced_entry_inputs(directory: Path, *, final_centre_y: float) -> PredicateInputs:
    """A Jackal that drives 18 m dry, enters the lake and rests with the given centre height.

    With buoyancy working the box (20 kg, 0.55 x 0.45 x 0.75 m) floats with 10.8 % submerged
    (centre y = 0.1765).  A disabled buoyancy sinks it to the bottom (centre y = -3.8).
    """
    telemetry_dir = directory / "telemetry"
    telemetry_dir.mkdir(parents=True, exist_ok=True)
    rows = [HEADER]
    entry_t = 15.0
    settle_s = 2.0
    for frame in range(1, 1251):
        t = frame * 0.02
        if t <= entry_t:
            z, vz, y, vy = 1.2 * t, 1.2, 0.2255, 0.0
        else:
            z, vz = 1.2 * entry_t, 0.0
            fraction = min(1.0, (t - entry_t) / settle_s)
            y = 0.2255 + (final_centre_y - 0.2255) * fraction
            vy = (final_centre_y - 0.2255) / settle_s if fraction < 1.0 else 0.0
        rows.append(
            f"{frame},{t:.2f},jackal,jackal_chassis,dynamic_actor,0,{y:.6f},{z:.6f},0,{vy:.6f},{vz:.6f},0,0,0,active"
        )
    (telemetry_dir / "actors.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    (directory / "contacts.jsonl").write_text(
        json.dumps({"type": "header", "schema_version": "stage31-contacts/v1", "seed": 11}) + "\n",
        encoding="utf-8",
    )
    return PredicateInputs(
        task_id="s31-c7",
        capability=7,
        truth={"capability": 7, "expected_outcome": "REACHED_GOAL", "tolerances": {}},
        # LR-9: the forced-entry recompute belongs to the derived forced-entry episode.
        episode="forced_entry",
        metrics={},
        telemetry=Telemetry.parse(telemetry_dir / "actors.csv"),
        contacts=ContactStream.parse(directory / "contacts.jsonl"),
        scene={
            "actors": [{"actor_id": "jackal", "actor_kind": "jackal"}],
            "bodies": [
                {
                    "body_id": "jackal",
                    "body_kind": "dynamic",
                    "mass_kg": 20.0,
                    "pose": {"position": {"x": 0.0, "y": 0.2255, "z": 0.0}, "yaw_deg": 0.0},
                    "colliders": [{"kind": "box", "size_m": [0.55, 0.45, 0.75]}],
                }
            ],
            "hazards": [
                {
                    "kind": "water",
                    "depth_m": 4.0,
                    "density_kg_m3": 1000.0,
                    "surface_collider": False,
                    "navmesh_on_surface": False,
                    "polygon": [
                        {"x": -10.0, "z": 18.0},
                        {"x": 10.0, "z": 18.0},
                        {"x": 10.0, "z": 28.0},
                        {"x": -10.0, "z": 28.0},
                    ],
                }
            ],
            "safety_policy": {"forced_entry_allowed": True},
            "buoyancy": {
                "enabled": True,
                "actor_id": "jackal",
                "fluid_density_kg_m3": 1000.0,
                "predicted_equilibrium_submerged_fraction": 20.0 / (0.55 * 0.45 * 0.75 * 1000.0),
            },
        },
        goal={"command": {"kind": "straight", "distance_m": 30.0, "speed_m_s": 1.2}},
    )


def evaluate_forced_entry(final_centre_y: float) -> PredicateResult:
    with tempfile.TemporaryDirectory(prefix="s31-synthetic-") as workspace:
        return verify_predicates(
            forced_entry_inputs(Path(workspace), final_centre_y=final_centre_y)
        )


def faithful_manifest(scene: dict[str, Any]) -> dict[str, Any]:
    """The build manifest a correct build of ``scene`` would write, geometry included."""
    declared = scene.get("materials") or {}
    manifest: dict[str, Any] = {
        "materials": {
            "materials": [
                {
                    "material_id": key,
                    **{k: v for k, v in sorted(value.items()) if k != "material_id"},
                }
                for key, value in sorted(declared.items())
            ],
            "pair_overrides": [
                {
                    "material_a": pair["material_a"],
                    "material_b": pair["material_b"],
                    "restitution": pair.get("restitution"),
                    "friction": pair.get("friction"),
                }
                for pair in scene.get("material_pairs") or ()
            ],
        },
        "navmesh_queries_during_episode": 0,
        "bodies": [],
    }
    collisions = {item["body_id"]: item for item in scene.get("part_collisions") or ()}
    parts = {item["body_id"]: item for item in scene.get("part_materials") or ()}
    for body_id in sorted(set(collisions) | set(parts)):
        collision, part = collisions.get(body_id, {}), parts.get(body_id, {})
        manifest["bodies"].append(
            {
                "id": body_id,
                "role": "dynamic_actor",
                "collision_detection": collision.get("detection"),
                "provides_contacts": collision.get("provides_contacts"),
                "material_id": collision.get("material_id") or part.get("material_id"),
                "material_bounciness": (declared.get(part.get("material_id")) or {}).get(
                    "bounciness"
                ),
                "mass_kg": part.get("mass_kg", 0.0),
                "placeholder": False,
            }
        )
    by_id = {str(body["id"]): body for body in manifest["bodies"]}
    for actor in scene.get("actors") or ():
        pose = actor.get("pose") or {}
        position = pose.get("position") or {}
        record = by_id.get(str(actor.get("actor_id")))
        if record is None:
            record = {
                "id": actor.get("actor_id"),
                "role": "dynamic_actor",
                "mass_kg": 0.0,
                "placeholder": False,
            }
            manifest["bodies"].append(record)
        record["initial_position"] = [
            float(position.get("x", 0.0)),
            float(position.get("y", 0.0)),
            float(position.get("z", 0.0)),
        ]
        record["initial_yaw_deg"] = float(pose.get("yaw_deg") or 0.0)
    items: list[dict[str, Any]] = []
    for index, hazard in enumerate(scene.get("hazards") or ()):
        kind = hazard.get("kind")
        if kind not in {"hurdle", "cliff", "water", "bridge"}:
            continue
        manifest["bodies"].append(
            {
                "id": f"hazard_{index}",
                "role": kind,
                "collision_detection": "none" if kind == "water" else "Discrete",
                "provides_contacts": kind != "water",
                "mass_kg": 0.0,
                "placeholder": False,
            }
        )
        item: dict[str, Any] = {"id": f"{kind}:hazard_{index}", "kind": kind}
        if kind == "hurdle":
            x, z = hazard["position"]["x"], hazard["position"]["z"]
            item["bounds_min"] = [x - hazard["width_m"] / 2, 0.0, z - hazard["depth_m"] / 2]
            item["bounds_max"] = [
                x + hazard["width_m"] / 2,
                hazard["height_m"],
                z + hazard["depth_m"] / 2,
            ]
        elif kind == "cliff":
            item["edge_start"] = [hazard["edge_start"]["x"], hazard["edge_start"]["z"]]
            item["edge_end"] = [hazard["edge_end"]["x"], hazard["edge_end"]["z"]]
            item["drop_m"] = hazard["drop_m"]
        elif kind == "water":
            item["polygon"] = [[p["x"], p["z"]] for p in hazard["polygon"]]
            item["surface_collider"] = False
            item["navmesh_area_over_surface"] = False
            item["depth_m"] = hazard["depth_m"]
            item["surface_y_m"] = 0.0
        else:
            item["width_m"] = hazard["width_m"]
            item["slope_deg"] = hazard["slope_deg"]
            item["deck_has_collider"] = True
        items.append(item)
    manifest["as_built"] = {"hazards": items, "route_mode": "straight_line"}
    return manifest


__all__ = [
    "evaluate_forced_entry",
    "evaluate_synthetic",
    "faithful_manifest",
    "forced_entry_inputs",
    "manipulation_inputs",
]
