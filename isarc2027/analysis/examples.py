"""Fixed-seed example picker (V3-A T3): ``data/derived/examples.json`` and ``data/derived/examples.md``.

Every example in the video and the paper comes from this list; nothing is hand-picked. The rule:

* ``EXAMPLES_SEED = "isarc27-examples-v1"``. ``sort_value(unit_id) = sha256(f"{EXAMPLES_SEED}:{unit_id}")``
  as hex; lowest first. ``unit_id`` is the record's ``run_id`` (Stage 3.1, site), the slot ``run_id``
  (pilot), or ``pilot-block-NN`` (P1, one unit per pilot block that has both an A and a D slot).
* A category is split into strata (``pass`` / ``fail`` by the record's ``status``; P1 by D's result). From
  each stratum the unit with the lowest ``sort_value`` that is not listed in ``REPLACEMENTS`` is picked. A
  listed unit is skipped only for a technical reason (R42 relaunches never matching the archived verdict, or
  a frame capture failure) and each skip is reported with its replacement. ``REPLACEMENTS`` is empty.
* Runs without any execution (MODEL_REFUSAL) and runs whose every execution has ``verification.error ==
  "build failed"`` (site i27-s2-w1) are drawn like any other run. ``has_execution`` and ``renderable`` say
  whether a scene exists (``renderable`` is false for both); they never filter the draw.
* Execution to show: a passed run shows ``selection.execution_index``, a failed run the last execution with
  ``purpose == "hazard"`` (null if none). E1 and E2 also give ``first_execution_index`` (0 when it exists).
  ``has_control`` is true when that execution has a ``verification.control_outcome_code``.
* An empty stratum is written ``{"n": 0, "pick": null, "note": "no <stratum> run among N"}``.

Categories (Video lane's V3-EXAMPLES.md; where it and the Lane A brief differ, the brief wins):

* ``P1`` pilot blocks with both an A and a D slot, strata by D's result (``d_accepted`` / ``d_failed``).
  ``P2`` is not drawn: the D run of P1's ``d_accepted`` pick.
* ``S1``..``S9`` Stage 3.1 capability 1..9 (9 cells each); ``T2``, ``T5``, ``T8`` site task s2 / s5 / s8
  (9 runs each); strata ``pass`` / ``fail``.
* ``E1`` Stage 3.1 passed cells with ``selection.execution_index > 0`` (stratum ``pass``); ``E2`` Stage 3.1
  and site runs with outcome BUDGET_EXHAUSTED and at least two hazard executions (stratum ``fail``);
  ``R1`` Stage 3.1 capability 8 (stratum ``pass``).
* ``R2`` ``R2_RUNS``: runs that verify_v3 passed although later checks found them wrong (stratum
  ``pass_but_wrong``). ``G1`` (title grid) is not drawn: it references the picks of P1 ``d_accepted``,
  S2 ``pass``, T5 ``pass`` and T8 ``pass``.

``category_pass_rate`` is passed / ``category_n`` and null for R2, E1 and E2 (every member passes or fails
by construction, so the rate says nothing). Cells are keyed ``c{cap:02d}/{task_kind}/{seed}`` (Stage 3.1) and
``{task_id}/{seed}`` (site). Output bytes are deterministic (sorted keys, indent 2, trailing newline).
"""

from __future__ import annotations

import csv
import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from analysis.execution import CLASSES, cell_runs, execution_outcome, load_records, run_key
from analysis.manifest import sha256_file

SCHEMA: Final = "examples/v1"
EXAMPLES_SEED: Final = "isarc27-examples-v1"

# Technical skips: {category, stratum, skipped_run_id, reason}. Only R42 relaunches that never matched the
# archived verdict, or a frame capture failure. For P1 the skipped id is the unit id (pilot-block-NN).
REPLACEMENTS: Final[tuple[dict[str, str], ...]] = ()

# Runs verify_v3 passed although later checks found them wrong: (cell key, reason). Source: Lane C's FACTS.md
# (review-2026-11-05/lane-c), section "补充": the three passing site i27-s2-w2 cells put the table and counter
# on the template's 8 cm platforms; the eight runs whose car started off the drawn lane (start x != 0, the
# lane is drawn at fixed world coordinates), and PLAN-v3 item 7 (the validator did not stop these).
R2_RUNS: Final[tuple[tuple[str, str], ...]] = (
    ("i27-s2-w2/11", "template_8cm_platforms"),
    ("i27-s2-w2/22", "template_8cm_platforms"),
    ("i27-s2-w2/33", "template_8cm_platforms"),
    ("c08/C/11", "car_off_lane"),
    ("c08/C/22", "car_off_lane"),
    ("c08/O2/11", "car_off_lane"),
    ("c09/C/11", "car_off_lane"),
    ("i27-s8-w1/22", "car_off_lane"),
    ("i27-s8-w1/33", "car_off_lane"),
    ("i27-s8-w2/11", "car_off_lane"),
    ("i27-s8-w3/11", "car_off_lane"),
)

# Categories without a meaningful rate (see the module docstring).
_NO_RATE: Final = frozenset({"R2", "E1", "E2"})
_STRATA_PASS_FAIL: Final = ("pass", "fail")

RULE: Final = (
    f"Seed name {EXAMPLES_SEED}. sort_value(unit_id) = sha256('{EXAMPLES_SEED}:' + unit_id) as hex; lowest first. "
    "unit_id is the run_id (Stage 3.1, site), the slot run_id (pilot), or pilot-block-NN (P1). In each stratum "
    "the pick is the unit with the lowest sort_value that is not listed in REPLACEMENTS; a replacement is "
    "only for a technical reason (R42 relaunches never matching the archived verdict, or a frame capture "
    "failure) and every skip is reported in 'skipped'. Runs without an execution (MODEL_REFUSAL) and runs "
    "whose every execution has verification.error 'build failed' (site i27-s2-w1) are drawn like any other "
    "run: has_execution is false when there is no execution, renderable is false in both cases. "
    "Execution shown: passed run -> selection.execution_index; failed run -> index of its last execution "
    "with purpose 'hazard' (null if none); E1 and E2 add first_execution_index (0 when it exists). "
    "has_control: that execution has a verification.control_outcome_code. Strata are pass / fail (record "
    "status; P1: d_accepted / d_failed by D's result; E1 pass, E2 fail, R1 pass, R2 pass_but_wrong). "
    "P2 follows P1/d_accepted (its D run) and G1 references P1 d_accepted, S2 pass, T5 pass and T8 pass; "
    "neither is drawn. category_pass_rate = passed / category_n, null for R2, E1 and E2 where it means "
    "nothing (E1 are passes by construction, E2 failures, R2 passes the validator should not have given). "
    "An empty stratum has n 0, pick null and a note. Cell keys: c{cap:02d}/{task_kind}/{seed} (Stage 3.1), "
    "{task_id}/{seed} (site)."
)


class ExamplesError(ValueError):
    """The example inputs are inconsistent with the picking rules."""


def sort_value(unit_id: str) -> str:
    """The draw order of one unit: sha256 of ``EXAMPLES_SEED:unit_id`` as hex (lowest first)."""
    return hashlib.sha256(f"{EXAMPLES_SEED}:{unit_id}".encode()).hexdigest()


# ---------- the execution to show ----------


def _passed(record: Mapping) -> bool:
    return execution_outcome(record) != "failed"


def shown_execution(record: Mapping) -> int | None:
    """Passed run: ``selection.execution_index``; failed run: its last ``hazard`` execution; else None."""
    executions = record["executions"]
    if record["status"] == "passed":  # not ``_passed``: a pass without a selected execution must raise below
        selection = record["selection"]
        if selection is None or selection.get("execution_index") is None:
            raise ExamplesError(f"run {record['run_id']}: passed without a selected execution")
        index = selection["execution_index"]
        if not 0 <= index < len(executions):
            raise ExamplesError(f"run {record['run_id']}: selected execution {index} of {len(executions)}")
        return index
    hazards = [i for i, e in enumerate(executions) if e["purpose"] == "hazard"]
    return hazards[-1] if hazards else None


def _build_failed(execution: Mapping) -> bool:
    return execution["verification"].get("error") == "build failed"


def is_renderable(record: Mapping) -> bool:
    """A scene was built: some execution exists and not every execution has error 'build failed'."""
    executions = record["executions"]
    return bool(executions) and not all(_build_failed(e) for e in executions)


def _run_pick(entry: Mapping, *, evolution: bool) -> dict:
    record = entry["record"]
    index = shown_execution(record)
    executions = record["executions"]
    pick = {
        "run_id": entry["run_id"],
        "cell": entry["cell"],
        "record": entry["record_path"],
        "record_sha256": entry["record_sha256"],
        "status": record["status"],
        "outcome_code": record["outcome_code"],
        "execution_index": index,
        "has_execution": bool(executions),
        "renderable": is_renderable(record),
        "has_control": index is not None
        and executions[index]["verification"].get("control_outcome_code") is not None,
        "reviewed_class": entry.get("reviewed_class"),
    }
    if evolution:
        pick["first_execution_index"] = 0 if executions else None
    return pick


# ---------- loading ----------


def _reviewed_class(classification: Mapping[str, str] | None, cell: Mapping, record: Mapping) -> str | None:
    if classification is None or _passed(record):
        return None
    reviewed = classification.get(cell["key"])
    if reviewed not in CLASSES:
        raise ExamplesError(f"cell {cell['key']}: reviewed class {reviewed!r} is missing or unknown")
    return reviewed


def _load_population(
    root: Path, directory: str, readout_path: str, matrix: str, classification: Mapping[str, str] | None = None
) -> list[dict]:
    """The population's entries; ``classification`` (Stage 3.1: cell key -> reviewed class) gives each failed
    cell its ``reviewed_class``, every other entry has ``None``."""
    readout = json.loads((root / readout_path).read_text(encoding="utf-8"))
    records = load_records(root / directory)
    entries = []
    try:
        pairs = cell_runs(readout, records)
    except ValueError as error:
        raise ExamplesError(f"{directory}: {error}") from None
    for cell, record in pairs:
        key = run_key(record, matrix)
        if matrix == "stage31" and key != cell["key"]:
            raise ExamplesError(f"{directory}: cell {cell['key']} vs record key {key}")
        rel = f"{directory}/{record['run_id']}.json"
        if not (root / rel).is_file():
            raise ExamplesError(f"{rel}: record file not found")
        entries.append(
            {
                "run_id": record["run_id"],
                "cell": key,
                "record_path": rel,
                "record_sha256": sha256_file(root / rel),
                "record": record,
                "reviewed_class": _reviewed_class(classification, cell, record),
            }
        )
    return entries


def _accepted(row: Mapping[str, str], block: int) -> bool:
    if row["accepted"] not in ("True", "False"):
        raise ExamplesError(f"pilot block {block}: accepted {row['accepted']!r}, expected 'True' or 'False'")
    return row["accepted"] == "True"


def load_blocks(path: Path) -> list[dict]:
    """Pilot blocks by block number; every block must have an A and a D slot."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    by_block: dict[int, dict[str, dict]] = {}
    for row in rows:
        slots = by_block.setdefault(int(row["block"]), {})
        if row["condition"] in slots:
            raise ExamplesError(f"pilot block {row['block']}: two {row['condition']} slots")
        slots[row["condition"]] = row
    blocks = []
    for block, slots in sorted(by_block.items()):
        if "A" not in slots or "D" not in slots:
            raise ExamplesError(f"pilot block {block}: needs an A and a D slot, has {sorted(slots)}")
        a, d = slots["A"], slots["D"]
        if (a["case_id"], a["seed"]) != (d["case_id"], d["seed"]):
            raise ExamplesError(f"pilot block {block}: A and D differ in case or seed")
        blocks.append(
            {
                "block": block,
                "unit_id": f"pilot-block-{block:02d}",
                "case_id": d["case_id"],
                "seed": int(d["seed"]),
                "a_run_id": a["run_id"],
                "d_run_id": d["run_id"],
                "a_accepted": _accepted(a, block),
                "d_accepted": _accepted(d, block),
                "d_status": d["status"],
            }
        )
    return blocks


# ---------- drawing ----------


def _check_replacements(replacements: Sequence[Mapping[str, str]]) -> None:
    seen = set()
    for r in replacements:
        if set(r) != {"category", "stratum", "skipped_run_id", "reason"} or not r["reason"]:
            raise ExamplesError(f"replacement {dict(r)}: needs category, stratum, skipped_run_id and a reason")
        key = (r["category"], r["stratum"], r["skipped_run_id"])
        if key in seen:
            raise ExamplesError(f"replacement {key} listed twice")
        seen.add(key)


def _draw(
    category: str, stratum: str, units: Sequence[tuple[str, object]], replacements: Sequence[Mapping[str, str]]
) -> tuple[tuple[str, str, object] | None, list[dict]]:
    """((unit_id, sort_value, payload) of the lowest sort_value not skipped, the skips before it).

    Every replacement of the stratum must be consumed: its unit is one the draw reaches before the pick.
    A non-empty stratum whose units are all skipped raises (there is nothing to replace them with)."""
    ids = {u for u, _ in units}
    skip = {
        r["skipped_run_id"]: r["reason"]
        for r in replacements
        if r["category"] == category and r["stratum"] == stratum
    }
    unknown = sorted(set(skip) - ids)
    if unknown:
        raise ExamplesError(f"{category}/{stratum}: replacement for {unknown}, not in the stratum")
    skipped: list[dict] = []
    for unit_id, payload in sorted(units, key=lambda u: (sort_value(u[0]), u[0])):
        if unit_id in skip:
            skipped.append({"skipped_run_id": unit_id, "reason": skip[unit_id], "replacement_run_id": None})
            continue
        unused = sorted(set(skip) - {k["skipped_run_id"] for k in skipped})
        if unused:
            raise ExamplesError(
                f"{category}/{stratum}: replacement for {unused} is not consumed "
                f"(the draw picks {unit_id} before reaching it)"
            )
        for s in skipped:
            s["replacement_run_id"] = unit_id
        return (unit_id, sort_value(unit_id), payload), skipped
    if units:
        raise ExamplesError(f"{category}/{stratum}: every one of the {len(units)} runs is replaced")
    return None, skipped


def _stratum(
    category: str,
    stratum: str,
    units: Sequence[tuple[str, object]],
    category_n: int,
    category_passed: int | None,
    replacements: Sequence[Mapping[str, str]],
    make_pick,
) -> dict:
    drawn, skipped = _draw(category, stratum, units, replacements)
    entry = {
        "category": category,
        "stratum": stratum,
        "n": len(units),
        "category_n": category_n,
        "category_passed": category_passed,
        "category_pass_rate": category_passed / category_n if category_passed is not None and category_n else None,
        "skipped": skipped,
        "pick": None,
    }
    if drawn is None:
        entry["note"] = f"no {stratum} run among {category_n}"
        return entry
    unit_id, value, payload = drawn
    entry["pick"] = make_pick(payload) | {"sort_value": value}
    return entry


def _pass_fail(
    category: str,
    entries: Sequence[Mapping],
    replacements: Sequence[Mapping[str, str]],
) -> list[dict]:
    passed = [e for e in entries if _passed(e["record"])]
    failed = [e for e in entries if not _passed(e["record"])]
    return [
        _stratum(
            category, name, [(e["run_id"], e) for e in group], len(entries), len(passed), replacements,
            lambda e: _run_pick(e, evolution=False),
        )
        for name, group in zip(_STRATA_PASS_FAIL, (passed, failed), strict=True)
    ]


def _block_pick(block: Mapping) -> dict:
    return {k: block[k] for k in ("unit_id", "block", "case_id", "seed", "a_run_id", "d_run_id", "a_accepted", "d_status")}


def _reference(stratum_entry: Mapping, label: str, run_id_key: str = "run_id") -> dict:
    pick = stratum_entry["pick"]
    if pick is None:
        raise ExamplesError(f"{label}: no pick, so the reference cannot be filled")
    return {
        "category": stratum_entry["category"],
        "stratum": stratum_entry["stratum"],
        "run_id": pick[run_id_key],
        "cell": pick.get("cell") or pick["unit_id"],
    }


def build_examples(
    stage31: Sequence[Mapping],
    site: Sequence[Mapping],
    blocks: Sequence[Mapping],
    replacements: Sequence[Mapping[str, str]] = REPLACEMENTS,
    r2_runs: Sequence[tuple[str, str]] = R2_RUNS,
) -> dict:
    """The examples document from the three populations (entries as made by ``_load_population`` and
    ``load_blocks``)."""
    _check_replacements(replacements)
    by_key: dict[str, Mapping] = {}
    for entry in [*stage31, *site]:
        if entry["cell"] in by_key:
            raise ExamplesError(f"duplicate cell key {entry['cell']}")
        by_key[entry["cell"]] = entry
    strata: list[dict] = []

    # P1: pilot blocks, by D's result.
    accepted = [b for b in blocks if b["d_accepted"]]
    failed = [b for b in blocks if not b["d_accepted"]]
    p1 = [
        _stratum("P1", name, [(b["unit_id"], b) for b in group], len(blocks), len(accepted), replacements, _block_pick)
        for name, group in (("d_accepted", accepted), ("d_failed", failed))
    ]
    strata += p1

    # S1..S9, T2, T5, T8, R1: the capability's runs split pass / fail.
    for cap in range(1, 10):
        strata += _pass_fail(f"S{cap}", [e for e in stage31 if e["record"]["capability"] == cap], replacements)
    for cap in (2, 5, 8):
        strata += _pass_fail(f"T{cap}", [e for e in site if e["record"]["capability"] == cap], replacements)
    cap8 = [e for e in stage31 if e["record"]["capability"] == 8]
    cap8_pass = [e for e in cap8 if _passed(e["record"])]
    strata.append(
        _stratum(
            "R1", "pass", [(e["run_id"], e) for e in cap8_pass], len(cap8), len(cap8_pass), replacements,
            lambda e: _run_pick(e, evolution=False),
        )
    )

    # E1: passed after evolution. E2: BUDGET_EXHAUSTED with at least two hazard executions.
    e1 = [e for e in stage31 if execution_outcome(e["record"]) == "after_evolution"]
    strata.append(
        _stratum(
            "E1", "pass", [(e["run_id"], e) for e in e1], len(e1), None, replacements,
            lambda e: _run_pick(e, evolution=True),
        )
    )
    e2 = [
        e
        for e in [*stage31, *site]
        if e["record"]["outcome_code"] == "BUDGET_EXHAUSTED"
        and sum(x["purpose"] == "hazard" for x in e["record"]["executions"]) >= 2
    ]
    strata.append(
        _stratum(
            "E2", "fail", [(e["run_id"], e) for e in e2], len(e2), None, replacements,
            lambda e: _run_pick(e, evolution=True),
        )
    )

    # R2: validated against the data, one draw over all.
    r2 = []
    reasons = {}
    for key, reason in r2_runs:
        entry = by_key.get(key)
        if entry is None:
            raise ExamplesError(f"R2: run {key} not found")
        if not _passed(entry["record"]):
            raise ExamplesError(f"R2: run {key} has status {entry['record']['status']!r}, not 'passed'")
        if key in reasons:
            raise ExamplesError(f"R2: run {key} listed twice")
        reasons[key] = reason
        r2.append((entry["run_id"], entry))
    r2_entry = _stratum(
        "R2", "pass_but_wrong", r2, len(r2), None, replacements,
        lambda e: _run_pick(e, evolution=False) | {"reason": reasons[e["cell"]]},
    )
    r2_entry["population"] = [
        {"cell": key, "run_id": by_key[key]["run_id"], "reason": reason} for key, reason in r2_runs
    ]
    strata.append(r2_entry)

    drawn_strata = {(s["category"], s["stratum"]) for s in strata}
    for r in replacements:
        if (r["category"], r["stratum"]) not in drawn_strata:
            raise ExamplesError(f"replacement {dict(r)}: no drawn stratum {r['category']}/{r['stratum']}")

    # P2 and G1 follow picks; nothing is drawn.
    by = {(s["category"], s["stratum"]): s for s in strata}
    d_ok = by[("P1", "d_accepted")]["pick"]
    if d_ok is None:
        raise ExamplesError("P2: P1 has no d_accepted pick to follow")
    strata.append(
        {
            "category": "P2",
            "stratum": "follows",
            "follows": "P1/d_accepted",
            "n": 1,
            "category_n": 1,
            "category_passed": None,
            "category_pass_rate": None,
            "skipped": [],
            "pick": {
                "run_id": d_ok["d_run_id"],
                "unit_id": d_ok["unit_id"],
                "block": d_ok["block"],
                "case_id": d_ok["case_id"],
                "seed": d_ok["seed"],
                "condition": "D",
            },
        }
    )
    refs = [
        {**_reference(by[("P1", "d_accepted")], "G1 P1", "d_run_id"), "slot": "P1_D"},
        {**_reference(by[("S2", "pass")], "G1 S2"), "slot": "S2_pass"},
        {**_reference(by[("T5", "pass")], "G1 T5"), "slot": "T5_pass"},
        {**_reference(by[("T8", "pass")], "G1 T8"), "slot": "T8_pass"},
    ]
    strata.append(
        {
            "category": "G1",
            "stratum": "references",
            "n": len(refs),
            "category_n": len(refs),
            "category_passed": None,
            "category_pass_rate": None,
            "skipped": [],
            "pick": None,
            "references": refs,
        }
    )

    ids = sorted({s["category"] for s in strata})
    return {
        "schema": SCHEMA,
        "seed_name": EXAMPLES_SEED,
        "rule": RULE,
        "replacements": [dict(r) for r in replacements],
        "categories": [
            {"category": cid, "strata": [s for s in strata if s["category"] == cid]} for cid in ids
        ],
    }


def examples_summary(root: Path) -> dict:
    """The examples document of the pinned data under ``root``."""
    classification = json.loads((root / "data/stage31/classification.json").read_text(encoding="utf-8"))
    return build_examples(
        _load_population(root, "data/stage31/records", "data/stage31/readout.json", "stage31", classification),
        _load_population(root, "data/site/records", "data/site/readout.json", "site"),
        load_blocks(root / "data/pilot_v1/slots.csv"),
    )


def examples_json(doc: Mapping) -> str:
    return json.dumps(doc, indent=2, sort_keys=True, allow_nan=False) + "\n"


def _cell(value: object) -> str:
    return "-" if value is None else str(value).replace("|", "\\|")


def examples_md(doc: Mapping) -> str:
    """A human table of every stratum and its pick."""
    lines = [
        f"# Examples ({doc['schema']}, seed `{doc['seed_name']}`)",
        "",
        doc["rule"],
        "",
        "| category | stratum | n | of | pick | exec | first | has exec | renderable | control | outcome | reviewed | sort value |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for cat in doc["categories"]:
        for s in cat["strata"]:
            pick = s["pick"]
            of = s["category_n"] if s["category_pass_rate"] is None else f"{s['category_passed']}/{s['category_n']}"
            if pick is None and "references" in s:
                what = ", ".join(f"{r['slot']}={r['cell']}" for r in s["references"])
                row = [what] + ["-"] * 8
            elif pick is None:
                row = [s["note"]] + ["-"] * 8
            elif "block" in pick and "a_run_id" in pick:
                row = [f"block {pick['block']:02d} {pick['case_id']}/{pick['seed']} A={pick['a_run_id']} D={pick['d_run_id']}"]
                row += ["-"] * 7 + [pick["sort_value"][:12]]
            elif "block" in pick:
                row = [f"D of block {pick['block']:02d} {pick['run_id']}"] + ["-"] * 8
            else:
                row = [
                    f"{pick['cell']} {pick['run_id']}",
                    _cell(pick["execution_index"]),
                    _cell(pick.get("first_execution_index")),
                    str(pick["has_execution"]).lower(),
                    str(pick["renderable"]).lower(),
                    str(pick["has_control"]).lower(),
                    _cell(pick["outcome_code"]),
                    _cell(pick.get("reviewed_class")),
                    pick["sort_value"][:12],
                ]
            lines.append(f"| {s['category']} | {s['stratum']} | {s['n']} | {of} | " + " | ".join(row) + " |")
    skipped = [(s["category"], s["stratum"], k) for c in doc["categories"] for s in c["strata"] for k in s["skipped"]]
    lines += ["", "## Skipped (technical replacements)", ""]
    if skipped:
        lines += [
            f"- {c}/{st}: {k['skipped_run_id']} -> {k['replacement_run_id']} ({k['reason']})" for c, st, k in skipped
        ]
    else:
        lines.append("None.")
    return "\n".join(lines) + "\n"
