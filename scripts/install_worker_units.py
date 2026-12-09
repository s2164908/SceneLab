"""Install the worker's systemd user units from ``deploy/systemd/`` (stage 3 S3-B06, OD-8).

User units need no elevation. The script renders each template with this checkout's path and the
``uv`` it finds, writes it to ``~/.config/systemd/user/``, creates the daemon's state directories and,
with ``--enable``, reloads the user manager and enables the units so they start at the next boot
(lingering is on). It never starts or stops a unit: starting one is a separate, booked step
(``docs/stage3/od8_unattended_settings.md``), because the worker is shared with the held-out pilot.

    uv run --frozen python scripts/install_worker_units.py --dry-run
    uv run --frozen python scripts/install_worker_units.py --enable
"""

from __future__ import annotations

import argparse
import difflib
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TEMPLATES = REPO / "deploy" / "systemd"
UNITS = (
    "scenelab-x11.service",
    "scenelab-campaign.service",
    "scenelab-integrity.service",
    "scenelab-integrity.timer",
    "scenelab-thermal.service",
    "scenelab-mirror.service",
    "scenelab-mirror.timer",
)
# Enabled for boot; the integrity and mirror services are started by their timers.
ENABLE = (
    "scenelab-x11.service",
    "scenelab-campaign.service",
    "scenelab-integrity.timer",
    "scenelab-thermal.service",
    "scenelab-mirror.timer",
)
STATE_DIRS = ("campaigns", "logs", "integrity", "recovery", "paused")


def render(name: str, checkout: Path, uv: str) -> str:
    text = (TEMPLATES / name).read_text(encoding="utf-8")
    return text.replace("@CHECKOUT@", str(checkout)).replace("@UV@", uv)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--checkout", type=Path, default=REPO, help="the checkout the units run from"
    )
    parser.add_argument("--uv", default=shutil.which("uv") or str(Path.home() / ".local/bin/uv"))
    parser.add_argument("--dest", type=Path, default=Path.home() / ".config" / "systemd" / "user")
    parser.add_argument(
        "--state", type=Path, default=Path.home() / ".local" / "state" / "scenelab" / "daemon"
    )
    parser.add_argument("--dry-run", action="store_true", help="print what would change")
    parser.add_argument("--force", action="store_true", help="replace units that differ")
    parser.add_argument("--enable", action="store_true", help="daemon-reload and enable (no start)")
    args = parser.parse_args(argv)

    checkout = args.checkout.resolve()
    if not (checkout / ".env").is_file():
        print(f"warning: {checkout}/.env is missing; the daemon reads it at start", file=sys.stderr)
    blocked = False
    for name in UNITS:
        text = render(name, checkout, args.uv)
        target = args.dest / name
        if target.is_file():
            current = target.read_text(encoding="utf-8")
            if current == text:
                print(f"unchanged {target}")
                continue
            diff = "".join(
                difflib.unified_diff(
                    current.splitlines(True), text.splitlines(True), str(target), name
                )
            )
            print(diff)
            if not args.force:
                print(f"differs   {target} (pass --force to replace)")
                blocked = True
                continue
        print(f"{'would write' if args.dry_run else 'write'} {target}")
        if not args.dry_run:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8", newline="\n")
    for sub in STATE_DIRS:
        path = args.state / sub
        print(f"{'would create' if args.dry_run else 'ensure'} {path}")
        if not args.dry_run:
            path.mkdir(parents=True, exist_ok=True)
    commands = [
        ["systemctl", "--user", "daemon-reload"],
        ["systemctl", "--user", "enable", *ENABLE],
    ]
    for command in commands:
        if args.enable and not args.dry_run and not blocked:
            print("run", " ".join(command))
            subprocess.run(command, check=True)  # a fixed argument list, never a shell
        else:
            print("next:", " ".join(command))
    return 1 if blocked else 0


if __name__ == "__main__":
    raise SystemExit(main())
