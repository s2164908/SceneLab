"""``python -m scenelab.ops.queue_token <pid>``: print ``pid=<pid>:<start time>`` for a bash job's ``QUEUE`` line.

The lanes' job scripts write their own ``QUEUE`` lines (HANDOFF §4).  With this token at the end, read from ``/proc``
exactly as ``ops.worker_lock`` reads it, a line whose script is killed outright goes stale at once
(``worker_lock.owner_gone``) instead of stalling every ``--only-earlier`` yield.  The script passes its own pid
(``$$``), the process that waits on ``flock``.  Nothing is printed where ``/proc`` is absent, and the line then keeps
the other stale rules.
"""

from __future__ import annotations

import sys

from scenelab.ops.worker_lock import process_token


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or not args[0].isdigit():
        print("usage: python -m scenelab.ops.queue_token <pid>", file=sys.stderr)
        return 2
    token = process_token(int(args[0]))
    if token:
        print(token)
    return 0


if __name__ == "__main__":
    sys.exit(main())
