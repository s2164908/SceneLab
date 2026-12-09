"""When does a verification carry a verdict?  One rule for ``v4_run_scene.py`` and ``v4_dfail_rejudge.py``.

A verification with predicate verdicts is a verdict, whatever its ``error`` text or ``outcome_code``: a launch whose
object was never placed has a full predicate set, no derivable outcome and (when a pinned value was edited) a
bookkeeping error, and it is a failing verdict.  It passes only under ``Verification.passed`` (all predicates true,
no safety violation, no error, control passed or None, compile fidelity true).

There is *no verdict* only when the verification carries no predicate verdicts at all (empty ``predicates``) or is
the placeholder ``Executor.execute`` builds when the suite exited non-zero without a verification (a single
failing ``build_and_episode`` predicate).  An executor that raised, or an infrastructure failure that persisted
after the retry, has no verification and is handled by the caller.
"""

from __future__ import annotations

from typing import Any

# Recorded in every results.json / rejudge report as ``verdict_rule``: the no-verdict rule the file was written
# under.  Rows written under the older rule (an error without an outcome code was "no verdict") are not comparable,
# so ``--resume`` refuses a results.json that lacks this value or has another one.
VERDICT_RULE = "v2-predicates"

# The only predicate of the placeholder ``scenelab.stage31.execute`` returns for a suite that exited non-zero.
SUITE_EXIT_PREDICATE = "build_and_episode"


def has_no_verdict(verification: Any) -> bool:
    predicates = verification.predicates
    if not predicates:
        return True
    return (
        verification.error is not None
        and verification.outcome_code is None
        and set(predicates) == {SUITE_EXIT_PREDICATE}
    )
