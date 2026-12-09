"""A reply carries one JSON answer: chatter after the first object is set aside, a second answer is refused."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scenelab.models.reply_parse import (
    AmbiguousReply,
    healed_of,
    parse_first_object,
    trailing_of,
)

OBJECT = {"capability": 8, "nested": {"a": [1, 2, {"b": "}"}]}}
TEXT = json.dumps(OBJECT)


def test_a_clean_reply_and_a_fenced_one_have_nothing_set_aside() -> None:
    assert parse_first_object(TEXT) == parse_first_object(f"  {TEXT}\n")
    parsed = parse_first_object(f"```json\n{TEXT}\n```")
    assert (
        parsed.obj == OBJECT
        and parsed.trailing_text_chars == 0
        and parsed.trailing_text_sha256 is None
    )


def test_harmless_trailing_prose_is_accepted_and_recorded() -> None:
    chatter = "I kept the hurdle at 0.25 m; note {braces} and [brackets] that are not JSON."
    parsed = parse_first_object(f"{TEXT}\n\n{chatter}")
    assert parsed.obj == OBJECT
    assert parsed.trailing_text_chars == len(chatter)
    assert parsed.trailing_text_sha256 == hashlib.sha256(chatter.encode()).hexdigest()
    # the pilot failure: a JSON object followed by text that made first-{ to last-} slicing fail
    assert parse_first_object(f"{TEXT} Done. {{see above}}").obj == OBJECT
    assert trailing_of(f"{TEXT} bye") == (3, hashlib.sha256(b"bye").hexdigest())


def test_a_second_json_object_is_ambiguous() -> None:
    with pytest.raises(AmbiguousReply):
        parse_first_object(f'{TEXT}\nActually, use this instead: {{"capability": 9}}')
    with pytest.raises(AmbiguousReply):
        parse_first_object(f"{TEXT} {TEXT}")
    with pytest.raises(AmbiguousReply):
        parse_first_object(f'{TEXT}\n[{{"capability": 9}}]')


def test_a_code_fence_with_json_after_the_object_is_ambiguous() -> None:
    with pytest.raises(AmbiguousReply):
        parse_first_object(f'{TEXT}\n\nCorrected:\n```json\n{{"capability": 9}}\n```')
    with pytest.raises(AmbiguousReply):
        parse_first_object(f"```json\n{TEXT}\n```\nor\n```\n[1, 2]\n```")


def test_an_incomplete_or_missing_object_is_still_an_error() -> None:
    for bad in ("", "no json here", '{"capability": 8', "[1, 2]"):
        with pytest.raises(ValueError):
            parse_first_object(bad)
    assert trailing_of("no json here") == (None, None)


def test_the_call_record_shows_what_was_set_aside_and_omits_it_otherwise() -> None:
    from scenelab.runs_v2.provider import CallRecord

    def record(**extra):
        return CallRecord(
            seq=0,
            role="compiler",
            prompt_sha256="a" * 64,
            model_id="m",
            effort=None,
            outcome="ok",
            attempts=1,
            input_tokens=1,
            output_tokens=1,
            usd="0",
            usage_known=True,
            **extra,
        )

    assert "trailing_text_chars" not in record().as_json()
    row = record(trailing_text_chars=5, trailing_text_sha256="b" * 64).as_json()
    assert row["trailing_text_chars"] == 5 and row["trailing_text_sha256"] == "b" * 64


def _provider(*, flag: bool, reply: str):
    from decimal import Decimal

    from scenelab.models.adapters import ProviderResult
    from scenelab.models.stage3_lock import load_stage3_lock
    from scenelab.runs_v2.ma_roles import RoleCall
    from scenelab.runs_v2.provider import ProviderModelCall, roles_model_id

    class Adapter:
        def complete(self, request):
            return ProviderResult(text=reply, input_tokens=10, output_tokens=5)

    model = load_stage3_lock().model(roles_model_id())
    rows: list[dict] = []
    provider = ProviderModelCall(
        Adapter(),  # type: ignore[arg-type]
        model,
        sink=lambda record: rows.append(record.as_json()),
        record_trailing_text=flag,
    )
    provider(
        RoleCall(
            role="compiler",
            prompt_sha256="a" * 64,
            system="s",
            blocks=[{"type": "text", "text": "b"}],
            effort="high",
            max_output_tokens=100,
        )
    )
    assert Decimal(rows[0]["usd"]) >= 0
    return rows[0]


def test_a_v2_configured_provider_never_emits_the_trailing_fields() -> None:
    reply = f"{TEXT}\n\nHere is why I chose this."
    default = _provider(flag=False, reply=reply)
    assert "trailing_text_chars" not in default and "trailing_text_sha256" not in default
    stage31 = _provider(flag=True, reply=reply)
    assert stage31["trailing_text_chars"] == len("Here is why I chose this.")
    assert (
        stage31["trailing_text_sha256"] == hashlib.sha256(b"Here is why I chose this.").hexdigest()
    )
    # a clean reply sets nothing aside, with the flag on as well
    assert "trailing_text_chars" not in _provider(flag=True, reply=TEXT)


FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "stage31" / "premature-close"


def test_an_object_that_closes_too_early_with_one_surplus_brace_is_healed_and_recorded() -> None:
    """DEC-98: the live failure: one surplus brace closed the root before `bodies`."""
    early = '{"scene":{"zones":{"z":{"owner":"o"}}}},"bodies":[{"id":"ball"}],"units":"m"}'
    parsed = parse_first_object(early)
    assert parsed.obj == {
        "scene": {"zones": {"z": {"owner": "o"}}},
        "bodies": [{"id": "ball"}],
        "units": "m",
    }
    assert parsed.healed_braces == 1 and early[parsed.healed_at] == "}"
    assert parsed.healed_at == early.index(',"bodies"') - 1
    assert parsed.trailing_text_chars == 0 and parsed.trailing_text_sha256 is None
    assert healed_of(early) == (parsed.healed_at, 1)
    assert healed_of(TEXT) == (None, None)
    # fenced, and a closing fence after the object
    assert parse_first_object(f"```json\n{early}\n```").healed_braces == 1


@pytest.mark.parametrize(
    "name", sorted(path.stem for path in FIXTURES.glob("*.txt")), ids=lambda n: n
)
def test_the_recorded_live_failures_heal_to_the_one_object_the_model_wrote(name: str) -> None:
    text = (FIXTURES / f"{name}.txt").read_text()
    parsed = parse_first_object(text)
    assert parsed.healed_braces == 1
    assert text[parsed.healed_at : parsed.healed_at + 1] == "}"  # the surplus one
    # the healed object is the whole reply: removing the brace and decoding it gives the same object
    assert json.loads(text[: parsed.healed_at] + text[parsed.healed_at + 1 :]) == parsed.obj
    assert "bodies" in parsed.obj or "actors" in parsed.obj  # the keys that had fallen outside


def test_no_heal_for_two_answers_two_stray_braces_a_brace_elsewhere_or_a_truncated_reply() -> None:
    from scenelab.models.reply_parse import PrematureClose

    # two stray braces (the early close and another at the end): one removal cannot make one object
    two = '{"scene":{"z":{"o":1}}},"bodies":[{"id":"ball"}],"units":{"m":1}}}'
    with pytest.raises(PrematureClose) as raised:
        parse_first_object(two)
    assert '"bodies"' in str(raised.value) and "second JSON answer" not in str(raised.value)
    assert healed_of(two) == (None, None)
    # the early close and a further missing closer: the healed text is still incomplete
    with pytest.raises(PrematureClose):
        parse_first_object('{"a":{"b":1}},"c":{"d":2,"e":3}')
    # a stray brace elsewhere (after the root closed correctly): never a heal
    elsewhere = '{"a":1,"b":{"c":2}}}'
    assert parse_first_object(elsewhere).healed_braces == 0
    # two genuine answers keep AmbiguousReply, whether or not a comma sits between them
    for answers in (f"{TEXT} {TEXT}", f"{TEXT}, {TEXT}", f'{TEXT}\nActually: {{"capability": 9}}'):
        with pytest.raises(AmbiguousReply, match="second JSON answer"):
            parse_first_object(answers)
    # a truncated reply is an error, not a heal
    cut = '{"scene":{"z":{"o":1}}},"bodies":[{"id":"ba'
    with pytest.raises(PrematureClose):
        parse_first_object(cut)
    assert healed_of(cut) == (None, None)
    # a comma followed by prose is not a premature close
    assert parse_first_object(f"{TEXT}, and that is all.").obj == OBJECT


def test_the_call_record_carries_the_heal_only_when_one_happened() -> None:
    early = '{"scene":{"z":{"o":1}}},"bodies":[],"units":"m"}'
    healed = _provider(flag=True, reply=early)
    assert healed["reply_healed_braces"] == 1
    assert healed["reply_healed_at"] == early.index(',"bodies"') - 1
    assert "reply_healed_braces" not in _provider(flag=True, reply=TEXT)
    assert "reply_healed_braces" not in _provider(flag=False, reply=early)
