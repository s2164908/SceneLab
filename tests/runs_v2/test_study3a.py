"""S3-B37, Study 3a offline: the source tools (allowlist, Asset Store refusal, retrieval records and
re-checks), the three arms on one need text, the grounded Scout and Surveyor loops, the survey's
completion by code, the final proposal, the blinded package, and the prompts' hygiene (no digit, no
study or arm vocabulary)."""

from __future__ import annotations

import json
import re
from decimal import Decimal
from itertools import count
from typing import Any

import pytest

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.v2.study3 import (
    AssetDraft,
    AssetNeed,
    AssetProposal,
    SurveyDraft,
    SurveyItem,
)
from scenelab.models.stage3_lock import load_stage3_lock
from scenelab.paths import prompts_dir
from scenelab.runs_v2.ma_roles import RoleCall
from scenelab.runs_v2.scheduler import Cost
from scenelab.runs_v2.scout_tools import (
    ALLOWED_HOSTS,
    TOOLS,
    RefusedUrl,
    SourceTools,
    check_url,
)
from scenelab.runs_v2.single_agent import TurnFailed, TurnResponse
from scenelab.runs_v2.study3a import (
    ARMS,
    LAST_TURN,
    Study3aArms,
    blind_cards,
    final_proposal,
    need_view,
    tool_loop,
)

NEED = AssetNeed.model_validate(
    {
        "need_id": "dev-n01",
        "family": "apartment_v1",
        "category": "furniture",
        "text": "A wooden armchair for a living room corner.",
        "size_range_m": {"x": {"min_m": 0.6, "max_m": 1.0}, "y": {"min_m": 0.7, "max_m": 1.2}},
        "polycount_cap": 20000,
        "collider_kind": "box",
        "rig": "none",
        "licence_min_tier": "tier1",
    }
)
POLY_ASSETS = {
    "ArmChair_01": {
        "name": "Arm Chair 01",
        "categories": ["furniture", "seating"],
        "tags": ["chair", "wood"],
        "polycount": 5626,
        "dimensions": [848.4, 765.8, 1065.1],
    },
    "street_lamp_01": {"name": "Street Lamp", "categories": ["lighting"], "tags": ["lamp"]},
}
CC0_TEXT = b"Creative Commons Legal Code\n\nCC0 1.0 Universal\n"


class FakeWeb:
    """The allowlisted sources as canned bytes; counts every request."""

    def __init__(self) -> None:
        self.requests: list[str] = []
        self.pages = {
            "https://api.polyhaven.com/assets?type=models": json.dumps(POLY_ASSETS).encode(),
            "https://api.polyhaven.com/info/ArmChair_01": json.dumps(
                POLY_ASSETS["ArmChair_01"]
            ).encode(),
            "https://creativecommons.org/publicdomain/zero/1.0/legalcode.txt": CC0_TEXT,
            "https://kenney.nl/assets/furniture-kit": b"<html><body><h1>Furniture Kit</h1>"
            b"<script>x()</script><p>License Creative Commons CC0</p></body></html>",
        }

    def __call__(self, url: str) -> tuple[int, bytes]:
        self.requests.append(url)
        if url in self.pages:
            return 200, self.pages[url]
        return 404, b"not found"


# --- source tools --------------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "url",
    [
        "https://assetstore.unity.com/packages/3d/props/furniture",
        "https://www.assetstore.unity.com/x",
        "https://u3d.as/abc",
        "http://api.polyhaven.com/assets",  # not https
        "https://sketchfab.com/models/1",
        "https://example.com/",
    ],
)
def test_urls_outside_the_allowlist_are_refused_before_any_request(url: str) -> None:
    web = FakeWeb()
    tools = SourceTools(web)
    with pytest.raises(RefusedUrl):
        check_url(url)
    out = tools.run("fetch_url", {"url": url})
    assert out.startswith("refused:") and web.requests == [] and tools.retrievals == []


def test_the_store_refusal_names_the_store_rule() -> None:
    with pytest.raises(RefusedUrl, match="Asset Store is never queried"):
        check_url("https://assetstore.unity.com/")


def test_every_tool_reaches_only_allowed_hosts() -> None:
    assert "assetstore.unity.com" not in ALLOWED_HOSTS
    for t in TOOLS:
        assert not re.search(r"assetstore|unity\.com", json.dumps(t)), t["name"]


def test_retrievals_are_numbered_hashed_and_served_once_per_url() -> None:
    web = FakeWeb()
    tools = SourceTools(web, clock=lambda: "2026-10-22T00:00:00+00:00")
    first = tools.run("polyhaven_search", {"query": "arm chair", "asset_type": "models"})
    again = tools.run("polyhaven_search", {"query": "wooden chair", "asset_type": "models"})
    assert first.startswith("retrieval r001 https://api.polyhaven.com/assets?type=models HTTP 200")
    assert again.startswith("retrieval r001 ")  # same URL: same retrieval, no second request
    assert web.requests == ["https://api.polyhaven.com/assets?type=models"]
    rec = tools.retrievals[0]
    assert rec.body_sha256 == sha256_hex(web.pages[rec.url]) and rec.bytes == len(
        web.pages[rec.url]
    )
    body = json.loads(first.split("\n", 1)[1])
    assert body["matches"][0]["id"] == "ArmChair_01" and body["matches"][0]["polycount"] == 5626
    # Poly Haven lists Blender's z-up axes: the third value is the height (ArmChair_01 is 1.065 m tall).
    assert body["matches"][0]["dimensions_mm"] == {"width": 848.4, "depth": 765.8, "height": 1065.1}
    info = tools.run("polyhaven_info", {"asset_id": "ArmChair_01"})
    assert info.split("\n")[1] == 'dimensions_mm {"width": 848.4, "depth": 765.8, "height": 1065.1}'
    page = tools.run("kenney_page", {"slug": "furniture-kit"})
    assert page.startswith("retrieval r003 ") and "x()" not in page and "CC0" in page


def test_recheck_fetches_again_and_compares_bytes() -> None:
    web = FakeWeb()
    tools = SourceTools(web)
    tools.run("polyhaven_info", {"asset_id": "ArmChair_01"})
    same = tools.recheck("r001")
    assert same is not None and same.same and len(web.requests) == 2
    web.pages["https://api.polyhaven.com/info/ArmChair_01"] = b"{}"
    changed = tools.recheck("r001")
    assert changed is not None and not changed.same
    assert tools.recheck("r999") is None


def test_bad_arguments_and_unknown_tools_are_tool_errors_not_crashes() -> None:
    tools = SourceTools(FakeWeb())
    assert tools.run("nope", {}).startswith("error: unknown tool")
    assert tools.run("kenney_page", {"slug": "../etc"}).startswith("error:")
    assert tools.run("github_license", {"repo": "not a repo"}).startswith("error:")
    assert tools.run("polyhaven_info", {}).startswith("error: bad arguments")


# --- the tool loop -------------------------------------------------------------------------------- #
def _turn(blocks: list[dict[str, Any]], tokens: int = 1000) -> TurnResponse:
    return TurnResponse(
        content=blocks, input_tokens_total=tokens, usd=Decimal("0.001"), stop_reason="end_turn"
    )


class ScriptedTurns:
    """A tool-using context: replies in order, recording each request."""

    def __init__(self, *replies: TurnResponse | Exception) -> None:
        self.replies = list(replies)
        self.requests: list[dict[str, Any]] = []
        self.ids = count(1)

    def __call__(self, request: dict[str, Any]) -> TurnResponse:
        self.requests.append(json.loads(json.dumps(request)))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def use(name: str, **args: Any) -> dict[str, Any]:
    return {"type": "tool_use", "id": f"tu_{name}_{len(args)}", "name": name, "input": args}


def text(value: Any) -> dict[str, Any]:
    return {"type": "text", "text": value if isinstance(value, str) else json.dumps(value)}


def test_the_loop_runs_tools_until_a_text_reply() -> None:
    turns = ScriptedTurns(
        _turn([use("polyhaven_search", query="chair", asset_type="models")]), _turn([text("done")])
    )
    out = tool_loop(
        turns,
        system="s",
        user="u",
        tools=SourceTools(FakeWeb()),
        max_turns=4,
        max_input_tokens=100_000,
    )
    assert (
        out.outcome == "ok"
        and out.text == "done"
        and out.turns == 2
        and out.usd == Decimal("0.002")
    )
    second = turns.requests[1]["messages"]
    assert second[1]["role"] == "assistant" and second[2]["content"][0]["type"] == "tool_result"
    assert second[2]["content"][0]["content"].startswith("retrieval r001")


def test_the_last_turn_says_tools_no_longer_run() -> None:
    turns = ScriptedTurns(*[_turn([use("polyhaven_search", query="x", asset_type="models")])] * 3)
    out = tool_loop(
        turns,
        system="s",
        user="u",
        tools=SourceTools(FakeWeb()),
        max_turns=3,
        max_input_tokens=100_000,
    )
    assert out.outcome == "turn_cap"
    last = turns.requests[-1]["messages"][-1]["content"]
    assert last[-1] == {"type": "text", "text": LAST_TURN}


def test_a_large_prompt_makes_the_next_turn_the_last() -> None:
    turns = ScriptedTurns(
        _turn([use("polyhaven_search", query="x", asset_type="models")], tokens=90_000),
        _turn([text("{}")]),
    )
    out = tool_loop(
        turns,
        system="s",
        user="u",
        tools=SourceTools(FakeWeb()),
        max_turns=10,
        max_input_tokens=100_000,
    )
    assert (
        out.outcome == "ok"
        and turns.requests[-1]["messages"][-1]["content"][-1]["text"] == LAST_TURN
    )


def test_three_failed_turns_end_the_loop() -> None:
    fail = TurnFailed("x", usd=Decimal("0.01"), outcome="empty")
    out = tool_loop(
        ScriptedTurns(fail, fail, fail),
        system="s",
        user="u",
        tools=SourceTools(FakeWeb()),
        max_turns=10,
        max_input_tokens=100_000,
    )
    assert out.outcome == "no_reply" and out.usd == Decimal("0.03") and len(out.failures) == 3


# --- the arms ------------------------------------------------------------------------------------- #
DRAFT = {
    "name": "Arm Chair 01",
    "url": "https://polyhaven.com/a/ArmChair_01",
    "source": "polyhaven",
    "spdx": "CC0-1.0",
    "redistribution": "allowed",
    "ai_input_restriction": "unrestricted",
    "dimensions_m": {"x": 0.848, "y": 1.065, "z": 0.766},
    "polycount": 5626,
    "rationale": "A wooden armchair within the size range.",
    "citations": ["r001", "r002"],
}


class ToolFree:
    def __init__(self) -> None:
        self.calls: list[RoleCall] = []

    def __call__(self, call: RoleCall) -> tuple[str, Cost]:
        self.calls.append(call)
        if "abstain with `INSUFFICIENT_EVIDENCE` instead" in call.system:
            reply: dict[str, Any] = {
                "need_id": "dev-n01",
                "suggestions": [{"name": "A chair", "description": "Poly Haven has one, CC0."}],
            }
        else:
            reply = {"need_id": "dev-n01", "drafts": [{**DRAFT, "citations": []}]}
        return "```json\n" + json.dumps(reply) + "\n```", Cost(calls=1, usd=Decimal("0.002"))


def _survey(verdict: str) -> dict[str, Any]:
    return {
        "need_id": "dev-n01",
        "items": [
            {
                "draft_index": 0,
                "verdict": verdict,
                "spdx": "CC0-1.0",
                "licence_retrieval_id": "r003",
                "redistribution": "allowed",
                "ai_input_restriction": "unrestricted",
                "dimensions_m": {"x": 0.85, "y": 1.07, "z": 0.77},
                "dimensions_check": "match",
                "units_axis": "millimetres in the API; y up",
                "polycount": 5626,
                "textures": "4k maps",
                "rig_facts": None,
                "limitations": "Carved detail; check the collider.",
                "citations": ["r002", "r003"],
            }
        ],
    }


def _arms(scout: ScriptedTurns, surveyor: ScriptedTurns, web: FakeWeb | None = None) -> Study3aArms:
    lock = load_stage3_lock()
    role = lock.roles["asset_scout"]
    the_web = web or FakeWeb()
    return Study3aArms(
        call=ToolFree(),
        scout=scout,
        surveyor=surveyor,
        tools=lambda: SourceTools(the_web),
        model_id=role.model_id,
        effort=str(role.effort),
        max_output_tokens=role.max_output_tokens,
        max_input_tokens=role.max_input_tokens,
    )


def _grounded_turns(survey_verdict: str) -> tuple[ScriptedTurns, ScriptedTurns]:
    scout = ScriptedTurns(
        _turn([use("polyhaven_search", query="armchair", asset_type="models")]),
        _turn([use("polyhaven_info", asset_id="ArmChair_01")]),
        _turn(
            [text({"need_id": "dev-n01", "drafts": [DRAFT], "store_queries": ["wooden armchair"]})]
        ),
    )
    surveyor = ScriptedTurns(
        _turn(
            [
                use(
                    "fetch_url",
                    url="https://creativecommons.org/publicdomain/zero/1.0/legalcode.txt",
                )
            ]
        ),
        _turn([text(_survey(survey_verdict))]),
    )
    return scout, surveyor


def test_the_tool_free_arms_read_the_same_need_text() -> None:
    arms = _arms(ScriptedTurns(), ScriptedTurns())
    none = arms.answer(NEED, "none")
    cite = arms.answer(NEED, "cite")
    calls = arms.call.calls  # type: ignore[attr-defined]
    assert calls[0].blocks == calls[1].blocks
    assert json.loads(calls[0].blocks[0]["text"]) == {"request": need_view(NEED)}
    assert need_view(NEED)[
        "licence_accepted"
    ] == "permissive_only" and "licence_min_tier" not in need_view(NEED)
    assert none.outcome == cite.outcome == "ok"
    assert none.final is not None and none.final["suggestions"][0]["name"] == "A chair"
    assert cite.final is not None and cite.final["drafts"][0]["spdx"] == "CC0-1.0"
    assert {c.role for c in calls} == {"asset_scout"}
    assert calls[0].effort == "high" and calls[0].max_output_tokens == 16384
    assert "JSON schema of the reply" in calls[0].system and '"suggestions"' in calls[0].system
    assert none.prompt_sha256.keys() == {"asset_none"} and cite.prompt_sha256.keys() == {
        "asset_cite"
    }


def test_the_grounded_arm_scouts_surveys_and_completes_the_report() -> None:
    web = FakeWeb()
    scout, surveyor = _grounded_turns("confirmed")
    rec = _arms(scout, surveyor, web).answer(NEED, "grounded")
    assert rec.outcome == "ok" and rec.survey_outcome == "ok" and rec.turns == 5
    assert rec.prompt_sha256.keys() == {"asset_scout", "asset_surveyor"}
    assert [r["retrieval_id"] for r in rec.retrievals] == ["r001", "r002", "r003"]
    assert rec.grounding == [
        {
            "cited": 2,
            "unknown_citations": [],
            "host_is_source": True,
            "url_retrieved": False,
            "url_in_cited_body": False,
        }
    ]
    survey = rec.survey
    assert survey is not None and survey["licence_text_sha256"] == [sha256_hex(CC0_TEXT)]
    assert {r["retrieval_id"] for r in survey["rechecks"]} == {"r001", "r002", "r003"}
    assert all(r["same"] for r in survey["rechecks"])
    assert rec.final == rec.reply  # confirmed: the Scout's draft stands
    v_user = json.loads(surveyor.requests[0]["messages"][0]["content"][0]["text"])
    assert v_user["drafts"][0]["name"] == "Arm Chair 01"
    assert [r["retrieval_id"] for r in v_user["cited_retrievals"]] == ["r001", "r002"]
    # The Surveyor's context is its own: it starts from the need and the drafts, not the Scout's turns.
    assert len(surveyor.requests[0]["messages"]) == 1


def test_a_rejected_draft_is_dropped_and_the_arm_abstains() -> None:
    scout, surveyor = _grounded_turns("rejected")
    rec = _arms(scout, surveyor).answer(NEED, "grounded")
    assert (
        rec.final is not None
        and rec.final["drafts"] == []
        and rec.final["abstain"] == "INSUFFICIENT_EVIDENCE"
    )
    assert rec.final["store_queries"] == ["wooden armchair"]


def test_a_corrected_draft_takes_the_surveyors_values() -> None:
    scout = AssetProposal.model_validate({"need_id": "n", "drafts": [{**DRAFT, "spdx": "MIT"}]})
    item = SurveyItem.model_validate(_survey("corrected")["items"][0])
    from scenelab.contracts.v2.study3 import SurveyReport

    report = SurveyReport(need_id="n", items=[item], licence_text_sha256=[None])
    out = final_proposal(scout, report)
    assert out.drafts[0].spdx == "CC0-1.0" and out.drafts[0].dimensions_m is not None
    assert set(out.drafts[0].citations) == {"r001", "r002", "r003"}
    assert final_proposal(scout, None) == scout  # no survey: the Scout's drafts stand


def test_an_unparsed_scout_reply_is_recorded_without_a_survey() -> None:
    scout = ScriptedTurns(_turn([text("I could not decide.")]))
    rec = _arms(scout, ScriptedTurns()).answer(NEED, "grounded")
    assert rec.outcome == "unparsed" and rec.final is None and rec.survey is None


def test_every_arm_has_a_record_shape_for_the_ledger() -> None:
    scout, surveyor = _grounded_turns("confirmed")
    arms = _arms(scout, surveyor)
    recs = [arms.answer(NEED, a) for a in ARMS]
    assert [r.arm for r in recs] == list(ARMS)
    for r in recs:
        body = r.as_json()
        json.dumps(body)
        assert body["need_id"] == "dev-n01" and body["started_at"] and body["finished_at"]


# --- the reply contracts ------------------------------------------------------------------------- #
def test_a_proposal_gives_drafts_or_abstains() -> None:
    with pytest.raises(ValueError):
        AssetProposal.model_validate({"need_id": "n", "drafts": [], "abstain": None})
    with pytest.raises(ValueError):
        AssetProposal.model_validate(
            {"need_id": "n", "drafts": [DRAFT], "abstain": "INSUFFICIENT_EVIDENCE"}
        )
    with pytest.raises(ValueError):
        AssetProposal.model_validate({"need_id": "n", "drafts": [DRAFT] * 4})
    with pytest.raises(ValueError):
        AssetDraft.model_validate({**DRAFT, "url": "ftp://x"})
    assert SurveyDraft.model_validate(_survey("confirmed")).items[0].verdict == "confirmed"


def test_reply_schemas_say_nothing_about_arms_or_studies() -> None:
    from scenelab.contracts.v2.study3 import PlainProposal

    for model in (AssetProposal, PlainProposal, SurveyDraft):
        schema = json.dumps(model.model_json_schema()).lower()
        for word in ("arm", "grounded", "study", "hypothes", "defect", "ablation", "ungrounded"):
            assert not re.search(rf"\b{word}", schema), (model.__name__, word)


# --- blinding ------------------------------------------------------------------------------------- #
def test_the_blinded_cards_hide_the_arm_and_keep_a_key() -> None:
    scout, surveyor = _grounded_turns("confirmed")
    arms = _arms(scout, surveyor)
    recs = [arms.answer(NEED, a).as_json() for a in ARMS]
    cards, key = blind_cards(recs, seed=7)
    again, key2 = blind_cards(recs, seed=7)
    assert cards == again and key == key2 and len(cards) == 3
    assert {k["arm"] for k in key.values()} == set(ARMS)
    blob = json.dumps(cards)
    for word in ("grounded", "cite", "none", "r001", "retrieval", "prompt_sha256", "usd", "survey"):
        assert word not in blob, word
    assert {c["card_id"] for c in cards} == set(key)


# --- prompts and lock ------------------------------------------------------------------------------ #
STUDY3_PROMPTS = sorted((prompts_dir() / "v2" / "study3").glob("*.md"))


@pytest.mark.parametrize("path", STUDY3_PROMPTS, ids=lambda p: p.name)
def test_study3_prompts_carry_no_number_or_design_words(path: Any) -> None:
    body = path.read_text(encoding="utf-8")
    assert not re.search(r"[1-9]", body), "a digit could carry a constant (L-gate)"
    lowered = body.lower()
    for word in (
        "defect",
        "hypothes",
        "study",
        "arm ",
        "grounded",
        "ablation",
        "experiment",
        "seeded",
    ):
        assert word not in lowered, word


def test_the_lock_has_the_asset_roles_on_the_stage3_model() -> None:
    lock = load_stage3_lock()
    for name in ("asset_scout", "asset_surveyor"):
        role = lock.roles[name]
        assert role.model_id == "claude-haiku-5-5" and role.effort == "high"
        assert role.max_input_tokens <= 100_000 and role.max_output_tokens == 16384
