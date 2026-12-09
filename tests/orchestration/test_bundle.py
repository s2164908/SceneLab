"""The reproducible final bundle: export, offline verification and tamper detection (plan T16).

The runs here use the simulated executor, so every bundle is marked simulated and the verifier only
accepts it when told to (``allow_simulated``); that opt-in is itself under test.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from scenelab import cli
from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
from scenelab.contracts.errors import SceneLabError
from scenelab.contracts.scene import validate_scene
from scenelab.eval.mvp import CLEAN_CASE_ID, run_defect_case
from scenelab.eval.offline_model import OfflineDefectModel
from scenelab.orchestration import bundle as bundle_module
from scenelab.orchestration.bundle import (
    export_bundle,
    import_directory_into_store,
    verify_bundle,
)
from scenelab.storage.artifacts import LocalArtifactStore, StoreReader

REPO = Path(__file__).resolve().parents[2]


def _run(db_engine, tmp_path, *, defect_id=CLEAN_CASE_ID, condition="B"):  # type: ignore[no-untyped-def]
    store = LocalArtifactStore(tmp_path / "store")
    result = run_defect_case(
        db_engine,
        OfflineDefectModel(),
        defect_id=defect_id,
        condition=condition,
        workspace_root=tmp_path / "ws",
        store=store,
    )
    return result, store


def _export(db_engine, result, store, out, **kwargs):  # type: ignore[no-untyped-def]
    return export_bundle(db_engine, result.run_id, out, reader=StoreReader(store), **kwargs)


@pytest.fixture()
def accepted_bundle(db_engine, tmp_path):  # type: ignore[no-untyped-def]
    result, store = _run(db_engine, tmp_path)
    assert result.accepted
    out = tmp_path / "bundle"
    bundle = _export(db_engine, result, store, out)
    return out, bundle, result


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )


def test_an_exported_bundle_is_self_describing_and_verifies(accepted_bundle):  # type: ignore[no-untyped-def]
    out, bundle, _ = accepted_bundle
    verification = verify_bundle(out, allow_simulated=True)
    assert verification.ok, verification.problems
    assert verification.seeds == [11, 22, 33] and verification.evidence_checked
    assert bundle["accepted"] and bundle["simulated"] and bundle["v_calibrated"] is False
    assert bundle["replay_seeds"] == [11, 22, 33]
    paths = {entry["path"] for entry in bundle["files"]}
    assert {
        "run.json",
        "graph.json",
        "jobs.json",
        "critiques.json",
        "rankings.json",
        "usage.json",
        "visual_gates.json",
        "tasks.json",
        "winner/spec.json",
        "winner/episodes.json",
        "locks/runtime.lock.json",
        "locks/models.v2.lock.json",
        "locks/policy.yaml",
    } <= paths
    lock = (REPO / "config" / "runtime.lock.json").read_bytes()
    assert bundle["hashes"]["runtime.lock.json"] == hashlib.sha256(lock).hexdigest()
    assert bundle["evidence"], "raw evidence is part of the bundle"


def test_simulated_evidence_never_backs_an_accepted_bundle_by_default(accepted_bundle):  # type: ignore[no-untyped-def]
    out, _, _ = accepted_bundle
    verification = verify_bundle(out)
    assert not verification.ok
    assert verification.problems == ["simulated evidence cannot back an accepted bundle"]


def test_the_replays_use_distinct_inputs_that_match_episode_protocol_v1(accepted_bundle):  # type: ignore[no-untyped-def]
    out, _, _ = accepted_bundle
    spec = validate_scene(_read(out / "winner" / "spec.json"))
    recorded = _read(out / "winner" / "episodes.json")
    assert sorted(recorded) == ["11", "22", "33"]
    for seed in (11, 22, 33):
        assert recorded[str(seed)] == make_episode_inputs(spec, EPISODE_V1, seed).model_dump(
            mode="json"
        )
    assert len({json.dumps(value, sort_keys=True) for value in recorded.values()}) == 3


@pytest.mark.parametrize(
    "target",
    ["run.json", "winner/spec.json", "visual_gates.json", "jobs.json", "locks/runtime.lock.json"],
)
def test_editing_a_bundle_file_is_detected(accepted_bundle, target):  # type: ignore[no-untyped-def]
    out, _, _ = accepted_bundle
    path = out / target
    path.write_bytes(path.read_bytes() + b"\n ")
    verification = verify_bundle(out, allow_simulated=True)
    assert not verification.ok
    assert any(target in problem for problem in verification.problems), verification.problems


def test_editing_raw_evidence_is_detected(accepted_bundle):  # type: ignore[no-untyped-def]
    out, bundle, _ = accepted_bundle
    entry = next(item for item in bundle["evidence"] if item["size"] > 64)
    path = out / "evidence" / entry["storage_key"]
    data = bytearray(path.read_bytes())
    data[len(data) // 2] ^= 0xFF
    path.write_bytes(bytes(data))
    verification = verify_bundle(out, allow_simulated=True)
    assert not verification.ok
    assert any("does not match its recorded SHA-256" in p for p in verification.problems)


def test_evidence_edited_together_with_the_listed_hashes_still_fails_the_manifest(accepted_bundle):  # type: ignore[no-untyped-def]
    """A consistent forgery of the file list is caught because manifests hash their artifacts."""
    out, bundle, _ = accepted_bundle
    entry = next(item for item in bundle["evidence"] if item["size"] > 64)
    path = out / "evidence" / entry["storage_key"]
    data = bytearray(path.read_bytes())
    data[len(data) // 2] ^= 0xFF
    path.write_bytes(bytes(data))
    entry["sha256"] = hashlib.sha256(bytes(data)).hexdigest()
    bundle["bundle_sha256"] = bundle_module._root_hash(bundle["files"], bundle["evidence"])
    _write(out / "bundle.json", bundle)
    verification = verify_bundle(out, allow_simulated=True)
    assert not verification.ok
    assert any("evidence" in problem for problem in verification.problems), verification.problems


def test_a_file_that_bundle_json_does_not_list_is_reported(accepted_bundle):  # type: ignore[no-untyped-def]
    out, _, _ = accepted_bundle
    (out / "notes.txt").write_text("added later", encoding="utf-8")
    verification = verify_bundle(out, allow_simulated=True)
    assert verification.problems == ["notes.txt is not listed in bundle.json"]


def test_a_missing_replay_manifest_fails_an_accepted_bundle(accepted_bundle):  # type: ignore[no-untyped-def]
    out, bundle, _ = accepted_bundle
    victim = next((out / "manifests").glob("replay-seed22-*.json"))
    victim.unlink()
    bundle["files"] = [f for f in bundle["files"] if not f["path"].endswith(victim.name)]
    bundle["bundle_sha256"] = bundle_module._root_hash(bundle["files"], bundle["evidence"])
    _write(out / "bundle.json", bundle)
    verification = verify_bundle(out, allow_simulated=True)
    assert not verification.ok
    assert any("needs replays for [11, 22, 33]" in problem for problem in verification.problems)


def test_an_accepted_bundle_without_raw_evidence_fails_unless_allowed(db_engine, tmp_path):  # type: ignore[no-untyped-def]
    result, store = _run(db_engine, tmp_path)
    out = tmp_path / "bare"
    _export(db_engine, result, store, out, include_evidence=False)
    strict = verify_bundle(out, allow_simulated=True)
    assert not strict.ok and "an accepted bundle must carry its raw evidence" in strict.problems
    relaxed = verify_bundle(out, require_evidence=False, allow_simulated=True)
    assert relaxed.ok and not relaxed.evidence_checked


def test_a_failed_run_exports_a_partial_bundle_that_says_so(db_engine, tmp_path):  # type: ignore[no-untyped-def]
    result, store = _run(db_engine, tmp_path, defect_id="geometry_short_pipe", condition="A")
    assert not result.accepted
    out = tmp_path / "failed"
    bundle = _export(db_engine, result, store, out)
    assert bundle["accepted"] is False and bundle["replay_seeds"] == []
    verification = verify_bundle(out, allow_simulated=True)
    assert verification.ok, verification.problems
    assert not verification.accepted


def test_a_bundle_is_written_once(accepted_bundle, db_engine):  # type: ignore[no-untyped-def]
    out, _, result = accepted_bundle
    with pytest.raises(SceneLabError, match="not empty"):
        export_bundle(db_engine, result.run_id, out, reader=StoreReader(LocalArtifactStore(out)))


def test_evidence_kept_only_in_workspaces_can_be_imported_and_exported(db_engine, tmp_path):  # type: ignore[no-untyped-def]
    """The path for a run whose raw files only exist in per-job workspaces."""
    result, _store = _run(db_engine, tmp_path)
    workspace_files = tmp_path / "loose"
    for path in (tmp_path / "store").rglob("*"):
        if path.is_file():
            target = workspace_files / path.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(path.read_bytes())
    rebuilt = LocalArtifactStore(tmp_path / "rebuilt")
    assert import_directory_into_store(workspace_files, rebuilt) > 0
    out = tmp_path / "from-workspace"
    bundle = export_bundle(db_engine, result.run_id, out, reader=StoreReader(rebuilt))
    assert verify_bundle(out, allow_simulated=True).ok
    assert bundle["evidence_missing"] == []


def test_bundle_commands_export_and_verify(db_engine, tmp_path):  # type: ignore[no-untyped-def]
    result, _ = _run(db_engine, tmp_path)
    out = tmp_path / "cli-bundle"
    argv = [
        "export-bundle",
        "--run-id",
        str(result.run_id),
        "--out",
        str(out),
        "--database-url",
        db_engine.test_database_url,
        "--store",
        str(tmp_path / "store"),
    ]
    assert cli.main(argv) == 0
    assert cli.main(["verify-bundle", "--dir", str(out), "--allow-simulated"]) == 0
    assert cli.main(["verify-bundle", "--dir", str(out)]) == 1
    assert cli.main(["verify-bundle", "--dir", str(tmp_path / "nothing")]) == 2


def test_reference_command_replays_the_fixture_on_three_seeds_and_verifies_its_bundle(  # type: ignore[no-untyped-def]
    db_engine, tmp_path
):
    out = tmp_path / "reference"
    code = cli.main(["reference", "--out", str(out), "--database-url", db_engine.test_database_url])
    assert code == 0
    summary = _read(out / "reference-summary.json")
    assert summary["accepted"] and summary["bundle_ok"] and summary["simulated"]
    assert summary["v_calibrated"] is False and "simulated" in summary["note"]
    assert verify_bundle(out / "bundle", allow_simulated=True).seeds == [11, 22, 33]


def test_verify_result_and_export_bundle_read_the_store_the_run_recorded(  # type: ignore[no-untyped-def]
    db_engine, tmp_path, monkeypatch, capsys
):
    """``reference`` keeps its evidence in ``<out>/store``: both commands find it without
    ``--store`` (the X5 rehearsal's documented commands failed against an empty var/store), and
    the run id is announced when the run starts rather than only in the final JSON."""
    out = tmp_path / "reference"
    url = db_engine.test_database_url
    assert cli.main(["reference", "--out", str(out), "--database-url", url]) == 0
    run_id = _read(out / "reference-summary.json")["run_id"]
    # the run id is on stderr from the moment the run exists, so a long real run can be watched
    assert json.loads(capsys.readouterr().err.splitlines()[0]) == {"run_created": run_id}
    monkeypatch.setenv("SCENELAB_VAR_DIR", str(tmp_path / "unrelated-var"))
    assert cli.main(["verify-result", "--run-id", run_id, "--database-url", url]) == 0
    assert json.loads(capsys.readouterr().out)["store"] == str((out / "store").resolve())
    again = tmp_path / "again"
    argv = ["export-bundle", "--run-id", run_id, "--out", str(again), "--database-url", url]
    assert cli.main(argv) == 0
    exported = json.loads(capsys.readouterr().out)
    assert exported["store"] == str((out / "store").resolve())
    assert exported["evidence_missing"] == [] and exported["evidence_files"] > 0
    assert exported["bundle_sha256"] == _read(out / "reference-summary.json")["bundle_sha256"]


def test_reference_command_refuses_other_replay_seeds(tmp_path):  # type: ignore[no-untyped-def]
    code = cli.main(["reference", "--seeds", "1,2,3", "--out", str(tmp_path / "x")])
    assert code == 2


def test_a_bundle_summarises_itself_from_its_own_files(accepted_bundle):  # type: ignore[no-untyped-def]
    out, bundle, _ = accepted_bundle
    summary = bundle_module.summarize_bundle(out)
    assert summary["run_id"] == bundle["run_id"] and summary["accepted"] and summary["simulated"]
    assert summary["terminal_reason"] == "three seed replays satisfied H and frozen V"
    assert summary["bundle_sha256"] == bundle["bundle_sha256"]
    assert [gate["seed"] for gate in summary["visual_gates"]] == [11, 22, 33]
    assert all(gate["status"] == "pass" for gate in summary["visual_gates"])
    assert [job["kind"] for job in summary["jobs"]].count("final_replay") == 3
    assert all(
        job["seconds"] is not None for job in summary["jobs"] if job["status"] == "SUCCEEDED"
    )
    assert summary["candidates"][0]["kind"] == "initial"
    assert summary["model_usage"]["calls"] == 0, "the offline model writes no ledger rows"


def test_the_caveat_diagnostic_is_analysis_and_never_changes_a_recorded_status(accepted_bundle):  # type: ignore[no-untyped-def]
    out, _, _ = accepted_bundle
    gates = _read(out / "visual_gates.json")
    gates[0]["status"] = "abstain"
    gates[0]["report_json"]["status"] = "abstain"
    gates[0]["report_json"]["unresolved_disagreements"] = ["the frame order was inferred"]
    gates[1]["status"] = "fail"
    gates[1]["report_json"]["expected_view_robot_visibility"] = 2
    _write(out / "visual_gates.json", gates)
    by_seed = {g["seed"]: g for g in bundle_module.summarize_bundle(out)["visual_gates"]}
    assert by_seed[gates[0]["seed"]]["status"] == "abstain"
    assert by_seed[gates[0]["seed"]]["diagnostic_caveats_not_blocking"] is True
    assert by_seed[gates[1]["seed"]]["status"] == "fail"
    assert by_seed[gates[1]["seed"]]["diagnostic_caveats_not_blocking"] is False


def test_bundle_summary_command_writes_the_summary_and_reports_verification(
    accepted_bundle, tmp_path
):  # type: ignore[no-untyped-def]
    out, _, _ = accepted_bundle
    target = tmp_path / "summary.json"
    assert cli.main(["bundle-summary", "--dir", str(out), "--out", str(target)]) == 0
    written = _read(target)
    assert written["bundle_verified"] is True and written["accepted"] is True
    assert cli.main(["bundle-summary", "--dir", str(tmp_path / "nothing")]) == 2
