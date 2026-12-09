"""``probe_x4_kill_restart``: X4 re-checked under the campaign daemon and the v2 harness (stage 3 S3-B07, G1b).

Stage 2 met X4 live on 2026-10-14 (``artifacts/ws2-real-checks/``): only the lease owner writes the active run after a
kill and a restart. Stage 2's runs had database leases and fencing tokens; a ``campaign-v2`` run has none. Its owner is
the one ``campaign-v2 run`` process that holds the campaign's owner lock (``runs_v2.campaign.campaign_owner``, a
``flock`` the kernel releases however the owner dies), and what it writes is the ledger and its attempt's run
directory. The probe re-checks X4 in those terms, through the daemon, on the real editor, with a probe campaign of its
own (precompute slots of dev Track R tasks: Unity jobs, no model call, no spend):

* **P1 live owner.** While a chunk's attempt is live (its run directory has no ledger row yet, and its editor runs), a
  second ``campaign-v2 run`` on the same campaign is refused (``CampaignBusy``, exit 2) and changes nothing: the live
  run directory stays in ``runs/``, ``aborted/`` and the ledger's rows are unchanged.
* **P2 chunk killed.** The chunk's process group (the daemon's child) is killed with SIGKILL while its editor runs. The
  launch guard stops the editor; the next chunk records the attempt as ``worker_fault`` with its evidence moved to
  ``aborted/``, and runs the slot again under a new run; nothing writes the dead attempt's directory afterwards.
* **P3 daemon killed and restarted.** ``systemctl --user kill --signal=SIGKILL`` kills the daemon's whole unit during
  a chunk. No editor survives, systemd restarts the unit, its start-up recovery journals the interrupted chunk, and the
  next chunk recovers and re-runs the attempt as in P2.

The evaluation functions take snapshots and return verdicts, so they are tested offline; the script
``scripts/probe_x4_kill_restart.py`` takes the snapshots on the worker. The probe kills chunks and restarts the daemon,
so it never runs inside the G1b soak's window (its interrupted chunk and restart gap would fail the soak's criteria
and dilute its duty factor): it runs at the daemon's rehearsal, with the worker booked
(``docs/stage3/g1b_soak_runbook.md``).
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.v2.campaign import CampaignConfig, CampaignOrder, OrderBlock, TaskSet

DEFINITION: Final = Path("deploy") / "x4-probe"
# Dev Track R tasks with stored fixtures; a precompute-only block (no cells) runs the seeded root once: a real Unity
# job (build, EditMode, PlayMode seed 0) with no model call. P1, P2 and P3 each need a live attempt; the fourth is a
# margin.
TASKS: Final = ("dev-d15-apartment", "dev-d3-apartment", "dev-d6-apartment", "dev-d10b-apartment")
REFUSED: Final = "owned by another campaign-v2 run"


def task_set() -> TaskSet:
    return TaskSet.model_validate(
        {
            "tasks": [
                {
                    "task_id": f"x4-{task}",
                    "track": "R",
                    "family": "apartment_v1",
                    "robot": "jackal",
                    "dev": True,
                    "goal": "fixtures/v2/goals/apartment_canonical.json",
                    "catalogue": "fixtures/v2/catalogues/apartment_dev.json",
                    "seeded_root": f"fixtures/v2/defects/{task}/seeded_root.json",
                }
                for task in TASKS
            ]
        }
    )


def order() -> CampaignOrder:
    return CampaignOrder(
        seed=4,
        blocks=[
            OrderBlock(block_id=f"R{k:02d}-x4", track="R", task_id=f"x4-{task}", cells=[])
            for k, task in enumerate(TASKS)
        ],
    )


def config() -> CampaignConfig:
    return CampaignConfig.model_validate(
        {
            "campaign_id": "x4-probe",
            "mode": "burn-in",
            "task_set": (DEFINITION / "task_set.json").as_posix(),
            "order": (DEFINITION / "order.json").as_posix(),
            "design_size": "burn-in",
            "caps": {"job_timeout_s": 230.0, "in_loop_wall_s": 6000.0},
        }
    )


def write_definition(root: Path) -> list[Path]:
    out = root / DEFINITION
    out.mkdir(parents=True, exist_ok=True)
    files = {
        "task_set.json": task_set().model_dump_json(indent=1) + "\n",
        "order.json": order().model_dump_json(indent=1) + "\n",
        "config.json": config().model_dump_json(indent=1) + "\n",
    }
    for name, text in files.items():
        (out / name).write_text(text, encoding="utf-8", newline="\n")
    return [out / n for n in files]


def probe_campaign(campaign_id: str, checkout: str, env_file: str, out: str) -> dict[str, Any]:
    """The probe's daemon campaign: the v2 harness on the probe definition, one slot per chunk, no window."""
    return {
        "campaign_id": campaign_id,
        "harness": "v2",
        "checkout": checkout,
        "env_file": env_file,
        "lane": "s3-ops",
        "chunk_runs": 1,
        "benchmark_args": ["--config", (DEFINITION / "config.json").as_posix(), "--out", out],
    }


# --- snapshots -----------------------------------------------------------------------------------------------------
def ledger_rows(raw: Path) -> list[dict[str, Any]]:
    path = raw / "ledger.jsonl"
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines() if path.is_file() else []:
        if line.strip():
            rows.append(json.loads(line))
    return rows


def live_attempts(raw: Path) -> list[str]:
    """Run directories with their slot marker and no ledger row: the attempts in progress (or left by a dead owner)."""
    named = {str(r.get("run_id")) for r in ledger_rows(raw)}
    runs = raw / "runs"
    return sorted(
        d.name
        for d in (runs.iterdir() if runs.is_dir() else [])
        if (d / "slot.json").is_file() and d.name not in named
    )


def fingerprint(directory: Path) -> list[tuple[str, int, int]]:
    """Each file under ``directory``: its path, size and modification time (a write by anyone changes it)."""
    if not directory.is_dir():
        return []
    return sorted(
        (p.relative_to(directory).as_posix(), p.stat().st_size, p.stat().st_mtime_ns)
        for p in directory.rglob("*")
        if p.is_file()
    )


def snapshot(raw: Path, run_id: str) -> dict[str, Any]:
    return {
        "run_in_runs": (raw / "runs" / run_id).is_dir(),
        "run_in_aborted": (raw / "aborted" / run_id).is_dir(),
        "aborted": sorted(d.name for d in (raw / "aborted").iterdir())
        if (raw / "aborted").is_dir()
        else [],
        "rows": [
            {k: r.get(k) for k in ("type", "slot", "run_id", "status", "reason")}
            for r in ledger_rows(raw)
        ],
        "aborted_fingerprint": fingerprint(raw / "aborted" / run_id),
    }


# --- verdicts ------------------------------------------------------------------------------------------------------
def evaluate_live_owner(
    run_id: str,
    before: Mapping[str, Any],
    after: Mapping[str, Any],
    second_rc: int,
    second_output: str,
    editors_before: Sequence[str],
) -> dict[str, Any]:
    """P1: a second ``campaign-v2 run`` on a live campaign is refused and changes nothing the owner owns."""
    checks = {
        "attempt_live_with_its_editor": bool(before.get("run_in_runs")) and bool(editors_before),
        "second_run_refused": second_rc == 2 and REFUSED in second_output,
        "live_run_left_in_runs": bool(after.get("run_in_runs")) and not after.get("run_in_aborted"),
        "aborted_unchanged": after.get("aborted") == before.get("aborted"),
        "no_row_for_the_live_run": not any(
            r.get("run_id") == run_id for r in after.get("rows", [])
        ),
    }
    return {"probe": "P1 live owner", "run_id": run_id, **checks, "pass": all(checks.values())}


def evaluate_recovery(
    name: str,
    *,
    killed_run_id: str,
    slot: str,
    editors_after: Sequence[str],
    at_recovery: Mapping[str, Any],
    later: Mapping[str, Any],
    journal_events: Sequence[str] = (),
    need_event: str | None = None,
) -> dict[str, Any]:
    """P2 and P3: no editor survives, the next chunk records the attempt as ``worker_fault`` and moves its evidence to
    ``aborted/``, nothing writes it afterwards, and the slot runs again under a new run."""
    rows = later.get("rows", [])
    fault = [
        r
        for r in rows
        if r.get("run_id") == killed_run_id
        and r.get("status") == "infra_failed"
        and r.get("reason") == "worker_fault"
    ]
    rerun = [
        r
        for r in rows
        if r.get("slot") == slot
        and r.get("status") == "completed"
        and r.get("run_id") != killed_run_id
    ]
    checks = {
        "no_editor_survived": not editors_after,
        "recorded_as_worker_fault": len(fault) == 1,
        "evidence_moved_to_aborted": bool(at_recovery.get("run_in_aborted"))
        and not at_recovery.get("run_in_runs"),
        "no_write_after_recovery": at_recovery.get("aborted_fingerprint")
        == later.get("aborted_fingerprint"),
        "slot_reran_under_a_new_run": bool(rerun),
    }
    if need_event is not None:
        checks[f"daemon_journalled_{need_event}"] = need_event in journal_events
    return {
        "probe": name,
        "killed_run_id": killed_run_id,
        "rerun_run_id": rerun[0].get("run_id") if rerun else None,
        **checks,
        "pass": all(checks.values()),
    }


def verdict(probes: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """``probe_x4_kill_restart`` passes when every probe passed: only the owner wrote the active run."""
    return {
        "check": "probe_x4_kill_restart (S3-B07): only the owner writes the active run after kill and restart, under "
        "the campaign daemon and the v2 harness",
        "probes": list(probes),
        "pass": bool(probes) and all(p.get("pass") for p in probes),
    }
