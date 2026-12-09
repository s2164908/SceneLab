"""Stop a POSIX launch's process group when its supervisor dies without cleaning up (T00, WS2).

``runtime._run_owned_process`` starts every POSIX launch in a new session and stops that group with
``killpg`` from a ``finally`` block. A supervisor that is killed outright (``SIGKILL``, the OOM
killer) or by a ``SIGTERM`` it does not handle never runs that block, so the editor and its children
would keep the licence and the GPU. A Windows Job Object covers this case by closing its handle
(``windows_job``); on POSIX this guard does.

The supervisor starts one guard beside each launch, in a session of its own (so neither the launch's
group stop nor a signal to the supervisor's group reaches it), and alone holds the write end of the
guard's standard input. The guard reports :data:`READY` on its standard output before it waits, and
the supervisor refuses to go on with an unguarded launch without it. Then:

* :data:`RELEASED` and then end of input means the supervisor stopped the group itself: the guard
  exits;
* end of input without it means the supervisor died and the kernel closed its descriptors: the guard
  sends the group ``SIGTERM``, waits a bounded grace period, sends ``SIGKILL`` and exits.

The supervisor runs it as ``python -I <path of this file> <process group id>``, the file it imported
itself, and it uses only the standard library. On Windows the module imports but refuses to run.
"""

from __future__ import annotations

import os
import signal
import sys
import time
from contextlib import suppress

READY = b"ready\n"
RELEASED = b"released\n"
GRACE_SECONDS = 2.0


if sys.platform != "win32":

    def _group_exists(group: int) -> bool:
        try:
            os.killpg(group, 0)
        except OSError:
            return False
        return True

    def stop_group(group: int, *, grace_s: float = GRACE_SECONDS) -> None:
        """``SIGTERM`` to the group, a bounded grace period, then ``SIGKILL``."""
        try:
            os.killpg(group, signal.SIGTERM)
        except OSError:  # the group is already gone
            return
        deadline = time.monotonic() + grace_s
        while time.monotonic() < deadline and _group_exists(group):
            time.sleep(0.05)
        try:
            os.killpg(group, signal.SIGKILL)
        except OSError:
            return

    def main(argv: list[str]) -> int:
        group = int(argv[0])
        with suppress(OSError):  # a supervisor that has already died cannot read it
            sys.stdout.buffer.write(READY)
            sys.stdout.buffer.flush()
        if sys.stdin.buffer.read() != RELEASED:
            stop_group(group)
        return 0

else:

    def main(argv: list[str]) -> int:
        raise OSError("POSIX process groups do not exist on Windows; use the Job Object supervisor")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
