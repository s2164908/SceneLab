"""The G1b soak's definition and pre-flight (scripts/g1b_soak.py): the committed definition is what ``build`` writes, a
disabled v2 campaign on dev tasks whose queue outlasts the window; the pre-flight passes on a ready worker, fails on
each thing the runbook names, and enables the campaign only when everything passes. Nothing touches the real worker."""

from __future__ import annotations

import importlib.util
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from scenelab.ops.daemon import Campaign

REPO = Path(__file__).resolve().parents[2]


def _soak() -> Any:
    spec = importlib.util.spec_from_file_location("g1b_soak", REPO / "scripts" / "g1b_soak.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_the_committed_definition_is_what_build_writes(tmp_path: Path) -> None:
    g = _soak()
    projection = g.build(tmp_path)
    for path in sorted((tmp_path / g.DEFINITION).iterdir()):
        committed = REPO / g.DEFINITION / path.name
        assert committed.read_bytes() == path.read_bytes(), path.name
    assert projection["queue_outlasts_window"] and projection["work_h"] >= 1.2 * 8
    assert projection["usd_in_window"] < 3.0  # a small spend inside DEC-45's guard


def test_the_soak_is_a_disabled_v2_campaign_on_dev_tasks_under_the_daemons_held_lock() -> None:
    g = _soak()
    doc = json.loads((REPO / g.DEFINITION / "campaign.json").read_text(encoding="utf-8"))
    campaign = Campaign.from_json(doc)
    assert not campaign.enabled and campaign.harness == "v2" and campaign.lane == "s3-soak"
    assert doc["window"] == {"start": "19:00", "end": "03:30", "margin_min": 30}
    assert str(campaign.out_dir).startswith("/data/scenelab-evidence/g1b-soak-")
    assert all(t.dev for t in g.task_set().tasks)
    assert g.config().mode == "burn-in"  # dev tasks only; --shader-cache auto
    _, ok, detail = g.check_harness(REPO)
    assert ok, detail  # every slot has its runner


class FakeWorker:
    """A ready worker as the probes see it; ``broken`` names the probes that answer otherwise."""

    def __init__(self, home: Path, broken: Sequence[str] = ()) -> None:
        self.home, self.broken = home, set(broken)

    def __call__(self, argv: Sequence[str]) -> tuple[int, str]:
        line = " ".join(argv)
        if "is-enabled" in argv and "--user" in argv:
            return 0, "enabled"
        if "is-active" in argv:
            return 0, "active"
        if "show" in argv and "Environment" in argv:
            if "xauthority" in self.broken:
                return 0, "DISPLAY=:2"
            return 0, f"DISPLAY=:2 XAUTHORITY={self.home}/.Xauthority"
        if line.startswith("busctl"):
            return 0, 's "suspend"' if "logind" in self.broken else 's "ignore"'
        if "is-enabled" in argv:
            return 0, "\n".join(["masked"] * 5)
        if argv[0] == "nvidia-smi":
            return 0, "GPU 0: NVIDIA (UUID: x)"
        if "xdpyinfo" in argv:
            return (
                (1, "unable to open display")
                if "display" in self.broken
                else (0, "name of display: :2")
            )
        raise AssertionError(f"unexpected probe {line}")


def _env(g: Any, tmp_path: Path, broken: Sequence[str] = ()) -> Any:
    home, state = tmp_path / "home", tmp_path / "state"
    installer = g._installer()
    dest = home / ".config" / "systemd" / "user"
    dest.mkdir(parents=True)
    for name in installer.UNITS:
        (dest / name).write_text(installer.render(name, REPO, "/usr/bin/uv"), encoding="utf-8")
    (state / "daemon" / "campaigns").mkdir(parents=True)
    drop_in = tmp_path / "90-scenelab-unattended.conf"
    drop_in.write_text("[Login]\nHandleLidSwitch=ignore\n", encoding="utf-8")
    return g.Env(
        run=FakeWorker(home, broken),
        home=home,
        state=state,
        data=tmp_path,
        disk_free=lambda p: 500 * 10**9,
        worker_checks=lambda root: {
            "runtime_lock": {"verdict": "pass"},
            "orphans": {"verdict": "pass"},
        },
        boot_time=lambda: drop_in.stat().st_mtime + 60,
        uv="/usr/bin/uv",
        checkout=REPO,
        logind_drop_in=drop_in,
        out=tmp_path / "soak" / "raw",
    )


def test_the_preflight_passes_on_a_ready_worker_and_enables_the_campaign(tmp_path: Path) -> None:
    g = _soak()
    env = _env(g, tmp_path)
    results = g.preflight(REPO, env)
    assert [n for n, ok, _ in results if not ok] == [], results
    target = g.enable(REPO, env)
    assert target == env.state / "daemon" / "campaigns" / f"{g.SOAK_ID}.json"
    assert Campaign.from_json(json.loads(target.read_text(encoding="utf-8"))).enabled
    with pytest.raises(FileExistsError):
        g.enable(REPO, env)  # never replaced silently


@pytest.mark.parametrize(
    ("broken", "check"),
    [("xauthority", "xauthority"), ("logind", "logind"), ("display", "gpu_display")],
)
def test_the_preflight_fails_on_each_probe(tmp_path: Path, broken: str, check: str) -> None:
    g = _soak()
    results = {n: (ok, d) for n, ok, d in g.preflight(REPO, _env(g, tmp_path, [broken]))}
    assert [n for n, (ok, _) in results.items() if not ok] == [check], results


def test_the_preflight_fails_on_the_worker_state(tmp_path: Path) -> None:
    g = _soak()
    env = _env(g, tmp_path)
    (env.state / "worker-usage.log").write_text(
        "2026-11-09T18:40:00+11:00 QUEUE s3-other job (waiting for the worker lock)\n",
        encoding="utf-8",
    )
    (env.state / "daemon" / "campaigns" / "other.json").write_text(
        json.dumps(
            {
                "campaign_id": "other",
                "checkout": "/x",
                "benchmark_args": ["--out", "/x/raw"],
            }
        ),
        encoding="utf-8",
    )
    (env.state / "daemon" / "PAUSE").write_text("", encoding="utf-8")
    env.disk_free = lambda p: 10 * 10**9
    failed = {n: d for n, ok, d in g.preflight(REPO, env) if not ok}
    assert set(failed) == {"queue", "daemon", "disk"}
    assert "QUEUE s3-other" in failed["queue"]
    assert "PAUSE" in failed["daemon"] and "other.json is enabled" in failed["daemon"]
    unit = env.home / ".config" / "systemd" / "user" / "scenelab-campaign.service"
    unit.write_text("stale", encoding="utf-8")
    assert "differs" in g.check_units(REPO, env)[2]
