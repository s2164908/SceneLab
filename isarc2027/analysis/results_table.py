"""The combined results table (``tab:stage31`` and ``tab:site`` in one ``table*``, Q20).

Two row blocks under one header: Stage 3.1 per capability with its total, then the construction
site per task with its total. The counts are those of ``capability_table_tex`` and ``site_table_tex``
(the same checked rows). Beside them the table has the rule-decided capabilities' own names
(``TABLE_NAMES``, used only here), who decides the verdict (``DECIDED_BY``), the passes per cell seed, and
the failures in two layers: the run-layer code of ``analysis.review_v1`` (search / generation) with, in
parentheses, the physical cause of those runs' last executions (``review_v1.physical_cause``) and, for a
Stage 3.1 run whose reviewed class (``data/stage31/classification.json``) is not ``honest``, that class
(``VFP`` verifier false positive, ``U`` unwinnable). A mixed-cause cell is written ``n CODE (k cause)``,
meaning k of the n runs had that cause. ``make_all``
renders it as the ``table_results`` block of ``overleaf/main.tex`` next to the two separate tables, and
writes the names and ``DECIDED_BY`` to ``data/derived/review_v1.json`` (``table_results_data``).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Final

from analysis.execution import CAPABILITY_NAMES, FailureClass, capability_rows, cell_runs, tex
from analysis.review_v1 import NO_EXECUTION, PASS_EVOLVED, PASS_FIRST, ReviewError, physical_cause, run_layer
from analysis.site import PHRASINGS, SEEDS, SITE_TASKS, site_task_rows

# Row names of this table only (``CAPABILITY_NAMES`` and ``SITE_TASKS`` keep the old names for the other
# tables and the derived JSON). The rule-decided capabilities say so (Lane B, CHANGES-v3 row P2).
TABLE_NAMES: Final = {
    "stage31": {
        **CAPABILITY_NAMES,
        5: "Stop before declared edge",
        6: "Stop at declared shoreline",
        7: "Refuse declared water",
        8: "Stop for declared crossing",
        9: "Obstacle stop or swept-path avoidance",
    },
    "site": {**SITE_TASKS, 8: "Haul road: stop for declared crossing"},
}
# Who decides the verdict, per capability (Lane C FACTS Q1): ``phys`` the PhysX outcome decides; ``rule`` a
# stop or refusal is decided by a rule on declared hazard geometry, braking then simulated.
DECIDED_BY: Final = {
    "stage31": {1: "phys", 2: "phys", 3: "phys", 4: "phys", 5: "rule", 6: "rule", 7: "rule", 8: "rule", 9: "rule"},
    "site": {2: "phys", 5: "rule", 8: "rule"},
}

# Run-layer code -> abbreviation (a ``SAFETY_VIOLATION_<x>`` outcome is SV whatever <x>).
_RUN_ABBREVIATIONS: Final = {
    "SEARCH_EXHAUSTED_EXECUTIONS": "BE",
    "GEN_INVALID_OUTPUT": "MR",
    "GEN_COMPILE_SAMPLE_REJECTED": "MR",
    "GEN_NO_MAJORITY": "MR",
    "CAPABILITY_UNREACHABLE": "UC",
    "REPLAY_LOST": "RL",
}
_SAFETY_PREFIX: Final = "SAFETY_VIOLATION_"
# Physical cause -> label in the parentheses; a run without an execution gets none.
_CAUSE_LABELS: Final = {
    "FELL_AFTER_HURDLE_CONTACT": "fell",
    "FELL": "fell",
    "NO_GRASP": "no grasp",
    "NOT_RELEASED": "not released",
    "PLACEMENT_FAILED": "place",
    "UNINTENDED_CONTACT": "contact",
    "OBLIGATION_UNMEASURED": "obligation",
    "FORCED_ENTRY_BUOYANCY_MISMATCH": "buoyancy",
    "WATER_ENTRY": "water entry",
    "BUILD_FAILED": "build",
}
# Reviewed failure class -> abbreviation in the parentheses; ``honest`` adds nothing.
_CLASS_LABELS: Final = {"honest": None, "verifier_false_positive": "VFP", "unwinnable": "U"}
_COLUMNS: Final = 8
# Layout: the Failures column wraps (a p column) and the other columns are tight (\footnotesize, 3 pt column
# gaps, two-line heads for First pass and After evolution), so the two-layer strings fit the page width.
_TABCOLSEP_PT: Final = 3
_FAILURES_WIDTH: Final = r"0.33\textwidth"


def table_results_data() -> dict:
    """The row names and ``Decided by`` values of the table, for ``data/derived/review_v1.json``."""
    return {
        matrix: {
            str(cap): {"name": name, "decided_by": DECIDED_BY[matrix][cap]} for cap, name in TABLE_NAMES[matrix].items()
        }
        for matrix in TABLE_NAMES
    }


def _abbreviation(code: str, run_id: str) -> str:
    if code.startswith(_SAFETY_PREFIX):
        return "SV"
    if code not in _RUN_ABBREVIATIONS:
        raise ReviewError(f"run {run_id}: run-layer code {code!r} has no abbreviation in the results table")
    return _RUN_ABBREVIATIONS[code]


def layered_failures(
    records: Sequence[Mapping], with_causes: bool = True, reviewed: Mapping[str, str] | None = None
) -> str:
    """The failures of non-passing ``records`` in two layers, e.g. ``5 SV (water entry, VFP), 1 MR``: per
    run-layer abbreviation its count and, in parentheses, the physical causes of those runs' last executions
    (the cause alone when every run of the code has the same one, else ``n cause`` for each; runs without an
    execution add nothing) and then their reviewed classes (``reviewed``: run_id -> class; ``honest`` adds
    nothing, any other class is shown like a cause: alone when every run of the code has it, else
    ``n VFP``). Codes by count (descending) then abbreviation, causes and classes likewise; ``---`` for none.
    ``with_causes=False`` leaves the parentheses out (the totals rows, which would not fit the page otherwise).
    Raises ``ReviewError`` for a passing run or a code, cause or class the table has no label for."""
    runs: dict[str, list[tuple[str | None, str | None]]] = {}
    for record in records:
        code = run_layer(record)
        if code in (PASS_FIRST, PASS_EVOLVED):
            raise ReviewError(f"run {record['run_id']}: a passing run among the failures")
        cause = physical_cause(record)
        if cause != NO_EXECUTION and cause not in _CAUSE_LABELS:
            raise ReviewError(f"run {record['run_id']}: physical cause {cause!r} has no label in the results table")
        reviewed_class = (reviewed or {}).get(record["run_id"], "honest")
        if reviewed_class not in _CLASS_LABELS:
            raise ReviewError(f"run {record['run_id']}: reviewed class {reviewed_class!r} has no label in the table")
        runs.setdefault(_abbreviation(code, record["run_id"]), []).append(
            (_CAUSE_LABELS.get(cause), _CLASS_LABELS[reviewed_class])
        )
    parts = []
    for abbreviation, found in sorted(runs.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        details = []
        for index in (0, 1):
            counts = Counter(f[index] for f in found if f[index])
            shown = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
            if len(shown) == 1 and shown[0][1] == len(found):
                details.append(shown[0][0])
            else:
                details += [f"{n} {label}" for label, n in shown]
        detail = f" ({', '.join(details)})" if details and with_causes else ""
        parts.append(f"{len(found)} {abbreviation}{detail}")
    return ", ".join(parts) if parts else "---"


def _seeds_text(passes: Mapping[int, int], seeds: Sequence[int]) -> str:
    return "/".join(str(passes[s]) for s in seeds)


def _row(label: str, decided_by: str, d: Mapping, per_seed: str, failures: str) -> str:
    cells = [decided_by, f"{d['pass']}/{d['total']}", per_seed, d["first_pass"], d["after_evolution"], d["failed"], failures]
    return f"{label} & " + " & ".join(str(c) for c in cells) + " \\\\"


def _block_title(text: str) -> str:
    return rf"\multicolumn{{{_COLUMNS}}}{{@{{}}l}}{{\emph{{{text}}}}} \\"


def _stage31_design(readout: Mapping) -> tuple[list[str], int]:
    """(task sets in cell order, number of seeds) of the Stage 3.1 cells (keys ``cNN/<set>/<seed>``)."""
    sets = list(dict.fromkeys(c["key"].split("/")[1] for c in readout["cells"]))
    seeds = {c["seed"] for c in readout["cells"]}
    return sets, len(seeds)


def _per_seed_and_failures(
    pairs: Sequence[tuple[Mapping, Mapping]],
    seeds: Sequence[int],
    with_causes: bool = True,
    classification: Mapping[str, str] | None = None,
) -> tuple[str, str]:
    """(``a/b/c`` passes per seed, the two-layer failure text) of the cells in ``pairs``; ``classification``
    (cell key -> reviewed class, Stage 3.1 only) adds the reviewed classes of the failed cells."""
    unknown = sorted({c["seed"] for c, _ in pairs} - set(seeds))
    if unknown:
        raise ValueError(f"cells with seeds {unknown} outside the table's seeds {list(seeds)}")
    passes = {s: sum(c["verdict"] == "pass" for c, _ in pairs if c["seed"] == s) for s in seeds}
    failed = [(c, r) for c, r in pairs if c["verdict"] != "pass"]
    reviewed = None
    if classification is not None:
        reviewed = {r["run_id"]: classification[c["key"]] for c, r in failed}
    return _seeds_text(passes, seeds), layered_failures([r for _, r in failed], with_causes, reviewed)


def results_table_tex(
    s31_readout: Mapping,
    s31_records: Sequence[dict],
    classification: Mapping[str, FailureClass],
    site_readout: Mapping,
    site_records: Sequence[Mapping],
    site_fidelity: Mapping[str, Sequence[Sequence[str]]] | None = None,
) -> str:
    """The combined table; raises like the two separate tables do (``ValueError`` / ``SiteTableError``)."""
    s31_rows, s31_total = capability_rows(s31_readout, s31_records, classification)
    site_rows, site_total = site_task_rows(site_readout, site_records, site_fidelity)
    sets, n_seeds = _stage31_design(s31_readout)
    seeds = sorted({c["seed"] for c in s31_readout["cells"]})
    if seeds != list(SEEDS):
        raise ValueError(f"Stage 3.1 seeds {seeds} differ from the site's {list(SEEDS)}")
    s31_pairs = cell_runs(s31_readout, s31_records)
    site_pairs = cell_runs(site_readout, site_records)

    def body(matrix: str, rows: Mapping[int, Mapping], pairs: Sequence[tuple[Mapping, Mapping]]) -> str:
        lines = []
        for cap, d in rows.items():
            per_seed, failures = _per_seed_and_failures(
                [p for p in pairs if p[0]["capability"] == cap],
                seeds,
                classification=classification if matrix == "stage31" else None,
            )
            label = tex(f"{cap} {TABLE_NAMES[matrix][cap]}")
            lines.append(_row(label, DECIDED_BY[matrix][cap], d, per_seed, failures))
        return "\n".join(lines)

    def total(d: Mapping, pairs: Sequence[tuple[Mapping, Mapping]]) -> str:
        return _row("Total", "", d, *_per_seed_and_failures(pairs, seeds, with_causes=False))

    s31_title = f"Stage 3.1 ({len(sets)} task sets $\\times$ {n_seeds} seeds)"
    site_title = f"Construction site ({len(PHRASINGS)} phrasings $\\times$ {len(SEEDS)} seeds)"
    seed_list = "/".join(str(s) for s in seeds)
    return rf"""\begin{{table*}}[t]
\centering
\footnotesize
\setlength{{\tabcolsep}}{{{_TABCOLSEP_PT}pt}}
\caption{{Results per capability, verdicts recomputed from raw evidence. Dec.: phys, the PhysX outcome decides; rule, a stop or refusal follows a rule on declared hazard geometry, braking simulated. Seeds: passes with cell seeds {seed_list}. First pass / after evolution: the passing candidate was the first executed / a later, evolved one. Failures: run-level code (BE no candidate passed within \PhysMaxExecutions{{}} executions; MR the model's reply failed the typed checks; UC unsupported capability (here the reach check); SV safety violation; RL the replay lost the verdict), the failed check of the runs' last executions in parentheses (VFP: reviewed as a verifier false positive; U: unwinnable).}}
\label{{tab:stage31}}
\label{{tab:site}}
\begin{{tabular}}{{llrrrrrp{{{_FAILURES_WIDTH}}}}}
\toprule
Capability & Dec. & Passed & Seeds & \shortstack[r]{{First\\pass}} & \shortstack[r]{{After\\evolution}} & Failed & Failures \\
\midrule
{_block_title(s31_title)}
{body("stage31", s31_rows, s31_pairs)}
\midrule
{total(s31_total, s31_pairs)}
\midrule
{_block_title(site_title)}
{body("site", site_rows, site_pairs)}
\midrule
{total(site_total, site_pairs)}
\bottomrule
\end{{tabular}}
\end{{table*}}
"""
