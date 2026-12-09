"""Bounded extension validation and staging (plan T10, offline half)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from scenelab.agents.implementation import ImplementationAgent
from scenelab.contracts.agents import AgentRole, InvocationContext
from scenelab.contracts.scene import validate_scene
from scenelab.workers.extensions import (
    GENERATED_PATH,
    ExtensionPolicy,
    ExtensionValidation,
    python_precheck,
    stage_extension,
    validate_extension,
)
from tests.fakes.models import FakeModelPort

REPO = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 10, 5, 12, 0, 0, tzinfo=UTC)

VALID_SOURCE = """using SceneLab.Extensions;

namespace SceneLab.Generated
{
    public sealed class GeneratedExtension : ISceneExtension
    {
        public ExtensionResult Apply(ExtensionContext context)
        {
            context.Lights["EntryProxyLight"].Intensity = 800.0f;
            return ExtensionResult.Success("entry proxy restored");
        }
    }
}
"""
DENIED_SOURCES = [
    "using System.IO;\n" + VALID_SOURCE,
    "using System.Net;\n" + VALID_SOURCE,
    VALID_SOURCE.replace("800.0f", "System.Diagnostics.Process.GetCurrentProcess().Id"),
    "using System.Reflection;\n" + VALID_SOURCE,
    VALID_SOURCE.replace("public sealed class", "public unsafe sealed class"),
    VALID_SOURCE.replace("GeneratedExtension", "RenamedExtension"),
    VALID_SOURCE.replace(": ISceneExtension", ""),
]


def _spec():  # type: ignore[no-untyped-def]
    import json

    return validate_scene(
        json.loads((REPO / "fixtures" / "scenes" / "pipe20.json").read_text(encoding="utf-8"))
    )


def _context() -> InvocationContext:
    return InvocationContext(
        run_id=uuid.uuid4(),
        agent_role=AgentRole.IMPLEMENTATION,
        idempotency_key="impl-1",
        policy_version="policy_v1",
        max_output_tokens=4096,
        deadline_at=NOW + timedelta(minutes=5),
    )


@pytest.mark.parametrize("source", DENIED_SOURCES)
def test_extension_denies_io_network_reflection(source):
    assert python_precheck(source, ExtensionPolicy())
    verdict = validate_extension(source, roslyn=False)
    assert not verdict.valid and verdict.errors


def test_extension_limits_lines_and_bytes():
    long_source = VALID_SOURCE + "\n// padding" * 250
    assert any("lines" in error for error in python_precheck(long_source, ExtensionPolicy()))
    fat_source = VALID_SOURCE + "\n// " + "x" * 10_100
    assert any("bytes" in error for error in python_precheck(fat_source, ExtensionPolicy()))
    assert validate_extension(long_source, roslyn=False).valid is False


def test_small_light_orientation_extension_passes_the_precheck():
    verdict = validate_extension(VALID_SOURCE, roslyn=False)
    assert verdict.valid, verdict.errors
    assert verdict.roslyn == "skipped"


def test_stage_extension_writes_the_workspace_and_pins_the_hash(tmp_path):
    verdict = validate_extension(VALID_SOURCE, roslyn=False)
    ref = stage_extension(tmp_path, VALID_SOURCE, verdict)
    written = tmp_path / GENERATED_PATH
    assert written.is_file()
    assert written.read_text(encoding="utf-8") == VALID_SOURCE
    from scenelab.contracts.common import sha256_hex as _sha

    assert ref.source_sha256 == _sha(VALID_SOURCE)
    assert ref.entry_type == "GeneratedExtension"
    assert ref.validator_policy_version == verdict.policy_version
    with pytest.raises(ValueError):
        stage_extension(tmp_path, "bad", ExtensionValidation(valid=False, policy_version="v1"))


def test_implementation_agent_defaults_to_the_deterministic_builder():
    model = FakeModelPort()
    model.always(
        AgentRole.IMPLEMENTATION, {"rationale": "typed patch is enough", "extension_source": None}
    )
    agent = ImplementationAgent(model)
    plan = agent.prepare(_spec(), None, _context())
    assert plan.extension_source is None and plan.extension_ref is None
    assert plan.builder_version == "scenelab.builder.v2"


def test_implementation_agent_rejects_an_unsafe_extension_proposal():
    model = FakeModelPort()
    model.always(
        AgentRole.IMPLEMENTATION,
        {"rationale": "needs file access", "extension_source": "using System.IO;\n" + VALID_SOURCE},
    )
    agent = ImplementationAgent(
        model,
        validator=lambda source, policy: validate_extension(source, policy, roslyn=False),
    )
    plan = agent.prepare(_spec(), None, _context())
    assert plan.extension_source is None and plan.extension_ref is None
    assert "extension rejected" in plan.rationale


def test_implementation_agent_accepts_a_valid_bounded_extension():
    model = FakeModelPort()
    model.always(
        AgentRole.IMPLEMENTATION,
        {"rationale": "restore the entry light", "extension_source": VALID_SOURCE},
    )
    agent = ImplementationAgent(
        model,
        validator=lambda source, policy: validate_extension(source, policy, roslyn=False),
    )
    plan = agent.prepare(_spec(), None, _context())
    assert plan.extension_source == VALID_SOURCE
    assert plan.extension_ref is not None
    from scenelab.contracts.common import sha256_hex

    assert plan.extension_ref.source_sha256 == sha256_hex(VALID_SOURCE)


@pytest.mark.dotnet
def test_roslyn_validator_runs_or_skips_when_unavailable():
    wrapper = (
        REPO / "scripts" / ("dotnet.cmd" if __import__("sys").platform == "win32" else "dotnet.sh")
    )
    if not wrapper.is_file():
        pytest.skip("repo-local dotnet wrapper is absent")
    verdict = validate_extension(VALID_SOURCE, roslyn=True, timeout_s=300)
    if verdict.roslyn == "unavailable":
        # A skip, not a pass, so the run's summary shows it: linux_setup.md step 4 installs the SDK.
        pytest.skip(f"the Roslyn validator is unavailable: {verdict.roslyn_detail}")
    assert verdict.roslyn == "passed", verdict.roslyn_detail
    assert verdict.valid, verdict.errors
