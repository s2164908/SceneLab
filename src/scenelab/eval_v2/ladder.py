"""The design-size ladder, capacity and the outcome-blind size rule (06 §2.3, §2.4; 07 §6.2, §6.3; KD10).

A port of the design history's ``matrix_v2.py`` and ``ladder_v2.py`` (spine v2 S10.4, printed inline there and never a
repository file): worker-hour demand per design size at a job time, with the spine's planning constants frozen (call
50 s, S*-family turn 55 s, 15 s per job, Track R runs x 0.75, the per-cell job and slot counts).  Only the job time is
measured, as 07 §6.3 rule 4 says ("Demand is recomputed with ``ladder_v2.py`` at that exact value"); the measured
call and turn medians are reported beside the decision, never used (the manager's design judgment of 23 Oct).

Capacity (07 §6.3): scheduled hours H = 158 h per week less dated maintenance, the duty factor u measured in the
saturated window, normal weeks 0.9 u H clamped to [45, 60] h and holiday weeks 0.75 x 0.9 u H clamped to [30, 45] h,
summed over the campaign's weeks.  The size rule (KD10): the largest design whose demand at the burn-in p50 job time
is at most 0.8 C; if none fits, 07 §4.4's no-fit rule.  Timing and capacity only, never outcomes.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

# --- matrix_v2.py's constants (frozen planning values) -----------------------------------------------------------
CALL_S: Final = 50.0
TURN_S: Final = 55.0
JOB_OVERHEAD_S: Final = 15.0
TRACK_R_FACTOR: Final = 0.75  # Track R runs ~25% shorter (shared precomputed root, earlier stops)
# cell: (jobs incl. 3 replays, serial slots, uses turns?)
CELLS: Final[dict[str, tuple[int, int, bool]]] = {
    "A": (6, 6, False),
    "Bx3": (11, 15, False),
    "S*": (11, 48, True),
    "S*-struct": (11, 45, True),
    "MA": (11, 30, False),
    "MA-static": (11, 28, False),
    "MA-verdict": (11, 28, False),
}
# Study 2: verification slots per organisation
STUDY2_SLOTS: Final[dict[str, int]] = {
    "SC": 22,
    "Fn": 38,
    "Hi": 33,
    "Hy": 36,
    "Hy-inv": 34,
    "Hi-obj": 33,
}
G_CELLS: Final = ("MA", "MA-static", "S*-struct", "S*")
R_CELLS: Final = ("A", "Bx3", "S*", "S*-struct", "MA", "MA-static", "MA-verdict")
ORGS: Final = ("SC", "Fn", "Hi", "Hy", "Hy-inv")
FB5: Final = "S-min/FB5"


@dataclass(frozen=True)
class Size:
    """One rung of ladder_v2's SIZES: Track G and Track R blocks, S* on Track G, Study 2's prompts and seeds, Study 3b
    builds and the DVC-heldout cells; ``c1_n`` and ``c2_n`` are the contrasts' block counts (06 §2.3)."""

    name: str
    n_g: int
    n_r: int
    s_on_g: bool
    study2: str  # "core+seeds", "core" or "2p"
    s3b: int
    heldout_cells: int

    @property
    def c1_n(self) -> int:
        return self.n_g

    @property
    def c2_n(self) -> int:
        return self.n_g + self.n_r


# The ladder in its order (06 §2.4: buy blocks, then drop Study 2's seeds and half of 3b, then S* on Track G, then
# Track G blocks, then FB5); the first that fits is the largest.
SIZES: Final[tuple[Size, ...]] = (
    Size("S-plus", 40, 16, True, "core+seeds", 144, 4),
    Size("S-full", 32, 16, True, "core+seeds", 144, 4),
    Size("S-mid", 32, 16, True, "core", 72, 3),
    Size("S-lean", 32, 16, False, "core", 72, 3),
    Size("S-min", 24, 16, False, "2p", 72, 3),
    Size(FB5, 24, 16, False, "2p", 72, 3),
)
SIZE_BY_NAME: Final = {s.name: s for s in SIZES}


def run_minutes(cell: str, job_s: float, factor: float = 1.0) -> float:
    jobs, slots, turns = CELLS[cell]
    return (jobs * (job_s + JOB_OVERHEAD_S) + slots * (TURN_S if turns else CALL_S)) / 60 * factor


def study2_minutes(org: str, job_s: float) -> float:
    return (11 * (job_s + JOB_OVERHEAD_S) + STUDY2_SLOTS[org] * CALL_S) / 60


def _fb5_minutes(cell: str, job_s: float, factor: float = 1.0) -> float:
    jobs, slots, turns = CELLS[cell]
    in_loop = jobs if cell == "A" else 9  # 6 + 3 executions
    return (
        (in_loop * (job_s + JOB_OVERHEAD_S) + 0.75 * slots * (TURN_S if turns else CALL_S))
        / 60
        * factor
    )


def demand(size: Size, job_s: float, prevalence: int = 16) -> dict[str, float]:
    """Worker-hours of a design at a job time (matrix_v2's ``design``; ladder_v2's FB5 rung for S-min/FB5)."""
    if size.name == FB5:
        g = sum(_fb5_minutes(c, job_s) for c in ("MA", "MA-static", "S*-struct")) * size.n_g / 60
        r = sum(_fb5_minutes(c, job_s, TRACK_R_FACTOR) for c in R_CELLS) * size.n_r / 60
        s1 = (g + r) * 1.1
        s2 = (
            sum(study2_minutes(o, job_s) for o in ORGS) * 2 * 2 / 60
            + study2_minutes("Hi-obj", job_s) * 2 / 60
            + 4 * study2_minutes("Fn", job_s) / 60
        ) * 1.1
        extras = (24 * 3 + 24 * 3 * 3 + 16 * 3 + 24 * 1.5) * (
            job_s + JOB_OVERHEAD_S
        ) / 3600 + 16 * (4 * (job_s + JOB_OVERHEAD_S) + 150) / 3600
        s3b = 5.0  # ladder_v2's FB5 line adds a flat 5 h for Study 3b's 72 builds
        return {"s1": s1, "s2": s2, "s3b": s3b, "extras": extras, "total": s1 + s2 + s3b + extras}
    cells = [c for c in G_CELLS if size.s_on_g or c != "S*"]
    g = sum(run_minutes(c, job_s) for c in cells) * size.n_g / 60
    r = sum(run_minutes(c, job_s, TRACK_R_FACTOR) for c in R_CELLS) * size.n_r / 60
    s1 = (g + r) * 1.10  # +10% infrastructure re-runs

    def replays(jobs: float) -> float:
        return jobs * (job_s + JOB_OVERHEAD_S) / 3600

    extras = (
        replays(size.n_g * 3)  # MA-1shot
        + replays(size.n_g * min(size.heldout_cells, len(cells)) * 3)  # DVC-heldout
        + replays(size.n_r * 3)  # B(k = 1)
        + replays(size.n_g * 0.5 * 3)  # execution-matched C1, ~half replayed
        + prevalence * (4 * (job_s + JOB_OVERHEAD_S) + 3 * CALL_S) / 3600  # the prevalence arm
    )
    prompts = 3 if size.study2.startswith("core") else 2
    s2 = (
        sum(study2_minutes(o, job_s) for o in ORGS) * prompts * 2 / 60
        + study2_minutes("Hi-obj", job_s) * prompts / 60
        + 4 * study2_minutes("Fn", job_s) / 60
    )
    if size.study2.endswith("seeds"):
        s2 += sum(study2_minutes(o, job_s) for o in ("Hi", "Hy", "Hy-inv")) * 3 * 2 / 60
    s2 *= 1.10
    s3b = size.s3b * ((job_s + JOB_OVERHEAD_S) + CALL_S) / 3600
    return {"s1": s1, "s2": s2, "s3b": s3b, "extras": extras, "total": s1 + s2 + s3b + extras}


# --- capacity (07 §6.3) -------------------------------------------------------------------------------------------
SCHEDULED_H: Final = 158.0  # 168 h less the weekday 08:00-10:00 service window
NORMAL: Final = (45.0, 60.0)
HOLIDAY: Final = (30.0, 45.0)
HOLIDAY_FACTOR: Final = 0.75
WEEKS: Final[dict[str, bool]] = {  # week: holiday?
    "W7": False,
    "W8": True,
    "W9": True,
    "W10": False,
    "W11": False,
    "W12": False,
    "W13": False,
}
# 07 §6.3 (on time: W7-W13) and §4.4 (a G2 or first G3 slip: W8-W13; a second G3 slip: W10-W13).
SCENARIOS: Final[dict[str, tuple[str, ...]]] = {
    "on-time": ("W7", "W8", "W9", "W10", "W11", "W12", "W13"),
    "slip": ("W8", "W9", "W10", "W11", "W12", "W13"),
    "second-slip": ("W10", "W11", "W12", "W13"),
}
# 07 §5.3: the saturated window, Fri 4 Dec 18:00 to Mon 7 Dec 08:00 (AEDT)
WINDOW: Final = (
    datetime.fromisoformat("2026-12-04T18:00:00+11:00"),
    datetime.fromisoformat("2026-12-07T08:00:00+11:00"),
)


def capacity(
    u: float, scenario: str = "on-time", maintenance_h: Mapping[str, float] | None = None
) -> dict[str, Any]:
    """C over the scenario's weeks from the duty factor ``u``; ``maintenance_h`` takes dated maintenance hours off a
    week's H."""
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario {scenario!r}; one of {sorted(SCENARIOS)}")
    weeks: dict[str, dict[str, Any]] = {}
    for week in SCENARIOS[scenario]:
        h = SCHEDULED_H - (maintenance_h or {}).get(week, 0.0)
        holiday = WEEKS[week]
        raw = (HOLIDAY_FACTOR if holiday else 1.0) * 0.9 * u * h
        lo, hi = HOLIDAY if holiday else NORMAL
        weeks[week] = {"holiday": holiday, "H": h, "unclamped": raw, "C_w": min(hi, max(lo, raw))}
    total = sum(float(w["C_w"]) for w in weeks.values())
    return {"u": u, "scenario": scenario, "weeks": weeks, "C": total}


Interval = tuple[datetime, datetime]


def _clip(spans: Iterable[Interval], lo: datetime, hi: datetime) -> list[Interval]:
    out = [(max(a, lo), min(b, hi)) for a, b in spans]
    return [(a, b) for a, b in out if b > a]


def _union(spans: Iterable[Interval]) -> list[Interval]:
    merged: list[Interval] = []
    for a, b in sorted(spans):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def _minus(spans: Sequence[Interval], cuts: Sequence[Interval]) -> list[Interval]:
    out = list(spans)
    for c0, c1 in _union(cuts):
        nxt: list[Interval] = []
        for a, b in out:
            if b <= c0 or a >= c1:
                nxt.append((a, b))
                continue
            if a < c0:
                nxt.append((a, c0))
            if b > c1:
                nxt.append((c1, b))
        out = nxt
    return out


def _hours(spans: Iterable[Interval]) -> float:
    return sum((b - a).total_seconds() for a, b in spans) / 3600


def busy_spans(lines: Iterable[str]) -> tuple[list[Interval], list[str]]:
    """The worker's busy time from ``worker-usage.log``: each ``START`` to its ``END`` (same lane and purpose).  The
    lock is exclusive, so a ``START`` with no ``END`` ends at the next ``START``; it is listed."""
    events: list[tuple[datetime, str, tuple[str, str]]] = []
    for line in lines:
        tokens = line.split()
        if len(tokens) < 4 or tokens[1] not in ("START", "END"):
            continue
        try:
            at = datetime.fromisoformat(tokens[0])
        except ValueError:
            continue
        events.append((at, tokens[1], (tokens[2], tokens[3])))
    events.sort(key=lambda e: e[0])
    spans: list[Interval] = []
    unmatched: list[str] = []
    open_: tuple[datetime, tuple[str, str]] | None = None
    for at, kind, key in events:
        if kind == "START":
            if open_ is not None:
                spans.append((open_[0], at))
                unmatched.append(f"{open_[0].isoformat()} START {' '.join(open_[1])}")
            open_ = (at, key)
        elif open_ is not None and open_[1] == key:
            spans.append((open_[0], at))
            open_ = None
    if open_ is not None:
        unmatched.append(f"{open_[0].isoformat()} START {' '.join(open_[1])} (no END)")
        spans.append((open_[0], max(at for at, _, _ in events)))
    return spans, unmatched


def duty_factor(
    lines: Iterable[str],
    window: Interval = WINDOW,
    excluded: Sequence[Interval] = (),
) -> dict[str, Any]:
    """u = hours with a job on the worker / window hours, the operators' excluded empty-queue time taken out of both
    (07 §6.3 rule 2)."""
    spans, unmatched = busy_spans(lines)
    counted = _minus([window], _clip(excluded, *window))
    busy = _minus(_union(_clip(spans, *window)), _clip(excluded, *window))
    hours = _hours(counted)
    return {
        "window": [window[0].isoformat(), window[1].isoformat()],
        "excluded": [[a.isoformat(), b.isoformat()] for a, b in excluded],
        "window_hours": hours,
        "busy_hours": _hours(busy),
        "u": _hours(busy) / hours if hours else None,
        "unmatched_starts": unmatched,
    }


# --- the size rule (KD10) -------------------------------------------------------------------------------------------
NO_FIT: Final = (
    "no rung fits 0.8 C: 07 §4.4's no-fit rule (S-min/FB5 in the stratified order to the end of W13, truncated by "
    "KC5's balanced prefix; confirmatory status by 07 §9.2)"
)


def size_rule(job_s: float, c: float) -> dict[str, Any]:
    """The largest design whose demand at ``job_s`` is at most 0.8 C (06 §2.4, 07 §6.3)."""
    budget = 0.8 * c
    rungs = [{"size": s.name, "demand_h": demand(s, job_s)["total"]} for s in SIZES]
    chosen = next((r["size"] for r in rungs if float(r["demand_h"]) <= budget), None)  # type: ignore[arg-type]
    return {
        "job_s": job_s,
        "C": c,
        "budget_h": budget,
        "rungs": rungs,
        "size": chosen,
        "no_fit": None if chosen is not None else NO_FIT,
    }
