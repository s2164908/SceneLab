"""Study 3b's prompts from the Track G order (``campaign.study3b_blocks``; 06 §11; a design judgment pending the
operator's approval): the first six super-blocks at S-plus and S-full and three at S-mid and below, every stratum
equally often, each prompt through the three arms in a seeded order, and a schedule the harness accepts."""

from __future__ import annotations

from collections import Counter

import pytest

from scenelab.contracts.v2.campaign import STUDY3B_CELLS, TaskSet
from scenelab.runs_v2 import campaign as h
from tests.runs_v2.test_campaign import _config, _paired_tasks


@pytest.mark.parametrize(
    ("size", "prompts"), [("S-plus", 24), ("S-full", 24), ("S-mid", 12), ("S-min", 12)]
)
def test_study3b_takes_the_first_super_blocks_of_the_track_g_order(size: str, prompts: int) -> None:
    order = h.build_order(_paired_tasks(), seed=20261004)
    blocks = h.study3b_blocks(order, size)
    assert len(blocks) == prompts
    g = [b for b in order.blocks if b.track == "G"]
    assert [b.task_id for b in blocks] == [b.task_id for b in g[:prompts]]  # in the Track G order
    strata = Counter("-".join(b.task_id.split("-")[1:3]) for b in blocks)
    assert len(strata) == 4 and set(strata.values()) == {prompts // 4}
    assert all(b.study == "S3b" and sorted(b.cells) == sorted(STUDY3B_CELLS) for b in blocks)
    assert blocks == h.study3b_blocks(order, size)  # seeded


def test_the_arms_order_differs_between_blocks_and_burn_in_has_no_study_3b() -> None:
    order = h.build_order(_paired_tasks(), seed=20261004)
    blocks = h.study3b_blocks(order, "S-full")
    assert len({tuple(b.cells) for b in blocks}) > 1
    with pytest.raises(ValueError, match="campaign design size"):
        h.study3b_blocks(order, "burn-in")
    short = h.build_order(_paired_tasks(pairs=1), seed=20261004)  # two super-blocks only
    with pytest.raises(ValueError, match="fewer than 6"):
        h.study3b_blocks(short, "S-full")


def test_the_harness_schedules_study3b_after_prereg2() -> None:
    tasks = _paired_tasks()
    order = h.build_order(tasks, seed=20261004)
    s3b = h.study3b_blocks(order, "S-full")
    both = order.model_copy(update={"blocks": [*order.blocks, *s3b]})
    with pytest.raises(ValueError, match="Prereg-2"):
        h.build_schedule(_config(), both, TaskSet(tasks=tasks))
    slots = h.build_schedule(_config(prereg2_sha256="0" * 64), both, TaskSet(tasks=tasks))
    assert sum(s.study == "S3b" for s in slots) == 24 * len(STUDY3B_CELLS)
