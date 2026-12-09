#!/usr/bin/env python3
"""Both spend numbers of the Stage 3.1 path: the monthly guard (DEC-43) and the one-pool guard
(US$100, 2026-10-01 .. 2026-11-10), from the same ``api-spend.jsonl`` ledger, plus spend by source.

    uv run --frozen python scripts/stage31_spend.py [--today]
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime

from scenelab.stage31.pool_guard import PooledSpendGuard


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--today", action="store_true", help="also break down today's (UTC) spend by source"
    )
    args = parser.parse_args(argv)
    guard = PooledSpendGuard.from_env()
    report = guard.summary()
    report["by_source_all"] = guard.by_source()
    if args.today:
        report["by_source_today_utc"] = guard.by_source(day=datetime.now(UTC).date())
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
