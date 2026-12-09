"""``scenelab verify-release``: resolve every reference in a release manifest (plan T20).

Exit 0 means no check failed. Unexecuted checks (a colleague's clean replay, the human calibration
that freezes V, real demonstrations) are listed as incomplete markers instead of passing; add
``--require-complete`` to fail on any of them, which is what a tagged release needs.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--manifest", type=Path, default=Path("artifacts/release-v1.json"))
    parser.add_argument(
        "--root", type=Path, default=None, help="repository root (default: this one)"
    )
    parser.add_argument(
        "--fetch-assets",
        action="store_true",
        help="first restore each published demonstration bundle from its GitHub release asset "
        "(DEC-13), checking it against the pinned sha256",
    )
    parser.add_argument(
        "--require-complete",
        action="store_true",
        help="fail while any incomplete marker remains (needed before tagging a release)",
    )


def _run(args: argparse.Namespace) -> int:
    from pydantic import ValidationError

    from scenelab.eval.release import REPO, load_manifest, verify_release

    try:
        manifest = load_manifest(args.manifest)
    except (OSError, ValueError, ValidationError) as exc:
        emit({"error": f"invalid release manifest {args.manifest}: {exc}"})
        return EXIT_INVALID
    root = args.root or REPO
    problems: list[str] = []
    if args.fetch_assets:
        from scenelab.eval.release_assets import fetch_demonstrations

        problems = fetch_demonstrations(manifest.demonstrations, root)
    result = verify_release(manifest, root, require_complete=args.require_complete)
    payload = result.as_dict()
    if problems:
        payload["asset_problems"] = problems
    emit(payload)
    if problems:
        return EXIT_FAILURE
    return EXIT_OK if result.ok else EXIT_FAILURE


register(
    Command(
        "verify-release",
        "Verify a release manifest: hashes resolve, bundles verify, no credential is exported, the "
        "limitations and procedures are documented; unexecuted checks stay listed as incomplete (T20).",
        _configure,
        _run,
    )
)
