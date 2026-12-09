from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

from scenelab.memory.leakage import SealedFingerprint
from scenelab.memory.ledger import MemoryLedger
from tests.memory.test_memory_core import FEATURES, recompute, record

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "audit_stage31_sealed_overlap.py"
SPEC = importlib.util.spec_from_file_location("audit_stage31_sealed_overlap", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)

SEALED_TEXT = "alpha bravo charlie delta echo foxtrot golf hotel india juliet"
NO_FINGERPRINTS: tuple[SealedFingerprint, ...] = ()


def _sealed() -> dict[str, str]:
    return {
        "O1.json:t1": SEALED_TEXT,
        "R1.json:t2": "kilo lima mike november oscar papa quebec romeo",
    }


def test_clean_inputs_pass_and_report_only_counts() -> None:
    report = MODULE.audit_overlap(
        sealed_prompts=_sealed(),
        public_prompts={"C:c1": "one two three four five six seven eight nine"},
        records=(record(),),
        rendered_blocks={"block0": "a short memory block"},
        fingerprints=NO_FINGERPRINTS,
    )
    assert report["pass"] is True
    assert report["public"]["shared_ngrams"] == 0
    assert report["ledger"]["records"] == 1
    assert "alpha" not in json.dumps(report)


def test_a_shared_eight_gram_fails_without_printing_it() -> None:
    leaked = "see alpha bravo charlie delta echo foxtrot golf hotel here"
    report = MODULE.audit_overlap(
        sealed_prompts=_sealed(),
        public_prompts={"D:d1": leaked},
        records=None,
        rendered_blocks={"block0": leaked},
        fingerprints=NO_FINGERPRINTS,
    )
    assert report["pass"] is False
    assert report["public"]["sources_with_overlap"] == 1
    assert report["public"]["shared_ngrams_by_sealed_set"]["O1"] == 1
    assert report["rendered_memory"]["shared_ngrams"] == 1
    assert "alpha" not in json.dumps(report)


def test_an_identical_prompt_fails() -> None:
    report = MODULE.audit_overlap(
        sealed_prompts=_sealed(),
        public_prompts={"C:c1": SEALED_TEXT},
        records=None,
        rendered_blocks={},
        fingerprints=NO_FINGERPRINTS,
    )
    assert report["public"]["identical_prompts"] == 1
    assert report["pass"] is False


def test_ledger_text_and_fingerprints_are_counted() -> None:
    leaking = record().model_copy(update={"task_id": SEALED_TEXT.replace(" ", "_")})
    fingerprint = SealedFingerprint(
        set_name="O1",
        task_sha256="a" * 64,
        layout_sha256="e" * 64,
        feature_vector=FEATURES.vector(),
    )
    report = MODULE.audit_overlap(
        sealed_prompts=_sealed(),
        public_prompts={},
        records=(leaking,),
        rendered_blocks={},
        fingerprints=(fingerprint,),
    )
    assert report["ledger"]["fingerprint_findings_by_kind"] == {
        "task_hash": 1,
        "layout_hash": 0,
        "feature_vector": 1,
    }
    assert report["pass"] is False


def test_the_cli_requires_a_ledger_on_request_and_loads_a_real_one(tmp_path: Path) -> None:
    assert MODULE.main(["--require-ledger", "--directory", str(tmp_path)]) == 1
    ledger = MemoryLedger.create(
        tmp_path / "ledger.jsonl", ledger_id="t", policy_sha256="c" * 64, root_sha256="d" * 64
    )
    ledger.append(record(), recompute=recompute)
    loaded = MemoryLedger.load(ledger.path)
    assert len(loaded.records) == 1 and not loaded.audit().frozen
