"""The stage 3 campaign harness core (``scenelab campaign-v2``; contracts in ``contracts.v2.campaign``).

Study 1's blocks run unattended under the daemon, one slot per chunk, from a frozen schedule into an append-only
ledger that resumes by slot. Patterns from stage 2's ``scenelab benchmark`` (a frozen header that refuses other inputs,
resume, ``--max-runs`` chunks, one JSON summary for the daemon), not its code (stage 2's pipeline stays as the soak
runs it). The manager's design judgments of 23 Oct, (a) to (l), are noted where they apply.

* **Schedule** (06 §2, §7): the order file's blocks, cut to the design size (KD10: a prefix of Track G super-blocks and
  the size's Track G cells; all 16 Track R blocks x 7 cells); per Track R block a ``precompute`` slot (the shared
  seeded root) first; per block its ``run`` slots in the block's cell order (a run includes its replays); after the
  block its ``derived`` slots (MA-1shot, B(k = 1), the execution-matched C1, replay-only); the prevalence arm after
  Study 1's blocks (design judgment). Study 2 and 3b slots exist only once Prereg-2 is public.
* **Next slot**: the first slot of a stream without a completed attempt (so a failed slot is retried before the next).
  Study 2 joins on ``study2_from`` and is interleaved 1:1 by the ledger's worker-seconds: the study with fewer goes
  next, Study 1 on a tie ((g); 06 names no mechanism). Study 3b waits for Study 1 to complete.
* **Ledger** (b): outcome-free. Each attempt row holds the slot's identity, status, timing, budget, per-job seconds,
  the binding cap and the run record's path and sha256; never DVC, gates, repair, stop reason or selection. Outcomes
  live only in the run records under ``runs/<run_id>/``.
* **Failures** (e): an ``InfraFailure`` with a reason from the frozen list moves the attempt's evidence to
  ``aborted/<run_id>/`` and leaves the slot open; the third failure of a slot raises ATTENTION. ``Attention`` from a
  runner (the suite's exit 3, the monthly guard, a served-model change) or a pre-check (the build tag, the runtime v2
  lock, less than 50 GB free, less than a run's US$ cap left this month) stops the campaign: an ``attention`` row, the
  ``ATTENTION`` file, exit 3.
* **Burn-in** (06 §8.4): its own ledger, dev tasks only, outcomes visible to the people setting s, g, r, p01; the
  timing report sets the job timeout and the wall and projects the campaign's disk need against free space.
"""

from __future__ import annotations

import json
import math
import os
import random
import shutil
import sys
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Final, Protocol, cast
from uuid import UUID, uuid4

from scenelab.contracts.common import canonical_json_bytes, sha256_hex
from scenelab.contracts.v2.campaign import (
    ATTEMPT_ENV,
    DISK_FLOOR_BYTES,
    EXIT_ATTENTION,
    INFRA_REASONS,
    MAX_INFRA_RERUNS,
    STUDY2_CELLS,
    STUDY2_WALL_FACTOR,
    STUDY2_WALL_FLOOR_S,
    STUDY3B_CELLS,
    CampaignConfig,
    CampaignOrder,
    CampaignTask,
    OrderBlock,
    Slot,
    TaskSet,
    infra_policy_sha256,
)
from scenelab.contracts.v2.deviation import Deviation

LEDGER_SCHEMA: Final = "1.0"
TRACK_G_CELLS: Final = ("MA", "MA-static", "S*-struct", "S*")
TRACK_R_CELLS: Final = ("A", "B3", "S*", "S*-struct", "MA", "MA-static", "MA-verdict")
BURN_IN_R_CELLS: Final = ("A", "B3", "MA-verdict")  # 06 §8.4
# 06 §2.3: Track G super-blocks (4 prompts each, one per family x robot stratum) and Track G cells per design size.
DESIGN_SIZES: Final[dict[str, tuple[int | None, tuple[str, ...]]]] = {
    "S-plus": (10, TRACK_G_CELLS),
    "S-full": (8, TRACK_G_CELLS),
    "S-mid": (8, TRACK_G_CELLS),
    "S-lean": (8, ("MA", "MA-static", "S*-struct")),
    "S-min": (6, ("MA", "MA-static", "S*-struct")),
    "S-min/FB5": (6, ("MA", "MA-static", "S*-struct")),
    "burn-in": (None, TRACK_G_CELLS),  # every dev block of the burn-in order
}
# Study 3b's prompts (06 §11: 24 Track G prompts, 12 at S-mid and below; ``study3b_blocks``): the first super-blocks of
# the Track G order, each holding one prompt per family x robot stratum (a design judgment, for the operator's approval).
STUDY3B_SUPER_BLOCKS: Final[dict[str, int]] = {
    "S-plus": 6,
    "S-full": 6,
    "S-mid": 3,
    "S-lean": 3,
    "S-min": 3,
    "S-min/FB5": 3,
}
# 06 §2.2: jobs per run including its 3 DVC replays; Track G runs add 3 DVC-heldout replays; derived arms 3 jobs.
JOBS_PER_RUN: Final[dict[str, int]] = {
    "A": 6,
    "B3": 11,
    "S*": 11,
    "S*-struct": 11,
    "MA": 11,
    "MA-static": 11,
    "MA-verdict": 11,
}
STUDY2_JOBS_PER_RUN: Final = 11
STUDY3B_JOBS_PER_SLOT: Final = (
    2  # 06 §11: two roots per prompt and arm, one execution each, no replay
)
HELDOUT_REPLAYS: Final = 3
DERIVED_JOBS: Final = 3
PREVALENCE_JOBS: Final = 4
# The ledger rows' fields anyone may read during the campaign (06 §7 blinding): the integrity report and status
# read only these; there is no outcome among them.
ROW_FIELDS: Final = (
    "type", "slot", "study", "kind", "track", "cell", "arm", "family", "robot", "attempt", "run_id", "status",
    "reason",
    "detail", "started_at", "ended_at", "wall_s", "worker_seconds", "executions", "model_calls", "usd",
    "job_seconds", "binding_cap", "evidence_bytes", "record", "in_loop_wall_s", "replay_shared_s", "study_version",
)  # fmt: skip


class Attention(Exception):
    """Stop and decide: nothing runs until the operator acts (ATTENTION)."""


class InfraFailure(Exception):
    """An attempt failed for an infrastructure reason from the frozen list; the slot stays open."""

    def __init__(self, reason: str, detail: str = "") -> None:
        if reason not in INFRA_REASONS:
            detail, reason = f"{reason}: {detail}", "harness_defect"
        super().__init__(f"{reason}: {detail}")
        self.reason, self.detail = reason, detail


_DEVIATION_ENVELOPE: Final = frozenset({"type", "at", "study_versions_after"})


def _version(row: Mapping[str, Any]) -> int:
    """An attempt's study version (rows written before deviations existed are version 1)."""
    return int(row.get("study_version") or 1)


class LedgerMismatch(ValueError):
    """The ledger was started under other frozen inputs."""


@dataclass
class SlotOutcome:
    """A completed attempt as the ledger records it (no outcome: the run record holds that)."""

    record: str  # path of the run record, relative to the campaign's raw directory
    worker_seconds: float  # every second the slot held the worker for its jobs, the replay calls' shared part included
    executions: int
    model_calls: int
    usd: str
    # each job as the suite counts it against the job timeout: an in-loop execution's suite call; a replay seed's
    # shared part (staging, build, EditMode) plus its own PlayMode
    job_seconds: list[float] = field(default_factory=list)
    binding_cap: str | None = None
    served_models: list[str] = field(default_factory=list)
    in_loop_wall_s: float | None = (
        None  # a run's in-loop wall (the record's budget; replays and lock waits outside)
    )
    replay_shared_s: list[float] = field(default_factory=list)  # each replay call's shared part
    evidence_paths: list[str] = field(
        default_factory=list
    )  # evidence outside the run directory, relative to raw


class SlotRunner(Protocol):
    def __call__(self, slot: Slot, run_dir: Path, run_id: UUID) -> SlotOutcome: ...


class Runners(Protocol):
    def for_slot(self, slot: Slot) -> SlotRunner | None: ...


# --- order (06 §7) -------------------------------------------------------------------------------------------
def is_paired(tasks: Iterable[CampaignTask]) -> bool:
    """Whether the Track G prompts carry balance pairs (checklist §4)."""
    return any(t.balance_pair is not None for t in tasks if t.track == "G")


def _shuffle_stratum(members: list[CampaignTask], rng: random.Random) -> None:
    """A stratum's prompts in a random order, in place; with balance pairs (05 §8.2's shadow balance; RA's proposal,
    adopted 23 Oct, checklist §4) the pairs in a random order and each pair's two prompts in a random order, so pair k
    fills super-blocks 2k and 2k + 1 and every even prefix holds each pair whole."""
    pairs = {t.balance_pair for t in members}
    if pairs == {None}:
        rng.shuffle(members)
        return
    where = f"{members[0].family} x {members[0].robot}"
    if None in pairs:
        raise ValueError(
            f"{where}: every Track G prompt of a stratum has a balance pair, or none has"
        )
    by_pair: dict[int, list[CampaignTask]] = {}
    for task in members:
        by_pair.setdefault(cast(int, task.balance_pair), []).append(task)
    uneven = sorted(p for p, two in by_pair.items() if len(two) != 2)
    if uneven:
        raise ValueError(f"{where}: balance pairs {uneven} do not hold exactly two prompts")
    order = sorted(by_pair)
    rng.shuffle(order)
    shuffled: list[CampaignTask] = []
    for pair in order:
        two = by_pair[pair]
        rng.shuffle(two)
        shuffled.extend(two)
    members[:] = shuffled


def build_order(
    tasks: Sequence[CampaignTask],
    *,
    seed: int,
    track_g_super_blocks: int | None = None,
    cells_g: Sequence[str] = TRACK_G_CELLS,
    cells_r: Sequence[str] | None = None,
    burn_in: bool = False,
) -> CampaignOrder:
    """Track G as permuted super-blocks (one prompt per family x robot stratum, strata in random order); Track R at
    evenly spaced positions along the retained Track G prefix, alternating families; each block's cells in a random
    order; the prevalence prompts after Study 1's blocks. Every draw comes from ``seed``.

    ``burn_in`` (06 §8.4) keeps every dev prompt once: the super-blocks run as deep as the largest stratum, and a
    super-block past a smaller stratum's last prompt goes without it (the dev split need not be even, and burn-in is
    never reported). Track R takes burn-in's cells (A, B x 3, MA-verdict) unless ``cells_r`` names others."""
    if burn_in:
        if track_g_super_blocks is not None:
            raise ValueError("burn-in keeps every dev prompt; it takes no super-block cut")
        if not all(t.dev for t in tasks):
            raise ValueError("a burn-in order holds development tasks only (06 §8.4)")
    if cells_r is None:
        cells_r = BURN_IN_R_CELLS if burn_in else TRACK_R_CELLS
    rng = random.Random(seed)
    strata: dict[tuple[str, str], list[CampaignTask]] = {}
    for task in sorted((t for t in tasks if t.track == "G"), key=lambda t: t.task_id):
        strata.setdefault((task.family, task.robot), []).append(task)
    for members in strata.values():
        _shuffle_stratum(members, rng)
    keys = sorted(strata)
    sizes = [len(v) for v in strata.values()]
    n_super = (max if burn_in else min)(sizes, default=0)
    if track_g_super_blocks is not None:
        if is_paired(tasks) and track_g_super_blocks % 2:
            raise ValueError("a paired order keeps an even number of Track G super-blocks")
        n_super = min(n_super, track_g_super_blocks)
    g_blocks: list[OrderBlock] = []
    for k in range(n_super):
        order = [s for s in keys if k < len(strata[s])]
        rng.shuffle(order)
        for stratum in order:
            task = strata[stratum][k]
            g_blocks.append(
                _block(f"G{k:02d}-{task.task_id}", "G", task, cells_g, seed, super_block=k)
            )
    by_family: dict[str, list[CampaignTask]] = {}
    for task in sorted((t for t in tasks if t.track == "R"), key=lambda t: t.task_id):
        by_family.setdefault(task.family, []).append(task)
    for members in by_family.values():
        rng.shuffle(members)
    families = sorted(by_family)
    rng.shuffle(families)
    r_tasks: list[CampaignTask] = []
    while any(by_family.values()):
        for family in families:
            if by_family[family]:
                r_tasks.append(by_family[family].pop(0))
    r_blocks = [_block(f"R-{t.task_id}", "R", t, cells_r, seed) for t in r_tasks]
    blocks: list[OrderBlock] = []
    if r_blocks:
        positions = [
            math.floor((j + 0.5) * len(g_blocks) / len(r_blocks)) for j in range(len(r_blocks))
        ]
        queue = list(zip(positions, r_blocks, strict=True))
        for i, g in enumerate(g_blocks):
            while queue and queue[0][0] <= i:
                blocks.append(queue.pop(0)[1])
            blocks.append(g)
        blocks.extend(b for _, b in queue)
    else:
        blocks = g_blocks
    for task in sorted((t for t in tasks if t.track == "P"), key=lambda t: t.task_id):
        blocks.append(_block(f"P-{task.task_id}", "P", task, ("MA-static",), seed))
    return CampaignOrder(seed=seed, blocks=blocks)


def _block(
    block_id: str,
    track: str,
    task: CampaignTask,
    cells: Sequence[str],
    seed: int,
    super_block: int | None = None,
) -> OrderBlock:
    order = list(cells)
    random.Random(f"{seed}:{block_id}").shuffle(order)
    return OrderBlock(
        block_id=block_id, track=track, task_id=task.task_id, super_block=super_block, cells=order
    )


# --- schedule --------------------------------------------------------------------------------------------------
def build_schedule(config: CampaignConfig, order: CampaignOrder, task_set: TaskSet) -> list[Slot]:
    """Every slot the campaign will run, per study in order. Raises ``ValueError`` for a schedule the mode forbids."""
    tasks = {t.task_id: t for t in task_set.tasks}
    super_blocks, g_cells = DESIGN_SIZES[config.design_size]
    streams: dict[str, list[Slot]] = {}

    def add(**fields: Any) -> None:
        stream = streams.setdefault(fields["study"], [])
        stream.append(Slot(position=len(stream), **fields))

    for block in order.blocks:
        if block.study != "S1" and config.prereg2_sha256 is None:
            raise ValueError(
                f"{block.block_id}: Study 2 and 3 run only once Prereg-2 is public (prereg2_sha256)"
            )
        if block.study == "S3a":
            raise ValueError(
                f"{block.block_id}: Study 3a has no runner yet (model calls only, outside the campaign; 06 §11)"
            )
        task = tasks.get(block.task_id)
        if task is None:
            raise ValueError(f"{block.block_id}: task {block.task_id} is not in the task set")
        _check_mode(config, task)
        if block.study == "S2":
            _check_study2(config, block, task)
        elif block.study == "S3b":
            _check_study3b(block, task)
        if (
            block.track == "G"
            and super_blocks is not None
            and (block.super_block or 0) >= super_blocks
        ):
            continue
        base = {
            "study": block.study,
            "block_id": block.block_id,
            "track": block.track,
            "task_id": task.task_id,
            "family": task.family,
            "robot": task.robot,
            "super_block": block.super_block,
        }
        if block.track == "P":
            add(
                key=f"{block.study}/{block.block_id}/prevalence",
                kind="prevalence",
                cell="MA-static",
                **base,
            )
            continue
        cells = [
            c for c in block.cells if block.track != "G" or block.study != "S1" or c in g_cells
        ]
        if block.track == "R" and block.study == "S1":
            add(key=f"{block.study}/{block.block_id}/precompute", kind="precompute", **base)
        for cell in cells:
            add(key=f"{block.study}/{block.block_id}/{cell}", kind="run", cell=cell, **base)
        if block.study != "S1":
            continue
        parents = {c: f"{block.study}/{block.block_id}/{c}" for c in cells}
        arms: list[tuple[str, str]] = []
        if block.track == "G" and "MA" in cells:
            arms.append(("MA-1shot", "MA"))
            if "MA-static" in cells:
                arms.append(("C1-exec-matched", "MA"))
        if block.track == "R" and "B3" in cells:
            arms.append(("B-k1", "B3"))
        for arm, cell in arms:
            add(
                key=f"{block.study}/{block.block_id}/{arm}",
                kind="derived",
                cell=cell,
                arm=arm,
                parent=parents[cell],
                **base,
            )
    return [slot for study in ("S1", "S2", "S3b") for slot in streams.get(study, [])]


def _check_study2(config: CampaignConfig, block: OrderBlock, task: CampaignTask) -> None:
    """A Study 2 block (06 §2.1): one instance (its prompt, root seed and N, on Track G) run by organisations, from
    ``study2_from`` (without it the slots would never join). Hi-obj runs at N = 5 only, and the campaign's Study 2 runs
    under the wall its burn-in set (06 §8.4)."""
    if (
        block.track != "G"
        or task.prompt is None
        or task.root_seed is None
        or task.n_objects is None
    ):
        raise ValueError(
            f"{block.block_id}: a Study 2 instance is a Track G task with its prompt, root seed and N"
        )
    if config.study2_from is None:
        raise ValueError(
            f"{block.block_id}: Study 2 joins on study2_from (06: Mon 11 Jan); none is set"
        )
    unknown = sorted(set(block.cells) - set(STUDY2_CELLS))
    if unknown or not block.cells:
        raise ValueError(
            f"{block.block_id}: Study 2 cells are organisations {STUDY2_CELLS}, not {unknown}"
        )
    if config.mode == "campaign":
        if "Q2-Hi-obj" in block.cells and task.n_objects != 5:
            raise ValueError(f"{block.block_id}: Hi-obj runs at N = 5 only (06 §2.1)")
        if config.caps.study2_wall_s is None:
            raise ValueError(
                f"{block.block_id}: Study 2 runs under the wall its burn-in set (caps.study2_wall_s, 06 §8.4)"
            )


def _check_study3b(block: OrderBlock, task: CampaignTask) -> None:
    """A Study 3b block (06 §11): one Track G prompt through the exemplar arms."""
    unknown = sorted(set(block.cells) - set(STUDY3B_CELLS))
    if block.track != "G" or task.prompt is None or unknown or not block.cells:
        raise ValueError(
            f"{block.block_id}: a Study 3b block is a Track G prompt through the arms {STUDY3B_CELLS}"
        )


def study2_blocks(configurations: Sequence[tuple[str, Sequence[str]]]) -> list[OrderBlock]:
    """Study 2 blocks, one per instance and its organisations, in the order given: the campaign's instances, or
    burn-in's configurations (06 §8.4, D10: 4 runs "outside the reported base-prompt instances"; a dev task each, so
    burn-in's own rules apply: development tasks only, never a held-out class).  The configurations themselves come
    from the prompt author."""
    return [
        OrderBlock(
            block_id=f"S2-{task_id}", study="S2", track="G", task_id=task_id, cells=list(cells)
        )
        for task_id, cells in configurations
    ]


# 06 §2.1: SC, Fn, Hi, Hy, Hy-inv on every base-prompt instance, Hi-obj at N = 5 only; at N = 30 two extra root seeds
# for Hi, Hy and Hy-inv (3 base prompts x N in {5, 30}: 51 runs)
STUDY2_EXTRA_SEED_CELLS: Final = ("Q2-Hi", "Q2-Hy", "Q2-Hy-inv")


def study2_cells(n_objects: int, replicate: int) -> tuple[str, ...]:
    """The organisations an instance runs (06 §2.1): replicate 0 is the base-prompt instance, 1 and 2 the extra seeds."""
    if replicate == 0:
        return tuple(c for c in STUDY2_CELLS if c != "Q2-Hi-obj" or n_objects == 5)
    if n_objects == 5:
        raise ValueError("Study 2's extra seeds are at N = 30 only (06 §2.1)")
    return STUDY2_EXTRA_SEED_CELLS


def build_study2_order(tasks: Sequence[CampaignTask], *, seed: int) -> list[OrderBlock]:
    """Study 2's blocks (Prereg-2; the judgment in ``prereg2_checklist.md`` §3.2, pending the operator), by ``seed``:

    * an instance is a Track G task with its root seed and N; its **replicate** is its rank among the instances of the
      same base prompt and N, by task id (0 the base-prompt instance, then the extra seeds);
    * **rounds** run in replicate order, so a truncated Study 2 is a prefix of complete rounds (round 0 holds every
      base prompt at both N, and its three N = 30 instances give the Hi-Hy pairs of the smaller sizes);
    * within a round the instances run in a random order that **alternates N** where it can (the first N drawn), so
      drift spreads over N as Study 1's super-blocks spread it over strata;
    * an instance's organisations run consecutively, as one block, in a random order (the same per-block draw as
      Study 1's cells), so the organisations compared on an instance run close in time."""
    instances = sorted(
        (t for t in tasks if t.root_seed is not None and t.n_objects is not None),
        key=lambda t: t.task_id,
    )
    if not instances:
        raise ValueError("no Study 2 instance (a Track G task with its root seed and N)")
    groups: dict[tuple[str, int], list[CampaignTask]] = {}
    for task in instances:
        if task.track != "G" or task.prompt is None:
            raise ValueError(
                f"{task.task_id}: a Study 2 instance is a Track G task with its prompt"
            )
        groups.setdefault((task.prompt, cast(int, task.n_objects)), []).append(task)
    rng = random.Random(seed)
    rounds: dict[int, list[tuple[CampaignTask, int]]] = {}
    for members in groups.values():
        for replicate, task in enumerate(members):
            rounds.setdefault(replicate, []).append((task, replicate))
    blocks: list[OrderBlock] = []
    for replicate in sorted(rounds):
        by_n: dict[int, list[tuple[CampaignTask, int]]] = {}
        for item in rounds[replicate]:
            by_n.setdefault(cast(int, item[0].n_objects), []).append(item)
        for queue in by_n.values():
            rng.shuffle(queue)
        ns = sorted(by_n)
        rng.shuffle(ns)
        while any(by_n.values()):
            for n in ns:
                if by_n[n]:
                    task, rep = by_n[n].pop(0)
                    cells = list(study2_cells(n, rep))
                    block_id = f"S2-r{rep}-{task.task_id}"
                    random.Random(f"{seed}:{block_id}").shuffle(cells)
                    blocks.append(
                        OrderBlock(
                            block_id=block_id,
                            study="S2",
                            track="G",
                            task_id=task.task_id,
                            cells=cells,
                        )
                    )
    return blocks


def study3b_blocks(order: CampaignOrder, design_size: str) -> list[OrderBlock]:
    """Study 3b's blocks (06 §11): the Track G prompts of the order's first super-blocks, six at S-plus and S-full and
    three at S-mid and below, so 24 or 12 prompts with every family x robot stratum equally often; each through the
    three exemplar arms in a random order drawn with the order's seed, in the Track G order (design judgment, pending
    the operator's approval).  Three super-blocks split a balance pair, so the shadow requirement is not balanced at
    S-mid and below; Study 3b reads first-pass validity, not shadows.  A design size with no Study 3b is refused."""
    if design_size not in STUDY3B_SUPER_BLOCKS:
        raise ValueError(
            f"{design_size}: Study 3b runs at a campaign design size {sorted(STUDY3B_SUPER_BLOCKS)}"
        )
    keep = STUDY3B_SUPER_BLOCKS[design_size]
    g = [
        b
        for b in order.blocks
        if b.study == "S1" and b.track == "G" and b.super_block is not None and b.super_block < keep
    ]
    if len({b.super_block for b in g}) < keep:
        raise ValueError(
            f"the order has fewer than {keep} Track G super-blocks for Study 3b at {design_size}"
        )
    out = []
    for b in g:
        block_id = f"S3b-{b.task_id}"
        cells = list(STUDY3B_CELLS)
        random.Random(f"{order.seed}:{block_id}").shuffle(cells)
        out.append(
            OrderBlock(
                block_id=block_id,
                study="S3b",
                track="G",
                task_id=b.task_id,
                super_block=b.super_block,
                cells=cells,
            )
        )
    return out


def _check_mode(config: CampaignConfig, task: CampaignTask) -> None:
    if config.mode == "burn-in":
        if not task.dev or task.heldout_class or "validation-" in task.task_id:
            raise ValueError(
                f"{task.task_id}: burn-in runs development tasks only, never a held-out class (06 §8.4)"
            )
    elif task.dev:
        raise ValueError(f"{task.task_id}: a development task is burn-in's, never the campaign's")
    elif task.prompt is None:
        # a campaign task's prompt is frozen with its task set (06, S3-B39); only burn-in falls back to the dev runs'
        raise ValueError(f"{task.task_id}: a campaign task needs its frozen prompt")


def projected_jobs(slots: Iterable[Slot]) -> int:
    """Unity jobs the slots will run (06 §2.2's counts): a run's in-loop and replay jobs, Track G's held-out replays,
    3 per derived arm, 4 per prevalence prompt; a precompute is one; a Study 2 run 11; a Study 3b slot its two root
    builds."""
    jobs = 0
    for slot in slots:
        if slot.kind == "precompute":
            jobs += 1
        elif slot.kind == "derived":
            jobs += DERIVED_JOBS
        elif slot.kind == "prevalence":
            jobs += PREVALENCE_JOBS
        elif slot.study == "S1":
            jobs += JOBS_PER_RUN.get(slot.cell or "", 11) + (
                HELDOUT_REPLAYS if slot.track == "G" else 0
            )
        elif slot.study == "S3b":
            jobs += STUDY3B_JOBS_PER_SLOT
        else:
            jobs += STUDY2_JOBS_PER_RUN
    return jobs


def schedule_sha256(slots: Sequence[Slot]) -> str:
    return sha256_hex(canonical_json_bytes([s.model_dump(mode="json") for s in slots]))


# --- ledger ----------------------------------------------------------------------------------------------------
def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def header_items(header: Mapping[str, Any]) -> dict[str, Any]:
    """A ledger header as flat keys: each top-level value and each ``frozen.<key>`` (the keys a deviation names)."""
    items = {k: v for k, v in header.items() if k not in ("type", "frozen")}
    items |= {f"frozen.{k}": v for k, v in (header.get("frozen") or {}).items()}
    return items


def header_differences(a: Mapping[str, Any], b: Mapping[str, Any]) -> list[str]:
    left, right = header_items(a), header_items(b)
    return sorted(k for k in set(left) | set(right) if left.get(k) != right.get(k))


class CampaignLedger:
    """Append-only, fsynced JSON lines: a header of frozen inputs, then attempt, attention, size-change and deviation
    records.  The header a campaign resumes under is the *effective* one: the original with every filed deviation's
    header changes applied in order (06 §8.4); each study's version counts the deviations that bumped it."""

    def __init__(self, path: Path, header: dict[str, Any], records: list[dict[str, Any]]) -> None:
        self.path, self.header, self.records = path, header, records
        self._deviations: list[Deviation] | None = None

    @classmethod
    def read(cls, path: Path) -> CampaignLedger:
        """The ledger as it stands, its header not compared (the deviation command's view)."""
        lines = [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if not lines or lines[0].get("type") != "header":
            raise LedgerMismatch(f"{path}: the first record is not a header")
        return cls(path, lines[0], lines[1:])

    @classmethod
    def open(cls, path: Path, header: dict[str, Any]) -> CampaignLedger:
        if path.is_file():
            ledger = cls.read(path)
            differs = header_differences(ledger.effective_header(), header)
            if differs:
                raise LedgerMismatch(
                    f"{path}: the ledger was started under other inputs: {differs}; a change after the freeze is "
                    "a deviation that names it (scenelab campaign-v2 deviation)"
                )
            return ledger
        path.parent.mkdir(parents=True, exist_ok=True)
        ledger = cls(path, header, [])
        ledger._write(header)
        return ledger

    def deviations(self) -> list[Deviation]:
        if self._deviations is None:
            self._deviations = [
                Deviation.model_validate(
                    {k: v for k, v in r.items() if k not in _DEVIATION_ENVELOPE}
                )
                for r in self.records
                if r.get("type") == "deviation"
            ]
        return self._deviations

    def effective_header(self) -> dict[str, Any]:
        header: dict[str, Any] = json.loads(json.dumps(self.header))
        for deviation in self.deviations():
            for key, change in deviation.header_changes.items():
                if key.startswith("frozen."):
                    header.setdefault("frozen", {})[key.removeprefix("frozen.")] = change.after
                else:
                    header[key] = change.after
        return header

    def study_version(self, study: str) -> int:
        return 1 + sum(1 for d in self.deviations() if d.bumps and d.applies_to(study))

    def _floor(self, key: str) -> int:
        """The study version from which a slot's attempts count: 1, or the version created by the last deviation that
        reopened the slot's block."""
        study, block = key.split("/")[0], key.split("/")[1]
        version = floor = 1
        for deviation in self.deviations():
            if deviation.bumps and deviation.applies_to(study):
                version += 1
                if deviation.reopen == "all" or (
                    isinstance(deviation.reopen, list) and block in deviation.reopen
                ):
                    floor = version
        return floor

    def _write(self, record: Mapping[str, Any]) -> None:
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())

    def append(self, record: dict[str, Any]) -> dict[str, Any]:
        record = {"at": _now(), **record}
        self._write(record)
        self.records.append(record)
        if record.get("type") == "deviation":
            self._deviations = None
        return record

    def attempts(self, key: str) -> list[dict[str, Any]]:
        return [r for r in self.records if r.get("type") == "attempt" and r.get("slot") == key]

    def completed(self, key: str) -> bool:
        """A completed attempt at or after the slot's floor: a reopened block runs again under its new version."""
        floor = self._floor(key)
        return any(r["status"] == "completed" and _version(r) >= floor for r in self.attempts(key))

    def failures(self, key: str) -> int:
        """Infrastructure failures under the study's current version: a deviation (a harness fix) starts its re-run
        count afresh."""
        current = self.study_version(key.split("/")[0])
        return sum(
            1
            for r in self.attempts(key)
            if r["status"] == "infra_failed" and _version(r) == current
        )

    def worker_seconds(self, study: str) -> float:
        return sum(
            float(r.get("worker_seconds") or 0.0)
            for r in self.records
            if r.get("type") == "attempt" and r.get("study") == study
        )


def file_deviation(
    ledger: CampaignLedger,
    current_header: Mapping[str, Any],
    deviation: Deviation,
    *,
    mode: str,
    slots: Sequence[Slot],
    root: Path,
    dry_run: bool = False,
) -> dict[str, Any]:
    """File a deviation into the ledger (06 §8.4; the manager's rulings of 23 Oct, checklist §6).  Refused when: the
    campaign is a burn-in; the id is filed already; a header change's ``from`` is not the ledger's effective value or
    its ``to`` is not what the current inputs produce; a bumping deviation leaves a changed input unnamed; a reopened
    block is not in the schedule of a study it applies to; an evidence file is missing or another file.  Returns what
    was (or, with ``dry_run``, would be) filed and the study versions after it, and a ``split_warning`` when the bump
    would split in-progress blocks (``split_blocks``): a warning, not a refusal."""
    blocks: dict[str, set[str]] = {}
    for slot in slots:
        blocks.setdefault(slot.study, set()).add(slot.block_id)
    if mode == "burn-in":
        raise ValueError("burn-in is never reported and files no deviation (06 §8.4)")
    if any(d.deviation_id == deviation.deviation_id for d in ledger.deviations()):
        raise ValueError(f"{deviation.deviation_id} is filed already")
    effective, current = header_items(ledger.effective_header()), header_items(current_header)
    for key, change in deviation.header_changes.items():
        if change.before == change.after:
            raise ValueError(f"{key}: 'from' and 'to' are the same value")
        if effective.get(key) != change.before:
            raise ValueError(f"{key}: 'from' is not the ledger's value {effective.get(key)!r}")
        if current.get(key) != change.after:
            raise ValueError(
                f"{key}: 'to' is not what the current inputs give ({current.get(key)!r})"
            )
    if deviation.bumps:
        unnamed = sorted(
            set(header_differences(ledger.effective_header(), current_header))
            - set(deviation.header_changes)
        )
        if unnamed:
            raise ValueError(f"the inputs also changed {unnamed}: a deviation names every change")
    if isinstance(deviation.reopen, list):
        studies = [s for s in blocks if deviation.applies_to(s)]
        unknown = sorted(b for b in deviation.reopen if not any(b in blocks[s] for s in studies))
        if unknown:
            raise ValueError(f"reopen names blocks outside the schedule: {unknown}")
    for item in deviation.evidence:
        path = Path(item.path) if Path(item.path).is_absolute() else root / item.path
        if not path.is_file() or sha256_hex(path.read_bytes()) != item.file_sha256:
            raise ValueError(f"evidence {item.path} is missing or not the file named")
    after = {
        s: ledger.study_version(s) + (1 if deviation.bumps and deviation.applies_to(s) else 0)
        for s in ("S1", "S2", "S3b")
    }
    record = {
        "type": "deviation",
        **deviation.model_dump(mode="json", by_alias=True),
        "study_versions_after": after,
    }
    split = split_blocks(ledger, slots, deviation)
    if not dry_run:
        ledger.append(record)
    result: dict[str, Any] = {"filed": not dry_run, "deviation": record, "study_versions": after}
    if split:
        result["split_warning"] = {
            "blocks": split,
            "reading": (
                "these blocks have cells completed under the current study version and cells still to run; after "
                "this bump they are complete in no version and left out of every version's analysis "
                "(study_versions.split_blocks). To run a whole block under the new version, reopen it (reopen: "
                "[...], with v1_disposition keep or exclude)"
            ),
        }
    return result


def split_blocks(
    ledger: CampaignLedger, slots: Sequence[Slot], deviation: Deviation
) -> dict[str, list[str]]:
    """The in-progress blocks a bump would split (lane A's rule, item 16): per study it applies to, each block with a
    slot completed and a slot still to run that the deviation does not reopen.  Their cells would run under two study
    versions, so the block is complete in none.  An event bumps nothing and splits nothing."""
    if not deviation.bumps or deviation.reopen == "all":
        return {}
    reopened = set(deviation.reopen) if isinstance(deviation.reopen, list) else set()
    done: dict[tuple[str, str], list[bool]] = {}
    for slot in slots:
        if deviation.applies_to(slot.study) and slot.block_id not in reopened:
            done.setdefault((slot.study, slot.block_id), []).append(ledger.completed(slot.key))
    split: dict[str, list[str]] = {}
    for (study, block), flags in sorted(done.items()):
        if any(flags) and not all(flags):
            split.setdefault(study, []).append(block)
    return split


def ledger_header(
    config: CampaignConfig, frozen: Mapping[str, str], slots: Sequence[Slot]
) -> dict[str, Any]:
    return {
        "type": "header",
        "schema_version": LEDGER_SCHEMA,
        "campaign_id": config.campaign_id,
        "mode": config.mode,
        "design_size": config.design_size,
        "config_sha256": sha256_hex(canonical_json_bytes(config.model_dump(mode="json"))),
        "schedule_sha256": schedule_sha256(slots),
        "infra_policy_sha256": infra_policy_sha256(),
        "frozen": dict(
            sorted(frozen.items())
        ),  # the inputs' sha256 (order, task set, locks, build, Prereg)
    }


# --- next slot -------------------------------------------------------------------------------------------------
def next_slot(
    slots: Sequence[Slot], ledger: CampaignLedger, config: CampaignConfig, today: date
) -> Slot | None:
    open_by_study: dict[str, Slot] = {}
    remaining_s1 = False
    for slot in slots:
        if ledger.completed(slot.key):
            continue
        remaining_s1 = remaining_s1 or slot.study == "S1"
        open_by_study.setdefault(slot.study, slot)
    s2_joined = config.study2_from is not None and today >= date.fromisoformat(config.study2_from)
    candidates = [
        open_by_study[s] for s in ("S1", "S2") if s in open_by_study and (s == "S1" or s2_joined)
    ]
    if not remaining_s1 and "S3b" in open_by_study:
        candidates.append(open_by_study["S3b"])
    if not candidates:
        return None
    # 1:1 by worker-hours: the study that has had less of the worker goes next; Study 1 on a tie
    return min(
        candidates,
        key=lambda s: (ledger.worker_seconds(s.study), ("S1", "S2", "S3b").index(s.study)),
    )


# --- pre-checks ------------------------------------------------------------------------------------------------
PreCheck = Callable[[], str | None]


def disk_check(root: Path, floor_bytes: int = DISK_FLOOR_BYTES) -> PreCheck:
    def check() -> str | None:
        free = shutil.disk_usage(root if root.exists() else root.parent).free
        return (
            None
            if free >= floor_bytes
            else f"{free / 1024**3:.1f} GB free on the evidence disk, below {floor_bytes / 1024**3:.0f} GB"
        )

    return check


def budget_check(remaining_usd: Callable[[], float], need_usd: float = 10.0) -> PreCheck:
    def check() -> str | None:
        left = remaining_usd()
        return (
            None
            if left >= need_usd
            else f"US${left:.2f} left this month, under a run's US${need_usd:.0f} cap"
        )

    return check


# --- the harness -----------------------------------------------------------------------------------------------
def _rel(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _bytes(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) if path.exists() else 0


def run_campaign(
    config: CampaignConfig,
    slots: Sequence[Slot],
    ledger: CampaignLedger,
    runners: Runners,
    raw: Path,
    *,
    max_runs: int,
    checks: Sequence[PreCheck] = (),
    today: date | None = None,
    clock: Callable[[], float] | None = None,
    workspaces: Path | None = None,
) -> tuple[dict[str, Any], int]:
    """Run up to ``max_runs`` slot attempts; return the outcome-free summary and the exit code (0 complete, 1 more to
    run, 3 ATTENTION).  ``workspaces`` is where the attempts' Unity jobs prepare their workspaces (``var/ws``): an
    attempt that fails or dies has the ones it left reclaimed (``reclaim_workspaces``)."""
    import time

    tick = clock or time.monotonic
    summary: dict[str, Any] = {
        "campaign_id": config.campaign_id,
        "mode": config.mode,
        "runs": 0,
        "infra_failed": 0,
    }

    def attention(reason: str, slot: Slot | None = None) -> tuple[dict[str, Any], int]:
        ledger.append({"type": "attention", "slot": slot.key if slot else None, "reason": reason})
        (raw / "ATTENTION").write_text(f"{_now()} {reason}\n", encoding="utf-8")
        return {**summary, **_counts(slots, ledger), "attention": reason}, EXIT_ATTENTION

    for orphan in _recover_interrupted(slots, ledger, raw, workspaces):
        summary["infra_failed"] += 1
        if ledger.failures(orphan.key) > MAX_INFRA_RERUNS:
            return attention(
                f"{orphan.key} failed {ledger.failures(orphan.key)} times (last: worker_fault)",
                orphan,
            )
    if (raw / "ATTENTION").exists():
        return {
            **summary,
            **_counts(slots, ledger),
            "attention": "an earlier ATTENTION stands: the operator removes raw/ATTENTION",
        }, EXIT_ATTENTION
    for _ in range(max_runs):
        slot = next_slot(slots, ledger, config, today or date.today())
        if slot is None:
            break
        for check in checks:
            reason = check()
            if reason is not None:
                return attention(reason, slot)
        runner = runners.for_slot(slot)
        if runner is None:
            return attention(
                f"no runner for {slot.kind} {slot.cell or slot.arm or ''} (TODO: its lane)", slot
            )
        attempt = len(ledger.attempts(slot.key)) + 1
        run_id = uuid4()
        run_dir = raw / "runs" / str(run_id)
        run_dir.mkdir(parents=True)
        # names the attempt, so an attempt the daemon's stop or a reboot interrupted is recovered at the next start
        version = ledger.study_version(slot.study)
        # beside the record, so the analysis reads the attempt's study version with it (06 §8.4)
        (run_dir / "slot.json").write_text(
            json.dumps({"slot": slot.key, "attempt": attempt, "study_version": version}),
            encoding="utf-8",
        )
        started, started_at = tick(), _now()
        base = {
            "type": "attempt",
            "slot": slot.key,
            "study": slot.study,
            "kind": slot.kind,
            "track": slot.track,
            "cell": slot.cell,
            "arm": slot.arm,
            "family": slot.family,
            "robot": slot.robot,
            "attempt": attempt,
            "run_id": str(run_id),
            "started_at": started_at,
            "study_version": version,
        }
        os.environ[ATTEMPT_ENV] = str(
            run_id
        )  # the attempt's Unity workspaces record it (recovery reclaims them)
        try:
            outcome = runner(slot, run_dir, run_id)
            if not (raw / outcome.record).is_file():
                raise InfraFailure(
                    "harness_defect", f"the runner reported no run record at {outcome.record}"
                )
        except Attention as exc:
            ledger.append(
                {
                    **base,
                    "status": "attention",
                    "reason": str(exc),
                    "ended_at": _now(),
                    "wall_s": round(tick() - started, 1),
                }
            )
            return attention(str(exc), slot)
        except InfraFailure as exc:
            aborted = raw / "aborted" / str(run_id)
            aborted.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(run_dir), str(aborted))
            reclaimed, kept = reclaim_workspaces(workspaces, str(run_id), aborted)
            ledger.append(
                {
                    **base,
                    "status": "infra_failed",
                    "reason": exc.reason,
                    **_workspace_fields(reclaimed, kept),
                    "detail": exc.detail[:2000],
                    "ended_at": _now(),
                    "wall_s": round(tick() - started, 1),
                    "evidence_bytes": _bytes(aborted),
                    "record": None,
                }
            )
            summary["infra_failed"] += 1
            if ledger.failures(slot.key) > MAX_INFRA_RERUNS:
                return attention(
                    f"{slot.key} failed {ledger.failures(slot.key)} times (last: {exc.reason})",
                    slot,
                )
            continue
        finally:
            os.environ.pop(ATTEMPT_ENV, None)
        unexpected = (
            sorted(set(outcome.served_models) - set(config.expected_models))
            if config.expected_models
            else []
        )
        record_path = raw / outcome.record
        ledger.append(
            {
                **base,
                "status": "completed",
                "ended_at": _now(),
                "wall_s": round(tick() - started, 1),
                "worker_seconds": outcome.worker_seconds,
                "executions": outcome.executions,
                "model_calls": outcome.model_calls,
                "usd": outcome.usd,
                "job_seconds": outcome.job_seconds,
                "binding_cap": outcome.binding_cap,
                "in_loop_wall_s": outcome.in_loop_wall_s,
                "replay_shared_s": outcome.replay_shared_s,
                "evidence_bytes": _bytes(run_dir)
                + sum(_bytes(raw / p) for p in outcome.evidence_paths),
                "record": {"path": outcome.record, "sha256": sha256_hex(record_path.read_bytes())},
            }
        )
        summary["runs"] += 1
        if unexpected:  # DEC-41: a change of the served model is a stop-and-decide event (j)
            return attention(
                f"the provider served {unexpected}, not {config.expected_models}", slot
            )
    counts = _counts(slots, ledger)
    return {**summary, **counts}, 0 if counts["remaining"] == 0 else 1


OWNER_LOCK: Final = ".owner.lock"


class CampaignBusy(RuntimeError):
    """Another ``campaign-v2`` process owns the campaign's raw directory."""


@contextmanager
def campaign_owner(raw: Path) -> Iterator[None]:
    """The exclusive hold of one ``campaign-v2`` process on a campaign's raw directory, for as long as it runs: X4 under
    the v2 harness (S3-B07), only the owner writes the ledger and the run directories.  Without it a second ``run``
    on the same directory while a chunk is mid-slot would take the live attempt's run directory for an interrupted
    one and move it to ``aborted/`` (``_recover_interrupted`` runs before any worker lock is taken).  It is a
    ``flock``, so the kernel releases it however its owner dies (SIGKILL, the OOM killer, a reboot), and the next run
    recovers what the dead one left.  A second process is refused with ``CampaignBusy`` before it touches anything."""
    raw.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        raise OSError("the campaign owner lock needs flock (the worker is a Linux host)")
    else:
        import fcntl

        path = raw / OWNER_LOCK
        handle = path.open("a+", encoding="utf-8")
        try:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                holder = path.read_text(encoding="utf-8").strip() or "an unknown process"
                raise CampaignBusy(f"{raw} is owned by another campaign-v2 run: {holder}") from None
            handle.seek(0)
            handle.truncate()
            handle.write(f"pid={os.getpid()} since {_now()}\n")
            handle.flush()
            yield
        finally:
            handle.close()  # closing the descriptor releases the flock


def _pid_alive(pid: object) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:  # exists, another user's: alive for our purpose
        return True
    return True


def reclaim_workspaces(
    workspaces: Path | None, run_id: str, aborted: Path
) -> tuple[list[str], list[str]]:
    """The Unity workspaces a failed or dead attempt left in ``workspaces`` (``var/ws``; their marker names its run id,
    ``ATTEMPT_ENV``): each one's logs (``out/`` and ``Logs/``, ``*.log``) and marker are copied into the attempt's
    evidence under ``aborted/<run>/workspaces/<id>/``, then the workspace is removed.  One whose writer (the marker's
    pid) still runs is kept and named.  Found by the S3-B07 probe of 25 Oct: a killed chunk left its suite's workspace
    behind.  Returns (reclaimed, kept)."""
    reclaimed: list[str] = []
    kept: list[str] = []
    if workspaces is None or not workspaces.is_dir():
        return reclaimed, kept
    for workspace in sorted(workspaces.iterdir()):
        marker = workspace / ".scenelab-workspace.json"
        if workspace.is_symlink() or not workspace.is_dir():
            continue
        try:
            meta = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (
            not isinstance(meta, dict)
            or meta.get("attempt") != run_id
            or meta.get("owner") != "scenelab"
            or meta.get("workspace_id") != workspace.name
        ):
            continue
        if _pid_alive(meta.get("pid")):
            kept.append(workspace.name)
            continue
        dest = aborted / "workspaces" / workspace.name
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(marker, dest / marker.name)
        for part in ("out", "Logs"):
            for log in (
                sorted((workspace / part).rglob("*.log")) if (workspace / part).is_dir() else []
            ):
                if log.is_file() and not log.is_symlink():
                    target = dest / log.relative_to(workspace)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(log, target)
        shutil.rmtree(workspace)
        reclaimed.append(workspace.name)
    return reclaimed, kept


def _workspace_fields(reclaimed: list[str], kept: list[str]) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    if reclaimed:
        fields["workspaces_reclaimed"] = reclaimed
    if kept:
        fields["workspaces_kept"] = kept  # their writer still ran: a person removes them
    return fields


def _recover_interrupted(
    slots: Sequence[Slot], ledger: CampaignLedger, raw: Path, workspaces: Path | None = None
) -> list[Slot]:
    """Attempts with a run directory but no ledger row (the chunk was killed: a stop, a reboot, the OOM killer) become
    ``worker_fault`` failures, their evidence moved to ``aborted/`` and their Unity workspaces reclaimed into it."""
    by_key = {s.key: s for s in slots}
    known = {r.get("run_id") for r in ledger.records}
    recovered: list[Slot] = []
    for run_dir in sorted((raw / "runs").iterdir()) if (raw / "runs").is_dir() else []:
        if run_dir.name in known or not (run_dir / "slot.json").is_file():
            continue
        marker = json.loads((run_dir / "slot.json").read_text(encoding="utf-8"))
        slot = by_key.get(marker.get("slot"))
        aborted = raw / "aborted" / run_dir.name
        aborted.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(run_dir), str(aborted))
        reclaimed, kept = reclaim_workspaces(workspaces, run_dir.name, aborted)
        if slot is None:
            continue
        ledger.append(
            {
                "type": "attempt",
                "slot": slot.key,
                "study": slot.study,
                "kind": slot.kind,
                "track": slot.track,
                "cell": slot.cell,
                "arm": slot.arm,
                "family": slot.family,
                "robot": slot.robot,
                "attempt": marker.get("attempt"),
                "run_id": run_dir.name,
                "status": "infra_failed",
                "reason": "worker_fault",
                "detail": "the attempt was interrupted before it was recorded",
                **_workspace_fields(reclaimed, kept),
                "evidence_bytes": _bytes(aborted),
                "record": None,
            }
        )
        recovered.append(slot)
    return recovered


def _counts(slots: Sequence[Slot], ledger: CampaignLedger) -> dict[str, int]:
    done = sum(1 for s in slots if ledger.completed(s.key))
    return {"scheduled": len(slots), "completed": done, "remaining": len(slots) - done}


# --- outcome-free reports ----------------------------------------------------------------------------------------
def _quantile(values: Sequence[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    pos = q * (len(ordered) - 1)
    lo, hi = math.floor(pos), math.ceil(pos)
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo), 1)


def analysable_super_blocks(
    slots: Sequence[Slot], ledger: CampaignLedger, *, paired: bool = False
) -> tuple[int, int]:
    """06 §7: a truncated campaign is analysed on the longest prefix of complete Track G super-blocks (every Study 1
    Track G run of each completed), with their Track R share.  Returns the complete prefix and the analysable one,
    which a paired order rounds down to an even count so that each pair, hence the shadow balance, is whole
    (checklist §4)."""
    runs: dict[int, list[Slot]] = {}
    for slot in slots:
        if (
            slot.study == "S1"
            and slot.track == "G"
            and slot.kind == "run"
            and slot.super_block is not None
        ):
            runs.setdefault(slot.super_block, []).append(slot)
    complete = 0
    while complete in runs and all(ledger.completed(s.key) for s in runs[complete]):
        complete += 1
    return complete, complete - complete % 2 if paired else complete


def status(
    slots: Sequence[Slot], ledger: CampaignLedger, *, paired: bool = False
) -> dict[str, Any]:
    """Pooled completeness, failure and cap-bound rates and per-cell job times (06 §6.3, §7): never an outcome."""
    rows = [{k: r.get(k) for k in ROW_FIELDS} for r in ledger.records if r.get("type") == "attempt"]
    completed = [r for r in rows if r["status"] == "completed"]
    by_cell: dict[str, list[float]] = {}
    for r in (
        completed
    ):  # a run by its cell, a derived arm by its arm, a precompute or prevalence by its kind
        key = r["arm"] or (r["cell"] if r["kind"] == "run" else r["kind"])
        by_cell.setdefault(str(key), []).extend(r["job_seconds"] or [])
    complete, analysable = analysable_super_blocks(slots, ledger, paired=paired)
    return {
        **_counts(slots, ledger),
        "complete_super_blocks": complete,
        "analysable_super_blocks": analysable,
        "study_versions": {
            st: ledger.study_version(st) for st in sorted({sl.study for sl in slots})
        },
        "deviations": [d.deviation_id for d in ledger.deviations()],
        "attempts": len(rows),
        "infra_failed": sum(1 for r in rows if r["status"] == "infra_failed"),
        "attention": sum(1 for r in ledger.records if r.get("type") == "attention"),
        "cap_bound_rate": round(sum(1 for r in completed if r["binding_cap"]) / len(completed), 3)
        if completed
        else None,
        "job_seconds_by_cell": {
            c: {"p50": _quantile(v, 0.5), "p99": _quantile(v, 0.99), "jobs": len(v)}
            for c, v in sorted(by_cell.items())
        },
    }


def study2_wall(walls_by_cell: Mapping[str, Sequence[float]]) -> dict[str, Any]:
    """Study 2's wall from its burn-in (06 §8.4, frozen in Prereg-2): max(100 min, the slowest organisation's burn-in
    p90 run wall x 1.15).  The walls are the runs' in-loop walls (the records' budgets), per organisation (cell); with
    no Study 2 run there is no wall to set (None)."""
    p90 = {c: _quantile(v, 0.9) for c, v in sorted(walls_by_cell.items()) if v}
    slowest = max((v for v in p90.values() if v is not None), default=None)
    return {
        "run_wall_s_p90_by_org": p90,
        "runs_by_org": {c: len(v) for c, v in sorted(walls_by_cell.items())},
        "rule": "max(100 min, the slowest organisation's burn-in p90 x 1.15) (06 §8.4)",
        "study2_wall_s": None
        if slowest is None
        else round(max(STUDY2_WALL_FLOOR_S, slowest * STUDY2_WALL_FACTOR), 1),
    }


def timing_report(
    burn_in: CampaignLedger, campaign_slots: Sequence[Slot], free_bytes: int
) -> dict[str, Any]:
    """Burn-in's timing for the caps (06 §3: job timeout = p99 x 1.15; in-loop wall from the slowest cell's p99 x 1.15;
    Study 2's own wall from its organisations' p90, ``study2_wall``) and the disk projection: bytes per job x the
    campaign's jobs, against the evidence disk's free space.

    The job seconds are the jobs as the suite counts them against the job timeout (a replay seed's include the shared
    part before its PlayMode); the walls are the runs' in-loop walls (the records' budgets: the replays, and a lock wait
    when run by hand, are outside, as the cap is), never the ledger's slot wall."""
    completed = [
        r for r in burn_in.records if r.get("type") == "attempt" and r.get("status") == "completed"
    ]
    jobs = [s for r in completed for s in (r.get("job_seconds") or [])]
    walls: dict[str, list[float]] = {}
    study2_walls: dict[str, list[float]] = {}
    for r in completed:
        if r.get("kind") == "run" and r.get("in_loop_wall_s") is not None:
            into = study2_walls if r.get("study") == "S2" else walls
            into.setdefault(str(r["cell"]), []).append(float(r["in_loop_wall_s"]))
    p99 = _quantile(jobs, 0.99)
    slowest = max((_quantile(v, 0.99) or 0.0 for v in walls.values()), default=None)
    total_bytes = sum(int(r.get("evidence_bytes") or 0) for r in completed)
    total_jobs = sum(len(r.get("job_seconds") or []) for r in completed)
    per_job = total_bytes / total_jobs if total_jobs else None
    need = int(per_job * projected_jobs(campaign_slots)) if per_job else None
    return {
        "jobs": len(jobs),
        "job_seconds": {"p50": _quantile(jobs, 0.5), "p90": _quantile(jobs, 0.9), "p99": p99},
        "job_timeout_s": round(p99 * 1.15, 1) if p99 else None,
        "run_wall_s_p99_by_cell": {c: _quantile(v, 0.99) for c, v in sorted(walls.items())},
        "in_loop_wall_s": round(max(100 * 60.0, (slowest or 0.0) * 1.15), 1)
        if slowest is not None
        else None,
        "study2": study2_wall(study2_walls),
        "disk": {
            "bytes_per_job": round(per_job) if per_job else None,
            "campaign_jobs": projected_jobs(campaign_slots),
            "projected_bytes": need,
            "free_bytes": free_bytes,
            "after_floor_bytes": free_bytes - DISK_FLOOR_BYTES,
            "shortfall": need is not None and need > free_bytes - DISK_FLOOR_BYTES,
        },
    }
