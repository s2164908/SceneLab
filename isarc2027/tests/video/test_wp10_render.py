"""video.wp10_render: the WP10 driver (plan, run), the replay check (compare) and the brightness tool.

Nothing here launches Unity, runs the real lockrun, takes the worker lock or writes under /mnt/cold or
/data: the launcher is a fake that writes what replay_v3 would leave under ``--out``, the roots,
worktrees and evidence prefixes are tmp dirs, and ``VIDEO_ROOT`` is a tmp dir. The real render
request and one real archived telemetry/contacts pair are READ (only) where they exist.
"""

import hashlib
import io
import json
import os
import re
import shutil
import signal
import sys
import threading
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pytest

from video import preflight, wp10_render
from video.wp10_render import Source

SEALED = re.compile(
    r"pass|outcome|verdict|match|status|predicate|compile_fidelity|control_|majority", re.IGNORECASE
)
REAL_REQUEST = Path("/mnt/cold/scenelab-isarc27/v4/wp10/render-request/wp10_render_request.json")
REAL_REQUEST_SHA256 = "af25fb8d5c4f0cb9f8766d0be35171cacd76d7369ca9ab49d497baefad3f3d26"
REAL_EVIDENCE = Path(
    "/data/scenelab-stage31/runs/benchmark/runs/s31-066b0a5f7926a98dfccb/evidence/execution-0"
)
SIZE = (16, 9)

# --- the one audit hook: every file a test opens while ``OPENED`` is recording -----------------
OPENED: list[str] = []
_RECORDING = [False]


def _audit(event, args):
    """Files opened for reading (the fake launcher's writes and Python's own imports are not reads
    of evidence)."""
    if not _RECORDING[0] or event != "open" or not args or not isinstance(args[0], (str, bytes, Path)):
        return
    path, mode, flags = (list(args) + [None, None])[:3]
    if isinstance(mode, str):
        reading = not set(mode) & set("wax+")
    else:
        reading = isinstance(flags, int) and flags & os.O_ACCMODE == os.O_RDONLY
    name = os.fsdecode(path)
    if reading and not name.endswith((".py", ".pyc", ".so", ".pth")):
        OPENED.append(name)


sys.addaudithook(_audit)


@pytest.fixture
def opened():
    OPENED.clear()
    _RECORDING[0] = True
    yield OPENED
    _RECORDING[0] = False


# --- frames and evidence ------------------------------------------------------------------------
_PNG_CACHE: dict[tuple[int, tuple[int, int]], bytes] = {}


def png(k, size=SIZE):
    """A small PNG whose colour encodes ``k`` (distinct bytes per capture index)."""
    key = (k, size)
    if key not in _PNG_CACHE:
        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", size, (k % 256, (k // 256) * 40, 90)).save(buffer, format="PNG")
        _PNG_CACHE[key] = buffer.getvalue()
    return _PNG_CACHE[key]


ACTORS = (
    "frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state\n"
    "1,-2,ground,pad,support,0,-0.05,0,0,0,0,0,0,0,active\n"
    "1,-2,jackal,jackal_chassis,dynamic_actor,1.206416,0.1555,1.396423,0,0,0,0,0,0,active\n"
    "2,0.02,ground,pad,support,0,-0.05,0,0,0,0,0,0,0,active\n"
    "2,0.02,jackal,jackal_chassis,dynamic_actor,1.206416,0.1555,1.396423,0,0,0,0,0,0,active\n"
)
ROTATIONS = (
    "frame,t,actor_id,part_id,qx,qy,qz,qw\n"
    "1,-2,ground,pad,0,0,0,1\n"
    "1,-2,jackal,jackal_chassis,0,-0.00541,0,0.99999\n"
    "2,0.02,ground,pad,0,0,0,1\n"
    "2,0.02,jackal,jackal_chassis,0,-0.00541,0,0.99999\n"
)


def t_text(k):
    """The text the telemetry writes for capture time t_k = (k + 1) x 0.04 s (up to six decimals, no trailing zeros)."""
    return format((Decimal(k + 1) * Decimal("0.04")).normalize(), "f")


JACKAL_POSE = (1.206416, 0.1555, 1.396423)
JACKAL_ROTATION = (0, -0.00541, 0, 0.99999)


def grid_actors(moves=None, skip=None, pre_roll=True, extra=()):
    """actors.csv with a row for every part at the pre-roll time -2 and every capture time t_k (k = 0..749), the
    jackal still at JACKAL_POSE; ``moves[k]`` is another (x, y, z) at t_k, ``skip`` a set of (part_id, k) left out;
    ``extra`` more (actor_id, part_id) dynamic actors standing still (a humanoid's torso, a pedestrian's body)."""
    rows = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    times = ([("-2", None)] if pre_roll else []) + [(t_text(k), k) for k in range(750)]
    for frame, (t, k) in enumerate(times, 1):
        x, y, z = (moves or {}).get(k, JACKAL_POSE)
        parts = [("ground", "pad", "support", (0, -0.05, 0)), ("jackal", "jackal_chassis", "dynamic_actor", (x, y, z))]
        parts += [(actor, part, "dynamic_actor", (0.5, 1.0, 2.0)) for actor, part in extra]
        for actor, part, role, pose in parts:
            if (part, k) not in (skip or ()):
                rows.append(f"{frame},{t},{actor},{part},{role},{pose[0]},{pose[1]},{pose[2]},0,0,0,0,0,0,active")
    return "\n".join(rows) + "\n"


def grid_rotations(moves=None, skip=None, pre_roll=True, extra=()):
    """rotations.csv for the same grid; ``moves[k]`` is another (qx, qy, qz, qw) of the jackal at t_k."""
    rows = ["frame,t,actor_id,part_id,qx,qy,qz,qw"]
    times = ([("-2", None)] if pre_roll else []) + [(t_text(k), k) for k in range(750)]
    for frame, (t, k) in enumerate(times, 1):
        q = (moves or {}).get(k, JACKAL_ROTATION)
        parts = [("ground", "pad", (0, 0, 0, 1)), ("jackal", "jackal_chassis", q)]
        parts += [(actor, part, (0, 0, 0, 1)) for actor, part in extra]
        for actor, part, rotation in parts:
            if (part, k) not in (skip or ()):
                rows.append(f"{frame},{t},{actor},{part},{','.join(map(str, rotation))}")
    return "\n".join(rows) + "\n"


GRID_ACTORS = grid_actors()
GRID_ROTATIONS = grid_rotations()


def contact(event, t, a, pa, b, pb, **extra):
    row = {"type": "contact", "event": event, "t": t, "actor_a": a, "part_a": pa, "actor_b": b, "part_b": pb}
    row.update(extra)
    return json.dumps(row)


CONTACTS = "\n".join(
    [
        '{"type":"header","schema_version":"stage31-contacts/v1","seed":7}',
        contact("begin", 0.46, "ball", "ball", "ground", "pad"),
        contact("begin", 0.46, "ground", "pad", "ball", "ball"),
        contact("end", 0.5, "ball", "ball", "ground", "pad"),
        contact("begin", 1.2, "jackal", "wheel_l", "ground", "pad"),
        contact("begin", 1.2, "jackal", "wheel_r", "ground", "pad"),
        contact("persist", 30, "jackal", "wheel_l", "ground", "pad", at_episode_end=True),
    ]
) + "\n"
PREROLL = (
    '{"type":"header","schema_version":"stage31-preroll-contacts/v1","seed":7}\n'
    '{"type":"preroll_begin","t":-1.5,"actor_a":"box","part_a":"body","collider_a":"c","actor_b":"ground",'
    '"part_b":"pad","collider_b":"g","relative_normal_speed_mps":0.1,"impulse":0}\n'
)


# as_built: a water polygon (drawn, Round 4), a hazard kind without a polygon (skipped), a goal point
MANIFEST = {
    "as_built": {
        "hazards": [
            {"id": "h0", "kind": "water", "polygon": [[-2, 3], [2, 3], [2, 5], [-2, 5]], "surface_y_m": 0.0},
            {"id": "h1", "kind": "vehicle_path", "declared_path": [[0, 0], [0, 9]]},
        ],
        "goal_point": [0, 6],
    }
}
# the box of ACTORS (only frame 2's jackal is a dynamic_actor at t >= 0) and MANIFEST: x -2..2 -> -3..3,
# z 1.396423..6 -> 0.396423..7, y 0..0.1555
BOX = "top=0,0.07775,3.6982115,6,0.1555,6.603577"


def write_evidence(
    directory, *, actors=ACTORS, rotations=ROTATIONS, contacts=CONTACTS, preroll=PREROLL, seed=7, manifest=MANIFEST
):
    (directory / "telemetry").mkdir(parents=True, exist_ok=True)
    if manifest is not None:
        (directory / "build_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (directory / "telemetry" / "actors.csv").write_text(actors, encoding="utf-8")
    (directory / "telemetry" / "rotations.csv").write_text(rotations, encoding="utf-8")
    (directory / "contacts.jsonl").write_text(contacts, encoding="utf-8")
    (directory / "preroll_contacts.jsonl").write_text(preroll, encoding="utf-8")
    (directory / "job.json").write_text(json.dumps({"seed": seed, "goal": {"expected_outcome": "x"}}), encoding="utf-8")
    # verdict-bearing files the driver must never open
    for name in ("summary.json", "safety_events.jsonl", "metrics.json", "playmode.log"):
        (directory / name).write_text('{"passed": true, "outcome_code": "PLACED"}\n', encoding="utf-8")
    return directory


# --- a tmp world: VIDEO_ROOT, sources, request ----------------------------------------------------
def git(root, *args):
    import subprocess

    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(root), "GIT_CONFIG_NOSYSTEM": "1"}
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, env=env, check=True)
    return done.stdout.strip()


def make_repo(path):
    """A git repository with one commit of a stand-in capture file."""
    git(path, "init", "-q")
    (path / "DemoFrameCaptureV3.cs").write_text("// capture\n", encoding="utf-8")
    git(path, "add", "DemoFrameCaptureV3.cs")
    git(path, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "capture")



LAYERS = ["humanoid", "pedestrian", "gear_humanoid", "gear_pedestrian"]  # the default of ``--redress``
HUMANOID = (("humanoid", "torso"), ("humanoid", "pelvis"))
PEDESTRIAN = (("pedestrian", "body"),)
HUMANOID_SENTENCE = (  # the controller's sentences, written here independently of the module
    "The simulator's placeholder humanoid is drawn as a display-only articulated mannequin (Unity Starter Assets A02) "
    "posed from its 15 physics links each frame; its collision shapes and poses are those of the simulation."
)
PEDESTRIAN_SENTENCE = (
    "The scripted pedestrian is drawn as a display-only mannequin (Unity Starter Assets A02) whose root position and "
    "heading follow the archived telemetry each frame; its walking limb motion is added for display and is not simulated."
)


def kinds_evidence(*extra):
    """The ``add`` keywords of a run whose telemetry has the given extra (actor_id, part_id) parts."""
    return {"actors": grid_actors(extra=extra), "rotations": grid_rotations(extra=extra)}


class World:
    def __init__(self, tmp_path, monkeypatch):
        self.tmp = tmp_path
        root = tmp_path / "video"
        (root / "raw" / "wp10").mkdir(parents=True)
        monkeypatch.setattr(preflight, "VIDEO_ROOT", str(root))
        self.raw = root / "raw" / "wp10"
        self.deliver = tmp_path / "v4" / "wp10" / "renders-raw"
        self.sources = tuple(
            Source(
                name=name,
                prefix=str(tmp_path / "archive" / name) + "/",
                population=population,
                worktree=(worktree := self._worktree(f"wp10-{name}", git=True)),
                base=base,
                frozen=self._worktree(f"frozen-{name}"),
                pin=git(worktree, "rev-parse", "HEAD"),
            )
            for name, population, base in (
                ("benchmark", "old_run", "a" * 40),
                ("site", "old_run", "b" * 40),
                ("parent", "wp1_parent", "c" * 40),
            )
        )
        # Round 7: the redress sources (the same evidence prefixes, the WP1 parents' included: the v4 base has a redress
        # worktree of its own, but its frozen worktree is the archived one), each with its own capture worktree (the redress
        # tip is ``base``) and the apply record of its redress
        self.redress_sources = tuple(
            Source(
                name=name,
                prefix=str(tmp_path / "archive" / name) + "/",
                population=population,
                worktree=(worktree := self._worktree(f"wp10-redress-{name}", git=True)),
                base=base,
                frozen=self._worktree(f"redress-frozen-{name}"),
                pin=git(worktree, "rev-parse", "HEAD"),
                redress_record=self._record(f"apply-{name}.json", name, origin),
                frozen_redressed=origin is None,
            )
            for name, population, base, origin in (
                ("benchmark", "old_run", "d" * 40, None), ("site", "old_run", "e" * 40, None),
                ("parent", "wp1_parent", "f" * 40, "computed"),
            )
        )
        self.redress_raw = root / "raw" / "wp10-redress"
        self.redress_deliver = tmp_path / "v4" / "wp10" / "renders-redress"
        self.entries = []

    def _record(self, name, source="benchmark", origin=None):
        """An apply record: handed to replay_v3, the driver reads only ``template_sha256`` of it (frames.json
        ``redress_template``); ``origin`` is what the v4 record says of how its template was made."""
        path = self.tmp / "apply" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        template = {"base": f"{source}-base".ljust(64, "0"), "redress": f"{source}-redress".ljust(64, "1")}
        path.write_text(json.dumps({"template_sha256": {**template, **({"origin": "x"} if origin else {})}}), encoding="utf-8")
        return path

    def _worktree(self, name, git=False):
        """A worktree with a venv python; a capture worktree is a git repository whose HEAD is its pin
        (the venv is untracked, as in the real worktrees)."""
        path = self.tmp / "old" / name
        (path / ".venv" / "bin").mkdir(parents=True)
        (path / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
        if git:
            make_repo(path)
        return path

    def add(self, run_id, source="benchmark", *, t_star="15.0", ws="10.0", index=0, seed=7, **evidence):
        base = self.tmp / "archive" / source
        if source == "parent":
            evidence_dir = base / "batch1" / "raw-parents" / f"parent__{run_id}" / "s11-l1"
        else:
            evidence_dir = base / "runs" / run_id / "evidence" / f"execution-{index}"
            evidence_dir.parent.parent.mkdir(parents=True, exist_ok=True)
            (evidence_dir.parent.parent / "record.json").write_text('{"executions": []}', encoding="utf-8")
        write_evidence(evidence_dir, seed=seed, **{"actors": GRID_ACTORS, "rotations": GRID_ROTATIONS, **evidence})
        job_sha = hashlib.sha256((evidence_dir / "job.json").read_bytes()).hexdigest()
        self.entries.append(
            {
                "run_id": run_id,
                "population": "wp1_parent" if source == "parent" else "old_run",
                "task_id": "s31-c1",
                "seed": 11,
                "capability": 1,
                "evidence_dir": str(evidence_dir),
                "execution_role": "gen0" if source == "parent" else "selected",
                "execution_index": index,
                "t_star_s": f"@{t_star}@",
                "window_start_s": f"@{ws}@",
                "window_end_s": f"@{Decimal(ws) + 8}@",
                "window_shift_s": 0.0,
                "episode_start_s": 0.0,
                "episode_end_s": 30.0,
                "flags": [],
                "evidence_sha256": {"job.json": job_sha},
            }
        )
        return evidence_dir

    def request(self):
        """The request file (decimals written as given) and its sha256."""
        text = json.dumps({"schema": "wp10-render-request/v1", "entries": self.entries}, indent=1)
        text = re.sub(r'"@([-0-9.]+)@"', r"\1", text)
        path = self.tmp / "request.json"
        path.write_text(text, encoding="utf-8")
        return path, hashlib.sha256(text.encode("utf-8")).hexdigest()

    def plan(self, top_first_index=0):
        path, sha = self.request()
        doc = wp10_render.read_request(path, sha)
        return wp10_render.build_plan(doc, top_first_index, self.sources)

    def redress_plan(self, layers=LAYERS, top_first_index=0):
        """``plan_redress`` of the request on the redress sources: its dict (entries, no_redress_base, not_redress)."""
        path, sha = self.request()
        doc = wp10_render.read_request(path, sha)
        return wp10_render.plan_redress(doc, top_first_index, layers, self.redress_sources, self.sources)


@pytest.fixture
def world(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


# --- a fake launcher: what replay_v3 would leave under --out -----------------------------------------
def replay_args(argv):
    """The replay_v3 part of a lockrun argv (after ``--``)."""
    return argv[argv.index("--") + 1 :]


def option(args, name):
    return args[args.index(name) + 1]


REFUSAL = "replay_v3: refused: a reserved calendar window starts within the look-ahead"


TOP_EXTRA = {  # Task 4's top-camera keys besides the box (orientation and final pose); BOX is longer in z
    "bounds_source": "explicit", "orientation": "z_right", "image_right_axis": "+z",
    "image_up_axis": "-x", "position": [0.0, 9.5, 3.6982115], "rotation": [0.5, 0.5, -0.5, 0.5],
    "distance_m": 9.42, "far_clip_m": 500.0,
}  # fmt: skip


def stored_dir(args):
    """The archived evidence directory a replay_v3 command line names."""
    return Path(option(args, "--expect-evidence-dir") if "--record" in args else option(args, "--evidence-job"))


def f32(value):
    import struct

    return struct.unpack("<f", struct.pack("<f", value))[0]


def drawn_water(stored):
    """What Task 10's capture writes into every camera's frames.json ``visual_overlays`` for the water of the stored
    manifest's ``as_built``, written out here independently of video.frames: polygon and y as float32, the fixed
    material, shader and colour, the triangle count, no collider, not in the telemetry."""
    manifest = json.loads((stored / "build_manifest.json").read_text(encoding="utf-8"))
    return [
        {
            "hazard_id": h["id"], "source": "as_built", "polygon": [[f32(x), f32(z)] for x, z in h["polygon"]],
            "y": f32(h["surface_y_m"] - 0.005), "material": "wp10_water_surface_v1",
            "shader": "Universal Render Pipeline/Lit", "color": [f32(0.18), f32(0.40), f32(0.62), 1.0],
            "triangles": len(h["polygon"]) - 2, "collider": False, "in_telemetry": False,
        }  # fmt: skip
        for h in manifest["as_built"]["hazards"]
        if h["kind"] == "water"
    ]


def playback_doc(stored):
    """What the capture writes to frames/hazard/playback.json for the stored telemetry in ``stored`` (the keys
    video.frames.PLAYBACK_KEYS names; Task 7 writes the real file)."""
    files = {
        key: {"path": str(stored / "telemetry" / f"{key}.csv"),
              "sha256": hashlib.sha256((stored / "telemetry" / f"{key}.csv").read_bytes()).hexdigest()}
        for key in ("actors", "rotations")
    }  # fmt: skip
    return {  # Task 7's schema (task-7-report.md): parts_following_parent holds hierarchy paths
        "schema_version": "video-wp10-playback/v1", "episode": "hazard", "rendering": "kinematic_playback",
        "telemetry": files, "frames_played": 1688, "episode_frames_played": 1501,
        "parts_driven": [{"actor_id": "ground", "part_id": "pad"}, {"actor_id": "jackal", "part_id": "jackal_chassis"}],
        "parts_following_parent": ["jackal/wheel_l", "jackal/wheel_r"],
        "telemetry_parts_not_in_scene": [{"actor_id": "jackal", "part_id": "antenna"}],
        "missing_samples": [],
    }  # fmt: skip


class FakeLauncher:
    """``script``: per call an exit code, or (exit code, closing) with closing ``complete`` /
    ``incomplete`` / None / ``internal`` / ``unwritten`` (default: complete for 0, incomplete for 4, none
    otherwise: a crash). A call writes what replay_v3 leaves under ``--out`` (the launch marker
    ``evidence/job.json``, the evidence, the camera frames with frames.json as replay_v3 checks them,
    and the closing line in the log), unless the code is 2 (a refusal before any launch: its refusal
    line in the log, and with ``refusal_leaves_out`` a traceback in ``--out``) or 97 (lockrun: /tmp
    low; nothing runs). ``marker=False`` drops the launch marker; ``top_drop`` drops top frames.json
    keys; ``bounds_shift`` moves the recorded box. The replay.json it writes is full of verdict words:
    the driver must never open it."""

    def __init__(
        self, world, script=(), *, evidence=None, frames=True, on_call=None, refusal_leaves_out=False,
        marker=True, top_drop=(), bounds_shift=0.0, timeout=False, top_meta=None, playback=None, overlays=None,
        redress=None,
    ):  # fmt: skip
        self.world, self.script, self.calls = world, list(script), []
        self.evidence = {"actors": GRID_ACTORS, "rotations": GRID_ROTATIONS, **(evidence or {})}
        self.frames = frames
        self.on_call = on_call
        self.refusal_leaves_out = refusal_leaves_out
        self.marker, self.top_drop, self.bounds_shift, self.timeout = marker, top_drop, bounds_shift, timeout
        self.top_meta = top_meta or {}
        self.playback = playback  # None: the right playback.json; False: none; a dict: changes to it
        # None: the visual_overlays the capture writes for the stored manifest's water; False: no key; a function of
        # (camera name, those entries) -> the entries written instead
        self.overlays = overlays
        # None: the redress_layers record the capture writes for the job's layers (no key without --redress-layers); False:
        # no key; a function of (camera name, that record) -> the record written instead
        self.redress = redress

    def __call__(self, argv, *, cwd, log_path):
        item = self.script[len(self.calls)] if len(self.calls) < len(self.script) else 0
        rc, closing = item if isinstance(item, tuple) else (item, {0: "complete", 4: "incomplete"}.get(item))
        self.calls.append({"argv": list(argv), "cwd": cwd, "log": log_path})
        if self.on_call is not None:
            self.on_call(len(self.calls))
        log_path.write_text("lockrun: running\n", encoding="utf-8")
        if rc == 97:
            log_path.write_text("lockrun /tmp free 900 MiB < 1.5 GiB: stopping without the lock (exit 97)\n")
            return rc
        if rc == 2:
            with log_path.open("a") as log:
                log.write("some replay_v3 progress line\n" + REFUSAL + "\nlockrun command rc=2\n")
            if self.refusal_leaves_out:
                out = Path(option(replay_args(argv), "--out"))
                out.mkdir(parents=True)
                (out / "replay_v3.traceback.txt").write_text("Traceback ...\n")
            return rc
        args = replay_args(argv)
        out = Path(option(args, "--out"))
        out.mkdir(parents=True)
        (out / "replay.json").write_text(
            json.dumps({"match": False, "stored_verdict": {"passed": True, "outcome_code": "PLACED"}}),
            encoding="utf-8",
        )
        write_evidence(out / "evidence", **self.evidence)
        if not self.marker:
            (out / "evidence" / "job.json").unlink()
        if self.timeout:
            (out / "suite.stderr.log").write_text("suite timeout: Command '...' timed out after 922.8 seconds\n")
        if self.frames and "--no-frames" not in args:
            cameras = [option(args[i:], "--camera") for i, a in enumerate(args) if a == "--camera"]
            bounds = option(args, "--camera-bounds").partition("=")[2].split(",")
            for camera in cameras:
                name, _, rest = camera.partition("=")
                framing, _, which = rest.partition(":")
                indices = list(range(750)) if which == "all" else [int(k) for k in which.split(",")]
                directory = out / "frames" / "hazard" / name
                directory.mkdir(parents=True)
                for k in indices:
                    (directory / f"frame_{k:06d}.png").write_bytes(png(k))
                meta = {
                    "schema_version": "video-wp10-camera-frames/v1", "episode": "hazard", "camera": name,
                    "framing": framing, "capability": 1, "fps": 25, "stride_frames": 2, "width": SIZE[0],
                    "height": SIZE[1], "count": len(indices), "indices": indices, "first_frame_t_s": 0.04,
                    "warmup_renders": 1,
                }  # fmt: skip
                if framing == "top_down_fit":
                    box = [float(v) + self.bounds_shift for v in bounds]
                    meta.update({"bounds_center": box[:3], "bounds_size": box[3:], **TOP_EXTRA, **self.top_meta})
                    for key in self.top_drop:
                        meta.pop(key)
                else:
                    meta["entity_id"] = "jackal"
                if "--water-surfaces" in args and self.overlays is not False:
                    entries = drawn_water(stored_dir(args))
                    meta["visual_overlays"] = entries if self.overlays is None else self.overlays(name, entries)
                if "--redress-layers" in args and self.redress is not False:
                    record = {  # the final C# contract: kept in the canonical order, six counts
                        "kept": [n for n in LAYERS if n in option(args, "--redress-layers").split(",")], "deactivated_objects": 31,
                        "reenabled_renderers": 4, "humanoid_avatars": 1, "pedestrian_avatars": 0, "gear_humanoid": 2,
                        "gear_pedestrian": 0,
                    }  # fmt: skip
                    meta["redress_layers"] = record if self.redress is None else self.redress(name, record)
                (directory / "frames.json").write_text(json.dumps(meta), encoding="utf-8")
            if "--playback" in args and self.playback is not False:
                stored = stored_dir(args)
                doc = {**playback_doc(stored), **(self.playback or {})}
                (out / "frames" / "hazard" / "playback.json").write_text(json.dumps(doc), encoding="utf-8")
        with log_path.open("a") as log:
            if closing == "internal":  # replay_v3._sealed_error after the launch: the traceback file
                (out / "replay_v3.traceback.txt").write_text("Traceback ...\n")
                log.write(f"replay_v3: wp10 incomplete: {out / 'replay_v3.traceback.txt'}\n")
            elif closing == "unwritten":  # the same when the traceback could not be written: the line names the file anyway
                log.write(f"replay_v3: wp10 incomplete: {out / 'replay_v3.traceback.txt'}\n")
            elif closing is not None:
                log.write(f"replay_v3: wp10 {closing}: {out / 'replay.json'}\n")
            log.write(f"lockrun command rc={rc}; calendar end set; releasing the lock\n")
        return rc


def context(world, launcher, **kw):
    return wp10_render.Context(
        raw_root=world.raw,
        deliver_root=world.deliver,
        launcher=launcher,
        uv="/usr/bin/uv",
        size=SIZE,
        clone_root=world.tmp / "clone",
        log=kw.pop("log", lambda message: None),
        **kw,
    )


DELIVERABLE = {"top_first.png", "top_tstar.png", "follow_tstar.png", "frames.json", "replay_check.json"} | {
    f"clip/frame_{i:04d}.png" for i in range(200)
}


def listing(directory):
    return {p.relative_to(directory).as_posix() for p in directory.rglob("*") if p.is_file()}


def keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from keys(item)


# =================================================================================================
# plan: capture grid, t*, clip
# =================================================================================================
@pytest.mark.parametrize(
    ("t_star", "k"),
    [
        ("15.0", 374),  # exactly t_374 = 15.00
        ("10.5", 261),  # 10.48 and 10.52 are equally near: the earlier
        ("10.52", 262),
        ("10.53", 262),
        ("10.54", 262),  # 10.52 / 10.56 tie
        ("0", 0),
        ("0.02", 0),
        ("0.06", 0),  # 0.04 / 0.08 tie
        ("29.98", 748),  # 29.96 / 30.00 tie
        ("30.0", 749),
        ("31", 749),
    ],
)
def test_the_follow_index_is_the_nearest_capture_time_ties_earlier(t_star, k):
    assert wp10_render.nearest_index(Decimal(t_star)) == k


@pytest.mark.parametrize(
    ("ws", "first", "last"),
    [("0", 0, 199), ("22", 550, 749), ("0.32", 8, 207), ("10.5", 262, 461), ("5.52", 138, 337)],
)
def test_the_clip_is_the_200_capture_frames_in_the_half_open_window(ws, first, last):
    indices = wp10_render.clip_indices(Decimal(ws))
    assert indices == list(range(first, last + 1)) and len(indices) == 200
    times = [wp10_render.capture_time(k) for k in indices]
    assert all(Decimal(ws) < t <= Decimal(ws) + 8 for t in times)


def test_the_capture_grid():
    assert wp10_render.capture_time(0) == Decimal("0.04") and wp10_render.capture_time(749) == Decimal("30.00")


def test_plan_entries_name_source_worktree_record_seed_and_indices(world):
    world.add("s31-aaa", "benchmark", t_star="10.5", ws="5.52", index=3, seed=1547519201)
    world.add("s31-bbb", "site")
    world.add("wp1-parent-i27-s2-w1-s11", "parent", seed=11)
    plan = world.plan(top_first_index=1)
    a, b, p = plan
    assert a["source"] == "benchmark" and a["worktree"] == str(world.sources[0].worktree)
    assert a["capture_patch_base"] == "a" * 40 and a["frozen_worktree"] == str(world.sources[0].frozen)
    assert a["record"] == str(Path(a["evidence_dir"]).parent.parent / "record.json")
    assert a["execution_index"] == 3 and a["job_seed"] == 1547519201
    assert a["tstar_index"] == 261 and a["top_first_index"] == 1
    assert a["clip_indices"] == list(range(138, 338)) and a["flags"] == []
    assert b["source"] == "site" and b["capture_patch_base"] == "b" * 40
    assert p["source"] == "parent" and p["record"] is None and p["job_seed"] == 11
    assert p["capture_patch_base"] == "c" * 40


def test_plan_flags_without_fixing(world):
    world.add("s31-late", ws="22.5")  # the window runs past 30.00: 188 frames
    world.add("s31-early", ws="-0.5")  # frames before k = 0
    world.add("s31-elsewhere")
    world.entries[-1]["evidence_dir"] = str(world.tmp / "unknown" / "evidence" / "execution-0")
    world.add("s31-pop")
    world.entries[-1]["population"] = "wp1_parent"
    world.add("s31-job")
    world.entries[-1]["evidence_sha256"]["job.json"] = "0" * 64
    world.add("s31-norecord")
    (Path(world.entries[-1]["evidence_dir"]).parent.parent / "record.json").unlink()
    world.add("s31-dup")
    world.add("s31-dup")
    world.add("s31-end")
    world.entries[-1]["window_end_s"] = "@18.04@"
    flags = {e["run_id"]: e["flags"] for e in world.plan()}
    assert any(f.startswith("clip_") for f in flags["s31-late"])
    assert any(f.startswith("clip_") for f in flags["s31-early"])
    assert "unknown_source" in flags["s31-elsewhere"]
    assert "population_not_source" in flags["s31-pop"]
    assert "job_sha256_not_requested" in flags["s31-job"]
    assert "record_missing" in flags["s31-norecord"]
    assert "duplicate_run_id" in flags["s31-dup"]
    assert "window_end_not_start_plus_8" in flags["s31-end"]


def test_plan_flags_a_lock_purpose_over_80_characters_and_a_t_star_off_the_grid(world):
    long_id = "s" + "x" * 62  # 63 characters: replay_v3 takes it, but video-wp10-<id>-baseline is 83
    world.add(long_id)
    world.add("s31-62", t_star="0")  # before t_0 = 0.04
    world.add("s31-31", t_star="31")  # after t_749 = 30.00
    world.add("s31-first", t_star="0.04")
    world.add("s31-last", t_star="30.0")
    flags = {e["run_id"]: e["flags"] for e in world.plan()}
    assert flags[long_id] == ["lock_purpose_too_long"]
    assert flags["s31-62"] == ["t_star_outside_capture_grid"] and flags["s31-31"] == ["t_star_outside_capture_grid"]
    assert flags["s31-first"] == [] and flags["s31-last"] == []
    assert len(wp10_render.baseline_purpose("s" * 60)) == 80 and wp10_render.LOCK_TOKEN.fullmatch(
        wp10_render.baseline_purpose("s" * 60)
    )


def test_the_top_bounds_follow_addendum_2(tmp_path):
    evidence = write_evidence(tmp_path / "e")
    box = wp10_render.top_bounds(evidence)
    assert box["argument"] == BOX
    assert box["min"] == [-3.0, 0.0, 0.396423] and box["max"] == [3.0, 0.1555, 7.0]
    assert box["sources"] == {"telemetry_rows": 1, "hazard_polygons": 1, "polygon_points": 4, "goal_point": True}
    # telemetry below the ground lowers y; no goal point and no polygon: the telemetry alone, +1 m in x and z
    below = ACTORS.replace("2,0.02,jackal,jackal_chassis,dynamic_actor,1.206416,0.1555", "2,0.02,jackal,jackal_chassis,dynamic_actor,1.206416,-0.25")
    only = write_evidence(tmp_path / "f", actors=below, manifest={"as_built": {"hazards": [{"kind": "vehicle_path"}]}})
    box = wp10_render.top_bounds(only)
    assert box["min"] == [0.206416, -0.25, 0.396423] and box["max"] == [2.206416, -0.25, 2.396423]
    assert box["argument"] == "top=1.206416,-0.25,1.396423,2,0,2"  # y: min(0, -0.25) .. max -0.25 -> 0 tall
    assert box["sources"]["goal_point"] is False and box["sources"]["hazard_polygons"] == 0


@pytest.mark.parametrize(
    ("actors", "manifest", "message"),
    [
        (GRID_ACTORS.replace("dynamic_actor", "static"), MANIFEST, "no row of role dynamic_actor"),
        (GRID_ACTORS, None, "build_manifest.json"),  # the water rule reads the same file: flagged too (Round 4)
        (GRID_ACTORS, {"build": {}}, "no as_built object"),
        (GRID_ACTORS, {"as_built": {"hazards": [{"polygon": [[1, 2, 3]]}]}}, "polygon[0] is not an [x, z] point"),
        (GRID_ACTORS, {"as_built": {"goal_point": ["a", 1]}}, "goal_point"),
        (GRID_ACTORS, {"as_built": {"hazards": ["water"]}}, "hazards[0] is not an object"),  # T6 m6: not skipped
    ],
)
def test_plan_flags_an_entry_whose_box_cannot_be_made(world, actors, manifest, message):
    world.add("s31-aaa", actors=actors, manifest=manifest)
    (entry,) = world.plan()
    # a manifest that is missing, has no as_built or a hazard that is not an object breaks the water rule as well (Round 4)
    water = ["water_surfaces_unavailable"] if message in ("build_manifest.json", "no as_built object", "hazards[0] is not an object") else []
    assert entry["flags"] == ["top_bounds_unavailable", *water] and message in entry["top_bounds_problem"]
    assert entry["top_bounds"] is None and (entry["water_surfaces"] is None) == bool(water)


def test_the_request_is_refused_unless_its_sha256_is_the_given_one(world):
    world.add("s31-aaa")
    path, sha = world.request()
    with pytest.raises(wp10_render.Refused):
        wp10_render.read_request(path, "0" * 64)
    assert wp10_render.read_request(path, sha)["entries"][0]["t_star_s"] == Decimal("15.0")


def test_plan_cli_writes_the_plan_and_needs_the_top_first_index(world, monkeypatch, capsys):
    world.add("s31-aaa")
    path, sha = world.request()
    monkeypatch.setattr(wp10_render, "RAW_ROOT", world.raw)
    monkeypatch.setattr(wp10_render, "SOURCES", world.sources)
    with pytest.raises(SystemExit):
        wp10_render.main(["plan", "--request", str(path), "--request-sha256", sha])
    assert wp10_render.main(["plan", "--request", str(path), "--request-sha256", "f" * 64, "--top-first-index", "0"]) == 2
    code = wp10_render.main(["plan", "--request", str(path), "--request-sha256", sha, "--top-first-index", "0"])
    assert code == 0
    plan = json.loads((world.raw / "plan.json").read_text())
    assert plan["schema_version"] == "video-wp10-plan/v1" and plan["request"]["sha256"] == sha
    assert [e["run_id"] for e in plan["entries"]] == ["s31-aaa"]
    assert not SEALED.search(capsys.readouterr().out.replace(str(world.tmp), ""))


@pytest.mark.skipif(not REAL_REQUEST.is_file(), reason="the real WP10 render request is not on this machine")
def test_the_real_request_plans_102_entries_without_flags(opened):
    doc = wp10_render.read_request(REAL_REQUEST, REAL_REQUEST_SHA256)
    plan = wp10_render.build_plan(doc, 1)
    assert len(plan) == 102 and [e["run_id"] for e in plan if e["flags"]] == []
    assert sorted({e["source"] for e in plan}) == ["benchmark", "parent", "site"]
    counts = {s: sum(e["source"] == s for e in plan) for s in ("benchmark", "site", "parent")}
    assert counts == {"benchmark": 73, "site": 21, "parent": 8}
    assert all(len(e["clip_indices"]) == 200 for e in plan)
    first = next(e for e in plan if e["run_id"] == "s31-066b0a5f7926a98dfccb")
    assert first["tstar_index"] == 374 and first["clip_indices"][0] == 250  # ws 10.0: t 10.04 .. 18.00
    assert all(e["top_bounds"]["argument"].startswith("top=") for e in plan)
    names = {Path(p).name for p in opened}
    assert names <= {"wp10_render_request.json", "job.json", "actors.csv", "rotations.csv", "build_manifest.json"}


# =================================================================================================
# run: launches, acceptance, deliverables
# =================================================================================================
def test_an_accepted_first_launch_makes_the_deliverable(world, opened):
    evidence = world.add("s31-aaa", "benchmark", t_star="10.5", ws="5.52", index=3)
    plan = world.plan(top_first_index=1)
    launcher = FakeLauncher(world, [0])
    lines = []
    assert wp10_render.run_plan(plan, context(world, launcher, log=lines.append)) == 0
    assert len(launcher.calls) == 1
    argv = launcher.calls[0]["argv"]
    wt = world.sources[0].worktree
    out = world.raw / "s31-aaa" / "a1"
    assert argv[:12] == [
        str(wt / ".venv" / "bin" / "python"), "video/wp10_lockrun.py",
        "--purpose", "video-wp10-s31-aaa-a1", "--task", "video WP10 frames s31-aaa a1",
        "--expect-min", "10", "--",
        "/usr/bin/uv", "run", "--project",
    ]  # fmt: skip
    assert replay_args(argv) == [
        "/usr/bin/uv", "run", "--project", str(wt), "--frozen", "python", "video/replay_v3.py",
        "--wp10", "--capture-patch-base", "a" * 40,
        "--camera", "top=top_down_fit:all", "--camera", "follow=follow:261",
        "--capture-episodes", "hazard", "--camera-bounds", BOX, "--playback", "--water-surfaces",
        "--record", str(evidence.parent.parent / "record.json"), "--execution", "3",
        "--expect-evidence-dir", str(evidence),
        "--seed", "7", "--out", str(out),
    ]  # fmt: skip
    assert launcher.calls[0]["cwd"] == world.tmp / "clone"
    assert launcher.calls[0]["log"] == world.raw / "s31-aaa" / "a1.log"
    deliver = world.deliver / "s31-aaa"
    assert listing(deliver) == DELIVERABLE
    top = out / "frames" / "hazard" / "top"
    assert (deliver / "top_first.png").read_bytes() == (top / "frame_000001.png").read_bytes()
    assert (deliver / "top_tstar.png").read_bytes() == (top / "frame_000261.png").read_bytes()
    follow = out / "frames" / "hazard" / "follow" / "frame_000261.png"
    assert (deliver / "follow_tstar.png").read_bytes() == follow.read_bytes()
    assert (deliver / "clip" / "frame_0000.png").read_bytes() == (top / "frame_000138.png").read_bytes()
    assert (deliver / "clip" / "frame_0199.png").read_bytes() == (top / "frame_000337.png").read_bytes()
    frames = json.loads((deliver / "frames.json").read_text())
    assert set(frames) == {
        "schema_version", "run_id", "fps", "size", "rendering", "alignment_rule", "limitations", "parts_following_parent",
        "parts_not_drawn", "visual_overlays", "camera_rules", "window_rule", "top_camera", "files",
    }  # fmt: skip
    # Task 8 / addendum 3: how the pictures were made, the alignment rule, the parts that move with their parent
    assert frames["rendering"] == (
        "kinematic playback of the archived telemetry (actors.csv, rotations.csv); no physics"
    )
    assert "equals t_k = (k + 1) x 0.04 s" in frames["alignment_rule"] and "no interpolation" in frames["alignment_rule"]
    assert "telemetry starts at -2 s (the pre-roll, t < 0)" in frames["alignment_rule"]  # this run's first t
    assert "section 3a" in frames["alignment_rule"]
    assert "moves rigidly with its parent" in frames["limitations"] and "parts_following_parent" in frames["limitations"]
    assert "wheel" not in frames["limitations"] and "pelvis" not in frames["limitations"]  # nothing run-specific
    assert frames["parts_following_parent"] == ["jackal/wheel_l", "jackal/wheel_r"]
    assert frames["parts_not_drawn"] == [{"actor_id": "jackal", "part_id": "antenna"}]
    # addendum 2: the box, orientation and final pose the top camera recorded, copied as they are
    assert frames["top_camera"] == {
        "bounds_center": [0.0, 0.07775, 3.6982115], "bounds_size": [6.0, 0.1555, 6.603577], **TOP_EXTRA,
    }  # fmt: skip
    assert "dynamic_actor" in frames["camera_rules"]["top"] and "longer horizontal side" in frames["camera_rules"]["top"]
    assert frames["schema_version"] == "video-wp10-frames/v1" and frames["run_id"] == "s31-aaa"
    assert frames["fps"] == 25 and frames["size"] == list(SIZE)
    by_path = {f["path"]: f for f in frames["files"]}
    assert set(by_path) == DELIVERABLE - {"frames.json", "replay_check.json"}
    assert by_path["top_first.png"] | {"sha256": None} == {
        "path": "top_first.png", "camera": "top", "capture_index": 1, "episode_time_s": 0.08,
        "width": 16, "height": 9, "sha256": None,
    }  # fmt: skip
    assert by_path["follow_tstar.png"]["camera"] == "follow" and by_path["follow_tstar.png"]["episode_time_s"] == 10.48
    assert by_path["clip/frame_0000.png"]["capture_index"] == 138 and by_path["clip/frame_0000.png"]["episode_time_s"] == 5.56
    for name, entry in by_path.items():
        assert entry["sha256"] == hashlib.sha256((deliver / name).read_bytes()).hexdigest()
    assert "(5.52, 13.52]" in frames["window_rule"]
    assert set(frames["camera_rules"]) == {"top", "follow"}
    check = json.loads((deliver / "replay_check.json").read_text())
    assert check["schema_version"] == "video-wp10-replay-check/v2" and check["run_id"] == "s31-aaa"
    assert check["attempt"] == "a1" and check["rendering"] == frames["rendering"]
    assert set(check) == {
        "schema_version", "run_id", "attempt", "rendering", "pose_check", "parts_following_parent", "parts_not_drawn",
    }  # fmt: skip
    assert check["parts_following_parent"] == frames["parts_following_parent"]
    assert check["parts_not_drawn"] == frames["parts_not_drawn"]
    pose = check["pose_check"]
    assert pose["ok"] is True and pose["first_violation"] is None and pose["reason"] is None
    assert pose["tolerances"] == {"position_m": 1e-05, "quaternion_component": 1e-05}
    assert pose["capture_times"] == 750 and pose["parts"] == {"archived": 2, "only_in_replay": 0}
    assert pose["position"] | {"file": None} == {
        "limit": 1e-05, "samples_compared": 1500, "violations": 0, "missing_in_archive": 0, "missing_in_replay": 0,
        "not_numbers": 0, "max_abs_diff": 0.0, "max_abs_diff_at": None, "file": None,
    }  # fmt: skip
    assert pose["quaternion"]["samples_compared"] == 1500 and pose["quaternion"]["max_abs_diff"] <= 1e-05
    assert pose["quaternion"]["samples_sign_flipped"] == 0 and pose["quaternion"]["violations"] == 0
    assert "archived quaternion normalised, sign-unified, component-wise at most 0.00001" in pose["rules"]["quaternion"]
    for name in ("telemetry/actors.csv", "telemetry/rotations.csv"):
        assert pose["files"][name]["archived_sha256"] == pose["files"][name]["replayed_sha256"]
    # sealing: nothing delivered or logged names a verdict field; replay.json was never opened
    for doc in (frames, check):
        assert not [k for k in keys(doc) if SEALED.search(k)]
    assert not SEALED.search((deliver / "frames.json").read_text() + (deliver / "replay_check.json").read_text())
    assert lines and not SEALED.search("\n".join(lines).replace(str(world.tmp), ""))
    names = {Path(p).name for p in opened}
    assert "replay.json" not in names and not names & {"summary.json", "safety_events.jsonl", "metrics.json", "playmode.log", "record.json"}
    state = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())
    assert state["accepted"] == 1 and [a["result"] for a in state["attempts"]] == ["accepted"]
    assert state["attempts"][0]["reasons"] == []


def test_incomplete_launches_are_retried_and_the_first_complete_one_is_used(world):
    world.add("s31-aaa")
    launcher = FakeLauncher(world, [4, 4, 0, 0])
    lines = []
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 0
    assert len(launcher.calls) == 3
    assert [replay_args(c["argv"])[-1] for c in launcher.calls] == [
        str(world.raw / "s31-aaa" / f"a{n}") for n in (1, 2, 3)
    ]
    assert json.loads((world.deliver / "s31-aaa" / "replay_check.json").read_text())["attempt"] == "a3"
    assert any("a2: incomplete" in line for line in lines) and any("a3: accepted" in line for line in lines)


def test_five_incomplete_launches_make_the_run_exhausted_without_failed_txt(world):
    world.add("s31-aaa")
    lines = []
    launcher = FakeLauncher(world, [4] * 7, timeout=True)
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 4
    assert len(launcher.calls) == 5
    assert not (world.deliver / "s31-aaa").exists()  # final review I3: no FAILED.txt automatically
    state = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())
    assert state["exhausted"]["launches"] == 5 and state["accepted"] is None
    assert all(a["result"] == "incomplete" and "suite timed out" in a["reasons"] for a in state["attempts"])
    assert "run: exhausted (FAILED.txt only by finalize-failed): s31-aaa" in lines
    again = FakeLauncher(world, [0])  # a later run does not launch again: it waits for finalize-failed
    lines.clear()
    assert wp10_render.run_plan(world.plan(), context(world, again, log=lines.append)) == 4
    assert again.calls == [] and any("exhausted before; waiting for finalize-failed" in line for line in lines)


def test_two_exhausted_entries_in_a_row_stop_the_batch(world):
    for run_id in ("s31-aaa", "s31-bbb", "s31-ccc"):
        world.add(run_id)
    lines = []
    launcher = FakeLauncher(world, [4] * 15)
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 5
    assert len(launcher.calls) == 10 and "run: not reached: s31-ccc" in lines
    assert "run: stopped early: 2 entries in a row exhausted or with a render defect" in lines


def test_an_accepted_entry_between_exhausted_ones_resets_the_count(world):
    for run_id in ("s31-aaa", "s31-bbb", "s31-ccc"):
        world.add(run_id)
    launcher = FakeLauncher(world, [4] * 5 + [0] + [4] * 5)
    lines = []
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 4
    assert len(launcher.calls) == 11 and not any(line.startswith("run: stopped early") for line in lines)


def test_the_finalize_failed_help_says_what_it_covers(capsys):
    """Final review 2 m1: the --help names all three bases of finalize-failed, not only the exhausted run."""
    with pytest.raises(SystemExit):
        wp10_render.main(["finalize-failed", "--help"])
    text = " ".join(capsys.readouterr().out.split())
    for word in ("render defect", "telemetry_sample_missing", "telemetry_duplicate_row", "exhausted run", "after the controller has looked"):
        assert word in text
    assert "appended after the recorded cause" in text and "after the launches' reasons" not in text


def test_the_batch_counter_is_named_for_what_it_counts():
    batch = wp10_render.Batch()
    assert not hasattr(batch, "exhausted_in_a_row") and not hasattr(wp10_render, "MAX_EXHAUSTED_IN_A_ROW")
    assert wp10_render.MAX_NO_DELIVERABLE_IN_A_ROW == 2
    for result in ("exhausted", "render_defect", "defect"):
        batch.no_deliverable_in_a_row = 0
        batch.stop = None
        batch.ended(result)
        batch.ended(result)
        assert batch.stop == "2 entries in a row exhausted or with a render defect"  # the stop text is unchanged
    batch.ended("accepted")
    assert batch.no_deliverable_in_a_row == 0


def test_the_closing_line_is_read_for_this_launch_only(tmp_path):
    out = tmp_path / "a2"
    log = tmp_path / "a2.log"
    log.write_text(
        f"replay_v3: wp10 complete: {tmp_path / 'a1' / 'replay.json'}\n"  # another launch's: ignored
        f"replay_v3: wp10 incomplete: {out / 'replay.json'}\n"
        f"replay_v3: wp10 complete: {out / 'replay.json'}\n"
        "lockrun command rc=1; ...\n"
    )
    assert wp10_render.closing_line(log, out) == ("complete", None)
    log.write_text(f"replay_v3: wp10 incomplete: {out / 'replay_v3.traceback.txt'}\n")  # replay_v3._sealed_error
    assert wp10_render.closing_line(log, out) == ("incomplete", "no traceback file")  # final review 2 m2: it names a path
    out.mkdir()  # that does not exist: nothing is said to be "in" a file that is not there
    (out / "replay_v3.traceback.txt").write_text("Traceback ...\n")
    assert wp10_render.closing_line(log, out) == ("incomplete", "traceback in replay_v3.traceback.txt")
    log.write_text(f"replay_v3: wp10 incomplete: {out}\n")  # the old form (--out itself): replay_v3 no longer writes it
    assert wp10_render.closing_line(log, out) == (None, None)
    log.write_text(f"replay_v3: wp10 complete: {out}\n")  # complete names replay.json, never --out itself
    assert wp10_render.closing_line(log, out) == (None, None)
    log.write_text(f"replay_v3: wp10 incomplete: internal error (OSError); traceback in {out}/x.txt\n")  # legacy: gone
    assert wp10_render.closing_line(log, out) == (None, None)
    log.write_text(f"replay_v3: wp10 complete: {tmp_path / 'a1' / 'replay.json'}\nreplay_v3: refused: x\n")
    assert wp10_render.closing_line(log, out) == (None, None)
    assert wp10_render.closing_line(tmp_path / "missing.log", out) == (None, None)


def test_a_lockrun_failure_after_a_complete_replay_keeps_the_replay(world):
    world.add("s31-aaa")
    launcher = FakeLauncher(world, [(1, "complete")])  # e.g. lockrun's calendar_set_end raised after rc 0
    assert wp10_render.run_plan(world.plan(), context(world, launcher)) == 0
    assert len(launcher.calls) == 1 and listing(world.deliver / "s31-aaa") == DELIVERABLE
    state = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())
    assert state["attempts"][0]["result"] == "accepted" and state["attempts"][0]["exit"] == 1


@pytest.mark.parametrize("code", [0, 1, 4])
def test_no_launch_marker_means_not_launched_whatever_the_exit(world, code):
    world.add("s31-aaa")
    launcher = FakeLauncher(world, [code], marker=False)
    assert wp10_render.run_plan(world.plan(), context(world, launcher)) == 4
    state = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())
    assert state["attempts"] == [] and state["refusals"][0]["launch"] == "a1"
    assert not (world.raw / "s31-aaa" / "a1").exists()  # set aside: a1 is free for the next run
    assert not (world.deliver / "s31-aaa").exists()


@pytest.mark.parametrize("code", [1, -9, 137, 143])
def test_crashes_and_signal_exits_are_incomplete_launches_and_retried(world, code):
    world.add("s31-aaa")
    launcher = FakeLauncher(world, [code, 0])
    assert wp10_render.run_plan(world.plan(), context(world, launcher)) == 0
    assert len(launcher.calls) == 2
    state = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())
    assert [(a["attempt"], a["result"], a["exit"]) for a in state["attempts"]] == [(1, "incomplete", code), (2, "accepted", 0)]
    assert state["attempts"][0]["reasons"] == [wp10_render.NO_CLOSING_REASON]


@pytest.mark.parametrize("leaves_out", [False, True])
def test_a_refusal_is_not_a_launch_and_is_tried_again_by_the_next_run(world, leaves_out):
    world.add("s31-aaa")
    lines = []
    launcher = FakeLauncher(world, [2], refusal_leaves_out=leaves_out)
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 4
    assert len(launcher.calls) == 1
    assert not (world.deliver / "s31-aaa").exists()  # never FAILED.txt for a refusal
    run_dir = world.raw / "s31-aaa"
    state = json.loads((run_dir / "attempts.json").read_text())
    assert state["attempts"] == [] and state["accepted"] is None
    (refusal,) = state["refusals"]
    assert refusal["launch"] == "a1" and refusal["exit"] == 2 and refusal["reason"] == REFUSAL
    assert "log" not in refusal and len(refusal["set_aside"]) == (2 if leaves_out else 1)
    assert not (run_dir / "a1").exists() and not (run_dir / "a1.log").exists()
    aside = sorted(p.name for p in (run_dir / "not-launched").iterdir())
    assert all(name.startswith("a1-") for name in aside)
    assert any("a1: refused" in line for line in lines)
    assert any(line.startswith("run: summary: accepted 0, still incomplete 0, refused 1,") for line in lines)
    assert "run: refused: s31-aaa" in lines
    again = FakeLauncher(world, [4, 0])  # the next run: a1 is free again, and five launches remain
    assert wp10_render.run_plan(world.plan(), context(world, again)) == 0
    assert [replay_args(c["argv"])[-1] for c in again.calls] == [str(run_dir / "a1"), str(run_dir / "a2")]
    state = json.loads((run_dir / "attempts.json").read_text())
    assert [a["result"] for a in state["attempts"]] == ["incomplete", "accepted"] and len(state["refusals"]) == 1


def test_refusals_between_launches_are_not_counted_and_five_launches_exhaust(world):
    world.add("s31-aaa")
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [4, 4, 2]))) == 4
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [4, 2]))) == 4
    last = FakeLauncher(world, [4, 4, 0])
    assert wp10_render.run_plan(world.plan(), context(world, last)) == 4
    assert len(last.calls) == 2  # launches 4 and 5
    assert not (world.deliver / "s31-aaa").exists()  # exhausted: FAILED.txt only by finalize-failed
    state = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())
    assert [a["attempt"] for a in state["attempts"]] == [1, 2, 3, 4, 5] and len(state["refusals"]) == 2
    assert state["exhausted"]["launches"] == 5


def test_lockrun_tmp_low_records_nothing_and_stops_the_batch_at_once(world):
    world.add("s31-aaa")
    world.add("s31-bbb")
    lines = []
    launcher = FakeLauncher(world, [4, 97])
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 5
    assert len(launcher.calls) == 2  # a1 incomplete, then a2 found /tmp low; s31-bbb never started
    state = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())
    assert [a["result"] for a in state["attempts"]] == ["incomplete"] and "refusals" not in state
    assert not (world.raw / "s31-aaa" / "a2.log").exists()
    assert not (world.deliver / "s31-aaa").exists() and not (world.raw / "s31-bbb").exists()
    assert "run: still incomplete: s31-aaa" in lines and "run: not reached: s31-bbb" in lines
    assert any(line.startswith("run: stopped early: lockrun exit 97") for line in lines)


def test_three_refusals_in_a_row_stop_the_batch(world):
    for run_id in ("s31-aaa", "s31-bbb", "s31-ccc", "s31-ddd"):
        world.add(run_id)
    lines = []
    launcher = FakeLauncher(world, [2, 2, 2, 0])
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 5
    assert len(launcher.calls) == 3
    assert "run: refused: s31-aaa s31-bbb s31-ccc" in lines and "run: not reached: s31-ddd" in lines
    assert any(line == "run: stopped early: 3 refusals in a row" for line in lines)
    assert not any((world.deliver / r).exists() for r in ("s31-aaa", "s31-bbb", "s31-ccc"))


def test_a_launch_between_refusals_resets_the_count(world):
    for run_id in ("s31-aaa", "s31-bbb", "s31-ccc", "s31-ddd"):
        world.add(run_id)
    launcher = FakeLauncher(world, [2, 2, 0, 2])
    lines = []
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 4
    assert len(launcher.calls) == 4  # refused, refused, accepted (the count restarts), refused: s31-ddd reached
    assert "run: refused: s31-aaa s31-bbb s31-ddd" in lines
    assert not any(line.startswith("run: stopped early") for line in lines)
    assert not SEALED.search("\n".join(lines).replace(str(world.tmp), ""))


def test_a_refused_baseline_is_tried_again_by_the_next_run(world):
    world.add("s31-aaa")
    launcher = FakeLauncher(world, [0, 2])
    assert wp10_render.run_plan(world.plan(), context(world, launcher, baseline=True)) == 0
    run_dir = world.raw / "s31-aaa"
    state = json.loads((run_dir / "attempts.json").read_text())
    assert state["baseline"] is None and state["refusals"][0]["launch"] == "baseline"
    assert not (run_dir / "baseline.log").exists()
    again = FakeLauncher(world, [4])
    assert wp10_render.run_plan(world.plan(), context(world, again, baseline=True)) == 0
    assert len(again.calls) == 1 and "--no-frames" in replay_args(again.calls[0]["argv"])
    assert json.loads((run_dir / "attempts.json").read_text())["baseline"]["result"] == "incomplete"
    third = FakeLauncher(world)
    assert wp10_render.run_plan(world.plan(), context(world, third, baseline=True)) == 0
    assert third.calls == []  # an incomplete baseline is not retried


def test_exit_0_without_the_frames_is_incomplete(world):
    world.add("s31-aaa")
    launcher = FakeLauncher(world, [0, 0], frames=False)

    def frames_from_the_second_call(n):
        launcher.frames = n >= 2

    launcher.on_call = frames_from_the_second_call
    assert wp10_render.run_plan(world.plan(), context(world, launcher)) == 0
    assert len(launcher.calls) == 2
    state = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())
    assert [a["result"] for a in state["attempts"]] == ["incomplete", "accepted"]


def test_a_complete_deliverable_is_skipped(world):
    world.add("s31-aaa")
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world))) == 0
    again = FakeLauncher(world)
    lines = []
    assert wp10_render.run_plan(world.plan(), context(world, again, log=lines.append)) == 0
    assert again.calls == [] and any("skipped" in line for line in lines)


def test_a_new_top_first_index_rebuilds_from_the_accepted_attempt_without_a_launch(world):
    world.add("s31-aaa")
    assert wp10_render.run_plan(world.plan(top_first_index=0), context(world, FakeLauncher(world))) == 0
    deliver = world.deliver / "s31-aaa"
    top = world.raw / "s31-aaa" / "a1" / "frames" / "hazard" / "top"
    assert (deliver / "top_first.png").read_bytes() == (top / "frame_000000.png").read_bytes()
    again = FakeLauncher(world)
    assert wp10_render.run_plan(world.plan(top_first_index=1), context(world, again)) == 0
    assert again.calls == []
    assert (deliver / "top_first.png").read_bytes() == (top / "frame_000001.png").read_bytes()
    assert listing(deliver) == DELIVERABLE
    replaced = [p for p in (world.raw / "s31-aaa").iterdir() if p.name.startswith("replaced-")]
    assert len(replaced) == 1 and (replaced[0] / "top_first.png").read_bytes() == (top / "frame_000000.png").read_bytes()


def unrecorded_launch(world, run_id, script, **kw):
    """What a launch leaves when the driver dies before recording it: a1/ and a1.log."""
    entry = next(e for e in world.plan() if e["run_id"] == run_id)
    run_dir = world.raw / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    out = run_dir / "a1"
    argv = wp10_render.lockrun_command(entry["worktree"], "p", "t", wp10_render.replay_command(entry, out, "/usr/bin/uv"))
    FakeLauncher(world, script, **kw)(argv, cwd=world.tmp, log_path=run_dir / "a1.log")
    return out


def test_an_unrecorded_launch_without_a_closing_line_is_interrupted_and_counts(world):
    world.add("s31-aaa")
    unrecorded_launch(world, "s31-aaa", [(-15, None)])  # launched (job.json), then killed
    launcher = FakeLauncher(world, [4, 4, 4, 4, 4])
    assert wp10_render.run_plan(world.plan(), context(world, launcher)) == 4
    assert len(launcher.calls) == 4  # a2 .. a5
    state = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())
    assert [a["attempt"] for a in state["attempts"]] == [1, 2, 3, 4, 5]
    assert state["attempts"][0]["result"] == "interrupted" and state["attempts"][0]["recovered"] is True
    assert state["attempts"][0]["reasons"] == [wp10_render.INTERRUPTED_REASON]  # T6 m8: what the artefacts show


def test_an_unrecorded_complete_launch_is_accepted_not_launched_again(world):
    """Final review I2 (c) / deferred T3 M3: the driver died after a complete replay."""
    world.add("s31-aaa")
    out = unrecorded_launch(world, "s31-aaa", [0])
    launcher = FakeLauncher(world)
    assert wp10_render.run_plan(world.plan(), context(world, launcher)) == 0
    assert launcher.calls == [] and listing(world.deliver / "s31-aaa") == DELIVERABLE
    state = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())
    assert state["accepted"] == 1 and state["attempts"][0]["result"] == "accepted"
    assert json.loads((world.deliver / "s31-aaa" / "replay_check.json").read_text())["attempt"] == "a1"
    assert out.is_dir()


def test_an_unrecorded_directory_without_the_marker_is_set_aside(world):
    world.add("s31-aaa")
    (world.raw / "s31-aaa" / "a1").mkdir(parents=True)  # e.g. a pre-launch traceback directory
    launcher = FakeLauncher(world, [0])
    assert wp10_render.run_plan(world.plan(), context(world, launcher)) == 0
    assert [replay_args(c["argv"])[-1] for c in launcher.calls] == [str(world.raw / "s31-aaa" / "a1")]
    state = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())
    assert state["set_aside"][0]["launch"] == "a1" and [a["attempt"] for a in state["attempts"]] == [1]


def test_a_stop_signal_during_a_launch_writes_nothing_final(world):
    world.add("s31-aaa")

    def stopping(argv, *, cwd, log_path):
        raise wp10_render.Stopped(signal.SIGTERM)

    with pytest.raises(wp10_render.Stopped):
        wp10_render.run_plan(world.plan(), context(world, stopping))
    assert not (world.deliver / "s31-aaa").exists()


def test_the_parent_replays_from_its_evidence_job(world):
    evidence = world.add("wp1-parent-x-s11", "parent", seed=11)
    launcher = FakeLauncher(world)
    assert wp10_render.run_plan(world.plan(), context(world, launcher)) == 0
    args = replay_args(launcher.calls[0]["argv"])
    assert "--record" not in args and "--execution" not in args
    assert option(args, "--evidence-job") == str(evidence) and option(args, "--run-id") == "wp1-parent-x-s11"
    assert option(args, "--seed") == "11" and option(args, "--capture-patch-base") == "c" * 40
    assert option(args, "--project") == str(world.sources[2].worktree)


def test_baseline_replays_once_in_the_frozen_worktree(world):
    evidence = world.add("s31-bbb", "site", index=1)
    launcher = FakeLauncher(world)
    lines = []
    assert wp10_render.run_plan(world.plan(), context(world, launcher, baseline=True, log=lines.append)) == 0
    assert len(launcher.calls) == 2
    argv = launcher.calls[1]["argv"]
    frozen = world.sources[1].frozen
    assert argv[:9] == [
        str(frozen / ".venv" / "bin" / "python"), "video/wp10_lockrun.py",
        "--purpose", "video-wp10-s31-bbb-baseline", "--task", "video WP10 baseline s31-bbb",
        "--expect-min", "10", "--",
    ]  # fmt: skip
    assert replay_args(argv) == [
        "/usr/bin/uv", "run", "--project", str(frozen), "--frozen", "python", "video/replay_v3.py",
        "--wp10", "--no-frames",
        "--record", str(evidence.parent.parent / "record.json"), "--execution", "1",
        "--expect-evidence-dir", str(evidence),
        "--seed", "7", "--out", str(world.raw / "s31-bbb" / "baseline"),
    ]  # fmt: skip
    assert (world.raw / "s31-bbb" / "baseline" / "evidence" / "contacts.jsonl").is_file()
    baseline = json.loads((world.raw / "s31-bbb" / "attempts.json").read_text())["baseline"]
    assert baseline["result"] == "complete" and baseline["reasons"] == []
    again = FakeLauncher(world)
    assert wp10_render.run_plan(world.plan(), context(world, again, baseline=True)) == 0
    assert again.calls == []  # deliverable complete, baseline done
    assert not SEALED.search("\n".join(lines).replace(str(world.tmp), ""))


@pytest.mark.parametrize(
    ("kw", "needle"),
    [
        ({"top_drop": ("orientation", "far_clip_m")}, "lacks ['orientation', 'far_clip_m']"),
        ({"bounds_shift": 0.01}, "is not the requested one"),
    ],
)
def test_an_accepted_attempt_without_the_top_cameras_record_is_a_defect(world, kw, needle):
    world.add("s31-aaa")
    lines = []
    launcher = FakeLauncher(world, [0], **kw)
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 4
    assert not (world.deliver / "s31-aaa").exists()  # nothing invented, nothing delivered
    (line,) = [line for line in lines if ": error (" in line]
    assert line.startswith("s31-aaa: error (Defect); traceback in ")  # deferred T3 M2: the type only
    assert needle not in line
    (trace,) = (world.raw / "s31-aaa").glob("driver-error-*.txt")
    assert needle in trace.read_text()
    state = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())
    assert state["accepted"] == 1  # the launch stays accepted: the next run rebuilds once it is fixed


def test_a_box_from_the_scene_entities_is_a_defect(world):
    world.add("s31-aaa")
    launcher = FakeLauncher(world, [0])
    original = TOP_EXTRA["bounds_source"]
    TOP_EXTRA["bounds_source"] = "scene_entities"
    try:
        assert wp10_render.run_plan(world.plan(), context(world, launcher)) == 4
    finally:
        TOP_EXTRA["bounds_source"] = original
    (trace,) = (world.raw / "s31-aaa").glob("driver-error-*.txt")
    assert "bounds_source 'scene_entities'" in trace.read_text()


def test_incomplete_launches_record_neutral_reasons_from_the_artefacts(world):
    cut = "".join(line for line in GRID_ACTORS.splitlines(keepends=True) if line[0] == "f" or int(line.split(",")[0]) <= 2)
    world.add("s31-aaa")  # the archive runs to t = 30, the replay (cut) to t = 0.04
    launcher = FakeLauncher(world, [(4, "incomplete"), (4, "internal"), 0], frames=False, evidence={"actors": cut})

    def on_call(n):  # the third launch is complete: frames and the whole telemetry
        launcher.frames = n == 3
        launcher.evidence = {"actors": GRID_ACTORS if n == 3 else cut, "rotations": GRID_ROTATIONS}

    launcher.on_call = on_call
    assert wp10_render.run_plan(world.plan(), context(world, launcher)) == 0
    a1, a2, a3 = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())["attempts"]
    assert a1["reasons"] == [
        "hazard telemetry cut short: t = 0.04 s of 30 s",
        "camera frames missing (top 0 of 750, follow 0 of 1; no frames.json: top, follow)",
    ]
    assert a2["reasons"][0] == "replay_v3 stopped on an unexpected error (traceback in replay_v3.traceback.txt)"
    assert a3["result"] == "accepted"  # the archive's longer telemetry is not judged once complete
    for reason in a1["reasons"] + a2["reasons"]:
        assert not SEALED.search(reason)


def test_a_missing_evidence_file_is_named(world):
    world.add("s31-aaa")
    launcher = FakeLauncher(world, [4, 0])
    launcher.on_call = lambda n: None

    def drop(argv, *, cwd, log_path):
        rc = launcher(argv, cwd=cwd, log_path=log_path)
        if len(launcher.calls) == 1:
            (Path(option(replay_args(argv), "--out")) / "evidence" / "contacts.jsonl").unlink()
        return rc

    assert wp10_render.run_plan(world.plan(), context(world, drop)) == 0
    a1 = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())["attempts"][0]
    assert a1["reasons"] == ["evidence file missing: contacts.jsonl"]


def exhaust(world, run_id="s31-aaa", script=None, **kw):
    world.add(run_id)
    launcher = FakeLauncher(world, script or [4] * 5, **{"timeout": True, **kw})
    assert wp10_render.run_plan(world.plan(), context(world, launcher)) == 4
    return world.raw / run_id


def test_finalize_failed_writes_failed_txt_with_each_launchs_reasons(world, monkeypatch, capsys):
    run_dir = exhaust(world)
    monkeypatch.setattr(wp10_render, "RAW_ROOT", world.raw)
    monkeypatch.setattr(wp10_render, "DELIVER_ROOT", world.deliver)
    reason = "The hazard test reached Unity's per-test time limit in every launch."
    assert wp10_render.main(["finalize-failed", "s31-aaa", "--reason", reason]) == 0
    assert str(world.deliver / "s31-aaa" / "FAILED.txt") in capsys.readouterr().out
    assert listing(world.deliver / "s31-aaa") == {"FAILED.txt"}
    text = (world.deliver / "s31-aaa" / "FAILED.txt").read_text()
    assert text == (
        "WP10 render of s31-aaa: not produced.\n"
        "5 launches ended without a complete replay, each an infrastructure failure (R199 allows at most 5):\n"
        + "".join(f"a{n}: suite timed out\n" for n in range(1, 6))
        + reason + "\n"
    )
    assert not SEALED.search(text)
    state = json.loads((run_dir / "attempts.json").read_text())
    assert state["finalized"]["reason"] == reason
    lines = []
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world), log=lines.append)) == 4
    assert "run: failed (FAILED.txt): s31-aaa" in lines  # and nothing launched again


def test_finalize_failed_refuses_a_run_with_fewer_than_five_launches(world):
    world.add("s31-aaa")
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [4, 4, 2]))) == 4
    with pytest.raises(wp10_render.Refused, match="2 launch\\(es\\) recorded, not 5"):
        wp10_render.finalize_failed(world.raw, world.deliver, "s31-aaa", "neutral text")
    assert not (world.deliver / "s31-aaa").exists()


def test_finalize_failed_refuses_when_a_launch_is_not_an_infrastructure_failure(world):
    run_dir = exhaust(world)
    state = json.loads((run_dir / "attempts.json").read_text())
    state["attempts"][2].pop("reasons")  # e.g. a row recorded before PM R213 (exit code only)
    state["attempts"][3]["result"] = "refused"  # a refusal is never a launch and never qualifies
    wp10_render.write_state(run_dir, state)
    with pytest.raises(wp10_render.Refused, match="a3, a4 not a recorded infrastructure failure"):
        wp10_render.finalize_failed(world.raw, world.deliver, "s31-aaa", "neutral text")
    assert not (world.deliver / "s31-aaa").exists()


@pytest.mark.parametrize("reason", ["", "the stored verdict differs", "the run did not pass", "two\nlines " + "x" * 500])
def test_finalize_failed_refuses_a_reason_with_a_sealed_word_or_out_of_shape(world, reason):
    exhaust(world)
    with pytest.raises(wp10_render.Refused):
        wp10_render.finalize_failed(world.raw, world.deliver, "s31-aaa", reason)
    assert not (world.deliver / "s31-aaa").exists()


def test_finalize_failed_refuses_an_accepted_run_and_an_existing_directory(world, monkeypatch):
    world.add("s31-aaa")
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [4, 0]))) == 0
    with pytest.raises(wp10_render.Refused, match="was accepted"):
        wp10_render.finalize_failed(world.raw, world.deliver, "s31-bbb" if False else "s31-aaa", "neutral text")
    run_dir = exhaust(world, "s31-bbb")
    (world.deliver / "s31-bbb").mkdir(parents=True)
    with pytest.raises(wp10_render.Refused, match="move it aside"):
        wp10_render.finalize_failed(world.raw, world.deliver, "s31-bbb", "neutral text")
    assert (run_dir / "attempts.json").is_file()
    monkeypatch.setattr(wp10_render, "RAW_ROOT", world.raw)
    monkeypatch.setattr(wp10_render, "DELIVER_ROOT", world.deliver)
    assert wp10_render.main(["finalize-failed", "s31-zzz", "--reason", "neutral text"]) == 2


def test_plan_and_run_refuse_capture_code_that_is_not_the_pinned_commit(world, monkeypatch):
    """Task 5 review m6: the capture worktrees must be clean at their pins before anything runs."""
    world.add("s31-aaa")
    path, sha = world.request()
    monkeypatch.setattr(wp10_render, "RAW_ROOT", world.raw)
    monkeypatch.setattr(wp10_render, "SOURCES", world.sources)
    base = ["plan", "--request", str(path), "--request-sha256", sha, "--top-first-index", "0"]
    assert wp10_render.main(base) == 0
    recorded = json.loads((world.raw / "plan.json").read_text())["capture_worktrees"]
    assert {r["pin"] for r in recorded.values()} == {s.pin for s in world.sources}
    assert all(r["head"] == r["pin"] and r["clean"] is True and r["problem"] is None for r in recorded.values())
    worktree = world.sources[1].worktree
    (worktree / "untracked.txt").write_text("x")  # untracked files do not matter
    assert wp10_render.main(base) == 0
    (worktree / "DemoFrameCaptureV3.cs").write_text("// edited\n")  # a tracked file differs: refused
    assert wp10_render.main(base) == 2
    launcher = FakeLauncher(world)
    entry = world.plan()[0]
    assert wp10_render.capture_pin(worktree, world.sources[1].pin)["problem"].endswith("tracked files differ from HEAD")
    git(worktree, "checkout", "--", "DemoFrameCaptureV3.cs")
    benchmark = world.sources[0].worktree
    git(benchmark, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "later")
    assert wp10_render.main(base) == 2  # HEAD moved past the pin
    with pytest.raises(wp10_render.Refused, match="is not the pinned"):
        wp10_render.run_plan([entry], context(world, launcher))
    assert launcher.calls == []
    record = wp10_render.capture_pin(world.tmp / "nowhere", "0" * 40)
    assert record["problem"].endswith("git cannot read it (GitError)")


def test_finalize_failed_refuses_when_no_launch_has_a_cause_in_its_artefacts(world):
    """T6 m1: five launches replay_v3 called incomplete with complete artefacts: the controller looks first."""
    run_dir = exhaust(world, script=[(4, "incomplete")] * 5, timeout=False)
    state = json.loads((run_dir / "attempts.json").read_text())
    assert all(a["reasons"] == [wp10_render.UNKNOWN_REASON] for a in state["attempts"])
    with pytest.raises(wp10_render.Refused, match="investigate first"):
        wp10_render.finalize_failed(world.raw, world.deliver, "s31-aaa", "neutral text")
    state["attempts"][4]["reasons"] = ["suite timed out"]  # one launch with a known cause qualifies the run
    wp10_render.write_state(run_dir, state)
    path = wp10_render.finalize_failed(world.raw, world.deliver, "s31-aaa", "neutral text")
    assert f"a1: {wp10_render.UNKNOWN_REASON}" in path.read_text() and "a5: suite timed out" in path.read_text()


def test_finalize_failed_refuses_more_than_five_recorded_launches(world):
    run_dir = exhaust(world)
    state = json.loads((run_dir / "attempts.json").read_text())
    state["attempts"].append({**state["attempts"][-1], "attempt": 6})
    wp10_render.write_state(run_dir, state)
    with pytest.raises(wp10_render.Refused, match="6 launch\\(es\\) recorded, not 5"):
        wp10_render.finalize_failed(world.raw, world.deliver, "s31-aaa", "neutral text")


def test_frames_problems_other_than_missing_files_are_reasons(world):
    """T6 m1: replay_v3's own frames check on what the launch left."""
    world.add("s31-aaa")
    launcher = FakeLauncher(world, [(4, "incomplete"), 0], top_meta={"width": 99})
    launcher.on_call = lambda n: setattr(launcher, "top_meta", {} if n == 2 else {"width": 99})
    assert wp10_render.run_plan(world.plan(), context(world, launcher)) == 0
    a1 = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())["attempts"][0]
    assert a1["reasons"] and all(r.startswith("camera frames: hazard/top") for r in a1["reasons"])
    assert any("99" in r for r in a1["reasons"]) and not any(SEALED.search(r) for r in a1["reasons"])


@pytest.mark.parametrize("closing", ["unwritten", None])
def test_an_unexpected_error_without_a_traceback_file_and_a_lone_traceback_are_named(world, closing):
    world.add("s31-aaa")
    launcher = FakeLauncher(world, [(4, closing), 0])

    def run(argv, *, cwd, log_path):
        rc = launcher(argv, cwd=cwd, log_path=log_path)
        if closing is None and len(launcher.calls) == 1:  # no closing line, but replay_v3 left its traceback
            (Path(option(replay_args(argv), "--out")) / "replay_v3.traceback.txt").write_text("Traceback ...\n")
        return rc

    assert wp10_render.run_plan(world.plan(), context(world, run)) == 0
    a1 = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())["attempts"][0]
    if closing == "unwritten":
        assert a1["reasons"] == ["replay_v3 stopped on an unexpected error (no traceback file)"]
    else:
        assert a1["reasons"] == [
            wp10_render.NO_CLOSING_REASON, "replay_v3 stopped on an unexpected error (replay_v3.traceback.txt written)",
        ]  # fmt: skip


def test_a_delivered_box_other_than_the_plans_is_not_complete(world):
    """T6 m7: a later change of the bounds rule must not leave old deliverables complete."""
    world.add("s31-aaa")
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world))) == 0
    (entry,) = world.plan()
    deliver = world.deliver / "s31-aaa"
    assert wp10_render.deliverable_complete(entry, deliver)
    moved = {**entry, "top_bounds": {**entry["top_bounds"], "argument": "top=0,0.07775,3.6982115,6,0.1555,6.7"}}
    assert not wp10_render.deliverable_complete(moved, deliver)
    nearly = {**entry, "top_bounds": {**entry["top_bounds"], "argument": "top=0.0004,0.07775,3.6982115,6,0.1555,6.603577"}}
    assert wp10_render.deliverable_complete(nearly, deliver)  # within the 1 mm float32 tolerance


def test_the_window_rule_cites_addendum_2_for_the_first_frame(world):
    world.add("s31-aaa")
    zero, one = world.plan(top_first_index=0)[0]["window_rule"], world.plan(top_first_index=1)[0]["window_rule"]
    assert "top camera k = 0 (addendum 2, section 1" in zero and "another index" not in zero
    assert "top camera k = 1 (addendum 2, section 1" in one and "planned with another index" in one


def test_flagged_entries_are_not_run(world):
    world.add("s31-late", ws="22.5")
    launcher = FakeLauncher(world)
    assert wp10_render.run_plan(world.plan(), context(world, launcher)) == 4
    assert launcher.calls == [] and not world.deliver.joinpath("s31-late").exists()


def test_only_selects_and_an_unknown_id_is_refused(world):
    world.add("s31-aaa")
    world.add("s31-bbb")
    launcher = FakeLauncher(world)
    assert wp10_render.run_plan(world.plan(), context(world, launcher), only=["s31-bbb"]) == 0
    assert len(launcher.calls) == 1 and "s31-bbb" in launcher.calls[0]["argv"][3]
    with pytest.raises(wp10_render.Refused):
        wp10_render.run_plan(world.plan(), context(world, launcher), only=["s31-zzz"])


def test_a_missing_worktree_venv_is_refused_before_any_launch(world):
    world.add("s31-aaa")
    (world.sources[0].worktree / ".venv" / "bin" / "python").unlink()
    launcher = FakeLauncher(world)
    with pytest.raises(wp10_render.Refused):
        wp10_render.run_plan(world.plan(), context(world, launcher))
    assert launcher.calls == []


def test_compare_evidence_reports_differences_between_two_evidence_directories(tmp_path):
    """The v1 comparison (kept for ``compare``, trial analysis): no longer part of the deliverable."""
    archive, replay = write_evidence(tmp_path / "archive"), tmp_path / "replay"
    actors = ACTORS.replace("1.206416,0.1555", "1.206516,0.1555", 1).replace("dynamic_actor", "dynamic", 1)
    contacts = CONTACTS.replace('"jackal", "part_a": "wheel_r"', '"jackal", "part_a": "wheel_x"')
    write_evidence(replay, actors=actors, contacts=contacts)
    files = wp10_render.compare_evidence(archive, replay, ("archive", "replay"))
    a = files["telemetry/actors.csv"]
    assert a["byte_identical"] is False and a["numeric_columns"]["pose_x"]["rows_differing"] == 1
    assert a["numeric_columns"]["pose_x"]["max_abs_diff"] == pytest.approx(0.0001)
    assert a["non_numeric_cells_differing"] == 1
    assert a["first_difference"]["column"] == "role"  # line 3: role comes before pose_x
    c = files["contacts.jsonl"]
    assert c["pair_set_equal"] is False and c["pairs_only_in_archive"] == ["ground/pad|jackal/wheel_r"]
    assert c["pairs_only_in_replay"] == ["ground/pad|jackal/wheel_x"]
    assert a["rows"] == {"archive": 4, "replay": 4} and a["first_difference"]["line_archive"] == 3
    # order: ball (0.46), wheel_l (1.2), then wheel_r / wheel_x (1.2, tie by name)
    assert c["first_contact_order_equal"] is False and c["first_divergence"] == {
        "position": 2,
        "archive": {"pair": "ground/pad|jackal/wheel_r", "t": 1.2},
        "replay": {"pair": "ground/pad|jackal/wheel_x", "t": 1.2},
    }
    assert c["first_contact_time_pairs_compared"] == 2 and c["first_contact_time_max_abs_diff"] == 0.0
    assert c["first_contact_time_max_abs_diff_pair"] is None
    # M4: the sha256 of every compared file, both sides
    for name, block in files.items():
        assert block["sha256"] == {
            "archive": hashlib.sha256((archive / name).read_bytes()).hexdigest(),
            "replay": hashlib.sha256((replay / name).read_bytes()).hexdigest(),
        }


def test_run_cli_refuses_a_second_driver_and_a_wrong_sha(world, monkeypatch):
    world.add("s31-aaa")
    path, sha = world.request()
    monkeypatch.setattr(wp10_render, "RAW_ROOT", world.raw)
    monkeypatch.setattr(wp10_render, "DELIVER_ROOT", world.deliver)
    monkeypatch.setattr(wp10_render, "SOURCES", world.sources)
    monkeypatch.setattr(wp10_render, "launch", FakeLauncher(world))
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/uv")
    base = ["run", "--request", str(path), "--top-first-index", "0", "--request-sha256"]
    assert wp10_render.main([*base, "0" * 64]) == 2
    import fcntl

    world.raw.mkdir(parents=True, exist_ok=True)
    with (world.raw / ".wp10_render.lock").open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        assert wp10_render.main([*base, sha]) == 2
    monkeypatch.setattr(wp10_render, "FRAME_SIZE", SIZE)
    before = signal.getsignal(signal.SIGTERM)
    assert wp10_render.main([*base, sha]) == 0
    assert listing(world.deliver / "s31-aaa") == DELIVERABLE
    assert signal.getsignal(signal.SIGTERM) == before  # the driver's stop handler is put back


def test_the_launcher_logs_the_output_and_passes_a_stop_on(tmp_path):
    """The real default launcher, with ``python -c`` children only."""
    log = tmp_path / "a1.log"
    code = "print('lockrun line'); raise SystemExit(4)"
    assert wp10_render.launch([sys.executable, "-c", code], cwd=tmp_path, log_path=log) == 4
    assert "lockrun line" in log.read_text()
    marker = tmp_path / "terminated"
    child = (
        "import pathlib, signal, sys, time\n"
        f"signal.signal(signal.SIGTERM, lambda *a: (pathlib.Path({str(marker)!r}).write_text('x'), sys.exit(0)))\n"
        "time.sleep(30)\n"
    )

    def stop(signum, frame):
        raise wp10_render.Stopped(signum)

    previous = signal.signal(signal.SIGUSR1, stop)
    timer = threading.Timer(1.0, os.kill, (os.getpid(), signal.SIGUSR1))
    timer.start()
    try:
        with pytest.raises(wp10_render.Stopped):
            wp10_render.launch([sys.executable, "-c", child], cwd=tmp_path, log_path=tmp_path / "a2.log")
    finally:
        timer.cancel()
        signal.signal(signal.SIGUSR1, previous)
    assert marker.read_text() == "x"  # the child got SIGTERM and was waited for


# =================================================================================================
# compare
# =================================================================================================
def test_identical_evidence_compares_equal(tmp_path):
    a = write_evidence(tmp_path / "a")
    b = write_evidence(tmp_path / "b")
    files = wp10_render.compare_evidence(a, b)
    actors = files["telemetry/actors.csv"]
    assert actors["byte_identical"] is True and actors["rows"] == {"a": 4, "b": 4}
    assert actors["first_difference"] is None and actors["non_numeric_cells_differing"] == 0
    assert set(actors["numeric_columns"]) == {"t", "pose_x", "pose_y", "pose_z", "vx", "vy", "vz", "wx", "wy", "wz"}
    assert set(actors["non_numeric_columns"]) == {"role", "state"}
    assert all(
        c == {"max_abs_diff": 0.0, "rows_differing": 0, "non_numeric_cells_differing": 0}
        for c in actors["numeric_columns"].values()
    )
    assert actors["sha256"]["a"] == actors["sha256"]["b"] == hashlib.sha256(ACTORS.encode()).hexdigest()
    contacts = files["contacts.jsonl"]
    assert contacts["byte_identical"] and contacts["pair_set_equal"] and contacts["first_contact_order_equal"]
    assert contacts["lines"] == {"a": 7, "b": 7} and contacts["pairs"] == {"a": 3, "b": 3}
    assert contacts["first_divergence"] is None and contacts["first_contact_time_max_abs_diff"] == 0.0
    preroll = files["preroll_contacts.jsonl"]
    assert preroll["pairs"] == {"a": 1, "b": 1} and preroll["first_contact_order_equal"] is True


def test_numbers_compare_by_value_and_rows_by_key(tmp_path):
    a = write_evidence(tmp_path / "a")
    lines = ACTORS.splitlines(keepends=True)
    swapped = lines[0] + lines[2] + lines[1] + lines[3] + lines[4].replace(",active", ",active").replace("1.206416", "1.2064160")
    extra = swapped + "3,0.04,jackal,jackal_chassis,static,1,1,1,0,0,0,0,0,0,active\n"
    b = write_evidence(tmp_path / "b", actors=extra)
    actors = wp10_render.compare_csv(a / "telemetry/actors.csv", b / "telemetry/actors.csv")
    assert actors["byte_identical"] is False and actors["row_order_equal"] is False
    assert actors["rows"] == {"a": 4, "b": 5} and actors["rows_only_in_a"] == 0 and actors["rows_only_in_b"] == 1
    assert actors["numeric_columns"]["pose_x"] == {"max_abs_diff": 0.0, "rows_differing": 0, "non_numeric_cells_differing": 0}
    first = actors["first_difference"]
    assert first["key"] == {"frame": "3", "actor_id": "jackal", "part_id": "jackal_chassis"}
    assert first["line_a"] is None and first["line_b"] == 6 and first["column"] is None


def test_a_row_only_in_a_is_the_first_difference_in_a_order(tmp_path):
    a = write_evidence(tmp_path / "a")
    b = write_evidence(tmp_path / "b", actors="".join(ACTORS.splitlines(keepends=True)[:2] + ACTORS.splitlines(keepends=True)[3:]))
    actors = wp10_render.compare_csv(a / "telemetry/actors.csv", b / "telemetry/actors.csv")
    assert actors["rows_only_in_a"] == 1
    assert actors["first_difference"]["key"]["actor_id"] == "jackal" and actors["first_difference"]["line_a"] == 3
    assert actors["first_difference"]["line_b"] is None


def test_rows_are_matched_by_line_when_a_header_lacks_the_key(tmp_path):
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    a.write_text("x,y\n1,p\n2,q\n")
    b.write_text("x,y\n1,p\n3,q\n")
    block = wp10_render.compare_csv(a, b)
    assert block["first_difference"]["key"] == {"line": 3} and block["first_difference"]["column"] == "x"
    assert block["numeric_columns"] == {"x": {"max_abs_diff": 1.0, "rows_differing": 1, "non_numeric_cells_differing": 0}}
    assert block["non_numeric_columns"] == {"y": {"cells_differing": 0}}


def test_columns_on_one_side_and_a_missing_file(tmp_path):
    a = write_evidence(tmp_path / "a")
    rows = ROTATIONS.splitlines()
    b = write_evidence(tmp_path / "b", rotations=rows[0] + ",extra\n" + "".join(r + ",0\n" for r in rows[1:]))
    rot = wp10_render.compare_csv(a / "telemetry/rotations.csv", b / "telemetry/rotations.csv")
    assert rot["columns_only_in_b"] == ["extra"] and rot["header_equal"] is False
    (b / "preroll_contacts.jsonl").unlink()
    gone = wp10_render.compare_contacts(a / "preroll_contacts.jsonl", b / "preroll_contacts.jsonl", "preroll_begin")
    assert gone["present"] == {"a": True, "b": False} and gone["byte_identical"] is None
    assert gone["pair_set_equal"] is None and gone["lines"] == {"a": 2, "b": None}
    assert gone["sha256"]["b"] is None and gone["first_contact_time_max_abs_diff"] is None


def test_a_nan_or_empty_cell_does_not_make_the_column_non_numeric(tmp_path):
    """M1: max |delta| over the cell pairs numeric on both sides; the others counted apart."""
    a = write_evidence(tmp_path / "a")
    lines = ACTORS.splitlines(keepends=True)
    lines[1] = lines[1].replace("support,0,-0.05", "support,NaN,-0.05")  # pose_x: NaN against 0
    lines[2] = lines[2].replace("1.206416,0.1555", "1.706416,0.1555")  # pose_x: +0.5
    lines[3] = lines[3].replace(",active", ",")  # state: empty against "active"
    b = write_evidence(tmp_path / "b", actors="".join(lines))
    actors = wp10_render.compare_csv(a / "telemetry/actors.csv", b / "telemetry/actors.csv")
    assert actors["numeric_columns"]["pose_x"] == {"max_abs_diff": 0.5, "rows_differing": 1, "non_numeric_cells_differing": 1}
    assert actors["non_numeric_columns"]["state"] == {"cells_differing": 1}
    assert actors["non_numeric_cells_differing"] == 2
    assert actors["first_difference"]["column"] == "pose_x" and actors["first_difference"]["b"] == "NaN"


def test_first_contact_order_is_the_pairs_only_ties_by_name_and_times_apart(tmp_path):
    a = write_evidence(tmp_path / "a")
    rows = CONTACTS.splitlines()
    same_step_swapped = "\n".join(rows[:4] + [rows[5], rows[4]] + rows[6:]) + "\n"
    b = write_evidence(tmp_path / "b", contacts=same_step_swapped)
    c = wp10_render.compare_contacts(a / "contacts.jsonl", b / "contacts.jsonl", "contact")
    assert c["byte_identical"] is False and c["pair_set_equal"] and c["first_contact_order_equal"]
    later = CONTACTS.replace('"t": 1.2, "actor_a": "jackal", "part_a": "wheel_r"', '"t": 0.3, "actor_a": "jackal", "part_a": "wheel_r"')
    d = write_evidence(tmp_path / "d", contacts=later)
    e = wp10_render.compare_contacts(a / "contacts.jsonl", d / "contacts.jsonl", "contact")
    assert e["pair_set_equal"] is True and e["first_contact_order_equal"] is False
    assert e["first_divergence"] == {
        "position": 0,
        "a": {"pair": "ball/ball|ground/pad", "t": 0.46},
        "b": {"pair": "ground/pad|jackal/wheel_r", "t": 0.3},
    }
    assert e["first_contact_time_pairs_compared"] == 3
    assert e["first_contact_time_max_abs_diff"] == pytest.approx(0.9)
    assert e["first_contact_time_max_abs_diff_pair"] == "ground/pad|jackal/wheel_r"
    # I2: every first contact 0.02 s later, the order unchanged: the order is equal, the times are not
    shifted = CONTACTS.replace('"t": 0.46', '"t": 0.48').replace('"t": 1.2', '"t": 1.22')
    f = write_evidence(tmp_path / "f", contacts=shifted)
    g = wp10_render.compare_contacts(a / "contacts.jsonl", f / "contacts.jsonl", "contact")
    assert g["first_contact_order_equal"] is True and g["first_divergence"] is None
    assert g["first_contact_time_max_abs_diff"] == pytest.approx(0.02)
    assert g["first_contact_time_max_abs_diff_pair"] == "ball/ball|ground/pad"  # tie: the earlier in a's order
    # a pair first touching in the same step as another: their order is by name, on both sides
    tie = CONTACTS.replace('"t": 0.46, "actor_a": "ball"', '"t": 1.2, "actor_a": "ball"')
    tie = tie.replace('"t": 0.46, "actor_a": "ground", "part_a": "pad", "actor_b": "ball"', '"t": 1.2, "actor_a": "ground", "part_a": "pad", "actor_b": "ball"')
    h = write_evidence(tmp_path / "h", contacts=tie)
    i = wp10_render.compare_contacts(h / "contacts.jsonl", h / "contacts.jsonl", "contact")
    assert i["first_contact_order_equal"] is True
    first = wp10_render.first_contacts(wp10_render._contact_rows((h / "contacts.jsonl").read_bytes(), "contact")[1])
    assert wp10_render.first_contact_order(first) == [
        "ball/ball|ground/pad", "ground/pad|jackal/wheel_l", "ground/pad|jackal/wheel_r",
    ]  # fmt: skip


def test_a_quaternion_sign_flip_is_not_a_rotation_difference(tmp_path):
    """Final review m1: q and -q are one rotation."""
    a = write_evidence(tmp_path / "a")
    rows = ROTATIONS.splitlines(keepends=True)
    rows[2] = "1,-2,jackal,jackal_chassis,-0,0.00541,-0,-0.99999\n"  # the same rotation as -q
    rows[4] = "2,0.02,jackal,jackal_chassis,0,-0.00541,0.002,0.99999\n"  # a real 0.002 change in qz
    b = write_evidence(tmp_path / "b", rotations="".join(rows))
    rot = wp10_render.compare_csv(a / "telemetry/rotations.csv", b / "telemetry/rotations.csv")
    assert rot["numeric_columns"]["qw"] == {"max_abs_diff": 0.0, "rows_differing": 0, "non_numeric_cells_differing": 0}
    assert rot["numeric_columns"]["qz"]["max_abs_diff"] == 0.002 and rot["numeric_columns"]["qz"]["rows_differing"] == 1
    assert rot["quaternion"]["rows_compared"] == 4 and rot["quaternion"]["rows_sign_flipped"] == 1
    assert rot["quaternion"]["max_distance"] == pytest.approx(0.002)
    assert rot["quaternion"]["rule"] == wp10_render.QUATERNION_RULE and not SEALED.search(wp10_render.QUATERNION_RULE)
    assert rot["first_difference"]["column"] == "qz"  # the flipped row is no difference
    assert "quaternion_sign" not in rot["first_difference"]  # the qz row was not flipped
    rows[2] = "1,-2,jackal,jackal_chassis,-0,0.00541,-0.0001,-0.99999\n"  # -q and a real 0.0001 change in qz
    c = write_evidence(tmp_path / "c", rotations="".join(rows))
    rot = wp10_render.compare_csv(a / "telemetry/rotations.csv", c / "telemetry/rotations.csv")
    assert rot["first_difference"] == {  # T6 m3: the values as compared, and said so
        "key": {"frame": "1", "actor_id": "jackal", "part_id": "jackal_chassis"}, "line_a": 3, "line_b": 3,
        "column": "qz", "a": "0", "b": "0.0001", "quaternion_sign": -1, "b_as_written": "-0.0001",
    }  # fmt: skip
    assert wp10_render.compare_csv(a / "telemetry/actors.csv", b / "telemetry/actors.csv")["quaternion"] is None


def test_the_fake_launcher_writes_replay_v3s_real_layout(world, capsys):
    """Deferred T3 M9: the fake's output passes replay_v3's own camera-frames check, its paths are the
    ones replay_v3 builds, and the driver's --camera / --camera-bounds parse with replay_v3's parsers."""
    import inspect

    from video import frames as frames_module
    from video import replay_v3

    world.add("s31-aaa")
    out = unrecorded_launch(world, "s31-aaa", [0])
    (entry,) = world.plan()
    args = wp10_render.replay_command(entry, out, "/usr/bin/uv")
    cameras = frames_module.check_cameras(
        [replay_v3.parse_camera(option(args[i:], "--camera")) for i, a in enumerate(args) if a == "--camera"], 25
    )
    name, box = replay_v3.parse_camera_bounds(option(args, "--camera-bounds"))  # T6 m5: required, no fallback
    assert name == "top" and box == {"center": [0.0, 0.07775, 3.6982115], "size": [6.0, 0.1555, 6.603577]}
    cameras = [{**c, "bounds": box} if c["name"] == name else c for c in cameras]
    parsed = replay_v3.parse_args(args[args.index("video/replay_v3.py") + 1 :])  # the whole argv, as replay_v3 reads it
    assert parsed.camera == cameras
    stored = {key: Path(entry["evidence_dir"]) / name for key, name in frames_module.PLAYBACK_TELEMETRY.items()}
    assert parsed.playback is True  # T8: playback.json is part of replay_v3's own frames check
    assert parsed.water_surfaces is True and entry["water_surfaces"]  # Round 4: so is visual_overlays (the fixture has water)
    report = frames_module.camera_frames_report(
        out / "frames", ["hazard"], ["hazard"], cameras, size=SIZE, fps=25, playback=stored,
        water_surfaces=frames_module.water_job(entry["water_surfaces"]),
    )
    assert report["ok"], report["problems"]
    assert report["playback"]["sha256"] == hashlib.sha256((out / "frames" / "hazard" / "playback.json").read_bytes()).hexdigest()
    source = inspect.getsource(replay_v3)
    assert 'evidence, frames = out / "evidence", out / "frames"' in source  # a<n>/evidence, a<n>/frames
    assert 'job_path = evidence / "job.json"' in source  # the launch marker
    assert wp10_render.closing_line(out.parent / "a1.log", out) == ("complete", None)
    capsys.readouterr()  # replay_v3's own closing lines, as the driver reads them (T6 m5: required)
    for complete, word in ((True, "complete"), (False, "incomplete")):
        replay_v3._wp10_status(complete, out / "replay.json")
        (out.parent / "x.log").write_text(capsys.readouterr().err)
        assert wp10_render.closing_line(out.parent / "x.log", out) == (word, None)
    from types import SimpleNamespace

    assert replay_v3._sealed_error(SimpleNamespace(out=out), KeyError("x"), launched=True) == 4
    (out.parent / "x.log").write_text(capsys.readouterr().err)
    assert wp10_render.closing_line(out.parent / "x.log", out) == ("incomplete", "traceback in replay_v3.traceback.txt")
    assert (out / "replay_v3.traceback.txt").is_file()


def test_compare_cli_writes_under_the_raw_directory_only(world, monkeypatch, capsys):
    monkeypatch.setattr(wp10_render, "RAW_ROOT", world.raw)
    a = write_evidence(world.tmp / "a")
    b = write_evidence(world.tmp / "b")
    out = world.raw / "s31-aaa" / "compare-archive-baseline.json"
    assert wp10_render.main(["compare", str(a), str(b), "--out", str(world.tmp / "elsewhere.json")]) == 2
    assert wp10_render.main(["compare", str(a), str(b), "--out", str(out)]) == 0
    doc = json.loads(out.read_text())
    assert doc["schema_version"] == "video-wp10-evidence-compare/v1"
    assert doc["a"] == str(a) and doc["b"] == str(b) and doc["files"]["contacts.jsonl"]["byte_identical"]
    assert str(out) in capsys.readouterr().out


@pytest.mark.skipif(not REAL_EVIDENCE.is_dir(), reason="the archived benchmark run is not on this machine")
def test_a_real_archived_pair_against_itself_and_a_perturbed_copy(tmp_path, opened):
    files = wp10_render.compare_evidence(REAL_EVIDENCE, REAL_EVIDENCE)
    assert all(f["byte_identical"] for f in files.values())
    actors = files["telemetry/actors.csv"]
    assert actors["rows"]["a"] == 6404 and actors["first_difference"] is None
    assert files["contacts.jsonl"]["pair_set_equal"] and files["contacts.jsonl"]["pairs"]["a"] >= 1
    assert {Path(p).name for p in opened} <= {"actors.csv", "rotations.csv", "contacts.jsonl", "preroll_contacts.jsonl"}
    copy = tmp_path / "copy"
    (copy / "telemetry").mkdir(parents=True)
    for name in ("telemetry/actors.csv", "telemetry/rotations.csv", "contacts.jsonl", "preroll_contacts.jsonl"):
        shutil.copyfile(REAL_EVIDENCE / name, copy / name)
    text = (copy / "telemetry/rotations.csv").read_text().splitlines(keepends=True)
    fields = text[100].split(",")
    fields[-1] = str(Decimal(fields[-1]) + Decimal("0.5")) + "\n"
    text[100] = ",".join(fields)
    (copy / "telemetry/rotations.csv").write_text("".join(text))
    rot = wp10_render.compare_evidence(REAL_EVIDENCE, copy)["telemetry/rotations.csv"]
    assert rot["numeric_columns"]["qw"] == {"max_abs_diff": 0.5, "rows_differing": 1, "non_numeric_cells_differing": 0}
    assert rot["first_difference"]["line_a"] == 101 and rot["first_difference"]["column"] == "qw"


# =================================================================================================
# brightness
# =================================================================================================
def test_brightness_of_frames_0_1_and_the_follow_frame(world):
    from PIL import Image

    run_dir = world.raw / "s31-aaa"
    top = run_dir / "a2" / "frames" / "hazard" / "top"
    follow = run_dir / "a2" / "frames" / "hazard" / "follow"
    top.mkdir(parents=True)
    follow.mkdir(parents=True)
    Image.new("RGB", (8, 4), (10, 20, 30)).save(top / "frame_000000.png")
    Image.new("RGB", (8, 4), (100, 200, 50)).save(top / "frame_000001.png")
    Image.new("RGB", (8, 4), (0, 0, 0)).save(follow / "frame_000374.png")
    wp10_render.write_state(run_dir, {"schema_version": "video-wp10-attempts/v1", "run_id": "s31-aaa", "attempts": [], "accepted": 2})
    doc = wp10_render.brightness(run_dir)
    assert doc["attempt"] == "a2"
    f0, f1, ft = (doc["frames"][k] for k in ("top_0", "top_1", "follow_tstar"))
    assert (f0["mean_r"], f0["mean_g"], f0["mean_b"]) == (10.0, 20.0, 30.0)
    assert f0["mean_luma_rec709"] == pytest.approx(0.2126 * 10 + 0.7152 * 20 + 0.0722 * 30)
    assert f1["capture_index"] == 1 and ft["capture_index"] == 374
    assert doc["ratio_frame0_to_frame1"]["r"] == pytest.approx(0.1)
    assert doc["ratio_frame0_to_frame1"]["luma_rec709"] == pytest.approx(f0["mean_luma_rec709"] / f1["mean_luma_rec709"])
    assert json.loads((run_dir / "brightness.json").read_text()) == doc
    Image.new("RGB", (8, 4), (0, 0, 0)).save(top / "frame_000001.png")
    assert wp10_render.brightness(run_dir)["ratio_frame0_to_frame1"]["r"] is None


def test_brightness_needs_an_accepted_attempt(world, monkeypatch, capsys):
    run_dir = world.raw / "s31-aaa"
    with pytest.raises(wp10_render.Refused):
        wp10_render.brightness(run_dir)
    monkeypatch.setattr(wp10_render, "RAW_ROOT", world.raw)
    assert wp10_render.main(["brightness", "s31-aaa"]) == 2
    assert wp10_render.main(["brightness", "s31-aaa", "--attempt", "../x"]) == 2
    assert "refused" in capsys.readouterr().err


def test_brightness_cli_prints_the_document(world, monkeypatch, capsys):
    from PIL import Image

    frames = world.raw / "s31-aaa" / "a1" / "frames" / "hazard"
    for camera, k in (("top", 0), ("top", 1), ("follow", 5)):
        (frames / camera).mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (4, 4), (50, 50, 50)).save(frames / camera / f"frame_{k:06d}.png")
    monkeypatch.setattr(wp10_render, "RAW_ROOT", world.raw)
    assert wp10_render.main(["brightness", "s31-aaa", "--attempt", "a1"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["ratio_frame0_to_frame1"]["luma_rec709"] == pytest.approx(1.0)
    assert doc["frames"]["follow_tstar"]["capture_index"] == 5


# =================================================================================================
# Task 8 (PM R222, Lane D addendum 3 and 3a): kinematic playback of the archived telemetry
# =================================================================================================
def evidence_pair(tmp_path, *, archive=None, replay=None):
    """Two evidence directories (archive, replay) with the grid telemetry; ``archive`` / ``replay`` are the
    write_evidence overrides of each (``actors``, ``rotations``)."""
    base = {"actors": GRID_ACTORS, "rotations": GRID_ROTATIONS}
    return (
        write_evidence(tmp_path / "archive", **{**base, **(archive or {})}),
        write_evidence(tmp_path / "replay", **{**base, **(replay or {})}),
    )


def test_the_playback_command_line_option_and_the_capture_text_are_what_replay_v3_reads(world):
    world.add("s31-aaa")
    (entry,) = world.plan()
    args = wp10_render.replay_command(entry, Path("/out"), "/usr/bin/uv")
    assert args[args.index("--camera-bounds") + 2] == "--playback" and args.count("--playback") == 1
    assert "--playback" not in wp10_render.replay_command(entry, Path("/out"), "/usr/bin/uv", baseline=True)
    from video import replay_v3

    parsed = replay_v3.parse_args(args[args.index("video/replay_v3.py") + 1 :])
    assert parsed.playback is True and parsed.capture_episodes == ["hazard"]


# --- the plan-time sample check (addendum 3a) ---------------------------------------------------------------
def test_plan_flags_a_part_without_a_sample_at_a_capture_time_naming_the_first_part_and_frame(world):
    world.add("s31-ok")
    world.add("s31-aaa", actors=grid_actors(skip={("jackal_chassis", 5)}), rotations=grid_rotations(skip={("pad", 2)}))
    ok, bad = world.plan()
    assert ok["flags"] == [] and ok["playback_samples"] == {
        "parts": 2, "capture_times": 750, "samples_missing": 0, "first_missing": None, "duplicate_rows": 0,
        "first_duplicate": None,
    } and ok["playback_samples_problem"] is None
    assert bad["flags"] == ["telemetry_sample_missing"]
    # the smallest k first: ground/pad at k = 2 in rotations.csv (t = 0.12), before jackal_chassis at k = 5
    assert bad["playback_samples"]["first_missing"] == {
        "actor_id": "ground", "part_id": "pad", "file": "telemetry/rotations.csv", "capture_index": 2, "t": 0.12,
    }
    assert bad["playback_samples"]["samples_missing"] == 2
    assert bad["playback_samples_problem"] == "ground/pad has no row at t = 0.12 s (capture index 2) in telemetry/rotations.csv"
    assert not SEALED.search(bad["playback_samples_problem"])


def test_a_sample_is_the_row_whose_t_equals_t_k_as_a_number_and_nothing_near_it_counts(world):
    lines = GRID_ACTORS.splitlines(keepends=True)
    spelled = "".join(line.replace(",0.04,", ",0.040000,") if ",jackal_chassis," in line else line for line in lines)
    world.add("s31-spelled", actors=spelled)  # the same number, another spelling: the same row
    near = "".join(line.replace(",0.04,", ",0.0400001,") if ",jackal_chassis," in line else line for line in lines)
    world.add("s31-near", actors=near)  # 1e-7 away is not t_0: no hold, no tolerance
    pre_roll_only = "".join(line for line in lines if not line.split(",")[1].startswith("30"))
    world.add("s31-short", actors=pre_roll_only)
    spelled_entry, near_entry, short_entry = world.plan()
    assert spelled_entry["flags"] == []
    assert near_entry["flags"] == ["telemetry_sample_missing"]
    assert near_entry["playback_samples"]["first_missing"]["capture_index"] == 0
    assert short_entry["playback_samples"]["first_missing"]["capture_index"] == 749
    assert short_entry["playback_samples"]["first_missing"]["t"] == 30.0


def test_the_pre_roll_is_not_rendered_so_a_part_without_pre_roll_rows_is_fine(world):
    world.add("s31-aaa", actors=grid_actors(pre_roll=False), rotations=grid_rotations(pre_roll=False))
    (entry,) = world.plan()
    assert entry["flags"] == [] and entry["playback_samples"]["samples_missing"] == 0


def test_plan_flags_unreadable_telemetry_apart_from_missing_samples(world):
    world.add("s31-aaa", rotations="frame,t,actor_id,part_id,qx,qy,qz\n1,0.04,a,b,0,0,0\n")  # no qw column
    world.add("s31-bbb")
    (Path(world.entries[1]["evidence_dir"]) / "telemetry" / "rotations.csv").unlink()
    a, b = world.plan()
    assert a["flags"] == ["telemetry_unreadable"] and "lacks the columns ['qw']" in a["playback_samples_problem"]
    assert b["flags"] == ["telemetry_unreadable"] and "FileNotFoundError" in b["playback_samples_problem"]
    assert a["playback_samples"] is None


def test_a_flagged_sample_is_not_run_and_the_log_names_the_part_and_frame(world):
    world.add("s31-aaa", actors=grid_actors(skip={("jackal_chassis", 5)}))
    lines = []
    launcher = FakeLauncher(world, [0])
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 4
    assert launcher.calls == []
    assert any(
        "s31-aaa: flagged (telemetry_sample_missing); not run: jackal/jackal_chassis has no row at t = 0.24 s "
        "(capture index 5) in telemetry/actors.csv" in line for line in lines
    )
    assert not SEALED.search("\n".join(lines).replace(str(world.tmp), ""))


# --- the pose check (addendum 3 section 3 and 3b) --------------------------------------------------------------
def test_identical_telemetry_is_ok_and_the_archived_quaternion_is_normalised_first(tmp_path):
    archive, replay = evidence_pair(tmp_path)
    check = wp10_render.pose_check(archive, replay)
    assert check["ok"] is True and check["first_violation"] is None and check["reason"] is None
    assert check["position"]["max_abs_diff"] == 0.0 and check["position"]["samples_compared"] == 1500
    # the archived (0, -0.00541, 0, 0.99999) has length 1.0000046: scaled to 1 it is 4.6e-6 from the row written
    # in the replay; nothing is made of the replay's own length
    q = check["quaternion"]
    assert q["samples_compared"] == 1500 and q["violations"] == 0
    assert q["max_abs_diff"] == pytest.approx(4.6e-6, abs=2e-7) and q["max_abs_diff_at"]["component"] == "qw"
    assert q["max_abs_diff_at"]["actor_id"] == "jackal" and q["max_abs_diff_at"]["capture_index"] == 0
    assert check["tolerances"] == {"position_m": 1e-05, "quaternion_component": 1e-05}
    assert check["capture_times"] == 750 and check["parts"] == {"archived": 2, "only_in_replay": 0}


def test_the_archived_row_is_the_one_that_is_normalised(tmp_path):
    five_decimals = grid_rotations(moves={k: (0, 0, 0, 0.99999) for k in range(750)})
    archive, replay = evidence_pair(
        tmp_path, archive={"rotations": five_decimals}, replay={"rotations": grid_rotations(moves={k: (0, 0, 0, 1) for k in range(750)})}
    )
    check = wp10_render.pose_check(archive, replay)
    assert check["ok"] is True and check["quaternion"]["max_abs_diff"] == 0.0  # (0, 0, 0, 0.99999) / 0.99999 = q


def test_a_position_difference_is_judged_per_coordinate_in_exact_decimals_with_the_limit_inclusive(tmp_path):
    x, y, z = JACKAL_POSE
    # the writer rounds every coordinate on its own: one unit (1e-5) off in all three is within the tolerance. A float64
    # difference of 1.206426 - 1.206416 is 1.0000000000287557e-05, which a float comparison would fail.
    one_unit = {3: (round(x + 0.00001, 6), round(y + 0.00001, 6), round(z + 0.00001, 6))}
    archive, replay = evidence_pair(tmp_path, replay={"actors": grid_actors(moves=one_unit)})
    assert abs(float(JACKAL_POSE[0]) - 1.206426) > 1e-05  # the float64 trap this test stands for
    check = wp10_render.pose_check(archive, replay)
    assert check["ok"] is True and check["position"]["violations"] == 0
    assert check["position"]["max_abs_diff"] == 1e-05  # float(Decimal("0.000010")) exactly
    assert check["position"]["max_abs_diff_at"] | {"component": None} == {
        "kind": "position", "actor_id": "jackal", "part_id": "jackal_chassis", "capture_index": 3, "t": 0.16, "component": None,
    }
    over = {3: (round(x + 0.000011, 6), y, z), 9: (round(x + 0.0002, 6), y, z)}
    archive2, replay2 = evidence_pair(tmp_path / "2", replay={"actors": grid_actors(moves=over)})
    check = wp10_render.pose_check(archive2, replay2)
    assert check["ok"] is False and check["position"]["violations"] == 2
    assert check["first_violation"] | {"abs_diff": None} == {
        "kind": "position", "actor_id": "jackal", "part_id": "jackal_chassis", "capture_index": 3, "t": 0.16,
        "problem": "differs", "abs_diff": None, "limit": 1e-05, "component": "pose_x",
    }
    assert check["first_violation"]["abs_diff"] == pytest.approx(1.1e-05)
    assert check["position"]["max_abs_diff"] == pytest.approx(0.0002)
    assert check["reason"] == (
        "jackal/jackal_chassis at capture index 3 (t = 0.16 s): the replayed position differs from the archived row by "
        f"{wp10_render._fmt(check['first_violation']['abs_diff'])} m in pose_x (limit 0.00001 m); "
        f"largest differences over the run: position {wp10_render._fmt(check['position']['max_abs_diff'])} m, rotation component "
        f"{wp10_render._fmt(check['quaternion']['max_abs_diff'])}"
    )
    assert not SEALED.search(check["reason"])


def test_q_and_minus_q_are_one_rotation_and_a_component_over_the_limit_is_not(tmp_path):
    flipped = {k: (0, 0.00541, 0, -0.99999) for k in range(750)}
    archive, replay = evidence_pair(tmp_path, replay={"rotations": grid_rotations(moves=flipped)})
    check = wp10_render.pose_check(archive, replay)
    assert check["ok"] is True and check["quaternion"]["samples_sign_flipped"] == 750
    assert check["quaternion"]["max_abs_diff"] == pytest.approx(4.6e-6, abs=2e-7)
    wrong = {40: (0.00002, -0.00541, 0, 0.99999)}  # qx 2e-5 away
    archive2, replay2 = evidence_pair(tmp_path / "2", replay={"rotations": grid_rotations(moves=wrong)})
    check = wp10_render.pose_check(archive2, replay2)
    assert check["ok"] is False and check["quaternion"]["violations"] == 1 and check["position"]["violations"] == 0
    first = check["first_violation"]
    assert (first["kind"], first["actor_id"], first["capture_index"], first["component"]) == ("quaternion", "jackal", 40, "qx")
    assert first["abs_diff"] == pytest.approx(2e-5) and first["limit"] == 1e-05
    assert check["reason"].startswith(
        "jackal/jackal_chassis at capture index 40 (t = 1.64 s): the replayed rotation differs from the archived row by 0.00002 in qx (limit 0.00001)"
    )


def test_a_missing_row_or_a_missing_file_or_a_non_number_is_a_violation(tmp_path):
    archive, replay = evidence_pair(tmp_path / "1", replay={"actors": grid_actors(skip={("jackal_chassis", 7)})})
    check = wp10_render.pose_check(archive, replay)
    assert check["ok"] is False and check["position"]["missing_in_replay"] == 1
    assert check["first_violation"]["problem"] == "missing_in_replay" and check["first_violation"]["capture_index"] == 7
    assert check["reason"].startswith("jackal/jackal_chassis at capture index 7 (t = 0.32 s): the replayed telemetry has no row for it")
    archive, replay = evidence_pair(tmp_path / "2", archive={"actors": grid_actors(skip={("pad", 1)})})
    check = wp10_render.pose_check(archive, replay)
    assert check["position"]["missing_in_archive"] == 1 and "the archived telemetry has no row for it" in check["reason"]
    archive, replay = evidence_pair(tmp_path / "3")
    (replay / "telemetry" / "rotations.csv").unlink()
    check = wp10_render.pose_check(archive, replay)
    assert check["ok"] is False and check["replayed_unreadable"] == {"telemetry/rotations.csv": "FileNotFoundError"}
    assert check["quaternion"]["missing_in_replay"] == 1500 and check["first_violation"]["capture_index"] == 0
    archive, replay = evidence_pair(tmp_path / "4", replay={"actors": GRID_ACTORS.replace(",0.04,jackal,jackal_chassis,dynamic_actor,1.206416,", ",0.04,jackal,jackal_chassis,dynamic_actor,nan,", 1)})
    assert wp10_render.pose_check(archive, replay)["first_violation"]["problem"] == "not_a_number"
    zero = grid_rotations(moves={0: (0, 0, 0, 0)})
    archive, replay = evidence_pair(tmp_path / "5", archive={"rotations": zero})
    check = wp10_render.pose_check(archive, replay)
    assert check["first_violation"]["problem"] == "not_a_number" and "length 0" in check["reason"]


def test_the_first_violation_is_the_smallest_capture_index_then_position_before_rotation(tmp_path):
    x, y, z = JACKAL_POSE
    archive, replay = evidence_pair(
        tmp_path / "1",
        replay={"actors": grid_actors(moves={10: (x + 1, y, z)}), "rotations": grid_rotations(moves={5: (0.1, 0, 0, 0.99)})},
    )
    first = wp10_render.pose_check(archive, replay)["first_violation"]
    assert (first["kind"], first["capture_index"]) == ("quaternion", 5)
    archive, replay = evidence_pair(
        tmp_path / "2",
        replay={"actors": grid_actors(moves={5: (x + 1, y, z)}), "rotations": grid_rotations(moves={5: (0.1, 0, 0, 0.99)})},
    )
    assert wp10_render.pose_check(archive, replay)["first_violation"]["kind"] == "position"


def test_the_two_tolerances_are_module_constants_recorded_in_the_check_and_in_the_rule_texts(tmp_path, monkeypatch):
    assert wp10_render.POSITION_TOL == Decimal("0.00001") and wp10_render.QUATERNION_TOL == Decimal("0.00001")
    assert "at most 0.00001" in wp10_render.POSE_RULES["position"]
    assert wp10_render.POSE_RULES["quaternion"].startswith("archived quaternion normalised, sign-unified, component-wise at most 0.00001")
    x, y, z = JACKAL_POSE
    archive, replay = evidence_pair(tmp_path, replay={"actors": grid_actors(moves={3: (round(x + 0.00005, 6), y, z)})})
    assert wp10_render.pose_check(archive, replay)["ok"] is False
    monkeypatch.setattr(wp10_render, "POSITION_TOL", Decimal("0.0001"))  # a one-line change
    check = wp10_render.pose_check(archive, replay)
    assert check["ok"] is True and check["tolerances"]["position_m"] == 0.0001 and check["position"]["limit"] == 0.0001
    monkeypatch.setattr(wp10_render, "QUATERNION_TOL", Decimal("0.000001"))
    check = wp10_render.pose_check(archive, replay)
    assert check["ok"] is False and check["first_violation"]["kind"] == "quaternion"
    assert check["tolerances"] == {"position_m": 0.0001, "quaternion_component": 1e-06}
    assert not SEALED.search(json.dumps(check))


# --- a render defect (no deliverable, finalize-failed) -------------------------------------------------------------
def moved_jackal(k=100, dx=0.00002):
    x, y, z = JACKAL_POSE
    return {"actors": grid_actors(moves={k: (round(x + dx, 6), y, z)})}


def test_a_replay_that_is_not_the_archive_is_a_render_defect_with_no_deliverable(world):
    world.add("s31-aaa")
    lines = []
    launcher = FakeLauncher(world, [0], evidence=moved_jackal())
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 4
    assert not (world.deliver / "s31-aaa").exists() and len(launcher.calls) == 1
    state = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())
    assert state["accepted"] == 1 and state["attempts"][0]["result"] == "accepted"  # the launch itself was complete
    defect = state["render_defect"]
    assert defect["attempt"] == 1
    assert re.fullmatch(
        r"jackal/jackal_chassis at capture index 100 \(t = 4\.04 s\): the replayed position differs from the archived row "
        r"by 0\.00002 m in pose_x \(limit 0\.00001 m\); largest differences over the run: position 0\.00002 m, rotation component 0\.0000\d+",
        defect["reason"],
    ), defect["reason"]
    assert defect["first_violation"]["capture_index"] == 100 and defect["position_max_abs_diff_m"] == pytest.approx(2e-5)
    assert any(f"s31-aaa: render defect in a1: {defect['reason']}" in line for line in lines)
    assert "run: render defect (FAILED.txt only by finalize-failed): s31-aaa" in lines
    assert any(line.startswith("run: summary:") and "render defect (FAILED.txt only by finalize-failed) 1" in line for line in lines)
    assert not SEALED.search("\n".join(lines).replace(str(world.tmp), "")) and not SEALED.search(json.dumps(defect))
    # the next run does not launch again; it checks the accepted attempt again
    again, lines2 = FakeLauncher(world, [0]), []
    assert wp10_render.run_plan(world.plan(), context(world, again, log=lines2.append)) == 4
    assert again.calls == [] and "run: render defect (FAILED.txt only by finalize-failed): s31-aaa" in lines2


def test_finalize_failed_writes_the_render_defect_with_part_frame_and_differences(world, monkeypatch):
    world.add("s31-aaa")
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [0], evidence=moved_jackal()))) == 4
    state = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())
    reason = "Unity's own telemetry of the playback differs from the archive."
    path = wp10_render.finalize_failed(world.raw, world.deliver, "s31-aaa", reason)
    assert listing(world.deliver / "s31-aaa") == {"FAILED.txt"}
    text = path.read_text()
    assert text == (
        "WP10 render of s31-aaa: not produced.\n"
        "The render was a kinematic playback of the archived telemetry; the replay's telemetry is not the archived one:\n"
        f"{state['render_defect']['reason']}\n{reason}\n"
    )
    assert not SEALED.search(text)
    assert json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())["finalized"]["reason"] == reason
    lines = []
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world), log=lines.append)) == 4
    assert "run: failed (FAILED.txt): s31-aaa" in lines
    with pytest.raises(wp10_render.Refused, match="exists: move it aside"):
        wp10_render.finalize_failed(world.raw, world.deliver, "s31-aaa", reason)


def test_finalize_failed_for_a_defect_still_refuses_an_unneutral_reason_and_a_defect_that_is_gone(world):
    world.add("s31-aaa")
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [0], evidence=moved_jackal()))) == 4
    with pytest.raises(wp10_render.Refused, match="sealed word"):
        wp10_render.finalize_failed(world.raw, world.deliver, "s31-aaa", "the replay did not pass the check")
    # the accepted attempt's telemetry is put right: the next run delivers, and nothing is left to finalize
    replay_evidence = world.raw / "s31-aaa" / "a1" / "evidence" / "telemetry"
    (replay_evidence / "actors.csv").write_text(GRID_ACTORS, encoding="utf-8")
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world))) == 0
    assert "render_defect" not in json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())
    with pytest.raises(wp10_render.Refused, match="was accepted"):
        wp10_render.finalize_failed(world.raw, world.deliver, "s31-aaa", "neutral text")


def test_a_defect_recorded_without_a_reason_is_refused(world):
    world.add("s31-aaa")
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [0], evidence=moved_jackal()))) == 4
    run_dir = world.raw / "s31-aaa"
    state = json.loads((run_dir / "attempts.json").read_text())
    state["render_defect"]["reason"] = ""
    wp10_render.write_state(run_dir, state)
    with pytest.raises(wp10_render.Refused, match="has no reason"):
        wp10_render.finalize_failed(world.raw, world.deliver, "s31-aaa", "neutral text")


def test_finalize_failed_for_a_flagged_sample_recomputes_the_entry_from_the_request(world, monkeypatch):
    world.add("s31-ok")
    world.add("s31-aaa", actors=grid_actors(skip={("jackal_chassis", 5)}))
    path, sha = world.request()
    monkeypatch.setattr(wp10_render, "RAW_ROOT", world.raw)
    monkeypatch.setattr(wp10_render, "DELIVER_ROOT", world.deliver)
    monkeypatch.setattr(wp10_render, "SOURCES", world.sources)
    # without a plan.json nothing says the run is flagged
    assert wp10_render.main(["finalize-failed", "s31-aaa", "--reason", "neutral text"]) == 2
    assert wp10_render.main(["plan", "--request", str(path), "--request-sha256", sha, "--top-first-index", "0"]) == 4
    assert wp10_render.main(["finalize-failed", "s31-ok", "--reason", "neutral text"]) == 2  # not flagged, never launched
    assert not (world.deliver / "s31-ok").exists()
    reason = "The archived telemetry has a gap at that time."
    assert wp10_render.main(["finalize-failed", "s31-aaa", "--reason", reason]) == 0
    text = (world.deliver / "s31-aaa" / "FAILED.txt").read_text()
    assert text == (
        "WP10 render of s31-aaa: not produced.\n"
        "The archived telemetry has no sample for a capture time (Lane D addendum 3a), so the run cannot be rendered:\n"
        "jackal/jackal_chassis has no row at t = 0.24 s (capture index 5) in telemetry/actors.csv\n"
        f"{reason}\n"
    )
    assert not SEALED.search(text) and listing(world.deliver / "s31-aaa") == {"FAILED.txt"}
    state = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())
    assert state["attempts"] == [] and state["finalized"]["reason"] == reason
    lines = []
    launcher = FakeLauncher(world)
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append), only=["s31-aaa"]) == 4
    assert launcher.calls == [] and "run: failed (FAILED.txt): s31-aaa" in lines
    # plan.json names the request by its sha256: a changed request is not trusted
    path.write_text(path.read_text() + " ")
    assert wp10_render.planned_entry(world.raw, "s31-aaa") is None


# --- playback.json in the accepted attempt ----------------------------------------------------------------------
def test_a_playback_json_of_other_telemetry_makes_the_launch_incomplete_with_a_neutral_reason(world):
    world.add("s31-aaa")
    other = {"telemetry": {k: {"path": "x", "sha256": "f" * 64} for k in ("actors", "rotations")}}
    launcher = FakeLauncher(world, [(4, "incomplete"), (4, "incomplete"), 0], playback=other)
    launcher.on_call = lambda n: setattr(launcher, "playback", False if n == 2 else (None if n == 3 else other))
    assert wp10_render.run_plan(world.plan(), context(world, launcher)) == 0
    a1, a2, a3 = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())["attempts"]
    assert a1["reasons"] == [
        f"camera frames: hazard/playback.json: {k}: the capture read a file with sha256 {'f' * 64!r}, the stored file has "
        + hashlib.sha256((Path(world.entries[0]["evidence_dir"]) / "telemetry" / f"{k}.csv").read_bytes()).hexdigest()
        for k in ("actors", "rotations")
    ]
    assert a2["reasons"] == ["camera frames: hazard/playback.json: unreadable (FileNotFoundError)"]
    assert a3["result"] == "accepted"
    for reason in a1["reasons"] + a2["reasons"]:
        assert not SEALED.search(reason)


@pytest.mark.parametrize("change", [{"parts_following_parent": "jackal/wheel_l"}, {"telemetry_parts_not_in_scene": None}])
def test_an_accepted_attempt_whose_playback_json_lacks_the_part_lists_is_a_defect(world, change):
    world.add("s31-aaa")
    lines = []
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [0], playback=change), log=lines.append)) == 4
    assert not (world.deliver / "s31-aaa").exists()
    (line,) = [line for line in lines if ": error (" in line]
    assert line.startswith("s31-aaa: error (Defect); traceback in ")
    (trace,) = (world.raw / "s31-aaa").glob("driver-error-*.txt")
    assert "playback.json" in trace.read_text()
    assert json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())["accepted"] == 1


def test_an_old_deliverable_without_the_rendering_text_is_not_complete(world):
    world.add("s31-aaa")
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [0]))) == 0
    (entry,) = world.plan()
    deliver = world.deliver / "s31-aaa"
    assert wp10_render.deliverable_complete(entry, deliver)
    doc = json.loads((deliver / "frames.json").read_text())
    del doc["rendering"]
    (deliver / "frames.json").write_text(json.dumps(doc))
    assert not wp10_render.deliverable_complete(entry, deliver)


# --- a duplicated (t, actor_id, part_id) row is a defect, never resolved (controller note 3) -----------------------
def with_duplicate(text, needle):
    """``text`` with the first line containing ``needle`` written twice."""
    out, done = [], False
    for line in text.splitlines(keepends=True):
        out.append(line)
        if needle in line and not done:
            out.append(line)
            done = True
    assert done
    return "".join(out)


def test_plan_flags_a_duplicated_row_naming_the_key_even_in_the_pre_roll(world):
    world.add("s31-capture", actors=with_duplicate(GRID_ACTORS, ",0.12,jackal,jackal_chassis,"))
    world.add("s31-preroll", rotations=with_duplicate(GRID_ROTATIONS, ",-2,ground,pad,"))
    world.add("s31-both", actors=with_duplicate(grid_actors(skip={("pad", 4)}), ",0.12,jackal,jackal_chassis,"))
    world.add("s31-ok")
    capture, pre_roll, both, ok = world.plan()
    assert capture["flags"] == ["telemetry_duplicate_row"] and ok["flags"] == []
    assert capture["playback_samples"]["duplicate_rows"] == 1 and capture["playback_samples"]["samples_missing"] == 0
    assert capture["playback_samples"]["first_duplicate"] == {
        "file": "telemetry/actors.csv", "actor_id": "jackal", "part_id": "jackal_chassis", "t": 0.12,
    }
    assert capture["playback_samples_problem"] == "jackal/jackal_chassis has two rows at t = 0.12 s in the archived telemetry/actors.csv"
    assert pre_roll["flags"] == ["telemetry_duplicate_row"]
    assert pre_roll["playback_samples_problem"] == "ground/pad has two rows at t = -2 s in the archived telemetry/rotations.csv"
    assert both["flags"] == ["telemetry_sample_missing", "telemetry_duplicate_row"]
    assert both["playback_samples_problem"].count("; ") == 1
    assert not SEALED.search(capture["playback_samples_problem"] + pre_roll["playback_samples_problem"])


def test_a_duplicated_row_in_the_archive_or_the_replay_is_a_violation_before_any_difference(tmp_path):
    dup = with_duplicate(GRID_ACTORS, ",0.12,jackal,jackal_chassis,")
    archive, replay = evidence_pair(tmp_path / "1", archive={"actors": dup})
    check = wp10_render.pose_check(archive, replay)
    assert check["ok"] is False and check["duplicate_rows"] == {"archive": 1, "replay": 0}
    assert check["first_violation"] == {
        "kind": "duplicate", "side": "archive", "file": "telemetry/actors.csv", "actor_id": "jackal",
        "part_id": "jackal_chassis", "t": 0.12, "capture_index": 2, "problem": "duplicate_row", "abs_diff": None, "limit": None,
    }
    assert check["reason"] == "jackal/jackal_chassis has two rows at t = 0.12 s in the archived telemetry/actors.csv"
    # in the replay's rotations, in the pre-roll (no capture index), and before a real position difference at k = 3
    x, y, z = JACKAL_POSE
    rot = with_duplicate(GRID_ROTATIONS, ",-2,jackal,jackal_chassis,")
    archive, replay = evidence_pair(tmp_path / "2", replay={"rotations": rot, "actors": grid_actors(moves={3: (x + 1, y, z)})})
    check = wp10_render.pose_check(archive, replay)
    assert check["duplicate_rows"] == {"archive": 0, "replay": 1} and check["position"]["violations"] == 1
    assert check["first_violation"]["side"] == "replay" and check["first_violation"]["capture_index"] is None
    assert check["reason"] == "jackal/jackal_chassis has two rows at t = -2 s in the replayed telemetry/rotations.csv"
    assert not SEALED.search(check["reason"])
    # both sides: the archive's is named first
    archive, replay = evidence_pair(tmp_path / "3", archive={"actors": dup}, replay={"actors": dup})
    check = wp10_render.pose_check(archive, replay)
    assert check["duplicate_rows"] == {"archive": 1, "replay": 1} and check["first_violation"]["side"] == "archive"


def test_a_replay_with_a_duplicated_row_is_a_render_defect_and_finalize_names_the_key(world):
    world.add("s31-aaa")
    dup = with_duplicate(GRID_ACTORS, ",4.04,jackal,jackal_chassis,")
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [0], evidence={"actors": dup}))) == 4
    assert not (world.deliver / "s31-aaa").exists()
    state = json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())
    assert state["render_defect"]["reason"] == "jackal/jackal_chassis has two rows at t = 4.04 s in the replayed telemetry/actors.csv"
    path = wp10_render.finalize_failed(world.raw, world.deliver, "s31-aaa", "neutral text")
    assert state["render_defect"]["reason"] in path.read_text() and not SEALED.search(path.read_text())


def test_finalize_failed_for_a_flagged_duplicate_recomputes_the_entry(world, monkeypatch):
    world.add("s31-aaa", rotations=with_duplicate(GRID_ROTATIONS, ",0.04,jackal,jackal_chassis,"))
    path, sha = world.request()
    monkeypatch.setattr(wp10_render, "RAW_ROOT", world.raw)
    monkeypatch.setattr(wp10_render, "DELIVER_ROOT", world.deliver)
    monkeypatch.setattr(wp10_render, "SOURCES", world.sources)
    assert wp10_render.main(["plan", "--request", str(path), "--request-sha256", sha, "--top-first-index", "0"]) == 4
    assert wp10_render.main(["finalize-failed", "s31-aaa", "--reason", "The archive repeats a row."]) == 0
    assert (world.deliver / "s31-aaa" / "FAILED.txt").read_text() == (
        "WP10 render of s31-aaa: not produced.\n"
        "The archived telemetry lists a row twice (the same t, actor_id and part_id), so the run cannot be rendered:\n"
        "jackal/jackal_chassis has two rows at t = 0.04 s in the archived telemetry/rotations.csv\n"
        "The archive repeats a row.\n"
    )
    lines = []
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world), log=lines.append)) == 4
    assert "run: failed (FAILED.txt): s31-aaa" in lines


def test_the_capture_pins_are_full_commit_ids_in_one_place_per_source():
    pins = [source.pin for source in wp10_render.SOURCES]
    assert len(pins) == 3 and all(re.fullmatch(r"[0-9a-f]{40}", pin) for pin in pins) and len(set(pins)) == 3


# =================================================================================================
# Task 9 (pre-batch fixes from the Task 8 review): per-run texts, the batch stop, short numbers
# =================================================================================================
def test_the_alignment_rule_states_this_runs_first_telemetry_time(world):
    benchmark = grid_actors().replace("1,-2,", "1,-2.06,", 2)  # a benchmark-like archive: pre-roll from -2.06 s
    world.add("s31-bench", actors=benchmark)
    world.add("s31-parent", actors=grid_actors().replace("1,-2,", "1,-2.16,", 2))
    world.add("s31-nopre", actors=grid_actors(pre_roll=False), rotations=grid_rotations(pre_roll=False))
    rules = {}
    for run_id in ("s31-bench", "s31-parent", "s31-nopre"):
        entry = next(e for e in world.plan() if e["run_id"] == run_id)
        rules[run_id] = wp10_render.alignment_rule(wp10_render.first_telemetry_time(Path(entry["evidence_dir"])))
    assert "starts at -2.06 s (the pre-roll, t < 0);" in rules["s31-bench"]
    assert "starts at -2.16 s (the pre-roll, t < 0);" in rules["s31-parent"]
    assert "starts at 0.04 s;" in rules["s31-nopre"] and "pre-roll, t < 0" not in rules["s31-nopre"]
    for text in (*rules.values(), wp10_render.LIMITATIONS):
        assert not SEALED.search(text)


def test_the_delivered_frames_json_carries_the_runs_own_first_time(world):
    archive = grid_actors().replace("1,-2,", "1,-2.06,", 2)
    world.add("s31-aaa", actors=archive)
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [0], evidence={"actors": archive}))) == 0
    frames = json.loads((world.deliver / "s31-aaa" / "frames.json").read_text())
    assert "telemetry starts at -2.06 s (the pre-roll, t < 0)" in frames["alignment_rule"]
    assert "-2.16" not in frames["alignment_rule"] and not SEALED.search(frames["alignment_rule"] + frames["limitations"])


def test_two_render_defects_in_a_row_stop_the_batch(world):
    for run_id in ("s31-aaa", "s31-bbb", "s31-ccc"):
        world.add(run_id)
    lines = []
    launcher = FakeLauncher(world, [0] * 3, evidence=moved_jackal())
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 5
    assert len(launcher.calls) == 2 and "run: not reached: s31-ccc" in lines
    assert "run: stopped early: 2 entries in a row exhausted or with a render defect" in lines
    assert "run: render defect (FAILED.txt only by finalize-failed): s31-aaa s31-bbb" in lines


def test_an_exhausted_entry_and_a_render_defect_count_together_in_either_order(world):
    for run_id in ("s31-aaa", "s31-bbb", "s31-ccc"):
        world.add(run_id)
    lines = []
    launcher = FakeLauncher(world, [4] * 5 + [0, 0], evidence=moved_jackal())  # exhausted, then a defect
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 5
    assert len(launcher.calls) == 6 and "run: not reached: s31-ccc" in lines
    lines.clear()
    for run_id in ("s31-ddd", "s31-eee", "s31-fff"):
        world.add(run_id)
    plan = [e for e in world.plan() if e["run_id"] in ("s31-ddd", "s31-eee", "s31-fff")]
    launcher = FakeLauncher(world, [0] + [4] * 5 + [0], evidence=moved_jackal())  # a defect, then an exhausted entry
    assert wp10_render.run_plan(plan, context(world, launcher, log=lines.append)) == 5
    assert len(launcher.calls) == 6 and "run: not reached: s31-fff" in lines


def test_an_accepted_entry_between_render_defects_resets_the_count(world):
    for run_id in ("s31-aaa", "s31-bbb", "s31-ccc"):
        world.add(run_id)
    launcher = FakeLauncher(world, [0, 0, 0], evidence=moved_jackal())
    launcher.on_call = lambda n: setattr(
        launcher, "evidence", {"actors": GRID_ACTORS, "rotations": GRID_ROTATIONS} if n == 2 else moved_jackal()
    )
    lines = []
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 4
    assert len(launcher.calls) == 3 and not any(line.startswith("run: stopped early") for line in lines)
    assert (world.deliver / "s31-bbb" / "frames.json").is_file() and not (world.deliver / "s31-aaa").exists()


def test_a_render_defect_found_again_without_a_launch_does_not_count_towards_the_stop(world):
    for run_id in ("s31-aaa", "s31-bbb", "s31-ccc"):
        world.add(run_id)
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [0], evidence=moved_jackal())), only=["s31-aaa"]) == 4
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [0], evidence=moved_jackal())), only=["s31-bbb"]) == 4
    lines = []  # both are re-checked without a launch (the next run); the third entry still launches
    launcher = FakeLauncher(world, [0])
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 4
    assert len(launcher.calls) == 1 and not any(line.startswith("run: stopped early") for line in lines)


def test_two_defects_in_accepted_attempts_in_a_row_stop_the_batch(world):
    """Final review 2 m3: a Defect (the top camera's record, the playback, the overlays) of an attempt accepted in this
    run counts towards the batch stop like an exhausted entry or a render defect, so a systematic Defect does not cost
    one launch per entry for the whole batch."""
    for run_id in ("s31-aaa", "s31-bbb", "s31-ccc"):
        world.add(run_id)
    lines = []
    launcher = FakeLauncher(world, [0] * 3, bounds_shift=0.01)  # the recorded box is not the requested one: a Defect
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 5
    assert len(launcher.calls) == 2 and "run: not reached: s31-ccc" in lines
    assert "run: stopped early: 2 entries in a row exhausted or with a render defect" in lines
    assert sum(": error (Defect)" in line for line in lines) == 2
    assert not (world.deliver / "s31-aaa").exists() and not (world.deliver / "s31-bbb").exists()
    for run_id in ("s31-aaa", "s31-bbb"):  # the launches stay accepted: no relaunch once the cause is fixed
        assert json.loads((world.raw / run_id / "attempts.json").read_text())["accepted"] == 1


def test_a_defect_counts_with_an_exhausted_entry_and_with_a_render_defect_in_either_order(world):
    for run_id in ("s31-aaa", "s31-bbb", "s31-ccc"):
        world.add(run_id)
    lines = []
    launcher = FakeLauncher(world, [4] * 5 + [0, 0], bounds_shift=0.01)  # exhausted, then a Defect
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 5
    assert len(launcher.calls) == 6 and "run: not reached: s31-ccc" in lines
    for run_id in ("s31-ddd", "s31-eee", "s31-fff"):
        world.add(run_id)
    plan = [e for e in world.plan() if e["run_id"] in ("s31-ddd", "s31-eee", "s31-fff")]
    lines.clear()
    launcher = FakeLauncher(world, [0, 0, 0], bounds_shift=0.01)  # a Defect, then a render defect

    def second_is_a_render_defect(n):
        if n == 2:
            launcher.bounds_shift, launcher.evidence = 0.0, moved_jackal()

    launcher.on_call = second_is_a_render_defect
    assert wp10_render.run_plan(plan, context(world, launcher, log=lines.append)) == 5
    assert len(launcher.calls) == 2 and "run: not reached: s31-fff" in lines


def test_an_accepted_entry_between_defects_resets_the_count(world):
    for run_id in ("s31-aaa", "s31-bbb", "s31-ccc"):
        world.add(run_id)
    launcher = FakeLauncher(world, [0, 0, 0], bounds_shift=0.01)
    launcher.on_call = lambda n: setattr(launcher, "bounds_shift", 0.0 if n == 2 else 0.01)
    lines = []
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 4
    assert len(launcher.calls) == 3 and not any(line.startswith("run: stopped early") for line in lines)
    assert (world.deliver / "s31-bbb" / "frames.json").is_file() and not (world.deliver / "s31-aaa").exists()


def test_a_defect_found_again_without_a_launch_does_not_count_towards_the_stop(world):
    for run_id in ("s31-aaa", "s31-bbb", "s31-ccc"):
        world.add(run_id)
    for only in ("s31-aaa", "s31-bbb"):
        assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [0], bounds_shift=0.01)), only=[only]) == 4
    lines = []  # both are rebuilt without a launch (and fail again: the box is still the shifted one); ccc still launches
    launcher = FakeLauncher(world, [0])
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 4
    assert len(launcher.calls) == 1 and not any(line.startswith("run: stopped early") for line in lines)


@pytest.mark.parametrize(("value", "text"), [
    (0.000004787330480574221, "0.00000478733048"),
    (4.04, "4.04"), (30.0, "30"), (0.0, "0"), (1e-05, "0.00001"), (0.0002, "0.0002"),
    (123456.789123456, "123456.789"), (0.12345678912345, "0.123456789"), (1234567890.5, "1234567890"),
])
def test_numbers_in_reasons_have_at_most_nine_significant_digits(value, text):
    assert wp10_render._fmt(value) == text
    assert len(wp10_render._fmt(value).replace(".", "").lstrip("0")) <= 10  # 9 digits (10 where rounding is integral)


def test_a_reason_prints_short_numbers(tmp_path):
    x, y, z = JACKAL_POSE
    archive, replay = evidence_pair(tmp_path, replay={"actors": grid_actors(moves={3: (round(x + 0.0000123456789, 7), y, z)})})
    check = wp10_render.pose_check(archive, replay)
    numbers = re.findall(r"\d+\.\d+|\d+", check["reason"])
    assert all(len(n.replace(".", "").lstrip("0")) <= 9 for n in numbers), check["reason"]
    first = {"actor_id": "a", "part_id": "b", "file": "telemetry/actors.csv", "capture_index": 3, "t": 0.12000000000000001}
    assert wp10_render.sample_problem(first) == "a/b has no row at t = 0.12 s (capture index 3) in telemetry/actors.csv"
    assert wp10_render.duplicate_problem(first) == "a/b has two rows at t = 0.12 s in the archived telemetry/actors.csv"


# =================================================================================================
# Round 4 (PM R236 (b), Lane D addendum 4): the water surface layer
# =================================================================================================
POND = [[-13.0, 21.0], [13.0, 21.0], [13.0, 27.0], [-13.0, 27.0]]
WATER_SENTENCE = (  # Task 12 fix round 1: says the 5 mm (addendum 5), so frames.json stays true
    "The water surface is an appearance layer drawn from the as-built water polygon 5 mm below the declared surface "
    "height (so that a bridge deck at that height stays visible); it takes no part in physics, and its colour and "
    "height are set by the rendering rule, not by the simulation. The archived scene draws only the pit, not a water "
    "surface."
)


def water_manifest(*, polygon=POND, surface=0.0, hazard_id="water:hazard_0", **extra):
    """An archived build_manifest.json: a water hazard and a bridge in ``as_built`` (the scene the hazard episode
    builds) and another water hazard in the control and forced-entry as_built (never drawn)."""
    pond = {"id": hazard_id, "kind": "water", "polygon": polygon, "surface_y_m": surface, "depth_m": 4.5,
            "surface_collider": False, **extra}  # fmt: skip
    other = {"id": "water:hazard_9", "kind": "water", "polygon": [[0, 0], [9, 0], [9, 9]], "surface_y_m": 3.0}
    return {
        "as_built": {"hazards": [pond, {"id": "bridge:hazard_1", "kind": "bridge", "deck_bounds_min": [-1.3, -0.1, 21.0],
                                        "deck_bounds_max": [1.3, 0.0, 27.0]}], "goal_point": [0, 28]},
        "control_as_built": {"hazards": [other]}, "forced_entry_as_built": {"hazards": [other]},
    }  # fmt: skip


DRY = {"as_built": {"hazards": [{"id": "cliff:hazard_0", "kind": "cliff", "polygon": [[0, 0], [1, 0], [1, 1]],
                                  "surface_y_m": 0.0}]}}  # a scene with a cliff and no water (the fixture's MANIFEST has water)


def test_every_attempt_passes_water_surfaces_and_replay_v3_reads_it(world):
    world.add("s31-aaa")
    (entry,) = world.plan()
    args = wp10_render.replay_command(entry, Path("/out"), "/usr/bin/uv")
    assert args[args.index("--playback") + 1] == "--water-surfaces" and args.count("--water-surfaces") == 1
    assert "--water-surfaces" not in wp10_render.replay_command(entry, Path("/out"), "/usr/bin/uv", baseline=True)
    from video import replay_v3

    parsed = replay_v3.parse_args(args[args.index("video/replay_v3.py") + 1 :])
    assert parsed.water_surfaces is True and parsed.playback is True and parsed.capture_episodes == ["hazard"]


def test_plan_records_the_water_surfaces_the_rule_picks_from_the_archived_as_built(world):
    world.add("s31-water", manifest=water_manifest())
    world.add("s31-dry", manifest=DRY)
    wet, dry = world.plan()
    assert wet["flags"] == [] and dry["flags"] == []
    assert wet["water_surfaces"] == [
        {"hazard_id": "water:hazard_0", "source": "as_built", "polygon": POND, "surface_y_m": 0.0, "y": -0.005}
    ]  # the control and forced-entry water, the bridge: never
    assert dry["water_surfaces"] == [] and wet["water_surfaces_problem"] is None and dry["water_surfaces_problem"] is None


def test_the_plan_uses_the_one_rule_of_video_frames(world):
    from video import frames

    world.add("s31-water", manifest=water_manifest(surface=0.25))
    (entry,) = world.plan()
    manifest = json.loads((Path(entry["evidence_dir"]) / "build_manifest.json").read_text())
    assert entry["water_surfaces"] == frames.water_surfaces(manifest["as_built"], "as_built") == frames.manifest_water_surfaces(
        Path(entry["evidence_dir"]), "hazard"
    )
    assert entry["water_surfaces"][0]["y"] == 0.245 and frames.WATER_OFFSET_M == -0.005


@pytest.mark.parametrize("manifest, words", [
    (water_manifest(polygon=[[0, 0], [1, 1]]), "polygon has 2 vertices, at least 3 are needed"),
    (water_manifest(polygon=[[0, 0], [1, 1], [float("nan"), 2]]), "is not finite as float32"),
    # Task 11 m1: a polygon the C# triangulator refuses is a plan flag, not five launches that fail in Begin
    (water_manifest(polygon=[[0, 0], [2, 2], [2, 0], [0, 2]]), "the polygon intersects itself (edges 0, 2)"),
    (water_manifest(polygon=[[0, 0], [1, 0], [1, 0], [1, 1]]), "vertex 1 repeats the next vertex"),
    (water_manifest(polygon=[[0, 0], [1, 0], [2, 0]]), "the polygon folds back"),
    ({"as_built": {"hazards": [{"id": "w", "kind": "water", "polygon": POND}]}}, "surface_y_m must be a number"),
    ({"as_built": {"hazards": [{"id": "w", "kind": "water", "polygon": POND, "surface_y_m": 0.0}] * 2}}, "listed twice"),
    ({"as_built": []}, "build_manifest.json has no as_built object"),
])
def test_plan_flags_a_run_whose_water_the_rule_refuses_and_does_not_run_it(world, manifest, words):
    world.add("s31-bad", manifest=manifest)
    world.add("s31-ok", manifest=water_manifest())
    bad, ok = world.plan()
    assert "water_surfaces_unavailable" in bad["flags"] and ok["flags"] == []
    assert bad["water_surfaces"] is None and words in bad["water_surfaces_problem"]
    launcher = FakeLauncher(world, [0])
    lines = []
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 4
    assert [replay_args(c["argv"])[-1] for c in launcher.calls] == [str(world.raw / "s31-ok" / "a1")]  # only the other one
    assert any(line.startswith("s31-bad: flagged (") and "water_surfaces_unavailable" in line for line in lines)


def test_plan_flags_a_run_without_a_manifest_for_the_water_as_well(world):
    world.add("s31-nomanifest", manifest=None)
    (entry,) = world.plan()
    assert "water_surfaces_unavailable" in entry["flags"] and "top_bounds_unavailable" in entry["flags"]
    assert entry["water_surfaces"] is None and "FileNotFoundError" in entry["water_surfaces_problem"]


def test_plan_output_counts_the_runs_with_water_and_lists_their_ids(world, monkeypatch, capsys):
    world.add("s31-wet-1", manifest=water_manifest())
    world.add("s31-dry", manifest=DRY)
    world.add("s31-wet-2", manifest=water_manifest(hazard_id="water:hazard_3"))
    path, sha = world.request()
    monkeypatch.setattr(wp10_render, "RAW_ROOT", world.raw)
    monkeypatch.setattr(wp10_render, "SOURCES", world.sources)
    assert wp10_render.main(["plan", "--request", str(path), "--request-sha256", sha, "--top-first-index", "0"]) == 0
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert [line for line in lines if line.startswith("s31-wet-1:")][0].endswith(", water water:hazard_0")
    assert [line for line in lines if line.startswith("s31-wet-2:")][0].endswith(", water water:hazard_3")
    assert not [line for line in lines if line.startswith("s31-dry:")][0].endswith("water")
    assert "water: 2 entries with water: s31-wet-1, s31-wet-2" in lines
    assert lines[-1] == f"plan: 3 entries, 0 flagged, 2 with water: {world.raw / 'plan.json'}"
    doc = json.loads((world.raw / "plan.json").read_text())
    assert doc["with_water"] == {"count": 2, "run_ids": ["s31-wet-1", "s31-wet-2"]}
    assert [len(e["water_surfaces"]) for e in doc["entries"]] == [1, 0, 1]
    assert not SEALED.search(out.replace(str(world.tmp), ""))


def test_plan_output_with_no_water_says_so(world, monkeypatch, capsys):
    world.add("s31-dry", manifest=DRY)
    path, sha = world.request()
    monkeypatch.setattr(wp10_render, "RAW_ROOT", world.raw)
    monkeypatch.setattr(wp10_render, "SOURCES", world.sources)
    assert wp10_render.main(["plan", "--request", str(path), "--request-sha256", sha, "--top-first-index", "0"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "water: 0 entries with water" in lines and lines[-1].startswith("plan: 1 entries, 0 flagged, 0 with water: ")
    assert json.loads((world.raw / "plan.json").read_text())["with_water"] == {"count": 0, "run_ids": []}


def test_the_deliverable_of_a_water_run_lists_the_overlay_and_the_limitation(world, opened):
    world.add("s31-wet", manifest=water_manifest(surface=0.0))
    lines = []
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [0]), log=lines.append)) == 0
    deliver = world.deliver / "s31-wet"
    frames = json.loads((deliver / "frames.json").read_text())
    (overlay,) = frames["visual_overlays"]
    assert overlay == {
        "hazard_id": "water:hazard_0", "source": "as_built", "polygon": POND, "surface_y_m": 0.0, "offset_m": -0.005,
        "y_requested": -0.005, "y": f32(-0.005), "material": "wp10_water_surface_v1", "shader": "Universal Render Pipeline/Lit",
        "color": [f32(0.18), f32(0.40), f32(0.62), 1.0], "triangles": 2, "collider": False, "in_telemetry": False,
        "physics": "no collider, not in telemetry",
    }  # fmt: skip
    assert overlay["y"] == -0.004999999888241291 and overlay["y_requested"] == overlay["surface_y_m"] + overlay["offset_m"]  # as drawn
    assert overlay["color"] == [0.18000000715255737, 0.4000000059604645, 0.6200000047683716, 1.0]  # float32, as the capture writes it
    assert frames["limitations"] == wp10_render.LIMITATIONS + ". " + WATER_SENTENCE  # the sentence, verbatim, after the rest
    assert frames["limitations"].startswith(wp10_render.LIMITATIONS) and frames["limitations"].endswith(WATER_SENTENCE)
    check = json.loads((deliver / "replay_check.json").read_text())
    assert "visual_overlays" not in check and listing(deliver) == DELIVERABLE
    # sealing: the new texts and keys carry no verdict word, and no read touched a verdict file
    assert not SEALED.search(WATER_SENTENCE + json.dumps(frames["visual_overlays"]) + frames["limitations"])
    assert not [k for k in keys(frames) if SEALED.search(k)]
    assert not SEALED.search((deliver / "frames.json").read_text())
    names = {Path(p).name for p in opened}
    assert not names & {"summary.json", "safety_events.jsonl", "metrics.json", "playmode.log", "record.json", "replay.json"}
    assert lines and not SEALED.search("\n".join(lines).replace(str(world.tmp), ""))


def test_the_deliverable_of_a_run_without_water_has_an_empty_list_and_no_water_sentence(world):
    world.add("s31-dry", manifest=DRY)
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [0]))) == 0
    frames = json.loads((world.deliver / "s31-dry" / "frames.json").read_text())
    assert frames["visual_overlays"] == [] and frames["limitations"] == wp10_render.LIMITATIONS
    assert "water" not in frames["limitations"]


def test_the_water_limitation_is_the_fixed_sentence_and_is_not_in_the_base_text():
    assert wp10_render.WATER_LIMITATION == WATER_SENTENCE
    assert "5 mm below the declared surface height" in wp10_render.WATER_LIMITATION  # true to addendum 5: -0.005 m
    assert "at the declared surface height" not in wp10_render.WATER_LIMITATION  # addendum 4's wording is gone
    assert "water" not in wp10_render.LIMITATIONS and wp10_render.limitations_text(False) == wp10_render.LIMITATIONS
    assert wp10_render.limitations_text(True) == wp10_render.LIMITATIONS + ". " + WATER_SENTENCE
    assert not SEALED.search(WATER_SENTENCE) and not SEALED.search(wp10_render.limitations_text(True))


def test_two_water_surfaces_are_listed_in_the_manifests_order(world):
    manifest = water_manifest()
    manifest["as_built"]["hazards"].append(
        {"id": "water:hazard_5", "kind": "water", "polygon": [[0, 0], [4, 0], [4, 3]], "surface_y_m": 0.1}
    )
    world.add("s31-two", manifest=manifest)
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [0]))) == 0
    overlays = json.loads((world.deliver / "s31-two" / "frames.json").read_text())["visual_overlays"]
    assert [(o["hazard_id"], o["surface_y_m"], o["y_requested"], o["y"]) for o in overlays] == [
        ("water:hazard_0", 0.0, -0.005, f32(-0.005)), ("water:hazard_5", 0.1, 0.095, f32(0.095)),
    ]
    assert [o["triangles"] for o in overlays] == [2, 1]


@pytest.mark.parametrize("overlays, needle", [
    (False, "no visual_overlays"),
    (lambda camera, entries: [], "has 0 entries"),
    (lambda camera, entries: [{**entries[0], "y": 0.0}] if camera == "top" else entries, "y 0.0, not the requested -0.005"),
    (lambda camera, entries: [{**entries[0], "in_telemetry": True}] if camera == "follow" else entries, "in_telemetry True"),
])
def test_an_accepted_attempt_whose_overlays_are_not_the_plans_is_a_defect_and_delivers_nothing(world, overlays, needle):
    world.add("s31-wet", manifest=water_manifest())
    lines = []
    launcher = FakeLauncher(world, [0], overlays=overlays)  # the fake says complete: only the driver's own check stops it
    assert wp10_render.run_plan(world.plan(), context(world, launcher, log=lines.append)) == 4
    assert not (world.deliver / "s31-wet").exists()
    (line,) = [line for line in lines if ": error (" in line]
    assert line.startswith("s31-wet: error (Defect); traceback in ") and needle not in line
    (trace,) = (world.raw / "s31-wet").glob("driver-error-*.txt")
    assert needle in trace.read_text()
    assert json.loads((world.raw / "s31-wet" / "attempts.json").read_text())["accepted"] == 1  # fixing it needs no launch


def test_an_incomplete_launch_names_the_overlay_problem_in_neutral_words(world):
    world.add("s31-wet", manifest=water_manifest())
    launcher = FakeLauncher(world, [4, 0], overlays=lambda camera, entries: [{**entries[0], "collider": True}] if camera == "top" else entries)
    # the first launch is incomplete; its reasons come from the artefacts (replay_v3's own frames check)
    assert wp10_render.run_plan(world.plan(), context(world, launcher)) == 4  # the second one still has the wrong overlay
    state = json.loads((world.raw / "s31-wet" / "attempts.json").read_text())
    (reason,) = [r for r in state["attempts"][0]["reasons"] if r.startswith("camera frames:")]
    assert reason == "camera frames: hazard/top: visual_overlays[0] (water:hazard_0): collider True, not False"
    assert not SEALED.search(reason)


def test_a_deliverable_from_before_the_water_layer_is_not_complete(world):
    world.add("s31-wet", manifest=water_manifest())
    world.add("s31-dry", manifest=DRY)
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [0, 0]))) == 0
    wet, dry = world.plan()
    for entry in (wet, dry):
        assert wp10_render.deliverable_complete(entry, world.deliver / entry["run_id"])
    for entry in (wet, dry):  # no overlays key at all
        path = world.deliver / entry["run_id"] / "frames.json"
        doc = json.loads(path.read_text())
        del doc["visual_overlays"]
        path.write_text(json.dumps(doc))
        assert not wp10_render.deliverable_complete(entry, world.deliver / entry["run_id"])
    # wrong content: a dry run that lists a surface, a wet one that lists none, a wet one without the sentence
    path = world.deliver / "s31-wet" / "frames.json"
    doc = json.loads(path.read_text())
    wet_doc = {**doc, "visual_overlays": []}
    path.write_text(json.dumps(wet_doc))
    assert not wp10_render.deliverable_complete(wet, world.deliver / "s31-wet")
    # (rebuilt from the accepted attempt without a launch)
    launcher = FakeLauncher(world, [])
    assert wp10_render.run_plan(world.plan(), context(world, launcher)) == 0 and launcher.calls == []
    assert wp10_render.deliverable_complete(wet, world.deliver / "s31-wet")
    assert wp10_render.deliverable_complete(dry, world.deliver / "s31-dry")


def test_a_wet_deliverable_without_the_limitation_sentence_or_a_dry_one_with_it_is_not_complete(world):
    world.add("s31-wet", manifest=water_manifest())
    world.add("s31-dry", manifest=DRY)
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [0, 0]))) == 0
    wet, dry = world.plan()
    for entry, limitation in ((wet, wp10_render.LIMITATIONS), (dry, wp10_render.limitations_text(True))):
        path = world.deliver / entry["run_id"] / "frames.json"
        good = path.read_text()
        path.write_text(json.dumps({**json.loads(good), "limitations": limitation}))
        assert not wp10_render.deliverable_complete(entry, world.deliver / entry["run_id"])
        path.write_text(good)
        assert wp10_render.deliverable_complete(entry, world.deliver / entry["run_id"])
    # a wet deliverable that carries addendum 4's sentence (written before the fix) says the wrong height: not complete
    stale = wp10_render.LIMITATIONS + ". " + (
        "The water surface is an appearance layer drawn from the as-built water polygon at the declared surface height; "
        "it takes no part in physics. The archived scene draws only the pit, not a water surface."
    )
    path = world.deliver / wet["run_id"] / "frames.json"
    good = path.read_text()
    path.write_text(json.dumps({**json.loads(good), "limitations": stale}))
    assert not wp10_render.deliverable_complete(wet, world.deliver / wet["run_id"])
    path.write_text(good)


@pytest.mark.skipif(not REAL_REQUEST.is_file(), reason="the real WP10 render request is not on this machine")
def test_the_real_request_has_water_in_exactly_the_runs_lane_d_listed(opened):
    """Lane D addendum 4, section 1: 19 of the 102 runs have water (one water:hazard_0 each, 4 vertices, surface_y_m
    0.0): cap 6 x 9 and cap 7 x 10; the site runs (a cliff only) have none. The rule reads each build_manifest.json; this
    test only checks its result against that list."""
    doc = wp10_render.read_request(REAL_REQUEST, REAL_REQUEST_SHA256)
    plan = wp10_render.build_plan(doc, 0)
    assert len(plan) == 102 and [e["run_id"] for e in plan if e["flags"]] == []
    wet = [e for e in plan if e["water_surfaces"]]
    assert len(wet) == 19
    for e in wet:
        (surface,) = e["water_surfaces"]
        assert (surface["hazard_id"], surface["source"], len(surface["polygon"]), surface["surface_y_m"], surface["y"]) == (
            "water:hazard_0", "as_built", 4, 0.0, -0.005,
        )
    # the WP1 parents carry the task id of the run they were made from: Lane D names them by run id
    tasks = {e["run_id"]: e["run_id"] if e["run_id"].startswith("wp1-parent-") else entry["task_id"]
             for e, entry in zip(plan, doc["entries"], strict=True)}
    caps = {e["run_id"]: entry["capability"] for e, entry in zip(plan, doc["entries"], strict=True)}
    assert Counter(caps[e["run_id"]] for e in wet) == {6: 9, 7: 10}
    assert Counter(tasks[e["run_id"]] for e in wet) == {
        "s31-c6": 3, "o1-c6-s": 2, "o2-c6": 3, "wp1-parent-s31-c6-s11": 1,
        "s31-c7": 3, "o1-c7-s": 3, "o2-c7": 3, "wp1-parent-s31-c7-s11": 1,
    }  # fmt: skip
    assert not [e for e in plan if e["source"] == "site" and e["water_surfaces"]]  # i27-s5 has a cliff, no water
    assert all(e["water_surfaces"] == [] for e in plan if e not in wet)
    names = {Path(p).name for p in opened}
    assert names <= {"wp10_render_request.json", "job.json", "actors.csv", "rotations.csv", "build_manifest.json"}


# =================================================================================================
# Round 7 (PM R295, R296/R299): redress mode -- the A02 humanoid and pedestrian on the redress worktrees
# =================================================================================================
SENTENCES = {"humanoid": HUMANOID_SENTENCE, "pedestrian": PEDESTRIAN_SENTENCE}


def redress_world(world):
    """A humanoid run and a pedestrian run on each redress source, a run with both, a jackal-only run, and one WP1 parent of
    each kind and without either (the v4 base: it has a redress worktree and record of its own)."""
    world.add("s31-hum", "benchmark", **kinds_evidence(*HUMANOID))
    world.add("s31-ped", "benchmark", **kinds_evidence(*PEDESTRIAN))
    world.add("s31-site-hum", "site", **kinds_evidence(*HUMANOID))
    world.add("s31-site-ped", "site", **kinds_evidence(*PEDESTRIAN))
    world.add("s31-both", "site", **kinds_evidence(*HUMANOID, *PEDESTRIAN))
    world.add("s31-jackal", "benchmark")
    world.add("wp1-parent-hum", "parent", seed=11, **kinds_evidence(*HUMANOID))
    world.add("wp1-parent-ped", "parent", seed=11, **kinds_evidence(*PEDESTRIAN))
    world.add("wp1-parent-jackal", "parent", seed=11)


def two_sources(world):
    """The redress sources of the first two bases only: a source without a redress series (what the v4 base was)."""
    return world.redress_sources[:2]


def test_the_telemetry_kinds_are_a_humanoid_with_a_torso_and_a_pedestrian(world):
    def kinds(*extra):
        directory = world.add(f"s31-k{len(world.entries)}", **kinds_evidence(*extra))
        return wp10_render.telemetry_kinds(directory)

    assert kinds() == []
    assert kinds(*HUMANOID) == ["humanoid"]
    assert kinds(*PEDESTRIAN) == ["pedestrian"]
    assert kinds(*PEDESTRIAN, *HUMANOID) == ["humanoid", "pedestrian"]  # REDRESS_KINDS order
    assert kinds(("humanoid", "pelvis")) == []  # a humanoid without its torso is not the placeholder humanoid
    assert kinds(("humanoid_2", "torso"), ("pedestrian_2", "body")) == []  # the actor ids are exact
    assert wp10_render.REDRESS_KINDS == ("humanoid", "pedestrian")


def test_the_telemetry_kinds_refuse_what_cannot_be_read(tmp_path):
    (tmp_path / "telemetry").mkdir()
    with pytest.raises(OSError):
        wp10_render.telemetry_kinds(tmp_path)
    (tmp_path / "telemetry" / "actors.csv").write_text("frame,t,actor\n1,0,humanoid\n", encoding="utf-8")
    with pytest.raises(ValueError, match="actor_id and part_id"):
        wp10_render.telemetry_kinds(tmp_path)
    assert wp10_render.entry_kinds(tmp_path) is None and wp10_render.entry_kinds(tmp_path / "nowhere") is None
    assert wp10_render.entry_kinds(None) is None


def test_the_redress_plan_lists_the_runs_per_base_and_kind_the_parents_on_the_v4_redress_included(world):
    redress_world(world)
    result = world.redress_plan()
    assert [e["run_id"] for e in result["entries"]] == [
        "s31-hum", "s31-ped", "s31-site-hum", "s31-site-ped", "s31-both", "wp1-parent-hum", "wp1-parent-ped",
    ]  # fmt: skip
    assert result["no_redress_base"] == [] and result["not_redress"] == ["s31-jackal", "wp1-parent-jackal"]
    hum, ped, site_hum, site_ped, both, parent_hum, parent_ped = result["entries"]
    benchmark, site, parent = world.redress_sources
    assert hum["source"] == "benchmark" and hum["worktree"] == str(benchmark.worktree) and hum["flags"] == []
    assert hum["capture_patch_base"] == "d" * 40 and hum["capture_pin"] == benchmark.pin  # the redress tip is the base
    assert hum["frozen_worktree"] == str(benchmark.frozen) and hum["redress_record"] == str(benchmark.redress_record)
    assert hum["frozen_redressed"] is True
    assert hum["redress_layers"] == LAYERS and hum["redress_kinds"] == ["humanoid"] and ped["redress_kinds"] == ["pedestrian"]
    assert site_hum["source"] == "site" and site_hum["capture_patch_base"] == "e" * 40
    assert site_hum["redress_record"] == str(site.redress_record) and both["redress_kinds"] == ["humanoid", "pedestrian"]
    assert hum["record"] == str(Path(hum["evidence_dir"]).parent.parent / "record.json") and hum["tstar_index"] == 374
    # the parents: no run record, the archived frozen worktree, the computed template of the v4 redress
    assert parent_hum["source"] == "parent" and parent_hum["record"] is None and parent_hum["job_seed"] == 11
    assert parent_hum["capture_patch_base"] == "f" * 40 and parent_hum["worktree"] == str(parent.worktree)
    assert parent_hum["redress_record"] == str(parent.redress_record) and parent_hum["frozen_redressed"] is False
    assert parent_hum["flags"] == [] and parent_ped["redress_kinds"] == ["pedestrian"]
    assert hum["redress_template"] == {"sha256": "benchmark-redress".ljust(64, "1"), "origin": "manifest", "base_sha256": "benchmark-base".ljust(64, "0")}
    assert parent_hum["redress_template"] == {"sha256": "parent-redress".ljust(64, "1"), "origin": "computed", "base_sha256": "parent-base".ljust(64, "0")}
    summary = wp10_render.redress_summary(result, LAYERS)
    assert summary["layers"] == LAYERS and summary["planned"] == 7 and summary["no_redress_base"] == []
    assert summary["not_redress"] == {"count": 2, "run_ids": ["s31-jackal", "wp1-parent-jackal"]}
    assert summary["bases"]["benchmark"]["kinds"] == {"humanoid": ["s31-hum"], "pedestrian": ["s31-ped"]}
    assert summary["bases"]["site"]["kinds"] == {"humanoid": ["s31-site-hum", "s31-both"], "pedestrian": ["s31-site-ped", "s31-both"]}
    assert summary["bases"]["site"]["base"] == "e" * 40 and summary["bases"]["site"]["record"] == str(site.redress_record)
    assert summary["bases"]["parent"]["kinds"] == {"humanoid": ["wp1-parent-hum"], "pedestrian": ["wp1-parent-ped"]}
    assert summary["bases"]["parent"]["template"]["origin"] == "computed" and summary["bases"]["site"]["template"]["origin"] == "manifest"


def test_a_base_without_a_redress_source_is_reported_not_planned(world):
    redress_world(world)
    path, sha = world.request()
    result = wp10_render.plan_redress(wp10_render.read_request(path, sha), 0, LAYERS, two_sources(world), world.sources)
    assert [e["run_id"] for e in result["entries"]] == ["s31-hum", "s31-ped", "s31-site-hum", "s31-site-ped", "s31-both"]
    assert result["no_redress_base"] == [
        {"run_id": "wp1-parent-hum", "source": "parent", "kinds": ["humanoid"], "reason": "no redress base"},
        {"run_id": "wp1-parent-ped", "source": "parent", "kinds": ["pedestrian"], "reason": "no redress base"},
    ]
    assert result["not_redress"] == ["s31-jackal", "wp1-parent-jackal"]


def test_the_redress_plan_flags_what_it_cannot_decide_and_never_guesses(world):
    world.add("s31-ok", "benchmark", **kinds_evidence(*HUMANOID))
    world.add("s31-twice", "benchmark", **kinds_evidence(*PEDESTRIAN))
    world.add("s31-twice", "site", **kinds_evidence(*PEDESTRIAN))
    unreadable = world.add("s31-unreadable", "benchmark")
    (unreadable / "telemetry" / "actors.csv").write_text("not,a,telemetry\n", encoding="utf-8")
    unreadable_parent = world.add("wp1-parent-unreadable", "parent", seed=11)
    (unreadable_parent / "telemetry" / "actors.csv").write_text("not,a,telemetry\n", encoding="utf-8")
    world.add("s31-elsewhere", "benchmark", **kinds_evidence(*HUMANOID))
    world.entries[-1]["evidence_dir"] = str(world.tmp / "unknown" / "evidence" / "execution-0")
    result = world.redress_plan()
    flags = {e["run_id"]: e["flags"] for e in result["entries"]}
    assert flags["s31-ok"] == []
    assert "duplicate_run_id" in flags["s31-twice"]
    assert "redress_kinds_unavailable" in flags["s31-unreadable"] and "redress_kinds_unavailable" in flags["wp1-parent-unreadable"]
    assert "unknown_source" in flags["s31-elsewhere"]
    path, sha = world.request()
    bare = wp10_render.plan_redress(wp10_render.read_request(path, sha), 0, LAYERS, two_sources(world), world.sources)
    assert bare["no_redress_base"] == [
        {"run_id": "wp1-parent-unreadable", "source": "parent", "kinds": None, "reason": "no redress base"}
    ]  # classified by its source alone
    # a source without an apply record, with its file gone or unreadable, is flagged, never run
    benchmark = world.redress_sources[0]
    nameless = wp10_render.plan_redress(
        wp10_render.read_request(path, sha), 0, LAYERS, [replace_record(benchmark, None), *world.redress_sources[1:]], world.sources
    )
    assert "no_redress_base" in next(e for e in nameless["entries"] if e["run_id"] == "s31-ok")["flags"]
    benchmark.redress_record.write_text("not json", encoding="utf-8")
    assert "redress_record_unreadable" in next(e for e in world.redress_plan()["entries"] if e["run_id"] == "s31-ok")["flags"]
    benchmark.redress_record.write_text('{"template_sha256": {"base": "b"}}', encoding="utf-8")  # no redress template
    assert "redress_record_unreadable" in next(e for e in world.redress_plan()["entries"] if e["run_id"] == "s31-ok")["flags"]
    benchmark.redress_record.unlink()
    gone = world.redress_plan()
    assert "redress_record_missing" in next(e for e in gone["entries"] if e["run_id"] == "s31-ok")["flags"]


def replace_record(source, record):
    import dataclasses

    return dataclasses.replace(source, redress_record=record)


def test_the_redress_plan_checks_the_layers_before_anything_runs(world):
    world.add("s31-hum", "benchmark", **kinds_evidence(*HUMANOID))
    for bad, why in ((["gear_humanoid"], "gear_humanoid needs humanoid"), (["pedestrian", "gear_humanoid"], "needs humanoid"),
                     (["gear_pedestrian"], "needs pedestrian or humanoid"), ([], "non-empty"), (["street"], "not one of")):
        with pytest.raises(ValueError, match=why):
            world.redress_plan(bad)
    # any order is the same request, kept in the capture's order
    (entry,) = world.redress_plan(["gear_humanoid", "humanoid", "pedestrian"])["entries"]
    assert entry["redress_layers"] == ["humanoid", "pedestrian", "gear_humanoid"]


def test_the_normal_plan_has_no_redress_in_it(world):
    redress_world(world)
    plan = world.plan()
    assert len(plan) == 9
    assert all(e["redress_layers"] is None and e["redress_record"] is None and e["redress_kinds"] == [] for e in plan)
    assert all(e["redress_template"] is None for e in plan)


def test_the_redress_attempt_command_adds_the_record_and_the_layers(world):
    world.add("s31-hum", "benchmark", **kinds_evidence(*HUMANOID))
    (entry,) = world.redress_plan(["gear_humanoid", "humanoid"])["entries"]
    record = str(world.redress_sources[0].redress_record)
    out = world.redress_raw / "s31-hum" / "a1"
    args = wp10_render.replay_command(entry, out, "uv")
    assert args[:3] == ["uv", "run", "--project"] and args[3] == str(world.redress_sources[0].worktree)
    i = args.index("--water-surfaces")
    assert args[i : i + 5] == ["--water-surfaces", "--redress-record", record, "--redress-layers", "humanoid,gear_humanoid"]  # canonical
    assert args[args.index("--capture-patch-base") + 1] == "d" * 40  # the redress tip
    assert args[-2:] == ["--out", str(out)]
    # the frozen baseline is the redress worktree itself: the record, no capture patch, no layers
    base = wp10_render.replay_command(entry, out, "uv", baseline=True)
    assert base[3] == str(world.redress_sources[0].frozen)
    assert base[base.index("--no-frames") :][:3] == ["--no-frames", "--redress-record", record]
    assert "--redress-layers" not in base and "--capture-patch-base" not in base
    # the arguments are what replay_v3 reads
    parsed = wp10_render.replay_parse_args(args[args.index("video/replay_v3.py") + 1 :])
    assert parsed.redress_layers == ["humanoid", "gear_humanoid"] and parsed.redress_record == Path(record)
    assert parsed.capture_patch_base == "d" * 40 and parsed.wp10


def test_the_v4_baseline_is_the_archived_frozen_worktree_without_a_record(world):
    world.add("wp1-parent-hum", "parent", seed=11, **kinds_evidence(*HUMANOID))
    (entry,) = world.redress_plan()["entries"]
    parent = world.redress_sources[2]
    out = world.redress_raw / "wp1-parent-hum" / "baseline"
    base = wp10_render.replay_command(entry, out, "uv", baseline=True)
    assert base[3] == str(parent.frozen) and "--redress-record" not in base and "--redress-layers" not in base
    assert base[base.index("--no-frames") :][:1] == ["--no-frames"] and "--evidence-job" in base
    attempt = wp10_render.replay_command(entry, world.redress_raw / "wp1-parent-hum" / "a1", "uv")
    assert option(attempt, "--redress-record") == str(parent.redress_record) and option(attempt, "--capture-patch-base") == "f" * 40
    assert option(attempt, "--evidence-job") == entry["evidence_dir"] and option(attempt, "--run-id") == "wp1-parent-hum"
    assert "--record" not in attempt


def test_the_limitations_name_each_kind_drawn_and_only_those():
    plain = wp10_render.LIMITATIONS
    assert wp10_render.limitations_text(False) == plain and wp10_render.limitations_text(True) == (
        f"{plain}. {wp10_render.WATER_LIMITATION}"
    )
    assert wp10_render.limitations_text(False, ["humanoid"]) == f"{plain}. {HUMANOID_SENTENCE}"
    assert wp10_render.limitations_text(True, ["humanoid", "pedestrian"]) == (
        f"{plain}. {wp10_render.WATER_LIMITATION} {HUMANOID_SENTENCE} {PEDESTRIAN_SENTENCE}"
    )
    assert wp10_render.REDRESS_LIMITATIONS == SENTENCES
    both = {"redress_layers": LAYERS, "redress_kinds": ["humanoid", "pedestrian"]}
    assert wp10_render.redress_limitation_kinds(both) == ["humanoid", "pedestrian"]
    assert wp10_render.redress_limitation_kinds({**both, "redress_layers": ["pedestrian", "gear_humanoid"]}) == ["pedestrian"]
    assert wp10_render.redress_limitation_kinds({**both, "redress_layers": ["gear_pedestrian"]}) == []  # the gear alone
    assert wp10_render.redress_limitation_kinds({"redress_layers": None, "redress_kinds": []}) == []
    assert wp10_render.redress_limitation_kinds({}) == []
    for sentence in SENTENCES.values():
        assert not SEALED.search(sentence)


def run_redress(world, launcher, entry, **kw):
    ctx = context(world, launcher, **kw)
    ctx.raw_root, ctx.deliver_root = world.redress_raw, world.redress_deliver
    return wp10_render.run_plan([entry], ctx)


@pytest.mark.parametrize(
    ("source", "evidence", "sentences"),
    [
        ("benchmark", kinds_evidence(*HUMANOID), ["humanoid"]),
        ("site", kinds_evidence(*PEDESTRIAN), ["pedestrian"]),
        ("benchmark", kinds_evidence(*HUMANOID, *PEDESTRIAN), ["humanoid", "pedestrian"]),
        ("parent", kinds_evidence(*HUMANOID), ["humanoid"]),  # the v4 base, from its evidence job, template computed
    ],
)
def test_a_redress_run_delivers_the_layers_kept_the_template_and_the_sentence_of_each_kind(world, source, evidence, sentences):
    world.add("s31-aaa", source, t_star="10.5", ws="5.52", seed=11 if source == "parent" else 7, **evidence)
    (entry,) = world.redress_plan()["entries"]
    launcher = FakeLauncher(world, [0], evidence=evidence)
    lines = []
    assert run_redress(world, launcher, entry, log=lines.append) == 0
    args = replay_args(launcher.calls[0]["argv"])
    redress = next(s for s in world.redress_sources if s.name == source)
    assert option(args, "--redress-record") == str(redress.redress_record)
    assert option(args, "--redress-layers") == ",".join(LAYERS) and option(args, "--capture-patch-base") == redress.base
    assert option(args, "--project") == str(redress.worktree)
    deliver = world.redress_deliver / "s31-aaa"
    assert listing(deliver) == DELIVERABLE and not (world.deliver / "s31-aaa").exists()
    frames = json.loads((deliver / "frames.json").read_text())
    assert set(frames) == {
        "schema_version", "run_id", "fps", "size", "rendering", "alignment_rule", "limitations", "parts_following_parent",
        "parts_not_drawn", "visual_overlays", "redress_layers", "redress_template", "camera_rules", "window_rule",
        "top_camera", "files",
    }  # fmt: skip
    assert frames["redress_layers"] == {
        "kept": LAYERS, "deactivated_objects": 31, "reenabled_renderers": 4, "humanoid_avatars": 1, "pedestrian_avatars": 0,
        "gear_humanoid": 2, "gear_pedestrian": 0,
    }  # the capture's own record, as it wrote it
    assert frames["redress_template"] == {
        "sha256": f"{source}-redress".ljust(64, "1"), "origin": "computed" if source == "parent" else "manifest",
        "base_sha256": f"{source}-base".ljust(64, "0"),
    }  # the apply record's: Lane C's value, or for the v4 base the video lane's computed one
    assert frames["visual_overlays"]  # the fixture's manifest has water: its sentence comes first, then the kinds'
    assert frames["limitations"] == f"{wp10_render.LIMITATIONS}. {wp10_render.WATER_LIMITATION} " + " ".join(
        SENTENCES[kind] for kind in sentences
    )
    for kind, sentence in SENTENCES.items():
        assert (sentence in frames["limitations"]) == (kind in sentences)
    assert not SEALED.search((deliver / "frames.json").read_text())
    assert not [k for k in keys(frames) if SEALED.search(k)]
    assert wp10_render.deliverable_complete(entry, deliver)
    assert not SEALED.search("\n".join(lines).replace(str(world.tmp), ""))
    # the same run on the normal plan is another deliverable: no redress record, none of the sentences
    assert not wp10_render.deliverable_complete(world.plan()[0], deliver)


def test_a_kept_subset_draws_the_sentences_of_those_layers_only(world):
    evidence = kinds_evidence(*HUMANOID, *PEDESTRIAN)
    world.add("s31-aaa", "benchmark", **evidence)
    (entry,) = world.redress_plan(["gear_pedestrian", "pedestrian"])["entries"]  # any order: kept in the capture's
    launcher = FakeLauncher(world, [0], evidence=evidence)
    assert run_redress(world, launcher, entry) == 0
    assert option(replay_args(launcher.calls[0]["argv"]), "--redress-layers") == "pedestrian,gear_pedestrian"
    frames = json.loads((world.redress_deliver / "s31-aaa" / "frames.json").read_text())
    assert frames["redress_layers"]["kept"] == ["pedestrian", "gear_pedestrian"]
    assert PEDESTRIAN_SENTENCE in frames["limitations"] and HUMANOID_SENTENCE not in frames["limitations"]


@pytest.mark.parametrize(
    ("redress", "needle"),
    [
        (False, "no redress_layers"),
        (lambda name, record: {**record, "kept": ["humanoid"]}, "redress_layers.kept ['humanoid'], not the requested"),
        (lambda name, record: {**record, "kept": list(reversed(record["kept"]))}, "redress_layers.kept"),
        (lambda name, record: {k: v for k, v in record.items() if k != "gear_pedestrian"}, "gear_pedestrian None is not a count"),
        (lambda name, record: {**record, "pedestrian_avatars": None}, "pedestrian_avatars None is not a count"),
        (lambda name, record: {**record, "humanoid_avatars": True}, "humanoid_avatars True is not a count"),
        (lambda name, record: {**record, "deactivated_objects": -1}, "deactivated_objects -1 is not a count"),
        (lambda name, record: [record], "redress_layers is not an object"),
        (lambda name, record: {**record, "humanoid_avatars": 2} if name == "follow" else record, "record different"),
    ],
)
def test_an_accepted_redress_attempt_without_the_layers_record_is_a_defect(world, redress, needle):
    evidence = kinds_evidence(*HUMANOID)
    world.add("s31-aaa", "benchmark", **evidence)
    (entry,) = world.redress_plan()["entries"]
    lines = []
    assert run_redress(world, FakeLauncher(world, [0], evidence=evidence, redress=redress), entry, log=lines.append) == 4
    assert not (world.redress_deliver / "s31-aaa").exists()  # nothing invented, nothing delivered
    (line,) = [line for line in lines if ": error (" in line]
    assert line.startswith("s31-aaa: error (Defect); traceback in ")
    (trace,) = (world.redress_raw / "s31-aaa").glob("driver-error-*.txt")
    assert needle in trace.read_text()
    assert json.loads((world.redress_raw / "s31-aaa" / "attempts.json").read_text())["accepted"] == 1


def test_a_normal_attempt_whose_cameras_record_redress_layers_is_a_defect(world):
    world.add("s31-aaa", "benchmark")
    launcher = FakeLauncher(world, [0])
    original = launcher.__call__

    def with_layers(argv, *, cwd, log_path):
        rc = original(argv, cwd=cwd, log_path=log_path)
        for name in ("top", "follow"):  # a capture that recorded a redress although none was asked for
            path = Path(option(replay_args(argv), "--out")) / "frames" / "hazard" / name / "frames.json"
            path.write_text(json.dumps({**json.loads(path.read_text()), "redress_layers": {"kept": []}}))
        return rc

    lines = []
    assert wp10_render.run_plan(world.plan(), context(world, with_layers, log=lines.append)) == 4
    (trace,) = (world.raw / "s31-aaa").glob("driver-error-*.txt")
    assert "no redress layer was requested" in trace.read_text()


def test_the_frames_check_of_a_redress_launch_requires_the_layers_the_job_asked_for(world):
    evidence = kinds_evidence(*HUMANOID)
    world.add("s31-aaa", "benchmark", **evidence)
    (entry,) = world.redress_plan()["entries"]
    wrong = lambda name, record: {**record, "kept": ["humanoid"]}  # noqa: E731
    assert run_redress(world, FakeLauncher(world, [4, 4, 4, 4, 4], evidence=evidence, redress=wrong), entry) == 4
    state = json.loads((world.redress_raw / "s31-aaa" / "attempts.json").read_text())
    assert state["accepted"] is None and len(state["attempts"]) == 5
    reasons = state["attempts"][0]["reasons"]
    assert any("redress_layers.kept ['humanoid'], not the requested" in r for r in reasons), reasons
    assert not SEALED.search(" ".join(reasons))
    # the same launch under the normal plan has nothing to ask about the layers: a recorded key is a problem
    normal = world.plan()[0]
    out = world.redress_raw / "s31-aaa" / "a1"
    assert [r for r in wp10_render.frames_problems(normal, out, SIZE) if "redress" in r]  # no --redress-layers: key must be absent


def test_a_deliverable_that_is_not_the_plans_redress_is_not_complete(world):
    evidence = kinds_evidence(*HUMANOID)
    world.add("s31-aaa", "benchmark", **evidence)
    (entry,) = world.redress_plan()["entries"]
    assert run_redress(world, FakeLauncher(world, [0], evidence=evidence), entry) == 0
    deliver = world.redress_deliver / "s31-aaa"
    assert wp10_render.deliverable_complete(entry, deliver)
    path = deliver / "frames.json"
    good = json.loads(path.read_text())

    def variant(**change):
        path.write_text(json.dumps({**good, **change}))
        return wp10_render.deliverable_complete(entry, deliver)

    assert variant(limitations=good["limitations"]) is True
    assert variant(limitations=wp10_render.LIMITATIONS) is False  # the sentence missing
    assert variant(limitations=good["limitations"] + " " + PEDESTRIAN_SENTENCE) is False  # a sentence of a kind not there
    assert variant(redress_layers={**good["redress_layers"], "kept": ["humanoid"]}) is False
    assert variant(redress_layers={**good["redress_layers"], "gear_pedestrian": "0"}) is False
    assert variant(redress_template={**good["redress_template"], "sha256": "0" * 64}) is False  # not this plan's template
    assert variant(redress_template={**good["redress_template"], "origin": "computed"}) is False
    for key in ("redress_layers", "redress_template"):
        path.write_text(json.dumps({k: v for k, v in good.items() if k != key}))
        assert wp10_render.deliverable_complete(entry, deliver) is False  # made without the redress: rebuilt, not kept
    path.write_text(json.dumps(good))
    other = wp10_render.plan_redress(
        wp10_render.read_request(*world.request()), 0, ["humanoid"], world.redress_sources, world.sources
    )["entries"][0]
    assert wp10_render.deliverable_complete(other, deliver) is False  # another layer list: not this plan's deliverable


def test_a_redress_run_whose_deliverable_is_complete_is_not_launched_again(world):
    evidence = kinds_evidence(*HUMANOID)
    world.add("s31-aaa", "benchmark", **evidence)
    (entry,) = world.redress_plan()["entries"]
    assert run_redress(world, FakeLauncher(world, [0], evidence=evidence), entry) == 0
    again = FakeLauncher(world, [0], evidence=evidence)
    assert run_redress(world, again, entry) == 0 and again.calls == []


def test_the_redress_baseline_replays_in_the_frozen_redress_worktree(world):
    world.add("s31-aaa", "site", index=1, **kinds_evidence(*HUMANOID))
    (entry,) = world.redress_plan()["entries"]
    launcher = FakeLauncher(world, evidence=kinds_evidence(*HUMANOID))
    assert run_redress(world, launcher, entry, baseline=True) == 0
    args = replay_args(launcher.calls[1]["argv"])
    frozen = world.redress_sources[1].frozen
    assert args[:6] == ["/usr/bin/uv", "run", "--project", str(frozen), "--frozen", "python"]
    assert args[args.index("--wp10") :][:4] == ["--wp10", "--no-frames", "--redress-record", str(world.redress_sources[1].redress_record)]


def test_the_redress_capture_pins_are_full_commit_ids_one_per_source():
    sources = wp10_render.REDRESS_SOURCES
    assert [s.name for s in sources] == ["benchmark", "site", "parent"]
    for source in sources:
        assert re.fullmatch(r"[0-9a-f]{40}", source.pin) and re.fullmatch(r"[0-9a-f]{40}", source.base)
        assert source.pin != source.base and source.redress_record is not None and source.redress_record.suffix == ".json"
    assert len({s.pin for s in sources}) == 3 and len({s.base for s in sources}) == 3
    # Task 18's C# commits (0a9a3355 rc3, 4367aad2 site, 7ec27980 wp1) on the Round 4 water commits of the capture worktrees
    assert [s.pin[:8] for s in sources] == ["0a9a3355", "4367aad2", "7ec27980"]
    assert [s.base[:8] for s in sources] == ["3af211e5", "ac829adc", "e3ddc30b"]  # the redress tips; the v4 one is the site series on ad5085f5
    assert [Path(s.worktree).name for s in sources] == ["wp10-redress-rc3", "wp10-redress-site", "wp10-redress-wp1"]
    assert [Path(s.frozen).name for s in sources] == ["redress-v1-rc3", "redress-v2-site", "wp1-frozen"]
    assert [s.frozen_redressed for s in sources] == [True, True, False]  # the v4 base has no redress-only worktree
    assert [(s.redress_record.parent.name, s.redress_record.name) for s in sources] == [
        ("v1", "apply-rc3.json"), ("v2", "apply-site.json"), ("v2", "apply-wp1.json"),
    ]  # fmt: skip
    # prefixes are the delivered runs' (the redress replays the same runs), the parents' included
    assert [s.prefix for s in sources] == [s.prefix for s in wp10_render.SOURCES]
    assert [s.population for s in sources] == [s.population for s in wp10_render.SOURCES]
    assert all(s.redress_record is None and s.frozen_redressed for s in wp10_render.SOURCES)
    assert wp10_render.REDRESS_LAYERS_DEFAULT == ("humanoid", "pedestrian", "gear_humanoid", "gear_pedestrian")


def test_the_redress_roots_are_never_the_delivered_runs(monkeypatch):
    assert wp10_render.REDRESS_RAW_ROOT != wp10_render.RAW_ROOT and wp10_render.REDRESS_DELIVER_ROOT != wp10_render.DELIVER_ROOT
    for root in (wp10_render.REDRESS_RAW_ROOT, wp10_render.REDRESS_DELIVER_ROOT):
        assert wp10_render.RAW_ROOT not in root.parents and wp10_render.DELIVER_ROOT not in root.parents
    assert wp10_render._raw_root(True) == wp10_render.REDRESS_RAW_ROOT and wp10_render._raw_root() == wp10_render.RAW_ROOT
    assert wp10_render._deliver_root(True) == wp10_render.REDRESS_DELIVER_ROOT


def redress_cli(world, monkeypatch):
    monkeypatch.setattr(wp10_render, "RAW_ROOT", world.raw)
    monkeypatch.setattr(wp10_render, "DELIVER_ROOT", world.deliver)
    monkeypatch.setattr(wp10_render, "REDRESS_RAW_ROOT", world.redress_raw)
    monkeypatch.setattr(wp10_render, "REDRESS_DELIVER_ROOT", world.redress_deliver)
    monkeypatch.setattr(wp10_render, "SOURCES", world.sources)
    monkeypatch.setattr(wp10_render, "REDRESS_SOURCES", world.redress_sources)
    path, sha = world.request()
    return ["--request", str(path), "--request-sha256", sha, "--top-first-index", "0"]


def test_plan_redress_writes_its_own_plan_and_reports_per_base_and_kind(world, monkeypatch, capsys):
    redress_world(world)
    base = redress_cli(world, monkeypatch)
    world.redress_raw.mkdir(parents=True)
    assert wp10_render.main(["plan", *base, "--redress"]) == 0
    out = capsys.readouterr().out.replace(str(world.tmp), "")
    assert not world.raw.joinpath("plan.json").exists()  # the delivered runs' plan is not touched
    plan = json.loads((world.redress_raw / "plan.json").read_text())
    assert [e["run_id"] for e in plan["entries"]] == [
        "s31-hum", "s31-ped", "s31-site-hum", "s31-site-ped", "s31-both", "wp1-parent-hum", "wp1-parent-ped",
    ]  # fmt: skip
    assert plan["redress"]["layers"] == LAYERS and plan["redress"]["planned"] == 7 and plan["redress"]["no_redress_base"] == []
    assert set(plan["capture_worktrees"]) == {str(s.worktree) for s in world.redress_sources}
    assert "redress layers: humanoid,pedestrian,gear_humanoid,gear_pedestrian" in out
    assert "redress base benchmark:" in out and "redress base site:" in out and "redress base parent:" in out
    assert "redress template " + "parent-redress".ljust(64, "1") + " (computed)" in out
    assert "redress template " + "benchmark-redress".ljust(64, "1") + " (manifest)" in out
    assert "  humanoid: 1: s31-hum" in out and "  pedestrian: 2: s31-site-ped, s31-both" in out
    assert "no redress base: 0 (not planned in this mode)" in out
    assert "not a redress run (no humanoid, no pedestrian): 2" in out
    assert "plan: 7 entries, 0 flagged, 7 with water:" in out  # the fixture manifest has water
    assert not SEALED.search(out)
    # a layer list of one's own, in any order, kept in the capture's
    assert wp10_render.main(["plan", *base, "--redress", "--redress-layers", "gear_humanoid,humanoid"]) == 0
    plan = json.loads((world.redress_raw / "plan.json").read_text())
    assert plan["redress"]["layers"] == ["humanoid", "gear_humanoid"]
    assert {tuple(e["redress_layers"]) for e in plan["entries"]} == {("humanoid", "gear_humanoid")}
    # the normal plan is the delivered runs' and has no redress key
    assert wp10_render.main(["plan", *base]) == 0
    assert "redress" not in json.loads((world.raw / "plan.json").read_text())


def test_plan_redress_lists_a_base_without_a_redress_source_as_no_redress_base(world, monkeypatch, capsys):
    redress_world(world)
    base = redress_cli(world, monkeypatch)
    monkeypatch.setattr(wp10_render, "REDRESS_SOURCES", two_sources(world))
    world.redress_raw.mkdir(parents=True)
    assert wp10_render.main(["plan", *base, "--redress"]) == 0
    out = capsys.readouterr().out.replace(str(world.tmp), "")
    plan = json.loads((world.redress_raw / "plan.json").read_text())
    assert [r["run_id"] for r in plan["redress"]["no_redress_base"]] == ["wp1-parent-hum", "wp1-parent-ped"]
    assert "no redress base: 2 (not planned in this mode):" in out and "  wp1-parent-hum: parent, humanoid" in out
    assert "plan: 5 entries," in out


def test_redress_layers_need_redress_and_are_checked(world, monkeypatch, capsys):
    redress_world(world)
    base = redress_cli(world, monkeypatch)
    with pytest.raises(SystemExit):
        wp10_render.main(["plan", *base, "--redress-layers", "humanoid"])
    assert "--redress-layers needs --redress" in capsys.readouterr().err
    for bad, why in (("", "not one of"), ("humanoid,humanoid", "listed twice"), ("humanoid,robot", "not one of"), ("gear", "not one of"),
                     ("gear_humanoid", "gear_humanoid needs humanoid"), ("pedestrian,gear_humanoid", "gear_humanoid needs humanoid"),
                     ("gear_pedestrian", "gear_pedestrian needs pedestrian or humanoid")):  # fmt: skip
        with pytest.raises(SystemExit):
            wp10_render.main(["plan", *base, "--redress", "--redress-layers", bad])
        assert why in capsys.readouterr().err


def test_plan_redress_refuses_a_redress_worktree_that_is_not_at_its_pin(world, monkeypatch):
    redress_world(world)
    base = redress_cli(world, monkeypatch)
    world.redress_raw.mkdir(parents=True)
    assert wp10_render.main(["plan", *base, "--redress"]) == 0
    worktree = world.redress_sources[1].worktree
    (worktree / "DemoFrameCaptureV3.cs").write_text("// edited\n")
    assert wp10_render.main(["plan", *base, "--redress"]) == 2
    assert wp10_render.main(["plan", *base]) == 0  # the delivered runs' worktrees are other ones


def test_run_redress_delivers_below_the_redress_roots_only(world, monkeypatch):
    evidence = kinds_evidence(*HUMANOID)
    world.add("s31-aaa", "benchmark", **evidence)
    world.add("s31-jackal", "benchmark")
    base = redress_cli(world, monkeypatch)
    launcher = FakeLauncher(world, evidence=evidence)
    monkeypatch.setattr(wp10_render, "launch", launcher)
    monkeypatch.setattr(wp10_render.shutil, "which", lambda name: "/usr/bin/uv")
    monkeypatch.setattr(wp10_render, "FRAME_SIZE", SIZE)
    assert wp10_render.main(["run", *base, "--redress"]) == 0
    assert [e["run_id"] for e in json.loads((world.redress_raw / "plan.json").read_text())["entries"]] == ["s31-aaa"]
    assert listing(world.redress_deliver / "s31-aaa") == DELIVERABLE
    assert (world.redress_raw / "s31-aaa" / "attempts.json").is_file()
    assert not world.deliver.exists() and not (world.raw / "s31-aaa").exists()  # nothing of the delivered runs'
    assert len(launcher.calls) == 1 and "--redress-layers" in replay_args(launcher.calls[0]["argv"])


def test_finalize_failed_in_redress_mode_recomputes_the_entry_with_the_redress_sources(world, monkeypatch):
    world.add("s31-ok", "benchmark", **kinds_evidence(*HUMANOID))
    world.add("s31-aaa", "site", actors=grid_actors(skip={("jackal_chassis", 5)}, extra=HUMANOID),
              rotations=grid_rotations(extra=HUMANOID))  # fmt: skip
    base = redress_cli(world, monkeypatch)
    world.redress_raw.mkdir(parents=True)
    assert wp10_render.main(["finalize-failed", "s31-aaa", "--redress", "--reason", "neutral text"]) == 2  # no plan yet
    assert wp10_render.main(["plan", *base, "--redress"]) == 4  # s31-aaa is flagged
    assert wp10_render.main(["finalize-failed", "s31-ok", "--redress", "--reason", "neutral text"]) == 2
    entry = wp10_render.planned_entry(world.redress_raw, "s31-aaa")
    assert entry["redress_layers"] == LAYERS and entry["redress_kinds"] == ["humanoid"] and entry["source"] == "site"
    assert entry["flags"] == ["telemetry_sample_missing"]
    reason = "The archived telemetry has a gap at that time."
    assert wp10_render.main(["finalize-failed", "s31-aaa", "--redress", "--reason", reason]) == 0
    assert listing(world.redress_deliver / "s31-aaa") == {"FAILED.txt"} and not world.deliver.exists()
    # the normal plan.json (the delivered runs') does not know the run: it was never planned there
    assert wp10_render.planned_entry(world.raw, "s31-aaa") is None


@pytest.mark.skipif(not REAL_REQUEST.is_file(), reason="the real WP10 render request is not on this machine")
def test_the_real_request_has_72_redress_runs_the_5_parents_on_the_v4_redress(opened):
    """44 runs with a humanoid + 28 with a pedestrian (none with both) of the 102, all planned: the 5 WP1 parents among them
    (3 + 2) on the v4 redress worktree; 30 runs are no redress run."""
    doc = wp10_render.read_request(REAL_REQUEST, REAL_REQUEST_SHA256)
    result = wp10_render.plan_redress(doc, 0, LAYERS)
    plan = result["entries"]
    assert len(plan) == 72 and result["no_redress_base"] == []
    # the apply records are files of the worker (the v4 one is made by ``video.redress record-wp1``)
    assert all(e["flags"] in ([], ["redress_record_missing"]) for e in plan)
    assert Counter(kind for e in plan for kind in e["redress_kinds"]) == {"humanoid": 44, "pedestrian": 28}
    assert Counter((e["source"], tuple(e["redress_kinds"])) for e in plan) == {
        ("benchmark", ("humanoid",)): 32, ("benchmark", ("pedestrian",)): 17,
        ("site", ("humanoid",)): 9, ("site", ("pedestrian",)): 9,
        ("parent", ("humanoid",)): 3, ("parent", ("pedestrian",)): 2,
    }  # fmt: skip
    assert all(e["run_id"].startswith("wp1-parent-") for e in plan if e["source"] == "parent")
    assert len(result["not_redress"]) == 30 and 72 + 30 == 102
    assert all(e["redress_layers"] == LAYERS for e in plan)
    names = {Path(p).name for p in opened}
    assert names <= {"wp10_render_request.json", "job.json", "actors.csv", "rotations.csv", "build_manifest.json", "apply-rc3.json",
                     "apply-site.json", "apply-wp1.json"}  # fmt: skip


# --- Task 17 fix round 1 (PM R304): what an rc3/site redress run delivers is what 890e532 delivered, byte for byte ----------
GOLDEN_DIR = Path(__file__).parent / "golden"
GOLDEN_CASES = {  # name -> (source, evidence kinds): the three kinds of rc3/site redress run
    "benchmark_humanoid": ("benchmark", HUMANOID),
    "site_pedestrian": ("site", PEDESTRIAN),
    "benchmark_both": ("benchmark", (*HUMANOID, *PEDESTRIAN)),
}


def golden_deliverable(world, source, kinds):
    """frames.json and replay_check.json of a redress run as the driver writes them, as text, with only what depends on
    the machine replaced: each listed picture's sha256 (Pillow's PNG bytes) and the tmp directory in a path."""
    evidence = kinds_evidence(*kinds)
    world.add("s31-golden", source, t_star="10.5", ws="5.52", **evidence)
    (entry,) = world.redress_plan()["entries"]
    assert run_redress(world, FakeLauncher(world, [0], evidence=evidence), entry) == 0
    deliver = world.redress_deliver / "s31-golden"
    frames_text = (deliver / "frames.json").read_text(encoding="utf-8")
    frames = json.loads(frames_text)
    for item in frames["files"]:
        frames_text = frames_text.replace(item["sha256"], "<picture sha256>")
    check_text = (deliver / "replay_check.json").read_text(encoding="utf-8").replace(str(world.tmp), "<tmp>")
    return {"frames.json": frames_text, "replay_check.json": check_text}


@pytest.mark.parametrize("case", sorted(GOLDEN_CASES))
def test_an_rc3_or_site_redress_deliverable_is_byte_for_byte_what_890e532_delivered(world, case):
    """The golden files were written by the code of 890e532 (the batch of the 67 rc3/site runs runs it) on this fixture: a
    change of the driver, the frames check or the redress preflight must not change one byte of what such a run delivers
    (frames.json: redress_layers, redress_template, limitations; replay_check.json)."""
    source, kinds = GOLDEN_CASES[case]
    got = golden_deliverable(world, source, kinds)
    for name, text in got.items():
        assert text == (GOLDEN_DIR / f"{case}.{name}").read_text(encoding="utf-8"), f"{case}: {name}"


# --- Task 17 fix round 1 (review M3): the deliverable copies the seven contract keys of the capture's record and no other ----------
def test_the_deliverables_redress_layers_are_the_seven_contract_keys_in_the_captures_order(world):
    import video.frames as vf

    assert vf.REDRESS_LAYER_KEYS == ("kept", "deactivated_objects", "reenabled_renderers", "humanoid_avatars", "pedestrian_avatars",
                                     "gear_humanoid", "gear_pedestrian")  # fmt: skip
    evidence = kinds_evidence(*HUMANOID)
    world.add("s31-aaa", "benchmark", **evidence)
    (entry,) = world.redress_plan()["entries"]
    assert run_redress(world, FakeLauncher(world, [0], evidence=evidence), entry) == 0
    text = (world.redress_deliver / "s31-aaa" / "frames.json").read_text(encoding="utf-8")
    frames = json.loads(text)
    assert sorted(frames["redress_layers"]) == sorted(vf.REDRESS_LAYER_KEYS) and len(frames["redress_layers"]) == 7
    assert not [k for k in keys(frames["redress_layers"]) if SEALED.search(k)]


@pytest.mark.parametrize("which", ["top", "follow", "both"])
@pytest.mark.parametrize("extra", [{"note": "x"}, {"verdict_note": "x"}, {"gear_removed": 0}])
def test_a_capture_that_adds_a_key_to_the_redress_record_is_a_defect_not_a_delivery(world, which, extra):
    evidence = kinds_evidence(*HUMANOID)
    world.add("s31-aaa", "benchmark", **evidence)
    (entry,) = world.redress_plan()["entries"]
    lines = []
    wider = lambda name, record: {**record, **extra} if which in (name, "both") else record  # noqa: E731
    ctx = context(world, FakeLauncher(world, [0], evidence=evidence, redress=wider), log=lines.append)
    ctx.raw_root, ctx.deliver_root = world.redress_raw, world.redress_deliver
    assert wp10_render.run_plan([entry], ctx) == 4
    assert not (world.redress_deliver / "s31-aaa").exists()  # nothing delivered, nothing unseen written
    (trace,) = (world.redress_raw / "s31-aaa").glob("driver-error-*.txt")
    text = trace.read_text()
    assert "has keys the contract does not" in text or "record different" in text
    assert not [line for line in lines if SEALED.search(line.replace(str(world.tmp), ""))]
    assert json.loads((world.redress_raw / "s31-aaa" / "attempts.json").read_text())["accepted"] == 1  # accepted: rebuilt once fixed


# --- final review 3 (I1): the round-7 layout of renders-raw is final; the driver's own command line must not undo it ------------
def tree_bytes(directory):
    return {p.relative_to(directory).as_posix(): p.read_bytes() for p in sorted(directory.rglob("*")) if p.is_file()}


def raw_names(world, run_id):
    return sorted(p.name for p in (world.raw / run_id).iterdir())


def in_the_normal_root(world, run_id, evidence):
    """What assemble_r7 left: a v1 run with its accepted a1 in RAW_ROOT, and the redress deliverable of the same run as the
    directory of DELIVER_ROOT (``renders-raw``). Returns the normal plan's entry."""
    assert wp10_render.run_plan(world.plan(), context(world, FakeLauncher(world, [0], evidence=evidence))) == 0
    (entry,) = world.redress_plan()["entries"]
    assert run_redress(world, FakeLauncher(world, [0], evidence=evidence), entry) == 0
    shutil.rmtree(world.deliver / run_id)
    shutil.copytree(world.redress_deliver / run_id, world.deliver / run_id)
    (plan_entry,) = world.plan()
    return plan_entry


@pytest.mark.parametrize("baseline", [False, True])
def test_a_redress_deliverable_in_the_normal_root_is_never_rebuilt_replaced_or_launched_for(world, baseline):
    evidence = kinds_evidence(*HUMANOID)
    world.add("s31-aaa", "benchmark", **evidence)
    entry = in_the_normal_root(world, "s31-aaa", evidence)
    deliver = world.deliver / "s31-aaa"
    assert "redress_layers" in json.loads((deliver / "frames.json").read_text())
    assert not wp10_render.deliverable_complete(entry, deliver)  # the premise: for the normal plan it is not complete
    assert json.loads((world.raw / "s31-aaa" / "attempts.json").read_text())["accepted"] == 1  # and an old a1 could rebuild it
    before, state, raw = tree_bytes(deliver), (world.raw / "s31-aaa" / "attempts.json").read_bytes(), raw_names(world, "s31-aaa")
    again, lines = FakeLauncher(world, evidence=evidence), []
    assert wp10_render.run_plan(world.plan(), context(world, again, log=lines.append, baseline=baseline)) == 4
    assert again.calls == []  # no launch, not even the baseline
    assert tree_bytes(deliver) == before  # the same bytes, not rebuilt
    assert raw_names(world, "s31-aaa") == raw  # nothing moved aside (no replaced-*), nothing staged
    assert (world.raw / "s31-aaa" / "attempts.json").read_bytes() == state
    text = "\n".join(lines)
    assert "s31-aaa: flagged (a delivered directory that is not this plan's); not run, never rebuilt or replaced" in text
    assert "redress_layers, which this plan does not ask for" in text and "flagged 1" in text
    assert not SEALED.search(text.replace(str(world.tmp), ""))
    # the same run on the redress plan is complete: skipped as before, in either root
    (redress_entry,) = world.redress_plan()["entries"]
    assert wp10_render.deliverable_complete(redress_entry, deliver)


def test_a_ringed_deliverable_is_skipped_when_complete_and_left_alone_when_it_is_not_this_plans(world):
    world.add("s31-aaa")
    assert wp10_render.run_plan(world.plan(top_first_index=0), context(world, FakeLauncher(world, [0]))) == 0
    deliver = world.deliver / "s31-aaa"
    path = deliver / "frames.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "screen_marks": {"rule": "wp10-rings/v2"}}), encoding="utf-8")
    again, lines = FakeLauncher(world), []
    # extra keys do not make a deliverable incomplete (the rings-only runs): skipped as before
    assert wp10_render.run_plan(world.plan(top_first_index=0), context(world, again, log=lines.append)) == 0
    assert again.calls == [] and any("deliverable complete; skipped" in line for line in lines)
    # another plan (top_first.png from capture 1): the old accepted a1 would rebuild it in place; the rings are on it
    assert not wp10_render.deliverable_complete(world.plan(top_first_index=1)[0], deliver)
    before, raw, lines = tree_bytes(deliver), raw_names(world, "s31-aaa"), []
    assert wp10_render.run_plan(world.plan(top_first_index=1), context(world, again, log=lines.append, baseline=True)) == 4
    assert again.calls == [] and tree_bytes(deliver) == before and raw_names(world, "s31-aaa") == raw
    assert any("never rebuilt or replaced" in line and "screen_marks" in line for line in lines)


def test_a_directory_that_is_not_final_is_still_rebuilt_by_a_new_plan(world):
    """The guard is for the final layouts only: no frames.json, an unreadable one, or one with neither key is as before."""
    world.add("s31-aaa")
    assert wp10_render.run_plan(world.plan(top_first_index=0), context(world, FakeLauncher(world, [0]))) == 0
    deliver = world.deliver / "s31-aaa"
    (entry,) = world.plan(top_first_index=1)
    assert wp10_render.final_deliverable_reason(entry, deliver) is None
    (deliver / "frames.json").write_text("{", encoding="utf-8")
    assert wp10_render.final_deliverable_reason(entry, deliver) is None
    (deliver / "frames.json").write_text("[]", encoding="utf-8")
    assert wp10_render.final_deliverable_reason(entry, deliver) is None
    assert wp10_render.final_deliverable_reason(entry, world.deliver / "nowhere") is None
    again = FakeLauncher(world)
    assert wp10_render.run_plan(world.plan(top_first_index=1), context(world, again)) == 0 and again.calls == []
    assert len([p for p in (world.raw / "s31-aaa").iterdir() if p.name.startswith("replaced-")]) == 1  # moved aside, as before


def test_publish_never_moves_a_ringed_directory_aside(tmp_path):
    run_dir, deliver = tmp_path / "raw" / "run", tmp_path / "deliver" / "run"
    run_dir.mkdir(parents=True)
    deliver.mkdir(parents=True)
    staging = run_dir / "deliverable.partial"
    staging.mkdir()
    (staging / "new.txt").write_text("new", encoding="utf-8")
    (deliver / "frames.json").write_text(json.dumps({"screen_marks": {"rule": "wp10-rings/v2"}}), encoding="utf-8")
    with pytest.raises(wp10_render.Refused, match="screen_marks"):
        wp10_render._publish(staging, deliver, run_dir)
    assert (deliver / "frames.json").is_file() and not (deliver / "new.txt").exists()  # not moved aside, not replaced
    assert staging.is_dir() and not [p for p in run_dir.iterdir() if p.name.startswith("replaced-")]
    # the redress layers alone do not stop it (the redress mode replaces its own deliverables), nor does a plain directory
    for text in (json.dumps({"redress_layers": {}}), "{", None):
        (deliver / "frames.json").unlink(missing_ok=True)
        if text is not None:
            (deliver / "frames.json").write_text(text, encoding="utf-8")
        wp10_render._publish(staging, deliver, run_dir)
        assert (deliver / "new.txt").read_text() == "new"
        staging.mkdir()
        (staging / "new.txt").write_text("new", encoding="utf-8")
    assert len([p for p in run_dir.iterdir() if p.name.startswith("replaced-")]) == 3


def test_the_help_of_plan_and_redress_says_what_they_do_now(capsys):
    """Final review 3, m1: plan --redress writes REDRESS_RAW_ROOT/plan.json; the WP1 parents are planned on the v4 redress."""
    with pytest.raises(SystemExit):
        wp10_render.main(["--help"])
    top = " ".join(capsys.readouterr().out.split())
    assert "write RAW_ROOT/plan.json (with --redress: REDRESS_RAW_ROOT/plan.json)" in top
    with pytest.raises(SystemExit):
        wp10_render.main(["run", "--help"])
    text = " ".join(capsys.readouterr().out.split())
    assert "the WP1 parents on the v4 redress" in text and "none with the real sources" in text
    assert "(the WP1 parents) are listed" not in text
    assert "Tasks 3, 6, 8, 11 and 17" in " ".join((wp10_render.__doc__ or "").split())
