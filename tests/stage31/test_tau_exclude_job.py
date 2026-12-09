"""DEC-136: a job whose launches all fall (cap 3, DEC-90) stays out of the merged tau; its verdict flips are still checked."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
spec = importlib.util.spec_from_file_location("stage31_tau", SCRIPTS / "stage31_tau.py")
assert spec and spec.loader
tau_script = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = tau_script
spec.loader.exec_module(tau_script)

REASON = "cap 3 falls on every launch (DEC-90): its spread is flailing, not a tolerance (DEC-136)"


def _job(tau: dict[str, float]) -> dict:
    return {"completed": 5, "launches": 5, "one_draw": True, "tau": tau}


REPORT = {
    "jobs": {
        "capability-3": _job({"contacts.impulse_sum_ns": 2755.0, "a": 0.5}),
        "capability-5": _job({"contacts.impulse_sum_ns": 0.002, "a": 0.001}),
    }
}


def test_merge_leaves_the_excluded_job_out_and_records_it() -> None:
    merged = tau_script.merge_taus([REPORT], excluded_jobs={"capability-3": REASON})
    assert merged["tau"] == {"a": 0.001, "contacts.impulse_sum_ns": 0.002}
    assert merged["excluded_jobs"] == [{"job": "capability-3", "reason": REASON}]
    assert "0:capability-3" not in merged["jobs"]
    assert merged["problems"] == []


def test_a_plain_merge_has_no_excluded_jobs_key() -> None:
    assert "excluded_jobs" not in tau_script.merge_taus([REPORT])


def test_merge_refuses_an_excluded_job_that_no_report_has() -> None:
    merged = tau_script.merge_taus([REPORT], excluded_jobs={"capability-4": REASON})
    assert any("capability-4" in problem for problem in merged["problems"])


def test_merge_refuses_a_reasonless_exclusion() -> None:
    merged = tau_script.merge_taus([REPORT], excluded_jobs={"capability-3": ""})
    assert merged["problems"]


def test_the_option_parses_job_and_reason() -> None:
    assert tau_script.parse_excluded_job("capability-3=falls") == ("capability-3", "falls")
    for bad in ("capability-3", "=why", "capability-3="):
        with pytest.raises(ValueError, match="--exclude-job"):
            tau_script.parse_excluded_job(bad)


def _write_launch(directory: Path) -> None:
    directory.mkdir(parents=True)
    (directory / "summary.json").write_text("{}")


def _fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flip: bool) -> Path:
    import scenelab.verify_v3.determinism as determinism

    for k in range(1, 6):
        _write_launch(tmp_path / "capability-3" / f"fresh-{k}")
    wild = {1: 0.0, 2: 50.0, 3: 1.0, 4: 90.0, 5: 3.0}
    monkeypatch.setattr(
        determinism, "launch_scalars", lambda d: {"x": wild[int(d.name.split("-")[1])]}
    )
    monkeypatch.setattr(tau_script, "_tasks", lambda: {})

    def verdict(directory: Path, tasks: object) -> tuple[bool, str | None, dict]:
        passed = not (flip and directory.name == "fresh-4")
        return passed, "SAFE_STOP_CLIFF", {"failed": [], "safety_violation": None}

    monkeypatch.setattr(tau_script, "_verify_launch", verdict)
    return tmp_path


def test_check_skips_the_tau_pairs_of_the_excluded_job_and_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = _fixture(tmp_path, monkeypatch, flip=False)
    tau = {"x": 0.001}
    assert tau_script.check(out, tau)["passed"] is False  # the flailing spread fails a tight tau
    result = tau_script.check(out, tau, excluded_jobs={"capability-3": REASON})
    job = result["jobs"]["capability-3"]
    assert job["tau_failures"] == []
    assert job["tau_excluded"] == REASON
    assert job["passed"] is True and result["passed"] is True


def test_check_still_fails_a_verdict_flip_in_the_excluded_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = _fixture(tmp_path, monkeypatch, flip=True)
    result = tau_script.check(out, {"x": 0.001}, excluded_jobs={"capability-3": REASON})
    job = result["jobs"]["capability-3"]
    assert job["verdict_flips"]
    assert job["passed"] is False and result["passed"] is False
