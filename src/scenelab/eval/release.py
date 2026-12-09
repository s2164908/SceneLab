"""Release manifest and verification (plan T20).

A release manifest names the source revision, the runtime/model/schema/policy hashes, the datasets and
documents, the smoke/reference evidence, every accepted demonstration (as a bundle) and the evaluation
outputs. :func:`verify_release` resolves every reference against real files and fails on a mismatch.

It distinguishes three outcomes, and never lets one pass for another:

* a **failed** check: something the manifest claims is false (a hash that does not resolve, a bundle
  that does not verify, a credential in an exported file, a missing limitation, simulated evidence behind
  an accepted demonstration);
* an **incomplete** marker: a check that has not been executed (a colleague's clean replay, the human
  calibration that freezes V, a real A/B run). It is listed, never silently dropped, and
  ``require_complete`` turns any of them into a failure;
* a **passed** check.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from scenelab.contracts.errors import ErrorCode
from scenelab.eval.release_assets import ReleaseAsset

REPO = Path(__file__).resolve().parents[3]
MANIFEST_SCHEMA = "1.0"

# Topics docs/limitations.md must name (plan T20): each is a label and a pattern that must match.
REQUIRED_LIMITATIONS: dict[str, str] = {
    "kinematic or simple motion": r"kinematic[^.\n]{0,80}simple motion|simple[^.\n]{0,40}kinematic",
    "the URP light proxy": r"URP light proxy",
    "a single benchmark family": r"single benchmark family",
    "uncalibrated statistical generalization": (
        r"uncalibrated[^.\n]{0,60}(statistical )?generali[sz]ation|generali[sz]ation[^.\n]{0,40}uncalibrated"
    ),
}
# Sections docs/operator_guide.md must carry (plan T20: start/restart/cancel/recover/replay).
REQUIRED_PROCEDURES: dict[str, str] = {
    "start": r"##\s+\d*\.?\s*Running things|##\s+\d*\.?\s*Services",
    "restart": r"\*\*Restart or crash\.\*\*",
    "cancel": r"\*\*Cancel\.\*\*",
    "recover": r"recover-run",
    "replay": r"\*\*Replay and verification\.\*\*",
    "failure codes": r"##\s+\d*\.?\s*Failure codes",
    "cost and licence": r"##\s+\d*\.?\s*Cost and licence",
}
# Credential-shaped strings that must never appear in an exported file.
_SECRET_PATTERNS: dict[str, re.Pattern[str]] = {
    "an API key": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    "a bearer token": re.compile(r"[Bb]earer\s+[A-Za-z0-9._~+/=-]{24,}"),
    "a key assignment": re.compile(
        r"(?i)\b(api[_-]?key|secret|password|token)\b\s*[=:]\s*[\"']?[A-Za-z0-9_./+=-]{16,}"
    ),
    "a database URL with a password": re.compile(
        r"postgres(?:ql)?(?:\+\w+)?://[^\s:@/]+:[^\s@/]{3,}@"
    ),
}
_SECRET_KEY = re.compile(r"(?i)(KEY|TOKEN|SECRET|PASSWORD)")
_SCANNED_SUFFIXES = {
    ".json",
    ".md",
    ".yaml",
    ".yml",
    ".txt",
    ".csv",
    ".jsonl",
    ".ps1",
    ".cmd",
    ".toml",
}
_SKIPPED_PARTS = {"evidence", ".git", ".venv", "node_modules", "store", "workspaces", "workspace"}


class Reference(BaseModel):
    """A file and the SHA-256 the manifest says it has."""

    model_config = ConfigDict(extra="forbid")
    path: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class Demonstration(BaseModel):
    """One accepted demonstration, as the bundle that backs it.

    ``asset`` says where the bundle is published (DEC-13), for a clone that does not hold it:
    ``scenelab verify-release --fetch-assets`` restores it from there before verifying.
    """

    model_config = ConfigDict(extra="forbid")
    name: str
    bundle_path: str
    bundle_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    defect_class: str | None = None
    asset: ReleaseAsset | None = None


class Incomplete(BaseModel):
    model_config = ConfigDict(extra="forbid")
    check: str
    reason: str


class ReleaseManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: str = MANIFEST_SCHEMA
    version: str
    source_revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    runtime_lock_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    models_lock_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    policy_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    schema_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    rubric_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    calibration_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    datasets: list[Reference] = Field(default_factory=list)
    documents: list[Reference] = Field(default_factory=list)
    smoke: list[Reference] = Field(default_factory=list)
    references: list[Reference] = Field(default_factory=list)
    evaluation_outputs: list[Reference] = Field(default_factory=list)
    demonstrations: list[Demonstration] = Field(default_factory=list)
    scanned: list[str] = Field(default_factory=list, description="extra paths to scan for secrets")
    incomplete: list[Incomplete] = Field(default_factory=list)


@dataclass
class Check:
    name: str
    passed: bool
    detail: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "passed": self.passed, "detail": self.detail}


@dataclass
class ReleaseVerification:
    checks: list[Check] = field(default_factory=list)
    incomplete: list[Incomplete] = field(default_factory=list)
    require_complete: bool = False

    @property
    def failed(self) -> list[Check]:
        return [check for check in self.checks if not check.passed]

    @property
    def complete(self) -> bool:
        return not self.incomplete

    @property
    def ok(self) -> bool:
        return not self.failed and (self.complete or not self.require_complete)

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "complete": self.complete,
            "checks": [check.as_dict() for check in self.checks],
            "failed": [check.name for check in self.failed],
            "incomplete": [item.model_dump() for item in self.incomplete],
        }


def _sha256_file(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _git(root: Path, *args: str) -> str | None:
    try:
        completed = subprocess.run(
            ["git", *args],
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return completed.stdout.strip() if completed.returncode == 0 else None


def build_manifest(
    root: Path,
    *,
    version: str,
    demonstrations: list[Demonstration],
    smoke: list[str],
    references: list[str],
    evaluation_outputs: list[str],
    incomplete: list[Incomplete],
    rubric_sha256: str | None = None,
    calibration_sha256: str | None = None,
) -> ReleaseManifest:
    """Assemble a manifest from the repository as it is now; verification still decides if it holds."""
    index = json.loads((root / "schemas" / "v1" / "index.json").read_text(encoding="utf-8"))
    revision = _git(root, "rev-parse", "HEAD") or "0" * 40

    def refs(paths: list[str]) -> list[Reference]:
        return [Reference(path=p, sha256=_sha256_file(root / p) or "0" * 64) for p in paths]

    datasets = sorted(
        str(p.relative_to(root)).replace("\\", "/") for p in (root / "benchmarks").glob("*.jsonl")
    )
    documents = [
        "README.md",
        "docs/status.md",
        "docs/operator_guide.md",
        "docs/limitations.md",
        "docs/benchmark.md",
        "docs/unity_io_contract.md",
        "plan.md",
    ]
    return ReleaseManifest(
        version=version,
        source_revision=revision,
        runtime_lock_sha256=_sha256_file(root / "config/runtime.lock.json") or "0" * 64,
        models_lock_sha256=_sha256_file(root / "config/models.v2.lock.json") or "0" * 64,
        policy_sha256=_sha256_file(root / "config/policy.yaml") or "0" * 64,
        schema_set_sha256=str(index["set_sha256"]),
        rubric_sha256=rubric_sha256,
        calibration_sha256=calibration_sha256,
        datasets=refs(datasets),
        documents=refs(documents),
        smoke=refs(smoke),
        references=refs(references),
        evaluation_outputs=refs(evaluation_outputs),
        demonstrations=demonstrations,
        incomplete=incomplete,
    )


def verify_release(
    manifest: ReleaseManifest, root: Path | None = None, *, require_complete: bool = False
) -> ReleaseVerification:
    """Resolve every reference in ``manifest`` against ``root``; see the module docstring."""
    root = root or REPO
    result = ReleaseVerification(
        incomplete=list(manifest.incomplete), require_complete=require_complete
    )

    def check(name: str, passed: bool, detail: str = "") -> None:
        result.checks.append(Check(name, passed, detail))

    _check_revision(manifest, root, check)
    for label, relative, expected in (
        ("runtime lock", "config/runtime.lock.json", manifest.runtime_lock_sha256),
        ("models lock", "config/models.v2.lock.json", manifest.models_lock_sha256),
        ("policy", "config/policy.yaml", manifest.policy_sha256),
    ):
        actual = _sha256_file(root / relative)
        check(f"{label} hash resolves", actual == expected, f"{relative}: {actual}")
    index = _read_json(root / "schemas" / "v1" / "index.json")
    check(
        "schema set hash resolves",
        index is not None and index.get("set_sha256") == manifest.schema_set_sha256,
        "schemas/v1/index.json",
    )
    for group, references in (
        ("dataset", manifest.datasets),
        ("document", manifest.documents),
        ("smoke evidence", manifest.smoke),
        ("reference evidence", manifest.references),
        ("evaluation output", manifest.evaluation_outputs),
    ):
        for reference in references:
            actual = _sha256_file(root / reference.path)
            check(f"{group} {reference.path} resolves", actual == reference.sha256, str(actual))
    _check_documents(root, check)
    _check_demonstrations(manifest, root, check, result)
    _check_secrets(manifest, root, check)
    if manifest.rubric_sha256 is None or manifest.calibration_sha256 is None:
        _mark(
            result,
            "human_calibration",
            "the frozen V rubric and calibration hashes are not set (T11)",
        )
    for item in manifest.incomplete:
        if not item.reason.strip():
            check(f"incomplete marker {item.check} has a reason", False)
    return result


def _mark(result: ReleaseVerification, name: str, reason: str) -> None:
    if all(item.check != name for item in result.incomplete):
        result.incomplete.append(Incomplete(check=name, reason=reason))


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def _check_revision(manifest: ReleaseManifest, root: Path, check: Any) -> None:
    known = _git(root, "cat-file", "-t", manifest.source_revision)
    check(
        "source revision is a commit in this repository",
        known == "commit",
        manifest.source_revision,
    )


def _check_documents(root: Path, check: Any) -> None:
    limitations = _read_text(root / "docs" / "limitations.md")
    for label, pattern in REQUIRED_LIMITATIONS.items():
        found = limitations is not None and re.search(pattern, limitations, re.IGNORECASE)
        check(f"limitations name {label}", bool(found))
    guide = _read_text(root / "docs" / "operator_guide.md")
    for label, pattern in REQUIRED_PROCEDURES.items():
        found = guide is not None and re.search(pattern, guide)
        check(f"operator guide covers {label}", bool(found))
    missing = [code for code in ErrorCode if guide is None or code.value not in guide]
    check(
        "operator guide lists every run failure code",
        not missing,
        ", ".join(m.value for m in missing),
    )


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def _check_demonstrations(
    manifest: ReleaseManifest, root: Path, check: Any, result: ReleaseVerification
) -> None:
    from scenelab.orchestration.bundle import verify_bundle

    if not manifest.demonstrations:
        _mark(result, "accepted_demonstrations", "no accepted real demonstration is listed yet")
    for demo in manifest.demonstrations:
        directory = root / demo.bundle_path
        listing = _read_json(directory / "bundle.json")
        if listing is None:
            hint = (
                f"{demo.bundle_path}; it is published as {demo.asset.name} on release "
                f"{demo.asset.tag}: run verify-release --fetch-assets"
                if demo.asset is not None
                else demo.bundle_path
            )
            check(f"demonstration {demo.name} has a bundle", False, hint)
            continue
        check(
            f"demonstration {demo.name} bundle hash matches the manifest",
            listing.get("bundle_sha256") == demo.bundle_sha256,
        )
        verification = verify_bundle(directory, require_evidence=True, allow_simulated=False)
        check(
            f"demonstration {demo.name} bundle verifies",
            verification.ok,
            "; ".join(verification.problems),
        )
        check(f"demonstration {demo.name} is accepted", bool(listing.get("accepted")))
        check(
            f"demonstration {demo.name} has three replay episodes",
            sorted(listing.get("replay_seeds", [])) == [11, 22, 33],
        )
        check(f"demonstration {demo.name} is not simulated", not listing.get("simulated"))
        check(
            f"demonstration {demo.name} carries raw evidence",
            bool(listing.get("evidence_included")) and bool(listing.get("evidence")),
        )
        if not listing.get("v_calibrated"):
            _mark(
                result,
                f"frozen_v:{demo.name}",
                "this demonstration was judged by an uncalibrated V, so it is not a release-grade acceptance",
            )


def _check_secrets(manifest: ReleaseManifest, root: Path, check: Any) -> None:
    targets: set[Path] = set()
    for group in (
        manifest.datasets,
        manifest.documents,
        manifest.smoke,
        manifest.references,
        manifest.evaluation_outputs,
    ):
        targets.update(root / ref.path for ref in group)
    for demo in manifest.demonstrations:
        targets.update(_scannable_files(root / demo.bundle_path))
    for extra in (*manifest.scanned, "n8n"):
        targets.update(_scannable_files(root / extra))
    leaked_values = _local_secret_values(root)
    problems: list[str] = []
    for path in sorted(targets):
        text = _read_text(path)
        if text is None:
            continue
        for label, pattern in _SECRET_PATTERNS.items():
            match = pattern.search(text)
            if match:
                problems.append(f"{path.relative_to(root).as_posix()}: {label}")
        for value in leaked_values:
            if value in text:
                problems.append(f"{path.relative_to(root).as_posix()}: a value from .env")
    check("no credential appears in an exported file", not problems, "; ".join(problems[:5]))


def _scannable_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    if not path.is_dir():
        return []
    return [
        found
        for found in path.rglob("*")
        if found.is_file()
        and found.suffix.lower() in _SCANNED_SUFFIXES
        and not (_SKIPPED_PARTS & set(found.relative_to(path).parts))
    ]


def _local_secret_values(root: Path) -> list[str]:
    """Values (8+ characters) from the git-ignored .env, so a copied credential is caught by value."""
    text = _read_text(root / ".env")
    if text is None:
        return []
    values = []
    for line in text.splitlines():
        if line.strip().startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        value = value.strip().strip("\"'")
        # Only credential-named keys: a database name or image tag would match ordinary prose.
        if _SECRET_KEY.search(name) and len(value) >= 8:
            values.append(value)
    return values


def load_manifest(path: Path) -> ReleaseManifest:
    return ReleaseManifest.model_validate_json(Path(path).read_text(encoding="utf-8"))


def dump_manifest(manifest: ReleaseManifest) -> str:
    return json.dumps(manifest.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"
