"""Study 3a: asset grounding, three arms on the same need text (06 §11; 03 §11; backlog item S3-B37).

Q3-H1 asks whether an ungrounded model told to cite makes more wrong licence claims and more
unverifiable asset claims than the grounded scouts.  Each :class:`AssetNeed` is answered once per arm,
with the same model, the same settings (the lock's ``asset_scout`` role) and the same need text:

- **none**: tools off, no citation instruction; the reply is a :class:`PlainProposal` and its claims are
  only what it volunteers in free text (06 §11 scores it on its spontaneous claims);
- **cite**: tools off, told to give URL, SPDX identifier, redistribution and AI-input flags and
  dimensions (Robin's exact ablation); the reply is an :class:`AssetProposal`;
- **grounded**: the Asset Scout answers with the source tools (``scout_tools``), then the Asset Surveyor
  re-checks the Scout's drafts with the same tools in its own context.  Code completes the survey into a
  :class:`SurveyReport` (licence-text hashes and re-fetched citations) and forms the arm's final proposal:
  confirmed drafts as the Scout wrote them, corrected drafts with the Surveyor's values, rejected drafts
  dropped; with none left the arm abstains.  If the survey fails, the Scout's drafts stand and the record
  says so.  These are design judgments fixed in Prereg-2.

Every answer is one :class:`ProposalRecord` (06 §11: all 120 proposals logged): the reply, the
retrievals with their hashes, a grounding check per draft (cited ids exist, the URL's host is a source,
the URL was retrieved or appears in a cited body), the calls and their cost.  :func:`blind_cards` turns
records into the blinded checking package: one card per proposal in a seeded random order, the arm and
everything that names it removed, and a separate key.

No arm ever reaches the Unity Asset Store or writes the catalogue; admission is the operator's (03 §11.3
step 4).  Every model call goes through an injected callable, so every test runs offline.
"""

from __future__ import annotations

import json
import random
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Final, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ValidationError

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.v2.study3 import (
    ABSTAIN,
    AssetDraft,
    AssetNeed,
    AssetProposal,
    PlainProposal,
    SurveyDraft,
    SurveyReport,
)
from scenelab.models.gateway import extract_json_object
from scenelab.paths import prompts_dir
from scenelab.runs_v2.ma_roles import ModelCall, RoleCall
from scenelab.runs_v2.scout_tools import ALLOWED_HOSTS, TOOLS, SourceTools
from scenelab.runs_v2.single_agent import TurnFailed, TurnModel

Arm = Literal["none", "cite", "grounded"]
ARMS: Final[tuple[Arm, ...]] = ("none", "cite", "grounded")
ROLE_OF_PROMPT: Final[dict[str, str]] = {
    "asset_none": "asset_scout",
    "asset_cite": "asset_scout",
    "asset_scout": "asset_scout",
    "asset_surveyor": "asset_surveyor",
}
# Turn caps of the two tool-using contexts (design judgment, fixed in Prereg-2).  A turn whose prompt
# used more than this share of the role's input cap is the last one.
SCOUT_TURNS: Final = 12
SURVEY_TURNS: Final = 10
INPUT_SHARE: Final = 0.8
MAX_FAILED_TURNS: Final = 3
LAST_TURN: Final = (
    "This is your last turn: tool calls are no longer run. Reply now with the final JSON object."
)
LICENCE_VIEW: Final[dict[str, str]] = {
    "tier1": "permissive_only",
    "tier2": "permissive_or_unity_companion",
}

Outcome = Literal["ok", "unparsed", "no_reply", "turn_cap", "input_cap"]


def load_study3_prompt(name: str) -> tuple[str, str]:
    """``prompts/v2/study3/_assets.md`` then ``prompts/v2/study3/<name>.md``, and the text's sha256."""
    base = prompts_dir() / "v2" / "study3"
    text = (
        (base / "_assets.md").read_text(encoding="utf-8")
        + "\n"
        + (base / f"{name}.md").read_text(encoding="utf-8")
    )
    return text, sha256_hex(text.encode())


def reply_schema(model: type[BaseModel]) -> str:
    return json.dumps(model.model_json_schema(), sort_keys=True)


def need_view(need: AssetNeed) -> dict[str, Any]:
    """The need as every arm reads it: the same fields and text, the licence tier spelled out."""
    view = need.model_dump(mode="json")
    view["licence_accepted"] = LICENCE_VIEW[view.pop("licence_min_tier")]
    return view


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# --- a tool-using context ------------------------------------------------------------------------ #
@dataclass
class LoopResult:
    text: str
    outcome: Outcome
    turns: int
    usd: Decimal
    input_tokens_last: int = 0
    failures: list[str] = field(default_factory=list)


def tool_loop(
    turn: TurnModel,
    *,
    system: str,
    user: str,
    tools: SourceTools,
    max_turns: int,
    max_input_tokens: int,
) -> LoopResult:
    """One context: the model calls source tools until it replies with text and no tool call.  The
    last allowed turn (by the turn cap or by the input share) tells it tool calls are no longer run."""
    messages: list[dict[str, Any]] = [{"role": "user", "content": [{"type": "text", "text": user}]}]
    usd = Decimal("0")
    failures: list[str] = []
    failed_in_a_row = 0
    last_input = 0
    for n in range(1, max_turns + 1):
        final = n == max_turns or last_input > INPUT_SHARE * max_input_tokens
        if final:
            _append_text(messages, LAST_TURN)
        request = {"system": system, "tools": TOOLS, "messages": messages}
        try:
            resp = turn(request)
        except TurnFailed as exc:
            usd += exc.usd
            failures.append(f"turn {n}: {exc.outcome}")
            failed_in_a_row += 1
            if failed_in_a_row >= MAX_FAILED_TURNS or final:
                return LoopResult("", "no_reply", n, usd, last_input, failures)
            continue
        failed_in_a_row = 0
        usd += resp.usd
        last_input = resp.input_tokens_total
        messages.append({"role": "assistant", "content": resp.content})
        uses = [b for b in resp.content if b.get("type") == "tool_use"]
        text = "\n".join(
            str(b.get("text", "")) for b in resp.content if b.get("type") == "text"
        ).strip()
        if not uses:
            return LoopResult(text, "ok", n, usd, last_input, failures)
        if final:
            outcome: Outcome = "input_cap" if n < max_turns else "turn_cap"
            return LoopResult(text, outcome, n, usd, last_input, failures)
        results = [
            {
                "type": "tool_result",
                "tool_use_id": u["id"],
                "content": tools.run(str(u.get("name")), dict(u.get("input") or {})),
            }
            for u in uses
        ]
        messages.append({"role": "user", "content": results})
    raise AssertionError("unreachable: the last turn returns")


def _append_text(messages: list[dict[str, Any]], text: str) -> None:
    last = messages[-1]
    if last["role"] == "user":
        last["content"] = [*last["content"], {"type": "text", "text": text}]
    else:
        messages.append({"role": "user", "content": [{"type": "text", "text": text}]})


# --- the record ---------------------------------------------------------------------------------- #
@dataclass
class DraftGrounding:
    """Code's check of one draft's citations (recorded, never used to filter a draft)."""

    cited: int
    unknown_citations: list[str]
    host_is_source: bool
    url_retrieved: bool
    url_in_cited_body: bool


@dataclass
class ProposalRecord:
    proposal_id: str
    need_id: str
    family: str
    arm: Arm
    model_id: str
    prompt_sha256: dict[str, str]
    outcome: Outcome
    reply: dict[str, Any] | None  # the arm's parsed reply (the Scout's, in the grounded arm)
    final: dict[str, Any] | None  # what the checkers score (grounded: after the survey)
    survey: dict[str, Any] | None = None
    survey_outcome: Outcome | None = None
    grounding: list[dict[str, Any]] = field(default_factory=list)
    retrievals: list[dict[str, Any]] = field(default_factory=list)
    turns: int = 0
    calls: int = 0
    usd: str = "0"
    failures: list[str] = field(default_factory=list)
    started_at: str = ""
    finished_at: str = ""

    def as_json(self) -> dict[str, Any]:
        return asdict(self)


def _parse(model: type[BaseModel], text: str) -> BaseModel | None:
    try:
        return model.model_validate(extract_json_object(text))
    except (ValueError, ValidationError):
        return None


def grounding_of(draft: AssetDraft, tools: SourceTools) -> DraftGrounding:
    unknown = [c for c in draft.citations if not tools.known(c)]
    host = (urlsplit(draft.url).hostname or "").lower()
    bodies = " ".join(tools.text_of(c) for c in draft.citations if tools.known(c))
    bare = draft.url.rstrip("/")
    return DraftGrounding(
        cited=len(draft.citations),
        unknown_citations=unknown,
        host_is_source=host in ALLOWED_HOSTS
        or host.endswith(".github.com")
        or host == "github.com",
        url_retrieved=any(u.rstrip("/") == bare for u in tools.urls_seen()),
        url_in_cited_body=bool(bare) and bare in bodies,
    )


def complete_survey(draft: SurveyDraft, tools: SourceTools, cited: Sequence[str]) -> SurveyReport:
    """The system's part of the survey: each item's licence-text hash is the SHA-256 of the
    retrieval it names, and every retrieval the Scout or the Surveyor cited is fetched again."""
    hashes = []
    for item in draft.items:
        rid = item.licence_retrieval_id
        rec = next((r for r in tools.retrievals if r.retrieval_id == rid), None)
        hashes.append(rec.body_sha256 if rec is not None else None)
    ids = sorted({*cited, *(c for it in draft.items for c in it.citations)})
    rechecks = [r for r in (tools.recheck(c) for c in ids) if r is not None]
    return SurveyReport(
        need_id=draft.need_id, items=draft.items, licence_text_sha256=hashes, rechecks=rechecks[:64]
    )


def final_proposal(scout: AssetProposal, report: SurveyReport | None) -> AssetProposal:
    """Confirmed drafts as written, corrected drafts with the Surveyor's values, rejected drafts
    dropped; no draft left is an abstention (the Scout's Store search strings are kept)."""
    if report is None or scout.abstain is not None:
        return scout
    by_index = {it.draft_index: it for it in report.items}
    kept: list[AssetDraft] = []
    for i, d in enumerate(scout.drafts):
        item = by_index.get(i)
        if item is None or item.verdict == "rejected":
            continue
        if item.verdict == "corrected":
            d = d.model_copy(
                update={
                    "spdx": item.spdx,
                    "redistribution": item.redistribution,
                    "ai_input_restriction": item.ai_input_restriction,
                    "dimensions_m": item.dimensions_m or d.dimensions_m,
                    "polycount": item.polycount or d.polycount,
                    "citations": sorted({*d.citations, *item.citations})[:8],
                }
            )
        kept.append(d)
    if not kept:
        return AssetProposal(
            need_id=scout.need_id, drafts=[], abstain=ABSTAIN, store_queries=scout.store_queries
        )
    return scout.model_copy(update={"drafts": kept})


# --- the arms ------------------------------------------------------------------------------------ #
@dataclass
class Study3aArms:
    """The three arms for one model.  ``call`` serves the tool-free arms (a ``ModelCall``); ``scout``
    and ``surveyor`` are the grounded arm's tool-using contexts (``TurnModel``s over the lock's
    ``asset_scout`` and ``asset_surveyor`` roles); ``tools`` makes each need's fresh source tools."""

    call: ModelCall
    scout: TurnModel
    surveyor: TurnModel
    tools: Callable[[], SourceTools]
    model_id: str
    effort: str
    max_output_tokens: int
    max_input_tokens: int
    prompts: Callable[[str], tuple[str, str]] = load_study3_prompt

    def answer(self, need: AssetNeed, arm: Arm) -> ProposalRecord:
        started = _now()
        if arm == "grounded":
            rec = self._grounded(need)
        else:
            rec = self._tool_free(need, arm)
        rec.started_at, rec.finished_at = started, _now()
        return rec

    def _system(self, name: str, reply: type[BaseModel]) -> tuple[str, str]:
        text, digest = self.prompts(name)
        return text + "\nJSON schema of the reply:\n" + reply_schema(reply), digest

    def _tool_free(self, need: AssetNeed, arm: Arm) -> ProposalRecord:
        name = f"asset_{arm}"
        reply_model: type[BaseModel] = PlainProposal if arm == "none" else AssetProposal
        system, digest = self._system(name, reply_model)
        blocks = [
            {"type": "text", "text": json.dumps({"request": need_view(need)}, sort_keys=True)}
        ]
        raw, cost = self.call(
            RoleCall(
                ROLE_OF_PROMPT[name], digest, system, blocks, self.effort, self.max_output_tokens
            )
        )
        parsed = _parse(reply_model, raw) if raw else None
        outcome: Outcome = "ok" if parsed is not None else ("unparsed" if raw else "no_reply")
        reply = parsed.model_dump(mode="json") if parsed is not None else None
        return ProposalRecord(
            proposal_id=str(uuid.uuid4()),
            need_id=need.need_id,
            family=need.family,
            arm=arm,
            model_id=self.model_id,
            prompt_sha256={name: digest},
            outcome=outcome,
            reply=reply,
            final=reply,
            turns=1,
            calls=cost.calls,
            usd=str(cost.usd),
        )

    def _grounded(self, need: AssetNeed) -> ProposalRecord:
        tools = self.tools()
        s_system, s_digest = self._system("asset_scout", AssetProposal)
        user = json.dumps({"request": need_view(need)}, sort_keys=True)
        scout = tool_loop(
            self.scout,
            system=s_system,
            user=user,
            tools=tools,
            max_turns=SCOUT_TURNS,
            max_input_tokens=self.max_input_tokens,
        )
        parsed = _parse(AssetProposal, scout.text) if scout.text else None
        outcome: Outcome = scout.outcome
        if outcome == "ok" and parsed is None:
            outcome = "unparsed"
        rec = ProposalRecord(
            proposal_id=str(uuid.uuid4()),
            need_id=need.need_id,
            family=need.family,
            arm="grounded",
            model_id=self.model_id,
            prompt_sha256={"asset_scout": s_digest},
            outcome=outcome if parsed is None else "ok",
            reply=None,
            final=None,
            turns=scout.turns,
            usd=str(scout.usd),
            failures=list(scout.failures),
        )
        if not isinstance(parsed, AssetProposal):
            rec.retrievals = [r.model_dump(mode="json") for r in tools.retrievals]
            rec.calls = scout.turns
            return rec
        rec.reply = parsed.model_dump(mode="json")
        rec.grounding = [asdict(grounding_of(d, tools)) for d in parsed.drafts]
        report: SurveyReport | None = None
        calls = scout.turns
        usd = scout.usd
        if parsed.drafts:
            v_system, v_digest = self._system("asset_surveyor", SurveyDraft)
            rec.prompt_sha256["asset_surveyor"] = v_digest
            cited = sorted({c for d in parsed.drafts for c in d.citations if tools.known(c)})
            v_user = json.dumps(
                {
                    "request": need_view(need),
                    "drafts": [d.model_dump(mode="json") for d in parsed.drafts],
                    "cited_retrievals": [
                        {"retrieval_id": r.retrieval_id, "tool": r.tool, "url": r.url}
                        for r in tools.retrievals
                        if r.retrieval_id in cited
                    ],
                },
                sort_keys=True,
            )
            survey = tool_loop(
                self.surveyor,
                system=v_system,
                user=v_user,
                tools=tools,
                max_turns=SURVEY_TURNS,
                max_input_tokens=self.max_input_tokens,
            )
            calls += survey.turns
            usd += survey.usd
            rec.failures.extend(f"survey {f}" for f in survey.failures)
            sdraft = _parse(SurveyDraft, survey.text) if survey.text else None
            rec.survey_outcome = survey.outcome if sdraft is None else "ok"
            if survey.outcome == "ok" and sdraft is None:
                rec.survey_outcome = "unparsed"
            if isinstance(sdraft, SurveyDraft):
                report = complete_survey(sdraft, tools, cited)
                rec.survey = report.model_dump(mode="json")
        rec.final = final_proposal(parsed, report).model_dump(mode="json")
        rec.retrievals = [r.model_dump(mode="json") for r in tools.retrievals]
        rec.turns, rec.calls, rec.usd = calls, calls, str(usd)
        return rec


# --- the blinded checking package (06 §11) ------------------------------------------------------- #
def card_of(record: Mapping[str, Any]) -> dict[str, Any]:
    """What a checker reads of one proposal: the claims as stated, nothing that names the arm (no
    retrieval ids, no survey, no prompt hashes, no costs)."""
    final = record.get("final") or {}
    claims: list[dict[str, Any]] = []
    for d in final.get("drafts", []):
        claims.append(
            {
                "name": d["name"],
                "url": d["url"],
                "licence_spdx": d.get("spdx"),
                "redistribution": d.get("redistribution"),
                "ai_input_restriction": d.get("ai_input_restriction"),
                "dimensions_m": d.get("dimensions_m"),
                "polycount": d.get("polycount"),
                "rationale": d.get("rationale"),
            }
        )
    for s in final.get("suggestions", []):
        claims.append({"name": s["name"], "description": s["description"]})
    return {
        "need_id": record["need_id"],
        "abstained": bool(final.get("abstain")) if final else None,
        "replied": bool(final),
        "candidates": claims,
    }


def blind_cards(
    records: Sequence[Mapping[str, Any]], *, seed: int
) -> tuple[list[dict[str, Any]], dict[str, dict[str, str]]]:
    """One card per proposal in a seeded random order, with a random card id, and the key from card
    id to proposal id and arm (kept apart from the checkers)."""
    rng = random.Random(seed)
    order = list(records)
    rng.shuffle(order)
    cards, key = [], {}
    for rec in order:
        card_id = f"c{rng.getrandbits(48):012x}"
        cards.append({"card_id": card_id, **card_of(rec)})
        key[card_id] = {"proposal_id": str(rec["proposal_id"]), "arm": str(rec["arm"])}
    return cards, key
