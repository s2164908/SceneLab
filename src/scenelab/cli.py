"""SceneLab operator CLI.

``main(argv) -> int`` returns 0 only when the command's stated assertion passes, 2 for invalid
input and 1 for an execution or gate failure.  Commands live in ``scenelab.commands.*``; each
module registers its :class:`Command` objects on import, and ``main`` imports every module in that
package.  A command therefore exists exactly when its owning task has been implemented, and a
module that fails to import is reported rather than silently hiding its commands.
"""

from __future__ import annotations

import argparse
import importlib
import json
import pkgutil
import sys
import traceback
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from scenelab import __version__
from scenelab.contracts.errors import SceneLabError, SpecInvalidError

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_INVALID = 2


@dataclass(frozen=True)
class Command:
    name: str
    help: str
    configure: Callable[[argparse.ArgumentParser], None]
    run: Callable[[argparse.Namespace], int]


_REGISTRY: dict[str, Command] = {}
_BROKEN: dict[str, str] = {}
_DISCOVERED = False


def register(command: Command) -> Command:
    existing = _REGISTRY.get(command.name)
    if existing is not None and existing is not command:
        raise ValueError(f"command {command.name!r} is already registered")
    _REGISTRY[command.name] = command
    return command


def discover_commands(*, force: bool = False) -> dict[str, Command]:
    global _DISCOVERED
    if _DISCOVERED and not force:
        return _REGISTRY
    import scenelab.commands as package

    for info in pkgutil.iter_modules(package.__path__):
        name = f"{package.__name__}.{info.name}"
        try:
            importlib.import_module(name)
        except Exception as exc:  # report, never hide
            _BROKEN[name] = f"{type(exc).__name__}: {exc}"
    _DISCOVERED = True
    return _REGISTRY


def build_parser() -> argparse.ArgumentParser:
    commands = discover_commands()
    parser = argparse.ArgumentParser(
        prog="scenelab",
        description="SceneLab research prototype operator commands.",
        epilog=(
            "unavailable command modules: "
            + "; ".join(f"{m} ({why})" for m, why in sorted(_BROKEN.items()))
            if _BROKEN
            else None
        ),
    )
    parser.add_argument("--version", action="version", version=f"scenelab {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    for name in sorted(commands):
        cmd = commands[name]
        sp = sub.add_parser(name, help=cmd.help, description=cmd.help)
        cmd.configure(sp)
        sp.set_defaults(_command=cmd)
    return parser


def emit(obj: Any, *, stream: Any = None) -> None:
    """Print a JSON-compatible object (models are dumped in JSON mode)."""
    if hasattr(obj, "model_dump"):
        obj = obj.model_dump(mode="json")
    print(json.dumps(obj, indent=2, sort_keys=True, default=str), file=stream or sys.stdout)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:  # argparse exits 0 for --help/--version and 2 for bad usage
        code = exc.code
        return code if isinstance(code, int) else EXIT_INVALID
    command: Command | None = getattr(args, "_command", None)
    if command is None:
        parser.print_help(sys.stderr)
        return EXIT_INVALID
    try:
        return int(command.run(args))
    except SpecInvalidError as exc:
        emit(exc.to_envelope(uuid.uuid4().hex[:16]), stream=sys.stderr)
        return EXIT_INVALID
    except SceneLabError as exc:
        emit(exc.to_envelope(uuid.uuid4().hex[:16]), stream=sys.stderr)
        return EXIT_FAILURE
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return EXIT_FAILURE
    except Exception:
        traceback.print_exc()
        return EXIT_FAILURE


if __name__ == "__main__":
    raise SystemExit(main())
