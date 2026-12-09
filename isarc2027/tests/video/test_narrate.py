"""V12b-1: the narration data, its synthesis provenance, the U38 timeline and the subtitles."""

import json
import math
import re
import struct
import warnings
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest

from video import narrate as n
from video import preflight, tts_worker

DATA = n.load_data()
NOTES = Path(DATA["provenance"]["notes"]["path"])


# The approved narration column (every video, id and text, in order), as checked against the notes
# file in V12b-1: a repo-side guard that holds where the notes file (outside the repo) is absent.
NARRATION_COLUMN_SHA256 = "4aad0dd128f8401d3f96d2340b308c52a71c53305680729f58ba6bcdf0f3af75"


def column_sha256(rows):
    return n.sha256_bytes(json.dumps(rows, ensure_ascii=False).encode("utf-8"))


def needs_notes():
    if not NOTES.exists():
        message = f"the notes file {NOTES} is not on this machine: the data-vs-notes drift check did NOT run"
        warnings.warn(message, stacklevel=2)
        pytest.skip(message)


# --- the data against the notes ----------------------------------------------------------------


def test_spoken_texts_equal_the_notes_narration_column():
    needs_notes()
    assert n.check_against_notes(DATA, NOTES.read_text(encoding="utf-8")) == []
    parsed = n.parse_notes(NOTES.read_text(encoding="utf-8"))
    for video in n.VIDEOS:
        assert [s["text"] for s in n.segments(DATA, video)] == [r["text"] for r in parsed[video]]
    assert column_sha256([[v, r["id"], r["text"]] for v in n.VIDEOS for r in parsed[v]]) == NARRATION_COLUMN_SHA256


def test_data_texts_are_the_approved_column_without_the_notes():
    rows = [[v, s["id"], s["text"]] for v in n.VIDEOS for s in n.segments(DATA, v)]
    assert column_sha256(rows) == NARRATION_COLUMN_SHA256


def test_a_drifted_text_or_note_is_reported():
    needs_notes()
    notes = NOTES.read_text(encoding="utf-8")
    changed = json.loads(json.dumps(DATA))
    seg = changed["videos"]["overall_demo"]["segments"][3]
    seg["text"] = seg["text"].replace("12 candidates", "13 candidates")
    assert any("N4" in p for p in n.check_against_notes(changed, notes))
    edited = notes.replace("Jackal grasp and placement: passed, placed.", "Jackal grasp and placement: failed, placed.", 1)
    assert edited != notes
    assert any("N8" in p for p in n.check_against_notes(DATA, edited))


def test_notes_file_is_the_recorded_one():
    needs_notes()
    assert n.sha256_file(NOTES) == DATA["provenance"]["notes"]["sha256"]


def test_every_video_and_segment_is_there():
    ids = {v: [s["id"] for s in n.segments(DATA, v)] for v in n.VIDEOS}
    assert ids["overall_demo"] == [f"N{i}" for i in range(1, 24)]
    assert ids["system_walkthrough"] == ["SW-N1", "SW-N2", "SW-N3"]
    assert ids["pipe_a_vs_d"] == ["PA-N1"]
    assert ids["pipe_d_lineage"] == ["PL-N1", "PL-N2"]
    assert ids["physics_montage"] == [f"PM-N{i}" for i in range(10)]
    assert ids["site_tasks"] == ["ST-N0", "ST-N1", "ST-N2", "ST-N3"]
    assert ids["physics_fix"] == ["PF-N1"]
    assert ids["adversarial"] == ["AD-N1", "AD-N2"]
    assert [s["id"] for s in n.segments(DATA, "overall_demo") if not s["text"]] == ["N23"]


def test_r41_edits_are_in_and_notes_are_not_spoken():
    by = {s["id"]: s["text"] for v in n.VIDEOS for s in n.segments(DATA, v)}
    assert by["N6"] == "Stage 3.1 physics capabilities from the formal run, replayed in Unity in real time."
    assert by["N9"] == "Humanoid run, hurdle and landing: this attempt fell, and the run failed, budget exhausted."
    assert by["PM-N0"] == by["N6"] and by["PM-N3"] == by["N9"] and by["SW-N1"] == by["N3"] == by["PA-N1"]
    assert "the visual critic" in by["PL-N1"] and "Vision-1" not in by["PL-N1"]
    for text in by.values():
        assert "⚑" not in text and "R41" not in text and "<br>" not in text and "PM:" not in text


def test_no_spoken_text_says_identical():
    for video in n.VIDEOS:
        for seg in n.segments(DATA, video):
            for field in ("text", "spoken"):
                assert "identical" not in seg[field].lower(), (video, seg["id"])
    bad = json.loads(json.dumps(DATA))
    bad["videos"]["pipe_a_vs_d"]["segments"][0]["text"] += " The replays are byte-identical."
    bad["videos"]["pipe_a_vs_d"]["segments"][0]["spoken"] = n.spoken_form(bad["videos"]["pipe_a_vs_d"]["segments"][0]["text"], bad["pronunciation"])
    assert any("byte-identical" in p for p in n.check_data(bad))


def test_spoken_is_the_display_text_with_only_the_listed_respellings():
    rules = DATA["pronunciation"]
    assert [r["id"] for r in rules] == ["letter-A"]
    for video in n.VIDEOS:
        for seg in n.segments(DATA, video):
            assert seg["spoken"] == n.spoken_form(seg["text"], rules)
            # undoing the respelling gives the approved text back: nothing else differs
            assert seg["spoken"].replace("Eigh", "A") == seg["text"]


def test_letter_a_rule_maps_the_condition_letter_only():
    rules = DATA["pronunciation"]
    assert n.spoken_form("Gate V: D passes; A is recorded as abstain.", rules) == "Gate V: D passes; Eigh is recorded as abstain."
    assert n.spoken_form("Retrying A at equal spend", rules) == "Retrying Eigh at equal spend"
    assert n.spoken_form("of single-agent A runs", rules) == "of single-agent Eigh runs"
    assert n.spoken_form("A run is accepted. A run is accepted only if", rules) == "A run is accepted. A run is accepted only if"
    assert n.spoken_form("Prompt: At the laydown area", rules) == "Prompt: At the laydown area"


def test_picture_parts_titles_and_groups():
    assert n.check_data(DATA) == []
    for video in n.VIDEOS:
        for seg in n.segments(DATA, video):
            parts = seg["picture"]["parts"]
            if any(p["kind"] != "title" for p in parts):
                assert all(p["s"] == n.TITLE_S for p in parts if p["kind"] == "title"), seg["id"]
    groups = {(v, s["id"]): s.get("group") for v in n.VIDEOS for s in n.segments(DATA, v) if s.get("group")}
    assert groups == {("overall_demo", "N7"): "c1c2", ("overall_demo", "N8"): "c1c2",
                      ("physics_montage", "PM-N0"): "opening", ("physics_montage", "PM-N1"): "opening",
                      ("physics_montage", "PM-N2"): "opening"}  # fmt: skip


# --- the notes parser ---------------------------------------------------------------------------

NOTES_SAMPLE = """# title

## 1. Overall demo

| # | picture | narration v2 | words (v1) |
|---|---|---|---|
| N1 | pic one | First line. | 2 (2) |
| N2 | pic `a \\| b` | Second line, fell, and failed, budget exhausted. (R41: caption keeps failed | BUDGET_EXHAUSTED; FELL is its own.) | 7 |
| N3 | pic | Third.<br>⚑ a flag that is not spoken. PM: check. | 1 (1) |
| N4 | end | – | 0 (0) |

| # | words | speech s |
|---|---|---|
| N1 | 99 | 1.0 |

### 2.1 system_walkthrough (single)

| # | picture | narration v2 | words (v1) |
|---|---|---|---|
| SW-N1 | t | = N3 (same text) | 1 (1) |
| SW-N2 | t | = N2 (R41) | 7 |
"""


def test_parse_notes_cleans_and_resolves():
    rows = n.parse_notes(NOTES_SAMPLE)
    demo = rows["overall_demo"]
    assert [r["id"] for r in demo] == ["N1", "N2", "N3", "N4"]  # the estimate table's N1 is not a narration row
    assert [r["text"] for r in demo] == ["First line.", "Second line, fell, and failed, budget exhausted.", "Third.", ""]
    assert demo[1]["picture"] == "pic `a \\| b`" and demo[1]["words"] == "7"
    assert [r["text"] for r in rows["system_walkthrough"]] == ["Third.", "Second line, fell, and failed, budget exhausted."]


# --- the model files ----------------------------------------------------------------------------


def _fake_models(tmp_path):
    root = tmp_path / "tts"
    (root / "models-v1.1").mkdir(parents=True)
    (root / n.MODEL_FILE).write_bytes(b"model")
    (root / n.VOICES_FILE).write_bytes(b"voices")
    sha = root / "models-v1.1.sha256"
    sha.write_text(
        f"{n.sha256_bytes(b'model')}  {n.MODEL_FILE}\n{n.sha256_bytes(b'voices')}  {n.VOICES_FILE}\n", encoding="utf-8"
    )
    return root, sha


def test_verify_models_accepts_the_listed_files(tmp_path):
    root, sha = _fake_models(tmp_path)
    got = n.verify_models(sha, root)
    assert got[n.MODEL_FILE]["sha256"] == n.sha256_bytes(b"model")


def test_verify_models_refuses_a_mismatch(tmp_path):
    root, sha = _fake_models(tmp_path)
    (root / n.VOICES_FILE).write_bytes(b"other voices")
    with pytest.raises(n.ModelMismatch, match="voices-v1.0.bin"):
        n.verify_models(sha, root)
    sha.write_text(f"{n.sha256_bytes(b'model')}  {n.MODEL_FILE}\n", encoding="utf-8")
    with pytest.raises(n.ModelMismatch, match="lists no sha256"):
        n.verify_models(sha, root)


def test_synthesis_refuses_a_mismatch_before_any_run(tmp_path, video_root):
    root, sha = _fake_models(tmp_path)
    (root / n.MODEL_FILE).write_bytes(b"tampered")
    calls = []
    with pytest.raises(n.ModelMismatch):
        n.synthesize(DATA, video_root / "raw" / "narration" / "v2", runner=lambda *a, **k: calls.append(a),
                     sha_file=sha, tts_root=root, videos=["pipe_a_vs_d"])  # fmt: skip
    assert calls == []


def test_worker_refuses_a_mismatch(tmp_path):
    root, sha = _fake_models(tmp_path)
    expected = n.read_sha_file(sha)
    job = {"model": {"path": str(root / n.MODEL_FILE), "sha256": expected[n.MODEL_FILE]},
           "voices": {"path": str(root / n.VOICES_FILE), "sha256": "0" * 64}}  # fmt: skip
    problems = tts_worker.check_files(job)
    assert len(problems) == 1 and "voices" in problems[0]
    job["voices"]["sha256"] = expected[n.VOICES_FILE]
    assert tts_worker.check_files(job) == []
    job_path = tmp_path / "job.json"
    job_path.write_text(json.dumps({**job, "voices": {**job["voices"], "sha256": "f" * 64}}), encoding="utf-8")
    assert tts_worker.main([str(job_path), str(tmp_path / "result.json")]) == tts_worker.EXIT_SHA_MISMATCH
    assert "refused" in json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))


# --- synthesis with a mocked child -------------------------------------------------------------


def _write_wav(path, seconds, rate=24000, level=0):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes([level & 0xFF, 0]) * int(seconds * rate))


def fake_runner(seconds_per_word=0.4, seen=None):
    def run(cmd, *, env, cwd, check, capture_output, text):
        if seen is not None:
            seen.append({"cmd": cmd, "env": env})
        job = json.loads(Path(cmd[3]).read_text(encoding="utf-8"))
        items = []
        if job["mode"] == "phonemes":
            items = [{"id": it["id"], "phonemes": "fake"} for it in job["items"]]
        for k, item in enumerate(job["items"] if job["mode"] == "synth" else []):
            secs = round(n.word_count(item["text"]) * seconds_per_word, 3)
            _write_wav(Path(item["wav"]), secs, level=k)
            items.append({"id": item["id"], "phonemes": "fake", "wav": item["wav"], "samples": int(secs * 24000), "sample_rate": 24000})
        Path(cmd[4]).write_text(json.dumps({
            "engine": {"kokoro-onnx": "0.6.1", "onnxruntime": "1.31.1"}, "python": "3.12.0",
            "providers": ["CPUExecutionProvider"], "threads": job["threads"], "items": items,
        }), encoding="utf-8")  # fmt: skip
        return SimpleNamespace(returncode=0, stderr="", stdout="")

    return run


def test_synth_provenance(tmp_path, video_root, planted_secrets):
    root, sha = _fake_models(tmp_path)
    out = video_root / "raw" / "narration" / "v2"
    seen = []
    docs = n.synthesize(DATA, out, runner=fake_runner(seen=seen), sha_file=sha, tts_root=root,
                        videos=["pipe_a_vs_d", "overall_demo"], threads=2)  # fmt: skip
    assert len(seen) == 1
    cmd, env = seen[0]["cmd"], seen[0]["env"]
    assert cmd[1] == "-I" and cmd[2] == str(n.WORKER)
    assert not set(planted_secrets) & set(env) and not any(v in env.values() for v in planted_secrets.values())
    doc = json.loads((out / "overall_demo" / "narration.json").read_text(encoding="utf-8"))
    assert doc == docs["overall_demo"]
    assert (doc["voice"], doc["lang"], doc["speed"]) == ("bm_george", "en-gb", 1.1)
    assert doc["engine"]["versions"]["kokoro-onnx"] == "0.6.1"
    assert doc["model"]["sha256"] == n.sha256_bytes(b"model") and doc["voices"]["sha256"] == n.sha256_bytes(b"voices")
    assert doc["models_sha_file"]["sha256"] == n.sha256_file(sha)
    assert [r["id"] for r in doc["segments"]] == [f"N{i}" for i in range(1, 23)]  # N23 has no narration
    for row in doc["segments"]:
        wav = Path(row["wav"])
        assert wav == out / "overall_demo" / f"{row['id']}.wav"
        assert row["wav_sha256"] == n.sha256_file(wav)
        assert row["text_sha256"] == n.sha256_bytes(row["text"].encode("utf-8"))
        assert row["spoken_sha256"] == n.sha256_bytes(row["spoken"].encode("utf-8"))
        with wave.open(str(wav)) as w:
            assert row["duration_s"] == round(w.getnframes() / w.getframerate(), 6)
    assert doc["data"]["sha256"] == n.sha256_file(n.DATA_PATH)
    job = json.loads((out / "_work" / "job.json").read_text(encoding="utf-8"))
    assert {it["text"] for it in job["items"]} >= {s["spoken"] for s in n.narrated(DATA, "pipe_a_vs_d")}
    with pytest.raises(FileExistsError):
        n.synthesize(DATA, out, runner=fake_runner(), sha_file=sha, tts_root=root, videos=["pipe_a_vs_d"])


def test_synth_refuses_outside_video_root(tmp_path, video_root):
    root, sha = _fake_models(tmp_path)
    with pytest.raises(ValueError):
        n.synthesize(DATA, tmp_path / "elsewhere", runner=fake_runner(), sha_file=sha, tts_root=root, videos=["pipe_a_vs_d"])


def test_compare_runs(tmp_path):
    for name, level in (("a1", 0), ("b1", 2), ("a2", 0), ("b2", 7)):
        _write_wav(tmp_path / f"{name}.wav", 0.01, level=level)

    def run(suffix):
        return {"segments": [
            {"id": i, "wav": str(tmp_path / f"{i}{suffix}.wav"), "wav_sha256": n.sha256_file(tmp_path / f"{i}{suffix}.wav"), "duration_s": 0.01}
            for i in ("a", "b")]}  # fmt: skip

    first, second = run("1"), run("2")
    same = n.compare_runs(first, first, Path("/x"))
    assert same["same_wav_sha256"] and same["segments_differing"] == [] and same["same_durations"]
    diff = n.compare_runs(first, second, Path("/x"))
    assert not diff["same_wav_sha256"] and diff["segments_differing"] == ["b"] and diff["same_durations"]
    assert diff["max_abs_sample_difference_16bit"] == {"b": 5}


# --- the U38 timeline --------------------------------------------------------------------------


def _video(*segs):
    return {"videos": {"v": {"segments": list(segs)}}}


def _seg(sid, parts, text="words here", group=None):
    s = {"id": sid, "text": text, "picture": {"parts": parts}}
    if group:
        s["group"] = group
    return s


def _part(kind, s, **kw):
    if kind == "clip" and "clip" not in kw:  # a synthetic clip: no recording, so said explicitly
        kw.setdefault("moment", "none: synthetic test clip")
    return {"kind": kind, "s": s, **kw}


def test_segment_is_max_of_audio_plus_pad_and_picture():
    data = _video(_seg("a", [_part("clip", 30.0)]), _seg("b", [_part("clip", 5.0)]))
    doc = n.layout_video(data, "v", {"a": 20.0, "b": 9.0})
    a, b = doc["segments"]
    assert a["duration_s"] == 30.0 and a["unit_bound_by"] == "picture" and a["audio_start_s"] == 0.0
    assert b["duration_s"] == 9.5 and b["unit_bound_by"] == "narration"
    assert b["start_s"] == 30.0 and b["audio_start_s"] == 30.0 and b["audio_end_s"] == 39.0
    assert doc["total_s"] == 39.5


def test_title_keeps_2_5_s_and_the_clip_takes_the_extra():
    data = _video(_seg("a", [_part("title", n.TITLE_S, text="T"), _part("clip", 10.0)]))
    (row,) = n.layout_video(data, "v", {"a": 20.0})["segments"]
    title, clip = row["parts"]
    assert title["shown_s"] == n.TITLE_S and title["start_s"] == 0.0
    assert clip["start_s"] == n.TITLE_S and clip["shown_s"] == pytest.approx(20.5 - n.TITLE_S)
    assert row["duration_s"] == pytest.approx(20.5) and row["audio_start_s"] == 0.0


def test_a_title_card_alone_is_held_for_its_narration():
    data = _video(_seg("a", [_part("title", n.TITLE_S, text="RQ1")]), _seg("b", [_part("title", n.TITLE_S, text="RQ2")], text="x"))
    a, b = n.layout_video(data, "v", {"a": 4.0, "b": 1.0})["segments"]
    assert a["duration_s"] == 4.5 and b["duration_s"] == n.TITLE_S


def test_segment_without_narration_is_its_picture():
    data = _video(_seg("end", [_part("end_card", 4.0)], text=""))
    doc = n.layout_video(data, "v", {})
    assert doc["segments"][0]["duration_s"] == 4.0 and doc["segments"][0]["audio_s"] is None


def test_group_runs_narrations_in_order_and_splits_the_extra():
    # demo c1 + c2: windows 8 + 8; narrations 13 s and 3 s run one after the other
    data = _video(_seg("c1", [_part("montage", 8.0, which="demo", capability=1)], group="g"),
                  _seg("c2", [_part("montage", 8.0, which="demo", capability=2)], group="g"))  # fmt: skip
    c1, c2 = n.layout_video(data, "v", {"c1": 13.0, "c2": 3.0})["segments"]
    total = 13.0 + 0.5 + 3.0 + 0.5
    assert c1["audio_start_s"] == 0.0 and c2["audio_start_s"] == 13.5
    assert c1["duration_s"] == pytest.approx(total / 2) and c2["duration_s"] == pytest.approx(total / 2)
    assert c2["end_s"] == pytest.approx(total)


def test_group_narration_never_starts_before_its_picture():
    data = _video(_seg("t", [_part("title", 4.0)], group="g"),
                  _seg("c1", [_part("montage", 9.0, which="single", capability=1)], group="g"),
                  _seg("c2", [_part("montage", 9.0, which="single", capability=2)], group="g"))  # fmt: skip
    t, c1, c2 = n.layout_video(data, "v", {"t": 1.0, "c1": 2.0, "c2": 2.0})["segments"]
    assert t["audio_start_s"] == 0.0 and c1["audio_start_s"] == 4.0 and c2["audio_start_s"] == 13.0
    assert c2["end_s"] == 22.0 and t["parts"][0]["shown_s"] == 4.0


def test_montage_parts_use_the_planned_windows():
    data = _video(_seg("c3", [_part("montage", 5.0, which="demo", capability=3)]))
    montage = {"demo": {3: {"s": 4.0}}, "single": {}}
    (row,) = n.layout_video(data, "v", {"c3": 1.0}, montage=montage)["segments"]
    assert row["picture_window_s"] == 4.0 and "plan_window" in row["parts"][0]["window_basis"]


def test_min_policy_uses_min_seconds():
    data = _video(_seg("a", [_part("clip", 25.0, min_s=20.0)]))
    assert n.layout_video(data, "v", {"a": 10.0}, policy="v12")["total_s"] == 25.0
    assert n.layout_video(data, "v", {"a": 10.0}, policy="min")["total_s"] == 20.0


def test_missing_audio_is_refused():
    with pytest.raises(n.DataError):
        n.layout_video(_video(_seg("a", [_part("clip", 1.0)])), "v", {})


def test_cap_check_flags_an_overshoot():
    assert n.cap_check(299.99)["within"]
    over = n.cap_check(301.25)
    assert not over["within"] and over["over_by_s"] == 1.25
    data = {"videos": {"overall_demo": {"segments": [_seg("N1", [_part("clip", 10.0)])]}}}
    doc = n.layout_video(data, "overall_demo", {"N1": 310.0})
    assert doc["cap"] == {"cap_s": 300.0, "total_s": 310.5, "within": False, "over_by_s": 10.5}
    assert doc["segments"][0]["duration_s"] == 310.5  # nothing was cut


def test_real_data_lays_out_with_estimated_audio():
    for video in n.VIDEOS:
        audio = {s["id"]: n.word_count(s["text"]) * 60 / 140 for s in n.narrated(DATA, video)}
        doc = n.layout_video(DATA, video, audio)
        assert doc["total_s"] == pytest.approx(sum(r["duration_s"] for r in doc["segments"]))
        for row in doc["segments"]:
            if row["audio_s"] is not None:
                assert row["audio_start_s"] >= row["start_s"] - 1e-9
                if not row["group"]:
                    assert row["duration_s"] == pytest.approx(max(row["audio_s"] + n.PAD_S, row["picture_window_s"]))


# --- subtitles ----------------------------------------------------------------------------------


def test_srt_time():
    assert n.srt_time(0) == "00:00:00,000"
    assert n.srt_time(61.234) == "00:01:01,234"
    assert n.srt_time(3723.5) == "01:02:03,500"


def test_srt_format():
    data = _video(_seg("a", [_part("clip", 5.0)], text="Short one."),
                  _seg("x", [_part("end_card", 4.0)], text=""),
                  _seg("b", [_part("clip", 2.0)], text="A rather longer sentence that has to wrap onto a second line of the cue."))  # fmt: skip
    doc = n.layout_video(data, "v", {"a": 1.2, "b": 3.0})
    srt = n.make_srt(doc, {"a": "Short one.", "b": data["videos"]["v"]["segments"][2]["text"], "x": ""})
    blocks = srt.strip("\n").split("\n\n")
    assert len(blocks) == 2
    first = blocks[0].split("\n")
    assert first == ["1", "00:00:00,000 --> 00:00:01,200", "Short one."]
    second = blocks[1].split("\n")
    assert second[0] == "2" and second[1] == "00:00:09,000 --> 00:00:12,000"
    assert all(len(line) <= 42 for line in second[2:]) and len(second) > 3
    assert re.fullmatch(r"\d\d:\d\d:\d\d,\d\d\d --> \d\d:\d\d:\d\d,\d\d\d", second[1])
    assert " ".join(second[2:]) == data["videos"]["v"]["segments"][2]["text"]


def test_build_timelines_writes_json_and_srt(tmp_path, video_root):
    root, sha = _fake_models(tmp_path)
    out = video_root / "raw" / "narration" / "v2"
    n.synthesize(DATA, out, runner=fake_runner(seconds_per_word=0.43), sha_file=sha, tts_root=root)
    v2b = video_root / "raw" / "narration" / "v2b"  # R62: v2 itself is refused (round 1, Minor 6)
    docs = n.build_timelines(DATA, v2b, montage=None, narration_root=out)
    demo = docs["overall_demo"]
    assert (v2b / "overall_demo" / "overall_demo.srt").read_text(encoding="utf-8").startswith("1\n00:00:00,000 --> ")
    assert json.loads((v2b / "overall_demo" / "timeline.json").read_text(encoding="utf-8")) == demo
    assert "cap" in demo["timeline"] and "cap" in demo["alternative_v12_windows"]
    assert demo["timeline"]["total_s"] <= demo["alternative_v12_windows"]["total_s"]
    # a changed text after synthesis is refused
    changed = json.loads(json.dumps(DATA))
    changed["videos"]["pipe_a_vs_d"]["segments"][0]["text"] += " More."
    changed["videos"]["pipe_a_vs_d"]["segments"][0]["spoken"] += " More."
    with pytest.raises(n.DataError):
        n.build_timelines(changed, v2b, montage=None, videos=["pipe_a_vs_d"], narration_root=out)


# --- fix round 1: R46 windows and checks, R-V51 groups, exit codes, pinned audio, cues -----------

REAL_OUT = Path(preflight.VIDEO_ROOT) / "raw" / "narration" / "v2"


def _moment(offsets, align="start", available=30.0, status="recorded"):
    return {"align": align, "events": [{"kind": "goal_reached", "offset_s": o} for o in offsets],
            "recording_s": available, "status": status}  # fmt: skip


def test_min_window_is_the_default_and_is_lengthened_to_hold_its_moment():
    # N3: min window 20 s, goal at 19.52 s from the episode start: 1 s after it needs 20.52 s
    data = _video(_seg("N3", [_part("clip", 25.0, min_s=20.0, clip="pipe_a_vs_d")]))
    doc = n.layout_video(data, "v", {"N3": 19.22}, moments={"pipe_a_vs_d": _moment([19.5, 19.52])})
    (row,) = doc["segments"]
    part = row["parts"][0]
    assert doc["policy"] == "min" and part["policy_window_s"] == 20.0
    assert part["window_s"] == pytest.approx(20.52) and part["extended_for_moment_s"] == pytest.approx(0.52)
    check = part["moment_check"]
    assert check["status"] == "pass" and check["after_last_moment_s"] == pytest.approx(1.0)
    assert row["narration_check"]["status"] == "pass" and row["duration_s"] == pytest.approx(20.52)
    assert doc["checks"]["all_pass"] and doc["checks"]["moments_checked"]


def test_moment_check_fails_when_the_recording_is_too_short():
    data = _video(_seg("a", [_part("clip", 5.0, clip="pipe_a_vs_d")]))
    doc = n.layout_video(data, "v", {"a": 1.0}, moments={"pipe_a_vs_d": _moment([29.5])})
    check = doc["segments"][0]["parts"][0]["moment_check"]
    assert check["status"] == "FAIL" and not check["fits_recording"]
    assert not doc["checks"]["all_pass"] and doc["checks"]["failures"]


def test_centred_two_event_window():
    # physics_fix: releases at 20.44 and 23.28 s; a 10 s window centred on their midpoint
    m = {**_moment([23.28, 20.44], align="centre"), "available_s": 30.0}
    # centred: 1 s after the later event means (high - low) / 2 + 1 s on either side of the midpoint
    assert n.moment_required_s(m) == pytest.approx(math.ceil((23.28 - 20.44 + 2 * 1.0) * 25 - 1e-6) / 25)
    check = n.moment_check({**m, "available_s": 30.0}, 10.0)
    assert check["status"] == "pass" and check["window_in_recording_s"][0] <= 20.44
    assert check["after_last_moment_s"] == pytest.approx(5.0 - (23.28 - 20.44) / 2)
    late = n.moment_check({**m, "available_s": 30.0}, 3.0)
    assert late["status"] == "FAIL"


def test_montage_moment_from_the_planned_window():
    montage = {"demo": {3: {"s": 5.0, "event_offset_s": 3.0, "available_s": 29.0, "event_kind": "fall", "status": "planned"}}}
    data = _video(_seg("c3", [_part("montage", 5.0, which="demo", capability=3)]))
    (row,) = n.layout_video(data, "v", {"c3": 6.08}, montage=montage)["segments"]
    check = row["parts"][0]["moment_check"]
    assert check["status"] == "pass" and check["after_last_moment_s"] == pytest.approx(6.58 - 3.0)
    assert check["recheck_at_render"] is True


def test_group_is_recorded_with_the_literal_figure():
    data = _video(_seg("c1", [_part("montage", 8.0, which="demo", capability=1)], group="c1c2"),
                  _seg("c2", [_part("montage", 8.0, which="demo", capability=2)], group="c1c2"))  # fmt: skip
    doc = n.layout_video(data, "v", {"c1": 13.58, "c2": 3.11})
    (g,) = doc["groups"]
    assert g["group"] == "c1c2" and g["members"] == ["c1", "c2"]
    assert g["duration_s"] == pytest.approx(13.58 + 0.5 + 3.11 + 0.5) and g["windows_s"] == 16.0
    assert g["literal_per_segment_s"] == pytest.approx(14.08 + 8.0)
    assert g["difference_s"] == pytest.approx(g["duration_s"] - g["literal_per_segment_s"])
    assert doc["literal_per_segment_total_s"] == pytest.approx(22.08)
    for row in doc["segments"]:
        assert row["narration_check"]["status"] == "pass" and "R-V51" in row["narration_check"]["rule"]


def test_n21_carries_the_render_check():
    audio = {s["id"]: n.word_count(s["text"]) * 0.43 for s in n.narrated(DATA, "overall_demo")}
    moments = {clip: _moment([5.16], status="planned") for clip in n.CLIP_MOMENTS}
    doc = n.layout_video(DATA, "overall_demo", audio, moments=moments)
    (check,) = doc["checks"]["render_checks"]
    assert check["id"] == "R41-N21" and check["status"] == "to run at render"
    assert check["planned_check"][0]["status"] == "pass"
    n21 = next(r for r in doc["segments"] if r["id"] == "N21")
    assert n21["parts"][1]["moment_check"]["recheck_at_render"] is True


def _synth_fake(tmp_path, out, seconds_per_word):
    root, sha = _fake_models(tmp_path)
    return n.synthesize(DATA, out, runner=fake_runner(seconds_per_word=seconds_per_word), sha_file=sha, tts_root=root)


@pytest.mark.parametrize(("seconds_per_word", "code"), [(0.6, n.EXIT_OVER_CAP), (0.3, 0)])
def test_timeline_command_exit_code(tmp_path, video_root, capsys, seconds_per_word, code):
    out = video_root / "raw" / "narration" / "v2"
    _synth_fake(tmp_path, out, seconds_per_word)
    assert n.main(["timeline", "--montage-windows", "data", "--moments", "none"]) == code
    printed = capsys.readouterr().out
    # R62: the timelines go to v2b, read from v2's pinned wavs; v2 gets no timeline
    v2b = video_root / "raw" / "narration" / "v2b"
    doc = json.loads((v2b / "overall_demo" / "timeline.json").read_text(encoding="utf-8"))
    assert not (out / "overall_demo" / "timeline.json").exists()
    assert doc["narration"]["path"] == str(out / "overall_demo" / "narration.json")
    assert doc["subtitles"]["path"] == str(v2b / "overall_demo" / "overall_demo.srt")
    assert doc["timeline"]["policy"] == "min"
    if code == n.EXIT_OVER_CAP:
        assert "OVER THE CAP" in printed and not doc["timeline"]["cap"]["within"]
    else:
        assert "within 300 s" in printed and doc["timeline"]["cap"]["within"]
        assert "every check passes" not in printed and "moment checks skipped (--moments none" in printed


def test_audio_is_pinned_and_marked_not_reproducible(tmp_path, video_root):
    out = video_root / "raw" / "narration" / "v2"
    docs = _synth_fake(tmp_path, out, 0.43)
    repro = docs["pipe_a_vs_d"]["reproducibility"]
    assert repro["byte_reproducible"] is False and "not byte-reproducible" in repro["statement"]
    assert repro["wavs_used"] == {r["id"]: r["wav_sha256"] for r in docs["pipe_a_vs_d"]["segments"]}
    v2b = video_root / "raw" / "narration" / "v2b"
    timeline = n.build_timelines(DATA, v2b, montage=None, videos=["pipe_a_vs_d"], narration_root=out)["pipe_a_vs_d"]
    assert timeline["audio"]["byte_reproducible"] is False
    assert timeline["audio"]["wavs_used"]["PA-N1"]["sha256"] == repro["wavs_used"]["PA-N1"]
    _write_wav(out / "pipe_a_vs_d" / "PA-N1.wav", 1.0, level=9)  # a re-synthesis would not be the pinned file
    with pytest.raises(n.DataError, match="pinned"):
        n.build_timelines(DATA, v2b, montage=None, videos=["pipe_a_vs_d"], narration_root=out)


def test_record_determinism_keeps_both_runs(tmp_path, video_root, capsys):
    first, second = video_root / "raw" / "narration" / "v2", video_root / "raw" / "narration" / "v2-rerun"
    _synth_fake(tmp_path, first, 0.4)
    _synth_fake(tmp_path / "b", second, 0.4)
    _write_wav(second / "pipe_a_vs_d" / "PA-N1.wav", 1.0, level=5)
    doc = n.load_narration(second, "pipe_a_vs_d")
    doc["segments"][0]["wav_sha256"] = n.sha256_file(second / "pipe_a_vs_d" / "PA-N1.wav")
    (second / "pipe_a_vs_d" / "narration.json").write_text(json.dumps(doc), encoding="utf-8")
    assert n.record_determinism(first, second, videos=["pipe_a_vs_d"]) is False
    kept = n.load_narration(first, "pipe_a_vs_d")
    assert kept["determinism"]["segments_differing"] == ["PA-N1"]
    assert kept["reproducibility"]["measured"]["segments_with_other_bytes"] == 1
    assert kept["reproducibility"]["wavs_used"]["PA-N1"] == n.sha256_file(first / "pipe_a_vs_d" / "PA-N1.wav")


def test_phonemes_command_uses_the_worker_mode(tmp_path, video_root):
    root, sha = _fake_models(tmp_path)
    out = video_root / "raw" / "narration" / "v2"
    out.mkdir(parents=True)
    seen = []
    doc = n.phonemes(DATA, out, runner=fake_runner(seen=seen), sha_file=sha, tts_root=root)
    job = json.loads(Path(seen[0]["cmd"][3]).read_text(encoding="utf-8"))
    assert job["mode"] == "phonemes" and all("wav" not in it for it in job["items"])
    distinct = {s["spoken"] for v in n.VIDEOS for s in n.narrated(DATA, v)}
    assert {it["spoken"] for it in doc["items"]} == distinct and len(doc["items"]) == len(distinct)
    assert json.loads((out / "phonemes.json").read_text(encoding="utf-8")) == doc


def test_run_worker_failure_is_raised(tmp_path):
    def failing(cmd, **kwargs):
        return SimpleNamespace(returncode=3, stderr="refused: model sha256", stdout="")

    with pytest.raises(RuntimeError, match="exit 3: refused"):
        n.run_worker({"mode": "synth", "items": []}, tmp_path / "w", threads=1, runner=failing)


def _tone_wav(path, pattern, rate=24000):
    """``pattern``: (seconds, loud) pairs; loud parts are a 440 Hz tone, the others digital silence."""
    frames = bytearray()
    for seconds, loud in pattern:
        for i in range(int(seconds * rate)):
            frames += struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / rate)) if loud else 0)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(bytes(frames))
    return path


def test_silent_gaps(tmp_path):
    wav = _tone_wav(tmp_path / "t.wav", [(1.0, True), (0.3, False), (1.0, True), (0.02, False), (0.5, True)])
    (gap,) = n.silent_gaps(wav)
    assert gap[0] == pytest.approx(1.0, abs=0.011) and gap[1] == pytest.approx(1.3, abs=0.011)


def test_cues_split_at_sentences_and_snap_to_pauses(tmp_path):
    display = "First one is here. Second sentence is a bit longer than the first one."
    wav = _tone_wav(tmp_path / "s.wav", [(1.7, True), (0.25, False), (3.0, True)])
    cues = n.split_cues(display, display, 4.95, n.silent_gaps(wav))
    assert [c[0] for c in cues] == ["First one is here.", "Second sentence is a bit longer than the first one."]
    assert cues[0][1] == 0.0 and cues[0][2] == pytest.approx(1.7, abs=0.011)
    assert cues[1][1] == pytest.approx(1.95, abs=0.011) and cues[1][2] == 4.95


def test_long_cues_are_split_below_the_limit():
    for video in n.VIDEOS:
        for seg in n.narrated(DATA, video):
            seconds = n.word_count(seg["text"]) * 0.43
            cues = n.split_cues(seg["text"], seg["spoken"], seconds, [])
            assert " ".join(c[0] for c in cues) == seg["text"], seg["id"]
            assert all(b - a <= n.MAX_CUE_S + 1e-6 for _, a, b in cues), (seg["id"], cues)
            assert cues[0][1] == 0.0 and cues[-1][2] == pytest.approx(seconds)
            assert all(cues[i][2] <= cues[i + 1][1] + 1e-9 for i in range(len(cues) - 1))


def _real_audio(video):
    path = REAL_OUT / video / "narration.json"
    if not path.exists():
        message = f"{path} is not on this machine: the real V12b-1 totals are not checked"
        warnings.warn(message, stacklevel=2)
        pytest.skip(message)
    return {r["id"]: r["duration_s"] for r in json.loads(path.read_text(encoding="utf-8"))["segments"]}


REAL_TOTALS = {  # V12b-1 fix round 1: R46 (min windows, moments from the clips), first-run audio;
    # V11d (R62): site_tasks 93.67 -> 66.02 and adversarial 58.2 -> 53.17, every other total unchanged
    "overall_demo": 276.96, "system_walkthrough": 71.5, "pipe_a_vs_d": 30.0, "pipe_d_lineage": 41.5,
    "physics_montage": 73.2, "site_tasks": 66.02, "physics_fix": 32.5, "adversarial": 53.17,
}  # fmt: skip


def test_real_totals_are_pinned():
    audio = {v: _real_audio(v) for v in n.VIDEOS}
    try:
        moments = n.decisive_moments(Path("/mnt/cold/scenelab-isarc27/video/clips"))
    except (OSError, ImportError) as exc:  # ImportError: the montage/demo builders' deps (video venv only)
        pytest.skip(f"decisive moments unavailable ({exc}): the real totals are not checked")
    for video in n.VIDEOS:
        doc = n.layout_video(DATA, video, audio[video], moments=moments)
        assert round(doc["total_s"], 2) == REAL_TOTALS[video], video
        assert doc["checks"]["all_pass"], doc["checks"]["failures"]
    assert round(n.layout_video(DATA, "overall_demo", audio["overall_demo"], policy="v12")["total_s"], 2) == 302.28


# --- fix round 2 ------------------------------------------------------------------------------


def test_exit_6_for_a_failed_check_even_when_over_the_cap(tmp_path, video_root, capsys):
    out = video_root / "raw" / "narration" / "v2"
    _synth_fake(tmp_path, out, 0.6)  # over the cap
    doc = n.load_narration(out, "pipe_a_vs_d")
    doc["segments"][0]["duration_s"] = 1.0  # a stale duration: the wav itself is longer
    (out / "pipe_a_vs_d" / "narration.json").write_text(json.dumps(doc), encoding="utf-8")
    assert n.main(["timeline", "--montage-windows", "data", "--moments", "none"]) == n.EXIT_CHECK_FAILED
    printed = capsys.readouterr().out
    assert "CHECKS FAILED" in printed and "pipe_a_vs_d PA-N1: narration FAIL" in printed
    assert "OVER THE CAP" in printed  # reported too, not hidden by the failure (nor the other way)
    timeline = json.loads((video_root / "raw" / "narration" / "v2b" / "pipe_a_vs_d" / "timeline.json").read_text(encoding="utf-8"))
    check = timeline["timeline"]["segments"][0]["narration_check"]
    assert check["status"] == "FAIL" and check["audio_source"] == "wav file"
    assert check["audio_measured_s"] == pytest.approx(50 * 0.6, abs=0.01) and check["has_s"] == pytest.approx(30.0)


def test_narration_check_measures_the_wav_not_the_solve():
    data = _video(_seg("a", [_part("clip", 5.0)]))
    ok = n.layout_video(data, "v", {"a": 4.0}, measured_audio_s={"a": 4.0})
    assert ok["segments"][0]["narration_check"]["status"] == "pass"
    bad = n.layout_video(data, "v", {"a": 4.0}, measured_audio_s={"a": 6.2})  # the file is longer than solved for
    check = bad["segments"][0]["narration_check"]
    assert check["status"] == "FAIL" and check["needs_s"] == pytest.approx(6.7) and check["has_s"] == pytest.approx(5.0)
    assert not bad["checks"]["all_pass"] and "a: narration FAIL" in bad["checks"]["failures"]


def test_narration_check_in_a_group_stops_at_the_next_narration():
    data = _video(_seg("c1", [_part("montage", 8.0, which="demo", capability=1)], group="g"),
                  _seg("c2", [_part("montage", 8.0, which="demo", capability=2)], group="g"))  # fmt: skip
    doc = n.layout_video(data, "v", {"c1": 13.0, "c2": 3.0}, measured_audio_s={"c1": 13.4, "c2": 3.0})
    c1, c2 = doc["segments"]
    assert c1["narration_check"]["status"] == "FAIL" and c1["narration_check"]["until"] == "the next narration of the group"
    assert c2["narration_check"]["status"] == "pass"


def test_a_renamed_clip_part_raises():
    renamed = _video(_seg("a", [{"kind": "clip", "clip": "pipe_a_vs_d (renamed)", "s": 20.0}]))
    with pytest.raises(n.DataError, match="neither CLIP_MOMENTS nor NO_MOMENT_CLIPS"):
        n.layout_video(renamed, "v", {"a": 1.0}, moments={})
    with pytest.raises(n.DataError, match="neither CLIP_MOMENTS"):
        n.layout_video(renamed, "v", {"a": 1.0})  # even with the moment checks skipped
    bad = json.loads(json.dumps(DATA))
    bad["videos"]["overall_demo"]["segments"][2]["picture"]["parts"][0]["clip"] = "pipe_a_vs_d (renamed)"
    assert any("no decisive-moment rule" in p for p in n.check_data(bad))


def test_not_applicable_and_skipped_are_said_with_their_reason():
    stills = _video(_seg("s", [{"kind": "clip", "clip": "pipe_d_lineage interior stills", "s": 9.0}]),
                    _seg("t", [_part("title", 2.5)]),
                    _seg("p", [{"kind": "clip", "clip": "pipe_a_vs_d", "s": 20.0}]))  # fmt: skip
    doc = n.layout_video(stills, "v", {"s": 1.0, "t": 1.0, "p": 1.0})
    s, t, p = (r["parts"][0]["moment_check"] for r in doc["segments"])
    assert s == {"status": "not applicable", "reason": n.NO_MOMENT_CLIPS["pipe_d_lineage interior stills"]}
    assert t["status"] == "not applicable" and t["reason"] == n.NO_MOMENT_KINDS["title"]
    assert p["status"] == "skipped" and "--moments none" in p["reason"]
    assert doc["checks"]["moments_checked"] == 0 and doc["checks"]["moments_skipped"] == 1


def test_every_real_clip_part_has_a_moment_rule():
    for video in n.VIDEOS:
        for seg in n.segments(DATA, video):
            for part in seg["picture"]["parts"]:
                if part["kind"] == "clip":
                    assert part["clip"] in n.CLIP_MOMENTS or part["clip"] in n.NO_MOMENT_CLIPS, (video, seg["id"])


# --- V11d: R62, the singles' windows end 2 s after their decisive moment ---------------------------


def _single(video, *segs):
    return {"videos": {video: {"segments": list(segs)}}}


def test_r62_a_trimmed_single_ends_2_s_after_its_moment_unless_the_narration_needs_more():
    clip = {"kind": "clip", "clip": "site_tasks s5 side by side", "s": 30.0, "min_s": 30.0}
    moments = {"site_tasks s5 side by side": _moment([13.0353], status="planned")}
    short = n.layout_video(_single("site_tasks", _seg("ST-N2", [clip])), "site_tasks", {"ST-N2": 5.0}, moments=moments)
    part = short["segments"][0]["parts"][0]
    assert part["policy_window_s"] == part["window_s"] == part["shown_s"] == 15.04  # 13.0353 + 2 s, on the frame grid
    assert part["window_basis"].startswith("R62") and "30.0" in part["window_basis"]
    assert part["moment_check"]["status"] == "pass" and part["moment_check"]["window_in_recording_s"] == [0.0, 15.04]
    long = n.layout_video(_single("site_tasks", _seg("ST-N2", [clip])), "site_tasks", {"ST-N2": 16.621333}, moments=moments)
    row = long["segments"][0]
    assert row["parts"][0]["shown_s"] == pytest.approx(17.121333) and row["unit_bound_by"] == "narration"
    assert row["narration_check"]["status"] == "pass" and long["checks"]["all_pass"]


def test_r62_a_title_keeps_its_2_5_s_and_the_clip_takes_the_narration():
    parts = [{"kind": "title", "s": 2.5, "text": "T"}, {"kind": "clip", "clip": "adversarial side by side", "s": 30.0}]
    moments = {"adversarial side by side": _moment([5.1551], status="planned")}
    doc = n.layout_video(_single("adversarial", _seg("AD-N1", parts)), "adversarial", {"AD-N1": 26.965958}, moments=moments)
    title, clip = doc["segments"][0]["parts"]
    assert title["shown_s"] == 2.5 and clip["policy_window_s"] == 7.16
    assert clip["shown_s"] == pytest.approx(26.965958 + 0.5 - 2.5) and doc["total_s"] == pytest.approx(27.465958)


def test_r62_is_only_for_the_trimmed_singles_and_the_r46_policy():
    clip = {"kind": "clip", "clip": "site_tasks s5 side by side", "s": 30.0, "min_s": 30.0}
    moments = {"site_tasks s5 side by side": _moment([13.0353], status="planned")}
    for video in ("overall_demo", "physics_fix", "v"):  # the demo and any other video keep R46 (a)
        doc = n.layout_video(_single(video, _seg("x", [clip])), video, {"x": 5.0}, moments=moments)
        assert doc["segments"][0]["parts"][0]["window_s"] == 30.0, video
    alt = n.layout_video(_single("site_tasks", _seg("x", [clip])), "site_tasks", {"x": 5.0}, policy="v12", moments=moments)
    assert alt["segments"][0]["parts"][0]["window_s"] == 30.0  # the V12 §3 alternative is unchanged
    skipped = n.layout_video(_single("site_tasks", _seg("x", [clip])), "site_tasks", {"x": 5.0})  # no moments
    assert skipped["segments"][0]["parts"][0]["window_s"] == 30.0
    late = {"site_tasks s5 side by side": _moment([28.9], available=30.0, status="planned")}
    capped = n.layout_video(_single("site_tasks", _seg("x", [clip])), "site_tasks", {"x": 5.0}, moments=late)
    assert capped["segments"][0]["parts"][0]["window_s"] == 30.0  # never past the recording's end
    assert n.MOMENT_TAIL_VIDEOS == ("site_tasks", "adversarial") and n.MOMENT_TAIL_S == 2.0


def test_r62_timelines_are_written_to_their_own_root_from_the_pinned_wavs(tmp_path, video_root):
    v2, v2b = video_root / "raw" / "narration" / "v2", video_root / "raw" / "narration" / "v2b"
    _synth_fake(tmp_path, v2, 0.43)
    wavs = {p: p.read_bytes() for p in v2.rglob("*.wav")}
    moments = {clip: _moment([5.0], status="planned") for clip in n.CLIP_MOMENTS}
    docs = n.build_timelines(DATA, v2b, montage=None, moments=moments, videos=["site_tasks", "pipe_a_vs_d"], narration_root=v2)
    site = docs["site_tasks"]
    assert (v2b / "site_tasks" / "timeline.json").is_file() and (v2b / "site_tasks" / "site_tasks.srt").is_file()
    assert not (v2 / "site_tasks" / "timeline.json").exists() and not list(v2b.rglob("*.wav"))
    assert site["narration"]["path"] == str(v2 / "site_tasks" / "narration.json")
    assert all(Path(w["wav"]).parent == v2 / "site_tasks" for w in site["audio"]["wavs_used"].values())
    assert site["rule_r62"] == n.MOMENT_TAIL_RULE and "rule_r62" not in docs["pipe_a_vs_d"]
    assert {p: p.read_bytes() for p in v2.rglob("*.wav")} == wavs  # nothing synthesized or touched
    # round 1, Minor 8b: without moments R62 sets no window, so the document claims no rule_r62
    plain = n.build_timelines(DATA, v2b, montage=None, videos=["site_tasks"], narration_root=v2)["site_tasks"]
    assert "rule_r62" not in plain and not n.r62_applied(plain["timeline"])
    assert n.r62_applied(site["timeline"])


def test_r62_the_timeline_command_refuses_to_write_into_v2(tmp_path, video_root, capsys):
    v2 = video_root / "raw" / "narration" / "v2"
    _synth_fake(tmp_path, v2, 0.43)
    assert n.main(["timeline", "--montage-windows", "data", "--moments", "none", "--timeline-root", str(v2)]) == n.EXIT_CHECK_FAILED
    assert "review cut v2" in capsys.readouterr().err and not (v2 / "site_tasks" / "timeline.json").exists()
    # round 1, Minor 6: the refusal is build_timelines' own, so a library caller cannot write there either
    with pytest.raises(n.DataError, match="review cut v2"):
        n.build_timelines(DATA, v2, montage=None, videos=["pipe_a_vs_d"])
    assert not (v2 / "pipe_a_vs_d" / "timeline.json").exists()


@pytest.mark.parametrize("bad", ["narration", "outside"])
def test_a_wrong_narration_root_or_an_outside_timeline_root_is_a_refusal(tmp_path, video_root, capsys, bad):
    """Round 1, Minor 6: exit 6 with the reason, never a traceback."""
    _synth_fake(tmp_path, video_root / "raw" / "narration" / "v2", 0.43)
    args = ["timeline", "--montage-windows", "data", "--moments", "none"]
    if bad == "narration":
        args += ["--narration-root", str(video_root / "raw" / "narration" / "nowhere")]
    else:
        args += ["--timeline-root", str(tmp_path / "elsewhere")]
    assert n.main(args) == n.EXIT_CHECK_FAILED
    err = capsys.readouterr().err
    assert err.startswith("refused: ") and ("no readable narration.json" in err if bad == "narration" else "outside" in err)
    assert not (tmp_path / "elsewhere").exists() and not (video_root / "raw" / "narration" / "v2b").exists()


def test_timeline_and_narration_record_the_code(tmp_path, video_root):
    out = video_root / "raw" / "narration" / "v2"
    docs = _synth_fake(tmp_path, out, 0.43)
    tool = docs["pipe_a_vs_d"]["tool"]["git"]
    assert re.fullmatch(r"[0-9a-f]{40}", tool["commit"]) and isinstance(tool["dirty"], bool)
    timeline = n.build_timelines(DATA, video_root / "raw" / "narration" / "v2b", montage=None, videos=["pipe_a_vs_d"],
                                 narration_root=out)["pipe_a_vs_d"]  # fmt: skip
    assert timeline["tool"]["commit"] == tool["commit"] and timeline["tool"]["script"] == "video/narrate.py"
    assert {"repo", "branch", "describe", "dirty", "command"} <= set(timeline["tool"])
