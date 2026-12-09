"""The S-DET and watchdog filters judge a bundle by its episode test, and refuse full-filter runs loudly."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from scenelab.stage31.calibration import BUNDLE_DIR_KEY, watchdog_samples
from scenelab.stage31.playmode_results import EPISODE_TEST, episode_verdict

ROOT = Path(__file__).resolve().parents[2]
OTHER_TEST = "SceneLab.V3.Tests.PlayMode.CarBrakingMeasurementTests.SCar1ProbesTheBrakeLimit"


def _xml(cases: list[tuple[str, str]]) -> str:
    body = "".join(
        f'<test-case id="{i}" name="{name.rsplit(".", 1)[1]}" fullname="{name}" result="{result}" />'
        for i, (name, result) in enumerate(cases)
    )
    return f'<?xml version="1.0"?><test-run><test-suite name="x">{body}</test-suite></test-run>'


def _bundle(
    root: Path,
    name: str,
    cases: list[tuple[str, str]] | None,
    *,
    exit_code: int = 0,
    wall_s: float = 100.0,
) -> Path:
    directory = root / name
    directory.mkdir(parents=True)
    summary = {
        "schema_version": "stage31-unity-suite/v1",
        "exit_code": exit_code,
        "wall_s": wall_s,
        "stages": [{"timed_out": False, "load_s": 10.0}],
    }
    (directory / "summary.json").write_text(json.dumps(summary))
    if cases is not None:
        (directory / "playmode-results.xml").write_text(_xml(cases))
    return directory


def test_the_verdict_is_the_episode_tests_own_result(tmp_path: Path) -> None:
    passed = _bundle(tmp_path, "a", [(EPISODE_TEST, "Passed")], exit_code=2)
    assert episode_verdict(passed).passed  # the suite rc is not the criterion
    failed = _bundle(tmp_path, "b", [(EPISODE_TEST, "Failed")], exit_code=0)
    assert episode_verdict(failed).status == "failed"
    missing = _bundle(tmp_path, "c", None)
    assert episode_verdict(missing).status == "missing"
    no_episode = _bundle(tmp_path, "d", [(OTHER_TEST, "Passed")])
    assert episode_verdict(no_episode).status == "refused"  # something else ran


def test_a_full_filter_run_is_refused_and_named(tmp_path: Path) -> None:
    full = _bundle(
        tmp_path,
        "full",
        [(EPISODE_TEST, "Passed"), (OTHER_TEST, "Passed"), (OTHER_TEST + "2", "Skipped")],
    )
    verdict = episode_verdict(full)
    assert verdict.status == "refused"
    assert verdict.extra_tests == (OTHER_TEST,)  # the skipped test did not execute
    assert "SCar1ProbesTheBrakeLimit" in verdict.message(full)


def test_skipped_and_ignored_tests_do_not_count(tmp_path: Path) -> None:
    rebuilt = "SceneLab.V3.Tests.PlayMode.ManualEpisodeTests.BuiltScene_RebuildsMaterialPairStateAfterLoad"
    bundle = _bundle(
        tmp_path, "gate", [(EPISODE_TEST, "Passed"), (rebuilt, "Skipped"), (OTHER_TEST, "Skipped")]
    )
    assert episode_verdict(bundle).passed


def test_watchdog_samples_judge_by_the_episode_test_and_name_refused_bundles(
    tmp_path: Path,
) -> None:
    good = _bundle(tmp_path, "good", [(EPISODE_TEST, "Passed")], wall_s=150.0, exit_code=2)
    bad = _bundle(tmp_path, "bad", [(EPISODE_TEST, "Failed")], wall_s=20.0)
    full = _bundle(tmp_path, "full", [(EPISODE_TEST, "Passed"), (OTHER_TEST, "Passed")])
    summaries = []
    for directory in (good, bad, full):
        doc = json.loads((directory / "summary.json").read_text())
        doc[BUNDLE_DIR_KEY] = str(directory)
        summaries.append(doc)
    summaries.append({"exit_code": 0, "wall_s": 5.0, "stages": []})  # no bundle: cannot be checked
    samples = watchdog_samples(summaries)
    assert samples["job_times_s"] == [150.0]
    assert samples["load_times_s"] == [10.0]
    assert samples["unhealthy_runs_skipped"] == 1
    assert samples["unchecked_runs"] == 1
    refused = samples["refused_bundles"]
    assert isinstance(refused, list) and len(refused) == 1 and "full" in refused[0]


def _determinism():
    path = ROOT / "scripts" / "stage31_determinism.py"
    spec = importlib.util.spec_from_file_location("stage31_determinism", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_the_sdet_analysis_counts_only_episode_passes_and_refuses_full_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    module = _determinism()
    job = tmp_path / "capability-5"
    _bundle(job, "fresh-1", [(EPISODE_TEST, "Passed")], exit_code=2)
    _bundle(job, "fresh-2", [(EPISODE_TEST, "Passed"), (OTHER_TEST, "Passed")])
    _bundle(job, "fresh-3", [(EPISODE_TEST, "Failed")])

    class Args:
        out = tmp_path
        write = None

    assert module.analyze(Args()) == 0
    captured = capsys.readouterr()
    assert "REFUSED" in captured.err and "fresh-2" in captured.err
    report = json.loads(captured.out)
    entry = report["jobs"]["capability-5"]
    assert entry["launches"] == 3 and entry["completed"] == 1
    assert list(entry["refused_launches"]) == ["fresh-2"]
    assert "fresh-3" in entry["not_completed"]
