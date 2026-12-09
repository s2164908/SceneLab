"""Load the frozen Stage 3.1 role prompts."""

from __future__ import annotations

from pathlib import Path

from scenelab.contracts.common import sha256_hex
from scenelab.paths import prompts_dir

PROMPTS_V3: Path = prompts_dir() / "v3"
ROLE_PROMPTS = ("compiler", "planner", "evolution")


def load_prompt(role: str) -> tuple[str, str]:
    """A role's system text (shared preamble, role text) and the complete text's SHA-256."""
    if role not in ROLE_PROMPTS:
        raise ValueError(f"unknown Stage 3.1 prompt {role!r}")
    shared = (PROMPTS_V3 / "_shared.md").read_text(encoding="utf-8")
    specific = (PROMPTS_V3 / f"{role}.md").read_text(encoding="utf-8")
    text = shared.rstrip() + "\n\n" + specific.rstrip() + "\n"
    if role == "compiler":
        from scenelab.stage31.compile_guide import render_compile_guide

        text += "\n" + render_compile_guide()
    return text, sha256_hex(text.encode("utf-8"))


def prompt_hashes() -> dict[str, str]:
    return {role: load_prompt(role)[1] for role in ROLE_PROMPTS}


__all__ = ["PROMPTS_V3", "ROLE_PROMPTS", "load_prompt", "prompt_hashes"]
