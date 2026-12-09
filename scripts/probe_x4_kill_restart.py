"""Run ``probe_x4_kill_restart`` on the worker, through the campaign daemon and the v2 harness (stage 3 S3-B07).

Preconditions: the ``scenelab-campaign`` user unit runs from this checkout's code (train (e) merged: the harness's
owner lock), nothing else holds the worker (a booked slot: the daemon's rehearsal), and no other daemon campaign is
enabled. The probe places its own campaign (``scenelab.ops.x4_probe.probe_campaign``: precompute slots of dev Track R
tasks, real Unity, no model call, no spend), then runs P1, P2 and P3 (``scenelab/ops/x4_probe.py``), disables its
campaign and writes ``check.json`` into ``--out``. About 30 to 45 minutes.

    uv run --frozen python scripts/probe_x4_kill_restart.py --out artifacts/x4-under-daemon-<date>

``--direct`` runs the probe without the daemon (its campaigns stay as they are): the script takes the worker lock for
the whole probe (a fair turn, ``START``/``END`` in the usage log), tells its chunks so (``LOCK_HELD_ENV``), as the
daemon does for each chunk, and starts the chunks itself, one ``campaign-v2 run --max-runs 1`` after another, each in
its own process group like the daemon's child. It runs P1 and P2; P3 kills the daemon, so it is recorded as not run.
This is the first real run's form (25 Oct, before the rehearsal); the formal check is the daemon form.

It kills only its own probe chunk's process group (the daemon's child, by the pid the journal records) and the
daemon's own unit (by unit name), never by a name pattern (the lanes' runbook, rule 7a). It never runs inside the G1b
soak's window: its kills and the daemon's restart would fail the soak's criteria.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from scenelab.ops.daemon import Campaign, Journal, completed_campaigns, daemon_dir  # noqa: E402
from scenelab.ops.x4_probe import (  # noqa: E402
    DEFINITION,
    evaluate_live_owner,
    evaluate_recovery,
    live_attempts,
    probe_campaign,
    snapshot,
    verdict,
)

UNIT = "scenelab-campaign.service"


def run(
    argv: list[str],
    timeout: float = 600.0,
    env: dict[str, str] | None = None,
    cwd: Path | None = None,
) -> tuple[int, str]:
    """A fixed argument list, never a shell; on a timeout its own process group (``uv`` and its child) is killed."""
    child = subprocess.Popen(
        argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        cwd=cwd,
        start_new_session=True,
    )
    try:
        output, _ = child.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(child.pid, signal.SIGKILL)  # our own child's group, by pid
        output, _ = child.communicate()
        return 124, f"{output}\n(timed out after {timeout:.0f} s)"
    return child.returncode, output


def wait_for(what: str, test: Callable[[], Any], timeout: float, poll: float = 2.0) -> Any:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = test()
        if value:
            return value
        time.sleep(poll)
    raise TimeoutError(f"timed out after {timeout:.0f} s waiting for {what}")


def settle(test: Callable[[], Any], timeout: float, poll: float = 1.0) -> Any:
    """Poll until ``test`` returns a falsy value or the timeout passes; return its last value."""
    deadline = time.monotonic() + timeout
    value = test()
    while value and time.monotonic() < deadline:
        time.sleep(poll)
        value = test()
    return value


class Worker:
    def __init__(self, editor_path: str, root: Path, raw: Path, campaign_id: str) -> None:
        self.editor_path = editor_path
        self.journal = Journal(root / "journal.jsonl")
        self.raw = raw
        self.campaign_id = campaign_id

    def chunk_start(self, after: str) -> dict[str, Any]:
        """The running chunk's start: the daemon's ``chunk_start`` journal record (with its pid)."""
        return (self.events("chunk_start", after) or [{}])[-1]

    def journal_events(self, after: str) -> list[str]:
        return [str(r.get("event")) for r in self.journal.read() if r["at"] >= after]

    def editors(self) -> list[str]:
        _, ps = run(["ps", "-eo", "pid=,pgid=,args="])
        return [line.strip()[:200] for line in ps.splitlines() if self.editor_path in line]

    def events(self, name: str, after: str) -> list[dict[str, Any]]:
        return [
            r
            for r in self.journal.read()
            if r.get("event") == name
            and r.get("campaign_id") == self.campaign_id
            and r["at"] >= after
        ]

    def slot_of(self, run_id: str) -> str:
        marker = self.raw / "runs" / run_id / "slot.json"
        return str(json.loads(marker.read_text(encoding="utf-8"))["slot"])

    def live(self, exclude: set[str]) -> str | None:
        """A live attempt (not one already probed) whose editor runs."""
        fresh = [r for r in live_attempts(self.raw) if r not in exclude]
        return fresh[-1] if fresh and self.editors() else None


class DirectWorker(Worker):
    """``--direct``: the script is the daemon. A thread starts one chunk after another until it is stopped or the
    campaign is complete; the script holds the worker lock and passes ``LOCK_HELD_ENV`` to its chunks."""

    def __init__(
        self, editor_path: str, raw: Path, campaign_id: str, chunk: list[str], cwd: Path, log: Path
    ) -> None:
        self.editor_path, self.raw, self.campaign_id = editor_path, raw, campaign_id
        self.chunk, self.cwd, self.log = chunk, cwd, log
        self.current: subprocess.Popen[bytes] | None = None
        self.chunks: list[dict[str, Any]] = []
        self.stopping = threading.Event()
        self.thread = threading.Thread(target=self._drive, daemon=True)

    def _drive(self) -> None:
        from scenelab.contracts.v2.campaign import LOCK_HELD_ENV

        env = {**os.environ, LOCK_HELD_ENV: f"x4-probe:{os.getpid()}"}
        while not self.stopping.is_set():
            with self.log.open("ab") as out:
                self.current = subprocess.Popen(
                    self.chunk, cwd=self.cwd, env=env, stdout=out, stderr=subprocess.STDOUT,
                    start_new_session=True,  # its own process group, like the daemon's child
                )  # fmt: skip
                record = {"at": now(), "event": "chunk_start", "pid": self.current.pid}
                self.chunks.append(record)
                rc = self.current.wait()
            self.chunks.append({"at": now(), "event": "chunk_end", "pid": record["pid"], "rc": rc})
            if (
                rc == 0 or rc == 3
            ):  # the campaign is complete, or an ATTENTION stands: no chunk would run
                return
            time.sleep(2.0)

    def live(self, exclude: set[str]) -> str | None:
        """As the daemon form, but a driver that has stopped (the campaign complete, or ATTENTION) ends the wait at
        once: no chunk will start, and the probe would hold the worker lock for nothing."""
        found = super().live(exclude)
        if found is None and self.thread.ident is not None and not self.thread.is_alive():
            last = self.chunks[-1] if self.chunks else {}
            raise TimeoutError(
                f"the probe's chunks stopped (last chunk rc={last.get('rc')}); see chunks.log"
            )
        return found

    def chunk_start(self, after: str) -> dict[str, Any]:
        starts = [r for r in self.chunks if r["event"] == "chunk_start" and r["at"] >= after]
        return starts[-1] if starts else {"pid": self.current.pid if self.current else 0}

    def journal_events(self, after: str) -> list[str]:
        return [str(r["event"]) for r in self.chunks if r["at"] >= after]

    def stop(self, timeout: float) -> None:
        """No new chunk; the running one finishes its slot (``timeout`` at most, then the thread is left)."""
        self.stopping.set()
        self.thread.join(timeout)


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def probe_live_owner(
    worker: Worker, config: Path, checkout: Path, seen: set[str]
) -> dict[str, Any]:
    run_id = wait_for("a live attempt and its editor", lambda: worker.live(seen), timeout=3600)
    seen.add(run_id)
    editors = worker.editors()
    before = snapshot(worker.raw, run_id)
    env = {k: v for k, v in os.environ.items() if k != "SCENELAB_WORKER_LOCK_HELD"}
    rc, output = run(
        ["uv", "run", "--frozen", "scenelab", "campaign-v2", "run", "--config", str(config),
         "--out", str(worker.raw), "--max-runs", "1"],
        timeout=300,
        env=env,
        cwd=checkout,
    )  # fmt: skip
    after = snapshot(worker.raw, run_id)
    result = evaluate_live_owner(run_id, before, after, rc, output, editors)
    result["second_run_output"] = output.strip()[-400:]
    return result


def probe_recovery(
    name: str,
    worker: Worker,
    seen: set[str],
    kill: Callable[[dict[str, Any]], None],
    need_event: str | None,
) -> dict[str, Any]:
    after = now()
    run_id = wait_for("a live attempt and its editor", lambda: worker.live(seen), timeout=3600)
    seen.add(run_id)
    slot = worker.slot_of(run_id)
    kill(worker.chunk_start(after))
    editors_after = settle(worker.editors, timeout=60)
    # the next chunk recovers the attempt: a worker_fault row and its evidence in aborted/
    wait_for(
        "the attempt recorded as worker_fault",
        lambda: any(
            r.get("run_id") == run_id and r.get("reason") == "worker_fault"
            for r in snapshot(worker.raw, run_id)["rows"]
        ),
        timeout=1800,
    )
    at_recovery = snapshot(worker.raw, run_id)
    wait_for(
        "the slot to run again",
        lambda: any(
            r.get("slot") == slot and r.get("status") == "completed" and r.get("run_id") != run_id
            for r in snapshot(worker.raw, run_id)["rows"]
        ),
        timeout=1800,
    )
    later = snapshot(worker.raw, run_id)
    events = worker.journal_events(after)
    return evaluate_recovery(
        name,
        killed_run_id=run_id,
        slot=slot,
        editors_after=editors_after,
        at_recovery=at_recovery,
        later=later,
        journal_events=events,
        need_event=need_event,
    )


def kill_chunk(start: dict[str, Any]) -> None:
    pid = int(start["pid"])
    command = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ")
    if os.getpgid(pid) != pid or b"campaign-v2" not in command:
        raise OSError(f"pid {pid} is not the probe's chunk: {command[:200]!r}")
    os.killpg(pid, signal.SIGKILL)  # the chunk leads its own process group


def kill_daemon(_: dict[str, Any]) -> None:
    run(["systemctl", "--user", "kill", "--signal=SIGKILL", UNIT])
    wait_for("the daemon's restart", lambda: run(["systemctl", "--user", "is-active", UNIT])[1].strip() == "active",
             timeout=300)  # fmt: skip


def probe(worker: Worker, config: Path, checkout: Path, *, direct: bool) -> list[dict[str, Any]]:
    probes: list[dict[str, Any]] = []
    seen: set[str] = set()
    try:
        probes.append(probe_live_owner(worker, config, checkout, seen))
        probes.append(probe_recovery("P2 chunk killed", worker, seen, kill_chunk, None))
        if not direct:
            probes.append(
                probe_recovery(
                    "P3 daemon killed and restarted", worker, seen, kill_daemon, "boot_recovery"
                )
            )
    except (TimeoutError, OSError, KeyError) as exc:
        probes.append({"probe": "aborted", "error": f"{type(exc).__name__}: {exc}", "pass": False})
    return probes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, required=True, help="where check.json goes")
    parser.add_argument("--root", type=Path, default=daemon_dir())
    parser.add_argument("--checkout", type=Path, default=REPO)
    parser.add_argument("--env-file", type=Path, default=REPO / ".env")
    parser.add_argument("--runtime-lock", type=Path, default=REPO / "config" / "runtime.lock.json")
    parser.add_argument(
        "--direct",
        action="store_true",
        help="without the daemon: the script holds the worker lock and starts the chunks (P1, P2; P3 not run)",
    )
    parser.add_argument("--evidence", type=Path, default=Path("/data/scenelab-evidence"))
    args = parser.parse_args(argv)

    checkout = args.checkout.resolve()
    config = checkout / DEFINITION / "config.json"
    if not config.is_file():
        print(f"{config} is missing: merge the probe's definition first", file=sys.stderr)
        return 2
    if not args.direct:
        _, active = run(["systemctl", "--user", "is-active", UNIT])
        if active.strip() != "active":
            print(f"{UNIT} is not running", file=sys.stderr)
            return 2
        done = completed_campaigns(Journal(args.root / "journal.jsonl").read())
        for path in sorted((args.root / "campaigns").glob("*.json")):
            other = Campaign.from_json(json.loads(path.read_text(encoding="utf-8")))
            if other.enabled and other.campaign_id not in done:
                print(
                    f"{path.name} is enabled and unfinished: the probe needs the worker alone",
                    file=sys.stderr,
                )
                return 2
    from scenelab.workers.runtime import load_runtime_lock

    editor = str(load_runtime_lock(args.runtime_lock).editor_path)
    stamp = datetime.now().astimezone().strftime("%Y%m%dt%H%M%S")
    campaign_id = f"x4-probe-{'direct-' if args.direct else ''}{stamp}"
    raw = args.evidence / campaign_id / "raw"
    args.out.mkdir(parents=True, exist_ok=True)
    started = now()
    if args.direct:
        from scenelab.ops.worker_lock import fair_worker_lock

        raw.mkdir(parents=True)
        chunk = ["uv", "run", "--frozen", "--env-file", str(args.env_file), "scenelab", "campaign-v2", "run",
                 "--config", str(config), "--out", str(raw), "--max-runs", "1"]  # fmt: skip
        direct = DirectWorker(editor, raw, campaign_id, chunk, checkout, raw.parent / "chunks.log")
        with fair_worker_lock("s3-lanec", "x4-probe-direct") as hold:
            direct.thread.start()
            try:
                probes = probe(direct, config, checkout, direct=True)
            finally:
                direct.stop(timeout=900)
            probes.append(
                {"probe": "P3 daemon killed and restarted", "run": False,
                 "reason": "--direct: no daemon to kill; P3 runs in the daemon form at the rehearsal"}
            )  # fmt: skip
            hold.rc = 0 if verdict([p for p in probes if p.get("run", True)])["pass"] else 1
        extra: dict[str, Any] = {"mode": "direct", "chunks": direct.chunks}
    else:
        worker = Worker(editor, args.root, raw, campaign_id)
        campaign_file = args.root / "campaigns" / f"{campaign_id}.json"
        campaign = probe_campaign(campaign_id, str(checkout), str(args.env_file), str(raw))
        campaign_file.write_text(json.dumps(campaign, indent=1) + "\n", encoding="utf-8")
        try:
            probes = probe(worker, config, checkout, direct=False)
        finally:
            campaign_file.write_text(
                json.dumps({**campaign, "enabled": False}, indent=1) + "\n", encoding="utf-8"
            )
        extra = {"mode": "daemon"}
    check = {
        **verdict([p for p in probes if p.get("run", True)]),
        "probes": probes,
        **extra,
        "started": started,
        "ended": now(),
        "campaign_id": campaign_id,
        "raw": str(raw),
    }
    (args.out / "check.json").write_text(json.dumps(check, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"pass": check["pass"], "check": str(args.out / "check.json")}))
    return 0 if check["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
