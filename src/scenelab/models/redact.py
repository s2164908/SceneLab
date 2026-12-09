"""Credential redaction for logs and error messages (sanitized logging, plan T08).

Only credential-shaped text is replaced (Anthropic-style keys, bare ``sk-`` provider keys, bearer
tokens, ``key=value`` pairs whose key names a secret) plus any exact secret values the caller
knows.  Hashes and UUIDs are deliberately left alone: they are diagnostic evidence, not secrets.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

_KEY = re.compile(r"sk-ant-[A-Za-z0-9_\-]{6,}")
# A bare provider key: DeepSeek's sk- and 32 hex characters, other sk- keys of 20 or more letters
# and digits, and project, service-account or admin keys, which also carry - and _. It must not
# start inside a word, so "task-" or "ask-" followed by hex is left alone.
_BARE_KEY = re.compile(
    r"(?<![A-Za-z0-9])sk-(?:(?:proj|svcacct|admin)-[A-Za-z0-9_\-]{20,}|[A-Za-z0-9]{20,})"
)
_BEARER = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=\-]{8,}")
_PAIR = re.compile(
    r"(?i)(x-api-key|authorization|api[_-]?key|auth[_-]?token|password|secret)"
    r"([\"']?\s*[:=]\s*[\"']?)[^\s\"',}]{6,}"
)


def redact(text: str, *, secrets: Iterable[str] = (), limit: int = 2000) -> str:
    """Replace credential-shaped text with ``[REDACTED]`` and cap the length."""
    out = text
    for secret in secrets:
        if secret and len(secret) >= 6:
            out = out.replace(secret, "[REDACTED]")
    out = _KEY.sub("[REDACTED]", out)
    out = _BARE_KEY.sub("[REDACTED]", out)
    out = _BEARER.sub("Bearer [REDACTED]", out)
    out = _PAIR.sub(lambda m: f"{m.group(1)}{m.group(2)}[REDACTED]", out)
    return out if len(out) <= limit else out[:limit] + "…"
