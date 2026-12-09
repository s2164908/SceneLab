"""Let lanes queued on the worker lock go first: run before each ``flock`` of a job that takes the lock repeatedly.

    uv run --frozen python scripts/worker_yield.py --lane s3-val-r7 --only-earlier

With ``--only-earlier`` (the job pattern's default, HANDOFF §4) it yields only to the ``QUEUE`` lines already in the
worker usage log when it is called, and returns once each of them has started (or is stale: the lock sat free for two
minutes); the job then writes its own ``QUEUE`` line and blocks on ``flock``, so lanes that come later yield to it.
Without it, it returns only once no other lane has an unstarted ``QUEUE`` line at all: two lanes that alternate on the
lock (each queueing while the other runs) then keep the caller waiting for ever, because a yielding job writes no
``QUEUE`` line of its own (22 Oct: the soak daemon and the yard lane held a capture job for 8 minutes until it was
stopped). The plain mode stays for a caller that must let every queued lane go first. It prints the lines it waited
for (``scenelab.ops.worker_lock.yield_to_queued``).
"""

from __future__ import annotations

import argparse

from scenelab.cli import emit
from scenelab.ops.worker_lock import yield_to_queued


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--lane", required=True, help="this job's lane token, as on its QUEUE and START lines"
    )
    parser.add_argument(
        "--only-earlier",
        action="store_true",
        help="yield only to the QUEUE lines written before this call, then return so the job can queue itself",
    )
    args = parser.parse_args(argv)
    yielded = yield_to_queued(args.lane, only_earlier=args.only_earlier)
    emit({"lane": args.lane, "only_earlier": args.only_earlier, "yielded_to": yielded})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
