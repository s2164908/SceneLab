"""Shared fixture of the offline checks of the v2 template's pure C# (S3-B23, S3-B27)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[2]
TOOL = REPO / "tools" / "SceneSpecV2Check"


@pytest.fixture(scope="module")
def check() -> Any:
    wrapper = REPO / "scripts" / ("dotnet.cmd" if sys.platform == "win32" else "dotnet.sh")
    if not wrapper.is_file():
        pytest.skip("repo-local dotnet wrapper is absent")
    build = subprocess.run(
        [str(wrapper), "build", str(TOOL), "--nologo", "-v", "quiet"],
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    if build.returncode == 127:
        # A skip, not a pass, so the summary shows it: linux_setup.md step 4 installs the SDK.
        pytest.skip(f"the repo-local .NET SDK is unavailable: {build.stderr.strip()}")
    assert build.returncode == 0, build.stdout + build.stderr
    dll = TOOL / "bin" / "Debug" / "net8.0" / "SceneSpecV2Check.dll"

    def run(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(wrapper), str(dll), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
            check=False,
        )

    return run
