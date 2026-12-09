"""One-off exporter: Lane C's WP1 mutation batch 1 (verify_v3 on the mutants) into ``data/v4/wp1_batch1/``.

Byte copies of six files under ``--v4-dir`` (``/mnt/cold/scenelab-isarc27/v4``), each refused unless its sha256 is the
pinned one:

* ``wp1-mutation/batch1/raw-mutants/results.json`` -> ``mutants_results.json``: the 60 executed items and their 300
  launch rows (5 seeds, 1 launch each);
* ``wp1-mutation/batch1/raw-parents/results.json`` -> ``parents_results.json``: the 8 unmutated parents x 5 seeds;
* ``wp1-mutation/batch1/mutants/manifest.json`` -> ``mutants_manifest.json``: the 116 (operator, base, placement)
  combinations with the contract pre-check result of each;
* ``wp1-mutation/batch1/parents/items.json`` -> ``parents_items.json``;
* ``registration/wp1_operators.json`` -> ``wp1_operators.json`` (the operators, WP1-operators-v1);
* ``registration/wp1_operator_checks_v3.json`` -> ``wp1_operator_checks_v3.json`` (per (operator, placement): the
  contract reason regex, the fidelity elements and the verify_v3 predicates meant to cover the defect).

Four more files are not copied; their sha256 are recorded in the MANIFEST entries: ``EXECUTION-NOTE-C.md``, the
registrations ``WP3-analysis-v1.md`` and ``WP1-operators-v1.md`` (all three pinned and checked) and
``WP3-analysis-DEVIATIONS.md``, which is append-only and so not pinned: its sha256 at export time is stored.

The files must agree with each other before anything is written: the launch records of both result files and the
manifest come from the same commit (``git_head``) on a clean tree and the same runtime lock, the manifest was made
from ``wp1_operators.json`` (and so was ``wp1_operator_checks_v3.json``), the manifest holds exactly the combinations
of the operators file with their ground truth and class, every executed item is a manifest row that passed the
contract pre-check (same candidate, scene and goal), and every manifest row that was not executed was rejected by the
pre-check (or is listed as skipped with a reason). Nothing is written otherwise.

The verify_v3 verdicts on mutants must not reach Lane D before eval_v4 v1.0 (clean room): this branch is not pushed.
Not part of ``make_all`` (which computes the detection tables from the copies, ``analysis/wp1_v3.py``).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Final, NamedTuple

from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
V4_DIR_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4")
OUTPUT_DIR: Final = "data/v4/wp1_batch1"
BATCH: Final = "wp1-mutation/batch1"

MUTANTS_RESULTS_SHA256: Final = "39e77d32dae60d16748bba9e094b70b3715a51855de4d49cf2a662f214a27c77"
PARENTS_RESULTS_SHA256: Final = "eec49a2cf05566f9ec7c1d1d91a1f1670717147d43fb2bdb873ddb5aa04d4368"
MUTANTS_MANIFEST_SHA256: Final = "dc75c3f250a7d2ef8b181dbdfa31deb57765d5a3b16ecb130f950e1c493f978b"
PARENTS_ITEMS_SHA256: Final = "e7a34ffc6f1b6ad4a7c1b0495e0c751cd04d728920eb434f57fbebb4f70673fa"
OPERATORS_SHA256: Final = "ff6cb795057d88a7c09dad1ece9e35169f60db946a8f0ab8f2162cf772b73cf2"
CHECKS_V3_SHA256: Final = "960c07159f3de5f14cc51bd542c404a091e5dc098048b324f43d0745554e0a55"
EXECUTION_NOTE_SHA256: Final = "70ff59d61323dbddb1bb9a463e8fa35d3e49467d35090bd412130ed22e367082"
WP3_ANALYSIS_SHA256: Final = "3c5a17cf99c32507bd11ec967daaf5c285c4c8cbbc4ea3e8f5ba8a9aeec2ab86"
WP1_OPERATORS_MD_SHA256: Final = "751717110862320448323142884d775fcc98121f614f8752c305b26fff6d2df5"

BATCH_REF: Final = (
    "Lane C WP1 mutation batch 1 (EXECUTION-NOTE-C.md): verify_v3 on the mutants and unmutated parents; "
    "registrations WP1-operators-v1, WP3-analysis-v1 (+ its append-only DEVIATIONS, sha256 at export time in "
    "wp3_deviations_sha256)"
)
DEVIATIONS_FILE: Final = "registration/WP3-analysis-DEVIATIONS.md"


class Copy(NamedTuple):
    """One byte copy: the file under ``--v4-dir``, its pinned sha256 name, its place in the repository."""

    source: str
    pin: str
    destination: str


COPIES: Final = (
    Copy(f"{BATCH}/raw-mutants/results.json", "MUTANTS_RESULTS_SHA256", f"{OUTPUT_DIR}/mutants_results.json"),
    Copy(f"{BATCH}/raw-parents/results.json", "PARENTS_RESULTS_SHA256", f"{OUTPUT_DIR}/parents_results.json"),
    Copy(f"{BATCH}/mutants/manifest.json", "MUTANTS_MANIFEST_SHA256", f"{OUTPUT_DIR}/mutants_manifest.json"),
    Copy(f"{BATCH}/parents/items.json", "PARENTS_ITEMS_SHA256", f"{OUTPUT_DIR}/parents_items.json"),
    Copy("registration/wp1_operators.json", "OPERATORS_SHA256", f"{OUTPUT_DIR}/wp1_operators.json"),
    Copy("registration/wp1_operator_checks_v3.json", "CHECKS_V3_SHA256", f"{OUTPUT_DIR}/wp1_operator_checks_v3.json"),
)
# Checked, not copied: (file under --v4-dir, pin name, MANIFEST extra key).
CHECKED: Final = (
    (f"{BATCH}/EXECUTION-NOTE-C.md", "EXECUTION_NOTE_SHA256", "execution_note_sha256"),
    ("registration/WP3-analysis-v1.md", "WP3_ANALYSIS_SHA256", "wp3_analysis_sha256"),
    ("registration/WP1-operators-v1.md", "WP1_OPERATORS_MD_SHA256", "wp1_operators_md_sha256"),
)
SOURCES: Final = {c.destination.rsplit("/", 1)[1].removesuffix(".json"): c.source for c in COPIES}


class ExportError(ValueError):
    """The cold store does not hold the pinned batch files, or they do not agree with each other."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _checked(path: Path, sha256: str) -> bytes:
    """The bytes of ``path``, which must have the pinned ``sha256``."""
    try:
        data = path.read_bytes()
    except OSError:
        raise ExportError(f"cannot read {path}") from None
    if _sha256(data) != sha256:
        raise ExportError(f"{path}: sha256 is not the pinned {sha256}")
    return data


def _doc(raw: bytes, name: str) -> dict:
    try:
        doc = json.loads(raw)
    except ValueError as error:
        raise ExportError(f"{name}: not JSON ({error})") from None
    if not isinstance(doc, dict):
        raise ExportError(f"{name}: not an object")
    return doc


def _get(doc: dict, name: str, *path: str):
    node = doc
    for step in path:
        if not isinstance(node, dict) or step not in node:
            raise ExportError(f"{name}: no {'.'.join(path)!r}")
        node = node[step]
    return node


def _same(got: object, want: object, what: str) -> None:
    if got != want:
        raise ExportError(f"{what} is {got!r}, not {want!r}")


def _operator_combos(operators: dict) -> dict[tuple[str, str, str], tuple[str, str]]:
    """(operator, base, placement) -> (ground truth, failure class) of ``wp1_operators.json``."""
    combos = {}
    for operator in _get(operators, "wp1_operators.json", "operators"):
        for base in operator["bases"]:
            for placement in operator["placements"]:
                combos[(operator["operator_id"], base, placement)] = (
                    operator["ground_truth"], operator["failure_class"],
                )
    return combos


def check_consistency(files: dict[str, bytes]) -> None:
    """The copies agree with each other (``files``: the six copies by ``Copy.source``)."""
    docs = {name: _doc(files[source], f"{name}.json") for name, source in SOURCES.items()}
    manifest, mutants, parents = docs["mutants_manifest"], docs["mutants_results"], docs["parents_results"]
    source = _get(manifest, "mutants_manifest.json", "source")
    head = _get(manifest, "mutants_manifest.json", "source", "git_head")
    _same(source.get("dirty"), False, "mutants_manifest.json: source.dirty")
    for name, results in (("mutants_results", mutants), ("parents_results", parents)):
        _same(_get(results, f"{name}.json", "provenance", "git_head"), head, f"{name}.json: provenance.git_head")
        _same(_get(results, f"{name}.json", "provenance", "dirty"), False, f"{name}.json: provenance.dirty")
    _same(
        _get(parents, "parents_results.json", "runtime_lock_sha256"),
        _get(mutants, "mutants_results.json", "runtime_lock_sha256"),
        "parents_results.json: runtime_lock_sha256 (the mutants' lock)",
    )
    _same(source.get("operators_sha256"), OPERATORS_SHA256, "mutants_manifest.json: source.operators_sha256")
    _same(
        _get(docs["wp1_operator_checks_v3"], "wp1_operator_checks_v3.json", "operators_file", "sha256"),
        OPERATORS_SHA256, "wp1_operator_checks_v3.json: operators_file.sha256",
    )
    rows = _get(manifest, "mutants_manifest.json", "rows")
    by_id = {row["mutant_id"]: row for row in rows}
    if len(by_id) != len(rows):
        raise ExportError("mutants_manifest.json: a mutant_id is listed twice")
    wanted = _operator_combos(docs["wp1_operators"])
    got = {(r["operator_id"], r["base_task_id"], r["placement"]): (r["ground_truth"], r["failure_class"]) for r in rows}
    if got != wanted:
        raise ExportError("mutants_manifest.json: the combinations differ from those of wp1_operators.json")
    executed = {item["item_id"]: item for item in _get(mutants, "mutants_results.json", "items")}
    for item_id, item in executed.items():
        row = by_id.get(item_id)
        if row is None:
            raise ExportError(f"mutants_results.json: executed item {item_id!r} is not a manifest row")
        if row["contract"]["rejected"]:
            raise ExportError(f"mutants_results.json: executed item {item_id!r} was rejected by the contract pre-check")
        for field in ("candidate_id", "scene_sha256", "goal_sha256"):
            _same(item.get(field), row[field], f"mutants_results.json: item {item_id!r} {field}")
    for row in rows:
        if row["mutant_id"] not in executed and not (row["contract"]["rejected"] or row["reason"]):
            raise ExportError(
                f"mutants_manifest.json: {row['mutant_id']!r} was not executed, not rejected by the contract "
                "pre-check and has no skip reason"
            )
    unknown = {r["item_id"] for r in _get(mutants, "mutants_results.json", "rows")} - set(executed)
    if unknown:
        raise ExportError(f"mutants_results.json: launch rows of unknown items {sorted(unknown)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--v4-dir", type=Path, default=V4_DIR_DEFAULT)
    args = parser.parse_args(argv)
    pins = globals()
    try:
        copies = {c.source: _checked(args.v4_dir / c.source, pins[c.pin]) for c in COPIES}
        extra = {key: _sha256(_checked(args.v4_dir / name, pins[pin])) for name, pin, key in CHECKED}
        try:
            extra["wp3_deviations_sha256"] = _sha256((args.v4_dir / DEVIATIONS_FILE).read_bytes())
        except OSError:
            raise ExportError(f"cannot read {args.v4_dir / DEVIATIONS_FILE}") from None
        check_consistency(copies)
        extra["git_head"] = _get(_doc(copies[SOURCES["mutants_manifest"]], "mutants_manifest.json"),
                                 "mutants_manifest.json", "source", "git_head")
    except (ExportError, OSError, ValueError, KeyError, TypeError) as error:
        print(f"export_wp1_batch1: {error!r}", file=sys.stderr)
        return 1
    manifest = args.root / "data/MANIFEST.json"
    for copy in COPIES:
        path = args.root / copy.destination
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(copies[copy.source])
        add_entry(
            manifest, path, repo=REPO_SLUG, ref=BATCH_REF, original_path=str(args.v4_dir / copy.source), extra=extra
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
