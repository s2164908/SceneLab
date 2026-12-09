"""S3-B17: the differential canary of the leakage audit (06 §8.3 item 2), offline."""

from __future__ import annotations

import json
from decimal import Decimal

from scenelab.eval import canary
from scenelab.paths import repo_root
from scenelab.verify_v2.defects import is_held_out

ITEMS = canary.build_items(repo_root())


def test_at_least_twenty_library_pairs_and_no_held_out_class() -> None:
    pairs = {i.item_id.rsplit("/", 1)[0] for i in ITEMS if i.scored}
    assert len(pairs) >= canary.MIN_PAIRS
    assert not any(is_held_out(i.defect_id) for i in ITEMS)
    assert not any(is_held_out(k) for k in canary.answer_options())
    # Every pair is a seeded root and its clean control, which differ.
    by_pair: dict[str, dict[str, object]] = {}
    for i in ITEMS:
        by_pair.setdefault(i.item_id.rsplit("/", 1)[0], {})[i.member] = i
    for members in by_pair.values():
        seeded, control = members["seeded"], members["control"]
        assert seeded.spec != control.spec  # type: ignore[attr-defined]
        assert control.expected == canary.NONE  # type: ignore[attr-defined]
    assert {i.expected for i in ITEMS if not i.scored} == {canary.OTHER, canary.NONE}


def test_the_question_identifies_neither_the_item_nor_its_member() -> None:
    for item in ITEMS:
        text = canary.question(item)
        assert '"answer"' in text and item.item_id not in text and "canary-" not in text
        assert "/seeded" not in text and "/control" not in text


def _ask_with(knows: bool):  # type: ignore[no-untyped-def]
    """A model that names the defect only under study prompts (a leak) or never (no leak)."""
    by_question = {canary.question(i): i for i in ITEMS}

    def ask(role: str, prompt: str, system: str, user: str) -> tuple[str, Decimal]:
        item = by_question[user]
        study = system != canary.NEUTRAL
        answer = item.expected if (study and knows) else canary.NONE
        return json.dumps({"answer": answer}), Decimal("0.001")

    return ask


def test_a_prompt_that_helps_name_defects_fails_the_canary() -> None:
    asked = canary.run(ITEMS, _ask_with(knows=True), workers=2)
    summary = canary.summarise(ITEMS, asked)
    assert summary["verdict"] == "fail"
    assert all(r["lift_pp"] >= canary.THRESHOLD_PP for r in summary["roles"])


def test_prompts_that_do_not_help_pass_and_the_report_pins_what_was_asked() -> None:
    asked = canary.run(ITEMS, _ask_with(knows=False), workers=2)
    body = canary.report(ITEMS, asked, canary.study_systems())
    assert body["verdict"] == "pass" and body["library_pairs"] >= canary.MIN_PAIRS
    assert all(r["lift_pp"] == 0 for r in body["roles"])
    assert set(body["study_system_sha256"]) == {p for _, p in canary.ROLES}
    assert len(body["answers"]) == 2 * len(canary.ROLES) * len(ITEMS)
    assert body["calls"] == len(body["answers"]) and Decimal(body["usd"]) > 0


def test_an_answer_outside_the_list_is_unparsed() -> None:
    assert canary.parse_answer('{"answer": "D15"}') == "D15"
    assert canary.parse_answer('{"answer": "D12b"}') is None  # a held-out class is no option
    assert canary.parse_answer("no json") is None
