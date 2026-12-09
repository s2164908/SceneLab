"""CLI skeleton: exit codes (0 pass / 1 failure / 2 invalid input) and command discovery."""

from __future__ import annotations

import argparse

import pytest

from scenelab import cli
from scenelab.contracts.errors import ErrorCode, FieldError, SceneLabError, SpecInvalidError


def test_help_version_and_unknown_command_exit_codes(capsys):
    assert cli.main(["--help"]) == 0
    assert cli.main(["--version"]) == 0
    assert cli.main(["definitely-not-a-command"]) == cli.EXIT_INVALID
    assert cli.main([]) == cli.EXIT_INVALID
    assert "export-schemas" in capsys.readouterr().out


def test_export_schemas_check_passes_on_a_current_tree(capsys):
    assert cli.main(["export-schemas", "--check"]) == cli.EXIT_OK


def test_export_schemas_check_fails_on_stale_output(tmp_path):
    assert cli.main(["export-schemas", "--check", "--out", str(tmp_path)]) == cli.EXIT_FAILURE
    assert cli.main(["export-schemas", "--out", str(tmp_path)]) == cli.EXIT_OK
    assert cli.main(["export-schemas", "--check", "--out", str(tmp_path)]) == cli.EXIT_OK


@pytest.fixture()
def temp_commands():
    added: list[str] = []

    def add(name: str, run):
        cmd = cli.Command(
            name, "test command", lambda p: p.add_argument("--n", type=int, default=0), run
        )
        cli.register(cmd)
        added.append(name)

    yield add
    for name in added:
        cli._REGISTRY.pop(name, None)


def test_error_to_exit_code_mapping(temp_commands, capsys):
    def invalid(_: argparse.Namespace) -> int:
        raise SpecInvalidError([FieldError(field="x", pointer="/x", code="c", message="m")])

    def failure(_: argparse.Namespace) -> int:
        raise SceneLabError("boom", code=ErrorCode.UNITY_TIMEOUT)

    def crash(_: argparse.Namespace) -> int:
        raise RuntimeError("unexpected")

    temp_commands("t-ok", lambda a: 0)
    temp_commands("t-gate-fail", lambda a: 1)
    temp_commands("t-invalid", invalid)
    temp_commands("t-failure", failure)
    temp_commands("t-crash", crash)
    assert cli.main(["t-ok"]) == 0
    assert cli.main(["t-gate-fail"]) == 1
    assert cli.main(["t-invalid"]) == 2
    assert cli.main(["t-failure"]) == 1
    assert cli.main(["t-crash"]) == 1
    err = capsys.readouterr().err
    assert '"code": "SPEC_INVALID"' in err and '"code": "UNITY_TIMEOUT"' in err
    assert cli.main(["t-ok", "--n", "notanumber"]) == 2  # argparse usage error


def test_duplicate_registration_is_refused():
    cmd = cli.Command("dup-test", "x", lambda p: None, lambda a: 0)
    cli.register(cmd)
    try:
        with pytest.raises(ValueError):
            cli.register(cli.Command("dup-test", "y", lambda p: None, lambda a: 0))
    finally:
        cli._REGISTRY.pop("dup-test", None)
