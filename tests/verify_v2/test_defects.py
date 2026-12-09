"""S3-B13 acceptance: seeded-defect fixtures regenerate byte-identically
(``test_fixture_regeneration``), with the injector rules, the lintability check, determinism hash
comparison and control bands of 05 §9.3, §9.7 and §13."""

from __future__ import annotations

import json
import math

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from scripts.make_v2_defect_fixtures import TASKS, build

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.paths import fixtures_dir
from scenelab.verify_v2.defects import (
    LIBRARY,
    PROP_SETTLE_BOUND_M,
    SCENE_COLUMNS,
    DefectTask,
    InjectionError,
    compare_replays,
    control_band,
    in_band,
    inject,
)
from tests.contracts_v2.conftest import load


def test_fixture_regeneration() -> None:
    """Two independent builds produce the same bytes, and the committed fixtures are those bytes."""
    first, _ = build()
    second, _ = build()
    assert first == second
    stale = [str(p) for p, data in first.items() if not p.is_file() or p.read_bytes() != data]
    assert stale == []
    manifest = json.loads((fixtures_dir() / "v2" / "defects" / "manifest.json").read_text())
    for task_id, entry in manifest["fixtures"].items():
        for name in ("seeded_root.json", "control.json"):
            data = (fixtures_dir() / "v2" / "defects" / task_id / name).read_bytes()
            assert sha256_hex(data) == entry[name]


def test_every_seeded_root_differs_from_its_control_in_one_field() -> None:
    _, injections = build()
    for inj in injections:
        a = inj.seeded_root.model_dump(mode="json")
        b = inj.control.model_dump(mode="json")
        changed = _changed(a, b)
        assert changed and all(
            p == inj.pointer or p.startswith(inj.pointer + "/") for p in changed
        ), (
            inj.task_id,
            changed,
        )


def _leaves(node: object, prefix: str = "") -> dict[str, object]:
    if isinstance(node, dict) and node:
        out: dict[str, object] = {}
        for k, v in node.items():
            out.update(_leaves(v, f"{prefix}/{k}"))
        return out
    if isinstance(node, list) and node:
        out = {}
        for i, v in enumerate(node):
            out.update(_leaves(v, f"{prefix}/{i}"))
        return out
    return {prefix: node}


def _changed(a: dict[str, object], b: dict[str, object]) -> list[str]:
    la, lb = _leaves(a), _leaves(b)
    return sorted(p for p in la.keys() | lb.keys() if la.get(p, ...) != lb.get(p, ...))


def test_lintability_labels() -> None:
    """05 §9.7: non-VIS-0 seeded roots pass the shared pre-check; D15 (VIS-0) fails it; D9 (VIS-0)
    passes it and needs t = 0 evidence (the feet sink in the pre-roll)."""
    _, injections = build()
    labels = {i.task_id: i.lintability for i in injections}
    assert not any(v.startswith("mismatch") for v in labels.values()), labels
    assert labels["dev-d15-apartment"] == "ok"
    assert labels["dev-d9-yard"] == "needs_t0_evidence"


def test_labels_never_reach_the_fixture_bytes() -> None:
    files, _ = build()
    for path, data in files.items():
        if path.name == "manifest.json":
            continue
        text = data.decode()
        assert not any(d in text for d in LIBRARY), path  # no defect id leaks into a spec


def test_injection_needs_its_bindings_and_values() -> None:
    apt = SceneSpec.model_validate(load("scenes/apartment_canonical.json"))
    cat = Catalogue.model_validate(load("catalogues/apartment_dev.json"))
    with pytest.raises(InjectionError, match="binding"):
        inject(DefectTask(task_id="t", defect_id="D16", reference="x"), apt, cat)
    with pytest.raises(InjectionError, match="task-specific value"):
        inject(
            DefectTask(
                task_id="t", defect_id="CAL3", reference="x", bindings={"robot": "jackal_0"}
            ),
            apt,
            cat,
        )
    with pytest.raises(InjectionError, match="D7 is dropped: DEC-51"):  # FB11, 23 Oct
        inject(
            DefectTask(
                task_id="t", defect_id="D7", reference="x", bindings={"furniture": "chair_01"}
            ),
            apt,
            cat,
        )
    with pytest.raises(InjectionError, match="does not exist"):
        inject(
            DefectTask(task_id="t", defect_id="D16", reference="x", bindings={"cart": "nobody"}),
            apt,
            cat,
        )


def test_every_library_entry_has_a_task_or_a_reason() -> None:
    """D11 and the reserve RR5 need geometry that only E2's references provide (S3-B33, S3-B34; RR5's armchair
    beside the walker, DEC-51); D7 is dropped (DEC-51, FB11); CAL1 is D15's door as a calibration fixture; CAL5 walls
    off doorway_fixed's sight line through the reference apartment's door_living, a geometry only the reference has
    (operator item 5)."""
    covered = {t.defect_id for t in TASKS}
    assert set(LIBRARY) - covered == {"D7", "D11", "RR5", "CAL1", "CAL5"}


# --- determinism and control bands --------------------------------------------------------------
def _rows(n: int, wobble_at: int | None = None) -> list[dict[str, float]]:
    rows = [{"t": i * 0.02, "x": math.sin(i / 10), "pen": 0.0} for i in range(n)]
    if wobble_at is not None:
        rows[wobble_at]["x"] += 1e-4
        rows[wobble_at + 1]["pen"] = 0.003
    return rows


def test_identical_replays() -> None:
    cmp = compare_replays([_rows(50), _rows(50), _rows(50)])
    assert cmp.identical and cmp.first_divergent_step is None
    assert len(set(cmp.run_sha256)) == 1
    assert set(cmp.max_abs_deviation.values()) == {0.0}


def test_first_divergent_step_and_largest_deviation() -> None:
    cmp = compare_replays([_rows(50), _rows(50, wobble_at=17), _rows(50)])
    assert not cmp.identical
    assert cmp.first_divergent_step == 17
    assert cmp.max_abs_deviation["x"] == pytest.approx(1e-4)
    assert cmp.max_abs_deviation["pen"] == pytest.approx(0.003)
    short = compare_replays([_rows(50), _rows(40)])
    assert short.first_divergent_step == 40 and short.rows == 40


def _with_prop(rows: list[dict[str, float]], settle: dict[int, float]) -> list[dict[str, float]]:
    """The rows with the scene-wide prop_max_pen_m column, 0 except where ``settle`` sets it."""
    return [{**r, "prop_max_pen_m": settle.get(i, 0.0)} for i, r in enumerate(rows)]


def test_a_dynamic_props_settling_is_scene_state_not_the_robots() -> None:
    """The humanoid replay diagnosis (22 Oct): a dynamic prop settles into one of two states in the
    first pre-roll steps, and the scene-wide prop_max_pen_m carries it into every robot's file. The
    robot's replays stay identical (hash and first divergent step are its own columns), the column's
    difference is still reported, and it is within the props' settling bound."""
    a = _with_prop(_rows(50), {0: 8e-6, 1: 9e-6, 2: 1e-5})
    b = _with_prop(_rows(50), {0: 6e-6, 1: 8e-6, 2: 9e-6})
    cmp = compare_replays([a, b, a])
    assert cmp.identical and cmp.first_divergent_step is None
    assert len(set(cmp.run_sha256)) == 1
    assert cmp.max_abs_deviation["prop_max_pen_m"] == pytest.approx(2e-6)
    assert cmp.scene_columns_within_bound and SCENE_COLUMNS == ("prop_max_pen_m",)


def test_a_scene_column_beyond_the_settling_bound_and_a_robot_difference_are_both_reported() -> (
    None
):
    far = _with_prop(_rows(50), {5: PROP_SETTLE_BOUND_M * 3})
    cmp = compare_replays([_with_prop(_rows(50), {}), far])
    assert cmp.identical and not cmp.scene_columns_within_bound
    assert cmp.max_abs_deviation["prop_max_pen_m"] == pytest.approx(3e-4)
    # the robot's own columns still decide identity: a robot wobble with the same prop column
    wobble = _with_prop(_rows(50, wobble_at=17), {})
    cmp = compare_replays([_with_prop(_rows(50), {}), wobble])
    assert not cmp.identical and cmp.first_divergent_step == 17 and cmp.scene_columns_within_bound


@settings(max_examples=100, deadline=None)
@given(
    values=st.lists(st.floats(min_value=-1, max_value=1), min_size=1, max_size=3),
    tau=st.floats(min_value=0, max_value=0.1),
    probe=st.floats(min_value=-2, max_value=2),
)
def test_property_control_band(values: list[float], tau: float, probe: float) -> None:
    band = control_band(values, tau)
    assert all(in_band(v, band) for v in values)
    assert in_band(probe, band) == (min(values) - tau <= probe <= max(values) + tau)


def test_control_band_rejects_bad_inputs() -> None:
    with pytest.raises(ValueError):
        control_band([], 0.01)
    with pytest.raises(ValueError):
        control_band([0.0], -0.1)


def test_held_out_classes_never_get_a_development_task() -> None:
    """D11 and D12 are held out (05 §8.4, Prereg-1 check L4): validation fixtures only, never dev."""
    from pydantic import ValidationError

    from scenelab.verify_v2.defects import (
        HELD_OUT_CLASSES,
        VALIDATION_PREFIX,
        DefectTask,
        is_held_out,
    )

    assert {"D11", "D12"} == HELD_OUT_CLASSES
    assert is_held_out("D12a") and is_held_out("D11") and not is_held_out("D10a")
    with pytest.raises(ValidationError, match="held-out class"):
        DefectTask(task_id="dev-d12a-yard", defect_id="D12a", reference="scenes/x.json")
    manifest = json.loads((fixtures_dir() / "v2" / "defects" / "manifest.json").read_text())
    assert manifest["held_out_classes"] == ["D11", "D12"]
    for task in manifest["tasks"]:
        assert task["held_out"] is is_held_out(task["defect_id"])
        if task["held_out"]:
            assert task["task_id"].startswith(VALIDATION_PREFIX)
    on_disk = [p.name for p in (fixtures_dir() / "v2" / "defects").iterdir() if p.is_dir()]
    assert not [n for n in on_disk if n.startswith("dev-") and is_held_out(n.split("-")[1].upper())]
