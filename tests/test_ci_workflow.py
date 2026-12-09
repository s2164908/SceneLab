"""The CI workflow runs the standing checks of CONTRIBUTING.md on Linux for pull requests (WS6 item 1).

Branch protection on ``main`` requires the workflow's job to pass (DEC-12); these tests pin what can be
checked offline: it triggers only on pull requests and by hand, reads no secret and gets a
read-only token, checks out the full history that ``verify-release`` needs, runs every command of the
CONTRIBUTING.md check list verbatim, provides Node and .NET for the tests that need them, and pins every
action to a commit.  The docs fast path (``scripts/ci_scope.py``) lives inside the same required job and
fails safe: everything it skips runs unless the scope step said ``docs``.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
WORKFLOW = REPO / ".github" / "workflows" / "ci.yml"
CONTRIBUTING = REPO / "CONTRIBUTING.md"


@pytest.fixture(scope="module")
def workflow() -> dict[Any, Any]:
    data = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    assert isinstance(data, dict), f"{WORKFLOW.name} is not a YAML mapping"
    return data


def _triggers(workflow: dict[Any, Any]) -> set[str]:
    # YAML 1.1 reads a bare `on` key as the boolean true.
    triggers = workflow.get("on", workflow.get(True))
    if isinstance(triggers, str):
        return {triggers}
    return set(triggers or ())


def _steps(workflow: dict[Any, Any]) -> list[dict[str, Any]]:
    return [step for job in workflow["jobs"].values() for step in job["steps"]]


def _run_lines(workflow: dict[Any, Any]) -> list[str]:
    return [
        line.strip()
        for step in _steps(workflow)
        for line in str(step.get("run", "")).splitlines()
        if line.strip()
    ]


def _contributing_checks() -> list[str]:
    """The commands of the bash block under "Checks before a pull request" in CONTRIBUTING.md."""
    text = CONTRIBUTING.read_text(encoding="utf-8")
    _, found, section = text.partition("## Checks before a pull request")
    assert found, "CONTRIBUTING.md lost its 'Checks before a pull request' section"
    block = re.search(r"```bash\n(.*?)```", section, re.DOTALL)
    assert block is not None, "CONTRIBUTING.md lost the bash block of its check list"
    return [line.strip() for line in block.group(1).splitlines() if line.strip()]


def test_workflow_triggers_only_on_pull_requests_and_by_hand(workflow):
    assert _triggers(workflow) == {"pull_request", "workflow_dispatch"}


def test_workflow_reads_no_secret_and_gets_a_read_only_token(workflow):
    text = WORKFLOW.read_text(encoding="utf-8")
    assert re.search(r"\$\{\{[^}]*\bsecrets\b", text) is None, "the workflow must use no secret"
    assert workflow.get("permissions") == {"contents": "read"}
    for name, job in workflow["jobs"].items():
        assert job.get("permissions", {"contents": "read"}) == {"contents": "read"}, name


def test_workflow_checks_out_the_full_history_without_keeping_the_token(workflow):
    """``verify-release`` resolves the manifest's ``source_revision`` with ``git cat-file``."""
    checkouts = [
        step
        for step in _steps(workflow)
        if str(step.get("uses", "")).startswith("actions/checkout@")
    ]
    assert checkouts, "the workflow never checks out the repository"
    for step in checkouts:
        options = step.get("with", {})
        assert options.get("fetch-depth") == 0, "a shallow clone cannot resolve source_revision"
        assert options.get("persist-credentials") is False


def test_workflow_runs_every_check_of_contributing_verbatim(workflow):
    checks = _contributing_checks()
    assert any("pytest" in check for check in checks), checks
    lines = _run_lines(workflow)
    missing = [
        check
        for check in checks
        if not any(line == check or line.startswith(check + " ") for line in lines)
    ]
    assert not missing, f"CONTRIBUTING.md checks the workflow does not run: {missing}"


def test_workflow_runs_on_a_pinned_x86_64_linux_image(workflow):
    """pgserver, the embedded PostgreSQL behind the database tests, ships no Linux arm64 wheel."""
    for name, job in workflow["jobs"].items():
        assert re.fullmatch(r"ubuntu-\d{2}\.\d{2}", str(job.get("runs-on"))), (name, job["runs-on"])


def test_workflow_provides_node_and_dotnet_for_the_tests_that_need_them(workflow):
    """The n8n Code-node tests need Node; the Roslyn validator test needs the .NET SDK."""
    uses = [str(step.get("uses", "")) for step in _steps(workflow)]
    assert any(action.startswith("actions/setup-node@") for action in uses)
    assert any(action.startswith("actions/setup-dotnet@") for action in uses)
    # The Roslyn test passes with "unavailable" when the wrapper finds no SDK, so the workflow must
    # prove that scripts/dotnet.sh reaches one before the suite runs.
    assert any(line.startswith("scripts/dotnet.sh ") for line in _run_lines(workflow))


def test_every_action_is_pinned_to_a_commit(workflow):
    for step in _steps(workflow):
        if "uses" in step:
            assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", step["uses"]), step["uses"]


def test_fast_and_slow_subsets_both_gate_the_same_job(workflow):
    assert len(workflow["jobs"]) == 1
    steps = _steps(workflow)
    pytest_steps = {
        step["id"]: step for step in steps if str(step.get("id", "")).startswith("pytest")
    }
    assert set(pytest_steps) == {"pytest_docs", "pytest_fast", "pytest_slow"}
    for step in pytest_steps.values():
        assert not step.get("continue-on-error", False)
        assert "success()" not in step["if"]
        assert "steps.sync.outcome == 'success'" in step["if"]
        assert "--durations=" in step["run"]  # the slowest tests are reported on every run
    assert '-m "not slow"' in pytest_steps["pytest_fast"]["run"]
    assert '-m "slow"' in pytest_steps["pytest_slow"]["run"]
    summary = next(step for step in steps if "job summary" in step.get("name", ""))
    assert "pytest-$part.txt" in summary["run"] and "fast slow" in summary["run"]
    assert "slowest" in summary["run"]


def test_the_required_job_keeps_its_name(workflow):
    """Branch protection requires the job by this name (DEC-12); the fast path is inside it."""
    (job,) = workflow["jobs"].values()
    assert job["name"] == "Standing checks (Linux)"


FAST_PATH_SKIPS = (
    "mypy (win32 view)",
    "mypy (linux view)",
    "mypy (darwin view)",
    "Install Node 24 for the n8n Code-node tests",
    "Put the .NET SDK where scripts/dotnet.sh looks for it",
    "Install the .NET 8 SDK for the Roslyn validator test",
    "Build the Roslyn extension validator through scripts/dotnet.sh",
    "pytest (fast)",
    "pytest (slow)",
)


def test_the_docs_fast_path_fails_safe(workflow):
    """Every step the fast path skips runs unless the scope step said exactly ``docs``: a scope step
    that fails or prints nothing leaves the full suite running."""
    steps = {step.get("name"): step for step in _steps(workflow)}
    for name in FAST_PATH_SKIPS:
        condition = steps[name]["if"]
        assert "steps.scope.outputs.scope != 'docs'" in condition, name
        assert "== 'full'" not in condition, name
    docs = steps["pytest (docs fast path)"]
    assert "steps.scope.outputs.scope == 'docs'" in docs["if"]
    scope = steps["Decide the scope (docs fast path or full suite)"]
    assert not scope.get("continue-on-error", False)
    assert "scripts/ci_scope.py" in scope["run"] and '"$BASE_SHA"' in scope["run"]
    assert scope["env"]["BASE_SHA"] == "${{ github.event.pull_request.base.sha }}"


def test_the_docs_fast_path_keeps_the_cheap_checks(workflow):
    """ruff, the schema check and verify-release run on every pull request, whatever the scope."""
    steps = {step.get("name"): step for step in _steps(workflow)}
    for name in (
        "ruff check",
        "ruff format --check",
        "export-schemas --check",
        "Stage 3.1 task sets are current",
        "Stage 3.1 scene jobs are current",
        "Stage 3.1 references are current",
        "Stage 3.1 lock is current",
        "Stage 3.1 offline suites",
        "shared modules byte-identity (S3-B21)",
        "verify-release",
    ):
        assert "scope" not in steps[name].get("if", ""), name


def test_no_step_output_is_expanded_inside_a_script(workflow):
    """Outputs reach the shell through env (no template injection into the script text)."""
    for step in _steps(workflow):
        assert "${{ steps." not in str(step.get("run", "")), step.get("name")
