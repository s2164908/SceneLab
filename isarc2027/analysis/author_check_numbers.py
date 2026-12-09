"""A13 (rewrite v5): the author check of the census classification as numbers, for the paper's AuthorCheck* macros.

Input, committed and read only: another lane's scored author check (``data/v4/census/author_check.json``, made by
``study/author_check/report.py``; its rules in ``data/v4/census/RULES.md`` section 5).  One of the paper's authors
answered three questions on 30 pages, one generated scene per page, drawn per stratum from the census rows with a
fixed seed: question 1 is compared with rule 4 (off the carriageway), question 2 with the table half of rule 5 (table
height); question 3 (anything else implausible) is not scored: its notes are split into observations, each checked
against the spec and the build, and no rate is given for it.

``author_check_numbers(inputs)`` is the dict ``make_all`` stores as ``review_v1.json`` key ``author_check``; the
macros (``analysis/paper_numbers.py``, names ``AuthorCheck*``) read it.  Nothing is rescored: the counts are the
file's, and they are checked against each other and against the file's per-page rows (agree + disagree = compared;
compared + not applicable + cannot tell + yes / no on a page where the rule has no result = pages; the answers sum to
the pages; the strata drawn sum to the pages and each is min(PER_STRATUM, frame) with shortfall max(0, PER_STRATUM -
frame), PER_STRATUM being ``study/author_check/sample.py``'s (read only, macro ``AuthorCheckPerStratum``); the verdict
counts sum to the observations; the rater says it is one of the paper's authors; the author check is of this
census.json).  Any break raises ``ReviewError``.  The agreement is k/n; its percentage exists only when n > 0 and its
Wilson 95% interval only when n >= ``WILSON_MIN_N`` (both registered by the data, ``author_check_rate_numbers``).
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from analysis.fault_census import CENSUS, WILSON_MIN_N
from analysis.manifest import sha256_file
from analysis.paper_numbers import AUTHOR_CHECK_RATER
from analysis.review_v1 import ReviewError
from analysis.stats import wilson_interval
from study.author_check.sample import PER_STRATUM  # the configured per-stratum sample size: read only, another lane's

AUTHOR_CHECK: Final = "data/v4/census/author_check.json"
SCHEMA: Final = "isarc27-author-check/v1"
STRATA: Final = ("lane", "size", "neither")  # the sample's strata, in the file's (sample.py) order
# (per-page key, summary key in the file, key in the derived dict): the two scored questions
QUESTIONS: Final = (("q1", "q1_vs_rule4", "q1"), ("q2", "q2_vs_rule5_table", "q2"))
ANSWERS: Final = ("yes", "no", "cannot_tell", "not_applicable")
Q3_ANSWERS: Final = ("yes", "no", "cannot_tell")
# study/author_check/report.py VERDICTS, with the derived dict's keys
VERDICTS: Final = (("holds in the spec/build", "holds"), ("form or sketch artefact", "artefact"),
                   ("not checkable from the spec", "not_checkable"), ("not checked", "not_checked"))
HAS_RESULT: Final = ("hit", "not_hit")  # a per-page rule_status with which the rule gives the question a result
# the per-page rule_status values that alone decide whether a yes / no answer agrees (q2's "hit" is rule 5's, which a
# deck out of range also gives, while q2 compares the table only)
DECIDES: Final = {"q1": ("hit", "not_hit"), "q2": ("not_hit",)}


def load_author_check_inputs(root: Path) -> dict[str, Any]:
    return {"author_check": json.loads((root / AUTHOR_CHECK).read_text(encoding="utf-8")),
            "author_check_sha256": sha256_file(root / AUTHOR_CHECK), "census_sha256": sha256_file(root / CENSUS)}


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise ReviewError(f"author check: {message}")


def _count(value: object, what: str) -> int:
    _need(isinstance(value, int) and not isinstance(value, bool) and value >= 0, f"{what} is not a count: {value!r}")
    return value  # type: ignore[return-value]


def _sample_size(strata: Mapping[str, Mapping[str, int]], per_stratum: int | None = None) -> None:
    """Every stratum drew the configured size (``study/author_check/sample.py`` PER_STRATUM; a smaller frame is drawn
    whole) and its shortfall is what that leaves.  The macros' meanings say "the PER_STRATUM per stratum" and
    ``AuthorCheckPerStratum`` is the constant, so a file drawn at another size must not be given those words."""
    size = PER_STRATUM if per_stratum is None else per_stratum
    for name, v in strata.items():
        _need(v["drawn"] == min(size, v["frame"]),
              f"stratum {name}: drew {v['drawn']}, not min({size} per stratum, frame {v['frame']})")
        _need(v["shortfall"] == max(0, size - v["frame"]),
              f"stratum {name}: shortfall {v['shortfall']} is not max(0, {size} per stratum - frame {v['frame']})")


def _question(doc: Mapping, key: str, summary_key: str, pages: Sequence[Mapping]) -> dict[str, Any]:
    s = doc[summary_key]
    n_pages = _count(s["pages"], f"{key} pages")
    compared, agree, disagree = (_count(s[k], f"{key} {k}") for k in ("compared", "agree", "disagree"))
    cannot_tell, not_applicable = _count(s["cannot_tell"], f"{key} cannot_tell"), _count(
        s["not_applicable_answered"], f"{key} not_applicable_answered")
    yes_no_no_result = _count(s["rule_no_result_answered_yes_no"], f"{key} rule_no_result_answered_yes_no")
    answers = s["answers"]
    _need(set(answers) <= set(ANSWERS), f"{key}: answers {sorted(answers)} are not of {ANSWERS}")
    answered = {a: _count(answers.get(a, 0), f"{key} answers {a}") for a in ANSWERS}
    _need(n_pages == len(pages), f"{key}: {n_pages} pages, the file has {len(pages)}")
    _need(agree + disagree == compared, f"{key}: agree {agree} + disagree {disagree} is not compared {compared}")
    _need(compared + not_applicable + cannot_tell + yes_no_no_result == n_pages,
          f"{key}: compared {compared} + not applicable {not_applicable} + cannot tell {cannot_tell} + yes / no with "
          f"no rule result {yes_no_no_result} is not the pages {n_pages}")
    _need(sum(answered.values()) == n_pages, f"{key}: the answers {answered} do not sum to the pages {n_pages}")
    _need(answered["not_applicable"] == not_applicable and answered["cannot_tell"] == cannot_tell,
          f"{key}: the not-applicable / cannot-tell answers are not the counts given")
    _need(answered["yes"] + answered["no"] == compared + yes_no_no_result,
          f"{key}: the yes / no answers are not compared + yes / no with no rule result")
    _need(len(s["disagreements"]) == disagree, f"{key}: {len(s['disagreements'])} disagreements listed, {disagree} "
          "counted")
    agreement = s["agreement"]
    if compared == 0:
        _need(agreement is None, f"{key}: an agreement with nothing compared")
    else:
        _need(isinstance(agreement, (int, float)) and not isinstance(agreement, bool)
              and abs(agreement - agree / compared) < 1e-12,
              f"{key}: agreement {agreement!r} is not {agree}/{compared}")
    # the per-page rows give the same counts
    outcomes = Counter(p[key]["outcome"] for p in pages)
    _need(set(outcomes) <= {"agree", "disagree", "cannot_tell", "not_applicable", "rule_no_result"},
          f"{key}: per-page outcomes {sorted(outcomes)}")
    _need((outcomes["agree"], outcomes["disagree"], outcomes["cannot_tell"], outcomes["not_applicable"],
           outcomes["rule_no_result"]) == (agree, disagree, cannot_tell, not_applicable, yes_no_no_result),
          f"{key}: the per-page outcomes {dict(outcomes)} are not the counts given")
    _need(Counter(p[key]["answer"] for p in pages) == Counter({a: n for a, n in answered.items() if n}),
          f"{key}: the per-page answers are not the counts given")
    no_result = sum(p[key]["rule_status"] not in HAS_RESULT for p in pages)
    status = Counter(p[key]["rule_status"] for p in pages)
    # a yes / no answer agrees with the rule's per-page status where that status decides the compared value
    # (study/author_check/score.py): q1 compares rule 4's own status, so yes agrees exactly with "not_hit" and no with
    # "hit"; q2 compares only the table half of rule 5, whose status is rule 5's (table or deck): "not_hit" has the
    # table in range (yes agrees, no disagrees), while "hit" may be a deck-only hit, so either outcome stands there
    for p in pages:
        a = p[key]
        if a["answer"] in ("yes", "no") and a["rule_status"] in DECIDES[key]:
            want = "agree" if (a["answer"] == "yes") == (a["rule_status"] == "not_hit") else "disagree"
            _need(a["outcome"] == want, f"{key} page {p['page']}: answer {a['answer']} with rule {a['rule_status']} "
                  f"is {a['outcome']}, not {want}")
    _need(no_result == s["rule_no_result_pages"], f"{key}: {no_result} pages with no rule result, "
          f"{s['rule_no_result_pages']} given")
    # the mismatches between the not-applicable answer and the rule
    mm = doc["not_applicable_mismatch"][key]
    na_has_result = [p["page"] for p in pages if p[key]["outcome"] == "not_applicable"
                     and p[key]["rule_status"] in HAS_RESULT]
    _need(sorted(i["page"] for i in mm["author_not_applicable_rule_has_result"]) == na_has_result
          == sorted(i["page"] for i in s["not_applicable_but_rule_has_result"]),
          f"{key}: the pages answered not applicable where the rule has a result differ")
    _need(len(mm["author_yes_no_rule_has_no_result"]) == yes_no_no_result,
          f"{key}: the pages answered yes / no where the rule has no result differ")
    out: dict[str, Any] = {
        "compared": compared, "agree": agree, "disagree": disagree, "not_applicable": not_applicable,
        "cannot_tell": cannot_tell, "yes": answered["yes"], "no": answered["no"],
        "rule_no_result_pages": no_result,
        "rule_hit": status["hit"], "rule_not_hit": status["not_hit"],
        "agreement": None if compared == 0 else agree / compared,
        "mismatch": {"not_applicable_rule_has_result": len(na_has_result),
                     "yes_no_rule_has_no_result": yes_no_no_result},
    }
    if compared >= WILSON_MIN_N:
        out["wilson95"] = list(wilson_interval(agree, compared))
    return out


def author_check_numbers(inputs: Mapping[str, Any]) -> dict[str, Any]:
    """The ``author_check`` dict of ``review_v1.json``."""
    try:
        return _author_check(inputs)
    except (KeyError, TypeError, IndexError, ValueError, AttributeError) as error:
        if isinstance(error, ReviewError):
            raise
        raise ReviewError(f"author check: malformed input ({error!r})") from None


def _author_check(inputs: Mapping[str, Any]) -> dict[str, Any]:
    doc = inputs["author_check"]
    _need(doc["schema"] == SCHEMA, f"schema {doc['schema']!r} is not {SCHEMA!r}")
    if "census_sha256" in inputs:
        _need(doc["inputs"]["census_sha256"] == inputs["census_sha256"], f"the author check is not of this {CENSUS}")
    pages = doc["pages"]
    n = len(pages)
    _need(n > 0 and sorted(p["page"] for p in pages) == list(range(1, n + 1)), "the pages are not numbered 1..N")
    sample = doc["sample"]
    _need(set(sample) == set(STRATA), f"strata {sorted(sample)} are not {STRATA}")
    strata = {s: {k: _count(sample[s][k], f"stratum {s} {k}") for k in ("frame", "drawn", "shortfall")}
              for s in STRATA}
    _need(sum(v["drawn"] for v in strata.values()) == n, f"the strata drawn {[v['drawn'] for v in strata.values()]} "
          f"do not sum to the pages {n}")
    by_stratum = Counter(p["stratum"] for p in pages)
    _need(all(by_stratum[s] == strata[s]["drawn"] for s in STRATA) and set(by_stratum) <= set(STRATA),
          f"the pages per stratum {dict(by_stratum)} are not the strata drawn")
    _need(all(v["drawn"] <= v["frame"] for v in strata.values()), "a stratum drew more than its frame")
    _need(all(v["shortfall"] == 0 or v["drawn"] == v["frame"] for v in strata.values()),
          "a stratum with a shortfall did not draw its whole frame")
    _sample_size(strata)
    questions = {name: _question(doc, key, summary_key, pages) for key, summary_key, name in QUESTIONS}

    q3 = doc["q3"]
    _need(set(q3["answers"]) == set(Q3_ANSWERS), f"q3 answers {sorted(q3['answers'])} are not {Q3_ANSWERS}")
    q3_answers = {a: _count(q3["answers"][a], f"q3 {a}") for a in Q3_ANSWERS}
    _need(sum(q3_answers.values()) == n, f"q3: the answers {q3_answers} do not sum to the pages {n}")
    _need(Counter(p["q3"]["answer"] for p in pages) == Counter({a: k for a, k in q3_answers.items() if k}),
          "q3: the per-page answers are not the counts given")
    noted = {p["page"] for p in pages if p["q3"]["note"] or p["q3"]["answer"] == "yes"}
    _need(sorted(x["page"] for x in q3["notes"]) == sorted(noted), "q3: the notes are not the noted pages")
    observations = q3["observations"]
    _need(all("verdict" in o and "per_page" not in o for o in observations),
          "q3: an observation without a single verdict (the verdict counts are of observations)")
    verdicts = Counter(o["verdict"] for o in observations)
    _need(set(verdicts) <= {v for v, _ in VERDICTS}, f"q3: verdicts {sorted(verdicts)} are not of the report's")
    by_verdict = {key: verdicts[v] for v, key in VERDICTS}
    _need(sum(by_verdict.values()) == len(observations), "q3: the verdict counts do not sum to the observations")
    _need(set().union(*(o["pages"] for o in observations)) == noted if observations else not noted,
          "q3: the observations do not cover exactly the noted pages")

    rater = doc["rater"]
    _need(_count(rater["raters"], "raters") == 1, f"{rater['raters']} raters: the macros are worded for one")
    _need(isinstance(rater["who"], str) and rater["who"].startswith(AUTHOR_CHECK_RATER)
          and "not an independent" in rater["who"],
          f"rater.who {rater['who']!r} does not say \"{AUTHOR_CHECK_RATER}, not an independent ...\": the macros' "
          "meanings are worded for one of the paper's authors, not independent of the study")
    seed = doc["inputs"]["seed"]
    _need(isinstance(seed, int) and not isinstance(seed, bool), f"seed {seed!r} is not an integer")
    versions = [v["version"] for v in doc["form"]["versions"]]
    _need(len(set(versions)) == len(versions) > 0, f"pack versions {versions}")
    return {
        "source": {"path": AUTHOR_CHECK, "schema": doc["schema"], "score_schema": doc["inputs"]["score_schema"],
                   **({"sha256": inputs["author_check_sha256"]} if "author_check_sha256" in inputs else {})},
        "census_sha256": doc["inputs"]["census_sha256"],
        "pages": n,
        "scenes": n,  # one generated scene per page
        "strata": list(STRATA),
        "per_stratum": PER_STRATUM,
        "sample": strata,
        **questions,
        "q3": {"scored": False, **q3_answers, "notes": len(q3["notes"]), "observations": len(observations),
               "verdicts": by_verdict},
        "raters": rater["raters"],
        "rater": rater["who"],
        "seed": seed,
        "pack_versions": len(versions),
    }
