"""Study versions in the analysis: the analysis side of typed deviations (06 §8.4: "any later change is a typed
`Deviation` that creates a new study version, reported separately"; checklist §6 (s), the manager's rulings of 23 Oct;
readiness gap 8).

* **Grouping.** Run records are grouped by (study, study version) and never pooled across versions.  A record's
  version and study come from the ``slot.json`` the campaign writes beside it (its ``study_version``, and the study
  that opens its slot key); a record without one ran before deviations existed and is version 1, of Study 2 if its
  cell is a Study 2 organisation, else of Study 1.  A derived record follows its parent run.  A deviation names the
  schedule's block ids (a slot key's middle part, ``G00-dev-apartment``), not task ids (``dev-apartment-canonical-g``),
  so the slot block each record ran in maps its reopenings to its task (:func:`block_tasks`).
* **The primary analysis is Study 1's version 1;** Table 1, the tests and every Study 1 section read it.  A Study 2 or
  Study 3 record never enters them, at any version: ``analyze_stage3`` is Study 1's analysis, and the other studies
  are counted here and analysed by their own entry points.
* **Reopened blocks.** A bumping deviation that reopens completed blocks sets ``v1_disposition`` when it is filed:
  ``keep`` leaves a reopened block's version 1 outcome in the version 1 analysis, ``exclude`` takes the block out of
  it (every cell's version 1 run, since the block is the unit).  If several deviations reopen a block, an
  ``exclude`` by any of them takes it out: each was decided at its filing, before the re-run's results.  The re-run
  is reported under the new version.
* **Split blocks** (design judgment, lane A): a block whose cells ran under different versions without a reopening
  (a version bump between two of its slots) is complete in no version.  It is left out of each version's analysis
  and listed; a version is never completed from another.
* **Later versions** get their own tables: each cell's DVC k/n with its Wilson interval, and C1, C2 and C2 by track
  as estimates over the blocks that version ran, with descriptive p-values.
* **A pooled sensitivity** runs only for a version pair Prereg-1 names (an input, empty by default);
  :func:`pool_versions` refuses any other pair.  In a pool, a block run under both versions takes the later
  version's runs (the re-run supersedes; design judgment), and a block version 1 excluded stays out of version 1's
  side.
* **The deviation log** for Supp. 1: each deviation's id, filing time, decision, kind, study, header changes, reopened
  blocks and disposition, with the version it created.

Deterministic; reads the records, their ``slot.json`` and the ledger's deviations; no model.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.v2.deviation import Deviation
from scenelab.eval_v2.confirmatory import BlockOutcomes, contrast
from scenelab.eval_v2.estimands import rate
from scenelab.eval_v2.variants import contrast_row
from scenelab.runs_v2.record import RunRecordV2

SLOT_NAME: Final = "slot.json"
PRIMARY: Final = 1
STUDY1: Final = "S1"
Key = tuple[str, int]  # (study, version)
Slot = (
    tuple[str, int] | tuple[str, int, str]
)  # (study, version) or (study, version, the slot's block id)
LATER_READING: Final = (
    "reported separately (06 §8.4): estimates over the blocks this version ran, p-values descriptive; never pooled "
    "with another version unless Prereg-1 names the pair"
)


def study_of_cell(cell: str) -> str:
    return "S2" if cell.startswith("Q2-") else "S1"


def load_study_versions(directory: Path) -> dict[str, Slot]:
    """run id -> (study, version, block) from each run's ``slot.json`` (the campaign's ``runs/<run_id>/``; an aborted
    attempt's directory has one too, and no record)."""
    out: dict[str, Slot] = {}
    for path in sorted(directory.rglob(SLOT_NAME)):
        doc = json.loads(path.read_text(encoding="utf-8"))
        study, block = str(doc["slot"]).split("/")[:2]
        out[path.parent.name] = (study, int(doc.get("study_version") or 1), block)
    return out


def key_of(record: RunRecordV2, versions: Mapping[str, Slot] | None) -> Key:
    found = (versions or {}).get(str(record.run_id))
    return (found[0], found[1]) if found is not None else (study_of_cell(record.cell), PRIMARY)


def block_tasks(
    records: Sequence[RunRecordV2], versions: Mapping[str, Slot] | None
) -> dict[str, str]:
    """The schedule's block id -> the task its records ran (from each record's slot); a block holding runs of two
    tasks is refused."""
    out: dict[str, str] = {}
    for r in records:
        found = (versions or {}).get(str(r.run_id))
        if found is None or len(found) < 3:
            continue
        block = str(found[-1])
        if out.setdefault(block, r.task_id) != r.task_id:
            raise ValueError(f"slot block {block} holds runs of tasks {out[block]} and {r.task_id}")
    return out


def v1_exclusions(
    deviations: Sequence[Deviation], block_task: Mapping[str, str] | None = None
) -> dict[tuple[str, str], str]:
    """(study, task id) -> the deviation that takes the block's version 1 outcome out of the version 1 analysis; a
    reopened schedule block id is mapped to its task by ``block_task`` (:func:`block_tasks`)."""
    out: dict[tuple[str, str], str] = {}
    for d in deviations:
        if d.v1_disposition != "exclude":
            continue
        named = ["*"] if d.reopen == "all" else list(d.reopen) if isinstance(d.reopen, list) else []
        blocks = [(block_task or {}).get(b, b) for b in named]
        for study in ("S1", "S2", "S3b"):
            if d.applies_to(study):
                for block in blocks:
                    out.setdefault((study, block), d.deviation_id)
    return out


def excluded(study: str, block: str, exclusions: Mapping[tuple[str, str], str]) -> str | None:
    return exclusions.get((study, block)) or exclusions.get((study, "*"))


def partition(
    records: Sequence[RunRecordV2], versions: Mapping[str, Slot] | None
) -> dict[Key, list[RunRecordV2]]:
    out: dict[Key, list[RunRecordV2]] = {}
    for r in records:
        out.setdefault(key_of(r, versions), []).append(r)
    return dict(sorted(out.items()))


def split_blocks(by_version: Mapping[Key, Sequence[RunRecordV2]]) -> dict[Key, list[str]]:
    """Per version, the blocks some of whose cells ran under another version of the same study only (no run of
    that cell on the block in this version)."""
    cells: dict[tuple[str, str], dict[int, set[str]]] = {}
    for (study, version), runs in by_version.items():
        for r in runs:
            if r.arm is None:
                cells.setdefault((study, r.task_id), {}).setdefault(version, set()).add(r.cell)
    out: dict[Key, list[str]] = {}
    for (study, block), per_version in cells.items():
        every = set().union(*per_version.values())
        for version, mine in per_version.items():
            if mine != every:
                out.setdefault((study, version), []).append(block)
    return {k: sorted(v) for k, v in sorted(out.items())}


def deviation_log(deviations: Sequence[Deviation]) -> list[dict[str, Any]]:
    """Supp. 1's deviation log, in filing order, with the study version each bump created."""
    versions = {"S1": PRIMARY, "S2": PRIMARY, "S3b": PRIMARY}
    log = []
    for d in deviations:
        created: dict[str, int] = {}
        if d.bumps:
            for study in versions:
                if d.applies_to(study):
                    versions[study] += 1
                    created[study] = versions[study]
        log.append(
            {
                "id": d.deviation_id,
                "filed_at": d.filed_at,
                "decided_by": d.decided_by,
                "kind": d.kind,
                "study": d.study,
                "description": d.description,
                "changes": {
                    k: {"from": c.before, "to": c.after} for k, c in d.header_changes.items()
                },
                "reopen": d.reopen,
                "disposition": d.v1_disposition,
                "creates_version": created or None,
            }
        )
    return log


def version_tables(records: Sequence[RunRecordV2], lint_class: Mapping[str, str]) -> dict[str, Any]:
    """A later version's own tables: each cell's DVC k/n, and C1, C2 and C2 by track over the blocks where both
    cells ran in this version (blocks missing a cell listed), p-values descriptive."""
    dvc: dict[str, dict[str, int]] = {}
    track: dict[str, Any] = {}
    for r in records:
        if r.arm is not None or r.dvc is None:
            continue
        cell = dvc.setdefault(r.cell, {})
        if r.task_id in cell:
            raise ValueError(f"{r.cell} has two runs on block {r.task_id} in one version")
        cell[r.task_id] = int(r.dvc.valid)
        track[r.task_id] = r.track
    outcomes = BlockOutcomes(dvc=dvc, track=track, lint_class=dict(lint_class))
    out: dict[str, Any] = {
        "blocks": {t: sum(1 for v in track.values() if v == t) for t in ("G", "R")},
        "by_cell": {cell: rate(sum(v.values()), len(v)) for cell, v in sorted(dvc.items())},
        "reading": LATER_READING,
    }
    for name, comparator, which in (
        ("c1", "MA-static", "G"),
        ("c2", "S*-struct", None),
        ("c2_G", "S*-struct", "G"),
        ("c2_R", "S*-struct", "R"),
    ):
        blocks = [b for b in outcomes.blocks(which) if b in dvc.get("MA", {})]  # type: ignore[arg-type]
        both = [b for b in blocks if b in dvc.get(comparator, {})]
        if not both:
            out[name] = {"n": 0, "blocks_missing_a_cell": blocks}
            continue
        c = contrast(f"{name} later version", outcomes, "MA", comparator, both)
        out[name] = contrast_row(c) | {"blocks_missing_a_cell": sorted(set(blocks) - set(both))}
    return out


def pool_versions(
    by_version: Mapping[Key, Sequence[RunRecordV2]],
    study: str,
    pair: tuple[int, int],
    named: Collection[tuple[int, int]],
    exclusions: Mapping[tuple[str, str], str],
) -> list[RunRecordV2]:
    """The records of a pooled sensitivity Prereg-1 names: refused for any other pair.  A block run under both
    versions takes the later version's runs; a block version 1 excluded stays out of version 1's side."""
    first, later = sorted(pair)
    if (first, later) not in {tuple(sorted(p)) for p in named}:
        raise ValueError(
            f"versions {first} and {later} of {study} are not a pooled sensitivity Prereg-1 names: every version is "
            "reported separately (06 §8.4)"
        )
    late = list(by_version.get((study, later), []))
    late_blocks = {r.task_id for r in late}
    early = [
        r
        for r in by_version.get((study, first), [])
        if r.task_id not in late_blocks
        and not (first == PRIMARY and excluded(study, r.task_id, exclusions))
    ]
    return early + late


def primary_records(
    by_version: Mapping[Key, Sequence[RunRecordV2]],
    exclusions: Mapping[tuple[str, str], str],
    split: Mapping[Key, Sequence[str]],
) -> list[RunRecordV2]:
    """Study 1's version 1, without the blocks a reopening excluded and the split blocks.  Records of Study 2 and
    Study 3 never enter it, whatever their version."""
    return [
        r
        for (study, version), runs in by_version.items()
        if study == STUDY1 and version == PRIMARY
        for r in runs
        if not excluded(study, r.task_id, exclusions)
        and r.task_id not in split.get((study, version), ())
    ]


def versions_section(
    by_version: Mapping[Key, Sequence[RunRecordV2]],
    deviations: Sequence[Deviation],
    lint_class: Mapping[str, str],
    pooled: Collection[tuple[int, int]],
    block_task: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """The analysis's study-version sections: the versions present, version 1's exclusions, the split blocks, each
    later version's own tables, the pooled sensitivities Prereg-1 names and the deviation log (Supp. 1)."""
    exclusions = v1_exclusions(deviations, block_task)
    split = split_blocks(by_version)
    v1_out: dict[str, Any] = {}
    for (study, version), runs in by_version.items():
        if study != STUDY1 or version != PRIMARY:
            continue
        for block in sorted({r.task_id for r in runs}):
            if found := excluded(study, block, exclusions):
                v1_out.setdefault(study, {})[block] = found
    later = {
        f"{study} v{version}": version_tables(
            [r for r in runs if r.task_id not in split.get((study, version), ())], lint_class
        )
        | {"split_blocks_left_out": list(split.get((study, version), ()))}
        for (study, version), runs in by_version.items()
        if study == STUDY1 and version != PRIMARY
    }
    pools: dict[str, Any] = {}
    for first, second in sorted({tuple(sorted(p)) for p in pooled}):
        for study in sorted({s for s, _ in by_version if s == STUDY1}):
            if (study, first) in by_version and (study, second) in by_version:
                pool = pool_versions(by_version, study, (first, second), pooled, exclusions)
                pools[f"{study} v{first}+v{second}"] = version_tables(pool, lint_class) | {
                    "reading": "a pooled sensitivity Prereg-1 names; the primary analysis stays version 1"
                }
    return {
        "study_versions": {
            "present": {
                f"{study} v{version}": len(runs) for (study, version), runs in by_version.items()
            },
            "primary": "Study 1's version 1 (Table 1, the tests and every section above)",
            "other_studies": {
                f"{study} v{version}": len(runs)
                for (study, version), runs in by_version.items()
                if study != STUDY1
            },
            "other_studies_reading": "Study 2 and 3 records never enter Study 1's analysis; their own entry points "
            "analyse them",
            "v1_excluded_blocks": v1_out,
            "split_blocks": {f"{s} v{v}": list(b) for (s, v), b in split.items()},
            "pooled_named": sorted({tuple(sorted(p)) for p in pooled}),
        },
        "later_versions": later,
        "pooled_sensitivity": pools,
        "deviation_log": deviation_log(deviations),
    }
