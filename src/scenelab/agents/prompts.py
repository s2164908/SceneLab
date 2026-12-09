"""Prompt templates: static instruction text with a provenance hash (plan T07/T12).

A template is the *only* instruction channel of an agent call.  It is sent verbatim as
``payload["system"]``; everything that varies (the user prompt, goals, evidence, search questions)
travels as JSON in ``payload["input"]`` and is therefore delimited data.  Because the text is never
interpolated, ``sha256`` is both the ``prompt_template_sha256`` recorded in provenance and the
``prompt_hash`` the model gateway stores in its invocation ledger.

Templates are hashed over their LF bytes.  ``.gitattributes`` already forces LF on every host, and a
test guards the committed files; the loader additionally folds CRLF into LF so a bad checkout cannot
silently change the recorded hash.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Final

from scenelab.contracts.errors import FieldError, SpecInvalidError
from scenelab.paths import prompts_dir

GOAL_COMPILER_TEMPLATE: Final = "goal_compiler"
SCENE_PLANNER_TEMPLATE: Final = "scene_planner"
SEARCH_EVIDENCE_TEMPLATE: Final = "search_evidence"

_NAME = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


@dataclass(frozen=True)
class PromptTemplate:
    name: str
    text: str
    sha256: str


def load_prompt_template(name: str) -> PromptTemplate:
    """Read ``prompts/<name>.md`` and return its text with the SHA-256 of its LF bytes."""
    if not isinstance(name, str) or not _NAME.match(name):
        raise _template_error(name, "unsafe_template_name", f"unsafe prompt template name {name!r}")
    path = prompts_dir() / f"{name}.md"
    if not path.is_file():
        raise _template_error(name, "unknown_template", f"no prompt template named {name!r}")
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return PromptTemplate(
        name=name, text=data.decode("utf-8"), sha256=hashlib.sha256(data).hexdigest()
    )


def _template_error(name: object, code: str, message: str) -> SpecInvalidError:
    return SpecInvalidError(
        [
            FieldError(
                field="template", pointer="/template", code=code, message=message, observed=name
            )
        ],
        what="prompt template",
    )
