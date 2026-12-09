"""Sampling units and the hash-ordered stratified sampler for the V3-D blind review (Lane H).

A unit is what one item shows: one hazard execution of a Stage 3.1 or site run, or one final
replay of a pilot (pipe) run.  Within a stratum the candidates are ordered by
sha256(f"{seed}:{unit_id}"), so the result does not depend on the input order; a candidate is
skipped when its block was already taken, when its capability reached the per-stratum cap, or
when `usable` rejects it, and every skip is logged with its reason.
"""

import hashlib
import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

SEED = 20261106

# Rarest stratum first, so the "one unit per block" rule costs the rare verdicts least.
STRATUM_ORDER = ("fail", "abstain", "pass")


@dataclass(frozen=True)
class Unit:
    unit_id: str
    family: str  # "stage31" | "site" | "pipe"
    stratum: str  # "pass" | "fail" | "abstain"
    block: str  # at most one unit per block
    capability: str
    run_id: str
    task_id: str  # Stage 3.1 / site task id, or the pipe case id
    exec_index: int | None  # hazard execution shown (Stage 3.1 / site)
    replay_seed: int | None  # final-replay seed shown (pipe)
    verdicts: dict = field(default_factory=dict, compare=False, hash=False)


Usable = Callable[[Unit], str | None]  # None = usable, else the reason it is not


def order_key(seed: int, unit_id: str) -> str:
    return hashlib.sha256(f"{seed}:{unit_id}".encode()).hexdigest()


def _execution_passed(verification: Mapping) -> bool:
    preds = verification.get("predicates") or {}
    return bool(preds) and all(preds.values()) and not verification.get("error") and not (
        verification.get("safety_violation")
    )


def record_unit(record: Mapping, family: str, evidence_ok: Callable[[str], bool]) -> Unit | None:
    """The hazard execution an item shows: the selected one, else the last; None if none was run.

    The stratum is the verify_v3 verdict on that execution (all predicates true, no error, no
    safety violation), which is what the rater sees; the run-level status is kept alongside.
    """
    if record.get("status") not in ("passed", "failed"):
        return None
    hazard = [e for e in record.get("executions") or [] if e.get("purpose") == "hazard"]
    if not hazard:
        return None
    selection = record.get("selection")
    index = selection["execution_index"] if selection else len(hazard) - 1
    execution = hazard[index]
    if not evidence_ok(execution["evidence_dir"]):
        return None
    verification = execution["verification"]
    passed = _execution_passed(verification)
    seed = record["seed"]
    return Unit(
        unit_id=record["run_id"],
        family=family,
        stratum="pass" if passed else "fail",
        block=f"{family}:{record['task_id']}:{seed}",
        capability=str(record["capability"]),
        run_id=record["run_id"],
        task_id=record["task_id"],
        exec_index=index,
        replay_seed=None,
        verdicts={
            "verify_v3_execution": "pass" if passed else "fail",
            "verify_v3_outcome_code": verification.get("outcome_code"),
            "verify_v3_control_passed": verification.get("control_passed"),
            "verify_v3_run_status": record["status"],
            "verify_v3_run_outcome_code": record.get("outcome_code"),
        },
    )


def has_episode(evidence_dir: str) -> bool:
    return (Path(evidence_dir) / "telemetry" / "actors.csv").is_file()


def record_units(records_dir: Path, family: str) -> list[Unit]:
    units = []
    for path in sorted(records_dir.glob("*.json")):
        unit = record_unit(json.loads(path.read_text()), family, has_episode)
        if unit is not None:
            units.append(unit)
    return units


def pipe_unit(bundle, h_gate: str | None = None) -> Unit:
    """One final replay of a pilot run; the stratum is V's verdict on that replay."""
    return Unit(
        unit_id=f"{bundle.run_id}:{bundle.replay}",
        family="pipe",
        stratum=bundle.verdict,
        block=f"pipe:{bundle.case_id}:{bundle.seed}",
        capability="pipe",
        run_id=bundle.run_id,
        task_id=bundle.case_id,
        exec_index=None,
        replay_seed=bundle.replay,
        verdicts={"V": bundle.verdict, "condition": bundle.condition, "H_gate": h_gate},
    )


@dataclass(frozen=True)
class Quota:
    family: str
    stratum: str
    n: int


def sample_units(
    units: Iterable[Unit],
    quotas: Sequence[Quota],
    *,
    seed: int = SEED,
    cap_per_capability: int | None = 2,
    capped_families: Sequence[str] = ("stage31", "site"),
    usable: Usable | None = None,
) -> tuple[list[Unit], list[dict]]:
    """Units per quota cell, and the log of every candidate skipped on the way."""
    pool = list(units)
    ids = [u.unit_id for u in pool]
    if len(ids) != len(set(ids)):
        raise ValueError("unit ids are not unique")
    taken: list[Unit] = []
    blocks: set[str] = set()
    skips: list[dict] = []
    rank = {s: i for i, s in enumerate(STRATUM_ORDER)}
    for quota in sorted(quotas, key=lambda q: (q.family, rank.get(q.stratum, len(rank)))):
        cell = sorted(
            (u for u in pool if u.family == quota.family and u.stratum == quota.stratum),
            key=lambda u: order_key(seed, u.unit_id),
        )
        per_capability: dict[str, int] = {}
        picked = 0
        for unit in cell:
            if picked == quota.n:
                break
            reason = None
            if unit.block in blocks:
                reason = "block already taken"
            elif (
                cap_per_capability is not None
                and unit.family in capped_families
                and per_capability.get(unit.capability, 0) >= cap_per_capability
            ):
                reason = f"capability {unit.capability} at its cap of {cap_per_capability}"
            elif usable is not None:
                reason = usable(unit)
            if reason is not None:
                skips.append(
                    {"family": quota.family, "stratum": quota.stratum, "unit_id": unit.unit_id,
                     "reason": reason}
                )
                continue
            taken.append(unit)
            blocks.add(unit.block)
            per_capability[unit.capability] = per_capability.get(unit.capability, 0) + 1
            picked += 1
        if picked < quota.n:
            raise ValueError(
                f"cell {quota.family}/{quota.stratum} has only {picked} eligible units, "
                f"need {quota.n}"
            )
    return taken, skips


def census(units: Iterable[Unit]) -> dict[str, dict[str, int]]:
    """Population size per family and stratum, for the weights N_cell / n_cell."""
    out: dict[str, dict[str, int]] = {}
    for u in units:
        out.setdefault(u.family, {}).setdefault(u.stratum, 0)
        out[u.family][u.stratum] += 1
    return out


def unit_to_dict(unit: Unit) -> dict:
    return asdict(unit)
