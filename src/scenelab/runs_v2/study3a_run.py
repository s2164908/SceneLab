"""Study 3a's run tool (06 §11; the Prereg-2 readiness snapshot's H4): every need in every arm, once, logged, and
the blinded checking package at the end.  ``scenelab study3a`` drives it; ``scripts/study3_dev_run.py`` stays the
development dry run.

Like the campaign harness (``runs_v2.campaign``), it runs from a config and keeps a ledger in its raw directory:

* **Refusals before anything is touched.**  A ``study`` run needs ``prereg2_sha256`` (06 §8.6: no Study 3 config
  runs until Prereg-2 is public) and its build tag, reads the study needs (``needs_3a.json``) only, in every arm,
  and needs the Study 3a section of ``config/study3.lock.json`` to equal what the code and files give today.  A
  ``dev`` run reads development needs only (ids ``dev-...``), never a study need, and needs no Prereg-2.
* **The order** (design judgment, fixed in Prereg-2): the needs in a seeded random order, and each need's arms in a
  seeded random order, one after the other.  The answers to one need are minutes apart, so a source that changes
  during the run changes the arms of a need alike (the analysis pairs by need).
* **The ledger.**  ``header.json`` freezes the inputs on the first chunk; a later chunk whose inputs differ is
  ATTENTION.  ``proposals.jsonl`` gets one ``ProposalRecord`` per proposal as it completes (all 120 logged, 06 §11);
  ``ledger.jsonl`` a ``start`` line before each and a ``done`` line after it, so a proposal a dead process left
  unfinished is logged ``interrupted`` and asked again.  Its calls stay in ``calls.jsonl`` and count against the
  budget.
* **The budget** (``--budget-usd``, every live run's cap) is checked against the calls' US$ so far.  A proposal
  starts only if the spend plus the dearest completed proposal of its arm stays within it, so the cap is exceeded by
  at most one proposal, the first of its arm (bounded by the turn and output caps).  A cap that binds stops the
  chunk as ATTENTION; it is raised by running again with a larger ``--budget-usd`` (DEC-45), which is not frozen.
* **The package.**  When every proposal is in: ``package/cards.jsonl`` (``study3a.blind_cards``, seeded by
  ``blind_seed``), with the key apart in ``key/key.json``.  The checkers receive the package directory alone.
* **Status** is outcome-free (06 §7): proposals done and left, interruptions, spend; never a reply.

Exit codes as ``campaign-v2``'s: 0 complete, 1 proposals remain, 2 refused, 3 ATTENTION.
"""

from __future__ import annotations

import json
import random
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Final, Literal, Protocol

from pydantic import Field, StringConstraints, model_validator

from scenelab.contracts.common import ContractModel, hash_json, sha256_hex
from scenelab.contracts.v2.study3 import AssetNeed, AssetProposal, PlainProposal, SurveyDraft
from scenelab.runs_v2 import scout_tools, study3a
from scenelab.runs_v2.campaign import CampaignBusy, campaign_owner
from scenelab.runs_v2.provider import ProviderAborted
from scenelab.runs_v2.study3a import ARMS, Arm, ProposalRecord, blind_cards

NEEDS_REL: Final = "docs/stage3/study3/needs_3a.json"
DEV_NEEDS_REL: Final = "docs/stage3/study3/dev_needs_3a.json"
LOCK_REL: Final = "config/study3.lock.json"
LOCK_ROLES: Final = ("asset_scout", "asset_surveyor")

EXIT_COMPLETE: Final = 0
EXIT_REMAINING: Final = 1
EXIT_REFUSED: Final = 2
EXIT_ATTENTION: Final = 3


class Study3aConfig(ContractModel):
    """One Study 3a run: its needs, arms and seeds, and for the study the Prereg-2 it runs under."""

    schema_version: Literal["1.0"] = "1.0"
    run_id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9._-]{0,63}$")]
    mode: Literal["study", "dev"]
    needs: str  # repository-relative
    arms: list[Arm] = Field(default_factory=lambda: list(ARMS))
    order_seed: int
    blind_seed: int
    build_tag: str | None = None  # study: HEAD must be this tag, with a clean tree
    prereg2_sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")] | None = None

    @model_validator(mode="after")
    def _mode_rules(self) -> Study3aConfig:
        if not self.arms or len(set(self.arms)) != len(self.arms):
            raise ValueError("arms: at least one, each at most once")
        if self.mode == "study":
            if self.prereg2_sha256 is None:
                raise ValueError("Study 3a runs only once Prereg-2 is public (prereg2_sha256)")
            if self.build_tag is None:
                raise ValueError("a study run runs only from its Prereg-2 build tag (build_tag)")
            if self.needs != NEEDS_REL:
                raise ValueError(f"a study run reads the study needs, {NEEDS_REL}")
            if sorted(self.arms) != sorted(ARMS):
                raise ValueError(f"a study run answers every need in every arm {ARMS}")
        return self


def lock_section(repo: Path) -> dict[str, Any]:
    """The Study 3a part of ``config/study3.lock.json`` as the code and files give it today
    (``scripts/study3_pools.py lock`` writes it)."""
    needs = {}
    for rel in (NEEDS_REL, DEV_NEEDS_REL):
        path = repo / rel
        needs[path.name] = sha256_hex(path.read_bytes()) if path.is_file() else None
    return {
        "needs_sha256": needs,
        "arms": list(study3a.ARMS),
        "prompts_sha256": {
            name: study3a.load_study3_prompt(name)[1]
            for name in ("asset_none", "asset_cite", "asset_scout", "asset_surveyor")
        },
        "reply_schemas_sha256": {
            m.__name__: hash_json(m.model_json_schema())
            for m in (AssetProposal, PlainProposal, SurveyDraft, AssetNeed)
        },
        "source_tools_sha256": hash_json(scout_tools.TOOLS),
        "allowed_hosts": sorted(scout_tools.ALLOWED_HOSTS),
        "scout_turns": study3a.SCOUT_TURNS,
        "survey_turns": study3a.SURVEY_TURNS,
        "lock_roles": list(LOCK_ROLES),
    }


def load_needs(repo: Path, config: Study3aConfig) -> list[AssetNeed]:
    """The config's needs; ``ValueError`` if the mode does not allow them."""
    doc = json.loads((repo / config.needs).read_text(encoding="utf-8"))
    needs = [AssetNeed.model_validate(n) for n in doc["needs"]]
    ids = [n.need_id for n in needs]
    if not needs or len(set(ids)) != len(ids):
        raise ValueError(f"{config.needs}: no needs, or a need id twice")
    if config.mode == "dev":
        study = {n["need_id"] for n in json.loads((repo / NEEDS_REL).read_text())["needs"]}
        if any(i in study or not i.startswith("dev-") for i in ids):
            raise ValueError(
                "a dev run reads development needs only (ids dev-...), never a study need"
            )
    elif any(i.startswith("dev-") for i in ids):
        raise ValueError("a study run never reads a development need")
    return needs


def lock_refusals(repo: Path) -> list[str]:
    """A study run's lock check: the committed Study 3a section against today's code and files."""
    path = repo / LOCK_REL
    if not path.is_file():
        return [f"no {LOCK_REL}"]
    committed = json.loads(path.read_text(encoding="utf-8")).get("study3a") or {}
    now = lock_section(repo)
    return [
        f"{LOCK_REL}: study3a.{k} differs from the files"
        for k in sorted(now)
        if committed.get(k) != now[k]
    ]


def schedule(needs: Sequence[AssetNeed], arms: Sequence[Arm], seed: int) -> list[tuple[str, Arm]]:
    """The proposals in run order: the needs shuffled, then each need's arms shuffled (seeded)."""
    rng = random.Random(seed)
    order = [n.need_id for n in needs]
    rng.shuffle(order)
    plan: list[tuple[str, Arm]] = []
    for need_id in order:
        mine = [a for a in ARMS if a in arms]
        rng.shuffle(mine)
        plan += [(need_id, a) for a in mine]
    return plan


def key_of(need_id: str, arm: str) -> str:
    return f"{need_id}/{arm}"


def header_of(
    repo: Path,
    config: Study3aConfig,
    plan: Sequence[tuple[str, Arm]],
    frozen: Mapping[str, Any],
) -> dict[str, Any]:
    """What a run freezes on its first chunk and every later chunk must read the same: the config, the needs, the
    lock, the schedule, and ``frozen`` (the model, the models lock, the build commit)."""
    lock = repo / LOCK_REL
    return {
        "kind": "study3a_run",
        "config": config.model_dump(mode="json"),
        "needs_sha256": sha256_hex((repo / config.needs).read_bytes()),
        "study3_lock_sha256": sha256_hex(lock.read_bytes()) if lock.is_file() else None,
        "schedule_sha256": hash_json([list(p) for p in plan]),
        "proposals": len(plan),
        **frozen,
    }


class Answerer(Protocol):
    def answer(self, need: AssetNeed, arm: Arm) -> ProposalRecord: ...


class RunBusy(RuntimeError):
    """Another process runs this raw directory."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _append(path: Path, row: Mapping[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")


def spent_usd(raw: Path) -> Decimal:
    """Every call's US$ in the run's call log (``calls.jsonl``), interrupted proposals' calls included."""
    return sum((Decimal(str(c["usd"])) for c in _jsonl(raw / "calls.jsonl")), Decimal("0"))


def _done(raw: Path) -> dict[str, dict[str, Any]]:
    return {key_of(r["need_id"], r["arm"]): r for r in _jsonl(raw / "proposals.jsonl")}


@contextmanager
def _owner(raw: Path) -> Iterator[None]:
    """One process per raw directory (the campaign's flock, X4)."""
    try:
        with campaign_owner(raw):
            yield
    except CampaignBusy as exc:
        raise RunBusy(f"{raw} is owned by another run") from exc


def open_run(raw: Path, header: Mapping[str, Any]) -> str | None:
    """Write the header on the first chunk; on a later one, why it differs (ATTENTION), or None."""
    path = raw / "header.json"
    if not path.is_file():
        path.write_text(json.dumps(header, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        return None
    then = json.loads(path.read_text(encoding="utf-8"))
    differs = sorted(k for k in {*then, *header} if then.get(k) != header.get(k))
    return f"the run's frozen inputs changed since its first chunk: {differs}" if differs else None


def _log_interrupted(raw: Path, done: Mapping[str, Any]) -> None:
    """A start with neither a done nor an interrupted line after it was left by a dead process."""
    rows = _jsonl(raw / "ledger.jsonl")
    starts = Counter(r["key"] for r in rows if r.get("type") == "start")
    closed = Counter(r["key"] for r in rows if r.get("type") == "interrupted")
    for key, n in sorted(starts.items()):
        open_starts = n - closed[key] - (1 if key in done else 0)
        for _ in range(open_starts):
            _append(raw / "ledger.jsonl", {"type": "interrupted", "key": key, "at": _now()})


def run_chunk(
    config: Study3aConfig,
    needs: Sequence[AssetNeed],
    raw: Path,
    header: Mapping[str, Any],
    arms: Callable[[], Answerer],
    *,
    budget_usd: Decimal,
    max_proposals: int | None = None,
) -> tuple[dict[str, Any], int]:
    """One chunk: up to ``max_proposals`` proposals in schedule order, then the package once every one is in.
    ``arms`` builds the answerer when the first proposal is due (the live one opens the provider)."""
    plan = schedule(needs, config.arms, config.order_seed)
    by_id = {n.need_id: n for n in needs}
    raw.mkdir(parents=True, exist_ok=True)
    with _owner(raw):
        reason = open_run(raw, header)
        if reason is not None:
            return {"attention": reason}, EXIT_ATTENTION
        ledger = raw / "ledger.jsonl"
        done = _done(raw)
        _log_interrupted(raw, done)
        _append(ledger, {"type": "chunk", "at": _now(), "budget_usd": str(budget_usd)})
        answerer: Answerer | None = None
        asked = 0
        stop: str | None = None
        for need_id, arm in plan:
            key = key_of(need_id, arm)
            if key in done:
                continue
            if max_proposals is not None and asked >= max_proposals:
                break
            spent = spent_usd(raw)
            dearest = max(
                (Decimal(r["usd"]) for r in done.values() if r["arm"] == arm),
                default=Decimal("0"),
            )
            if spent >= budget_usd or spent + dearest > budget_usd:
                stop = (
                    f"the run's budget binds: US${spent} spent, a {arm} proposal has cost up to US${dearest}, "
                    f"cap US${budget_usd} (raise --budget-usd under DEC-45)"
                )
                break
            if answerer is None:
                answerer = arms()
            _append(ledger, {"type": "start", "key": key, "at": _now()})
            try:
                rec = answerer.answer(by_id[need_id], arm).as_json()
            except ProviderAborted as exc:
                stop = f"the provider stopped the run: {exc}"
                break
            _append(raw / "proposals.jsonl", rec)
            _append(
                ledger,
                {"type": "done", "key": key, "at": _now(), "proposal_id": rec["proposal_id"]},
            )
            done[key] = rec
            asked += 1
        if stop is not None:
            _append(ledger, {"type": "stop", "at": _now(), "reason": stop})
            code = EXIT_ATTENTION
        elif len(done) == len(plan):
            write_package(raw, [done[key_of(*p)] for p in plan], config.blind_seed)
            code = EXIT_COMPLETE
        else:
            code = EXIT_REMAINING
        summary = {
            **status_of(raw, plan, budget_usd),
            "asked": asked,
            **({"attention": stop} if stop else {}),
        }
        return summary, code


def write_package(raw: Path, records: Sequence[Mapping[str, Any]], seed: int) -> None:
    """The blinded checking package (06 §11): the cards in ``package/``, the key apart in ``key/``."""
    cards, key = blind_cards(records, seed=seed)
    (raw / "package").mkdir(exist_ok=True)
    (raw / "key").mkdir(exist_ok=True)
    (raw / "package" / "cards.jsonl").write_text(
        "".join(json.dumps(c, sort_keys=True) + "\n" for c in cards), encoding="utf-8"
    )
    (raw / "key" / "key.json").write_text(
        json.dumps(key, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )


def status_of(
    raw: Path, plan: Sequence[tuple[str, Arm]], budget_usd: Decimal | None = None
) -> dict[str, Any]:
    """Outcome-free (06 §7): proposals in and left, interruptions and spend; never a reply."""
    keys = {key_of(*p) for p in plan}
    done = keys & set(_done(raw))
    rows = _jsonl(raw / "ledger.jsonl")
    return {
        "proposals": len(plan),
        "done": len(done),
        "left": len(keys - done),
        "interrupted": sum(1 for r in rows if r.get("type") == "interrupted"),
        "spent_usd": str(spent_usd(raw)),
        **({"budget_usd": str(budget_usd)} if budget_usd is not None else {}),
        "package": (raw / "package" / "cards.jsonl").is_file(),
    }
