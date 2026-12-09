"""Mutant generator (``scenelab.isarc27_v4.mutants`` / ``scripts/v4_mutants.py``): offline, reference bases."""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.common import hash_json
from scenelab.isarc27_v4 import mutants
from scenelab.isarc27_v4.contract import contract_verdict
from scenelab.isarc27_v4.mutants import NotApplicable, apply_edit
from scenelab.paths import repo_root
from scenelab.stage31.plan import candidate_id

FIXTURE = Path(__file__).parent / "fixtures" / "operators_small.json"
SCRIPT = repo_root() / "scripts" / "v4_mutants.py"
spec = importlib.util.spec_from_file_location("v4_mutants", SCRIPT)
assert spec is not None and spec.loader is not None
cli = importlib.util.module_from_spec(spec)
sys.modules["v4_mutants"] = cli
spec.loader.exec_module(cli)


# ------------------------------------------------------------------------------------------ pointer setter


def doc() -> dict[str, Any]:
    return {
        "a": {
            "b": 2,
            "c": [1, 2, 3],
            "t": True,
            "mixed": [1, "x", 3],
            "nested": [1, [2]],
            "empty": [],
            "big": [1e308, 1e308],
        },
        "items": [
            {"id": "x", "n": 1.5, "tags": []},
            {"id": "y", "n": 4, "tags": ["q"]},
            {"id": "x", "n": 9},
        ],
        "k/s": {"m~n": 1},
    }


def test_set_replaces_value_and_leaves_input_pointer_semantics():
    d = doc()
    apply_edit(d, "/a/b", "set", 7)
    assert d["a"]["b"] == 7
    apply_edit(d, "/a/c/1", "set", {"z": 1})
    assert d["a"]["c"] == [1, {"z": 1}, 3]


def test_set_copies_the_value():
    d, value = doc(), {"z": [1]}
    apply_edit(d, "/a/b", "set", value)
    d["a"]["b"]["z"].append(2)
    assert value == {"z": [1]}


def test_selector_picks_first_match_and_edits_inside_item():
    d = doc()
    apply_edit(d, "/items/id=x/n", "set", 0.5)
    assert [i["n"] for i in d["items"]] == [0.5, 4, 9]
    apply_edit(d, "/items/id=y", "set", {"id": "y", "n": 0})
    assert d["items"][1] == {"id": "y", "n": 0}


def test_selector_compares_as_string_like_resolve_pointer():
    d = {"xs": [{"k": 3, "v": 1}]}
    apply_edit(d, "/xs/k=3/v", "set", 2)
    assert d["xs"][0]["v"] == 2


def test_scale_multiplies_numbers():
    d = doc()
    apply_edit(d, "/a/b", "scale", 2.5)
    apply_edit(d, "/items/id=x/n", "scale", 2)
    assert d["a"]["b"] == 5.0
    assert d["items"][0]["n"] == 3.0


@pytest.mark.parametrize(
    ("pointer", "value"),
    [
        ("/a/t", 2),
        ("/a/mixed", 2),
        ("/a/nested", 2),
        ("/a/empty", 2),
        ("/a/big", 1e308),
        ("/items/id=y/id", 2),
        ("/a/b", "x"),
        ("/a/b", True),
        ("/a/b", 1e999),
    ],
)
def test_scale_refuses_non_numbers_and_non_finite(pointer, value):
    d = doc()
    before = copy.deepcopy(d)
    with pytest.raises(NotApplicable):
        apply_edit(d, pointer, "scale", value)
    assert d == before


def test_scale_multiplies_every_element_of_a_number_list():
    d = doc()
    apply_edit(d, "/a/c", "scale", 0.5)
    assert d["a"]["c"] == [0.5, 1.0, 1.5]
    d["bodies"] = [{"body_id": "k", "colliders": [{"kind": "box", "size_m": [1.0, 2, 3]}]}]
    apply_edit(d, "/bodies/body_id=k/colliders/kind=box/size_m", "scale", 0.2)
    assert d["bodies"][0]["colliders"][0]["size_m"] == [0.2, 0.4, 0.6000000000000001]


def test_scale_of_a_list_is_all_or_nothing():
    d = doc()
    d["a"]["bad"] = [1.0, 1e308]
    before = copy.deepcopy(d)
    with pytest.raises(NotApplicable):
        apply_edit(d, "/a/bad", "scale", 10)
    assert d == before


def test_delete_key_and_list_items():
    d = doc()
    apply_edit(d, "/a/b", "delete")
    assert "b" not in d["a"]
    apply_edit(d, "/items/id=y", "delete")
    assert [i["id"] for i in d["items"]] == ["x", "x"]
    apply_edit(d, "/a/c/0", "delete")
    assert d["a"]["c"] == [2, 3]


def test_append_to_list():
    d = doc()
    apply_edit(d, "/a/c", "append", 4)
    apply_edit(d, "/items/id=y/tags", "append", "r")
    assert d["a"]["c"] == [1, 2, 3, 4]
    assert d["items"][1]["tags"] == ["q", "r"]


def test_append_to_non_list_is_not_applicable():
    with pytest.raises(NotApplicable):
        apply_edit(doc(), "/a/b", "append", 1)


def test_escaped_tokens():
    d = doc()
    apply_edit(d, "/k~1s/m~0n", "set", 5)
    assert d["k/s"]["m~n"] == 5


@pytest.mark.parametrize(
    "pointer",
    [
        "/a/missing",
        "/missing/b",
        "/a/c/9",
        "/a/c/-1",
        "/items/id=zzz",
        "/items/id=zzz/n",
        "/a/b/deeper",
        "a/b",
        "",
    ],
)
@pytest.mark.parametrize("op", ["set", "delete", "scale", "append"])
def test_missing_path_is_not_applicable_and_changes_nothing(pointer, op):
    d = doc()
    before = copy.deepcopy(d)
    with pytest.raises(NotApplicable):
        apply_edit(d, pointer, op, 1)
    assert d == before


def test_set_does_not_create_a_missing_key():
    d = doc()
    with pytest.raises(NotApplicable):
        apply_edit(d, "/a/new", "set", 1)
    assert "new" not in d["a"]


# ------------------------------------------------------------------------------- operator file validation


def _file(
    tmp_path: Path, operators: list[dict[str, Any]], schema: str = mutants.OPERATORS_SCHEMA
) -> Path:
    path = tmp_path / "ops.json"
    path.write_text(
        json.dumps({"schema_version": schema, "operators": operators}), encoding="utf-8"
    )
    return path


def _op(**overrides: Any) -> dict[str, Any]:
    op = {
        "operator_id": "op1",
        "failure_class": "F1",
        "description": "d",
        "bases": ["s31-c5"],
        "placements": ["scene_only"],
        "ground_truth": "wrong",
        "edits": [{"scene_path": "/scene_id", "goal_path": None, "op": "set", "value": "x"}],
    }
    op.update(overrides)
    return op


@pytest.mark.parametrize(
    "overrides",
    [
        {"operator_id": "a__b"},
        {"operator_id": "../x"},
        {"bases": []},
        {"bases": ["s31-c5", "s31-c5"]},
        {"placements": ["nowhere"]},
        {"placements": []},
        {"ground_truth": "maybe"},
        {"edits": []},
        {"edits": [{"scene_path": "/a", "goal_path": None, "op": "frob", "value": 1}]},
        {"edits": [{"scene_path": "/a", "goal_path": None, "op": "set"}]},
        {"edits": [{"scene_path": "/a", "goal_path": None, "op": "scale", "value": "2"}]},
        {"edits": [{"scene_path": "a", "goal_path": None, "op": "delete"}]},
        {"edits": [{"scene_path": "/a", "goal_path": 3, "op": "delete"}]},
        {"edits": [{"scene_path": None, "goal_path": None, "op": "delete"}]},
        {"edits": [{"scene_path": 3, "goal_path": "/a", "op": "delete"}]},
        {"edits": [{"goal_path": "/a", "op": "delete"}]},
        {"edits": [{"scene_path": None, "goal_path": "a", "op": "delete"}]},
        {"failure_class": 7},
    ],
)
def test_bad_operator_file_is_refused_before_anything_is_written(tmp_path, overrides):
    out = tmp_path / "out"
    with pytest.raises(SystemExit, match="bad operator file"):
        mutants.generate(_file(tmp_path, [_op(**overrides)]), out)
    assert not out.exists()


def test_wrong_schema_and_duplicate_ids_refused(tmp_path):
    with pytest.raises(SystemExit, match="schema_version"):
        mutants.generate(_file(tmp_path, [_op()], schema="other/v1"), tmp_path / "o1")
    with pytest.raises(SystemExit, match="unique"):
        mutants.generate(_file(tmp_path, [_op(), _op()]), tmp_path / "o2")


# --------------------------------------------------------------------------------------- real bases, offline


@pytest.fixture(scope="module")
def generated(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any]]:
    out = tmp_path_factory.mktemp("mutants") / "out"
    return out, mutants.generate(FIXTURE, out)


@pytest.fixture(scope="module")
def bases() -> dict[str, tuple[Any, dict[str, Any], dict[str, Any]]]:
    return {b: mutants.load_base(b) for b in ("i27-s5-w1", "i27-s2-w1", "s31-c5")}


def _row(manifest: dict[str, Any], mutant_id: str) -> dict[str, Any]:
    (row,) = [r for r in manifest["rows"] if r["mutant_id"] == mutant_id]
    return row


def _read(out: Path, mutant_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    d = out / mutant_id
    return json.loads((d / "scene.json").read_text()), json.loads((d / "goal.json").read_text())


def test_manifest_schema_sorting_and_row_keys(generated):
    out, manifest = generated
    assert manifest["schema_version"] == "isarc27-wp1-mutants/v1"
    on_disk = json.loads((out / "manifest.json").read_text())
    assert on_disk == manifest
    assert (out / "manifest.json").read_text().endswith("}\n")
    assert (out / "manifest.json").read_text() == json.dumps(
        manifest, indent=2, sort_keys=True
    ) + "\n"
    ids = [r["mutant_id"] for r in manifest["rows"]]
    assert ids == sorted(ids) and len(ids) == len(set(ids))
    # 2*2 + 2 + 1 + 2 + 1 + 2 + 1
    assert len(ids) == 4 + 2 + 1 + 2 + 1 + 2 + 1
    keys = {
        "mutant_id",
        "operator_id",
        "failure_class",
        "base_task_id",
        "capability",
        "placement",
        "ground_truth",
        "skipped_goal_only_edits",
        "status",
        "reason",
        "scene_sha256",
        "goal_sha256",
        "candidate_id",
        "contract",
    }
    for row in manifest["rows"]:
        assert set(row) == keys
        assert (
            row["mutant_id"] == f"{row['operator_id']}__{row['base_task_id']}__{row['placement']}"
        )
        assert set(row["contract"]) == {"rejected", "error"}


def test_source_records_provenance_and_operator_file(generated):
    _, manifest = generated
    import hashlib

    import scenelab

    source = manifest["source"]
    assert source["scenelab_file"] == str(Path(scenelab.__file__).resolve())
    assert source["operators_file"] == str(FIXTURE.resolve())
    assert source["operators_sha256"] == hashlib.sha256(FIXTURE.read_bytes()).hexdigest()
    assert len(source["git_head"]) == 40 and len(source["verify_v3_tree"]) == 40
    assert len(source["scenelab_tree"]) == 40 and len(source["config_tree"]) == 40
    assert source["repo_root"] == str(repo_root().resolve())
    assert isinstance(source["dirty"], bool)
    assert source["only"] is None


def test_cliff_edit_scene_only_leaves_goal_alone(generated, bases):
    out, manifest = generated
    mid = "cliff_edge_12m__i27-s5-w1__scene_only"
    scene, goal = _read(out, mid)
    _, base_scene, base_goal = bases["i27-s5-w1"]
    assert scene["hazards"][0]["edge_start"]["z"] == 12.0
    assert goal == base_goal
    assert goal["hazards"][0]["edge_start"]["z"] == 15.0
    assert scene["goal_sha256"] == hash_json(base_goal) == base_scene["goal_sha256"]
    row = _row(manifest, mid)
    assert row["status"] == "generated" and row["reason"] is None
    assert row["capability"] == 5 and row["ground_truth"] == "wrong"


def test_cliff_edit_goal_and_scene_edits_both_and_rehashes(generated, bases):
    out, manifest = generated
    mid = "cliff_edge_12m__i27-s5-w1__goal_and_scene"
    scene, goal = _read(out, mid)
    _, base_scene, base_goal = bases["i27-s5-w1"]
    assert scene["hazards"][0]["edge_start"]["z"] == 12.0
    assert goal["hazards"][0]["edge_start"]["z"] == 12.0
    assert goal != base_goal
    assert scene["goal_sha256"] == hash_json(goal) != base_scene["goal_sha256"]
    row = _row(manifest, mid)
    assert row["goal_sha256"] == hash_json(goal) == scene["goal_sha256"]
    assert row["scene_sha256"] == hash_json(scene)
    assert row["candidate_id"] == candidate_id(scene)
    # only the edited number differs
    expected = copy.deepcopy(base_scene)
    expected["hazards"][0]["edge_start"]["z"] = 12.0
    expected["goal_sha256"] = hash_json(goal)
    assert scene == expected


def test_mass_edit_on_laydown_task(generated, bases):
    out, _ = generated
    _, base_scene, base_goal = bases["i27-s2-w1"]
    scene, goal = _read(out, "pick_box_mass_set__i27-s2-w1__goal_and_scene")
    (body,) = [b for b in scene["bodies"] if b["body_id"] == "pick_box"]
    (obj,) = [o for o in goal["objects"] if o["object_id"] == "pick_box"]
    assert body["mass_kg"] == 2.5 and obj["mass_kg"] == 2.5
    assert [b["mass_kg"] for b in scene["bodies"] if b["body_id"] != "pick_box"] == [
        b["mass_kg"] for b in base_scene["bodies"] if b["body_id"] != "pick_box"
    ]
    s_only, g_only = _read(out, "pick_box_mass_set__i27-s2-w1__scene_only")
    assert [b["mass_kg"] for b in s_only["bodies"] if b["body_id"] == "pick_box"] == [2.5]
    assert g_only == base_goal


def test_scale_edit(generated, bases):
    out, _ = generated
    scene, goal = _read(out, "pick_box_mass_x10__i27-s2-w1__goal_and_scene")
    assert [b["mass_kg"] for b in scene["bodies"] if b["body_id"] == "pick_box"] == [4.0]
    assert goal["objects"][0]["mass_kg"] == 4.0


def test_delete_edit_ignores_null_goal_path(generated, bases):
    out, manifest = generated
    _, _, base_goal = bases["s31-c5"]
    scene, goal = _read(out, "cliff_delete__s31-c5__scene_only")
    assert scene["hazards"] == []
    assert goal == base_goal
    assert _row(manifest, "cliff_delete__s31-c5__scene_only")["status"] == "generated"


def test_goal_and_scene_with_only_null_goal_paths_is_a_duplicate_row(generated):
    out, manifest = generated
    row = _row(manifest, "cliff_delete__s31-c5__goal_and_scene")
    assert row["status"] == "duplicate_of_scene_only"
    assert row["reason"].startswith("duplicate_of:cliff_delete__s31-c5__scene_only")
    assert row["scene_sha256"] is None and row["candidate_id"] is None
    assert row["contract"] == {"rejected": None, "error": None}
    assert not (out / "cliff_delete__s31-c5__goal_and_scene").exists()
    assert (out / "cliff_delete__s31-c5__scene_only" / "scene.json").is_file()
    # an operator with a goal path in any edit is not a duplicate
    assert _row(manifest, "cliff_edge_12m__s31-c5__goal_and_scene")["status"] == "generated"


def test_duplicate_applies_even_when_scene_only_is_not_listed_and_n_a_wins(tmp_path):
    ops = [
        _op(
            operator_id="only_gs",
            bases=["s31-c5"],
            placements=["goal_and_scene"],
            edits=[{"scene_path": "/hazards/kind=cliff", "goal_path": None, "op": "delete"}],
        ),
        _op(
            operator_id="missing",
            bases=["i27-s2-w1"],
            placements=["scene_only", "goal_and_scene"],
            edits=[{"scene_path": "/hazards/kind=cliff", "goal_path": None, "op": "delete"}],
        ),
    ]
    manifest = mutants.generate(_file(tmp_path, ops), tmp_path / "out")
    gs = _row(manifest, "only_gs__s31-c5__goal_and_scene")
    assert gs["status"] == "duplicate_of_scene_only"
    assert "only_gs__s31-c5__scene_only" in gs["reason"]
    # the edit does not resolve at all: not applicable, never a duplicate
    assert _row(manifest, "missing__i27-s2-w1__goal_and_scene")["status"] == "not_applicable"
    assert not (tmp_path / "out" / "only_gs__s31-c5__goal_and_scene").exists()


def test_append_edit(generated):
    out, _ = generated
    scene, goal = _read(out, "hazard_append__i27-s2-w1__goal_and_scene")
    assert [h["kind"] for h in scene["hazards"]] == ["cliff"]
    assert [h["kind"] for h in goal["hazards"]] == ["cliff"]


def test_path_that_does_not_resolve_is_not_applicable(generated):
    out, manifest = generated
    row = _row(manifest, "no_such_path__i27-s2-w1__scene_only")
    assert row["status"] == "not_applicable"
    assert "/hazards/kind=cliff/drop_m" in row["reason"] and "edit 0" in row["reason"]
    assert (
        row["scene_sha256"] is None and row["goal_sha256"] is None and row["candidate_id"] is None
    )
    assert row["contract"] == {"rejected": None, "error": None}
    assert not (out / "no_such_path__i27-s2-w1__scene_only").exists()
    # the same operator is applicable where the path exists
    ok = _row(manifest, "no_such_path__s31-c5__scene_only")
    assert ok["status"] == "generated"
    scene, _ = _read(out, "no_such_path__s31-c5__scene_only")
    assert scene["hazards"][0]["drop_m"] == 7.5


def test_goal_path_that_does_not_resolve_makes_goal_and_scene_not_applicable(tmp_path):
    op = _op(
        bases=["i27-s2-w1"],
        placements=["scene_only", "goal_and_scene"],
        edits=[
            {
                "scene_path": "/bodies/body_id=pick_box/mass_kg",
                "goal_path": "/objects/object_id=nope/mass_kg",
                "op": "set",
                "value": 1.0,
            }
        ],
    )
    manifest = mutants.generate(_file(tmp_path, [op]), tmp_path / "out")
    assert _row(manifest, "op1__i27-s2-w1__scene_only")["status"] == "generated"
    n_a = _row(manifest, "op1__i27-s2-w1__goal_and_scene")
    assert n_a["status"] == "not_applicable" and "object_id=nope" in n_a["reason"]


def test_equivalent_operator_keeps_ground_truth_and_passes_contract(generated):
    out, manifest = generated
    row = _row(manifest, "scene_id_rename__i27-s2-w1__scene_only")
    assert row["ground_truth"] == "equivalent" and row["status"] == "generated"
    assert row["contract"] == {"rejected": False, "error": None}
    scene, _ = _read(out, "scene_id_rename__i27-s2-w1__scene_only")
    assert scene["scene_id"] == "decorated_scene"


def test_contract_precheck_records_a_rejection(generated, bases):
    _, manifest = generated
    # a mass change the goal does not follow is a mismatch the contract layer may or may not see; whatever it
    # says must equal an independent run of the same check on the written bytes
    out, _ = generated
    for row in manifest["rows"]:
        if row["status"] == "generated":
            scene, goal = _read(out, row["mutant_id"])
            assert row["contract"] == contract_verdict(scene, goal)
    assert any(r["contract"]["rejected"] for r in manifest["rows"])


def test_contract_precheck_never_raises_and_separates_errors(monkeypatch, tmp_path):
    from scenelab.contracts.errors import SceneLabError

    def validate(scene, goal=None):
        if scene.get("scene_id") == "boom":
            raise TypeError("bug")
        if scene.get("scene_id") == "reject":
            raise ValueError("bad scene")
        if scene.get("scene_id") == "sl":
            raise SceneLabError("rejected")
        return scene

    from scenelab.isarc27_v4 import contract

    monkeypatch.setattr(contract, "validate_scene_with_grammar", validate)
    assert contract_verdict({"scene_id": "ok"}, {}) == {"rejected": False, "error": None}
    assert contract_verdict({"scene_id": "reject"}, {}) == {
        "rejected": True,
        "error": "ValueError: bad scene",
    }
    assert contract_verdict({"scene_id": "sl"}, {})["rejected"] is True
    assert contract_verdict({"scene_id": "boom"}, {}) == {
        "rejected": None,
        "error": "TypeError: bug",
    }


def test_written_files_are_canonical_json(generated):
    out, manifest = generated
    for row in manifest["rows"]:
        if row["status"] != "generated":
            continue
        for name in ("scene.json", "goal.json"):
            text = (out / row["mutant_id"] / name).read_text()
            assert text == json.dumps(json.loads(text), indent=2, sort_keys=True) + "\n"
    dirs = sorted(p.name for p in out.iterdir() if p.is_dir())
    assert dirs == sorted(r["mutant_id"] for r in manifest["rows"] if r["status"] == "generated")


def test_generation_is_deterministic(generated, tmp_path):
    _, manifest = generated
    again = mutants.generate(FIXTURE, tmp_path / "again")
    assert again["rows"] == manifest["rows"]


def test_only_filter(tmp_path):
    out = tmp_path / "out"
    manifest = mutants.generate(FIXTURE, out, ["scene_id_rename"])
    assert [r["mutant_id"] for r in manifest["rows"]] == ["scene_id_rename__i27-s2-w1__scene_only"]
    assert manifest["source"]["only"] == ["scene_id_rename"]
    with pytest.raises(SystemExit, match="--only"):
        mutants.generate(FIXTURE, tmp_path / "out2", ["nope"])
    assert not (tmp_path / "out2").exists()


# ----------------------------------------------------------------------------------------------- refusals


def test_existing_out_dir_is_refused_and_untouched(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "keep.txt").write_text("x")
    with pytest.raises(SystemExit, match="refusing to overwrite"):
        mutants.generate(FIXTURE, out)
    assert [p.name for p in out.iterdir()] == ["keep.txt"]


def test_mev_base_is_refused_before_writing(tmp_path):
    mev_ids = {
        s.task_id
        for s in mutants.load_task_set(repo_root() / "benchmarks" / "stage31" / "MEV.json").tasks
    }
    base = sorted(mev_ids)[0]
    out = tmp_path / "out"
    with pytest.raises(mutants.MevRefused, match="MEV"):
        mutants.generate(_file(tmp_path, [_op(bases=["s31-c5", base])]), out)
    assert not out.exists()


def test_unknown_base_is_refused(tmp_path):
    out = tmp_path / "out"
    with pytest.raises(SystemExit, match="no usable base"):
        mutants.generate(_file(tmp_path, [_op(bases=["no-such-task"])]), out)
    assert not out.exists()


def test_find_task_covers_the_allowed_sets():
    assert mutants.find_task("s31-c5").task_id == "s31-c5"
    assert mutants.find_task("i27-s5-w1").capability == 5


# ----------------------------------------------------------------------------------------------------- CLI


def test_cli_generate(tmp_path, capsys):
    out = tmp_path / "cli"
    assert (
        cli.main(
            [
                "generate",
                "--operators",
                str(FIXTURE),
                "--out",
                str(out),
                "--only",
                "cliff_delete",
                "scene_id_rename",
            ]
        )
        == 0
    )
    text = capsys.readouterr().out
    assert "3 mutants" in text and "generated" in text and f"wrote {out.resolve()}" in text
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["source"]["script"] == str(SCRIPT.resolve())
    assert manifest["source"]["only"] == ["cliff_delete", "scene_id_rename"]
    with pytest.raises(SystemExit, match="refusing to overwrite"):
        cli.main(["generate", "--operators", str(FIXTURE), "--out", str(out)])


def test_cli_lists_not_applicable(tmp_path, capsys):
    cli.main(
        [
            "generate",
            "--operators",
            str(FIXTURE),
            "--out",
            str(tmp_path / "o"),
            "--only",
            "no_such_path",
        ]
    )
    text = capsys.readouterr().out
    assert "not_applicable" in text and "no_such_path__i27-s2-w1__scene_only" in text


def test_dirty_tree_is_recorded_not_refused(tmp_path, monkeypatch):
    from scenelab.isarc27_v4 import provenance as prov

    monkeypatch.setattr(prov, "_is_dirty", lambda root: True)
    manifest = mutants.generate(FIXTURE, tmp_path / "out", ["scene_id_rename"])
    assert manifest["source"]["dirty"] is True
    assert (tmp_path / "out" / "manifest.json").is_file()


# ------------------------------------------------------------------------------------------ goal-only edits

GOAL_MASS = "/objects/object_id=pick_box/mass_kg"
SCENE_MASS = "/bodies/body_id=pick_box/mass_kg"


def _goal_only(**over: Any) -> dict[str, Any]:
    edit = {"scene_path": None, "goal_path": GOAL_MASS, "op": "set", "value": 9.0}
    edit.update(over)
    return edit


def test_goal_only_edit_applies_to_the_goal_under_goal_and_scene(tmp_path, bases):
    _, base_scene, base_goal = bases["i27-s2-w1"]
    op = _op(bases=["i27-s2-w1"], placements=["scene_only", "goal_and_scene"], edits=[_goal_only()])
    out = tmp_path / "out"
    manifest = mutants.generate(_file(tmp_path, [op]), out)
    gs = _row(manifest, "op1__i27-s2-w1__goal_and_scene")
    assert gs["status"] == "generated" and gs["skipped_goal_only_edits"] == 0
    scene, goal = _read(out, "op1__i27-s2-w1__goal_and_scene")
    assert goal["objects"][0]["mass_kg"] == 9.0
    assert [b["mass_kg"] for b in scene["bodies"] if b["body_id"] == "pick_box"] == [
        b["mass_kg"] for b in base_scene["bodies"] if b["body_id"] == "pick_box"
    ]
    assert scene["goal_sha256"] == hash_json(goal) and goal != base_goal
    assert gs["goal_sha256"] == hash_json(goal) and gs["scene_sha256"] == hash_json(scene)


def test_all_goal_only_operator_has_no_scene_only_mutant(tmp_path):
    op = _op(bases=["i27-s2-w1"], placements=["scene_only", "goal_and_scene"], edits=[_goal_only()])
    out = tmp_path / "out"
    manifest = mutants.generate(_file(tmp_path, [op]), out)
    row = _row(manifest, "op1__i27-s2-w1__scene_only")
    assert row["status"] == "no_scene_edit"
    assert row["reason"].startswith("no_scene_edit:") and "goal-only" in row["reason"]
    assert row["skipped_goal_only_edits"] == 1
    assert row["scene_sha256"] is None and row["goal_sha256"] is None
    assert row["candidate_id"] is None and row["contract"] == {"rejected": None, "error": None}
    assert not (out / "op1__i27-s2-w1__scene_only").exists()
    assert (out / "op1__i27-s2-w1__goal_and_scene" / "goal.json").is_file()


def test_mixed_operator_skips_its_goal_only_edits_under_scene_only(tmp_path, bases):
    _, _, base_goal = bases["i27-s2-w1"]
    op = _op(
        bases=["i27-s2-w1"],
        placements=["scene_only", "goal_and_scene"],
        edits=[
            {"scene_path": SCENE_MASS, "goal_path": GOAL_MASS, "op": "set", "value": 2.5},
            _goal_only(goal_path="/objects/object_id=pick_box/mass_kg", value=7.0),
            _goal_only(goal_path="/objects/object_id=pick_box/object_id", value="pick_box"),
        ],
    )
    out = tmp_path / "out"
    manifest = mutants.generate(_file(tmp_path, [op]), out)
    so = _row(manifest, "op1__i27-s2-w1__scene_only")
    assert so["status"] == "generated" and so["skipped_goal_only_edits"] == 2
    scene, goal = _read(out, "op1__i27-s2-w1__scene_only")
    assert [b["mass_kg"] for b in scene["bodies"] if b["body_id"] == "pick_box"] == [2.5]
    assert goal == base_goal
    gs = _row(manifest, "op1__i27-s2-w1__goal_and_scene")
    assert gs["status"] == "generated" and gs["skipped_goal_only_edits"] == 0
    # the goal edits run in file order: the second edit overwrites the first
    assert _read(out, "op1__i27-s2-w1__goal_and_scene")[1]["objects"][0]["mass_kg"] == 7.0


def test_goal_only_edit_whose_goal_path_does_not_resolve_is_not_applicable(tmp_path):
    op = _op(
        bases=["i27-s2-w1"],
        placements=["goal_and_scene"],
        edits=[_goal_only(goal_path="/objects/object_id=nope/mass_kg")],
    )
    manifest = mutants.generate(_file(tmp_path, [op]), tmp_path / "out")
    row = _row(manifest, "op1__i27-s2-w1__goal_and_scene")
    assert row["status"] == "not_applicable" and "object_id=nope" in row["reason"]


def test_unknown_fields_on_operators_and_edits_are_ignored(tmp_path):
    op = _op(
        secondary_class="X",
        site_rule="r",
        runtime_check={"k": 1},
        edits=[
            {
                "scene_path": "/scene_id",
                "goal_path": None,
                "op": "set",
                "value": "x",
                "note": "extra",
            }
        ],
    )
    manifest = mutants.generate(_file(tmp_path, [op]), tmp_path / "out")
    assert _row(manifest, "op1__s31-c5__scene_only")["status"] == "generated"


def test_scale_of_a_size_list_through_generate(tmp_path, bases):
    _, base_scene, _ = bases["i27-s2-w1"]
    (box,) = [b for b in base_scene["bodies"] if b["body_id"] == "pick_box"]
    kind = box["colliders"][0]["kind"]
    original = box["colliders"][0]["size_m"]
    op = _op(
        bases=["i27-s2-w1"],
        edits=[
            {
                "scene_path": f"/bodies/body_id=pick_box/colliders/kind={kind}/size_m",
                "goal_path": None,
                "op": "scale",
                "value": 0.5,
            }
        ],
    )
    out = tmp_path / "out"
    mutants.generate(_file(tmp_path, [op]), out)
    scene, _ = _read(out, "op1__i27-s2-w1__scene_only")
    (new_box,) = [b for b in scene["bodies"] if b["body_id"] == "pick_box"]
    assert new_box["colliders"][0]["size_m"] == [x * 0.5 for x in original]


REAL_OPERATORS = Path("/mnt/cold/scenelab-isarc27/v4/registration/wp1_operators.json")


@pytest.mark.skipif(not REAL_OPERATORS.is_file(), reason="H's operator file is not present")
def test_the_real_operator_file_generates_every_combination(tmp_path):
    raw = json.loads(REAL_OPERATORS.read_text(encoding="utf-8"))
    combos = sum(len(o["bases"]) * len(o["placements"]) for o in raw["operators"])
    manifest = mutants.generate(REAL_OPERATORS, tmp_path / "out")
    rows = manifest["rows"]
    assert len(rows) == combos
    statuses = {r["status"] for r in rows}
    assert "not_applicable" not in statuses, [
        (r["mutant_id"], r["reason"]) for r in rows if r["status"] == "not_applicable"
    ]
    by_id = {r["mutant_id"]: r for r in rows}
    speed = [r for r in rows if r["operator_id"] == "speed_exceeded"]
    assert speed and {r["placement"] for r in speed} == {"goal_and_scene"}
    assert all(r["status"] == "generated" for r in speed)
    occluded = [r for r in rows if r["operator_id"] == "view_occluded"]
    assert occluded and all(
        r["status"] in ("generated", "duplicate_of_scene_only") for r in occluded
    )
    assert any(r["status"] == "generated" for r in occluded)
    assert all(r["status"] == "generated" for r in rows if r["placement"] == "scene_only")
    assert {r["status"] for r in by_id.values()} <= {"generated", "duplicate_of_scene_only"}
