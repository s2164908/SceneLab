from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.stage31.core import Candidate
from scenelab.verify_v3.contacts import ContactStream
from scenelab.verify_v3.evidence import check_evidence_integrity
from scenelab.verify_v3.humanoid import HumanoidAudit, HumanoidAuditError
from scenelab.verify_v3.predicates import PredicateInputs, verify_predicates
from tests.verify_v3.support import write_integrity_bundle


def _rows() -> list[dict[str, float]]:
    return [
        {
            "t": 0.005,
            "dt": 0.005,
            "speed_m_s": 3.2,
            "allowed_speed_m_s": 3.2,
            "stabiliser_nm": 20.0,
            "distance_m": 0.016,
            "tilt_deg": 2.0,
            "vy": 0.0,
        },
        {
            "t": 0.010,
            "dt": 0.005,
            "speed_m_s": 3.2,
            "allowed_speed_m_s": 3.2,
            "stabiliser_nm": 25.0,
            "distance_m": 0.032,
            "tilt_deg": 2.5,
            "vy": 0.0,
        },
    ]


def _write(path: Path, rows: list[dict[str, object]]) -> Path:
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
    return path


def test_humanoid_audit_parses_strict_physics_rows(tmp_path: Path) -> None:
    audit = HumanoidAudit.parse(_write(tmp_path / "humanoid_steps.jsonl", _rows()))

    assert len(audit.steps) == 2
    assert audit.max_stabiliser_nm == 25.0
    assert audit.speed_average_before(2, samples=1) == 3.2


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        ({"dt": 0.02}, "dt differs"),
        ({"speed_m_s": -1}, "speed cannot"),
        ({"tilt_deg": 181}, "tilt"),
        ({"stabiliser_nm": float("nan")}, "malformed JSON"),
    ],
)
def test_humanoid_audit_rejects_malformed_or_unsafe_rows(
    tmp_path: Path, mutation: dict[str, object], message: str
) -> None:
    rows: list[dict[str, object]] = [dict(row) for row in _rows()]
    rows[0].update(mutation)
    path = tmp_path / "humanoid_steps.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
    with pytest.raises(HumanoidAuditError, match=message):
        HumanoidAudit.parse(path)


def test_humanoid_audit_rejects_non_monotonic_time(tmp_path: Path) -> None:
    rows: list[dict[str, object]] = [dict(row) for row in _rows()]
    rows[1]["t"] = 0.005
    path = tmp_path / "humanoid_steps.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
    with pytest.raises(HumanoidAuditError, match="does not increase"):
        HumanoidAudit.parse(path)


def test_humanoid_audit_rejects_a_missing_physics_step(tmp_path: Path) -> None:
    rows: list[dict[str, object]] = [dict(row) for row in _rows()]
    rows[1]["t"] = 0.015
    path = tmp_path / "humanoid_steps.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
    with pytest.raises(HumanoidAuditError, match="skips a physics step"):
        HumanoidAudit.parse(path)


def test_humanoid_predicates_prefer_raw_evidence_over_lying_metrics(
    tmp_path: Path,
) -> None:
    audit = HumanoidAudit.parse(_write(tmp_path / "humanoid_steps.jsonl", _rows()))
    result = verify_predicates(
        PredicateInputs(
            task_id="c3",
            capability=3,
            truth={},
            metrics={
                "pelvis_speed_m_s": 9.0,
                "hurdle_contact": False,
                "fall_after_landing": False,
                "stabiliser_within_bound": True,
                "hurdle_clearance_m": 1.0,
            },
            humanoid=audit,
            contacts=ContactStream(11, ()),
            scene={
                "actors": [{"actor_id": "humanoid", "actor_kind": "humanoid"}],
                "hazards": [{"kind": "hurdle", "position": {"x": 0.0, "z": 12.0}}],
                "stabiliser": {"bound_nm": 20.0},
            },
            build_manifest={
                "bodies": [{"collection": "hazards", "id": "hazard_0", "role": "hurdle"}]
            },
        )
    )

    assert not result.predicates["stabiliser_within_bound"]
    assert result.predicates["no_hurdle_contact"] is True
    assert not result.passed


def test_humanoid_capability_evidence_requires_the_raw_audit(tmp_path: Path) -> None:
    candidate = Candidate(
        "candidate",
        {"task_id": "c3", "capability": 3, "materials": {}},
    )
    write_integrity_bundle(tmp_path, candidate)
    for relative, value in (
        ("metrics.json", "{}"),
        ("telemetry/actors.csv", "header\n"),
        ("contacts.jsonl", '{"type":"header","seed":11}\n'),
        (
            "safety_events.jsonl",
            '{"type":"header","schema_version":"stage31-safety-events/v1","seed":11}\n',
        ),
    ):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)

    summary = {"seed": 11}
    missing = check_evidence_integrity(tmp_path, candidate=candidate, summary=summary)
    assert not missing.passed
    assert "missing:humanoid_steps.jsonl" in missing.failures

    _write(tmp_path / "humanoid_steps.jsonl", _rows())
    present = check_evidence_integrity(tmp_path, candidate=candidate, summary=summary)
    assert present.passed, present.failures
