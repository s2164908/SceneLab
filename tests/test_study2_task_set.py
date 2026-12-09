"""Study 2's task set, DRAFT (scripts/study2_task_set.py; DEC-53): the committed seeds and manifest are what the records
give and pass the check; the check catches a prompt that leaks a measure, an unbalanced partition, a wrong N, a
seed that drifted, and a prompt the draft page does not quote; the manifest is what eval_v2.study2 reads."""

from __future__ import annotations

import copy
import json
from typing import Any

import pytest
from scripts import study2_task_set as ts

from scenelab.eval_v2.study2 import load_instances


@pytest.fixture(scope="module")
def built() -> tuple[dict[str, Any], dict[str, bytes], dict[str, Any]]:
    records = json.loads(ts.RECORDS.read_text(encoding="utf-8"))
    seeds, manifest, unfit = ts.build(records)
    assert unfit == {}
    return records, seeds, manifest


def test_the_committed_task_set_is_what_the_records_give_and_passes(
    built: tuple[dict[str, Any], dict[str, bytes], dict[str, Any]],
) -> None:
    records, seeds, manifest = built
    for rel, data in seeds.items():
        assert (ts.REPO / rel).read_bytes() == data, rel
    assert ts.MANIFEST.read_bytes() == ts._dump(manifest)
    assert ts.structure_problems(records, seeds, manifest) == []
    fails, _ = ts.text_and_catalogue(records)
    assert fails == []
    assert manifest["status"] == "DRAFT" and manifest["signed"] is False


def test_the_manifest_is_eval_v2s_and_gives_06s_runs(
    built: tuple[dict[str, Any], dict[str, bytes], dict[str, Any]], tmp_path: Any
) -> None:
    _, _, manifest = built
    path = tmp_path / "m.json"
    path.write_bytes(ts._dump(manifest))
    instances = load_instances(path)
    assert len(instances) == 12 and {i.n for i in instances.values()} == {5, 30}
    assert manifest["runs"] == 51
    by_n = {n: [v for v in manifest["instances"].values() if v["n"] == n] for n in (5, 30)}
    assert all("Q2-Hi-obj" in v["organisations"] for v in by_n[5])
    assert not any("Q2-Hi-obj" in v["organisations"] for v in by_n[30])
    replicas = [v for v in by_n[30] if v["seed"]]
    assert len(replicas) == 6 and all(
        v["organisations"] == ["Q2-Hi", "Q2-Hy", "Q2-Hy-inv"] for v in replicas
    )
    assert all(c["task_id"].startswith("dev-") for c in manifest["burn_in"])


def test_an_n5_instance_has_five_owned_floor_objects_and_shares_its_core_with_n30(
    built: tuple[dict[str, Any], dict[str, bytes], dict[str, Any]],
) -> None:
    records, seeds, _ = built
    for record in records["base_prompts"]:
        tid5, tid30 = ts.task_id(record["id"], 5), ts.task_id(record["id"], 30)
        five = json.loads(seeds[f"{ts.SEEDS.relative_to(ts.REPO).as_posix()}/{tid5}.json"])
        thirty = json.loads(seeds[f"{ts.SEEDS.relative_to(ts.REPO).as_posix()}/{tid30}.json"])
        assert len(five["objects"]) == 5 and len(thirty["objects"]) == 30
        assert set(five["objects"]) < set(thirty["objects"])
        assert all(o["support"]["kind"] == "floor" for o in five["objects"].values())
        assert all(o["motion"]["kind"] == "none" for o in thirty["objects"].values())
        assert five["lighting"]["lights"] == {}


def test_a_prompt_with_a_measure_or_an_id_fails(
    built: tuple[dict[str, Any], dict[str, bytes], dict[str, Any]],
) -> None:
    records = copy.deepcopy(built[0])
    p1 = records["base_prompts"][0]["prompts"]
    p1["5"] += " The cart stops two metres short of cart_01."
    fails, _ = ts.text_and_catalogue(records)
    assert {f.where for f in fails} >= {"measure word", "id"}


def test_an_unbalanced_partition_a_wrong_n_and_a_moving_object_are_problems(
    built: tuple[dict[str, Any], dict[str, bytes], dict[str, Any]],
) -> None:
    records, seeds, manifest = built
    seeds = dict(seeds)
    rel = f"{ts.SEEDS.relative_to(ts.REPO).as_posix()}/s2-p1-n30.json"
    doc = json.loads(seeds[rel])
    doc["objects"]["bench_01"]["zone_id"] = "z2_living"
    doc["objects"]["cart_01"]["motion"]["kind"] = "scripted_path"
    del doc["objects"]["bin_01"]
    seeds[rel] = ts._dump(doc)
    problems = ts.structure_problems(records, seeds, manifest)
    assert any("not in its group Z1" in p for p in problems)
    assert any("not ten each" in p for p in problems)
    assert any("not N = 30" in p for p in problems)
    assert any("cart_01 moves in the seed" in p for p in problems)


def test_check_reports_a_drifted_seed_and_an_unquoted_prompt(
    built: tuple[dict[str, Any], dict[str, bytes], dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Any,
) -> None:
    records, seeds, manifest = built
    rel = next(r for r in seeds if r.endswith(".json") and "/seeds/" in r)
    real = ts.REPO
    copied = tmp_path / "repo"
    paths = [*seeds, ts.MANIFEST.relative_to(real).as_posix()]
    paths += [p.relative_to(real).as_posix() for p in ts.GOALS.glob("*.json")]
    for path in paths:
        (copied / path).parent.mkdir(parents=True, exist_ok=True)
        (copied / path).write_bytes((real / path).read_bytes())
    (copied / rel).write_bytes(b"{}\n")
    readme = copied / ts.README.relative_to(real)
    readme.write_text(
        ts.README.read_text(encoding="utf-8").replace("A sofa stands", "A couch stands")
    )
    monkeypatch.setattr(ts, "REPO", copied)
    for name in ("SEEDS", "MANIFEST", "README", "GOALS", "PROMPTS", "TASK_SET", "COMPILED"):
        monkeypatch.setattr(ts, name, copied / getattr(ts, name).relative_to(real))
    monkeypatch.setattr(ts, "build", lambda r: (seeds, manifest, {}))
    problems = ts.check(records)["problems"]
    assert f"{rel} is stale: run scripts/study2_task_set.py build" in problems
    assert any("does not quote S2-P1 at N = 5" in p for p in problems)


def test_the_goalspecs_bind_rooms_and_match_their_seeds(
    built: tuple[dict[str, Any], dict[str, bytes], dict[str, Any]],
) -> None:
    from scenelab.contracts.v2.goal import GoalSpec, ObRobot

    records, _, _ = built
    assert ts.goal_problems(records) == []
    ref = json.loads(ts.REFERENCE.read_text(encoding="utf-8"))
    p1 = records["base_prompts"][0]
    goal = GoalSpec.model_validate_json((ts.GOALS / "s2-p1-n5.json").read_bytes())
    moved = goal.model_copy(deep=True)
    rebound, bindings = ts.bind_study2(moved, p1, ref)
    robot = next(o for o in rebound.obligations if isinstance(o, ObRobot))
    assert robot.params.start_region.model_dump() == {
        "min_x": 0.0,
        "min_z": 0.0,
        "max_x": 3.0,
        "max_z": 4.0,
    }  # the hall
    assert {b["room"] for b in bindings} == {"hall", "kitchen"}
    assert all(b["bound_from"] == "study2_room" for b in bindings)


def test_the_campaign_harness_takes_the_draft_task_set(
    built: tuple[dict[str, Any], dict[str, bytes], dict[str, Any]],
) -> None:
    _, files, manifest = built
    assert ts.schedule_problems(files, manifest) == []
    tasks = json.loads(files[ts.TASK_SET.relative_to(ts.REPO).as_posix()])["tasks"]
    assert len(tasks) == 13 and [t["task_id"] for t in tasks if t["dev"]] == ["dev-s2-p0-n30"]
    assert all((ts.REPO / t["prompt"]).is_file() and (ts.REPO / t["goal"]).is_file() for t in tasks)


def test_n5_goalspecs_are_derived_from_n30_and_shadow_follows_the_record(
    built: tuple[dict[str, Any], dict[str, bytes], dict[str, Any]],
) -> None:
    from scenelab.contracts.v2.goal import GoalSpec

    records, files, _ = built
    goals = ts.GOALS.relative_to(ts.REPO).as_posix()
    for record in records["base_prompts"]:
        g30 = GoalSpec.model_validate_json(files[f"{goals}/{ts.task_id(record['id'], 30)}.json"])
        g5 = GoalSpec.model_validate_json(files[f"{goals}/{ts.task_id(record['id'], 5)}.json"])
        small = {o["id"] for o in record["objects"][:5]}
        assert g5 == ts.derive_small(
            g30, record, record["prompts"]["5"], ts.task_id(record["id"], 5)
        )
        assert g5.prompt_sha256 == ts._sha(record["prompts"]["5"].encode())
        assert {o.id for o in g5.obligations} == {o.id for o in g30.obligations}
        named = {r.a for r in g5.relations} | {r.b for r in g5.relations}
        inventory = {o["id"] for o in record["objects"]}
        assert named & inventory <= small  # no relation names an object N = 5 does not hold
        for g in (g30, g5):
            has_shadow = any(o.id == "OB-SHADOW" for o in g.obligations)
            assert has_shadow == record["shadow_visible"], record["id"]
        prox = next(o for o in g30.obligations if o.id == "OB-PROX")
        assert set(prox.subject_ids) == set(record["route"]["close_to"])


def test_align_removes_an_unasked_shadow_and_derive_drops_the_other_objects(
    built: tuple[dict[str, Any], dict[str, bytes], dict[str, Any]],
) -> None:
    from scenelab.contracts.v2.goal import GoalSpec

    records, files, _ = built
    p2 = records["base_prompts"][1]  # asks for the shadow
    goal = GoalSpec.model_validate_json(
        files[f"{ts.GOALS.relative_to(ts.REPO).as_posix()}/{ts.task_id(p2['id'], 30)}.json"]
    )
    kept, removed = ts.align_to_record(goal, p2)
    assert kept == goal and removed == []
    aligned, removed = ts.align_to_record(goal, {**p2, "shadow_visible": False})
    assert not any(o.id == "OB-SHADOW" for o in aligned.obligations)
    assert not any(d.kind == "shadow_visible" for d in aligned.dynamic_requirements)
    assert {r["removed_by"] for r in removed} == {"record"} and len(removed) == 2


def test_the_page_lists_each_goalspecs_required_objects(
    built: tuple[dict[str, Any], dict[str, bytes], dict[str, Any]],
) -> None:
    _, files, _ = built
    page = ts.README.read_text(encoding="utf-8")
    rows = ts.required_rows(files)
    assert len(rows) == 7 and all(row in page for row in rows)
    rel = f"{ts.GOALS.relative_to(ts.REPO).as_posix()}/s2-p1-n5.json"
    goal = json.loads(files[rel])
    goal["hard_constraints"] = [h for h in goal["hard_constraints"] if h.get("id") != "cart_01"]
    changed = ts.required_rows({**files, rel: json.dumps(goal).encode()})
    assert (
        "| `s2-p1-n5` | 4 of 5 | `cart_01` |" in changed
    )  # a drifted list no longer matches the page
