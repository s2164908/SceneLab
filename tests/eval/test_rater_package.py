"""Blinded packages for stage 3's agent raters (DEC-31, docs/stage3/agent_raters.md)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from scenelab.eval.rater_package import (
    FORM,
    RatingItem,
    TimedFrame,
    audit_transcript,
    build_package,
    frame_strip,
    load_form,
    neutral_order,
    unblind,
    verify_package,
)

KEYS = ["MA|apt-03|seed11|D2", "S*-struct|apt-03|seed11|D2", "MA|yard-07|seed22|clean"]


def _items(tmp_path: Path) -> list[RatingItem]:
    items = []
    for n, key in enumerate(KEYS):
        frames = []
        for f in range(3):
            path = tmp_path / "evidence" / f"{key.replace('|', '_')}_frame{f}.PNG"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(f"{n}-{f}".encode())
            frames.append(path)
        items.append(
            RatingItem(key=key, files=frames, captions=[f"t={f * 0.5:.1f} s" for f in range(3)])
        )
    return items


def _build(tmp_path: Path, seed: str = "RA-session1") -> tuple[Path, Path, dict]:
    instructions = tmp_path / "instructions.md"
    instructions.write_text("Rate each item.\n", encoding="utf-8")
    package, key = tmp_path / "pkg", tmp_path / "keys" / "key.json"
    manifest = build_package(
        _items(tmp_path),
        role="RA",
        item_set="session1-apartment",
        seed=seed,
        instructions=instructions,
        form_fields=["collision", "comment"],
        package_dir=package,
        key_path=key,
    )
    return package, key, manifest


def test_frame_strip_takes_twenty_frames_at_two_per_second_nearest_in_time() -> None:
    frames = [TimedFrame(t=i / 30, path=Path(f"f{i}.png")) for i in range(30 * 15)]
    strip = frame_strip(frames, window_start=2.0)
    assert len(strip) == 20
    assert [round(frame.t, 3) for frame in strip][:3] == [2.0, 2.5, 3.0]
    assert abs(strip[-1].t - 11.5) < 1 / 30


def test_frame_strip_refuses_frames_that_do_not_cover_the_window() -> None:
    frames = [TimedFrame(t=i / 10, path=Path(f"f{i}.png")) for i in range(50)]  # 0 to 4.9 s
    with pytest.raises(ValueError, match="do not cover"):
        frame_strip(frames, window_start=1.0)


def test_neutral_order_is_stable_per_seed_and_differs_across_seeds() -> None:
    keys = [f"item{i}" for i in range(12)]
    assert neutral_order(keys, "a") == neutral_order(list(reversed(keys)), "a")
    assert neutral_order(keys, "a") != neutral_order(keys, "b")


def test_the_package_hides_every_key_and_renames_every_file(tmp_path: Path) -> None:
    package, key, manifest = _build(tmp_path)
    assert manifest["items"] == ["item-001", "item-002", "item-003"]
    for path in package.rglob("*"):
        if path.is_file():
            text = path.read_bytes().decode("utf-8", errors="ignore")
            for secret in ("MA|", "S*-struct", "seed11", "D2", "apt-03", "yard"):
                assert secret not in text, (path, secret)
                assert secret not in path.as_posix().removeprefix(package.as_posix())
    assert sorted(p.name for p in (package / "items" / "item-001").iterdir()) == [
        "01.png",
        "02.png",
        "03.png",
        "captions.json",
    ]
    assert not key.is_relative_to(package)
    assert sorted(json.loads(key.read_text())["items"].values()) == sorted(KEYS)
    assert verify_package(package) == []


def test_a_package_or_key_is_never_overwritten_and_the_key_never_sits_inside(
    tmp_path: Path,
) -> None:
    _build(tmp_path)
    with pytest.raises(FileExistsError):
        _build(tmp_path)
    instructions = tmp_path / "instructions.md"
    with pytest.raises(ValueError, match="outside the package"):
        build_package(
            _items(tmp_path),
            role="RB",
            item_set="x",
            seed="s",
            instructions=instructions,
            form_fields=["a"],
            package_dir=tmp_path / "pkg2",
            key_path=tmp_path / "pkg2" / "key.json",
        )


def test_a_caption_that_names_its_item_is_refused(tmp_path: Path) -> None:
    item = RatingItem(key="MA|x", files=[], captions=[], text="cell MA|x")
    with pytest.raises(ValueError, match="key appears"):
        build_package(
            [item],
            role="RA",
            item_set="x",
            seed="s",
            instructions=Path(__file__),
            form_fields=["a"],
            package_dir=tmp_path / "p",
            key_path=tmp_path / "k.json",
        )


def test_verify_package_reports_a_changed_or_added_file(tmp_path: Path) -> None:
    package, _, _ = _build(tmp_path)
    (package / "items" / "item-002" / "01.png").write_bytes(b"tampered")
    (package / "notes.txt").write_text("extra")
    assert verify_package(package) == [
        "not in the manifest: notes.txt",
        "changed: items/item-002/01.png",
    ]


def _fill(package: Path, rows: list[list[str]]) -> None:
    with (package / FORM).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["item_id", "collision", "comment"])
        writer.writerows(rows)


def test_a_filed_form_is_checked_and_unblinded_by_code(tmp_path: Path) -> None:
    package, key, _ = _build(tmp_path)
    _fill(package, [["item-001", "yes", ""], ["item-002", "no", ""], ["item-003", "no", "ok"]])
    rows = load_form(package, optional=["comment"])
    assert {row["key"] for row in unblind(rows, key)} == set(KEYS)
    assert verify_package(package) == []  # a filed form is not a changed package

    _fill(package, [["item-001", "yes", ""], ["item-002", "", ""], ["item-003", "no", ""]])
    with pytest.raises(ValueError, match="unfilled"):
        load_form(package, optional=["comment"])
    _fill(package, [["item-001", "yes", ""], ["item-009", "no", ""], ["item-003", "no", ""]])
    with pytest.raises(ValueError, match="differ"):
        load_form(package, optional=["comment"])


def test_the_transcript_audit_flags_reads_outside_the_package_and_web_access(
    tmp_path: Path,
) -> None:
    package, _, _ = _build(tmp_path)
    inside = f"Read {package.resolve()}/items/item-001/01.png and {package.resolve()}/form.csv"
    assert audit_transcript(inside, package).clean
    outside = inside + " then cat /home/user/Dev/projects/SceneLab/docs/stage3/05.md"
    audit = audit_transcript(outside, package)
    assert audit.outside_paths == ["/home/user/Dev/projects/SceneLab/docs/stage3/05.md"]
    web = audit_transcript(inside + " WebSearch('jackal licence')", package)
    assert web.web_access == ["WebSearch"] and not web.clean
    assert audit_transcript(inside + " https://example.org", package, allow_web=True).clean


def _script():  # type: ignore[no-untyped-def]
    import importlib.util

    path = Path(__file__).resolve().parents[2] / "scripts" / "rater_package.py"
    spec = importlib.util.spec_from_file_location("rater_package_script", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_script_builds_verifies_unblinds_and_audits(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    script = _script()
    items = _items(tmp_path)
    spec = tmp_path / "items.json"
    spec.write_text(
        json.dumps(
            [
                {
                    "key": item.key,
                    "files": [str(f) for f in item.files],
                    "captions": list(item.captions),
                }
                for item in items
            ]
        )
    )
    instructions = tmp_path / "instructions.md"
    instructions.write_text("Rate.\n")
    package, key = tmp_path / "pkg", tmp_path / "key.json"
    argv = ["build", "--items", str(spec), "--role", "RB", "--item-set", "s", "--seed", "RB-1"]
    argv += ["--instructions", str(instructions), "--field", "collision", "--field", "comment"]
    assert script.main([*argv, "--out", str(package), "--key", str(key)]) == 0
    assert script.main(["verify", str(package)]) == 0
    _fill(package, [["item-001", "yes", ""], ["item-002", "no", ""], ["item-003", "no", ""]])
    assert script.main(["unblind", str(package), "--key", str(key), "--optional", "comment"]) == 0
    transcript = tmp_path / "t.txt"
    transcript.write_text("cat /home/someone/secret/answer-key.json")
    assert script.main(["audit", str(package), "--transcript", str(transcript)]) == 1
    assert "answer-key.json" in capsys.readouterr().out


def test_the_session1_instructions_name_exactly_the_form_categories() -> None:
    import re

    from scenelab.eval.rater_package import SESSION1_CATEGORIES, SESSION1_CLIP_FIELDS

    doc = Path(__file__).resolve().parents[2] / "docs/stage3/rater_instructions/session1_clips.md"
    named = re.findall(r"^\| `([a-z_]+)` \|", doc.read_text(encoding="utf-8"), flags=re.MULTILINE)
    assert tuple(named) == SESSION1_CATEGORIES
    assert SESSION1_CLIP_FIELDS[-2:] == ("confidence", "comment")
