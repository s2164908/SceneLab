"""Bounded generated-C# extension validation and staging (plan T10, offline half).

Layered: a deterministic Python pre-check always runs and is authoritative for the bans and limits;
the Roslyn tool adds real compilation+reference checks when the repo-local .NET SDK and its NuGet
packages are available. A validator that cannot run is reported as ``unavailable``, never as a pass.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Literal

from pydantic import Field

from scenelab.contracts.agents import check_extension_source_limits
from scenelab.contracts.common import ContractModel, SchemaVersion, sha256_hex
from scenelab.contracts.scene import ExtensionRef

VALIDATOR_POLICY_VERSION = "extension_policy_v1"
BANNED_NAMESPACES = (
    "System.IO",
    "System.Net",
    "System.Reflection",
    "System.Diagnostics",
    "System.Runtime.InteropServices",
    "System.Threading",
    "System.Runtime.Loader",
    "System.Security",
    "UnityEditor",
    "UnityEngine",
)
BANNED_TOKENS = (
    "Process",
    "Assembly",
    "Activator",
    "Marshal",
    "DllImport",
    "unsafe",
    "dynamic",
    "Thread",
    "Socket",
    "File.",
    "Directory.",
    "Path.",
    "GetType(",
)
GENERATED_PATH = "Assets/SceneLab/Generated/GeneratedExtension.cs"


class ExtensionPolicy(ContractModel):
    schema_version: SchemaVersion = "1.0"
    policy_version: str = VALIDATOR_POLICY_VERSION
    max_lines: int = 200
    max_bytes: int = 10_000
    banned_namespaces: list[str] = Field(default_factory=lambda: list(BANNED_NAMESPACES))
    banned_tokens: list[str] = Field(default_factory=lambda: list(BANNED_TOKENS))
    require_roslyn: bool = False


class ExtensionValidation(ContractModel):
    valid: bool
    policy_version: str
    errors: list[str] = Field(default_factory=list)
    roslyn: Literal["passed", "failed", "unavailable", "skipped"] = "skipped"
    roslyn_detail: str | None = None


def python_precheck(source: str, policy: ExtensionPolicy) -> list[str]:
    """Deterministic bans and limits: the layer that always runs."""
    errors: list[str] = []
    try:
        check_extension_source_limits(source)
    except ValueError as exc:
        errors.append(str(exc))
    lines = source.replace("\r\n", "\n").split("\n")
    if len(lines) > policy.max_lines:
        errors.append(f"source exceeds {policy.max_lines} lines")
    if len(source.encode("utf-8")) > policy.max_bytes:
        errors.append(f"source exceeds {policy.max_bytes} UTF-8 bytes")
    for match in re.finditer(r"^\s*using\s+([A-Za-z0-9_.]+)\s*;", source, re.MULTILINE):
        name = match.group(1)
        if any(
            name == banned or name.startswith(banned + ".") for banned in policy.banned_namespaces
        ):
            errors.append(f"using {name} is not permitted")
    for token in policy.banned_tokens:
        if token in source:
            errors.append(f"token {token!r} is not permitted")
    if not re.search(r"\bclass\s+GeneratedExtension\b", source):
        errors.append("a class named GeneratedExtension is required")
    if "ISceneExtension" not in source:
        errors.append("GeneratedExtension must implement ISceneExtension")
    if "Apply(" not in source or "ExtensionResult" not in source:
        errors.append(
            "GeneratedExtension must implement Apply(ExtensionContext) -> ExtensionResult"
        )
    return errors


def _extension_api_path() -> Path:
    from scenelab.paths import repo_root

    return (
        repo_root()
        / "UnityProject"
        / "Assets"
        / "SceneLab"
        / "Runtime"
        / "Extensions"
        / "ExtensionApi.cs"
    )


def _run_roslyn(
    source: str, policy: ExtensionPolicy, *, timeout_s: float
) -> tuple[Literal["passed", "failed", "unavailable"], str | None]:
    """Return (status, detail) where status is passed/failed/unavailable."""
    from scenelab.paths import repo_root

    repo = repo_root()
    wrapper = (
        repo / "scripts" / "dotnet.cmd"
        if sys.platform == "win32"
        else repo / "scripts" / "dotnet.sh"
    )
    if not wrapper.is_file():
        return "unavailable", "the repo-local dotnet wrapper is missing"
    project = repo / "tools" / "ExtensionValidator"
    if not project.is_dir():
        return "unavailable", "tools/ExtensionValidator is missing"
    api = _extension_api_path()
    if not api.is_file():
        return "unavailable", "the extension API source is missing"
    with tempfile.TemporaryDirectory(prefix="extval-") as temporary:
        root = Path(temporary)
        source_path = root / "GeneratedExtension.cs"
        policy_path = root / "policy.json"
        source_path.write_text(source, encoding="utf-8", newline="\n")
        policy_path.write_text(
            json.dumps(
                {
                    "max_lines": policy.max_lines,
                    "max_bytes": policy.max_bytes,
                    "banned_namespaces": policy.banned_namespaces,
                    "banned_types": ["System.IO.File", "System.Diagnostics.Process"],
                }
            ),
            encoding="utf-8",
        )
        command = [
            str(wrapper),
            "run",
            "--project",
            str(project),
            "--",
            str(source_path),
            str(api),
            str(policy_path),
        ]
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_s,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return "unavailable", f"{type(exc).__name__}: {exc}"
    if completed.returncode == 0:
        return "passed", None
    if completed.returncode == 1:
        try:
            payload = json.loads(completed.stdout.strip().splitlines()[-1])
            errors = "; ".join(str(item) for item in payload.get("errors", []))[:1000]
        except (ValueError, IndexError):
            errors = completed.stdout.strip()[:1000]
        return "failed", errors or "the Roslyn validator rejected the source"
    detail = (completed.stderr or completed.stdout).strip()[:1000]
    return "unavailable", f"dotnet exited {completed.returncode}: {detail}"


def validate_extension(
    source: str,
    policy: ExtensionPolicy | None = None,
    *,
    roslyn: bool = True,
    timeout_s: float = 180.0,
) -> ExtensionValidation:
    policy = policy or ExtensionPolicy()
    errors = python_precheck(source, policy)
    status: Literal["passed", "failed", "unavailable", "skipped"] = "skipped"
    detail: str | None = None
    if roslyn and not errors:
        status, detail = _run_roslyn(source, policy, timeout_s=timeout_s)
        if status == "failed" and detail:
            errors.append(detail)
    if status == "unavailable" and policy.require_roslyn:
        errors.append(f"roslyn validator required but unavailable: {detail}")
    return ExtensionValidation(
        valid=not errors,
        policy_version=policy.policy_version,
        errors=errors,
        roslyn=status,
        roslyn_detail=detail,
    )


def stage_extension(workspace: Path, source: str, validation: ExtensionValidation) -> ExtensionRef:
    """Write the accepted extension into the disposable workspace and pin its hash."""
    if not validation.valid:
        raise ValueError("cannot stage an extension that failed validation")
    destination = workspace / GENERATED_PATH
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(source, encoding="utf-8", newline="\n")
    digest = sha256_hex(source)
    return ExtensionRef(
        source_sha256=digest,
        artifact_id=uuid.uuid5(uuid.NAMESPACE_URL, f"extension:{digest}"),
        entry_type="GeneratedExtension",
        validator_policy_version=validation.policy_version,
    )
