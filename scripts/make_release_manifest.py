"""Assemble artifacts/release-v1.json from the repository as it is now (plan T20).

The manifest lists what exists and carries an explicit incomplete marker for every check that has not
been executed. ``scenelab verify-release`` then decides whether it holds; building a manifest never
makes a release.

    uv run --frozen python scripts/make_release_manifest.py [--demonstration NAME=BUNDLE_DIR ...]
        [--publish NAME=TAG ...] [--rubric-sha256 HEX --calibration-sha256 HEX]

``--publish NAME=TAG`` (DEC-13) packs demonstration NAME's bundle into
``artifacts/release-assets/NAME.tar.gz`` (git-ignored) and pins that archive's sha256 in the manifest
as an asset of release TAG. The script prints the upload command; uploading is the operator's step.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scenelab.agents.visual_gate import FROZEN_CALIBRATION_SHA256, FROZEN_RUBRIC_SHA256
from scenelab.eval.release import (
    REPO,
    Demonstration,
    Incomplete,
    build_manifest,
    dump_manifest,
)
from scenelab.eval.release_assets import ReleaseAsset, pack_bundle

ASSET_DIR = REPO / "artifacts" / "release-assets"

DEFAULT_SMOKE = ["artifacts/handoffs/H1a-s0-smoke-r6.json"]
DEFAULT_REFERENCES = ["artifacts/handoffs/H2a-execution-reference-r4.json"]
DEFAULT_EVALUATION = [
    "artifacts/engineering-v1/summary.json",  # the real 24-run Unity A/B (2026-10-06/07)
    "artifacts/engineering-v1-offline/summary.json",  # the simulated mechanism demo
]
# Accepted real demonstrations (X2), each pinned to its bundle hash and to the release asset that
# publishes it (DEC-13), so every rebuild keeps listing them; verify-release --fetch-assets restores
# the bundle on a clone that does not hold it. --demonstration adds more for one build.
DEFAULT_DEMONSTRATIONS: list[Demonstration] = [
    Demonstration(
        name="x2-geometry-short-pipe",
        bundle_path="artifacts/x2-repairs-r1/bundles/bba897c7-8268-451c-9227-02c7ab0e85ee",
        bundle_sha256="6e53d01cb9100026fb2b5f75c0e3785d8ee3a10ccea99d9ad9298ce1df041e0e",
        defect_class="geometry_short_pipe",
        asset=ReleaseAsset(
            tag="demonstrations-v1",
            name="x2-geometry-short-pipe.tar.gz",
            sha256="3991c6d349ae3b20e9b1cb9218c67de252bcbffbc34c518214ffcdadcf7c653c",
        ),
    ),
]

# The frozen visual gate's rubric and calibration hashes (X1, frozen 2026-10-14): the hashes every real
# run is judged with (agents/visual_gate.py); tests/eval/test_release.py fails if they part.
FROZEN_V_RUBRIC_SHA256: str | None = FROZEN_RUBRIC_SHA256
FROZEN_V_CALIBRATION_SHA256: str | None = FROZEN_CALIBRATION_SHA256

# Checks that this repository has not executed; each stays listed until a real run replaces it.
STANDING_INCOMPLETE = [
    # DEC-23: X5 holds with an AI agent's replay; the marker stays until a person replays it.
    Incomplete(
        check="colleague_replay",
        reason="X5 is met by an AI agent's clean-clone replay (artifacts/x5-rehearsal-2026-10-14/), accepted by the operator under DEC-23, not by a second person: a replay by a person would remove this marker",
    ),
    Incomplete(
        check="held_out_pilot",
        reason="the held-out set is frozen (benchmarks/heldout_v1.lock.json) and the full 180-run A-F pilot is opted in for stage 3 (DEC-24), but it has not run",
    ),
    Incomplete(
        check="extension_containment",
        reason="generated C# stays disabled until the containment probes pass; the operator grants elevation for them in stage 3 (DEC-26)",
    ),
    # DEC-17: V is frozen, but against agent ratings; the marker stays until people rate the set.
    Incomplete(
        check="human_calibration",
        reason="V is frozen from two independent AI agent raters (DEC-17), not human raters: no person has rated the calibration set, so V is calibrated against model judgement; stage 3 keeps this V (DEC-25)",
    ),
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default="0.1.0-research-prototype")
    parser.add_argument("--out", type=Path, default=REPO / "artifacts" / "release-v1.json")
    parser.add_argument(
        "--demonstration",
        action="append",
        default=[],
        metavar="NAME=BUNDLE_DIR",
        help="an accepted demonstration (a verified bundle directory inside the repository)",
    )
    parser.add_argument(
        "--publish",
        action="append",
        default=[],
        metavar="NAME=TAG",
        help="pack demonstration NAME as a release asset of TAG and pin its sha256 (DEC-13)",
    )
    parser.add_argument(
        "--rubric-sha256",
        default=FROZEN_V_RUBRIC_SHA256,
        help="the frozen V rubric hash (default: FROZEN_V_RUBRIC_SHA256, unset until X1)",
    )
    parser.add_argument(
        "--calibration-sha256",
        default=FROZEN_V_CALIBRATION_SHA256,
        help="the frozen V calibration hash (default: FROZEN_V_CALIBRATION_SHA256, unset until X1)",
    )
    args = parser.parse_args(argv)
    tags = dict(item.partition("=")[::2] for item in args.publish)
    demonstrations: list[Demonstration] = list(DEFAULT_DEMONSTRATIONS)
    for item in args.demonstration:
        name, _, relative = item.partition("=")
        listing = json.loads((REPO / relative / "bundle.json").read_text(encoding="utf-8"))
        asset = None
        if name in tags:
            archive = ASSET_DIR / f"{name}.tar.gz"
            asset = ReleaseAsset(
                tag=tags.pop(name), name=archive.name, sha256=pack_bundle(REPO / relative, archive)
            )
            print(f"upload: gh release upload {asset.tag} {archive.relative_to(REPO).as_posix()}")
        demonstrations.append(
            Demonstration(
                name=name,
                bundle_path=relative,
                bundle_sha256=listing["bundle_sha256"],
                asset=asset,
            )
        )
    if tags:
        parser.error(f"--publish names no --demonstration: {', '.join(sorted(tags))}")
    manifest = build_manifest(
        REPO,
        version=args.version,
        demonstrations=demonstrations,
        smoke=DEFAULT_SMOKE,
        references=DEFAULT_REFERENCES,
        evaluation_outputs=DEFAULT_EVALUATION,
        incomplete=list(STANDING_INCOMPLETE),
        rubric_sha256=args.rubric_sha256,
        calibration_sha256=args.calibration_sha256,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(dump_manifest(manifest), encoding="utf-8", newline="\n")
    print(args.out.relative_to(REPO) if args.out.is_relative_to(REPO) else args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
