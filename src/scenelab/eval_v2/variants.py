"""06 §4.2's preregistered DVC variants as contrasts: DVC-heldout by component, DVC-all and Track R repair (S3-B20).

* **DVC-heldout** (06 §4.2: "reported overall and by component"; 06 §5.3: C1's reading is "on DVC and DVC-heldout"):
  C1 (MA vs MA-static) and C2's Track G part (MA vs S*-struct; DVC-heldout is a Track G outcome) on each Track G
  block's held-out replays, by C1's and C2's estimator with descriptive p-values.  **A component is a set of
  held-out seeds, not a gate** (design judgment): 06 §4.2 gives the variant's purpose as showing "which 'defects' are
  specific to one controller", and only seed 66 swaps the controller, so the components are
  ``runs_v2.replay.dvc_heldout``'s: overall (seeds 44, 55 and 66), jitter only (44 and 55, larger perturbations with
  the study's controller) and the controller swap (66, the reference controller with obstacle avoidance; it also
  swaps the camera when DM1a is promoted, 05 §13).  A block valid on 44 and 55 but not on 66 fails only under the
  other controller.  No per-gate breakdown is reported.
* **DVC-all** (06 §4.2: "DVC with gates demoted by §9.2 put back"): each run's DVC with the demoted gates required
  again on its stored DVC replays: a demoted gate is soft in the registry the reports were computed with, so it is
  required to pass wherever it appears.  The demoted gate ids are rater session 1's result, an input until then.
* **Track R repair** (06 §4.2; 05 §9.3): DVC, the defect's detecting metric back inside its control band on all
  three DVC replays (a binary gate's band is "passes on all replays"), and the protected ids intact.  The bands are
  per task, computed by E1 from the clean controls and frozen in Prereg-1, so they are an input until G3; without
  them every Track R comparison reads DVC and says so.  It is the outcome of PC-R, H-T, H-S and H-G (05 §9.3); for
  H-G, B(k = 1)'s derived records are read the same way (:func:`derived_repair`), on their own replays and chain 1's
  representative.  Reported pooled and separately for the held-out classes D11
  and D12 and the dev-seen classes, from each band entry's ``defect``.  Protected ids intact: every protected id is
  still in the selected candidate's spec, and each protected mover of the root keeps its motion kind and physics role
  and is not newly ``ignored`` by navigation, each protected feature its kind: the locks of the validator's step 6
  (``contracts.v2.validate.protected_errors``; 05 §10.3), checked from the root to the selection.  The GoalSpec's
  feature ranges are not in the record; the validator enforces them on every patch.
  **R01 (RR5 after DEC-51) is scored by DM4a** (DEC-59, 26 Oct): no hard gate fires on it, DM4a stays soft, and it
  counts as repaired only when DM4a (``H.dyn_foot_skating``) is back inside its clean band on all three replays.  The
  band must be numeric: DM4a's soft limit (0.10) is below the clean humanoid controls (0.19 to 0.23,
  ``artifacts/dm4a-humanoid-controls-r1/``), so its pass flag would never call a clean repair repaired.  A band entry
  for RR5 naming another gate, or no band, is refused (the library still lists RR5's metric as DM2b).

Deterministic; reads the stored records only; no model, no Unity.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from typing import Any, Final
from uuid import UUID

from scenelab.contracts.v2.episode import DVC_SEEDS, HELDOUT_SEEDS
from scenelab.contracts.v2.scene import SceneSpec, shell_features
from scenelab.contracts.v2.validate import entity_index
from scenelab.eval_v2.confirmatory import BlockOutcomes, Contrast, contrast
from scenelab.eval_v2.estimands import rate
from scenelab.runs_v2.derived import DerivedRecordV2, reuses_parent_replays
from scenelab.runs_v2.record import ReplayOutcomeRecord, RunRecordV2
from scenelab.runs_v2.replay import track_r_repair

DESCRIPTIVE_P: Final = "descriptive (a sensitivity: no Holm, no reading)"
HELDOUT_COMPONENTS: Final[dict[str, tuple[int, ...]]] = {
    "overall": HELDOUT_SEEDS,
    "jitter_only": HELDOUT_SEEDS[:2],
    "controller_swap": HELDOUT_SEEDS[2:],
}
HELDOUT_CONTRASTS: Final = (("c1", "MA-static"), ("c2_track_g", "S*-struct"))
HELDOUT_CLASSES: Final = ("D11", "D12")
DVC_ALL_NOT_RUN: Final = "needs rater session 1's demotions (06 §9.2): analyze_stage3(demoted_gates=...) with the demoted gate ids"
REPAIR_NOT_RUN: Final = (
    "needs the per-task control bands (05 §9.3, frozen in Prereg-1): analyze_stage3(control_bands=...); until then "
    "PC-R, H-T and H-S read DVC"
)


def contrast_row(c: Contrast, adjusted: Mapping[str, float] | None = None) -> dict[str, Any]:
    """A contrast as the analysis reports it (``holm_p`` only for a test that was adjusted); a contrast over no block
    says so, since its delta of 0 and p of 1 describe nothing."""
    return ({"note": "no block to compare"} if not c.paired.n else {}) | {
        "a": c.a,
        "b": c.b,
        "n": c.paired.n,
        "discordant": {"a_only": c.paired.a_only, "b_only": c.paired.b_only},
        "delta": c.delta,
        "ci95": list(c.ci95),
        "ci90": list(c.ci90),
        "p_value": c.p_value,
        "holm_p": (adjusted or {}).get(c.name),
    }


# --- DVC-heldout --------------------------------------------------------------------------------------------------
def heldout_contrasts(records: Sequence[RunRecordV2], outcomes: BlockOutcomes) -> dict[str, Any]:
    """C1 and C2's Track G part on DVC-heldout, overall and by component, and each carrying cell's k/n per component.
    A Track G block whose MA, MA-static or S*-struct run has no DVC-heldout is refused (every one of them carries it at
    every design size, 06 §2.3)."""
    blocks = outcomes.blocks("G")
    if not blocks:
        return {"not_run": "no Track G block: DVC-heldout is a Track G outcome (06 §4.2)"}
    held: dict[tuple[str, str], ReplayOutcomeRecord] = {
        (r.cell, r.task_id): r.dvc_heldout for r in records if r.track == "G" and r.dvc_heldout
    }
    cells = sorted({cell for cell, _ in held})
    out: dict[str, Any] = {"components": {k: list(v) for k, v in HELDOUT_COMPONENTS.items()}}
    for name, seeds in HELDOUT_COMPONENTS.items():
        dvc: dict[str, dict[str, int]] = {
            cell: {
                b: int(all(h.per_seed.get(str(s), False) for s in seeds))
                for (c, b), h in held.items()
                if c == cell
            }
            for cell in cells
        }
        varied = BlockOutcomes(dvc=dvc, track={b: "G" for b in blocks})
        section: dict[str, Any] = {
            "by_cell": {cell: rate(sum(dvc[cell].values()), len(dvc[cell])) for cell in cells}
        }
        for key, comparator in HELDOUT_CONTRASTS:
            c = contrast(f"{key} DVC-heldout {name}", varied, "MA", comparator, blocks)
            section[key] = contrast_row(c)
        out[name] = section
    out["p_value_reading"] = DESCRIPTIVE_P
    out["note"] = (
        "C2 on DVC-heldout is Track G only: DVC-heldout is a Track G outcome (06 §4.2); seed 66 swaps in the reference "
        "controller (and the held-out camera when DM1a is promoted, 05 §13)"
    )
    return out


# --- DVC-all ------------------------------------------------------------------------------------------------------
def dvc_all_valid(record: RunRecordV2, demoted: Collection[str]) -> bool:
    """The run's DVC with the demoted gates required again on its three DVC replays."""
    if record.dvc is None or not record.dvc.valid:
        return False  # putting gates back can only remove validity
    for seed in DVC_SEEDS:
        report = record.replays.get(str(seed))
        if report is None:
            return False
        if any(r.passed is not True for r in report.results if r.gate in demoted):
            return False
    return True


def dvc_all(
    records: Sequence[RunRecordV2], outcomes: BlockOutcomes, demoted: Collection[str] | None
) -> dict[str, Any]:
    """C1, C2 and C2 by track on DVC-all, each cell's k/n, and the runs whose DVC-all differs from DVC."""
    if demoted is None:
        return {"not_run": DVC_ALL_NOT_RUN}
    wanted = set(demoted)
    seen: set[str] = set()
    still_hard: set[str] = set()
    for r in records:
        for report in r.replays.values():
            for res in report.results:
                if res.gate in wanted:
                    seen.add(res.gate)
                    if res.hard:
                        still_hard.add(res.gate)
    dvc: dict[str, dict[str, int]] = {}
    flipped = []
    for r in records:
        valid = dvc_all_valid(r, wanted)
        dvc.setdefault(r.cell, {})[r.task_id] = int(valid)
        if r.dvc is not None and valid != r.dvc.valid:
            flipped.append({"run_id": str(r.run_id), "cell": r.cell, "task_id": r.task_id})
    varied = BlockOutcomes(dvc=dvc, track=outcomes.track, lint_class=outcomes.lint_class)
    c1 = contrast("C1 DVC-all", varied, "MA", "MA-static", varied.blocks("G"))
    c2 = contrast("C2 DVC-all", varied, "MA", "S*-struct", varied.blocks())
    return {
        "demoted_gates": sorted(wanted),
        "c1": contrast_row(c1),
        "c2": contrast_row(c2),
        "c2_by_track": {
            t: contrast_row(
                contrast(f"C2-{t} DVC-all", varied, "MA", "S*-struct", varied.blocks(t))
            )
            for t in ("G", "R")
        },
        "by_cell": {cell: rate(sum(v.values()), len(v)) for cell, v in sorted(dvc.items())},
        "dvc_flipped": len(flipped),
        "flipped_runs": flipped,
        # A demoted gate no report carries is a typo or a gate of no task here; one still hard was never demoted in
        # the registry the reports were computed with.  Both are shown, not refused.
        "unseen_gates": sorted(wanted - seen),
        "still_hard_in_reports": sorted(still_hard),
        "p_value_reading": DESCRIPTIVE_P,
    }


# --- Track R repair -----------------------------------------------------------------------------------------------
def protected_intact(record: RunRecordV2, candidate_id: UUID | None = None) -> bool | None:
    """The validator's protected-id locks from the root to the selected candidate (or ``candidate_id``, a derived
    arm's pick); ``None`` when the record keeps no protected ids or nothing was selected."""
    by_id = {c.candidate_id: c for c in record.candidates}
    pick = candidate_id if candidate_id is not None else record.selected_id
    sel = by_id.get(pick) if pick is not None else None
    root = by_id.get(sel.root_id) if sel is not None else None
    if record.protected_ids is None or sel is None or root is None:
        return None
    before = SceneSpec.model_validate(record.specs[root.spec_sha256])
    after = SceneSpec.model_validate(record.specs[sel.spec_sha256])
    index, _ = entity_index(after)
    features_before, features_after = shell_features(before), shell_features(after)
    for pid in record.protected_ids:
        if pid not in index:
            return False  # removed
        if pid in before.objects and pid in after.objects:
            old, new = before.objects[pid], after.objects[pid]
            if old.motion.kind != "none" and (
                new.motion.kind != old.motion.kind
                or new.physics.role != old.physics.role
                or (new.nav.role == "ignored" and old.nav.role != "ignored")
            ):
                return False
        if (
            pid in features_before
            and pid in features_after
            and features_after[pid].kind != features_before[pid].kind
        ):
            return False
    return True


# Track R defects whose detecting gate a decision fixes: the band entry must name it, with a numeric band.
DETECTING_GATE_OF: Final[dict[str, tuple[str, str]]] = {
    "RR5": (
        "H.dyn_foot_skating",
        "DEC-59: R01 (RR5) is repaired only when DM4a, soft, is back in its clean band",
    ),
}


def _check_entry(block: str, entry: Mapping[str, Any]) -> None:
    fixed = DETECTING_GATE_OF.get(str(entry.get("defect")))
    if fixed is None:
        return
    gate, why = fixed
    if entry.get("detecting_gate") != gate or entry.get("band") is None:
        raise ValueError(
            f"Track R repair: block {block}'s band entry must name {gate} with a numeric band ({why}); "
            f"it names {entry.get('detecting_gate')} with band {entry.get('band')}"
        )


def _band(entry: Mapping[str, Any]) -> tuple[float, float] | None:
    band = entry.get("band")
    return None if band is None else (float(band[0]), float(band[1]))


def track_r_repair_outcomes(
    records: Sequence[RunRecordV2],
    outcomes: BlockOutcomes,
    bands: Mapping[str, Mapping[str, Any]] | None,
) -> tuple[BlockOutcomes | None, dict[str, Any]]:
    """Each Track R run's repair outcome, as block outcomes (Track G blocks keep DVC) and as a report.  ``bands`` maps
    every Track R task id to ``{"detecting_gate": gate id, "band": [lo, hi] or None for a binary gate, "defect":
    "D11" ...}``; a Track R block without an entry, or a run without protected ids, is refused."""
    if bands is None:
        return None, {"not_run": REPAIR_NOT_RUN}
    track_r = outcomes.blocks("R")
    missing = sorted(b for b in track_r if b not in bands)
    if missing:
        raise ValueError(f"Track R repair: no control band for blocks {missing}")
    for block in track_r:
        _check_entry(block, bands[block])
    dvc = {cell: dict(v) for cell, v in outcomes.dvc.items()}
    parts: dict[str, dict[str, list[int]]] = {}
    for r in records:
        if r.track != "R":
            continue
        entry = bands[r.task_id]
        intact = protected_intact(r)
        built = r.selected_id is not None
        if intact is None and built:
            raise ValueError(
                f"Track R repair: run {r.run_id} ({r.cell}, {r.task_id}) keeps no protected ids"
            )
        outcome = track_r_repair(
            {int(s): rep for s, rep in r.replays.items()},
            detecting_gate=str(entry["detecting_gate"]),
            band=_band(entry),
            protected_intact=bool(intact),
            built=built,
        )
        # The run's DVC as stored (recompute-equality has checked it against these replays), as every contrast reads it.
        stored = r.dvc is not None and r.dvc.valid
        repaired_here = stored and outcome.metric_in_band and outcome.protected_intact
        dvc[r.cell][r.task_id] = int(repaired_here)
        mine = parts.setdefault(r.cell, {"repaired": [], "dvc": [], "in_band": [], "intact": []})
        mine["repaired"].append(int(repaired_here))
        mine["dvc"].append(int(stored))
        mine["in_band"].append(int(outcome.metric_in_band))
        mine["intact"].append(int(outcome.protected_intact))
    repaired = BlockOutcomes(dvc=dvc, track=outcomes.track, lint_class=outcomes.lint_class)

    def in_class(block: str, which: str | None) -> bool:
        defect = bands[block].get("defect")
        if which is None:
            return True
        return defect not in HELDOUT_CLASSES if which == "dev-seen" else defect == which

    def split(cell: str, which: str | None) -> dict[str, Any]:
        blocks = [b for b in track_r if b in repaired.dvc.get(cell, {}) and in_class(b, which)]
        return rate(sum(repaired.dvc[cell][b] for b in blocks), len(blocks))

    report = {
        "by_cell": {
            cell: {
                "repaired": split(cell, None),
                "by_class": {k: split(cell, k) for k in (*HELDOUT_CLASSES, "dev-seen")},
                "components": {k: sum(v) for k, v in parts[cell].items()}
                | {"runs": len(parts[cell]["repaired"])},
            }
            for cell in sorted(parts)
        },
        "rule": "DVC, the detecting metric inside its control band on all three DVC replays, and the protected ids "
        "intact (06 §4.2; 05 §9.3); the outcome of PC-R, H-T and H-S here",
    }
    return repaired, report


def derived_repair(
    records: Sequence[RunRecordV2],
    derived: Sequence[DerivedRecordV2],
    bands: Mapping[str, Mapping[str, Any]],
    arm: str = "B-k1",
) -> dict[str, int]:
    """Track R repair of a derived arm's pick per block (H-G: B(k = 1) against A, 05 §9.3): its stored DVC, the
    detecting metric in band on its replays (the parent's, when the arm reuses them) and the protected ids intact from
    the parent's root to the pick."""
    parents = {r.run_id: r for r in records}
    out: dict[str, int] = {}
    for d in derived:
        if d.arm != arm or d.track != "R":
            continue
        parent = parents[d.parent_run_id]
        if d.task_id not in bands:
            raise ValueError(f"Track R repair: no control band for block {d.task_id} ({arm})")
        entry = bands[d.task_id]
        _check_entry(d.task_id, entry)
        if reuses_parent_replays(d.arm, parent, d.candidate_id):
            reports = {int(s): r for s, r in parent.replays.items() if int(s) in DVC_SEEDS}
        else:
            reports = {int(s): r for s, r in d.replays.items()}
        intact = protected_intact(parent, d.candidate_id)
        if intact is None and d.candidate_id is not None:
            raise ValueError(
                f"Track R repair: run {parent.run_id} ({arm}, {d.task_id}) keeps no protected ids"
            )
        outcome = track_r_repair(
            reports,
            detecting_gate=str(entry["detecting_gate"]),
            band=_band(entry),
            protected_intact=bool(intact),
            built=d.candidate_id is not None,
        )
        out[d.task_id] = int(d.dvc.valid and outcome.metric_in_band and bool(intact))
    return out
