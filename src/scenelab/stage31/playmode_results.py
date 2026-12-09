"""What a PlayMode run actually executed, read from its ``playmode-results.xml``.

A direct ``unity_v3_suite.py`` run uses the full ``SceneLab.V3`` filter, so its exit code also
reflects every unrelated test; the gate path (``EPISODE_PLAYMODE_FILTER``) runs only the episode
tests.  Tools that sample healthy runs (the S-DET analysis, the watchdog calibration) must judge a
bundle by the episode test's own result and must not mix in full-filter runs unnoticed:

* ``passed``   the episode test ran and passed, and nothing but the episode tests executed;
* ``failed``   the episode test ran and did not pass;
* ``missing``  there is no readable results file or the episode test is not in it;
* ``refused``  tests other than the episode tests executed (named): the bundle is refused loudly.

A test that was skipped or ignored did not execute and is not counted.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal

EPISODE_TEST: Final = (
    "SceneLab.V3.Tests.PlayMode.ManualEpisodeTests.BuiltScene_RunsTheDocumentedEpisode"
)
ALLOWED_TESTS: Final = frozenset(
    {
        EPISODE_TEST,
        "SceneLab.V3.Tests.PlayMode.ManualEpisodeTests.BuiltScene_RebuildsMaterialPairStateAfterLoad",
    }
)
RESULTS_FILE: Final = "playmode-results.xml"
Status = Literal["passed", "failed", "missing", "refused"]


@dataclass(frozen=True)
class EpisodeVerdict:
    status: Status
    detail: str = ""
    extra_tests: tuple[str, ...] = ()

    @property
    def passed(self) -> bool:
        return self.status == "passed"

    def message(self, bundle: Path) -> str:
        return f"{bundle}: {self.status}" + (f" ({self.detail})" if self.detail else "")


def executed_tests(path: Path) -> dict[str, str]:
    """{full test name: result} for every test case that executed (not skipped or ignored)."""
    root = ET.parse(path).getroot()
    out: dict[str, str] = {}
    for case in root.iter("test-case"):
        result = case.get("result", "")
        if result.startswith("Skipped") or result in {"Ignored", "NotRunnable"}:
            continue
        out[case.get("fullname") or case.get("name") or "?"] = result
    return out


def episode_verdict(bundle: Path) -> EpisodeVerdict:
    path = bundle / RESULTS_FILE
    if not path.is_file():
        return EpisodeVerdict("missing", f"no {RESULTS_FILE}")
    try:
        ran = executed_tests(path)
    except (ET.ParseError, OSError) as exc:
        return EpisodeVerdict("missing", f"unreadable {RESULTS_FILE}: {exc}")
    extra = tuple(sorted(name for name in ran if name not in ALLOWED_TESTS))
    if extra:
        shown = ", ".join(extra[:3]) + (f", ... ({len(extra)} in all)" if len(extra) > 3 else "")
        return EpisodeVerdict(
            "refused", f"{len(extra)} tests beyond the episode tests executed: {shown}", extra
        )
    result = ran.get(EPISODE_TEST)
    if result is None:
        return EpisodeVerdict("missing", "the episode test did not execute")
    if result != "Passed":
        return EpisodeVerdict("failed", f"the episode test result is {result}")
    return EpisodeVerdict("passed")


__all__ = [
    "ALLOWED_TESTS",
    "EPISODE_TEST",
    "EpisodeVerdict",
    "episode_verdict",
    "executed_tests",
]
