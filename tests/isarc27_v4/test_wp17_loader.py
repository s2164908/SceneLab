"""WP17: the sealed site wordings set (W4-W10) loads, and nothing that loaded before changes.

The expected digests below were computed on the base commit 9e8e340e (branch ``isarc27/v4-frozen``, before
the WP17 loader edits) by loading with that checkout's own interpreter and code, read-only, in a subprocess:
``TaskSet.sha256()`` of every committed set, the sha256 of the newline-joined cell keys of every matrix
(``cells``), and its ``order_sha256``.  The synthetic sealed sets are built by ``_synthetic_set`` below; the
base digests come from running that same function against the base checkout's code.

The sealed WP17 file is only ever inspected through ``set_id``, ``sealed``, ``task_id``, ``task_kind`` and
``capability``; no assertion or failure message here touches a prompt or a truth record.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from scenelab.cli import main
from scenelab.contracts.common import sha256_hex
from scenelab.contracts.v3.capability import ROW_BY_NUMBER
from scenelab.contracts.v3.truth import TaskTruthV3, expected_control_outcome
from scenelab.paths import repo_root
from scenelab.stage31.matrix import (
    Matrix,
    TaskKind,
    official_matrix,
    rehearsal_matrix,
    site_matrix,
)
from scenelab.stage31.task_sets import (
    TaskSet,
    TaskSetError,
    TaskSpec,
    load_task_set,
    resolver_for,
)

WP17_PATH = Path("/mnt/cold/scenelab-isarc27/v4/registration/WP17-wordings-v2/site-wp17-v2.json")
WP17_ID = "isarc27-site-wp17-v2"
WP17_KINDS: tuple[TaskKind, ...] = ("W4", "W5", "W6", "W7", "W8", "W9", "W10")
SITE_CAPS = (2, 5, 8)
OLD_TRUTH_SETS = (
    "C",
    "D",
    "D-fail",
    "MEV-dev",
    "MEV",
    "R1",
    "R2",
    "O1",
    "O2",
    "W1",
    "W2",
    "W3",
    "WD",
)
# The sealed truth sets before WP17: exactly these demanded ``sealed`` and every other set forbade it.
OLD_SEALED = frozenset({"R1", "R2", "O1", "O2"})

# TaskSet.sha256() on the base commit.
BASE_SET_SHA = {
    "benchmarks/stage31/C.json": "666b8c4a81576c914abf7cace740ed67cfe2d353c397f1ad8dffcd4ecad55c47",
    "benchmarks/stage31/D.json": "91e32d90bf5f980891b1b317b366ec238beae812f41be86a48b8fde3517c5d33",
    "benchmarks/stage31/D-fail.json": "e366e63e3e9784f800aca7a49bce8cc5bfcec3dda8aae82ad1612c4caef00c54",
    "benchmarks/stage31/MEV-dev.json": "82cbfd3ce2719588c6a2cab04a2d5438e92612d791e9d7fa98fddd85f5ef60a7",
    "benchmarks/stage31/MEV.json": "640495753facf6d61247cc5f1353b53cbe5891692ab1c5bbcf7bd3d3fd363d4a",
    "benchmarks/isarc27/site.json": "7868290f57a616c70d68926d4e6dc08aa9c32939a0237cc7f8d4ffed016a95f3",
    "benchmarks/isarc27/site-dev.json": "dc21678af4172926e9b380760f4e333ced7f371790d8e36f753059239223ead0",
}
# (cell count, sha256 of the "\n"-joined cell keys, order_sha256, order length) on the base commit.
BASE_MATRIX = {
    "official": (
        81,
        "066dc1049c6de71618e7a56699ea491b7935cc23e159b8374dbf08072873b7c8",
        "0ea6ae222748e9b9e75bc397693fc7690f4eab683620b9527a5003f5589dface",
        81,
    ),
    "rehearsal": (
        81,
        "65f46fcef9f91286dc88521f79b217d6d302ae146b148b2495cb150b120af99f",
        "f93864dbf44c03c1d5d6640fabf3b21070ad7ce13873191d435019c3df04b631",
        81,
    ),
    "site": (
        27,
        "17e3fb55aa8e26a94b21e1214bfb284862ac7013625fd7a85c42858b480d1ba5",
        "cd4cf3798e649044bdb003b38cf9579ca17c0ccccf732652fed95baa4fbc4728",
        27,
    ),
    "site-dev": (
        3,
        "6c100f8ce1a5e114744bbb515a9dbeddf2aa62dc6bbb5359dea3f77753d5217c",
        "6731941470827ec3e78f88b283fc809d6fdd3347a09a5a60590234978d77aa80",
        3,
    ),
    "site-seed32": (
        27,
        "17e3fb55aa8e26a94b21e1214bfb284862ac7013625fd7a85c42858b480d1ba5",
        "46581655dde4ccf4d6d0431937b40abc9cf095cc7b96689b44731e66ca25b860",
        27,
    ),
    "official-seed32": (
        81,
        "066dc1049c6de71618e7a56699ea491b7935cc23e159b8374dbf08072873b7c8",
        "7aeb2cfa3ff45b57bda703ac7abe37e144a521bbadb08f403117aeb567165ebe",
        81,
    ),
}
# TaskSet.sha256() of ``_synthetic_set(kind)`` on the base commit (the sealed official/rehearsal sets are
# not in the repo, so a synthetic sealed set of the same shape stands in for each).
BASE_SYNTHETIC_SHA: dict[str, str] = {
    "O1": "df391283423fc40f205b8dbee7b74016b73667438ca317890215b0e51de0cb7e",
    "O2": "166b70efd3a3bf2cfa3544e178c00dfb6b791914f743ce444ea466100457c89c",
    "R1": "acd7854985a772e3e8ae2c367d6997764efe89abb42061412d6a86891513432c",
    "R2": "fe41b4c6cc7cbb3f15ba30e4dd6882e145abf5fad0cd83272def6e3020b06a5e",
}


# --- builders ------------------------------------------------------------------------------


def _truth(task_id: str, set_id: str, capability: int, prompt: str, sealed: bool) -> TaskTruthV3:
    row = ROW_BY_NUMBER[capability]
    outcome = sorted(row.hazard_outcomes)[0]
    return TaskTruthV3(
        truth_id=f"truth-{task_id}",
        task_id=task_id,
        set_id=set_id,
        capability=capability,
        prompt_sha256=sha256_hex(prompt.encode()),
        required_elements=[
            {
                "element_id": "capability",
                "kind": "capability",
                "value": capability,
                "pointer": "/capability",
            }
        ],
        expected_outcome=outcome,
        control_outcome=expected_control_outcome(capability, outcome),
        hazard_outcomes=sorted(row.hazard_outcomes),
        sealed=sealed,
    )


def _task(capability: int, kind: str, *, sealed: bool) -> TaskSpec:
    prompt = f"Synthetic task {capability} ({kind})."
    task_id = f"syn-c{capability}-{kind}"
    return TaskSpec(
        task_id=task_id,
        capability=capability,
        task_kind=kind,
        prompt=prompt,
        truth=_truth(task_id, kind, capability, prompt, sealed),
    )


def _synthetic_set(kind: str) -> TaskSet:
    """A one-task-per-capability set of ``kind``, sealed exactly when the base code says it must be."""
    sealed = kind in OLD_SEALED
    return TaskSet(
        set_id=kind,
        tasks=[_task(capability, kind, sealed=sealed) for capability in range(1, 10)],
        sealed=sealed,
    )


def _wp17_style_set(*, set_sealed: bool = True, truth_sealed: bool = True) -> TaskSet:
    return TaskSet(
        set_id=WP17_ID,
        tasks=[
            _task(capability, kind, sealed=truth_sealed)
            for capability in SITE_CAPS
            for kind in WP17_KINDS
        ],
        sealed=set_sealed,
    )


def _matrix_digest(matrix: Matrix) -> tuple[int, str, str, int]:
    cells = hashlib.sha256("\n".join(cell.key for cell in matrix.cells).encode()).hexdigest()
    return len(matrix.cells), cells, matrix.order_sha256, len(matrix.order)


def _wp17_facts() -> dict[str, Any]:
    """Primitive facts about the sealed WP17 file; no model object, prompt or truth ever leaves here.

    Any failure is reduced to the exception type name, because the text of a sealed load error may quote
    sealed values.  Tests assert only on the returned primitives.
    """
    if not WP17_PATH.is_file():
        pytest.skip("the sealed WP17 wordings file is not present on this machine")
    try:
        task_set = load_task_set(WP17_PATH, validate_truth=True)
        matrix = site_matrix(kinds=WP17_KINDS, capabilities=SITE_CAPS)
        resolver = resolver_for([task_set], matrix)
        resolved = sorted(
            (cell.capability, cell.task, (r := resolver(cell)).capability, r.task_kind)
            for cell in matrix.cells
        )
        try:
            resolver_for([task_set], site_matrix())
            default_matrix_rejected = False
        except TaskSetError:
            default_matrix_rejected = True
        return {
            "error": None,
            "set_id": task_set.set_id,
            "sealed": task_set.sealed,
            "n_tasks": len(task_set.tasks),
            "pairs": sorted((t.capability, t.task_kind) for t in task_set.tasks),
            "n_unique_ids": len({t.task_id for t in task_set.tasks}),
            "all_truth_sealed": all(t.truth.sealed for t in task_set.tasks),
            "truth_kind_matches": all(t.truth.set_id == t.task_kind for t in task_set.tasks),
            "n_cells": len(matrix.cells),
            "resolution_consistent": all(c == rc and k == rk for c, k, rc, rk in resolved),
            "default_matrix_rejected": default_matrix_rejected,
        }
    except Exception as exc:  # never keep the message of a sealed load
        return {"error": type(exc).__name__}


def _wp17_facts_ok() -> dict[str, Any]:
    facts = _wp17_facts()
    ok = facts["error"] is None
    assert ok, "the sealed WP17 set did not load or resolve (message withheld)"
    return facts


_CLI_KEYS = ("matrix", "cells", "tasks", "order_sha256")


def _run_cli(command: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, dict[str, Any]]:
    """Run the CLI; return its exit code and only the whitelisted non-sealed output fields.

    ``has_error`` says whether the output carried an ``error`` key; its text is dropped.
    """
    code = main(command)
    raw = capsys.readouterr().out
    try:
        parsed = json.loads(raw)
    except ValueError:
        parsed = {}
    fields: dict[str, Any] = {
        k: parsed[k] for k in _CLI_KEYS if isinstance(parsed, dict) and k in parsed
    }
    fields["has_error"] = isinstance(parsed, dict) and "error" in parsed
    fields["parsed"] = isinstance(parsed, dict) and bool(parsed)
    return code, fields


# --- every existing set loads exactly as before --------------------------------------------


@pytest.mark.parametrize("relative", sorted(BASE_SET_SHA))
def test_committed_sets_load_with_the_base_digest(relative: str) -> None:
    loaded = load_task_set(repo_root() / relative, validate_truth=True)
    assert loaded.sha256() == BASE_SET_SHA[relative]


@pytest.mark.parametrize("kind", sorted(BASE_SYNTHETIC_SHA))
def test_synthetic_sealed_sets_hash_as_on_the_base(kind: str) -> None:
    assert _synthetic_set(kind).sha256() == BASE_SYNTHETIC_SHA[kind]


def test_matrices_are_identical_to_the_base() -> None:
    assert _matrix_digest(official_matrix()) == BASE_MATRIX["official"]
    assert _matrix_digest(rehearsal_matrix()) == BASE_MATRIX["rehearsal"]
    assert _matrix_digest(site_matrix()) == BASE_MATRIX["site"]
    assert _matrix_digest(site_matrix(dev=True)) == BASE_MATRIX["site-dev"]
    assert _matrix_digest(site_matrix(order_seed=32)) == BASE_MATRIX["site-seed32"]
    assert _matrix_digest(official_matrix(order_seed=32)) == BASE_MATRIX["official-seed32"]


def test_explicit_default_site_arguments_equal_the_defaults() -> None:
    assert site_matrix(kinds=("W1", "W2", "W3"), capabilities=(2, 5, 8)) == site_matrix()
    assert site_matrix(dev=True, kinds=("WD",), capabilities=(2, 5, 8)) == site_matrix(dev=True)
    assert site_matrix(capabilities=(8, 2, 5)) == site_matrix()
    assert site_matrix().capabilities == (2, 5, 8)


# --- the truth sealed rule -----------------------------------------------------------------


@pytest.mark.parametrize("set_id", OLD_TRUTH_SETS)
def test_old_truth_sets_keep_their_sealed_rule(set_id: str) -> None:
    must_be_sealed = set_id in OLD_SEALED
    assert _truth("t", set_id, 5, "p", sealed=must_be_sealed).sealed is must_be_sealed
    with pytest.raises(ValueError, match="must be sealed" if must_be_sealed else "are public"):
        _truth("t", set_id, 5, "p", sealed=not must_be_sealed)


@pytest.mark.parametrize("set_id", WP17_KINDS)
def test_wp17_truth_is_sealed_only(set_id: str) -> None:
    assert _truth("t", set_id, 5, "p", sealed=True).sealed is True
    with pytest.raises(ValueError, match="must be sealed"):
        _truth("t", set_id, 5, "p", sealed=False)


def test_the_sealed_truth_constant_is_the_old_sets_plus_w4_to_w10() -> None:
    from scenelab.contracts.v3.truth import SEALED_TRUTH_SETS

    assert OLD_SEALED | set(WP17_KINDS) == SEALED_TRUTH_SETS


@pytest.mark.parametrize("kind", ["W1", "W2", "W3", "WD"])
def test_w1_to_w3_and_wd_stay_public(kind: str) -> None:
    with pytest.raises(ValueError, match="are public"):
        _truth("t", kind, 5, "p", sealed=True)


# --- the synthetic official/rehearsal sets still load --------------------------------------


@pytest.mark.parametrize("kind", sorted(BASE_SYNTHETIC_SHA))
def test_sealed_official_style_sets_load_through_json(kind: str, tmp_path: Path) -> None:
    path = tmp_path / f"{kind}.json"
    path.write_text(json.dumps(_synthetic_set(kind).model_dump(mode="json")))
    loaded = load_task_set(path, validate_truth=True)
    assert loaded.sealed is True and loaded.set_id == kind
    assert loaded.sha256() == BASE_SYNTHETIC_SHA[kind]
    with pytest.raises(ValueError, match=r"cannot be marked sealed|must match"):
        TaskSet(set_id=kind, tasks=_synthetic_set(kind).tasks, sealed=False)


# --- the WP17 set rules (synthetic, so a failure message holds no sealed text) -------------


def test_wp17_style_set_is_accepted_when_sealed() -> None:
    task_set = _wp17_style_set()
    assert task_set.sealed and len(task_set.tasks) == 21


def test_wp17_set_marked_public_is_rejected() -> None:
    with pytest.raises(ValueError, match="must be marked sealed"):
        _wp17_style_set(set_sealed=False)


def test_wp17_set_with_public_truth_is_rejected() -> None:
    with pytest.raises(ValueError, match="must be sealed"):
        _wp17_style_set(truth_sealed=False)


def test_wp17_set_needs_every_capability_and_kind() -> None:
    document = _wp17_style_set().model_dump(mode="json")
    with pytest.raises(ValueError, match="exactly one"):
        TaskSet.model_validate({**document, "tasks": document["tasks"][:-1]})


def test_the_public_site_sets_still_cannot_be_sealed() -> None:
    for name in ("site", "site-dev"):
        document = load_task_set(
            repo_root() / "benchmarks" / "isarc27" / f"{name}.json"
        ).model_dump(mode="json")
        with pytest.raises(ValueError, match="cannot be marked sealed"):
            TaskSet.model_validate({**document, "sealed": True})


# --- the real sealed set (fields task_id / task_kind / capability only) --------------------


def test_wp17_set_loads_with_truth_validation() -> None:
    facts = _wp17_facts_ok()
    assert facts["set_id"] == WP17_ID
    assert facts["sealed"] is True
    assert facts["n_tasks"] == 21
    assert facts["pairs"] == sorted(
        (capability, kind) for capability in SITE_CAPS for kind in WP17_KINDS
    )
    assert facts["n_unique_ids"] == 21
    assert facts["all_truth_sealed"] is True
    assert facts["truth_kind_matches"] is True


def test_wp17_set_resolves_the_wp17_matrix() -> None:
    facts = _wp17_facts_ok()
    assert facts["n_cells"] == 63
    assert facts["resolution_consistent"] is True
    assert facts["default_matrix_rejected"] is True


# --- site_matrix(kinds=..., capabilities=...) ----------------------------------------------


def test_wp17_matrix_for_capabilities_5_and_8() -> None:
    matrix = site_matrix(kinds=WP17_KINDS, capabilities=(5, 8))
    assert matrix.name == "site"
    assert len(matrix.cells) == len(matrix.order) == 42
    assert matrix.capabilities == (5, 8) and matrix.seeds == (11, 22, 33)
    assert matrix.tasks == WP17_KINDS
    assert Counter(c.seed for c in matrix.cells) == {11: 14, 22: 14, 33: 14}
    assert Counter((c.capability, c.task) for c in matrix.cells) == Counter(
        {(cap, kind): 3 for cap in (5, 8) for kind in WP17_KINDS}
    )
    # the same ordering rule: every block of the order visits both capabilities once
    for start in range(0, 42, 2):
        assert sorted(c.capability for c in matrix.order[start : start + 2]) == [5, 8]
    assert site_matrix(kinds=WP17_KINDS, capabilities=(8, 5)).order_sha256 == matrix.order_sha256


def test_wp17_matrix_for_all_site_capabilities() -> None:
    assert len(site_matrix(kinds=WP17_KINDS).cells) == 63


@pytest.mark.parametrize(
    "kwargs",
    [
        {"kinds": ()},
        {"kinds": ("W4", "W4")},
        {"kinds": ("W99",)},
        {"capabilities": ()},
        {"capabilities": (5, 5)},
        {"capabilities": (0,)},
        {"capabilities": (10,)},
    ],
)
def test_site_matrix_rejects_bad_selections(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"site (kinds|capabilities)"):
        site_matrix(**kwargs)


# --- CLI -----------------------------------------------------------------------------------


def _site_command(tmp_path: Path, *extra: str) -> list[str]:
    return [
        "stage31",
        "site",
        "--tasks",
        str(WP17_PATH),
        "--out",
        str(tmp_path / "out"),
        "--budget-usd",
        "2",
        "--validate-only",
        *extra,
    ]


def test_cli_site_kinds_and_capabilities_validate_the_wp17_set(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    if not WP17_PATH.is_file():
        pytest.skip("the sealed WP17 wordings file is not present on this machine")
    command = _site_command(tmp_path, "--kinds", *WP17_KINDS, "--capabilities", "5", "8")
    code, fields = _run_cli(command, capsys)
    exit_ok = code == 0 and not fields["has_error"]
    assert exit_ok, "the WP17 site validate-only run failed (output withheld)"
    expected = site_matrix(kinds=WP17_KINDS, capabilities=(5, 8))
    assert (fields["matrix"], fields["cells"], fields["tasks"]) == ("site", 42, 21)
    assert fields["order_sha256"] == expected.order_sha256
    assert not (tmp_path / "out").exists()


def test_cli_site_kinds_alone_cover_all_three_capabilities(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    if not WP17_PATH.is_file():
        pytest.skip("the sealed WP17 wordings file is not present on this machine")
    code, fields = _run_cli(_site_command(tmp_path, "--kinds", *WP17_KINDS), capsys)
    exit_ok = code == 0 and not fields["has_error"]
    assert exit_ok, "the WP17 site validate-only run failed (output withheld)"
    assert (fields["cells"], fields["tasks"]) == (63, 21)


def test_cli_site_refuses_kinds_with_dev(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    dev = repo_root() / "benchmarks" / "isarc27" / "site-dev.json"
    command = [
        "stage31",
        "site",
        "--tasks",
        str(dev),
        "--out",
        str(tmp_path / "out"),
        "--budget-usd",
        "2",
        "--validate-only",
        "--dev",
        "--kinds",
        "WD",
    ]
    assert main(command) != 0
    assert "--kinds cannot be combined with --dev" in capsys.readouterr().out


def test_cli_site_defaults_are_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    site = repo_root() / "benchmarks" / "isarc27" / "site.json"
    command = ["stage31", "site", "--tasks", str(site), "--out", str(tmp_path / "out")]
    assert main([*command, "--budget-usd", "2", "--validate-only"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["cells"] == 27 and output["order_sha256"] == BASE_MATRIX["site"][2]
