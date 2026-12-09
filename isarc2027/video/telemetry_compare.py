"""Telemetry compare of existing replays, offline (no Unity): the stored execution's telemetry
against the replay's, ``frame_ms`` removed (U5), as ``replay_v3`` now records it for every replay.

    video/.venv/bin/python -m video.telemetry_compare --out <VIDEO_ROOT>/raw/telemetry_compare \\
        <replay dir> [<replay dir> ...]

For each replay directory (``replay.json`` + ``evidence/``) the stored side is the replay's own
``stored_evidence.dir`` when it has one (a ``--stored-evidence`` copy), otherwise the
``evidence_dir`` of the replayed execution in the record ``replay.json`` names (read only; under
``/data/scenelab-stage31`` for the formal runs). The comparison is
``replay_v3.compare_telemetry``; one JSON per replay is written to ``--out`` (below
``VIDEO_ROOT/raw``; the replay directories are never written), with ``consistent_with_replay_json``:
whether a ``telemetry`` block already in replay.json says the same (None when it has none, as the
replays made before V11a-1 do). R42: recorded, never an acceptance condition.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from video import replay_common
from video.frames import file_sha256
from video.replay_v3 import compare_telemetry


def stored_dir(replay: Mapping[str, Any]) -> tuple[Path, str]:
    """The stored evidence of the replayed execution, and where that was read from."""
    copy = (replay.get("stored_evidence") or {}).get("dir")
    if copy:
        return Path(copy), "replay.json stored_evidence.dir"
    record_path = Path(str((replay.get("record") or {}).get("path")))
    record = json.loads(record_path.read_text(encoding="utf-8"))
    if record.get("run_id") != (replay.get("record") or {}).get("run_id"):
        raise ValueError(f"{record_path} is not the record of {replay['record'].get('run_id')}")
    execution = record["executions"][int(replay["execution_index"])]
    return Path(execution["evidence_dir"]), f"{record_path} executions[{replay['execution_index']}]"


def _summary(result: Mapping[str, Any]) -> dict[str, Any]:
    """What must agree between two comparisons: the verdict and every file's two hashes."""
    return {
        "identical": result.get("identical_without_frame_ms"),
        "files": {
            name: [
                (f.get("stored") or {}).get("sha256_without_frame_ms"),
                (f.get("replayed") or {}).get("sha256_without_frame_ms"),
            ]
            for name, f in (result.get("files") or {}).items()
        },
    }


def compare_replay(directory: Path) -> dict[str, Any]:
    """The comparison document of one replay directory (reads only)."""
    directory = Path(directory)
    replay = json.loads((directory / "replay.json").read_text(encoding="utf-8"))
    stored, source = stored_dir(replay)
    result = compare_telemetry(stored, directory / "evidence")
    existing = replay.get("telemetry")
    return {
        "schema": "isarc27-video-telemetry-compare/v1",
        "replay_dir": str(directory),
        "replay_json": {"path": str(directory / "replay.json"), "sha256": file_sha256(directory / "replay.json")},
        "run_id": (replay.get("record") or {}).get("run_id"),
        "execution_index": replay.get("execution_index"),
        "capture": replay.get("capture", "frames"),
        "match": replay.get("match"),
        "stored_source": source,
        "telemetry": result,
        "consistent_with_replay_json": None
        if not existing
        else _summary(existing) == _summary(result),
    }  # fmt: skip


def label(directory: Path) -> str:
    """The replay directory's path below ``raw/``, joined with ``__``
    (``physics_montage__c7-s31-...``); the last two parts where there is no ``raw``."""
    parts = Path(directory).parts
    after = parts[len(parts) - 1 - parts[::-1].index("raw") + 1 :] if "raw" in parts else parts[-2:]
    return "__".join(after)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="a directory below VIDEO_ROOT/raw")
    parser.add_argument("replays", nargs="+", type=Path)
    args = parser.parse_args(argv)
    replay_common.require_under_raw(args.out)
    rows = []
    for directory in args.replays:
        doc = compare_replay(directory)
        replay_common.write_json(args.out / f"{label(directory)}.json", doc)
        files = doc["telemetry"]["files"]
        rows.append(
            f"{label(directory)}: {doc['telemetry']['status']}; "
            + ", ".join(
                f"{Path(n).name} {(f['stored'] or {}).get('sha256_without_frame_ms', '-')[:12]}/"
                f"{(f['replayed'] or {}).get('sha256_without_frame_ms', '-')[:12]}"
                + ("" if f["first_difference"] is None else f" (line {f['first_difference']['line']},"
                   f" {f['first_difference']['column_name']})")
                for n, f in files.items()
            )
            + f"; consistent with replay.json: {doc['consistent_with_replay_json']}"
        )  # fmt: skip
    print("\n".join(rows), file=sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
