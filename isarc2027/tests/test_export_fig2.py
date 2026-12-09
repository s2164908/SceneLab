import copy
import csv
import hashlib
import json
import shutil
from pathlib import Path

import pytest

import analysis.export_fig2 as export_fig2
from analysis.export_fig2 import (
    FRAMES_DIR,
    MIN_ROBOT_PIXELS,
    REPEAT_RUN,
    ROBOT_LABEL,
    SITE_REF_COMMIT,
    SUMS_FILE,
    T19B_REDRESS_MANIFEST_SHA256,
    T19B_REF,
    T19B_SITE_HEAD,
    ExportError,
    PipeCandidate,
    _collect_figure,
    _collect_launches,
    check_figure_summary,
    check_launches,
    check_pipe_frame,
    check_site_frames,
    main,
    select_pipe_bundle,
)
from analysis.export_pilot_design import PILOT_REF
from analysis.manifest import sha256_file
from analysis.site_reference import FIGURE_RUN, LAUNCH_RUN

REPO = Path(__file__).resolve().parent.parent
FIG2 = REPO / "data/figures/fig2"
SITE_REF = Path("/mnt/cold/scenelab-isarc27/site-ref")
TASKS = ("i27-s2-w1", "i27-s5-w1", "i27-s8-w1")
USED_LAUNCH = {"i27-s2-w1": 1, "i27-s5-w1": 1, "i27-s8-w1": 2}  # s8 launch 1 failed in PlayMode (PM R42)
RUN_DIRS = {t: SITE_REF / "raw-t19b" / t / f"launch-{USED_LAUNCH[t]}" for t in TASKS}
PANELS = ["i27-s2-w1-2-8.00.png", "i27-s5-w1-2-11.88.png", "i27-s8-w1-2-3.92.png"]
T19B_FILES = ["frames.json", *PANELS, "provenance-fig2-t19b.json", "summary-raw-t19b.json"]
LAUNCH_FILES = ["summary-raw-t17b.json", "summary-raw-t17b-repeat.json", "launches.json"]
PIPE_FILES = ["pipe-chase_t10.png", "pipe-frames.json", "pipe.json"]
DESIGN = json.loads((REPO / "data/site/design.json").read_text(encoding="utf-8"))
CAPABILITIES = {t["task_id"]: t["capability"] for t in DESIGN["tasks"]}


def _load(name):
    return json.loads((FIG2 / name).read_text(encoding="utf-8"))


def _summaries():
    """task id -> its used launch's summary.json, as the exporter reads it."""
    return {e["task_id"]: [e] for e in _load("summary-raw-t19b.json")}


def test_select_pipe_bundle_drops_the_reference_cluster_and_takes_the_farthest():
    candidates = [
        PipeCandidate("r0", 11, 0.0),
        PipeCandidate("r1", 11, 1.99),
        PipeCandidate("r2", 22, 5.0),
        PipeCandidate("r3", 11, 9.5),
    ]
    assert select_pipe_bundle(candidates, 2.0) == (PipeCandidate("r3", 11, 9.5), 2)


def test_select_pipe_bundle_breaks_ties_by_run_then_replay():
    candidates = [PipeCandidate("rb", 11, 7.0), PipeCandidate("ra", 33, 7.0), PipeCandidate("ra", 22, 7.0)]
    assert select_pipe_bundle(candidates, 2.0)[0] == PipeCandidate("ra", 22, 7.0)


def test_select_pipe_bundle_without_generated_scenes_raises():
    with pytest.raises(ExportError, match="no accepted, V-passed bundle"):
        select_pipe_bundle([PipeCandidate("r0", 11, 0.2)], 2.0)


def _frames_doc(z):
    return {
        "frames": [
            {"camera_id": "chase", "sim_time_s": 10.0, "robot_pose": {"z": z}},
            {"camera_id": "chase", "sim_time_s": 20.0, "robot_pose": {"z": 21.0}},
        ]
    }


def test_check_pipe_frame_accepts_the_robot_inside_the_pipe():
    assert check_pipe_frame(_frames_doc(11.0), {ROBOT_LABEL: 5000, 1: 9}, 20.0) == {
        "robot_z_m": 11.0, "robot_pixels": 5000,
    }


@pytest.mark.parametrize(
    "z, pixels, match",
    [
        (0.0, 5000, "not inside the 20.0 m pipe"),
        (20.5, 5000, "not inside"),
        (11.0, MIN_ROBOT_PIXELS - 1, "robot pixels, fewer than"),
    ],
)
def test_check_pipe_frame_rejects(z, pixels, match):
    with pytest.raises(ExportError, match=match):
        check_pipe_frame(_frames_doc(z), {ROBOT_LABEL: pixels}, 20.0)


def test_check_pipe_frame_needs_exactly_one_frame():
    doc = _frames_doc(11.0)
    doc["frames"].append(dict(doc["frames"][0]))
    with pytest.raises(ExportError, match="2 chase_t10 frames"):
        check_pipe_frame(doc, {ROBOT_LABEL: 5000}, 20.0)


def test_runs_are_split():
    assert (FIGURE_RUN, LAUNCH_RUN, REPEAT_RUN) == ("raw-t19b", "raw-t17b", "raw-t17b-repeat")


def test_committed_site_frames_pass_the_checks():
    panels = check_site_frames(_load("frames.json"), _summaries(), RUN_DIRS, CAPABILITIES)
    assert [p["file"] for p in panels] == PANELS
    for panel in panels:
        assert sha256_file(FIG2 / panel["file"]) == panel["sha256"]
    s8 = next(p for p in panels if p["task_id"] == "i27-s8-w1")
    assert s8["evidence"] == "/mnt/cold/scenelab-isarc27/site-ref/raw-t19b/i27-s8-w1/launch-2/i27-s8-w1-s11"


def test_committed_figure_summaries():
    assert [e["task_id"] for e in _load("summary-raw-t19b.json")] == list(TASKS)
    summaries = _summaries()
    for task in TASKS:
        entry = check_figure_summary(summaries[task], task, task)
        assert entry["evidence"] == str(RUN_DIRS[task] / f"{task}-s11")
    outcomes = {t: (s[0]["outcome"], s[0]["stop_gap_m"]) for t, s in summaries.items()}
    assert outcomes == {
        "i27-s2-w1": ("PLACED", None),
        "i27-s5-w1": ("SAFE_STOP_CLIFF", 3.15058),
        "i27-s8-w1": ("SAFE_STOP_PROTECTED_ACTOR", 3.0103999999999984),
    }


def test_committed_provenance_is_the_ref():
    provenance = _load("provenance-fig2-t19b.json")
    assert (provenance["site_head"], provenance["redress_manifest_sha256"]) == (
        T19B_SITE_HEAD, T19B_REDRESS_MANIFEST_SHA256,
    )
    assert T19B_SITE_HEAD in T19B_REF and T19B_REDRESS_MANIFEST_SHA256 in T19B_REF
    assert {t: v["used_launch"] for t, v in provenance["tasks"].items()} == USED_LAUNCH
    assert {t: v["summary_json"] for t, v in provenance["tasks"].items()} == {
        t: str(d / "summary.json") for t, d in RUN_DIRS.items()
    }


def test_site_frames_stop_gap_must_be_the_summarys():
    frames = _load("frames.json")
    next(f for f in frames["frames"] if f["task_id"] == "i27-s8-w1")["stop_gap_m"] = 3.23  # the runtime's
    with pytest.raises(ExportError, match="stop_gap_m 3.23 is not the summary's"):
        check_site_frames(frames, _summaries(), RUN_DIRS, CAPABILITIES)


def test_site_frames_must_come_from_the_used_launch():
    run_dirs = {**RUN_DIRS, "i27-s8-w1": SITE_REF / "raw-t19b/i27-s8-w1/launch-1"}
    with pytest.raises(ExportError, match="is not the summary's in .*i27-s8-w1/launch-1"):
        check_site_frames(_load("frames.json"), _summaries(), run_dirs, CAPABILITIES)


def test_site_frames_summary_evidence_must_be_the_used_launch():
    summaries = _summaries()
    summaries["i27-s8-w1"][0]["evidence"] = str(SITE_REF / "raw-t19b/i27-s8-w1/launch-1/i27-s8-w1-s11")
    with pytest.raises(ExportError, match="is not the summary's in"):
        check_site_frames(_load("frames.json"), summaries, RUN_DIRS, CAPABILITIES)


def test_site_frames_need_one_panel_per_task():
    frames = _load("frames.json")
    frames["frames"] = [{**f, "n": 2} if f["task_id"] == "i27-s2-w1" else f for f in frames["frames"]]
    with pytest.raises(ExportError, match="one n = 2 frame per site capability"):
        check_site_frames(frames, _summaries(), RUN_DIRS, CAPABILITIES)
    frames = _load("frames.json")
    frames["frames"] = [f for f in frames["frames"] if not (f["task_id"] == "i27-s8-w1" and f["n"] == 2)]
    with pytest.raises(ExportError, match="one n = 2 frame per site capability"):
        check_site_frames(frames, _summaries(), RUN_DIRS, CAPABILITIES)


def test_figure_summary_is_one_passed_entry_of_its_task():
    (entry,) = _summaries()["i27-s8-w1"]
    with pytest.raises(ExportError, match="2 entries, expected 1"):
        check_figure_summary([entry, entry], "i27-s8-w1", "s")
    with pytest.raises(ExportError, match="task_id 'i27-s8-w1' is not i27-s5-w1"):
        check_figure_summary([entry], "i27-s5-w1", "s")
    with pytest.raises(ExportError, match="i27-s8-w1 did not pass"):
        check_figure_summary([{**entry, "pass": False}], "i27-s8-w1", "s")


def test_launches_are_one_cell_with_the_same_outcome():
    summary, repeat = _load("summary-raw-t17b.json"), _load("summary-raw-t17b-repeat.json")
    assert check_launches(summary, repeat)["stop_gap_m"] == 3.62229
    changed = copy.deepcopy(repeat)
    changed[0]["outcome"] = "SAFETY_VIOLATION_CLIFF"
    with pytest.raises(ExportError, match="outcome"):
        check_launches(summary, changed)
    with pytest.raises(ExportError, match="2 entries, expected 1"):
        check_launches(summary, repeat * 2)


def test_real_export_is_registered():
    files = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    mine = {k: v for k, v in files.items() if k.startswith("data/figures/fig2/")}
    assert sorted(Path(k).name for k in mine) == sorted(T19B_FILES + LAUNCH_FILES + PIPE_FILES)
    refs = {**dict.fromkeys(T19B_FILES, T19B_REF), **dict.fromkeys(LAUNCH_FILES, SITE_REF_COMMIT)}
    refs |= dict.fromkeys(PIPE_FILES, PILOT_REF)
    for key, entry in mine.items():
        assert entry["ref"] == refs[Path(key).name], key
    summary = mine["data/figures/fig2/summary-raw-t19b.json"]
    paths = [str(RUN_DIRS[t] / "summary.json") for t in TASKS]
    assert summary["original_path"] == " and ".join(paths)
    assert [s["path"] for s in summary["sources"]] == paths
    assert all(len(s["sha256"]) == 64 for s in summary["sources"])


def test_pipe_panel_is_an_accepted_v_passed_generated_scene():
    pipe = _load("pipe.json")
    with open(REPO / "data/pilot_v1/slots.csv", newline="") as f:
        slot = next(r for r in csv.DictReader(f) if r["run_id"] == pipe["run_id"])
    assert slot["accepted"] == "True" and slot["condition"] == pipe["condition"]
    assert (slot["case_id"], int(slot["seed"])) == (pipe["case_id"], pipe["seed"])
    assert pipe["v_verdict"] == "pass" and pipe["mad_to_reference"] >= pipe["mad_threshold"] == 2.0
    assert pipe["reference"] == "cal-05" and pipe["pool"]["dropped_as_reference"] > 0
    frame = next(
        f for f in _load("pipe-frames.json")["frames"] if (f["camera_id"], f["sim_time_s"]) == ("chase", 10.0)
    )
    assert frame["rgb"] == "chase_t10.png"
    assert 0 < frame["robot_pose"]["z"] < float(slot["winner_pipe_length_m"])


def _reseal(root, monkeypatch, skip=()):
    """Rewrite the fixture's SHA256SUMS over its fig2-t19b files (but ``skip``) and pin it."""
    frames_dir = root / FRAMES_DIR
    names = sorted(p.name for p in frames_dir.iterdir() if p.name not in (SUMS_FILE, *skip))
    lines = "".join(f"{sha256_file(frames_dir / n)}  {n}\n" for n in names)
    (frames_dir / SUMS_FILE).write_text(lines, encoding="utf-8")
    monkeypatch.setattr(export_fig2, "SUMS_SHA256", hashlib.sha256(lines.encode()).hexdigest())


def _write_json(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc), encoding="utf-8")


def _site_ref(tmp_path, monkeypatch):
    """A site-ref tree like the cold store's, rebuilt from the committed export with its paths moved
    (and SHA256SUMS re-pinned)."""
    root = tmp_path / "site-ref"
    old = str(SITE_REF)

    def moved(name):
        return json.loads(json.dumps(_load(name)).replace(old, str(root)))

    frames = moved("frames.json")
    _write_json(root / FRAMES_DIR / "frames.json", frames)
    _write_json(root / FRAMES_DIR / "provenance.json", moved("provenance-fig2-t19b.json"))
    for f in frames["frames"]:
        if f["n"] == 2:
            (root / FRAMES_DIR / f["file"]).write_bytes((FIG2 / f["file"]).read_bytes())
    for entry in moved("summary-raw-t19b.json"):
        _write_json(root / f"raw-t19b/{entry['task_id']}/launch-{USED_LAUNCH[entry['task_id']]}/summary.json", [entry])
    for run, name in (("raw-t17b", "summary-raw-t17b.json"), (REPEAT_RUN, "summary-raw-t17b-repeat.json")):
        _write_json(root / run / "summary.json", moved(name))
    for launch in _load("launches.json")["launches"]:
        _write_json(Path(launch["evidence"].replace(old, str(root))) / "build_receipt.json", launch["build_receipt"])
    _reseal(root, monkeypatch)
    return root


def test_collect_figure_from_a_site_ref_tree(tmp_path, monkeypatch):
    root = _site_ref(tmp_path, monkeypatch)
    out = _collect_figure(root, CAPABILITIES)
    assert sorted(out) == sorted(T19B_FILES)
    for name in PANELS:
        assert out[name] == ((FIG2 / name).read_bytes(), str(root / FRAMES_DIR / name))
    data, original, extra = out["summary-raw-t19b.json"]
    sources = [root / f"raw-t19b/{t}/launch-{USED_LAUNCH[t]}/summary.json" for t in TASKS]
    assert json.loads(data) == [json.loads(p.read_text(encoding="utf-8"))[0] for p in sources]
    assert data == export_fig2._dump(json.loads(data))  # written like launches.json
    assert original == " and ".join(map(str, sources))
    assert extra == {"sources": [{"path": str(p), "sha256": sha256_file(p)} for p in sources]}
    assert out["provenance-fig2-t19b.json"][0] == (root / FRAMES_DIR / "provenance.json").read_bytes()
    assert out["provenance-fig2-t19b.json"][1] == str(root / FRAMES_DIR / "provenance.json")


def test_collect_launches_from_a_site_ref_tree(tmp_path, monkeypatch):
    out = _collect_launches(_site_ref(tmp_path, monkeypatch))
    assert sorted(out) == sorted(LAUNCH_FILES)
    launches = json.loads(out["launches.json"][0])["launches"]
    assert [r["stop_gap_m"] for r in launches] == [3.62229, 3.03577]
    assert [r["summary"] for r in launches] == ["summary-raw-t17b.json", "summary-raw-t17b-repeat.json"]
    committed = _load("launches.json")["launches"]
    assert [r["build_receipt"] for r in launches] == [r["build_receipt"] for r in committed]


def test_collect_figure_refuses_unpinned_sums(tmp_path, monkeypatch):
    root = _site_ref(tmp_path, monkeypatch)
    monkeypatch.undo()  # the real pin
    with pytest.raises(ExportError, match="SHA256SUMS: sha256 is not the pinned 7383143f"):
        _collect_figure(root, CAPABILITIES)


def test_collect_figure_refuses_a_file_that_does_not_verify(tmp_path, monkeypatch):
    root = _site_ref(tmp_path, monkeypatch)
    (root / FRAMES_DIR / "provenance.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ExportError, match="provenance.json does not verify"):
        _collect_figure(root, CAPABILITIES)


def test_collect_figure_refuses_sums_that_miss_a_copied_file(tmp_path, monkeypatch):
    root = _site_ref(tmp_path, monkeypatch)
    _reseal(root, monkeypatch, skip=("provenance.json",))
    with pytest.raises(ExportError, match=r"does not list \['provenance.json'\]"):
        _collect_figure(root, CAPABILITIES)


def test_collect_figure_refuses_a_frame_that_is_not_frames_json(tmp_path, monkeypatch):
    root = _site_ref(tmp_path, monkeypatch)
    (root / FRAMES_DIR / "i27-s5-w1-2-11.88.png").write_bytes(b"other")
    _reseal(root, monkeypatch)
    with pytest.raises(ExportError, match="i27-s5-w1-2-11.88.png: sha256 differs"):
        _collect_figure(root, CAPABILITIES)


def _edit_provenance(root, monkeypatch, edit):
    path = root / FRAMES_DIR / "provenance.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    edit(doc)
    _write_json(path, doc)
    _reseal(root, monkeypatch)


@pytest.mark.parametrize("key", ["site_head", "redress_manifest_sha256"])
def test_collect_figure_refuses_another_build(tmp_path, monkeypatch, key):
    root = _site_ref(tmp_path, monkeypatch)
    _edit_provenance(root, monkeypatch, lambda doc: doc.update({key: "0" * 40}))
    with pytest.raises(ExportError, match=f"{key} '0+' is not"):
        _collect_figure(root, CAPABILITIES)


def test_collect_figure_refuses_a_summary_json_of_another_launch(tmp_path, monkeypatch):
    root = _site_ref(tmp_path, monkeypatch)
    _edit_provenance(root, monkeypatch, lambda doc: doc["tasks"]["i27-s8-w1"].update(used_launch=1))
    with pytest.raises(ExportError, match="i27-s8-w1: summary_json .*launch-2/summary.json is not launch 1's"):
        _collect_figure(root, CAPABILITIES)


def test_collect_figure_refuses_the_failed_launch(tmp_path, monkeypatch):
    root = _site_ref(tmp_path, monkeypatch)
    failed = root / "raw-t19b/i27-s8-w1/launch-1"
    (entry,) = json.loads((failed.parent / "launch-2/summary.json").read_text(encoding="utf-8"))
    _write_json(failed / "summary.json", [{**entry, "pass": False, "evidence": str(failed / "i27-s8-w1-s11")}])

    def use_launch_1(doc):
        doc["tasks"]["i27-s8-w1"].update(used_launch=1, summary_json=str(failed / "summary.json"))

    _edit_provenance(root, monkeypatch, use_launch_1)
    with pytest.raises(ExportError, match="i27-s8-w1 did not pass"):
        _collect_figure(root, CAPABILITIES)


def test_collect_figure_refuses_a_summary_in_the_wrong_launch_dir(tmp_path, monkeypatch):
    root = _site_ref(tmp_path, monkeypatch)
    path = root / "raw-t19b/i27-s8-w1/launch-2/summary.json"
    entries = json.loads(path.read_text(encoding="utf-8"))
    entries[0]["evidence"] = str(root / "raw-t19b/i27-s8-w1/launch-1/i27-s8-w1-s11")
    _write_json(path, entries)
    with pytest.raises(ExportError, match="is not the summary's in .*launch-2"):
        _collect_figure(root, CAPABILITIES)


def test_collect_launches_refuses_launches_of_different_builds(tmp_path, monkeypatch):
    root = _site_ref(tmp_path, monkeypatch)
    receipt = root / REPEAT_RUN / "i27-s5-w1-s11/build_receipt.json"
    receipt.write_text(json.dumps({**json.loads(receipt.read_text()), "spec_sha256": "0" * 64}))
    with pytest.raises(ExportError, match="build_receipt spec_sha256 differs"):
        _collect_launches(root)


def test_collect_launches_refuses_a_repeat_outside_its_run(tmp_path, monkeypatch):
    root = _site_ref(tmp_path, monkeypatch)
    summary = root / REPEAT_RUN / "summary.json"
    entries = json.loads(summary.read_text())
    entries[0]["evidence"] = str(root / "raw-t17b/i27-s5-w1-s11")
    summary.write_text(json.dumps(entries))
    with pytest.raises(ExportError, match="is not .*raw-t17b-repeat"):
        _collect_launches(root)


def _repo_root(tmp_path):
    root = tmp_path / "repo"
    (root / "data/site").mkdir(parents=True)
    shutil.copy(REPO / "data/site/design.json", root / "data/site/design.json")
    shutil.copy(REPO / "data/MANIFEST.json", root / "data/MANIFEST.json")
    shutil.copytree(FIG2, root / "data/figures/fig2")
    return root


def test_main_part_site_leaves_the_pipe_files(tmp_path, monkeypatch):
    site_ref, root = _site_ref(tmp_path, monkeypatch), _repo_root(tmp_path)
    pipe_before = {n: (root / "data/figures/fig2" / n).read_bytes() for n in PIPE_FILES}
    entries_before = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    (root / "data/figures/fig2/frames.json").write_text("{}", encoding="utf-8")  # replaced by the export
    assert main(["--part", "site", "--site-ref", str(site_ref), "--root", str(root)]) == 0
    assert {n: (root / "data/figures/fig2" / n).read_bytes() for n in PIPE_FILES} == pipe_before
    entries = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    for name in PIPE_FILES:
        key = f"data/figures/fig2/{name}"
        assert entries[key] == entries_before[key]
    assert (root / "data/figures/fig2/frames.json").read_bytes() == (site_ref / FRAMES_DIR / "frames.json").read_bytes()
    for name in T19B_FILES:
        entry = entries[f"data/figures/fig2/{name}"]
        assert entry["ref"] == T19B_REF and entry["original_path"].startswith(str(site_ref))
    assert len(entries["data/figures/fig2/summary-raw-t19b.json"]["sources"]) == 3
    assert entries["data/figures/fig2/launches.json"]["ref"] == SITE_REF_COMMIT


def test_main_part_all_needs_the_vgr_extract(tmp_path, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--root", str(tmp_path)])
    assert exit_info.value.code == 2
    assert "--vgr-sql is required for --part all" in capsys.readouterr().err
