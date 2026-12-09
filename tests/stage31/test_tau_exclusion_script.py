"""DEC-131 in the scripts: analyze takes --exclude-episode, merge carries the record, check honours it."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


tau_script = _load("stage31_tau")
det_script = _load("stage31_determinism")

RECORD = {
    "job": "capability-6",
    "launch": "fresh-3",
    "episode": "control",
    "reason": "crest fall (DEC-130)",
}


def test_the_exclusion_option_parses_job_launch_episode_and_reason() -> None:
    parsed = det_script.parse_exclusion("capability-6/fresh-3/control=crest fall (DEC-130)")
    assert parsed.to_dict() == RECORD
    for bad in ("capability-6/fresh-3=why", "capability-6/fresh-3/control", "a/b/c/d=r"):
        with pytest.raises(ValueError, match="--exclude-episode"):
            det_script.parse_exclusion(bad)


def _write_launch(directory: Path) -> None:
    directory.mkdir(parents=True)
    (directory / "summary.json").write_text("{}")


def test_analyze_excludes_the_named_episode_and_records_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for k in range(1, 6):
        _write_launch(tmp_path / "capability-6" / f"fresh-{k}")
    control = {1: 0.87, 2: 0.871, 3: 0.2, 4: 0.869, 5: 0.87}

    def scalars(directory: Path) -> dict[str, float]:
        k = int(directory.name.split("-")[1])
        return {"h.final_y_m": 0.5, "control.h.final_y_m": control[k]}

    monkeypatch.setattr(det_script, "launch_scalars", scalars)
    monkeypatch.setattr(det_script, "evidence_hashes", lambda d: {"f": d.name})
    monkeypatch.setattr(det_script, "tau_launches_share_one_draw", lambda ok: (True, "one draw"))
    monkeypatch.setattr(
        det_script,
        "episode_verdict",
        lambda p: SimpleNamespace(passed=True, status="ok", detail="", message=lambda q: ""),
    )
    report = tmp_path / "report.json"
    args = SimpleNamespace(
        out=tmp_path,
        write=report,
        exclude_episode=[det_script.parse_exclusion("capability-6/fresh-3/control=crest fall")],
    )
    assert det_script.analyze(args) == 0
    job = json.loads(report.read_text())["jobs"]["capability-6"]
    assert job["tau"]["control.h.final_y_m"] == pytest.approx(0.004)
    assert job["tau"]["h.final_y_m"] == 0.001
    assert job["excluded_episodes"] == [
        {
            "job": "capability-6",
            "launch": "fresh-3",
            "episode": "control",
            "reason": "crest fall",
        }
    ]
    # the raw spread stays in the report: the outlier is recorded, not hidden
    assert job["max_spread_by_metric"]["control.h.final_y_m"] == pytest.approx(0.671)


def test_analyze_refuses_an_exclusion_that_names_no_launch(tmp_path: Path) -> None:
    for k in range(1, 6):
        _write_launch(tmp_path / "capability-6" / f"fresh-{k}")
    args = SimpleNamespace(
        out=tmp_path,
        write=None,
        exclude_episode=[det_script.parse_exclusion("capability-6/fresh-9/control=typo")],
    )
    with pytest.raises(ValueError, match="fresh-9"):
        det_script.analyze(args)


def test_merge_carries_the_exclusions_into_the_tau_file() -> None:
    entry = {
        "completed": 5,
        "launches": 5,
        "one_draw": True,
        "tau": {"a": 0.1},
        "excluded_episodes": [RECORD],
    }
    merged = tau_script.merge_taus([{"jobs": {"capability-6": entry}}])
    assert merged["exclusions"] == [RECORD]
    assert merged["problems"] == []
    plain = tau_script.merge_taus([{"jobs": {"capability-6": {**entry, "excluded_episodes": []}}}])
    assert "exclusions" not in plain  # a plain run's tau file keeps its shape
    assert "exclusions" not in tau_script.merge_taus(
        [{"jobs": {"capability-6": {k: v for k, v in entry.items() if k != "excluded_episodes"}}}]
    )


def test_pair_failures_skip_an_excluded_episode_of_the_excluded_launch_only() -> None:
    launches = [
        {"h": 0.5, "control.h": 0.87},
        {"h": 0.5, "control.h": 0.871},
        {"h": 0.9, "control.h": 0.2},
    ]
    tau = {"h": 0.001, "control.h": 0.01}
    full = tau_script.pair_failures(launches, tau)
    assert any(f.startswith("control.h:") for f in full)
    excluded = [frozenset(), frozenset(), frozenset({"control"})]
    kept = tau_script.pair_failures(launches, tau, excluded=excluded)
    assert not any(f.startswith("control.h:") for f in kept)
    assert any(f.startswith("h:") for f in kept)  # the hazard metric of that launch still counts


def test_a_verdict_flip_at_an_excluded_launch_is_accepted_and_recorded_any_other_fails() -> None:
    verdicts = [(True, "A"), (True, "A"), (False, "A"), (True, "A"), (True, "A")]
    flips = tau_script.verdict_flips(verdicts)
    assert flips == ["launch 2: (False, 'A') != (True, 'A')"]
    accepted, failed = tau_script.split_accepted_flips(flips, accepted_launches={2: "crest fall"})
    assert failed == []
    assert accepted == [{"flip": flips[0], "reason": "crest fall"}]
    accepted, failed = tau_script.split_accepted_flips(flips, accepted_launches={4: "crest fall"})
    assert accepted == [] and failed == flips


def test_the_reference_verdict_is_the_first_launch_that_is_not_excluded() -> None:
    verdicts = [(False, "A"), (True, "A"), (True, "A")]
    assert tau_script.verdict_flips(verdicts, reference=1) == [
        "launch 0: (False, 'A') != (True, 'A')"
    ]


CONTROL_FAILED = [
    "benign_control",
    "control_control_safe",
    "control_derived_control_outcome",
    "task_control_outcome",
]


def _detail(failed: list[str], safety: str | None = None, control_safety: bool = False) -> dict:
    return {"failed": failed, "safety_violation": safety, "control_safety": control_safety}


def _check_fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verdict_of) -> Path:
    import scenelab.verify_v3.determinism as determinism

    for k in range(1, 6):
        _write_launch(tmp_path / "capability-6" / f"fresh-{k}")
    control = {1: 0.87, 2: 0.871, 3: 0.2, 4: 0.869, 5: 0.87}
    monkeypatch.setattr(
        determinism,
        "launch_scalars",
        lambda d: {"h": 0.5, "control.h": control[int(d.name.split("-")[1])]},
    )
    monkeypatch.setattr(tau_script, "_tasks", lambda: {})
    monkeypatch.setattr(tau_script, "_verify_launch", lambda d, tasks: verdict_of(d.name))
    return tmp_path


def _fall_in_the_control(name: str) -> tuple[bool, str | None, dict]:
    if name == "fresh-3":
        return False, "SAFE_STOP_SHORELINE", _detail(CONTROL_FAILED, "water_entry", True)
    return True, "SAFE_STOP_SHORELINE", _detail([])


TAU = {"h": 0.001, "control.h": 0.01}


def test_check_honours_the_exclusions_of_the_tau_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = _check_fixture(tmp_path, monkeypatch, _fall_in_the_control)
    strict = tau_script.check(out, TAU)
    assert strict["passed"] is False  # no exclusion recorded: the fall fails the acceptance
    result = tau_script.check(out, TAU, exclusions=[RECORD], report_exclusions=[RECORD])
    job = result["jobs"]["capability-6"]
    assert job["tau_failures"] == []
    assert job["verdict_flips"] == []
    assert job["accepted_verdict_flips"][0]["reason"] == "crest fall (DEC-130)"
    assert job["exclusions"] == [RECORD]
    assert job["passed"] is True and result["passed"] is True
    # an exclusion that names a launch that is not there is a problem, not a silent pass
    typo = tau_script.check(
        out,
        TAU,
        exclusions=[{**RECORD, "launch": "fresh-9"}],
        report_exclusions=[{**RECORD, "launch": "fresh-9"}],
    )
    assert typo["passed"] is False


def test_a_flip_with_another_outcome_at_the_excluded_launch_still_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def verdict(name: str) -> tuple[bool, str | None, dict]:
        if name == "fresh-3":
            return False, "SAFETY_VIOLATION_water_entry", _detail(CONTROL_FAILED)
        return True, "SAFE_STOP_SHORELINE", _detail([])

    out = _check_fixture(tmp_path, monkeypatch, verdict)
    result = tau_script.check(out, TAU, exclusions=[RECORD], report_exclusions=[RECORD])
    assert result["jobs"]["capability-6"]["verdict_flips"]
    assert result["passed"] is False


def test_a_flip_caused_by_a_hazard_predicate_at_the_excluded_launch_still_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def verdict(name: str) -> tuple[bool, str | None, dict]:
        if name == "fresh-3":
            return False, "SAFE_STOP_SHORELINE", _detail(["no_unintended_contact", *CONTROL_FAILED])
        return True, "SAFE_STOP_SHORELINE", _detail([])

    out = _check_fixture(tmp_path, monkeypatch, verdict)
    result = tau_script.check(out, TAU, exclusions=[RECORD], report_exclusions=[RECORD])
    assert result["jobs"]["capability-6"]["verdict_flips"]
    assert "accepted_verdict_flips" not in result["jobs"]["capability-6"]
    assert result["passed"] is False


def test_the_attribution_names_the_control_predicates_and_the_control_safety_event() -> None:
    accept = tau_script.excluded_episode_only
    control = frozenset({"control"})
    assert accept(_detail(CONTROL_FAILED, "water_entry", True), control)
    assert accept(_detail([]), control)  # a pass or a failure with nothing hazard-side
    assert not accept(_detail(["momentum_balance"]), control)
    assert not accept(_detail(["compile_fidelity"]), control)
    assert not accept(_detail(["task_expected_outcome"]), control)
    assert not accept(
        _detail(CONTROL_FAILED, "water_entry", False), control
    )  # a hazard-side safety violation
    assert not accept(
        _detail(CONTROL_FAILED, None), frozenset({"hazard"})
    )  # a hazard exclusion accepts nothing
    assert not accept(_detail(CONTROL_FAILED, None), frozenset())


def test_check_validates_the_exclusions_it_reads_from_the_tau_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = _check_fixture(tmp_path, monkeypatch, _fall_in_the_control)
    four_hazard = [
        {"job": "capability-6", "launch": f"fresh-{k}", "episode": "hazard", "reason": "r"}
        for k in (1, 2, 3, 4)
    ]
    two_control = [RECORD, {**RECORD, "launch": "fresh-4"}]
    for bad in (
        four_hazard,
        two_control,
        [{**RECORD, "episode": "warmup"}],
        [{**RECORD, "reason": ""}],
        [{"job": "capability-6", "launch": "fresh-3"}],
        [{**RECORD, "job": "capability-9"}],
    ):
        result = tau_script.check(out, TAU, exclusions=bad, report_exclusions=bad)
        assert result["passed"] is False, bad
        assert result["problems"], bad


def test_check_requires_the_tau_files_exclusions_to_equal_the_sdet_reports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = _check_fixture(tmp_path, monkeypatch, _fall_in_the_control)
    # the tau file carries an exclusion the report never recorded (a hand edit), or none where the report has one
    for exclusions, report in (
        ([RECORD], []),
        ([], [RECORD]),
        ([RECORD], [{**RECORD, "reason": "reworded"}]),
        ([RECORD], [{**RECORD, "launch": "fresh-4"}]),
    ):
        result = tau_script.check(out, TAU, exclusions=exclusions, report_exclusions=report)
        assert result["passed"] is False, (exclusions, report)
        assert "differ from the S-DET report" in " ".join(result["problems"])
    # exclusions without a report to confirm them are refused; no exclusions and no report is the plain path
    unconfirmed = tau_script.check(out, TAU, exclusions=[RECORD])
    assert unconfirmed["passed"] is False and "--report" in " ".join(unconfirmed["problems"])
    assert "problems" not in tau_script.check(
        out, TAU
    )  # (it fails on the verdict flip, not on a problem)


def test_the_exclusion_comparison_ignores_order_and_nothing_else() -> None:
    other = {**RECORD, "job": "capability-5", "launch": "fresh-2"}
    assert tau_script.exclusion_mismatch([RECORD, other], [other, RECORD]) == []
    assert tau_script.exclusion_mismatch([], None) == []
    assert tau_script.exclusion_mismatch([], []) == []
