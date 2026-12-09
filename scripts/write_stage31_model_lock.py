"""Write or check config/models.stage31.lock.json."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from scenelab.paths import repo_root
from scenelab.stage31.model_lock import MODEL_LOCK_PATH, check_model_lock, write_model_lock


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--path", type=Path, default=repo_root() / MODEL_LOCK_PATH)
    args = parser.parse_args(argv)
    if args.write:
        lock = write_model_lock(args.path)
        print(lock.sha256())
        return 0
    problems = check_model_lock(args.path)
    print("\n".join(problems) if problems else "current")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
