from __future__ import annotations

import json
from pathlib import Path

import pytest
from scripts import stage31_lock

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.v3.capability import ROW_BY_NUMBER
from scenelab.contracts.v3.truth import TaskTruthV3, expected_control_outcome
from scenelab.paths import repo_root
from scenelab.stage31.lock import (
    REQUIRED_PUBLIC_TASK_SETS,
    REQUIRED_SEALED_TASK_SETS,
    check_lock,
    lock_document,
    public_task_set_paths,
    sealed_task_set_paths,
    write_lock,
)
from scenelab.stage31.task_sets import TaskSet, TaskSpec

REPO = repo_root()
TASKS = [
    REPO / "benchmarks" / "stage31" / f"{name}.json"
    for name in ("C", "D", "D-fail", "MEV-dev", "MEV")
]


def _write_sealed_directory(directory: Path) -> None:
    directory.mkdir()
    for set_name in ("R1", "R2", "O1", "O2"):
        for suffix in ("json", "spare.json"):
            spare = suffix == "spare.json"
            tasks = []
            for capability in range(1, 10):
                task_id = f"{set_name.lower()}-c{capability}" + ("-spare" if spare else "")
                prompt = f"Sealed {set_name} task for capability {capability}; spare={spare}."
                row = ROW_BY_NUMBER[capability]
                outcome = sorted(row.hazard_outcomes)[0]
                tasks.append(
                    TaskSpec(
                        task_id=task_id,
                        capability=capability,
                        task_kind=set_name,
                        prompt=prompt,
                        truth=TaskTruthV3(
                            truth_id=f"truth-{task_id}",
                            task_id=task_id,
                            set_id=set_name,
                            capability=capability,
                            prompt_sha256=sha256_hex(prompt.encode()),
                            required_elements=[
                                {
                                    "element_id": "capability",
                                    "kind": "capability",
                                    "value": capability,
                                    "pointer": "/capability",
                                }
                            ],
                            expected_outcome=outcome,
                            control_outcome=expected_control_outcome(capability, outcome),
                            hazard_outcomes=sorted(row.hazard_outcomes),
                            sealed=True,
                        ),
                    )
                )
            task_set = TaskSet(set_id=set_name, tasks=tasks, sealed=True)
            (directory / f"{set_name}.{suffix}").write_text(
                task_set.model_dump_json(indent=2) + "\n",
                encoding="utf-8",
            )


def test_the_draft_lock_pins_public_sets_and_names_every_freeze_gap() -> None:
    lock = lock_document(repo=REPO, task_sets=TASKS)
    assert set(lock["task_sets"]) == REQUIRED_PUBLIC_TASK_SETS
    assert set(lock["task_truth_sha256"]) == REQUIRED_PUBLIC_TASK_SETS
    assert lock["template_sha256"] is not None
    pending = "\n".join(lock["pending"])
    assert "sealed rehearsal and official hashes" in pending
    # The runtime lock is RC0's gap: pending exactly until config/runtime.v3.lock.json is written (RC0, integration 178).
    assert ("runtime.v3.lock.json" in pending) == (
        not (REPO / "config" / "runtime.v3.lock.json").is_file()
    )
    assert "per-metric tau" in pending
    assert "stabiliser bound" in pending
    # every actor's a_cal is measured (S-JACKAL, the last one, 30 Oct): none is pending any more
    assert "a_cal" not in pending
    assert "memory freeze" in pending


@pytest.mark.xfail(
    strict=True,
    reason="isarc27/site-tasks widens the grammar with the site shells by design (user decision Q4, 2026-11-02); config/stage31.lock.json stays frozen",
)
def test_check_lock_ignores_only_code_commit_and_tracks_all_inputs(tmp_path: Path) -> None:
    lock = lock_document(repo=REPO, task_sets=TASKS, code_commit="a" * 40)
    path = tmp_path / "stage31.lock.json"
    write_lock(path, lock)
    assert check_lock(path, repo=REPO, task_sets=TASKS) == []
    changed = json.loads(path.read_text())
    changed["thresholds"]["cliff_stop_distance_m"] = 0.9
    path.write_text(json.dumps(changed))
    assert any("thresholds" in problem for problem in check_lock(path, repo=REPO, task_sets=TASKS))


def test_a_frozen_lock_cannot_claim_unmeasured_data() -> None:
    with pytest.raises(ValueError, match="cannot have pending"):
        lock_document(repo=REPO, task_sets=TASKS, status="frozen_rc1")


def test_all_four_sealed_sets_are_required() -> None:
    assert {"R1", "R2", "O1", "O2"} == REQUIRED_SEALED_TASK_SETS


def test_public_task_set_defaults_are_complete_and_ordered() -> None:
    paths = public_task_set_paths(REPO)
    assert [path.stem for path in paths] == sorted(REQUIRED_PUBLIC_TASK_SETS)
    assert all(path.is_file() for path in paths)


def test_cli_check_defaults_to_all_public_sets(capsys: pytest.CaptureFixture[str]) -> None:
    """The standing CI command supplies no task arguments.

    CI cannot see the sealed sets or the memory freeze, so it checks with DEC-111's --allow-unverified: a frozen lock
    then lists exactly those firewalled inputs as unverified, and every other key is still compared.
    """
    assert stage31_lock.main(["--check", "--allow-unverified"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is True
    assert report["problems"] == []
    firewalled = {
        "memory_freeze_sha256",
        *(f"task_sets.{name}" for name in ("O1", "O2", "R1", "R2")),
    }
    assert set(report["unverified"]) <= firewalled
    committed = json.loads((REPO / "config" / "stage31.lock.json").read_text(encoding="utf-8"))
    if committed["status"] in {"frozen_rc1", "frozen_rc2"}:
        # a frozen lock pins every sealed set and the memory freeze, so all five are unverified here
        assert set(report["unverified"]) == firewalled
        # ... and it is verified at the commit that froze it (the RC1 lock: 2caf761d), whatever HEAD has changed since
        assert report["verified_at"] == stage31_lock.freezing_commit(REPO, committed["status"])
        assert isinstance(report["drift"], list)


@pytest.mark.xfail(
    strict=True,
    reason="isarc27/site-tasks widens the grammar with the site shells by design (user decision Q4, 2026-11-02); config/stage31.lock.json stays frozen",
)
def test_cli_pins_sealed_hashes_without_exposing_prompt_text(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sealed = tmp_path / "sealed"
    _write_sealed_directory(sealed)
    output = tmp_path / "stage31.lock.json"

    assert (
        stage31_lock.main(
            [
                "--write",
                "--sealed-directory",
                str(sealed),
                "--out",
                str(output),
            ]
        )
        == 0
    )
    write_stdout = capsys.readouterr().out
    assert "Sealed " not in write_stdout
    document = json.loads(output.read_text())
    assert set(document["task_sets"]) == REQUIRED_PUBLIC_TASK_SETS | REQUIRED_SEALED_TASK_SETS
    assert all(document["task_sets"][name]["sealed"] for name in REQUIRED_SEALED_TASK_SETS)
    assert not any("sealed rehearsal" in item for item in document["pending"])

    assert (
        stage31_lock.main(
            [
                "--check",
                "--sealed-directory",
                str(sealed),
                "--out",
                str(output),
            ]
        )
        == 0
    )
    check_stdout = capsys.readouterr().out
    assert "Sealed " not in check_stdout
    assert json.loads(check_stdout)["ok"] is True


def test_a_sealed_directory_without_its_spare_is_refused(tmp_path: Path) -> None:
    sealed = tmp_path / "sealed"
    _write_sealed_directory(sealed)
    (sealed / "O1.spare.json").unlink()

    with pytest.raises(ValueError, match="sealed set"):
        sealed_task_set_paths(sealed)


# ---- the K0 grammar freeze in the lock ------------------------------------------------------------------


@pytest.mark.xfail(
    strict=True,
    reason="isarc27/site-tasks widens the grammar with the site shells by design (user decision Q4, 2026-11-02); config/stage31.lock.json stays frozen",
)
def test_the_lock_pins_the_frozen_grammar_tables() -> None:
    from scenelab.contracts.common import hash_json
    from scenelab.contracts.v3 import grammar

    committed = json.loads((REPO / "config" / "stage31.lock.json").read_text(encoding="utf-8"))
    block = committed["grammar"]
    assert block["status"] == "frozen_k0" == block["module_status"]
    assert (
        block["tables_sha256"] == block["snapshot_tables_sha256"] == hash_json(grammar.snapshot())
    )
    assert "grammar and TaskTruth freeze (K0)" not in committed["pending"]


@pytest.mark.xfail(
    strict=True,
    reason="isarc27/site-tasks widens the grammar with the site shells by design (user decision Q4, 2026-11-02); config/stage31.lock.json stays frozen",
)
def test_a_change_to_a_grammar_table_fails_the_lock_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scenelab.contracts.v3 import grammar

    path = tmp_path / "stage31.lock.json"
    write_lock(path, lock_document(task_sets=public_task_set_paths(REPO)))
    assert check_lock(path, task_sets=public_task_set_paths(REPO)) == []
    real = grammar.snapshot

    def widened() -> dict:
        tables = real()
        tables["parameter_ranges"] = {**tables["parameter_ranges"], "a_new_range_m": [0.0, 1.0]}
        return tables

    monkeypatch.setattr(grammar, "snapshot", widened)
    problems = check_lock(path, task_sets=public_task_set_paths(REPO))
    assert any(problem.startswith("grammar:") for problem in problems)
    assert any("frozen snapshot" in problem for problem in problems)


def test_a_frozen_snapshot_with_an_unfrozen_module_fails_the_lock_check() -> None:
    from scenelab.stage31.lock import grammar_freeze_problems

    good = {
        "status": "frozen_k0",
        "module_status": "frozen_k0",
        "snapshot_tables_sha256": "x",
        "tables_sha256": "x",
    }
    assert grammar_freeze_problems(good) == []
    assert grammar_freeze_problems({**good, "module_status": "draft_pre_k0"})
    assert grammar_freeze_problems({**good, "tables_sha256": "y"})
    assert grammar_freeze_problems({**good, "status": "k0_freeze_candidate"}) == []


def test_a_plain_repin_keeps_the_committed_stabiliser_bound(tmp_path: Path) -> None:
    """DEC-105: the gate's ``--write --replace`` must not wipe the DEC-61 bound the lock pins (100)."""
    committed = json.loads((REPO / "config" / "stage31.lock.json").read_text(encoding="utf-8"))
    assert committed["stabiliser_bound_nm"] == 100.0
    target = tmp_path / "lock.json"
    assert stage31_lock.main(["--write", "--replace", "--out", str(target)]) == 0
    assert json.loads(target.read_text(encoding="utf-8"))["stabiliser_bound_nm"] == 100.0
    # an explicit value still wins
    assert (
        stage31_lock.main(
            ["--write", "--replace", "--stabiliser-bound-nm", "90", "--out", str(target)]
        )
        == 0
    )
    assert json.loads(target.read_text(encoding="utf-8"))["stabiliser_bound_nm"] == 90.0


# DEC-111: a frozen lock survives the gate's routine repin, and can be checked without the firewalled inputs.
def _frozen_fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    """A frozen_rc1 lock written through the CLI from fixture sealed sets, a freeze manifest and a tau map."""
    import scenelab.stage31.lock as lock_module

    runtime = tmp_path / "runtime.v3.lock.json"
    runtime.write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(lock_module, "RUNTIME_V3_LOCK", runtime)
    sealed = tmp_path / "sealed"
    _write_sealed_directory(sealed)
    freeze = tmp_path / "memory_freeze.json"
    freeze.write_text('{"fixture": "memory freeze manifest"}\n', encoding="utf-8")
    tau = tmp_path / "tau.json"
    tau.write_text('{"max_tilt_deg": 0.5}\n', encoding="utf-8")
    lock = tmp_path / "stage31.lock.json"
    full = [
        "--status",
        "frozen_rc1",
        "--tau",
        str(tau),
        "--memory-freeze",
        str(freeze),
        "--sealed-directory",
        str(sealed),
        "--out",
        str(lock),
    ]
    assert stage31_lock.main(["--write", *full]) == 0
    return {"lock": lock, "sealed": sealed, "freeze": freeze, "tau": tau, "full": full}  # type: ignore[dict-item]


def test_a_plain_repin_refuses_to_overwrite_a_frozen_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fixture = _frozen_fixture(tmp_path, monkeypatch)
    lock = fixture["lock"]
    before = lock.read_bytes()
    capsys.readouterr()
    assert stage31_lock.main(["--write", "--replace", "--out", str(lock)]) == 1
    assert lock.read_bytes() == before
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is False and "frozen" in report["error"]
    # a status alone, or some of the inputs, is not enough either
    for partial in (
        ["--status", "frozen_rc1"],
        ["--status", "frozen_rc1", "--tau", str(fixture["tau"])],
        [
            "--status",
            "frozen_rc1",
            "--tau",
            str(fixture["tau"]),
            "--memory-freeze",
            str(fixture["freeze"]),
        ],
        [
            "--tau",
            str(fixture["tau"]),
            "--memory-freeze",
            str(fixture["freeze"]),
            "--sealed-directory",
            str(fixture["sealed"]),
        ],
    ):
        assert stage31_lock.main(["--write", "--replace", *partial, "--out", str(lock)]) == 1
        assert lock.read_bytes() == before


@pytest.mark.xfail(
    strict=True,
    reason="isarc27/site-tasks widens the grammar with the site shells by design (user decision Q4, 2026-11-02); config/stage31.lock.json stays frozen",
)
def test_the_full_frozen_write_is_accepted_again_and_checks_with_all_inputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fixture = _frozen_fixture(tmp_path, monkeypatch)
    lock = fixture["lock"]
    assert json.loads(lock.read_text(encoding="utf-8"))["status"] == "frozen_rc1"
    assert stage31_lock.main(["--write", "--replace", *fixture["full"]]) == 0  # type: ignore[misc]
    capsys.readouterr()
    check = [
        "--check",
        "--memory-freeze",
        str(fixture["freeze"]),
        "--sealed-directory",
        str(fixture["sealed"]),
        "--out",
        str(lock),
    ]
    assert stage31_lock.main(check) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    # strict by default (unchanged): without the firewalled inputs the frozen lock cannot even be rebuilt
    with pytest.raises(ValueError, match="cannot have pending"):
        stage31_lock.main(["--check", "--out", str(lock)])


@pytest.mark.xfail(
    strict=True,
    reason="isarc27/site-tasks widens the grammar with the site shells by design (user decision Q4, 2026-11-02); config/stage31.lock.json stays frozen",
)
def test_check_allow_unverified_lists_the_firewalled_inputs_it_could_not_compare(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fixture = _frozen_fixture(tmp_path, monkeypatch)
    capsys.readouterr()
    assert stage31_lock.main(["--check", "--allow-unverified", "--out", str(fixture["lock"])]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is True and report["problems"] == []
    assert report["unverified"] == [
        "memory_freeze_sha256",
        *(f"task_sets.{name}" for name in sorted(REQUIRED_SEALED_TASK_SETS)),
    ]
    # supplying an input verifies it again: here the sealed sets are checked, only the freeze stays unverified
    assert (
        stage31_lock.main(
            [
                "--check",
                "--allow-unverified",
                "--sealed-directory",
                str(fixture["sealed"]),
                "--out",
                str(fixture["lock"]),
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["unverified"] == ["memory_freeze_sha256"]


def test_check_allow_unverified_still_fails_on_a_changed_public_set_or_value(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fixture = _frozen_fixture(tmp_path, monkeypatch)
    capsys.readouterr()
    changed_c = tmp_path / "C.json"
    changed_c.write_bytes((REPO / "benchmarks" / "stage31" / "C.json").read_bytes() + b"\n")
    others = [p for p in TASKS if p.stem != "C"]
    args = ["--check", "--allow-unverified", "--out", str(fixture["lock"])]
    for task_set in (changed_c, *others):
        args += ["--tasks", str(task_set)]
    assert stage31_lock.main(args) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is False
    assert any("task_sets" in problem for problem in report["problems"])
    # a changed threshold in the committed lock is a problem as well
    document = json.loads(fixture["lock"].read_text(encoding="utf-8"))
    document["thresholds"]["cliff_stop_distance_m"] = 0.9
    fixture["lock"].write_text(json.dumps(document), encoding="utf-8")
    assert stage31_lock.main(["--check", "--allow-unverified", "--out", str(fixture["lock"])]) == 1
    assert any("thresholds" in p for p in json.loads(capsys.readouterr().out)["problems"])


@pytest.mark.xfail(
    strict=True,
    reason="isarc27/site-tasks widens the grammar with the site shells by design (user decision Q4, 2026-11-02); config/stage31.lock.json stays frozen",
)
def test_the_draft_lock_repin_and_check_are_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lock = tmp_path / "draft.json"
    assert stage31_lock.main(["--write", "--replace", "--out", str(lock)]) == 0
    first = lock.read_bytes()
    assert json.loads(first)["status"] == "draft_k0"
    assert stage31_lock.main(["--write", "--replace", "--out", str(lock)]) == 0
    assert lock.read_bytes() == first
    capsys.readouterr()
    assert stage31_lock.main(["--check", "--out", str(lock)]) == 0
    assert "unverified" not in json.loads(capsys.readouterr().out)
