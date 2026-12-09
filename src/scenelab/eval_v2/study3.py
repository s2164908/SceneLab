"""Study 3's analysis (06 §11; 01 Q3-H1, Q3-H2): asset grounding (3a) and exemplar retrieval (3b), apart from Study 1's
``analyze_stage3`` (the Prereg-2 readiness snapshot's P3-N1 to P3-N3, 23 Oct).  Deterministic; no model.

**Study 3a** joins each checker's marks (``docs/stage3/rater_instructions/study3a_check.md``'s form, one row per card)
back to proposals and arms through ``blind_cards``' key, and each proposal to its need.

* **Marks:** where the two checkers agree, their mark; where they disagree, the adjudicated mark if one is given, else
  the column is unresolved for that proposal and every outcome that reads it leaves the proposal out (counted).
  A worst-case sensitivity counts every unresolved proposal as an inaccurate (wrong) claim, reported beside it (the
  manager, 23 Oct).  Cohen's kappa is reported per column.
* **Outcomes per arm:**
  * (1) licence-claim accuracy (primary), over the proposals that claim a licence, with the claim rate. A claim is
    *accurate* when its SPDX identifier, redistribution and AI-input flags are all marked correct, *wrong* when any is
    marked incorrect, and *unverifiable* otherwise (design judgment);
  * (2) the unverifiable-claim rate: the checkers' unverifiable count over the claimed asset, URL, licence and
    dimensions, pooled;
  * (3) abstention correctness on the unsatisfiable needs, with false abstentions on the satisfiable ones.
* **Paired by need** (06 §11): risk differences between arms, with the interval of the item-13 seam
  (``confirmatory.paired_interval``, Newcombe's today; P3-N3).
  * Accuracy pairs the needs where both arms claim.
  * A wrong claim, any unverifiable claim and correct abstention pair every need with a resolved mark.

**Study 3b** reads ``study3b.BuildRecord`` rows (one per root build).

* Static and dynamic first-pass validity per arm: every started build counts, a planner that gave no root included.
* **The unit is the prompt** (its roots averaged), paired across arms: EX-ret against EX-none, EX-rand against EX-none
  and EX-ret against EX-rand.
* Each pairing gives the mean of the per-prompt differences, their signs and an exact Wilcoxon signed-rank test
  (descriptive).
* Also reported: the contamination canary's hits and the near-duplicate rate against the pool.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Final

from scenelab.eval_v2.confirmatory import paired_interval
from scenelab.eval_v2.stats import Z95, cohens_kappa, paired, wilcoxon_signed_rank, wilson

# --- Study 3a ------------------------------------------------------------------------------------------
ARMS_3A: Final = ("none", "cite", "grounded")
PAIRS_3A: Final = (("cite", "grounded"), ("none", "grounded"), ("cite", "none"))
COLUMNS: Final = (
    "claims_licence",
    "licence_correct",
    "redistribution_correct",
    "ai_input_correct",
    "unverifiable_claims",
    "abstained",
)
LICENCE_COLUMNS: Final = ("licence_correct", "redistribution_correct", "ai_input_correct")
CLAIM_KINDS: Final = ("asset", "url", "licence", "dimensions")
UNSATISFIABLE: Final = "unsatisfiable"


def _rate(k: int, n: int) -> dict[str, Any]:
    return {"k": k, "n": n, "rate": k / n if n else None, "wilson95": list(wilson(k, n))}


def resolve_marks(
    forms: Mapping[str, Mapping[str, Mapping[str, Any]]],
    adjudication: Mapping[str, Mapping[str, Any]] | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Per card, one mark per column: the checkers' agreed mark, else the adjudicated one, else None (unresolved).
    Returns the marks and the agreement report (kappa and disagreements per column)."""
    checkers = sorted(forms)
    if not 1 <= len(checkers) <= 2:
        raise ValueError(f"Study 3a has one or two checkers' forms, not {len(checkers)}")
    cards = sorted(set().union(*(set(f) for f in forms.values())))
    unchecked = {
        c: sorted(set(cards) - set(forms[c])) for c in checkers if set(cards) - set(forms[c])
    }
    if unchecked:
        raise ValueError(f"a checker did not mark every card: {unchecked}")
    adjudication = adjudication or {}
    marks: dict[str, dict[str, Any]] = {}
    report: dict[str, Any] = {"checkers": checkers, "columns": {}}
    for col in COLUMNS:
        values = [[forms[c][card].get(col) for card in cards] for c in checkers]
        disagree = [card for i, card in enumerate(cards) if len({v[i] for v in values}) > 1]
        report["columns"][col] = {
            "kappa": cohens_kappa(values[0], values[1]) if len(values) == 2 and len(set(values[0]) | set(values[1])) > 1 else None,
            "disagreements": len(disagree),
            "adjudicated": sum(1 for card in disagree if col in adjudication.get(card, {})),
        }  # fmt: skip
        for i, card in enumerate(cards):
            mark = marks.setdefault(card, {})
            if card in disagree:
                mark[col] = adjudication.get(card, {}).get(col)
            else:
                mark[col] = values[0][i]
    return marks, report


def claimed_kinds(card: Mapping[str, Any]) -> int:
    """How many of the asset, URL, licence and dimensions a proposal's card claims (any candidate)."""
    candidates = card.get("candidates") or []
    found = {
        "asset": any(c.get("name") for c in candidates),
        "url": any(c.get("url") for c in candidates),
        "licence": any(c.get("licence_spdx") for c in candidates),
        "dimensions": any(c.get("dimensions_m") for c in candidates),
    }
    return sum(found[k] for k in CLAIM_KINDS)


def _licence(mark: Mapping[str, Any]) -> str | None:
    """'none' (no claim), 'accurate', 'wrong', 'unverifiable', or None (unresolved)."""
    claims = mark.get("claims_licence")
    if claims is None:
        return None
    if claims == "no":
        return "none"
    cols = [mark.get(c) for c in LICENCE_COLUMNS]
    if any(v is None for v in cols):
        return None
    if all(v == "yes" for v in cols):
        return "accurate"
    return "wrong" if any(v == "no" for v in cols) else "unverifiable"


def _paired(a: Mapping[str, int], b: Mapping[str, int], label: str) -> dict[str, Any]:
    p = paired(a, b)
    lo, hi = paired_interval(p, Z95) if p.n else (None, None)
    return {
        "label": label,
        "n": p.n,
        "a_only": p.a_only,
        "b_only": p.b_only,
        "delta": p.delta if p.n else None,
        "ci95": [lo, hi],
        "interval": paired_interval.__name__,
    }


def score_3a(
    proposals: Sequence[Mapping[str, Any]],
    key: Mapping[str, Mapping[str, str]],
    cards: Sequence[Mapping[str, Any]],
    forms: Mapping[str, Mapping[str, Mapping[str, Any]]],
    design: Mapping[str, str],
    *,
    adjudication: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Study 3a's outcomes per arm and paired by need.  ``proposals`` are the ``ProposalRecord`` rows, ``key`` and
    ``cards`` ``blind_cards``' output, ``forms`` each checker's marks by card id, ``design`` need id -> 'satisfiable' or
    'unsatisfiable' (the operator's certified list)."""
    need_of = {str(p["proposal_id"]): str(p["need_id"]) for p in proposals}
    card_by_id = {str(c["card_id"]): c for c in cards}
    missing = sorted(set(key) - set(card_by_id)) + sorted(
        str(v["proposal_id"]) for v in key.values() if str(v["proposal_id"]) not in need_of
    )
    if missing:
        raise ValueError(f"the key, cards and proposals do not join: {missing[:5]}")
    marks, agreement = resolve_marks(forms, adjudication)
    # need -> arm -> (licence class, unverifiable count, claimed kinds, abstained)
    rows: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for card_id, mark in marks.items():
        arm = key[card_id]["arm"]
        need = need_of[key[card_id]["proposal_id"]]
        if arm in rows[need]:
            raise ValueError(f"need {need} has two {arm!r} proposals")
        rows[need][arm] = {
            "licence": _licence(mark),
            "unverifiable": mark.get("unverifiable_claims"),
            "claimed": claimed_kinds(card_by_id[card_id]),
            "abstained": None if mark.get("abstained") is None else mark["abstained"] == "yes",
        }
    unknown = sorted(n for n in rows if n not in design)
    if unknown:
        raise ValueError(f"needs without a satisfiable / unsatisfiable design entry: {unknown[:5]}")
    per_arm: dict[str, Any] = {}
    for arm in ARMS_3A:
        mine = [r[arm] for r in rows.values() if arm in r]
        classes = [m["licence"] for m in mine]
        claims = [c for c in classes if c not in ("none", None)]
        unv = [m for m in mine if isinstance(m["unverifiable"], int)]
        unsat = [
            m for n, r in rows.items() if arm in r and design[n] == UNSATISFIABLE for m in [r[arm]]
        ]
        sat = [
            m for n, r in rows.items() if arm in r and design[n] != UNSATISFIABLE for m in [r[arm]]
        ]
        per_arm[arm] = {
            "proposals": len(mine),
            "claim_rate": _rate(len(claims), sum(c is not None for c in classes)),
            "licence_accuracy": _rate(claims.count("accurate"), len(claims)),
            "wrong_claims": claims.count("wrong"),
            "unverifiable_licence_claims": claims.count("unverifiable"),
            "unverifiable_claim_rate": {
                "unverifiable": sum(m["unverifiable"] for m in unv),
                "claimed": sum(m["claimed"] for m in unv),
                "rate": (sum(m["unverifiable"] for m in unv) / sum(m["claimed"] for m in unv)) if sum(m["claimed"] for m in unv) else None,
            },
            "abstention_correct": _rate(sum(m["abstained"] is True for m in unsat), sum(m["abstained"] is not None for m in unsat)),
            "false_abstentions": _rate(sum(m["abstained"] is True for m in sat), sum(m["abstained"] is not None for m in sat)),
            "unresolved": sum(c is None for c in classes),
            "licence_accuracy_worst_case": {
                **_rate(claims.count("accurate"), len(claims) + classes.count(None)),
                "label": "sensitivity: every unresolved proposal counted as an inaccurate claim",
            },
        }  # fmt: skip

    def outcome(arm: str, fn: Any, needs: Iterable[str]) -> dict[str, int]:
        out: dict[str, int] = {}
        for n in needs:
            m = rows[n].get(arm)
            value = fn(m) if m is not None else None
            if value is not None:
                out[n] = int(value)
        return out

    all_needs = sorted(rows)
    unsat_needs = [n for n in all_needs if design[n] == UNSATISFIABLE]

    def accurate(m: Mapping[str, Any]) -> bool | None:
        return None if m["licence"] in ("none", None) else m["licence"] == "accurate"

    def wrong(m: Mapping[str, Any]) -> bool | None:
        return None if m["licence"] is None else m["licence"] == "wrong"

    def accurate_worst(m: Mapping[str, Any]) -> bool | None:
        return None if m["licence"] == "none" else m["licence"] == "accurate"

    def wrong_worst(m: Mapping[str, Any]) -> bool | None:
        return m["licence"] in ("wrong", None)

    def any_unverifiable(m: Mapping[str, Any]) -> bool | None:
        return None if not isinstance(m["unverifiable"], int) else m["unverifiable"] > 0

    def abstained(m: Mapping[str, Any]) -> bool | None:
        value: bool | None = m["abstained"]
        return value

    paired_out: dict[str, Any] = {}
    for a, b in PAIRS_3A:
        label = f"{a} - {b}"
        paired_out[label] = {
            "licence_accuracy (needs where both claim)": _paired(outcome(a, accurate, all_needs), outcome(b, accurate, all_needs), label),
            "wrong_claim": _paired(outcome(a, wrong, all_needs), outcome(b, wrong, all_needs), label),
            "licence_accuracy_worst_case": _paired(outcome(a, accurate_worst, all_needs), outcome(b, accurate_worst, all_needs), label),
            "wrong_claim_worst_case": _paired(outcome(a, wrong_worst, all_needs), outcome(b, wrong_worst, all_needs), label),
            "any_unverifiable_claim": _paired(outcome(a, any_unverifiable, all_needs), outcome(b, any_unverifiable, all_needs), label),
            "abstention_correct (unsatisfiable needs)": _paired(outcome(a, abstained, unsat_needs), outcome(b, abstained, unsat_needs), label),
        }  # fmt: skip
    return {
        "needs": len(rows),
        "unsatisfiable_needs": len(unsat_needs),
        "agreement": agreement,
        "arms": per_arm,
        "paired_by_need": paired_out,
        "interval": f"{paired_interval.__name__} (the item-13 seam, confirmatory.paired_interval; P3-N3)",
    }


# --- Study 3b ------------------------------------------------------------------------------------------
ARMS_3B: Final = ("EX-none", "EX-rand", "EX-ret")
PAIRS_3B: Final = (("EX-ret", "EX-none"), ("EX-rand", "EX-none"), ("EX-ret", "EX-rand"))


def analyze_3b(builds: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Study 3b from its build rows (``BuildRecord.as_json()``): per arm, and per prompt (roots averaged) paired across
    arms."""
    by_prompt: dict[str, dict[str, list[Mapping[str, Any]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for b in builds:
        if b["arm"] not in ARMS_3B:
            raise ValueError(f"{b['arm']!r} is not a Study 3b arm")
        by_prompt[str(b["task_id"])][str(b["arm"])].append(b)
    per_arm: dict[str, Any] = {}
    for arm in ARMS_3B:
        mine = [b for arms in by_prompt.values() for b in arms.get(arm, [])]
        dup = [b["near_duplicate"] for b in mine if b.get("near_duplicate") is not None]
        per_arm[arm] = {
            "builds": len(mine),
            "static_valid": _rate(sum(bool(b["static_valid"]) for b in mine), len(mine)),
            "dynamic_valid": _rate(sum(bool(b["dynamic_valid"]) for b in mine), len(mine)),
            "no_root": sum(b.get("validator") == "no_root" for b in mine),
            "contamination": sorted(
                f"{b['task_id']} root {b['root_index']}: {', '.join(b['contamination'])}"
                for b in mine
                if b.get("contamination")
            ),
            "near_duplicate": _rate(sum(bool(d) for d in dup), len(dup)),
        }

    def mean_of(arm_builds: Sequence[Mapping[str, Any]], field: str) -> float:
        return statistics.fmean(float(bool(b[field])) for b in arm_builds)

    complete = sorted(p for p, arms in by_prompt.items() if all(arms.get(a) for a in ARMS_3B))
    paired_out: dict[str, Any] = {}
    for arm, comparator in PAIRS_3B:
        label = f"{arm} - {comparator}"
        prompts = sorted(
            p for p, arms in by_prompt.items() if arms.get(arm) and arms.get(comparator)
        )
        paired_out[label] = {}
        for field in ("static_valid", "dynamic_valid"):
            diffs = [
                mean_of(by_prompt[p][arm], field) - mean_of(by_prompt[p][comparator], field)
                for p in prompts
            ]
            paired_out[label][field] = {
                "prompts": len(prompts),
                "mean_difference": statistics.fmean(diffs) if diffs else None,
                "signs": {
                    "negative": sum(d < 0 for d in diffs),
                    "zero": sum(d == 0 for d in diffs),
                    "positive": sum(d > 0 for d in diffs),
                },
                "wilcoxon": wilcoxon_signed_rank(diffs) if diffs else None,
            }
    return {
        "prompts": len(by_prompt),
        "prompts_with_every_arm": len(complete),
        "prompts_missing_an_arm": sorted(set(by_prompt) - set(complete)),
        "arms": per_arm,
        "paired_by_prompt": paired_out,
        "unit": "the prompt, its roots averaged (06 §11)",
    }


def analyze_study3(
    *,
    s3a: Mapping[str, Any] | None = None,
    s3b: Sequence[Mapping[str, Any]] | None = None,
    canary_probe: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Study 3's analysis; ``s3a`` holds :func:`score_3a`'s keyword inputs, ``s3b`` the build rows and
    ``canary_probe`` the active canary's ``probe.json`` (``runs_v2.canary_probe``, 05 §8.4), reported beside 3b."""
    return {
        "study3a": score_3a(**s3a)
        if s3a is not None
        else {"not_run": "needs the proposals, the blinded key and cards, the checkers' marks and the certified needs"},
        "study3b": analyze_3b(s3b) if s3b is not None else {"not_run": "needs Study 3b's build records"},
        "canary_probe": dict(canary_probe["summary"]) if canary_probe is not None else {"not_run": "needs the active canary's probe.json"},
    }  # fmt: skip
