"""The CI scope decision (``scripts/ci_scope.py``): the docs fast path only for documents and evidence
that no code reads, the full suite for anything else, and never a fail-open."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from scripts import ci_scope
from scripts.ci_scope import CORE_TESTS, decide


def tree(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    for core in CORE_TESTS:
        (root / core).parent.mkdir(parents=True, exist_ok=True)
        (root / core).write_text("def test_core():\n    pass\n", encoding="utf-8")
    return root


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    return tree(
        tmp_path,
        {
            "src/scenelab/agents/visual_gate.py": 'REPORT = ROOT / "artifacts" / "vision-calibration-linux"\n',
            "src/scenelab/eval/release.py": 'DOCS = ["docs/status.md", "README.md"]\n',
            "scripts/stage3_assets.py": 'MANIFEST = "docs/stage3/assets/catalogue_manifest_draft.json"\n',
            "tests/eval/test_rater_package.py": 'PATH = "docs/stage3/rater_instructions/session1.md"\n',
            "tests/trace_support.py": 'EVIDENCE = REPO / "artifacts" / "telemetry-v2-r3"\n',
            "tests/runs_v2/test_unity_exec.py": 'RECORDED = REPO / "artifacts" / "jackal-r4"\n',
        },
    )


def test_documents_and_unread_evidence_take_the_fast_path_with_the_core_tests(repo: Path) -> None:
    scope = decide(["docs/status.md", "docs/stage3/HANDOFF.md", "artifacts/release-v1.json"], repo)
    assert scope.scope == "docs" and set(CORE_TESTS) <= set(scope.tests)
    # The release machinery names status.md, but verify-release checks it on every run.
    assert scope.lines()[0] == "scope=docs" and scope.lines()[2].startswith("tests=")


def test_a_test_that_names_a_changed_file_or_evidence_directory_runs_on_the_fast_path(
    repo: Path,
) -> None:
    scope = decide(
        ["docs/stage3/rater_instructions/session1.md", "artifacts/jackal-r4/x.json"], repo
    )
    assert scope.scope == "docs"
    assert {"tests/eval/test_rater_package.py", "tests/runs_v2/test_unity_exec.py"} <= set(
        scope.tests
    )


@pytest.mark.parametrize(
    ("changed", "why"),
    [
        (["src/scenelab/cli.py"], "outside docs"),
        (["docs/status.md", "tests/test_x.py"], "outside docs"),
        ([".github/workflows/ci.yml"], "outside docs"),
        (["config/policy.yaml"], "outside docs"),
        (["fixtures/v2/scenes/a.json"], "outside docs"),
        (["docs/stage3/assets/catalogue_manifest_draft.json"], "outside docs"),
        (["artifacts/vision-calibration-linux/report.json"], "reads 'vision-calibration-linux'"),
        (["artifacts/telemetry-v2-r3/apartment/summary.json"], "support module"),
        ([], "no changed files"),
    ],
)
def test_everything_else_takes_the_full_path(repo: Path, changed: list[str], why: str) -> None:
    scope = decide(changed, repo)
    assert scope.scope == "full" and why in scope.reason
    assert not any(line.startswith("tests=") for line in scope.lines())


def test_a_generic_name_is_matched_with_its_folder(repo: Path) -> None:
    writer = repo / "scripts" / "render.py"
    writer.write_text('pages[out / "README.md"] = text\n', encoding="utf-8")
    assert decide(["README.md", "docs/stage3/README.md"], repo).scope == "docs"
    writer.write_text('PLAN = "docs/stage3/README.md"\n', encoding="utf-8")
    assert decide(["docs/stage3/README.md"], repo).scope == "full"


def test_a_root_markdown_file_is_a_document_but_a_nested_one_outside_docs_is_not(
    repo: Path,
) -> None:
    assert decide(["CONTRIBUTING.md"], repo).scope == "docs"
    assert decide(["prompts/v2/planner.md"], repo).scope == "full"
    assert decide(["reports/deepseek_probes.md"], repo).scope == "full"


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, check=True
    ).stdout.strip()


def test_the_changed_files_include_both_sides_of_a_rename_and_deletions(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "ci@example.invalid")
    _git(tmp_path, "config", "user.name", "ci")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text("a\n" * 50)
    (tmp_path / "src.py").write_text("x = 1\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "base")
    base = _git(tmp_path, "rev-parse", "HEAD")
    _git(tmp_path, "mv", "docs/a.md", "docs/b.md")
    _git(tmp_path, "rm", "-q", "src.py")
    _git(tmp_path, "commit", "-q", "-m", "change")
    assert ci_scope.changed_files(base, "HEAD", tmp_path) == ["docs/a.md", "docs/b.md", "src.py"]


def test_no_base_or_an_error_is_the_full_suite(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out.txt"
    assert ci_scope.main(["--github-output", str(out)]) == 0
    assert out.read_text().splitlines()[0] == "scope=full"
    assert ci_scope.main(["--base", "0" * 40, "--head", "HEAD"]) == 0  # an unknown commit
    assert capsys.readouterr().out.splitlines()[-2] == "scope=full"
