"""The confirmatory tests C1 and C2, the gated family-2 tests and their preregistered readings
(06 §5; part of ``analyze_stage3()``, backlog item S3-B20).

C1 = H-E: MA vs MA-static on DVC over the Track G blocks.  C2 = H-O: MA vs S*-struct on DVC over
all blocks, which must also agree in sign on Track G and Track R.  With both confirmatory, Holm at
alpha 0.05; if C1 was demoted before the data (06 §5.2), C2 is tested alone at 0.05, and if C2 was
demoted under a shortfall (07 §9.2: fewer than 40 complete Study 1 blocks), a confirmatory C1 is
tested alone at 0.05.  Both statuses are inputs, signed by OP; a demoted test is an estimate with
its 95% interval and no reading beyond that.  Family 2 (H-T: MA vs MA-verdict on the non-VIS-0
Track R blocks; H-SA: MA vs S*) opens only if every confirmatory hypothesis was confirmed: C1
rejects with MA ahead and the manipulation check passed, C2 rejects with MA ahead and the same sign
in both tracks.  After a demotion it opens on the surviving test's confirmation only if the caller
says so (``open_family2_on_c2_alone``, ``open_family2_on_c1_alone``: no defaults, because 06 §5.4
leaves the first to Prereg-1 and nothing states the second).  Otherwise its p-values are
descriptive.  Readings map one-to-one to the 06 §5.3 table.

PC-R (01's positive control, :func:`positive_control`): MA vs MA-static on Track R's LINT and
EMERGENT blocks, with the VIS-0 blocks as negative controls.  It is positive when the exact
two-sided sign test on the LINT and EMERGENT blocks pooled rejects at 0.05 with MA ahead.  It sits
outside both families (a harness check, not a claim: no Holm, no share of the confirmatory alpha),
and a stratum of four blocks or fewer, VIS-0 among them, is descriptive (06 §6.1).  Every value is
recomputed from block outcomes; no model.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from typing import Any, Final, Literal

from scenelab.eval_v2.stats import Z90, Z95, Paired, holm, newcombe, paired, sign_p, wilson

SESOI: Final = 0.15
# The paired interval every contrast, secondary estimate and Table 1 difference reports (95%, and 90% for C2's
# equivalence reading), and its name in the output.  Operator bundle item 13 decides it (E1 to E3: stats.tango or
# stats.newcombe10): E2 or E3 changes these two lines; E1 alone changes ``contrast``'s ``ci90`` line.
paired_interval = newcombe
PAIRED_INTERVAL: Final = (
    "Newcombe square-and-add with phi uncorrected (the plan's arithmetic, stats.newcombe_uncorrected_phi); "
    "pending operator bundle item 13"
)
Track = Literal["G", "R"]
Status = Literal["confirmatory", "estimation"]
# 07 §9.2: a test is confirmatory at the freeze only if this many complete blocks exist (S-min's C1 n and C2 n).
C1_MIN_TRACK_G_BLOCKS: Final = 24
C2_MIN_STUDY1_BLOCKS: Final = 40
# PC-R (01): MA > MA-static where the defect needs motion-time evidence, = on the VIS-0 negative controls.
PCR_EXPECTED: Final = ("EMERGENT", "LINT-geom", "LINT-spec")
PCR_CONTROL: Final = ("VIS-0",)
PCR_ALPHA: Final = 0.05
DESCRIPTIVE_MAX_BLOCKS: Final = 4  # 06 §6.1: strata of four blocks or fewer are descriptive only


@dataclass(frozen=True)
class BlockOutcomes:
    """DVC per cell per block (0 or 1), each block's track, and the Track R blocks' lintability."""

    dvc: Mapping[str, Mapping[str, int]]
    track: Mapping[str, Track]
    lint_class: Mapping[str, str] = field(default_factory=dict)

    def blocks(self, track: Track | None = None, exclude_lint: Collection[str] = ()) -> list[str]:
        """The blocks of one track (or all).  Excluding a lintability class needs every considered
        block labelled: an unlabelled block would silently pass the exclusion."""
        chosen = [b for b, t in self.track.items() if track is None or t == track]
        if exclude_lint:
            unlabelled = sorted(b for b in chosen if b not in self.lint_class)
            if unlabelled:
                raise ValueError(f"blocks without a lintability class: {unlabelled}")
            chosen = [b for b in chosen if self.lint_class[b] not in exclude_lint]
        return sorted(chosen)


@dataclass(frozen=True)
class Contrast:
    name: str
    a: str
    b: str
    paired: Paired
    p_value: float
    delta: float
    ci95: tuple[float, float]
    ci90: tuple[float, float]
    rate_a: tuple[float, tuple[float, float]]
    rate_b: tuple[float, tuple[float, float]]


def contrast(
    name: str, outcomes: BlockOutcomes, a: str, b: str, blocks: Collection[str]
) -> Contrast:
    keep = set(blocks)
    for cell in (a, b):
        missing = sorted(keep - outcomes.dvc.get(cell, {}).keys())
        if missing:
            # Every started run is in the denominator (06 §4.1); a block without an outcome is
            # missing data, not a block to drop, or n and the p-value would describe fewer blocks.
            raise ValueError(f"{name}: {cell} has no DVC for blocks {missing}")
    pa = {k: v for k, v in outcomes.dvc.get(a, {}).items() if k in keep}
    pb = {k: v for k, v in outcomes.dvc.get(b, {}).items() if k in keep}
    p = paired(pa, pb)
    n = p.n
    ka, kb = p.both + p.a_only, p.both + p.b_only
    return Contrast(
        name=name,
        a=a,
        b=b,
        paired=p,
        p_value=sign_p(p.a_only, p.b_only),
        delta=p.delta,
        ci95=paired_interval(p, Z95),
        ci90=paired_interval(p, Z90),
        rate_a=(ka / n if n else 0.0, wilson(ka, n)),
        rate_b=(kb / n if n else 0.0, wilson(kb, n)),
    )


@dataclass(frozen=True)
class Confirmatory:
    c1: Contrast
    c2: Contrast
    c2_by_track: dict[str, Contrast]
    rejected: dict[str, bool]
    c1_status: Status
    c2_status: Status
    family2: dict[str, Contrast]
    family2_opened: bool
    family2_rejected: dict[str, bool]
    family2_gate: dict[str, Any]
    readings: list[str]


def _inside(ci: tuple[float, float], margin: float = SESOI) -> bool:
    return -margin < ci[0] and ci[1] < margin


def evaluate(
    outcomes: BlockOutcomes,
    *,
    c1_status: Status,
    c2_status: Status,
    manipulation_check_passed: bool,
    pcr_positive: bool | None,
    open_family2_on_c2_alone: bool,
    open_family2_on_c1_alone: bool,
    h_t_outcomes: BlockOutcomes | None = None,
) -> Confirmatory:
    """``h_t_outcomes`` gives H-T its Track R outcome (Track R repair, 06 §4.2) when the control bands exist; without
    it H-T reads ``outcomes`` (DVC)."""
    for name, track in (("C1", "G"), ("C2", None)):
        if not outcomes.blocks(track):  # type: ignore[arg-type]
            where = "Track G block" if track else "Study 1 block"
            raise ValueError(f"{name}: no {where} to test (a confirmatory test needs its blocks)")
    c1 = contrast("C1", outcomes, "MA", "MA-static", outcomes.blocks("G"))
    c2 = contrast("C2", outcomes, "MA", "S*-struct", outcomes.blocks())
    by_track = {
        t: contrast(f"C2-{t}", outcomes, "MA", "S*-struct", outcomes.blocks(t)) for t in ("G", "R")
    }
    status = {"C1": c1_status, "C2": c2_status}
    tested = {k: c.p_value for k, c in (("C1", c1), ("C2", c2)) if status[k] == "confirmatory"}
    rejected = {"C1": False, "C2": False}
    if len(tested) == 2:
        rejected = holm(tested)
    elif tested:  # the other was demoted: the survivor alone at alpha 0.05 (06 §5.2; 07 §9.2)
        rejected |= {k: p < 0.05 for k, p in tested.items()}
    same_sign = by_track["G"].delta * by_track["R"].delta > 0
    c2_claim = rejected["C2"] and same_sign and c2.delta > 0

    # Family 2 (serial gatekeeping, 06 §5.4).
    h_t = h_t_outcomes or outcomes
    family2 = {
        "H-T": contrast("H-T", h_t, "MA", "MA-verdict", h_t.blocks("R", exclude_lint=("VIS-0",))),
        "H-SA": contrast(
            "H-SA",
            outcomes,
            "MA",
            "S*",
            [b for b in outcomes.blocks() if b in outcomes.dvc.get("S*", {})],
        ),
    }
    # "Every confirmatory hypothesis rejected" means confirmed: C1 in its hypothesised direction
    # (MA ahead of MA-static) with the manipulation check passed.  A rejection with MA-static
    # ahead is "no evidence claim" (06 §5.3), and a rejection with a failed check is inconclusive.
    c1_claim = rejected["C1"] and c1.delta > 0 and manipulation_check_passed
    if c1_status == "confirmatory" and c2_status == "confirmatory":
        opened = c1_claim and c2_claim
    elif c2_status == "confirmatory":
        opened = open_family2_on_c2_alone and c2_claim
    elif c1_status == "confirmatory":
        opened = open_family2_on_c1_alone and c1_claim
    else:
        opened = False  # no confirmatory test is left to gate it
    family2_rejected = (
        holm({k: v.p_value for k, v in family2.items()})
        if opened
        else dict.fromkeys(family2, False)
    )
    gate = {
        "open_family2_on_c2_alone": open_family2_on_c2_alone,
        "open_family2_on_c1_alone": open_family2_on_c1_alone,
        "rule": "family 2 opens only if every confirmatory test is confirmed (C1: rejects with MA ahead and the "
        "manipulation check passed; C2: rejects with MA ahead and the same sign in both tracks); after a demotion, on "
        "the survivor's confirmation only if the flag for that case is set (06 §5.4)",
        "h_t_outcome": "Track R repair" if h_t_outcomes is not None else "DVC",
    }

    readings: list[str] = []
    # C1 (06 §5.3).
    if c1_status == "estimation":
        readings.append(
            "C1 demoted before the data: estimate and 95% CI only; C2 tested alone at alpha 0.05"
            if c2_status == "confirmatory"
            else "C1 demoted before the data: estimate and 95% CI only"
        )
    elif c1_claim:
        readings.append(
            "C1: motion-time evidence is needed for hazard-dense robot prompts (with Claude Haiku 5.5)"
        )
    elif rejected["C1"] and c1.delta < 0:
        readings.append(
            "C1 rejects with MA-static ahead: no evidence claim; investigate as a possible harness defect with PC-R"
        )
    elif rejected["C1"] and not manipulation_check_passed:
        readings.append(
            "C1 rejects with MA ahead but the manipulation check failed: inconclusive, no evidence claim"
        )
    elif not manipulation_check_passed:
        readings.append("C1 null, manipulation check failed: inconclusive")
    elif pcr_positive is None:
        readings.append(
            "C1 null, check passed, PC-R not run: inconclusive; neither 'static evidence suffices' nor a defect is claimed"
        )
    elif pcr_positive:
        readings.append(
            "C1 null, check passed, PC-R positive: static evidence suffices for these prompts"
        )
    else:
        readings.append(
            "C1 null, check passed, PC-R fails: harness or agent defect, investigated and disclosed"
        )
    # C2.
    if c2_status == "estimation":
        readings.append(
            "C2 demoted under a shortfall (07 §9.2): estimate and 95% CI only"
            + ("; C1 tested alone at alpha 0.05" if c1_status == "confirmatory" else "")
        )
    elif rejected["C2"] and c2.delta < 0:
        readings.append(
            "C2: S*-struct ahead (coordination tax): recommend one structured context with motion-time tools"
        )
    elif rejected["C2"] and not same_sign:
        readings.append("C2 rejects but the tracks disagree: no C2 claim; both estimates reported")
    elif c2_claim and _inside(c2.ci90):
        readings.append("C2: a positive organisational effect smaller than 15 pp")
    elif c2_claim:
        readings.append(
            "C2: context separation adds delta (joint effect of separate contexts; no single role credited)"
        )
    elif _inside(c2.ci90):
        readings.append("C2: no organisational effect of 15 pp or more (never 'not agents')")
    else:
        readings.append("C2: inconclusive / no large effect; estimate and 95% CI")
    if not opened:
        readings.append("Family 2 not opened: H-T and H-SA reported as estimates")
    return Confirmatory(
        c1=c1,
        c2=c2,
        c2_by_track=by_track,
        rejected=rejected,
        c1_status=c1_status,
        c2_status=c2_status,
        family2=family2,
        family2_opened=opened,
        family2_rejected=family2_rejected,
        family2_gate=gate,
        readings=readings,
    )


def status_thresholds(outcomes: BlockOutcomes) -> dict[str, Any]:
    """07 §9.2's block minimums beside the signed statuses: whether the blocks analysed meet them.  Reported, never
    applied: the statuses are OP's inputs (OD-14 and the shortfall rules)."""
    g, n = len(outcomes.blocks("G")), len(outcomes.blocks())
    return {
        "C1": {
            "track_g_blocks": g,
            "minimum": C1_MIN_TRACK_G_BLOCKS,
            "met": g >= C1_MIN_TRACK_G_BLOCKS,
        },
        "C2": {
            "study1_blocks": n,
            "minimum": C2_MIN_STUDY1_BLOCKS,
            "met": n >= C2_MIN_STUDY1_BLOCKS,
        },
        "note": "07 §9.2: a test is confirmatory at the freeze only if these exist (under FB6 or the no-fit rule C1 "
        f"also needs {C2_MIN_STUDY1_BLOCKS} Study 1 blocks); the statuses themselves are inputs",
    }


def _per_block(outcomes: BlockOutcomes, blocks: Collection[str]) -> dict[str, dict[str, int]]:
    return {b: {c: outcomes.dvc[c][b] for c in ("MA", "MA-static")} for b in sorted(blocks)}


def positive_control(outcomes: BlockOutcomes, *, outcome: str) -> dict[str, Any]:
    """PC-R (01): MA vs MA-static on the Track R blocks by lintability class.  Positive when the exact two-sided sign
    test on the LINT and EMERGENT blocks pooled rejects at 0.05 with MA ahead; ``None`` (undecided) when they are four
    blocks or fewer.  The VIS-0 negative controls are descriptive (two blocks): a VIS-0 block where the cells disagree
    is listed for investigation and does not change the decision.  ``outcome`` names what ``outcomes`` holds on Track R
    (Track R repair, or DVC until the control bands exist)."""
    blocks = outcomes.blocks("R")
    if not any(b in outcomes.dvc.get("MA-static", {}) for b in blocks):
        # No Track R at all, or no MA-static run on it (a partial analysis): not run.  A Track R campaign missing
        # MA-static on some blocks only is refused below, as any contrast refuses a block without a run.
        return {
            "positive": None,
            "decision": "not run: no MA-static run on Track R",
            "outcome": outcome,
        }
    unlabelled = sorted(b for b in blocks if b not in outcomes.lint_class)
    if unlabelled:
        raise ValueError(f"PC-R: Track R blocks without a lintability class: {unlabelled}")
    expected = [b for b in blocks if outcomes.lint_class[b] in PCR_EXPECTED]
    control = [b for b in blocks if outcomes.lint_class[b] in PCR_CONTROL]
    pooled = contrast("PC-R", outcomes, "MA", "MA-static", expected)
    if len(expected) <= DESCRIPTIVE_MAX_BLOCKS:
        positive: bool | None = None
        decision = f"undecided: {len(expected)} LINT and EMERGENT blocks, four or fewer are descriptive (06 §6.1)"
    else:
        positive = pooled.p_value < PCR_ALPHA and pooled.delta > 0
        decision = (
            "positive: MA ahead of MA-static where motion-time evidence is needed"
            if positive
            else "fails: no difference where expected (or MA-static ahead); a harness or agent defect is investigated"
        )
    by_class: dict[str, Any] = {}
    for cls in (*PCR_EXPECTED, *PCR_CONTROL):
        mine = [b for b in blocks if outcomes.lint_class[b] == cls]
        if mine:
            p = contrast(f"PC-R {cls}", outcomes, "MA", "MA-static", mine).paired
            by_class[cls] = {
                "n": p.n,
                "ma_k": p.both + p.a_only,
                "ma_static_k": p.both + p.b_only,
                "sign": f"{p.a_only}:{p.b_only}",
                "method": "descriptive"
                if p.n <= DESCRIPTIVE_MAX_BLOCKS
                else "k/n per cell and the sign count",
            }
    disagree = [b for b in control if outcomes.dvc["MA"][b] != outcomes.dvc["MA-static"][b]]
    return {
        "positive": positive,
        "decision": decision,
        "outcome": outcome,
        "rule": "exact two-sided sign test, MA vs MA-static, LINT and EMERGENT Track R blocks pooled, alpha 0.05 with "
        "MA ahead; outside both families (no Holm); VIS-0 descriptive (01; 06 §6.1)",
        "expected": {
            "n": pooled.paired.n,
            "delta": pooled.delta,
            "ci95": list(pooled.ci95),
            "p": pooled.p_value,
            "sign": f"{pooled.paired.a_only}:{pooled.paired.b_only}",
        },
        "by_class": by_class,
        "vis0": {
            "blocks": _per_block(outcomes, control),
            "disagreeing": disagree,
            "reading": "descriptive (four blocks or fewer); a disagreement is investigated, not decided"
            if disagree
            else "descriptive; the cells agree on every VIS-0 block",
        },
    }
