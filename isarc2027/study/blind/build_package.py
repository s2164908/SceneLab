"""Build the V3-D package for Lane H from the sample and the Video lane's replay frames.

    uv run python -m study.blind.build_package --batch B1 [--allow WORD ...]

Task texts: Stage 3.1 set C and the site tasks from the old repository at the site-tasks commit
(git show), O1 and O2 from the revealed copies (prompt field only), pipe prompts from the pilot-v1
tag.  Stage 3.1 / site frames come from frames/<unit_id>/ in the key directory (raw Unity frames,
frames.sha256, launches.json); eight are taken evenly from frame 1 to the last frame (frame 0 is the
renderer's warm-up frame, drawn before the scene lighting is applied: B1 measured it at a third to a
half of the brightness of frame 1 in 15 of 18 deliveries, a jump a rater would read as a scene
change).  Pipe frames
are the judged replay's existing frames.  --allow names an ordinary word that occurs in a verbatim
task text and would otherwise trip the leak scan; every allowed word is recorded in the key.
"""

import argparse
import hashlib
import json
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

from study.blind.package import build_package
from study.build_items import load_prompts

KEY_DIR = Path("/mnt/cold/scenelab-isarc27/human/blind-v2")
ITEMS_DIR = Path("/mnt/cold/scenelab-isarc27/blind-review/items")
OLD_REPO = Path.home() / "Dev" / "projects" / "SceneLab-isarc27"
SITE_TASKS_REF = "002a0e58"
REVEALED = Path("/data/scenelab-stage31/revealed")
PILOT_PROMPTS_REF = "pilot-v1:benchmarks/heldout_v1.jsonl"
N_FRAMES = 8
# 30 s at 10 fps; a delivery much shorter than this was cut before the end of the episode.
MIN_REPLAY_FRAMES = 295
# Leading frames the renderer draws before the scene lighting is applied; never shown to raters.
WARMUP_FRAMES = 1
# Neutral names for the pilot cameras in the package (Lane H: no method, condition or run words).
PIPE_CAMERAS = {"chase": "follow", "interior_fixed": "inside", "exterior_fixed": "outside"}


class FramesError(ValueError):
    pass


def _git_show(ref: str) -> str:
    return subprocess.run(["git", "-C", str(OLD_REPO), "show", ref], check=True,
                          capture_output=True, text=True).stdout


def _prompts(task_set: Mapping) -> dict[str, str]:
    return {t["task_id"]: t["prompt"] for t in task_set["tasks"]}


def task_texts() -> tuple[dict[str, str], dict[str, str]]:
    """Task id -> verbatim prompt, and source -> sha256 of the file it came from."""
    texts, sources = {}, {}
    for ref in (f"{SITE_TASKS_REF}:benchmarks/stage31/C.json",
                f"{SITE_TASKS_REF}:benchmarks/isarc27/site.json"):
        raw = _git_show(ref)
        texts.update(_prompts(json.loads(raw)))
        sources[ref] = hashlib.sha256(raw.encode()).hexdigest()
    for name in ("O1", "O2"):
        path = REVEALED / f"{name}.json"
        raw = path.read_bytes()
        texts.update(_prompts(json.loads(raw)))
        sources[str(path)] = hashlib.sha256(raw).hexdigest()
    raw = _git_show(PILOT_PROMPTS_REF)
    texts.update(load_prompts(raw))
    sources[PILOT_PROMPTS_REF] = hashlib.sha256(raw.encode()).hexdigest()
    return texts, sources


def pipe_frame_name(name: str) -> str:
    camera, index = name.rsplit("_k", 1)
    return f"{PIPE_CAMERAS[camera]}_k{index}"


def pick_evenly(n_available: int, n: int = N_FRAMES) -> list[int]:
    """Indices of n frames spread evenly from the first to the last, both included."""
    if n_available < n:
        raise FramesError(f"only {n_available} frames, need {n}")
    return [round(k * (n_available - 1) / (n - 1)) for k in range(n)]


def accepted_launch(summary: Mapping, where: Path) -> int:
    """The R42 accepted launch of a Video delivery (video/clip_common.py check_launches): the last
    launch, and the only one that exited 0 with a verdict matching the archive; the cell itself exited 0."""
    rows = summary.get("launches") or []
    matched = [r.get("launch") for r in rows if r.get("exit") == 0 and r.get("match") is True]
    accepted = summary.get("accepted_launch")
    if not rows or accepted != len(rows) or matched != [accepted] or summary.get("exit_code") != 0:
        raise FramesError(f"{where}: no accepted launch whose verdict matches the archive "
                          f"(accepted {accepted!r}, matching {matched}, "
                          f"exit_code {summary.get('exit_code')!r})")
    return accepted


def _frame_number(path: Path) -> int:
    return int(path.stem.removeprefix("frame_"))


def replay_frames(frame_dir: Path, min_frames: int = MIN_REPLAY_FRAMES) -> dict[str, Path]:
    """view_k0..k7 from a Video delivery, after checking frames.sha256 and the R42 launch log."""
    accepted_launch(json.loads((frame_dir / "launches.json").read_text()), frame_dir)
    listed = {}
    for line in (frame_dir / "frames.sha256").read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        listed[name.lstrip("*")] = digest
    frames = sorted(frame_dir.glob("frame_*.png"), key=_frame_number)
    if sorted(p.name for p in frames) != sorted(listed):
        raise FramesError(f"{frame_dir}: frames on disk differ from frames.sha256")
    if len(frames) < min_frames:
        raise FramesError(f"{frame_dir}: {len(frames)} frames, fewer than the {min_frames} of a "
                          "full 30 s episode at 10 fps")
    shown = frames[WARMUP_FRAMES:]
    picked = {}
    for k, i in enumerate(pick_evenly(len(shown))):
        path = shown[i]
        if hashlib.sha256(path.read_bytes()).hexdigest() != listed[path.name]:
            raise FramesError(f"{path}: sha256 differs from frames.sha256")
        picked[f"view_k{k}"] = path
    return picked


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--batch", required=True)
    parser.add_argument("--allow", action="append", default=[])
    parser.add_argument("--key-dir", type=Path, default=KEY_DIR)
    parser.add_argument("--items-dir", type=Path, default=ITEMS_DIR)
    args = parser.parse_args(argv)

    sample = json.loads((args.key_dir / "sample.json").read_text())
    texts, sources = task_texts()

    def frames_for(unit: Mapping) -> Mapping[str, Path]:
        if unit["family"] == "pipe":
            return {pipe_frame_name(name): Path(p)
                    for name, p in sample["pipe_frames"][unit["unit_id"]].items()}
        return replay_frames(args.key_dir / "frames" / unit["unit_id"])

    extra = {
        "task_text_sources": sources,
        "sample_sha256": hashlib.sha256((args.key_dir / "sample.json").read_bytes()).hexdigest(),
        "replay_frame_pick": f"{N_FRAMES} evenly from frame {WARMUP_FRAMES} to the last; "
                             f"frames before {WARMUP_FRAMES} are renderer warm-up",
    }
    key = build_package(
        sample["units"], frames_for, lambda u: texts[u["task_id"]],
        args.items_dir / args.batch, args.key_dir / f"key-{args.batch}.json",
        allowed_words=args.allow, extra=extra,
    )
    print(f"package {args.items_dir / args.batch}: {len(key['items'])} items; "
          f"allowed words {sorted(args.allow)}")


if __name__ == "__main__":
    main()
