"""Study 2's analysis (06 §2.1, §8.4, §13 Table 2; 01 Q2-H1 to Q2-H5; 04 §7): organisations of the construction agents,
apart from Study 1's ``analyze_stage3`` (the Prereg-2 readiness snapshot's P2-N2 to P2-N5 and P2-N7, 23 Oct).

Input: Study 2's version-1 records (``versions``: study S2; Study 1 and Study 3 records never enter) and the instance
manifest, which names each Study 2 task's base prompt, object count N and seed (frozen with the Study 2 task set, H1).
A record whose task the manifest lacks is refused, as is a record without DVC (not final).  Every number is recomputed
from the records; no model.

* **Per run:** DVC; tokens (every call's input and output), construction tokens, US$, worker-seconds, in-loop wall;
  OC2, AC, CM1 and CM2 from ``run_metrics``.
* **OC3** per organisation x N: tokens, US$ and worker-minutes per DVC-valid scene (the cell's totals over its DVC-valid
  runs; undefined without one) and successes per 1k tokens.
* **OC5 and Q2-H3:** slopes from N = 5 to N = 30 per organisation within each base prompt, on the seed-0 runs (the extra
  seeds exist at N = 30 only; design judgment), of DVC, tokens per run, input tokens per call and OC2, averaged over the
  prompts; and the slope of OC3 pooled over the prompts.  Q2-H3's reading: whether Fn and SC have the two steepest OC3
  slopes.
* **Q2-H2:** OC2 per instance for Hy, Hy-inv and Hi, the three paired differences and their sign counts.
* **Q2-H4:** at N = 5, SC against each decomposition (Hi-obj included): DVC per prompt (SC better, tie, worse), DVC
  rates and successes per 1k tokens.  SC is "at least as good" as a decomposition when neither its DVC count nor its
  successes per 1k tokens is lower.
* **Q2-H5:** at N = 30 on the seed-0 runs, each organisation's DVC, OC2 and OC3; Hy is "best" only when its DVC rate
  is strictly the highest.  Hi, Hy and Hy-inv are also shown over all their N = 30 seeds.
* **OC1** by D4's rule (``eval_v2/oc1.py``; settled 23 Oct), computed when the catalogue is given (static
  penetration's pair is recomputed from it), with each run's stored traces when a resolver is given (a stuck robot's
  blocker, a pusher); without them those parties are unattributed.  **Q2-H1**: per N = 30 instance, OC1-dynamic(Hi) -
  OC1-dynamic(Hy), every instance shown; a directional sentence only if every instance strictly agrees in sign (a tie
  blocks it; ties are counted).  The secondary line repeats it without the shadow gates.
* **Table 2** (06 §13): per organisation x N, with every instance: DVC, OC1 (static, dynamic and the no-shadow line),
  OC2, OC3, AC, CM1, CM2.
* **OC4** (MAST codes; ``eval_v2/oc4.py``): the deterministic MAST proxies per organisation x N on every run (the
  primary evidence), and, when the coders' and the annotator's forms are given (P2-N6), the coded MAST codes per source
  beside them with their pairwise kappa (agent-rated while the coders are agents).
* **The wall** (06 §3, §8.4; P2-N7): from the Study 2 burn-in's run attempts, max(100 min, the slowest organisation's
  p90 in-loop wall x 1.15).
  ``runs_v2.campaign.study2_wall`` computes it: one wall for the harness and the analysis (D9).

Study 2 has no campaign schedule yet (H1), so no Study 2 reopening or split block is applied; later Study 2 versions
are counted apart.
"""

from __future__ import annotations

import json
import statistics
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.eval_v2 import oc4
from scenelab.eval_v2.oc1 import NOT_APPLICABLE, Resolver, oc1_rates, oc1_run
from scenelab.eval_v2.run_metrics import run_metrics
from scenelab.eval_v2.stats import wilson
from scenelab.eval_v2.versions import PRIMARY, Slot, partition
from scenelab.runs_v2 import campaign
from scenelab.runs_v2.record import RunRecordV2

STUDY2: Final = "S2"
ORGS: Final = ("SC", "Fn", "Hi", "Hi-obj", "Hy", "Hy-inv")
DECOMPOSITIONS: Final = ORGS[1:]
N_SMALL: Final = 5
N_LARGE: Final = 30
H2_TRIO: Final = ("Hy", "Hy-inv", "Hi")
VERIFIER_ROLES: Final = frozenset({"ranker", "functional_critic", "critic"})
OC1_PENDING: Final = (
    "needs the catalogue (static penetration's pair is recomputed from it); not computed"
)
NO_MANIFEST: Final = "needs the Study 2 instance manifest (task -> base prompt, N, seed), frozen with the task set (H1)"
NO_VALID: Final = "no DVC-valid scene: cost per DVC-valid scene is undefined"


@dataclass(frozen=True, order=True)
class Instance:
    prompt: str
    n: int
    seed: int = 0

    @property
    def label(self) -> str:
        return f"{self.prompt} N={self.n} seed {self.seed}"


def load_instances(path: Path) -> dict[str, Instance]:
    """``{"instances": {task_id: {"prompt": ..., "n": 5 | 30, "seed": 0}}}``."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, Instance] = {}
    for task, v in (doc.get("instances") or {}).items():
        inst = Instance(str(v["prompt"]), int(v["n"]), int(v.get("seed", 0)))
        if inst.n not in (N_SMALL, N_LARGE) or inst.seed < 0:
            raise ValueError(f"{task}: N must be {N_SMALL} or {N_LARGE} and the seed at least 0")
        out[str(task)] = inst
    return out


def organisation(cell: str) -> str:
    org = cell.removeprefix("Q2-")
    if not cell.startswith("Q2-") or org not in ORGS:
        raise ValueError(f"{cell!r} is not a Study 2 organisation")
    return org


@dataclass(frozen=True)
class Run:
    org: str
    instance: Instance
    task_id: str
    run_id: str
    dvc: int
    input_tokens: int
    output_tokens: int
    construction_tokens: int
    calls: int
    usd: float
    worker_seconds: float
    wall_s: float
    metrics: Mapping[str, Any]  # run_metrics' row
    oc1: Mapping[str, Any] | None = None  # oc1.oc1_run's output; None without the catalogue
    oc4: Mapping[str, Any] = field(default_factory=dict)  # oc4.proxies' output

    def oc1_rate(self, key: str) -> float | None:
        value = (self.oc1 or {}).get(key) or {}
        rate: float | None = value.get("rate")
        return rate

    @property
    def tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    @property
    def input_per_call(self) -> float | None:
        return self.input_tokens / self.calls if self.calls else None

    @property
    def oc1_dynamic(self) -> float | None:
        return self.oc1_rate("dynamic")

    @property
    def oc2(self) -> float | None:
        rate: float | None = self.metrics["oc2"]["rate"]
        return rate


def _count(call: Mapping[str, Any], key: str) -> int:
    value = call.get(key)
    return value if isinstance(value, int) else 0


def runs_of(
    records: Sequence[RunRecordV2],
    instances: Mapping[str, Instance],
    *,
    catalogue: Catalogue | None = None,
    resolver_of: Callable[[RunRecordV2], Resolver | None] | None = None,
    object_owners: Mapping[str, Mapping[str, str]] | None = None,
) -> list[Run]:
    """``object_owners``: Hi-obj's frozen partition per task (default: one owner per object in id order)."""
    missing = sorted({r.task_id for r in records if r.task_id not in instances})
    if missing:
        raise ValueError(f"Study 2 tasks not in the instance manifest: {missing}")
    seen: set[tuple[str, str]] = set()
    out: list[Run] = []
    for r in records:
        org = organisation(r.cell)
        if r.dvc is None:
            raise ValueError(
                f"run {r.run_id} ({r.cell}, {r.task_id}) has no DVC: not a final record"
            )
        if (org, r.task_id) in seen:
            raise ValueError(f"{r.cell} has two runs on {r.task_id}")
        seen.add((org, r.task_id))
        out.append(
            Run(
                org=org,
                instance=instances[r.task_id],
                task_id=r.task_id,
                run_id=str(r.run_id),
                dvc=int(r.dvc.valid),
                input_tokens=sum(_count(c, "input_tokens") for c in r.calls),
                output_tokens=sum(_count(c, "output_tokens") for c in r.calls),
                construction_tokens=sum(
                    _count(c, "input_tokens") + _count(c, "output_tokens")
                    for c in r.calls
                    if c.get("role") not in VERIFIER_ROLES
                ),
                calls=len(r.calls),
                usd=float(Decimal(r.budget.usd)),
                worker_seconds=r.budget.worker_seconds,
                wall_s=r.budget.wall_s,
                metrics=run_metrics(r),
                oc1=oc1_run(
                    r,
                    org,
                    catalogue,
                    resolver=resolver_of(r) if resolver_of else None,
                    object_owners=(object_owners or {}).get(r.task_id),
                )
                if catalogue is not None
                else None,
                oc4=oc4.proxies(r),
            )
        )
    return sorted(out, key=lambda x: (ORGS.index(x.org), x.instance))


# --- the organisation metrics --------------------------------------------------------------------
def _rate(k: int, n: int) -> dict[str, Any]:
    return {"k": k, "n": n, "rate": k / n if n else None, "wilson95": list(wilson(k, n))}


def oc3(runs: Sequence[Run]) -> dict[str, Any]:
    """Cost per DVC-valid scene and successes per 1k tokens over ``runs`` (each run yields at most one scene)."""
    valid = sum(r.dvc for r in runs)
    tokens = sum(r.tokens for r in runs)
    usd = sum(r.usd for r in runs)
    out: dict[str, Any] = {
        "runs": len(runs),
        "valid": valid,
        "tokens": tokens,
        "usd": round(usd, 6),
        "successes_per_1k_tokens": valid / (tokens / 1000) if tokens else None,
    }
    if valid:
        out["tokens_per_valid"] = tokens / valid
        out["usd_per_valid"] = round(usd / valid, 6)
        out["worker_minutes_per_valid"] = sum(r.worker_seconds for r in runs) / 60 / valid
    else:
        out["per_valid"] = NO_VALID
    return out


def oc2_pooled(runs: Sequence[Run]) -> dict[str, Any]:
    children = sum(r.metrics["oc2"]["children"] for r in runs)
    misses = sum(r.metrics["oc2"]["misses"] for r in runs)
    return {
        "misses": misses,
        "children": children,
        "rate": misses / children if children else None,
        "unjudged": sum(r.metrics["oc2"]["unjudged"] for r in runs),
    }


def _shares(runs: Sequence[Run]) -> dict[str, Any]:
    """AC pooled over its judged findings; CM1 and CM2 pooled over their patches."""
    judged = sum(r.metrics["ac"]["judged"] for r in runs)
    correct = sum(r.metrics["ac"]["correct"] for r in runs)
    out: dict[str, Any] = {
        "ac": {"correct": correct, "judged": judged, "share": correct / judged if judged else None}
    }
    for key in ("cm1", "cm2"):
        n = sum(r.metrics["coupling"][f"n_{key}"] for r in runs)
        k = sum(
            (r.metrics["coupling"][key] or 0.0) * r.metrics["coupling"][f"n_{key}"] for r in runs
        )
        out[key] = {"share": k / n if n else None, "patches": n}
    return out


def _oc1_brief(r: Run) -> Any:
    if r.oc1 is None:
        return OC1_PENDING
    return {
        k: r.oc1[k]
        for k in (
            "static",
            "dynamic",
            "dynamic_no_shadow",
            "unattributed",
            "unpromoted_shadow_failures",
        )
    } | {"exploratory_prop_displacement": r.oc1["exploratory_prop_displacement"]["rate"]}


def _oc1_pooled(group: Sequence[Run]) -> Any:
    if any(r.oc1 is None for r in group):
        return {"static": OC1_PENDING, "dynamic": OC1_PENDING}
    rows = [r.oc1 for r in group if r.oc1 is not None]
    if group and group[0].org == "SC":
        return {"not_applicable": NOT_APPLICABLE, "eligible_any_grouping": {
            k: oc1_rates([x["eligible_any_grouping"] for x in rows], k) for k in ("static", "dynamic")}}  # fmt: skip
    return {
        "static": oc1_rates(rows, "static"),
        "dynamic": oc1_rates(rows, "dynamic"),
        "dynamic_no_shadow": oc1_rates(rows, "dynamic_no_shadow"),
        "eligible_any_grouping": {
            k: oc1_rates([x["eligible_any_grouping"] for x in rows], k)
            for k in ("static", "dynamic")
        },
        "unattributed": sum(x["unattributed"] for x in rows),
        "unpromoted_shadow_failures": sum(x["unpromoted_shadow_failures"] for x in rows),
        "exploratory_prop_displacement": oc1_rates(rows, "exploratory_prop_displacement"),
    }


def _instance_row(r: Run) -> dict[str, Any]:
    return {
        "instance": r.instance.label,
        "task_id": r.task_id,
        "run_id": r.run_id,
        "dvc": r.dvc,
        "oc1": _oc1_brief(r),
        "oc2": r.metrics["oc2"],
        "tokens": r.tokens,
        "construction_tokens": r.construction_tokens,
        "usd": r.usd,
        "worker_seconds": r.worker_seconds,
        "ac": r.metrics["ac"]["share"],
        "cm1": r.metrics["coupling"]["cm1"],
        "cm2": r.metrics["coupling"]["cm2"],
    }


def _by(runs: Iterable[Run], *keys: str) -> dict[tuple[Any, ...], list[Run]]:
    out: dict[tuple[Any, ...], list[Run]] = defaultdict(list)
    for r in runs:
        out[tuple(getattr(r, k) if k == "org" else getattr(r.instance, k) for k in keys)].append(r)
    return dict(out)


def table2(runs: Sequence[Run]) -> dict[str, Any]:
    """06 §13's Table 2: per organisation x N, with every instance."""
    rows: dict[str, Any] = {}
    for (org, n), group in sorted(
        _by(runs, "org", "n").items(), key=lambda kv: (ORGS.index(kv[0][0]), kv[0][1])
    ):
        rows[f"{org} N={n}"] = {
            "organisation": org,
            "n_objects": n,
            "runs": len(group),
            "dvc": _rate(sum(r.dvc for r in group), len(group)),
            "oc1": _oc1_pooled(group),
            "oc2": oc2_pooled(group),
            "oc3": oc3(group),
            **_shares(group),
            "instances": [_instance_row(r) for r in group],
        }  # fmt: skip
    return rows


# --- OC5 and Q2-H3 -------------------------------------------------------------------------------
SLOPE_METRICS: Final = ("dvc", "tokens", "input_per_call", "oc2", "oc1_dynamic")


def _slope(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else (b - a) / (N_LARGE - N_SMALL)


def _mean(values: Iterable[float | None]) -> float | None:
    kept = [v for v in values if v is not None]
    return statistics.fmean(kept) if kept else None


def oc5(runs: Sequence[Run]) -> dict[str, Any]:
    seed0 = [r for r in runs if r.instance.seed == 0]
    out: dict[str, Any] = {}
    for org in ORGS:
        mine = _by((r for r in seed0 if r.org == org), "prompt", "n")
        prompts = sorted({p for p, _ in mine})
        both = [p for p in prompts if (p, N_SMALL) in mine and (p, N_LARGE) in mine]
        if not both:
            out[org] = {"not_run": "no base prompt ran at both N = 5 and N = 30 (seed 0)"}
            continue
        per_prompt = {
            p: {
                m: _slope(getattr(mine[(p, N_SMALL)][0], m), getattr(mine[(p, N_LARGE)][0], m))
                for m in SLOPE_METRICS
            }
            for p in both
        }
        small = [mine[(p, N_SMALL)][0] for p in both]
        large = [mine[(p, N_LARGE)][0] for p in both]
        out[org] = {
            "prompts": both,
            "per_prompt": per_prompt,
            "mean": {m: _mean(v[m] for v in per_prompt.values()) for m in SLOPE_METRICS},
            "oc3_tokens_per_valid": _slope(
                oc3(small).get("tokens_per_valid"), oc3(large).get("tokens_per_valid")
            ),
        }
    return out


def q2_h3(slopes: Mapping[str, Any]) -> dict[str, Any]:
    """Q2-H3: tokens per DVC-valid scene rise fastest with N under Fn and SC (descriptive)."""
    ran = {o: v for o, v in slopes.items() if "not_run" not in v}
    oc3_slopes = {o: v["oc3_tokens_per_valid"] for o, v in ran.items()}
    undefined = sorted(o for o, s in oc3_slopes.items() if s is None)
    ranked = sorted(
        (o for o, s in oc3_slopes.items() if s is not None), key=lambda o: -oc3_slopes[o]
    )
    by_tokens = sorted(ran, key=lambda o: -(ran[o]["mean"]["tokens"] or 0.0))
    return {
        "oc3_slope": oc3_slopes,
        "steepest_first": ranked,
        "fn_and_sc_steepest": set(ranked[:2]) == {"Fn", "SC"} if not undefined and len(ranked) >= 2 else None,
        "undefined": (
            f"{undefined}: no DVC-valid scene at N = 5 or N = 30, so their OC3 slope is undefined"
            if undefined
            else None
        ),
        "tokens_per_run_steepest_first": by_tokens,
    }  # fmt: skip


# --- Q2-H1, Q2-H2, Q2-H4, Q2-H5 ------------------------------------------------------------------
def _signs(values: Iterable[float]) -> dict[str, int]:
    vs = list(values)
    return {
        "negative": sum(v < 0 for v in vs),
        "zero": sum(v == 0 for v in vs),
        "positive": sum(v > 0 for v in vs),
    }


def q2_h1_reading(diffs: Mapping[str, float]) -> dict[str, Any]:
    """Q2-H1's reading of OC1-dynamic(Hi) - OC1-dynamic(Hy) per N = 30 instance: every instance shown, and a directional
    sentence only if every instance strictly agrees in sign; a zero has no sign, so one tie blocks it (D4, settled 23
    Oct); the ties are counted (``signs["zero"]``)."""
    signs = _signs(diffs.values())
    if not diffs:
        sentence = None
    elif signs["positive"] == len(diffs):
        sentence = "Hi > Hy in every instance"
    elif signs["negative"] == len(diffs):
        sentence = "Hi < Hy in every instance"
    else:
        sentence = None
    return {
        "instances": dict(diffs),
        "signs": signs,
        "directional": sentence,
        "reading": sentence
        or "no directional sentence: the instances do not all agree in sign (a zero blocks it)",
    }


def q2_h1(runs: Sequence[Run]) -> dict[str, Any]:
    """Q2-H1, the single Study 2 primary estimate: OC1-dynamic(Hi) - OC1-dynamic(Hy) per N = 30 instance, and the
    labelled secondary line without the shadow gates."""
    large = _by((r for r in runs if r.instance.n == N_LARGE), "org", "prompt", "seed")
    pairs = sorted(
        (Instance(p, N_LARGE, s), large[(o, p, s)][0], large[("Hy", p, s)][0])
        for (o, p, s) in large
        if o == "Hi" and ("Hy", p, s) in large
    )
    if any(hi.oc1 is None or hy.oc1 is None for _, hi, hy in pairs):
        return {"not_run": OC1_PENDING, "pairs": [i.label for i, _, _ in pairs]}
    out: dict[str, Any] = {"pairs": len(pairs)}
    for key, label in (("dynamic", "primary"), ("dynamic_no_shadow", "secondary_no_shadow")):
        diffs: dict[str, float] = {}
        undefined = []
        for inst, hi, hy in pairs:
            a, b = hi.oc1_rate(key), hy.oc1_rate(key)
            if a is None or b is None:
                undefined.append(inst.label)
            else:
                diffs[inst.label] = a - b
        out[label] = q2_h1_reading(diffs) | {
            "undefined": undefined,
            "label": "OC1-dynamic(Hi) - OC1-dynamic(Hy)"
            + ("" if key == "dynamic" else ", without the shadow gates (secondary)"),
        }
    if out["primary"]["undefined"]:
        out["primary"]["directional"] = None
        out["primary"]["reading"] = "no directional sentence: an instance has no executed candidate"
    return out


def q2_h2(runs: Sequence[Run]) -> dict[str, Any]:
    """Q2-H2: invalidation misses Hy < Hy-inv ~ Hi (OC2), per instance where all three ran."""
    by_inst = _by((r for r in runs if r.org in H2_TRIO), "prompt", "n", "seed")
    rows: list[dict[str, Any]] = []
    diffs: dict[str, list[float]] = {"Hy - Hy-inv": [], "Hy - Hi": [], "Hy-inv - Hi": []}
    for (p, n, s), group in sorted(by_inst.items()):
        at = {r.org: r for r in group}
        if not all(o in at for o in H2_TRIO):
            continue
        vals = {o: at[o].oc2 for o in H2_TRIO}
        row: dict[str, Any] = {"instance": Instance(p, n, s).label, "oc2": vals}
        if any(v is None for v in vals.values()):
            row["undefined"] = "an organisation had no child with a true event and gate verdicts"
        else:
            d = {
                "Hy - Hy-inv": vals["Hy"] - vals["Hy-inv"],  # type: ignore[operator]
                "Hy - Hi": vals["Hy"] - vals["Hi"],  # type: ignore[operator]
                "Hy-inv - Hi": vals["Hy-inv"] - vals["Hi"],  # type: ignore[operator]
            }
            row["d"] = d
            for k, v in d.items():
                diffs[k].append(v)
        rows.append(row)
    return {
        "instances": rows,
        "signs": {k: _signs(v) for k, v in diffs.items()},
        "median": {k: statistics.median(v) if v else None for k, v in diffs.items()},
        "pooled": {o: oc2_pooled([r for r in runs if r.org == o]) for o in H2_TRIO},
    }


def q2_h4(runs: Sequence[Run]) -> dict[str, Any]:
    """Q2-H4: at N = 5, SC is at least as good as every decomposition, Hi-obj included (DVC, OC3)."""
    small = [r for r in runs if r.instance.n == N_SMALL and r.instance.seed == 0]
    sc = {r.instance.prompt: r for r in small if r.org == "SC"}
    out: dict[str, Any] = {}
    for d in DECOMPOSITIONS:
        dec = {r.instance.prompt: r for r in small if r.org == d}
        prompts = sorted(sc.keys() & dec.keys())
        if not prompts:
            out[d] = {"not_run": f"no N = 5 prompt ran under both SC and {d}"}
            continue
        sc_k, d_k = sum(sc[p].dvc for p in prompts), sum(dec[p].dvc for p in prompts)
        sc_spt = oc3([sc[p] for p in prompts])["successes_per_1k_tokens"]
        d_spt = oc3([dec[p] for p in prompts])["successes_per_1k_tokens"]
        out[d] = {
            "prompts": prompts,
            "dvc": {"SC": _rate(sc_k, len(prompts)), d: _rate(d_k, len(prompts))},
            "per_prompt": {
                "sc_better": sum(sc[p].dvc > dec[p].dvc for p in prompts),
                "tie": sum(sc[p].dvc == dec[p].dvc for p in prompts),
                "sc_worse": sum(sc[p].dvc < dec[p].dvc for p in prompts),
            },
            "successes_per_1k_tokens": {"SC": sc_spt, d: d_spt},
            "sc_at_least_as_good": sc_k >= d_k and (sc_spt or 0.0) >= (d_spt or 0.0),
        }
    compared = [v for v in out.values() if "not_run" not in v]
    return {
        "decompositions": out,
        "sc_at_least_as_good_as_every_decomposition": all(
            v["sc_at_least_as_good"] for v in compared
        )
        if compared and len(compared) == len(DECOMPOSITIONS)
        else None,
    }


def q2_h5(runs: Sequence[Run]) -> dict[str, Any]:
    """Q2-H5 (exploratory): Hy is best at N = 30 (seed 0, where every organisation ran)."""
    large = [r for r in runs if r.instance.n == N_LARGE]
    seed0 = [r for r in large if r.instance.seed == 0]
    per_org: dict[str, Any] = {}
    rates: dict[str, float] = {}
    for org in ORGS:
        mine = [r for r in seed0 if r.org == org]
        if not mine:
            continue
        k = sum(r.dvc for r in mine)
        rates[org] = k / len(mine)
        per_org[org] = {
            "dvc": _rate(k, len(mine)),
            "oc1": _oc1_pooled(mine),
            "oc2": oc2_pooled(mine),
            "oc3": oc3(mine),
        }
    extra = {
        org: _rate(sum(r.dvc for r in large if r.org == org), sum(r.org == org for r in large))
        for org in ("Hi", "Hy", "Hy-inv")
        if any(r.org == org for r in large)
    }
    return {
        "seed_0": per_org,
        "all_seeds": extra,
        "hy_best_on_dvc": ("Hy" in rates and len(rates) > 1)
        and all(rates["Hy"] > v for o, v in rates.items() if o != "Hy"),
    }


# --- OC4 (06 §12) ---------------------------------------------------------------------------------
NO_CODES: Final = "needs the FM and MAST codes (P2-N6; agent coders under DEC-31)"


def oc4_study2(
    runs: Sequence[Run], mast_codes: Mapping[str, Sequence[Mapping[str, str]]] | None
) -> dict[str, Any]:
    """OC4 per organisation x N: the MAST proxies on every run and, given the sources' unblinded forms (source ->
    rows), the coded codes beside them."""
    groups = sorted(_by(runs, "org", "n").items(), key=lambda kv: (ORGS.index(kv[0][0]), kv[0][1]))
    out: dict[str, Any] = {
        "proxies": {
            f"{org} N={n}": oc4.proxies_pooled([r.oc4 for r in g]) for (org, n), g in groups
        },
        "label": "the deterministic proxies are the primary evidence; coded codes are reported beside them",
    }
    if mast_codes is None:
        out["coded"] = {"not_run": NO_CODES}
        return out
    ids = {r.run_id for r in runs}
    codes = {src: oc4.read_codes(rows, src, ids) for src, rows in mast_codes.items()}
    out["coded"] = oc4.coded(
        [(r.run_id, f"{r.org} N={r.instance.n}", bool(r.dvc)) for r in runs], codes
    )
    return out


# --- the wall (06 §8.4) ----------------------------------------------------------------------------
def study2_wall(rows: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """The Study 2 in-loop wall from its burn-in's completed run attempts: max(100 min, the slowest organisation's p90
    in-loop wall x 1.15).  The walls are the ledger rows' ``in_loop_wall_s`` (the records' budgets: replays outside).
    The rule, quantile and rounding are ``campaign.study2_wall``'s (lane C's, which the harness sets the cap from):
    this only picks the Study 2 rows and names the organisations, so there is one wall (D9)."""
    walls: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        cell = str(r.get("cell") or "")
        if (
            r.get("type") == "attempt"
            and r.get("status") == "completed"
            and r.get("kind") == "run"
            and cell.startswith("Q2-")
            and r.get("in_loop_wall_s") is not None
        ):
            walls[f"Q2-{organisation(cell)}"].append(float(r["in_loop_wall_s"]))
    if not walls:
        return {
            "not_run": "no completed Study 2 run attempt with an in-loop wall in the burn-in rows"
        }
    wall = campaign.study2_wall(walls)
    p90 = {organisation(c): v or 0.0 for c, v in wall["run_wall_s_p90_by_org"].items()}
    return {
        "runs": {organisation(c): n for c, n in wall["runs_by_org"].items()},
        "p90_wall_s": p90,
        "slowest": max(p90, key=lambda o: p90[o]),
        "in_loop_wall_s": wall["study2_wall_s"],
        "rule": wall["rule"],
    }


# --- the entry point -------------------------------------------------------------------------------
def analyze_study2(
    records: Sequence[RunRecordV2],
    instances: Mapping[str, Instance] | None,
    *,
    study_versions: Mapping[str, Slot] | None = None,
    burn_in_rows: Iterable[Mapping[str, Any]] | None = None,
    catalogue: Catalogue | None = None,
    resolver_of: Callable[[RunRecordV2], Resolver | None] | None = None,
    object_owners: Mapping[str, Mapping[str, str]] | None = None,
    mast_codes: Mapping[str, Sequence[Mapping[str, str]]] | None = None,
) -> dict[str, Any]:
    """Study 2's analysis on its version-1 records; any other study's records are ignored.  OC1 needs ``catalogue``;
    ``resolver_of`` gives a run's trace resolver (``oc1.trace_resolver``) and ``object_owners`` Hi-obj's partition per
    task.  ``mast_codes``: OC4's coded part, each source's unblinded form rows (``rater_package.unblind``)."""
    by_version = partition(records, study_versions)
    primary = list(by_version.get((STUDY2, PRIMARY), []))
    later = {
        f"{s} v{v}": len(rs) for (s, v), rs in by_version.items() if s == STUDY2 and v != PRIMARY
    }
    wall = (
        study2_wall(burn_in_rows)
        if burn_in_rows is not None
        else {"not_run": "needs the Study 2 burn-in ledger's rows (06 §8.4)"}
    )
    if instances is None:
        return {
            "not_run": NO_MANIFEST,
            "records": len(primary),
            "later_versions": later,
            "wall": wall,
        }
    runs = runs_of(
        primary,
        instances,
        catalogue=catalogue,
        resolver_of=resolver_of,
        object_owners=object_owners,
    )
    slopes = oc5(runs)
    return {
        "primary": "Study 2's version 1",
        "records": len(primary),
        "later_versions": later,
        "table2": table2(runs),
        "oc1": {"rule": "D4 (docs/stage3/study2_design_proposals.md §1; settled 23 Oct)"}
        if catalogue is not None
        else {"not_run": OC1_PENDING},
        "oc4": oc4_study2(runs, mast_codes),
        "oc5": slopes,
        "q2_h1": q2_h1(runs),
        "q2_h2": q2_h2(runs),
        "q2_h3": q2_h3(slopes),
        "q2_h4": q2_h4(runs),
        "q2_h5": q2_h5(runs),
        "wall": wall,
    }  # fmt: skip
