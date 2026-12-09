"""The campaign's slot runners (``runs_v2.campaign.Runners``): which code runs which slot.

Each runner executes one slot into its run directory and returns the ledger's outcome-free ``SlotOutcome`` (the
record's path, the budget, each job's seconds, the binding cap, the served models), raising ``InfraFailure`` for a
reason from the frozen list or ``Attention`` to stop the campaign. Every runner has the campaign's caps, the strict
executor (a suite call that is not the candidate's outcome raises; in campaign mode also the job timeout and the
locked shader cache, ``unity_exec.locked_suite_runners``) and the worker lock held for the whole slot (the daemon's,
or the harness's own when run by hand, ``with_slot_lock``). Burn-in enforces no job timeout: it measures the jobs
that set it.

Built:

* ``precompute`` (``precompute_runner``): Track R's shared seeded root (``runs_v2.track_r``), executed once per task
  and template into the campaign's store, ``<raw>/seeded_roots/<task>/<spec sha256, 12>/``: ``seeded_root.json``
  (the slot's record) and the root's job directory under ``candidates/``. A task whose root is stored (another
  block of the same task) executes nothing.
* ``run`` for the MA family (MA, MA-static, MA-verdict) on Tracks G and R (``ma_family_runner``) and for A and B3 on
  Track R (``chain_runner``, ``runs_v2.baselines``), assembled as ``scripts/stage3_dev_run.py`` assembles a dev run.
  A Track R run starts from the stored seeded root (none stored, or one of another spec or template, is ATTENTION)
  and serves its roles the root's evidence through its own ``candidates/<root id>/`` (the root's spec and report
  copied, its job directory linked). Replays on the DVC seeds, plus the held-out seeds where the design size makes
  the cell carry them (``eval_v2.design.carries_heldout``). A burn-in Track R task without a prompt gets the dev
  runs' default; a campaign's schedule refuses one (its prompts are frozen with its task set).
* ``derived`` arms MA-1shot, B(k = 1) and C1's execution-matched MA (``derived_runner``, ``runs_v2.derived``): the
  parent slot's completed record (the ledger's, checked against its hash), for C1's arm also the block's MA-static
  record (``matched``, the same check), the arm's candidate replayed (C1's arm runs no job when its selection is MA's
  own) and the derived record written in the derived slot's own run directory, so the parent's is never written to
  (the record names the parent's run id).
* ``run`` for S* and S*-struct on Tracks G and R (``single_agent_runner``), assembled as the dev runs'
  ``run_single``: the single-agent prompt, the stage 3 lock's context policy and the pinned facts MA's roles get
  (``runs_v2.single_agent_facts``); S* its free tool-using loop (its ``view_frames`` tool serves the frames),
  S*-struct MA's rounds in one context with its critique reading frames as MA's vision critic does (``vision=True``,
  for the same information as MA); the record keeps S*'s accepted ``submit_final`` and its last declared best.
* ``prevalence`` (``prevalence_runner``; 06 §2.3's prevalence arm, "one MA-static root, one execution, 3 replays"):
  MA-static's planner proposes one root (the first strategy), executed once; no critic, no ranker, no later round;
  replayed on the DVC seeds. A root the validator or the pre-check rejects gets up to two more proposals, each shown
  the rejections so far, a reply that holds no scene counting as a rejection (``PREVALENCE_ROOT_PROPOSALS``; the
  record's ``root_proposals``; the manager's rulings of 23 Oct). Its record is an MA-static Track G record of the prompt's task (``P`` tasks), one
  candidate selected, marked in the record itself by ``PREVALENCE_SELECTION_RULE`` and ``PREVALENCE_STOP_REASON``
  (``contracts.v2.campaign``), and by the sidecar's ``arm`` and the ledger's slot kind (the manager's ruling).

* ``Q2-*`` (``study2_runner``; 06 §2.1, 03 §4.5): one Study 2 run of an organisation on an instance (its prompt, root
  seed and N): the organisation's construction roles (``runs_v2.study2.Study2Roles``, the prompts in
  ``prompts/v2/study2/``) and the shared verifier (MA's functional critic and ranker, the vision critic off, 03 §4.4)
  behind the run scheduler, two roots, then the replays on the DVC seeds. Its record is an ``RunRecordV2`` with the
  construction steps (OC2's input), and it must recompute. Its in-loop wall is Study 2's own (``caps.study2_wall_s``,
  06 §8.4; burn-in runs at the rule's 100-minute floor).
* ``EX-*`` (``study3b_runner``; 06 §11, 03 §12): one Study 3b prompt through one exemplar arm: retrieval from the
  family's pool, MA's planners for two roots, each validated and, if valid, executed once; no critique, repair or
  replay. Its record is a ``Study3bRecordV2`` (``runs_v2/study3b_record.py``, in ``study3b_record.json`` so that
  Study 1's loaders never read it), with the gate reports, and it must recompute.

Not built (refused): Study 3a runs outside the campaign (model calls only, 06 §11); the schedule refuses its blocks
until its runner exists.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import shutil
import subprocess
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast
from uuid import UUID

from scenelab.contracts.v2.campaign import (
    LOCK_HELD_ENV,
    PREVALENCE_ROOT_PROPOSALS,
    PREVALENCE_SELECTION_RULE,
    PREVALENCE_STOP_REASON,
    STUDY2_CELLS,
    STUDY2_WALL_FLOOR_S,
    STUDY3B_CELLS,
    CampaignConfig,
    CampaignTask,
    Slot,
    TaskSet,
)
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.episode import DVC_SEEDS, HELDOUT_SEEDS
from scenelab.contracts.v2.errors import PatchRejection, V2ErrorCode
from scenelab.contracts.v2.gates import GateReport
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.eval_v2.design import carries_heldout
from scenelab.models.monthly_budget import MonthlyBudgetExhausted
from scenelab.ops.worker_lock import WorkerLockNotHeld, fair_worker_lock, held_worker_lock
from scenelab.runs_v2.baselines import BChainRoles, ChainRunner, NamesRoles
from scenelab.runs_v2.campaign import Attention, InfraFailure, SlotOutcome, SlotRunner
from scenelab.runs_v2.caps import Budget, CellCaps, caps_for
from scenelab.runs_v2.derived import ARMS, derived_path, recompute_derived, write_derived
from scenelab.runs_v2.ma_roles import MARoles
from scenelab.runs_v2.provider import (
    MAX_RETRIES,
    ProviderAborted,
    jsonl_io_sink,
    jsonl_sink,
    locked_model_call,
)
from scenelab.runs_v2.record import RunRecordV2, recompute, record_of, write_record
from scenelab.runs_v2.scheduler import Candidate, Cost, RunResult, RunScheduler
from scenelab.runs_v2.single_agent_facts import pinned_facts
from scenelab.runs_v2.study2 import CELL_OF_ORG, Study2Roles
from scenelab.runs_v2.study2 import ROOTS_PER_RUN as STUDY2_ROOTS
from scenelab.runs_v2.study3b import run_instance
from scenelab.runs_v2.study3b_record import STUDY3B_RECORD, recompute_study3b, study3b_record
from scenelab.runs_v2.track_r import (
    SeededRootMismatch,
    load_seeded_root,
    precompute_seeded_root,
    seeded_root_path,
)
from scenelab.runs_v2.unity_exec import (
    ReplaySuiteRunner,
    RunEvidence,
    SuiteRunner,
    UnityV2Executor,
    locked_suite_runners,
    replay_derived,
    replay_selected,
    run_replay_suite_subprocess,
    run_suite_subprocess,
)
from scenelab.runs_v2.visibility import CellId
from scenelab.templates_v2.pool import Arm, Pool, pool_path
from scenelab.workers.runtime import template_sha256

MA_CELLS = ("MA", "MA-static", "MA-verdict")
CHAIN_CELLS = ("A", "B3")
SA_CELLS = ("S*", "S*-struct")
MAX_ROUNDS = 16  # the scheduler's own guard; the caps end a run first (03 §9.2)
SEEDED_ROOTS = "seeded_roots"  # Track R's store, under the campaign's raw directory
LEDGER = "ledger.jsonl"


class CampaignRunners:
    """Runners by slot kind and cell (or derived arm); a slot without one has no runner yet."""

    def __init__(
        self,
        by_kind: Mapping[str, SlotRunner] | None = None,
        by_cell: Mapping[str, SlotRunner] | None = None,
        by_arm: Mapping[str, SlotRunner] | None = None,
        tracks: frozenset[str] | None = None,
    ) -> None:
        self.by_kind = dict(by_kind or {})
        self.by_cell = dict(by_cell or {})
        self.by_arm = dict(by_arm or {})
        self.tracks = tracks  # the tracks the run runners serve (None: all)

    def for_slot(self, slot: Slot) -> SlotRunner | None:
        if slot.kind == "run":
            if self.tracks is not None and slot.track not in self.tracks:
                return None
            return self.by_cell.get(slot.cell or "")
        if slot.kind == "derived":
            return self.by_arm.get(slot.arm or "")
        return self.by_kind.get(slot.kind)


def with_slot_lock(runner: SlotRunner, lane: str = "s3-campaign") -> SlotRunner:
    """Under the daemon (``LOCK_HELD_ENV`` set) the slot runs as it is; run by hand, the harness takes its fair turn and
    holds the worker lock for the whole slot, telling the slot's jobs so (design judgment (d))."""

    def run(slot: Slot, run_dir: Path, run_id: UUID) -> SlotOutcome:
        if os.environ.get(LOCK_HELD_ENV):
            return runner(slot, run_dir, run_id)
        with fair_worker_lock(lane, f"slot-{str(run_id)[:8]}"):
            os.environ[LOCK_HELD_ENV] = f"campaign-v2:{os.getpid()}"
            try:
                return runner(slot, run_dir, run_id)
            finally:
                os.environ.pop(LOCK_HELD_ENV, None)

    return run


def _calls(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def provider_outage(calls: list[dict[str, Any]]) -> str | None:
    """A call the provider never answered: a timeout charged at its worst case, or a retryable refusal after every
    retry. The run is then degraded by infrastructure, not by its cell: the slot re-runs (``provider_outage``)."""
    for call in calls:
        if call.get("outcome") == "indeterminate" or (
            call.get("outcome") == "rejected" and int(call.get("attempts") or 0) > MAX_RETRIES
        ):
            return f"call {call.get('seq')} ({call.get('role')}): {call.get('outcome')}, {call.get('error')}"
    return None


def _sha256(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def worker_display() -> tuple[bool, str]:
    """The worker's display as a campaign chunk opens it (``ops.daemon.probe_display``): asked after a job timeout."""
    from scenelab.ops.daemon import VNC_DISPLAY, display_environment, probe_display

    return probe_display(VNC_DISPLAY, display_environment(os.environ, VNC_DISPLAY))


@contextmanager
def _stops() -> Iterator[None]:
    """A run's refusals that no re-run fixes: the campaign stops (ATTENTION) and the operator decides."""
    try:
        yield
    except ProviderAborted as exc:
        # the monthly guard's refusal, or the provider refusing the credential or account
        reason = (
            "the monthly spend guard"
            if isinstance(exc.__cause__, MonthlyBudgetExhausted)
            else "the provider"
        )
        raise Attention(f"{reason} stopped the run: {exc}") from exc
    except WorkerLockNotHeld as exc:
        raise Attention(str(exc)) from exc
    except SeededRootMismatch as exc:
        raise Attention(f"Track R's stored seeded root does not match: {exc}") from exc


@dataclass(frozen=True)
class _Context:
    """What every runner of one campaign shares."""

    config: CampaignConfig
    tasks: Mapping[str, CampaignTask]
    repo: Path
    raw: Path
    model_call: Callable[..., Any]
    run_suite: SuiteRunner
    run_replay_suite: ReplaySuiteRunner
    lock: Callable[[str, str], Any]
    executor: Callable[[GoalSpec, Catalogue, Path, Path], Any] | None
    display_probe: Callable[[], tuple[bool, str]] | None
    turn_model: Callable[..., Any]

    @property
    def lock_path(self) -> Path:
        return self.repo / "config" / "runtime.v2.lock.json"

    @property
    def store(self) -> Path:
        return self.raw / SEEDED_ROOTS

    def inputs(self, task_id: str) -> tuple[CampaignTask, GoalSpec, Catalogue, Path]:
        task = self.tasks[task_id]
        goal = GoalSpec.model_validate_json((self.repo / task.goal).read_bytes())
        catalogue_path = (self.repo / task.catalogue).resolve()
        return (
            task,
            goal,
            Catalogue.model_validate_json(catalogue_path.read_bytes()),
            catalogue_path,
        )

    def prompt(self, task: CampaignTask, goal: GoalSpec) -> str:
        """The task's prompt; in burn-in a Track R task without one gets the dev runs' (``scripts/stage3_dev_run.py``).
        A campaign's schedule refuses such a task (its prompts are frozen with its task set)."""
        if task.prompt is not None:
            return (self.repo / task.prompt).read_text(encoding="utf-8")
        if self.config.mode == "campaign":
            raise Attention(f"{task.task_id}: a campaign task without its frozen prompt")
        return (
            f"Task {task.task_id}: build a scene that satisfies the GoalSpec "
            f"(profile {goal.test_profile}); every hard gate and obligation must pass on replay."
        )

    def caps(self, cell: CellId) -> CellCaps:
        wall = self.config.caps.in_loop_wall_s
        if (
            cell in STUDY2_CELLS
        ):  # Study 2's own wall (06 §8.4); its burn-in runs at the rule's floor
            wall = self.config.caps.study2_wall_s or STUDY2_WALL_FLOOR_S
        return dataclasses.replace(
            caps_for(cell, job_timeout_s=self.config.caps.job_timeout_s), in_loop_wall_s=wall
        )

    def replay_seeds(self, cell: str, track: str) -> tuple[int, ...]:
        size = "S-full" if self.config.design_size == "burn-in" else self.config.design_size
        return DVC_SEEDS + (HELDOUT_SEEDS if carries_heldout(size, cell, track) else ())

    def execute(
        self, goal: GoalSpec, catalogue: Catalogue, catalogue_path: Path, root: Path
    ) -> Any:
        if self.executor is not None:
            return self.executor(goal, catalogue, catalogue_path, root)
        return UnityV2Executor(
            goal,
            catalogue,
            catalogue_path,
            root,
            lane="s3-campaign",
            run_suite=self.run_suite,
            run_replay_suite=self.run_replay_suite,
            lock=self.lock,
            strict=True,
            display_probe=self.display_probe,
        )

    def seeded_spec(self, task: CampaignTask) -> SceneSpec:
        return SceneSpec.model_validate_json((self.repo / str(task.seeded_root)).read_bytes())

    def template(self) -> str:
        return template_sha256(self.repo / "UnityProjectV2")

    def model_id(self, model: Any) -> str | None:
        return cast(str | None, getattr(getattr(model, "model", None), "model_id", None))

    def sidecar(self, run_dir: Path, slot: Slot, **fields: Any) -> None:
        """The run's provenance beside its record (no outcome)."""
        sidecar = {
            "slot": slot.key,
            "cell": slot.cell,
            "arm": slot.arm,
            "build_commit": subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=self.repo,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            ).stdout.strip(),
            "runtime_v2_lock_sha256": _sha256(self.lock_path)
            if self.config.mode == "campaign"
            else None,
            "models_v2_lock_sha256": _sha256(self.repo / "config" / "models.v2.lock.json"),
            **fields,
        }
        (run_dir / "sidecar.json").write_text(
            json.dumps(sidecar, indent=1, sort_keys=True) + "\n", encoding="utf-8"
        )


def _context(
    config: CampaignConfig,
    task_set: TaskSet,
    repo: Path,
    raw: Path,
    *,
    model_call: Callable[..., Any] = locked_model_call,
    run_suite: SuiteRunner | None = None,
    run_replay_suite: ReplaySuiteRunner | None = None,
    lock: Callable[[str, str], Any] = held_worker_lock,
    executor: Callable[[GoalSpec, Catalogue, Path, Path], Any] | None = None,
    display_probe: Callable[[], tuple[bool, str]] | None = worker_display,
    turn_model: Callable[..., Any] | None = None,
) -> _Context:
    if run_suite is None or run_replay_suite is None:
        if config.mode == "campaign":
            run_suite, run_replay_suite = locked_suite_runners(
                repo / "config" / "runtime.v2.lock.json", job_timeout_s=config.caps.job_timeout_s
            )
        else:  # burn-in builds the store's entries that G3's lock pins (--shader-cache auto)
            run_suite, run_replay_suite = run_suite_subprocess, run_replay_suite_subprocess
    return _Context(
        config,
        {t.task_id: t for t in task_set.tasks},
        repo,
        raw,
        model_call,
        run_suite,
        run_replay_suite,
        lock,
        executor,
        display_probe,
        turn_model or _locked_turn_model,
    )


def _locked_turn_model(cell: str, **sinks: Any) -> Any:
    from scenelab.runs_v2.turns import locked_turn_model

    return locked_turn_model(cell, **sinks)


def _no_outage(calls_log: Path) -> None:
    outage = provider_outage(_calls(calls_log))
    if outage is not None:
        raise InfraFailure("provider_outage", outage)


def _stored_root(ctx: _Context, task: CampaignTask, candidates: Path) -> Candidate:
    """The task's stored seeded root for one Track R run, its evidence served from the run's own ``candidates/``: the
    root's spec and gate report copied, its job directory linked (relative, so it survives a move to ``aborted/``)."""
    spec = ctx.seeded_spec(task)
    seeded = load_seeded_root(ctx.store, task.task_id, spec, template_sha256=ctx.template())
    if seeded is None:
        raise Attention(
            f"{task.task_id}: Track R's seeded root is not in the store (its block's precompute slot did not run)"
        )
    source = seeded_root_path(ctx.store, task.task_id, spec).parent / "candidates"
    source /= str(seeded.candidate_id)
    served = candidates / str(seeded.candidate_id)
    served.mkdir(parents=True)
    for name in ("spec.json", "goal.json", "gate_report.json"):
        if (source / name).is_file():
            shutil.copy2(source / name, served / name)
    if (source / "job").is_dir():
        (served / "job").symlink_to(os.path.relpath(source / "job", served))
    return seeded


def _replay_jobs(
    execute: Any, replays: Mapping[str, GateReport]
) -> tuple[list[float], float, list[float]]:
    """The replay jobs as the suite counts them against the job timeout (each seed's shared part, staging, build and
    EditMode, plus its own PlayMode), the replay calls' whole worker time, and each call's shared part (the executor's
    ``replay_calls``; the record keeps each seed's own PlayMode seconds)."""
    calls = list(getattr(execute, "replay_calls", []))
    shared = {seed: call.shared_s or 0.0 for call in calls for seed in call.seeds}
    jobs = [shared.get(int(seed), 0.0) + r.worker_seconds for seed, r in replays.items()]
    worker = (
        sum(call.worker_s for call in calls)
        if calls
        else sum(r.worker_seconds for r in replays.values())
    )
    return jobs, worker, [call.shared_s for call in calls if call.shared_s is not None]


def _finish(
    ctx: _Context,
    slot: Slot,
    run_dir: Path,
    execute: Any,
    result: RunResult,
    record: RunRecordV2,
    budget: Budget,
    calls_log: Path,
    seeds: tuple[int, ...],
    **sidecar: Any,
) -> SlotOutcome:
    """The run's final record (it must recompute) and sidecar, and the ledger's outcome-free row."""
    problems = recompute(record, final=True, heldout=bool(set(seeds) & set(HELDOUT_SEEDS)))
    if problems:
        raise InfraFailure("harness_defect", f"the record does not recompute: {problems[:5]}")
    write_record(run_dir / "run_record.json", record)
    calls = _calls(calls_log)
    # the in-loop jobs (the shared seeded root is the precompute's), then the replays
    in_loop = [
        c.report.worker_seconds
        for c in result.candidates
        if c.report is not None and not c.shared_root
    ]
    replay_jobs, replay_worker, shared = _replay_jobs(execute, record.replays)
    jobs = in_loop + replay_jobs
    ctx.sidecar(
        run_dir,
        slot,
        replay_seeds=list(seeds),
        caps={
            "job_timeout_s": budget.caps.job_timeout_s,
            "in_loop_wall_s": budget.caps.in_loop_wall_s,
        },
        **sidecar,
    )
    return SlotOutcome(
        record=(run_dir / "run_record.json").relative_to(ctx.raw).as_posix(),
        worker_seconds=round(sum(in_loop) + replay_worker, 1),
        executions=budget.executions,
        model_calls=budget.model_calls,
        usd=str(budget.usd),
        job_seconds=[round(s, 1) for s in jobs],
        binding_cap=result.binding_cap,
        served_models=sorted({str(c["served_model"]) for c in calls if c.get("served_model")}),
        in_loop_wall_s=round(record.budget.wall_s, 1),
        replay_shared_s=[round(s, 1) for s in shared],
    )


def ma_family_runner(
    config: CampaignConfig, task_set: TaskSet, repo: Path, raw: Path, **seams: Any
) -> SlotRunner:
    """A Track G or Track R run of an MA-family cell, its replays and its final record (the record holds the
    outcome). ``seams`` (tests): ``model_call``, ``run_suite``, ``run_replay_suite``, ``lock``, ``executor``,
    ``display_probe``, ``turn_model``."""
    ctx = _context(config, task_set, repo, raw, **seams)

    def run(slot: Slot, run_dir: Path, run_id: UUID) -> SlotOutcome:
        if slot.kind != "run" or slot.track not in ("G", "R") or slot.cell not in MA_CELLS:
            raise InfraFailure("harness_defect", f"the MA-family runner got {slot.key}")
        cell = cast(CellId, slot.cell)
        track = cast(Any, slot.track)
        task, goal, catalogue, catalogue_path = ctx.inputs(slot.task_id)
        budget = Budget(ctx.caps(cell))
        calls_log = run_dir / "calls.jsonl"
        model = ctx.model_call(
            sink=jsonl_sink(calls_log), io_sink=jsonl_io_sink(run_dir / "io.jsonl")
        )
        candidates = run_dir / "candidates"
        roles = MARoles(
            call=model,
            task_prompt=ctx.prompt(task, goal),
            goal=goal,
            catalogue=catalogue,
            cell=cell,
            budget=budget,
            evidence=RunEvidence(candidates),
            vision=True,  # the capture serves frames since S3-B30; MA's vision critic runs (03 §6)
        )
        seeds = ctx.replay_seeds(cell, track)
        with _stops():
            execute = ctx.execute(goal, catalogue, catalogue_path, candidates)
            seeded = _stored_root(ctx, task, candidates) if track == "R" else None
            scheduler = RunScheduler(
                cell=cell,
                roles=roles,
                execute=execute,
                budget=budget,
                catalogue=catalogue,
                goal=goal,
            )
            result = scheduler.run(seeded_root=seeded, max_rounds=MAX_ROUNDS)
            _no_outage(calls_log)
            record = record_of(
                result,
                run_id=run_id,
                track=track,
                task_id=task.task_id,
                build_tag=config.build_tag,
                findings=[f for fs in roles.findings.values() for f in fs],
                calls=_calls(calls_log),
            )
            record = replay_selected(record, execute, seeds=seeds)
        return _finish(
            ctx,
            slot,
            run_dir,
            execute,
            result,
            record,
            budget,
            calls_log,
            seeds,
            model_id=ctx.model_id(model),
            vision=True,
            seeded_root=str(seeded.candidate_id) if seeded is not None else None,
        )

    return run


def chain_runner(
    config: CampaignConfig, task_set: TaskSet, repo: Path, raw: Path, **seams: Any
) -> SlotRunner:
    """A Track R run of cell A (one chain of names-only evolution) or B3 (three chains of MA's functional critic and
    evolution, no vision) from the stored seeded root (``runs_v2.baselines``), its replays and its final record."""
    ctx = _context(config, task_set, repo, raw, **seams)

    def run(slot: Slot, run_dir: Path, run_id: UUID) -> SlotOutcome:
        if slot.kind != "run" or slot.track != "R" or slot.cell not in CHAIN_CELLS:
            raise InfraFailure("harness_defect", f"the chain runner got {slot.key}")
        cell = cast(Any, slot.cell)
        task, goal, catalogue, catalogue_path = ctx.inputs(slot.task_id)
        prompt = ctx.prompt(task, goal)
        budget = Budget(ctx.caps(cell))
        calls_log = run_dir / "calls.jsonl"
        model = ctx.model_call(
            sink=jsonl_sink(calls_log), io_sink=jsonl_io_sink(run_dir / "io.jsonl")
        )
        candidates = run_dir / "candidates"
        evidence = RunEvidence(candidates)
        made: list[MARoles] = []

        def chain(k: int) -> Any:
            if cell == "A":
                names = NamesRoles(
                    call=model,
                    task_prompt=prompt,
                    goal=goal,
                    catalogue=catalogue,
                    cell="A",
                    budget=budget,
                    vision=False,
                )
                made.append(names)
                return names
            roles = MARoles(
                call=model,
                task_prompt=prompt,
                goal=goal,
                catalogue=catalogue,
                cell="B3",
                budget=budget,
                evidence=evidence,
                vision=False,  # Bx3 has no vision (01; 04): no vision critic, and its filter serves no frame
            )
            made.append(roles)
            return BChainRoles(roles)

        seeds = ctx.replay_seeds(cell, "R")
        with _stops():
            execute = ctx.execute(goal, catalogue, catalogue_path, candidates)
            seeded = _stored_root(ctx, task, candidates)
            result = ChainRunner(
                cell=cell,
                chain_roles=chain,
                execute=execute,
                budget=budget,
                catalogue=catalogue,
                goal=goal,
            ).run(seeded_root=seeded)
            _no_outage(calls_log)
            record = record_of(
                result,
                run_id=run_id,
                track="R",
                task_id=task.task_id,
                build_tag=config.build_tag,
                findings=[f for roles in made for fs in roles.findings.values() for f in fs],
                calls=_calls(calls_log),
            )
            record = replay_selected(record, execute, seeds=seeds)
        return _finish(
            ctx,
            slot,
            run_dir,
            execute,
            result,
            record,
            budget,
            calls_log,
            seeds,
            model_id=ctx.model_id(model),
            vision=False,
            seeded_root=str(seeded.candidate_id),
        )

    return run


def precompute_runner(
    config: CampaignConfig, task_set: TaskSet, repo: Path, raw: Path, **seams: Any
) -> SlotRunner:
    """A Track R block's ``precompute``: the task's seeded root executed once (seed 0, no model call) into the store,
    or nothing when it is stored. The slot's record is the store's ``seeded_root.json``."""
    ctx = _context(config, task_set, repo, raw, **seams)

    def run(slot: Slot, run_dir: Path, run_id: UUID) -> SlotOutcome:
        if slot.kind != "precompute" or slot.track != "R":
            raise InfraFailure("harness_defect", f"the precompute runner got {slot.key}")
        task, goal, catalogue, catalogue_path = ctx.inputs(slot.task_id)
        spec = ctx.seeded_spec(task)
        home = seeded_root_path(ctx.store, task.task_id, spec).parent
        with _stops():
            execute = ctx.execute(goal, catalogue, catalogue_path, home / "candidates")
            seeded, executed = precompute_seeded_root(
                ctx.store, task.task_id, spec, execute, template_sha256=ctx.template()
            )
        jobs = [seeded.report.worker_seconds] if executed and seeded.report is not None else []
        ctx.sidecar(run_dir, slot, seeded_root=str(seeded.candidate_id), executed_now=executed)
        root_job = home / "candidates" / str(seeded.candidate_id)
        return SlotOutcome(
            record=(home / "seeded_root.json").relative_to(ctx.raw).as_posix(),
            worker_seconds=round(sum(jobs), 1),
            executions=len(jobs),
            model_calls=0,
            usd="0",
            job_seconds=[round(s, 1) for s in jobs],
            # the root's job is in the store, beside its record: its bytes are this slot's evidence
            evidence_paths=[root_job.relative_to(ctx.raw).as_posix()] if executed else [],
        )

    return run


def single_agent_runner(
    config: CampaignConfig, task_set: TaskSet, repo: Path, raw: Path, **seams: Any
) -> SlotRunner:
    """A Track G or Track R run of S* (its free tool-using loop) or S*-struct (MA's rounds in one context), its replays
    and its final record, as ``scripts/stage3_dev_run.py``'s ``run_single`` assembles a dev run."""
    ctx = _context(config, task_set, repo, raw, **seams)

    def run(slot: Slot, run_dir: Path, run_id: UUID) -> SlotOutcome:
        from scenelab.models.stage3_lock import load_stage3_lock
        from scenelab.runs_v2.context import ContextManager
        from scenelab.runs_v2.single_agent import TOOLS, Workspace, run_single_agent
        from scenelab.runs_v2.struct_roles import StructRoles
        from scenelab.runs_v2.visibility import visible_report

        if slot.kind != "run" or slot.track not in ("G", "R") or slot.cell not in SA_CELLS:
            raise InfraFailure("harness_defect", f"the single-agent runner got {slot.key}")
        cell = cast(CellId, slot.cell)
        track = cast(Any, slot.track)
        task, goal, catalogue, catalogue_path = ctx.inputs(slot.task_id)
        budget = Budget(ctx.caps(cell))
        policy = load_stage3_lock().context_policy
        if policy is None:
            raise InfraFailure("harness_defect", "the stage 3 lock has no context policy")
        context = ContextManager(
            system=(ctx.repo / "prompts" / "v2" / "single_agent.md").read_text(encoding="utf-8"),
            tools=TOOLS,
            mask_above_tokens=policy.mask_above_tokens,
            mask_above_bytes=policy.mask_above_bytes,
            hard_input_tokens=policy.hard_input_tokens,
        )
        caps = {k: v for k, v in vars(budget.caps).items() if not k.startswith("_")}
        facts = pinned_facts(ctx.prompt(task, goal), goal, catalogue, caps)
        context.pin({"role": "user", "content": json.dumps(facts, sort_keys=True, default=str)})
        calls_log = run_dir / "calls.jsonl"
        model = ctx.turn_model(
            cell, sink=jsonl_sink(calls_log), io_sink=jsonl_io_sink(run_dir / "io.jsonl")
        )
        candidates = run_dir / "candidates"
        seeds = ctx.replay_seeds(cell, track)
        halted: str | None = None
        with _stops():
            execute = ctx.execute(goal, catalogue, catalogue_path, candidates)
            ws = Workspace(
                cell=cell,
                budget=budget,
                execute=execute,
                catalogue=catalogue,
                goal=goal,
                evidence=RunEvidence(candidates),
                track=track,
            )
            seeded = _stored_root(ctx, task, candidates) if track == "R" else None
            best_so_far: UUID | None = None
            if cell == "S*-struct":
                # its critique reads frames as MA's vision critic does: the same information as MA (03 §6.2)
                roles = StructRoles(ws, context, model, vision=True)
                result = RunScheduler(
                    cell=cell,
                    roles=roles,
                    execute=execute,
                    budget=budget,
                    catalogue=catalogue,
                    goal=goal,
                    accepted_final=roles.accepted_final,
                ).run(seeded_root=seeded, max_rounds=MAX_ROUNDS)
                accepted = roles.accepted_final()
                final = accepted.candidate_id if accepted is not None else None
                halted = roles.halted
            else:
                if seeded is not None:
                    seeded.shared_root = True
                    if seeded.report is not None:
                        seeded.view = visible_report(seeded.report, cell)
                    ws.add_root(seeded)
                single = run_single_agent(ws, context, model)
                result = RunResult(
                    cell=cell,
                    candidates=list(ws.candidates.values()),
                    rejections=list(ws.rejected),
                    selected=single.selected,
                    selection_rule=single.selection_rule,
                    binding_cap=budget.binding,
                    stop_reason=single.stop_reason,
                    budget=budget,
                    rounds=0,
                    protected_ids=list(goal.protected_ids),
                )
                final = ws.final.candidate_id if ws.final is not None else None
                if ws.best_so_far is not None:
                    best_so_far = ws.best_so_far.candidate_id
            _no_outage(calls_log)
            record = record_of(
                result,
                run_id=run_id,
                track=track,
                task_id=task.task_id,
                build_tag=config.build_tag,
                calls=_calls(calls_log),
                final_id=final,
                best_so_far_id=best_so_far,
                masking_events=context.events,
            )
            record = replay_selected(record, execute, seeds=seeds)
        (run_dir / "masking_events.jsonl").write_text(context.masking_log(), encoding="utf-8")
        return _finish(
            ctx,
            slot,
            run_dir,
            execute,
            result,
            record,
            budget,
            calls_log,
            seeds,
            model_id=ctx.model_id(model),
            vision=True,  # S*: its view_frames tool; S*-struct: its critique reads frames
            seeded_root=str(seeded.candidate_id) if seeded is not None else None,
            halted=halted,
            masking_events=len(context.events),
        )

    return run


class _RootOnly:
    """The prevalence arm's roles: MA-static's planner for the one root, shown the earlier proposals' rejections
    (``refusals``) when it proposes again, and no critic or ranker (``critique`` and ``rank`` are never asked for a
    call; the arm has no later round)."""

    def __init__(self, roles: MARoles) -> None:
        self.roles = roles
        self.refusals: list[dict[str, Any]] = []

    def roots(self, n: int) -> tuple[list[dict[str, Any]], Cost]:
        return self.roles.roots(n, self.refusals)

    def critique(self, candidates: Any) -> Cost:
        return Cost()

    def rank(self, eligible: Any) -> tuple[list[UUID], Cost]:
        return [c.candidate_id for c in eligible], Cost()

    def child(self, parent: Any, kind: Any) -> tuple[None, Cost]:
        return None, Cost()


def _no_scene(parse_error: str | None) -> PatchRejection:
    """A root proposal whose reply held no scene, refused as the validator refuses a scene that fails the schema
    (``SPEC_INVALID``, step 3), so the next proposal is shown the parse error (the manager's ruling of 23 Oct)."""
    reason = parse_error or "the reply did not parse as a planner draft"
    return PatchRejection(
        code=V2ErrorCode.SPEC_INVALID,
        step="3",
        message=f"the reply held no scene: {reason}"[:2000],
        field_errors=[],
    )


def prevalence_runner(
    config: CampaignConfig, task_set: TaskSet, repo: Path, raw: Path, **seams: Any
) -> SlotRunner:
    """One prompt of the prevalence arm (06 §2.3: "one MA-static root, one execution, 3 replays"): MA-static's planner
    proposes one root, executed once, replayed on the DVC seeds; its record is an MA-static Track G record.  A root
    the validator or the pre-check rejects is proposed again, up to ``PREVALENCE_ROOT_PROPOSALS`` proposals in all,
    each shown the rejections so far; a reply that holds no scene is a rejection too (``_no_scene``), and the call
    cap ends the proposals."""
    ctx = _context(config, task_set, repo, raw, **seams)

    def run(slot: Slot, run_dir: Path, run_id: UUID) -> SlotOutcome:
        if slot.kind != "prevalence" or slot.track != "P":
            raise InfraFailure("harness_defect", f"the prevalence runner got {slot.key}")
        task, goal, catalogue, catalogue_path = ctx.inputs(slot.task_id)
        budget = Budget(ctx.caps("MA-static"))
        calls_log = run_dir / "calls.jsonl"
        model = ctx.model_call(
            sink=jsonl_sink(calls_log), io_sink=jsonl_io_sink(run_dir / "io.jsonl")
        )
        candidates = run_dir / "candidates"
        roles = MARoles(
            call=model,
            task_prompt=ctx.prompt(task, goal),
            goal=goal,
            catalogue=catalogue,
            cell="MA-static",
            budget=budget,
            evidence=RunEvidence(candidates),
            vision=False,  # no critic runs
        )
        seeds = DVC_SEEDS
        with _stops():
            execute = ctx.execute(goal, catalogue, catalogue_path, candidates)
            planner = _RootOnly(roles)
            scheduler = RunScheduler(
                cell="MA-static",
                roles=planner,
                execute=execute,
                budget=budget,
                catalogue=catalogue,
                goal=goal,
                roots=1,
            )
            proposals = 0
            while proposals < PREVALENCE_ROOT_PROPOSALS:
                calls, refused = budget.model_calls, len(scheduler.rejections)
                scheduler.start()  # one planner call; a root that passes is executed once
                if budget.model_calls == calls:
                    break  # the call cap left no planner call
                proposals += 1
                if scheduler.candidates:
                    break  # a root passed
                if len(scheduler.rejections) == refused:  # the reply held no scene: a rejection too
                    scheduler.rejections.append(_no_scene(roles.last_parse_error))
                planner.refusals = [r.model_dump(mode="json") for r in scheduler.rejections]
            executed = [c for c in scheduler.candidates if c.executed]
            result = RunResult(
                cell="MA-static",
                candidates=scheduler.candidates,
                rejections=scheduler.rejections,
                selected=executed[0] if executed else None,
                selection_rule=PREVALENCE_SELECTION_RULE,
                binding_cap=budget.binding,
                stop_reason=PREVALENCE_STOP_REASON,
                budget=budget,
                rounds=0,
                events=scheduler.log,
                protected_ids=list(goal.protected_ids),
            )
            _no_outage(calls_log)
            record = record_of(
                result,
                run_id=run_id,
                track="G",
                task_id=task.task_id,
                build_tag=config.build_tag,
                calls=_calls(calls_log),
                arm="prevalence",
                root_proposals=proposals or None,
            )
            record = replay_selected(record, execute, seeds=seeds)
        return _finish(
            ctx,
            slot,
            run_dir,
            execute,
            result,
            record,
            budget,
            calls_log,
            seeds,
            arm="prevalence",
            model_id=ctx.model_id(model),
            vision=False,
        )

    return run


def _completed_record(raw: Path, key: str) -> Path:
    """The record of ``key``'s completed attempt, as the campaign's ledger names it and checked against its hash."""
    ledger = raw / LEDGER
    rows = (
        [
            json.loads(line)
            for line in ledger.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if ledger.is_file()
        else []
    )
    done = [
        r
        for r in rows
        if r.get("type") == "attempt" and r.get("slot") == key and r.get("status") == "completed"
    ]
    if not done:
        raise Attention(f"{key} has no completed attempt to derive from")
    path = raw / done[-1]["record"]["path"]
    if _sha256(path) != done[-1]["record"]["sha256"]:
        raise Attention(
            f"{key}'s record {done[-1]['record']['path']} is not the one the ledger names"
        )
    return path


def derived_runner(
    config: CampaignConfig, task_set: TaskSet, repo: Path, raw: Path, **seams: Any
) -> SlotRunner:
    """A derived replay-only arm (MA-1shot of MA on Track G, B(k = 1) of B3 on Track R, C1's execution-matched MA on
    Track G): the arm's candidate from the parent's completed record (for C1's arm cut at the block's MA-static run's
    executions, that run's completed record as ``matched``), replayed on the arm's seeds (fresh launches, no model
    call; none when C1's selection is MA's own, whose replays it reuses), the derived record in the slot's own run
    directory once it recomputes."""
    ctx = _context(config, task_set, repo, raw, **seams)

    def run(slot: Slot, run_dir: Path, run_id: UUID) -> SlotOutcome:
        if slot.kind != "derived" or slot.arm not in ARMS or slot.parent is None:
            raise InfraFailure("harness_defect", f"the derived runner got {slot.key}")
        arm = slot.arm
        parent = RunRecordV2.model_validate_json(
            _completed_record(ctx.raw, slot.parent).read_bytes()
        )
        if (parent.cell, parent.track, parent.task_id) != (
            ARMS[arm].parent_cell,
            ARMS[arm].track,
            slot.task_id,
        ):
            raise InfraFailure(
                "harness_defect", f"{slot.key}: the parent is {parent.cell} on {parent.track}"
            )
        matched_cell = ARMS[arm].matched_cell
        matched = (
            RunRecordV2.model_validate_json(
                _completed_record(
                    ctx.raw, f"{slot.study}/{slot.block_id}/{matched_cell}"
                ).read_bytes()
            )
            if matched_cell is not None
            else None
        )
        _, goal, catalogue, catalogue_path = ctx.inputs(slot.task_id)
        with _stops():
            execute = ctx.execute(goal, catalogue, catalogue_path, run_dir / "candidates")
            derived = replay_derived(parent, execute, arm, matched=matched)
        problems = recompute_derived(derived, parent, matched)
        if problems:
            raise InfraFailure(
                "harness_defect", f"the derived record does not recompute: {problems[:5]}"
            )
        path = derived_path(run_dir, arm)
        write_derived(path, derived)
        jobs, worker, shared = _replay_jobs(execute, derived.replays)
        ctx.sidecar(
            run_dir,
            slot,
            parent_slot=slot.parent,
            parent_run_id=str(parent.run_id),
            matched_run_id=str(matched.run_id) if matched is not None else None,
            replay_seeds=list(ARMS[arm].seeds) if derived.replays else [],
        )
        return SlotOutcome(
            record=path.relative_to(ctx.raw).as_posix(),
            worker_seconds=round(worker, 1),
            executions=0,  # replays only: no in-loop execution
            model_calls=0,
            usd="0",
            job_seconds=[round(s, 1) for s in jobs],
            replay_shared_s=[round(s, 1) for s in shared],
        )

    return run


def study2_runner(
    config: CampaignConfig, task_set: TaskSet, repo: Path, raw: Path, **seams: Any
) -> SlotRunner:
    """One Study 2 run of an organisation on an instance (``scripts/study2_dev_run.py``'s wiring in the campaign), its
    replays on the DVC seeds and its final record with the construction steps."""
    ctx = _context(config, task_set, repo, raw, **seams)

    def run(slot: Slot, run_dir: Path, run_id: UUID) -> SlotOutcome:
        if slot.kind != "run" or slot.study != "S2" or slot.cell not in STUDY2_CELLS:
            raise InfraFailure("harness_defect", f"the Study 2 runner got {slot.key}")
        cell = cast(CellId, slot.cell)
        org = next(o for o, c in CELL_OF_ORG.items() if c == cell)
        task, goal, catalogue, catalogue_path = ctx.inputs(slot.task_id)
        seed = SceneSpec.model_validate_json((ctx.repo / str(task.root_seed)).read_bytes())
        prompt = ctx.prompt(task, goal)
        budget = Budget(ctx.caps(cell))
        calls_log = run_dir / "calls.jsonl"
        model = ctx.model_call(
            sink=jsonl_sink(calls_log), io_sink=jsonl_io_sink(run_dir / "io.jsonl")
        )
        candidates = run_dir / "candidates"
        verifier = MARoles(
            call=model,
            task_prompt=prompt,
            goal=goal,
            catalogue=catalogue,
            cell=cell,
            budget=budget,
            evidence=RunEvidence(candidates),
            vision=False,  # 03 §4.4: Study 2 verifies without the vision critic
        )
        roles = Study2Roles(
            org=org,
            call=model,
            task_prompt=prompt,
            goal=goal,
            catalogue=catalogue,
            seed=seed,
            budget=budget,
            verifier=verifier,
        )
        seeds = ctx.replay_seeds(cell, "G")
        with _stops():
            execute = ctx.execute(goal, catalogue, catalogue_path, candidates)
            scheduler = RunScheduler(
                cell=cell,
                roles=roles,
                execute=execute,
                budget=budget,
                catalogue=catalogue,
                goal=goal,
                roots=STUDY2_ROOTS,
            )
            result = scheduler.run(max_rounds=MAX_ROUNDS)
            _no_outage(calls_log)
            record = record_of(
                result,
                run_id=run_id,
                track="G",
                task_id=task.task_id,
                build_tag=config.build_tag,
                findings=[f for fs in verifier.findings.values() for f in fs],
                calls=_calls(calls_log),
                construction=[dataclasses.asdict(s) for s in roles.steps],
            )
            record = replay_selected(record, execute, seeds=seeds)
        return _finish(
            ctx,
            slot,
            run_dir,
            execute,
            result,
            record,
            budget,
            calls_log,
            seeds,
            model_id=ctx.model_id(model),
            vision=False,
            study="S2",
            org=org,
            n_objects=task.n_objects,
            root_seed=task.root_seed,
            root_seed_sha256=_sha256(ctx.repo / str(task.root_seed)),
            construction_tokens={"input": roles.input_tokens, "output": roles.output_tokens},
            prompt_hashes=dict(roles.prompt_hashes),
        )

    return run


def study3b_runner(
    config: CampaignConfig, task_set: TaskSet, repo: Path, raw: Path, **seams: Any
) -> SlotRunner:
    """One Study 3b prompt through one exemplar arm (``runs_v2.study3b.run_instance``): two root builds, each
    executed once if valid, and its record with the gate reports, which must recompute.  ``seams`` as the others'
    plus ``pool`` (the exemplar pool, by family)."""
    pools: Mapping[str, Pool] | None = seams.pop("pools", None)
    ctx = _context(config, task_set, repo, raw, **seams)

    def run(slot: Slot, run_dir: Path, run_id: UUID) -> SlotOutcome:
        if slot.kind != "run" or slot.study != "S3b" or slot.cell not in STUDY3B_CELLS:
            raise InfraFailure("harness_defect", f"the Study 3b runner got {slot.key}")
        arm = cast(Arm, slot.cell)
        task, goal, catalogue, catalogue_path = ctx.inputs(slot.task_id)
        pool_file = pool_path(task.family, ctx.repo)
        pool = pools[task.family] if pools is not None else Pool.load(pool_file)
        budget = Budget(ctx.caps("MA-static"))  # MA's planners, prompt for prompt (03 §12)
        calls_log = run_dir / "calls.jsonl"
        model = ctx.model_call(
            sink=jsonl_sink(calls_log), io_sink=jsonl_io_sink(run_dir / "io.jsonl")
        )
        reports: dict[UUID, GateReport] = {}
        specs: dict[str, SceneSpec] = {}
        with _stops():
            execute = ctx.execute(goal, catalogue, catalogue_path, run_dir / "candidates")

            def executed(spec: SceneSpec, cid: UUID) -> GateReport:
                specs[spec.sha256()] = spec
                reports[cid] = execute(spec, cid)
                return reports[cid]

            (arm_run,) = run_instance(
                task_id=task.task_id,
                task_prompt=ctx.prompt(task, goal),
                goal=goal,
                catalogue=catalogue,
                pool=pool,
                call=model,
                execute=executed,
                budget=budget,
                arms=(arm,),
            )
            _no_outage(calls_log)
        calls = _calls(calls_log)
        record = study3b_record(
            run_id=run_id,
            task_id=task.task_id,
            family=task.family,
            pool_sha256=_sha256(pool_file) if pool_file.is_file() else None,
            arm_run=arm_run,
            reports=reports,
            calls=calls,
            budget=budget,
            specs=specs,
        )
        problems = recompute_study3b(record, pool=pool)
        if problems:
            raise InfraFailure(
                "harness_defect", f"the 3b record does not recompute: {problems[:5]}"
            )
        path = run_dir / STUDY3B_RECORD
        path.write_bytes(record.canonical_json())
        ctx.sidecar(
            run_dir,
            slot,
            study="S3b",
            arm=arm,
            model_id=ctx.model_id(model),
            caps={"job_timeout_s": budget.caps.job_timeout_s},
        )
        jobs = [b.worker_seconds for b in record.builds if b.executed]
        return SlotOutcome(
            record=path.relative_to(ctx.raw).as_posix(),
            worker_seconds=round(sum(jobs), 1),
            executions=budget.executions,
            model_calls=budget.model_calls,
            usd=str(budget.usd),
            job_seconds=[round(s, 1) for s in jobs],
            served_models=sorted({str(c["served_model"]) for c in calls if c.get("served_model")}),
            in_loop_wall_s=round(budget.wall_s(), 1),
        )

    return run


def worker_runners(
    config: CampaignConfig, task_set: TaskSet, repo: Path, raw: Path
) -> CampaignRunners:
    """The runners the worker has today (see the module's TODO list for the rest)."""
    ma = with_slot_lock(ma_family_runner(config, task_set, repo, raw))
    chains = with_slot_lock(chain_runner(config, task_set, repo, raw))
    single = with_slot_lock(single_agent_runner(config, task_set, repo, raw))
    derived = with_slot_lock(derived_runner(config, task_set, repo, raw))
    study2 = with_slot_lock(study2_runner(config, task_set, repo, raw))
    study3b = with_slot_lock(study3b_runner(config, task_set, repo, raw))
    return CampaignRunners(
        by_kind={
            "precompute": with_slot_lock(precompute_runner(config, task_set, repo, raw)),
            "prevalence": with_slot_lock(prevalence_runner(config, task_set, repo, raw)),
        },
        by_cell={
            **dict.fromkeys(MA_CELLS, ma),
            **dict.fromkeys(CHAIN_CELLS, chains),
            **dict.fromkeys(SA_CELLS, single),
            **dict.fromkeys(STUDY2_CELLS, study2),
            **dict.fromkeys(STUDY3B_CELLS, study3b),
        },
        by_arm=dict.fromkeys(ARMS, derived),
        tracks=frozenset({"G", "R"}),
    )
