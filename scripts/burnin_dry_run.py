"""Burn-in dry run (S3-B18's "dry run on burn-in ledgers", 07 §5.4 W5): the burn-in campaign's task set, order, config
and schedule from what exists, and a projection of jobs, worker-hours, re-runs, disk, spend and calendar days from the
two smokes' measured times.  No launch, no model call.

    uv run --frozen python scripts/burnin_dry_run.py --records RECORDS.json --out artifacts/burnin-dry-run-2026-10-23
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from scenelab.contracts.v2.campaign import CampaignConfig, CampaignTask, TaskSet
from scenelab.runs_v2 import campaign as h

SEED = 20261004
# 06 §8.4: "6 dev Track G blocks (3 per family) x MA, MA-static, S*-struct and S*, plus 2 of the 4 dev Track R variants
# (05 §8.1) x A, B x 3 and MA-verdict; never D11 or D12."
# 05 §8.1: the dev Track R variants use D3, D6, D7 and D10b in dev scenes; the fixtures exist for three (D3, D6, D10b;
# no D7), and the task set takes two.
R_CHOSEN = (
    "dev-d6-apartment",
    "dev-d10b-apartment",
)  # a proposal: two lintability classes (LINT-geom, EMERGENT)
REPO = Path(__file__).resolve().parents[1]
# E2's side of the Track R firewall (05 §8.4): each dev variant's clean prompt and its compiled GoalSpec (compile r3,
# 23 Oct), drafts until the operator's review
R_DRAFT = "docs/stage3/tasks_e2/track_r_apartment_draft"
R_SLOT = {
    "dev-d3-apartment": "dev-D3",
    "dev-d6-apartment": "dev-D6",
    "dev-d10b-apartment": "dev-D10b",
}

# --- measured inputs (smokes 1 and 2, 23 Oct; the week's log scan) ------------------------------------------------
JOB_S = 152.0  # an in-loop job (build + EditMode + PlayMode), the smokes' p50 (p99 172 s)
SHARED_S = 85.0  # a replay call's staging, build and EditMode
SEED_S = 67.0  # a replay seed's own PlayMode
PRECOMPUTE_S = 175.0
HELD_FACTOR = {
    "model": 1.55,
    "chain": 1.15,
    "replay": 1.05,
}  # lock-held time / worker time, measured per kind
EXEC_TYPICAL = {
    "MA": 4,
    "MA-static": 4,
    "MA-verdict": 4,
    "S*": 4,
    "S*-struct": 4,
    "A": 1,
    "B3": 7,
}  # smokes
EXEC_CAP = {
    "MA": 8,
    "MA-static": 8,
    "MA-verdict": 8,
    "S*": 8,
    "S*-struct": 8,
    "A": 3,
    "B3": 8,
}  # 06 §3
CALLS_TYPICAL = {
    "MA": 15,
    "MA-static": 15,
    "MA-verdict": 15,
    "S*": 30,
    "S*-struct": 30,
    "A": 2,
    "B3": 10,
}
USD_PER_CALL = 0.0055  # smokes: US$0.227 over 67 calls (MA, A, B3, S*)
BYTES_PER_JOB = 51_000_000  # smoke 2
HANG_PER_TEST_LAUNCH = (0.0022, 0.005)  # the week's scan; since 22 Oct 12:00
FLAKE_PER_LAUNCH = 0.0039  # "Scripts have compiler errors": 7 of 1,808 stage 3 launches
OUTAGE_PER_CALL = (
    1 / 80
)  # 1 indeterminate call (APIConnectionError) in 80 across the smokes; very uncertain


def tasks(records: list[dict[str, Any]], r_prompts: dict[str, Path]) -> list[CampaignTask]:
    out = []
    for r in records:
        if not r["id"].startswith("DEV-"):
            continue
        out.append(
            CampaignTask(
                task_id=r["id"],
                track="G",
                family=r["family"],
                robot=r["robot"],
                dev=True,
                goal=f"PENDING/dev_goals/{r['id']}.goal.json",  # compiled from the record, then signed
                catalogue=f"catalogue/{r['family']}/catalogue.json",
                prompt=f"PENDING/dev_prompts/{r['id']}.txt",  # the signed prompt text
            )
        )
    for fid in R_CHOSEN:
        out.append(
            CampaignTask(
                task_id=fid,
                track="R",
                family="apartment_v1",
                robot="jackal",
                dev=True,
                goal=f"{R_DRAFT}/compiled/{R_SLOT[fid]}/goal.json",
                catalogue="fixtures/v2/catalogues/apartment_dev.json",
                prompt=str(r_prompts[fid]),
                seeded_root=f"fixtures/v2/defects/{fid}/seeded_root.json",
            )
        )
    return out


def write_r_prompts(out: Path) -> dict[str, Path]:
    """Each dev Track R variant's clean prompt as the text file a task names."""
    slots = json.loads((REPO / R_DRAFT / "clean_prompts.json").read_text(encoding="utf-8"))["slots"]
    (out / "prompts").mkdir(parents=True, exist_ok=True)
    paths = {}
    for fid in R_CHOSEN:
        paths[fid] = out / "prompts" / f"{fid}.txt"
        paths[fid].write_text(slots[R_SLOT[fid]]["prompt"] + "\n", encoding="utf-8")
    return paths


def slot_projection(slot: h.Slot, typical: bool) -> dict[str, Any]:
    """Worker seconds, lock-held seconds, launches, test launches and model calls of one slot."""
    if slot.kind == "precompute":
        worker, kind, launches, test, calls, jobs = PRECOMPUTE_S, "replay", 3, 2, 0, 1
    elif slot.kind == "derived":
        seeds = 3
        worker, kind = SHARED_S + seeds * SEED_S, "replay"
        launches, test, calls, jobs = seeds + 2, seeds + 1, 0, seeds
    else:
        cell = str(slot.cell)
        execs = (EXEC_TYPICAL if typical else EXEC_CAP)[cell]
        seeds = (
            6 if slot.track == "G" else 3
        )  # burn-in replays as S-full: the four Track G cells carry DVC-heldout
        worker = execs * JOB_S + SHARED_S + seeds * SEED_S
        kind = "chain" if cell in ("A", "B3") else "model"
        launches, test = 3 * execs + seeds + 2, 2 * execs + seeds + 1
        calls = (
            CALLS_TYPICAL[cell]
            if typical
            else {"A": 8, "B3": 18}.get(cell, 45 if cell.startswith("MA") else 60)
        )
        jobs = execs + seeds
    return {
        "worker_s": worker,
        "held_s": worker * HELD_FACTOR[kind],
        "launches": launches,
        "test_launches": test,
        "calls": calls,
        "jobs": jobs,
    }


def p_rerun(p: dict[str, Any], hang: float) -> float:
    ok = (
        (1 - hang) ** p["test_launches"]
        * (1 - FLAKE_PER_LAUNCH) ** p["launches"]
        * (1 - OUTAGE_PER_CALL) ** p["calls"]
    )
    return 1 - ok


def projection(slots: list[h.Slot]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for scenario, typical in (("typical", True), ("cap_bound", False)):
        rows = [(s, slot_projection(s, typical)) for s in slots]
        worker = sum(p["worker_s"] for _, p in rows)
        held = sum(p["held_s"] for _, p in rows)
        jobs = sum(p["jobs"] for _, p in rows)
        calls = sum(p["calls"] for _, p in rows)
        reruns = {}
        for label, hang in (("low", HANG_PER_TEST_LAUNCH[0]), ("high", HANG_PER_TEST_LAUNCH[1])):
            # a failed attempt re-runs the whole slot (geometric); the extra lock-held time counts each re-run in full
            extra = sum(p_rerun(p, hang) / (1 - p_rerun(p, hang)) * p["held_s"] for _, p in rows)
            expected = sum(p_rerun(p, hang) / (1 - p_rerun(p, hang)) for _, p in rows)
            reruns[label] = {
                "expected_reruns": round(expected, 1),
                "extra_held_h": round(extra / 3600, 1),
            }
        by_cell: dict[str, dict[str, float]] = {}
        for s, p in rows:
            key = s.arm or (s.cell if s.kind == "run" else s.kind)
            cell = by_cell.setdefault(
                str(key), {"slots": 0, "jobs": 0, "held_h": 0.0, "p_rerun": 0.0}
            )
            cell["slots"] += 1
            cell["jobs"] += p["jobs"]
            cell["held_h"] = round(cell["held_h"] + p["held_s"] / 3600, 2)
            cell["p_rerun"] = round(p_rerun(p, HANG_PER_TEST_LAUNCH[1]), 3)
        out[scenario] = {
            "slots": len(rows),
            "jobs": jobs,
            "worker_h": round(worker / 3600, 1),
            "lock_held_h": round(held / 3600, 1),
            "model_calls": calls,
            "usd": round(calls * USD_PER_CALL, 2),
            "disk_gb": round(jobs * BYTES_PER_JOB / 1e9, 1),
            "reruns": reruns,
            "by_cell": by_cell,
            "calendar_days": {
                f"{int(share * 100)}%_of_the_worker": round(
                    (held + reruns["high"]["extra_held_h"] * 3600) / 3600 / (24 * share), 1
                )
                for share in (0.5, 0.9)
            },
        }
    out["harness_projected_jobs"] = h.projected_jobs(slots)
    return out


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument(
        "--records",
        type=Path,
        required=True,
        help="RA's template records (the DEV-* ones are used)",
    )
    parser.add_argument("--out", type=Path, required=True, help="where the dry run's files go")
    args = parser.parse_args(argv)
    records = json.loads(args.records.read_text(encoding="utf-8"))["records"]
    task_set = TaskSet(tasks=tasks(records, write_r_prompts(args.out)))
    the_order = h.build_order(task_set.tasks, seed=SEED, burn_in=True)
    config = CampaignConfig.model_validate(
        {
            "campaign_id": "burnin-s1",
            "mode": "burn-in",
            "task_set": str(args.out / "task_set.json"),
            "order": str(args.out / "order.json"),
            "design_size": "burn-in",
            "caps": {"job_timeout_s": 230.0, "in_loop_wall_s": 6000.0},
            "expected_models": ["claude-haiku-5-5"],
        }
    )
    slots = h.build_schedule(config, the_order, task_set)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "task_set.json").write_text(
        task_set.model_dump_json(indent=1) + "\n", encoding="utf-8"
    )
    (args.out / "order.json").write_text(
        the_order.model_dump_json(indent=1) + "\n", encoding="utf-8"
    )
    (args.out / "config.json").write_text(config.model_dump_json(indent=1) + "\n", encoding="utf-8")
    (args.out / "schedule.json").write_text(
        json.dumps([s.model_dump(mode="json") for s in slots], indent=1) + "\n", encoding="utf-8"
    )
    result = {
        "schedule_sha256": h.schedule_sha256(slots),
        "slots_by_kind": {
            k: sum(1 for s in slots if s.kind == k) for k in ("precompute", "run", "derived")
        },
        "assumptions": {
            "job_s": JOB_S,
            "replay_shared_s": SHARED_S,
            "replay_seed_s": SEED_S,
            "precompute_s": PRECOMPUTE_S,
            "held_factor": HELD_FACTOR,
            "executions_typical": EXEC_TYPICAL,
            "executions_cap": EXEC_CAP,
            "calls_typical": CALLS_TYPICAL,
            "usd_per_call": USD_PER_CALL,
            "bytes_per_job": BYTES_PER_JOB,
            "hang_per_test_launch": HANG_PER_TEST_LAUNCH,
            "flake_per_launch": FLAKE_PER_LAUNCH,
            "outage_per_call": OUTAGE_PER_CALL,
        },
        **projection(slots),
    }
    (args.out / "projection.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("slots_by_kind", "harness_projected_jobs")}, indent=1))
    for scenario in ("typical", "cap_bound"):
        r = result[scenario]
        print(
            scenario,
            {
                k: r[k]
                for k in (
                    "slots",
                    "jobs",
                    "worker_h",
                    "lock_held_h",
                    "model_calls",
                    "usd",
                    "disk_gb",
                    "reruns",
                    "calendar_days",
                )
            },
        )


if __name__ == "__main__":
    main()
