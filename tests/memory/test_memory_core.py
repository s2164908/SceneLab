from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.contracts.common import hash_json
from scenelab.memory.evaluate import ArmObservation, evaluate_comparison
from scenelab.memory.features import FailureSignature, TaskFeatures
from scenelab.memory.inject import MAX_BLOCK_BYTES, MEMORY_HEADER, memory_block
from scenelab.memory.leakage import (
    SealedFingerprint,
    audit_ledger,
    fingerprint_leaks,
    ngram_overlap,
)
from scenelab.memory.ledger import LedgerError, MemoryLedger
from scenelab.memory.records import (
    CauseCode,
    GateVerdict,
    MemoryRecordV1,
    MemorySource,
    Provenance,
    RepairOperation,
    TaskSet,
    validate_ingestible,
)
from scenelab.memory.retrieve import retrieve

FEATURES = TaskFeatures(
    capability=5,
    actors=("humanoid_phys_v1",),
    hazards=("cliff",),
    materials=("concrete",),
    scalar_bins={"distance": 2, "speed": 3},
)


def record(
    *, record_id: str = "r1", cause: CauseCode = CauseCode.SAFETY_DISTANCE
) -> MemoryRecordV1:
    return MemoryRecordV1(
        record_id=record_id,
        kind="repair",
        source=MemorySource.STAGE31,
        task_set=TaskSet.DEVELOPMENT,
        task_id="dev-cliff-1",
        task_sha256="a" * 64,
        layout_sha256="b" * 64,
        task_features=FEATURES,
        failure_signature=FailureSignature(
            predicate_ids=("C5.STOP_DISTANCE",), metric_bins={"C5.STOP_DISTANCE": 2}
        ),
        cause=cause,
        repair=(
            RepairOperation(
                op="replace",
                pointer="/actors/humanoid_phys_v1/speed_m_s",
                value=1.2,
            ),
        ),
        gates_before=(GateVerdict(id="C5.STOP_DISTANCE", passed=False, value=0.4),),
        gates_after=(GateVerdict(id="C5.STOP_DISTANCE", passed=True, value=1.3),),
        provenance=Provenance(model_id="claude-haiku-5-5", served_model="claude-haiku-5-5"),
    )


def recompute(item: MemoryRecordV1) -> tuple[tuple[GateVerdict, ...], tuple[GateVerdict, ...]]:
    return item.gates_before, item.gates_after


def test_dec62_admits_only_the_declared_splits() -> None:
    validate_ingestible(record())
    bad = record().model_copy(update={"task_set": TaskSet.CANONICAL})
    with pytest.raises(ValueError, match="DEC-62"):
        validate_ingestible(bad)
    with pytest.raises(ValueError, match="Opus"):
        Provenance(model_id="claude-opus-5-5")


def test_raw_text_and_unrecovered_repairs_are_refused() -> None:
    with pytest.raises(ValueError, match="raw model text"):
        RepairOperation(op="replace", pointer="/x", value={"raw_reply": "do this"})
    doc = record().model_dump()
    doc["gates_after"][0]["passed"] = False
    with pytest.raises(ValueError, match="recover"):
        MemoryRecordV1.model_validate(doc)


def test_ledger_is_append_only_hash_chained_and_freezes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    ledger = MemoryLedger.create(
        tmp_path / "ledger.jsonl",
        ledger_id="test",
        policy_sha256="c" * 64,
        root_sha256="d" * 64,
    )
    first = ledger.append(record(), recompute=recompute)
    second = ledger.append(record(record_id="r2"), recompute=recompute)
    assert second["previous_sha256"] == first["line_sha256"]
    loaded = MemoryLedger.load(ledger.path)
    assert len(loaded.records) == 2
    manifest = loaded.freeze()
    assert loaded.audit().valid
    assert manifest["records"] == 2
    with pytest.raises(LedgerError, match="read-only"):
        loaded.append(record(record_id="r3"), recompute=recompute)
    with pytest.raises(LedgerError, match="already frozen"):
        loaded.freeze()


def test_the_ledger_refuses_an_unmatched_recompute(tmp_path: Path) -> None:
    ledger = MemoryLedger.create(
        tmp_path / "ledger.jsonl",
        ledger_id="test",
        policy_sha256="c" * 64,
        root_sha256="d" * 64,
    )
    item = record()
    with pytest.raises(LedgerError, match="independent recompute"):
        ledger.append(
            item,
            recompute=lambda _: (
                item.gates_before,
                (GateVerdict(id="C5.STOP_DISTANCE", passed=False, value=1.3),),
            ),
        )


def test_the_ledger_rejects_unknown_fields_even_when_rehashed(tmp_path: Path) -> None:
    path = tmp_path / "ledger.jsonl"
    ledger = MemoryLedger.create(
        path,
        ledger_id="test",
        policy_sha256="c" * 64,
        root_sha256="d" * 64,
    )
    ledger.append(record(), recompute=recompute)
    lines = [json.loads(line) for line in path.read_text().splitlines()]
    lines[1]["unexpected"] = True
    body = {key: value for key, value in lines[1].items() if key != "line_sha256"}
    lines[1]["line_sha256"] = hash_json(body)
    path.write_text("\n".join(json.dumps(line, sort_keys=True) for line in lines) + "\n")
    with pytest.raises(LedgerError, match="entry keys"):
        MemoryLedger.load(path)

    header = lines[0]
    header.pop("line_sha256")
    header["unexpected"] = True
    header["line_sha256"] = hash_json(header)
    path.write_text("\n".join(json.dumps(line, sort_keys=True) for line in lines) + "\n")
    with pytest.raises(LedgerError, match="header keys"):
        MemoryLedger.load(path)


def test_the_ledger_refuses_duplicate_record_ids(tmp_path: Path) -> None:
    path = tmp_path / "ledger.jsonl"
    ledger = MemoryLedger.create(
        path,
        ledger_id="test",
        policy_sha256="c" * 64,
        root_sha256="d" * 64,
    )
    ledger.append(record(), recompute=recompute)
    duplicate = record().model_copy(update={"task_sha256": "e" * 64, "layout_sha256": "f" * 64})
    ledger.append(duplicate, recompute=recompute)
    with pytest.raises(LedgerError, match="duplicate record_id"):
        MemoryLedger.load(path)


def test_retrieval_filters_capability_and_is_bounded_deterministic_and_abstaining() -> None:
    query = FailureSignature(
        predicate_ids=("C5.STOP_DISTANCE",), metric_bins={"C5.STOP_DISTANCE": 1}
    )
    found = retrieve((record(),), features=FEATURES, signature=query, k=4)
    again = retrieve((record(),), features=FEATURES, signature=query, k=4)
    assert found == again and not found.abstain and len(found.records) == 1
    other = MemoryRecordV1.model_validate(
        {
            **record().model_dump(mode="json"),
            "task_features": {**FEATURES.model_dump(), "capability": 6},
        }
    )
    assert retrieve((other,), features=FEATURES, signature=query).abstain
    far = FailureSignature(predicate_ids=("C5.OTHER",))
    assert retrieve((record(),), features=FEATURES, signature=far, threshold=1.0).abstain
    with pytest.raises(ValueError, match="between 0 and 4"):
        retrieve((record(),), features=FEATURES, signature=query, k=5)


def test_memory_on_and_off_share_the_scaffold_and_stay_under_600_bytes() -> None:
    query = FailureSignature(predicate_ids=("C5.STOP_DISTANCE",))
    on = memory_block(retrieve((record(),), features=FEATURES, signature=query), enabled=True)
    off = memory_block(None, enabled=False)
    assert on.startswith(MEMORY_HEADER) and off.startswith(MEMORY_HEADER)
    assert "repair" in on and off.endswith("[]") and "repair" not in off
    assert len(on.encode()) <= MAX_BLOCK_BYTES and len(off.encode()) <= MAX_BLOCK_BYTES


def test_exact_fingerprints_and_eight_gram_overlap_are_reported() -> None:
    fingerprint = SealedFingerprint(
        set_name="O1",
        task_sha256="a" * 64,
        layout_sha256="b" * 64,
        feature_vector=FEATURES.vector(),
    )
    findings = fingerprint_leaks((record(),), (fingerprint,))
    assert {f.kind for f in findings} == {"task_hash", "layout_hash", "feature_vector"}
    text = "one two three four five six seven eight"
    assert ngram_overlap(text, ("one two three four five six seven eight nine",)) == (text,)
    report = audit_ledger(
        (record(),),
        (fingerprint,),
        rendered_memory=text,
        sealed_texts=("one two three four five six seven eight nine",),
    )
    assert report["pass"] is False


def test_mev_pass_needs_more_repairs_no_safety_regression_and_no_extra_tokens() -> None:
    on = (
        ArmObservation(task_id="m1", repaired=True, safety_violations=(), total_tokens=10_000),
        ArmObservation(task_id="m2", repaired=False, safety_violations=(), total_tokens=20_000),
    )
    off = (
        ArmObservation(task_id="m1", repaired=False, safety_violations=(), total_tokens=11_000),
        ArmObservation(task_id="m2", repaired=False, safety_violations=(), total_tokens=21_000),
    )
    report = evaluate_comparison(on, off)
    assert report.passed and report.repairs_on == 1 and report.repairs_off == 0
    regression = (
        on[0].model_copy(update={"safety_violations": ("protected_contact",)}),
        on[1],
    )
    unsafe = evaluate_comparison(regression, off)
    assert not unsafe.passed and unsafe.safety_regressions == ("m1",)
    costly = evaluate_comparison(
        tuple(item.model_copy(update={"total_tokens": 99_000}) for item in on),
        off,
    )
    assert not costly.pass_tokens


def test_a_fingerprint_read_back_from_json_still_matches_the_feature_vector() -> None:
    row = json.loads(
        json.dumps(
            {
                "set_name": "O1",
                "task_sha256": "e" * 64,
                "layout_sha256": "f" * 64,
                "feature_vector": FEATURES.vector(),
            }
        )
    )
    findings = fingerprint_leaks((record(),), (SealedFingerprint(**row),))
    assert {f.kind for f in findings} == {"feature_vector"}


def _oversized(record_id: str = "big") -> MemoryRecordV1:
    big = record(record_id=record_id)
    return big.model_copy(
        update={
            "repair": tuple(
                RepairOperation(op="replace", pointer=f"/actors/{i}/note", value="x" * 60)
                for i in range(12)
            )
        }
    )


def test_a_record_over_the_bound_is_skipped_and_the_next_one_is_tried() -> None:
    from scenelab.memory.retrieve import Retrieval, RetrievedRecord

    small = record(record_id="small")
    retrieval = Retrieval(
        query_capability=5,
        records=(RetrievedRecord(_oversized(), 0.9), RetrievedRecord(small, 0.8)),
        abstain=False,
    )
    block = memory_block(retrieval, enabled=True)
    assert len(block.encode()) <= MAX_BLOCK_BYTES
    assert (
        "STOP_DISTANCE" in block and '"note"' not in block
    )  # the small record only; valid JSON follows
    assert json.loads(block.split("\n", 1)[1])[0]["repair"][0]["pointer"].endswith("speed_m_s")


def test_a_block_whose_every_record_is_over_the_bound_is_the_empty_scaffold() -> None:
    from scenelab.memory.retrieve import Retrieval, RetrievedRecord

    retrieval = Retrieval(
        query_capability=5, records=(RetrievedRecord(_oversized(), 0.9),), abstain=False
    )
    assert memory_block(retrieval, enabled=True) == memory_block(None, enabled=False)
