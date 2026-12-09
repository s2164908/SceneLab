"""Stratified sampling of evidence bundles for the human spot-check, and form-version shuffling."""

import json
import random
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

DEFAULT_SEED = 20261113

# Scarcest stratum first, so the "same run at most once" rule costs the rare verdicts least.
STRATUM_ORDER = ("fail", "abstain", "pass")

# Optional extra filter: called with a candidate and the bundles taken so far (all strata).
Accept = Callable[["Bundle", Sequence["Bundle"]], bool]


@dataclass(frozen=True)
class Bundle:
    run_id: str
    condition: str
    case_id: str
    seed: int  # generation seed
    replay: int  # final-replay seed (11 / 22 / 33)
    verdict: Literal["pass", "fail", "abstain"]
    frames: dict[tuple[str, int], Path]  # (camera, t seconds) -> frame image


def _order(bundle: Bundle) -> tuple:
    return (bundle.run_id, bundle.replay, bundle.case_id, bundle.seed)


def _take_stratum(
    bundles: Sequence[Bundle],
    verdict: str,
    per_stratum: int,
    seed: int,
    taken_runs: set[str],
    taken: list[Bundle],
    accept: Accept | None,
) -> list[Bundle]:
    by_condition: dict[str, list[Bundle]] = {}
    for b in sorted(bundles, key=_order):
        if b.verdict == verdict:
            by_condition.setdefault(b.condition, []).append(b)
    for condition, items in by_condition.items():
        random.Random(f"{seed}:{verdict}:{condition}").shuffle(items)
    queues = [deque(by_condition[c]) for c in sorted(by_condition)]

    picked: list[Bundle] = []
    while len(picked) < per_stratum and any(queues):
        for queue in queues:
            if len(picked) >= per_stratum:
                break  # do not consult `accept` for candidates that are no longer needed
            while queue and (
                queue[0].run_id in taken_runs
                or (accept is not None and not accept(queue[0], tuple(taken)))
            ):
                queue.popleft()
            if queue:
                bundle = queue.popleft()
                taken_runs.add(bundle.run_id)
                taken.append(bundle)
                picked.append(bundle)
    if len(picked) < per_stratum:
        raise ValueError(
            f"stratum {verdict!r} has only {len(picked)} eligible runs, need {per_stratum}"
        )
    return picked


def sample_bundles(
    bundles: Sequence[Bundle],
    per_stratum: int = 10,
    seed: int = DEFAULT_SEED,
    *,
    accept: Accept | None = None,
) -> list[Bundle]:
    """per_stratum bundles per verdict; conditions round-robin; each run at most once overall.

    `accept(candidate, taken_so_far)` (optional) can veto a candidate, which is then skipped as if
    its run were already taken; None keeps the plain rule.
    """
    taken_runs: set[str] = set()
    taken: list[Bundle] = []  # filled by _take_stratum in pick order: the result
    for verdict in STRATUM_ORDER:
        _take_stratum(bundles, verdict, per_stratum, seed, taken_runs, taken, accept)
    return taken


def form_versions(
    item_ids: Sequence[str], n_versions: int = 3, seed: int = DEFAULT_SEED
) -> list[list[str]]:
    """n_versions independent permutations of item_ids (version v seeded by "{seed}:{v}")."""
    versions = []
    for v in range(n_versions):
        order = list(item_ids)
        random.Random(f"{seed}:{v}").shuffle(order)
        versions.append(order)
    return versions


def _frame_key(camera: str, t: int) -> str:
    return f"{camera}@{t}"


def _bundle_to_dict(b: Bundle) -> dict:
    return {
        "run_id": b.run_id,
        "condition": b.condition,
        "case_id": b.case_id,
        "seed": b.seed,
        "replay": b.replay,
        "verdict": b.verdict,
        "frames": {_frame_key(c, t): str(p) for (c, t), p in b.frames.items()},
    }


def _bundle_from_dict(d: Mapping) -> Bundle:
    frames = {}
    for key, path in d["frames"].items():
        camera, _, t = key.rpartition("@")
        frames[(camera, int(t))] = Path(path)
    return Bundle(
        run_id=d["run_id"],
        condition=d["condition"],
        case_id=d["case_id"],
        seed=d["seed"],
        replay=d["replay"],
        verdict=d["verdict"],
        frames=frames,
    )


def bundles_to_json(key: Mapping[str, Bundle]) -> str:
    """The unblinding key (item id -> bundle) as JSON; frames are keyed "<camera>@<t>"."""
    return json.dumps(
        {item: _bundle_to_dict(b) for item, b in key.items()}, indent=2, sort_keys=True
    )


def bundles_from_json(text: str) -> dict[str, Bundle]:
    return {item: _bundle_from_dict(d) for item, d in json.loads(text).items()}
