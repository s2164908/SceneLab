"""06 §6.3's preregistered sensitivities in ``analyze_stage3()`` beyond C1's execution-matched one: the cap-bound
exclusion, the thinking-token-matched C2 and the thresholds varied (the manager's design judgments of 23 Oct)."""

from __future__ import annotations

from typing import Any

from scenelab.eval_v2.analyze import analyze_stage3
from scenelab.runs_v2.record import RunRecordV2
from tests.eval_v2.test_analyze import GATES, LINT, NO_CHECK, G, R, c1, campaign
from tests.runs_v2.test_record import edit


def analysis(runs: list[RunRecordV2], **kw: Any) -> dict[str, Any]:
    return analyze_stage3(
        runs,
        lint_class=LINT,
        c1_status="confirmatory",
        manipulation_check_passed=True,
        **GATES,
        derived=c1(runs),
        **NO_CHECK,
        **kw,
    )


def _bind(runs: list[RunRecordV2], cell: str, block: str, cap: str) -> list[RunRecordV2]:
    return [edit(r, binding_cap=cap) if (r.cell, r.task_id) == (cell, block) else r for r in runs]


def test_the_cap_bound_exclusion_drops_resource_bound_blocks_and_reports_any_cap_beside() -> None:
    runs = campaign()
    runs = _bind(runs, "MA", G[0], "wall")  # a resource cap: dropped from C1 and C2
    # the search horizon: only the any-cap reading drops it
    runs = _bind(runs, "MA-static", G[1], "executions")
    runs = _bind(runs, "S*-struct", R[0], "model_calls")  # C2 only
    out = analysis(runs)["sensitivities"]["cap_bound_exclusion"]
    resource, any_cap = out["resource_cap"], out["any_cap"]
    assert resource["c1"]["dropped_blocks"] == [G[0]] and resource["c1"]["n"] == len(G) - 1
    assert resource["c2"]["dropped_blocks"] == sorted([G[0], R[0]])
    assert resource["c2"]["n"] == len(G) + len(R) - 2
    assert any_cap["c1"]["dropped_blocks"] == sorted([G[0], G[1]])
    assert any_cap["c2"]["dropped_blocks"] == sorted([G[0], R[0]])  # MA-static is not C2's
    assert "executions" not in out["resource_caps"] and "wall" in out["resource_caps"]
    assert resource["c1"]["holm_p"] is None and "descriptive" in out["reading"]
    untouched = analysis(campaign())["sensitivities"]["cap_bound_exclusion"]
    assert untouched["resource_cap"]["c1"]["dropped"] == 0
    assert untouched["resource_cap"]["c1"]["n"] == len(G)


def _with_calls(rec: RunRecordV2, tokens_per_call: int, *, unknown: int = 0) -> RunRecordV2:
    """``rec`` with a complete call log of ``tokens_per_call`` output tokens each (the first ``unknown`` of unknown
    usage)."""
    calls = [
        {"seq": i, "output_tokens": tokens_per_call, "usage_known": i >= unknown, "usd": "0"}
        for i in range(rec.budget.model_calls)
    ]
    return edit(rec, calls=calls)


def test_the_token_matched_c2_reads_both_cells_at_the_smaller_runs_tokens() -> None:
    runs = []
    for r in campaign():
        if r.track != "G" or r.cell not in ("MA", "S*-struct"):
            runs.append(r)  # no call log: its blocks cannot be placed on the token axis
        elif r.cell == "S*-struct" and r.task_id == G[0]:
            runs.append(
                _with_calls(r, 10, unknown=1)
            )  # S*-struct spends 1% of MA's tokens on block 0
        else:
            runs.append(_with_calls(r, 1000))
    out = analysis(runs)["sensitivities"]["c2_token_matched"]
    assert out["not_computable_blocks"] == R and out["unknown_usage_calls"] == 1
    # block 0 at T = S*-struct's total: MA's first execution comes after its planners' 3,000 tokens, so it has no
    # candidate yet while S*-struct has its visible-valid one; at full budget both have one
    matched, full = out["matched"], out["full_budget"]
    assert matched["n"] == full["n"] == len(G)
    assert (matched["discordant"]["a_only"], matched["discordant"]["b_only"]) == (0, 1)
    assert (full["discordant"]["a_only"], full["discordant"]["b_only"]) == (0, 0)
    assert "thinking included" in out["axis"] and "in-loop visible validity" in out["measure"]
    assert set(out["matched_pick_is_replayed_selection"]) == {"MA", "S*-struct"}
    none = analysis(campaign())["sensitivities"]["c2_token_matched"]
    assert "not_run" in none and len(none["not_computable_blocks"]) == len(G) + len(R)


def test_executions_are_stamped_with_the_calls_before_them_and_recompute_checks_it() -> None:
    from scenelab.runs_v2.record import recompute
    from tests.runs_v2.test_record import ma_record

    rec = ma_record("G")
    stamps = [c.calls_before for c in sorted(rec.candidates, key=lambda c: c.exec_index or 0)]
    assert all(s is not None for s in stamps) and stamps == sorted(stamps)  # type: ignore[type-var]
    assert recompute(rec) == []
    doc = rec.model_dump(mode="json")
    doc["candidates"][-1]["calls_before"] = rec.budget.model_calls + 1
    assert any("calls_before" in p for p in recompute(RunRecordV2.model_validate(doc)))
    old = rec.model_dump(mode="json")
    for c in old["candidates"]:
        c.pop("calls_before")
    assert recompute(RunRecordV2.model_validate(old)) == []  # a record written before
