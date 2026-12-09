"""Evaluation harness (plan T19): frozen suites, a matched randomised schedule, a resumable ledger.

The harness only schedules and records. It never edits a run: a condition's behaviour comes from the
pipeline's mechanism flags, and an outcome is whatever the run recorded. Three properties are
enforced here rather than hoped for:

* matched blocks: every (case, generation seed) block holds every requested condition exactly once,
  in an order drawn from the recorded evaluation seed, with the same initial scene and seed;
* nothing is dropped: a run that crashes, stops on budget or fails is a ledger row, never an
  exclusion, and an interrupted benchmark resumes without repeating a finished slot;
* frozen inputs: the suite hash, conditions, seeds, evaluation seed and the model/runtime/policy
  hashes are the ledger's header, so a ledger cannot silently be continued under another setup.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from scenelab.contracts.errors import SceneLabError
from scenelab.eval.mvp import (
    CLEAN_CASE_ID,
    MVP_DEFECTS,
    CaseResult,
    DefectCase,
    clean_case,
    load_defect,
    run_defect_case,
)

REPO = Path(__file__).resolve().parents[3]
ENGINEERING_SUITE = REPO / "benchmarks" / "engineering_v1.jsonl"
HELDOUT_SUITE = REPO / "benchmarks" / "heldout_v1.jsonl"
GENERATION_SEEDS: tuple[int, int, int] = (11, 22, 33)
EVALUATION_SEED = 20261004
FALLBACK_PROMPT_COUNT = 5
LEDGER_SCHEMA = "1.0"
CONDITIONS = frozenset("ABCDEF")
# A held-out prompt goes through the front door (``scenelab run``) with its default step limit.
HELDOUT_MAX_STEPS = 24
# The held-out pilot's search cache policy (plan section 6), frozen into its ledger header.
HELDOUT_SEARCH_CACHE = "cleared_per_run"

_CASE_FIELDS = frozenset({"case_id", "split", "kind", "fixture", "prompt", "defect_id"})
_CASE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_FIXTURE_ID = re.compile(r"^[a-z0-9_]{1,64}$")
_MAX_PROMPT_CHARS = 8000


class SuiteError(ValueError):
    """A benchmark suite file is malformed or breaks a frozen-suite rule."""


class LedgerMismatch(ValueError):
    """An existing ledger was written under different frozen inputs."""


# --- suites -------------------------------------------------------------------------------------- #
@dataclass(frozen=True)
class BenchmarkCase:
    """One benchmark prompt. ``defect_id`` is the hidden evaluation label, never shown to agents."""

    case_id: str
    split: str
    kind: str
    prompt: str
    fixture: str = "pipe20"
    defect_id: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "split": self.split,
            "kind": self.kind,
            "fixture": self.fixture,
            "prompt": self.prompt,
            "defect_id": self.defect_id,
        }


def _digest(cases: Sequence[BenchmarkCase]) -> str:
    body = json.dumps([case.as_dict() for case in cases], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class BenchmarkSuite:
    name: str
    cases: tuple[BenchmarkCase, ...]
    sha256: str

    def case(self, case_id: str) -> BenchmarkCase:
        for case in self.cases:
            if case.case_id == case_id:
                return case
        raise KeyError(case_id)

    def select(self, case_ids: Sequence[str]) -> BenchmarkSuite:
        """A sub-suite in suite order (the engineering slice used by tests and partial runs)."""
        unknown = [
            case_id for case_id in case_ids if case_id not in {c.case_id for c in self.cases}
        ]
        if unknown:
            raise SuiteError(
                f"unknown case ids {unknown}; the suite has {[c.case_id for c in self.cases]}"
            )
        chosen = tuple(case for case in self.cases if case.case_id in set(case_ids))
        return BenchmarkSuite(name=f"{self.name}-subset", cases=chosen, sha256=_digest(chosen))

    def fallback(self, count: int = FALLBACK_PROMPT_COUNT) -> BenchmarkSuite:
        """The preregistered fallback: the first ``count`` fixed prompt ids, all six conditions."""
        chosen = self.cases[:count]
        return BenchmarkSuite(
            name=f"{self.name}-fallback{count}", cases=chosen, sha256=_digest(chosen)
        )


def _parse_case(origin: str, raw: Any) -> BenchmarkCase:
    if not isinstance(raw, dict):
        raise SuiteError(f"{origin}: a case must be a JSON object")
    keys = set(raw)
    if keys != _CASE_FIELDS:
        raise SuiteError(
            f"{origin}: fields must be exactly {sorted(_CASE_FIELDS)}; "
            f"missing {sorted(_CASE_FIELDS - keys)}, extra {sorted(keys - _CASE_FIELDS)}"
        )
    case_id, split, kind = raw["case_id"], raw["split"], raw["kind"]
    prompt, fixture, defect_id = raw["prompt"], raw["fixture"], raw["defect_id"]
    if not isinstance(case_id, str) or not _CASE_ID.match(case_id):
        raise SuiteError(f"{origin}: case_id must match {_CASE_ID.pattern}")
    if not isinstance(prompt, str) or not 1 <= len(prompt) <= _MAX_PROMPT_CHARS:
        raise SuiteError(f"{origin}: prompt must be 1-{_MAX_PROMPT_CHARS} characters")
    if not isinstance(fixture, str) or not _FIXTURE_ID.match(fixture):
        raise SuiteError(f"{origin}: fixture must match {_FIXTURE_ID.pattern}")
    allowed = {"engineering": {"clean", "defect"}, "heldout": {"heldout"}}
    if split not in allowed or kind not in allowed[split]:
        raise SuiteError(f"{origin}: split {split!r} cannot hold kind {kind!r}")
    if kind == "defect":
        if defect_id not in MVP_DEFECTS:
            raise SuiteError(f"{origin}: defect_id {defect_id!r} is not one of {list(MVP_DEFECTS)}")
    elif defect_id is not None:
        raise SuiteError(f"{origin}: a {kind} case carries no defect label")
    return BenchmarkCase(
        case_id=case_id, split=split, kind=kind, prompt=prompt, fixture=fixture, defect_id=defect_id
    )


def load_suite(path: Path) -> BenchmarkSuite:
    """Parse and validate a JSONL suite; the suite hash pins the file's exact bytes."""
    path = Path(path)
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SuiteError(f"{path}: not UTF-8 ({exc})") from exc
    cases: list[BenchmarkCase] = []
    for number, line in enumerate(text.split("\n"), start=1):
        if not line.strip():
            continue
        origin = f"{path.name}:{number}"
        try:
            parsed = json.loads(line)
        except json.JSONDecodeError as exc:
            raise SuiteError(f"{origin}: not JSON ({exc})") from exc
        cases.append(_parse_case(origin, parsed))
    if not cases:
        raise SuiteError(f"{path.name}: the suite is empty")
    ids = [case.case_id for case in cases]
    if len(set(ids)) != len(ids):
        raise SuiteError(f"{path.name}: duplicate case ids")
    if len({case.split for case in cases}) != 1:
        raise SuiteError(f"{path.name}: a suite holds one split")
    return BenchmarkSuite(
        name=path.stem, cases=tuple(cases), sha256=hashlib.sha256(raw).hexdigest()
    )


# --- schedule ------------------------------------------------------------------------------------ #
@dataclass(frozen=True)
class RunSlot:
    """One scheduled run: a case, a generation seed and a condition inside a matched block."""

    case_id: str
    seed: int
    condition: str
    block: int
    position: int

    @property
    def key(self) -> str:
        return f"{self.case_id}|{self.seed}|{self.condition}"

    def as_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "seed": self.seed,
            "condition": self.condition,
            "block": self.block,
            "position": self.position,
        }


def _block_rng(evaluation_seed: int, case_id: str, seed: int) -> random.Random:
    digest = hashlib.sha256(f"{evaluation_seed}|{case_id}|{seed}".encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def build_schedule(
    suite: BenchmarkSuite,
    conditions: Sequence[str],
    *,
    replicates: int = len(GENERATION_SEEDS),
    evaluation_seed: int = EVALUATION_SEED,
) -> list[RunSlot]:
    """Matched blocks in suite order; condition order inside a block comes from the evaluation seed.

    The result does not depend on the order the conditions are listed, and every block repeats the
    same case and generation seed for every condition, so conditions never see different inputs.
    """
    if not 1 <= replicates <= len(GENERATION_SEEDS):
        raise ValueError(f"replicates must be between 1 and {len(GENERATION_SEEDS)}")
    unique = sorted(set(conditions))
    if len(unique) != len(conditions) or not unique or not set(unique) <= CONDITIONS:
        raise ValueError(
            f"conditions must be distinct members of {sorted(CONDITIONS)}: {conditions}"
        )
    slots: list[RunSlot] = []
    block = 0
    for case in suite.cases:
        for seed in GENERATION_SEEDS[:replicates]:
            order = list(unique)
            _block_rng(evaluation_seed, case.case_id, seed).shuffle(order)
            for position, condition in enumerate(order):
                slots.append(RunSlot(case.case_id, seed, condition, block, position))
            block += 1
    return slots


# --- ledger -------------------------------------------------------------------------------------- #
def _json_line(record: dict[str, Any]) -> str:
    return json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n"


class RunLedger:
    """An append-only JSONL ledger: a header of frozen inputs, then one row per finished slot."""

    def __init__(self, path: Path, header: dict[str, Any], records: dict[str, dict[str, Any]]):
        self.path = path
        self.header = header
        self._records = records

    @classmethod
    def open(cls, path: Path, *, header: dict[str, Any]) -> RunLedger:
        path = Path(path)
        normalized = json.loads(json.dumps(header))
        if not path.exists() or path.stat().st_size == 0:
            path.parent.mkdir(parents=True, exist_ok=True)
            cls._write(path, _json_line(normalized), mode="w")
            return cls(path, normalized, {})
        text = path.read_bytes().decode("utf-8")
        body, _, tail = text.rpartition("\n")
        torn = False
        if tail.strip():
            try:
                json.loads(tail)
                body = text  # complete record that only lacks its newline
            except json.JSONDecodeError:
                torn = True  # killed mid-write: the slot did not finish and will rerun
        elif not text.endswith("\n"):
            body = text
        lines = [line for line in body.split("\n") if line.strip()]
        parsed: list[dict[str, Any]] = []
        for number, line in enumerate(lines, start=1):
            try:
                parsed.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path.name}:{number}: corrupt ledger line ({exc})") from exc
        if not parsed or parsed[0].get("type") != "header":
            raise ValueError(f"{path.name}: corrupt ledger, the first record is not a header")
        if parsed[0] != normalized:
            raise LedgerMismatch(
                f"{path} was written under different frozen inputs: {_header_diff(parsed[0], normalized)}"
            )
        records: dict[str, dict[str, Any]] = {}
        for record in parsed[1:]:
            slot = record.get("slot", {})
            key = f"{slot.get('case_id')}|{slot.get('seed')}|{slot.get('condition')}"
            if record.get("type") != "slot" or key in records:
                raise ValueError(f"{path.name}: corrupt ledger row for {key}")
            records[key] = record
        if torn or not text.endswith("\n"):
            cls._write(path, "".join(_json_line(row) for row in parsed), mode="w")
        return cls(path, normalized, records)

    @staticmethod
    def _write(path: Path, text: str, *, mode: str) -> None:
        with path.open(mode, encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())

    def has(self, slot: RunSlot) -> bool:
        return slot.key in self._records

    def append(
        self, slot: RunSlot, result: CaseResult, *, detail: dict[str, Any] | None = None
    ) -> None:
        record: dict[str, Any] = {
            "type": "slot",
            "slot": slot.as_dict(),
            "result": result.as_dict(),
            "recorded_at": datetime.now(UTC).isoformat(),
        }
        if detail is not None:  # what a held-out run did beyond the result row (S3-B43 reads it)
            record["detail"] = detail
        self._write(self.path, _json_line(record), mode="a")
        self._records[slot.key] = record

    def results_for(self, slots: Sequence[RunSlot]) -> list[CaseResult]:
        return [CaseResult.from_dict(self._records[s.key]["result"]) for s in slots if self.has(s)]

    def all_results(self) -> list[CaseResult]:
        return [CaseResult.from_dict(record["result"]) for record in self._records.values()]


def _header_diff(existing: dict[str, Any], wanted: dict[str, Any]) -> str:
    keys = sorted(set(existing) | set(wanted))
    return ", ".join(
        f"{key}: ledger={existing.get(key)!r} now={wanted.get(key)!r}"
        for key in keys
        if existing.get(key) != wanted.get(key)
    )


def read_ledger_results(path: Path) -> tuple[dict[str, Any], list[CaseResult]]:
    """Header and every finished slot's result, for recomputing a report from the raw ledger."""
    records: list[dict[str, Any]] = []
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"{Path(path).name}:{number}: corrupt ledger line ({exc})") from exc
    if not records or records[0].get("type") != "header":
        raise ValueError(f"{Path(path).name}: corrupt ledger, the first record is not a header")
    return records[0], [
        CaseResult.from_dict(r["result"]) for r in records[1:] if r.get("type") == "slot"
    ]


def frozen_inputs(runtime_lock: Path | None = None, policy: Any = None) -> dict[str, Any]:
    """Hashes of the inputs a run depends on; recorded in the ledger header, never re-derived.

    Every prompt template's hash is recorded, so a resumed campaign cannot silently run another prompt
    (the gap DEC-9 had to hold a prompt edit for), and, given the campaign's policy, the rubric and
    calibration hashes of the visual gate that judges it (the frozen V for real runs, the interim rule's
    placeholders for simulated ones).
    """
    frozen: dict[str, Any] = {}
    try:
        from scenelab.models.registry import load_models_lock
        from scenelab.policy import load_policy

        frozen["policy_version"] = load_policy().policy_version
        frozen["models_lock_sha256"] = load_models_lock().table_sha256
    except Exception as exc:  # recorded, so a missing input is visible rather than silent
        frozen["inputs_error"] = f"{type(exc).__name__}: {exc}"[:200]
    lock = runtime_lock or REPO / "config" / "runtime.lock.json"
    frozen["runtime_lock_sha256"] = (
        hashlib.sha256(lock.read_bytes()).hexdigest() if lock.exists() else None
    )
    from scenelab.agents.prompts import load_prompt_template, prompts_dir

    frozen["prompt_templates_sha256"] = {
        path.stem: load_prompt_template(path.stem).sha256
        for path in sorted(prompts_dir().glob("*.md"))
    }
    if policy is not None:
        from scenelab.agents.visual_gate import visual_gate_hashes

        rubric, calibration = visual_gate_hashes(policy)
        frozen["visual_gate_rubric_sha256"] = rubric
        frozen["visual_gate_calibration_sha256"] = calibration
    return frozen


# --- running ------------------------------------------------------------------------------------- #
Runner = Callable[[BenchmarkCase, RunSlot], CaseResult]


@dataclass
class BenchmarkResult:
    schedule: list[RunSlot]
    results: list[CaseResult]
    remaining: list[RunSlot]
    ledger_path: Path
    header: dict[str, Any]

    @property
    def complete(self) -> bool:
        return not self.remaining


def case_descriptor(case: BenchmarkCase) -> DefectCase:
    """What a case is measured against: its seeded defect, or no defect and the 20 m target.

    A held-out prompt carries no defect; like the clean reference it is judged against the task
    family's 20 m pipe, and its ledger rows say ``none`` rather than borrowing the clean case's id.
    """
    if case.defect_id:
        return load_defect(case.defect_id)[0]
    if case.split == "heldout":
        return replace(
            clean_case(),
            defect_id="none",
            description="a held-out prompt: no seeded defect, the task family's 20 m target",
            baseline_value=None,
        )
    return clean_case()


def _error_result(
    case: BenchmarkCase, slot: RunSlot, exc: BaseException, *, wall_seconds: float
) -> CaseResult:
    """A run that raised is a recorded unsuccessful outcome, not an exclusion."""
    defect = case_descriptor(case)
    if isinstance(exc, SceneLabError):
        message = f"{exc.code}: {exc.message[:200]}"
    else:
        message = f"{type(exc).__name__}: {str(exc)[:200]}"
    return CaseResult(
        defect_id=defect.defect_id,
        defect_class=defect.defect_class,
        condition=slot.condition,
        seed=slot.seed,
        run_id=uuid4(),
        status="ERROR",
        accepted=False,
        repaired=False,
        designated_metric=defect.designated_metric,
        before_value=None,
        after_value=None,
        target_value=defect.target_value,
        error=message,
        case_id=case.case_id,
        wall_seconds=wall_seconds,
    )


def run_benchmark(
    suite: BenchmarkSuite,
    conditions: Sequence[str],
    replicates: int,
    *,
    runner: Runner,
    ledger_path: Path,
    evaluation_seed: int = EVALUATION_SEED,
    executor: str = "simulated",
    live: bool = False,
    frozen: dict[str, Any] | None = None,
    search: dict[str, Any] | None = None,
    pilot: dict[str, Any] | None = None,
    max_runs: int | None = None,
    on_slot: Callable[[RunSlot, CaseResult], None] | None = None,
    detail: Callable[[RunSlot], dict[str, Any] | None] | None = None,
) -> BenchmarkResult:
    """Run (or resume) the schedule, appending every outcome to the ledger as it finishes.

    ``pilot`` (the held-out pilot's opt-in, admission and caps) joins the frozen header, so a pilot
    ledger cannot be continued under another admission or cap; ``detail`` supplies each finished
    slot's extra record (a held-out run's full report).
    """
    schedule = build_schedule(
        suite, conditions, replicates=replicates, evaluation_seed=evaluation_seed
    )
    header = {
        "type": "header",
        "schema_version": LEDGER_SCHEMA,
        "suite": suite.name,
        "suite_sha256": suite.sha256,
        "conditions": sorted(conditions),
        "replicates": replicates,
        "seeds": list(GENERATION_SEEDS[:replicates]),
        "evaluation_seed": evaluation_seed,
        "executor": executor,
        "live": live,
        "frozen": frozen if frozen is not None else frozen_inputs(),
    }
    # Preserve legacy headers when search is absent (including the paused D/F ledger).
    if search is not None:
        header["search"] = search
    if pilot is not None:
        header["pilot"] = pilot
    ledger = RunLedger.open(ledger_path, header=header)
    executed = 0
    for slot in schedule:
        if ledger.has(slot):
            continue
        if max_runs is not None and executed >= max_runs:
            break
        case = suite.case(slot.case_id)
        started = time.perf_counter()
        try:
            result = runner(case, slot)
        except Exception as exc:  # KeyboardInterrupt/SystemExit still stop the benchmark
            result = _error_result(case, slot, exc, wall_seconds=time.perf_counter() - started)
        ledger.append(slot, result, detail=None if detail is None else detail(slot))
        executed += 1
        if on_slot is not None:
            on_slot(slot, result)
    return BenchmarkResult(
        schedule=schedule,
        results=ledger.results_for(schedule),
        remaining=[slot for slot in schedule if not ledger.has(slot)],
        ledger_path=Path(ledger_path),
        header=ledger.header,
    )


class PipelineRunner:
    """Runs one benchmark slot through the real run pipeline (simulated or Unity executor).

    An engineering case is a seeded-defect run on the fixture's scene. A held-out case goes through
    the front door instead (``scenelab run``: the goal compiler and the planner read the prompt), and
    only for a runner built with the pilot's opt-in gate (DEC-24, ``scenelab.eval.heldout``).
    """

    def __init__(
        self,
        engine: Any,
        model: Any,
        *,
        executor: Any = None,
        policy: Any = None,
        store: Any = None,
        workspace_root: Path | None = None,
        max_steps: int = 16,
        budget_usd: float | None = None,
        search: Any = None,
        live: bool = False,
        pilot: Any = None,
    ) -> None:
        from scenelab.eval.pipeline_support import simulation_policy
        from scenelab.policy import load_policy

        self.engine = engine
        self.model = model
        self.executor = executor
        self.policy = policy or (simulation_policy() if executor is None else load_policy())
        self.store = store
        self.workspace_root = workspace_root
        self.max_steps = max_steps
        self.budget_usd = budget_usd
        self.search = search
        self.live = live
        self.pilot = pilot
        self._details: dict[str, dict[str, Any]] = {}

    def __call__(self, case: BenchmarkCase, slot: RunSlot) -> CaseResult:
        if case.split == "heldout":
            return self._heldout(case, slot)
        if case.split != "engineering":
            raise SuiteError(f"suite split {case.split!r} cannot be executed")
        return run_defect_case(
            self.engine,
            self.model,
            defect_id=case.defect_id or CLEAN_CASE_ID,
            condition=slot.condition,
            seed=slot.seed,
            policy=self.policy,
            store=self.store,
            workspace_root=self.workspace_root,
            executor=self.executor,
            max_steps=self.max_steps,
            prompt=case.prompt,
            case_id=case.case_id,
            budget_usd=self.budget_usd,
            search=self.search,
        )

    def detail(self, slot: RunSlot) -> dict[str, Any] | None:
        """The full report of the slot's held-out run, once, for the ledger row."""
        return self._details.pop(slot.key, None)

    def _heldout(self, case: BenchmarkCase, slot: RunSlot) -> CaseResult:
        from scenelab.eval.prompt_run import run_prompt_case

        if self.pilot is None:
            raise SuiteError(
                "the held-out suite is the preregistered A-F pilot: it runs only through the "
                "opt-in gate (DEC-24; scenelab.eval.heldout.check_pilot_gate)"
            )
        clear = getattr(self.search, "clear_cache", None)
        if callable(clear):  # no run inherits another run's retrievals (HELDOUT_SEARCH_CACHE)
            clear()
        report = run_prompt_case(
            self.engine,
            self.model,
            prompt=case.prompt,
            fixture=case.fixture,
            condition=slot.condition,
            seed=slot.seed,
            live=self.live,
            policy=self.policy,
            store=self.store,
            workspace_root=self.workspace_root,
            executor=self.executor,
            search=self.search,
            budget_usd=self.budget_usd,
            max_steps=HELDOUT_MAX_STEPS,
        )
        self._details[slot.key] = {
            "prompt_run": report.as_dict(),
            "retrievals": retrievals(self.engine, report.run_id),
        }
        target = case_descriptor(case)
        winner = report.winner_metrics or {}
        after = winner.get(target.designated_metric)
        return CaseResult(
            defect_id=target.defect_id,
            defect_class=target.defect_class,
            condition=slot.condition,
            seed=slot.seed,
            run_id=report.run_id,
            status=report.status,
            accepted=report.accepted,
            repaired=False,  # no seeded defect, so nothing to repair
            designated_metric=target.designated_metric,
            before_value=None,
            after_value=None if after is None else float(after),
            before_source="none",
            target_value=target.target_value,
            children=report.children,
            steps=list(report.steps),
            case_id=case.case_id,
            terminal_reason=report.terminal_reason,
            initial_candidates=report.initial_candidates,
            initial_hard_pass=report.initial_hard_pass,
            candidates=report.candidates,
            debug_depth=report.debug_depth,
            exploration_rounds=report.exploration_rounds,
            winner_score=report.winner_score,
            jobs=report.jobs,
            invocations=report.invocations,
            inference_usd=report.inference_usd,
            input_tokens=report.input_tokens,
            output_tokens=report.output_tokens,
            worker_seconds=report.worker_seconds,
            wall_seconds=report.wall_seconds,
            simulated=report.simulated,
            v_calibrated=report.v_calibrated,
        )


def retrievals(engine: Any, run_id: Any) -> list[dict[str, Any]]:
    """Each targeted search a run recorded: the question, its outcome and every cited source with
    its retrieval time and content hash (the excerpts stay in the database)."""
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from scenelab.storage.models import TaskRow

    with Session(engine) as session:
        tasks = list(
            session.scalars(
                select(TaskRow)
                .where(
                    TaskRow.run_id == run_id,
                    TaskRow.role == "search",
                    TaskRow.kind == "retrieval",
                )
                .order_by(TaskRow.created_at)
            )
        )
    out: list[dict[str, Any]] = []
    for task in tasks:
        try:
            payload = json.loads(task.output_ref or "{}")
        except json.JSONDecodeError:
            payload = {}
        payload = payload if isinstance(payload, dict) else {"results": payload}
        raw_question, raw_results = payload.get("question"), payload.get("results")
        question: dict[str, Any] = raw_question if isinstance(raw_question, dict) else {}
        results: list[Any] = raw_results if isinstance(raw_results, list) else []
        out.append(
            {
                "question_id": question.get("question_id"),
                "status": task.status,
                "error_code": task.error_code,
                "skip_reason": payload.get("skip_reason"),
                "recorded_at": task.created_at.isoformat() if task.created_at else None,
                "sources": [
                    {
                        key: result.get(key)
                        for key in (
                            "citation_id",
                            "url",
                            "publisher",
                            "retrieved_at",
                            "content_sha256",
                        )
                    }
                    for result in results
                    if isinstance(result, dict)
                ],
            }
        )
    return out
