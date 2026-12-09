#!/usr/bin/env python3
"""c04/C/11 execution 3 (s31-4daea7a580b2b69bb719): the two re-launches on the unpatched stage31-rc3 template.

Writes c04-exec3-relaunch-diag.json next to this script (written once; an existing file must be byte-identical).
Read-only on every input.  Verdicts are recomputed with the counted run's verifier
(scenelab.stage31.verifier.make_verifier) and the pass rule of scenelab.stage31.select.candidate_passed, exactly as
the redress work's verdict.py and Video Lane's replay_v3 do.

Run it with the redress-rc3 worktree's interpreter, from that worktree (its src/ is the stage31-rc3 harness; the
script checks that src/ and scripts/unity_v3_suite.py are unchanged from the tag):

    cd ~/Dev/projects/SceneLab-isarc27-redress-rc3 && \
      .venv/bin/python /mnt/cold/scenelab-isarc27/redress/work-v1/c04-exec3-relaunch-diag.py
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "c04-exec3-relaunch-diag.json"
RUN_ID = "s31-4daea7a580b2b69bb719"
CELL = "c04/C/11"
EXEC_INDEX = 3
ARCHIVE = Path("/data/scenelab-stage31/runs/benchmark/runs") / RUN_ID
BASE_TAG = "stage31-rc3"
BASE_WORKTREE = Path("/home/user/Dev/projects/SceneLab-isarc27-rc3-base")
RUN_SCRIPT = HERE / "run-phase1b.sh"
RUN_LOG = HERE / "logs" / "phase1-run2.log"
# (label in the run script/log, the launch before it in the log: its end is this launch's start)
LAUNCHES = (("c4-pfx3-basea", "c4-pfx3"), ("c4-pfx3-baseb", "c5-r1x0"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


def log_ends() -> dict[str, str]:
    ends: dict[str, str] = {}
    for line in RUN_LOG.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[1] == "rc=0":
            ends[parts[0]] = parts[2]
    return ends


def differing_paths(a: object, b: object, prefix: str = "") -> list[str]:
    if isinstance(a, dict) and isinstance(b, dict):
        out: list[str] = []
        for key in sorted(set(a) | set(b)):
            out += differing_paths(a.get(key), b.get(key), f"{prefix}/{key}")
        return out
    return [] if a == b else [prefix or "/"]


def main() -> int:
    from scenelab.paths import repo_root
    from scenelab.stage31.core import Candidate, jsonable
    from scenelab.stage31.select import outcome_matches, safety_code
    from scenelab.stage31.task_sets import load_task_set
    from scenelab.stage31.verifier import make_verifier

    harness = repo_root()
    harness_head = git(harness, "rev-parse", "HEAD")
    harness_code_changed = git(
        harness, "diff", "--name-only", BASE_TAG, "HEAD", "--", "src", "scripts/unity_v3_suite.py",
        "pyproject.toml", "uv.lock",
    )
    harness_dirty = git(harness, "status", "--porcelain", "--untracked-files=no", "--", "src", "scripts")
    base_head = git(BASE_WORKTREE, "rev-parse", "HEAD")
    base_dirty = git(BASE_WORKTREE, "status", "--porcelain", "--untracked-files=no")

    record_path = ARCHIVE / "record.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    archived_exec = record["executions"][EXEC_INDEX]
    archive_evidence = ARCHIVE / "evidence" / f"execution-{EXEC_INDEX}"
    archive_job = json.loads((archive_evidence / "job.json").read_text(encoding="utf-8"))
    archive_summary = json.loads((archive_evidence / "summary.json").read_text(encoding="utf-8"))
    task = next(
        spec.to_task()
        for spec in load_task_set(harness / "benchmarks/stage31/C.json", validate_truth=True).tasks
        if spec.task_id == record["task_id"]
    )
    row = next(c for c in record["candidates"] if c["candidate_id"] == archived_exec["candidate_id"])
    verifier = make_verifier()
    stored = archived_exec["verification"]

    ends = log_ends()
    launches = []
    for label, previous in LAUNCHES:
        evidence = HERE / "runs2" / label
        job = json.loads((evidence / "job.json").read_text(encoding="utf-8"))
        summary = json.loads((evidence / "summary.json").read_text(encoding="utf-8"))
        candidate = Candidate(
            candidate_id=str(job["candidate_id"]), scene=job["scene"], parent_id=row.get("parent_id"),
            round=int(row.get("round") or 0),
        )
        v = verifier(
            task=task, candidate=candidate, purpose=job["purpose"], evidence_dir=evidence, summary=summary,
            goal=job.get("goal"),
        )
        passed = v.passed and safety_code(v) is None and outcome_matches(task, v)
        replayed = jsonable(dataclasses.asdict(v))
        keys = ("outcome_code", "control_outcome_code", "control_passed", "compile_fidelity", "predicates")
        launches.append(
            {
                "label": label,
                "evidence_dir": str(evidence),
                "job_path": str(evidence / "job.json"),
                "job_sha256": sha256(evidence / "job.json"),
                "job_differs_from_archive_at": differing_paths(archive_job, job),
                "seed": job.get("seed"),
                "template_sha256": summary.get("template_sha256"),
                "started_at": ends.get(previous),
                "ended_at": ends.get(label),
                "time_source": f"{RUN_LOG} (each launch starts when the previous launch of the script ends)",
                "passed": passed,
                "outcome_code": v.outcome_code,
                "false_predicates": sorted(k for k, ok in v.predicates.items() if not ok),
                "failed": list(v.failed),
                "safety_violation": v.safety_violation,
                "error": v.error,
                "release_t_s": (v.metrics or {}).get("release_t_s"),
                "verdict_equals_archive": all(stored.get(k) == replayed.get(k) for k in keys),
            }
        )

    document = {
        "schema": "isarc27-c04-exec3-relaunch-diag/v1",
        "run_id": RUN_ID,
        "cell": CELL,
        "task_id": record["task_id"],
        "execution_index": EXEC_INDEX,
        "cell_seed": record["seed"],
        "execution_seed": archived_exec["seed"],
        "candidate_id": archived_exec["candidate_id"],
        "archive": {
            "record": str(record_path),
            "record_sha256": sha256(record_path),
            "evidence_dir": str(archive_evidence),
            "job_sha256": sha256(archive_evidence / "job.json"),
            "template_sha256": archive_summary.get("template_sha256"),
            "outcome_code": stored.get("outcome_code"),
            "false_predicates": sorted(k for k, ok in stored["predicates"].items() if not ok),
            "selection": record.get("selection"),
            "release_t_s": (stored.get("metrics") or {}).get("release_t_s"),
        },
        "code": {
            "unity_project": f"{BASE_WORKTREE}/UnityProjectV3",
            "unity_project_commit": base_head,
            "unity_project_tag": BASE_TAG,
            "unity_project_tag_commit": git(BASE_WORKTREE, "rev-parse", f"{BASE_TAG}^{{commit}}"),
            "unity_project_patched": bool(base_dirty) or base_head != git(BASE_WORKTREE, "rev-parse", f"{BASE_TAG}^{{commit}}"),
            "unity_project_dirty_tracked": base_dirty.splitlines(),
            "harness": str(harness),
            "harness_commit": harness_head,
            "harness_code_changed_since_tag": harness_code_changed.splitlines(),
            "harness_dirty_tracked": harness_dirty.splitlines(),
            "run_script": str(RUN_SCRIPT),
            "run_script_sha256": sha256(RUN_SCRIPT),
            "run_log": str(RUN_LOG),
            "run_log_sha256": sha256(RUN_LOG),
            "verifier": "scenelab.stage31.verifier.make_verifier; pass rule scenelab.stage31.select.candidate_passed",
        },
        "launches": launches,
        "summary": {
            "launches": len(launches),
            "passed": sum(1 for launch in launches if launch["passed"]),
            "failed": sum(1 for launch in launches if not launch["passed"]),
        },
        "generator": {
            "script": str(Path(__file__).resolve()),
            "script_sha256": sha256(Path(__file__).resolve()),
            "python": sys.executable,
            "cwd": os.getcwd(),
        },
    }
    data = (json.dumps(document, indent=1, sort_keys=True) + "\n").encode("utf-8")
    if OUT.exists():
        if OUT.read_bytes() != data:
            print(f"{OUT}: exists with different contents; refusing to overwrite", file=sys.stderr)
            return 1
    else:
        tmp = OUT.with_suffix(".json.tmp")
        tmp.write_bytes(data)
        os.replace(tmp, OUT)
    print(OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
