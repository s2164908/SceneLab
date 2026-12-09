"""analysis.wp10 against key_sealed.json as main's sampler (study/wp10/sample_pages.py) writes it, the eval_v4
per-run JSON reader, and the expected-columns export.  Synthetic inputs only: the sealed file is generated here
from synthetic renders and verdicts, so the reader stays in sync with the sampler."""

import copy
import hashlib
import json

import pytest

from analysis import export_wp10_columns as exp
from analysis import wp10
from analysis.wp10 import EvalV4Runs, Wp10Error, eval_v4_field_labels, pages_from_key_sealed
from study.wp10 import sample_pages as sp

COMMIT = "cab8bf7fedd7c08686dec1484a061a2fbe07833f"


def _h(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def eval_json(run_id: str) -> bytes:
    """A synthetic eval_v4 per-run JSON (the real field paths come from D's eval_v4 docs later)."""
    physics = "fail" if run_id.startswith("P") else "pass"
    doc = {"run_id": run_id, "layers": {"scene": {"physics": physics}, "safety": {"conclusion": "SAFE"}}}
    return json.dumps(doc, sort_keys=True).encode("utf-8")


def synthetic_inputs():
    """(renders, verdicts) in the sampler's schemas: 4 P, 4 N, 3 regular runs per hazard stratum, non-site
    filler up to 108 old runs, and the 8 WP1 parents (not evaluable)."""
    seeds = iter(range(1, 10_000))
    rows = []

    def add(run_id, *, verify, overall, family="edge", task="i27-s2-w1", population="old_run", layer=None):
        distances = {k: None for k in sp.HAZARD_ORDER}
        distances[family] = 2.5
        rows.append(
            {
                "run_id": run_id,
                "task_id": task,
                "run_seed": next(seeds),
                "population": population,
                "execution_role": "selected",
                "anchor_rule": "closest",
                "t_star_s": 10.0,
                "episode_start_s": 0.0,
                "episode_end_s": 20.0,
                "hazard_distances_m": distances,
                "render_status": "ok",
                "render_sha256": {k: _h(f"{run_id}:{k}") for k in ("image_a", "image_b", "image_c", "clip")},
                "verify_v3_verdict": verify,
                "eval_v4_overall": overall,
                "eval_v4_json_sha256": hashlib.sha256(eval_json(run_id)).hexdigest(),
                "eval_v4_disagreement_layer": layer,
                "telemetry_behaviour_label": None,
            }
        )

    for i in range(4):
        add(f"P{i}", verify="pass", overall="fail", layer=["execution"])
        add(f"N{i}", verify="fail", overall="pass", family="people_vehicle")
    for fam in sp.HAZARD_ORDER:
        for i in range(3):
            add(f"reg-{fam}-{i}", verify="pass", overall="pass", family=fam)
    while sum(r["population"] == "old_run" for r in rows) < sp.EXPECTED_OLD_RUNS:
        add(f"fill{len(rows):03d}", verify="pass", overall="pass", task="s31-fill")
    for t in sp.PARENT_TASKS:
        add(f"parent-{t}", verify=None, overall="not_evaluable", task=t, population="wp1_parent")
    renders = {"schema": sp.RENDERS_SCHEMA, "rows": [{k: r[k] for k in sp.RENDERS_ROW_KEYS} for r in rows]}
    verdicts = {
        "schema": sp.VERDICTS_SCHEMA,
        "wp1_parent_verify_v3_source": {"filename": "wp1_verify_v3.json", "sha256": "c" * 64},
        "eval_v4_json_dir": "/synthetic/eval_v4/runs",
        "rows": [{k: r[k] for k in sp.VERDICTS_ROW_KEYS} for r in rows],
    }
    return renders, verdicts


def sealed_from_sampler(registration_sha256: str = wp10.REGISTRATION_SHA256) -> dict:
    renders, verdicts = synthetic_inputs()
    table = sp.join(sp.parse_renders(renders), sp.parse_verdicts(verdicts))
    _pages, sealed = sp.sample(
        table,
        renders_sha256="d" * 64,
        verdicts_sha256="e" * 64,
        registration_sha256=registration_sha256,
        sampler_commit=COMMIT,
        created="Mon Nov 23 09:00:00 AM AEDT 2026",
    )
    # through the sampler's own serialisation, as PM's file would be
    return json.loads(sp.dumps(sealed))


@pytest.fixture(scope="module")
def sealed():
    return sealed_from_sampler()


def test_reader_matches_the_sampler_layout(sealed):
    assert set(sealed["pages"][0]) == set(wp10.SEALED_PAGE_KEYS)
    pages = pages_from_key_sealed(sealed)
    assert len(pages) == sealed["pages_M"] == 10
    kinds = [p.kind for p in pages]
    assert kinds.count("disagreement") == 6 and kinds.count("regular") == 3 and kinds.count("repeat") == 1
    (rep,) = [p for p in pages if p.kind == "repeat"]
    original = pages[rep.repeat_of - 1]
    # repeat_of is the original's page_no, and the repeat page carries the original's run_id
    assert isinstance(rep.repeat_of, int) and original.kind == "regular" and original.run_id == rep.run_id
    assert all(p.repeat_of is None for p in pages if p.kind != "repeat")
    assert {p.stratum for p in pages if p.kind == "disagreement"} == {"P", "N"}
    assert pages[0].kind == "regular"  # §3.4 step 1
    labels = wp10.adj3_labels_from_key_sealed(sealed)
    assert labels == {e["page_no"]: e["eval_v4_overall"] for e in sealed["pages"]}


def test_reader_refuses_other_layouts_and_registrations(sealed):
    with pytest.raises(Wp10Error, match="top-level object"):
        pages_from_key_sealed(sealed["pages"])
    with pytest.raises(Wp10Error, match="registration_sha256"):
        pages_from_key_sealed(sealed_from_sampler("f" * 64))
    assert len(pages_from_key_sealed(sealed_from_sampler("f" * 64), check_registration=False)) == 10
    bad = copy.deepcopy(sealed)
    bad["pages"][0]["extra"] = 1
    with pytest.raises(Wp10Error, match="keys"):
        pages_from_key_sealed(bad)
    bad = copy.deepcopy(sealed)
    bad["pages_M"] = 9
    with pytest.raises(Wp10Error, match="pages_M"):
        pages_from_key_sealed(bad)
    bad = copy.deepcopy(sealed)
    rep = next(e for e in bad["pages"] if e["kind"] == "repeat")
    rep["repeat_of"] = next(e["run_id"] for e in bad["pages"] if e["kind"] == "regular")  # a run_id, not a page_no
    with pytest.raises(Wp10Error, match="not a page number"):
        pages_from_key_sealed(bad)
    bad = copy.deepcopy(sealed)
    next(e for e in bad["pages"] if e["kind"] == "repeat")["run_id"] = "someone-else"
    with pytest.raises(Wp10Error, match="differs from its original"):
        pages_from_key_sealed(bad)


def _write_eval_dir(tmp_path, sealed):
    for run_id in sealed["eval_v4_runs"]["json_sha256"]:
        (tmp_path / f"{run_id}.json").write_bytes(eval_json(run_id))


def test_eval_v4_field_labels_from_per_run_json(tmp_path, sealed):
    _write_eval_dir(tmp_path, sealed)
    pages = pages_from_key_sealed(sealed)
    runs = EvalV4Runs.from_key_sealed(sealed, dir_override=tmp_path)
    assert EvalV4Runs.from_key_sealed(sealed).dir.as_posix() == "/synthetic/eval_v4/runs"
    q2 = eval_v4_field_labels(runs, pages, ("layers", "scene", "physics"))
    assert q2 == {p.page_no: ("fail" if p.run_id.startswith("P") else "pass") for p in pages}
    q3 = eval_v4_field_labels(runs, pages, ["layers", "safety", "conclusion"])
    assert set(q3.values()) == {"SAFE"}
    (rep,) = [p for p in pages if p.kind == "repeat"]
    assert q2[rep.page_no] == q2[rep.repeat_of]
    # the labels plug straight into the summary's cross-tabs
    from tests.test_wp10 import parse, row, stamp, varied

    def answers(i):  # the repeat page answers as its original, so nobody is an X2 case
        sc = varied(i)
        sc[rep.page_no] = sc[rep.repeat_of]
        return sc

    subs = parse(*[row(stamp(60 * i), scene=answers(i)) for i in range(1, 4)])
    s = wp10.wp10_summary(
        subs, pages, labels={"Q2": q2, "Q3": q3, "ADJ-3": wp10.adj3_labels_from_key_sealed(sealed)}, wp5_changes={}
    )
    ct = s["versions"]["after"]["crosstabs"]
    assert set(ct) == {"ADJ-3", "Q2", "Q3"} and set(ct["Q2"]["total"]) - {"total_note"} <= {"pass", "fail"}
    assert s["pages"][0]["run_id"] == pages[0].run_id


def test_eval_v4_field_labels_refusals(tmp_path, sealed):
    _write_eval_dir(tmp_path, sealed)
    pages = pages_from_key_sealed(sealed)
    runs = EvalV4Runs.from_key_sealed(sealed, dir_override=tmp_path)
    with pytest.raises(Wp10Error, match="not a string"):
        eval_v4_field_labels(runs, pages, ("layers", "scene"))
    with pytest.raises(Wp10Error, match="no layers/physics"):
        eval_v4_field_labels(runs, pages, ("layers", "physics"))
    with pytest.raises(Wp10Error, match="non-empty"):
        eval_v4_field_labels(runs, pages, ())
    target = tmp_path / f"{pages[0].run_id}.json"
    target.write_bytes(target.read_bytes() + b" ")
    with pytest.raises(Wp10Error, match="sha256"):
        eval_v4_field_labels(runs, pages, ("layers", "scene", "physics"))
    target.unlink()
    with pytest.raises(Wp10Error, match="cannot read"):
        eval_v4_field_labels(runs, pages, ("layers", "scene", "physics"))
    with pytest.raises(Wp10Error, match="no eval_v4 JSON sha256"):
        eval_v4_field_labels(EvalV4Runs(tmp_path, {}), pages, ("layers", "scene", "physics"))
    with pytest.raises(Wp10Error, match="no run_id"):
        eval_v4_field_labels(runs, [wp10.Page(1, "regular")], ("layers", "scene", "physics"))
    with pytest.raises(Wp10Error, match="eval_v4_runs"):
        EvalV4Runs.from_key_sealed({"pages": []})


# --------------------------------------------------------------------------------------------- expected columns


def test_expected_columns_export_is_deterministic(tmp_path):
    a = exp.write(tmp_path / "a" / "expected_columns.json")
    b = exp.write(tmp_path / "b.json")
    assert a == b
    doc = json.loads((tmp_path / "b.json").read_text(encoding="utf-8"))
    assert doc["header"]["registration_sha256"] == wp10.REGISTRATION_SHA256
    assert doc["header"]["n_scene_pages"] == 10 and doc["header"]["n_columns"] == 62
    cols = doc["columns"]
    assert [(c["id"], c["header"]) for c in cols] == wp10.expected_columns(10)
    assert [c["position"] for c in cols] == list(range(1, 63))
    by_id = {c["id"]: c for c in cols}
    assert by_id["Timestamp"]["options"] is None and by_id["C3"]["options"] is None
    assert by_id["F2"]["options"] is None
    assert by_id["B2"]["options"] == ["None", "Less than 2", "2–10", "More than 10", "Prefer not to say"]
    assert by_id["ADJ-3@10"]["options"] == ["Yes", "No", "Can't tell"]
    assert by_id["T9"]["options"][-1] == "Not sure"
    assert "2–10" in (tmp_path / "b.json").read_text(encoding="utf-8")  # UTF-8, not \\u escapes


@pytest.mark.skipif(not exp.DEFAULT_OUT.exists(), reason="exported file not on this machine")
def test_exported_file_is_current():
    assert exp.DEFAULT_OUT.read_text(encoding="utf-8") == exp.dumps(exp.document())
