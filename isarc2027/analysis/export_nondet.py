"""One-off exporter (A3, rewrite v5; not part of ``make_all``): the root-cause investigation of the rebuild flips of one
scene into ``data/v4/nondet/launches.json`` (paper Table 5, ``tab:rebuild``, part (b); read by ``analysis/rebuild.py``).

The investigation launched and loaded one stored scene (run ``RUN_ID``, execution 3 of cell ``CELL``, a scene whose
verdict flipped across rebuilds before the scene-file order was fixed) 18 times.  Its summary ``results.json`` has one
row per launch or load; ``report.md`` (in Chinese) says in section 2.1 what each label is: which runtime it ran on,
whether frames were recorded, and whether the scene was built from the specification and saved afresh or a saved scene
was read again.  That table is not machine-readable, so it is the hand-written ``CONDITIONS`` below, each row beside
the words of section 2.1 it encodes; the export refuses a label it does not have, a label it has that the results do
not, and a row whose ``rerun_of``/``variant_of`` or saved-scene sha256 disagrees with it.

Per row the export keeps only what the analysis needs: label, kind, runtime, frames recorded, the label whose saved
scene it read (``of``), the scene file's sha256, the trajectory hash (sha256 of the logged actor states,
``actors.csv``), the hash of the first humanoid step, the measured joint (articulation) index order or null, passed and the outcome code.
The hashes are the 16-hex prefixes ``results.json`` gives (the scene sha256 shortened to the same 16, refused if two
scenes would collide).  Dropped: directories and index sources (absolute paths), per-joint index maps, metrics.  No
absolute path, person, system name or decision number is written.  The sha256 of both sources is pinned here
(``SOURCES``), written in the file's ``sources`` block and in its ``data/MANIFEST.json`` entry.  ``--check``
recomputes and compares with the committed file, writes nothing, exits 1 on a difference.

    uv run python -m analysis.export_nondet [--store DIR] [--root DIR] [--check]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from typing import Any, Final

from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry, sha256_file

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
STORE_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27")
OUTPUT: Final = "data/v4/nondet/launches.json"
EXPORTER: Final = "analysis/export_nondet.py"
SCHEMA: Final = "isarc27-nondet-launches/v1"
RUN_ID: Final = "s31-4daea7a580b2b69bb719"  # report.md header: the run investigated
CELL: Final = "c04/C/11"
EXECUTION: Final = 3
HASH_CHARS: Final = 16

# store-relative path -> pinned sha256
SOURCES: Final = {
    "results": ("investigation-nondet/results.json",
                "000a774ce1ea5bed0f1790ab8c979711d07fb2c608bab5082cfd22c229fba61d"),
    "report": ("investigation-nondet/report.md",
               "863e99161ad3caa9a5e148e818a31c73dff1b413749accc05afab3ddac55539a"),
}

KINDS: Final = ("rebuild", "reread", "variant")
RUNTIMES: Final = ("counted", "appearance_patch", "diagnostic")

# report.md section 2.1, column "what", one row per label in its order: (kind, runtime, frames recorded, of).
# kind: rebuild = built from the specification and saved afresh, then run (a full launch); reread = a saved scene read
# again in a new process; variant = a saved scene with two objects swapped in the file (section 2.4).
# runtime: counted = the runtime of the counted run; appearance_patch = the same with an appearance (redress) patch;
# diagnostic = the same with a read-only dump of the joint index (section 2.2: D0 = L1 bit for bit).
CONDITIONS: Final[dict[str, tuple[str, str, bool, str | None]]] = {
    "archive": ("rebuild", "counted", False, None),  # 正式运行（3.1 counted run）
    "basea": ("rebuild", "counted", True, None),  # 重启动（rc3，无外观层，录帧）
    "baseb": ("rebuild", "counted", True, None),  # 重启动（rc3，无外观层，录帧）
    "V-L1": ("rebuild", "appearance_patch", True, None),  # 重启动 1（redress v1 rc3，1280x720 录帧）
    "V-L2": ("rebuild", "appearance_patch", True, None),  # 重启动 2（同上）
    "V-L3": ("rebuild", "appearance_patch", True, None),  # 重启动 3（同上）
    "L1": ("rebuild", "counted", False, None),  # 完整启动（rc3）
    "L1-C1": ("reread", "counted", False, "L1"),  # L1 存档、新进程只读回
    "L1-C2": ("reread", "counted", False, "L1"),  # L1 存档、新进程只读回
    "A1": ("rebuild", "diagnostic", False, None),  # 完整启动（diag）
    "A2": ("rebuild", "diagnostic", False, None),  # 完整启动（diag）
    "A3": ("rebuild", "diagnostic", False, None),  # 完整启动（diag）
    "A4": ("rebuild", "diagnostic", False, None),  # 完整启动（diag）
    "A5": ("rebuild", "diagnostic", False, None),  # 完整启动（diag）
    "A6": ("rebuild", "diagnostic", False, None),  # 完整启动（diag）
    "D0": ("reread", "diagnostic", False, "L1"),  # L1 存档原样，diag
    "D1": ("variant", "diagnostic", False, "L1"),  # L1 存档、thigh_l 和 thigh_r 在文件里对调
    "D6": ("reread", "diagnostic", False, "A6"),  # A6 存档原样，diag
}
# the words of report sections 2.1 (each CONDITIONS row), 2.2, 2.4 and 2.6 (the note's measured and inferred
# statements) that the export encodes; it refuses if one is no longer in the report
SECTION_WORDS: Final = (
    "## 2. 证据", "### 2.1 全部启动和加载", "正式运行（3.1 counted run）", "rc3，无外观层，录帧",
    "redress v1 rc3，1280x720 录帧", "完整启动（rc3）", "L1 存档、新进程只读回", "完整启动（diag）",
    "L1 存档原样，diag", "L1 存档、thigh_l 和 thigh_r 在文件里对调", "A6 存档原样，diag",
    "diag 版本只读地 dump index，不影响物理（D0 = L1）",  # 2.2
    "其余字节不变，内容仍然和 L1 完全相同",  # 2.4: the variant's content is L1's
    "这一部分我们没有在 PhysX 内部加探针，属于推断",  # 2.6: the solver order is an inference
)

FIELDS: Final = {
    "label": "the investigation's label of the launch or load",
    "kind": "rebuild: built from the specification and saved afresh, then run; reread: a saved scene read again in a "
            "new process and run; variant: a saved scene with two objects swapped in the file, content unchanged",
    "runtime": "counted: the runtime of the counted run; appearance_patch: the same with an appearance patch; "
               "diagnostic: the same with a read-only dump of the joint index",
    "frames_recorded": "whether video frames were recorded during the run",
    "of": "the label whose saved scene a reread or variant read (null for a rebuild)",
    "scene_sha256": "sha256 of the saved scene file, first 16 hex",
    "trajectory": "sha256 of the logged actor states (actors.csv), first 16 hex",
    "step1": "hash of the first humanoid step record, first 16 hex (null where not recorded)",
    "joint_order": "the joint index order measured in the episode (diagnostic runtime only, null otherwise): "
                   "pelvis[...] the order of the pelvis's three children (T torso, L left thigh, R right thigh), "
                   "torso[...] that of the torso's three (H head, aL left upper arm, aR right upper arm)",
    "passed": "the verdict, recomputed with the counted run's checker and pass rule",
    "outcome_code": "the outcome code (null when the run failed without one)",
}
NOTE: Final = (
    "one stored scene, launched and loaded 18 times; kind, runtime and frames from report section 2.1 (encoded by "
    "hand in the exporter); measured in these loads: the joint order (diagnostic runtime), the trajectory, the "
    "verdict. "
    "The diagnostic runtime only reads the joint index out: the same saved scene read on the counted and the "
    "diagnostic runtime gave the same trajectory bit for bit (report section 2.2). That the physics engine's solver "
    "order follows the joint index is a static inference of the investigation, not probed inside the engine "
    "(report section 2.6). The variant's content equals its source's, only the file order differs (report section "
    "2.4)"
)


class ExportError(ValueError):
    """A source differs from its pin, or its rows do not fit the hand-written CONDITIONS."""


def _read(store: Path, name: str) -> tuple[bytes, str]:
    rel, pinned = SOURCES[name]
    path = store / rel
    sha = sha256_file(path)
    if sha != pinned:
        raise ExportError(f"store {rel}: sha256 {sha} is not the pinned {pinned}")
    return path.read_bytes(), sha


def _short(value: Any, what: str, label: str, *, required: bool = True) -> str | None:
    if value is None and not required:
        return None
    if not isinstance(value, str) or len(value) < HASH_CHARS or any(c not in "0123456789abcdef" for c in value):
        raise ExportError(f"{label}: {what} {value!r} is not a hex hash")
    return value[:HASH_CHARS]


def _of(row: Mapping, label: str) -> str | None:
    """The label named by the row's rerun_of / variant_of path (its last part), or None."""
    named = [PurePosixPath(row[key]).name for key in ("rerun_of", "variant_of") if row.get(key)]
    if len(named) > 1:
        raise ExportError(f"{label}: both rerun_of and variant_of")
    return named[0] if named else None


def build(results: Mapping[str, Mapping], report: str) -> list[dict[str, Any]]:
    """The rows of launches.json, in report section 2.1's order."""
    missing = [w for w in SECTION_WORDS if w not in report]
    if missing:
        raise ExportError(f"report.md: words of sections 2.1-2.6 not found: {missing}")
    if sorted(results) != sorted(CONDITIONS):
        raise ExportError(f"results.json labels {sorted(results)} are not the CONDITIONS labels {sorted(CONDITIONS)}")
    rows = []
    for label, (kind, runtime, frames, of) in CONDITIONS.items():
        src = results[label]
        if src.get("label") != label:
            raise ExportError(f"{label}: the row's label is {src.get('label')!r}")
        if kind not in KINDS or runtime not in RUNTIMES:
            raise ExportError(f"{label}: unknown kind {kind!r} or runtime {runtime!r}")
        if _of(src, label) != of:
            raise ExportError(f"{label}: results.json reads the scene of {_of(src, label)!r}, CONDITIONS {of!r}")
        order = src.get("index_permutation")
        if (order is not None) != (runtime == "diagnostic"):
            raise ExportError(f"{label}: a joint order is measured exactly on the diagnostic runtime ({order!r})")
        if order is not None and src.get("index_measured_pass1_equal") is not True:
            raise ExportError(f"{label}: the joint order measured after loading and after the run differ")
        passed = src["passed"]
        if not isinstance(passed, bool) or (src["outcome_code"] is None) == passed:
            raise ExportError(f"{label}: passed {passed!r} with outcome code {src['outcome_code']!r}")
        rows.append({
            "label": label, "kind": kind, "runtime": runtime, "frames_recorded": frames, "of": of,
            "scene_sha256": _short(src["scene_sha256"], "scene_sha256", label),
            "trajectory": _short(src["actors_csv_sha256"], "actors_csv_sha256", label),
            "step1": _short(src.get("first_step_hash"), "first_step_hash", label, required=False),
            "joint_order": order, "passed": passed, "outcome_code": src["outcome_code"],
        })
    full = {results[r["label"]]["scene_sha256"] for r in rows}
    if len(full) != len({r["scene_sha256"] for r in rows}):
        raise ExportError("two scene files share the first 16 hex of their sha256")
    by = {r["label"]: r for r in rows}
    for r in rows:
        if r["of"] is None:
            continue
        same = r["scene_sha256"] == by[r["of"]]["scene_sha256"]
        if same != (r["kind"] == "reread"):
            raise ExportError(f"{r['label']}: a reread must read the saved file of {r['of']} unchanged and a variant a "
                              "changed one")
    return rows


def collect(store: Path) -> dict[str, Any]:
    raw, results_sha = _read(store, "results")
    report_raw, report_sha = _read(store, "report")
    rows = build(json.loads(raw), report_raw.decode("utf-8"))
    return {
        "schema": SCHEMA,
        "exporter": EXPORTER,
        "scene": {"run_id": RUN_ID, "cell": CELL, "execution": EXECUTION},
        "launches": rows,
        "fields": FIELDS,
        "note": NOTE,
        "sources": {
            "results": {"path": f"store {SOURCES['results'][0]}", "sha256": results_sha},
            "report": {"path": f"store {SOURCES['report'][0]}", "sha256": report_sha,
                       "sections": "2.1 (kind, runtime, frames), 2.2 (the diagnostic runtime does not change a run), "
                                   "2.4 (the variant's content is unchanged), 2.6 (the solver order is inferred)"},
        },
    }


def dump(doc: Mapping) -> str:
    return json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"


def write(doc: Mapping, root: Path) -> Path:
    path = root / OUTPUT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump(doc), encoding="utf-8", newline="\n")
    add_entry(root / "data/MANIFEST.json", path, repo=REPO_SLUG,
              ref=f"generated by {EXPORTER} from the rebuild root-cause investigation of one scene (store "
                  f"{SOURCES['results'][0]}, {SOURCES['report'][0]} section 2.1)",
              original_path=f"{EXPORTER} (generated; sources in the file's sources block)",
              extra={"exporter": EXPORTER, "results_sha256": SOURCES["results"][1],
                     "report_sha256": SOURCES["report"][1]})
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--store", type=Path, default=STORE_DEFAULT)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--check", action="store_true", help="recompute and compare with the committed file")
    args = parser.parse_args(argv)
    try:
        doc = collect(args.store)
    except (ExportError, OSError, UnicodeDecodeError, ValueError, KeyError) as error:
        print(f"export_nondet: {error}", file=sys.stderr)
        return 1
    if args.check:
        path = args.root / OUTPUT
        diff = (f"{OUTPUT}: missing" if not path.is_file() else
                f"{OUTPUT}: differs from the export" if path.read_text(encoding="utf-8") != dump(doc) else None)
        if diff:
            print(f"DIFF {diff}")
        print(f"export_nondet --check: {int(diff is not None)} differences")
        return 1 if diff else 0
    print(f"export_nondet: -> {write(doc, args.root).relative_to(args.root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
