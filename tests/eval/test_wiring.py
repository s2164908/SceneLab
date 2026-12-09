"""The shared flags of the run-driving commands (``run``, ``defect-repair``, ``benchmark``, ``reference``)."""

from __future__ import annotations

import argparse
from pathlib import Path

import pytest

from scenelab.commands.wiring import (
    add_runtime_arguments,
    check_runtime_arguments,
    database_url,
    export_verified_bundle,
)


def _parse(*argv: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    add_runtime_arguments(parser)
    return parser.parse_args(list(argv))


def test_the_defaults_are_an_offline_run_without_a_budget_flag():
    args = _parse()
    assert args.executor == "simulated" and not args.live and args.budget_usd is None
    assert check_runtime_arguments(args) is None


@pytest.mark.parametrize("value", ["0", "-1", "10.5"])
def test_a_budget_outside_the_policy_ceiling_is_refused(value):
    problem = check_runtime_arguments(_parse("--budget-usd", value))
    assert problem is not None and "--budget-usd" in problem


def test_a_budget_inside_the_ceiling_and_the_live_flag_need_the_real_executor():
    assert check_runtime_arguments(_parse("--budget-usd", "10")) is None
    problem = check_runtime_arguments(_parse("--live"))
    assert problem is not None and "--executor unity" in problem
    assert check_runtime_arguments(_parse("--live", "--executor", "unity")) is None


def test_the_database_url_comes_from_the_flag_before_the_environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://from-env")
    assert database_url(_parse()) == "postgresql://from-env"
    assert (
        database_url(_parse("--database-url", "postgresql://from-flag")) == "postgresql://from-flag"
    )
    monkeypatch.delenv("DATABASE_URL")
    assert database_url(_parse()) is None


def test_a_failed_export_is_recorded_not_raised(db_engine, tmp_path: Path):
    """A run that does not exist cannot be exported; the caller gets an error row, not an exception."""
    import uuid

    from scenelab.storage.artifacts import InMemoryArtifactStore

    record = export_verified_bundle(
        db_engine, InMemoryArtifactStore(), uuid.uuid4(), tmp_path / "bundle"
    )
    assert "error" in record and "verified" not in record
