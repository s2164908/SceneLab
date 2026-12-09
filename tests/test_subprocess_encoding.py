"""Subprocess output is never decoded with the console's code page.

The Windows host's locale decodes with cp1252 (or another ANSI code page), so a tool that prints UTF-8
(a localised ``dotnet`` message, a path with non-ASCII characters) made the reader thread of
``subprocess.run(..., text=True)`` raise ``UnicodeDecodeError`` and lose the output.  Every text-mode
subprocess call in the source must say how it decodes.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "scenelab"
V4_SCRIPTS = ROOT / "scripts"
CALLS = {"run", "Popen", "check_output", "check_call"}


def _text_mode_calls_without_encoding(
    paths: list[Path] | None = None, base: Path = SOURCE
) -> list[str]:
    offenders: list[str] = []
    for path in sorted(SOURCE.rglob("*.py")) if paths is None else paths:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            owner = node.func.value
            if not (
                isinstance(owner, ast.Name) and owner.id == "subprocess" and node.func.attr in CALLS
            ):
                continue
            keywords = {kw.arg: kw.value for kw in node.keywords if kw.arg}
            text_mode = any(
                isinstance(keywords.get(name), ast.Constant) and keywords[name].value is True  # type: ignore[attr-defined]
                for name in ("text", "universal_newlines")
            )
            if text_mode and "encoding" not in keywords:
                offenders.append(f"{path.relative_to(base)}:{node.lineno}")
    return offenders


def test_every_text_mode_subprocess_call_names_its_encoding():
    assert _text_mode_calls_without_encoding() == []


def test_every_text_mode_subprocess_call_in_the_v4_scripts_names_its_encoding():
    """The ISARC27 v4 tools run on the Windows host too; scripts/v4_*.py are held to the same rule as src/."""
    scripts = sorted(V4_SCRIPTS.glob("v4_*.py"))
    assert scripts, "no scripts/v4_*.py found"
    assert _text_mode_calls_without_encoding(scripts, ROOT) == []
