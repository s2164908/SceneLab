#!/usr/bin/env python3
"""Write the pilot's booked worker hours (S3-B42 (c)) as explicit intervals for scripts/admit_pilot.py.

The booking (00 s4, 07 s5): the carry-over window from the admission time to the end of the Sun 25 Oct
night (Mon 26 Oct 07:00), then the W0-W4 nights 19:00-07:00 up to the night of Thu 26 Nov, less the
nights other work books (the G1b soak night, E2 capture nights).
"""

import json
import sys
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Australia/Sydney")
start = datetime.fromisoformat(sys.argv[1]).astimezone(TZ).replace(second=0, microsecond=0)
out = sys.argv[2]
excluded_nights = {
    date(2026, 11, 12): "G1b night soak (W2; the plan's G1b is Fri 13 Nov; E1 books the night)"
}

intervals = [
    {
        "start": start.isoformat(),
        "end": datetime(2026, 10, 26, 7, 0, tzinfo=TZ).isoformat(),
        "label": "carry-over window from the admission (DEC-28), through the night of Sun 25 Oct",
    }
]
night = date(2026, 10, 26)
while night <= date(2026, 11, 26):
    begin = datetime(night.year, night.month, night.day, 19, 0, tzinfo=TZ)
    intervals.append(
        {
            "start": begin.isoformat(),
            "end": (begin + timedelta(hours=12)).isoformat(),
            "label": f"W0-W4 night of {night.strftime('%a %d %b')}",
        }
    )
    night += timedelta(days=1)
excluded = [
    {
        "start": datetime(d.year, d.month, d.day, 19, 0, tzinfo=TZ).isoformat(),
        "end": (
            datetime(d.year, d.month, d.day, 19, 0, tzinfo=TZ) + timedelta(hours=12)
        ).isoformat(),
        "reason": reason,
    }
    for d, reason in sorted(excluded_nights.items())
]
booking = {
    "schema_version": "1.0",
    "timezone": "Australia/Sydney",
    "rule": (
        "00_stage2_reconciliation.md s4 and 07 s5: the carry-over window Fri 16 to Sun 25 Oct from the "
        "admission time, then W0-W4 nights 19:00-07:00 with the last on Thu 26 Nov, never the G1b soak "
        "night or a night E2 books for captures (none booked at the admission), never from Mon 30 Nov"
    ),
    "intervals": intervals,
    "excluded": excluded,
}
with open(out, "w", encoding="utf-8", newline="\n") as handle:
    handle.write(json.dumps(booking, indent=2) + "\n")
print(out, len(intervals), "intervals", len(excluded), "excluded")
