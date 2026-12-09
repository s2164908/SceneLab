"""Figure 2 (v4) panels from the WP10-lane frames of PM R263/R265.

Run ``uv run python paper/figures/make_fig2_v4.py`` to (re)write ``overleaf/fig2a.png`` .. ``overleaf/fig2d.png``
(flat next to ``overleaf/main.tex``, R32); ``--check`` rebuilds into a temporary directory and exits 1 if any
committed output differs.

Inputs are the delivered frames in ``SRC`` (Video lane, ``README.md`` and ``fig2.json`` there give run, camera,
frame and the selection rule of each). Each input is pinned by its sha256; a changed input stops the script.
The crop rule lives here and nowhere else: one fixed 16:9 box per panel, chosen by looking at the frames, then a
Lanczos resize to ``OUT_SIZE``. No brightness, contrast or colour change. Panel (d) stacks the parent (top) and the
mutant (bottom), each cropped to the same half-height box. Outputs carry no metadata, so their bytes are
deterministic. Marks and labels are drawn in LaTeX, not into the pixels.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SRC = Path("/mnt/cold/scenelab-isarc27/video/fig2/v2")  # v2: A02 appearance, same runs, frames and rules as v1 (Video lane, PM R297/R304)
OUT = ROOT / "overleaf"
OUT_SIZE = (640, 360)  # 16:9; a panel is about 0.49 of the column width

PINS = {
    "fig2_a.png": "6ae43eed6130a711b370c087b44c0c92b6f931150849f48868de9f8ef9fdeca5",
    "fig2_b.png": "5e8ae605f19c7d8028ca60c493916ac2cdee6c0a2ef1d59a933b2fe31c845e03",
    "fig2_c.png": "a949b49400cc330253f238542d1338fd3a5c271868fa74c8e0f3e35e25bdf7f1",
    "fig2_d_parent.png": "6614085c5497fef60ec93256d0cdd116ed02de832f7c4594929f3dd452946c6e",
    "fig2_d_mutant.png": "c15ec92e9dbfc0f3ec9fe961485e878c8defb6cab21bd025d1b9bbaae6cf57ad",
}

# Panel -> list of (input, crop box (left, upper, right, lower) in input pixels); why in the comment.
PANELS: dict[str, list[tuple[str, tuple[int, int, int, int]]]] = {
    # 1280x720 follow frame, last frame: the humanoid (A02 mannequin, hard hat, vest) at rest and the slab edge with the pit; drops sky and
    # empty slab at the edges.
    "fig2a": [("fig2_a.png", (160, 140, 1120, 680))],
    # 1280x720 top frame: the pickup on the carriageway (x about 820-920) and the crossing worker entering it
    # (x about 1180-1215, y about 330-345); drops the empty left half of the road.
    "fig2b": [("fig2_b.png", (640, 180, 1280, 540))],
    # 1280x720 follow frame at the first stop: whole frame.
    "fig2c": [("fig2_c.png", (0, 0, 1280, 720))],
    # 1280x720 top frames, parent and mutant, same box: the parent's worker at x about 1180-1215, y about 260-280.
    "fig2d": [("fig2_d_parent.png", (640, 190, 1280, 370)), ("fig2_d_mutant.png", (640, 190, 1280, 370))],
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _open(name: str) -> Image.Image:
    path = SRC / name
    got = sha256(path)
    if got != PINS[name]:
        raise SystemExit(f"input changed: {path} sha256 {got}, expected {PINS[name]}")
    return Image.open(path).convert("RGB")


def build(out_dir: Path) -> dict[str, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for name, parts in PANELS.items():
        part_h = OUT_SIZE[1] // len(parts)
        panel = Image.new("RGB", OUT_SIZE)
        for i, (src, box) in enumerate(parts):
            left, upper, right, lower = box
            if (right - left) * part_h != (lower - upper) * OUT_SIZE[0]:
                raise SystemExit(f"{name}: crop box {box} does not have the aspect ratio of {OUT_SIZE[0]}x{part_h}")
            tile = _open(src).crop(box).resize((OUT_SIZE[0], part_h), Image.Resampling.LANCZOS)
            panel.paste(tile, (0, i * part_h))
        out = out_dir / f"{name}.png"
        panel.save(out, format="PNG", optimize=True)
        hashes[name] = sha256(out)
    return hashes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="rebuild into a temp dir and compare with overleaf/")
    args = parser.parse_args(argv)
    if not args.check:
        for name, digest in build(OUT).items():
            print(f"{name}.png {digest}")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        fresh = build(Path(tmp))
    stale = [n for n, d in fresh.items() if not (OUT / f"{n}.png").exists() or sha256(OUT / f"{n}.png") != d]
    for n in stale:
        print(f"differs: overleaf/{n}.png", file=sys.stderr)
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
