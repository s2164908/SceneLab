"""The worker's systemd user units and their installer (S3-B06, OD-8)."""

from __future__ import annotations

import configparser
import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

REPO = Path(__file__).resolve().parents[2]


def _installer() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "install_worker_units", REPO / "scripts" / "install_worker_units.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _unit(text: str) -> configparser.ConfigParser:
    parser = configparser.ConfigParser(strict=False, interpolation=None)
    parser.optionxform = str  # type: ignore[assignment,method-assign]
    parser.read_string(text)
    return parser


@pytest.mark.parametrize("name", _installer().UNITS)
def test_every_unit_renders_completely(name: str) -> None:
    text = _installer().render(name, Path("/srv/checkout"), "/opt/uv")
    assert "@" not in text.replace("%h", "")
    parsed = _unit(text)
    assert parsed.has_section("Unit")


def test_the_daemon_unit_stops_gracefully_and_reads_env_from_its_checkout() -> None:
    unit = _unit(_installer().render("scenelab-campaign.service", Path("/srv/checkout"), "/opt/uv"))
    service = unit["Service"]
    assert service["ExecStart"] == "/opt/uv run --frozen --env-file .env scenelab daemon run"
    assert service["WorkingDirectory"] == "/srv/checkout"
    assert service["Environment"] == "DISPLAY=:2 XAUTHORITY=%h/.Xauthority"
    assert service["KillMode"] == "mixed"  # SIGTERM to the daemon only: it drains its chunk
    assert service["Restart"] == "on-failure"
    assert unit["Install"]["WantedBy"] == "default.target"


def test_the_x11_unit_never_replaces_a_running_display() -> None:
    unit = _unit(_installer().render("scenelab-x11.service", Path("/c"), "uv"))
    start = unit["Service"]["ExecStart"]
    leave_alone = 'if xdpyinfo -display :2 >/dev/null 2>&1; then echo ":2 already answers: left alone"; exit 0; fi'
    assert start.startswith("/bin/bash -c '" + leave_alone)


def test_the_x11_unit_writes_no_log_file_needs_no_password_and_opens_no_port() -> None:
    """25 Oct 2026: TigerVNC was removed because ``tigervncserver``'s log files grew on the root disk."""
    unit = _unit(_installer().render("scenelab-x11.service", Path("/c"), "uv"))
    service = unit["Service"]
    start = service["ExecStart"]
    assert "tigervncserver" not in start and ".log" not in start and "logFile" not in start
    assert service["StandardOutput"] == service["StandardError"] == "journal"
    assert (
        '-Log "*:stderr:30"' in start
    )  # the server's log to stderr: the journal, capped by journald
    server = start.split("/usr/bin/Xtigervnc ", 1)[1].split(" &", 1)[0].split()
    assert server[0] == ":2" and server[server.index("-auth") + 1] == "%h/.Xauthority"
    assert server[server.index("-rfbport") + 1] == "-1"  # no VNC TCP port
    assert server[server.index("-nolisten") + 1] == "tcp"  # no X TCP listener
    assert server[server.index("-rfbunixpath") + 1].startswith("%t/")  # the private runtime dir
    assert server[server.index("-rfbunixmode") + 1] == "0600"
    assert server[server.index("-SecurityTypes") + 1] == "VncAuth"  # never None
    assert "PasswordFile" not in start and "vncpasswd" not in start and "mcookie" not in start
    assert "the operator adds one" in start  # no cookie: refuse, never create one
    # XFCE on :2 only, never on the GNOME session's Wayland display or bus (25 Oct: its panel tried to attach to it)
    assert service["Environment"].split() == [
        "DISPLAY=:2",
        "XAUTHORITY=%h/.Xauthority",
        "XDG_SESSION_TYPE=x11",
        "XDG_CURRENT_DESKTOP=XFCE",
        "GDK_BACKEND=x11",
        "QT_QPA_PLATFORM=xcb",
    ]
    assert service["UnsetEnvironment"].split() == [
        "WAYLAND_DISPLAY",
        "DBUS_SESSION_BUS_ADDRESS",
        "SESSION_MANAGER",
    ]
    assert start.endswith(
        "dbus-run-session -- startxfce4 & wait $$x'"
    )  # lives as long as its server


def test_the_installer_writes_nothing_on_a_dry_run_and_never_starts_a_unit(tmp_path: Path) -> None:
    installer = _installer()
    dest, state = tmp_path / "units", tmp_path / "state"
    args = [
        "--checkout",
        str(tmp_path),
        "--uv",
        "/opt/uv",
        "--dest",
        str(dest),
        "--state",
        str(state),
    ]
    assert installer.main([*args, "--dry-run"]) == 0
    assert not dest.exists() and not state.exists()
    assert installer.main(args) == 0
    assert sorted(p.name for p in dest.iterdir()) == sorted(installer.UNITS)
    assert (state / "campaigns").is_dir()
    assert installer.main(args) == 0  # unchanged on a second run
    (dest / "scenelab-campaign.service").write_text("edited by hand\n", encoding="utf-8")
    assert installer.main(args) == 1  # refuses to overwrite without --force


def test_the_mirror_unit_copies_the_small_set_of_the_pilot_and_the_dec9_rerun_to_the_system_disk() -> (
    None
):
    text = _installer().render("scenelab-mirror.service", Path("/srv/checkout"), "/opt/uv")
    start = next(
        line for line in text.splitlines() if line.startswith("ExecStart=") and "mirror run" in line
    )
    assert "--small-set pilot-v1=/data/scenelab-evidence/pilot-v1/raw" in start
    assert "--small-set dec9-rerun-r1=/data/scenelab-evidence/dec9-rerun-r1" in start
    # A second device from /data: the system disk's state directory, never a path under /data.
    assert "--system-dest %h/.local/state/scenelab/small-sets" in start
    assert "/data/scenelab-mirror/small-sets" not in start
    # Idle priority, like the rest of the mirror: the pilot's chunks come first.
    assert "Nice=19" in text and "IOSchedulingClass=idle" in text


def test_every_unit_that_sets_a_display_also_names_its_cookie() -> None:
    """The user manager's XAUTHORITY is the GNOME session's; :2 refuses it (18 Oct reboot).

    A unit that can launch Unity or probe the display sets DISPLAY; none may do so without XAUTHORITY.
    """
    seen = []
    for name in _installer().UNITS:
        text = _installer().render(name, Path("/srv/checkout"), "/opt/uv")
        if "DISPLAY=" in text:
            seen.append(name)
            assert "XAUTHORITY=%h/.Xauthority" in text, name
    assert seen == [
        "scenelab-x11.service",  # since 25 Oct: it probes :2 and starts XFCE on it
        "scenelab-campaign.service",
        "scenelab-integrity.service",
    ]


def test_the_pilot_relaunch_line_names_the_cookie_of_display_2() -> None:
    script = (REPO / "deploy" / "carryover" / "pilot-relaunch.sh").read_text(encoding="utf-8")
    assert "--setenv=DISPLAY=:2 --setenv=XAUTHORITY=$HOME/.Xauthority" in script
