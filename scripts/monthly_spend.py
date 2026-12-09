"""The API spend guard's state (DEC-43): this BILLING CYCLE's spend against the cap.

The cycle runs from the 17th to the 16th (``SCENELAB_BILLING_CYCLE_DAY``, default 17), so on 1 November the
spend of 17 October onward still counts.

    uv run --frozen --env-file <repo>/.env python scripts/monthly_spend.py            # the current cycle
    uv run --frozen --env-file <repo>/.env python scripts/monthly_spend.py --cycle 2026-10-17
    uv run --frozen --env-file <repo>/.env python scripts/monthly_spend.py --month 2026-10   # = the cycle starting 2026-10-17
    uv run --frozen --env-file <repo>/.env python scripts/monthly_spend.py \\
        --external 1.31 --note "held-out pilot, last block (DeepSeek, pinned code)"

``--external`` records spend made outside the guard (code that predates it, another account) so the
cycle's total stays the whole API spend.  Reads only the guard's own ledger; never a provider.
"""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal

from scenelab.models.monthly_budget import MonthlySpendGuard


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--cycle",
        help="a billing cycle: its start date YYYY-MM-DD (any date in it works); default now",
    )
    parser.add_argument(
        "--month", help="legacy YYYY-MM: the cycle that starts on the cycle day of that month"
    )
    parser.add_argument("--external", type=Decimal, help="record spend made outside the guard")
    parser.add_argument("--note", default="", help="what the external spend was")
    args = parser.parse_args(argv)
    if args.cycle and args.month:
        parser.error("give --cycle or --month, not both")
    period = args.cycle or args.month
    guard = MonthlySpendGuard.from_env()
    if args.external is not None:
        if args.external <= 0 or not args.note.strip():
            parser.error("--external needs a positive amount and a --note")
        guard.record_external(args.external, note=args.note, month=period)
    print(json.dumps(guard.summary(period), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
