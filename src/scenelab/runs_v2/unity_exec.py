"""The stage 3 cells' executor and evidence on the real Unity worker (dev runs; S3-B14 to S3-B16).

Until E1's v2 job runner exists, a candidate is executed the way the apartment validation runs a
fixture (S3-B33): ``scripts/unity_v2_suite.py --playmode`` copies ``UnityProjectV2/`` into a fresh
workspace and runs, under the worker lock (runbook rule 3), the build, the named EditMode tests and
one PlayMode launch with the 2 s pre-roll and the 30 s episode.  Every job takes a fair turn
(``ops.worker_lock.fair_worker_lock``: its QUEUE line, the lanes queued before it go first, then the
lock), because a run takes the worker many times and must not starve a lane queued meanwhile.  E1's verifier
(:func:`scenelab.verify_v2.verifier.verify_episode`) then turns the episode's telemetry v2 and traces
into the :class:`GateReport` the scheduler reads; a candidate that did not build is an unbuilt report,
never an exception, so a broken patch costs one execution like any other.

:class:`RunEvidence` serves MA's roles and the S\\* tools from the same run directories: a
deterministic telemetry summary (min, max, mean, 5th / 50th / 95th percentiles and the first time
each column reaches its extreme, per robot), at most 100 raw rows, and the build and test logs.  The
episode's frames come from the capture of S3-B30 (``first_in_session/capture/``, staged by the
suite's ``--goal``): ``frames`` returns the canonical frames and, around a time between them, stream A's
beauty frames (``beauty_a``), each labelled ``<camera>_t<seconds>`` with its own time, the label the cells'
visibility filter reads; ``mask_stats`` reads each canonical frame's label mask (``verify_v2.capture_frames``).
Probe passes (``canonical_probe``, ``probe_a``, ``probe_b``, ``probe_heldout``) are shadow images and are never
served.  The gate report and the frames come from the same episode, the launch's first.

Every candidate's files are under ``<root>/<candidate_id>/``: ``spec.json``, ``job/`` (the suite's
output) and ``gate_report.json``.

In-loop executions are nominal (seed 0, no episode inputs).  :meth:`UnityV2Executor.replay` replays a
candidate on the replay seeds (05 §13, 06 §4.1) with one suite call (``--seeds ... --episode-inputs
v2``: one build and EditMode run, then one PlayMode launch per seed with ``make_episode_inputs_v2``'s
perturbations), under ``<root>/<candidate_id>/replays/``; :func:`replay_selected` adds the selected
candidate's replays, their inputs and their receipts to a run record.

A campaign job has a job timeout (06 §3: burn-in p99 x 1.15; the manager's judgment of 23 Oct, Prereg-1 checklist
§6): ``locked_suite_runners(..., job_timeout_s=...)`` passes it to the suite, which stops the launch that passes it
with its process tree (``--job-timeout-s``: staging, build, EditMode and PlayMode summed; each replay seed a job of
its own); the per-launch ``--timeout-s`` stays a backstop above it. A job over its timeout is the candidate's outcome,
an unbuilt report whose compile error starts ``job_timeout``, counted in the cell's executions and worker-seconds;
unless infrastructure is evident in the same job (a Unity crash before the timeout, the display unavailable), which
the strict executor raises as before. The suite call itself has a deadline (its jobs' timeouts plus
``SUITE_GRACE_S``): a suite that outlives it is stopped with its process group and is ``suite_timeout``.
"""

from __future__ import annotations

import json
import math
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final
from uuid import UUID

from scenelab.contracts.common import canonical_json_bytes
from scenelab.contracts.v2.capture import RULE
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.episode import EpisodeInputsV2, make_episode_inputs_v2
from scenelab.contracts.v2.gates import GateReport
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.ops.worker_lock import fair_worker_lock
from scenelab.paths import repo_root
from scenelab.runs_v2.derived import (
    DerivedRecordV2,
    arm_of,
    derived_record,
    matched_count,
    reuses_parent_replays,
)
from scenelab.runs_v2.record import RunRecordV2, as_built, with_replays
from scenelab.runs_v2.replay import replay_seeds
from scenelab.verify_v2 import capture_frames
from scenelab.verify_v2.shadows import evaluate_shadows
from scenelab.verify_v2.telemetry import TEXT_COLUMNS, load_robot_telemetry
from scenelab.verify_v2.traces import load_trace
from scenelab.verify_v2.verifier import BuildFacts, verify_episode

# The columns a summary covers when the caller names none: motion, progress, penetration, contacts.
DEFAULT_COLUMNS: Final = (
    "speed_m_s",
    "remaining_distance_m",
    "robot_max_pen_m",
    "prop_max_pen_m",
    "contact_count",
    "torso_up_y",
)
MAX_RAW_ROWS: Final = 100
LOG_CHARS: Final = 12_000
LOGS: Final = {"build": "editor.log", "editmode": "editmode.log", "playmode": "playmode.log"}

SuiteRunner = Callable[[Path, Path, Path, Path], int]  # (spec, catalogue, goal, out) -> exit code
# (spec, catalogue, goal, out, seeds, dm1a_promoted) -> exit code
ReplaySuiteRunner = Callable[[Path, Path, Path, Path, Sequence[int], bool], int]
EPISODE_DIR: Final = (
    "first_in_session"  # the launch's first episode: the one a job keeps (05 §12.1)
)
CANONICAL_KINDS: Final = ("canonical",)
# The compile error of a job stopped at its job timeout starts with this.
JOB_TIMEOUT: Final = "job_timeout"
# The detail of an editor hang before the project loaded starts with this (the integrity report counts them).
EDITOR_HANG: Final = "editor_hang"
# The suite's own work after a job's last launch (evidence, summary, the workspace's removal), above its jobs' timeouts.
SUITE_GRACE_S: Final = 300.0
_STOP_WAIT_S: Final = 30.0


def _rule(name: str, key: str) -> Any:
    entry = RULE[name]
    assert isinstance(entry, dict)
    return entry[key]


# The viewable frames between the canonical times (03 §5.2, §6.2: the frames around a violation's t_first): stream A's
# beauty frames, on stream A's period (05 §12.1; FB4's "stream A to 1 s" thins them too).  Kind -> (stream, period).
BEAUTY_KINDS: Final[dict[str, tuple[str, float]]] = {
    "beauty_a": ("A", float(_rule("stream_a", "period_s")))
}
CANONICAL_TIMES_S: Final[tuple[float, ...]] = tuple(float(t) for t in _rule("canonical", "times_s"))
TIME_EPS: Final = 1e-6


def _on(t: float, times: Sequence[float]) -> bool:
    return any(abs(t - w) < TIME_EPS for w in times)


def bracket(samples: Sequence[dict[str, Any]], t: float, period_s: float) -> list[dict[str, Any]]:
    """The samples of one stream that bracket ``t``: the last at or before it and the first after it, each within one
    period (a ``t`` on a sample gets that sample and the next).  Fewer at the episode's ends, none where the stream has
    no sample within a period of ``t``."""
    times = sorted(samples, key=lambda s: float(s["t"]))
    before = [
        s
        for s in times
        if float(s["t"]) <= t + TIME_EPS and t - float(s["t"]) <= period_s + TIME_EPS
    ]
    after = [
        s
        for s in times
        if float(s["t"]) > t + TIME_EPS and float(s["t"]) - t <= period_s + TIME_EPS
    ]
    return before[-1:] + after[:1]


class SuiteOverran(Exception):
    """A suite call outlived its deadline and was stopped with its process group: the harness did not stop its own
    job, so it is infrastructure (``suite_timeout``), never the candidate's outcome."""


def _stop_group(process: subprocess.Popen[bytes]) -> None:
    """TERM, then KILL, to the suite's own process group, each until the group is gone or ``_STOP_WAIT_S`` passes. The
    Unity launch has a session of its own; its ``posix_guard`` stops the editor when the suite dies first."""
    if sys.platform == "win32":
        process.kill()
        process.wait(timeout=_STOP_WAIT_S)
        return
    for sig in (signal.SIGTERM, signal.SIGKILL):
        with suppress(ProcessLookupError):
            os.killpg(process.pid, sig)
        deadline = time.monotonic() + _STOP_WAIT_S
        while time.monotonic() < deadline:
            process.poll()  # reap the leader, so that only live members keep the group
            try:
                os.killpg(process.pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.2)


def _suite(
    spec: Path, catalogue: Path, goal: Path, out: Path, *extra: str, deadline_s: float | None = None
) -> int:
    """``scripts/unity_v2_suite.py`` on the worker's display (DISPLAY :2 with its cookie, whatever the
    calling unit's environment says: the 18 Oct X11 lesson). With ``deadline_s`` the suite runs in a process group of
    its own, stopped when the deadline passes (``SuiteOverran``)."""
    env = {**os.environ, "DISPLAY": ":2", "XAUTHORITY": str(Path.home() / ".Xauthority")}
    cmd = [
        "uv",
        "run",
        "--frozen",
        "python",
        "scripts/unity_v2_suite.py",
        "--spec",
        str(spec),
        "--catalogue",
        str(catalogue),
        "--goal",
        str(goal),
        "--out",
        str(out),
        *extra,
    ]
    if deadline_s is None:
        return subprocess.run(cmd, cwd=repo_root(), env=env, check=False).returncode
    process = subprocess.Popen(cmd, cwd=repo_root(), env=env, start_new_session=True)
    try:
        return process.wait(timeout=deadline_s)
    except subprocess.TimeoutExpired:
        _stop_group(process)
        raise SuiteOverran(
            f"the suite call passed its {deadline_s:.0f} s deadline and was stopped"
        ) from None


def run_suite_subprocess(spec: Path, catalogue: Path, goal: Path, out: Path) -> int:
    """One nominal PlayMode launch (``--playmode``): an in-loop execution."""
    return _suite(spec, catalogue, goal, out, "--playmode")


def locked_suite_runners(
    runtime_v2_lock: Path, *, job_timeout_s: float | None = None
) -> tuple[SuiteRunner, ReplaySuiteRunner]:
    """A campaign job's suite calls (S3-B32, 06 §7 warm/cold control): seeded only from the shader cache the stage 3
    runtime lock pins, never published; a missing or damaged pinned cache is the suite's exit 3 (ATTENTION). With
    ``job_timeout_s`` (the campaign's caps) each job has its job timeout, and each call the deadline of its jobs'
    timeouts plus ``SUITE_GRACE_S`` (a replay call holds one job per seed)."""
    locked: tuple[str, ...] = (
        "--shader-cache",
        "locked",
        "--runtime-v2-lock",
        str(runtime_v2_lock),
    )
    if job_timeout_s is not None:
        locked += ("--job-timeout-s", str(job_timeout_s))

    def deadline(jobs: int) -> float | None:
        return None if job_timeout_s is None else jobs * job_timeout_s + SUITE_GRACE_S

    def run(spec: Path, catalogue: Path, goal: Path, out: Path) -> int:
        return _suite(spec, catalogue, goal, out, "--playmode", *locked, deadline_s=deadline(1))

    def replay(
        spec: Path,
        catalogue: Path,
        goal: Path,
        out: Path,
        seeds: Sequence[int],
        dm1a_promoted: bool,
    ) -> int:
        extra = ["--seeds", ",".join(str(s) for s in seeds), "--episode-inputs", "v2"]
        dm1a = ["--dm1a-promoted"] if dm1a_promoted else []
        return _suite(
            spec, catalogue, goal, out, *extra, *dm1a, *locked, deadline_s=deadline(len(seeds))
        )

    return run, replay


def check_suite_run(rc: int, summary: dict[str, Any], job: Path) -> None:
    """A campaign (strict) executor's reading of one suite call: what is not a candidate's outcome raises.

    * the suite's exit 3 or an ``attention`` summary (``--shader-cache locked``): ``Attention``;
    * no summary (a crash, or a launch past the suite's own timeout): ``InfraFailure("unity_crash")``;
    * the suite's exit 2 or an ``error`` summary (it refused the job): ``InfraFailure("harness_defect")``;
    * a launch the suite stopped before its editor loaded the project (``editor_hangs``: the load watchdog, or a job
      timeout or backstop whose own log shows no load): ``InfraFailure("unity_crash")`` with a detail starting
      ``editor_hang``, since the candidate's work had not begun (the manager's ruling of 23 Oct; a hang that repeats on
      every re-run of a slot ends in ATTENTION through the re-run limit, never in infrastructure for ever);
    * a launch past the suite's per-launch backstop (``suite_timeouts``): ``InfraFailure("suite_timeout")``;
    * a build launch that left no build receipt (the builder never finished), or an EditMode or PlayMode launch that
      exited abnormally (not 0 or 2, Unity's "tests failed") and, for PlayMode, left no episode receipt:
      ``InfraFailure("unity_crash")``; this holds for every launch of the job that ended before a job timeout.

    Everything else is the candidate's outcome: a build the builder reported as failed (an unbuilt report), failing
    named tests, failing gates, a launch stopped at the job timeout (``job_timeout``). Dev runs keep the non-strict
    reading, where any failure is an unbuilt report."""
    from scenelab.contracts.v2.campaign import EXIT_ATTENTION
    from scenelab.runs_v2.campaign import Attention, InfraFailure

    if rc == EXIT_ATTENTION or summary.get("attention"):
        raise Attention(f"the suite stopped the job: {summary.get('attention') or 'exit 3'}")
    if not summary:
        raise InfraFailure("unity_crash", f"the suite exited {rc} and left no summary")
    if rc == 2 or summary.get("error"):
        raise InfraFailure(
            "harness_defect", f"the suite refused the job (exit {rc}): {summary.get('error')}"
        )
    hangs = summary.get("editor_hangs") or []
    if hangs:
        raise InfraFailure(
            "unity_crash",
            f"{EDITOR_HANG}: the editor hung before it loaded the project ({', '.join(hangs)})",
        )
    overran = summary.get("suite_timeouts") or []
    if overran:
        raise InfraFailure(
            "suite_timeout",
            f"a launch passed the suite's per-launch timeout ({', '.join(overran)})",
        )
    stages = {
        str(s["stage"]): int(s["exit_code"])
        for s in summary.get("stages", [])
        if s.get("exit_code")
        is not None  # a stopped launch (a job timeout: the candidate's outcome)
    }
    if "build" in stages and not (job / "build_receipt.json").is_file():
        raise InfraFailure(
            "unity_crash", f"the build launch exited {stages['build']} without a build receipt"
        )
    for stage, code in stages.items():
        if code in (0, 2) or stage == "build":
            continue
        if stage == "editmode":
            raise InfraFailure("unity_crash", f"the EditMode launch exited {code}")
        seed = stage.removeprefix("playmode_seed_") if stage.startswith("playmode_seed_") else None
        episode = (job / f"seed_{seed}" if seed else job) / EPISODE_DIR
        if not (episode / "episode_receipt.json").is_file():
            raise InfraFailure(
                "unity_crash", f"the {stage} launch exited {code} without an episode receipt"
            )


def run_replay_suite_subprocess(
    spec: Path, catalogue: Path, goal: Path, out: Path, seeds: Sequence[int], dm1a_promoted: bool
) -> int:
    """The replays: one build, then one PlayMode launch per seed with the seed's EpisodeInputsV2."""
    extra = ["--seeds", ",".join(str(s) for s in seeds), "--episode-inputs", "v2"]
    return _suite(
        spec, catalogue, goal, out, *extra, *(["--dm1a-promoted"] if dm1a_promoted else [])
    )


@dataclass(frozen=True)
class ReplayCall:
    """One replay suite call's worker time (the ledger's, not the record's): the whole call under the lock, and the part
    every seed's job shares before its own PlayMode launch (staging, build, EditMode; the suite's ``seeds_shared_s``,
    None when the suite did not reach the seeds)."""

    candidate_id: UUID
    job_name: str
    seeds: tuple[int, ...]
    worker_s: float
    shared_s: float | None


@dataclass(frozen=True)
class ReplayEpisode:
    """One replay seed: its gate report, the inputs the suite gave it, the ``episode_inputs`` block of
    its receipt (None when the episode did not run) and the template hash the suite pinned into the
    spec it built (the inputs carry that spec's hash)."""

    report: GateReport
    inputs: EpisodeInputsV2
    receipt: dict[str, Any] | None
    template_sha256: str | None = None


def _editmode_passed(summary: dict[str, Any]) -> bool:
    editmode = summary.get("editmode") or {}
    return bool(
        editmode.get("passed") is True
        and not editmode.get("failed")
        and not editmode.get("missing")
        and editmode.get("executed", 0) > 0
        and editmode.get("executed") == editmode.get("total")
    )


@dataclass
class UnityV2Executor:
    """An ``Executor`` (``scheduler.Executor``) over the Unity worker."""

    goal: GoalSpec
    catalogue: Catalogue
    catalogue_path: Path
    root: Path
    lane: str = "s3-dev"
    run_suite: SuiteRunner = run_suite_subprocess
    run_replay_suite: ReplaySuiteRunner = run_replay_suite_subprocess
    # A fair turn before every execution and replay call (QUEUE, yield to the lanes queued earlier, then the lock):
    # a run takes the worker many times, and a polling lane queued meanwhile must not lose every release to it.
    lock: Callable[[str, str], Any] = fair_worker_lock
    clock: Callable[[], float] = time.monotonic
    reports: dict[UUID, GateReport] = field(default_factory=dict)
    # A campaign job (``runs_v2.campaign``): a suite call that is not the candidate's outcome raises
    # (``check_suite_run``) instead of becoming an unbuilt report.
    strict: bool = False
    # Asked after a job timeout in a strict job: ``(ok, why not)`` for the worker's display (``ops.daemon.probe_display``).
    # A display that is gone is infrastructure evident in the job (``display_unavailable``), not the candidate's timeout.
    display_probe: Callable[[], tuple[bool, str]] | None = None
    replay_calls: list[ReplayCall] = field(default_factory=list)

    def _inputs(self, spec: SceneSpec, cid: UUID) -> tuple[Path, Path, Path]:
        base = self.root / str(cid)
        base.mkdir(parents=True, exist_ok=True)
        spec_path = base / "spec.json"
        spec_path.write_bytes(canonical_json_bytes(spec.model_dump(mode="json")))
        goal_path = base / "goal.json"
        goal_path.write_bytes(canonical_json_bytes(self.goal.model_dump(mode="json")))
        return base, spec_path, goal_path

    def __call__(self, spec: SceneSpec, cid: UUID) -> GateReport:
        base, spec_path, goal_path = self._inputs(spec, cid)
        job = base / "job"
        with self.lock(self.lane, f"candidate-{str(cid)[:8]}") as hold:
            started = self.clock()
            rc = self._call(lambda: self.run_suite(spec_path, self.catalogue_path, goal_path, job))
            worker_s = self.clock() - started
            hold.rc = rc
        summary = _summary(job)
        if self.strict:
            self._check(rc, summary, job)
        report = self._report(spec, cid, job / EPISODE_DIR, summary, worker_s, seed=0)
        (base / "gate_report.json").write_bytes(
            canonical_json_bytes(report.model_dump(mode="json"))
        )
        self.reports[cid] = report
        return report

    def replay(
        self,
        spec: SceneSpec,
        cid: UUID,
        seeds: Sequence[int],
        *,
        dm1a_promoted: bool = False,
        job_name: str = "replays",
    ) -> dict[int, ReplayEpisode]:
        """The candidate replayed on ``seeds``, each episode with its seed's EpisodeInputsV2 (05 §13),
        verified with those inputs.  One suite call under the worker lock; a seed whose episode did
        not run gets an unbuilt report."""
        base, spec_path, goal_path = self._inputs(spec, cid)
        job = base / job_name
        with self.lock(self.lane, f"replay-{str(cid)[:8]}") as hold:
            started = self.clock()
            rc = self._call(
                lambda: self.run_replay_suite(
                    spec_path, self.catalogue_path, goal_path, job, seeds, dm1a_promoted
                )
            )
            hold.rc = rc
            worker_s = self.clock() - started
        summary = _summary(job)
        if self.strict:
            self._check(rc, summary, job)
        shared = summary.get("seeds_shared_s")
        self.replay_calls.append(
            ReplayCall(
                cid, job_name, tuple(seeds), worker_s, float(shared) if shared is not None else None
            )
        )
        seconds = summary.get("playmode_seeds") or {}
        out: dict[int, ReplayEpisode] = {}
        for seed in seeds:
            seed_dir = job / f"seed_{seed}"
            inputs_path = seed_dir / "episode_inputs.json"
            inputs = (
                EpisodeInputsV2.model_validate_json(inputs_path.read_bytes())
                if inputs_path.is_file()
                else None
            )
            if inputs is None:  # the suite did not reach this seed: the inputs it would have given
                inputs = make_episode_inputs_v2(
                    as_built(spec, summary.get("template_sha256")),
                    seed,
                    dm1a_promoted=dm1a_promoted,
                )
            episode = seed_dir / EPISODE_DIR
            seed_s = float((seconds.get(str(seed)) or {}).get("seconds") or worker_s / len(seeds))
            report = self._report(
                spec, cid, episode, summary, seed_s, seed=seed, episode_inputs=inputs
            )
            receipt_path = episode / "episode_receipt.json"
            receipt = (
                json.loads(receipt_path.read_text(encoding="utf-8")).get("episode_inputs")
                if receipt_path.is_file()
                else None
            )
            prefix = "replay" if job_name == "replays" else job_name  # replay_<seed>, as before
            (base / f"{prefix}_{seed}_gate_report.json").write_bytes(
                canonical_json_bytes(report.model_dump(mode="json"))
            )
            out[seed] = ReplayEpisode(report, inputs, receipt, summary.get("template_sha256"))
        return out

    def reverify_replays(
        self,
        spec: SceneSpec,
        cid: UUID,
        stored: Mapping[int, GateReport],
        *,
        thresholds: Mapping[str, float] | None = None,
        job_name: str = "replays",
    ) -> dict[int, GateReport]:
        """The candidate's stored replays recomputed from their job directory, no Unity and nothing written:
        each seed's episode verified as :meth:`replay` verified it, with its stored worker-seconds (the time is not
        recomputable) and ``thresholds`` overriding registry thresholds (06 §6.3's sensitivity; None reproduces the
        stored reports)."""
        job = self.root / str(cid) / job_name
        summary = _summary(job)
        out: dict[int, GateReport] = {}
        for seed, report in sorted(stored.items()):
            seed_dir = job / f"seed_{seed}"
            inputs_path = seed_dir / "episode_inputs.json"
            inputs = (
                EpisodeInputsV2.model_validate_json(inputs_path.read_bytes())
                if inputs_path.is_file()
                else make_episode_inputs_v2(as_built(spec, summary.get("template_sha256")), seed)
            )
            out[seed] = self._report(
                spec,
                cid,
                seed_dir / EPISODE_DIR,
                summary,
                report.worker_seconds,
                seed=seed,
                episode_inputs=inputs,
                thresholds=thresholds,
            )
        return out

    def _call(self, suite: Callable[[], int]) -> int:
        """The suite call; one that outlived its deadline is ``suite_timeout`` in a strict job and an unbuilt report
        (no summary) in a dev run."""
        try:
            return suite()
        except SuiteOverran as exc:
            if self.strict:
                from scenelab.runs_v2.campaign import InfraFailure

                raise InfraFailure("suite_timeout", str(exc)) from exc
            return 1

    def _check(self, rc: int, summary: dict[str, Any], job: Path) -> None:
        """``check_suite_run``, then, when a launch was stopped at the job timeout, the worker's display."""
        check_suite_run(rc, summary, job)
        if summary.get("job_timeouts") and self.display_probe is not None:
            ok, detail = self.display_probe()
            if not ok:
                from scenelab.runs_v2.campaign import InfraFailure

                raise InfraFailure(
                    "display_unavailable",
                    f"after the job timeout of {', '.join(summary['job_timeouts'])}: {detail}",
                )

    def _report(
        self,
        spec: SceneSpec,
        cid: UUID,
        episode: Path,
        summary: dict[str, Any],
        worker_s: float,
        *,
        seed: int,
        episode_inputs: EpisodeInputsV2 | None = None,
        thresholds: Mapping[str, float] | None = None,
    ) -> GateReport:
        stopped = _stopped(summary, seed)
        if stopped is not None:
            return GateReport(
                candidate_id=cid,
                spec_sha256=spec.sha256(),
                episode_seed=seed,
                built=False,
                compile_errors=[
                    f"{JOB_TIMEOUT}: the {stopped} launch passed the job's "
                    f"{summary.get('job_timeout_s')} s job timeout and was stopped"
                ],
                worker_seconds=worker_s,
            )
        built = (
            summary.get("build_success") is True and (episode / "episode_receipt.json").is_file()
        )
        if not built:
            return GateReport(
                candidate_id=cid,
                spec_sha256=spec.sha256(),
                episode_seed=seed,
                built=False,
                compile_errors=[
                    f"the scene did not build or run (suite summary in {episode.parent.name})"
                ],
                worker_seconds=worker_s,
            )
        telemetry = load_robot_telemetry(episode / "telemetry", spec.robots)
        trace = load_trace(episode / "trace")
        capture = episode / "capture"
        shadows = (
            evaluate_shadows(
                capture, spec=spec, goal=self.goal, catalogue=self.catalogue, trace=trace
            )
            if (capture / "frames.json").is_file()
            else None
        )
        return verify_episode(
            profile=self.goal.test_profile,
            spec=spec,
            goal=self.goal,
            catalogue=self.catalogue,
            trace=trace,
            telemetry=telemetry,
            build=BuildFacts(
                compiled=True,
                editmode_passed=_editmode_passed(summary),
                required_views_ok=capture_frames.required_views_ok(capture, self.goal),
                frames_complete=_canonical_complete(episode / "capture" / "frames.json"),
            ),
            candidate_id=cid,
            episode_seed=trace.header.episode_seed,
            worker_seconds=worker_s,
            shadows=shadows,
            episode_inputs=episode_inputs,
            thresholds=thresholds,
        )


def _summary(job: Path) -> dict[str, Any]:
    path = job / "summary.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _stopped(summary: dict[str, Any], seed: int) -> str | None:
    """The launch of this job (the nominal one, seed 0, or a replay seed's) stopped at the job timeout, if any: the
    job's own PlayMode launch or one it shares (the build, EditMode)."""
    own = ("build", "editmode", "playmode" if seed == 0 else f"playmode_seed_{seed}")
    return next((stage for stage in summary.get("job_timeouts") or () if stage in own), None)


def is_job_timeout(report: GateReport) -> bool:
    """An unbuilt report of a job stopped at its job timeout (the candidate's outcome)."""
    return not report.built and any(e.startswith(JOB_TIMEOUT) for e in report.compile_errors)


def replay_selected(
    record: RunRecordV2,
    execute: UnityV2Executor,
    *,
    seeds: Sequence[int] | None = None,
    dm1a_promoted: bool = False,
) -> RunRecordV2:
    """The run record completed with its selected candidate's replays on ``seeds`` (default the
    track's: Track G 11, 22, 33, 44, 55, 66; Track R 11, 22, 33; a Track G cell that does not carry
    DVC-heldout passes the DVC seeds), each a fresh launch with its seed's EpisodeInputsV2, and the
    inputs and receipt blocks beside the reports; a run that selected nothing gets no replay (DVC 0,
    nothing built)."""
    due = tuple(seeds) if seeds is not None else replay_seeds(record.track)
    sel = next((c for c in record.candidates if c.candidate_id == record.selected_id), None)
    if sel is None:
        return with_replays(record, {}, dm1a_promoted=dm1a_promoted, seeds=due)
    spec = SceneSpec.model_validate(record.specs[sel.spec_sha256])
    episodes = execute.replay(spec, sel.candidate_id, due, dm1a_promoted=dm1a_promoted)
    return with_replays(
        record,
        {s: e.report for s, e in episodes.items()},
        inputs={s: e.inputs for s, e in episodes.items()},
        receipts={s: e.receipt for s, e in episodes.items() if e.receipt is not None},
        dm1a_promoted=dm1a_promoted,
        seeds=due,
        template_sha256=next(
            (e.template_sha256 for e in episodes.values() if e.template_sha256), None
        ),
    )


def replay_derived(
    parent: RunRecordV2,
    execute: UnityV2Executor,
    arm: str,
    *,
    matched: RunRecordV2 | None = None,
    synthetic_executions: int | None = None,
) -> DerivedRecordV2:
    """A derived replay-only arm of ``parent`` (``runs_v2.derived``): its candidate replayed on the arm's seeds,
    fresh launches with their EpisodeInputsV2, in its own job directory (``replays_<arm>``: the candidate may be
    the parent's selected one, whose replays are ``replays``).  C1's execution-matched arm takes the block's
    MA-static record as ``matched`` (``synthetic_executions`` instead only for a dev check) and runs no job when
    its selection is MA's own.  No model call."""
    spec_of = arm_of(arm)
    k = matched_count(arm, parent, matched, synthetic_executions)
    cid, _ = spec_of.select(parent, k)
    sel = next((c for c in parent.candidates if c.candidate_id == cid), None)
    if sel is None or reuses_parent_replays(arm, parent, cid):
        return derived_record(
            parent, arm, {}, matched=matched, synthetic_executions=synthetic_executions
        )
    spec = SceneSpec.model_validate(parent.specs[sel.spec_sha256])
    episodes = execute.replay(
        spec,
        sel.candidate_id,
        spec_of.seeds,
        dm1a_promoted=parent.dm1a_promoted,
        job_name=f"replays_{arm}",
    )
    return derived_record(
        parent,
        arm,
        {s: e.report for s, e in episodes.items()},
        matched=matched,
        synthetic_executions=synthetic_executions,
        inputs={s: e.inputs for s, e in episodes.items()},
        receipts={s: e.receipt for s, e in episodes.items() if e.receipt is not None},
        template_sha256=next(
            (e.template_sha256 for e in episodes.values() if e.template_sha256), None
        ),
        worker_seconds=sum(e.report.worker_seconds for e in episodes.values()),
    )


def _canonical_complete(index: Path) -> bool:
    """Every canonical triplet the capture profile asked for was written (nine for a stage 3 family): the PNG, the
    linear EXR and the label mask of each frame (05 §12.1)."""
    if not index.is_file():
        return False
    frames = json.loads(index.read_text(encoding="utf-8"))
    canonical = [s for s in frames.get("samples", []) if s.get("kind") == "canonical"]
    files = [s.get(k) for s in canonical for k in ("file", "exr", "mask")]
    return (
        len(canonical) == 9
        and not frames.get("problems")
        and all(f and (index.parent / f).is_file() for f in files)
    )


def _percentile(sorted_values: Sequence[float], q: float) -> float:
    if len(sorted_values) == 1:
        return sorted_values[0]
    pos = q * (len(sorted_values) - 1)
    lo, hi = math.floor(pos), math.ceil(pos)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def summarise_column(rows: Sequence[dict[str, Any]], name: str) -> dict[str, Any] | None:
    """min, max, mean, p05, p50, p95 and the first time of the min and the max over ``rows``."""
    pairs = [(r["t"], r[name]) for r in rows if isinstance(r.get(name), float)]
    if not pairs:
        return None
    values = sorted(v for _, v in pairs)
    lo, hi = values[0], values[-1]
    return {
        "min": round(lo, 6),
        "max": round(hi, 6),
        "mean": round(sum(values) / len(values), 6),
        "p05": round(_percentile(values, 0.05), 6),
        "p50": round(_percentile(values, 0.50), 6),
        "p95": round(_percentile(values, 0.95), 6),
        "t_min_s": next(t for t, v in pairs if v == lo),
        "t_max_s": next(t for t, v in pairs if v == hi),
        "samples": len(values),
    }


@dataclass
class RunEvidence:
    """``single_agent.Evidence`` over the executor's run directories."""

    root: Path
    specs: dict[UUID, SceneSpec] = field(default_factory=dict)

    def _episode(self, cid: UUID) -> Path:
        return self.root / str(cid) / "job" / EPISODE_DIR

    def _spec(self, cid: UUID) -> SceneSpec:
        if cid not in self.specs:
            self.specs[cid] = SceneSpec.model_validate_json(
                (self.root / str(cid) / "spec.json").read_bytes()
            )
        return self.specs[cid]

    def telemetry_summary(
        self, cid: UUID, columns: list[str] | None, window: list[float] | None, raw_rows: int
    ) -> dict[str, Any]:
        episode = self._episode(cid)
        if not (episode / "telemetry").is_dir():
            return {"error": "no telemetry: the candidate did not run"}
        spec = self._spec(cid)
        telemetry = load_robot_telemetry(episode / "telemetry", spec.robots)
        names = [c for c in (columns or DEFAULT_COLUMNS) if c not in TEXT_COLUMNS]
        lo, hi = (window[0], window[1]) if window and len(window) == 2 else (0.0, math.inf)
        out: dict[str, Any] = {"window_s": [lo, None if hi == math.inf else hi], "robots": {}}
        for rid, tel in sorted(telemetry.items()):
            rows = [r for r in tel.episode() if lo <= r["t"] <= hi]  # type: ignore[operator]
            robot: dict[str, Any] = {
                "rows": len(rows),
                "columns": {n: summarise_column(rows, n) for n in names},
                "path_status": sorted({str(r.get("path_status")) for r in rows}),
            }
            if raw_rows > 0:
                step = max(1, math.ceil(len(rows) / min(raw_rows, MAX_RAW_ROWS)))
                robot["raw_rows"] = [{k: r.get(k) for k in ("t", *names)} for r in rows[::step]][
                    :MAX_RAW_ROWS
                ]
            out["robots"][rid] = robot
        return out

    def frames(
        self, cid: UUID, cameras: list[str] | None, times: list[float] | None
    ) -> list[tuple[str, bytes, dict[str, Any]]]:
        """The candidate's frames, labelled ``<camera>_t<seconds>`` with each frame's own time, in time then camera order;
        ``cameras`` filters them.

        Without ``times``: the canonical frames (beauty PNGs).  With ``times``, each time is served on its own:

        * a time on the canonical schedule gets that time's canonical frames, as the ranker's fixed set needs;
        * any other time ``t`` gets the beauty frames that bracket it (``bracket``: 03 §5.2 and §6.2, "frames around"
          a violation), each within one stream period.  A bracketing sample on a canonical time is replaced by the
          canonical frame of its camera at that time (1280 x 720, the same instant), so no two frames share a label.
          Each such frame carries the times it was served for (``requested_t_s``), and a beauty frame its ``stream``.

        Probe passes are never served: they are shadow images, not views (05 §11.1).
        """
        capture = self.root / str(cid) / "job" / EPISODE_DIR / "capture"
        index = capture / "frames.json"
        if not index.is_file():
            return []
        samples = json.loads(index.read_text(encoding="utf-8"))["samples"]
        canonical = [s for s in samples if s["kind"] in CANONICAL_KINDS]
        beauty = [s for s in samples if s["kind"] in BEAUTY_KINDS]
        chosen: dict[tuple[float, str], tuple[dict[str, Any], set[float]]] = {}

        def choose(sample: dict[str, Any], requested: float | None) -> None:
            key = (round(float(sample["t"]), 6), str(sample["camera"]))
            entry = chosen.setdefault(key, (sample, set()))
            if requested is not None:
                entry[1].add(requested)

        for w in times if times is not None else [None]:
            if w is None or _on(w, CANONICAL_TIMES_S):
                for sample in canonical:
                    if w is None or abs(float(sample["t"]) - w) < TIME_EPS:
                        choose(sample, None)
                continue
            for kind, (_, period_s) in sorted(BEAUTY_KINDS.items()):
                for sample in bracket([s for s in beauty if s["kind"] == kind], w, period_s):
                    t_s = float(sample["t"])
                    if _on(t_s, CANONICAL_TIMES_S):
                        same = [
                            c
                            for c in canonical
                            if c["camera"] == sample["camera"]
                            and abs(float(c["t"]) - t_s) < TIME_EPS
                        ]
                        if not same:
                            continue
                        sample = same[0]
                    choose(sample, w)
        out: list[tuple[float, str, str, bytes, dict[str, Any]]] = []
        for sample, requested in chosen.values():
            t, camera = float(sample["t"]), str(sample["camera"])
            if cameras is not None and camera not in cameras:
                continue
            path = capture / sample["file"]
            if not path.is_file():
                continue
            meta: dict[str, Any] = {
                "camera": camera,
                "t_s": t,
                "width": sample["width"],
                "height": sample["height"],
            }
            if sample["kind"] in BEAUTY_KINDS:
                meta["stream"] = BEAUTY_KINDS[sample["kind"]][0]
            if requested:
                meta["requested_t_s"] = sorted(requested)
            out.append((t, camera, f"{camera}_t{t:g}", path.read_bytes(), meta))
        out.sort(key=lambda item: (item[0], item[1]))
        return [(label, png, meta) for _, _, label, png, meta in out]

    def mask_stats(self, cid: UUID, frame: str) -> dict[str, Any]:
        return capture_frames.mask_stats(self._episode(cid) / "capture", frame)

    def logs(self, cid: UUID, kind: str) -> str:
        name = LOGS.get(kind)
        if name is None:
            return f"unknown log kind {kind!r}; one of {sorted(LOGS)}"
        path = self.root / str(cid) / "job" / name
        if not path.is_file():
            return f"no {kind} log"
        text = path.read_text(encoding="utf-8", errors="replace")
        return text[-LOG_CHARS:]
