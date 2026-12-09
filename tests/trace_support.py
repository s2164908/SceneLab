"""Where tests save the traces that the plan asks them to produce.

The committed files under ``artifacts/`` are evidence. A routine test run must not rewrite them with
fresh random ids and leave the working tree dirty, so by default a trace goes to the test's scratch
directory. Set ``SCENELAB_WRITE_TRACES=1`` to refresh the committed traces on purpose, then review the
diff and commit it like any other change.
"""

from __future__ import annotations

import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
REFRESH_VARIABLE = "SCENELAB_WRITE_TRACES"


def refreshing_committed_traces() -> bool:
    return os.environ.get(REFRESH_VARIABLE) == "1"


def trace_dir(relative: str, scratch: Path) -> Path:
    """``artifacts/<relative>`` when refreshing on purpose, otherwise the same path under ``scratch``."""
    base = REPO / "artifacts" if refreshing_committed_traces() else scratch / "artifacts"
    directory = base / relative
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def trace_file(relative: str, scratch: Path) -> Path:
    """The file ``artifacts/<relative>`` (or its scratch twin); the parent directory exists."""
    path = trace_dir(str(Path(relative).parent), scratch) / Path(relative).name
    return path
