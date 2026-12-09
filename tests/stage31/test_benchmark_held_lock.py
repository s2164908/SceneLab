"""The runner's default lock honours a worker lock its parent already holds (lockrun.py sets
``SCENELAB_WORKER_LOCK_HELD``); without that token it takes the fair lock as before."""

from __future__ import annotations

import fcntl
import threading
from pathlib import Path

import pytest

from scenelab.contracts.v2.campaign import LOCK_HELD_ENV
from scenelab.ops import worker_lock
from scenelab.stage31.benchmark import _default_lock


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    state = tmp_path / "state"
    state.mkdir()
    monkeypatch.setenv("SCENELAB_OPS_STATE", str(state))
    monkeypatch.delenv(LOCK_HELD_ENV, raising=False)
    return state


def _usage(root: Path) -> list[str]:
    log = root / worker_lock.USAGE_LOG
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def test_without_the_token_it_takes_the_real_lock(root: Path) -> None:
    with _default_lock("C", "bench"):
        assert not worker_lock.lock_is_free(root)
    assert worker_lock.lock_is_free(root)
    events = [line.split()[1] for line in _usage(root)]
    assert events == ["QUEUE", "START", "END"]


def test_with_the_token_and_a_held_lock_it_enters_without_queueing(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(LOCK_HELD_ENV, "C:bench")
    parent = (root / worker_lock.LOCK_NAME).open("a+")
    fcntl.flock(parent.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    entered = threading.Event()
    failures: list[BaseException] = []

    def child() -> None:
        try:
            with _default_lock("C", "bench"):
                entered.set()
        except BaseException as exc:  # reported by the main thread
            failures.append(exc)

    thread = threading.Thread(target=child, daemon=True)
    try:
        thread.start()
        thread.join(5)
        assert not thread.is_alive(), "the default lock blocked on a lock its parent holds"
        assert not failures
        assert entered.is_set()
        assert _usage(root) == []
        assert not worker_lock.lock_is_free(root)  # still the parent's
    finally:
        fcntl.flock(parent.fileno(), fcntl.LOCK_UN)
        parent.close()


def test_with_the_token_and_nobody_holding_the_lock_it_refuses(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(LOCK_HELD_ENV, "C:bench")
    with pytest.raises(worker_lock.WorkerLockNotHeld), _default_lock("C", "bench"):
        pytest.fail("entered without the worker lock")
    assert _usage(root) == []
