"""S* and S*-struct's system prompt is built from MA's frozen role prompts (03 §6.2; S3-B15)."""

from __future__ import annotations

from pathlib import Path

from scripts import build_single_agent_prompt as b

REPO = Path(__file__).resolve().parents[2]


def test_the_committed_prompt_is_the_built_one() -> None:
    assert b.OUT.read_text(encoding="utf-8") == b.build(), (
        "run scripts/build_single_agent_prompt.py"
    )


def test_every_ma_role_prompt_is_in_it_verbatim() -> None:
    text = b.build()
    for name, heading in b.SECTIONS:
        assert (b.BASE / name).read_text(encoding="utf-8").strip() in text, name
        assert f"## {heading}" in text
    assert {name for name, _ in b.SECTIONS} == {
        p.name
        for p in b.BASE.glob("*.md")
        if not p.name.startswith(("_", "single_agent")) and p.name not in b.NOT_CELL_ROLES
    }, "a new MA role prompt must be added to the single-agent prompt too"


def test_only_the_reply_sentence_of_the_shared_preamble_is_replaced() -> None:
    text = b.build()
    shared = (b.BASE / "_shared.md").read_text(encoding="utf-8")
    assert b.REPLY_SENTENCE not in text
    assert shared.replace(b.REPLY_SENTENCE, "").strip().split("\n")[0] in text
    for tool in (
        "list_candidates",
        "validate_patch",
        "submit_job",
        "read_gate_report",
        "submit_final",
    ):
        assert tool in b.HEADER


def test_the_pinned_caps_serialise() -> None:
    import json

    from scenelab.runs_v2.caps import Budget, caps_for

    caps = {k: v for k, v in vars(Budget(caps_for("S*")).caps).items() if not k.startswith("_")}
    assert json.loads(json.dumps(caps, default=str))["usd"]
