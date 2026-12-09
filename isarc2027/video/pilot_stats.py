"""The pilot database statistics behind the ``system_walkthrough`` cards (task V8c, user decision
U21): a read-only query of pilot run ``c73196cc-35a0-4df6-97d1-6a5a1f98dc2d`` (the D run of the
delivered pipe clips), the stored result, and the check of it.

This module needs only psycopg (through ``replay_pipe.pilot_connection``) and the standard library,
so it runs in the pipe worktree's environment (the video venv has neither psycopg nor a database
login). The render, in the video venv, reads the stored JSON and re-checks it (``check_stats``).

Query (``DATABASE_URL`` is loaded inside the command and never printed)::

    set -a; . ~/Dev/projects/SceneLab/.env; set +a
    uv run --project ~/Dev/projects/SceneLab-video/pipe --frozen python -m video.pilot_stats

Only SELECT and SHOW are sent, in one transaction on a read-only connection; the server's own
answer to ``SHOW transaction_read_only`` is stored and must be ``on``.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

from video import preflight, replay_common

RUN_ID: Final = "c73196cc-35a0-4df6-97d1-6a5a1f98dc2d"
STATS_SCHEMA: Final = "isarc27-video-pilot-stats/v1"
STATS_NAME: Final = "pilot-stats.json"
STATS_DIR: Final = "system_walkthrough"
WINNER_KIND: Final = "refine"
RUN_STATUS: Final = "ACCEPTED"
REPLAY_SEEDS: Final = [11, 22, 33]
# what U21 expects of the run (the cards' numbers)
EXPECTED: Final = {
    "n": 12, "initial": 3, "refine": 9, "other_kind": 0, "max_round": 3, "h_pass": 12,
    "winner_round": 1,
}  # fmt: skip


class StatsRefused(ValueError):
    """A database result that must not be used, with what is wrong."""


COUNTS_SQL: Final = (
    "SELECT count(*) AS n, count(*) FILTER (WHERE kind = 'initial') AS initial, "
    "count(*) FILTER (WHERE kind = 'refine') AS refine, "
    "count(*) FILTER (WHERE kind NOT IN ('initial', 'refine')) AS other_kind, "
    "max(round) AS max_round, count(*) FILTER (WHERE hard_gate_status = 'pass') AS h_pass "
    "FROM candidates WHERE run_id = %s"
)
RUN_SQL: Final = (
    "SELECT r.id, r.status, r.condition, r.winner_id, r.replay_json, c.round AS winner_round, "
    "c.kind AS winner_kind, c.hard_gate_status AS winner_hard_gate_status "
    "FROM runs r LEFT JOIN candidates c ON c.id = r.winner_id AND c.run_id = r.id WHERE r.id = %s"
)
READ_ONLY_SQL: Final = "SHOW transaction_read_only"
DEFAULT_READ_ONLY_SQL: Final = "SHOW default_transaction_read_only"
QUERIES: Final = (
    ("counts", COUNTS_SQL, True),
    ("run", RUN_SQL, True),
    ("transaction_read_only", READ_ONLY_SQL, False),
    ("default_transaction_read_only", DEFAULT_READ_ONLY_SQL, False),
)


def _fetch(connection: Any, sql: str, params: Sequence[Any]) -> list[dict[str, Any]]:
    """The rows of a SELECT as dicts keyed by column name (psycopg-free: the cursor's
    ``description``), values made JSON-safe."""
    from video.replay_pipe import _jsonable

    with connection.cursor() as cursor:
        cursor.execute(sql, tuple(params))
        names = [column[0] for column in cursor.description]
        return [_jsonable(dict(zip(names, row, strict=True))) for row in cursor.fetchall()]


def query_pilot_stats(
    run_id: str = RUN_ID, *, connect: Callable[[], Any] | None = None
) -> dict[str, Any]:
    """Count the candidates of pilot run ``run_id`` and read its winner and replay summary: SELECTs
    only, in one read-only transaction on a read-only connection (``replay_pipe.pilot_connection``,
    or ``connect``). The returned document records the query text, its parameters and its raw
    results, and the server's own answer to ``SHOW transaction_read_only`` (it must be ``on``;
    otherwise ``StatsRefused``)."""
    if connect is None:
        from video.replay_pipe import pilot_connection as connect
    connection = connect()
    queried_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    results: dict[str, list[dict[str, Any]]] = {}
    try:
        with connection.transaction():
            for name, sql, with_run in QUERIES:
                results[name] = _fetch(connection, sql, [run_id] if with_run else [])
    finally:
        connection.close()
    shown = {row_name: results[row_name][0] for row_name in results if results[row_name]}
    read_only = (shown.get("transaction_read_only") or {}).get("transaction_read_only")
    if read_only != "on":
        raise StatsRefused(f"the pilot query ran with transaction_read_only = {read_only!r}")
    return {
        "schema": STATS_SCHEMA,
        "run_id": run_id,
        "queried_at": queried_at,
        "queries": [
            {"name": name, "sql": sql, "params": [run_id] if with_run else []}
            for name, sql, with_run in QUERIES
        ],
        "results": results,
        "read_only_proof": {
            "connection": "replay_pipe.pilot_connection: psycopg with options"
            " default_transaction_read_only=on and connection.read_only = True (every transaction"
            " BEGIN READ ONLY); only SELECT and SHOW were sent",
            "transaction_read_only": read_only,
            "default_transaction_read_only": (shown.get("default_transaction_read_only") or {}).get(
                "default_transaction_read_only"
            ),
        },
    }


def stats_values(stats: Mapping[str, Any]) -> dict[str, Any]:
    """The numbers of the cards as read from the stored query result (ValueError when the result is
    not shaped like ``query_pilot_stats``'s)."""
    try:
        counts = stats["results"]["counts"]
        runs = stats["results"]["run"]
        if len(counts) != 1 or len(runs) != 1:
            raise ValueError(f"{len(counts)} count rows and {len(runs)} run rows, not 1 and 1")
        counts, run = counts[0], runs[0]
        replay = run["replay_json"] or {}
        return {
            "n": counts["n"],
            "initial": counts["initial"],
            "refine": counts["refine"],
            "other_kind": counts["other_kind"],
            "max_round": counts["max_round"],
            "h_pass": counts["h_pass"],
            "run_id": run["id"],
            "run_status": run["status"],
            "condition": run["condition"],
            "winner_id": run["winner_id"],
            "winner_round": run["winner_round"],
            "winner_kind": run["winner_kind"],
            "winner_hard_gate_status": run["winner_hard_gate_status"],
            "replay_seeds": replay.get("seeds"),
            "replay_status": replay.get("status"),
            "all_h_passed": replay.get("all_h_passed"),
            "all_v_passed": replay.get("all_v_passed"),
        }
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError(f"the stored query result has no usable {exc}") from exc


def check_stats(stats: Mapping[str, Any]) -> list[str]:
    """What is wrong with a stored query result as the cards' source (empty: nothing)."""
    problems: list[str] = []
    if stats.get("schema") != STATS_SCHEMA:
        problems.append(f"schema {stats.get('schema')!r}")
    if stats.get("run_id") != RUN_ID:
        problems.append(f"run_id {stats.get('run_id')!r}, not {RUN_ID}")
    proof = stats.get("read_only_proof") or {}
    if proof.get("transaction_read_only") != "on":
        problems.append(f"transaction_read_only {proof.get('transaction_read_only')!r}, not on")
    if proof.get("default_transaction_read_only") != "on":
        problems.append(
            f"default_transaction_read_only {proof.get('default_transaction_read_only')!r}, not on"
        )
    try:
        v = stats_values(stats)
    except ValueError as exc:
        return [*problems, str(exc)]
    for key, want in (
        *EXPECTED.items(),
        ("winner_kind", WINNER_KIND), ("run_status", RUN_STATUS), ("run_id", RUN_ID),
        ("condition", "D"), ("replay_seeds", REPLAY_SEEDS), ("all_h_passed", True),
        ("all_v_passed", True), ("winner_hard_gate_status", "pass"),
    ):  # fmt: skip
        if v[key] != want or type(v[key]) is not type(want):
            problems.append(f"{key} is {v[key]!r}, expected {want!r}")
    if not v["winner_id"]:
        problems.append("the run has no winner")
    return problems


def seeds_text(seeds: Sequence[int]) -> str:
    """``[11, 22, 33]`` as ``11, 22 and 33``."""
    names = [str(s) for s in seeds]
    if not names:
        raise ValueError("no seeds")
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def stats_path(raw_root: str | None, name: str = STATS_NAME) -> Path:
    base = Path(raw_root) if raw_root else Path(preflight.VIDEO_ROOT) / "raw" / STATS_DIR
    return base / name


def main(argv: Sequence[str] | None = None, *, connect: Callable[[], Any] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="video.pilot_stats", description="Query the pilot run's candidate statistics (read only) and store them.")
    parser.add_argument("--raw-root", default=None, help="default VIDEO_ROOT/raw/system_walkthrough")
    args = parser.parse_args(argv)
    stats = query_pilot_stats(connect=connect)
    problems = check_stats(stats)
    path = stats_path(args.raw_root)
    replay_common.write_json(path, stats)
    print(f"stored: {path}")
    print(json.dumps(stats_values(stats), indent=2, default=str))
    if problems:
        print("PROBLEMS: " + "; ".join(problems), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
