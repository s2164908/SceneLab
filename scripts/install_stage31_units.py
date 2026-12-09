#!/usr/bin/env python3
"""Render (and optionally install) the Stage 3.1 gate-week systemd user units, one per phase.

Each unit runs one ``scenelab stage31`` phase against its own output directory and append-only ledger,
so starting it again resumes: a finished cell is skipped and an interrupted evaluation resumes from its
last completed step (``stage31_infra_policy_v1``). A phase is a unit so that a usage limit, a crash or a
reboot costs at most the evaluation in flight.

* ``Restart=on-abnormal``: the unit comes back after a crash or a signal. It does **not** restart after a
  non-zero exit: ``1`` is ATTENTION or an incomplete matrix and ``2`` is invalid input; both wait for a
  person (a third infrastructure failure raises ATTENTION; restarting it would hide it).
* Nothing is started or enabled by this script. Starting a phase is a booked step (the worker is shared;
  the runner holds the one worker lock for its whole matrix).
* The official and rehearsal phases take the sealed sets from ``--sealed-dir`` by name only.

    uv run --frozen python scripts/install_stage31_units.py --dry-run
    uv run --frozen python scripts/install_stage31_units.py --checkout <run worktree> --install
"""

from __future__ import annotations

import argparse
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PUBLIC = "benchmarks/stage31"


@dataclass(frozen=True)
class Phase:
    unit: str
    action: str
    config: str
    budget_usd: float
    tasks: tuple[str, ...]
    extra: tuple[str, ...] = ()
    description: str = ""
    timeout_stop_min: int = 20
    # a unit that runs other phases one after the other (the Fri 6 night unit): their actions, in order
    sequence: tuple[str, ...] = ()
    # a phase that is a repo script, not a `scenelab stage31` subcommand (the RC0 re-count): its arguments
    script: str = ""
    # a step of the night unit only (no unit of its own): its id in `sequence` and its output directory name
    step: str = ""
    out: str = ""


# Budgets are the per-evaluation hard caps of plan section 1 (Haiku US$2, Opus US$5).
PHASES: tuple[Phase, ...] = (
    Phase(
        "scenelab-s31-calibrate",
        "calibrate",
        "haiku-benchmark-v1",
        2.0,
        (f"{PUBLIC}/C.json",),
        description="the nine C tasks under both configurations, memory off",
    ),
    Phase(
        "scenelab-s31-reference",
        "reference",
        "opus-reference-v1",
        5.0,
        (f"{PUBLIC}/C.json",),
        extra=("--attempts 2",),
        description="Opus 5.5 references, at most two attempts per capability",
    ),
    Phase(
        "scenelab-s31-recount",
        "recount",
        "",
        0.0,
        (),
        description=(
            "the RC0 re-count: the nine canonical hand-written references on seeds 11, 22 and 33 through "
            "the production executor and verifier; resumes by (task, seed)"
        ),
        script=(
            "scripts/stage31_reference_run.py --production-verifier --resume --profile episode "
            + " ".join(f"--task-id s31-c{n}" for n in range(1, 10))
            + " --seed 11 --seed 22 --seed 33"
        ),
    ),
    Phase(
        "scenelab-s31-night",
        "night",
        "",
        0.0,
        (),
        description=(
            "Fri 6 night as one detached unit: the Opus references (with their 5 fresh tau launches), "
            "then the Haiku calibration; each step resumes from its own ledger"
        ),
        timeout_stop_min=30,
        sequence=("night-reference", "night-reference-cap3", "calibrate"),
    ),
    Phase(
        "scenelab-s31-rehearse",
        "rehearse",
        "haiku-benchmark-v1",
        2.0,
        (f"{PUBLIC}/C.json", "@SEALED@/R1.json", "@SEALED@/R2.json"),
        description="the 81-cell rehearsal matrix {C, R1, R2}",
    ),
    Phase(
        "scenelab-s31-official",
        "benchmark",
        "haiku-benchmark-v1",
        2.0,
        (f"{PUBLIC}/C.json", "@SEALED@/O1.json", "@SEALED@/O2.json"),
        description="the official 81-cell matrix {C, O1, O2}, from a detached run worktree at the RC tag",
        timeout_stop_min=30,
    ),
    Phase(
        "scenelab-s31-mev",
        "mev",
        "haiku-benchmark-v1",
        2.0,
        (f"{PUBLIC}/MEV.json",),
        extra=("--memory-ledger @STATE@/memory-freeze.jsonl", "--require-complete"),
        description="the paired memory-on / memory-off comparison on MEV",
    ),
)


# The steps of the Opus night (DEC-114). A reference ledger freezes its attempts, so cap 3 (a decided honest failure,
# DEC-90: a second attempt would only spend about US$5) has its own invocation and output directory. The caps are
# in the order of A's live Haiku cost per task on 30 Oct (caps 1, 8, 9, 2, 4: US$0.02-0.06; 5, 6, 7 spent whole
# budgets to K=4), cheapest first, so a stop of the night loses the dearest tasks. Every attempt, its three seed
# evaluations together, is guarded at US$6 on top of the US$5 evaluation cap.
NIGHT_STEPS: tuple[Phase, ...] = (
    Phase(
        "",
        "reference",
        "opus-reference-v1",
        5.0,
        (f"{PUBLIC}/C.json",),
        extra=(
            "--capability 1 --capability 8 --capability 9 --capability 2 --capability 4 "
            "--capability 5 --capability 6 --capability 7 --attempts 2 --attempt-guard-usd 6",
        ),
        step="night-reference",
        out="reference",
    ),
    Phase(
        "",
        "reference",
        "opus-reference-v1",
        5.0,
        (f"{PUBLIC}/C.json",),
        extra=("--capability 3 --attempts 1 --attempt-guard-usd 6",),
        step="night-reference-cap3",
        out="reference-cap3",
    ),
)


def phase_command(phase: Phase, *, uv: str, env_file: Path, runs: Path, sealed: Path) -> str:
    """The one command line of a phase."""
    if phase.script:
        return f"{uv} run --frozen python {phase.script} --out {runs / phase.action}"
    out_dir = runs / (phase.out or phase.action)
    tasks = " ".join(f"--tasks {t.replace('@SEALED@', str(sealed))}" for t in phase.tasks)
    extra = " ".join(e.replace("@STATE@", str(runs)) for e in phase.extra)
    return (
        f"{uv} run --frozen --env-file {env_file} scenelab stage31 {phase.action} "
        + ("" if phase.action == "calibrate" else f"--config {phase.config} ")
        + f"{tasks} --out {out_dir} "
        f"--budget-usd {phase.budget_usd:g}" + (f" {extra}" if extra else "")
    )


def render(
    phase: Phase, *, checkout: Path, uv: str, env_file: Path, runs: Path, sealed: Path
) -> str:
    if phase.sequence:
        by_action = {p.step or p.action: p for p in (*PHASES, *NIGHT_STEPS)}
        steps = " ".join(
            f'"{phase_command(by_action[a], uv=uv, env_file=env_file, runs=runs, sealed=sealed)}"'
            for a in phase.sequence
        )
        # the step runner passes a signal death through, so Restart=on-abnormal still resumes the unit
        command = f"{uv} run --frozen python scripts/stage31_run_steps.py {steps}"
    else:
        command = phase_command(phase, uv=uv, env_file=env_file, runs=runs, sealed=sealed)
    return f"""# Rendered by scripts/install_stage31_units.py. {phase.description}.
# Resumable: start it again after any interruption; the ledger skips finished cells.
[Unit]
Description=SceneLab Stage 3.1 {phase.action}
Documentation=file://{checkout}/docs/stage31/README.md
After=scenelab-x11.service
Wants=scenelab-x11.service
StartLimitIntervalSec=3600
StartLimitBurst=5

[Service]
Type=simple
WorkingDirectory={checkout}
Environment=DISPLAY=:2 XAUTHORITY=%h/.Xauthority
ExecStartPre=/bin/sh -c 'for i in $(seq 60); do xdpyinfo -display :2 >/dev/null 2>&1 && exit 0; sleep 2; done; exit 1'
ExecStart={command}
# Crash or signal: come back and resume. Exit 1 (ATTENTION / incomplete) and 2 (invalid) wait for a person.
Restart=on-abnormal
RestartSec=60
KillMode=mixed
TimeoutStopSec={phase.timeout_stop_min}min
NoNewPrivileges=yes

[Install]
WantedBy=default.target
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--checkout", type=Path, default=REPO)
    parser.add_argument("--uv", default=shutil.which("uv") or str(Path.home() / ".local/bin/uv"))
    parser.add_argument(
        "--env-file", type=Path, default=Path("/home/user/Dev/projects/SceneLab/.env")
    )
    parser.add_argument("--runs", type=Path, default=Path("/data/scenelab-stage31/runs"))
    parser.add_argument("--sealed-dir", type=Path, default=Path("/data/scenelab-stage31/sealed"))
    parser.add_argument("--dest", type=Path, default=Path.home() / ".config" / "systemd" / "user")
    parser.add_argument("--install", action="store_true", help="write the units to --dest")
    parser.add_argument("--dry-run", action="store_true", help="print the units, write nothing")
    args = parser.parse_args(argv)
    if args.install == args.dry_run:
        parser.error("pass exactly one of --install and --dry-run")
    for phase in PHASES:
        text = render(
            phase,
            checkout=args.checkout.resolve(),
            uv=args.uv,
            env_file=args.env_file,
            runs=args.runs,
            sealed=args.sealed_dir,
        )
        name = f"{phase.unit}.service"
        if args.dry_run:
            print(f"--- {name}\n{text}")
            continue
        args.dest.mkdir(parents=True, exist_ok=True)
        target = args.dest / name
        if target.exists() and target.read_text(encoding="utf-8") != text:
            print(f"{target} differs; remove it first (never replaced silently)", file=sys.stderr)
            return 1
        target.write_text(text, encoding="utf-8")
        print(f"wrote {target}")
    if args.install:
        print("units are installed, not enabled or started; run `systemctl --user daemon-reload`")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
