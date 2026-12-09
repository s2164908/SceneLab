"""A3 (rewrite v5), RQ3: does a scene's verdict stay the same when the scene is rebuilt (paper Table 5, ``tab:rebuild``,
block ``table_rebuild``).

``rebuild_stability(launches, wp4_before, wp4_after)`` is the dict ``make_all`` stores as ``review_v1.json`` key
``rebuild``; ``table_rebuild_tex`` renders the block from that stored dict, so the table and the macros read the same
values.  Two parts:

(a) ``scenes``: the 70 stored scenes that had passed, each rebuilt 10 times before and 10 times after the fix that
    writes the scene file's objects in a fixed order (``review_v1.json`` ``wp4_before`` and ``wp4_after``; nothing is
    recomputed, only copied and cross-checked): scenes, rebuilds per scene, launches, scenes that flipped (both
    verdicts; Wilson 95%), scenes rebuild-deterministic, launches with the stored verdict.
(b) ``root_cause``: the one investigated scene (``data/v4/nondet/launches.json``, ``analysis/export_nondet.py``) under
    four denominators -- rebuilds under the same conditions (the primary one), all rebuilds, reads of a saved scene,
    loads whose joint order was measured -- and the file-order swap.

What is measured and what is inferred are kept apart in ``claims``: the order -> trajectory correspondence, the
identical re-reads and the swap were measured in these loads; that the physics engine's solver order follows the
joint index is a static inference, not probed inside the engine.  Every identity the table or its note states is
checked here and raises ``ReviewError`` when broken.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from analysis.paper_numbers import format_value
from analysis.review_v1 import ReviewError
from analysis.tex_blocks import FLOAT_LINESPREAD as LINESPREAD

LAUNCHES: Final = "data/v4/nondet/launches.json"
SAME_RUNTIMES: Final = ("counted", "diagnostic")  # the diagnostic runtime only reads the joint index out
PHASES: Final = ("before", "after")
VEHICLE: Final = "car"  # the WP4 group of the vehicle scenes

CLAIMS: Final = {
    "measured": [
        "in the loads whose joint order was read out, each joint order went with one trajectory and each trajectory "
        "with one joint order",
        "every read of the same saved scene file gave the same trajectory",
        "swapping two joint objects' places in a saved scene file, its content unchanged, changed the joint order and "
        "the trajectory from the first step",
        "the same saved scene read on the counted and on the diagnostic runtime gave the same trajectory, so the "
        "diagnostic runtime counts as the same condition",
    ],
    "inferred": [
        "that the physics engine's solver works through the joints in their index order: a static inference, not "
        "probed inside the engine",
    ],
}
SAME_CONDITION: Final = ("rebuilds on the runtime of the counted run, without an appearance patch and without frame "
                         "recording; the diagnostic runtime only reads the joint index out and counts as the same "
                         "condition")


def load_launches(root: Path) -> dict[str, Any]:
    return json.loads((root / LAUNCHES).read_text(encoding="utf-8"))


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise ReviewError(f"rebuild: {message}")


# ---------- (a) the passing scenes, before and after the fix ----------

def _phase(wp4_after: Mapping, phase: str) -> dict[str, Any]:
    o = wp4_after[phase]["overall"]
    n = o["candidates"]
    _need(o["candidates_with_launches"] == n, f"{phase}: a scene without launches")
    _need(o["majority"]["PASS"] == n, f"{phase}: a scene whose majority verdict is not PASS, the stored one "
          f"({o['majority']})")
    _need(o["strict_verdict_match"] == o["launches_pass"], f"{phase}: launches with the stored verdict "
          f"{o['strict_verdict_match']} are not the passing launches {o['launches_pass']}")
    flips = o["candidates_with_flip"]
    _need(flips == o["candidates_any_disagreement"], f"{phase}: flips {flips} != scenes with any disagreement "
          f"{o['candidates_any_disagreement']}")
    attempts = wp4_after["attempts" if phase == "after" else "before_attempts"]
    _need(attempts == o["launches_counted"] + o["excluded_launches"], f"{phase}: {attempts} attempts != counted "
          f"{o['launches_counted']} + errored {o['excluded_launches']} (errored launches are run again)")
    return {
        "scenes": n,
        "launches": o["launches_counted"],
        "excluded_launches": o["excluded_launches"],
        "flipped": {"k": flips, "n": n, "wilson95": list(o["share_with_flip_wilson95"])},
        "deterministic": {"k": o["rebuild_deterministic"], "n": n},
        "stored_verdict": {"k": o["launches_pass"], "n": o["launches_counted"]},
    }


def scenes(wp4_before: Mapping, wp4_after: Mapping) -> dict[str, Any]:
    """Part (a) from ``wp4_after`` (both phases), cross-checked with ``wp4_before``."""
    phases = {p: _phase(wp4_after, p) for p in PHASES}
    before = wp4_before["overall"]
    for key, mine in (("candidates", "scenes"), ("launches_counted", "launches"),
                      ("excluded_launches", "excluded_launches")):
        _need(before[key] == phases["before"][mine], f"before: {key} {before[key]} in wp4_before, "
              f"{phases['before'][mine]} in wp4_after")
    _need(before["launches_pass"] == phases["before"]["stored_verdict"]["k"], "before: passing launches differ")
    rounds = {"before": wp4_before["rounds"], "after": wp4_after["rounds"]}
    _need(wp4_after["rounds"] == wp4_before["rounds"], f"rebuilds per scene differ: {rounds}")
    for p in PHASES:
        phases[p]["rebuilds_per_scene"] = rounds[p]
        _need(phases[p]["launches"] == phases[p]["scenes"] * rounds[p], f"{p}: launches != scenes x rebuilds")
    # A8 round 2: rebuild-deterministic split into its two parts, per phase: every rebuild of the scene gave one scene
    # file (S = 1: one tuple of the saved scene files' sha256 over all its episodes) and one trajectory (T = 1, all
    # episodes together); WP4-after.md 6.1 defines rebuild-deterministic as both
    cands = wp4_after["candidates"]
    _need(len(cands) == phases["after"]["scenes"], "a candidate missing from wp4_after's candidates")
    for p in PHASES:
        rec = [c["before"] if p == "before" else c for c in cands]
        _need(all(r["n"] == rounds[p] for r in rec), f"{p}: a candidate without {rounds[p]} counted rebuilds")
        phases[p]["same_scene_file"] = {"k": sum(r["S"] == 1 for r in rec), "n": len(rec)}
        phases[p]["same_trajectory"] = {"k": sum(r["T"] == 1 for r in rec), "n": len(rec)}
        _need(sum(r["S"] == 1 and r["T"] == 1 for r in rec) == sum(bool(r["rebuild_deterministic"]) for r in rec)
              == phases[p]["deterministic"]["k"], f"{p}: rebuild-deterministic is not one scene file and one trajectory")
    # the note: before the fix every rebuild wrote a different scene file (no fixed object order)
    _need(all(c["before"]["S"] == c["before"]["n"] for c in cands), "before: a scene with two rebuilds that wrote "
          "the same scene file")
    det = wp4_after["deterministic"]
    _need((det["before"], det["after"]) == (phases["before"]["deterministic"]["k"],
                                            phases["after"]["deterministic"]["k"]), "rebuild-deterministic differs")
    flips = wp4_after["paired"]["flip_table"]
    _need(flips["before_flip_after_flip"] + flips["before_flip_after_none"] == phases["before"]["flipped"]["k"]
          and flips["before_flip_after_flip"] + flips["before_none_after_flip"] == phases["after"]["flipped"]["k"],
          "the paired flip table does not add up to the flips")
    nondet = set(det["not_deterministic_run_ids"])
    groups = sorted({c["group"] for c in wp4_after["candidates"] if c["run_id"] in nondet})
    _need(len(nondet) == det["not_deterministic"] == phases["after"]["scenes"] - phases["after"]["deterministic"]["k"],
          "the scenes not rebuild-deterministic after the fix do not add up")
    _need(not nondet or groups == [VEHICLE], f"not rebuild-deterministic after the fix: groups {groups}, not vehicle "
          "only")
    _need(det["not_deterministic_all_scene_identical"] is True, "not rebuild-deterministic after the fix: the scene "
          "files differ")
    return {
        **phases,
        "not_deterministic_after": {"n": len(nondet), "group": VEHICLE, "scene_files_identical": True,
                                    "cause": "not investigated"},
        "mcnemar_exact_p": wp4_after["paired"]["mcnemar_exact_p"],
        "flipped_before_run_ids": list(wp4_after["before_flip_run_ids"]),
    }


# ---------- (b) the one investigated scene ----------

def _count(rows: Sequence[Mapping]) -> dict[str, Any]:
    return {
        "labels": [r["label"] for r in rows], "n": len(rows), "passed": sum(r["passed"] for r in rows),
        "failed": sum(not r["passed"] for r in rows), "trajectories": len({r["trajectory"] for r in rows}),
        "scene_files": len({r["scene_sha256"] for r in rows}),
    }


def _one_to_one(rows: Sequence[Mapping]) -> dict[str, list[str]]:
    """order -> trajectory over ``rows``; raises unless it is a bijection."""
    forward: dict[str, set[str]] = {}
    backward: dict[str, set[str]] = {}
    for r in rows:
        forward.setdefault(r["joint_order"], set()).add(r["trajectory"])
        backward.setdefault(r["trajectory"], set()).add(r["joint_order"])
    many = {o: sorted(t) for o, t in forward.items() if len(t) > 1}
    _need(not many, f"measured loads: one joint order with several trajectories {many}")
    many = {t: sorted(o) for t, o in backward.items() if len(o) > 1}
    _need(not many, f"measured loads: one trajectory with several joint orders {many}")
    return {o: sorted(t) for o, t in forward.items()}


def root_cause(doc: Mapping) -> dict[str, Any]:
    """Part (b): the denominators of the investigated scene and the identities its note states."""
    rows = doc["launches"]
    by = {r["label"]: r for r in rows}
    _need(len(by) == len(rows), "duplicate labels")
    rebuilds = [r for r in rows if r["kind"] == "rebuild"]
    same = [r for r in rebuilds if r["runtime"] in SAME_RUNTIMES and not r["frames_recorded"]]

    # the diagnostic runtime counts as the same condition only because a saved scene read on both gave one trajectory
    witnesses = [r["label"] for r in rows if r["kind"] == "reread" and r["runtime"] == "diagnostic"
                 and by[r["of"]]["runtime"] == "counted" and by[r["of"]]["kind"] == "rebuild"
                 and (r["scene_sha256"], r["trajectory"], r["step1"]) ==
                 (by[r["of"]]["scene_sha256"], by[r["of"]]["trajectory"], by[r["of"]]["step1"])]
    _need(bool(witnesses), "no saved scene read on both the counted and the diagnostic runtime with one trajectory: "
          "the diagnostic runtime cannot count as the same condition")

    # reads of a saved scene: the rebuild that saved it, its rereads; every read of one file gives one trajectory
    files = []
    for of in dict.fromkeys(r["of"] for r in rows if r["kind"] == "reread"):
        reads = [r for r in rows if r["scene_sha256"] == by[of]["scene_sha256"]]
        _need(reads[0]["label"] == of and all(r["kind"] == "reread" and r["of"] == of for r in reads[1:]),
              f"the reads of {of}'s saved scene are not its launch and its rereads")
        _need(len({(r["trajectory"], r["passed"]) for r in reads}) == 1,
              f"reads of {of}'s saved scene gave different trajectories or verdicts")
        _need(len({r["step1"] for r in reads if r["step1"] is not None}) == 1, f"reads of {of}: different step 1")
        files.append({"of": of, **_count(reads), "passed": reads[0]["passed"]})
    rereads = {
        "files": len(files), "reads": sum(f["n"] for f in files),
        "failed": sum(f["n"] for f in files if not f["passed"]),
        "trajectories": len({by[f["of"]]["trajectory"] for f in files}), "identical": True, "by_file": files,
    }
    _need(rereads["trajectories"] == rereads["files"], "two saved scenes read again gave one trajectory")

    measured = [r for r in rows if r["joint_order"] is not None]
    mapping = _one_to_one(measured)
    repeated = [[r["label"] for r in measured if r["joint_order"] == o] for o in mapping]
    measured_counts = {**_count(measured), "orders": len(mapping), "one_to_one": True,
                       "repeated_orders": [labels for labels in repeated if len(labels) > 1]}

    swaps = []
    for v in (r for r in rows if r["kind"] == "variant"):
        src = by[v["of"]]
        src_orders = {r["joint_order"] for r in measured if r["scene_sha256"] == src["scene_sha256"]}
        _need(len(src_orders) == 1, f"{v['label']}: the joint order of {src['label']}'s saved scene was not measured "
              "once")
        changed = {"joint_order": v["joint_order"] not in src_orders,
                   "trajectory": v["trajectory"] != src["trajectory"], "step1": v["step1"] != src["step1"]}
        same_as_source = [k for k, c in changed.items() if not c]
        _need(not same_as_source, f"{v['label']}: the swap did not change {same_as_source}")
        swaps.append({"label": v["label"], "of": src["label"], "changed": changed, "passed": v["passed"]})
    _need(len(swaps) == 1, f"{len(swaps)} file-order swaps, the note says one")

    added = {"frames": sum(r["frames_recorded"] and r["runtime"] == "counted" for r in rebuilds),
             "appearance_patch": sum(r["runtime"] == "appearance_patch" for r in rebuilds)}
    _need(len(same) + added["frames"] + added["appearance_patch"] == len(rebuilds),
          "the builds are not the same-condition ones plus those with frame recording or an appearance patch")
    _need(all(r["frames_recorded"] for r in rebuilds if r["runtime"] == "appearance_patch"),
          "an appearance-patch build without frame recording")
    return {
        "scene": dict(doc["scene"]),
        "loads": len(rows),
        "same_condition": {**_count(same), "rule": SAME_CONDITION, "witnesses": witnesses},
        "all_rebuilds": {**_count(rebuilds), "rule": "every rebuild of the specification, whatever the runtime and "
                                                    "frame recording; adds frame-recording and appearance-patch "
                                                    "launches"},
        "added": added,
        "rereads": rereads,
        "measured": measured_counts,
        "swap": swaps[0],
        "claims": CLAIMS,
    }


def rebuild_stability(launches: Mapping, wp4_before: Mapping, wp4_after: Mapping) -> dict[str, Any]:
    """The ``rebuild`` dict of ``review_v1.json``."""
    try:
        part_a = scenes(wp4_before, wp4_after)
        part_b = root_cause(launches)
    except (KeyError, TypeError, IndexError) as error:
        raise ReviewError(f"rebuild: malformed input ({error!r})") from None
    _need(part_b["scene"]["run_id"] in part_a["flipped_before_run_ids"],
          "the investigated scene is not one of the scenes that flipped before the fix")
    return {"scenes": part_a, "root_cause": part_b}


# ---------- LaTeX (table_rebuild) ----------

def _int(value: int) -> str:
    return format_value(value, "int")


def _kn(node: Mapping) -> str:
    return f"{_int(node['k'])}/{_int(node['n'])}"


def _ci(node: Mapping) -> str:
    lo, hi = (format_value(b, "dec", 2) for b in node["wilson95"])
    return f"{_kn(node)} [{lo}, {hi}]"


def _note(r: Mapping) -> str:
    a = r["scenes"]
    nd = a["not_deterministic_after"]
    p = format_value(a["mcnemar_exact_p"], "pvalue")
    excluded = [a[ph]["excluded_launches"] for ph in PHASES]
    aft = a["after"]
    _need(aft["same_scene_file"]["k"] == aft["scenes"] and aft["same_trajectory"]["k"] == aft["scenes"] - nd["n"],
          "the note says the scenes after the fix that are not rebuild-deterministic have one scene file")
    _need(a["before"]["same_scene_file"]["k"] == 0, "the note says every rebuild before the fix wrote another file")
    return (
        # A12 (page budget, PM): the flip and rebuild-deterministic definitions are Section 4's, not the note's
        "Before the fix every rebuild wrote a different scene file, as expected without a fixed object order. Every "
        "scene had passed when stored and passed by majority in both phases. Errored launches were run again and are "
        f"not counted ({excluded[0]} before, {excluded[1]} after). Flips before and after, paired by scene: exact McNemar $p={p}$. After the "
        f"fix, {nd['n']} vehicle scenes had one scene file but different trajectories; the cause was not "
        "investigated. Interval: Wilson 95\\%, the scene as the unit."
    )


def table_rebuild_tex(r: Mapping) -> str:
    """The ``table_rebuild`` block: a single-column float, label ``tab:rebuild``, from the stored ``rebuild`` dict.
    A8 round 2: part (a) only (the one-scene investigation, part (b), stays in the dict and its ``Nondet*`` macros)."""
    a = r["scenes"]
    bef, aft = a["before"], a["after"]
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        LINESPREAD,
        "\\footnotesize",
        "\\setlength{\\tabcolsep}{3pt}",
        "\\caption{Rebuild stability of the stored passing scenes before and after the fix that writes the scene "
        "file's objects in a fixed order (the checker's verdicts).}",
        "\\label{tab:rebuild}",
        "\\begin{tabular*}{\\columnwidth}{@{\\extracolsep{\\fill}}lcc@{}}",
        "\\toprule",
        "Stored passing scenes & Before the fix & After the fix \\\\",
        "\\midrule",
        f"Scenes & {_int(bef['scenes'])} & {_int(aft['scenes'])} \\\\",
        f"Rebuilds per scene & {_int(bef['rebuilds_per_scene'])} & {_int(aft['rebuilds_per_scene'])} \\\\",
        f"Launches & {_int(bef['launches'])} & {_int(aft['launches'])} \\\\",
        f"Flipped, $k/n$ [95\\% CI] & {_ci(bef['flipped'])} & {_ci(aft['flipped'])} \\\\",
        f"Same scene file & {_kn(bef['same_scene_file'])} & {_kn(aft['same_scene_file'])} \\\\",
        f"Same trajectory & {_kn(bef['same_trajectory'])} & {_kn(aft['same_trajectory'])} \\\\",
        f"Launches with stored verdict & {_kn(bef['stored_verdict'])} & {_kn(aft['stored_verdict'])} \\\\",
        "\\bottomrule",
        "\\end{tabular*}",
        "\\par\\smallskip",
        f"{{\\scriptsize\\raggedright {_note(r)}\\par}}",  # not centred like the float
        "\\end{table}",
    ]
    return "\n".join(lines) + "\n"
