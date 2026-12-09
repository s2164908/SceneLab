"""The G1b night soak (Mon 9 Nov 2026, 07 §5.2 G1b, S3-B06): its campaign definition, and the pre-flight that enables it.

``build`` (re)writes the soak's definition in ``deploy/soak/g1b-2026-11-09/``: a campaign-v2 burn-in campaign on dev
tasks only (the task set, the order, the config), the daemon's campaign file (``"enabled": false``) and the projection
at the measured job times. ``preflight`` runs the checks the manager runs after the operator's 18:30 reboot, read-only;
with ``--enable`` and every check passing, it puts the campaign, enabled, in the daemon's campaign directory, where the
running daemon starts its first chunk inside the window (19:00). See ``docs/stage3/g1b_soak_runbook.md``.

    uv run --frozen python scripts/g1b_soak.py build
    uv run --frozen python scripts/g1b_soak.py preflight
    uv run --frozen python scripts/g1b_soak.py preflight --enable
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.v2.campaign import (
    DISK_FLOOR_BYTES,
    LOAD_WATCHDOG_S,
    CampaignConfig,
    CampaignOrder,
    CampaignTask,
    OrderBlock,
    TaskSet,
)
from scenelab.ops.daemon import Campaign, completed_campaigns
from scenelab.ops.worker_lock import lock_is_free, queued_elsewhere, state_dir
from scenelab.runs_v2 import campaign as h

REPO: Final = Path(__file__).resolve().parents[1]
SOAK_ID: Final = "g1b-soak-2026-11-09"
DEFINITION: Final = Path("deploy") / "soak" / "g1b-2026-11-09"
CHECKOUT: Final = Path(
    "/home/user/Dev/projects/SceneLab"
)  # the operator's main checkout, which the units run
OUT: Final = Path("/data/scenelab-evidence/g1b-soak-2026-11-09/raw")
LANE: Final = "s3-soak"
DISPLAY: Final = ":2"
# 8 h of chunk starts, 19:00 to 03:00 (the window's end less its margin); the chunk running at 03:00 ends by about 03:30
WINDOW: Final = {"start": "19:00", "end": "03:30", "margin_min": 30}
PAIRS: Final = 7  # Track R and Track G blocks: about 11 h of work, so the queue never empties inside the window
# The measured inputs (smokes 1 to 3, 23 Oct; the Study 1 burn-in plan's projection): an in-loop job, a replay call's
# shared part and each seed's PlayMode, a precompute; the lock held per worker second by kind; typical executions and
# calls per cell; the spend per call and the evidence bytes per job
JOB_S: Final = 152.0
SHARED_S: Final = 85.0
SEED_S: Final = 67.0
PRECOMPUTE_S: Final = 175.0
HELD: Final = {"model": 1.55, "chain": 1.15, "replay": 1.05}
EXECUTIONS: Final = {"A": 1, "B3": 7, "MA-verdict": 4, "MA": 4}
CALLS: Final = {"A": 2, "B3": 10, "MA-verdict": 15, "MA": 15}
USD_PER_CALL: Final = 0.0055
BYTES_PER_JOB: Final = 51_000_000
PROMPT_G: Final = (
    "An apartment with a hall, a living room, a kitchen and a store room. A Jackal robot drives from the hall to its "
    "goal in the living room while a cleaning cart moves along the hall; the doors stay open, the sun lights the "
    "rooms through the west window, and the robot must never touch furniture, walls or the cart.\n"
)  # burn-in smoke 2's dev Track G prompt
SERVICES_ACTIVE: Final = (
    "scenelab-x11.service",
    "scenelab-campaign.service",
    "scenelab-thermal.service",
)
UNITY_UNITS: Final = ("scenelab-campaign.service", "scenelab-integrity.service")
LOGIND_DROP_IN: Final = Path("/etc/systemd/logind.conf.d/90-scenelab-unattended.conf")
LOGIND_IGNORED: Final = ("HandleLidSwitch", "HandleLidSwitchExternalPower", "IdleAction")
SLEEP_TARGETS: Final = (
    "sleep.target",
    "suspend.target",
    "hibernate.target",
    "hybrid-sleep.target",
    "suspend-then-hibernate.target",
)
RUNTIME_LOCK: Final = Path(
    "config/runtime.lock.json"
)  # what the morning's integrity report verifies by default


# --- the definition ------------------------------------------------------------------------------------------------
def task_set() -> TaskSet:
    common = {
        "family": "apartment_v1",
        "robot": "jackal",
        "dev": True,
        "goal": "fixtures/v2/goals/apartment_canonical.json",
        "catalogue": "fixtures/v2/catalogues/apartment_dev.json",
    }
    return TaskSet(
        tasks=[
            CampaignTask(
                task_id="soak-r-d15",
                track="R",
                seeded_root="fixtures/v2/defects/dev-d15-apartment/seeded_root.json",
                **common,  # type: ignore[arg-type]
            ),
            CampaignTask(
                task_id="soak-g-apartment",
                track="G",
                prompt=(DEFINITION / "prompt-g.txt").as_posix(),
                **common,  # type: ignore[arg-type]
            ),
        ]
    )


def order() -> CampaignOrder:
    """Track R blocks (A, B x 3, MA-verdict: burn-in's cells; a precompute, and B(k = 1) after B x 3) alternating with
    Track G blocks (MA: the capture and the vision critic, six replays; MA-1shot after it), the same two dev tasks
    throughout, so job times stay comparable through the night (the p90 drift criterion)."""
    blocks: list[OrderBlock] = []
    for k in range(PAIRS):
        blocks.append(
            OrderBlock(
                block_id=f"R{k:02d}-soak",
                track="R",
                task_id="soak-r-d15",
                cells=["A", "B3", "MA-verdict"],
            )
        )
        blocks.append(
            OrderBlock(
                block_id=f"G{k:02d}-soak",
                track="G",
                task_id="soak-g-apartment",
                super_block=k,
                cells=["MA"],
            )
        )
    return CampaignOrder(seed=20261109, blocks=blocks)


def config() -> CampaignConfig:
    return CampaignConfig(
        campaign_id=SOAK_ID,
        mode="burn-in",  # development tasks only; burn-in runs build the shader cache's entries (--shader-cache auto)
        task_set=(DEFINITION / "task_set.json").as_posix(),
        order=(DEFINITION / "order.json").as_posix(),
        design_size="burn-in",
        caps={"job_timeout_s": 230.0, "in_loop_wall_s": 6000.0},  # type: ignore[arg-type]
        expected_models=["claude-haiku-5-5"],
    )


def daemon_campaign(enabled: bool = False) -> dict[str, Any]:
    return {
        "campaign_id": SOAK_ID,
        "harness": "v2",  # campaign-v2 run: the daemon's held lock, pid-tokened QUEUE lines, exit 3 = ATTENTION
        "checkout": str(CHECKOUT),
        "env_file": str(CHECKOUT / ".env"),
        "benchmark_args": ["--config", (DEFINITION / "config.json").as_posix(), "--out", str(OUT)],
        "chunk_runs": 1,
        "lane": LANE,
        "display": DISPLAY,
        "window": dict(WINDOW),
        "enabled": enabled,
    }


def projection(slots: Sequence[h.Slot]) -> dict[str, Any]:
    """Lock-held hours, jobs, calls, spend and bytes at the measured times, typical execution counts."""
    held = jobs = calls = 0.0
    stored: set[str] = set()
    for s in slots:
        if s.kind == "precompute":
            first = (
                s.task_id not in stored
            )  # the store keeps a task's root: later precomputes execute nothing
            stored.add(s.task_id)
            held += PRECOMPUTE_S * HELD["replay"] if first else 5.0
            jobs += 1 if first else 0
        elif s.kind == "derived":
            held += (SHARED_S + 3 * SEED_S) * HELD["replay"]
            jobs += 3
        else:
            cell = str(s.cell)
            seeds = (
                6 if s.track == "G" else 3
            )  # burn-in replays as S-full: Track G carries DVC-heldout
            worker = EXECUTIONS[cell] * JOB_S + SHARED_S + seeds * SEED_S
            held += worker * HELD["chain" if cell in ("A", "B3") else "model"]
            jobs += EXECUTIONS[cell] + seeds
            calls += CALLS[cell]
    window_h = 8.0
    return {
        "slots": len(slots),
        "work_h": round(held / 3600, 2),
        "window_h": window_h,
        "queue_outlasts_window": held / 3600 >= 1.2 * window_h,
        "jobs": int(jobs),
        "model_calls_all_slots": int(calls),
        "usd_all_slots": round(calls * USD_PER_CALL, 2),
        "usd_in_window": round(calls * USD_PER_CALL * min(1.0, window_h * 3600 / held), 2),
        "evidence_gb_all_slots": round(jobs * BYTES_PER_JOB / 1e9, 1),
        "inputs": "smokes 1 to 3 (23 Oct): job 152 s, replay shared 85 s + 67 s a seed, precompute 175 s; held "
        "1.55 (model), 1.15 (A, B x 3), 1.05 (replay); US$0.0055 a call; 51 MB a job",
    }


def build(root: Path = REPO) -> dict[str, Any]:
    out = root / DEFINITION
    out.mkdir(parents=True, exist_ok=True)
    tasks, the_order, the_config = task_set(), order(), config()
    slots = h.build_schedule(the_config, the_order, tasks)
    files = {
        "prompt-g.txt": PROMPT_G,
        "task_set.json": tasks.model_dump_json(indent=1) + "\n",
        "order.json": the_order.model_dump_json(indent=1) + "\n",
        "config.json": the_config.model_dump_json(indent=1) + "\n",
        "campaign.json": json.dumps(daemon_campaign(enabled=False), indent=1) + "\n",
        "projection.json": json.dumps(
            {"schedule_sha256": h.schedule_sha256(slots), **projection(slots)}, indent=1
        )
        + "\n",
    }
    for name, text in files.items():
        (out / name).write_text(text, encoding="utf-8", newline="\n")
    return json.loads(files["projection.json"])


# --- the pre-flight ------------------------------------------------------------------------------------------------
Runner = Callable[[Sequence[str]], tuple[int, str]]


def _run(argv: Sequence[str]) -> tuple[int, str]:
    from scenelab.ops.integrity import run_command

    return run_command(argv)


def _worker_checks(root: Path) -> dict[str, Any]:
    """The integrity report's own runtime-lock and orphan checks, under a fair turn on the worker lock."""
    from scenelab.ops.integrity import IntegrityOptions
    from scenelab.ops.integrity import _worker_checks as checks

    now = datetime.now().astimezone()
    return checks(
        IntegrityOptions(
            since=now, until=now, lane=LANE, runtime_lock=root / RUNTIME_LOCK, lock_timeout_s=600.0
        )
    )


@dataclass
class Env:
    """Where the pre-flight looks: injectable, so its tests never touch the worker."""

    run: Runner = _run
    home: Path = field(default_factory=Path.home)
    state: Path = field(default_factory=state_dir)  # ~/.local/state/scenelab
    data: Path = Path("/data")
    disk_free: Callable[[Path], int] = lambda p: shutil.disk_usage(p).free
    worker_checks: Callable[[Path], dict[str, Any]] = _worker_checks
    boot_time: Callable[[], float] | None = None
    uv: str = field(
        default_factory=lambda: shutil.which("uv") or str(Path.home() / ".local/bin/uv")
    )
    checkout: Path = CHECKOUT
    logind_drop_in: Path = LOGIND_DROP_IN
    out: Path = OUT

    @property
    def daemon(self) -> Path:
        return self.state / "daemon"


def _installer() -> Any:
    spec = importlib.util.spec_from_file_location(
        "install_worker_units", REPO / "scripts" / "install_worker_units.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _boot_time() -> float:
    for line in Path("/proc/stat").read_text(encoding="utf-8").splitlines():
        if line.startswith("btime "):
            return float(line.split()[1])
    return 0.0


Check = tuple[str, bool, str]


def check_checkout(root: Path, env: Env) -> Check:
    problems = []
    if root.resolve() != env.checkout:
        problems.append(f"run from {env.checkout}, the units' checkout, not {root}")
    if "build" not in LOAD_WATCHDOG_S:
        problems.append("the harness has no build watchdog: merge train (e) first")
    missing = [
        n
        for n in ("config.json", "order.json", "task_set.json", "campaign.json", "prompt-g.txt")
        if not (root / DEFINITION / n).is_file()
    ]
    if missing:
        problems.append(f"the soak definition lacks {missing}")
    return "checkout", not problems, "; ".join(problems) or f"{root}, build watchdog in the harness"


def check_harness(root: Path) -> Check:
    from scenelab.runs_v2.campaign_runners import worker_runners

    try:
        tasks, the_order, the_config = task_set(), order(), config()
        slots = h.build_schedule(the_config, the_order, tasks)
        runners = worker_runners(the_config, tasks, root, OUT)
    except (OSError, ValueError) as exc:
        return "harness", False, f"the soak's schedule does not build: {exc}"
    missing = sorted({s.key.split("/")[-1] for s in slots if runners.for_slot(s) is None})
    if missing:
        return "harness", False, f"no runner for {missing}"
    return "harness", True, f"{len(slots)} slots, every one with its runner"


def check_units(root: Path, env: Env) -> Check:
    installer = _installer()
    dest = env.home / ".config" / "systemd" / "user"
    problems = []
    for name in installer.UNITS:
        target = dest / name
        if not target.is_file():
            problems.append(f"{name} not installed")
        elif target.read_text(encoding="utf-8") != installer.render(name, root, env.uv):
            problems.append(f"{name} differs from deploy/systemd (install_worker_units.py --force)")
    for name in installer.ENABLE:
        rc, out = env.run(["systemctl", "--user", "is-enabled", name])
        if out.strip() != "enabled":
            problems.append(f"{name} is {out.strip() or rc}, not enabled")
    for name in SERVICES_ACTIVE:
        rc, out = env.run(["systemctl", "--user", "is-active", name])
        if out.strip() != "active":
            problems.append(f"{name} is {out.strip() or rc}, not active")
    return (
        "units",
        not problems,
        "; ".join(problems) or "installed, current, enabled; x11, daemon, thermal active",
    )


def check_xauthority(env: Env) -> Check:
    want = f"XAUTHORITY={env.home}/.Xauthority"
    problems = []
    for unit in UNITY_UNITS:
        _, out = env.run(["systemctl", "--user", "show", "-p", "Environment", "--value", unit])
        if want not in out.split():
            problems.append(f"{unit}'s environment lacks {want}")
    return "xauthority", not problems, "; ".join(problems) or f"{want} in {', '.join(UNITY_UNITS)}"


def check_logind(env: Env) -> Check:
    problems = []
    if not env.logind_drop_in.is_file():
        problems.append(f"{env.logind_drop_in} is missing")
    else:
        boot = (env.boot_time or _boot_time)()
        if boot < env.logind_drop_in.stat().st_mtime:
            problems.append("the machine has not booted since the drop-in was written")
    for prop in LOGIND_IGNORED:
        _, out = env.run(
            [
                "busctl",
                "get-property",
                "org.freedesktop.login1",
                "/org/freedesktop/login1",
                "org.freedesktop.login1.Manager",
                prop,
            ]
        )
        if out.strip() != 's "ignore"':
            problems.append(f"logind {prop} is {out.strip()!r}, not ignore")
    _, out = env.run(["systemctl", "is-enabled", *SLEEP_TARGETS])
    states = out.split()
    if states != ["masked"] * len(SLEEP_TARGETS):
        problems.append(
            f"sleep targets {dict(zip(SLEEP_TARGETS, states, strict=False))}, not all masked"
        )
    return (
        "logind",
        not problems,
        "; ".join(problems) or "drop-in in effect since boot; lid and idle ignored; sleep masked",
    )


def check_gpu_display(env: Env) -> Check:
    problems = []
    rc, out = env.run(["nvidia-smi", "-L"])
    if rc != 0 or "GPU 0" not in out:
        problems.append(f"nvidia-smi -L: rc {rc}, {out.strip()[:120]!r}")
    rc, out = env.run(
        ["env", f"XAUTHORITY={env.home}/.Xauthority", "xdpyinfo", "-display", DISPLAY]
    )
    if rc != 0:
        problems.append(
            f"display {DISPLAY} does not answer with the home cookie: {out.strip()[:120]!r}"
        )
    return "gpu_display", not problems, "; ".join(problems) or f"a GPU; {DISPLAY} answers"


def check_disk(env: Env, need_bytes: int) -> Check:
    free = env.disk_free(env.data)
    floor = DISK_FLOOR_BYTES + need_bytes
    ok = free >= floor
    return (
        "disk",
        ok,
        f"{free / 1e9:.0f} GB free on {env.data}; the floor plus the soak's evidence is {floor / 1e9:.0f} GB",
    )


def check_queue(env: Env) -> Check:
    open_lines = queued_elsewhere(LANE, root=env.state)
    free = lock_is_free(root=env.state)
    problems = [f"an open QUEUE line: {line}" for line in open_lines]
    if not free:
        problems.append("the worker lock is held")
    return (
        "queue",
        not problems,
        "; ".join(problems) or "no open QUEUE line; the worker lock is free",
    )


def check_daemon(env: Env) -> Check:
    problems = []
    for name in ("PAUSE", "ATTENTION"):
        if (env.daemon / name).exists():
            problems.append(f"{env.daemon / name} exists")
    if (env.daemon / "paused" / SOAK_ID).exists():
        problems.append(f"the soak is paused ({env.daemon / 'paused' / SOAK_ID})")
    journal = env.daemon / "journal.jsonl"
    records = (
        [
            json.loads(line)
            for line in journal.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if journal.is_file()
        else []
    )
    done = completed_campaigns(records)
    for path in sorted((env.daemon / "campaigns").glob("*.json")):
        try:
            other = Campaign.from_json(json.loads(path.read_text(encoding="utf-8")), source=path)
        except (ValueError, json.JSONDecodeError) as exc:
            problems.append(f"{path.name} does not load: {exc}")
            continue
        if other.campaign_id != SOAK_ID and other.enabled and other.campaign_id not in done:
            problems.append(
                f"{path.name} is enabled and unfinished: the soak would share the worker"
            )
    if (env.out / "ledger.jsonl").exists():
        problems.append(f"{env.out}/ledger.jsonl exists: an earlier soak's ledger")
    return (
        "daemon",
        not problems,
        "; ".join(problems) or "no PAUSE or ATTENTION; no other campaign enabled; a fresh --out",
    )


def check_worker(root: Path, env: Env) -> Check:
    result = env.worker_checks(root)
    lock, orphans = result["runtime_lock"], result["orphans"]
    ok = lock.get("verdict") == "pass" and orphans.get("verdict") == "pass"
    return (
        "worker",
        ok,
        f"runtime lock {lock.get('verdict')} {lock.get('reason', '')}; orphaned Unity {orphans.get('verdict')}",
    )


def preflight(root: Path = REPO, env: Env | None = None) -> list[Check]:
    env = env or Env()
    need = int(
        projection(h.build_schedule(config(), order(), task_set()))["evidence_gb_all_slots"] * 1e9
    )
    return [
        check_checkout(root, env),
        check_harness(root),
        check_units(root, env),
        check_xauthority(env),
        check_logind(env),
        check_gpu_display(env),
        check_disk(env, need),
        check_queue(env),
        check_daemon(env),
        check_worker(root, env),
    ]


def enable(root: Path = REPO, env: Env | None = None, force: bool = False) -> Path:
    """The campaign, enabled, in the daemon's directory; the running daemon starts it inside its window."""
    env = env or Env()
    target = env.daemon / "campaigns" / f"{SOAK_ID}.json"
    committed = json.loads((root / DEFINITION / "campaign.json").read_text(encoding="utf-8"))
    doc = {**committed, "enabled": True}
    Campaign.from_json(doc)  # the daemon's own validation
    if target.exists() and not force:
        raise FileExistsError(f"{target} exists (pass --force to replace it)")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("build", help="(re)write the soak's definition and projection")
    pre = sub.add_parser("preflight", help="the checks after the reboot")
    pre.add_argument(
        "--enable", action="store_true", help="enable the campaign when every check passes"
    )
    pre.add_argument(
        "--force", action="store_true", help="with --enable: replace an existing campaign file"
    )
    args = parser.parse_args(argv)
    if args.action == "build":
        print(json.dumps(build(), indent=1))
        return 0
    results = preflight()
    failed = [name for name, ok, _ in results if not ok]
    print(json.dumps([{"check": n, "ok": ok, "detail": d} for n, ok, d in results], indent=1))
    if failed:
        print(json.dumps({"enabled": False, "failed": failed}))
        return 1
    if args.enable:
        print(json.dumps({"enabled": True, "campaign": str(enable(force=args.force))}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
