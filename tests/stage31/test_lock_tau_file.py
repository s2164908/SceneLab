"""``stage31_lock.py --tau`` freezes the flat map, never the whole ``stage31_tau.py merge`` document (S2 B3, 31 Oct)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from scenelab.contracts.common import hash_json

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "stage31_lock.py"
spec = importlib.util.spec_from_file_location("stage31_lock_script", SCRIPT)
assert spec and spec.loader
lock_script = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = lock_script
spec.loader.exec_module(lock_script)


def _write(tmp_path: Path, document: object) -> Path:
    path = tmp_path / "tau.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def test_a_merge_document_yields_its_tau_map_alone(tmp_path: Path) -> None:
    document = {
        "schema": "stage31-tau/v1",
        "tau": {"a_m": 0.1, "b_s": 0.5},
        "tau_sha256": hash_json({"a_m": 0.1, "b_s": 0.5}),
        "source_job_of_largest": {"a_m": "0:capability-1"},
        "jobs": {},
        "exclusions": [
            {"job": "capability-6", "launch": "fresh-3", "episode": "control", "reason": "r"}
        ],
        "problems": [],
    }
    assert lock_script.load_tau(_write(tmp_path, document)) == {"a_m": 0.1, "b_s": 0.5}


def test_a_flat_map_is_still_accepted(tmp_path: Path) -> None:
    assert lock_script.load_tau(_write(tmp_path, {"max_tilt_deg": 0.5})) == {"max_tilt_deg": 0.5}


@pytest.mark.parametrize(
    "document, message",
    [
        (
            {"schema": "stage31-tau/v1", "tau": {"a": 1.0}, "problems": ["0:capability-1: x"]},
            "problems",
        ),
        (
            {"schema": "stage31-tau/v1", "tau": {"a": 1.0}, "tau_sha256": "0" * 64, "problems": []},
            "tau_sha256",
        ),
        ({"schema": "stage31-tau/v1", "tau": {"a": 1.0}, "problems": []}, "tau_sha256"),
        ({"schema": "stage31-tau/v1", "tau_sha256": "0" * 64, "problems": []}, "no tau map"),
        ({"a": float("nan")}, "finite"),
        ({"a": -1.0}, "finite non-negative"),
        ({"a": "0.1"}, "not a number"),
        ({"a": True}, "not a number"),
        ([1, 2], "not an object"),
    ],
)
def test_a_document_with_problems_or_bad_values_is_refused(
    tmp_path: Path, document: object, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        lock_script.load_tau(_write(tmp_path, document))


def test_the_frozen_map_is_the_one_the_document_hashes(tmp_path: Path) -> None:
    tau = {"max_tilt_deg": 0.25, "stop_gap_m": 0.0125}
    document = {
        "schema": "stage31-tau/v1",
        "tau": tau,
        "tau_sha256": hash_json(tau),
        "problems": [],
    }
    assert lock_script.load_tau(_write(tmp_path, document)) == tau


def test_the_document_stage31_tau_merge_writes_is_accepted_as_it_is(tmp_path: Path) -> None:
    tau_spec = importlib.util.spec_from_file_location(
        "stage31_tau_script", SCRIPT.with_name("stage31_tau.py")
    )
    assert tau_spec and tau_spec.loader
    tau_script = importlib.util.module_from_spec(tau_spec)
    sys.modules[tau_spec.name] = tau_script
    tau_spec.loader.exec_module(tau_script)
    report = {
        "jobs": {
            "capability-1": {
                "completed": 5,
                "one_draw": True,
                "tau": {"max_tilt_deg": 0.25, "stop_gap_m": 0.0125},
                "tau_sha256": "a" * 64,
            }
        }
    }
    document = tau_script.merge_taus([report])
    assert document["problems"] == []
    assert lock_script.load_tau(_write(tmp_path, document)) == document["tau"]
