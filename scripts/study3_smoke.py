"""Smoke builds of Study 3b pool fragments on the real Unity worker (03 §12: "every fragment passes the
SceneSpec v2 validator and one smoke build"; S3-B37).

    uv run --frozen python scripts/study3_smoke.py --family street_yard_v1 --sample 4 --out var/study3-smoke/yard-r1

Each fragment's carrier scene (its family's reference scene with the fragment and the reference robot at the
recorded spot; ``templates_v2.extractor.carrier_doc``) is built by ``scripts/unity_v2_suite.py`` without
PlayMode: the build, the named EditMode tests and the DTO round trip.  Each job yields to queued lanes and then
takes the worker lock (runbook rule 3).  ``smoke.json`` lists every fragment's outcome.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

from scenelab.contracts.common import canonical_json_bytes
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.validate import validate_root
from scenelab.ops.worker_lock import worker_lock, yield_to_queued
from scenelab.paths import repo_root
from scenelab.runs_v2.unity_exec import _editmode_passed, run_suite_subprocess
from scenelab.templates_v2.extractor import carrier_doc
from scenelab.templates_v2.pool import Pool, pool_path

REPO = repo_root()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--family", choices=("apartment_v1", "street_yard_v1"), required=True)
    parser.add_argument("--sample", type=int, default=4, help="fragments drawn at random (seeded)")
    parser.add_argument("--seed", type=int, default=20261022)
    parser.add_argument(
        "--ids", nargs="*", default=None, help="these fragments instead of a sample"
    )
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--lane", default="s3-b37")
    args = parser.parse_args(argv)
    if args.out.exists() and any(args.out.iterdir()):
        parser.error(f"{args.out} is not empty")
    args.out.mkdir(parents=True, exist_ok=True)
    base = REPO / "catalogue" / args.family
    catalogue_path = base / "catalogue.json"
    catalogue = Catalogue.model_validate_json(catalogue_path.read_bytes())
    reference = SceneSpec.model_validate_json((base / "reference" / "scene.json").read_bytes())
    goal_path = base / "reference" / "goal.json"
    pool = Pool.load(pool_path(args.family))
    ids = args.ids or sorted(random.Random(args.seed).sample(sorted(pool.fragments), args.sample))
    results = []
    for eid in ids:
        frag, rec = pool.fragments[eid], pool.records[eid]
        doc = carrier_doc(
            frag.model_dump(mode="json"), reference, (rec.carrier_spot.x, rec.carrier_spot.z)
        )
        spec = validate_root(doc, catalogue=catalogue).spec
        job = args.out / eid
        job.mkdir()
        spec_path = job / "spec.json"
        spec_path.write_bytes(canonical_json_bytes(spec.model_dump(mode="json")))
        yield_to_queued(args.lane, only_earlier=True)
        with worker_lock(args.lane, f"smoke-{eid}") as hold:
            started = time.monotonic()
            rc = run_suite_subprocess_no_playmode(spec_path, catalogue_path, goal_path, job / "job")
            hold.rc = rc
        summary_path = job / "job" / "summary.json"
        summary = json.loads(summary_path.read_text()) if summary_path.is_file() else {}
        results.append(
            {
                "exemplar_id": eid,
                "fragment_sha256": rec.fragment_sha256,
                "spec_sha256": spec.sha256(),
                "exit_code": rc,
                "build_success": summary.get("build_success") is True,
                "editmode_passed": _editmode_passed(summary),
                "dto_roundtrip_byte_identical": summary.get("dto_roundtrip_byte_identical"),
                "passed": summary.get("passed") is True,
                "worker_seconds": round(time.monotonic() - started, 1),
                "failed_tests": (summary.get("editmode") or {}).get("failed", []),
            }
        )
        print(json.dumps(results[-1]), flush=True)
    (args.out / "smoke.json").write_text(
        json.dumps(
            {"family": args.family, "pool_sha256": pool.sha256, "results": results}, indent=1
        )
        + "\n"
    )
    return 0 if all(r["passed"] for r in results) else 1


def run_suite_subprocess_no_playmode(spec: Path, catalogue: Path, goal: Path, out: Path) -> int:
    """``scripts/unity_v2_suite.py`` (build and EditMode, no PlayMode) on the worker's display."""
    import os
    import subprocess

    env = {**os.environ, "DISPLAY": ":2", "XAUTHORITY": str(Path.home() / ".Xauthority")}
    cmd = [
        "uv",
        "run",
        "--frozen",
        "python",
        "scripts/unity_v2_suite.py",
        "--spec",
        str(spec),
        "--catalogue",
        str(catalogue),
        "--goal",
        str(goal),
        "--out",
        str(out),
    ]
    return subprocess.run(cmd, cwd=REPO, env=env, check=False).returncode


if __name__ == "__main__":
    _ = run_suite_subprocess  # the PlayMode variant the dev runs use; smoke builds stop before it
    sys.exit(main())
