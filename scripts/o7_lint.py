"""Run the frozen O7 lint suite and L-sim, print its hash, or cut its lock (S3-B36; 06 §10).

    uv run --frozen python scripts/o7_lint.py lint --spec spec.json --catalogue cat.json [--goal goal.json]
        [--path jackal=5,2:5,8:10,8]
    uv run --frozen python scripts/o7_lint.py hash          # the suite hash, and whether the lock matches
    uv run --frozen python scripts/o7_lint.py freeze --started 2026-10-22T09:50:00+11:00 ...   # once

``freeze`` writes ``config/lint_suite_v1.lock.json`` (the hash Prereg-1 item 11 cites, the rule list, the
effort log and the dependencies).  It refuses to overwrite an existing lock: a change to the suite after the
freeze is a new suite version with its own lock and a recorded reason, not an edit of this one.

**Dependencies.**  The suite hash covers ``lint.py`` and ``lsim.py`` only, but their verdicts also depend on
the v2 modules the rules take thresholds and geometry from (the capture rule that places the
shadow-reference camera, the pre-check, the registry's tolerances, ...) and on the template sources whose
constants ``lint.TEMPLATE`` copies.  The lock's ``dependencies`` block records their hashes and the capture
``rule_sha256()`` as the frozen suite ran against them; ``hash`` reports any drift from it as a WARNING
naming what changed, so a verdict that may have moved is visible.  Drift never fails ``hash``: the suite's
own hash is the only hard check.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.common import loads_strict
from scenelab.contracts.v2.capture import rule_sha256
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.eval_v2 import lint

REPO: Final = Path(__file__).resolve().parents[1]
CAP_PERSON_DAYS: Final = 2.0  # 07 S3-B36: "2 pd cap"

# The v2 modules lint.py and lsim.py read thresholds or geometry from.  Not listed: contracts.common
# (canonical JSON and hashing) and eval_v2.stats (the Wilson interval of o7_scores, not a verdict).
DEPENDENCIES: Final[tuple[str, ...]] = (
    "src/scenelab/contracts/v2/capture.py",  # the capture rule: the shadow-reference camera
    "src/scenelab/contracts/v2/catalogue.py",  # asset boxes, hinge offsets, robot footprints
    "src/scenelab/contracts/v2/common.py",  # the episode length, world and sun ids
    "src/scenelab/contracts/v2/geometry.py",  # boxes, overlaps, distances
    "src/scenelab/contracts/v2/goal.py",  # the family's shadow camera, obligations
    "src/scenelab/contracts/v2/motifs.py",  # motif member placement
    "src/scenelab/contracts/v2/precheck.py",  # the shared pre-check, corridor margin, wall pieces
    "src/scenelab/contracts/v2/scene.py",  # keyframes, shell features
    "src/scenelab/verify_v2/obligations.py",  # light and sun directions
    "src/scenelab/verify_v2/registry.py",  # LPI, foot-floor, navigation radius, arrival radius
)
# Where lint.TEMPLATE's constants come from (copied into lint.py, so a change here leaves them stale).
TEMPLATE_SOURCES: Final[tuple[str, ...]] = (
    "UnityProjectV2/Assets/SceneLabV2/Runtime/Jackal/JackalBody.cs",
    "UnityProjectV2/Assets/SceneLabV2/Runtime/Humanoid/HumanoidBody.cs",
    "UnityProjectV2/Assets/SceneLabV2/Runtime/Scene/TemplatePhysics.cs",
    "docs/stage3/assets/t8_starter_assets_licence_record.md",
)


def _path(text: str) -> tuple[str, list[tuple[float, float]]]:
    rid, _, pts = text.partition("=")
    return rid, [(float(x), float(z)) for x, z in (p.split(",") for p in pts.split(":"))]


def _lint(args: argparse.Namespace) -> int:
    spec = SceneSpec.model_validate(loads_strict(args.spec.read_bytes()))
    cat = Catalogue.model_validate(loads_strict(args.catalogue.read_bytes()))
    goal = GoalSpec.model_validate(loads_strict(args.goal.read_bytes())) if args.goal else None
    paths = dict(_path(p) for p in args.path)
    report = lint.lint_scene(spec, cat, goal, paths=paths)
    print(json.dumps(report.model_dump(mode="json"), indent=2, sort_keys=True))
    return 0


def _lock() -> dict[str, Any] | None:
    path = REPO / lint.LOCK_PATH
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _sha(rel: str) -> str:
    return hashlib.sha256((REPO / rel).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def dependencies() -> dict[str, Any]:
    """The dependencies as they are now: the capture rule's hash and each file's (LF-normalised)."""
    return {
        "capture_rule_sha256": rule_sha256(),
        "files": {
            rel: _sha(rel) if (REPO / rel).is_file() else None
            for rel in (*DEPENDENCIES, *TEMPLATE_SOURCES)
        },
    }


def dependency_drift(recorded: dict[str, Any] | None, now: dict[str, Any]) -> list[str]:
    """What differs between the lock's dependencies and ``now``, one line each."""
    if not recorded:
        return ["the lock records no dependencies"]
    out = []
    if recorded.get("capture_rule_sha256") != now["capture_rule_sha256"]:
        out.append(
            f"capture rule_sha256 {recorded.get('capture_rule_sha256')} -> "
            f"{now['capture_rule_sha256']} (the shadow-reference camera may stand elsewhere)"
        )
    before: dict[str, str | None] = recorded.get("files", {})
    for rel in sorted(set(before) | set(now["files"])):
        a, b = before.get(rel), now["files"].get(rel)
        if rel not in before:
            out.append(f"{rel} is a dependency the lock does not record")
        elif b is None:
            out.append(f"{rel} is missing")
        elif a != b:
            out.append(f"{rel} changed since the freeze")
    return out


def _hash(_: argparse.Namespace) -> int:
    lock = _lock()
    now = lint.suite_sha256()
    matches = lock is not None and lock["sha256"] == now
    drift = dependency_drift(lock.get("dependencies") if lock else None, dependencies())
    print(
        json.dumps(
            {
                "suite": lint.SUITE_ID,
                "sha256": now,
                "lock_matches": matches,
                "dependency_drift": drift,
            }
        )
    )
    for line in drift:
        print(
            f"WARNING: {line}; the suite's verdicts may differ from the frozen run's",
            file=sys.stderr,
        )
    return 0 if matches else 1


def _freeze(args: argparse.Namespace) -> int:
    path = REPO / lint.LOCK_PATH
    if path.exists():
        print(
            f"{lint.LOCK_PATH} exists: a changed suite is a new version, not a new lock",
            file=sys.stderr,
        )
        return 1
    started = datetime.fromisoformat(args.started)
    frozen = datetime.fromisoformat(args.frozen) if args.frozen else datetime.now(started.tzinfo)
    hours = round((frozen - started).total_seconds() / 3600, 2)
    body = {
        "schema_version": "1.0",
        "suite": lint.SUITE_ID,
        "sha256": lint.suite_sha256(),
        "files": lint.suite_files(),
        "rules": [r.rule_id for r in lint.RULES],
        "dependencies": {"recorded_at": "the freeze", **dependencies()},
        "caught_reading": "any error finding (LintReport.caught)",
        "frozen": frozen.isoformat(timespec="minutes"),
        "effort": {
            "cap_person_days": CAP_PERSON_DAYS,
            "author": args.author,
            "started": started.isoformat(timespec="minutes"),
            "frozen": frozen.isoformat(timespec="minutes"),
            "wall_hours": hours,
            "note": args.note,
        },
    }
    path.write_text(json.dumps(body, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {"wrote": lint.LOCK_PATH.as_posix(), "sha256": body["sha256"], "wall_hours": hours}
        )
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("lint", help="lint one SceneSpec v2")
    p.add_argument("--spec", type=Path, required=True)
    p.add_argument("--catalogue", type=Path, required=True)
    p.add_argument("--goal", type=Path, default=None)
    p.add_argument("--path", action="append", default=[], help="robot=x,z:x,z:... (a t = 0 path)")
    p.set_defaults(fn=_lint)
    h = sub.add_parser(
        "hash",
        help="print the suite hash; exit 1 unless the lock matches it; warn on dependency drift",
    )
    h.set_defaults(fn=_hash)
    f = sub.add_parser("freeze", help="write the lock (once)")
    f.add_argument("--started", required=True, help="ISO time the work started")
    f.add_argument("--frozen", default=None, help="ISO time of the freeze (default: now)")
    f.add_argument("--author", required=True)
    f.add_argument("--note", required=True)
    f.set_defaults(fn=_freeze)
    args = parser.parse_args(argv)
    return int(args.fn(args))


if __name__ == "__main__":
    sys.exit(main())
