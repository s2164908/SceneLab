"""Per-run attribution and coupling metrics, recomputed from a run record (S3-B20; Study 2: S3-B22).

All from the record's bytes; no model.

- **AC**, attribution correctness (03 §8.5): the share of findings whose first following patch (the
  first child of the candidate the finding was filed on) touched a prefix of one of its pointer
  hints. A finding with no hint, or whose candidate was never extended, is not judged.
- **Neglect** (03 §8.5, 04 §4): a blocking finding with hints, filed before the run's last round,
  that no later patch in the run targeted.
- **CM1** (03 §4.4): per accepted patch, whether its true events touch a domain no object owner
  holds; a function of the events alone, so every accepted patch counts, built or not.
- **CM2** (03 §4.4): per accepted patch whose parent and child both have gate verdicts, whether it
  flipped a hard gate none of whose domains it touched (``blame.coupling``).  Both denominators are
  reported (``n_cm1``, ``n_cm2``).
- **OC2**, the invalidation-miss rate (04 §7): among children with at least one true event, the
  share that fail a hard gate the parent passed, in a domain the patch did not touch. For Study 2's
  Hy, the split by whether that child's construction sent notifications (the run's construction
  steps map units to candidates by spec hash).  A spec hash that both a notifying and a silent unit
  produced cannot be placed: such a child is in neither side of the split and is counted
  ``ambiguous`` (P2-N8).

A patch's true events and touched pointers come from the DiffEngine applied to the two stored
specs. Gates are hard gates with a recorded verdict. Build and evidence gates have no spec domain
and are left out of CM2 and OC2 (``blame.gate_domains``).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from scenelab.contracts.v2.blame import (
    EVENT_DOMAIN,
    Coupling,
    attribution_correct,
    coupling,
    gate_domains,
)
from scenelab.contracts.v2.diffengine import diff
from scenelab.contracts.v2.gates import GateReport
from scenelab.contracts.v2.patch import EventKind
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.record import CandidateRecord, RunRecordV2, resolved_by_candidate


@dataclass(frozen=True)
class PatchFacts:
    candidate_id: UUID
    parent_id: UUID
    order: int  # position in the record (creation order)
    events: frozenset[EventKind]
    touched: tuple[str, ...]
    parent_gates: dict[str, bool]  # hard gates with a verdict; empty if the parent never ran
    child_gates: dict[str, bool]


def _hard(report: GateReport | None) -> dict[str, bool]:
    if report is None:
        return {}
    return {r.gate: r.passed for r in report.results if r.hard and r.passed is not None}


def patches(record: RunRecordV2) -> list[PatchFacts]:
    """Every accepted patch in the record (a candidate with a recorded parent)."""
    by_id: dict[UUID, CandidateRecord] = {c.candidate_id: c for c in record.candidates}
    specs = {h: SceneSpec.model_validate(doc) for h, doc in record.specs.items()}
    out: list[PatchFacts] = []
    for order, c in enumerate(record.candidates):
        if c.parent_id is None or c.parent_id not in by_id:
            continue
        parent = by_id[c.parent_id]
        d = diff(specs[parent.spec_sha256], specs[c.spec_sha256])
        out.append(
            PatchFacts(
                candidate_id=c.candidate_id,
                parent_id=parent.candidate_id,
                order=order,
                events=d.events,
                touched=d.changed,
                parent_gates=_hard(parent.report),
                child_gates=_hard(c.report),
            )
        )
    return out


# --- AC and neglect ---------------------------------------------------------------------------------
@dataclass(frozen=True)
class AttributionResult:
    judged: int
    correct: int
    no_hint: int
    not_extended: int

    @property
    def share(self) -> float | None:
        return self.correct / self.judged if self.judged else None


def attribution(record: RunRecordV2) -> AttributionResult:
    first_child: dict[UUID, PatchFacts] = {}
    for p in patches(record):
        first_child.setdefault(p.parent_id, p)
    judged = correct = no_hint = not_extended = 0
    for f in record.findings:
        if not f.pointer_hints:
            no_hint += 1
            continue
        following = first_child.get(f.candidate_id)
        if following is None:
            not_extended += 1
            continue
        judged += 1
        correct += attribution_correct(f.pointer_hints, following.touched)
    return AttributionResult(judged, correct, no_hint, not_extended)


def neglect(record: RunRecordV2) -> tuple[list[str], int]:
    """(finding ids of blocking findings no later patch targeted, how many were eligible): the
    eligible findings are the blocking, hinted ones filed before the last round, so the second
    number is the denominator of a neglect rate.  A finding resolved for a candidate of its lineage
    (its gate passes there, ``record.resolved_by_candidate``; 23 Oct) is not a visible failure left
    untargeted, so it is neither neglected nor eligible."""
    gone = {fid for ids in resolved_by_candidate(record).values() for fid in ids}
    order = {c.candidate_id: i for i, c in enumerate(record.candidates)}
    rounds = {c.candidate_id: c.round for c in record.candidates}
    last_round = max(rounds.values(), default=0)
    ps = patches(record)
    out: list[str] = []
    eligible = 0
    for f in record.findings:
        if f.severity != "blocking" or not f.pointer_hints or f.finding_id in gone:
            continue
        if f.candidate_id not in order or rounds[f.candidate_id] >= last_round:
            continue
        eligible += 1
        later = [p for p in ps if p.order > order[f.candidate_id]]
        if not any(attribution_correct(f.pointer_hints, p.touched) for p in later):
            out.append(f.finding_id)
    return out, eligible


def neglected(record: RunRecordV2) -> list[str]:
    """Finding ids of blocking findings no later patch targeted (filed before the last round)."""
    return neglect(record)[0]


# --- CM1, CM2 and OC2 --------------------------------------------------------------------------------
def couplings(record: RunRecordV2) -> list[Coupling]:
    return [
        coupling(p.events, p.parent_gates, p.child_gates)
        for p in patches(record)
        if p.parent_gates and p.child_gates
    ]


def coupling_summary(record: RunRecordV2) -> dict[str, float | None]:
    """CM1 over every accepted patch (it is a function of the patch's events alone: 03 §4.4) and
    CM2 over the patches whose parent and child both have gate verdicts; both denominators are
    reported, because a child that failed to build has events but no verdict."""
    cm1 = [coupling(p.events, {}, {}).cm1 for p in patches(record)]
    cm2 = [c.cm2 for c in couplings(record)]
    return {
        "cm1": sum(cm1) / len(cm1) if cm1 else None,
        "cm2": sum(cm2) / len(cm2) if cm2 else None,
        "n_cm1": len(cm1),
        "n_cm2": len(cm2),
    }


@dataclass(frozen=True)
class OC2Result:
    children: int
    misses: int
    missed_gates: tuple[tuple[str, str], ...]  # (candidate id, gate)
    notified: tuple[int, int] | None = None  # (children, misses) built with notifications (Hy)
    not_notified: tuple[int, int] | None = None
    unjudged: int = (
        0  # accepted children with events but no gate verdicts (not built): not in `children`
    )
    ambiguous: int = 0  # Hy: children whose spec hash both a notifying and a silent unit produced

    @property
    def rate(self) -> float | None:
        return self.misses / self.children if self.children else None


def _misses(p: PatchFacts) -> list[str]:
    domains = frozenset(EVENT_DOMAIN[e] for e in p.events)
    out: list[str] = []
    for gate, passed in sorted(p.parent_gates.items()):
        if not passed or p.child_gates.get(gate) is not False:
            continue
        gd = gate_domains(gate)
        if gd is not None and not (gd & domains):
            out.append(gate)
    return out


def _notified_specs(construction: Sequence[Mapping[str, Any]]) -> tuple[set[str], set[str]]:
    """Spec hashes of the proposals whose construction unit sent at least one notification, and the
    hashes that a notifying unit and a silent unit both produced (which unit made the candidate is then
    unknown)."""
    units = {
        s["unit"]
        for s in construction
        if s.get("stage") == "notify" and s.get("outcome") not in ("no_budget",)
    }
    results = [
        (str(s["spec_sha256"]), s.get("unit") in units)
        for s in construction
        if s.get("stage") == "result" and s.get("spec_sha256")
    ]
    notified = {h for h, sent in results if sent}
    return notified, notified & {h for h, sent in results if not sent}


def oc2(record: RunRecordV2) -> OC2Result:
    by_id = {c.candidate_id: c for c in record.candidates}
    eligible = [p for p in patches(record) if p.events and p.parent_gates and p.child_gates]
    missed: list[tuple[str, str]] = []
    split: dict[bool, list[int]] = {True: [0, 0], False: [0, 0]}
    notified_specs, ambiguous_specs = (
        _notified_specs(record.construction) if record.construction else (set(), set())
    )
    ambiguous = 0
    # Without the construction steps "who was notified" is unknown, not "nobody": no split.
    hy = record.cell == "Q2-Hy" and bool(record.construction)
    unjudged = sum(
        1 for p in patches(record) if p.events and not (p.parent_gates and p.child_gates)
    )
    for p in eligible:
        gates = _misses(p)
        missed.extend((str(p.candidate_id), g) for g in gates)
        if hy:
            spec = by_id[p.candidate_id].spec_sha256
            if spec in ambiguous_specs:
                ambiguous += 1
                continue
            key = spec in notified_specs
            split[key][0] += 1
            split[key][1] += bool(gates)
    misses = len({cid for cid, _ in missed})
    return OC2Result(
        children=len(eligible),
        misses=misses,
        missed_gates=tuple(missed),
        notified=(split[True][0], split[True][1]) if hy else None,
        not_notified=(split[False][0], split[False][1]) if hy else None,
        unjudged=unjudged,
        ambiguous=ambiguous,
    )


def run_metrics(record: RunRecordV2) -> dict[str, Any]:
    """The per-run row for the supplement and Table 2 (AC, neglect, CM1, CM2, OC2)."""
    ac = attribution(record)
    o = oc2(record)
    neglected_ids, eligible = neglect(record)
    return {
        "run_id": str(record.run_id),
        "cell": record.cell,
        "ac": {
            "share": ac.share,
            "judged": ac.judged,
            "correct": ac.correct,
            "no_hint": ac.no_hint,
            "not_extended": ac.not_extended,
        },
        "neglected": neglected_ids,
        "neglect_eligible": eligible,
        "coupling": coupling_summary(record),
        "oc2": {
            "rate": o.rate,
            "children": o.children,
            "misses": o.misses,
            "unjudged": o.unjudged,
            "ambiguous": o.ambiguous,
            "notified": list(o.notified) if o.notified else None,
            "not_notified": list(o.not_notified) if o.not_notified else None,
        },
    }
