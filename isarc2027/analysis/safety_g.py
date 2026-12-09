"""Access to Lane G's two safety-grading scripts as vendored in ``tools/safety_g/``.

``tools/safety_g/envelope_check.py`` and ``tools/safety_g/grade_existing.py`` are byte copies (sha256 in
``ORIGINAL_SHA256``, WP5-safety-v3 section 0) of the scripts in ``/mnt/cold/scenelab-isarc27/safety-review/tools/``
plus the switches of WP5-safety-v3 section 2 (``--params``, ``--out-dir``, two optional keys that default to the
original behaviour); the decision logic is the original's.  Only the copies in this repository are ever loaded.
"""

from __future__ import annotations

import importlib.util
import json
import os
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import Final

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
TOOLS_DIR: Final = REPO_ROOT / "tools" / "safety_g"
ENVELOPE_TOOL: Final = "envelope_check.py"
GRADER_TOOL: Final = "grade_existing.py"
RUNS: Final = 26  # capability 8/9 runs with a selected execution: what envelope_check.py reads
ORIGINAL_SHA256: Final = {
    ENVELOPE_TOOL: "0aab22f12b6e85186ec415e8fd25b921c01e9c086af21745c479de41e7bc12e5",
    GRADER_TOOL: "ad9351decc409ad9c05eb98203d890bf65ae88cbaef0d0575fec7b0548929dbd",
}


def evidence_problem(root: Path = REPO_ROOT) -> str | None:
    """Why the run evidence the scripts read cannot be read (the telemetry of the ``RUNS`` capability 8/9 runs, both
    arms, found through the ``evidence_dir`` of ``root``'s records), or None."""
    unreadable, runs = [], 0
    for matrix in ("stage31", "site"):
        for record in sorted((root / "data" / matrix / "records").glob("*.json")):
            doc = json.loads(record.read_text(encoding="utf-8"))
            index = (doc.get("selection") or {}).get("execution_index")
            if doc.get("capability") not in (8, 9) or index is None:
                continue
            runs += 1
            evidence = Path(doc["executions"][index]["evidence_dir"])
            for arm in (evidence, evidence / "control"):
                if not os.access(arm / "telemetry" / "actors.csv", os.R_OK):
                    unreadable.append(str(arm))
    if runs != RUNS:
        return f"found {runs} cap 8/9 runs with a selected execution, not {RUNS}"
    if unreadable:
        return (
            f"run evidence not readable ({len(unreadable)} of {2 * RUNS} telemetry files, e.g. {unreadable[0]}); "
            "needs /data/scenelab-stage31 and /mnt/cold/scenelab-isarc27/site/raw"
        )
    return None


@lru_cache(maxsize=None)
def load_tool(name: str) -> ModuleType:
    """The vendored script ``name`` (``ENVELOPE_TOOL`` or ``GRADER_TOOL``) as a module whose ``main(argv)`` can be
    called repeatedly in this process."""
    if name not in ORIGINAL_SHA256:
        raise ValueError(f"{name!r} is not one of {sorted(ORIGINAL_SHA256)}")
    path = TOOLS_DIR / name
    spec = importlib.util.spec_from_file_location(f"safety_g_{path.stem}", path)
    if spec is None or spec.loader is None:  # pragma: no cover - a plain .py file always has a loader
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
