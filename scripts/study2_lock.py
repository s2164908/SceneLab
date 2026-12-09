"""Write or check ``config/study2.lock.json``: what Study 2's construction roles are shown and run under, hashed for
Prereg-2 (06 §8.1: "RoleWriteMap ..., events, orchestrators and build tag"; D8's mechanical half).

The lock records, as Study 3's (``config/study3.lock.json``) does:

* each of the 17 role prompts' sha256 as a run records it (``runs_v2.study2.load_study2_prompt``: the shared preamble
  then the role's text, the hash every Study 2 run keeps in ``prompt_hashes``), and each prompt file's own sha256;
* the schemas the roles are shown (the reply's ``ConstructionDraft``, SceneSpec v2's and ScenePatch v2's);
* the organisations' constants (roots, call caps, construction budget, event and request budgets, Hi-obj's owners)
  and the write maps;
* the L-gate v2 verdict over the prompts and schemas (``reports/lgate_v2.json``: every Study 2 surface scanned, no
  failing hit);
* the orchestration code's sha256.

The prompts' content review is E2's (D8), so the lock stays DRAFT until then and Prereg-2 freezes it.

    uv run --frozen python scripts/study2_lock.py           # write the lock
    uv run --frozen python scripts/study2_lock.py --check   # fail when the lock is not what the files give
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.v2.agents import ConstructionDraft
from scenelab.contracts.v2.patch import ScenePatch
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.writemap import WRITE_MAPS
from scenelab.runs_v2 import study2

REPO: Final = Path(__file__).resolve().parents[1]
LOCK: Final = REPO / "config" / "study2.lock.json"
PROMPTS: Final = REPO / "prompts" / "v2" / "study2"
CODE: Final = (
    "src/scenelab/runs_v2/study2.py",
    "src/scenelab/contracts/v2/agents.py",
    "src/scenelab/contracts/v2/blame.py",
    "src/scenelab/contracts/v2/diffengine.py",
    "src/scenelab/contracts/v2/writemap.py",
    "src/scenelab/runs_v2/scheduler.py",
)


def _file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _json_sha(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode("utf-8")).hexdigest()


def prompt_names(root: Path = REPO) -> list[str]:
    return sorted(
        p.stem for p in (root / "prompts" / "v2" / "study2").glob("*.md") if p.name != "README.md"
    )


def lgate(root: Path = REPO) -> dict[str, Any]:
    """The committed L-gate v2 report's verdict over Study 2's surfaces (the prompts and the schemas its roles see)."""
    path = root / "reports" / "lgate_v2.json"
    if not path.is_file():
        return {"report": None}
    report = json.loads(path.read_text(encoding="utf-8"))
    mine = {f"schema:reply:{ConstructionDraft.__name__}", "schema:SceneSpec", "schema:ScenePatch"}

    def ours(surface: str) -> bool:
        return surface.startswith("prompts/v2/study2/") or surface.split("#")[0] in mine

    return {
        "report_sha256": _file_sha(path),
        "verdict": report["verdict"],
        "surfaces": sorted(s for s in report["surfaces"] if ours(s)),
        "failing_hits": sum(1 for h in report["failing_hits"] if ours(h["surface"])),
        "exempted_hits": sum(1 for h in report["exempted_hits"] if ours(h["surface"])),
    }


def lock_doc(root: Path = REPO) -> dict[str, Any]:
    names = prompt_names(root)
    return {
        "schema": "scenelab.study2.lock/v1",
        "status": "DRAFT until Prereg-2 (G3b, Fri 8 Jan 2027): E2's content review of the 17 role prompts (D8) first",
        "prompts": {
            "count": len(names),
            "sha256_as_sent": {n: study2.load_study2_prompt(n)[1] for n in names},
            "file_sha256": {
                f"prompts/v2/study2/{n}.md": _file_sha(
                    root / "prompts" / "v2" / "study2" / f"{n}.md"
                )
                for n in names
            },
            "shared_preamble_sha256": _file_sha(root / "prompts" / "v2" / "_shared.md"),
        },
        "schemas_sha256": {
            "ConstructionDraft": _json_sha(ConstructionDraft.model_json_schema()),
            "SceneSpec": _json_sha(SceneSpec.model_json_schema()),
            "ScenePatch": _json_sha(ScenePatch.model_json_schema()),
        },
        "organisations": {
            "orgs": list(study2.ORGS),
            "cells": dict(study2.CELL_OF_ORG),
            "write_maps": {o: study2.WRITE_MAP_OF[o] for o in study2.ORGS},
            "write_maps_sha256": {
                name: _json_sha(WRITE_MAPS[name].model_dump(mode="json"))
                for name in sorted({study2.WRITE_MAP_OF[o] for o in study2.ORGS})
            },
            "top_role": dict(study2.TOP_ROLE),
            "fn_order": list(study2.FN_ORDER),
        },
        "constants": {
            "roots_per_run": study2.ROOTS_PER_RUN,
            "root_calls": study2.ROOT_CALLS,
            "child_calls": study2.CHILD_CALLS,
            "fn_bounces": study2.FN_BOUNCES,
            "supervisor_reviews": study2.SUPERVISOR_REVIEWS,
            "event_calls": study2.EVENT_CALLS,
            "request_calls": study2.REQUEST_CALLS,
            "construction_input_tokens": study2.CONSTRUCTION_INPUT_TOKENS,
            "construction_output_tokens": study2.CONSTRUCTION_OUTPUT_TOKENS,
            "hi_obj_owners": study2.HI_OBJ_OWNERS,
            "effort": study2.EFFORT,
            "max_output_tokens": study2.MAX_OUTPUT_TOKENS,
        },
        "lgate_v2": lgate(root),
        "code_sha256": {rel: _file_sha(root / rel) for rel in CODE},
    }


def check(root: Path = REPO) -> list[str]:
    """What differs between the committed lock and the files, and what the lock itself fails."""
    path = root / "config" / "study2.lock.json"
    if not path.is_file():
        return ["config/study2.lock.json is missing"]
    committed = json.loads(path.read_text(encoding="utf-8"))
    current = lock_doc(root)
    problems = [
        f"{key} differs from the files"
        for key in sorted(current)
        if committed.get(key) != current.get(key)
    ]
    gate = current["lgate_v2"]
    if gate.get("verdict") != "pass" or gate.get("failing_hits"):
        problems.append(f"L-gate v2 over Study 2's surfaces: {gate}")
    if current["prompts"]["count"] != 17:
        problems.append(f"{current['prompts']['count']} Study 2 role prompts, not 17")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument(
        "--check", action="store_true", help="do not write; fail when the lock is stale"
    )
    args = parser.parse_args(argv)
    if args.check:
        problems = check()
        print(json.dumps({"lock": str(LOCK.relative_to(REPO)), "problems": problems}, indent=1))
        return 1 if problems else 0
    doc = lock_doc()
    LOCK.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "lock": str(LOCK.relative_to(REPO)),
                "prompts": doc["prompts"]["count"],
                "lgate_v2": doc["lgate_v2"]["verdict"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
