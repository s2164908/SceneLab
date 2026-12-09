"""pilot_stats (task V8c): the read-only candidate statistics of the pilot D run, on a fake
connection (no psycopg, no database), plus the real database when psycopg and DATABASE_URL exist
(R9: skipped cleanly otherwise).
"""

import copy
import json
import os
from contextlib import contextmanager

import pytest

from video import pilot_stats as ps

RUN = ps.RUN_ID
WINNER = "18fb9f40-361a-470e-a2d9-f18f9690bb4d"
COUNTS = {"n": 12, "initial": 3, "refine": 9, "other_kind": 0, "max_round": 3, "h_pass": 12}
RUN_ROW = {
    "id": RUN,
    "status": "ACCEPTED",
    "condition": "D",
    "winner_id": WINNER,
    "replay_json": {
        "seeds": [11, 22, 33],
        "status": "passed",
        "all_h_passed": True,
        "all_v_passed": True,
    },
    "winner_round": 1,
    "winner_kind": "refine",
    "winner_hard_gate_status": "pass",
}


class FakeCursor:
    def __init__(self, connection):
        self.connection, self.description, self.rows = connection, None, []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=()):
        self.connection.statements.append((sql, tuple(params)))
        answers = self.connection.answers
        for prefix, (names, row) in answers.items():
            if sql.startswith(prefix):
                self.description = [(name,) for name in names]
                self.rows = [row] if row is not None else []
                return
        raise AssertionError(f"unexpected statement: {sql}")

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, counts=COUNTS, run=RUN_ROW, read_only="on", default_read_only="on"):
        self.statements, self.closed, self.in_transaction = [], False, False
        self.answers = {
            "SELECT count(*)": (list(counts), tuple(counts.values())),
            "SELECT r.id": (list(run), tuple(run.values())),
            "SHOW transaction_read_only": (["transaction_read_only"], (read_only,)),
            "SHOW default_transaction_read_only": (
                ["default_transaction_read_only"],
                (default_read_only,),
            ),
        }

    @contextmanager
    def transaction(self):
        self.in_transaction = True
        yield
        self.in_transaction = False

    def cursor(self):
        assert self.in_transaction, "a statement outside the transaction"
        return FakeCursor(self)

    def close(self):
        self.closed = True


def stats(**kw):
    return ps.query_pilot_stats(connect=lambda: FakeConnection(**kw))


def test_the_stats_hold_the_approved_numbers():
    doc = stats()
    assert ps.check_stats(doc) == []
    assert ps.stats_values(doc) == {
        **COUNTS,
        "run_id": RUN,
        "run_status": "ACCEPTED",
        "condition": "D",
        "winner_id": WINNER,
        "winner_round": 1,
        "winner_kind": "refine",
        "winner_hard_gate_status": "pass",
        "replay_seeds": [11, 22, 33],
        "replay_status": "passed",
        "all_h_passed": True,
        "all_v_passed": True,
    }


def test_only_selects_and_shows_are_sent_in_one_transaction_and_the_document_records_them():
    connection = FakeConnection()
    doc = ps.query_pilot_stats(connect=lambda: connection)
    sent = [sql for sql, _ in connection.statements]
    assert all(sql.startswith(("SELECT", "SHOW")) for sql in sent)
    assert sent == [q["sql"] for q in doc["queries"]]
    assert [p for _, p in connection.statements[:2]] == [(RUN,), (RUN,)]
    assert doc["queries"][0]["params"] == [RUN]
    assert connection.closed and not connection.in_transaction
    assert doc["read_only_proof"]["transaction_read_only"] == "on"
    assert not any(w in " ".join(sent).upper() for w in ("INSERT", "UPDATE", "DELETE", "DROP"))
    json.dumps(doc)  # the document is JSON


def test_a_connection_that_is_not_read_only_is_refused_and_closed():
    connection = FakeConnection(read_only="off")
    with pytest.raises(ps.StatsRefused, match="transaction_read_only"):
        ps.query_pilot_stats(connect=lambda: connection)
    assert connection.closed


def test_the_connection_is_closed_when_a_query_fails():
    connection = FakeConnection()
    connection.answers.pop("SELECT r.id")
    with pytest.raises(AssertionError, match="unexpected statement"):
        ps.query_pilot_stats(connect=lambda: connection)
    assert connection.closed


def changed(**kw):
    counts = {k: kw.pop(k) for k in list(kw) if k in COUNTS}
    replay = kw.pop("replay", None)
    run = {**RUN_ROW, **kw}
    if replay is not None:
        run["replay_json"] = {**RUN_ROW["replay_json"], **replay}
    return stats(counts={**COUNTS, **counts}, run=run)


@pytest.mark.parametrize(
    ("mutate", "fragment"),
    [
        ({"n": 13}, "n is 13"),
        ({"initial": 4}, "initial is 4"),
        ({"refine": 8}, "refine is 8"),
        ({"other_kind": 1}, "other_kind"),
        ({"max_round": 4}, "max_round"),
        ({"h_pass": 11}, "h_pass is 11"),
        ({"winner_round": 2}, "winner_round is 2"),
        ({"winner_kind": "initial"}, "winner_kind"),
        ({"status": "FAILED"}, "run_status"),
        ({"condition": "A"}, "condition"),
        ({"winner_id": None, "winner_round": None, "winner_kind": None}, "winner"),
        ({"winner_hard_gate_status": "fail"}, "winner_hard_gate_status"),
        ({"replay": {"all_v_passed": False}}, "all_v_passed"),
        ({"replay": {"all_h_passed": None}}, "all_h_passed"),
        ({"replay": {"seeds": [11, 22]}}, "replay_seeds"),
        ({"id": "00000000-0000-0000-0000-000000000000"}, "run_id"),
    ],
)
def test_a_result_that_is_not_the_approved_run_is_refused_with_the_reason(mutate, fragment):
    problems = ps.check_stats(changed(**mutate))
    assert any(fragment in p for p in problems), problems


def test_a_stored_result_that_says_the_connection_was_not_read_only_is_refused():
    doc = stats()
    for key in ("transaction_read_only", "default_transaction_read_only"):
        bad = copy.deepcopy(doc)
        bad["read_only_proof"][key] = "off"
        assert any(key in p for p in ps.check_stats(bad))


def test_a_stored_result_of_another_shape_is_refused():
    doc = stats()
    for bad in ({**doc, "schema": "x"}, {**doc, "run_id": "y"}, {**doc, "results": {}}):
        assert ps.check_stats(bad)
    with pytest.raises(ValueError, match="no usable"):
        ps.stats_values({**doc, "results": {}})
    two = copy.deepcopy(doc)
    two["results"]["counts"].append(two["results"]["counts"][0])
    assert any("count rows" in p for p in ps.check_stats(two))


def test_seeds_text():
    assert ps.seeds_text([11, 22, 33]) == "11, 22 and 33"
    assert ps.seeds_text([5]) == "5"
    with pytest.raises(ValueError):
        ps.seeds_text([])


def test_main_stores_the_result_below_the_video_root_and_reports_problems(
    video_root, capsys, monkeypatch
):
    assert ps.main(["--raw-root", str(video_root / "raw" / "x")], connect=lambda: FakeConnection()) == 0
    stored = json.loads((video_root / "raw" / "x" / ps.STATS_NAME).read_text(encoding="utf-8"))
    assert ps.check_stats(stored) == []
    assert "stored:" in capsys.readouterr().out
    bad = lambda: FakeConnection(counts={**COUNTS, "n": 13})  # noqa: E731
    assert ps.main(["--raw-root", str(video_root / "raw" / "y")], connect=bad) == 1
    assert "PROBLEMS" in capsys.readouterr().err


def test_the_default_path_is_below_the_video_root(video_root):
    assert ps.stats_path(None) == video_root / "raw" / "system_walkthrough" / ps.STATS_NAME


def test_the_main_output_never_reaches_outside_the_video_root(video_root):
    with pytest.raises(ValueError, match="outside"):
        ps.main(["--raw-root", "/data/scenelab-tmp/v8c-must-not-exist"], connect=lambda: FakeConnection())


# --- the real pilot database (skipped without psycopg or DATABASE_URL, R9) ----------------------


def test_the_real_pilot_run_has_the_approved_numbers():
    pytest.importorskip("psycopg")
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL is not set (load it inside the command)")
    doc = ps.query_pilot_stats()
    assert ps.check_stats(doc) == []
    assert doc["read_only_proof"]["transaction_read_only"] == "on"
