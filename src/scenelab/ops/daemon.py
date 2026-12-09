"""The campaign daemon: ``scenelab benchmark`` in chunks, unattended, under the worker lock (S3-B06).

A *campaign* is one ``scenelab benchmark`` invocation described by a JSON file in
``<state>/daemon/campaigns/``: the checkout it runs from, its benchmark arguments, how many new runs a
chunk may start (``--max-runs``) and, optionally, the hours in which a chunk may start. The daemon takes
the worker lock, runs one chunk as a child process in its own process group, records it, releases the
lock and picks the next eligible campaign, so other lanes get the worker between chunks. Before each chunk
it takes its turn fairly: it writes its own ``QUEUE`` line, waits until every lane that queued before it has
started (``yield_to_queued(only_earlier=True)``; a line goes stale once the lock has sat free for two minutes,
and one older than six hours is abandoned), then takes the lock. A chunk that has just ended therefore
cannot re-take the lock in the same second ahead of a lane queued during it (22 Oct: a polling dev-run
candidate queued at 23:01 lost every release to the soak rehearsal's chunks). The benchmark
ledger is what makes this safe: a chunk only appends finished slots, and the next chunk resumes it.

Everything the daemon does is appended to ``<state>/daemon/journal.jsonl`` (fsynced). A chunk that has a
``chunk_start`` but no ``chunk_end`` was interrupted (a crash, a kill, a reboot): at its own start, which
the user service makes boot time, the daemon marks such chunks interrupted and runs ``scenelab
recover-run`` on every run created during them that is still not terminal, recording each report.
``recover-run`` itself refuses a run another live driver owns (``STALE_LEASE``), so recovery never
touches a run it does not own; the interrupted slot is re-run by the next chunk, because the ledger never
recorded it. A chunk whose benchmark dies while the daemon lives (a signal, the OOM killer) is
recovered the same way as soon as it ends, once the dead driver's lease has lapsed.

The daemon never reads outcomes: it records the benchmark's exit code and its ``runs``/``remaining``
counts, nothing a run concluded.

Control: a ``PAUSE`` file in the daemon directory stops new chunks; ``"enabled": false`` in a campaign
file skips it; a campaign whose chunk reports a configuration error (exit code 2, or an ``error``) is
paused by a marker in ``paused/`` until an operator removes it. ``SIGTERM`` (``systemctl --user stop``)
starts no new chunk, gives the running one ``stop_grace_s`` to finish, then interrupts its process group.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from datetime import time as dtime
from pathlib import Path
from typing import Any
from uuid import uuid4

from scenelab.ops.worker_lock import (
    WorkerBusy,
    YieldStopped,
    append_usage,
    queue_line,
    stamp,
    state_dir,
    usage_line,
    worker_lock,
    yield_to_queued,
)

CAMPAIGN_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
FORBIDDEN_ARGS = frozenset({"--max-runs", "--schedule-only"})
VNC_DISPLAY = ":2"  # the worker's TigerVNC desktop; its cookie is in ~/.Xauthority
EXIT_INVALID = 2  # scenelab.cli.EXIT_INVALID: the arguments, not the worker, are wrong
EXIT_ATTENTION = 3  # contracts.v2.campaign.EXIT_ATTENTION: a v2 campaign stops and decides
LOCK_HELD_ENV = (
    "SCENELAB_WORKER_LOCK_HELD"  # contracts.v2.campaign.LOCK_HELD_ENV (a test pins them equal)
)


def daemon_dir() -> Path:
    return state_dir() / "daemon"


class CampaignError(ValueError):
    """A campaign file the daemon refuses to run."""


@dataclass(frozen=True)
class Window:
    """Local hours in which a chunk may *start*; ``end`` may be past midnight (19:00 to 07:00)."""

    start: dtime
    end: dtime
    margin_min: int = 60

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Window:
        try:
            start = dtime.fromisoformat(str(data["start"]))
            end = dtime.fromisoformat(str(data["end"]))
            margin = int(data.get("margin_min", 60))
        except (KeyError, ValueError) as exc:
            raise CampaignError(f"window: {exc}") from exc
        if margin < 0:
            raise CampaignError("window: margin_min must not be negative")
        return cls(start, end, margin)

    def allows(self, now: datetime) -> bool:
        """Whether a chunk may start at ``now``: inside the window and ``margin_min`` before its end."""
        day = now.date()
        for offset in (-1, 0):
            opened = datetime.combine(day + timedelta(days=offset), self.start, tzinfo=now.tzinfo)
            closes = datetime.combine(opened.date(), self.end, tzinfo=now.tzinfo)
            if closes <= opened:
                closes += timedelta(days=1)
            if opened <= now < closes - timedelta(minutes=self.margin_min):
                return True
        return False


def display_environment(
    env: Mapping[str, str], display: str, *, home: Path | None = None
) -> dict[str, str]:
    """``env`` for a child that opens ``display``; for the worker's TigerVNC desktop also its cookie file.

    A process started from the GNOME session (a terminal, or a user unit through the user manager) inherits
    ``XAUTHORITY=/run/user/<uid>/.mutter-Xwaylandauth.*``, which holds the cookie of the session's own
    Xwayland and not of ``:2``; the ``:2`` server (access control on) then refuses it with ``Invalid
    MIT-MAGIC-COOKIE-1 key`` (seen after the 18 Oct reboot). The ``:2`` server writes its cookie to
    ``~/.Xauthority``, so for that display ``XAUTHORITY`` is set to it whatever was inherited. Any other
    display keeps the inherited cookie.
    """
    out = dict(env)
    out["DISPLAY"] = display
    cookie = (home or Path.home()) / ".Xauthority"
    if display == VNC_DISPLAY and cookie.is_file():
        out["XAUTHORITY"] = str(cookie)
    return out


@dataclass(frozen=True)
class Campaign:
    campaign_id: str
    checkout: Path
    benchmark_args: tuple[str, ...]
    chunk_runs: int = 1
    env_file: Path | None = None
    window: Window | None = None
    lane: str = "s3-ops"
    display: str = ":2"
    enabled: bool = True
    source: Path | None = None
    # "benchmark": stage 2's scenelab benchmark; "v2": the stage 3 harness scenelab campaign-v2 (its args name --config
    # and --out), whose chunk runs with the daemon's lock token and whose exit 3 is ATTENTION (docs/stage3/campaign_v2.md)
    harness: str = "benchmark"

    @classmethod
    def from_json(cls, data: dict[str, Any], *, source: Path | None = None) -> Campaign:
        cid = str(data.get("campaign_id", ""))
        if not CAMPAIGN_ID.match(cid):
            raise CampaignError(f"campaign_id must be a lower-case slug, got {cid!r}")
        args = data.get("benchmark_args")
        if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
            raise CampaignError(f"{cid}: benchmark_args must be a list of strings")
        names = {a.split("=", 1)[0] for a in args if a.startswith("--")}
        if names & FORBIDDEN_ARGS:
            raise CampaignError(
                f"{cid}: the daemon sets --max-runs itself; drop {sorted(names & FORBIDDEN_ARGS)}"
            )
        if "--out" not in names:
            raise CampaignError(f"{cid}: benchmark_args must name --out (the resumable ledger)")
        harness = str(data.get("harness", "benchmark"))
        if harness not in ("benchmark", "v2"):
            raise CampaignError(f"{cid}: harness must be benchmark or v2, got {harness!r}")
        if harness == "v2" and "--config" not in names:
            raise CampaignError(f"{cid}: a v2 campaign names its --config (CampaignConfig)")
        if harness == "benchmark" and "--live" in names and "--budget-usd" not in names:
            raise CampaignError(f"{cid}: a live campaign carries --budget-usd (CONTRIBUTING.md)")
        chunk = data.get("chunk_runs", 1)
        if not isinstance(chunk, int) or isinstance(chunk, bool) or not 1 <= chunk <= 50:
            raise CampaignError(f"{cid}: chunk_runs must be an integer from 1 to 50")
        checkout = Path(str(data.get("checkout", "")))
        if not checkout.is_absolute():
            raise CampaignError(f"{cid}: checkout must be an absolute path")
        env_file = data.get("env_file")
        window = data.get("window")
        return cls(
            campaign_id=cid,
            checkout=checkout,
            benchmark_args=tuple(args),
            chunk_runs=chunk,
            env_file=Path(env_file) if env_file else None,
            window=Window.from_json(window) if window else None,
            lane=str(data.get("lane", "s3-ops")),
            display=str(data.get("display", ":2")),
            enabled=bool(data.get("enabled", True)),
            source=source,
            harness=harness,
        )

    @property
    def out_dir(self) -> Path:
        args = list(self.benchmark_args)
        for index, arg in enumerate(args):
            if arg == "--out" and index + 1 < len(args):
                value = Path(args[index + 1])
                break
            if arg.startswith("--out="):
                value = Path(arg.split("=", 1)[1])
                break
        else:  # pragma: no cover - from_json refuses a campaign without --out
            raise CampaignError(f"{self.campaign_id}: no --out")
        return value if value.is_absolute() else self.checkout / value

    def scenelab(self, uv: str, *argv: str) -> list[str]:
        command = [uv, "run", "--frozen"]
        if self.env_file is not None:
            command += ["--env-file", str(self.env_file)]
        return [*command, "scenelab", *argv]

    def chunk_command(self, uv: str) -> list[str]:
        if self.harness == "v2":
            return self.scenelab(
                uv, "campaign-v2", "run", *self.benchmark_args, "--max-runs", str(self.chunk_runs)
            )
        return self.scenelab(
            uv, "benchmark", *self.benchmark_args, "--max-runs", str(self.chunk_runs)
        )


class Journal:
    """Append-only JSON lines, fsynced, one event per line."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def append(self, event: str, **fields: Any) -> dict[str, Any]:
        record = {"at": stamp(), "event": event, **fields}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, sort_keys=True, default=str) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        return record

    def read(self) -> list[dict[str, Any]]:
        if not self.path.is_file():
            return []
        records = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue  # a torn last line after a power cut; the rest stays readable
        return records


def last_json_object(text: str) -> dict[str, Any] | None:
    """The last top-level JSON object a command printed (``scenelab`` emits one per command)."""
    starts = [m.start() for m in re.finditer(r"(?m)^\{", text)]
    for start in reversed(starts):
        try:
            value = json.loads(text[start:])
        except json.JSONDecodeError:
            try:
                value, _ = json.JSONDecoder().raw_decode(text[start:])
            except json.JSONDecodeError:
                continue
        if isinstance(value, dict):
            return value
    return None


def interrupted_chunks(records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """``chunk_start`` records with no ``chunk_end`` or ``chunk_interrupted`` for the same chunk."""
    started: dict[str, dict[str, Any]] = {}
    closed: set[str] = set()
    for record in records:
        if record.get("event") == "chunk_start":
            started[record["chunk_id"]] = record
        elif record.get("event") in ("chunk_end", "chunk_interrupted"):
            closed.add(record.get("chunk_id", ""))
    return [r for cid, r in started.items() if cid not in closed]


def completed_campaigns(records: Iterable[dict[str, Any]]) -> set[str]:
    """Campaigns whose last chunk ended with nothing remaining."""
    last: dict[str, dict[str, Any]] = {}
    for record in records:
        if record.get("event") == "chunk_end":
            last[record["campaign_id"]] = record
    return {cid for cid, r in last.items() if r.get("remaining") == 0 and r.get("rc") in (0, None)}


OrphanFinder = Callable[[Campaign, datetime], list[str]]


def database_orphans(database_url: str | None) -> OrphanFinder:
    """Runs created since ``since`` that are not terminal, from PostgreSQL."""

    def find(campaign: Campaign, since: datetime) -> list[str]:
        if not database_url:
            return []
        from sqlalchemy import select

        from scenelab.contracts.runs import TERMINAL_RUN_STATUSES
        from scenelab.storage.database import create_database_engine
        from scenelab.storage.models import RunRow

        terminal = sorted(str(s) for s in TERMINAL_RUN_STATUSES)
        engine = create_database_engine(database_url)
        try:
            with engine.connect() as connection:
                rows = connection.execute(
                    select(RunRow.id)
                    .where(RunRow.created_at >= since)
                    .where(RunRow.status.not_in(terminal))
                    .order_by(RunRow.created_at)
                ).all()
        finally:
            engine.dispose()
        return [str(row[0]) for row in rows]

    return find


def signal_group(pid: int, step: int) -> None:
    """Signal a child's process group: SIGINT, then SIGTERM, then SIGKILL."""
    if sys.platform == "win32":
        raise OSError("the daemon runs on the Linux worker")
    else:
        sig = (signal.SIGINT, signal.SIGTERM, signal.SIGKILL)[min(step, 2)]
        with contextlib.suppress(ProcessLookupError):
            os.killpg(pid, sig)


@dataclass
class ChildResult:
    rc: int
    stdout: str
    interrupted: bool = False


Spawner = Callable[[list[str], Path, dict[str, str], Path], subprocess.Popen[str]]
DisplayProbe = Callable[[str, dict[str, str]], tuple[bool, str]]


def probe_display(display: str, env: dict[str, str]) -> tuple[bool, str]:
    """Open ``display`` with the environment a chunk's editor would get; ``(ok, why not)``.

    A chunk on a display it cannot open fails at once, one run after another, and each failure is a
    recorded infrastructure failure (the held-out pilot would stop on repeated ones). So the daemon asks
    first. A missing ``xdpyinfo`` is not a reason to hold the campaign: the display is then not checked.
    """
    try:
        done = subprocess.run(  # a fixed argument list, never a shell
            ["xdpyinfo", "-display", display],
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            check=False,
        )
    except FileNotFoundError:
        return True, "xdpyinfo is not installed; the display was not checked"
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"{type(exc).__name__}: {exc}"
    if done.returncode == 0:
        return True, ""
    return False, (done.stdout + done.stderr).strip()[:300]


def _spawn(command: list[str], cwd: Path, env: dict[str, str], log: Path) -> subprocess.Popen[str]:
    log.parent.mkdir(parents=True, exist_ok=True)
    stderr = log.open("a", encoding="utf-8")
    try:
        return subprocess.Popen(  # a fixed argument list, never a shell
            command,
            cwd=cwd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=stderr,
            text=True,
            encoding="utf-8",
            errors="replace",
            start_new_session=True,  # its own process group, so a stop reaches the editor's guard
        )
    finally:
        stderr.close()


@dataclass
class Daemon:
    root: Path = field(default_factory=daemon_dir)
    uv: str = "uv"
    poll_s: float = 60.0
    lock_timeout_s: float = 3600.0
    lock_poll_s: float = 5.0
    stop_grace_s: float = 600.0
    wait_poll_s: float = 1.0
    lease_lapse_s: float = 35.0
    lock_root: Path | None = None
    orphans: OrphanFinder | None = None
    spawn: Spawner = _spawn
    clock: Callable[[], datetime] = field(default=lambda: datetime.now().astimezone())
    sleep: Callable[[float], None] = time.sleep
    monotonic: Callable[[], float] = time.monotonic  # the yield's stall timer
    stopping: bool = False
    display_probe: DisplayProbe | None = None  # set by ``scenelab daemon run``; None checks nothing
    display_down: bool = False

    @property
    def journal(self) -> Journal:
        return Journal(self.root / "journal.jsonl")

    # --- campaigns ------------------------------------------------------------------------------- #
    def campaigns(self) -> tuple[list[Campaign], list[str]]:
        found: list[Campaign] = []
        problems: list[str] = []
        for path in sorted((self.root / "campaigns").glob("*.json")):
            try:
                found.append(
                    Campaign.from_json(json.loads(path.read_text(encoding="utf-8")), source=path)
                )
            except (CampaignError, json.JSONDecodeError, OSError) as exc:
                problems.append(f"{path.name}: {exc}")
        return found, problems

    def paused(self) -> bool:
        return (self.root / "PAUSE").exists()

    def campaign_paused(self, campaign: Campaign) -> bool:
        return (self.root / "paused" / campaign.campaign_id).exists()

    def eligible(self, now: datetime) -> Campaign | None:
        campaigns, _ = self.campaigns()
        done = completed_campaigns(self.journal.read())
        for campaign in campaigns:
            if not campaign.enabled or campaign.campaign_id in done:
                continue
            if self.campaign_paused(campaign):
                continue
            if campaign.window is not None and not campaign.window.allows(now):
                continue
            return campaign
        return None

    def display_ready(self, campaign: Campaign) -> bool:
        """Whether a chunk of ``campaign`` could open its display, from the chunk's own environment.

        A failure is journalled once per outage (``display_unavailable``), and the return to health
        once (``display_available``), so a long outage fills no journal.
        """
        if self.display_probe is None:
            return True
        ok, detail = self.display_probe(campaign.display, self._environment(campaign))
        if ok and self.display_down:
            self.journal.append("display_available", campaign_id=campaign.campaign_id)
        if not ok and not self.display_down:
            self.journal.append(
                "display_unavailable",
                campaign_id=campaign.campaign_id,
                display=campaign.display,
                detail=detail,
            )
        self.display_down = not ok
        return ok

    # --- one chunk ------------------------------------------------------------------------------- #
    def _environment(self, campaign: Campaign) -> dict[str, str]:
        env = display_environment(os.environ, campaign.display)
        if campaign.harness == "v2":
            # the daemon holds the worker lock for the chunk: the child's jobs run in held-lock mode (design (d))
            env[LOCK_HELD_ENV] = f"daemon:{os.getpid()}"
        return env

    def _wait(self, child: subprocess.Popen[str]) -> ChildResult:
        """Wait for the child; after a stop request, give it ``stop_grace_s``, then interrupt it.

        The child leads its own process group, so each signal reaches the benchmark and the editor
        guard beside it: SIGINT first, then SIGTERM and SIGKILL 30 s apart.
        """
        step = 0
        next_signal_at: float | None = None
        interrupted = False
        while True:
            try:
                rc = child.wait(timeout=self.wait_poll_s)
                break
            except subprocess.TimeoutExpired:
                pass
            now = time.monotonic()
            if self.stopping and next_signal_at is None:
                next_signal_at = now + self.stop_grace_s
            if next_signal_at is not None and now >= next_signal_at:
                interrupted = True
                signal_group(child.pid, step)
                step += 1
                next_signal_at = now + 30.0
        stdout = child.stdout.read() if child.stdout is not None else ""
        return ChildResult(rc=rc, stdout=stdout, interrupted=interrupted)

    def run_chunk(self, campaign: Campaign) -> dict[str, Any]:
        chunk_id = uuid4().hex[:12]
        purpose = f"daemon-{campaign.campaign_id}"
        log = self.root / "logs" / f"{campaign.campaign_id}-{chunk_id}.log"
        command = campaign.chunk_command(self.uv)
        usage_root = self.lock_root or state_dir()
        # Queue first, then let every lane queued before this line go first (fair turns between chunks).
        append_usage(usage_root, queue_line(campaign.lane, purpose))
        try:
            yielded = yield_to_queued(
                campaign.lane,
                root=self.lock_root,
                poll_s=self.lock_poll_s,
                clock=self.monotonic,
                sleep=self.sleep,
                only_earlier=True,
                stop=lambda: self._turn_lost(campaign),
            )
        except YieldStopped as exc:
            append_usage(usage_root, usage_line("CANCEL", campaign.lane, purpose))
            return self.journal.append(
                "chunk_cancelled", campaign_id=campaign.campaign_id, detail=str(exc)
            )
        try:
            with worker_lock(
                campaign.lane,
                purpose,
                timeout_s=self.lock_timeout_s,
                poll_s=self.lock_poll_s,
                root=self.lock_root,
                queued=True,
            ) as hold:
                started = time.monotonic()
                try:
                    child = self.spawn(command, campaign.checkout, self._environment(campaign), log)
                except OSError as exc:
                    hold.rc = 127
                    self._pause(campaign, f"could not start the chunk: {exc}")
                    return self.journal.append(
                        "chunk_spawn_failed", campaign_id=campaign.campaign_id, detail=str(exc)
                    )
                start_record = self.journal.append(
                    "chunk_start",
                    chunk_id=chunk_id,
                    campaign_id=campaign.campaign_id,
                    pid=child.pid,
                    lock_wait_s=round(hold.waited_s, 1),
                    yielded_to=yielded,
                    command=command,
                    log=str(log),
                )
                result = self._wait(child)
                hold.rc = result.rc
        except WorkerBusy as exc:  # worker_lock wrote the CANCEL for this turn's QUEUE line
            return self.journal.append(
                "lock_timeout", campaign_id=campaign.campaign_id, detail=str(exc)
            )
        summary = last_json_object(result.stdout) or {}
        attention = summary.get("attention") if campaign.harness == "v2" else None
        record = self.journal.append(
            "chunk_interrupted" if result.interrupted else "chunk_end",
            chunk_id=chunk_id,
            campaign_id=campaign.campaign_id,
            rc=result.rc,
            wall_s=round(time.monotonic() - started, 1),
            runs=summary.get("runs"),
            scheduled=summary.get("scheduled"),
            remaining=summary.get("remaining"),
            error=summary.get("error"),
        )
        if campaign.harness == "v2" and (result.rc == EXIT_ATTENTION or attention):
            # stop and decide: the campaign pauses and the operator sees ATTENTION (the harness kept the slot open)
            self._attention(campaign, str(attention or f"campaign-v2 exited {result.rc}"))
            return record
        if campaign.harness == "benchmark" and (
            result.interrupted or result.rc not in (0, 1, EXIT_INVALID)
        ):
            # The benchmark died (a signal, the OOM killer, a crash) or was stopped: its slot's run
            # may hold a lapsed lease. Recover it now rather than at the daemon's next start.
            # (A v2 chunk's harness moves an interrupted attempt to aborted/ itself, at its next start.)
            self._recover_chunk(campaign, chunk_id, datetime.fromisoformat(start_record["at"]))
        if result.rc == EXIT_INVALID or summary.get("error"):
            self._pause(campaign, str(summary.get("error") or f"exit code {result.rc}"))
        elif record.get("remaining") == 0:
            self.journal.append("campaign_complete", campaign_id=campaign.campaign_id)
        return record

    def _turn_lost(self, campaign: Campaign) -> bool:
        """While the daemon waits its turn: stopped, paused, or past the campaign's window, so no chunk may start."""
        if self.stopping or self.paused() or self.campaign_paused(campaign):
            return True
        return campaign.window is not None and not campaign.window.allows(self.clock())

    def _recover_chunk(self, campaign: Campaign, chunk_id: str, since: datetime) -> None:
        if self.orphans is None:
            return
        self.sleep(self.lease_lapse_s)  # a killed driver's lease lapses within 30 s
        runs = [self._recover(campaign, run_id) for run_id in self.orphans(campaign, since)]
        self.journal.append(
            "chunk_recovery", chunk_id=chunk_id, campaign_id=campaign.campaign_id, runs=runs
        )

    def _attention(self, campaign: Campaign, reason: str) -> None:
        """A v2 campaign's ATTENTION: the campaign pauses (its marker in ``paused/``), ``ATTENTION`` in the daemon's
        directory names it for the operator and the integrity report, and the journal records it."""
        self._pause(campaign, f"ATTENTION: {reason}")
        with (self.root / "ATTENTION").open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(f"{stamp()} {campaign.campaign_id} {reason}\n")
        self.journal.append("campaign_attention", campaign_id=campaign.campaign_id, reason=reason)

    def _pause(self, campaign: Campaign, reason: str) -> None:
        marker = self.root / "paused" / campaign.campaign_id
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(reason + "\n", encoding="utf-8")
        self.journal.append("campaign_paused", campaign_id=campaign.campaign_id, reason=reason)

    # --- boot recovery --------------------------------------------------------------------------- #
    def recover_at_boot(self) -> dict[str, Any]:
        """Close interrupted chunks and run ``recover-run`` on the runs they left behind."""
        records = self.journal.read()
        open_chunks = interrupted_chunks(records)
        campaigns = {c.campaign_id: c for c in self.campaigns()[0]}
        recovered: list[dict[str, Any]] = []
        for chunk in open_chunks:
            self.journal.append(
                "chunk_interrupted",
                chunk_id=chunk["chunk_id"],
                campaign_id=chunk.get("campaign_id"),
                detected="at daemon start",
            )
            campaign = campaigns.get(chunk.get("campaign_id", ""))
            if campaign is None or self.orphans is None:
                continue
            since = datetime.fromisoformat(chunk["at"])
            for run_id in self.orphans(campaign, since):
                recovered.append(self._recover(campaign, run_id))
        return self.journal.append(
            "boot_recovery", interrupted=[c["chunk_id"] for c in open_chunks], runs=recovered
        )

    def _recover(self, campaign: Campaign, run_id: str) -> dict[str, Any]:
        out = self.root / "recovery" / f"{run_id}.json"
        command = campaign.scenelab(self.uv, "recover-run", "--run-id", run_id, "--out", str(out))
        log = self.root / "logs" / f"recover-{run_id}.log"
        try:
            child = self.spawn(command, campaign.checkout, self._environment(campaign), log)
        except OSError as exc:
            return {"run_id": run_id, "rc": 127, "report": None, "error": str(exc)}
        result = self._wait(child)
        summary = last_json_object(result.stdout) or {}
        return {
            "run_id": run_id,
            "rc": result.rc,
            "report": str(out) if out.exists() else None,
            "error": summary.get("error"),
        }

    # --- the loop -------------------------------------------------------------------------------- #
    def request_stop(self, *_: Any) -> None:
        self.stopping = True

    def run(
        self, *, once: bool = False, max_chunks: int | None = None, until_idle: bool = False
    ) -> int:
        """Recover, then run chunks until stopped.

        ``once`` runs at most one chunk; ``until_idle`` returns as soon as no campaign is eligible
        (a drain; the service instead idles and polls, so a newly placed campaign is picked up).
        """
        self.journal.append("daemon_start", pid=os.getpid(), once=once)
        _, problems = self.campaigns()
        for problem in problems:
            self.journal.append("campaign_invalid", detail=problem)
        self.recover_at_boot()
        chunks = 0
        while not self.stopping:
            if max_chunks is not None and chunks >= max_chunks:
                break
            campaign = None if self.paused() else self.eligible(self.clock())
            if campaign is None:
                if once or until_idle:
                    break
                self._idle()
                continue
            if not self.display_ready(campaign):  # start no run on a display that will not open
                if once or until_idle:
                    break
                self._idle()
                continue
            self.run_chunk(campaign)
            chunks += 1
            if once:
                break
        self.journal.append("daemon_stop", chunks=chunks, stopping=self.stopping)
        return chunks

    def _idle(self) -> None:
        deadline = time.monotonic() + self.poll_s
        while not self.stopping and time.monotonic() < deadline:
            self.sleep(min(1.0, self.poll_s))


def install_signal_handlers(daemon: Daemon) -> None:
    signal.signal(signal.SIGTERM, daemon.request_stop)
    signal.signal(signal.SIGINT, daemon.request_stop)


def status(root: Path | None = None) -> dict[str, Any]:
    """What the daemon is doing, from its journal and directory (no database, no outcomes)."""
    daemon = Daemon(root=root or daemon_dir())
    records = daemon.journal.read()
    campaigns, problems = daemon.campaigns()
    done = completed_campaigns(records)
    last_end: dict[str, dict[str, Any]] = {}
    for record in records:
        if record.get("event") in ("chunk_end", "chunk_interrupted"):
            last_end[str(record.get("campaign_id"))] = record
    return {
        "root": str(daemon.root),
        "paused": daemon.paused(),
        "running_chunk": [c["chunk_id"] for c in interrupted_chunks(records)],
        "campaigns": [
            {
                "campaign_id": c.campaign_id,
                "enabled": c.enabled,
                "complete": c.campaign_id in done,
                "paused": daemon.campaign_paused(c),
                "last_chunk": last_end.get(c.campaign_id),
            }
            for c in campaigns
        ],
        "invalid_campaign_files": problems,
        "last_event": records[-1] if records else None,
    }
