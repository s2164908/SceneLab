"""Replay one archived pilot candidate (the pipe20 scene) in the v1 Unity project with frame capture on,
and check its hard gate H against the stored record.

    set -a; . ~/Dev/projects/SceneLab/.env; set +a   # DATABASE_URL (inside the same command)
    uv run --project ~/Dev/projects/SceneLab-video/pipe --frozen python video/replay_pipe.py \\
        --run <run_id> --which final|winner|root --seed <seed> \\
        --out <VIDEO_ROOT>/raw/<clip>/<name> [--dry-run | --frame-tests]

Run from this clone's root, in the pipe worktree's environment (branch ``isarc27/pipe-video``, from
tag ``pilot-v1``; R3): the spec, the episode, the executor, the evidence manifest and the hard-gate
evaluation are the pilot's own code, imported lazily so the pure parts (``h_matches``, the
refusals) also import in the video venv. Nothing here calls a model; the ``.env`` is only the
operator's way to put ``DATABASE_URL`` in the environment. Before the first Unity process starts,
this process's environment (which Unity inherits) is scrubbed with ``replay_common``'s R17
denylist: every name containing KEY, TOKEN, SECRET, PASSWORD, PASSWD or CREDENTIAL (any case),
every ANTHROPIC_/OPENAI_/DEEPSEEK_/POSTGRES_/PG name, DATABASE_URL, every variable whose value holds
a URL with userinfo, and TMPDIR/TMP/TEMP/SCENELAB_HOME/SCENELAB_VAR_DIR; DISPLAY is ``:2``.
``replay.json`` lists the dropped names, never values.

Which candidate (``load_pilot_spec``, read-only queries in a read-only session):

* ``final``: the candidate of the run's ``final_replay`` jobs (``ReplayCoordinator.
  schedule_final_replay`` creates them once, for the candidate the run ended on, and sets
  ``runs.winner_id`` to it); exactly one, and ``runs.winner_id`` must agree.
* ``winner``: ``runs.winner_id`` of an ACCEPTED run whose ``result_json.selected_candidate_id`` is
  that candidate (a FAILED run's ``winner_id`` is only its best-effort final).
* ``root``: the root of the final candidate's lineage (``candidates.root_id``; its own
  ``parent_id`` is null), reached by walking ``parent_id`` from the final candidate.

The stored H (``stored_gate``), from the record, never from the replay: for a candidate with a
``final_replay`` job at the seed, ``runs.replay_json.all_h_passed`` (``finalize_result`` stores the
H of every seed only as that conjunction; when it is false the seed fails if its job did not
succeed or ``runs.terminal_reason`` names its hard gates, otherwise the record is ambiguous and the
replay is refused); otherwise the candidate's ``reference`` job at the seed and
``candidates.hard_gate_status``. The pilot database stores no per-check H, so the per-check
results are re-evaluated from the stored evidence (the stored job's manifest and its artifacts
under ``runs.artifact_store_root``) with the pilot's own ``evaluate_hard_gates``, and must agree
with the record's pass/fail. ``h_matches`` compares pass/fail and every check's pass/fail.

What a replay is: ``make_episode_inputs`` for the spec and seed (equal to the stored manifest's),
run by the pilot's ``UnityExecutor`` (build, EditMode, PlayMode; containment; manifest) with only
the PlayMode stage's extra arguments added: ``-sceneLabFramesDir/-Fps/-Size`` (the chase view,
1280x720 at 25 fps, ``FrameSequenceCapture``) and ``-testFilter`` naming exactly the PlayMode tests
the counted run executed (from its stored ``playmode.xml``), so the branch's own capture tests do
not run. The replay's H is the pilot's: ``verify_manifest`` (``commit_result`` refuses an
unverified manifest) and ``evaluate_hard_gates``; a replay without a manifest is H failed, as
``finalize_result`` scores it. The visual gate V is not re-checked; ``replay.json`` quotes the
stored ``visual_gate_reports``.

Layout under ``--out``: ``evidence/`` (the executor's output), ``store/`` (its content-addressed
artifacts), ``frames/chase/`` (``frame_*.png``, ``frames.json``), ``frames.sha256``, ``replay.json``.
Unity writes the frames to ``<worktree>/var/frames/<run>-<candidate>-s<seed>-<time>/`` (NVMe) and
they are moved with a sha256 check (U6); the workspace is the executor's own under
``<worktree>/var/ws``. ``--frame-tests`` instead runs the PlayMode tests
``SceneLab.PlayModeTests.FrameSequenceCaptureTests`` on this spec and seed in a fresh workspace of
the worktree's ``UnityProject`` and writes ``unity/`` and ``frame-tests.json``.

Exit codes:
  0  match: the replay's H equals the stored H (pass/fail and every check) and the frames are
     complete (750 at 1280x720, 25 fps); with --frame-tests: both tests passed
  3  mismatch: H differs; stop, the clip cannot be used
  2  refused before any launch: output path, calendar window or no video row, a running Stage 3.1
     unit, or the record, the stored evidence and the worktree disagree
  4  incomplete: no H (the executor timed out or failed), or H matches but the frames, the test
     list or a step after the launch are not right; with --frame-tests: no test result
  1  with --frame-tests only: a test failed
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import sys
import time
import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Final
from xml.etree import ElementTree

_CLONE_ROOT = Path(__file__).resolve().parents[1]
if str(_CLONE_ROOT) not in sys.path:  # run as a script from the pipe worktree's environment
    sys.path.insert(0, str(_CLONE_ROOT))

from video import preflight
from video.frames import (
    FRAME_FPS,
    FRAME_SIZE,
    frames_report,
    frames_staging_dir,
    move_frames,
    parse_size,
    sha256_text,
)
from video.replay_common import (
    EXIT_INCOMPLETE,
    EXIT_MATCH,
    EXIT_MISMATCH,
    EXIT_REFUSED,
    LANE,
    POST_RUN_MARGIN_S,
    Refused,
    attempt,
    calendar_check,
    entries,
    git_head,
    lookahead_seconds,
    require_outside_data,
    require_under_raw,
    running_s31_units,
    scrubbed_environment,
    write_json,
)

CALENDAR_PATH = preflight.CALENDAR_PATH  # read at call time (tests)
SCHEMA: Final = "isarc27-video-replay-pipe/v1"
SPEC_SCHEMA: Final = "isarc27-video-pilot-spec/v1"
WHICH: Final = ("final", "winner", "root")
EXIT_TEST_FAILED: Final = 1
# R8: pilot-v1 has no worker lock; the lanes' own module, from the rc3 worktree, by file path.
WORKER_LOCK_PY: Final = (
    Path.home() / "Dev" / "projects" / "SceneLab-video" / "rc3" / "src" / "scenelab" / "ops"
) / "worker_lock.py"
WORKER_ID: Final = "isarc27-video"
FRAMES_EPISODE: Final = "chase"  # the one view captured (the chase camera's)
SIMULATION_FPS: Final = 50  # RobotSimulation.FixedTimestep = 0.02 s
EPISODE_STEPS: Final = 1500  # 30 s at 0.02 s (RobotSimulation.TestWindowSeconds)
MIN_SIDE, MAX_SIDE = 16, 1920
FRAME_TESTS_FILTER: Final = "SceneLab.PlayModeTests.FrameSequenceCaptureTests"
FRAME_TESTS: Final = (
    "SceneLab.PlayModeTests.FrameSequenceCaptureTests.FrameSequenceCapture_WritesExpectedFrames",
    "SceneLab.PlayModeTests.FrameSequenceCaptureTests.FrameSequenceCapture_DoesNotChangeTelemetry",
)
FRAME_TESTS_TIMEOUT_S: Final = 900.0
VERSION_PROBE_S: Final = 30.0  # UnityExecutor's runtime verification runs `Unity -version`

_RUN_SQL: Final = (
    "SELECT id, status, condition, winner_id, exploration_round, replay_json, result_json, "
    "terminal_reason, artifact_store_root, request_json->>'seed' AS request_seed, "
    "request_json->>'benchmark_fixture' AS benchmark_fixture, created_at FROM runs WHERE id = %s"
)
_CANDIDATES_SQL: Final = (
    "SELECT id, parent_id, root_id, kind, round, status, hard_gate_status, rank_score, spec_hash, "
    "created_at FROM candidates WHERE run_id = %s ORDER BY created_at, id"
)
_FINALS_SQL: Final = (
    "SELECT DISTINCT candidate_id FROM jobs WHERE run_id = %s AND kind = 'final_replay' "
    "ORDER BY candidate_id"
)
_CANDIDATE_SQL: Final = (
    "SELECT spec_json, mutation_json FROM candidates WHERE run_id = %s AND id = %s"
)
_JOBS_SQL: Final = (
    "SELECT id, kind, seed, status, attempt, fencing_token, timeout_s, manifest_id, "
    "manifest_sha256, manifest_json, error_code, created_at FROM jobs "
    "WHERE run_id = %s AND candidate_id = %s ORDER BY created_at, id"
)
_VISUAL_SQL: Final = (
    "SELECT manifest_sha256, job_id, seed, status, complete, rubric_sha256, calibration_sha256, "
    "created_at FROM visual_gate_reports WHERE run_id = %s AND candidate_id = %s "
    "ORDER BY seed, created_at"
)


# --- pure helpers ---------------------------------------------------------------------------


def h_matches(stored_gate: Any, replay_gate: Any) -> bool:
    """True when the replay keeps the stored hard gate H (Review Focus 1).

    Both pass/fail flags must be booleans and equal. When the stored gate carries per-check results
    (``checks``: check id to pass/fail), the replay must carry the same check ids with the same
    results; a stored gate without them (a record holding only pass/fail) is compared on pass/fail.
    """
    if not isinstance(stored_gate, Mapping) or not isinstance(replay_gate, Mapping):
        return False
    stored, replayed = stored_gate.get("passed"), replay_gate.get("passed")
    if not isinstance(stored, bool) or not isinstance(replayed, bool) or stored != replayed:
        return False
    stored_checks = stored_gate.get("checks")
    if stored_checks is None:
        return True
    replay_checks = replay_gate.get("checks")
    if not isinstance(stored_checks, Mapping) or not isinstance(replay_checks, Mapping):
        return False
    if not all(isinstance(v, bool) for v in (*stored_checks.values(), *replay_checks.values())):
        return False
    return dict(stored_checks) == dict(replay_checks)


def stored_gate(spec: Mapping[str, Any], seed: int) -> dict[str, Any]:
    """The stored H of ``spec``'s candidate at ``seed``, from the record (see the module docstring).

    ``checks`` is None here: the record has no per-check H; ``prepare`` fills it from the stored
    evidence. Raises Refused when the record holds no H, or no unambiguous one, for that seed.
    """
    run, candidate = spec["run"], spec["candidate"]
    jobs = [job for job in spec.get("jobs") or [] if job.get("seed") == seed]
    finals = [job for job in jobs if job.get("kind") == "final_replay"]
    references = [job for job in jobs if job.get("kind") == "reference"]
    if len(finals) > 1 or len(references) > 1:
        raise Refused(f"the record has several jobs of one kind for seed {seed}: {jobs}")
    if finals:
        job, source = finals[0], "final_replay"
        replay = run.get("replay_json") or {}
        reason = run.get("terminal_reason") or ""
        if job.get("status") != "SUCCEEDED" or job.get("manifest_json") is None:
            passed = False
            basis = (
                f"jobs.status {job.get('status')} (finalize_result scores a final replay that did "
                "not succeed as H failed)"
            )
        elif replay.get("all_h_passed") is True:
            passed = True
            basis = "runs.replay_json.all_h_passed = true (every final-replay seed passed H)"
        elif f"seed {seed}: hard gates failed" in reason:
            passed = False
            basis = f"runs.terminal_reason names 'seed {seed}: hard gates failed'"
        else:
            raise Refused(
                f"the record does not say whether seed {seed} passed H: all_h_passed is "
                f"{replay.get('all_h_passed')!r} and terminal_reason does not name the seed"
            )
    elif references:
        job, source = references[0], "reference"
        status = candidate.get("hard_gate_status")
        if status not in ("pass", "fail"):
            raise Refused(f"candidates.hard_gate_status is {status!r}: no stored H")
        passed = status == "pass"
        if passed and (job.get("status") != "SUCCEEDED" or job.get("manifest_json") is None):
            raise Refused(
                "hard_gate_status is pass but the reference job has no committed evidence"
            )
        basis = "candidates.hard_gate_status (the H of the candidate's reference job)"
    else:
        seeds = sorted({job.get("seed") for job in spec.get("jobs") or []})
        raise Refused(
            f"no stored H for candidate {candidate.get('id')} at seed {seed} (its jobs ran at {seeds})"
        )
    return {
        "passed": passed,
        "source": source,
        "basis": basis,
        "job_id": job.get("id"),
        "job_status": job.get("status"),
        "seed": seed,
        "manifest_sha256": job.get("manifest_sha256"),
        "reference_hard_gate_status": candidate.get("hard_gate_status"),
        "checks": None,
        "checks_source": None,
    }


def select_candidate(rows: Mapping[str, Any], which: str) -> tuple[str, list[str]]:
    """``(candidate id, lineage from its root to it)`` for ``which`` (module docstring)."""
    if which not in WHICH:
        raise Refused(f"--which must be one of {WHICH}, not {which!r}")
    run = rows["run"]
    candidates = {str(row["id"]): row for row in rows["candidates"]}
    finals = [str(value) for value in rows["final_replay_candidates"]]
    if len(finals) != 1:
        raise Refused(f"run {run['id']} has {len(finals)} final-replay candidates {finals}")
    final = finals[0]
    if run.get("winner_id") not in (None, final):
        raise Refused(
            f"run {run['id']}: winner_id {run.get('winner_id')} is not the final-replay candidate "
            f"{final}"
        )
    anchor = final
    if which == "winner":
        selected = (run.get("result_json") or {}).get("selected_candidate_id")
        if run.get("status") != "ACCEPTED" or run.get("winner_id") is None or selected != final:
            raise Refused(
                f"run {run['id']} is {run.get('status')}, not ACCEPTED with a selected candidate: "
                "it has no winner (use --which final)"
            )
    lineage = [anchor]
    seen = {anchor}
    while True:
        row = candidates.get(lineage[0])
        if row is None:
            raise Refused(f"candidate {lineage[0]} is not a candidate of run {run['id']}")
        parent = row.get("parent_id")
        if parent is None:
            break
        parent = str(parent)
        if parent in seen:
            raise Refused(f"the lineage of {anchor} loops at {parent}")
        seen.add(parent)
        lineage.insert(0, parent)
    root = candidates[lineage[0]]
    if str(root.get("root_id")) != lineage[0] or any(
        str(candidates[c].get("root_id")) != lineage[0] for c in lineage
    ):
        raise Refused(f"the lineage {lineage} does not share its root's root_id")
    if which == "root":
        return lineage[0], [lineage[0]]
    return anchor, lineage


def frame_args(directory: str | os.PathLike[str], fps: int, size: tuple[int, int]) -> list[str]:
    """The PlayMode stage's capture flags (``FrameSequenceCapture.FromArgs``), checked as Unity does."""
    path = Path(directory)
    if not path.is_absolute():
        raise ValueError(f"the frames directory {path} must be absolute")
    require_outside_data(path)
    if fps <= 0 or SIMULATION_FPS % fps != 0:
        raise ValueError(f"the capture fps {fps} must divide {SIMULATION_FPS}")
    width, height = size
    if (
        not (MIN_SIDE <= width <= MAX_SIDE and MIN_SIDE <= height <= MAX_SIDE)
        or width % 2
        or height % 2
    ):
        raise ValueError(f"the capture size {width}x{height} must be even, {MIN_SIDE}..{MAX_SIDE}")
    return [
        "-sceneLabFramesDir",
        str(path),
        "-sceneLabFramesFps",
        str(fps),
        "-sceneLabFramesSize",
        f"{width}x{height}",
    ]


def expected_frames(fps: int) -> int:
    """Frames of one 30 s episode: one every ``50 / fps`` steps, from step 0, before step 1500."""
    return EPISODE_STEPS // (SIMULATION_FPS // fps)


def telemetry_without_frame_ms(data: bytes) -> dict[str, Any]:
    """``telemetry.csv`` with its last column (``frame_ms``, wall-clock time per step) removed (U5).

    The canonical text is each non-empty line up to its last comma, joined by ``\\n``, with a final
    ``\\n``; the PlayMode test hashes the same text.
    """
    lines = [line for line in data.decode("utf-8").split("\n") if line]
    if not lines or lines[0].split(",")[-1] != "frame_ms":
        raise ValueError("telemetry.csv does not end in a frame_ms column")
    stripped = "".join(line[: line.rindex(",")] + "\n" for line in lines)
    frame_ms = [float(line.rsplit(",", 1)[1]) for line in lines[1:]]
    return {
        "rows": len(lines) - 1,
        "columns": lines[0].split(",")[:-1],
        "sha256_without_frame_ms": sha256_text(stripped),
        "frame_ms_mean": sum(frame_ms) / len(frame_ms) if frame_ms else None,
    }


def xml_test_cases(xml: bytes) -> list[dict[str, Any]]:
    """The test cases of a Unity Test Framework result file (our own runs' local files)."""
    root = ElementTree.fromstring(xml)  # local files this lane or the pilot wrote
    cases = []
    for case in root.iter("test-case"):
        message = case.find("./failure/message")
        stack = case.find("./failure/stack-trace")
        output = case.find("./output")
        cases.append(
            {
                "name": case.get("fullname"),
                "result": case.get("result"),
                "duration_s": float(case.get("duration") or 0.0),
                "message": None if message is None else (message.text or "").strip()[:2000],
                "stack_trace": None if stack is None else (stack.text or "").strip()[:2000],
                "output": None if output is None else (output.text or "").strip()[:4000],
            }
        )
    return cases


def _jsonable(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


# --- the pilot database (read only, R3) -----------------------------------------------------


def pilot_connection(url: str | None = None) -> Any:
    """A psycopg connection to the pilot database whose every transaction is READ ONLY.

    The session default (``default_transaction_read_only=on``, set at connect time) and the
    connection's own ``read_only`` attribute (``BEGIN READ ONLY``) both apply, so a write through it
    is rejected by the server. ``DATABASE_URL`` comes from the environment; it is never printed.
    """
    import psycopg

    raw = url or os.environ.get("DATABASE_URL")
    if not raw:
        raise Refused(
            "DATABASE_URL is not set: load it inside the command "
            "(set -a; . ~/Dev/projects/SceneLab/.env; set +a)"
        )
    conninfo = re.sub(r"^postgresql\+[A-Za-z0-9_]+://", "postgresql://", raw)
    connection = psycopg.connect(
        conninfo, options="-c default_transaction_read_only=on", connect_timeout=10
    )
    connection.read_only = True
    return connection


def _rows(connection: Any, sql: str, *params: Any) -> list[dict[str, Any]]:
    from psycopg.rows import dict_row

    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(sql, params)
        return [_jsonable(row) for row in cursor.fetchall()]


def load_pilot_spec(
    run_id: str, which: str, *, connect: Callable[[], Any] | None = None
) -> dict[str, Any]:
    """The candidate ``which`` of pilot run ``run_id`` with what the record says about it.

    Only SELECTs, in one read-only transaction on a read-only connection (``pilot_connection``, or
    ``connect``). Returns the run (status, condition, winner, replay summary, artifact store), the
    candidate row, its stored SceneSpec (``spec``) and mutation, its lineage from the root, its jobs
    (with their stored manifests) and its visual-gate rows. Raises Refused for an unknown run or a
    ``which`` the record cannot answer.
    """
    if which not in WHICH:
        raise Refused(f"--which must be one of {WHICH}, not {which!r}")
    try:
        run_key = str(uuid.UUID(run_id))
    except ValueError:
        raise Refused(f"--run must be a run id (UUID), not {run_id!r}") from None
    connection = (connect or pilot_connection)()
    try:
        with connection.transaction():
            runs = _rows(connection, _RUN_SQL, run_key)
            if len(runs) != 1:
                raise Refused(f"run {run_key} is not in the pilot database")
            run = runs[0]
            candidates = _rows(connection, _CANDIDATES_SQL, run_key)
            finals = [row["candidate_id"] for row in _rows(connection, _FINALS_SQL, run_key)]
            candidate_id, lineage = select_candidate(
                {"run": run, "candidates": candidates, "final_replay_candidates": finals}, which
            )
            details = _rows(connection, _CANDIDATE_SQL, run_key, candidate_id)
            jobs = _rows(connection, _JOBS_SQL, run_key, candidate_id)
            visual = _rows(connection, _VISUAL_SQL, run_key, candidate_id)
            read_only = _rows(connection, "SHOW transaction_read_only")[0]["transaction_read_only"]
    finally:
        connection.close()
    if read_only != "on":
        raise Refused(f"the pilot query ran with transaction_read_only = {read_only!r}")
    if run.get("request_seed") is not None:
        run["request_seed"] = int(run["request_seed"])
    candidate = next(row for row in candidates if row["id"] == candidate_id)
    return {
        "schema": SPEC_SCHEMA,
        "which": which,
        "run": run,
        "candidate": {**candidate, "mutation_json": details[0]["mutation_json"]},
        "spec": details[0]["spec_json"],
        "lineage": lineage,
        "lineage_rows": [row for c in lineage for row in candidates if row["id"] == c],
        "final_replay_candidates": finals,
        "jobs": jobs,
        "visual_gates": visual,
        "query": {"read_only_connection": True, "transaction_read_only": read_only},
    }


# --- the pilot's code (pipe worktree env) ---------------------------------------------------


def pipe_settings() -> dict[str, Any]:
    """Where the pipe worktree keeps its lock, template and NVMe scratch (``var/``, git-ignored)."""
    from scenelab.paths import repo_root
    from scenelab.workers import unity_cli

    root = repo_root()
    return {
        "root": root,
        "runtime_lock": root / "config" / "runtime.lock.json",
        "template": root / "UnityProject",
        "var_root": root / "var",
        "workspace_root": root / "var" / "ws",
        "frames_staging_root": root / "var" / "frames",
        "stage_timeout_s": float(unity_cli.STAGE_TIMEOUT_S),
        "stages": 3,
        "frame_tests_timeout_s": FRAME_TESTS_TIMEOUT_S,
        "worker_lock_py": WORKER_LOCK_PY,
    }


def default_lookahead_s(settings: Mapping[str, Any], *, frame_tests: bool = False) -> float:
    """The run's worst case: every stage at its timeout (or the test launch's), plus the copy."""
    if frame_tests:
        return float(settings["frame_tests_timeout_s"]) + POST_RUN_MARGIN_S
    budget = float(settings["stage_timeout_s"]) * int(settings["stages"]) + VERSION_PROBE_S
    return budget + POST_RUN_MARGIN_S


def gate_checks(report: Any) -> dict[str, bool]:
    return {str(getattr(c.check_id, "value", c.check_id)): bool(c.passed) for c in report.checks}


def _store_reader(root: str | os.PathLike[str]) -> Any:
    from scenelab.storage.artifacts import LocalArtifactStore, StoreReader

    path = Path(root)
    if not path.is_dir():  # LocalArtifactStore would create it; a stored store must exist
        raise Refused(f"the artifact store {path} does not exist")
    return StoreReader(LocalArtifactStore(path))


def _read_artifact(manifest: Any, artifact_id: Any, reader: Any) -> bytes:
    ref = manifest.artifact(artifact_id)
    if ref is None:
        raise ValueError(
            f"artifact {artifact_id} is not indexed by manifest {manifest.manifest_id}"
        )
    return bytes(reader.read(ref))


def replay_gate_of(outcome: Any, job: Any, reader: Any) -> dict[str, Any]:
    """The replay's H as the counted pipeline judges a job (``commit_result``, ``finalize_result``)."""
    from scenelab.evidence.verify import evaluate_hard_gates, verify_manifest

    manifest = outcome.manifest
    if manifest is None:
        return {
            "passed": False,
            "checks": None,
            "basis": f"no manifest ({outcome.error_code}): the counted pipeline fails such a job",
            "error_code": None if outcome.error_code is None else str(outcome.error_code),
            "stages": outcome.stages,
        }
    verification = verify_manifest(manifest, job, reader)
    report = evaluate_hard_gates(manifest, reader)
    return {
        "passed": bool(verification.ok and report.valid),
        "checks": gate_checks(report),
        "observed": {
            str(getattr(c.check_id, "value", c.check_id)): c.observed for c in report.checks
        },
        "valid": report.valid,
        "verified": verification.ok,
        "verification_failures": [f.model_dump(mode="json") for f in verification.failures],
        "manifest_sha256": manifest.sha256(),
        "basis": "verify_manifest and evaluate_hard_gates on the replay's manifest (pilot-v1 code)",
        "stages": outcome.stages,
    }


def _template_changes(root: Path) -> list[str]:
    """Files under UnityProject/ and config/ changed since the counted tag ``pilot-v1``."""
    import subprocess

    done = subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "diff",
            "--name-only",
            "pilot-v1",
            "HEAD",
            "--",
            "UnityProject",
            "config",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return [line for line in done.stdout.splitlines() if line.strip()]


def prepare(
    spec: Mapping[str, Any],
    seed: int,
    out: Path,
    *,
    size: tuple[int, int] = FRAME_SIZE,
    lookahead_s: float | None = None,
) -> dict[str, Any]:
    """Everything the launch needs, checked against the record and the stored evidence (no Unity).

    Raises Refused when the spec, the episode, the stored evidence, the template or the worktree
    disagree with the counted run.
    """
    from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
    from scenelab.contracts.evidence import EvidenceManifest, ExecutionJob, JobKind, JobStatus
    from scenelab.contracts.scene import validate_scene
    from scenelab.evidence.verify import evaluate_hard_gates
    from scenelab.workers.runtime import load_runtime_lock, resolve_template, template_sha256

    settings = pipe_settings()
    for key in ("var_root", "frames_staging_root"):
        require_outside_data(settings[key])
    candidate = spec["candidate"]
    gate = stored_gate(spec, seed)
    stored_job = next(job for job in spec["jobs"] if job["id"] == gate["job_id"])
    if stored_job.get("manifest_json") is None:
        raise Refused(
            f"the stored job {stored_job['id']} has no manifest: no counted evidence to compare with"
        )
    failures: list[str] = []
    manifest = EvidenceManifest.model_validate(stored_job["manifest_json"])
    scene = validate_scene(dict(spec["spec"]))
    spec_sha = scene.sha256()
    for name, a, b in (
        ("spec sha256 vs candidates.spec_hash", spec_sha, candidate.get("spec_hash")),
        ("spec sha256 vs the stored manifest", spec_sha, manifest.spec_sha256),
        ("candidate vs the stored manifest", str(candidate["id"]), str(manifest.candidate_id)),
        ("seed vs the stored manifest", seed, manifest.seed),
    ):
        if a != b:
            failures.append(f"{name}: {a!r} != {b!r}")
    episode = make_episode_inputs(scene, EPISODE_V1, seed)
    episode_matches = episode == manifest.episode_inputs
    if not episode_matches:
        failures.append("make_episode_inputs differs from the stored manifest's episode_inputs")
    reader = _store_reader(spec["run"]["artifact_store_root"])
    report = evaluate_hard_gates(manifest, reader)
    gate["checks"] = gate_checks(report)
    gate["checks_source"] = (
        "the stored job's evidence (manifest + artifacts under runs.artifact_store_root) "
        "re-evaluated with pilot-v1 evaluate_hard_gates; the database stores no per-check H"
    )
    gate["stored_evidence_valid"] = report.valid
    if report.valid != gate["passed"]:
        failures.append(
            f"the stored evidence's H ({report.valid}) disagrees with the record ({gate['passed']})"
        )
    stored_xml = _read_artifact(manifest, manifest.playmode_xml_artifact_id, reader)
    counted_tests = sorted(case["name"] for case in xml_test_cases(stored_xml))
    if not counted_tests:
        failures.append("the stored playmode.xml lists no test")
    stored_telemetry = _read_artifact(manifest, manifest.telemetry_artifact_id, reader)
    lock = load_runtime_lock(Path(settings["runtime_lock"]))
    template = Path(settings["template"]).resolve()
    resolved = resolve_template(lock).resolve()
    template_hash = template_sha256(template)
    if resolved != template:
        failures.append(
            f"the launcher would copy {resolved}, not this branch's {template} (its hash "
            f"{template_hash} is not the pinned {lock.template_sha256}): re-pin the runtime lock"
        )
    worktree = git_head(Path(settings["root"]))
    if worktree["dirty"]:
        failures.append(f"the worktree {settings['root']} has uncommitted changes to tracked files")
    run_key = str(spec["run"]["id"])
    candidate_key = str(candidate["id"])
    staging = frames_staging_dir(
        Path(settings["frames_staging_root"]),
        f"{run_key[:8]}-{candidate_key[:8]}-s{seed}",
        datetime.now().astimezone(),
    )
    if staging.exists():
        failures.append(f"the frames staging directory {staging} already exists")
    try:
        args = frame_args(staging / FRAMES_EPISODE, FRAME_FPS, size)
    except ValueError as exc:
        failures.append(str(exc))
        args = []
    test_filter = ";".join("^" + re.escape(name) + "$" for name in counted_tests)
    if failures:
        raise Refused("; ".join(failures))
    job = ExecutionJob(
        job_id=uuid.uuid4(),
        run_id=uuid.UUID(run_key),
        candidate_id=uuid.UUID(candidate_key),
        candidate_snapshot_sha256=str(candidate["spec_hash"]),
        kind=JobKind(stored_job["kind"]),
        seed=seed,
        attempt=1,
        status=JobStatus.RUNNING,
        fencing_token=1,
        timeout_s=int(stored_job["timeout_s"]),
    )
    return {
        "settings": settings,
        "gate": gate,
        "stored_job": stored_job,
        "manifest": manifest,
        "scene": scene,
        "spec_sha256": spec_sha,
        "episode": episode,
        "episode_matches_stored": episode_matches,
        "job": job,
        "counted_tests": counted_tests,
        "stored": {"telemetry": stored_telemetry, "playmode_xml": stored_xml},
        "playmode_args": [*args, "-testFilter", test_filter],
        "staging": staging,
        "lock": lock,
        "template": str(template),
        "template_sha256": template_hash,
        "template_changes_since_pilot_v1": _template_changes(Path(settings["root"])),
        "worktree": worktree,
        "lookahead_s": lookahead_s if lookahead_s is not None else default_lookahead_s(settings),
    }


# --- the worker (monkeypatched in tests) ----------------------------------------------------


def _load_worker_lock(path: Path) -> Any:
    if not Path(path).is_file():
        raise Refused(f"the lanes' worker-lock module {path} is missing (R8: the rc3 worktree)")
    name = "isarc27_video_worker_lock"
    module_spec = importlib.util.spec_from_file_location(name, path)
    if module_spec is None or module_spec.loader is None:
        raise Refused(f"cannot load {path}")
    module = importlib.util.module_from_spec(module_spec)
    sys.modules[name] = module  # its dataclasses look their module up
    module_spec.loader.exec_module(module)
    return module


@contextmanager
def _worker_lock(purpose: str) -> Iterator[Any]:
    """The fair worker turn (queueing allowed), lane ``isarc27-video``."""
    module = _load_worker_lock(Path(pipe_settings()["worker_lock_py"]))
    with module.fair_worker_lock(LANE, purpose) as hold:
        yield hold


def _running_s31_units() -> list[str]:
    return running_s31_units()


def scrub_environment() -> list[str]:
    """Scrub this process's environment, which every Unity child inherits (the pilot's launcher
    passes no ``env``): ``replay_common.scrubbed_environment``'s denylist (R17) is dropped and the
    display set. Returns the dropped names (never their values)."""
    child, dropped = scrubbed_environment(os.environ)
    for name in dropped:
        os.environ.pop(name, None)
    os.environ["DISPLAY"], os.environ["XAUTHORITY"] = child["DISPLAY"], child["XAUTHORITY"]
    return dropped


def _run_executor(
    settings: Mapping[str, Any],
    playmode_args: list[str],
    job: Any,
    spec: Any,
    episode: Any,
    out_dir: Path,
    store: Any,
    stored: Mapping[str, bytes],
) -> Any:
    """The pilot's ``UnityExecutor`` (runtime verification, build/EditMode/PlayMode, manifest).

    ``stored`` is the counted evidence (a fake replays it in tests; Unity does not need it).
    """
    from scenelab.workers.unity_executor import UnityExecutor

    del stored  # the caller (_launch) has scrubbed the environment already
    executor = UnityExecutor(
        Path(settings["runtime_lock"]),
        var_root=Path(settings["var_root"]),
        playmode_args=playmode_args,
    )
    return executor.execute(job, spec, episode, out_dir, store=store, worker_id=WORKER_ID)


def _new_workspaces(root: Path, before: set[str], job_id: str) -> list[str]:
    """Workspaces under ``root`` this run created (its job id in the ownership marker)."""
    found = []
    for name in sorted(set(os.listdir(root)) - before if root.is_dir() else set()):
        marker = root / name / ".scenelab-workspace.json"
        try:
            owner = json.loads(marker.read_text(encoding="utf-8")).get("job_id")
        except (OSError, ValueError):
            owner = None
        if owner == job_id:
            found.append(name)
    return found


# --- the replay -----------------------------------------------------------------------------


def _calendar_or_refuse(lookahead_s: float) -> dict[str, Any]:
    reason, info = calendar_check(CALENDAR_PATH, lookahead_s)
    if reason is not None:
        raise Refused(reason)
    return info


def _compare_tests(counted: list[str], xml_path: Path) -> dict[str, Any]:
    cases = xml_test_cases(xml_path.read_bytes())
    names = sorted(case["name"] for case in cases)
    return {
        "counted": counted,
        "replayed": names,
        "results": {case["name"]: case["result"] for case in cases},
        "cases": cases,  # with each failure's message and stack trace (triage, mismatch_kind)
        "same_as_counted": names == counted,
    }


def _compare_telemetry(stored: bytes, replay_path: Path) -> dict[str, Any]:
    a = telemetry_without_frame_ms(stored)
    b = telemetry_without_frame_ms(replay_path.read_bytes())
    return {
        "stored": a,
        "replayed": b,
        "identical_without_frame_ms": a["sha256_without_frame_ms"] == b["sha256_without_frame_ms"]
        and a["rows"] == b["rows"],
    }


def _launch(plan: Mapping[str, Any], out: Path, hold: Any, problems: list[str]) -> dict[str, Any]:
    """Inside the lock, after the re-check: the environment scrub (R17), then the one executor launch.

    Returns ``outcome`` (or None), ``infra_error``, ``seconds``, ``left`` (workspaces a killed run
    left, removed) and ``dropped_env`` (the names the scrub removed, never their values).
    """
    from scenelab.contracts.errors import SceneLabError
    from scenelab.storage.artifacts import LocalArtifactStore

    settings, job = plan["settings"], plan["job"]
    dropped = scrub_environment()  # before anything that starts Unity (the executor's own probe)
    out.mkdir(parents=True, exist_ok=True)
    plan["staging"].mkdir(parents=True)  # run-specific: never an existing directory
    store = LocalArtifactStore(out / "store")
    workspace_root = Path(settings["workspace_root"])
    before = entries(workspace_root)
    launched = time.monotonic()
    outcome, infra_error = None, None
    try:
        outcome = _run_executor(
            settings,
            plan["playmode_args"],
            job,
            plan["scene"],
            plan["episode"],
            out / "evidence",
            store,
            plan["stored"],
        )
    except SceneLabError as exc:
        infra_error = f"{exc.code}: {str(exc)[:1000]}"
    except Exception as exc:  # noqa: BLE001 (never lose replay.json to an unexpected failure)
        infra_error = f"harness_defect: {type(exc).__name__}: {str(exc)[:1000]}"
    seconds = time.monotonic() - launched
    codes = list(stage_exit_codes(None if outcome is None else outcome.stages).values())
    hold.rc = EXIT_INCOMPLETE if outcome is None else next((c for c in codes if c), 0)
    left = attempt(
        "finding the run's workspaces",
        lambda: _new_workspaces(workspace_root, before, str(job.job_id)),
        [],
        problems,
    )
    for name in left:  # the executor removes its workspace; one a killed run left goes too
        attempt(
            f"removing workspace {name}",
            lambda name=name: shutil.rmtree(workspace_root / name),
            None,
            problems,
        )
    return {
        "outcome": outcome,
        "infra_error": infra_error,
        "seconds": seconds,
        "left": left,
        "dropped_env": dropped,
    }


class LaunchedFailure(Exception):
    """After a launch, not even a minimal replay.json could be written (exit 4, never 2)."""


def stage_exit_codes(stages: Any) -> dict[str, Any]:
    """``{stage: exit code}`` of the executor's stage list (an empty dict without one)."""
    return {
        str(stage.get("stage")): stage.get("exit_code")
        for stage in stages or []
        if isinstance(stage, Mapping)
    }


_CAPTURE_MARKERS: Final = ("framesequencecapture", "frame capture", "-sceneLabFrames".lower())


def mismatch_kind(
    match: bool,
    replay_gate: Mapping[str, Any] | None,
    tests: Mapping[str, Any] | None,
    frames: Mapping[str, Any] | None,
) -> str | None:
    """Why the replay's H differs, for triage (exit 3 stays exit 3); None when it does not.

    * ``capture_failure``: a PlayMode test failed with a frame-capture message or stack
      (``FrameSequenceCapture``), or the frames are incomplete although the PlayMode stage ran;
    * ``stage_failed_no_manifest``: a stage failed and the replay has no manifest, so no checks;
    * ``h_changed``: the replay evaluated H and it differs from the stored H.
    """
    if match or replay_gate is None:
        return None
    failed_text = " ".join(
        f"{case.get('message') or ''} {case.get('stack_trace') or ''}".lower()
        for case in (tests or {}).get("cases") or []
        if case.get("result") != "Passed"
    )
    stages = replay_gate.get("stages")
    playmode_ran = stages is None or "playmode" in stage_exit_codes(stages)
    frames_incomplete = not (frames or {}).get("ok", False)
    if any(marker in failed_text for marker in _CAPTURE_MARKERS) or (
        frames_incomplete and playmode_ran
    ):
        return "capture_failure"
    if replay_gate.get("checks") is None:
        return "stage_failed_no_manifest"
    return "h_changed"


def _write_minimal(out: Path, known: Mapping[str, Any], error: BaseException) -> Path:
    """The fallback replay.json after a launch: what is known, and why the full one failed."""
    minimal = {
        "schema": SCHEMA,
        "minimal": True,
        "exit_code": EXIT_INCOMPLETE,
        "replay_json_error": f"{type(error).__name__}: {error}"[:2000],
        **known,
    }
    path = out / "replay.json"
    try:
        preflight.check_output_path(path)
        out.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(minimal, indent=2, sort_keys=True, default=repr) + "\n", encoding="utf-8"
        )
    except Exception as exc:  # reported as exit 4, never as a refusal
        raise LaunchedFailure(
            f"replay.json could not be written after the launch: {type(error).__name__}: {error}; "
            f"the fallback failed too: {type(exc).__name__}: {exc}"
        ) from exc
    return path


def replay_pipe(
    spec: Mapping[str, Any],
    seed: int,
    out: Path,
    *,
    size: tuple[int, int] = FRAME_SIZE,
    size_reason: str | None = None,
    lookahead_s: float | None = None,
) -> Path:
    """Replay ``spec``'s candidate at ``seed`` with frame capture; write and return ``out/replay.json``.

    Raises Refused (nothing written, nothing launched) before the launch. Once the re-check after
    taking the lock has passed, nothing raises Refused or escapes: replay.json is always written
    (a minimal one, exit 4, if the full one cannot be), and its ``exit_code`` says how the replay
    compares (module docstring); LaunchedFailure only when not even the minimal one can be written.
    """
    out = Path(os.path.abspath(out))
    require_under_raw(out)
    plan = prepare(spec, seed, out, size=size, lookahead_s=lookahead_s)
    units = _running_s31_units()
    if units:
        raise Refused(f"Stage 3.1 units are running: {units}")
    _calendar_or_refuse(plan["lookahead_s"])
    candidate_key = str(spec["candidate"]["id"])
    purpose = f"video-pipe-{candidate_key[:8]}-s{seed}"
    run = {
        "queued_at": datetime.now().astimezone(),
        "started": time.monotonic(),
        "purpose": purpose,
        "acquired_at": None,
        "calendar": None,
        "hold": None,
        "launch": None,
        "post_problems": [],
    }
    refusal, launched = None, False
    try:
        with _worker_lock(purpose) as hold:
            run["hold"], run["acquired_at"] = hold, datetime.now().astimezone()
            reason, run["calendar"] = calendar_check(CALENDAR_PATH, plan["lookahead_s"])
            units = [] if reason is not None else _running_s31_units()
            if reason is not None or units:
                hold.rc = EXIT_REFUSED  # the block ends normally: END ... rc=2, nothing launched
                refusal = reason or f"Stage 3.1 units are running: {units}"
            else:
                launched = True
                try:
                    run["launch"] = _launch(plan, out, hold, run["post_problems"])
                except Exception as exc:  # noqa: BLE001 (after the re-check: exit 4, never refused)
                    hold.rc = EXIT_INCOMPLETE
                    run["launch"] = {
                        "outcome": None,
                        "infra_error": f"harness_defect: launching: {type(exc).__name__}: {exc}",
                        "seconds": 0.0,
                        "left": [],
                        "dropped_env": [],
                    }
    except Exception as exc:
        if not launched:
            raise
        run["post_problems"].append(f"the worker lock: {type(exc).__name__}: {str(exc)[:500]}")
    if refusal is not None:
        raise Refused(refusal)
    known: dict[str, Any] = {
        "run": str(spec["run"]["id"]),
        "candidate": candidate_key,
        "seed": seed,
        "stored_gate_passed": plan["gate"].get("passed"),
        "infra_error": run["launch"]["infra_error"],
    }
    try:
        replay = _finish(spec, seed, out, plan, run, known, size=size, size_reason=size_reason)
        for warning in replay["warnings"]:
            print(f"replay_pipe: warning: {warning}", file=sys.stderr)
        write_json(out / "replay.json", _jsonable(replay))
    except Exception as exc:  # noqa: BLE001 (after a launch: a minimal replay.json and exit 4)
        return _write_minimal(out, known, exc)
    return out / "replay.json"


def _finish(
    spec: Mapping[str, Any],
    seed: int,
    out: Path,
    plan: Mapping[str, Any],
    run: dict[str, Any],
    known: dict[str, Any],
    *,
    size: tuple[int, int],
    size_reason: str | None,
) -> dict[str, Any]:
    """After the launch: every check records its failure instead of raising; the replay.json dict.

    ``known`` collects what is established so far, for a minimal replay.json if this raises.
    """
    from scenelab.storage.artifacts import LocalArtifactStore, StoreReader

    job, gate = plan["job"], plan["gate"]
    launch, post_problems = run["launch"], run["post_problems"]
    outcome, infra_error = launch["outcome"], launch["infra_error"]
    ended = datetime.now().astimezone()
    moved = attempt(
        "moving the frames",
        lambda: move_frames(plan["staging"], out / "frames", out / "frames.sha256"),
        {"staging_dir": str(plan["staging"]), "verified": False, "staging_removed": False},
        post_problems,
    )
    replay_gate = None
    if outcome is not None:
        try:
            replay_gate = replay_gate_of(
                outcome, job, StoreReader(LocalArtifactStore(out / "store"))
            )
        except Exception as exc:  # noqa: BLE001
            infra_error = f"harness_defect: H evaluation raised {type(exc).__name__}: {exc}"[:1200]
    match = replay_gate is not None and h_matches(gate, replay_gate)
    known.update(
        h_matches=match,
        infra_error=infra_error,
        replay_gate_passed=None if replay_gate is None else replay_gate.get("passed"),
    )
    frames_info = attempt(
        "checking the frames",
        lambda: frames_report(out / "frames", [FRAMES_EPISODE], size),
        {"dir": str(out / "frames"), "episodes": {}, "problems": [], "ok": False},
        post_problems,
    )
    count = (frames_info["episodes"].get(FRAMES_EPISODE) or {}).get("files")
    if count != expected_frames(FRAME_FPS):
        frames_info["problems"].append(f"{count} frames, not {expected_frames(FRAME_FPS)}")
        frames_info["ok"] = False
    if not moved.get("verified"):
        frames_info["problems"].append("the frames did not arrive intact; the staging copy is kept")
        frames_info["ok"] = False
    tests = attempt(
        "comparing the PlayMode tests",
        lambda: _compare_tests(plan["counted_tests"], out / "evidence" / "playmode.xml"),
        None,
        post_problems,
    )
    if tests is not None and not tests["same_as_counted"]:
        post_problems.append("the replay's PlayMode tests are not the counted run's")
    telemetry = attempt(
        "comparing the telemetry",
        lambda: _compare_telemetry(plan["stored"]["telemetry"], out / "evidence" / "telemetry.csv"),
        None,
        post_problems,
    )
    warnings = []
    if telemetry is not None and not telemetry["identical_without_frame_ms"]:
        warnings.append(
            "the replay's telemetry without frame_ms differs from the counted run's "
            f"({telemetry['stored']['rows']} vs {telemetry['replayed']['rows']} rows, sha256 "
            f"{telemetry['stored']['sha256_without_frame_ms'][:12]}... vs "
            f"{telemetry['replayed']['sha256_without_frame_ms'][:12]}...); the exit code is H-based"
        )
    kind = mismatch_kind(match, replay_gate, tests, frames_info)
    known["mismatch_kind"] = kind
    if replay_gate is not None and not match:
        code = EXIT_MISMATCH
    elif replay_gate is None or not frames_info["ok"] or post_problems:
        code = EXIT_INCOMPLETE
    else:
        code = EXIT_MATCH
    lock, hold = plan["lock"], run["hold"]
    stages = None if outcome is None else outcome.stages
    return {
        "schema": SCHEMA,
        "record": {
            "run": spec["run"],
            "which": spec["which"],
            "candidate": dict(spec["candidate"]),
            "lineage": spec["lineage"],
            "lineage_rows": spec.get("lineage_rows"),
            "visual_gates": spec.get("visual_gates"),
            "query": spec.get("query"),
            "stored_job": {k: v for k, v in plan["stored_job"].items() if k != "manifest_json"},
        },
        "seed": seed,
        "spec_sha256": plan["spec_sha256"],
        "episode": plan["episode"].model_dump(mode="json"),
        "episode_matches_stored": plan["episode_matches_stored"],
        "job": job.model_dump(mode="json"),
        "worktree": plan["worktree"],
        "tool": {**git_head(_CLONE_ROOT), "script": str(Path(__file__).resolve())},
        "template": {
            "path": plan["template"],
            "sha256": plan["template_sha256"],
            "runtime_lock_sha256": lock.sha256(),
            "stored_manifest_template_sha256": plan["manifest"].template_sha256,
            "stored_manifest_runtime_lock_sha256": plan["manifest"].runtime_lock_sha256,
            "changes_since_pilot_v1": plan["template_changes_since_pilot_v1"],
        },
        "executor": {
            "playmode_args": plan["playmode_args"],
            "seconds": round(launch["seconds"], 3),
            "stages": stages,
            "stage_exit_codes": stage_exit_codes(stages),
            "error_code": None
            if outcome is None or outcome.error_code is None
            else str(outcome.error_code),
            "capture_valid": None if outcome is None else outcome.capture_valid,
            "dropped_env": launch["dropped_env"],
            "lock_lane": LANE,
            "lock_purpose": run["purpose"],
            "lock_waited_s": round(float(getattr(hold, "waited_s", 0.0)), 3),
            "queued_at": run["queued_at"].isoformat(timespec="seconds"),
            "acquired_at": run["acquired_at"].isoformat(timespec="seconds"),
            "ended_at": ended.isoformat(timespec="seconds"),
            "total_s": round(time.monotonic() - run["started"], 3),
            "workspaces_left": launch["left"],
        },
        "stored_gate": gate,
        "replay_gate": replay_gate,
        "h_matches": match,
        "mismatch_kind": kind,
        "infra_error": infra_error,
        "visual_gate": "not re-checked (V is quoted from visual_gate_reports, record.visual_gates)",
        "telemetry": telemetry,
        "warnings": warnings,
        "playmode_tests": tests,
        "post_run_problems": post_problems,
        "calendar": run["calendar"],
        "frames": frames_info,
        "frames_capture": {
            "camera": FRAMES_EPISODE,
            "size": list(size),
            "fps": FRAME_FPS,
            "expected_frames": expected_frames(FRAME_FPS),
            "video_size": list(FRAME_SIZE),
            "size_reason": size_reason if tuple(size) != FRAME_SIZE else None,
            "upscale_to": list(FRAME_SIZE) if tuple(size) != FRAME_SIZE else None,
            "staging": moved,
        },
        "exit_code": code,
    }


# --- the frame-capture PlayMode tests (--frame-tests) ---------------------------------------


def _run_frame_tests_stage(settings: Mapping[str, Any], scene: Any, episode: Any) -> dict[str, Any]:
    """One PlayMode launch of FrameSequenceCaptureTests in a fresh workspace of the worktree's own
    ``UnityProject`` (whatever its hash: the tests run before the runtime lock is re-pinned)."""
    import subprocess

    from scenelab.workers import unity_cli
    from scenelab.workers.runtime import load_runtime_lock

    dropped = scrub_environment()
    lock = load_runtime_lock(Path(settings["runtime_lock"]))
    workspace = unity_cli.prepare_workspace(
        Path(settings["template"]),
        spec_bytes=scene.canonical_json(),
        episode_bytes=episode.canonical_json(),
        var_root=Path(settings["var_root"]),
    )
    args = [
        "-batchmode",
        "-runTests",
        "-projectPath",
        str(workspace.root),
        "-testPlatform",
        "PlayMode",
        "-testFilter",
        FRAME_TESTS_FILTER,
        "-testResults",
        str(workspace.out / "playmode.xml"),
        "-sceneLabOut",
        str(workspace.out),
        "-sceneLabEpisode",
        str(workspace.episode_path),
        "-logFile",
        str(workspace.out / "playmode.log"),
    ]
    started = time.monotonic()
    try:
        stage = unity_cli.run_stage(
            lock, workspace, "playmode", args, timeout_s=float(settings["frame_tests_timeout_s"])
        )
        exit_code, error = stage.exit_code, None
    except subprocess.TimeoutExpired as exc:
        exit_code, error = None, f"timeout: {exc}"
    except Exception as exc:  # noqa: BLE001 (the workspace is still returned, so it is removed)
        exit_code, error = None, f"{type(exc).__name__}: {exc}"
    return {
        "workspace": workspace,
        "args": args,
        "exit_code": exit_code,
        "error": error,
        "seconds": round(time.monotonic() - started, 3),
        "editor": str(lock.editor_path),
        "dropped_env": dropped,
    }


def run_frame_tests(
    spec: Mapping[str, Any], seed: int, out: Path, *, lookahead_s: float | None = None
) -> Path:
    """Run the two FrameSequenceCapture PlayMode tests on ``spec`` at ``seed``; write and return
    ``out/frame-tests.json`` (its ``exit_code``: 0 both passed, 1 a test failed, 4 no result)."""
    from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
    from scenelab.contracts.scene import validate_scene
    from scenelab.workers.runtime import template_sha256

    out = Path(os.path.abspath(out))
    require_under_raw(out)
    settings = pipe_settings()
    require_outside_data(settings["var_root"])
    scene = validate_scene(dict(spec["spec"]))
    episode = make_episode_inputs(scene, EPISODE_V1, seed)
    lookahead = (
        lookahead_s if lookahead_s is not None else default_lookahead_s(settings, frame_tests=True)
    )
    template_hash = template_sha256(Path(settings["template"]))
    worktree = git_head(Path(settings["root"]))
    units = _running_s31_units()
    if units:
        raise Refused(f"Stage 3.1 units are running: {units}")
    _calendar_or_refuse(lookahead)
    purpose = f"video-pipe-frame-tests-{str(spec['candidate']['id'])[:8]}-s{seed}"
    queued = datetime.now().astimezone()
    problems: list[str] = []
    stage, moved, refusal = None, None, None
    with _worker_lock(purpose) as hold:
        acquired = datetime.now().astimezone()
        reason, calendar_info = calendar_check(CALENDAR_PATH, lookahead)
        units = [] if reason is not None else _running_s31_units()
        if reason is not None or units:
            hold.rc = EXIT_REFUSED
            refusal = reason or f"Stage 3.1 units are running: {units}"
        else:
            out.mkdir(parents=True, exist_ok=True)
            stage = attempt(
                "the PlayMode launch",
                lambda: _run_frame_tests_stage(settings, scene, episode),
                None,
                problems,
            )
            failed = stage is None or stage["exit_code"] is None
            hold.rc = EXIT_INCOMPLETE if failed else stage["exit_code"]
            if stage is not None:
                workspace = stage.pop("workspace")
                moved = attempt(
                    "moving the test output",
                    lambda: move_frames(workspace.out, out / "unity", out / "unity.sha256"),
                    None,
                    problems,
                )
                if moved is not None and moved.get("verified"):
                    attempt(
                        "removing the workspace",
                        lambda: shutil.rmtree(workspace.root),
                        None,
                        problems,
                    )
                else:  # the workspace holds the only intact copy of the test output
                    problems.append(
                        f"the test output did not arrive intact; the workspace {workspace.root} "
                        "is kept"
                    )
    if refusal is not None:
        raise Refused(refusal)
    ended = datetime.now().astimezone()
    xml = out / "unity" / "playmode.xml"
    cases = attempt(
        "reading playmode.xml", lambda: xml_test_cases(xml.read_bytes()), None, problems
    )
    results = {} if cases is None else {case["name"]: case["result"] for case in cases}
    base = out / "unity" / "frame_capture_tests"
    frames = attempt(
        "checking the frames",
        lambda: {
            "writes_expected_frames": frames_report(base / "writes_expected_frames", ["frames"]),
            "does_not_change_telemetry": frames_report(
                base / "does_not_change_telemetry", ["with_frames"]
            ),
        },
        None,
        problems,
    )
    comparison_path = base / "does_not_change_telemetry" / "telemetry_comparison.json"
    comparison = attempt(
        "reading the telemetry comparison",
        lambda: json.loads(comparison_path.read_text(encoding="utf-8")),
        None,
        problems,
    )
    telemetry = attempt(
        "re-hashing the two telemetry files",
        lambda: {
            name: telemetry_without_frame_ms(
                (base / "does_not_change_telemetry" / name / "telemetry.csv").read_bytes()
            )
            for name in ("without", "with")
        },
        None,
        problems,
    )
    if cases is None or any(name not in results for name in FRAME_TESTS):
        code = EXIT_INCOMPLETE
    elif stage is not None and not (moved or {}).get("verified"):
        code = EXIT_INCOMPLETE  # the copy under --out did not arrive intact
    elif all(results[name] == "Passed" for name in FRAME_TESTS):
        code = EXIT_MATCH
    else:
        code = EXIT_TEST_FAILED
    report = {
        "schema": "isarc27-video-pipe-frame-tests/v1",
        "record": {
            "run": spec["run"]["id"],
            "which": spec["which"],
            "candidate": spec["candidate"]["id"],
        },
        "seed": seed,
        "episode": episode.model_dump(mode="json"),
        "template": {"path": str(settings["template"]), "sha256": template_hash},
        "worktree": worktree,
        "tool": {**git_head(_CLONE_ROOT), "script": str(Path(__file__).resolve())},
        "launch": stage,
        "lock": {
            "lane": LANE,
            "purpose": purpose,
            "waited_s": round(float(getattr(hold, "waited_s", 0.0)), 3),
            "queued_at": queued.isoformat(timespec="seconds"),
            "acquired_at": acquired.isoformat(timespec="seconds"),
            "ended_at": ended.isoformat(timespec="seconds"),
        },
        "calendar": calendar_info,
        "tests": cases,
        "frames": frames,
        "telemetry_comparison": comparison,
        "telemetry_rehashed": telemetry,
        "output": moved,
        "problems": problems,
        "exit_code": code,
    }
    try:
        write_json(out / "frame-tests.json", _jsonable(report))
    except Exception as exc:  # noqa: BLE001 (after a launch: a minimal report and exit 4)
        known = {"results": results, "problems": problems, "exit_code": EXIT_INCOMPLETE}
        minimal = {"schema": "isarc27-video-pipe-frame-tests/v1", "minimal": True, **known}
        minimal["report_error"] = f"{type(exc).__name__}: {exc}"[:2000]
        try:
            (out / "frame-tests.json").write_text(
                json.dumps(minimal, indent=2, sort_keys=True, default=repr) + "\n", "utf-8"
            )
        except Exception as again:
            raise LaunchedFailure(f"frame-tests.json could not be written: {again}") from again
    return out / "frame-tests.json"


# --- the CLI --------------------------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    doc = __doc__ or ""
    parser = argparse.ArgumentParser(
        description=doc.splitlines()[0],
        epilog=doc[doc.index("Exit codes:") :],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--run", required=True, help="the pilot run id")
    parser.add_argument("--which", required=True, choices=WHICH, help="which of its candidates")
    parser.add_argument("--seed", type=int, required=True, help="the episode seed (11, 22 or 33)")
    parser.add_argument(
        "--out", type=Path, required=True, help="a new directory below VIDEO_ROOT/raw"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="check and print; no lock, no Unity")
    mode.add_argument(
        "--frame-tests", action="store_true", help="run the FrameSequenceCapture PlayMode tests"
    )
    parser.add_argument(
        "--frames-size",
        type=parse_size,
        default=FRAME_SIZE,
        metavar="WxH",
        help="capture size (default 1280x720; fps is always 25)",
    )
    parser.add_argument(
        "--frames-size-reason", default=None, help="required with any size other than 1280x720"
    )
    parser.add_argument(
        "--lookahead-s",
        type=lookahead_seconds,
        default=None,
        help="refuse when a non-video calendar window starts within this many seconds (default: "
        "every stage at its timeout + 150 s; the test launch's 900 s + 120 s with --frame-tests)",
    )
    return parser


def _refuse(message: str) -> int:
    print(f"replay_pipe: refused: {message}", file=sys.stderr)
    return EXIT_REFUSED


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    out = Path(os.path.abspath(args.out))
    # 1. Preflight that needs neither the database nor the old repository.
    try:
        require_under_raw(out)
        uuid.UUID(args.run)
    except ValueError as exc:
        return _refuse(str(exc))
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        return _refuse(f"{out} exists and is not an empty directory")
    size = tuple(args.frames_size)
    if size != FRAME_SIZE and not (args.frames_size_reason or "").strip():
        return _refuse(
            f"--frames-size {size[0]}x{size[1]} is not {FRAME_SIZE[0]}x{FRAME_SIZE[1]}: "
            "give --frames-size-reason (recorded in replay.json)"
        )
    if not args.dry_run:  # fail fast; checked again with the run's own budget
        reason, _ = calendar_check(CALENDAR_PATH, args.lookahead_s or 0.0)
        if reason is not None:
            return _refuse(reason)
    # 2. The record (read only).
    try:
        spec = load_pilot_spec(args.run, args.which)
        if not args.frame_tests:
            stored_gate(spec, args.seed)  # refuse early when the record holds no H for the seed
    except Refused as exc:
        return _refuse(str(exc))
    except Exception as exc:  # noqa: BLE001 (a database failure; nothing launched)
        return _refuse(f"reading the pilot database failed: {type(exc).__name__}: {exc}")
    # 3. The pilot's own code.
    try:
        import scenelab  # noqa: F401
    except ImportError:
        return _refuse("scenelab is not importable: run under `uv run --project <pipe worktree>`")
    try:
        if args.frame_tests:
            path = run_frame_tests(spec, args.seed, out, lookahead_s=args.lookahead_s)
            try:
                code = int(json.loads(path.read_text(encoding="utf-8"))["exit_code"])
            except Exception as exc:  # noqa: BLE001 (after a launch: exit 4)
                print(f"replay_pipe: INCOMPLETE: cannot read {path}: {exc}", file=sys.stderr)
                return EXIT_INCOMPLETE
            print(f"replay_pipe: frame tests exit {code}: {path}", file=sys.stderr)
            return code
        if args.dry_run:
            plan = prepare(spec, args.seed, out, size=size, lookahead_s=args.lookahead_s)
            printed = {
                "run": spec["run"]["id"],
                "which": args.which,
                "candidate": spec["candidate"]["id"],
                "lineage": spec["lineage"],
                "seed": args.seed,
                "stored_gate": plan["gate"],
                "spec_sha256": plan["spec_sha256"],
                "stored_manifest_spec_sha256": plan["manifest"].spec_sha256,
                "episode": plan["episode"].model_dump(mode="json"),
                "episode_matches_stored": plan["episode_matches_stored"],
                "job": plan["job"].model_dump(mode="json"),
                "playmode_args": plan["playmode_args"],
                "counted_tests": plan["counted_tests"],
                "template": plan["template"],
                "template_sha256": plan["template_sha256"],
                "template_changes_since_pilot_v1": plan["template_changes_since_pilot_v1"],
                "worktree": plan["worktree"],
                "frames_staging_dir": str(plan["staging"]),
                "lookahead_s": plan["lookahead_s"],
                "visual_gates": spec["visual_gates"],
            }
            print(json.dumps(_jsonable(printed), indent=2, sort_keys=True))
            return EXIT_MATCH
        path = replay_pipe(
            spec,
            args.seed,
            out,
            size=size,
            size_reason=args.frames_size_reason,
            lookahead_s=args.lookahead_s,
        )
    except Refused as exc:
        return _refuse(str(exc))
    except LaunchedFailure as exc:  # after a launch: never "refused"
        print(f"replay_pipe: INCOMPLETE: {exc}", file=sys.stderr)
        return EXIT_INCOMPLETE
    except (
        OSError,
        ValueError,
        KeyError,
    ) as exc:  # only before the launch (replay_pipe contains the rest)
        return _refuse(f"{type(exc).__name__}: {exc}")
    try:
        code = int(json.loads(path.read_text(encoding="utf-8"))["exit_code"])
        status = {EXIT_MATCH: "match", EXIT_MISMATCH: "MISMATCH", EXIT_INCOMPLETE: "INCOMPLETE"}[
            code
        ]
    except Exception as exc:  # noqa: BLE001 (after a launch: exit 4)
        print(f"replay_pipe: INCOMPLETE: cannot read {path}: {exc}", file=sys.stderr)
        return EXIT_INCOMPLETE
    print(f"replay_pipe: {status}: {path}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
