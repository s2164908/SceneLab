"""Build, verify, unblind and audit agent-rater packages (DEC-31, docs/stage3/agent_raters.md).

    uv run --frozen python scripts/rater_package.py build --items items.json --role RA \
        --item-set session1-a --seed RA-session1 --instructions rater_instructions.md \
        --field collision --field comment --out /data/scenelab-raters/RA-session1/package \
        --key /data/scenelab-raters/keys/RA-session1.json
    uv run --frozen python scripts/rater_package.py verify <package>
    uv run --frozen python scripts/rater_package.py unblind <package> --key <key> [--optional comment]
    uv run --frozen python scripts/rater_package.py audit <package> --transcript <exported transcript>

``items.json`` is a list of ``{"key": ..., "files": [...], "captions": [...], "text": ...}``; ``files``
are copied under neutral names, and only ``key`` (kept in the key file) may identify the item.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scenelab.eval.rater_package import (
    RatingItem,
    audit_transcript,
    build_package,
    load_form,
    unblind,
    verify_package,
)


def _items(path: Path) -> list[RatingItem]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [
        RatingItem(
            key=entry["key"],
            files=[Path(name) for name in entry.get("files", [])],
            captions=list(entry.get("captions", [])),
            text=entry.get("text"),
        )
        for entry in raw
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build")
    build.add_argument("--items", type=Path, required=True)
    build.add_argument("--role", required=True)
    build.add_argument("--item-set", required=True)
    build.add_argument("--seed", required=True)
    build.add_argument("--instructions", type=Path, required=True)
    build.add_argument("--field", action="append", required=True, dest="fields")
    build.add_argument("--out", type=Path, required=True)
    build.add_argument("--key", type=Path, required=True)
    verify = sub.add_parser("verify")
    verify.add_argument("package", type=Path)
    unblind_cmd = sub.add_parser("unblind")
    unblind_cmd.add_argument("package", type=Path)
    unblind_cmd.add_argument("--key", type=Path, required=True)
    unblind_cmd.add_argument("--optional", action="append", default=[])
    audit = sub.add_parser("audit")
    audit.add_argument("package", type=Path)
    audit.add_argument("--transcript", type=Path, required=True)
    audit.add_argument("--allow-web", action="store_true")
    args = parser.parse_args(argv)

    if args.command == "build":
        manifest = build_package(
            _items(args.items),
            role=args.role,
            item_set=args.item_set,
            seed=args.seed,
            instructions=args.instructions,
            form_fields=args.fields,
            package_dir=args.out,
            key_path=args.key,
        )
        print(json.dumps({"items": len(manifest["items"]), "package": str(args.out)}))
        return 0
    if args.command == "verify":
        problems = verify_package(args.package)
        print(json.dumps({"ok": not problems, "problems": problems}, indent=2))
        return 0 if not problems else 1
    if args.command == "unblind":
        rows = unblind(load_form(args.package, optional=args.optional), args.key)
        print(json.dumps(rows, indent=2))
        return 0
    result = audit_transcript(
        args.transcript.read_text(encoding="utf-8"), args.package, allow_web=args.allow_web
    )
    print(
        json.dumps(
            {
                "clean": result.clean,
                "outside_paths": result.outside_paths,
                "web_access": result.web_access,
            },
            indent=2,
        )
    )
    return 0 if result.clean else 1


if __name__ == "__main__":
    sys.exit(main())
