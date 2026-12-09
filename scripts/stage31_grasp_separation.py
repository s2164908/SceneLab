#!/usr/bin/env python3
"""Pad separations at the grasp joint's creation, from the raw rows (manager, 29 Oct).

    python3 scripts/stage31_grasp_separation.py BUNDLE_DIR [BUNDLE_DIR ...]

For each bundle with a grasp joint created after t = 0: the object, the creation time, and per hand
the begin time and the separation_m of the row nearest the creation (the latest begin/persist row at
or before it), with the verdict against `grasp_contact_max_separation_m`.  Reads contacts.jsonl and
joint_events.jsonl only; nothing is taken from Unity's own summaries.
"""

from __future__ import annotations

import sys
from pathlib import Path

from scenelab.verify_v3.contacts import ContactStream
from scenelab.verify_v3.grasp_contact import grasp_separation
from scenelab.verify_v3.joint import CONTACT_SLACK_S, JointEvents
from scenelab.verify_v3.predicates import _pad_rows


def _fmt(value: float | None) -> str:
    return "unlogged" if value is None else f"{value * 1000:.1f} mm"


def report(bundle: Path) -> str:
    events = JointEvents.parse(bundle / "joint_events.jsonl")
    contacts = ContactStream.parse(bundle / "contacts.jsonl")
    lines = [bundle.name]
    for object_id in sorted({event.object_id for event in events.events}):
        windows = [window for window in events.windows(object_id) if window[0] > 0]
        if not windows:
            lines.append(f"  {object_id}: no grasp joint created after t = 0")
            continue
        created_t = windows[0][0]
        left, right = _pad_rows(contacts, object_id)
        result = grasp_separation(left, right, created_t, CONTACT_SLACK_S)
        begins = {
            side: next((row.t for row in rows if row.event == "begin"), None)
            for side, rows in (("left", left), ("right", right))
        }
        verdict = "OK" if result.within_limit else "FAILS"
        lines.append(
            f"  {object_id}: joint created t={created_t:.2f}  left {_fmt(result.left_m)} "
            f"(begin {begins['left']})  right {_fmt(result.right_m)} (begin {begins['right']})  "
            f"limit {result.limit_m * 1000:.1f} mm  {verdict}"
        )
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    for arg in argv:
        print(report(Path(arg)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
