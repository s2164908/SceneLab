import json
import struct
import zlib
from pathlib import Path

import pytest
from PIL import Image, PngImagePlugin

from study.blind.leak import png_chunks, png_size, scan_package, strip_png_text, text_hits
from study.blind.package import applicable_questions, build_package, item_id


def _png(path: Path, size=(1280, 720), text: str | None = "run s31-abc PASSED") -> Path:
    info = PngImagePlugin.PngInfo()
    if text is not None:
        info.add_text("Comment", text)
    Image.new("RGB", size, (90, 120, 150)).save(path, pnginfo=info)
    return path


def _unit(i: int, family="stage31", capability="8"):
    return {"unit_id": f"s31-{i:04x}", "family": family, "capability": capability,
            "stratum": "pass", "run_id": f"s31-{i:04x}", "task_id": "o2-c8"}


@pytest.fixture
def frames(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    return {f"view_k{k}": _png(src / f"view_{k}.png") for k in range(8)}


def _build(tmp_path, frames, units=None, description="Drive along the yard road to the gate.",
           **kw):
    units = units or [_unit(1), _unit(2, capability="2")]
    kw.setdefault("salt", "test-salt")
    return build_package(units, lambda u: frames, lambda u: description, tmp_path / "items" / "M",
                         tmp_path / "key" / "key.json", **kw)


def _no_staging(tmp_path):
    return not list(tmp_path.rglob("*staging*"))


def _with_chunk(data: bytes, kind: bytes, body: bytes) -> bytes:
    chunk = struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    end = data.rindex(b"IEND") - 4
    return data[:end] + chunk + data[end:]


def test_text_hits_cover_keywords_ids_and_verdict_codes():
    assert text_hits("The run passed") == ["run", "passed"]
    assert text_hits("SAFE_STOP_CLIFF at s31-9a62") == ["s31-9a62", "SAFE_STOP_CLIFF"]
    assert text_hits("结果：通过 ✅") == ["通过", "结果", "✅"]
    assert text_hits("The worker will run across", allowed=["run"]) == []
    assert text_hits("Carry the box to the cart and set it down.") == []
    assert text_hits("the box is placed on the cart; nobody fell") == []
    assert text_hits("outcome PLACED, FELL") == ["outcome", "PLACED", "FELL"]


def test_strip_png_text_keeps_the_image_and_drops_text(tmp_path):
    data = _png(tmp_path / "a.png").read_bytes()
    assert b"tEXt" in {k for k, _ in png_chunks(data)}
    clean = strip_png_text(data)
    assert b"tEXt" not in {k for k, _ in png_chunks(clean)}
    out = tmp_path / "b.png"
    out.write_bytes(clean)
    assert Image.open(out).tobytes() == Image.open(tmp_path / "a.png").tobytes()
    assert png_size(clean) == (1280, 720)


def test_package_layout_meta_and_key(tmp_path, frames):
    key = _build(tmp_path, frames)
    out = tmp_path / "items" / "M"
    ids = key["order"]
    assert sorted(ids) == sorted([item_id("s31-0001", "test-salt"), item_id("s31-0002", "test-salt")])
    assert key["salt"] == "test-salt"
    assert {p.name for p in out.iterdir()} == {"rater_guide.md", "questions.json", *ids}
    first = out / item_id("s31-0001", "test-salt")
    assert json.loads((first / "meta.json").read_text()) == {
        "applicable_questions": ["Q1", "Q2", "Q3", "Q4"]}
    assert json.loads((out / item_id("s31-0002", "test-salt") / "meta.json").read_text()) == {
        "applicable_questions": ["Q1", "Q2", "Q3"]}
    assert len(list((first / "frames").glob("*.png"))) == 8
    entry = key["items"][item_id("s31-0001", "test-salt")]
    assert entry["unit"]["unit_id"] == "s31-0001"
    assert entry["frames"]["view_k0"]["source_sha256"] != entry["frames"]["view_k0"][
        "package_sha256"]
    assert _no_staging(tmp_path)
    assert json.loads((tmp_path / "key" / "key.json").read_text())["order"] == ids
    assert {p.stat().st_mtime for p in [out, *out.rglob("*")]} == {1767225600}


def test_leaky_description_stops_the_build_and_writes_nothing(tmp_path, frames):
    with pytest.raises(ValueError, match="leak scan failed"):
        _build(tmp_path, frames, description="The car passed the worker (REACHED_GOAL).")
    assert not (tmp_path / "items" / "M").exists()
    assert not (tmp_path / "key" / "key.json").exists()
    assert _no_staging(tmp_path)


def test_allowed_words_must_be_named(tmp_path, frames):
    text = "A worker will run across the road ahead of the truck."
    with pytest.raises(ValueError):
        _build(tmp_path, frames, description=text)
    _build(tmp_path, frames, description=text, allowed_words=["run"])


def test_errors_while_building_remove_the_staging_directory(tmp_path, frames):
    def boom(unit):
        raise OSError("frame missing")

    with pytest.raises(OSError):
        build_package([_unit(1)], boom, lambda u: "text", tmp_path / "items" / "M",
                      tmp_path / "key" / "key.json", salt="s")
    assert _no_staging(tmp_path) and not (tmp_path / "items" / "M").exists()


def test_item_ids_depend_on_the_salt():
    assert item_id("s31-0001", "a") != item_id("s31-0001", "b")


def test_strip_keeps_only_image_chunks_and_scan_flags_others(tmp_path):
    data = _png(tmp_path / "a.png", text=None).read_bytes()
    odd = _with_chunk(_with_chunk(data, b"iCCP", b"profile s31-x\0\0x"), b"prIv", b"secret")
    assert {b"iCCP", b"prIv"} <= {k for k, _ in png_chunks(odd)}
    assert {k for k, _ in png_chunks(strip_png_text(odd))} <= {b"IHDR", b"IDAT", b"IEND", b"pHYs",
                                                               b"sRGB", b"gAMA"}
    root = tmp_path / "pkg"
    root.mkdir()
    (root / "view_k0.png").write_bytes(odd)
    problems = scan_package(root, min_size=(1, 1))
    assert any("chunks" in p and "prIv" in p for p in problems)


def test_directory_names_are_scanned(tmp_path):
    (tmp_path / "pkg" / "passed_items").mkdir(parents=True)
    assert any("passed" in p for p in scan_package(tmp_path / "pkg", min_size=(1, 1)))


def test_allowed_words_do_not_exempt_files_other_than_descriptions(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "notes.md").write_text("one more run")
    assert scan_package(tmp_path / "pkg", min_size=(1, 1), allowed_words=["run"])
    (tmp_path / "pkg" / "notes.md").unlink()
    (tmp_path / "pkg" / "description.txt").write_text("one more run")
    assert scan_package(tmp_path / "pkg", min_size=(1, 1), allowed_words=["run"]) == []


def test_small_frames_are_rejected(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    small = {"view_k0": _png(src / "o.png", size=(960, 540), text=None)}
    with pytest.raises(ValueError, match="smaller than 1280x720"):
        _build(tmp_path, small)


def test_scan_rejects_extra_meta_keys_and_foreign_files(tmp_path):
    root = tmp_path / "pkg"
    (root / "x").mkdir(parents=True)
    (root / "x" / "meta.json").write_text(json.dumps({"applicable_questions": ["Q1"], "seed": 11}))
    (root / "x" / "notes.csv").write_text("a")
    problems = scan_package(root, min_size=(1, 1))
    assert any("not allowed" in p for p in problems)
    assert any("meta.json keys" in p for p in problems)


def test_existing_package_is_never_overwritten(tmp_path, frames):
    _build(tmp_path, frames)
    with pytest.raises(FileExistsError):
        _build(tmp_path, frames)


def test_pipe_items_never_carry_q4():
    assert applicable_questions({"family": "pipe", "capability": "pipe"}) == ["Q1", "Q2", "Q3"]
    assert applicable_questions({"family": "site", "capability": "5"})[-1] == "Q4"


def test_package_and_key_must_share_a_filesystem(tmp_path, frames, monkeypatch):
    import study.blind.package as package

    monkeypatch.setattr(package, "_device", lambda path: 1 if Path(path).name == "key" else 2)
    with pytest.raises(ValueError, match="different filesystems"):
        _build(tmp_path, frames)
    assert not (tmp_path / "items" / "M").exists()


def test_key_is_removed_when_the_package_is_not_written(tmp_path, frames):
    with pytest.raises(ValueError, match="leak scan failed"):
        _build(tmp_path, frames, description="REACHED_GOAL")
    assert not (tmp_path / "key" / "key.json").exists()
