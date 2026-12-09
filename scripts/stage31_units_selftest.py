#!/usr/bin/env python3
"""Dry run of the Stage 3.1 gate-week systemd units: no model, no Unity, no worker lock, no sealed set.

For every unit of ``install_stage31_units.py`` it checks, in a scratch directory:

* ``systemd-analyze --user verify`` accepts the rendered unit;
* the unit's own command line, with ``--validate-only`` appended, exits 0 on the public task sets (the
  rehearsal and official phases are validated only when ``--sealed-dir`` is given: lane C never reads
  the sealed sets, RV or the manager runs that check);
* the restart semantics under real systemd, with a transient unit carrying the rendered
  ``Restart=on-abnormal`` / ``RestartSec`` settings and a fake two-cell matrix evaluator:
  - a worker killed by a signal after two cells is restarted and finishes from its ledger (the two
    finished cells are not run again);
  - a worker that stops with an incomplete matrix (exit 1) is not restarted;
  - the two-step night unit passes a signal death of its first step through, so it too restarts, and
    its second step runs after a step that needed a person.

    uv run --frozen python scripts/stage31_units_selftest.py --out artifacts/stage31-units-selftest-r1
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shlex
import signal
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))


def _load(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


units = _load("install_stage31_units")
dryrun = _load("stage31_matrix_dryrun")


def _fake_runner(out: Path):  # type: ignore[no-untyped-def]
    from scenelab.runs_v2.scheduler import Cost
    from scenelab.stage31.benchmark import BenchmarkRunner
    from scenelab.stage31.core import Task
    from scenelab.stage31.loop import EvaluationResult
    from scenelab.stage31.matrix import MatrixCell, official_matrix

    runs = out / "evaluations.log"

    def evaluator(task: Task, seed: int, evidence_root: str) -> EvaluationResult:
        with runs.open("a", encoding="utf-8") as handle:
            handle.write(f"{task.capability}/{task.task_kind}/{seed}\n")
        return EvaluationResult(
            task=task,
            seed=seed,
            status="passed",
            outcome_code="REACHED_GOAL",
            reason="fake",
            cost=Cost(),
            wall_s=0.0,
        )

    def resolver(cell: MatrixCell) -> Task:
        return Task(
            task_id=f"fake-{cell.capability}-{cell.task}",
            capability=cell.capability,
            task_kind=cell.task,
            prompt=f"fake {cell.key}",
            truth={"capability": cell.capability},
            expected_outcome="REACHED_GOAL",
        )

    @contextmanager
    def lock(_lane: str, _purpose: str):  # type: ignore[no-untyped-def]
        yield

    return BenchmarkRunner(
        matrix=official_matrix(),
        resolver=resolver,
        evaluator=evaluator,
        model_configuration="haiku-benchmark-v1",
        ledger_path=out / "ledger.jsonl",
        runs_dir=out / "runs",
        model_lock_sha256="selftest",
        task_set_sha256="selftest",
        prompt_hashes={"compiler": "x", "planner": "y", "evolution": "z"},
        policy=dryrun.policy(),
        lock_factory=lock,
    )


def worker(args: argparse.Namespace) -> int:
    """The unit's payload: the real BenchmarkRunner over the official matrix with a fake evaluator."""
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    marker = out / "crashed-once"
    limit = args.max_evaluations
    if args.crash_after is not None and not marker.exists():
        result = _fake_runner(out).run(max_evaluations=args.crash_after)
        marker.write_text(f"{result.completed}\n", encoding="utf-8")
        os.kill(os.getpid(), signal.SIGKILL)
    result = _fake_runner(out).run(max_evaluations=limit)
    print(json.dumps({"completed": result.completed, "pending": result.pending}), flush=True)
    return 0 if result.pending == 0 else 1


def _systemd(*argv: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["systemctl", "--user", *argv], capture_output=True, text=True, check=False
    )


def _show(unit: str) -> dict[str, str]:
    text = _systemd(
        "show", unit, "-p", "ActiveState,SubState,Result,NRestarts,ExecMainStatus,ExecMainCode"
    ).stdout
    return dict(line.split("=", 1) for line in text.splitlines() if "=" in line)


def _transient(
    out: Path, name: str, settings: dict[str, str], command: list[str], *, settle_s: float = 90.0
) -> dict[str, str]:
    """Run ``command`` as a transient user service with the rendered restart settings; wait for it."""
    unit = f"{name}-{uuid.uuid4().hex[:6]}"
    props = [f"--property={key}={value}" for key, value in settings.items()]
    started = subprocess.run(
        [
            "systemd-run",
            "--user",
            f"--unit={unit}",
            "--property=KillMode=mixed",
            f"--property=WorkingDirectory={REPO}",
            "--property=StartLimitIntervalSec=0",
            *props,
            *command,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if started.returncode != 0:
        raise RuntimeError(f"systemd-run failed: {started.stderr.strip()}")
    deadline = time.monotonic() + settle_s
    state: dict[str, str] = {}
    try:
        while time.monotonic() < deadline:
            state = _show(f"{unit}.service")
            if state.get("ActiveState") in {"inactive", "failed"}:
                break
            time.sleep(0.5)
        journal = subprocess.run(
            ["journalctl", "--user", "-u", f"{unit}.service", "--no-pager", "-o", "cat"],
            capture_output=True,
            text=True,
            check=False,
        ).stdout
        (out / f"{unit}.log").write_text(journal, encoding="utf-8")
        # NRestarts is reset when the unit ends cleanly, so count the restart jobs in the journal
        state["Restarts"] = str(journal.count("Scheduled restart job"))
    finally:
        _systemd("stop", f"{unit}.service")
        _systemd("reset-failed", f"{unit}.service")
    state["unit"] = unit
    return state


def _rendered_settings(text: str) -> dict[str, str]:
    """The restart-relevant settings of a rendered unit, so the transient unit uses the real ones."""
    wanted = {"Restart", "RestartSec", "NoNewPrivileges"}
    found = {}
    for line in text.splitlines():
        key, _, value = line.partition("=")
        if key in wanted:
            found[key] = value
    return found


def _ledger_cells(path: Path) -> list[str]:
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    return [row["cell"] for row in rows if row.get("type") == "attempt"]


def _check_units(out: Path, sealed: Path | None) -> list[dict[str, Any]]:
    results = []
    unit_dir = out / "units"
    unit_dir.mkdir(parents=True, exist_ok=True)
    runs = out / "runs"
    for phase in units.PHASES:
        text = units.render(
            phase,
            checkout=REPO,
            uv=units.shutil.which("uv") or str(Path.home() / ".local/bin/uv"),
            env_file=out / "env",
            runs=runs,
            sealed=sealed or out / "no-sealed",
        )
        path = unit_dir / f"{phase.unit}.service"
        path.write_text(text, encoding="utf-8")
        verify = subprocess.run(
            ["systemd-analyze", "--user", "verify", str(path)],
            capture_output=True,
            text=True,
            check=False,
        )
        own_problems = [line for line in verify.stderr.splitlines() if phase.unit in line] + (
            [f"exit {verify.returncode}"] if verify.returncode not in (0, 1) else []
        )
        row: dict[str, Any] = {
            "unit": phase.unit,
            # other units on the host (spice-vdagent...) warn too; only lines naming this unit count
            "systemd_verify": "ok" if not own_problems else "FAIL",
            "systemd_verify_output": "\n".join(own_problems)[-400:],
        }
        sealed_needed = any("@SEALED@" in t for t in phase.tasks)
        steps = (
            [
                units.phase_command(
                    next(p for p in units.PHASES if p.action == a),
                    uv="uv",
                    env_file=out / "env",
                    runs=runs,
                    sealed=sealed or out / "no-sealed",
                )
                for a in phase.sequence
            ]
            if phase.sequence
            else [
                units.phase_command(
                    phase,
                    uv="uv",
                    env_file=out / "env",
                    runs=runs,
                    sealed=sealed or out / "no-sealed",
                )
            ]
        )
        (out / "env").write_text("", encoding="utf-8")
        if sealed_needed and sealed is None:
            row["validate_only"] = "skipped (sealed sets are not read by lane C)"
        elif (
            any("@STATE@/memory-freeze.jsonl" in e for e in phase.extra)
            and not (runs / "memory-freeze.jsonl").exists()
        ):
            row["validate_only"] = "skipped (the memory ledger is frozen on Sat 7)"
        else:
            codes = []
            for step in steps:
                command = [
                    arg for arg in shlex.split(step) if arg not in ("--env-file", str(out / "env"))
                ]
                completed = subprocess.run(
                    [*command, "--validate-only"],
                    cwd=REPO,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                codes.append(completed.returncode)
                if completed.returncode != 0:
                    row["validate_only_output"] = (completed.stdout + completed.stderr)[-400:]
            row["validate_only"] = "ok" if all(code == 0 for code in codes) else f"FAIL {codes}"
        results.append(row)
    return results


def _check_restarts(out: Path) -> list[dict[str, Any]]:
    rows = []
    py = [sys.executable]  # not `uv run`: uv would turn a signal death into an exit code
    me = str(REPO / "scripts" / "stage31_units_selftest.py")
    # the settings are the ones the installer renders into the real units
    phase = units.PHASES[0]
    settings = _rendered_settings(
        units.render(
            phase,
            checkout=REPO,
            uv="uv",
            env_file=out / "env",
            runs=out / "runs",
            sealed=out / "no-sealed",
        )
    )
    settings["RestartSec"] = "1"  # the real unit waits 60 s; the behaviour is the same

    killed = out / "killed-then-resumed"
    state = _transient(
        out,
        "s31-selftest-crash",
        settings,
        [*py, me, "--worker", "--out", str(killed), "--crash-after", "2"],
    )
    cells = _ledger_cells(killed / "ledger.jsonl") if (killed / "ledger.jsonl").exists() else []
    evaluations = (
        (killed / "evaluations.log").read_text().splitlines()
        if (killed / "evaluations.log").exists()
        else []
    )
    rows.append(
        {
            "case": "worker killed by SIGKILL after 2 cells is restarted and resumes",
            "result": state.get("Result"),
            "restarts": state.get("Restarts"),
            "ledger_cells": len(cells),
            "ledger_cells_unique": len(set(cells)) == len(cells),
            "evaluations_run_in_total": len(evaluations),
            "pass": state.get("Result") == "success"
            and state.get("Restarts") == "1"
            and len(cells) == 81
            and len(set(cells)) == 81
            and len(evaluations) == 81,
        }
    )

    incomplete = out / "incomplete-not-restarted"
    state = _transient(
        out,
        "s31-selftest-incomplete",
        settings,
        [*py, me, "--worker", "--out", str(incomplete), "--max-evaluations", "2"],
        settle_s=40.0,
    )
    cells = (
        _ledger_cells(incomplete / "ledger.jsonl") if (incomplete / "ledger.jsonl").exists() else []
    )
    rows.append(
        {
            "case": "an incomplete matrix (exit 1) waits for a person, not restarted",
            "result": state.get("Result"),
            "restarts": state.get("Restarts"),
            "exit_status": state.get("ExecMainStatus"),
            "ledger_cells": len(cells),
            "pass": state.get("Result") == "exit-code"
            and state.get("Restarts") == "0"
            and state.get("ExecMainStatus") == "1"
            and len(cells) == 2,
        }
    )

    # the two-step night unit: step one needs a person (exit 1), step two still runs; a signal in a step
    # is passed through, so the unit restarts and the finished step is skipped
    night = out / "night"
    night.mkdir(parents=True, exist_ok=True)
    step_one = f"{sys.executable} {me} --step-probe {night} one"
    step_two = f"{sys.executable} {me} --step-probe {night} two"
    state = _transient(
        out,
        "s31-selftest-night",
        settings,
        [
            sys.executable,
            str(REPO / "scripts" / "stage31_run_steps.py"),
            step_one,
            step_two,
        ],
    )
    log = (night / "steps.log").read_text().splitlines() if (night / "steps.log").exists() else []
    rows.append(
        {
            "case": "night unit: a signal in step one restarts the unit; step two still runs "
            "after a step that needed a person; exit 1 is not restarted",
            "result": state.get("Result"),
            "restarts": state.get("Restarts"),
            "exit_status": state.get("ExecMainStatus"),
            "step_log": log,
            "pass": log == ["one:killed", "one:needs-person", "two:ok"]
            and state.get("Restarts") == "1"
            and state.get("Result") == "exit-code"
            and state.get("ExecMainStatus") == "1",
        }
    )
    return rows


def step_probe(argv: list[str]) -> int:
    """A fake phase for the night unit: the first run of 'one' is killed, the second needs a person."""
    directory, name = Path(argv[0]), argv[1]
    log = directory / "steps.log"
    marker = directory / f"{name}-seen"
    with log.open("a", encoding="utf-8") as handle:
        if name == "one" and not marker.exists():
            marker.write_text("x")
            handle.write("one:killed\n")
            handle.flush()
            os.kill(os.getpid(), signal.SIGKILL)
        if name == "one":
            handle.write("one:needs-person\n")
            return 1
        handle.write("two:ok\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path)
    parser.add_argument("--sealed-dir", type=Path, default=None)
    parser.add_argument(
        "--worker", action="store_true", help="(internal) the transient unit's payload"
    )
    parser.add_argument("--crash-after", type=int, default=None)
    parser.add_argument("--max-evaluations", type=int, default=None)
    parser.add_argument("--step-probe", nargs=2, metavar=("DIR", "NAME"), default=None)
    args = parser.parse_args(argv)
    if args.step_probe:
        return step_probe(args.step_probe)
    if args.out is None:
        parser.error("--out is required")
    args.out = args.out.resolve()
    if args.worker:
        return worker(args)
    args.out.mkdir(parents=True, exist_ok=True)
    unit_rows = _check_units(args.out, args.sealed_dir)
    restart_rows = _check_restarts(args.out)
    passed = all(row["systemd_verify"] == "ok" for row in unit_rows) and all(
        row["validate_only"] in {"ok"} or str(row["validate_only"]).startswith("skipped")
        for row in unit_rows
    )
    passed = passed and all(row["pass"] for row in restart_rows)
    report = {
        "schema": "stage31-units-selftest/v1",
        "what": "rendered gate-week units under systemd; fake evaluator; no model, Unity, lock or sealed set",
        "units": unit_rows,
        "restart_semantics": restart_rows,
        "pass": passed,
    }
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    (args.out / "report.json").write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
