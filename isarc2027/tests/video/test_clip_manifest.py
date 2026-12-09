"""Clip manifest: loading, validation, production order, cut list."""

import dataclasses
from pathlib import Path
from types import MappingProxyType

import pytest

yaml = pytest.importorskip("yaml")

from video.manifest import (  # noqa: E402
    CLIPS_PATH,
    Clip,
    cut_list,
    load_clips,
    production_order,
)

EXPECTED = [  # (id, tier, rq) in the plan's table order (D36)
    ("pipe_a_vs_d", 1, "RQ1"),
    ("pipe_d_lineage", 1, "RQ1"),
    ("physics_montage", 1, "RQ2"),
    ("site_tasks", 1, "RQ2"),
    ("physics_fix", 2, "RQ2"),
    ("adversarial", 2, "RQ3"),
    ("system_walkthrough", 2, "all"),
    ("memory", 3, "RQ1"),
]


def _clip(cid, tier):
    return Clip(id=cid, tier=tier, rq="RQ1", source={}, layout={}, window=None, speed=1.0, overlays=())


def _write(tmp_path: Path, clips: list[dict]) -> Path:
    path = tmp_path / "clips.yaml"
    path.write_text(yaml.safe_dump({"clips": clips}), encoding="utf-8")
    return path


def _raw(cid="c1", **over):
    base = {"id": cid, "tier": 1, "rq": "RQ1", "source": {"k": "v"}, "layout": {"kind": "single"}}
    base.update(over)
    return base


# --- the real manifest ---------------------------------------------------------------------


def test_clips_yaml_is_valid():
    clips = load_clips(CLIPS_PATH)  # load_clips raises ValueError on any rule violation
    ids = [c.id for c in clips]
    assert len(ids) == len(set(ids))  # unique
    assert ids == [e[0] for e in EXPECTED]  # the 8 clips of the plan table, in table order
    assert "overall_demo" not in ids  # it lives in the separate `final:` block
    assert [(c.id, c.tier, c.rq) for c in clips] == EXPECTED
    assert all(1 <= c.tier <= 3 for c in clips)
    assert all(c.rq in {"RQ1", "RQ2", "RQ3", "all"} for c in clips)
    by_id = {c.id: c for c in clips}
    assert by_id["adversarial"].tier == 2  # promoted from tier 3
    assert by_id["system_walkthrough"].rq == "all"
    assert all(c.speed == 1.0 for c in clips)
    assert all(c.window is None or c.window[0] < c.window[1] for c in clips)
    assert all(isinstance(c.overlays, tuple) for c in clips)


def test_final_block_section_order_and_clip_references():
    data = yaml.safe_load(CLIPS_PATH.read_text(encoding="utf-8"))
    assert set(data) == {"clips", "final"}
    final = data["final"]
    assert final["id"] == "overall_demo"
    assert [s["id"] for s in final["sections"]] == [
        "construction_need",
        "system",
        "rq1",
        "rq2",
        "rq3",
        "results_card",
        "ending",
    ]
    clip_ids = {c["id"] for c in data["clips"]}
    referenced = [cid for s in final["sections"] for cid in s.get("clips", [])]
    assert referenced and set(referenced) <= clip_ids  # no dangling references
    sections = {s["id"]: s for s in final["sections"]}
    assert sections["rq3"]["clips"] == ["adversarial"]
    assert sections["rq2"]["clips"] == ["physics_montage", "site_tasks", "physics_fix"]


def test_pipe_a_vs_d_source_matches_the_plan_table():
    c = {c.id: c for c in load_clips(CLIPS_PATH)}["pipe_a_vs_d"]
    s = c.source
    assert s["scene"] == "heldout-01"
    assert s["seed"] == 33
    assert s["block"] == 2
    assert s["backup_blocks"] == (3, 6)
    assert s["a"]["run_id"] == "b4ac7551-76f2-4ccb-983d-82cc23dcf2bf"
    assert s["d"]["run_id"] == "c73196cc-35a0-4df6-97d1-6a5a1f98dc2d"
    assert c.layout["kind"] == "side_by_side"
    assert c.layout["camera"] == "chase"
    lineage = {c.id: c for c in load_clips(CLIPS_PATH)}["pipe_d_lineage"]
    assert lineage.source["run_id"] == "c73196cc-35a0-4df6-97d1-6a5a1f98dc2d"  # the same D run


def test_clip_is_frozen_all_the_way_down():
    c = {c.id: c for c in load_clips(CLIPS_PATH)}["pipe_a_vs_d"]
    with pytest.raises(dataclasses.FrozenInstanceError):
        c.tier = 3
    assert isinstance(c.source, MappingProxyType)
    with pytest.raises(TypeError):
        c.source["seed"] = 1
    with pytest.raises(TypeError):
        c.source["a"]["run_id"] = "x"  # nested mappings are frozen too
    with pytest.raises(TypeError):
        c.source["backup_blocks"][0] = 99  # lists became tuples
    assert isinstance(c.layout, MappingProxyType)
    assert [f.name for f in dataclasses.fields(Clip)] == [
        "id", "tier", "rq", "source", "layout", "window", "speed", "overlays",
    ]  # fmt: skip


def test_clip_freezes_containers_given_to_the_constructor():
    src = {"a": [1, 2], "b": {"c": 3}}
    c = Clip("x", 1, "RQ1", src, {}, [1, 2], 1, [["Label", "a.b"], "plain.path"])
    src["a"].append(3)
    src["b"]["c"] = 99
    assert c.source["a"] == (1, 2)
    assert c.source["b"]["c"] == 3
    assert c.window == (1.0, 2.0)
    assert c.speed == 1.0
    assert c.overlays == (("Label", "a.b"), "plain.path")
    assert len({c, c}) == 1  # hashable although it holds read-only mappings


# --- load_clips validation -----------------------------------------------------------------


def test_load_clips_returns_only_the_clips_block(tmp_path):
    path = tmp_path / "c.yaml"
    path.write_text(
        yaml.safe_dump({"clips": [_raw("a"), _raw("b", tier=2)], "final": {"id": "overall_demo"}}),
        encoding="utf-8",
    )
    assert [c.id for c in load_clips(path)] == ["a", "b"]


def test_load_clips_defaults_and_normalisation(tmp_path):
    [c] = load_clips(_write(tmp_path, [_raw("a")]))
    assert c.window is None and c.speed == 1.0 and c.overlays == ()
    [c] = load_clips(_write(tmp_path, [_raw("a", window=[0, 5], speed=2, overlays=[["L", "p.q"], "r"])]))
    assert c.window == (0.0, 5.0) and isinstance(c.window[0], float)
    assert c.speed == 2.0 and isinstance(c.speed, float)
    assert c.overlays == (("L", "p.q"), "r")


@pytest.mark.parametrize(
    "bad",
    [
        {"tier": 0},
        {"tier": 4},
        {"tier": "1"},
        {"tier": 1.5},
        {"tier": True},
        {"rq": "RQ4"},
        {"rq": "rq1"},
        {"rq": None},
        {"speed": 0},
        {"speed": -1},
        {"speed": "fast"},
        {"speed": True},
        {"speed": float("inf")},
        {"window": [5, 5]},
        {"window": [6, 5]},
        {"window": [-1, 5]},
        {"window": [0]},
        {"window": [0, 1, 2]},
        {"window": "0-5"},
        {"window": [0, "5"]},
        {"window": [0, float("nan")]},
        {"overlays": "outcome_code"},
        {"overlays": [["only-label"]]},
        {"overlays": [["a", "b", "c"]]},
        {"overlays": [7]},
        {"source": "not-a-mapping"},
        {"layout": ["not", "a", "mapping"]},
        {"typo_key": 1},
    ],
    ids=lambda d: next(iter(d)) + "=" + repr(next(iter(d.values()))),
)
def test_load_clips_rejects_invalid_clip_naming_its_id(tmp_path, bad):
    path = _write(tmp_path, [_raw("good"), _raw("the_bad_one", **bad)])
    with pytest.raises(ValueError, match="the_bad_one"):
        load_clips(path)


@pytest.mark.parametrize("missing", ["tier", "rq", "source", "layout"])
def test_load_clips_rejects_missing_required_key(tmp_path, missing):
    raw = _raw("needs_" + missing)
    del raw[missing]
    with pytest.raises(ValueError, match="needs_" + missing):
        load_clips(_write(tmp_path, [raw]))


def test_load_clips_rejects_duplicate_ids(tmp_path):
    with pytest.raises(ValueError, match="dup"):
        load_clips(_write(tmp_path, [_raw("dup"), _raw("other"), _raw("dup", tier=2)]))


@pytest.mark.parametrize("data", [[], {"final": {}}, {"clips": "x"}, {"clips": {"a": 1}}, None])
def test_load_clips_rejects_malformed_top_level(tmp_path, data):
    path = tmp_path / "c.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ValueError):
        load_clips(path)


def test_load_clips_rejects_clip_that_is_not_a_mapping(tmp_path):
    path = tmp_path / "c.yaml"
    path.write_text(yaml.safe_dump({"clips": ["just-a-string"]}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_clips(path)


# --- production_order / cut_list -----------------------------------------------------------


def test_production_order_and_cut_list():
    clips = [
        _clip("a3", 3), _clip("b1", 1), _clip("c2", 2),
        _clip("d1", 1), _clip("e3", 3), _clip("f2", 2),
    ]  # fmt: skip
    before = list(clips)

    # tier ascending, manifest order within a tier (stable)
    assert [c.id for c in production_order(clips)] == ["b1", "d1", "c2", "f2", "a3", "e3"]

    # tier 3 first (tier descending), manifest order within a tier
    assert [c.id for c in cut_list(clips, set())] == ["a3", "e3", "c2", "f2", "b1", "d1"]
    # done clips are dropped; any iterable of ids works
    assert [c.id for c in cut_list(clips, {"a3", "d1"})] == ["e3", "c2", "f2", "b1"]
    assert [c.id for c in cut_list(clips, ["e3", "a3", "c2", "f2", "b1", "d1"])] == []
    assert [c.id for c in cut_list(clips, ("zzz-unknown",))][0] == "a3"  # unknown ids are ignored

    assert clips == before  # inputs are never reordered in place
    assert isinstance(production_order(clips), list) and isinstance(cut_list(clips, ()), list)
    assert production_order([]) == [] and cut_list([], ()) == []


def test_production_order_and_cut_list_on_the_real_manifest():
    clips = load_clips(CLIPS_PATH)
    assert [c.id for c in production_order(clips)] == [e[0] for e in EXPECTED]
    assert [c.id for c in cut_list(clips, {"pipe_a_vs_d", "pipe_d_lineage"})] == [
        "memory",  # tier 3 goes first
        "physics_fix",
        "adversarial",
        "system_walkthrough",
        "physics_montage",
        "site_tasks",
    ]
