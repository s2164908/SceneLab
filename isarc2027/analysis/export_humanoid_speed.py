"""One-off exporter (A45, user U150; not part of ``make_all``): each scene's commanded speed of the humanoid, over the run
sets of the pedestrian export, into ``data/v4/humanoid_speed/speeds.json``.

Scope: the batches of ``analysis/export_pedestrian_built.py`` (``BATCHES``: every run set the repository exports or
registers in ``data/MANIFEST.json`` whose directory holds build manifests), read through that export's output
``data/v4/pedestrian_built/built.json``, which must be the file the MANIFEST registers: its runs (counted by run
directory, as there) and the ``job.json`` beside each of their build manifests, each checked against the sha256
``built.json`` records.  Its "other" build manifests (smoke launches, crashed or superseded launch attempts, the EditMode
suite) are left out and counted apart; their ``job.json`` is not read.

From a ``job.json`` only these are taken (``extract``): ``task_id``, ``scene_sha256``, the scene's ``capability``, the
number of its humanoid actors (for the scene, the control scene and the forced-entry scene) and the goal's
``command.speed_m_s``.  Nothing else of a job is kept, printed or written.

The rules are the frozen v4 runtime's, as the setup export records them (``data/v4/setup_params/params.json``,
``SPEED_SPECS`` and the A41 walking-speed specs of ``analysis/export_setup_params.py``); the code lines must read as
``RULE_TEXTS`` says, else the export stops:

* the scene builder gets the job's ``goal`` for the scene, the control scene and the forced-entry scene alike;
* an actor is a humanoid when its prefab (``prefab_id``, else ``base``, else ``actor_kind``, each when a string, else its
  id) contains "humanoid" or its kind (``actor_kind``, else ``role``) is "humanoid", and the prefab names no car or
  Jackal (those are built first; such an actor stops the export);
* in capabilities 8 and 9 the humanoid is the protected pedestrian: it gets no commanded speed (a scripted crossing
  capsule, or standing), and the goal's ``command.speed_m_s`` is the car's: such a scene is "protected pedestrian
  only";
* otherwise the humanoid is built with the goal's ``command.speed_m_s`` (``CommandSpeed``: a number, else 0) and walks
  at it when it is above 0 (``declared``), at the default when it is 0, null or absent (``default``: ``RunSpeedMps`` in
  capability 3, ``WalkSpeedMps`` otherwise), and stands when it is below 0 (``standing_negative``) or in capability 4
  (``none_capability_4``: no capability-4 scene gives a speed, and one that gives any, 0 included, stops the export);
  speed 0 for both;
  outside capability 3 the speed is capped at ``MaxWalkSpeedMps`` (``capped``).

A run "has a commanded humanoid" when its scene declares a humanoid actor and its capability is not 8 or 9; a run whose
scene declares none is "no humanoid".  The control and forced-entry scenes must have the scene's capability and number
of humanoid actors (they are built with the same goal), and no job may carry ``calibration_reach`` (the only program
that drives the humanoid's speed after the build); else the export stops.

Scene key: ``(batch, scene_sha256)``.  A WP1 mutant has its own ``scene_sha256`` (checked: two mutant directories of
``MUTANT_BATCHES`` with one sha stop the export); a scene key whose runs give different
values (task, capability, category, speed) stops the export, which lists every such key (no pick).  A run whose scenes
(executions, replays, repair rounds) fall in different categories stops it too.

Also counted: the runs whose job gives ``null`` for the field (``CommandSpeed`` treats it as no speed), by category.
Where the car's commanded speed (the same field in capabilities 8 and 9) is reported: ``CAR_SPEED_EXPORTS``, the WP8
exports (``v_cmd``) of the WP8 batches; in each file the rows its ``set`` values select (per run, or per item with its
launches) must carry ``v_cmd`` and number exactly the batch's runs, every ``set`` of a file must belong to one of its
batches, and every run of a WP8 batch must have the protected pedestrian only; else the export stops.  The other
batches have no export of it.
The code lines of the rules (``EVIDENCE``) are carried in the summary for S14.2 to cite by pointer.

Output: per batch the runs by category, the distinct speeds (with the source, the scenes and the runs at each) and per
scene the key, the speed, its source, the declared value, the runs and the sha256 of each ``job.json`` read.
Deterministic, sorted, store-relative; nothing is written if a check fails.  Registered in ``data/MANIFEST.json`` with
the absolute directories (PM R362).

    uv run python -m analysis.export_humanoid_speed [--store DIR] [--data DIR] [--root DIR]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from analysis.export_pedestrian_built import BATCHES, DATA_DEFAULT, PLACEHOLDER, SETUP_PARAMS, STORE_DEFAULT, _sha, run_dir
from analysis.export_pedestrian_built import OUTPUT as BUILT
from analysis.export_pedestrian_built import SCHEMA as BUILT_SCHEMA
from analysis.manifest import add_entry, sha256_file

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
OUTPUT: Final = "data/v4/humanoid_speed/speeds.json"
SCHEMA: Final = "isarc27-humanoid-speed/v1"
FIELD: Final = "goal.command.speed_m_s"
# the code lines the rules of this module implement, as the setup export reads them at the primary ref
RULE_TEXTS: Final = {
    "humanoid_speed_goal_from_job": "goal",
    "humanoid_speed_goal_to_scene": "SceneBuilderV3.Construct(spec, null, goal)",
    "humanoid_speed_goal_to_control_scene": "SceneBuilderV3.Construct(controlSpec, null, goal)",
    "humanoid_speed_goal_to_forced_entry_scene": "SceneBuilderV3.Construct(forcedSpec, null, goal)",
    "humanoid_speed_command_field": "speed_m_s",
    "humanoid_speed_to_build": "protectedPedestrian ? 0f : CommandSpeed(goalSpec, 0f)",
    "humanoid_speed_protected_rule": "scenarioCapability == 8 || scenarioCapability == 9",
    "humanoid_speed_protected_stands": "protectedPedestrian",
    "humanoid_kind_rule": 'prefab.Contains("humanoid") || actorKind(actor) == "humanoid"',
    "humanoid_built_rule": "humanoidKind && !scriptedCrossing",
    "humanoid_prefab_rule": "id",
    "humanoid_actor_kind_rule": "kinematic",
    "humanoid_speed_stored": "commandedSpeedMps",
    "humanoid_speed_negative_rule": "emergencyStop || holdStill || commandedSpeedMps < 0f",
    "humanoid_speed_command_rule": "commandedSpeedMps > 0f",
    "humanoid_speed_default_rule": ": capability == 3 ? RunSpeedMps : WalkSpeedMps",
    "humanoid_speed_cap_rule": "cruise = Mathf.Min(cruise, MaxWalkSpeedMps)",
    "humanoid_speed_standing_rule": "0f",
    "humanoid_speed_calibration_only": "calibration_reach",
    # the actor loop of Construct (fix round 1, M4): an array of actors (id: actor_id, else actor_kind, else
    # actor_<index>), else an object of actors, else the object robots (id: the member's key)
    "humanoid_actor_loop_array": 'StringAt(actor, "actor_kind", "actor_" + index)',
    "humanoid_actor_loop_robots": "robots",
    "humanoid_actor_loop_members": "member.Key",
    # the other actors the same field commands (fix round 1, I1): the car, and the Jackal in capability 7
    "goal_command_speed_car": "CommandSpeed",
    "goal_command_speed_jackal": "CommandSpeed(goalSpec, 1.2f)",
    # fix round 2 (N1, N2): the Jackal's condition, and CommandSpeed's number test (null fails it)
    "goal_command_speed_jackal_condition": 'IntAt(rootSpec, "capability", 0) == 7',
    "humanoid_speed_command_number_test": "speed.Kind == JsonKind.Float || speed.Kind == JsonKind.Integer",
}
# the code lines the summary carries (and S14.2 cites by pointer): summary key -> setup export parameter
EVIDENCE: Final = {
    "goal_from_job": "humanoid_speed_goal_from_job", "read_at": "humanoid_speed_command_field",
    "built_with": "humanoid_speed_to_build", "protected_rule": "humanoid_speed_protected_rule",
    "protected_stands": "humanoid_speed_protected_stands", "default_rule": "humanoid_speed_default_rule",
    "standing_rule": "humanoid_speed_standing_rule", "negative_rule": "humanoid_speed_negative_rule",
    "humanoid_kind": "humanoid_kind_rule",
    "humanoid_built": "humanoid_built_rule", "actor_loop_array": "humanoid_actor_loop_array",
    "actor_loop_robots": "humanoid_actor_loop_robots", "actor_loop_members": "humanoid_actor_loop_members",
    "car_takes_field": "goal_command_speed_car", "jackal_takes_field": "goal_command_speed_jackal",
    "jackal_condition": "goal_command_speed_jackal_condition", "number_test": "humanoid_speed_command_number_test",
}
# Where the car's commanded speed (the same field, in capabilities 8 and 9) is reported (fix rounds 1 and 2, I2, N-M1):
# the WP8 exports, as ``v_cmd``.  Per batch: the export file; the list in it that holds the batch's rows; the ``set``
# values that select them (None: every row); what one row is ("run": ``v_cmd`` per run; "item": ``meta.v_cmd`` per item,
# with its ``launches``); and the review_v1.json pointers, each with its ``set`` values and what one row is ("speed":
# per commanded speed, with its ``seeds``).  The other batches have no export of it.
WP8V2_RAYS_ONLY: Final = "data/v4/wp8v2/rays_only/measured.json"
WP8V2_RUNS: Final = "/wp8v2/analysis/runs"
CAR_SPEED_EXPORTS: Final = {
    "wp8_frozen_speed": {"file": "data/v4/wp8_frozen/speed.results.json", "list": "items", "sets": None, "per": "item",
                         "review": (("/wp8_frozen/runs", None, "run"),)},
    "wp8_frozen_brakecal": {"file": "data/v4/wp8_frozen/brakecal.results.json", "list": "items", "sets": None,
                            "per": "item", "review": (("/wp8_frozen/brake_cal/speeds", None, "speed"),)},
    "wp8v2_gate": {"file": WP8V2_RAYS_ONLY, "list": "rows", "sets": ("gate",), "per": "run",
                   "review": ((WP8V2_RUNS, ("gate",), "run"),)},
    "wp8v2_grid": {"file": WP8V2_RAYS_ONLY, "list": "rows", "sets": ("coarse", "reference"), "per": "run",
                   "review": ((WP8V2_RUNS, ("coarse", "reference"), "run"),)},
    "wp8v2_brakecal": {"file": "data/v4/wp8v2/declared_path/measured.json", "list": "rows", "sets": ("brake_cal",),
                       "per": "run", "review": (("/wp8v2/analysis/calibration/runs", None, "run"),
                                                (WP8V2_RUNS, ("brake_cal",), "run"))},
    "wp8v2_densify": {"file": WP8V2_RAYS_ONLY, "list": "rows", "sets": ("refine",), "per": "run",
                      "review": ((WP8V2_RUNS, ("refine",), "run"),)},
}
# the batches of WP1 mutants: each mutant directory (the first part of a run's path in the batch) must have its own
# scene_sha256 (fix round 1, M1)
MUTANT_BATCHES: Final = ("wp1_mutants",)
SPEED_VALUES: Final = ("humanoid_walk_speed_default_m_s", "humanoid_run_speed_m_s", "humanoid_walk_speed_cap_m_s")
PROTECTED: Final = (8, 9)
RUN_CAPABILITY: Final = 3
STANDING_CAPABILITY: Final = 4
CATEGORIES: Final = ("commanded", "no_humanoid", "protected_pedestrian")
# a commanded humanoid's speed source: the goal's speed; the runtime's default; capability 4, where the scene gives no
# speed and the humanoid stands; a speed below zero, which makes it stand
SOURCES: Final = ("declared", "default", "none_capability_4", "standing_negative")
HAS_HUMANOID_RULE: Final = (
    "a run has a commanded humanoid when its scene (job.scene) declares an actor that the scene builder makes a humanoid "
    "(its prefab, that is prefab_id, else base, else actor_kind, else the actor's id, contains \"humanoid\", or its "
    "kind, actor_kind else role, is \"humanoid\") and the scene's capability is not 8 or 9; in capabilities 8 and 9 that "
    "actor is the protected pedestrian, which the scene does not command (a scripted crossing capsule, or standing), "
    "and goal.command.speed_m_s is the car's speed: such a run is counted as \"protected pedestrian only\"; a run whose "
    "scene declares no humanoid actor is counted as \"no humanoid\"")
SCENE_KEY_RULE: Final = (
    "a scene is (batch, scene_sha256): runs of different seeds of one scene share it, and each WP1 mutant has its own "
    "(checked); "
    "a key whose runs give different values stops the export")
SHA256: Final = re.compile(r"^[0-9a-f]{64}$")


class ExportError(ValueError):
    """A run or an input does not fit the stated rules: stop and report, write nothing."""


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _r(value: float) -> float:
    return round(float(value), 6)


def humanoid_actors(scene: Mapping) -> int:
    """The scene's actors that the scene builder makes a humanoid (``Construct`` / ``BuildActor``)."""
    actors = scene.get("actors")
    if isinstance(actors, list):
        items = []
        for index, actor in enumerate(actors):
            actor = actor if isinstance(actor, Mapping) else {}
            name = next((actor[k] for k in ("actor_id", "actor_kind") if isinstance(actor.get(k), str)),
                        f"actor_{index}")
            items.append((name, actor))
    else:
        collection = actors if isinstance(actors, Mapping) else scene.get("robots")
        items = [(k, v if isinstance(v, Mapping) else {}) for k, v in collection.items()] \
            if isinstance(collection, Mapping) else []
    count = 0
    for name, actor in items:
        prefab = next((actor[k] for k in ("prefab_id", "base", "actor_kind") if isinstance(actor.get(k), str)), name)
        kind = next((actor[k] for k in ("actor_kind", "role") if isinstance(actor.get(k), str)), "kinematic")
        if "humanoid" in prefab or kind == "humanoid":
            if "car" in prefab or "jackal" in prefab:
                raise ExportError(f"actor {name!r} is both a car or Jackal and a humanoid by the builder's rules")
            count += 1
    return count


def extract(job: Mapping, where: str) -> dict:
    """The only values taken from a ``job.json``: the scene's identifiers, its capability, its humanoid actors and the
    goal's command speed (None when the goal gives none).  The control and forced-entry scenes are checked here."""
    scene = job.get("scene")
    if not isinstance(scene, Mapping):
        raise ExportError(f"{where}: no scene object")
    capability = scene.get("capability")
    if not isinstance(capability, int) or isinstance(capability, bool):
        raise ExportError(f"{where}: the scene declares no integer capability")
    sha = job.get("scene_sha256")
    if not isinstance(sha, str) or not SHA256.match(sha):
        raise ExportError(f"{where}: scene_sha256 is not a sha256")
    task = job.get("task_id")
    if not isinstance(task, str):
        raise ExportError(f"{where}: task_id is not a string")
    if "calibration_reach" in job:
        raise ExportError(f"{where}: the job declares calibration_reach (a calibration program that drives the "
                          "humanoid's speed after the build)")
    humanoids = humanoid_actors(scene)
    for other in ("control_scene", "forced_entry_scene"):
        twin = job.get(other)
        if twin is None:
            continue
        if not isinstance(twin, Mapping) or twin.get("capability") != capability:
            raise ExportError(f"{where}: {other} has another capability than the scene")
        if humanoid_actors(twin) != humanoids:
            raise ExportError(f"{where}: {other} has another number of humanoid actors than the scene")
    goal = job.get("goal")
    command = goal.get("command") if isinstance(goal, Mapping) else None
    declared = None
    # CommandSpeed takes a number and falls back for anything else: null is taken as no speed (and counted); any other
    # non-number stops the export (none is expected)
    null = isinstance(command, Mapping) and "speed_m_s" in command and command["speed_m_s"] is None
    if isinstance(command, Mapping) and command.get("speed_m_s") is not None:
        if not _number(command["speed_m_s"]):
            raise ExportError(f"{where}: {FIELD} is not a number")
        declared = _r(command["speed_m_s"])
    return {"task_id": task, "scene_sha256": sha, "capability": capability, "declared_m_s": declared,
            "speed_null": null, "humanoid_actors": humanoids}


def classify(ex: Mapping, rules: Mapping) -> dict:
    """The scene's category and, for a commanded humanoid, its speed by the runtime's rules."""
    cap = ex["capability"]
    if ex["humanoid_actors"] == 0:
        return {"category": "no_humanoid"}
    if cap in PROTECTED:
        return {"category": "protected_pedestrian"}
    declared = ex["declared_m_s"]
    commanded = declared if declared is not None else 0.0
    capped = False
    if cap == STANDING_CAPABILITY:
        # "none given" holds only when the goal gives no speed at all (fix round 2, N-M2: an explicit 0 stops too)
        if declared is not None:
            raise ExportError(f"a capability-{STANDING_CAPABILITY} scene ({ex['scene_sha256']}) gives a speed, which the "
                              "runtime does not use (not expected; no rule here)")
        speed, source = 0.0, "none_capability_4"
    elif commanded < 0:
        speed, source = 0.0, "standing_negative"
    elif commanded > 0:
        speed, source = commanded, "declared"
    else:
        speed = rules["humanoid_run_speed_m_s"] if cap == RUN_CAPABILITY else rules["humanoid_walk_speed_default_m_s"]
        source = "default"
    if cap != RUN_CAPABILITY and speed > rules["humanoid_walk_speed_cap_m_s"]:
        speed, capped = rules["humanoid_walk_speed_cap_m_s"], True
    return {"category": "commanded", "speed_m_s": _r(speed), "source": source, "declared_m_s": declared,
            "capped": capped}


def _where(entry: Mapping) -> dict:
    where = {"file": Path(entry["path"]).name, "line": entry["lines"][0], "line_text": entry["line_text"]}
    if "match_lines" in entry:
        where["match_lines"] = entry["match_lines"]
    return where


def read_rules(root: Path) -> tuple[dict, dict]:
    """The speeds and the code lines from the setup export; a rule line that does not read as ``RULE_TEXTS`` stops."""
    setup = json.loads((root / SETUP_PARAMS).read_text(encoding="utf-8"))
    params = setup.get("parameters", {})
    for key, text in RULE_TEXTS.items():
        if key not in params:
            raise ExportError(f"{SETUP_PARAMS}: {key} is not exported")
        if params[key]["value"] != text:
            raise ExportError(f"{SETUP_PARAMS}: {key} reads {params[key]['value']!r}, the rule here is {text!r}")
    for key in SPEED_VALUES:
        if key not in params or not _number(params[key].get("value")):
            raise ExportError(f"{SETUP_PARAMS}: {key} is not exported")
    rules = {k: params[k]["value"] for k in SPEED_VALUES}
    evidence = {
        "field": FIELD, **{key: _where(params[spec]) for key, spec in EVIDENCE.items()},
        "default_walk_m_s": rules["humanoid_walk_speed_default_m_s"],
        "default_run_m_s": rules["humanoid_run_speed_m_s"], "cap_m_s": rules["humanoid_walk_speed_cap_m_s"],
        "setup_params_ref": (setup.get("refs") or [{}])[0].get("sha"),
    }
    return rules, evidence


def read_built(root: Path, batches: Sequence[tuple[str, str, str, str]]) -> tuple[dict, str]:
    """``built.json``, which must be the registered file, with the batches of ``batches``."""
    path = root / BUILT
    digest = sha256_file(path)
    manifest = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))
    if (manifest.get("files", {}).get(BUILT) or {}).get("sha256") != digest:
        raise ExportError(f"{BUILT}: not the file data/MANIFEST.json registers")
    built = json.loads(path.read_text(encoding="utf-8"))
    if built.get("schema") != BUILT_SCHEMA:
        raise ExportError(f"{BUILT}: unknown schema")
    want = {name: (base, rel) for name, base, rel, _what in batches}
    have = {name: (b.get("base"), b.get("dir")) for name, b in built["batches"].items()}
    if want != have:
        raise ExportError(f"{BUILT}: its batches are not the pedestrian export's BATCHES")
    return built, digest


def scan_batch(base_root: Path, files: Sequence[Mapping], rules: Mapping, conflicts: list[str], name: str,
               batch_dir: str = "") -> dict:
    scenes: dict[str, dict] = {}
    run_categories: dict[str, set[str]] = defaultdict(set)
    null_runs: set[str] = set()
    mutants: dict[str, set[str]] = defaultdict(set)
    others = 0
    for entry in files:
        if "other" in entry:
            others += 1
            continue
        rel = entry["job"]
        data = (base_root / rel).read_bytes()
        if _sha(data) != entry["job_sha256"]:
            raise ExportError(f"{rel}: its sha256 is not the one {BUILT} records")
        ex = extract(json.loads(data), rel)
        del data
        values = {"task_id": ex["task_id"], "capability": ex["capability"], **classify(ex, rules)}
        key = ex["scene_sha256"]
        run_categories[entry["run"]].add(values["category"])
        if ex["speed_null"]:
            null_runs.add(entry["run"])
        if name in MUTANT_BATCHES:
            mutants[key].add(entry["run"].removeprefix(batch_dir + "/").split("/")[0])
        scene = scenes.setdefault(key, {"values": values, "runs": set(), "jobs": set(), "differs": []})
        if values != scene["values"] and values not in scene["differs"]:
            scene["differs"].append(values)
        scene["runs"].add(entry["run"])
        scene["jobs"].add(entry["job_sha256"])
    for key, scene in sorted(scenes.items()):
        if scene["differs"]:
            conflicts.append(f"{name} {key}: " + "; ".join(json.dumps(v, sort_keys=True)
                                                           for v in [scene["values"], *scene["differs"]]))
    shared = sorted(f"{key} {sorted(dirs)}" for key, dirs in mutants.items() if len(dirs) > 1)
    if shared:
        raise ExportError(f"{name}: mutant directories that share a scene_sha256 (each mutant must be its own scene): "
                          + "; ".join(shared))
    mixed = sorted(run for run, cats in run_categories.items() if len(cats) > 1)
    if mixed:
        raise ExportError(f"{name}: {mixed}: runs whose scenes fall in more than one category")
    runs_by = {c: sorted(r for r, cats in run_categories.items() if cats == {c}) for c in CATEGORIES}
    commanded = {k: s for k, s in sorted(scenes.items()) if s["values"]["category"] == "commanded"}
    speeds: dict[tuple[float, str], dict] = {}
    for scene in commanded.values():
        v = scene["values"]
        row = speeds.setdefault((v["speed_m_s"], v["source"]), {"scenes": 0, "runs": set(), "capabilities": set()})
        row["scenes"] += 1
        row["runs"] |= scene["runs"]
        row["capabilities"].add(v["capability"])
    return {
        "runs": len(run_categories),
        "runs_with_commanded_humanoid": len(runs_by["commanded"]),
        "runs_no_humanoid": len(runs_by["no_humanoid"]),
        "runs_protected_pedestrian_only": len(runs_by["protected_pedestrian"]),
        "other_build_manifests_left_out": others,
        "runs_speed_null": {c: len(null_runs & set(runs_by[c])) for c in CATEGORIES},
        "speeds": [{"speed_m_s": speed, "source": source, "scenes": row["scenes"], "runs": len(row["runs"]),
                    "capabilities": sorted(row["capabilities"])}
                   for (speed, source), row in sorted(speeds.items())],
        "scenes": [{"scene_sha256": key, **{k: v for k, v in s["values"].items() if k != "category"},
                    "runs": len(s["runs"]), "job_sha256": sorted(s["jobs"])} for key, s in commanded.items()],
    }


def _car_rows(root: Path, name: str, spec: Mapping) -> int:
    """The runs whose car speed the batch's export file carries: the rows its ``set`` values select (each with ``v_cmd``
    per run, or ``meta.v_cmd`` and ``launches`` per item)."""
    rel = spec["file"]
    path = root / rel
    if not path.is_file():
        raise ExportError(f"{rel}: the export said to report the car's commanded speed (v_cmd) of {name} is missing")
    rows = json.loads(path.read_text(encoding="utf-8")).get(spec["list"])
    if not isinstance(rows, list):
        raise ExportError(f"{rel}: no list {spec['list']!r}")
    if spec["sets"] is not None:
        if any(not isinstance(r, Mapping) or not isinstance(r.get("set"), str) for r in rows):
            raise ExportError(f"{rel}: a row of {spec['list']!r} has no set")
        rows = [r for r in rows if r["set"] in spec["sets"]]
    runs = 0
    for row in rows:
        if spec["per"] == "run":
            value, n = row.get("v_cmd"), 1
        elif spec["per"] == "item":
            value, n = (row.get("meta") or {}).get("v_cmd"), row.get("launches")
        else:
            raise ExportError(f"{name}: unknown row kind {spec['per']!r}")
        if not _number(value) or not isinstance(n, int) or isinstance(n, bool):
            raise ExportError(f"{rel}: a row of {name} has no v_cmd or no run count")
        runs += n
    return runs


def car_speed(root: Path, out: Mapping[str, Mapping]) -> dict:
    """Where the car's commanded speed is reported: the WP8 exports for their batches, with the runs of the protected
    pedestrian there; the other batches' runs, where it is not exported.  Each batch's rows (selected by ``set``) must
    carry ``v_cmd`` and number its runs, all of which have the protected pedestrian only; every ``set`` of a file must
    belong to one of its batches."""
    reported = []
    claimed: dict[str, set[str]] = defaultdict(set)
    for name, batch in out.items():
        if name not in CAR_SPEED_EXPORTS:
            continue
        spec = CAR_SPEED_EXPORTS[name]
        runs = _car_rows(root, name, spec)
        if runs != batch["runs"] or batch["runs"] != batch["runs_protected_pedestrian_only"]:
            raise ExportError(f"{spec['file']}: the rows of {name} cover {runs} runs; the batch has {batch['runs']} runs, "
                              f"{batch['runs_protected_pedestrian_only']} with the protected pedestrian only")
        if spec["sets"] is not None:
            claimed[spec["file"]] |= set(spec["sets"])
        reported.append({"batch": name, "what": batch["what"], "file": spec["file"], "list": spec["list"],
                         "sets": None if spec["sets"] is None else list(spec["sets"]), "per": spec["per"],
                         "review": [{"pointer": p, "sets": None if sets is None else list(sets), "per": per}
                                    for p, sets, per in spec["review"]],
                         "runs": batch["runs_protected_pedestrian_only"]})
    for rel, sets in sorted(claimed.items()):
        rows = json.loads((root / rel).read_text(encoding="utf-8"))
        have = {r["set"] for spec in CAR_SPEED_EXPORTS.values() if spec["file"] == rel for r in rows[spec["list"]]}
        if have - sets:
            raise ExportError(f"{rel}: rows with set {sorted(have - sets)} belong to none of its batches")
    total = sum(b["runs_protected_pedestrian_only"] for b in out.values())
    runs = sum(r["runs"] for r in reported)
    return {"field": FIELD, "reported_in": reported, "reported_runs": runs, "not_exported_runs": total - runs}


def collect(roots: Mapping[str, Path], root: Path, batches: Sequence[tuple[str, str, str, str]] = BATCHES) -> dict:
    rules, evidence = read_rules(root)
    built, built_sha = read_built(root, batches)
    conflicts: list[str] = []
    out = {}
    for name, base, rel, what in batches:
        out[name] = {"what": what, "base": base, "dir_shown": f"{PLACEHOLDER[base]}/{rel}",
                     **scan_batch(roots[base], built["batches"][name]["files"], rules, conflicts, name, rel)}
    if conflicts:
        raise ExportError("scenes whose runs give different values (no pick): " + " | ".join(conflicts))
    total = {k: sum(b[k] for b in out.values()) for k in (
        "runs", "runs_with_commanded_humanoid", "runs_no_humanoid", "runs_protected_pedestrian_only",
        "other_build_manifests_left_out")}
    return {
        "schema": SCHEMA,
        "summary": {
            "batches": len(out), **total,
            "scenes_with_commanded_humanoid": sum(len(b["scenes"]) for b in out.values()),
            **{f"scenes_{source}": sum(1 for b in out.values() for s in b["scenes"] if s["source"] == source)
               for source in SOURCES[1:]},
            "runs_speed_null": {c: sum(b["runs_speed_null"][c] for b in out.values()) for c in CATEGORIES},
            "car_speed": car_speed(root, out),
            "scenes_capped": sum(1 for b in out.values() for s in b["scenes"] if s["capped"]),
            "distinct_speeds": sorted({(s["speed_m_s"], s["source"]) for b in out.values() for s in b["speeds"]}),
            **evidence,
            "has_humanoid_rule": HAS_HUMANOID_RULE, "scene_key_rule": SCENE_KEY_RULE,
            "built_sha256": built_sha, "built": BUILT, "setup_params": SETUP_PARAMS,
        },
        "batches": out,
    }


def write(doc: Mapping, root: Path, roots: Mapping[str, Path],
          batches: Sequence[tuple[str, str, str, str]] = BATCHES) -> Path:
    path = root / OUTPUT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    add_entry(root / "data/MANIFEST.json", path, repo="evidence store and the Stage 3.1 data (read-only)",
              ref=f"job.json of each run that {BUILT} lists (sha256 per file there), goal.command.speed_m_s and the "
                  "scene identifiers only",
              original_path="; ".join(f"{roots[base]}/{rel}" for _n, base, rel, _w in batches),
              extra={"exporter": "analysis/export_humanoid_speed.py"})
    return path


def main(argv: list[str] | None = None, batches: Sequence[tuple[str, str, str, str]] = BATCHES) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--store", type=Path, default=STORE_DEFAULT)
    parser.add_argument("--data", type=Path, default=DATA_DEFAULT, help="the original Stage 3.1 data")
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    roots = {"store": args.store, "data": args.data}
    try:
        doc = collect(roots, args.root, batches)
    except ExportError as error:
        print(f"export_humanoid_speed: {error}", file=sys.stderr)
        return 1
    path = write(doc, args.root, roots, batches)
    s = doc["summary"]
    print(f"export_humanoid_speed: {s['runs']} runs, {s['runs_with_commanded_humanoid']} with a commanded humanoid in "
          f"{s['scenes_with_commanded_humanoid']} scenes, {len(s['distinct_speeds'])} distinct speeds -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
