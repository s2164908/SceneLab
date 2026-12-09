"""final_delivery (task V10b): byte copies of the delivered clips checked against their pinned
sha256 before and after, nothing of the memory clip (U24), and README.md generated from the
provenance files (every value read from them, so a changed file changes the README).
"""

import copy
import json
from pathlib import Path

import pytest

pytest.importorskip("PIL")
pytest.importorskip("yaml")
pytest.importorskip("imageio_ffmpeg")

from video import clip_common as cc  # noqa: E402
from video import final_delivery as fd  # noqa: E402


def sha_of(data: bytes) -> str:
    import hashlib

    return hashlib.sha256(data).hexdigest()


# --- provenance documents in the shapes the delivered clips use ----------------------------------


def pipe_doc():
    verdict = {
        "h_matches": True,
        "stored_h": {"passed": True, "source": "final_replay"},
        "replay_h": {"passed": True},
    }
    return {
        "clip_id": "pipe_a_vs_d",
        "generated_at": "2026-11-03T11:47:57+00:00",
        "on_screen_text": {"decision": "controller notes V6 / R21: literal record values"},
        "tool": {"script": "video/make_pipe_clips.py", "commit": "b2f2392", "branch": "main", "dirty": False},
        "sources": {
            "pilot_worktree": {"commit": "75d951b8", "describe": "pilot-v1-2", "dirty": False},
            "recordings": {
                "a_final": {
                    "run_id": "run-a", "candidate": {"id": "cand-a"}, "seed": 33,
                    "directory": "/raw/a-final-s33", "replay_json": {"path": "/raw/a-final-s33/replay.json"},
                    "replay_tool": {"commit": "ff59d0c"}, "replay_worktree": {"commit": "75d951b8"},
                    "verdict_comparison": verdict,
                },
            },
        },  # fmt: skip
    }


def fix_doc():
    def vc(stored, replayed, match):
        return {
            "match": match,
            "stored_verdict": {"passed": stored, "outcome_code": "PLACED" if stored else None},
            "replayed_verdict": {"passed": replayed, "outcome_code": "PLACED" if replayed else None},
        }

    return {
        "clip_id": "physics_fix",
        "decision": {"id": "U20", "note": "approved"},
        "tool": {"script": "video/make_physics_fix.py", "commit": "2765d53", "branch": "main", "dirty": False},
        "sources": {
            "record": {"commit": "f7cf6958", "path": "data/stage31/records/s31-x.json", "run_id": "s31-x"},
            "recordings": {
                "execution 0": {"candidate_id": "cand-0", "cell_seed": 11, "job_seed": 1547519201,
                                "directory": "/raw/exec0", "stored_evidence_dir": "/data/runs/execution-0",
                                "verdict_comparison": vc(False, False, True)},
                "execution 3 (selected)": {"candidate_id": "cand-3", "cell_seed": 11, "job_seed": 2028604391,
                                           "directory": "/raw/exec3", "verdict_comparison": vc(True, True, True)},
            },
        },  # fmt: skip
    }


def montage_doc():
    return {
        "clip_id": "physics_montage",
        "on_screen_text": {"decision": "U11 (2026-11-03): exactly these lines, nothing else"},
        "tool": {"script": "video/make_physics_montage.py", "commit": "ee03da5", "branch": "video", "dirty": False},
        "sources": {"demo_report": {"worktree": {"commit": "aacb7a96", "describe": "stage31-rc3"}}},
        "segments": [
            {"capability": 1, "title": "Material rebound", "run_id": "s31-c1", "candidate_id": "cand-c1",
             "cell_seed": 11, "evidence_dir": "/ev/c1",
             "verdict": {"demo_report_status": "passed", "demo_report_outcome_code": "REACHED_GOAL",
                         "replay_outcome_code": "REACHED_GOAL", "note": "No separate re-run is involved."}},
            {"capability": 7, "title": "Robot water entry", "run_id": "s31-c7", "candidate_id": "cand-c7",
             "verdict": {"stored_passed": True, "stored_outcome_code": "REFUSED_WATER_ENTRY", "replay_match": True,
                         "replayed_passed": True, "replayed_outcome_code": "REFUSED_WATER_ENTRY"}},
        ],
    }  # fmt: skip


def demo_doc():
    return {
        "clip_id": "overall_demo",
        "decision": {"id": "U23", "related": ["U16", "U26"]},
        "approval": {"decision": "Q29", "status": "approved", "approved_decision": "U23"},
        "cut": "final",
        "output": {"path": "/v/final/overall_demo.mp4", "duration_s": 281.8, "frames": 7045, "sha256": "d" * 64},
        "tool": {"script": "video/make_overall_demo.py", "commit": "abc1234", "branch": "video-v10b", "dirty": False},
        "on_screen_text": {"data": {"derived": {"pilot.json": {"commit": "6784aa8", "path": "data/derived/pilot.json"}}}},
        "sources": {"pipe_a_vs_d": {"mp4": {"sha256": "8f07"}, "provenance_json": {"sha256": "e0a4"}}},
        "sections_seconds": {"walkthrough": 70.0},
        "window_rule": {
            "windows": [
                {"part": "walkthrough.lineage_chase", "source_clip": "pipe_d_lineage", "source_frames": [494, 993],
                 "frames": 500, "rule": "pipe (U26: ...): ends 4 s after the later goal_reached",
                 "evidence": {"d_root": {"kind": "goal_reached", "t_s": 19.52, "file": {"path": "/ev/telemetry.csv"}}},
                 "fallback": None},
            ]
        },
    }  # fmt: skip


def with_output(doc, sha, frames=750, duration=30.0):
    doc = copy.deepcopy(doc)
    doc["output"] = {"sha256": sha, "frames": frames, "duration_s": duration}
    return doc


MEMORY = {
    "path": "raw/memory/diag-summary.json",
    "sha256": "3" * 64,
    "failing": [{"task_id": "s31-m2-1", "arm": "memory_on", "round": 3, "not_reproduced": 3, "replays": 3}],
}


def readme(docs=None, demo=None, memory=None):
    docs = docs or {"pipe_a_vs_d": with_output(pipe_doc(), "a" * 64), "physics_fix": with_output(fix_doc(), "f" * 64),
                    "physics_montage": with_output(montage_doc(), "m" * 64, 1650, 66.0)}  # fmt: skip
    return fd.readme_text(demo or demo_doc(), docs, memory or MEMORY)


# --- README -------------------------------------------------------------------------------------


def test_the_readme_lists_each_file_with_its_provenance_values():
    text = readme()
    assert "## Overall demo (overall_demo)" in text and "- file: `overall_demo.mp4`" in text
    assert "- duration: 281.8 s, 7045 frames" in text and f"- sha256: `{'d' * 64}`" in text
    assert "- file: `clips/pipe_a_vs_d.mp4`" in text and f"- sha256: `{'a' * 64}`" in text
    assert "- contact sheet: `clips/physics_fix-contact-sheet.png`" in text
    assert "- duration: 66.0 s, 1650 frames" in text
    assert "decision `U23`; related: U16, U26" in text and "decision `U20`" in text
    assert "on-screen text: U11 (2026-11-03): exactly these lines, nothing else" in text
    assert "builder `video/make_physics_fix.py`: commit `2765d53`" in text
    assert "sources.record: commit `f7cf6958`" in text and "sources.demo_report.worktree: commit `aacb7a96`" in text
    assert "results data pilot.json: commit `6784aa8`" in text
    assert "`pipe_a_vs_d` mp4 sha256 `8f07`, provenance sha256 `e0a4`" in text


def test_the_readme_sources_and_verdicts_are_per_recorded_episode():
    text = readme()
    assert "| a_final | `run-a` | `cand-a` | 33 / null | `/raw/a-final-s33` | not recorded |" in text
    assert "| a_final | H passed true, source \"final_replay\" | H passed true | true (h_matches) |" in text
    assert "| execution 0 | `s31-x` | `cand-0` | 11 / 1547519201 | `/raw/exec0` | `/data/runs/execution-0` |" in text
    assert ("| execution 0 | passed false, outcome_code null | passed false, outcome_code null | true (match) |") in text
    assert "| execution 3 (selected) | passed true, outcome_code \"PLACED\" |" in text
    assert "| c7 Robot water entry | stored_passed true, stored_outcome_code \"REFUSED_WATER_ENTRY\" |" in text
    assert "true (replay_match)" in text
    # a montage segment with no separate re-run: the fields as recorded, no match invented
    assert "| c1 Material rebound | demo_report_status \"passed\", demo_report_outcome_code \"REACHED_GOAL\" |" in text
    assert "not recorded in the provenance (note: No separate re-run is involved.)" in text


def test_a_changed_provenance_value_changes_the_readme():
    docs = {"physics_fix": with_output(fix_doc(), "f" * 64)}
    before = readme(docs)
    docs["physics_fix"]["sources"]["recordings"]["execution 0"]["verdict_comparison"]["match"] = False
    docs["physics_fix"]["output"]["sha256"] = "e" * 64
    after = readme(docs)
    assert "false (match)" in after and "false (match)" not in before
    assert f"`{'e' * 64}`" in after and f"`{'f' * 64}`" not in after


def test_the_readme_has_the_windows_the_cut_list_and_the_notes():
    text = readme()
    assert "## Overall demo windows" in text
    assert "| walkthrough.lineage_chase | pipe_d_lineage | [494, 993] | 500 | pipe (U26: ...)" in text
    assert "d_root: goal_reached t 19.52 s (/ev/telemetry.csv)" in text
    assert text.index("## Overall demo windows") < text.index("## Cut list") < text.index("## Notes")
    assert (
        "- memory clip (U24): s31-m2-1 memory_on round 3 did not reproduce its stored verdict in 3 of 3"
        f" replays; evidence raw/memory/diag-summary.json sha256 {'3' * 64}"
    ) in text
    assert "- Internal only, not public before ISARC 3/14." in text
    assert "R-V43" in text
    # nothing about memory in final/ but the cut list line
    assert [line for line in text.splitlines() if "memory" in line.lower()] == [
        line for line in text.splitlines() if line.startswith("- memory clip (U24)")
    ]


def summary(tmp_path, matches):
    replays = {
        f"r{i}": {"task_id": "s31-m2-1", "arm": arm, "round": rnd, "match": m}
        for i, (arm, rnd, m) in enumerate(matches)
    }
    path = tmp_path / "diag-summary.json"
    path.write_text(json.dumps({"replays": replays}), encoding="utf-8")
    return path


def test_the_cut_line_is_counted_from_the_pinned_diagnosis_summary(tmp_path, monkeypatch):
    path = summary(tmp_path, [("memory_off", 2, True)] * 2 + [("memory_on", 3, False)] * 3)
    with pytest.raises(fd.DeliveryRefused, match="pinned"):
        fd.memory_cut(path)
    monkeypatch.setattr(fd, "MEMORY_SUMMARY_SHA256", cc.file_sha256(path))
    cut = fd.memory_cut(path)
    assert cut["failing"] == [{"task_id": "s31-m2-1", "arm": "memory_on", "round": 3, "not_reproduced": 3, "replays": 3}]
    assert cut["path"] == "raw/memory/diag-summary.json"
    good = summary(tmp_path, [("memory_on", 3, True)])
    monkeypatch.setattr(fd, "MEMORY_SUMMARY_SHA256", cc.file_sha256(good))
    with pytest.raises(fd.DeliveryRefused, match="nothing explains the cut"):
        fd.memory_cut(good)


# --- copies -------------------------------------------------------------------------------------


def test_a_copy_is_made_only_from_the_pinned_bytes_and_checked_after(video_root, tmp_path):
    source = tmp_path / "x.mp4"
    source.write_bytes(b"clip bytes")
    record = fd.copy_verified(source, video_root / "final" / "clips" / "x.mp4", sha_of(b"clip bytes"))
    assert record["copy"]["sha256"] == record["source"]["sha256"] == sha_of(b"clip bytes")
    assert (video_root / "final" / "clips" / "x.mp4").read_bytes() == b"clip bytes"
    with pytest.raises(fd.DeliveryRefused, match="pinned"):
        fd.copy_verified(source, video_root / "final" / "clips" / "y.mp4", "0" * 64)
    assert not (video_root / "final" / "clips" / "y.mp4").exists()
    with pytest.raises(ValueError, match="outside"):
        fd.copy_verified(source, tmp_path / "elsewhere.mp4", sha_of(b"clip bytes"))


def test_the_destination_is_checked_after_the_move_and_removed_on_a_mismatch(video_root, tmp_path, monkeypatch):
    source = tmp_path / "x.mp4"
    source.write_bytes(b"clip bytes")
    dest = video_root / "final" / "x.mp4"
    real = cc.file_sha256
    seen = []
    monkeypatch.setattr(cc, "file_sha256", lambda p: seen.append(Path(p)) or ("0" * 64 if Path(p) == dest else real(p)))
    with pytest.raises(fd.DeliveryRefused, match="the copy has"):
        fd.copy_verified(source, dest, sha_of(b"clip bytes"))
    assert dest in seen and not any(p.name.endswith(".tmp") for p in seen)  # the moved file is what is checked
    assert not list((video_root / "final").iterdir())  # neither the copy nor a .tmp is left


def test_a_failed_copy_leaves_no_tmp(video_root, tmp_path, monkeypatch):
    source = tmp_path / "x.mp4"
    source.write_bytes(b"clip bytes")

    def disk_full(src, dst):
        Path(dst).write_bytes(b"cl")
        raise OSError("No space left on device")

    monkeypatch.setattr(fd.shutil, "copyfile", disk_full)
    with pytest.raises(OSError, match="No space"):
        fd.copy_verified(source, video_root / "final" / "x.mp4", sha_of(b"clip bytes"))
    assert not list((video_root / "final").iterdir())


def test_a_copy_onto_its_own_source_is_refused(video_root):
    source = video_root / "clips" / "x.mp4"
    source.parent.mkdir()
    source.write_bytes(b"clip bytes")
    with pytest.raises(fd.DeliveryRefused, match="the source itself"):
        fd.copy_verified(source, video_root / "clips" / "." / "x.mp4", sha_of(b"clip bytes"))
    assert source.read_bytes() == b"clip bytes"


def delivered_clips(root: Path, monkeypatch):
    """Fake delivered clips (every DELIVERED_CLIPS id) under ``root``: mp4, provenance, contact
    sheet; their provenance and contact-sheet pins patched in; returns the mp4 pins."""
    root.mkdir(parents=True, exist_ok=True)
    pins, json_pins, sheet_pins = {}, {}, {}
    for clip_id in fd.DELIVERED_CLIPS:
        data = f"mp4 of {clip_id}".encode()
        (root / f"{clip_id}.mp4").write_bytes(data)
        (root / clip_id).mkdir(exist_ok=True)
        sheet = root / clip_id / "contact-sheet.png"
        sheet.write_bytes(f"sheet of {clip_id}".encode())
        doc = {"clip_id": clip_id, "generated_at": "t",
               "output": {"sha256": sha_of(data), "frames": 10, "duration_s": 0.4, "contact_sheet": str(sheet)}}  # fmt: skip
        (root / f"{clip_id}.json").write_text(json.dumps(doc), encoding="utf-8")
        pins[clip_id] = sha_of(data)
        json_pins[clip_id] = cc.file_sha256(root / f"{clip_id}.json")
        sheet_pins[clip_id] = cc.file_sha256(sheet)
    monkeypatch.setattr(fd, "PROVENANCE_SHA256", json_pins)
    monkeypatch.setattr(fd, "CONTACT_SHEET_SHA256", sheet_pins)
    return pins


@pytest.fixture
def fake_delivery(video_root, tmp_path, monkeypatch):
    pins = delivered_clips(tmp_path / "clips", monkeypatch)
    memory = summary(tmp_path, [("memory_on", 3, False)] * 3)
    monkeypatch.setattr(fd, "MEMORY_SUMMARY_SHA256", cc.file_sha256(memory))
    demo = demo_doc()
    demo["sources"] = {
        k: {"mp4": {"sha256": v}, "provenance_json": {"sha256": fd.PROVENANCE_SHA256[k]}} for k, v in pins.items()
    }
    return {"pins": pins, "clips": tmp_path / "clips", "memory": memory, "demo": demo, "out": video_root / "final"}


def test_the_real_pins_are_the_delivered_clips_pins():
    from video import make_overall_demo as demo_mod

    for pins in (demo_mod.SOURCE_SHA256, fd.PROVENANCE_SHA256, fd.CONTACT_SHEET_SHA256):
        assert sorted(pins) == sorted(fd.DELIVERED_CLIPS) and all(len(v) == 64 for v in pins.values())


def test_a_clip_whose_files_are_not_the_pinned_ones_is_refused(fake_delivery, monkeypatch):
    f = fake_delivery
    (f["clips"] / "pipe_a_vs_d.mp4").write_bytes(b"re-encoded")
    with pytest.raises(fd.DeliveryRefused, match="pipe_a_vs_d.mp4: sha256 .* pinned"):
        fd.clip_sources("pipe_a_vs_d", f["clips"], f["pins"])
    with pytest.raises(fd.DeliveryRefused, match="output sha256"):
        fd.clip_sources("adversarial", f["clips"], {**f["pins"], "adversarial": "0" * 64})
    monkeypatch.setitem(fd.PROVENANCE_SHA256, "site_tasks", "0" * 64)
    with pytest.raises(fd.DeliveryRefused, match="site_tasks.json: sha256 .* pinned"):
        fd.clip_sources("site_tasks", f["clips"], f["pins"])
    monkeypatch.setitem(fd.CONTACT_SHEET_SHA256, "physics_fix", "0" * 64)
    with pytest.raises(fd.DeliveryRefused, match="contact-sheet.png: sha256 .* pinned"):
        fd.clip_sources("physics_fix", f["clips"], f["pins"])


@pytest.mark.parametrize("missing", ["mp4", "provenance", "contact sheet"])
def test_a_missing_pin_refuses_never_skips(fake_delivery, monkeypatch, missing):
    f = fake_delivery
    pins = dict(f["pins"])
    if missing == "mp4":
        del pins["physics_montage"]
    elif missing == "provenance":
        monkeypatch.delitem(fd.PROVENANCE_SHA256, "physics_montage")
    else:
        monkeypatch.setitem(fd.CONTACT_SHEET_SHA256, "physics_montage", None)
    with pytest.raises(fd.DeliveryRefused, match=f"physics_montage: no {missing} sha256 pin"):
        fd.check_sources(f["clips"], pins, f["memory"])
    with pytest.raises(fd.DeliveryRefused, match="no .* sha256 pin"):
        fd.deliver(f["out"], f["clips"], pins, f["demo"], f["memory"])
    assert not f["out"].exists()


def test_a_demo_without_its_built_from_record_refuses_the_delivery(fake_delivery):
    f = fake_delivery
    del f["demo"]["sources"]["site_tasks"]["provenance_json"]
    with pytest.raises(fd.DeliveryRefused, match="site_tasks: the demo records it was built from provenance sha256 None"):
        fd.deliver(f["out"], f["clips"], f["pins"], f["demo"], f["memory"])
    assert not f["out"].exists()


def test_a_wrong_or_missing_memory_summary_refuses_before_any_copy(fake_delivery, tmp_path):
    f = fake_delivery
    with pytest.raises(fd.DeliveryRefused, match="cannot read the memory summary"):
        fd.deliver(f["out"], f["clips"], f["pins"], f["demo"], tmp_path / "missing.json")
    f["memory"].write_text("{}", encoding="utf-8")
    with pytest.raises(fd.DeliveryRefused, match="pinned"):
        fd.check_sources(f["clips"], f["pins"], f["memory"])
    assert not f["out"].exists()


def test_deliver_copies_every_clip_but_memory_and_writes_the_readme(fake_delivery):
    f = fake_delivery
    assert "memory" not in fd.DELIVERED_CLIPS and len(fd.DELIVERED_CLIPS) == 7
    out, pins = f["out"], f["pins"]
    result = fd.deliver(out, f["clips"], pins, f["demo"], f["memory"])
    for clip_id, pin in pins.items():
        assert cc.file_sha256(out / "clips" / f"{clip_id}.mp4") == pin
        assert (out / "clips" / f"{clip_id}.json").read_bytes() == (f["clips"] / f"{clip_id}.json").read_bytes()
        assert cc.file_sha256(out / "clips" / f"{clip_id}-contact-sheet.png") == fd.CONTACT_SHEET_SHA256[clip_id]
        assert result["copies"][clip_id]["mp4"]["copy"]["sha256"] == pin
    text = (out / "README.md").read_text(encoding="utf-8")
    assert result["readme"]["sha256"] == cc.file_sha256(out / "README.md")
    assert all(f"`{pin}`" in text for pin in pins.values())
    assert sorted(p.name for p in (out / "clips").iterdir() if "memory" in p.name) == []
    with pytest.raises(fd.DeliveryRefused, match="memory clip"):
        fd.deliver(out, f["clips"], {**pins, "memory": "0" * 64}, f["demo"], f["memory"])


def test_a_rerun_on_an_existing_final_overwrites_cleanly(fake_delivery):
    f = fake_delivery
    first = fd.deliver(f["out"], f["clips"], f["pins"], f["demo"], f["memory"])
    (f["out"] / "README.md").write_text("stale", encoding="utf-8")
    (f["out"] / "clips" / "adversarial.json").write_text("stale", encoding="utf-8")
    f["demo"]["generated_at"] = "later"
    second = fd.deliver(f["out"], f["clips"], f["pins"], f["demo"], f["memory"])
    for clip_id in fd.DELIVERED_CLIPS:
        for key in ("mp4", "json", "contact_sheet"):
            assert second["copies"][clip_id][key]["copy"]["sha256"] == first["copies"][clip_id][key]["copy"]["sha256"]
    assert (f["out"] / "README.md").read_text(encoding="utf-8").count("generated: later") == 1
    files = sorted(p.relative_to(f["out"]).as_posix() for p in f["out"].rglob("*") if p.is_file())
    assert not [p for p in files if p.endswith(".tmp")]
    assert len(files) == 1 + 3 * len(fd.DELIVERED_CLIPS)


# --- the real delivered clips (read only; skipped where they are not) ---------------------------


REAL = Path("/mnt/cold/scenelab-isarc27/video")


@pytest.mark.skipif(not (REAL / "final" / "review" / "overall_demo-review1.json").exists(), reason="no delivered clips here")
def test_the_real_readme_reads_every_delivered_clip():
    from video import make_overall_demo as demo_mod

    docs = {c: json.loads((REAL / "clips" / f"{c}.json").read_text(encoding="utf-8")) for c in fd.DELIVERED_CLIPS}
    demo = json.loads((REAL / "final" / "review" / "overall_demo-review1.json").read_text(encoding="utf-8"))
    text = fd.readme_text(demo, docs, fd.memory_cut(REAL / "raw" / "memory" / "diag-summary.json"))
    for clip_id, pin in demo_mod.SOURCE_SHA256.items():
        assert f"- sha256: `{pin}`" in text, clip_id
    assert "did not reproduce its stored verdict in 3 of 3 replays" in text
    assert "s31-m2-1 memory_on round 3" in text
    # every recorded episode with a comparison is listed; the delivered ones all match
    assert text.count("true (h_matches)") == 4 and text.count("true (match)") == 6
    assert "false (" not in text


# --- the V11a-2 montage provenance (segments with an R42 recording) ------------------------------


def v11_montage_doc():
    """A physics_montage provenance as make_physics_montage writes it from V11a-2 on."""
    redress = {"version": "v1", "base": {"name": "stage31-rc3", "commit": "aacb7a96"},
               "patches": [{"n": 1, "file": "patches/rc3/0001-display.patch", "sha256": "p" * 64, "result_tree": "t" * 40}]}  # fmt: skip
    segment = {
        "capability": 4, "title": "Humanoid shelf-to-table placement", "run_id": "s31-4daea7a580b2b69bb719",
        "candidate_id": "cand-c4", "cell": {"matrix": "official", "task_kind": "C", "seed": 11},
        "execution_index": 3, "execution_seed": 2028604391,
        "event": {"source_file": {"path": "/raw/v11b/c4/launch-2/evidence/telemetry/actors.csv"}},
        "recording": {
            "launch_dir": "/raw/v11b/c4/launch-2", "accepted_launch": 2,
            "launches": [{"launch": 1, "exit": 3, "match": False}, {"launch": 2, "exit": 0, "match": True}],
            "replay_json": {"path": "/raw/v11b/c4/launch-2/replay.json"},
            "replay_tool": {"commit": "bcab30d"}, "replay_worktree": {"commit": "head1234"}, "redress": redress,
        },
        "verdict": {"replay_match": True, "stored_passed": True, "stored_outcome_code": "PLACED",
                    "replayed_passed": True, "replayed_outcome_code": "PLACED"},
    }  # fmt: skip
    return {**montage_doc(), "segments": [segment]}


def test_the_readme_describes_a_v11_montage_segment():
    text = readme({"physics_montage": with_output(v11_montage_doc(), "m" * 64, 1650, 66.0)})
    assert ("| c4 Humanoid shelf-to-table placement | `s31-4daea7a580b2b69bb719` | `cand-c4` | 11 / 2028604391 |"
            " `/raw/v11b/c4/launch-2` | `/raw/v11b/c4/launch-2/evidence/telemetry/actors.csv` |"
            " `/raw/v11b/c4/launch-2/replay.json` | `bcab30d` / `head1234` |") in text  # fmt: skip
    assert "| c4 Humanoid shelf-to-table placement | stored_passed true, stored_outcome_code \"PLACED\" |" in text
    assert "Recordings (R42 launches, redress):" in text
    row = next(line for line in text.splitlines() if line.startswith("| c4 | "))
    assert "1: exit 3 match false, 2: exit 0 match true" in row and "| 2 |" in row
    assert "v1 base stage31-rc3 aacb7a96; patches patches/rc3/0001-display.patch " + "p" * 64 in row
    assert "`bcab30d`" in row and "`head1234`" in row and "actors.csv" in row


def test_the_readme_from_a_rendered_v11_montage_has_every_segments_replay(tmp_path, video_root, make_repo, monkeypatch):
    pytest.importorskip("PIL")
    pytest.importorskip("imageio_ffmpeg")
    import tests.video.test_make_physics_montage as tm
    from video import make_physics_montage as mm

    monkeypatch.setattr(mm, "PHYSICS_FIX_HALF_FRAMES", 10)
    world = tm.build_world(tmp_path, video_root, make_repo)
    plan = mm.build_plan(world, window_frames=tm.WINDOW, lead_frames=tm.LEAD)
    doc = {"clip_id": "physics_montage", "segments": [seg.provenance for seg in plan]}
    for _label, episode, _verdict in fd.episodes(doc):
        source = fd.episode_source(doc, episode)
        assert all(source[k] for k in ("run", "recording", "evidence", "replay_json", "replay_tool", "replay_worktree")), source
    assert len(fd.launches_lines(doc)) == 5 + 9  # blank, title, blank, header, rule, nine rows
