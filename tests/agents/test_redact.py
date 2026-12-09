import pytest

from scenelab.models.redact import redact


def test_credentials_are_redacted_but_hashes_and_uuids_are_kept():
    sha = "a" * 64
    uid = "123e4567-e89b-12d3-a456-426614174000"
    text = f"key sk-ant-api03-ABCDEFG Authorization: Bearer abcdef0123456789 api_key=supersecretvalue hash {sha} id {uid}"
    out = redact(text)
    assert "ABCDEFG" not in out and "abcdef0123456789" not in out and "supersecretvalue" not in out
    assert sha in out and uid in out


def test_known_secret_values_and_length_cap():
    assert "hunter22222" not in redact("password was hunter22222", secrets=["hunter22222"])
    assert len(redact("x" * 5000, limit=100)) <= 101


# Built here, never real: a DeepSeek-style key is sk- and 32 hex characters, with no sk-ant- prefix.
_HEX32_KEY = "sk-" + "0123456789abcdef" * 2


@pytest.mark.parametrize(
    "key",
    [
        _HEX32_KEY,
        "sk-" + "A1b2C3d4E5f6G7h8I9j0" * 2,
        "sk-proj-" + "Ab1_Cd2-Ef3" * 4,
    ],
    ids=["hex-32", "alphanumeric-40", "project-scoped"],
)
@pytest.mark.parametrize(
    "context",
    ["key {} end", '{{"api": "{}"}}', "({})", "{}"],
    ids=["prose", "json", "parentheses", "alone"],
)
def test_a_bare_sk_key_is_redacted(key, context):
    """The pattern matched only sk-ant- keys, so a bare provider key passed through (audit item 8)."""
    out = redact(context.format(key))
    assert key not in out and key[3:] not in out and "[REDACTED]" in out


@pytest.mark.parametrize(
    "text",
    [
        "task-force risk-assessment desk-top",
        "sk-learn and sk-short-name",
        "a" * 64,
        "123e4567-e89b-12d3-a456-426614174000",
        "ask-0123456789abcdef0123456789abcdef",
    ],
    ids=["words", "short", "hash", "uuid", "inside-a-word"],
)
def test_text_that_is_not_a_key_is_kept(text):
    assert redact(text) == text
