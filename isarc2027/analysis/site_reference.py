"""Reference-run numbers outside the 27 site cells (derived ``site_reference.json``): Figure 2's frames
and caption stop gaps, the stop gaps of two launches of one build, and the pipe panel's run.

Everything comes from ``data/figures/fig2/`` (``analysis.export_fig2``). The figure's panels and stop
gaps are of the redressed run ``FIGURE_RUN`` (``summary-<run>.json``: the entry of each task's used launch);
the two launches are of ``LAUNCH_RUN`` and its repeat, a different build. Stop gaps are the summaries'
``stop_gap_m``, which is the verifier's ``derived_stop_gap_m`` (R21).
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

FIG2_DIR: Final = "data/figures/fig2"
FIGURE_RUN: Final = "raw-t19b"  # Figure 2 panels and fig2.stop_gap_m (Task 19b, redress v2)
LAUNCH_RUN: Final = "raw-t17b"  # first of the two launches of one build (exec_launch)
PANEL_N: Final = 2  # frames.json "n" of the critical frame of each site task
LAUNCHES: Final = 2  # launches of one build compared for the execution variability
_PIPE_KEYS: Final = ("run_id", "condition", "case_id", "seed", "replay_seed", "frame", "v_verdict")


class SiteReferenceError(ValueError):
    """The Figure 2 files are inconsistent; no derived file is written."""


def load_fig2(root: Path) -> dict[str, object]:
    """The JSON files of ``data/figures/fig2/`` by name stem (``frames``, ``launches``, ``pipe``,
    ``summary-raw-t17b``, ``summary-raw-t19b``, ...)."""
    paths = sorted((root / FIG2_DIR).glob("*.json"))
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in paths}


def _capability_of(design: Mapping) -> dict[str, int]:
    return {t["task_id"]: t["capability"] for t in design["tasks"]}


def _gap(entry: Mapping, what: str) -> float:
    value = entry.get("stop_gap_m")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SiteReferenceError(f"{what}: stop_gap_m {value!r} is not a number")
    return value


def _fig2(frames: Mapping, summary: Sequence[Mapping], capabilities: Mapping[str, int]) -> dict:
    panels = [
        {k: f[k] for k in ("file", "task_id", "sim_time_s", "sha256", "shows")}
        for f in frames["frames"]
        if f["n"] == PANEL_N
    ]
    gaps = {}
    for panel in panels:
        mine = [e for e in summary if e["task_id"] == panel["task_id"]]
        if len(mine) != 1:
            raise SiteReferenceError(f"summary-{FIGURE_RUN}: {len(mine)} entries for {panel['task_id']}")
        if mine[0]["stop_gap_m"] is not None:
            gaps[str(capabilities[panel["task_id"]])] = _gap(mine[0], panel["task_id"])
    return {"run": FIGURE_RUN, "panels": panels, "stop_gap_m": dict(sorted(gaps.items()))}


def _exec_launch(launches: Mapping, fig2: Mapping[str, object]) -> dict:
    """The launches of ``launches.json``, each checked against the registered summary it names (same
    task, seed, evidence, outcome and stop gap), all of one cell and one build input."""
    runs = launches["launches"]
    if len(runs) != LAUNCHES:
        raise SiteReferenceError(f"launches.json: {len(runs)} launches, expected {LAUNCHES}")
    for run in runs:
        summary = fig2[run["summary"].removesuffix(".json")]
        mine = [e for e in summary if (e["task_id"], e["seed"]) == (run["task_id"], run["seed"])]
        if len(mine) != 1 or any(mine[0][k] != run[k] for k in ("evidence", "outcome", "stop_gap_m")):
            raise SiteReferenceError(f"launches.json: {run['evidence']} does not match {run['summary']}")
    first = runs[0]
    for run in runs[1:]:
        for key in ("task_id", "seed", "outcome"):
            if run[key] != first[key]:
                raise SiteReferenceError(f"launches.json: {key} {run[key]!r} differs from {first[key]!r}")
        for key in ("spec_sha256", "goal_sha256"):
            if run["build_receipt"][key] != first["build_receipt"][key]:
                raise SiteReferenceError(f"launches.json: build {key} differs between launches")
    gaps = [_gap(r, f"launches.json {r['evidence']}") for r in runs]
    return {
        "task_id": first["task_id"],
        "seed": first["seed"],
        "outcome": first["outcome"],
        "launches": len(runs),
        "stop_gap_m": gaps,
        "min": min(gaps),
        "max": max(gaps),
        "run": LAUNCH_RUN,
    }


def site_reference_summary(fig2: Mapping[str, Mapping], design: Mapping) -> dict:
    """``data/derived/site_reference.json``. ``fig2`` is ``load_fig2``; ``design`` is
    ``data/site/design.json`` (task id -> capability). Each launch must agree with its summary, and the
    first is ``LAUNCH_RUN``'s."""
    try:
        capabilities = _capability_of(design)
        summary = fig2[f"summary-{FIGURE_RUN}"]
        launch = _exec_launch(fig2["launches"], fig2)
        if fig2["launches"]["launches"][0]["summary"] != f"summary-{LAUNCH_RUN}.json":
            raise SiteReferenceError(f"launches.json: the first launch is not summary-{LAUNCH_RUN}.json")
        pipe = fig2["pipe"]
        return {
            "fig2": _fig2(fig2["frames"], summary, capabilities),
            "exec_launch": launch,
            "pipe": {k: pipe[k] for k in _PIPE_KEYS},
        }
    except (KeyError, TypeError, IndexError) as error:
        raise SiteReferenceError(f"data/figures/fig2: missing {error}") from None
