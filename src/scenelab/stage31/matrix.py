"""The frozen Stage 3.1 benchmark matrices and their deterministic interleaved order.

The official matrix is the literal 9 capabilities x 3 task kinds x 3 seeds = 81
independent evaluations.  The order is generated from a seed with SHA-256 sorting rather
than Python's process-randomised ``hash()``.  It runs nine blocks of capability-major work
inside a seeded order of the nine task/seed combinations, so each block visits every
capability once.

The ISARC 2027 site matrix (capabilities 2, 5 and 8 x W1-W3 x the three seeds = 27 cells, or three
``WD`` development cells) is ranked with the same scheme and never alters the two matrices above.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Literal, get_args

CAPABILITIES: Final = tuple(range(1, 10))
STAGE31_SEEDS: Final = (11, 22, 33)
OFFICIAL_TASKS: Final = ("C", "O1", "O2")
REHEARSAL_TASKS: Final = ("C", "R1", "R2")
ORDER_SEED: Final = 31
SITE_CAPABILITIES: Final = (2, 5, 8)
SITE_TASKS: Final = ("W1", "W2", "W3")
SITE_DEV_TASKS: Final = ("WD",)
SITE_DEV_SEEDS: Final = (11,)
TaskKind = Literal[
    "C", "O1", "O2", "R1", "R2", "W1", "W2", "W3", "W4", "W5", "W6", "W7", "W8", "W9", "W10", "WD"
]
_TASK_KINDS: Final[frozenset[str]] = frozenset(get_args(TaskKind))


@dataclass(frozen=True, order=True)
class MatrixCell:
    capability: int
    task: TaskKind
    seed: int

    @property
    def key(self) -> str:
        return f"c{self.capability:02d}/{self.task}/{self.seed}"


@dataclass(frozen=True)
class Matrix:
    name: Literal["official", "rehearsal", "site"]
    tasks: tuple[TaskKind, ...]
    cells: tuple[MatrixCell, ...]
    order: tuple[MatrixCell, ...]
    order_sha256: str
    capabilities: tuple[int, ...] = CAPABILITIES
    seeds: tuple[int, ...] = STAGE31_SEEDS

    def __post_init__(self) -> None:
        expected = len(self.capabilities) * len(self.tasks) * len(self.seeds)
        if len(self.cells) != expected or len(self.order) != expected:
            raise ValueError(f"{self.name}: expected {expected} cells")
        if len(set(self.cells)) != expected or set(self.cells) != set(self.order):
            raise ValueError(f"{self.name}: cells and order must each hold every cell once")


def _rank(text: str, seed: int) -> tuple[str, str]:
    return hashlib.sha256(f"{seed}:{text}".encode()).hexdigest(), text


def build_matrix(
    name: Literal["official", "rehearsal"],
    *,
    order_seed: int = ORDER_SEED,
) -> Matrix:
    tasks: tuple[TaskKind, ...] = OFFICIAL_TASKS if name == "official" else REHEARSAL_TASKS
    cells = tuple(
        sorted(
            MatrixCell(capability=c, task=t, seed=seed)
            for c in CAPABILITIES
            for t in tasks
            for seed in STAGE31_SEEDS
        )
    )
    combos = [(task, seed) for task in tasks for seed in STAGE31_SEEDS]
    combos.sort(key=lambda item: _rank(f"{name}:{item[0]}:{item[1]}", order_seed))
    capabilities = list(CAPABILITIES)
    capabilities.sort(key=lambda capability: _rank(f"{name}:capability:{capability}", order_seed))
    order = tuple(
        MatrixCell(capability=capability, task=task, seed=seed)
        for task, seed in combos
        for capability in capabilities
    )
    digest = hashlib.sha256("\n".join(cell.key for cell in order).encode()).hexdigest()
    return Matrix(name=name, tasks=tasks, cells=cells, order=order, order_sha256=digest)


def site_matrix(
    *,
    dev: bool = False,
    order_seed: int = ORDER_SEED,
    kinds: Sequence[TaskKind] | None = None,
    capabilities: Sequence[int] | None = None,
) -> Matrix:
    """The ISARC 2027 site matrix: 27 counted cells, or the three ``WD`` development cells.

    ``kinds`` and ``capabilities`` (default: the W1-W3 / WD kinds and capabilities 2, 5, 8) select
    other cells with the same seeds and the same ordering rule, e.g. the W4-W10 wordings set.
    """
    if kinds is None:
        tasks: tuple[TaskKind, ...] = SITE_DEV_TASKS if dev else SITE_TASKS
    else:
        tasks = tuple(kinds)
        if not tasks or len(set(tasks)) != len(tasks) or not set(tasks) <= _TASK_KINDS:
            raise ValueError(f"site kinds must be distinct known task kinds, got {list(kinds)}")
    site_capabilities: tuple[int, ...]
    if capabilities is None:
        site_capabilities = SITE_CAPABILITIES
    else:
        site_capabilities = tuple(sorted(capabilities))
        if (
            not site_capabilities
            or len(set(site_capabilities)) != len(site_capabilities)
            or not set(site_capabilities) <= set(CAPABILITIES)
        ):
            raise ValueError(
                f"site capabilities must be distinct values in 1-9, got {list(capabilities)}"
            )
    seeds = SITE_DEV_SEEDS if dev else STAGE31_SEEDS
    cells = tuple(
        sorted(
            MatrixCell(capability=c, task=t, seed=seed)
            for c in site_capabilities
            for t in tasks
            for seed in seeds
        )
    )
    label = "site-dev" if dev else "site"
    combos = [(task, seed) for task in tasks for seed in seeds]
    combos.sort(key=lambda item: _rank(f"{label}:{item[0]}:{item[1]}", order_seed))
    ranked = list(site_capabilities)
    ranked.sort(key=lambda capability: _rank(f"{label}:capability:{capability}", order_seed))
    order = tuple(
        MatrixCell(capability=capability, task=task, seed=seed)
        for task, seed in combos
        for capability in ranked
    )
    digest = hashlib.sha256("\n".join(cell.key for cell in order).encode()).hexdigest()
    return Matrix(
        name="site",
        tasks=tasks,
        cells=cells,
        order=order,
        order_sha256=digest,
        capabilities=site_capabilities,
        seeds=seeds,
    )


def official_matrix(*, order_seed: int = ORDER_SEED) -> Matrix:
    return build_matrix("official", order_seed=order_seed)


def rehearsal_matrix(*, order_seed: int = ORDER_SEED) -> Matrix:
    return build_matrix("rehearsal", order_seed=order_seed)


def calibration_cells() -> tuple[MatrixCell, ...]:
    """The nine canonical calibration tasks on seed 11 (each runs under two models)."""
    return tuple(MatrixCell(capability=c, task="C", seed=11) for c in CAPABILITIES)


def matrix_counts(matrix: Matrix) -> dict[str, Counter[str]]:
    return {
        "capability": Counter(str(c.capability) for c in matrix.cells),
        "task": Counter(c.task for c in matrix.cells),
        "seed": Counter(str(c.seed) for c in matrix.cells),
    }
