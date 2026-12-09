"""S3-B33: the compact evidence copier (``scripts/stage3_apartment_evidence.py``) keeps what a reader needs from a run (summary, each seed's check, mirrors and injection record, seed 11's telemetry and navtrace),
selects the run of the CURRENT fixture version like the table does, and records every seed's telemetry hash."""

from __future__ import annotations

import hashlib
import json
import runpy
from pathlib import Path

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.scene import SceneSpec
from tests.unity_v2.test_apartment_validation import (
    SEEDS,
    _episode,
    _fake_root,
    _summary,
)

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "stage3_apartment_evidence.py"


def test_the_copier_keeps_the_compact_evidence_of_judged_and_set_aside_runs(
    tmp_path: Path, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    module = runpy.run_path(str(SCRIPT))
    root = _fake_root(tmp_path)
    spec = SceneSpec.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "reference" / "scene.json").read_bytes()
    )
    catalogue = Catalogue.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "catalogue.json").read_bytes()
    )
    ref_spec = root / "catalogue" / "apartment_v1" / "reference" / "scene.json"
    current = hashlib.sha256(ref_spec.read_bytes()).hexdigest()
    runs = tmp_path / "runs"
    older = tmp_path / "older"
    for base, sha in ((runs, current), (older, "1" * 64)):
        run = base / "ref"
        run.mkdir(parents=True)
        _summary(run, sha)
        for seed in SEEDS:
            _episode(run, seed, spec, catalogue, False)
            (run / f"seed_{seed}" / "episode_check.json").write_text("{}", encoding="utf-8")
            (run / f"seed_{seed}" / "unity_gates.json").write_text("{}", encoding="utf-8")
        (run / "seed_11" / "injection.json").write_text('{"injection": "d8"}', encoding="utf-8")
        receipt = run / "seed_22" / "first_in_session" / "episode_receipt.json"
        receipt.parent.mkdir(parents=True, exist_ok=True)
        receipt.write_text('{"episode_inputs": {"light_gain": 1.04}}', encoding="utf-8")
    validation = runpy.run_path(str(REPO / "scripts" / "stage3_apartment_validation.py"))
    chosen = module["selected_run_dirs"](root, [older, runs], validation["plan"](root))
    # the older root comes first but its run has another spec hash: the run of the current version is the one judged
    assert chosen["ref"] == runs / "ref"
    out = tmp_path / "out"
    entry = module["copy_run"](older / "ref", out / "set_aside" / "older" / "ref")
    assert "summary.json" in entry["copied"]
    assert (
        "seed_11/injection.json" in entry["copied"]
        and "seed_22/injection.json" not in entry["copied"]
    )
    assert any(c.startswith("seed_11/first_in_session/telemetry/") for c in entry["copied"])
    assert not any(
        c.startswith("seed_22/first_in_session") for c in entry["copied"]
    )  # only seed 11's episode is kept
    # every seed's receipt (what its episode applied) is kept beside its check, whatever the seed
    assert "seed_22/episode_receipt.json" in entry["copied"]
    assert json.loads(
        (out / "set_aside" / "older" / "ref" / "seed_22" / "episode_receipt.json").read_text()
    ) == {"episode_inputs": {"light_gain": 1.04}}
    assert set(entry["telemetry_sha256_per_seed"]) == {"11", "22", "33"}
    sizes = [f.stat().st_size for f in out.rglob("*") if f.is_file()]
    assert sizes and sum(sizes) < 2_000_000
    assert json.loads(
        (out / "set_aside" / "older" / "ref" / "seed_11" / "injection.json").read_text()
    ) == {"injection": "d8"}
