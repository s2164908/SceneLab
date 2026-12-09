"""WP10 intake of the renders: synthetic deliveries (no real run, no verdict) and a fake toolchain, plus end-to-end
tests that need ffmpeg, ffprobe and exiftool (WP10_FFMPEG, WP10_FFPROBE, WP10_EXIFTOOL) and, for the real samples of
the Video lane, the cold-storage files (read only; the output goes to tmp_path).
"""

import builtins
import copy
import hashlib
import io
import json
import os
import struct
import zlib
from pathlib import Path

import pytest

from study.wp10 import intake_renders as ir
from study.wp10 import sample_pages as sp
from study.wp10.form import build_wp10_form as bf
from study.wp10.form import check_frames as cf

GREY = bf.solid_png(1280, 720, 128)
ZERO_DATE = "0000:00:00 00:00:00"
ENV = ("WP10_FFMPEG", "WP10_FFPROBE", "WP10_EXIFTOOL")
NEEDS_TOOLS = pytest.mark.skipif(
    not all(os.environ.get(v) for v in ENV),
    reason="needs the WP10_FFMPEG, WP10_FFPROBE and WP10_EXIFTOOL environment variables (paths of ffmpeg, ffprobe, exiftool)",
)
COLD = Path("/mnt/cold/scenelab-isarc27/v4/wp10")
REAL_RUNS = ("s31-0f29e0760a5cca0f8042", "s31-686a4a965af6e388ca9c", "wp1-parent-s31-c7-s11")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def png_with(*extra: tuple[bytes, bytes], size=(1280, 720)) -> bytes:
    """A grey PNG with extra chunks before the image data, as encoders put them."""
    parsed, _ = cf.chunks(bf.solid_png(*size, 128))
    return cf.SIGNATURE + parsed[0][2] + b"".join(chunk(k, b) for k, b in extra) + parsed[1][2] + parsed[2][2]


A_WITH_METADATA = png_with((b"tEXt", b"Comment\x00made by someone"), (b"eXIf", b"MM\x00*"), (b"sRGB", b"\x00"))

GOOD_PROBE = {
    "programs": [],
    "streams": [{"codec_type": "video", "codec_name": "h264", "width": 1280, "height": 720, "nb_frames": "200",
                 "tags": dict(ir.STREAM_TAGS)}],
    "chapters": [],
    "format": {"filename": "clip.mp4", "nb_streams": 1, "duration": "8.000000", "tags": dict(ir.FORMAT_TAGS)},
}


def good_exif_rows() -> dict:
    rows = {("ExifTool", "ExifToolVersion"): "13.63", ("System", "FileName"): "clip.mp4", ("System", "Directory"): "."}
    for group, names in ir.EXIF_NAMES.items():
        rows |= {(group, n): "MP4" if group == "File" else "1" for n in names}
    return rows | ir.EXIF_PINNED


def exif_text(rows: dict) -> str:
    """exiftool -a -G1 -s: [group] padded, the tag padded to 32, then ' : '-style separator as exiftool prints it."""
    return "".join(f"{('[' + g + ']').ljust(16)}{n.ljust(32)}: {v}\n" for (g, n), v in rows.items())


def exif_with(changes: dict | None = None, text=None) -> str:
    """The good output with the given (group, tag) -> value changes; None deletes the tag."""
    rows = good_exif_rows()
    for key, value in (changes or {}).items():
        rows.pop(key, None)
        if value is not None:
            rows[key] = value
    return exif_text(rows)


GOOD_EXIF = exif_text(good_exif_rows())


class FakeTools(ir.Toolchain):
    """No ffmpeg: the clip is a few bytes, ffprobe and exiftool answer with canned output."""

    def __init__(self, probe=None, exif=None) -> None:
        self.probe_doc, self.exif_text, self.encoded = probe or GOOD_PROBE, exif or GOOD_EXIF, []

    def info(self) -> dict:
        return {"ffmpeg": {"version": "fake", "sha256": "0" * 64}}

    def encode(self, frames: Path, out: Path) -> None:
        self.encoded.append(frames)
        out.write_bytes(b"fake mp4 of " + str(frames).encode())

    def probe(self, clip: Path) -> dict:
        return copy.deepcopy(self.probe_doc)

    def exif(self, clip: Path) -> str:
        return self.exif_text


def dumps(doc) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


class World:
    """A request, a partial renders file, an evidence directory and a delivery for each run added."""

    def __init__(self, tmp_path: Path) -> None:
        tmp_path.mkdir(parents=True, exist_ok=True)
        self.root, self.raw, self.out = tmp_path, tmp_path / "raw", tmp_path / "out"
        self.runs: list[dict] = []
        self.denylist = tmp_path / "denylist.txt"
        self.denylist.write_text("# test list\nQuincy Examplename\n", encoding="utf-8")
        self.deviations = tmp_path / "deviations.md"
        self.deviations.write_text("## D3 (a deviation of WP10-expert-v1)\n", encoding="utf-8")
        self.tools = FakeTools()
        self.visible: dict[str, list[str]] = {}

    def add(self, run_id: str, *, t_star=18.26, k_star=455, ws=13.26, k0=331, end=30.0, water=True,
            anchor="closest", delivery=True) -> Path:
        """t* 18.26 is exactly between the grid times 18.24 (k 455) and 18.28 (k 456): the earlier one is right."""
        evidence = self.root / "evidence" / run_id
        evidence.mkdir(parents=True)
        hazards = [{"id": "bridge:hazard_1", "kind": "bridge"}]
        hazards += [{"id": "water:hazard_0", "kind": "water"}] if water else []
        (evidence / "build_manifest.json").write_text(json.dumps({"as_built": {"hazards": hazards}}), encoding="utf-8")
        self.runs.append({"run_id": run_id, "t_star": t_star, "ws": ws, "end": end, "anchor": anchor,
                          "evidence": str(evidence)})
        run_dir = self.raw / run_id
        if delivery:
            self.deliver(run_dir, run_id, k_star, k0, water)
        self.visible[run_id] = []
        return run_dir

    def deliver(self, run_dir: Path, run_id: str, k_star: int, k0: int, water: bool) -> None:
        (run_dir / "clip").mkdir(parents=True)
        files = {"top_first.png": (A_WITH_METADATA, "top", 0), "top_tstar.png": (GREY, "top", k_star),
                 "follow_tstar.png": (png_with((b"sRGB", b"\x00")), "follow", k_star)}
        files |= {f"clip/frame_{i:04d}.png": (GREY, "top", k0 + i) for i in range(200)}
        rows = []
        for path, (data, camera, k) in files.items():
            (run_dir / path).write_bytes(data)
            rows.append({"path": path, "camera": camera, "capture_index": k, "episode_time_s": round((k + 1) * 0.04, 2),
                         "width": 1280, "height": 720, "sha256": sha(data)})
        overlays = [{"hazard_id": "water:hazard_0", "offset_m": -0.005, "y": -0.0049999, "y_requested": -0.005}]
        (run_dir / "frames.json").write_text(
            json.dumps({"run_id": run_id, "fps": 25, "size": [1280, 720], "files": rows,
                        "visual_overlays": overlays if water else []}), encoding="utf-8")
        (run_dir / "replay_check.json").write_text(json.dumps({
            "schema_version": "video-wp10-replay-check/v2", "run_id": run_id,
            "pose_check": {"ok": True, "reason": None, "position": {"violations": 0}, "quaternion": {"violations": 0}}}),
            encoding="utf-8")

    def write_inputs(self) -> None:
        rows = [{"run_id": "s31-0000-no-execution", "task_id": "o2-c2", "run_seed": 22, "population": "old_run",
                 "execution_role": None, "anchor_rule": None, "t_star_s": None, "episode_start_s": None,
                 "episode_end_s": None, "hazard_distances_m": None, "render_status": None, "render_sha256": None}]
        entries = []
        for r in sorted(self.runs, key=lambda r: r["run_id"]):
            closest = r["anchor"] == "closest"
            rows.append({"run_id": r["run_id"], "task_id": "i27-s5-w3", "run_seed": 22, "population": "old_run",
                         "execution_role": "selected", "anchor_rule": r["anchor"],
                         "t_star_s": r["t_star"] if closest else None, "episode_start_s": 0.0, "episode_end_s": r["end"],
                         "hazard_distances_m": {"people_vehicle": None, "edge": 3.07 if closest else None, "water": None},
                         "render_status": None, "render_sha256": None})
            window = sp.clip_window(r["t_star"], 0.0, r["end"])
            entries.append({"run_id": r["run_id"], "t_star_s": r["t_star"], "window_start_s": window[0],
                            "window_end_s": window[1], "episode_start_s": 0.0, "episode_end_s": r["end"], "flags": [],
                            "evidence_dir": r["evidence"], "diagnostics": {"must": "not be read"}})
        rows.sort(key=lambda r: r["run_id"])
        self.partial_text = dumps({"schema": "wp10-renders/v1", "rows": rows})
        self.partial = self.root / "partial.json"
        self.partial.write_text(self.partial_text, encoding="utf-8")
        self.request_doc = {"schema": "wp10-render-request/v1", "renders_partial_sha256": sha(self.partial_text.encode()),
                            "entries": entries}
        self.write_request()
        self.write_visible()

    def write_request(self) -> None:
        self.request = self.root / "request.json"
        self.request.write_text(dumps(self.request_doc), encoding="utf-8")

    def write_visible(self) -> None:
        self.visible_path = self.root / "visible.json"
        self.visible_path.write_text(json.dumps({"schema": "wp10-visible-text/v1", "runs": self.visible}),
                                     encoding="utf-8")

    def run(self, **kwargs) -> dict:
        if not hasattr(self, "request"):
            self.write_inputs()
        args = {"request": self.request, "partial": self.partial, "raw_dir": self.raw, "out_dir": self.out,
                "visible_text": self.visible_path, "tools": self.tools, "denylist": self.denylist,
                "deviations": self.deviations} | kwargs
        return ir.intake(**args)

    def problems(self, **kwargs) -> str:
        """The problems of a run that must stop: and nothing is left behind."""
        with pytest.raises(ir.IntakeError) as err:
            self.run(**kwargs)
        assert not self.out.exists() and not list(self.root.glob(".out.*")), "output or temporary directory left"
        return "\n".join(err.value.problems)

    def frames(self, run_id: str, change=None) -> dict:
        path = self.raw / run_id / "frames.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        if change is not None:
            change(doc)
            path.write_text(json.dumps(doc), encoding="utf-8")
        return doc

    def row(self, run_id: str, path: str, **change) -> None:
        self.frames(run_id, lambda doc: next(r for r in doc["files"] if r["path"] == path).update(change))

    def output(self) -> dict:
        return json.loads((self.out / "wp10_renders.json").read_text(encoding="utf-8"))


@pytest.fixture
def world(tmp_path) -> World:
    w = World(tmp_path)
    w.add("r1")
    return w


def status_of(world: World, run_id: str) -> tuple:
    row = next(r for r in world.output()["rows"] if r["run_id"] == run_id)
    return row["render_status"], row["render_sha256"]


# ---------- the capture grid ----------


@pytest.mark.parametrize("t_star,k", [(18.26, 455), (18.27, 456), (18.25, 455), (18.24, 455), (18.28, 456),
                                       (0.0, 0), (0.04, 0), (0.06, 0), (0.07, 1), (29.88, 746), (30.0, 749)])
def test_nearest_grid_index_takes_the_earlier_one_on_a_tie(t_star, k):
    assert ir.nearest_k(t_star) == k


@pytest.mark.parametrize("ws,k0", [(13.26, 331), (13.24, 331), (13.2400001, 331), (13.2399, 330), (22.0, 550),
                                    (0.0, 0), (21.99, 549)])
def test_first_clip_frame_is_the_first_one_after_the_window_start(ws, k0):
    assert ir.first_clip_k(ws) == k0


# ---------- a good run ----------


def test_a_good_run_gives_material_and_a_renders_file_the_sampler_reads(world):
    world.add("r2", water=False)
    report = world.run()
    assert report["counts"] == {"runs": 2, "ok": 2, "render_failed": 0, "leak_scan_failed": 0}
    sp.parse_renders(json.loads((world.out / "wp10_renders.json").read_text(encoding="utf-8")))
    material = world.out / "material" / "r1"
    assert sorted(p.name for p in material.iterdir()) == ["clip.mp4", "image_a.png", "image_b.png", "image_c.png"]
    status, shas = status_of(world, "r1")
    assert status == "ok" and list(shas) == ["image_a", "image_b", "image_c", "clip"]
    assert shas == {k: sha((material / n).read_bytes()) for k, n in ir.OUT_FILES.items()}
    assert report["runs"][0]["output_sha256"] == shas and report["runs"][0]["video_sha256"]["frames.json"]
    assert world.tools.encoded[0] == world.raw / "r1" / "clip" / "frame_%04d.png"


def test_the_stills_are_stripped_and_the_pixels_are_the_same(world):
    world.run()
    a = (world.out / "material/r1/image_a.png").read_bytes()
    assert a != A_WITH_METADATA and cf.check_png("p01_a.png", a) == ([], [])
    assert {k for k, _, _ in cf.chunks(a)[0]} == {b"IHDR", b"IDAT", b"IEND", b"sRGB"}
    assert ir.pixels(cf.chunks(a)[0]) == ir.pixels(cf.chunks(A_WITH_METADATA)[0])
    assert (world.out / "material/r1/image_b.png").read_bytes() == GREY  # nothing to strip: the same bytes


def test_sha256sums_lists_every_file_but_itself(world):
    world.run()
    lines = (world.out / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    listed = {line[66:]: line[:64] for line in lines}
    assert sorted(listed) == ["INTAKE-REPORT.json", "material/r1/clip.mp4", "material/r1/image_a.png",
                              "material/r1/image_b.png", "material/r1/image_c.png", "wp10_renders.json"]
    assert all(sha((world.out / p).read_bytes()) == h for p, h in listed.items())


def test_the_report_header_names_the_inputs_the_tools_and_the_code(world):
    report = world.run()
    assert report["request"]["sha256"] == sha(world.request.read_bytes())
    assert report["partial"]["sha256"] == sha(world.partial_text.encode())
    assert report["visible_text"]["sha256"] == sha(world.visible_path.read_bytes())
    assert report["denylist"]["sha256"] == sha(world.denylist.read_bytes())
    assert report["deviations"] == {"path": str(world.deviations), "sha256": sha(world.deviations.read_bytes()),
                                    "rule": "WP10-expert-DEVIATIONS D3"}
    assert report["note"] == ("x264 SEI user data (x264 build and host-dependent threads) is kept per PM R257; clips are "
                              "not guaranteed byte-reproducible on another machine")
    assert report["tools"]["ffmpeg"]["sha256"] == "0" * 64 and report["only"] is None
    assert report["generator"]["module"] == "study.wp10.intake_renders" and "commit" in report["generator"]
    assert json.loads((world.out / "INTAKE-REPORT.json").read_text(encoding="utf-8")) == report


def test_the_other_bytes_of_the_partial_do_not_change(world):
    world.add("r2", water=False)
    world.run()
    out = world.output()
    for row in out["rows"]:
        if row["run_id"] in ("r1", "r2"):
            assert row["render_status"] == "ok"
            row["render_status"], row["render_sha256"] = None, None
    assert dumps(out) == world.partial_text  # the same rows in the same order, with the same keys, bytes and layout
    text = (world.out / "wp10_renders.json").read_text(encoding="utf-8")
    assert text.count("\n") > world.partial_text.count("\n") and text.startswith(world.partial_text[:300])


def test_a_midpoint_run_uses_the_request_t_star_while_the_partial_row_has_none(tmp_path):
    w = World(tmp_path)
    w.add("m1", t_star=15.0, k_star=374, ws=10.0, k0=250, anchor="midpoint", water=False)
    assert w.run()["counts"]["ok"] == 1
    assert next(r for r in w.output()["rows"] if r["run_id"] == "m1")["t_star_s"] is None


def test_a_midpoint_t_star_must_be_the_middle_of_the_episode(tmp_path):
    w = World(tmp_path)
    w.add("m1", t_star=15.0, k_star=374, ws=10.0, k0=250, anchor="midpoint", water=False)
    w.write_inputs()
    entry = w.request_doc["entries"][0]
    entry["t_star_s"] = 14.0  # not (0 + 30) / 2; the window is made consistent with it, so only this is wrong
    entry["window_start_s"], entry["window_end_s"] = sp.clip_window(14.0, 0.0, 30.0)[:2]
    w.write_request()
    assert "a midpoint row (t* null in the partial) needs the request's t* to be the middle of the episode, got 14.0" in w.problems()


def test_the_clip_of_an_episode_edge_run_starts_after_the_window_start(tmp_path):
    w = World(tmp_path)
    w.add("e1", t_star=29.88, k_star=746, ws=22.0, k0=550)  # the window is moved into the episode: (22, 30]
    assert w.run()["counts"]["ok"] == 1


# ---------- trial runs: --only ----------


def test_only_processes_the_named_runs_and_leaves_the_other_rows_null(world):
    other = world.add("r2")
    (other / "frames.json").write_text("not even json", encoding="utf-8")  # r2 is not looked at
    world.visible.pop("r2")
    report = world.run(only=["r1"])
    assert report["only"] == ["r1"] and report["counts"]["runs"] == 1
    assert status_of(world, "r1")[0] == "ok" and status_of(world, "r2") == (None, None)
    assert not (world.out / "material" / "r2").exists()


def test_only_must_name_runs_of_the_request(world):
    assert "'nope'" in world.problems(only=["r1", "nope"])


# ---------- render_failed ----------


def test_failed_txt_is_render_failed_and_nothing_else_is_checked(world):
    world.add("r2", delivery=False)
    (world.raw / "r2").mkdir()
    (world.raw / "r2" / "FAILED.txt").write_text("a part has no row at t = 3.2\n", encoding="utf-8")
    report = world.run()
    assert status_of(world, "r2") == ("render_failed", None) and status_of(world, "r1")[0] == "ok"
    r2 = next(r for r in report["runs"] if r["run_id"] == "r2")
    assert r2["reason"] == "a part has no row at t = 3.2" and r2["output_sha256"] is None
    assert report["counts"] == {"runs": 2, "ok": 1, "render_failed": 1, "leak_scan_failed": 0}
    assert not (world.out / "material" / "r2").exists()


def test_a_failed_pose_check_is_render_failed_with_its_reason(world):
    run_dir = world.raw / "r1"
    doc = json.loads((run_dir / "replay_check.json").read_text(encoding="utf-8"))
    doc["pose_check"].update(ok=False, reason="part foot_r has no row at t = 3.8")
    (run_dir / "replay_check.json").write_text(json.dumps(doc), encoding="utf-8")
    for path in ("frames.json", "top_first.png"):  # not looked at
        (run_dir / path).unlink()
    report = world.run()
    assert status_of(world, "r1") == ("render_failed", None)
    assert report["runs"][0]["reason"] == "part foot_r has no row at t = 3.8"


def edit_replay(world, change):
    path = world.raw / "r1" / "replay_check.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    change(doc)
    path.write_text(json.dumps(doc), encoding="utf-8")


@pytest.mark.parametrize("change,needle", [
    (lambda d: d.update(schema_version="video-wp10-replay-check/v1"), "schema_version"),
    (lambda d: d.update(run_id="other"), "run_id"),
    (lambda d: d["pose_check"]["position"].update(violations=3), "position.violations is 3"),
    (lambda d: d["pose_check"]["quaternion"].update(violations=1), "quaternion.violations"),
    (lambda d: d["pose_check"].update(ok="yes"), "pose_check.ok"),
    (lambda d: d.pop("pose_check"), "pose_check.ok"),
])
def test_a_replay_check_that_is_not_ok_is_a_structure_problem(world, change, needle):
    edit_replay(world, change)
    assert needle in world.problems()


def test_a_missing_replay_check_is_a_structure_problem(world):
    (world.raw / "r1" / "replay_check.json").unlink()
    assert "replay_check.json" in world.problems()


# ---------- structure problems: everything is listed, nothing is written ----------


def test_a_missing_clip_frame(world):
    (world.raw / "r1" / "clip" / "frame_0100.png").unlink()
    assert "clip/ must hold exactly" in world.problems() and "frame_0100.png" in world.problems()


def test_a_201st_clip_frame(world):
    (world.raw / "r1" / "clip" / "frame_0200.png").write_bytes(GREY)
    assert "frame_0200.png" in world.problems()


@pytest.mark.parametrize("name", ["top_first.png", "frames.json", "clip"])
def test_a_missing_delivery_file(world, name):
    target = world.raw / "r1" / name
    if target.is_dir():
        for p in target.iterdir():
            p.unlink()
        target.rmdir()
    else:
        target.unlink()
    assert f"{name} is missing" in world.problems()


def test_a_file_that_is_not_part_of_the_delivery(world):
    (world.raw / "r1" / "notes.txt").write_text("x", encoding="utf-8")
    assert "notes.txt is not part of the delivery" in world.problems()


def test_a_missing_run_directory(world):
    world.add("r2", delivery=False)
    assert "r2" in world.problems()


def test_a_frame_sha_that_is_not_the_file(world):
    world.row("r1", "clip/frame_0007.png", sha256="0" * 64)
    assert "sha256: clip/frame_0007.png" in world.problems()


def test_a_frame_file_that_was_changed_after_frames_json(world):
    (world.raw / "r1" / "clip" / "frame_0042.png").write_bytes(bf.solid_png(1280, 720, 7))
    assert "sha256: clip/frame_0042.png" in world.problems()


def test_all_problems_are_listed_not_only_the_first(world):
    world.add("r2")
    world.row("r1", "top_tstar.png", sha256="1" * 64)
    (world.raw / "r2" / "clip" / "frame_0000.png").unlink()
    text = world.problems()
    assert "r1: frames.json sha256" in text and "r2: clip/ must hold" in text


def test_top_first_must_be_the_first_capture(world):
    world.row("r1", "top_first.png", capture_index=1, episode_time_s=0.08)
    assert "capture_index: top_first.png is 1, expected 0" in world.problems()


def test_top_first_must_be_the_top_camera(world):
    world.row("r1", "top_first.png", camera="follow")
    assert "camera: top_first.png" in world.problems()


@pytest.mark.parametrize("k,t", [(456, 0.04 * 457), (454, 0.04 * 455), (331, 13.28)])
def test_t_star_frames_are_the_nearest_grid_point_and_the_earlier_one_on_a_tie(world, k, t):
    """18.26 is equally far from k 455 (18.24) and k 456 (18.28): 456 is wrong although a rounding would pick it."""
    world.row("r1", "top_tstar.png", capture_index=k, episode_time_s=round(t, 2))
    assert "capture_index: top_tstar.png" in world.problems()


def test_t_star_frames_of_both_cameras_share_the_capture_index(world):
    world.row("r1", "follow_tstar.png", capture_index=456, episode_time_s=18.28)
    assert "capture_index: follow_tstar.png is 456, expected 455" in world.problems()


def test_a_t_star_that_is_not_a_tie_takes_the_nearer_grid_point(tmp_path):
    w = World(tmp_path)
    w.add("r1", t_star=18.27, k_star=455, ws=13.27, k0=332)  # 18.27 is nearer to 18.28 (k 456)
    assert "capture_index: top_tstar.png is 455, expected 456" in w.problems()


def test_the_time_of_a_frame_must_be_its_grid_time(world):
    world.row("r1", "top_tstar.png", episode_time_s=18.25)
    assert "episode_time_s: top_tstar.png" in world.problems()


@pytest.mark.parametrize("shift", [1, -1])
def test_a_clip_window_off_by_one_frame(world, shift):
    def change(doc):
        for r in doc["files"]:
            if r["path"].startswith("clip/"):
                r["capture_index"] += shift
                r["episode_time_s"] = round((r["capture_index"] + 1) * 0.04, 2)

    world.frames("r1", change)
    text = world.problems()
    assert "capture_index: clip/frame_0000.png" in text and "and 197 more" in text


def test_a_clip_that_is_not_consecutive(world):
    world.row("r1", "clip/frame_0100.png", capture_index=999, episode_time_s=40.0)
    assert "capture_index: clip/frame_0100.png is 999, expected 431" in world.problems()


def test_a_clip_frame_at_the_window_start_is_outside_the_window(tmp_path):
    """The window is (ws, ws + 8]: with ws = 13.24 (the grid time of k 330) the clip starts at k 331."""
    w = World(tmp_path)
    w.add("r1", t_star=18.24, k_star=455, ws=13.24, k0=330)
    assert "capture_index: clip/frame_0000.png is 330, expected 331" in w.problems()
    good = World(tmp_path / "good")
    good.add("r1", t_star=18.24, k_star=455, ws=13.24, k0=331)
    assert good.run()["counts"]["ok"] == 1


@pytest.mark.parametrize("change,needle", [
    (lambda r: r.update(width=1279), "size: top_first.png"),
    (lambda r: r.update(height=721), "size: top_first.png"),
])
def test_a_frame_row_with_the_wrong_size(world, change, needle):
    world.frames("r1", lambda doc: change(next(r for r in doc["files"] if r["path"] == "top_first.png")))
    assert needle in world.problems()


def test_a_png_that_is_not_1280_by_720(world):
    data = bf.solid_png(1280, 721, 5)
    (world.raw / "r1" / "top_first.png").write_bytes(data)
    world.row("r1", "top_first.png", sha256=sha(data))  # frames.json agrees with the file; the IHDR is still wrong
    assert "IHDR: top_first.png is 1280x721" in world.problems()


def test_a_corrupt_png(world):
    (world.raw / "r1" / "clip" / "frame_0001.png").write_bytes(GREY[:-20])
    assert "png: clip/frame_0001.png" in world.problems()


@pytest.mark.parametrize("key,value", [("fps", 30), ("size", [1920, 1080]), ("run_id", "r9")])
def test_frames_json_header_fields(world, key, value):
    world.frames("r1", lambda doc: doc.update({key: value}))
    assert f"frames.json: {key} is" in world.problems()


def test_frames_json_must_have_a_row_for_every_file_and_no_other(world):
    world.frames("r1", lambda doc: doc["files"].pop(5))
    assert "no row for ['clip/frame_0002.png']" in world.problems()
    world.frames("r1", lambda doc: doc["files"].extend([dict(doc["files"][3]), dict(doc["files"][3])]))
    text = world.problems()
    assert "listed twice" in text


def test_a_frame_row_without_a_field(world):
    world.frames("r1", lambda doc: doc["files"][3].pop("sha256"))
    assert "row keys" in world.problems()


# ---------- visual_overlays (against the water hazards of the run's build_manifest.json) ----------


def test_a_water_scene_without_visual_overlays(world):
    world.frames("r1", lambda doc: doc.pop("visual_overlays"))
    assert "visual_overlays is missing" in world.problems()


def test_a_water_scene_with_an_empty_list_of_overlays(world):
    world.frames("r1", lambda doc: doc.update(visual_overlays=[]))
    assert "are not the water hazards ['water:hazard_0']" in world.problems()


def test_a_scene_without_water_has_no_overlay(tmp_path):
    w = World(tmp_path)
    w.add("dry", water=False)
    w.frames("dry", lambda doc: doc.update(visual_overlays=[{"hazard_id": "water:hazard_0", "offset_m": -0.005}]))
    assert "are not the water hazards []" in w.problems()


@pytest.mark.parametrize("hazard_id", [["water:hazard_0"], {"id": "water:hazard_0"}, None, 7])
def test_a_hazard_id_that_is_not_a_string_is_a_listed_problem_not_a_crash(world, hazard_id):
    world.frames("r1", lambda doc: doc["visual_overlays"][0].update(hazard_id=hazard_id))
    assert "hazard_id is missing or not a string" in world.problems()
    world.frames("r1", lambda doc: doc["visual_overlays"][0].pop("hazard_id"))
    assert "hazard_id is missing or not a string" in world.problems()


def test_the_overlay_must_be_the_water_hazard_not_another_one(world):
    world.frames("r1", lambda doc: doc["visual_overlays"][0].update(hazard_id="bridge:hazard_1"))
    assert "are not the water hazards" in world.problems()


def test_every_water_hazard_needs_an_overlay_and_no_overlay_is_listed_twice(world):
    manifest = Path(world.runs[0]["evidence"]) / "build_manifest.json"
    manifest.write_text(json.dumps({"as_built": {"hazards": [
        {"id": "water:hazard_0", "kind": "water"}, {"id": "water:hazard_2", "kind": "water"}]}}), encoding="utf-8")
    assert "water:hazard_2" in world.problems()
    world.frames("r1", lambda doc: doc["visual_overlays"].append(dict(doc["visual_overlays"][0])))
    assert "are not the water hazards" in world.problems()


@pytest.mark.parametrize("offset", [-0.01, 0.0, None, "-0.005"])
def test_the_overlay_sits_5_mm_below_the_surface(world, offset):
    world.frames("r1", lambda doc: doc["visual_overlays"][0].update(offset_m=offset))
    assert "offset_m is not -0.005" in world.problems()


def test_a_build_manifest_without_hazards_is_a_problem(world):
    (Path(world.runs[0]["evidence"]) / "build_manifest.json").write_text("{}", encoding="utf-8")
    assert "as_built.hazards" in world.problems()


# ---------- the visible text and the leak scan ----------


def test_the_visible_text_needs_every_run_of_the_request(world):
    world.add("r2")
    world.write_inputs()
    world.visible.pop("r2")
    world.write_visible()
    assert "no entry for r2" in world.problems()


@pytest.mark.parametrize("doc,needle", [
    ({"schema": "wp10-visible-text/v0", "runs": {"r1": []}}, "not a wp10-visible-text/v1 file"),
    ({"schema": "wp10-visible-text/v1", "runs": {"r1": [], "zz": []}}, "'zz' is not a run of the request"),
    ({"schema": "wp10-visible-text/v1", "runs": {"r1": "sign"}}, "r1 is not a list of strings"),
])
def test_the_visible_text_file_is_checked(world, doc, needle):
    world.write_inputs()
    world.visible_path.write_text(json.dumps(doc), encoding="utf-8")
    assert needle in world.problems()


def test_scene_text_that_hits_the_leak_scan_is_leak_scan_failed_with_no_hash_and_no_material(world):
    world.add("r2")
    world.visible["r2"] = ["Welcome", "Quincy Examplename was here", "FAIL"]
    report = world.run()
    assert status_of(world, "r2") == ("leak_scan_failed", None) and status_of(world, "r1")[0] == "ok"
    r2 = next(r for r in report["runs"] if r["run_id"] == "r2")
    assert len(r2["leak_hits"]) == 2 and "Quincy Examplename" in r2["leak_hits"][0] and "FAIL (whole word)" in r2["leak_hits"][1]
    assert r2["output_sha256"] is None and not (world.out / "material" / "r2").exists()
    assert report["counts"] == {"runs": 2, "ok": 1, "render_failed": 0, "leak_scan_failed": 1}
    sp.parse_renders(world.output())


def test_scene_text_that_only_contains_a_word_does_not_hit(world):
    world.visible["r1"] = ["compass", "passes", "Evaluate the route", "EXIT"]
    assert world.run()["counts"]["ok"] == 1


def test_the_denylist_file_must_exist(world):
    world.denylist.unlink()
    assert "denylist" in world.problems()


def test_the_default_denylist_is_the_papers(world, monkeypatch):
    seen = []
    monkeypatch.setattr(bf, "leak_rules", lambda path: seen.append(path) or [])
    world.run(denylist=None)
    assert seen == [bf.DENYLIST] and bf.DENYLIST.is_file()


def test_a_hit_in_the_metadata_is_a_bug_and_stops(tmp_path):
    for probe_change in (lambda d: d["format"].update(filename="/SceneLab/clip.mp4"),
                         lambda d: d["streams"][0].update(codec_long_name="verifier")):
        w = World(tmp_path / str(id(probe_change)))
        w.add("r1")
        probe = copy.deepcopy(GOOD_PROBE)
        probe_change(probe)
        w.tools = FakeTools(probe=probe)
        assert "BUG: the metadata, not the scene, hits the leak scan" in w.problems()


def test_a_hit_in_the_exiftool_strings_is_a_bug_and_stops(world):
    world.tools = FakeTools(exif=exif_with({("File", "FileType"): "an eval build"}))
    assert "BUG" in world.problems()
    world.tools = FakeTools(exif=exif_with({("System", "Directory"): "/mnt/scenelab/clips"}))  # an ignored group is scanned
    assert "BUG" in world.problems()


def test_the_output_file_names_pass_the_leak_scan():
    assert bf.leak_hits([(n, n) for n in ir.OUT_FILES.values()], bf.leak_rules(bf.DENYLIST)) == []
    assert list(ir.OUT_FILES) == [k for k, _ in sp.RENDER_FILES]


def test_text_left_in_a_png_after_the_strip_is_found():
    assert ir.png_text(cf.strip_png(A_WITH_METADATA)[0]) == []  # what is left holds no text
    assert ir.png_text(png_with((b"zzZz", b"a hidden sentence"))) == ["a hidden sentence"]


# ---------- strip check ----------


def test_the_strip_check_notices_changed_pixels_and_chunks_that_should_have_gone():
    stripped, removed = cf.strip_png(A_WITH_METADATA)
    assert removed == ["tEXt", "eXIf"] and ir.check_stripped(A_WITH_METADATA, stripped) == []
    assert any("tEXt" in p for p in ir.check_stripped(A_WITH_METADATA, A_WITH_METADATA))
    other = bf.solid_png(1280, 720, 99)
    assert "pixel data (IDAT) changed" in ir.check_stripped(A_WITH_METADATA, other)


# ---------- the clip checks (ffprobe and exiftool documents) ----------


def probe_with(change) -> dict:
    doc = copy.deepcopy(GOOD_PROBE)
    change(doc)
    return doc


def test_the_good_documents_pass():
    assert ir.check_probe(GOOD_PROBE) == [] and ir.check_exif(GOOD_EXIF) == []


@pytest.mark.parametrize("change,needle", [
    (lambda d: d["streams"].append({"codec_type": "audio"}), "exactly one stream"),
    (lambda d: d.update(streams=[]), "exactly one stream"),
    (lambda d: d["streams"][0].update(codec_type="audio"), "codec_type"),
    (lambda d: d["streams"][0].update(codec_name="hevc"), "codec_name"),
    (lambda d: d["streams"][0].update(width=1920), "width"),
    (lambda d: d["streams"][0].update(nb_frames="199"), "nb_frames"),
    (lambda d: d["streams"][0].update(nb_frames="201"), "nb_frames"),
    (lambda d: d["streams"][0].pop("nb_frames"), "nb_frames"),
    (lambda d: d["format"].update(duration="8.1"), "duration"),
    (lambda d: d["format"].update(duration="7.95"), "duration"),
    (lambda d: d["format"].update(nb_streams=2), "nb_streams"),
    (lambda d: d.update(chapters=[{"id": 1}]), "chapters"),
    (lambda d: d.pop("chapters"), "chapters"),
    (lambda d: d.update(programs=[{"program_id": 1}]), "programs"),
    (lambda d: d.pop("programs"), "programs"),
    # format tags: the key set is exactly the three brand tags
    (lambda d: d["format"]["tags"].update(title="Run 3"), "format tags: missing [], not allowed ['title']"),
    (lambda d: d["format"]["tags"].update(creation_time="2026-11-15T00:00:00Z"), "not allowed ['creation_time']"),
    (lambda d: d["format"]["tags"].update(encoder="Lavf61.1.100"), "not allowed ['encoder']"),
    (lambda d: d["format"]["tags"].pop("major_brand"), "format tags: missing ['major_brand']"),
    (lambda d: d["format"].pop("tags"), "format tags"),
    (lambda d: d["format"]["tags"].update(major_brand="mp42"), "wrong value [('major_brand', 'mp42')]"),
    (lambda d: d["format"]["tags"].update({"Major_Brand": "isom"}), "not allowed ['Major_Brand']"),
    # stream tags: exactly language, handler_name, vendor_id, encoder with these values
    (lambda d: d["streams"][0]["tags"].update(title="Run 3"), "stream tags: missing [], not allowed ['title']"),
    (lambda d: d["streams"][0]["tags"].update(creation_time="2026-11-15T00:00:00Z"), "not allowed ['creation_time']"),
    (lambda d: d["streams"][0]["tags"].update(comment="x"), "not allowed ['comment']"),
    (lambda d: d["streams"][0]["tags"].update(unknown_tag=None), "not allowed ['unknown_tag']"),
    (lambda d: d["streams"][0]["tags"].pop("encoder"), "stream tags: missing ['encoder']"),
    (lambda d: d["streams"][0].pop("tags"), "stream tags"),
    (lambda d: d["streams"][0]["tags"].update(encoder="Lavc61.3.100 libx264"), "wrong value [('encoder', 'Lavc61.3.100"),
    (lambda d: d["streams"][0]["tags"].update(encoder="Lavc\u00a0libx264"), "wrong value [('encoder'"),
    (lambda d: d["streams"][0]["tags"].update(handler_name="VideoHandler "), "wrong value [('handler_name'"),
    (lambda d: d["streams"][0]["tags"].update(handler_name="videohandler"), "wrong value [('handler_name'"),
    (lambda d: d["streams"][0]["tags"].update(language=None), "wrong value [('language', None)]"),
    (lambda d: d["streams"][0]["tags"].update(vendor_id="[0][0][0]"), "wrong value [('vendor_id'"),
])
def test_ffprobe_checks(change, needle):
    assert needle in "\n".join(ir.check_probe(probe_with(change)))


def test_a_duration_inside_the_tolerance_passes():
    assert ir.check_probe(probe_with(lambda d: d["format"].update(duration="8.039"))) == []


def test_ffprobe_output_with_a_repeated_key_is_refused():
    tools = ir.Toolchain(Path("/x/ffmpeg"), Path("/x/ffprobe"), Path("/x/exiftool"))
    tools._run = lambda argv, cwd=None: '{"streams": [], "format": {"tags": {"encoder": "a", "encoder": "b"}}}'
    with pytest.raises(ir.IntakeError, match="duplicate key 'encoder'"):
        tools.probe(Path("/out/clip.mp4"))


@pytest.mark.parametrize("changes,needle", [
    ({("UserData", "Title"): "x"}, "[UserData] Title = 'x' is not on the D3 list"),
    ({("ItemList", "Encoder"): "Lavf61.1.100"}, "[ItemList] Encoder"),
    ({("XMP", "Creator"): "x"}, "[XMP] Creator"),
    ({("Exif", "Make"): "x"}, "[Exif] Make"),
    ({("Keys", "Title"): "x"}, "[Keys] Title"),
    ({("Track2", "HandlerType"): "Audio Track"}, "[Track2] HandlerType"),
    ({("QuickTime", "Title"): "x"}, "[QuickTime] Title"),
    ({("QuickTime", "CreationTime"): "2026-11-15"}, "[QuickTime] CreationTime"),
    ({("Track1", "Comment"): "x"}, "[Track1] Comment"),
    ({("Track1", "Handlerdescription"): "x"}, "[Track1] Handlerdescription"),  # tag names are case-sensitive
    ({("File", "FileSize"): "1 kB"}, "[File] FileSize"),  # a file-group tag that is not on the list
    ({("QuickTime", "CreateDate"): "2026:11:15 10:00:00"}, "[QuickTime] CreateDate = '2026:11:15 10:00:00', expected '0000"),
    ({("QuickTime", "ModifyDate"): "2026:11:15 10:00:00"}, "ModifyDate"),
    ({("Track1", "TrackCreateDate"): "2026:11:15 10:00:00"}, "TrackCreateDate"),
    ({("Track1", "TrackModifyDate"): "2026:11:15 10:00:00"}, "TrackModifyDate"),
    ({("Track1", "MediaCreateDate"): "2026:11:15 10:00:00"}, "MediaCreateDate"),
    ({("Track1", "MediaModifyDate"): "2026:11:15 10:00:00"}, "MediaModifyDate"),
    ({("Track1", "MediaModifyDate"): "0000:00:00 00:00:00 "}, "MediaModifyDate"),  # a trailing space is a different value
    ({("Track1", "CompressorName"): "Lavc61.3.100 libx264"}, "[Track1] CompressorName = 'Lavc61.3.100 libx264'"),
    ({("Track1", "CompressorName"): "Lavc\u00a0libx264"}, "CompressorName"),
    ({("Track1", "CompressorName"): None}, "[Track1] CompressorName is missing"),  # what a -c copy remux does
    ({("Track1", "HandlerDescription"): "VideoHandler "}, "HandlerDescription"),
    ({("Track1", "HandlerDescription"): None}, "[Track1] HandlerDescription is missing"),
    ({("Track1", "MediaLanguageCode"): "eng"}, "MediaLanguageCode"),
    ({("Track1", "CompressorID"): "hvc1"}, "CompressorID"),
    ({("Track1", "HandlerType"): "Audio Track"}, "[Track1] HandlerType"),
    ({("QuickTime", "HandlerType"): "Video Track"}, "[QuickTime] HandlerType"),
    ({("QuickTime", "HandlerVendorID"): "Canon"}, "HandlerVendorID"),
    ({("QuickTime", "MajorBrand"): "MP4 Base Media v1 [ISO 14496-12:2003]"}, "MajorBrand"),  # the letter O, not zero
    ({("QuickTime", "MinorVersion"): "0.2.1"}, "MinorVersion"),
    ({("QuickTime", "CompatibleBrands"): "isom,iso2,avc1,mp41"}, "CompatibleBrands"),
    ({("QuickTime", "CompatibleBrands"): None}, "[QuickTime] CompatibleBrands is missing"),
])
def test_exiftool_checks(changes, needle):
    assert needle in "\n".join(ir.check_exif(exif_with(changes)))


def test_exiftool_values_of_the_structure_tags_are_not_checked_and_the_ignored_groups_are_not_either():
    changes = {("Track1", "ImageWidth"): "anything", ("Composite", "Megapixels"): "0.1", ("System", "FileSize"): "1 GB",
               ("System", "Extra"): "x", ("ExifTool", "Warning"): "w", ("File", "MIMEType"): "video/other"}
    assert ir.check_exif(exif_with(changes)) == []


def test_the_exiftool_text_is_parsed_line_by_line_and_the_value_is_not_stripped():
    rows, problems = ir.parse_exif("[File]          FileType                        : MP4  \n[QuickTime] A : x : y\n")
    assert problems == [] and rows == {("File", "FileType"): "MP4  ", ("QuickTime", "A"): "x : y"}
    for text, needle in [("", "no output"), (GOOD_EXIF.rstrip("\n"), "does not end with a newline"),
                         ("not a tag line\n", "is not [group] tag : value"),
                         ("[File] FileType:MP4\n", "is not [group] tag : value"),
                         ("[File] FileType : MP4\n\n", "is not [group] tag : value"),  # a blank line
                         ("[Fi le] FileType : MP4\n", "is not [group] tag : value"),
                         ("[File] FileType : MP4\n[File] FileType : MP4\n", "[File] FileType is listed twice")]:
        assert needle in "\n".join(ir.parse_exif(text)[1]), text
    assert any("is not [group] tag : value" in p for p in ir.check_exif(GOOD_EXIF + "garbage\n"))


def test_a_failing_clip_check_is_a_structure_problem_not_leak_scan_failed(world):
    world.tools = FakeTools(probe=probe_with(lambda d: d["format"]["tags"].update(title="x")))
    assert "r1: clip.mp4: ffprobe: format tags: missing [], not allowed ['title']" in world.problems()
    world.tools = FakeTools(exif=exif_with({("UserData", "Title"): "x"}))
    assert "r1: clip.mp4: exiftool: [UserData] Title" in world.problems()


def test_ffprobe_and_exiftool_are_run_as_d3_says_on_the_bare_name_in_the_clips_directory():
    calls = []
    tools = ir.Toolchain(Path("/x/ffmpeg"), Path("/x/ffprobe"), Path("/x/exiftool"))
    tools._run = lambda argv, cwd=None: calls.append((list(argv), cwd)) or ("{}" if "ffprobe" in argv[0] else "")
    tools.probe(Path("/out/material/r1/clip.mp4"))
    tools.exif(Path("/out/material/r1/clip.mp4"))
    assert calls == [
        (["/x/ffprobe", "-v", "error", "-show_format", "-show_streams", "-show_chapters", "-show_programs", "-of", "json",
          "clip.mp4"], Path("/out/material/r1")),
        (["/usr/bin/perl", "/x/exiftool", "-a", "-G1", "-s", "clip.mp4"], Path("/out/material/r1"))]


def test_the_tool_info_records_the_perl_interpreter_with_version_and_sha256(tmp_path):
    exes = {n: tmp_path / n for n in ("ffmpeg", "ffprobe", "exiftool")}
    for n, path in exes.items():
        path.write_bytes(n.encode())
    tools = ir.Toolchain(exes["ffmpeg"], exes["ffprobe"], exes["exiftool"])

    def run(argv, cwd=None):
        return {"-version": f"{Path(argv[0]).name} version 7\nmore\n", "-ver": "13.63\n", "-v": "\nThis is perl 5, version 40\n\nmore\n"}[argv[-1]]

    tools._run = run
    info = tools.info()
    assert info["ffmpeg"] == {"path": str(exes["ffmpeg"]), "version": "ffmpeg version 7", "sha256": sha(b"ffmpeg")}
    assert info["exiftool"]["version"] == "13.63" and info["exiftool"]["sha256"] == sha(b"exiftool")
    assert info["exiftool"]["interpreter"] == {"path": "/usr/bin/perl", "version": "This is perl 5, version 40",
                                              "sha256": sha(Path("/usr/bin/perl").read_bytes())}


def test_the_ffmpeg_options_are_the_section_2_options_with_the_input_rate_and_the_encoder(tmp_path):
    seen = {}
    tools = ir.Toolchain(Path("/x/ffmpeg"), Path("/x/ffprobe"), Path("/x/exiftool"))
    tools._run = lambda argv, cwd=None: seen.setdefault("argv", argv)
    tools.encode(Path("/raw/clip/frame_%04d.png"), Path("/out/clip.mp4"))
    argv = seen["argv"]
    assert argv[argv.index("-framerate"):] == [
        "-framerate", "25", "-i", "/raw/clip/frame_%04d.png", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-map_metadata", "-1", "-map_chapters", "-1", "-fflags", "+bitexact", "-flags:v", "+bitexact", "-an",
        "/out/clip.mp4"]


# ---------- W10-2: the verdict files of the evidence are never opened ----------

VERDICT_FILES = ("summary.json", "metrics.json", "safety_events.jsonl", "playmode-results.xml", "playmode.log",
                 "episode_receipt.json", "build_receipt.json", "humanoid_audit_summary.json")


def test_the_verdict_files_of_an_evidence_directory_are_never_opened(world, monkeypatch):
    evidence = Path(world.runs[0]["evidence"])
    for name in VERDICT_FILES:
        (evidence / name).write_bytes(b"\x00\xff garbage {")
        (evidence / name).chmod(0)  # unreadable for anyone but root ...
    opened = []
    real_open = io.open

    def guard(file, *args, **kwargs):  # ... and a tripwire for root: no open of these names, whatever the route
        opened.append(Path(str(file)).name)
        if Path(str(file)).name in VERDICT_FILES:
            raise AssertionError(f"opened {file}")
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(io, "open", guard)
    monkeypatch.setattr(builtins, "open", guard)
    try:
        assert world.run()["counts"]["ok"] == 1
    finally:
        for name in VERDICT_FILES:
            (evidence / name).chmod(0o600)
    assert "build_manifest.json" in opened and not set(opened) & set(VERDICT_FILES)


# ---------- the clip frames are hashed again right before the encode ----------


def test_a_clip_frame_changed_after_the_check_is_caught_before_the_encode(world, monkeypatch):
    original = cf.strip_png

    def strip_then_tamper(data):  # the stills are stripped first; this runs between the check and the encode
        (world.raw / "r1" / "clip" / "frame_0050.png").write_bytes(bf.solid_png(1280, 720, 3))
        return original(data)

    monkeypatch.setattr(cf, "strip_png", strip_then_tamper)
    assert "r1: the clip frames changed since they were checked" in world.problems()
    assert world.tools.encoded == []


# ---------- provenance: the registered deviation file ----------


def test_the_deviations_file_must_be_readable_and_be_the_one_with_d3(world):
    world.deviations.write_text("## D2 only\n", encoding="utf-8")
    assert "does not mention D3" in world.problems()
    world.deviations.unlink()
    assert "cannot be read" in world.problems()


def test_the_default_deviations_file_is_the_registered_one():
    assert ir.DEVIATIONS == Path("/mnt/cold/scenelab-isarc27/v4/registration/WP10-expert-DEVIATIONS.md")


# ---------- inputs and outputs ----------


def test_the_output_directory_must_be_new(world):
    world.out.mkdir()
    (world.out / "keep.txt").write_text("mine", encoding="utf-8")
    with pytest.raises(ir.IntakeError, match="already exists"):
        world.run()
    assert (world.out / "keep.txt").read_text(encoding="utf-8") == "mine"
    assert not list(world.root.glob(".out.*"))


def test_nothing_is_left_when_a_run_stops_after_the_first_run_was_written(world):
    world.add("r2")
    world.tools = FakeTools()
    original = world.tools.exif
    calls = []

    def exif(clip):
        calls.append(clip)
        return original(clip) if len(calls) == 1 else exif_with({("UserData", "Title"): "x"})

    world.tools.exif = exif
    assert "r2: clip.mp4" in world.problems()
    assert len(calls) == 2


def test_the_partial_must_be_the_one_the_request_was_made_for(world):
    world.write_inputs()
    world.request_doc["renders_partial_sha256"] = "0" * 64
    world.write_request()
    assert "renders_partial_sha256" in world.problems()


def test_the_partial_must_still_be_unfilled(world):
    world.write_inputs()
    doc = json.loads(world.partial_text)
    next(r for r in doc["rows"] if r["run_id"] == "r1")["render_status"] = "render_failed"
    world.partial.write_text(dumps(doc), encoding="utf-8")
    world.request_doc["renders_partial_sha256"] = sha(world.partial.read_bytes())
    world.write_request()
    assert "already has a render_status" in world.problems()


def test_a_partial_that_cannot_be_refilled_byte_for_byte_is_refused(world):
    world.write_inputs()
    world.partial.write_text(json.dumps(json.loads(world.partial_text)), encoding="utf-8")
    world.request_doc["renders_partial_sha256"] = sha(world.partial.read_bytes())
    world.write_request()
    assert "cannot be refilled" in world.problems()


def test_the_request_and_the_partial_must_agree(world):
    world.write_inputs()
    world.request_doc["entries"][0]["t_star_s"] = 18.5
    world.write_request()
    assert "differ between the request and the partial" in world.problems()


def test_the_request_window_must_be_clip_window_of_its_t_star(world):
    world.write_inputs()
    world.request_doc["entries"][0]["window_start_s"] = 13.28
    world.request_doc["entries"][0]["window_end_s"] = 21.28
    world.write_request()
    assert "clip_window" in world.problems()


def test_a_request_run_without_a_partial_row_or_the_other_way_round(world):
    world.write_inputs()
    world.request_doc["entries"][0]["run_id"] = "r9"
    world.write_request()
    text = world.problems()
    assert "r9: no partial row with an execution" in text


def test_a_partial_row_with_an_execution_that_the_request_does_not_list_is_refused(world):
    world.add("r2")
    world.write_inputs()
    world.request_doc["entries"].pop()
    world.partial_text = world.partial_text  # the partial is unchanged
    world.write_request()
    assert "not the request's entries" in world.problems()


def test_an_episode_too_short_entry_is_not_handled(world):
    world.write_inputs()
    world.request_doc["entries"][0]["flags"] = ["episode_too_short"]
    world.write_request()
    assert "episode_too_short" in world.problems()


def test_the_request_is_read_for_its_own_fields_only(world):
    world.write_inputs()
    world.request_doc["entries"][0].pop("diagnostics")
    world.request_doc["entries"][0]["evidence_sha256"] = {"summary.json": "x"}
    world.write_request()
    assert world.run()["counts"]["ok"] == 1


def test_tools_are_given_by_absolute_path(capsys):
    assert ir.main(["build", "--request", "a", "--partial", "b", "--raw-dir", "c", "--out-dir", "d",
                    "--visible-text", "e", "--ffmpeg", "ffmpeg", "--ffprobe", "/x/ffprobe", "--exiftool", "/x/e"]) == 1
    assert "absolute path" in capsys.readouterr().err


def test_main_prints_every_problem_and_exits_1(world, capsys, monkeypatch):
    world.add("r2")
    (world.raw / "r1" / "clip" / "frame_0000.png").unlink()
    (world.raw / "r2" / "clip" / "frame_0001.png").unlink()
    world.write_inputs()
    exe = world.root / "tool"
    exe.write_text("", encoding="utf-8")
    argv = ["build", "--request", str(world.request), "--partial", str(world.partial), "--raw-dir", str(world.raw),
            "--out-dir", str(world.out), "--visible-text", str(world.visible_path), "--ffmpeg", str(exe),
            "--ffprobe", str(exe), "--exiftool", str(exe), "--denylist", str(world.denylist),
            "--deviations", str(world.deviations)]
    assert ir.main(argv) == 1
    err = capsys.readouterr().err
    assert "PROBLEM r1: clip/" in err and "PROBLEM r2: clip/" in err and "2 problem(s): nothing written" in err
    assert not world.out.exists()


# ---------- end to end with the real tools ----------


def real_tools() -> ir.Toolchain:
    return ir.Toolchain(Path(os.environ["WP10_FFMPEG"]), Path(os.environ["WP10_FFPROBE"]), Path(os.environ["WP10_EXIFTOOL"]))


@NEEDS_TOOLS
def test_a_200_frame_fake_clip_is_encoded_and_passes_the_ffprobe_and_exiftool_checks(world):
    world.tools = real_tools()
    report = world.run()
    clip = world.out / "material" / "r1" / "clip.mp4"
    assert report["counts"]["ok"] == 1 and report["runs"][0]["clip"]["frames"] == 200
    tools = world.tools
    assert ir.check_probe(tools.probe(clip)) == [] and ir.check_exif(tools.exif(clip)) == []
    assert report["tools"]["ffmpeg"]["version"].startswith("ffmpeg version") and report["tools"]["exiftool"]["version"]
    perl = report["tools"]["exiftool"]["interpreter"]
    assert perl["path"] == "/usr/bin/perl" and perl["version"].startswith("This is perl") and len(perl["sha256"]) == 64


@NEEDS_TOOLS
def test_a_remuxed_or_tagged_clip_is_rejected_by_the_whitelists(world, tmp_path):
    """A -c copy remux (it adds the format encoder Lavf61.x) or a tagged copy is refused by the exact key sets (D3)."""
    world.tools = real_tools()
    world.run()
    tools, clip = world.tools, world.out / "material" / "r1" / "clip.mp4"
    work = tmp_path / "remux"
    work.mkdir()
    remuxed, tagged = work / "remuxed.mp4", work / "tagged.mp4"

    def ffmpeg(*args):
        tools._run([str(tools.ffmpeg), "-nostdin", "-loglevel", "error", "-i", str(clip), *args], cwd=work)

    ffmpeg("-c", "copy", remuxed.name)
    assert any("format tags" in p and "not allowed ['encoder']" in p for p in ir.check_probe(tools.probe(remuxed)))
    assert any("[ItemList] Encoder = 'Lavf" in p for p in ir.check_exif(tools.exif(remuxed)))
    ffmpeg("-c", "copy", "-metadata", "title=Run 3", "-metadata:s:v:0", "comment=x", tagged.name)
    assert any("'title'" in p for p in ir.check_probe(tools.probe(tagged)))
    assert any("Title" in p for p in ir.check_exif(tools.exif(tagged)))
    assert ir.check_probe(tools.probe(clip)) == [] and ir.check_exif(tools.exif(clip)) == []


@NEEDS_TOOLS
@pytest.mark.skipif(not ((COLD / "renders-trial-4" / "round-2").is_dir() and ir.DEVIATIONS.is_file()),
                    reason="the Video lane's samples or the registered deviations file are not on this machine")
def test_the_three_real_samples_of_the_fourth_round_pass_read_only(tmp_path):
    raw = COLD / "renders-trial-4" / "round-2"
    vt = tmp_path / "visible.json"
    vt.write_text(json.dumps({"schema": "wp10-visible-text/v1", "runs": {r: [] for r in REAL_RUNS}}), encoding="utf-8")
    before = {p: p.stat().st_mtime_ns for r in REAL_RUNS for p in (raw / r).iterdir()}
    out = tmp_path / "out"
    report = ir.intake(request=COLD / "render-request" / "wp10_render_request.json",
                       partial=COLD / "render-request" / "wp10_renders_partial.json", raw_dir=raw, out_dir=out,
                       visible_text=vt, tools=real_tools(), only=list(REAL_RUNS))
    assert report["counts"] == {"runs": 3, "ok": 3, "render_failed": 0, "leak_scan_failed": 0}
    assert report["deviations"]["sha256"] == sha(ir.DEVIATIONS.read_bytes()) and report["deviations"]["rule"] == ir.RULE_ID
    rows = {r["run_id"]: r for r in json.loads((out / "wp10_renders.json").read_text(encoding="utf-8"))["rows"]}
    for run_id in REAL_RUNS:
        assert rows[run_id]["render_status"] == "ok"
        assert rows[run_id]["render_sha256"] == {
            k: sha((out / "material" / run_id / n).read_bytes()) for k, n in ir.OUT_FILES.items()}
    assert all(r["render_status"] is None for rid, r in rows.items() if rid not in REAL_RUNS)  # --only: the rest stays null
    assert before == {p: p.stat().st_mtime_ns for r in REAL_RUNS for p in (raw / r).iterdir()}
