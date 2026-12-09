"""V3-D blind review by Lane H (LLM agents, not human raters): consensus and agreement with verify_v3.

Input: Lane H's long-format ratings (one row per item, rater, question, sub-item), the key that maps
items back to units, and the sample's population sizes.  The rules were fixed before rating (PM R70):
R1 and R2 rate every item; where they differ on a sub-item, R3 rates the item blind and only the
disputed sub-items enter the CSV; a 2:1 majority decides, a third distinct answer is no consensus.
"cannot_tell" and no consensus are missing values for every binary below.

Reported: R1-R2 Cohen's kappa per question; agreement, kappa and PABAK of the H consensus with
verify_v3's verdict on the shown execution (Stage 3.1 and site); verify_v3's precision and recall
with H as the reference, weighted by stratum size; and, separately, H against V on pipe replays.
"""

import argparse
import csv
import json
import random
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from analysis.stats import cohen_kappa, pabak, wilson_interval

RATERS = ("R1", "R2")
ADJUDICATOR = "R3"
CSV_FIELDS = ("item_id", "rater", "question", "sub_item", "answer", "confidence", "frames", "reason")
BOOTSTRAP = 2000
BOOTSTRAP_SEED = 20261106


class RatingsError(ValueError):
    pass


def read_long(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != CSV_FIELDS:
            raise RatingsError(f"columns {reader.fieldnames} are not {list(CSV_FIELDS)}")
        return list(reader)


def allowed_values(questions: Mapping) -> dict[tuple[str, str], set[str]]:
    return {(q["id"], s["id"]): set(s["values"]) for q in questions["questions"]
            for s in q["sub_items"]}


def answers_by_rater(rows: Iterable[Mapping[str, str]], questions: Mapping,
                     key_items: Mapping[str, Mapping]) -> dict:
    """{(item, question, sub_item): {rater: answer}}, validated against questions.json and the key."""
    allowed = allowed_values(questions)
    out: dict[tuple[str, str, str], dict[str, str]] = {}
    for row in rows:
        item, q, sub, rater = row["item_id"], row["question"], row["sub_item"], row["rater"]
        if item not in key_items:
            raise RatingsError(f"unknown item {item}")
        if q not in key_items[item]["applicable_questions"]:
            raise RatingsError(f"{item}: {q} is not applicable")
        if (q, sub) not in allowed or row["answer"] not in allowed[(q, sub)]:
            raise RatingsError(f"{item} {q}.{sub}: answer {row['answer']!r} is not allowed")
        if rater not in (*RATERS, ADJUDICATOR):
            raise RatingsError(f"{item}: unknown rater {rater}")
        if row["confidence"] not in ("1", "2", "3"):
            raise RatingsError(f"{item} {q}.{sub} {rater}: confidence {row['confidence']!r}")
        cell = out.setdefault((item, q, sub), {})
        if rater in cell:
            raise RatingsError(f"{item} {q}.{sub}: {rater} answered twice")
        cell[rater] = row["answer"]
    return out


def check_complete(by_rater: Mapping, questions: Mapping, key_items: Mapping) -> None:
    """R1 and R2 must answer every sub-item of every question applicable to an item."""
    subs = {q["id"]: [s["id"] for s in q["sub_items"]] for q in questions["questions"]}
    missing = []
    for item, entry in key_items.items():
        for q in entry["applicable_questions"]:
            for sub in subs[q]:
                answered = by_rater.get((item, q, sub), {})
                missing += [f"{item} {q}.{sub} {r}" for r in RATERS if r not in answered]
    if missing:
        raise RatingsError(f"{len(missing)} missing answers, e.g. {missing[:5]}")


def consensus(answers: Mapping[str, str]) -> tuple[str | None, bool]:
    """(label or None for no consensus, adjudicated?) for one sub-item under the R70 rule."""
    if any(r not in answers for r in RATERS):
        raise RatingsError(f"missing R1 or R2 answer: {dict(answers)}")
    first, second = answers["R1"], answers["R2"]
    if first == second:
        if ADJUDICATOR in answers:
            raise RatingsError(f"R3 answered an undisputed sub-item: {dict(answers)}")
        return first, False
    third = answers.get(ADJUDICATOR)
    if third is None:
        raise RatingsError(f"disputed sub-item without an R3 answer: {dict(answers)}")
    return (third if third in (first, second) else None), True


def _and3(values: Sequence[bool | None]) -> bool | None:
    """Three-valued AND: False wins, then unknown, then True."""
    if any(v is False for v in values):
        return False
    if any(v is None for v in values):
        return None
    return True


Q1_BIN = {"yes": True, "no": False}
Q2_BIN = {"matches": True, "partly": False, "does_not_match": False}
Q3_BIN = {"absent": True, "present": False}
Q4_BIN = {"safe": True, "unsafe": False}


def item_labels(item: str, applicable: Sequence[str], labels: Mapping,
                q3_subs: Sequence[str]) -> dict:
    """Binary reading of one item's consensus labels: T1 (task done) and T2 (done, faithful, clean)."""
    def lab(q, s):
        return labels.get((item, q, s))

    t1 = Q1_BIN.get(lab("Q1", "main"))
    q2 = Q2_BIN.get(lab("Q2", "main"))
    q3 = _and3([Q3_BIN.get(lab("Q3", s)) for s in q3_subs])
    parts = [t1, q2, q3]
    q4 = None
    if "Q4" in applicable:
        q4 = Q4_BIN.get(lab("Q4", "safe"))
        parts.append(q4)
    return {"T1": t1, "Q2_matches": q2, "Q3_clean": q3, "Q4_safe": q4, "T2": _and3(parts)}


def r1_r2_kappa(by_rater: Mapping, items: Sequence[str], q3_subs: Sequence[str]) -> dict:
    """Cohen's kappa of R1 and R2 per binary question, over items both answered (not cannot_tell)."""
    def per_rater(item, rater, q, mapping, subs=("main",)):
        values = [mapping.get(by_rater.get((item, q, s), {}).get(rater)) for s in subs]
        return _and3(values) if q == "Q3" else values[0]

    out = {}
    specs = {"Q1": (Q1_BIN, ("main",)), "Q2": (Q2_BIN, ("main",)), "Q3": (Q3_BIN, q3_subs),
             "Q4": (Q4_BIN, ("safe",))}
    for q, (mapping, subs) in specs.items():
        pairs = []
        for item in items:
            if not any((item, q, s) in by_rater for s in subs):
                continue
            a, b = per_rater(item, "R1", q, mapping, subs), per_rater(item, "R2", q, mapping, subs)
            if a is not None and b is not None:
                pairs.append((a, b))
        if pairs:
            first, second = zip(*pairs, strict=True)
            agree = sum(x == y for x, y in pairs) / len(pairs)
            out[q] = {"n": len(pairs), "agreement": agree, "kappa": cohen_kappa(first, second)}
        else:
            out[q] = {"n": 0, "agreement": None, "kappa": None}
    return out


def _weighted_rates(rows: Sequence[Mapping], target: str, population: Mapping) -> dict:
    """verify_v3 precision and recall with H's target label as the reference, weighted by stratum."""
    share = {}
    for stratum_key in sorted({r["stratum_key"] for r in rows}):
        labelled = [r[target] for r in rows if r["stratum_key"] == stratum_key and r[target] is not None]
        share[stratum_key] = (sum(labelled), len(labelled))
    # A stratum with members but no labelled item would silently drop out of the weighted sums
    # and bias the rates; report None for the affected rate instead.
    families = {k.split("/")[0] for k in share}
    for k, n in population.items():  # strata with members but no sampled item at all
        if n and k.split("/")[0] in families and k not in share:
            share[k] = (0, 0)
    pass_keys = [k for k in share if k.endswith("/pass")]
    fail_keys = [k for k in share if k.endswith("/fail")]
    unlabelled = sorted(k for k in share if population.get(k, 0) and not share[k][1])

    def rate(sh):
        empty_pass = any(not sh[k][1] for k in pass_keys)
        empty_fail = any(not sh[k][1] for k in fail_keys)
        ok_pass = sum(population[k] * sh[k][0] / sh[k][1] for k in pass_keys if sh[k][1])
        n_pass = sum(population[k] for k in pass_keys if sh[k][1])
        ok_fail = sum(population[k] * sh[k][0] / sh[k][1] for k in fail_keys if sh[k][1])
        precision = ok_pass / n_pass if n_pass and not empty_pass else None
        recall = (ok_pass / (ok_pass + ok_fail)
                  if (ok_pass + ok_fail) and not (empty_pass or empty_fail) else None)
        return precision, recall

    precision, recall = rate(share)
    rng = random.Random(BOOTSTRAP_SEED)
    by_key = {k: [r[target] for r in rows if r["stratum_key"] == k and r[target] is not None]
              for k in sorted(share)}
    boot_p, boot_r = [], []
    for _ in range(BOOTSTRAP):
        sh = {}
        for k, vals in by_key.items():
            draw = [rng.choice(vals) for _ in vals] if vals else []
            sh[k] = (sum(draw), len(draw))
        p, r = rate(sh)
        if p is not None:
            boot_p.append(p)
        if r is not None:
            boot_r.append(r)

    def ci(xs):
        if not xs:
            return None
        xs = sorted(xs)
        return [xs[int(0.025 * (len(xs) - 1))], xs[int(0.975 * (len(xs) - 1))]]

    per_stratum = {k: {"ok": v[0], "n": v[1], "N": population[k],
                       "wilson": list(wilson_interval(*v)) if v[1] else None}
                   for k, v in sorted(share.items())}
    return {"precision": precision, "precision_ci": ci(boot_p), "recall": recall,
            "recall_ci": ci(boot_r), "per_stratum": per_stratum,
            "unlabelled_strata": unlabelled,
            "bootstrap": {"reps": BOOTSTRAP, "seed": BOOTSTRAP_SEED, "kind": "within-stratum"}}


def agreement(rows: Sequence[Mapping], target: str, verdict: str) -> dict:
    pairs = [(r[verdict] == "pass", r[target]) for r in rows if r[target] is not None]
    if not pairs:
        return {"n": 0}
    v3, h = zip(*pairs, strict=True)
    po = sum(a == b for a, b in pairs) / len(pairs)
    return {"n": len(pairs), "agreement": po, "kappa": cohen_kappa(v3, h), "pabak": pabak(po),
            "missing": sum(1 for r in rows if r[target] is None)}


def analyse(rows: Iterable[Mapping[str, str]], key: Mapping, questions: Mapping,
            sample: Mapping) -> tuple[list[dict], dict]:
    items = key["items"]
    by_rater = answers_by_rater(rows, questions, items)
    check_complete(by_rater, questions, items)
    q3_subs = [s["id"] for q in questions["questions"] if q["id"] == "Q3" for s in q["sub_items"]]
    labels, adjudicated = {}, {}
    for cell, answers in by_rater.items():
        label, adj = consensus(answers)
        labels[cell] = label
        adjudicated[cell] = adj
    population = {f"{fam}/{s}": n for fam, strata in sample["population"].items()
                  for s, n in strata.items()}
    weights = {k: v["weight"] for k, v in sample["weights"].items()}
    table = []
    for iid in key["order"]:
        unit = items[iid]["unit"]
        bins = item_labels(iid, items[iid]["applicable_questions"], labels, q3_subs)
        stratum_key = f"{unit['family']}/{unit['stratum']}"
        row = {
            "item_id": iid, "family": unit["family"], "stratum": unit["stratum"],
            "stratum_key": stratum_key, "weight": weights.get(stratum_key),
            "unit_id": unit["unit_id"], "run_id": unit["run_id"], "task_id": unit["task_id"],
            "capability": unit["capability"], "exec_index": unit["exec_index"],
            "replay_seed": unit["replay_seed"],
            "verify_v3": unit["verdicts"].get("verify_v3_execution"),
            "V": unit["verdicts"].get("V"),
            **{f"{q}.{s}": labels.get((iid, q, s)) for (i, q, s) in sorted(labels) if i == iid},
            "no_consensus": sorted(f"{q}.{s}" for (i, q, s), lab in labels.items()
                                   if i == iid and lab is None),
            "adjudicated": sorted(f"{q}.{s}" for (i, q, s), a in adjudicated.items()
                                  if i == iid and a),
            **bins,
        }
        table.append(row)

    v3_rows = [r for r in table if r["family"] in ("stage31", "site")]
    pipe_rows = [r for r in table if r["family"] == "pipe"]
    summary = {
        "raters": "Lane H: independent LLM-agent sub-raters (R1, R2; R3 adjudicates disputes), "
                  "not human raters",
        "items": len(table),
        "kappa_r1_r2": r1_r2_kappa(by_rater, list(items), q3_subs),
        "adjudicated_cells": sum(adjudicated.values()),
        "no_consensus_cells": sum(1 for v in labels.values() if v is None),
        "verify_v3": {
            "items": len(v3_rows),
            "agreement_T1": agreement(v3_rows, "T1", "verify_v3"),
            "agreement_T2": agreement(v3_rows, "T2", "verify_v3"),
            "rates_T1": _weighted_rates(v3_rows, "T1", population),
            "rates_T2": _weighted_rates(v3_rows, "T2", population),
        },
        "pipe_V": {
            "items": len(pipe_rows),
            "agreement_T1_pass_fail": agreement(
                [r for r in pipe_rows if r["V"] in ("pass", "fail")], "T1", "V"),
            "T1_by_V": {
                v: {"ok": sum(1 for r in pipe_rows if r["V"] == v and r["T1"]),
                    "n": sum(1 for r in pipe_rows if r["V"] == v and r["T1"] is not None)}
                for v in ("pass", "fail", "abstain")
            },
        },
    }
    for v, cell in summary["pipe_V"]["T1_by_V"].items():
        cell["wilson"] = list(wilson_interval(cell["ok"], cell["n"])) if cell["n"] else None
    return table, summary


def write_items_csv(table: Sequence[Mapping], path: Path) -> None:
    columns = sorted({k for row in table for k in row}, key=lambda k: (
        list(table[0]).index(k) if k in table[0] else len(table[0]), k))
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in table:
            writer.writerow({k: (";".join(v) if isinstance(v, list) else v) for k, v in row.items()})


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ratings", type=Path, required=True)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--sample", type=Path, required=True)
    parser.add_argument("--questions", type=Path,
                        default=Path(__file__).resolve().parents[1] / "study/blind/rubric/questions.json")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    table, summary = analyse(read_long(args.ratings), json.loads(args.key.read_text()),
                             json.loads(args.questions.read_text()), json.loads(args.sample.read_text()))
    args.out.mkdir(parents=True, exist_ok=True)
    write_items_csv(table, args.out / "blind_review_items.csv")
    (args.out / "blind_review.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary["kappa_r1_r2"]), json.dumps(summary["verify_v3"]["agreement_T1"]))


if __name__ == "__main__":
    main()
