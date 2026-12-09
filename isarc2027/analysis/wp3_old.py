"""WP3 matrix of the 108 old runs (paper Table 3), before human adjudication (V4-A32, PM R288, R291): table V.

The analysis is the one frozen in ``WP3-analysis-v1.md`` (sections 2, 3.1, 3.2 item 2, 3.3 items 3 and 4, 3.4, 4.3 to 4.7,
5.3, 8) with its deviations D1-D12 (``WP3-analysis-DEVIATIONS.md``); D10 reads 4.6 and the parents, D11 says what "matched"
means for a known error, D12 says which runs source (a) of 3.3 item 3 holds and corrects one sentence of section 1.  Three judges, never merged: verify_v3 (the repository's old-run records), the augmented verifier
(verify_v3 plus the WP2 checks of ``eval_v4_check_ids_v2.json``, section 2: a run passes iff verify_v3 passes and no WP2
check id failed; a check that is not evaluable is not a failure) and eval_v4 v1.0 (Lane D's dev run, the whitelisted import
``data/v4/eval_v4_dev_v1_0/verdicts.json``, ``analysis/export_eval_v4_dev_verdicts.py``).

Rulings (Lane A, brief A32; each is a count rule, none changes a registration):

1. Unit (section 2): per run one execution, the one eval_v4 scored: the selected one, else the last hazard one (role
   ``selected``, ``final``, ``gen0``, recomputed from the record and checked against the import).  The verdict of a judge
   is its verdict on that execution, not the run's ``status`` (the example of section 2 is c04/O1/22: the selected
   execution verified PLACED, the run failed): verify_v3's is ``export_wp10_verdicts.compared_execution_verdict``; the
   reading by run status (WP10 deviation D2) is reported beside it as a sensitivity (it differs on that one run).
2. A run with no recorded execution (WP10 3.2 3b: the record has no execution, or its scored execution has no episode file;
   the import says which) is counted apart and is in no denominator, for any judge.  A run-level outcome code is not a
   verdict.  11 records have no execution and 3 runs of ``i27-s2-w1`` have no episode file; those 3 are known errors (8 cm
   platform), so a known-error group has ``no_recorded_execution`` runs beside its judged ones.
3. Known errors (3.2 item 2, assert 14 + 8 = 22 and disjoint, else ``Wp3OldError``): the 8 cm platform from
   ``data/site/laydown_platforms.json`` (an execution with a ``table`` or ``counter`` of ``size_m[1] == 0.08``, merged by
   run), and the off-carriageway runs of ``review_v1``'s ``off_carriageway_m`` (the ``safety.off_carriageway.outside``
   list).  Not in any miss-rate denominator (5.3).  Per judge: failed (any check), passed (a miss), not evaluable; and,
   after D11, matched / failed, unmatched: matched iff a failed check id of the run itself is in D11's list (8 cm platform:
   ``W2-SIZE``; off-carriageway: ``W2-LANE.start`` or ``S7@hazard``, exact ids, so ``S7@control`` does not count); no
   parent-relative rule; ``INFEASIBLE`` and the execution-layer codes are failed, unmatched; verify_v3 has no corresponding
   predicate, so its matched is 0 by construction; the augmented verifier's matched comes only from the WP2 ids above.  A bare
   ``S7`` (arm not named) on a known-error run is not read: ``Wp3OldError``.
4. False alarms (4.3, per C source, never merged; k = judged failed, n = judged, Wilson 95%): (a) the old runs without a known
   error, "no error found" (3.3 item 3: not "confirmed correct"), without the 5 c6 deck runs, which are source (b) (3.3
   item 4: ``classification.json`` ``verifier_false_positive``) and are never in (a) (D12: item 3 read literally includes
   them; that reading is the second line, "3.3 item 3 read literally", and has no macro).  A failed verdict on a run
   without a known error is a false alarm as registered, including a run whose robot failed its task; this is the
   registered measure, before human adjudication (3.4), and not necessarily a false alarm in fact: the failures of
   source (a) are broken down by failed check id.
5. eval_v4's ``not_evaluable`` (4.6, D10): ``overall`` ``n/a``, out of the denominator and counted apart, unless eval_v4
   identified the run as infeasible (4.7: a failure); the sensitivity (eval_v4 column only): runs whose
   ``execution_layer.status`` is ``not_evaluable`` read (i) out of the denominator, (ii) conservatively (a known error
   passes, a C run has no false alarm).  The augmented column has no not-evaluable outcome.  On the known errors the
   sensitivity carries its matched count (the same D11 rule on the run's failed ids; a run read as passing is not matched).
6. Section 4.7: eval_v4 judged infeasible is ``scene.infeasible.status`` infeasible (equal to a failed ``INFEASIBLE`` check,
   or ``counted_separately``), a failure like any other (in W matched only through a D11 id, so ``INFEASIBLE`` itself is
   unmatched; in C a false alarm); pipeline-declared is a record whose ``outcome_code`` names INFEASIBLE (the registered code
   is ``INFEASIBLE_FOR_ROBOT``; none of the old records has it).  A record that ended ``UNSUPPORTED_CAPABILITY`` with
   ``unreachable`` in its reason is not pipeline-declared (a different code); the counted ones are named apart, with whether
   eval_v4 judged them infeasible (review r1 m-3).

Everything raises ``Wp3OldError`` (``analysis.review_v1`` re-raises it as ``ReviewError``) rather than return a number outside
its rule.  Reals are rounded to 6 places.  The post-adjudication group (WP3 3.4) is a named slot with no values until
the 12/01 import exists (``analysis/export_wp10_expert.py``); then ``analysis.review_v1`` fills it with
``post_adjudication`` (A48, WP3 deviations D13, D15 and D16: no page adjudicated, WP10-expert-DEVIATIONS D8; table V4
and the TThreePost* macros).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from analysis.execution import run_key
from analysis.export_wp10_verdicts import ExportError as _ScoredError
from analysis.export_wp10_verdicts import compared_execution_verdict, scored_execution, status_verdict
from analysis.stats import wilson_interval
from analysis.wp1_eval_v4 import D10_CITE, _eval_verdict, identified_infeasible, listed, wp2_ids

SCHEMA: Final = "isarc27-wp3-old-runs/v1"
DIR: Final = "data/v4/eval_v4_dev_v1_0"
VERDICTS_FILE: Final = "verdicts.json"
VERDICTS_SCHEMA: Final = "isarc27-eval-v4-dev-verdicts/v1"
CHECK_IDS_FILE: Final = "v4/wp1_eval_v4/eval_v4_check_ids_v2.json"  # under data/ (the registration file, copied)
CHECK_IDS_SHA256: Final = "fbe02961ba375088fb7251b735167ec8df3d11b0cf68635e7729570a49c10c03"
LAYDOWN_FILE: Final = "data/site/laydown_platforms.json"
LAYDOWN_SCHEMA: Final = "laydown-platforms/v1"
CLASSIFICATION_FILE: Final = "data/stage31/classification.json"
EVAL_V4_SOURCE_SHA256: Final = "7f73178c54bf5785baf5ad3b4e0c8007fbe3e39c5693a6ecef4424e9dc06a46d"
WP3_ANALYSIS_SHA256: Final = "3c5a17cf99c32507bd11ec967daaf5c285c4c8cbbc4ea3e8f5ba8a9aeec2ab86"
DEVIATIONS_FILE: Final = "WP3-analysis-DEVIATIONS.md"
D11_BYTES: Final = 29217
D11_SHA256: Final = "0bf5d2d7566b2acda754559a94f7c37b8bc5742969592097cf6f272645c8bdcf"
D11_CITE: Final = (
    f"WP3 deviation D11 (entry D11 of {DEVIATIONS_FILE}, PM R291; the file through D11 has {D11_BYTES} bytes, "
    f"sha256 {D11_SHA256})"
)
D12_BYTES: Final = 34745
D12_SHA256: Final = "13c5580c9fdfa987e421b4283164728d86dda97dd3270e90738518f5de0c6ef6"
D12_CITE: Final = (
    f"WP3 deviation D12 (entry D12 of {DEVIATIONS_FILE}, PM R301, R302; the file through D12 has {D12_BYTES} bytes, "
    f"sha256 {D12_SHA256})"
)
PLATFORM_BODIES: Final = ("table", "counter")
PLATFORM_HEIGHT_M: Final = 0.08
EXPECTED_PLATFORM: Final = 14
EXPECTED_ROAD: Final = 8
EXPECTED_RUNS: Final = 108
DECK_LABEL: Final = "verifier_false_positive"
DECK_KEYS: Final = ("c06/O1/11", "c06/O1/22", "c06/O2/11", "c06/O2/22", "c06/O2/33")
# D11: the failed check ids that make a known error "matched" (exact ids; the arm suffix is part of the id)
MATCH_IDS: Final = {"platform": ("W2-SIZE",), "road": ("W2-LANE.start", "S7@hazard")}
SCOPES: Final = ("both", "platform", "road")
SCOPE_LABELS: Final = {"both": "both kinds", "platform": "8 cm platform", "road": "off the carriageway"}
# A36 (PM ruling): what WP3 3.3 item 4's expectation means for the augmented column; written only when verify_v3 fails every
# deck run (then the augmented verdict, verify_v3 passing and no WP2 check failing, cannot be a pass: ``verdicts``)
NOTE_DECK_AUGMENTED: Final = (
    "WP3 3.3 item 4 expected the augmented verifier not to false-alarm on the {n} deck runs by construction; but the "
    "augmented verifier is defined as verify_v3 passing and none of the added checks failing, and verify_v3 fails these "
    "{n}, so the augmented column cannot pass them: the expectation does not hold for the augmented column itself and is "
    "meaningful only for eval_v4 and the W2-WATER item; D12 records that actual and expected differ; no further deviation "
    "entry (PM R318).")
JUDGES: Final = ("verify_v3", "augmented", "eval_v4")
LABELS: Final = {"verify_v3": "verify_v3", "augmented": "augmented (verify_v3 + WP2 checks)", "eval_v4": "eval_v4 v1.0"}
SOURCES: Final = ("clean", "deck", "clean_with_deck")
SOURCE_LABELS: Final = {
    "clean": "(a) old runs without a known error: no error found (without the c6 deck runs)",
    "deck": "(b) the 5 c6 deck runs (verify_v3's known false positives)",
    "clean_with_deck": "WP3 3.3 item 3 read literally (the 5 deck runs included)",
}
DISJOINT_GROUPS: Final = ("known_errors", "clean", "deck", "no_execution")  # the counted runs, each once
SENSITIVITY_ROWS: Final = (
    ("execution_layer_out", "D10 (i): execution layer not evaluable, out of the denominator"),
    ("execution_layer_conservative", "D10 (ii): conservative"),
)
INFEASIBLE_ROWS: Final = (
    ("known_errors", "Known errors (both kinds)"), ("platform", "8 cm platform"), ("road", "off the carriageway"),
    ("clean", "C source (a)"), ("deck", "C source (b), the 5 deck runs"), ("no_execution", "records without an execution (apart)"),
)
EVAL_SENSITIVITY: Final = {"execution_layer_out": "execution_layer", "execution_layer_conservative": "execution_layer_conservative"}

LABEL: Final = "before human adjudication"
BY_CONSTRUCTION: Final = (
    "The augmented verifier and the independent checker detect these two kinds of error by construction if they detect "
    f"them (the same geometric rule, WP3 registration 3.2; deviation D11, sha256 {D11_SHA256}, the file through D11); "
    "this is not independent evidence"
)
# the two 8 cm platform runs that eval_v4 failed without a W2-SIZE result (review o1): the registration's by-construction
# reading did not happen there.  The wording clause is the PM's (R301): it is a statement about these two tasks.
UNMATCHED_PLATFORM_KEYS: Final = ("c02/O2/11", "c02/O2/33")
# The two unmatched runs' facts that the committed import does not carry (it holds failed check ids only) are in Lane D's per-run
# JSON of the dev run: ``DEV_RUNS_DIR/<run_id>__<role>__<exec_index>.json`` (sha256 = the import's ``json_sha256``).  The analysis
# reads only ``data/``; these two files were read by hand for the table note (review r1 m-1), and the note says so.
UNMATCHED_INFEASIBLE_STATUS: Final = "unknown"  # eval_v4's ``scene.infeasible.status`` of both (the import carries it)
DEV_RUNS_DIR: Final = "/mnt/cold/scenelab-isarc27/eval_v4/dev/v1.0/runs"
TEMPLATE_LEVEL_IDS: Final = ("W2-MINIMAL",)
C6_NOTE_PATH: Final = "/mnt/cold/scenelab-isarc27/eval_v4/r284/R284-wp6-c06-note-D.md"
C6_NOTE_SHA256: Final = "0b5ebdecc04b1b5e7f76da427e286331114aed8e92e6c8def5b27f5e7e2f729c"
# What section 4 of R284 says of ``W2-MINIMAL`` (of other batches: WP17, dev v1.2, the WP1 parent scenes): the causes are in the
# template's control design, listed by task family and by the pair item that fails: c6, c7, c8 and s8 each a pair item; for c5 and s5
# "individual seeds fail on ``built_scene``"; c9 is not listed.  Nothing else is attributed to R284.
R284_DESIGN_FAMILIES: Final = {
    "c6": "the condition flip (the bridge is on one side only)",
    "c7": "the control round changes the start (`changed_start`)",
    "c8": "the pedestrians differ (`pedestrians`)",
    "s8": "the pedestrians differ (`pedestrians`)",
}
R284_SEED_FAMILIES: Final = ("c5", "s5")
PIPELINE_INFEASIBLE: Final = "INFEASIBLE"  # a record whose outcome_code names it (the pipeline's INFEASIBLE_FOR_ROBOT)
UNSUPPORTED_CAPABILITY: Final = "UNSUPPORTED_CAPABILITY"
UNREACHABLE_REASON: Final = "unreachable"  # in the record's ``reason`` of the two old runs that ended UNSUPPORTED_CAPABILITY
WP6_REGISTRATION_FILE: Final = "WP6-rerun-v1.md"
WP6_REGISTRATION_SHA256: Final = "78e6f3aaf6312cbebb3c3e68b949b717e0ad083ae8fe7fbcf22b5e4b8467b9ff"  # as analysis/export_wp6.py pins it
SECTION_8: Final = (
    "WP3 section 8: eval_v4 and the WP2 checks were written after Lane D had seen the 108 old runs (it used them as its "
    "development set), so their results on these runs are not independent evidence; the independent evidence comes from "
    "the mutants and from the human reviewers (whose results are not reported: WP10-expert-DEVIATIONS D8)"
)
NO_ERROR_FOUND: Final = (
    "\"No error found\" is not \"confirmed correct\" (WP3 3.3 item 3 and section 8): a failed verdict on a run without "
    "a known error counts as a false alarm as registered, including a run whose robot failed its task, but it is not "
    "necessarily a false alarm in fact (table V2b breaks the failures of source (a) down by check)"
)
POST_ADJUDICATION: Final = {
    "status": "pending",
    "slot": "TThreePost*",
    "after": "the 12/01 import (WP3 3.4 after human adjudication with D13, D15, D16: nothing adjudicated; its counts "
             "come from the count table of WP3-analysis-DEVIATIONS D15 with the four counts of WP10-expert-DEVIATIONS D8)",
    "values": None,
}


# WP3 deviation D13 (PM R334 R4, R335, R336; appended 2026-11-20 00:52 AEDT): how section 3.4's post-adjudication
# version is reported, as D15 (PM R351; appended 10:18 AEDT) corrects its parents counts and readings (the C-class
# parents only, D2), and D16 (PM R374, R376, R377; appended 2026-11-23 06:26 AEDT) applies it to a review with no page
# adjudicated (WP10-expert-DEVIATIONS D8).  Implemented by ``post_adjudication`` (A48), so the file is pinned through
# D16 here; the prefixes through D13 and D15 are kept as named checks (D15's count table is read through D15's prefix,
# ``analysis.export_wp10_expert``).
D13_BYTES: Final = 46816
D13_SHA256: Final = "4f503e345a746765632aec98a5a925c60472dbb1b53593ab3f3628ac66531736"
D15_BYTES: Final = 54256
D15_SHA256: Final = "198ea9565f8e1069554e33fad75ba9537e695d1c29b5017ecdc8878349501414"
D16_BYTES: Final = 62279
D16_SHA256: Final = "26e5139fe377abdd6e18ccf2d3277bcfbbf3d1e8fdf0c0ec205cd2bce69ab064"
D13_CITE: Final = (
    f"WP3 deviation D13 as corrected by D15 (entries D13 and D15 of {DEVIATIONS_FILE}, PM R334, R335, R336, R351; the "
    f"file through D15 has {D15_BYTES} bytes, sha256 {D15_SHA256})"
)
D16_CITE: Final = (
    f"WP3 deviations D13 and D15 as D16 applies them (entries D13, D15 and D16 of {DEVIATIONS_FILE}, PM R334, R335, "
    f"R336, R351, R374, R376, R377; the file through D16 has {D16_BYTES} bytes, sha256 {D16_SHA256})"
)
VERSION_NOTE: Final = (
    "one version, the before-exclusion version, the only one WP10-expert-DEVIATIONS D8 builds; every version is "
    "unadjudicated, so the version D13 picks changes no number (D16)."
)
C04_O1_22: Final = "s31-1e0501491c8707e44ed3"  # c04/O1/22: a disagreement under WP3's reading, both-fail under WP10's (D2)
POST_SETS: Final = ("registered", "kept")
POST_SET_LABELS: Final = {
    "registered": "(i) registered: the disagreement runs not adjudicated (here every one: not sent, or sent and not "
                  "adjudicated) leave the denominators of source (a) and the C-class parents",
    "kept": "(ii) not registered; shown for comparison: the runs not adjudicated stay in place (so (ii) is table V's "
            "source (a) row and Table 2's C-class parents row)",
}
# D15 item 5: four sources of disagreement runs; only the first two can move (``MOVABLE``)
POST_SOURCES: Final = ("clean", "parents", "parents_known_base", "known_errors")
POST_SOURCE_LABELS: Final = {"clean": "source (a)", "parents": "C-class parents",
                             "parents_known_base": "known-error-base parents (D2)", "known_errors": "known-error old runs"}
MOVABLE: Final = ("clean", "parents")
# eval_v4 v1.0's overall in WP10's verdicts file, as Table 3 reads a verdict (WP10 3.2: infeasible_for_robot is not a
# pass; the exporter never writes it)
EVAL_V4_V1_0: Final = {"pass": "pass", "fail": "fail", "infeasible_for_robot": "fail", "not_evaluable": "not_evaluable"}
PARENT_RUN_ID: Final = "wp1-parent-{base}-s{seed}"  # the WP10 run id of a WP1 parent (study/wp10/anchors.py)
PARENTS_V1_0_V1_2: Final = (
    "The 8 parents' (seed 11, D9) eval_v4 overall verdicts are the same under v1.0 (WP10's layers) and v1.2 (Table 2's "
    "verdicts, used in this row): i27-s5-w1 and s31-c5 pass, the other 6 fail (WP3 deviation D15 (b), checked by "
    "Lane A)")


class Wp3OldError(ValueError):
    """The old-run inputs do not fit the registration, or a count is outside its rule."""


# ---------- small helpers ----------


def _r(value: float) -> float:
    return round(value, 6)


def _rate(k: int, n: int) -> dict:
    if n <= 0:
        return {"k": k, "n": n, "rate": None, "wilson95": None}
    return {"k": k, "n": n, "rate": _r(k / n), "wilson95": [_r(x) for x in wilson_interval(k, n)]}


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise Wp3OldError(f"cannot read {path.name} ({type(error).__name__})") from None


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise Wp3OldError(message)


# ---------- the inputs ----------


def load_verdicts(data: Path) -> dict:
    """The import of eval_v4 v1.0's dev verdicts, with its identity checked."""
    doc = _read_json(data / "v4/eval_v4_dev_v1_0" / VERDICTS_FILE)
    _need(doc.get("schema") == VERDICTS_SCHEMA, f"{VERDICTS_FILE}: schema is not {VERDICTS_SCHEMA}")
    _need(doc.get("eval_v4_version") == "1.0.0" and doc.get("eval_v4_source_sha256") == EVAL_V4_SOURCE_SHA256,
          f"{VERDICTS_FILE}: not the pinned eval_v4 1.0.0 dev run")
    _need(doc.get("check_ids_sha256") == CHECK_IDS_SHA256, f"{VERDICTS_FILE}: not the pinned check ids")
    d = doc.get("deviations") or {}
    _need((d.get("sha256"), d.get("bytes"), d.get("through")) == (D12_SHA256, D12_BYTES, "D12"),
          f"{VERDICTS_FILE}: the deviations pin is not the file through D12")
    _need(doc.get("wp3_analysis_sha256") == WP3_ANALYSIS_SHA256, f"{VERDICTS_FILE}: not the frozen WP3 registration")
    cross = doc.get("wp10_cross_check") or {}
    _need(cross.get("identical_except_version_fields") == cross.get("dev_results") == cross.get("in_both")
          and cross.get("only_in_dev") == 0, f"{VERDICTS_FILE}: the WP10 cross-check is not a full match")
    return doc


def load_wp2_ids(data: Path) -> frozenset[str]:
    """The ids of the WP2 checks (``wp2_membership`` of the check-ids file the verdicts import pins)."""
    path = data / CHECK_IDS_FILE
    try:
        raw = path.read_bytes()
    except OSError:
        raise Wp3OldError(f"cannot read {path.name}") from None
    _need(hashlib.sha256(raw).hexdigest() == CHECK_IDS_SHA256, f"{path.name}: not the pinned check ids file")
    try:
        membership = json.loads(raw)["wp2_membership"]
    except (ValueError, KeyError):
        raise Wp3OldError(f"{path.name}: no wp2_membership") from None
    ids = wp2_ids(membership)
    _need(bool(ids), f"{path.name}: no WP2 ids")
    return ids


def load_layers(data: Path) -> dict[str, str]:
    """The registered layer of each check id (``layers`` of the pinned check-ids file): the id without its arm suffix -> scene,
    execution or safety."""
    path = data / CHECK_IDS_FILE
    try:
        raw = path.read_bytes()
    except OSError:
        raise Wp3OldError(f"cannot read {path.name}") from None
    _need(hashlib.sha256(raw).hexdigest() == CHECK_IDS_SHA256, f"{path.name}: not the pinned check ids file")
    try:
        layers = json.loads(raw)["layers"]
        out = {i: layer for layer, ids in layers.items() for i in ids}
    except (ValueError, KeyError, AttributeError, TypeError):
        raise Wp3OldError(f"{path.name}: no layers") from None
    _need(bool(out), f"{path.name}: no layers")
    return out


def platform_runs(doc: Mapping, cell_keys: Mapping[str, str]) -> dict[str, str]:
    """The 8 cm platform known errors: run id -> cell key, from the laydown platforms file (``size_m[1] == 0.08`` of a
    ``table`` or ``counter``, merged by run); every listed run must be a counted run with the same key."""
    _need(doc.get("schema") == LAYDOWN_SCHEMA, f"laydown platforms: schema is not {LAYDOWN_SCHEMA}")
    out: dict[str, str] = {}
    for e in doc["executions"]:
        if any(
            e["bodies"].get(b) is not None and abs(e["bodies"][b]["size_m"][1] - PLATFORM_HEIGHT_M) < 1e-9
            for b in PLATFORM_BODIES
        ):
            _need(e["run_id"] in cell_keys, f"laydown platforms: {e['run_id']} is not a counted old run")
            _need(cell_keys[e["run_id"]] == e["key"], f"laydown platforms: {e['run_id']} has another cell key")
            out[e["run_id"]] = e["key"]
    return out


def platform_heights(doc: Mapping) -> dict[tuple[str, int], dict[str, float]]:
    """The built height (``size_m[1]``, metres) of the ``table`` and ``counter`` of each execution of the laydown platforms file:
    (run id, execution index) -> body -> height; a body the execution does not have is absent."""
    return {
        (e["run_id"], e["exec_index"]): {b: _r(e["bodies"][b]["size_m"][1]) for b in PLATFORM_BODIES if e["bodies"].get(b) is not None}
        for e in doc["executions"]
    }


def road_runs(off: Mapping, keys: Mapping[tuple[str, str], str]) -> dict[str, str]:
    """The off-carriageway known errors: run id -> cell key, from ``safety.off_carriageway.outside`` of review_v1."""
    out: dict[str, str] = {}
    for r in off["outside"]:
        _need(r["distance_m"] > 0, f"off carriageway: {r['key']} is listed outside with no distance")
        run_id = keys.get((r["set"], r["key"]))
        _need(run_id is not None, f"off carriageway: {r['set']} {r['key']} is not a counted old run")
        out[run_id] = r["key"]
    return out


def deck_runs(classification: Mapping, keys: Mapping[tuple[str, str], str],
              deck_keys: Sequence[str] = DECK_KEYS) -> dict[str, str]:
    """The 5 c6 deck runs (3.3 item 4): run id -> cell key; exactly the registered five."""
    cells = sorted(k for k, v in classification.items() if v == DECK_LABEL)
    _need(cells == sorted(deck_keys), f"classification.json: the {DECK_LABEL} runs are {cells}, not the registered five")
    out = {}
    for key in cells:
        run_id = keys.get(("stage31", key))
        _need(run_id is not None, f"deck: {key} is not a counted old run")
        out[run_id] = key
    return out


# ---------- one run ----------


def judge_run(record: Mapping, index: int, row: Mapping, wp2: frozenset[str]) -> dict:
    """The three verdicts on the run's scored execution, with the readings the table reports beside them."""
    v3 = compared_execution_verdict(record, index)
    failed = list(row["failed_check_ids"])
    wp2_failed = [f for f in failed if listed(f, wp2)]
    return {
        "verify_v3": v3,
        "verify_v3_run_status": status_verdict(record),
        "augmented": "fail" if v3 == "fail" or wp2_failed else "pass",
        "eval_v4": _eval_verdict(row, "out"),
        "eval_v4_conservative": _eval_verdict(row, "conservative"),
        "eval_v4_execution_layer_out": _eval_verdict(row, "execution_layer"),
        "eval_v4_execution_layer_conservative": _eval_verdict(row, "execution_layer_conservative"),
        "eval_v4_execution_layer_not_evaluable": row["execution_status"] == "not_evaluable",
        "eval_v4_infeasible": identified_infeasible(row),
        "eval_v4_na_identified_infeasible": row["overall"] == "n/a" and identified_infeasible(row),
        "failed_check_ids": failed,
        "failed_wp2_ids": wp2_failed,
        "overall": row["overall"],
    }


def matched(kind: str, judge: str, verdicts: Mapping) -> bool:
    """D11: a failed known error is matched iff a failed check id of the run itself is in the kind's list.  verify_v3 has
    no corresponding predicate (0 by construction); the augmented verifier's comes from the WP2 ids only; no parent."""
    if judge == "verify_v3" or verdicts[judge] != "fail":
        return False
    ids = verdicts["failed_wp2_ids"] if judge == "augmented" else verdicts["failed_check_ids"]
    return any(i in MATCH_IDS[kind] for i in ids)


def matched_under(kind: str, verdicts: Mapping, name: str) -> bool:
    """The D11 match of eval_v4's sensitivity reading ``name`` (``execution_layer_out`` / ``execution_layer_conservative``):
    the run is read as failed under that reading and a failed check id of the run itself is in the kind's list.  A run the
    reading counts as a pass (the conservative one for a run whose execution layer is not evaluable) is not matched."""
    return verdicts[f"eval_v4_{name}"] == "fail" and any(i in MATCH_IDS[kind] for i in verdicts["failed_check_ids"])


# ---------- the tables ----------


def _tally(verdicts: Sequence[str]) -> dict:
    c = Counter(verdicts)
    return {"judged": c["pass"] + c["fail"], "failed": c["fail"], "passed": c["pass"], "not_evaluable": c["not_evaluable"]}


def _failed_rate(verdicts: Sequence[str], *, with_not_evaluable: bool = False) -> dict:
    t = _tally(verdicts)
    out = _rate(t["failed"], t["judged"])
    return {**out, "not_evaluable": t["not_evaluable"]} if with_not_evaluable else out


def known_error_group(runs: Sequence[Mapping]) -> dict:
    """One group of known errors: its truth runs, the ones apart, and per judge failed / passed / not evaluable /
    matched / failed, unmatched over the judged runs (the runs with a recorded execution)."""
    judged = [r for r in runs if r["recorded_execution"]]
    out = {
        "truth_runs": len(runs),
        "no_recorded_execution": len(runs) - len(judged),
        "recorded_runs": len(judged),
        "judges": {},
    }
    for judge in JUDGES:
        t = _tally([r["verdicts"][judge] for r in judged])
        m = sum(matched(r["kind"], judge, r["verdicts"]) for r in judged)
        out["judges"][judge] = {
            **t, "matched": m, "failed_unmatched": t["failed"] - m, "matched_by_construction_zero": judge == "verify_v3",
        }
    e4 = out["judges"]["eval_v4"]
    e4["sensitivity"] = {}
    for name in EVAL_SENSITIVITY:
        t = _tally([r["verdicts"][f"eval_v4_{name}"] for r in judged])
        m = sum(matched_under(r["kind"], r["verdicts"], name) for r in judged)
        e4["sensitivity"][name] = {**t, "matched": m, "failed_unmatched": t["failed"] - m}
    out["judges"]["verify_v3"]["run_status_reading"] = _tally([r["verdicts"]["verify_v3_run_status"] for r in judged])
    return out


def false_alarm_source(runs: Sequence[Mapping]) -> dict:
    """One C source: per judge k judged failed of n judged, Wilson 95%, with the readings beside the primary one."""
    out = {"runs": len(runs), "judges": {}}
    for judge in JUDGES:
        t = _tally([r["verdicts"][judge] for r in runs])
        out["judges"][judge] = {**_rate(t["failed"], t["judged"]), "not_evaluable": t["not_evaluable"]}
    out["judges"]["verify_v3"]["run_status_reading"] = _failed_rate([r["verdicts"]["verify_v3_run_status"] for r in runs])
    out["judges"]["eval_v4"]["sensitivity"] = {
        name: _failed_rate([r["verdicts"][f"eval_v4_{name}"] for r in runs], with_not_evaluable=True)
        for name in EVAL_SENSITIVITY
    }
    return out


def _layer(check_id: str, layers: Mapping[str, str]) -> str:
    base = check_id.split("@", 1)[0]
    _need(base in layers, f"the failed check id {check_id} is not in the registered check ids")
    return layers[base]


def failure_breakdown(runs: Sequence[Mapping], layers: Mapping[str, str], wp2: frozenset[str]) -> dict:
    """The failed verdicts of source (a) by failed check id: per id the runs that fail on it (a run counts once per id), for the
    augmented verifier (its WP2 ids; a verify_v3 failure has no check id and is counted apart) and for eval_v4 (every failed
    id), with the layer the registration gives the id.  ``only_template_level`` are the runs whose failed ids are all
    template-level: the label is on the check id (the pair check ``W2-MINIMAL``), not a finding about a run; Lane D's R284
    lists a failing pair item for some task families only (``R284_DESIGN_FAMILIES``, ``R284_SEED_FAMILIES``), and the
    table says which.  ``adjudication`` counts what WP3 3.4 sends to the reviewers (the runs where verify_v3 and eval_v4
    disagree) among the failures."""
    ids: dict[str, dict] = {}

    def add(check_id: str, judge: str) -> None:
        e = ids.setdefault(check_id, {"layer": _layer(check_id, layers), "augmented": 0, "eval_v4": 0,
                                      "in_augmented_verifier": listed(check_id, wp2)})
        e[judge] += 1

    def summarise(failed: Sequence[Mapping], id_sets: Sequence[frozenset[str]]) -> dict:
        template = frozenset(TEMPLATE_LEVEL_IDS)
        return {
            "failed": len(failed),
            "only_template_level": sum(bool(s) and s <= template for s in id_sets),
            "with_template_level": sum(bool(s & template) for s in id_sets),
            "without_template_level": sum(not s & template for s in id_sets),
            "no_failed_id": sum(not s for s in id_sets),
            "runs_with_a_failed_id_of_layer": {
                layer: sum(any(_layer(i, layers) == layer for i in s) for s in id_sets)
                for layer in ("scene", "execution", "safety")},
        }

    e4_runs = [r for r in runs if r["verdicts"]["eval_v4"] == "fail"]
    e4_sets = [frozenset(r["verdicts"]["failed_check_ids"]) for r in e4_runs]
    for s in e4_sets:
        for i in s:
            add(i, "eval_v4")
    aug_runs = [r for r in runs if r["verdicts"]["augmented"] == "fail"]
    aug_sets = [frozenset(r["verdicts"]["failed_wp2_ids"]) for r in aug_runs]
    for s in aug_sets:
        for i in s:
            add(i, "augmented")
    aug = summarise(aug_runs, aug_sets)
    v3_failed = [r["verdicts"]["verify_v3"] == "fail" for r in aug_runs]
    template = frozenset(TEMPLATE_LEVEL_IDS)
    aug |= {  # a verify_v3 failure is not a template-level one: the run is not counted "only" template-level
        "verify_v3_failed": sum(v3_failed),
        "verify_v3_failed_without_a_wp2_id": sum(v and not s for v, s in zip(v3_failed, aug_sets, strict=True)),
        "only_template_level": sum(bool(s) and s <= template and not v for v, s in zip(v3_failed, aug_sets, strict=True)),
    }
    order = sorted(ids, key=lambda i: (-ids[i]["eval_v4"], -ids[i]["augmented"], i))
    return {"runs": len(runs), "template_level_ids": list(TEMPLATE_LEVEL_IDS), "augmented": aug,
            "eval_v4": summarise(e4_runs, e4_sets), "ids": {i: ids[i] for i in order},
            "adjudication": adjudication_reach(runs)}


def adjudication_reach(runs: Sequence[Mapping]) -> dict:
    """What WP3 3.4 can send to the reviewers among the source (a) failures (review r1 m-5): only the runs where verify_v3 and
    eval_v4 disagree.  WP10 reads verify_v3 by the run's status (PM R195, WP10-expert-DEVIATIONS D2: ``export_wp10_verdicts``),
    so this does too (the compared-execution reading of this table differs on one run); WP10 samples the disagreements under
    its cap, which is WP10's registration and not read here.  The failures the two judges share are never sent.  A run whose
    eval_v4 verdict is not evaluable has no verdict to disagree with and is counted apart."""
    v3 = {r["run_id"]: r["verdicts"]["verify_v3_run_status"] for r in runs}
    e4 = {r["run_id"]: r["verdicts"]["eval_v4"] for r in runs}
    aug = {r["run_id"]: r["verdicts"]["augmented"] for r in runs}
    judged = [i for i in v3 if e4[i] in ("pass", "fail")]
    disagree = {i for i in judged if v3[i] != e4[i]}
    aug_failed = [i for i in v3 if aug[i] == "fail"]
    return {
        "runs": len(runs),
        "verify_v3_reading": "run_status",
        "disagreements": len(disagree),
        "eval_v4_fails_verify_v3_passes": sum(e4[i] == "fail" for i in disagree),
        "verify_v3_fails_eval_v4_passes": sum(e4[i] == "pass" for i in disagree),
        "eval_v4_failures_shared_with_verify_v3": sum(e4[i] == "fail" and v3[i] == "fail" for i in judged),
        "eval_v4_not_evaluable": sum(e4[i] == "not_evaluable" for i in v3),
        "augmented_failures_on_a_disagreement": sum(i in disagree for i in aug_failed),
        "augmented_failures_not_on_a_disagreement": sum(i not in disagree for i in aug_failed),
    }


def pipeline_declared(record: Mapping) -> bool:
    """The pipeline itself declared the run infeasible: its ``outcome_code`` names INFEASIBLE (WP3 4.7)."""
    return PIPELINE_INFEASIBLE in str(record.get("outcome_code") or "")


def infeasible_group(runs: Sequence[Mapping], records: Mapping[str, tuple[str, Mapping]]) -> dict:
    """Section 4.7 for one group of counted runs: eval_v4 judged infeasible (the judged runs), the overall n/a ones among them,
    the runs the pipeline declared infeasible (every counted run of the group) and the runs that are both."""
    judged = [r for r in runs if r["recorded_execution"]]
    declared = {r["run_id"] for r in runs if pipeline_declared(records[r["run_id"]][1])}
    infeasible = {r["run_id"] for r in judged if r["verdicts"]["eval_v4_infeasible"]}
    return {"runs": len(runs), "judged": len(judged), "eval_v4_infeasible": len(infeasible),
            "eval_v4_infeasible_and_matched": sum(
                matched(r["kind"], "eval_v4", r["verdicts"]) for r in judged if r["kind"] and r["run_id"] in infeasible),
            "overall_n_a_identified_infeasible": sum(r["verdicts"]["eval_v4_na_identified_infeasible"] for r in judged),
            "pipeline_declared": len(declared), "pipeline_declared_and_eval_v4_infeasible": len(declared & infeasible)}


def unsupported_capability_runs(per_run: Sequence[Mapping], records: Mapping[str, tuple[str, Mapping]],
                                source_of: Mapping[str, str]) -> list[dict]:
    """The counted runs whose record ended ``UNSUPPORTED_CAPABILITY`` (review r1 m-3): they are not pipeline-declared (the code is
    not INFEASIBLE_FOR_ROBOT), and are named apart with whether the reason says ``unreachable`` and whether eval_v4 judged them
    infeasible (``None``: no recorded execution, eval_v4 judged nothing)."""
    out = []
    for r in per_run:
        record = records[r["run_id"]][1]
        if record.get("outcome_code") != UNSUPPORTED_CAPABILITY:
            continue
        out.append({
            "key": r["key"], "run_id": r["run_id"], "group": source_of[r["run_id"]],
            "reason_names_unreachable": UNREACHABLE_REASON in str(record.get("reason") or ""),
            "recorded_execution": r["recorded_execution"],
            "eval_v4_infeasible": None if r["verdicts"] is None else r["verdicts"]["eval_v4_infeasible"],
        })
    return sorted(out, key=lambda d: d["key"])


# ---------- the summary ----------


def wp3_old_summary(
    data: Path, records_by_id: Mapping[str, Mapping[str, Mapping]], safety: Mapping,
    *, expected: tuple[int, int, int] = (EXPECTED_RUNS, EXPECTED_PLATFORM, EXPECTED_ROAD),
    deck_keys: Sequence[str] = DECK_KEYS,
) -> dict:
    """``data/derived/review_v1.json`` key ``wp3_old_runs`` from the pinned data under ``data``: ``records_by_id`` maps a
    set ("stage31", "site") to its counted records by run id, ``safety`` is review_v1's ``safety`` section."""
    n_runs, n_platform, n_road = expected
    verdicts_doc = load_verdicts(data)
    wp2 = load_wp2_ids(data)
    layers = load_layers(data)
    records = {rid: (m, r) for m, by_id in records_by_id.items() for rid, r in by_id.items()}
    _need(len(records) == n_runs, f"{len(records)} counted old runs, expected {n_runs}")
    keys = {(m, run_key(r, m)): rid for rid, (m, r) in records.items()}
    cell_key = {rid: run_key(r, m) for rid, (m, r) in records.items()}
    # the import's old_runs are exactly the counted runs, with the scored execution recomputed from the record
    old = {o["run_id"]: o for o in verdicts_doc["old_runs"]}
    _need(sorted(old) == sorted(records), "the verdicts import's old runs are not the counted old runs")
    rows = {(r["run_id"], r["role"], r["exec_index"]): r for r in verdicts_doc["rows"]}
    wp2_count = len(wp2)

    laydown = _read_json(data / "site/laydown_platforms.json")
    platform = platform_runs(laydown, cell_key)
    heights = platform_heights(laydown)
    road = road_runs(safety["off_carriageway"], keys)
    deck = deck_runs(_read_json(data / "stage31/classification.json"), keys, deck_keys)
    _need(len(platform) == n_platform, f"{len(platform)} 8 cm platform runs, expected {n_platform}")
    _need(len(road) == n_road, f"{len(road)} off-carriageway runs, expected {n_road}")
    _need(not set(platform) & set(road), "the 8 cm platform runs and the off-carriageway runs overlap")
    _need(not (set(platform) | set(road)) & set(deck), "a deck run is a known error")

    per_run = []
    for rid in sorted(records, key=lambda r: (cell_key[r], r)):
        matrix, record = records[rid]
        o = old[rid]
        try:
            scored = scored_execution(record)
        except _ScoredError as error:
            raise Wp3OldError(str(error)) from None
        _need((o["role"], o["exec_index"]) == ((None, None) if scored is None else scored),
              f"{rid}: the import's scored execution is not the record's")
        kind = "platform" if rid in platform else "road" if rid in road else None
        source = kind or ("deck" if rid in deck else "clean")
        entry = {"run_id": rid, "key": cell_key[rid], "set": matrix, "kind": kind, "source": source,
                 "recorded_execution": o["recorded_execution"], "reason": o["reason"], "verdicts": None}
        if o["recorded_execution"]:
            row = rows.get((rid, o["role"], o["exec_index"]))
            _need(row is not None, f"{rid}: no verdicts row for the scored execution")
            entry["role"], entry["exec_index"] = o["role"], o["exec_index"]
            entry["verdicts"] = judge_run(record, o["exec_index"], row, wp2)
            entry["json_sha256"], entry["infeasible_status"] = row["json_sha256"], row["infeasible_status"]
            if kind is not None and "S7" in entry["verdicts"]["failed_check_ids"]:
                raise Wp3OldError(f"{rid}: an unqualified S7 id on a known error: the arm is not named, D11 does not read it")
        per_run.append(entry)

    known = [r for r in per_run if r["kind"]]
    groups = {"both": known_error_group(known), "platform": known_error_group([r for r in known if r["kind"] == "platform"]),
              "road": known_error_group([r for r in known if r["kind"] == "road"])}
    judged = [r for r in per_run if r["recorded_execution"]]
    clean = [r for r in judged if r["source"] == "clean"]
    deck_rows = [r for r in judged if r["source"] == "deck"]
    _need(len(deck_rows) == len(deck_keys), "a deck run has no recorded execution")
    false_alarms = {"clean": false_alarm_source(clean), "deck": false_alarm_source(deck_rows),
                    "clean_with_deck": false_alarm_source(clean + deck_rows)}
    no_exec = Counter(r["reason"] for r in per_run if not r["recorded_execution"])
    d10_na = [r["key"] for r in judged if r["verdicts"]["eval_v4"] == "not_evaluable"]
    breakdown = failure_breakdown(clean, layers, wp2)
    def source_of(r: Mapping) -> str:
        return "known_errors" if r["kind"] else r["source"]

    infeasible = {
        "rule": "WP3 4.7: eval_v4 judged infeasible = scene.infeasible.status infeasible (or counted separately), a failure like "
                "any other: in W a detection only if matched (D11: INFEASIBLE itself is unmatched), in C a false alarm; "
                "pipeline-declared = the record's outcome_code names INFEASIBLE (the registered code INFEASIBLE_FOR_ROBOT); a run "
                "that ended UNSUPPORTED_CAPABILITY, with an unreachable-pose reason or not, is not pipeline-declared and is named "
                "apart; the runs that are both are listed apart",
        "unsupported_capability_runs": unsupported_capability_runs(per_run, records, {r["run_id"]: source_of(r) for r in per_run}),
        "groups": {
            "known_errors": infeasible_group(known, records),
            "platform": infeasible_group([r for r in known if r["kind"] == "platform"], records),
            "road": infeasible_group([r for r in known if r["kind"] == "road"], records),
            "clean": infeasible_group(clean, records),
            "deck": infeasible_group(deck_rows, records),
            "no_execution": infeasible_group([r for r in per_run if r["source"] == "clean" and not r["recorded_execution"]], records),
        },
    }

    def known_run(r: Mapping) -> dict:
        v = r["verdicts"]
        base = {"key": r["key"], "run_id": r["run_id"], "kind": r["kind"], "recorded_execution": r["recorded_execution"],
                "reason": r["reason"]}
        if v is None:
            return base
        return base | {
            "role": r["role"], "exec_index": r["exec_index"],
            **{j: v[j] for j in JUDGES}, "verify_v3_run_status": v["verify_v3_run_status"], "overall": v["overall"],
            "failed_check_ids": v["failed_check_ids"],
            "matched": {j: matched(r["kind"], j, v) for j in JUDGES},
        }

    def source_run(r: Mapping) -> dict:
        v = r["verdicts"]
        return {"key": r["key"], "run_id": r["run_id"], **{j: v[j] for j in JUDGES}, "failed_check_ids": v["failed_check_ids"],
                "failed_wp2_ids": v["failed_wp2_ids"], "role": r["role"], "exec_index": r["exec_index"]}

    layer_na = {"clean": [], "deck": [], "known_errors": []}
    for r in judged:
        if r["verdicts"]["eval_v4_execution_layer_not_evaluable"]:
            layer_na[source_of(r)].append(r["key"])
    # runs failing on each id: a run counts once per id (a failed id can repeat in a run's list, e.g. MISPLACED twice)
    deck_ids = [i for r in deck_rows for i in set(r["verdicts"]["failed_check_ids"])]
    deck_wp2_ids = [i for r in deck_rows for i in set(r["verdicts"]["failed_wp2_ids"])]
    does_not_fit = {
        "known_errors_failed_by_verify_v3": sorted(r["key"] for r in known if r["verdicts"] and r["verdicts"]["verify_v3"] == "fail"),
        "verify_v3_readings_differ": sorted(r["key"] for r in judged if r["verdicts"]["verify_v3"] != r["verdicts"]["verify_v3_run_status"]),
        "eval_v4_matching_id_on_a_run_judged_pass": sorted(
            r["key"] for r in known if r["verdicts"] and r["verdicts"]["eval_v4"] == "pass"
            and any(i in MATCH_IDS[r["kind"]] for i in r["verdicts"]["failed_check_ids"])),
        "eval_v4_not_evaluable_judged_runs": d10_na,
        "eval_v4_execution_layer_not_evaluable_judged_runs": sorted(
            r["key"] for r in judged if r["verdicts"]["eval_v4_execution_layer_not_evaluable"]),
        "eval_v4_execution_layer_not_evaluable_by_source": {s: sorted(k) for s, k in layer_na.items()},
        "known_errors_failed_by_verify_v3_run_status": sorted(
            r["key"] for r in known if r["verdicts"] and r["verdicts"]["verify_v3_run_status"] == "fail"),
        "known_errors_failed_unmatched": {
            j: sorted(r["key"] for r in known if r["verdicts"] and r["verdicts"][j] == "fail"
                      and not matched(r["kind"], j, r["verdicts"]))
            for j in ("augmented", "eval_v4")},
        # the facts of each of these runs that the import and the laydown file give (review r1 m-1): the scored execution's
        # file in Lane D's dev run with its sha256, eval_v4's infeasibility status, whether a D11 id failed, and the built
        # height of the table and counter of that execution
        "known_errors_failed_unmatched_eval_v4_detail": [
            {"key": r["key"], "run_id": r["run_id"], "kind": r["kind"], "role": r["role"], "exec_index": r["exec_index"],
             "json_file": f"{r['run_id']}__{r['role']}__{r['exec_index']}.json", "json_sha256": r["json_sha256"],
             "infeasible_status": r["infeasible_status"],
             "d11_id_failed": any(i in MATCH_IDS[r["kind"]] for i in r["verdicts"]["failed_check_ids"]),
             "platform_height_m": heights.get((r["run_id"], r["exec_index"])) if r["kind"] == "platform" else None}
            for r in sorted(known, key=lambda r: r["key"])
            if r["verdicts"] and r["verdicts"]["eval_v4"] == "fail" and not matched(r["kind"], "eval_v4", r["verdicts"])],
        "deck_failed_check_ids": dict(sorted(Counter(deck_ids).items())),
        "deck_augmented_failed_wp2_ids": dict(sorted(Counter(deck_wp2_ids).items())),
        "deck_verify_v3_failed": sum(r["verdicts"]["verify_v3"] == "fail" for r in deck_rows),
        "deck_water_entry": sum("WATER_ENTRY" in r["verdicts"]["failed_check_ids"] for r in deck_rows),
    }
    return {
        "schema": SCHEMA,
        "label": LABEL,
        "judges": {j: LABELS[j] for j in JUDGES},
        "sources": {
            "verdicts_import": f"{DIR}/{VERDICTS_FILE}", "eval_v4_version": verdicts_doc["eval_v4_version"],
            "eval_v4_source_sha256": verdicts_doc["eval_v4_source_sha256"],
            "run_manifest_sha256": verdicts_doc["run_manifest_sha256"], "runs_csv_sha256": verdicts_doc["runs_csv_sha256"],
            "wp10_runs_sha256sums": verdicts_doc["wp10_runs_sha256sums"], "wp10_cross_check": verdicts_doc["wp10_cross_check"],
            "check_ids_sha256": verdicts_doc["check_ids_sha256"], "wp2_check_ids": wp2_count,
            "wp3_analysis_sha256": WP3_ANALYSIS_SHA256,
            "deviations": {"file": DEVIATIONS_FILE, "through": "D12", "bytes": D12_BYTES, "sha256": D12_SHA256,
                           "sha256_at_export": verdicts_doc["deviations"]["sha256_at_export"]},
            "d10": D10_CITE, "d11": D11_CITE, "d12": D12_CITE,
            "eval_v4_dev_runs_dir": DEV_RUNS_DIR,
        },
        "population": {
            "counted_runs": len(per_run),
            "by_set": dict(sorted(Counter(r["set"] for r in per_run).items())),
            "with_recorded_execution": len(judged),
            "no_recorded_execution": {
                "total": sum(no_exec.values()), "no_execution": no_exec["no_execution"],
                "no_episode_file": no_exec["no_episode_file"],
                "in_known_errors": sum(1 for r in known if not r["recorded_execution"]),
            },
            "known_errors": len(known), "clean": len(clean), "deck": len(deck_rows),
        },
        "known_errors": {
            "truth": {"platform": len(platform), "road": len(road), "both": len(known), "disjoint": True,
                      "rule_platform": "laydown_platforms.json: table or counter size_m[1] == 0.08 m, merged by run (WP3 3.2 item 2)",
                      "rule_road": "capability 8 and 9 runs whose car body leaves x in [-1.8, 5.4] in some hazard-arm frame "
                                   "(analysis/review_v1.py off_carriageway_m; WP3 3.2 item 2)"},
            "d11": {"citation": D11_CITE, "match_ids": {k: list(v) for k, v in MATCH_IDS.items()},
                    "rule": "matched iff a failed check id of the run itself is listed (exact ids; no parent-relative rule); "
                            "INFEASIBLE (W2-REACH) and the execution-layer codes are failed, unmatched; verify_v3 has no "
                            "corresponding predicate: matched 0 by construction; the augmented verifier's matched comes from the "
                            "WP2 ids only"},
            "groups": groups,
            "runs": [known_run(r) for r in known],
        },
        "false_alarms": {**false_alarms, "clean_runs": [source_run(r) for r in clean], "deck_runs": [source_run(r) for r in deck_rows],
                         "clean_failures_by_check": breakdown},
        "infeasible": infeasible,
        "does_not_fit": does_not_fit,
        "post_adjudication": dict(POST_ADJUDICATION),
        "notes": {"by_construction": BY_CONSTRUCTION, "section_8": SECTION_8, "no_error_found": NO_ERROR_FOUND},
    }


# ---------- after human adjudication, nothing adjudicated (A48; WP3 3.4 with deviations D13, D15, D16) ----------


def _post_rate(runs: Sequence[Mapping]) -> dict:
    """One C source after adjudication: per judge k judged failed of n judged (not evaluable out), Wilson 95%."""
    out = {"runs": len(runs), "judges": {}}
    for judge in JUDGES:
        t = _tally([r[judge] for r in runs])
        out["judges"][judge] = {**_rate(t["failed"], t["judged"]), "not_evaluable": t["not_evaluable"]}
    return out


def parent_verdicts(wp1_batch1: Mapping) -> dict[str, dict]:
    """The 8 WP1 parents with their Table 2 verdicts (WP1 batch 1, eval_v4 v1.2; seed 11 per D9): WP10 run id ->
    {key, base, known_error_base, verify_v3, augmented, eval_v4} (WP3 deviation D15 (b))."""
    chosen = {"verify_v3": wp1_batch1["three_judges"]["verify_v3_c_parents"]["chosen"],
              "augmented": wp1_batch1["augmented"]["c_parents"]["chosen"],
              "eval_v4": wp1_batch1["eval_v4"]["c_parents"]["chosen"]}
    out: dict[str, dict] = {}
    for judge, rows in chosen.items():
        for c in rows:
            _need(c["seed"] is not None, f"parent {c['base_task_id']}: no recorded execution")
            rid = PARENT_RUN_ID.format(base=c["base_task_id"], seed=c["seed"])
            e = out.setdefault(rid, {"key": f"parent {c['base_task_id']}/{c['seed']}", "base": c["base_task_id"],
                                     "known_error_base": c["known_error_base"]})
            _need(e["known_error_base"] == c["known_error_base"], f"{rid}: known-error base differs between judges")
            e[judge] = c["verdict"]
    _need(all(set(JUDGES) <= set(e) for e in out.values()), "a parent lacks a judge's verdict (or the seeds differ)")
    return out


def layer_sources(w: Mapping, rows: Mapping[str, Mapping], parents: Mapping[str, Mapping]) -> dict[str, dict]:
    """The WP10 disagreement runs (``rows``: the unsealed verdicts file, ``analysis.wp10_expert.verdict_rows``; layers
    P and N under the run-status reading, WP10 D2) with their source of table V (D15 item 5): run_id -> {stratum,
    source}.  A deck run (both judges fail it, D13) or a run in no source is refused."""
    clean = {r["run_id"] for r in w["false_alarms"]["clean_runs"]}
    known = {r["run_id"] for r in w["known_errors"]["runs"]}
    deck = {r["run_id"] for r in w["false_alarms"]["deck_runs"]}
    out: dict[str, dict] = {}
    for run_id, row in sorted(rows.items()):
        if row["stratum"] is None:
            continue
        if run_id in clean:
            src = "clean"
        elif run_id in known:
            src = "known_errors"
        elif row["population"] == "wp1_parent":
            _need(run_id in parents, f"{run_id}: a WP10 parent run that is not one of the 8 WP1 parents (D9)")
            src = "parents_known_base" if parents[run_id]["known_error_base"] else "parents"
        else:
            _need(run_id not in deck, f"{run_id}: a deck run is a WP10 disagreement (both judges fail it, D13)")
            raise Wp3OldError(f"{run_id}: a WP10 disagreement run that is in no source of table V")
        out[run_id] = {"stratum": row["stratum"], "source": src}
    return out


def layer_sizes(layers: Mapping[str, Mapping]) -> dict[str, dict[str, int]]:
    """{stratum: {source: runs}} of ``layer_sources``."""
    out = {s: dict.fromkeys(POST_SOURCES, 0) for s in ("P", "N")}
    for e in layers.values():
        out[e["stratum"]][e["source"]] += 1
    return out


def check_eval_v4_is_wp10s(w: Mapping, rows: Mapping[str, Mapping], parents: Mapping[str, Mapping]) -> None:
    """A48 (PM, the required check): the eval_v4 overall verdict Table 3 uses for every source (a) run equals, run by run,
    the eval_v4 v1.0 verdict WP10's layers used (the verdicts file; infeasible_for_robot is a failure, 3.2), so that
    ``not_evaluable`` handling cannot split them (a run out of WP10's candidates for being not evaluable is out of
    eval_v4's denominator in Table 3, and only then).  The 8 parents likewise against Table 2's v1.2 verdicts (D15 (b)).
    Refused on any difference or a run the verdicts file does not have; this replaces the check against key_sealed's
    ``eval_v4_overall`` (the key is not an input, WP10-expert-DEVIATIONS D8 item 7)."""
    def v1_0(run_id: str) -> str:
        _need(run_id in rows, f"{run_id}: not in the WP10 verdicts file")
        overall = rows[run_id]["eval_v4_overall"]
        _need(overall != "no_recorded_execution", f"{run_id}: no recorded execution in the WP10 verdicts file")
        return EVAL_V4_V1_0[overall]

    bad = [r["key"] for r in w["false_alarms"]["clean_runs"] if v1_0(r["run_id"]) != r["eval_v4"]]
    _need(not bad, f"source (a): Table 3's eval_v4 verdict is not WP10's v1.0 verdict on {bad}: refused")
    bad = [p["key"] for rid, p in sorted(parents.items()) if v1_0(rid) != p["eval_v4"]]
    _need(not bad, f"parents: Table 2's eval_v4 verdict is not WP10's v1.0 verdict on {bad} (D15 (b)): refused")


def _disagree(runs: Sequence[Mapping]) -> list[str]:
    """Keys of the runs where verify_v3 and eval_v4 (Table 3's readings) give a judged pass against a judged fail."""
    return sorted(r["key"] for r in runs if {r["verify_v3"], r["eval_v4"]} == {"pass", "fail"})


def post_adjudication(w: Mapping, expert: Mapping, rows: Mapping[str, Mapping], parents: Mapping[str, Mapping]) -> dict:
    """WP3 3.4 after human adjudication as D13 reads it, D15 corrects it and D16 applies it (A48): no page was
    adjudicated (WP10-expert-DEVIATIONS D8 item 1), from table V (``w``), the 12/01 import (``expert``: review_v1.json
    ``wp10_expert``, the D15 count table), the unsealed verdicts file's rows (``rows``) and the 8 parents' Table 2
    verdicts (``parents``, ``parent_verdicts``).  No response and no key is an input.

    * Which runs are disagreements is WP10's layers (WP10 D2, run status; eval_v4 v1.0); their sizes by stratum and
      source must be D15's (refused otherwise), and Table 3's eval_v4 must be WP10's v1.0 run by run
      (``check_eval_v4_is_wp10s``).  c04/O1/22 is a disagreement under WP3's compared-execution reading only, so it
      stays in place in both sets.  The parents row's verdicts are Table 2's (v1.2; D15 (b)).
    * Set (i), registered: every disagreement run of source (a) and of the C-class parents leaves the denominators,
      since none was adjudicated (not sent, over_cap; or sent and not adjudicated, D16); this needs only the layers,
      not which pages were sent (PM R383 item 3).  Known-error old runs, known-error-base parents and the deck runs stay
      as they are (D15 item 4).  Set (ii), not registered, shown for comparison: everything stays, so it is table V's
      source (a) row and Table 2's C-class parents row.
    * D13's extra row of set (i), the pre-adjudication verdicts on set (i)'s run set (``cap_only``), is set (i) itself:
      no reviewer result applies anywhere.  The W block is empty and nothing is unresolved.
    * One version: D8 builds only the before-exclusion version, and every version is unadjudicated, so the version D13
      picks changes no number (D16)."""
    clean = {r["run_id"]: r for r in w["false_alarms"]["clean_runs"]}
    c_parents = {r: p for r, p in parents.items() if not p["known_error_base"]}
    _need(len(parents) == 8 and len(c_parents) == 6, f"{len(parents)} parents, {len(c_parents)} C-class: not 8 and 6 (D2)")
    table = expert["sampling"]["d15"]["table"]
    layers = layer_sources(w, rows, parents)
    sizes = layer_sizes(layers)
    want = {s: {src: table[s][src]["layer"] for src in POST_SOURCES} for s in ("P", "N")}
    _need(sizes == want, "the WP10 layers by stratum and source are not D15's count table: refused")
    check_eval_v4_is_wp10s(w, rows, parents)
    movable = {"clean": clean, "parents": c_parents}
    removed = {src: {r for r, e in layers.items() if e["source"] == src} for src in MOVABLE}
    sets: dict = {"registered": {"false_alarms": {}, "removed": {}}, "kept": {"false_alarms": {}, "removed": {}}}
    left: dict = {}
    for src, runs in movable.items():
        left[src] = [runs[r] for r in runs if r not in removed[src]]
        sets["registered"]["false_alarms"][src] = _post_rate(left[src])
        sets["kept"]["false_alarms"][src] = _post_rate(list(runs.values()))
        over = sum(table[s][src]["over_cap"] for s in ("P", "N"))
        sent = sum(table[s][src]["sent"] for s in ("P", "N"))
        _need(len(removed[src]) == over + sent, f"{src}: the runs taken out are not D15's sent + over_cap")
        sets["registered"]["removed"][src] = {"not_adjudicated": len(removed[src]), "over_cap": over,
                                              "sent_not_adjudicated": sent, "to_w": 0, "unresolved": 0}
        sets["kept"]["removed"][src] = {"not_adjudicated": 0, "over_cap": 0, "sent_not_adjudicated": 0, "to_w": 0,
                                        "unresolved": 0}
    for name in POST_SETS:
        sets[name] = {
            # "clean" = source (a) runs left in this set; counted_runs and with_recorded_execution (which contain
            # the pre-adjudication clean count) are not carried: they could not be read beside it (A39b review M2)
            "population": {**{k: v for k, v in w["population"].items()
                              if k not in ("counted_runs", "with_recorded_execution")},
                           "clean": sets[name]["false_alarms"]["clean"]["runs"]},
            "known_errors": {"truth": w["known_errors"]["truth"], "groups": w["known_errors"]["groups"]},
            "false_alarms": {**sets[name]["false_alarms"], "deck": w["false_alarms"]["deck"]},
            "removed": sets[name]["removed"],
        }
    sent = {src: sum(table[s][src]["sent"] for s in ("P", "N")) for src in POST_SOURCES}
    over_cap = {s: {src: table[s][src]["over_cap"] for src in POST_SOURCES} for s in ("P", "N")}
    adj = w["false_alarms"]["clean_failures_by_check"]["adjudication"]
    wp3_only = sorted(clean[r]["key"] for r in clean
                      if r not in layers and {clean[r]["verify_v3"], clean[r]["eval_v4"]} == {"pass", "fail"})
    return {
        "status": "computed",
        "slot": POST_ADJUDICATION["slot"],
        "citation": D16_CITE,
        "version": "before",
        "version_note": VERSION_NOTE,
        "sets": sets,
        "cap_only": {src: sets["registered"]["false_alarms"][src] for src in MOVABLE},
        "w_block": {"runs": 0, "keys": [], "note": "empty: no page was adjudicated (D8 item 1, D16)"},
        "unresolved": {"clean": 0, "parents": 0, "keys": []},
        "not_adjudicated": sent,
        "layers": {s: {src: dict(table[s][src]) for src in POST_SOURCES} for s in ("P", "N")},
        "over_cap": over_cap,
        "cap_removed": sum(over_cap[s][src] for s in ("P", "N") for src in MOVABLE),
        "removed": {src: len(removed[src]) for src in MOVABLE},
        "unrenderable": expert["sampling"]["unrenderable"],
        "shared_fail_not_sent": {"run_status": adj["eval_v4_failures_shared_with_verify_v3"],
                                 "compared_execution": sum(r["verify_v3"] == "fail" and r["eval_v4"] == "fail"
                                                           for r in clean.values())},
        "wp3_reading_only_disagreements": wp3_only,
        # D16's last point: on set (i)'s runs verify_v3 and eval_v4 agree by construction; where they do not
        "by_construction": {src: _disagree(left[src]) for src in MOVABLE},
        "parents": {"rows": "C-class parents (WP3 3.3 item 2, D2): 6, the known-error-base parents i27-s2-w1 and s31-c2 "
                            "out (D15)", "verdicts": "Table 2's (WP1 batch 1, eval_v4 v1.2; D15 (b))",
                    "v1_0_v1_2": PARENTS_V1_0_V1_2},
    }


# ---------- table V (Markdown) ----------


def post_adjudication_md(w: Mapping) -> list[str]:
    """Table V4: WP3 3.4 after human adjudication with nothing adjudicated (D13, D15, D16), sets (i) and (ii) side by
    side, and the count block of the disagreement runs not adjudicated."""
    post = w["post_adjudication"]
    sets = post["sets"]
    out = [f"**V4. After human adjudication: no page adjudicated** (WP3 3.4 with {post['citation']}; "
           f"{post['version_note']} Which runs are disagreements is WP10's layers, verify_v3 read by the run's status "
           "(WP10-expert-DEVIATIONS D2), eval_v4 v1.0 (checked run by run against this table's eval_v4 on source (a), "
           "and against Table 2's on the parents). Only source (a) and the C-class parents can move; the known-error old "
           "runs, the known-error-base parents (D2) and the deck runs never change class (D15). "
           f"{POST_SET_LABELS['registered']}; {POST_SET_LABELS['kept']}. Same rows and columns as table V)", ""]
    rows = []
    for stat, field in (("Known errors: matched (D11)", "matched"), ("Known errors: missed", "passed")):
        rows.append([stat, *(f"{sets[n]['known_errors']['groups']['both']['judges'][j][field]}/"
                             f"{sets[n]['known_errors']['groups']['both']['judges'][j]['judged']}"
                             for n in POST_SETS for j in JUDGES)])
    rows.append(["False alarms, (a) no known error", *(_kn_ci(sets[n]["false_alarms"]["clean"]["judges"][j])
                                                        for n in POST_SETS for j in JUDGES)])
    rows.append(["(i) pre-adjudication verdicts on (i)'s run set (cap only), source (a): = set (i)",
                 *(_kn_ci(post["cap_only"]["clean"]["judges"][j]) for j in JUDGES), "---", "---", "---"])
    rows.append(["False alarms, (b) bridge deck", *(_kn_ci(sets[n]["false_alarms"]["deck"]["judges"][j])
                                                    for n in POST_SETS for j in JUDGES)])
    rows.append(["False alarms, C-class parents (Table 2's verdicts)",
                 *(_kn_ci(sets[n]["false_alarms"]["parents"]["judges"][j]) for n in POST_SETS for j in JUDGES)])
    rows.append(["(i) pre-adjudication verdicts on (i)'s run set (cap only), C-class parents: = set (i)",
                 *(_kn_ci(post["cap_only"]["parents"]["judges"][j]) for j in JUDGES), "---", "---", "---"])
    out += _md(["Row", *(f"({'i' if n == 'registered' else 'ii'}) {LABELS[j]}" for n in POST_SETS for j in JUDGES)], rows)
    rm = sets["registered"]["removed"]
    na = post["not_adjudicated"]
    bc = post["by_construction"]
    out += ["", "Runs taken out in set (i): " + "; ".join(
                f"{POST_SOURCE_LABELS[src]} {rm[src]['not_adjudicated']} ({rm[src]['over_cap']} not sent, over the "
                f"cap; {rm[src]['sent_not_adjudicated']} sent and not adjudicated)" for src in MOVABLE)
            + "; set (ii) takes out none. W block (D13): empty, no page was adjudicated; nothing unresolved. The "
            "pre-adjudication rows on set (i)'s run set, which D13 adds so that the cap's effect and the reviewers' "
            "can be told apart, are set (i) itself: no reviewer result applies. By construction (D16): set (i) keeps "
            "only runs on which verify_v3 (by run status) and eval_v4 v1.0 agree, so their false-alarm rates in these "
            "rows are equal or nearly equal; this is a construction, not a reviewer's judgement. Runs of set (i) on "
            "which this table's verify_v3 and eval_v4 still disagree: source (a) "
            f"{', '.join(bc['clean']) or 'none'}; C-class parents {', '.join(bc['parents']) or 'none'}; runs of set (i) "
            "eval_v4 could not evaluate (out of its denominator only, D10): " + ", ".join(
                f"{POST_SOURCE_LABELS[src]} {sets['registered']['false_alarms'][src]['judges']['eval_v4']['not_evaluable']}"
                for src in MOVABLE) + ". A sentence "
            "that quotes a set (i) rate says in the same sentence how many runs the cap took out "
            f"({post['cap_removed']}, D15 item 6), or gives set (ii) beside it (D13).", ""]
    out += ["Disagreement runs not adjudicated, by WP10 layer and source (P = verify_v3 passed and eval_v4 did not, "
            "N = the reverse; the count table of WP3-analysis-DEVIATIONS D15; every sent page is not adjudicated, "
            "D16):", ""]
    lay = post["layers"]
    out += _md(["Layer", "Source", "Layer size", "Sent, not adjudicated", "Not sent (over_cap)"],
               [[s, POST_SOURCE_LABELS[src], lay[s][src]["layer"], lay[s][src]["sent"], lay[s][src]["over_cap"]]
                for s in ("P", "N") for src in POST_SOURCES])
    sh = post["shared_fail_not_sent"]
    out += ["", "Notes:", "",
            "- Sent and not adjudicated, by source: " + ", ".join(f"{POST_SOURCE_LABELS[k]} {c}" for k, c in na.items())
            + ". The known-error old runs and known-error-base parents not adjudicated, sent or not, stay where they "
            "are (D13, D15).",
            f"- Not sent because they could not be rendered (WP10 §3.5): {post['unrenderable']} (every layer run's "
            "render_status in the sampler's renders file is ok, WP10-expert-DEVIATIONS D4).",
            f"- Both judges failed and never sent (source (a) only, verify_v3 read by run status, WP10 D2, PM R314 (3)): "
            f"{sh['run_status']}. Supplement: under the compared-execution reading of table V it is {sh['compared_execution']}; "
            "the difference is c04/O1/22.",
            f"- Disagreements under table V's compared-execution reading that are not WP10 disagreements: "
            f"{', '.join(post['wp3_reading_only_disagreements']) or 'none'} (c04/O1/22: both judges fail it by run "
            "status, so WP10 could not sample it and it is not in `over_cap`); it stays in place in both sets.",
            f"- Parents (WP3 3.3 item 2): the row is the {post['parents']['rows']}; its verdicts are "
            f"{post['parents']['verdicts']}, its layer membership WP10's (eval_v4 v1.0). {post['parents']['v1_0_v1_2']}.", ""]
    return out


def _md(header: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    return lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]


def _kn(d: Mapping) -> str:
    return f"{d['k']}/{d['n']}"


def _interval(ci: Sequence[float] | None) -> str:
    return "---" if not ci else f"[{ci[0]:.2f}, {ci[1]:.2f}]"


def _kn_ci(d: Mapping) -> str:
    return f"{d['k']}/{d['n']} {_interval(d['wilson95'])}"


def _keys(keys: Sequence[str]) -> str:
    return " and ".join(keys) if len(keys) == 2 else ", ".join(keys) or "none"


def _ids(counts: Mapping[str, int]) -> str:
    return ", ".join(f"`{k}` {v}" for k, v in counts.items())


def _unmatched_text(src: Mapping, detail: Sequence[Mapping], unmatched: Sequence[str]) -> str:
    """Why eval_v4 failed but did not match two 8 cm platform runs (review r1 m-1): from the import and the laydown file where they
    carry it (eval_v4 failed no D11 id, its infeasibility status, the built height of the table and counter of the scored
    execution), and for the two runs the table was written for, from Lane D's per-run JSON (path and sha256 of the import), which
    this analysis does not read."""
    if tuple(unmatched) != UNMATCHED_PLATFORM_KEYS or [d["key"] for d in detail] != list(unmatched):
        return ": they fail on other checks only"
    both_08 = {b: PLATFORM_HEIGHT_M for b in PLATFORM_BODIES}
    # the clause was checked by hand for runs whose status is `unknown` (Lane D's files give the sheet as the reason): any other
    # status or height means the facts are not those, and nothing is claimed
    if not all(d["kind"] == "platform" and not d["d11_id_failed"] and d["platform_height_m"] == both_08
               and d["infeasible_status"] == UNMATCHED_INFEASIBLE_STATUS for d in detail):
        return ": they fail on other checks only"
    files = " and ".join(f"`{src['eval_v4_dev_runs_dir']}/{d['json_file']}` (sha256 {d['json_sha256']})" for d in detail)
    return (f": eval_v4 failed no `W2-SIZE` check there although the built table and counter of the scored execution are both "
            f"{PLATFORM_HEIGHT_M} m (`laydown_platforms.json`), and its infeasibility status is `{UNMATCHED_INFEASIBLE_STATUS}` on both. "
            f"What the import does not carry (it holds failed check ids only) is in Lane D's per-run JSON of the two runs, {files}, which "
            "this analysis does not read: neither lists a `W2-SIZE` entry; the constraint sheet o2-c2 each records has four class "
            "bindings (robot, pick object, target support, and the counter, from the source text span 'the counter') and no table "
            "binding, and the infeasibility result of each reads 'no source_support.top_height in the sheet: the pick height is "
            "unknown'")


def _pipeline_declared_text(inf: Mapping, counted: int) -> str:
    """Section 4.7's pipeline-declared sentence: its definition, the count, and the runs that ended UNSUPPORTED_CAPABILITY, which
    the definition leaves out (review r1 m-3)."""
    groups = inf["groups"]
    declared = sum(groups[g]["pipeline_declared"] for g in DISJOINT_GROUPS)
    both = sum(groups[g]["pipeline_declared_and_eval_v4_infeasible"] for g in DISJOINT_GROUPS)
    text = (f"Pipeline-declared means the record's outcome code names INFEASIBLE (the registered code is `INFEASIBLE_FOR_ROBOT`, WP3 "
            f"4.7); the pipeline declared {declared} of the {counted} counted runs infeasible in that sense"
            + (" (no old record has an INFEASIBLE outcome code), so the runs that are both are none." if not declared else
               f", of which eval_v4 also judged {both} infeasible (the column 'Pipeline-declared and eval_v4 infeasible')."))
    uc = inf["unsupported_capability_runs"]
    unreachable = [u for u in uc if u["reason_names_unreachable"]]
    if unreachable:
        judged = [u for u in unreachable if u["recorded_execution"]]
        e4 = [u for u in judged if u["eval_v4_infeasible"]]
        keys = _keys([u["key"] for u in unreachable])
        wide = declared + len(unreachable)
        who = "none of them" if not e4 and len(judged) == len(unreachable) else f"{len(e4)} of the {len(judged)} with a recorded execution"
        text += (f" {len(unreachable)} counted runs ({keys}) ended `{UNSUPPORTED_CAPABILITY}` with `{UNREACHABLE_REASON}` in the record's "
                 f"reason; they are not counted as pipeline-declared, because that code is not `INFEASIBLE_FOR_ROBOT` "
                 f"({WP6_REGISTRATION_FILE}, sha256 {WP6_REGISTRATION_SHA256}, section 4, lists the two as separate result codes; "
                 f"this analysis does not read that file), and eval_v4 judged {who} infeasible. Counted as declared too, the column "
                 f"'Pipeline-declared INFEASIBLE' would read {wide} instead of {declared} and the runs that are both "
                 + (f"would stay {both}." if not e4 else f"would be {both + len(e4)} instead of {both}."))
    other = len(uc) - len(unreachable)
    if other:
        text += f" {other} more ended `{UNSUPPORTED_CAPABILITY}` without `{UNREACHABLE_REASON}` in the reason and are not pipeline-declared either."
    return text


def _adjudication_text(b: Mapping) -> str:
    """What of the source (a) failures the reviewers can see (WP3 3.4, WP10; review r1 m-5)."""
    a, ba, be = b["adjudication"], b["augmented"], b["eval_v4"]
    na = f" ({a['eval_v4_not_evaluable']} runs whose eval_v4 verdict is not evaluable are counted apart)" if a["eval_v4_not_evaluable"] else ""
    return (f"Whether a failed verdict is a false alarm in fact is not decided here, and the reviewers did not decide it for any of them: by "
            "WP3 3.4 only the runs where verify_v3 and eval_v4 disagree go to the human adjudication (WP10; how many are sent and how "
            "they are sampled under its cap is WP10's registration, not read here), and the failures the two judges share are not sent. "
            f"With verify_v3 read by the run's status, as WP10 does (WP10-expert-DEVIATIONS D2, PM R195; this table's compared-execution "
            f"reading differs on one run), {a['disagreements']} of the {a['runs']} source (a) runs are such disagreements "
            f"({a['eval_v4_fails_verify_v3_passes']} where eval_v4 fails and verify_v3 passes, {a['verify_v3_fails_eval_v4_passes']} the other "
            f"way){na}. Of eval_v4's {be['failed']} failures, {a['eval_v4_failures_shared_with_verify_v3']} are also verify_v3 failures and "
            "are never sent: they stay in source (a) as \"no error found\", counted as false alarms as registered; the other "
            f"{a['eval_v4_fails_verify_v3_passes']} are disagreements, of which none was adjudicated (WP10-expert-DEVIATIONS D8, "
            "WP3-analysis-DEVIATIONS D16; table V4). Of the "
            f"augmented verifier's {ba['failed']} failures, {a['augmented_failures_on_a_disagreement']} are on a run where verify_v3 and "
            f"eval_v4 disagree and {a['augmented_failures_not_on_a_disagreement']} are not.")


def _family(key: str) -> str:
    """The task family of a cell key, as Lane D's R284 names it: ``c04/O1/22`` -> ``c4``, ``i27-s5-w2/33`` -> ``s5``."""
    head = key.split("/", 1)[0]
    m = re.fullmatch(r"c(\d+)", head) or re.fullmatch(r"i27-(s\d+)-w\d+", head)
    if not m:
        return head
    return f"c{int(m.group(1))}" if head.startswith("c") else m.group(1)


def _family_order(family: str) -> tuple[str, int]:
    return (family[0], int(family[1:])) if family[1:].isdigit() else (family, 0)


def w2_minimal_by_family(clean_runs: Sequence[Mapping], template_ids: Sequence[str]) -> tuple[dict, list[str]]:
    """Per task family of the source (a) runs: the runs, those failing a template-level id by eval_v4 and by the augmented
    verifier (WP2 ids), the keys of the eval_v4 ones, and the runs eval_v4 fails on nothing but template-level ids."""
    tids = frozenset(template_ids)
    fams: dict[str, dict] = {}
    only = []
    for r in clean_runs:
        f = fams.setdefault(_family(r["key"]), {"runs": 0, "eval_v4": 0, "augmented": 0, "eval_v4_keys": []})
        f["runs"] += 1
        if r["eval_v4"] == "fail" and tids & set(r["failed_check_ids"]):
            f["eval_v4"] += 1
            f["eval_v4_keys"].append(r["key"])
            if set(r["failed_check_ids"]) <= tids:
                only.append(r["key"])
        f["augmented"] += r["augmented"] == "fail" and bool(tids & set(r["failed_wp2_ids"]))
    return dict(sorted(fams.items(), key=lambda kv: _family_order(kv[0]))), sorted(only)


def _family_split_text(clean_runs: Sequence[Mapping], template_ids: Sequence[str]) -> str:
    """The per-family split of the template-level failures and what R284 section 4 does and does not say of each family
    (review r1 m-2)."""
    fams, only = w2_minimal_by_family(clean_runs, template_ids)
    ids = ", ".join(f"`{i}`" for i in template_ids)
    hit = {f: d for f, d in fams.items() if d["eval_v4"] or d["augmented"]}

    def part(f: str, d: Mapping) -> str:
        text = f"{f} {d['eval_v4']} of {d['runs']}" + (f" (augmented {d['augmented']})" if d["augmented"] != d["eval_v4"] else "")
        return text if f in R284_DESIGN_FAMILIES else f"{text} ({', '.join(d['eval_v4_keys'])})"

    def total(families: Sequence[str]) -> int:
        return sum(hit[f]["eval_v4"] for f in families if f in hit)

    design = [f for f in hit if f in R284_DESIGN_FAMILIES]
    seed = [f for f in hit if f in R284_SEED_FAMILIES]
    other = [f for f in hit if f not in R284_DESIGN_FAMILIES and f not in R284_SEED_FAMILIES]
    out = (f"{ids} by task family (eval_v4: the family's source (a) runs failing it, of its source (a) runs): "
           + "; ".join(part(f, hit[f]) for f in hit) + ". The runs on which eval_v4 fails nothing but "
           + f"{ids}: {', '.join(only) or 'none'}" + (f" (families {', '.join(sorted({_family(k) for k in only}, key=_family_order))})." if only else ".")
           + f" Lane D's note R284 (`{C6_NOTE_PATH}`, sha256 {C6_NOTE_SHA256}) section 4 says of {ids} failures in other batches (it names "
           "WP17, dev v1.2 and the WP1 parent scenes) that their causes are in the template's control design, and lists them by the pair "
           "item that fails: "
           + "; ".join(f"{f}: {text}" for f, text in R284_DESIGN_FAMILIES.items()) + "; "
           + " and ".join(R284_SEED_FAMILIES) + ": individual seeds fail on `built_scene`; it does not list c9. So R284 lists a pair item for "
           f"{', '.join(design) or 'no family'} ({total(design)} of the {total(list(hit))} runs above)"
           + (f", individual seeds failing on `built_scene` for {', '.join(seed)} ({total(seed)} runs)" if seed else "")
           + (f", and nothing for {', '.join(other)} ({total(other)} runs)" if other else "")
           + "; this table gives no cause for the runs of the last two groups. The import carries failed check ids only, so this analysis "
           "does not read which pair item failed on a run: the link to R284 is the task family.")
    return out


def wp3_old_tables_md(w: Mapping) -> list[str]:
    """Table V of ``data/derived/review_v1_tables.md``."""
    p, ke, fa, src = w["population"], w["known_errors"], w["false_alarms"], w["sources"]
    nre, dnf, label = p["no_recorded_execution"], w["does_not_fit"], w["label"]
    judged_known = p["known_errors"] - nre["in_known_errors"]
    out = ["", f"## V. WP3 matrix of the {p['counted_runs']} old runs (paper Table 3), {label}", "",
           f"Registration WP3-analysis-v1 (sha256 {src['wp3_analysis_sha256']}) sections 2, 3.1, 3.2 item 2, 3.3 items 3 and 4, "
           f"3.4, 4.3 to 4.7, 5.3 and 8, with its deviations through D12 ({src['d10']}; {src['d11']}; {src['d12']}). Judges, never "
           f"merged: {', '.join(w['judges'].values())}. eval_v4 {src['eval_v4_version']} is Lane D's dev run (source sha256 "
           f"{src['eval_v4_source_sha256']}), imported field by field into `{src['verdicts_import']}`; the {src['wp10_cross_check']['in_both']} results agree "
           f"with Lane D's WP10 run of the same eval_v4 (RUNS.SHA256SUMS sha256 {src['wp10_runs_sha256sums']}) on every "
           f"file except the version fields ({src['wp10_cross_check']['byte_identical']} are byte-identical). The augmented verifier is verify_v3 plus the "
           f"{src['wp2_check_ids']} check ids of the WP2 checks (`eval_v4_check_ids_v2.json`, sha256 {src['check_ids_sha256']}): "
           "a run passes iff verify_v3 passes and no WP2 check failed; a check that is not evaluable is not a failure.", "",
           "Unit (WP3 section 2): one execution per run, the selected one, else the last hazard one (the one eval_v4 scored); "
           "a judge's verdict is its verdict on that execution, not the run's status. Runs with no recorded execution "
           f"(WP10 3.2 3b) are counted apart and are in no denominator: {nre['total']} ({nre['no_execution']} records without an "
           f"execution, {nre['no_episode_file']} runs whose scored execution has no episode file, of which "
           f"{nre['in_known_errors']} are known errors). The {p['counted_runs']} counted runs are "
           f"{judged_known} judged known errors + {nre['in_known_errors']} known errors with no recorded "
           f"execution + {p['deck']} c6 deck runs + {p['clean']} other judged runs + {nre['no_execution']} records without an execution.", ""]
    out += [f"**V1. Known errors, {label}** (WP3 3.2 item 2: the 8 cm platform and the off-carriageway runs; not in any "
            "miss-rate denominator, WP3 5.3; per judge the runs judged failed on any check, of which matched and unmatched "
            "(D11), and the runs judged passed, i.e. missed; judged = the runs with a recorded execution; not evaluable "
            "(WP3 4.6, D10) is out of the denominator; the two rows after eval_v4 v1.0 are its D10 execution-layer sensitivity, "
            "beside the main reading)", ""]
    rows = []
    for scope in SCOPES:
        g = ke["groups"][scope]
        for judge in JUDGES:
            j = g["judges"][judge]
            rows.append([SCOPE_LABELS[scope], g["truth_runs"], g["no_recorded_execution"], LABELS[judge], j["judged"],
                         j["failed"], j["matched"], j["failed_unmatched"], j["passed"], j["not_evaluable"]])
            if judge == "eval_v4":
                for name, text in SENSITIVITY_ROWS:
                    s = j["sensitivity"][name]
                    rows.append([SCOPE_LABELS[scope], g["truth_runs"], g["no_recorded_execution"], f"{LABELS[judge]}, {text}",
                                 s["judged"], s["failed"], s["matched"], s["failed_unmatched"], s["passed"], s["not_evaluable"]])
    out += _md(["Known errors", "Runs", "No recorded execution (apart)", "Judge", "Judged", "Failed (any check)",
                "Matched (D11)", "Failed, unmatched", "Passed (missed)", "Not evaluable"], rows)
    d11 = ke["d11"]
    out += ["", f"Matched ({d11['citation']}): a failed known error is matched iff a failed check id of the run itself is "
            "listed: " + "; ".join(f"for {('the 8 cm platform' if k == 'platform' else 'off the carriageway')}, "
                        + " or ".join(f"`{i}`" for i in ids) for k, ids in d11["match_ids"].items())
            + " (exact ids: `S7@control` does not count); there is no parent-relative rule (a known error has no unmutated parent); "
            "`INFEASIBLE` (W2-REACH) and the execution-layer codes are failed, unmatched; verify_v3 has no predicate that "
            "corresponds to either rule, so its matched is 0 by construction and every verify_v3 failure is failed, unmatched; the "
            "augmented verifier's matched comes only from the WP2 ids above (verify_v3 contributes none). " + w["notes"]["by_construction"] + ".", ""]
    out += [f"verify_v3 judged {len(dnf['known_errors_failed_by_verify_v3'])} of the {judged_known} judged known errors "
            f"failed ({', '.join(dnf['known_errors_failed_by_verify_v3']) or 'none'}) and the others passed (the misses). The "
            f"{nre['in_known_errors']} known errors with no recorded execution are listed under V1's 'No recorded execution (apart)' "
            "and are in no count.", ""]
    s_both = ke["groups"]["both"]["judges"]["eval_v4"]["sensitivity"]
    na = dnf["eval_v4_execution_layer_not_evaluable_by_source"]
    out += ["D10 sensitivity on the known errors (eval_v4 column only; WP3 deviation D10; beside the main reading, which it does not "
            f"replace): {len(na['known_errors'])} judged known error ({', '.join(na['known_errors']) or 'none'}) has an execution layer "
            "that is not evaluable. Read (i) out of the denominator: "
            f"{s_both['execution_layer_out']['failed']} failed of {s_both['execution_layer_out']['judged']}, matched "
            f"{s_both['execution_layer_out']['matched']}, {s_both['execution_layer_out']['not_evaluable']} not evaluable; read (ii) conservatively "
            f"(the known error passes, i.e. is missed): {s_both['execution_layer_conservative']['failed']} failed of "
            f"{s_both['execution_layer_conservative']['judged']}, matched {s_both['execution_layer_conservative']['matched']}, "
            f"{s_both['execution_layer_conservative']['passed']} missed. Matched under a reading is D11 applied to the runs read as "
            "failed; a run read as passing is not matched. verify_v3 and the augmented verifier have no not-evaluable outcome.", ""]
    inf = w["infeasible"]
    out += [f"**V1b. Section 4.7, eval_v4 judged infeasible, {label}** ({inf['rule']})", ""]
    rows = []
    for g, text in INFEASIBLE_ROWS:
        d = inf["groups"][g]
        rows.append([text, d["runs"], d["judged"], d["eval_v4_infeasible"], d["overall_n_a_identified_infeasible"],
                     d["pipeline_declared"], d["pipeline_declared_and_eval_v4_infeasible"]])
    out += _md(["Group", "Runs", "Judged", "eval_v4 judged infeasible", "of which overall n/a", "Pipeline-declared INFEASIBLE",
                "Pipeline-declared and eval_v4 infeasible"], rows)
    k = inf["groups"]["known_errors"]
    out += ["", f"eval_v4 judged {k['eval_v4_infeasible']} of the {k['judged']} judged known errors infeasible, and "
            f"{inf['groups']['clean']['eval_v4_infeasible']} of the source (a) runs and {inf['groups']['deck']['eval_v4_infeasible']} of the "
            f"deck runs; it counts as a failure (WP3 4.7): {k['eval_v4_infeasible_and_matched']} of the {k['eval_v4_infeasible']} infeasible "
            "known errors are matched, through `W2-SIZE` (D11: `INFEASIBLE` itself does not match), and a C run judged infeasible would be "
            f"a false alarm (none is). {_pipeline_declared_text(inf, p['counted_runs'])}", ""]
    out += [f"**V2. False alarms per C source, {label}** (WP3 4.3: per source, never merged; k = judged failed, n = judged, "
            "Wilson 95% interval; judged = the runs with a recorded execution; eval_v4's not evaluable (D10) out of the "
            f"denominator. {w['notes']['no_error_found']})", ""]
    rows = []
    for s in SOURCES:
        d = fa[s]
        rows.append([SOURCE_LABELS[s], d["runs"], *(_kn_ci(d["judges"][j]) for j in JUDGES)])
    out += _md(["C source", "Runs", *(LABELS[j] for j in JUDGES)], rows)
    c, lit, deck = fa["clean"]["judges"], fa["clean_with_deck"]["judges"], fa["deck"]["judges"]
    s_ = c["eval_v4"]["sensitivity"]
    out += ["", "The main rows keep the four sources of WP3 3.3 apart because item 4 says \"单列报\" and 4.3 says \"分别报、不合并\"; the "
            "literal reading of item 3 (the 5 deck runs included) is shown beside them; the choice was made after seeing the numbers "
            f"and favours verify_v3 (its false alarms on the deck runs leave source (a): {_kn(lit['verify_v3'])} becomes "
            f"{_kn(c['verify_v3'])}, augmented {_kn(lit['augmented'])} becomes {_kn(c['augmented'])}, eval_v4 {_kn(lit['eval_v4'])} becomes "
            f"{_kn(c['eval_v4'])}; {src['d12']}).", ""]
    na_c = na["clean"]
    out += ["Readings beside the primary one (descriptive): verify_v3 read by the run's status (WP10 deviation D2) instead of the "
            f"verdict on the compared execution: source (a) {_kn_ci(c['verify_v3']['run_status_reading'])}, source (b) "
            f"{_kn_ci(deck['verify_v3']['run_status_reading'])} (the readings differ on "
            f"{', '.join(dnf['verify_v3_readings_differ']) or 'no run'}). eval_v4 with the runs whose execution layer is not "
            f"evaluable ({len(dnf['eval_v4_execution_layer_not_evaluable_judged_runs'])} judged runs: {len(na_c)} in source (a), "
            f"{len(na['deck'])} in source (b), {len(na['known_errors'])} known error ({', '.join(na['known_errors']) or 'none'}); "
            f"WP3 deviation D10 sensitivity, eval_v4 column only) out of the denominator: source (a) {_kn_ci(s_['execution_layer_out'])}, "
            f"source (b) {_kn_ci(deck['eval_v4']['sensitivity']['execution_layer_out'])}; read conservatively (no false alarm): source (a) "
            f"{_kn_ci(s_['execution_layer_conservative'])}, source (b) "
            f"{_kn_ci(deck['eval_v4']['sensitivity']['execution_layer_conservative'])}. eval_v4 `overall` n/a "
            f"on a judged run: {len(dnf['eval_v4_not_evaluable_judged_runs'])}.", ""]
    ids = _ids(dnf["deck_failed_check_ids"])
    out += ["The 5 c6 deck runs: eval_v4 fails all of them, on " + ids + " (runs failing on each id), and `WATER_ENTRY` (W2-WATER, the "
            f"check designed for this false positive, WP3 3.3 item 4) fails in {dnf['deck_water_entry']} of them; the augmented verifier "
            f"fails all of them as well (verify_v3 fails {dnf['deck_verify_v3_failed']} of the {p['deck']}; the WP2 ids that fail: "
            f"{_ids(dnf['deck_augmented_failed_wp2_ids'])}). WP3 3.3 item 4 expected no false alarm on them by construction; only the "
            "W2-WATER item itself raises none, and that is by construction (the check was designed for these runs), not evidence. Lane D's "
            f"note R284 (`{C6_NOTE_PATH}`, sha256 {C6_NOTE_SHA256}; its cells are the WP6 rerun's, not these 5 runs) explains `W2-MINIMAL` on "
            "the c6 template as the template's condition-flip pair (the control round has a bridge the hazard round lacks, or the reverse), "
            "a property of the template, not of the run.", ""]
    if dnf["deck_verify_v3_failed"] == p["deck"]:  # A36 (PM R318): only where verify_v3 fails every deck run
        out += [NOTE_DECK_AUGMENTED.format(n=p["deck"]), ""]
    b = fa["clean_failures_by_check"]
    ba, be = b["augmented"], b["eval_v4"]
    out += [f"**V2b. Source (a), the failed verdicts by failed check id, {label}** (the {b['runs']} runs without a known error, deck runs "
            "excluded; a run counts once on each id it fails; augmented: the WP2 ids it failed, `---` = not a WP2 check; a verify_v3 failure "
            "has no check id and is counted apart; layer: the layer the registration gives the id; template-level: a label on the check id "
            f"{', '.join('`' + i + '`' for i in b['template_level_ids'])} (the pair check), not a finding about a run; what Lane D's note "
            "R284 says of which task families is below the table)",
            ""]
    rows = [[f"`{i}`", e["layer"], e["augmented"] if e["in_augmented_verifier"] else "---", e["eval_v4"]]
            for i, e in b["ids"].items()]
    out += _md(["Failed check id", "Layer", f"Augmented, runs (of {ba['failed']} failed)", f"eval_v4 v1.0, runs (of {be['failed']} failed)"], rows)
    out += ["", f"Runs failing only on a template-level check: augmented {ba['only_template_level']} of {ba['failed']}, eval_v4 "
            f"{be['only_template_level']} of {be['failed']}; failing on a template-level check among others: augmented "
            f"{ba['with_template_level']}, eval_v4 {be['with_template_level']}; with no template-level check failed: augmented "
            f"{ba['without_template_level']}, eval_v4 {be['without_template_level']}. verify_v3 fails {ba['verify_v3_failed']} of the augmented "
            f"{ba['failed']} ({ba['verify_v3_failed_without_a_wp2_id']} of them with no WP2 id failed). Runs with a failed id of the layer (a run "
            "can fail on several): augmented "
            + ", ".join(f"{k} {v}" for k, v in ba["runs_with_a_failed_id_of_layer"].items()) + "; eval_v4 "
            + ", ".join(f"{k} {v}" for k, v in be["runs_with_a_failed_id_of_layer"].items())
            + ". The failed ids are concentrated on a few checks, `W2-MINIMAL` first.",
            "", _family_split_text(fa["clean_runs"], b["template_level_ids"]),
            "", _adjudication_text(b), ""]
    d1 = ke["groups"]["both"]["judges"]
    unm = dnf["known_errors_failed_unmatched"]["eval_v4"]
    plat = ke["groups"]["platform"]["judges"]["eval_v4"]
    road = ke["groups"]["road"]["judges"]["eval_v4"]
    no_rec = ", ".join(r["key"] for r in ke["runs"] if not r["recorded_execution"]) or "none"
    why = _unmatched_text(src, dnf["known_errors_failed_unmatched_eval_v4_detail"], unm)
    detected = (f"so \"detected by construction\" did not happen in {len(unm)} of the {plat['judged']} judged 8 cm platform runs"
                if tuple(unm) == UNMATCHED_PLATFORM_KEYS else "so \"detected by construction\" did not happen on every judged run")
    out += [f"**V3. Notes** ({label})", "",
            f"- All numbers are {label} (WP3 3.4): no reviewer verdict (WP10) is in them; they are not changed by the reviewers. "
            "The post-adjudication group is reported after the WP10 import (table V4; no page was adjudicated, "
            "WP10-expert-DEVIATIONS D8, WP3-analysis-DEVIATIONS D16).",
            f"- {w['notes']['section_8']}.",
            "- Source (a) runs have \"no known error\", they are not \"confirmed correct\" (WP3 3.3 item 3, section 8): a failed verdict "
            "there is not necessarily a false alarm; table V2b breaks the failures down by check.",
            f"- {w['notes']['by_construction']}.",
            f"- Of the {d1['eval_v4']['judged']} judged known errors {d1['eval_v4']['matched']} are matched by eval_v4 and "
            f"{d1['augmented']['matched']} by the augmented verifier ({plat['matched']} of the {plat['judged']} judged 8 cm platform runs, "
            f"{road['matched']} of the {road['judged']} off the carriageway), not all: the {len(unm)} unmatched are {_keys(unm)}, "
            f"{detected}{why}. The {nre['in_known_errors']} known errors with no episode file ({no_rec}) are counted apart (no recorded "
            "execution).",
            f"- The 5 c6 deck runs: eval_v4 fails all {p['deck']} on {_ids(dnf['deck_failed_check_ids'])} (runs failing on each id) and the augmented "
            f"verifier fails all {p['deck']} (verify_v3 {dnf['deck_verify_v3_failed']}, {_ids(dnf['deck_augmented_failed_wp2_ids'])}), none on "
            f"`WATER_ENTRY` ({dnf['deck_water_entry']}); WP3 3.3 item 4 expected no false alarm there by construction, and only the W2-WATER "
            "item itself raises none (V2 has Lane D's note R284 on `W2-MINIMAL`).",
            "- A known error is a run the registration's geometry marks (3.2 item 2); the drafter knew verify_v3's verdict on them before "
            "registration (WP3 5.3), which is why they are in no miss-rate denominator and are reported on their own. WP3 section 1 says "
            f"that verdict was a pass for all {p['known_errors']}; it was not: verify_v3 failed {len(dnf['known_errors_failed_by_verify_v3'])} of "
            f"the {judged_known} judged ({_keys(dnf['known_errors_failed_by_verify_v3'])}; "
            + ("the compared execution and the run status give the same runs" if dnf["known_errors_failed_by_verify_v3"]
               == dnf["known_errors_failed_by_verify_v3_run_status"] else "the run status gives other runs")
            + f"), passed {ke['groups']['both']['judges']['verify_v3']['passed']}, and {nre['in_known_errors']} have no recorded execution ({src['d12']}).",
            f"- Population: {p['by_set'].get('stage31', 0)} Stage 3.1 and {p['by_set'].get('site', 0)} site runs.", ""]
    if w["post_adjudication"].get("status") == "computed":
        out += post_adjudication_md(w)
    else:
        out += [f"**V4. After human adjudication.** Pending: the post-adjudication group (macros "
                f"`{w['post_adjudication']['slot']}`) is generated after {w['post_adjudication']['after']}; this slot holds "
                "no values yet.", ""]
    out += [f"**V5. Per run, the known errors and the 5 deck runs, {label}** (verdicts on the scored execution: P passed, F failed, N not "
            "evaluable; matched = D11, per judge verify_v3 / augmented / eval_v4)", ""]
    rows = []
    for r in ke["runs"]:
        if not r["recorded_execution"]:
            rows.append([r["key"], r["kind"], "no recorded execution", "---", "---", "---", "---", "---"])
            continue
        v = {j: r[j][0].upper() if r[j] != "not_evaluable" else "N" for j in JUDGES}
        m = "/".join("1" if r["matched"][j] else "0" for j in JUDGES)
        rows.append([r["key"], r["kind"], f"{r['role']} {r['exec_index']}", v["verify_v3"], v["augmented"], v["eval_v4"], m,
                     ", ".join(r["failed_check_ids"]) or "---"])
    for r in fa["deck_runs"]:
        v = {j: r[j][0].upper() if r[j] != "not_evaluable" else "N" for j in JUDGES}
        rows.append([r["key"], "deck", "---", v["verify_v3"], v["augmented"], v["eval_v4"], "---", ", ".join(r["failed_check_ids"]) or "---"])
    out += _md(["Run", "Kind", "Scored execution", "verify_v3", "augmented", "eval_v4", "Matched (v3/aug/e4)",
                "eval_v4 failed check ids"], rows)
    out += [""]
    return out
