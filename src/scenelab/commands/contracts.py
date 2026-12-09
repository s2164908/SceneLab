"""``scenelab export-schemas``: publish or check schemas v1, v2 and v3."""

from __future__ import annotations

import argparse
from pathlib import Path

from scenelab.cli import EXIT_FAILURE, EXIT_OK, Command, emit, register


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--out", type=Path, default=None, help="output directory (default schemas/v1)"
    )
    parser.add_argument(
        "--out-v2", type=Path, default=None, help="output directory for v2 (default schemas/v2)"
    )
    parser.add_argument(
        "--out-v3", type=Path, default=None, help="output directory for v3 (default schemas/v3)"
    )
    parser.add_argument("--check", action="store_true", help="fail if committed schemas are stale")


def _run(args: argparse.Namespace) -> int:
    from scenelab.contracts.schema_export import check_schemas_current, export_schemas
    from scenelab.contracts.v2.schema_export import check_schemas_v2_current, export_schemas_v2
    from scenelab.contracts.v3.schema_export import (
        check_schemas_v3_current,
        export_schemas_v3,
    )

    if args.check:
        stale = (
            check_schemas_current(args.out)
            + check_schemas_v2_current(args.out_v2)
            + check_schemas_v3_current(args.out_v3)
        )
        emit({"stale": stale})
        return EXIT_FAILURE if stale else EXIT_OK
    hashes = export_schemas(args.out)
    hashes_v2 = export_schemas_v2(args.out_v2)
    hashes_v3 = export_schemas_v3(args.out_v3)
    emit(
        {
            "schemas": len(hashes) - 1,
            "set_sha256": hashes["__set__"],
            "schemas_v2": len(hashes_v2) - 1,
            "set_sha256_v2": hashes_v2["__set__"],
            "schemas_v3": len(hashes_v3) - 1,
            "set_sha256_v3": hashes_v3["__set__"],
        }
    )
    return EXIT_OK


register(
    Command(
        "export-schemas",
        "Write schemas/v1/*.json, schemas/v2/*.json and schemas/v3/*.json.",
        _configure,
        _run,
    )
)
