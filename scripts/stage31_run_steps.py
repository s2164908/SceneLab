#!/usr/bin/env python3
"""Run several commands one after the other as one resumable systemd unit (the Fri 6 night unit).

Each argument is one command line (shell-split, no shell).  Every step runs even if an earlier one needs
a person (exit 1: ATTENTION or an incomplete matrix; 2: invalid input), because the steps are
independent phases with their own ledgers.  The exit code keeps systemd's meaning for the whole unit:

* a step killed by a signal (crash, OOM, ``systemctl kill``): this process kills itself with the same
  signal at once, so ``Restart=on-abnormal`` restarts the unit and every step resumes from its ledger;
* otherwise 0 when every step exited 0, 2 when any step reported invalid input, else 1 (the unit stays
  down and waits for a person).

    stage31_run_steps.py "scenelab stage31 reference ..." "scenelab stage31 calibrate ..."
"""

from __future__ import annotations

import os
import shlex
import signal
import subprocess
import sys


def run_steps(steps: list[str]) -> int:
    codes: list[int] = []
    for step in steps:
        command = shlex.split(step)
        print(f"[steps] start: {step}", flush=True)
        returncode = subprocess.run(command, check=False).returncode
        print(f"[steps] exit {returncode}: {step}", flush=True)
        if returncode < 0:
            sys.stdout.flush()
            os.kill(os.getpid(), signal.Signals(-returncode))
            return 128 - returncode  # only reached if the signal is ignored
        codes.append(returncode)
    if all(code == 0 for code in codes):
        return 0
    return 2 if 2 in codes else 1


def main(argv: list[str] | None = None) -> int:
    steps = list(sys.argv[1:] if argv is None else argv)
    if not steps:
        print("usage: stage31_run_steps.py 'command one' 'command two' ...", file=sys.stderr)
        return 2
    return run_steps(steps)


if __name__ == "__main__":
    raise SystemExit(main())
