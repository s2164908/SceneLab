"""The capture profile's review before G1c (S3-B30's open points), read from recorded clean episodes: per run, seed and
canonical frame, the label shares of the whole frame, the robot's pixels, and the required-view measurements of
``verify_v2.capture_frames`` (the aimed-at region's seen and wall shares, RV-1/RV-2's verdict). Offline; no Unity.

    uv run --frozen python artifacts/capture-profile-review-r1/scripts/review.py --run <run dir> ... --out <stem>
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np

from scenelab.contracts.v2.capture import MASK_LABELS
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.paths import repo_root
from scenelab.verify_v2.capture_frames import (
    canonical_frames,
    load_index,
    read_mask,
    required_views_verdict,
    view_regions,
)

NAMES = {v: k for k, v in MASK_LABELS.items()}


def one_seed(capture: Path, goal: GoalSpec) -> dict[str, Any]:
    frames = []
    for f in canonical_frames(capture, load_index(capture)):
        if f.mask is None or not f.mask.is_file():
            continue
        mask = read_mask(f.mask)
        values, counts = np.unique(mask, return_counts=True)
        shares = {
            NAMES.get(int(v), str(v)): round(int(c) / mask.size, 4)
            for v, c in zip(values, counts, strict=True)
        }
        half = mask.shape[1] // 2
        frames.append(
            {
                "frame": f.label,
                "camera": f.camera,
                "t": f.t,
                "label_shares": shares,
                "wall_share_left_half": round(
                    float((mask[:, :half] == MASK_LABELS["wall"]).mean()), 4
                ),
                "wall_share_right_half": round(
                    float((mask[:, half:] == MASK_LABELS["wall"]).mean()), 4
                ),
                "robot_px": int((mask == MASK_LABELS["robot"]).sum()),
            }
        )
    return {
        "frames": frames,
        "view_regions": view_regions(capture, goal),
        "required_views_verdict": required_views_verdict(capture, goal),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root = repo_root()
    out: dict[str, Any] = {}
    for run in args.run:
        summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
        goal = GoalSpec.model_validate_json((root / summary["goal"]).read_bytes())
        out[f"{run.parent.name}/{run.name}"] = {
            "spec": summary.get("spec"),
            "goal": summary["goal"],
            "template_sha256": summary.get("template_sha256"),
            "seeds": {
                seed.name: one_seed(seed / "first_in_session" / "capture", goal)
                for seed in sorted(run.glob("seed_*"))
            },
        }
    args.out.with_suffix(".json").write_text(
        json.dumps(out, indent=1, sort_keys=True, default=str) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
