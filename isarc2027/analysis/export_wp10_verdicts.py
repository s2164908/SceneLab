"""Export the WP10 verdicts file (``wp10-verdicts/v1``), the input Lane A / the PM give the page sampler
``study/wp10/sample_pages.py`` (Lane D, frozen at cab8bf7; not changed here).

    uv run python -m analysis.export_wp10_verdicts --out PATH --parents-eval-v4-dir DIR      # the final file
    uv run python -m analysis.export_wp10_verdicts --out PATH --partial                      # old runs only

Registration: ``WP10-expert-v1.md`` (frozen, sha256 ``44f93e11...``), sections 3.2 (population, verdict sources,
value mapping, row-count check), 3.3, 3.5, 3.6; ``WP10-expert-DEVIATIONS.md`` D1 and ``WP3-analysis-DEVIATIONS.md``
D9.  The file layout is the sampler's (its docstring and ``_parse_verdict_row``): every document this module writes
is first parsed with the sampler's own ``parse_json`` / ``parse_verdicts``.

Rows
----
* ``old_run``: the 108 counted runs, read with the repository's reader (``analysis.execution.load_records`` and
  ``cell_runs`` over ``data/{stage31,site}/readout.json``, as ``analysis.review_v1`` does).  The one stage31 record
  the readout does not count must be ``s31-98bb59b6ab8422b52a85`` (the harness-defect record superseded by
  ``s31-b13f559e5b3e2cbeb51a``, D9); it is not listed.
* ``wp1_parent``: the 8 bases of WP1 batch 1 (``data/v4/wp1_batch1/parents_results.json``, read with
  ``analysis.wp1_v3``'s parent reader).  Each base takes its seed 11 launch, or, when that launch has no recorded
  execution (not a counted launch, no evidence directory, or no episode file in it), the first of seeds 22, 33, 44,
  55 that has one (D1, D9: by seed order only, never by verdict).

No recorded execution (3.2, the row "run 记录里没有执行，或没有 episode 文件"; controller ruling on A14): a run whose
record has no execution, or whose scored execution's evidence directory holds no episode file (``EPISODE_FILE``,
``telemetry/actors.csv``), is ``no_recorded_execution``.  This is decided from the record and the evidence directory
before eval_v4's ``overall`` is looked at.  An evidence directory that does not exist at all is refused (an unmounted
disk must not turn runs into "no execution").  On the real data this gives 14 runs: 11 records with no execution and 3
``i27-s2-w1`` runs whose scored ``final`` execution has only ``build_manifest.json`` and ``job.json``.  For those 3,
eval_v4 has a JSON (overall n/a, scene ``not_built``); the exporter checks that its ``overall`` is n/a and otherwise
does not use it.

Fields
------
* ``verify_v3_verdict`` of an old run.  **Decided: run status (PM R195, WP10-expert-DEVIATIONS D2).**  The
  registration read it two ways that
  differ on exactly one counted run, ``s31-1e0501491c8707e44ed3`` (c04/O1/22: status ``failed``, the selected
  execution 0 verified PLACED, its replay lost the verdict):

  - WP10 3.2: the record's top-level ``status`` / ``outcome_code`` (``"passed"`` -> pass), as eval_v4 does (PM R6;
    ``adjudication.verify_v3.source``);
  - WP3-analysis-v1 section 2 (which WP10 3.2 also says to follow): the verdict on the compared execution (the
    selected one, else the last hazard execution), "不用 run 的 status".

  ``VERIFY_V3_READING`` is the one switch: ``"run_status"`` (the ruling: PM R195, DEVIATIONS D2) or
  ``"compared_execution"`` (passed iff that execution's ``verification`` has a non-empty ``predicates`` with none
  false, ``compile_fidelity`` not false and no ``error``).  Both readings are computed for every run with an
  execution; the number of runs where they differ is reported (``verify_v3_readings_differ``, a count only; 1 on the
  real data).  Under ``"compared_execution"``, a run where the two readings differ cannot use eval_v4's adjudication
  (which is relative to ``status``): its disagreement layer is written null (allowed: description only) and the
  adjudication is checked against the ``status`` reading.  A run with no recorded execution gets null (a run-level
  outcome code is not a verdict, WP3 section 2).  Parents: the chosen launch's ``passed`` (``wp1_v3.parse_run``).
* The scored execution (3.2): role ``selected`` (``selection.execution_index``), else ``final`` (the last hazard
  execution when it is not the first candidate's), else ``gen0`` (the first candidate's hazard execution): the rule
  of ``eval_v4/devset.py``, recomputed from the record and required to be the per-run JSON
  ``<run_id>__<role>__<index>.json`` under ``<eval_v4 dir>/runs/``; a record with no execution is
  ``no_recorded_execution`` and must be listed in ``run_manifest.json`` ``unscored_records``, with no JSON.
* ``eval_v4_overall`` from the JSON's ``overall`` (eval_v4 writes pass | fail | n/a, ``eval_v4/runner.py``
  ``finish``): pass -> ``pass``, fail -> ``fail``, n/a -> ``not_evaluable`` (a required layer could not be
  evaluated).  An n/a that eval_v4 gives an infeasible run (``summary.counted_separately`` or
  ``summary.needs_review``) is refused: the registration maps ``infeasible_for_robot`` to "not passed", but eval_v4
  does not say ``infeasible_for_robot`` in ``overall``, and which n/a means that is not decided here.
* ``eval_v4_json_sha256``: sha256 of the JSON file's bytes; it must equal the sha256 ``run_manifest.json`` lists for
  that file.  The JSON's ``run_id``, ``execution.role`` / ``execution.index`` and ``eval_v4_version`` (1.0.0) are
  checked too.
* ``eval_v4_disagreement_layer``: the distinct ``adjudication.disagreement[*].layer`` values in the order scene,
  execution, safety; null when the list is empty.  The list must be non-empty exactly when verify_v3 and eval_v4
  disagree, and ``adjudication.verify_v3.passed`` must be this file's verify_v3 verdict (old runs: also
  ``adjudication.verify_v3.run_status`` = the record's ``status``).
* ``telemetry_behaviour_label``: ``safety.behavior_observed`` (the hazard arm's STOP / SLOW / CONTINUE label from
  the telemetry; null without safety semantics).
* ``not_evaluable`` and ``no_recorded_execution`` rows are not candidates: layer and label are null (sampler).

Final file and partial file
---------------------------
An eval_v4 directory (``--eval-v4-dir``) is either ONE eval_v4 output (``run_manifest.json`` and ``runs/*.json``,
the dev run's layout) or a folder whose immediate subfolders are all such outputs ("parts"; Lane D's WP10 run
``/mnt/cold/scenelab-isarc27/eval_v4/wp10/v1.0`` has ``stage31/`` and ``site/``, because a run index holds one
experiment).  Every part is read: its manifest's eval_v4 version must be 1.0.0, all parts must name the same
``eval_v4_source_sha256``, a file name or run_id in two parts is refused, every JSON's sha256 must be its part
manifest's and, when the folder has a top-level ``RUNS.SHA256SUMS`` (``<sha256>  ./<part>/runs/<file>``), that file
must list exactly the parts' JSON files with the same sha256; ``unscored_records`` are taken from all parts.

The final file needs the parents' eval_v4 results (``--parents-eval-v4-dir``).  A parent's JSON is the one whose ``execution.evidence_dir`` is, after
``os.path.normpath`` only (no other rewriting), exactly the chosen launch's ``evidence`` path in Lane C's
``parents_results.json``, i.e. the launch directory ``.../raw-parents/parent__<task>/s<seed>-l1``: Lane D's adapter
must record that same directory (not a subdirectory, not a copy elsewhere), or every parent is refused.  The row's
run_id is the JSON's ``run_id`` (Lane D's format ``wp1-parent-<task_id>-s<seed>``, e.g. ``wp1-parent-s31-c5-s11``;
the exporter does not build it, so D's renders and the JSON agree by construction).  ``wp10-verdicts/v1`` has a single
``eval_v4_json_dir``, so both populations' results must be in one eval_v4 directory (one output or one folder of
parts): a parents directory other than ``--eval-v4-dir`` is refused.  The final file is refused unless it holds exactly 108 ``old_run`` rows and one
``wp1_parent`` row for each of the 8 base tasks (3.2).

Without the parents' eval_v4 output the command refuses to write unless ``--partial`` is given.  Then ``--out``
gets the 108 ``old_run`` rows only, with ``wp1_parent_verify_v3_source`` null: the sampler's schema has no value for
a missing eval_v4 verdict and no room for a marker (unknown keys are errors), so the file parses with
``parse_verdicts`` but the sampler refuses it at the join and the row-count check (no ``wp1_parent`` row).  Beside
it, ``<out stem>.parents_pending.json`` (schema ``wp10-verdicts-parents-pending/v1``, not a sampler input) states that
the file is incomplete and holds the 8 parents' chosen launch, evidence directory and verify_v3 side.

``eval_v4_json_dir`` is written as an absolute path (``Path.resolve``): the ``runs/`` directory of a single output,
or the top folder of a folder of parts (controller ruling, A14 round 2: the sampler only records the string).

Deterministic: the same inputs give the same bytes (rows by population, then run_id; UTF-8, two-space indent).  An
existing output path is never overwritten.  Not part of ``make_all``.  Every refusal raises ``ExportError``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from analysis import wp1_v3
from analysis.execution import cell_runs, load_records
from analysis.export_wp1_batch1 import PARENTS_ITEMS_SHA256, PARENTS_RESULTS_SHA256
from study.wp10 import sample_pages as sampler

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
DATA_DIR: Final = REPO_ROOT / "data"
EVAL_V4_DIR: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/dev/v1.0")
EVAL_V4_VERSION: Final = "1.0.0"
PARENTS_RESULTS: Final = "data/v4/wp1_batch1/parents_results.json"  # wp1_parent_verify_v3_source (repo-relative)
PARENTS_ITEMS: Final = "data/v4/wp1_batch1/parents_items.json"
PENDING_SCHEMA: Final = "wp10-verdicts-parents-pending/v1"
PENDING_SUFFIX: Final = ".parents_pending.json"

MATRICES: Final = ("stage31", "site")
# D9: the only record of data/stage31/records the readout does not count, and the record that supersedes it.
SUPERSEDED: Final = {"s31-98bb59b6ab8422b52a85": "s31-b13f559e5b3e2cbeb51a"}
PARENT_SEED_ORDER: Final = (11, 22, 33, 44, 55)  # D1 / D9: seed 11, else the first of 22, 33, 44, 55
POPULATION_ORDER: Final = {p: i for i, p in enumerate(sampler.POPULATIONS)}
OVERALL_MAP: Final = {"pass": "pass", "fail": "fail", "n/a": "not_evaluable"}
NO_EXECUTION: Final = "no_recorded_execution"
NOT_EVALUABLE: Final = "not_evaluable"
HAZARD: Final = "hazard"
EPISODE_FILE: Final = "telemetry/actors.csv"  # the episode file of an execution's evidence directory (3.2, 3b)
# The old runs' verify_v3 reading: ONE switch; run status per PM R195 / WP10-expert-DEVIATIONS D2 (module docstring).
VERIFY_V3_READINGS: Final = ("run_status", "compared_execution")
VERIFY_V3_READING: Final = "run_status"

ROW_KEYS: Final = sampler.VERDICTS_ROW_KEYS


class ExportError(ValueError):
    """An input does not fit the rules above, or the output would not be a valid, complete verdicts file."""


@dataclass(frozen=True)
class Row:
    """One verdicts row and the facts behind it that are not written into the file."""

    run_id: str
    population: str
    task_id: str
    verify_v3_verdict: str | None
    eval_v4_overall: str
    eval_v4_json_sha256: str | None
    eval_v4_disagreement_layer: tuple[str, ...] | None
    telemetry_behaviour_label: str | None
    readings_differ: bool = False  # not written: status and the compared execution give different verify_v3

    def as_json(self) -> dict:
        return {
            "run_id": self.run_id,
            "population": self.population,
            "verify_v3_verdict": self.verify_v3_verdict,
            "eval_v4_overall": self.eval_v4_overall,
            "eval_v4_json_sha256": self.eval_v4_json_sha256,
            "eval_v4_disagreement_layer": (
                None if self.eval_v4_disagreement_layer is None else list(self.eval_v4_disagreement_layer)
            ),
            "telemetry_behaviour_label": self.telemetry_behaviour_label,
        }


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _strict_json(data: bytes, name: str) -> object:
    """JSON read as strictly as the sampler reads its inputs (no duplicate keys, no NaN)."""
    try:
        return sampler.parse_json(data, name)
    except sampler.CandidateTableError as error:
        raise ExportError(str(error)) from None


def _read(path: Path, name: str) -> bytes:
    try:
        return Path(path).read_bytes()
    except OSError as error:
        raise ExportError(f"{name}: cannot read {path} ({error.strerror})") from None


# ---------------------------------------------------------------------------------------------------------------
# eval_v4 output: run_manifest.json and the per-run JSON


def _load_part(part: Path) -> tuple[dict[str, str], dict[str, str], object]:
    """One eval_v4 output: (file name -> manifest sha256, unscored run_id -> reason, eval_v4_source_sha256)."""
    manifest = _strict_json(_read(part / "run_manifest.json", "eval_v4 run manifest"), "run_manifest.json")
    where = f"{part}/run_manifest.json"
    if not isinstance(manifest, dict):
        raise ExportError(f"{where}: not an object")
    if manifest.get("eval_v4_version") != EVAL_V4_VERSION:
        raise ExportError(f"{where}: eval_v4_version {manifest.get('eval_v4_version')!r}, not {EVAL_V4_VERSION}")
    shas: dict[str, str] = {}
    for i, entry in enumerate(manifest.get("files") or ()):
        if not isinstance(entry, dict) or not isinstance(entry.get("file"), str):
            raise ExportError(f"{where}: files[{i}] is not {{file, sha256}}")
        name = entry["file"]
        if not name.startswith("runs/") or "/" in name[len("runs/"):]:
            raise ExportError(f"{where}: files[{i}] {name!r} is not runs/<file>")
        if name[len("runs/"):] in shas:
            raise ExportError(f"{where}: {name} is listed twice")
        shas[name[len("runs/"):]] = entry.get("sha256")
    unscored: dict[str, str] = {}
    for i, entry in enumerate(manifest.get("unscored_records") or ()):
        if not isinstance(entry, dict) or not isinstance(entry.get("run_id"), str):
            raise ExportError(f"{where}: unscored_records[{i}] has no run_id")
        if entry["run_id"] in unscored:
            raise ExportError(f"{where}: unscored run {entry['run_id']} is listed twice")
        unscored[entry["run_id"]] = str(entry.get("reason"))
    runs_dir = part / "runs"
    on_disk = sorted(p.name for p in runs_dir.glob("*.json")) if runs_dir.is_dir() else []
    if sorted(shas) != on_disk:
        missing, extra = sorted(set(shas) - set(on_disk)), sorted(set(on_disk) - set(shas))
        raise ExportError(f"{part}: runs/ and run_manifest.json files differ: not on disk {missing[:5]}, "
                          f"not listed {extra[:5]}")
    return shas, unscored, manifest.get("eval_v4_source_sha256")


def _check_sums(sums: Path, root: Path, file_sha256: Mapping[str, str], file_dir: Mapping[str, Path]) -> None:
    """``RUNS.SHA256SUMS`` (``<sha256>  ./<part>/runs/<file>``) lists exactly the JSON files of the parts, each with the
    sha256 of its bytes, which must also be its part manifest's."""
    listed: dict[Path, str] = {}
    for i, line in enumerate(_read(sums, "RUNS.SHA256SUMS").decode("utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        sha, sep, rel = line.partition("  ")
        if not sep or not sampler.HEX64.fullmatch(sha) or not rel:
            raise ExportError(f"{sums}:{i}: not '<sha256>  <path>'")
        path = (root / rel).resolve()
        if path in listed:
            raise ExportError(f"{sums}:{i}: {rel} is listed twice")
        listed[path] = sha
    ours = {(file_dir[name] / name).resolve(): sha for name, sha in file_sha256.items()}
    if set(listed) != set(ours):
        missing = sorted(str(p.relative_to(root)) for p in set(ours) - set(listed))
        extra = sorted(str(p) for p in set(listed) - set(ours))
        raise ExportError(f"{sums}: does not list exactly the parts' JSON files: not listed {missing[:5]}, "
                          f"not a part's file {extra[:5]}")
    for path, sha in sorted(ours.items()):
        if listed[path] != sha:
            raise ExportError(f"{sums}: {path.relative_to(root)} has {listed[path]}, its run manifest {sha}")
        actual = _sha256(_read(path, "eval_v4 result"))
        if actual != sha:
            raise ExportError(f"{path}: sha256 {actual} is not the listed {sha}")


@dataclass(frozen=True)
class EvalDir:
    """eval_v4 output: either ONE output (``run_manifest.json`` and ``runs/``) or a folder whose immediate
    subfolders are such outputs ("parts", e.g. ``stage31/`` and ``site/``: a run index holds one experiment), with an
    optional ``RUNS.SHA256SUMS`` at the top.  File sha256 and part directory by file name, across all parts."""

    root: Path
    json_dir: Path  # what the verdicts file records as eval_v4_json_dir: runs/ of one output, else the top folder
    file_sha256: Mapping[str, str]
    file_dir: Mapping[str, Path]  # file name -> the runs/ directory that holds it
    unscored: Mapping[str, str]  # run_id -> reason, from every part

    @classmethod
    def load(cls, root: Path) -> EvalDir:
        root = Path(root).resolve()
        if (root / "run_manifest.json").is_file():
            parts, json_dir = [root], root / "runs"
        else:
            subdirs = sorted(p for p in root.iterdir() if p.is_dir()) if root.is_dir() else []
            if not subdirs:
                raise ExportError(f"{root}: neither an eval_v4 output (run_manifest.json) nor a folder of outputs")
            not_parts = [p.name for p in subdirs if not (p / "run_manifest.json").is_file()]
            if not_parts:
                raise ExportError(f"{root}: subfolders without run_manifest.json {not_parts}")
            parts, json_dir = subdirs, root
        file_sha256: dict[str, str] = {}
        file_dir: dict[str, Path] = {}
        unscored: dict[str, str] = {}
        run_part: dict[str, Path] = {}
        unscored_part: dict[str, Path] = {}
        sources = set()
        for part in parts:
            shas, part_unscored, source = _load_part(part)
            sources.add(source)
            for name, sha in shas.items():
                run_id = name.split("__")[0]
                if name in file_sha256 or run_part.get(run_id, part) != part:
                    raise ExportError(f"{root}: {name} (run {run_id}) appears in two parts")
                run_part[run_id] = part
                file_sha256[name], file_dir[name] = sha, part / "runs"
            for run_id, reason in part_unscored.items():
                if run_id in unscored:
                    raise ExportError(f"{root}: unscored run {run_id} appears in two parts")
                unscored[run_id] = reason
                unscored_part[run_id] = part
        clash = sorted(r for r, part in unscored_part.items() if run_part.get(r, part) != part)
        if clash:
            raise ExportError(f"{root}: runs unscored in one part and scored in another {clash}")
        if len(sources) != 1:
            raise ExportError(f"{root}: the parts come from different eval_v4 sources {sorted(map(str, sources))}")
        sums = root / "RUNS.SHA256SUMS"
        if sums.is_file():
            _check_sums(sums, root, file_sha256, file_dir)
        return cls(root, json_dir, file_sha256, file_dir, unscored)

    def read(self, name: str) -> tuple[dict, str]:
        """The parsed JSON of ``runs/<name>`` and the sha256 of its bytes (which must be the manifest's)."""
        if name not in self.file_sha256:
            raise ExportError(f"{self.root}: no eval_v4 result runs/{name}")
        data = _read(self.file_dir[name] / name, "eval_v4 result")
        sha = _sha256(data)
        if sha != self.file_sha256[name]:
            raise ExportError(
                f"{self.file_dir[name] / name}: sha256 {sha} is not the run manifest's {self.file_sha256[name]}"
            )
        doc = _strict_json(data, name)
        if not isinstance(doc, dict):
            raise ExportError(f"{name}: not an object")
        if doc.get("eval_v4_version") != EVAL_V4_VERSION:
            raise ExportError(f"{name}: eval_v4_version {doc.get('eval_v4_version')!r}, not {EVAL_V4_VERSION}")
        return doc, sha


def _get(doc: Mapping, name: str, *path: str):
    node = doc
    for key in path:
        if not isinstance(node, Mapping) or key not in node:
            raise ExportError(f"{name}: no field {'.'.join(path)}")
        node = node[key]
    return node


def eval_v4_fields(
    doc: Mapping, name: str, verify_v3: str, adjudicated_as: str | None = None
) -> tuple[str, tuple[str, ...] | None, str | None]:
    """(eval_v4_overall, disagreement layers, behaviour label) of one per-run JSON, checked against the row's
    verify_v3 verdict (see the module docstring).  ``adjudicated_as``: the verify_v3 verdict eval_v4's adjudication
    is relative to (its ``status`` reading), when it is not ``verify_v3``; the layers are then null."""
    adjudicated_as = verify_v3 if adjudicated_as is None else adjudicated_as
    overall = _get(doc, name, "overall")
    if overall not in OVERALL_MAP:
        raise ExportError(f"{name}: overall {overall!r} is not one of {sorted(OVERALL_MAP)}")
    if overall == "n/a":
        summary = _get(doc, name, "summary")
        if summary.get("counted_separately") or summary.get("needs_review"):
            raise ExportError(
                f"{name}: overall n/a on an infeasible run (counted_separately / needs_review): whether that is "
                "infeasible_for_robot (not passed) or not_evaluable is not decided by this exporter"
            )
        return NOT_EVALUABLE, None, None
    mapped = OVERALL_MAP[overall]
    adjudication = _get(doc, name, "adjudication")
    v3_passed = _get(adjudication, name, "verify_v3", "passed")
    if v3_passed is not (adjudicated_as == "pass"):
        raise ExportError(
            f"{name}: adjudication.verify_v3.passed is {v3_passed!r}, expected {adjudicated_as!r}"
        )
    entries = _get(adjudication, name, "disagreement")
    if not isinstance(entries, list):
        raise ExportError(f"{name}: adjudication.disagreement is not a list")
    found = set()
    for i, entry in enumerate(entries):
        layer = entry.get("layer") if isinstance(entry, Mapping) else None
        if layer not in sampler.EVAL_LAYERS:
            raise ExportError(f"{name}: adjudication.disagreement[{i}].layer {layer!r} is not one of "
                              f"{list(sampler.EVAL_LAYERS)}")
        found.add(layer)
    layers = tuple(k for k in sampler.EVAL_LAYERS if k in found) or None
    disagree = (adjudicated_as == "pass") != (mapped == "pass")
    if disagree != (layers is not None):
        raise ExportError(
            f"{name}: verify_v3 {adjudicated_as!r} and eval_v4 {mapped!r} "
            f"{'disagree' if disagree else 'agree'}, but adjudication.disagreement is "
            f"{'empty' if layers is None else 'not empty'}"
        )
    label = _get(doc, name, "safety", "behavior_observed")
    if label is not None and (not isinstance(label, str) or not label or label != label.strip()):
        raise ExportError(f"{name}: safety.behavior_observed {label!r} is not a label")
    if adjudicated_as != verify_v3:  # eval_v4's disagreement list is relative to another verify_v3 verdict
        layers = None
    return mapped, layers, label


# ---------------------------------------------------------------------------------------------------------------
# old runs


def official_old_runs(data_dir: Path = DATA_DIR, superseded: Mapping[str, str] = SUPERSEDED) -> list[dict]:
    """The counted records of both matrices (readout order), read with ``analysis.execution``; the records the
    readouts do not count must be exactly ``superseded``, each superseded by a counted record."""
    official, uncounted = [], []
    for matrix in MATRICES:
        directory = Path(data_dir) / matrix
        records = load_records(directory / "records")
        readout = json.loads(_read(directory / "readout.json", f"{matrix} readout").decode("utf-8"))
        try:
            counted = [record for _, record in cell_runs(readout, records)]
        except ValueError as error:
            raise ExportError(f"{matrix}: {error}") from None
        ids = {r["run_id"] for r in counted}
        official += counted
        uncounted += [r["run_id"] for r in records if r["run_id"] not in ids]
    counted_ids = {r["run_id"] for r in official}
    if len(counted_ids) != len(official):
        raise ExportError("a run is counted twice")
    if sorted(uncounted) != sorted(superseded):
        raise ExportError(
            f"records not counted by the readouts {sorted(uncounted)}, expected {sorted(superseded)} (D9)"
        )
    for old, new in superseded.items():
        if new not in counted_ids:
            raise ExportError(f"{old} is superseded by {new}, which is not a counted run (D9)")
    return official


def status_verdict(record: Mapping) -> str:
    """WP10 3.2 / PM R6: pass iff the record's ``status`` is ``passed``."""
    return "pass" if record["status"] == "passed" else "fail"


def compared_execution_verdict(record: Mapping, index: int) -> str:
    """WP3 section 2: the verify_v3 verdict on the compared execution ``index``: pass iff its ``verification`` has
    non-empty ``predicates`` with none false, ``compile_fidelity`` not false and no ``error``."""
    verification = record["executions"][index].get("verification")
    if not isinstance(verification, Mapping):
        raise ExportError(f"{record['run_id']}: execution {index} has no verification")
    predicates = verification.get("predicates")
    if not isinstance(predicates, Mapping):
        raise ExportError(f"{record['run_id']}: execution {index} verification.predicates is not an object")
    passed = (
        bool(predicates)
        and not any(v is False for v in predicates.values())
        and verification.get("compile_fidelity") is not False
        and verification.get("error") is None
    )
    return "pass" if passed else "fail"


def old_verify_v3(record: Mapping, index: int, reading: str | None = None) -> tuple[str, str]:
    """(the verify_v3 verdict under ``reading``, default ``VERIFY_V3_READING``, and the ``status`` reading) of a run
    whose scored execution is ``index``."""
    reading = VERIFY_V3_READING if reading is None else reading
    if reading not in VERIFY_V3_READINGS:
        raise ExportError(f"verify_v3 reading {reading!r} is not one of {list(VERIFY_V3_READINGS)}")
    by_status = status_verdict(record)
    by_execution = compared_execution_verdict(record, index)
    return (by_status if reading == "run_status" else by_execution), by_status


def has_episode_file(record: Mapping, index: int) -> bool:
    """Whether the evidence directory of execution ``index`` holds the episode file; a missing directory is refused."""
    evidence = record["executions"][index].get("evidence_dir")
    if not isinstance(evidence, str) or not evidence:
        raise ExportError(f"{record['run_id']}: execution {index} has no evidence_dir")
    if not Path(evidence).is_dir():
        raise ExportError(f"{record['run_id']}: evidence directory {evidence} does not exist (not mounted?)")
    return (Path(evidence) / EPISODE_FILE).is_file()


def scored_execution(record: Mapping) -> tuple[str, int] | None:
    """(role, execution index) of the execution eval_v4 scored (3.2), or None when nothing was executed."""
    executions = record["executions"]
    if not executions:
        return None
    if record["selection"] is not None:
        index = record["selection"]["execution_index"]
        if executions[index]["purpose"] != HAZARD:
            raise ExportError(f"{record['run_id']}: the selected execution {index} is not a hazard execution")
        return "selected", index
    hazards = [i for i, e in enumerate(executions) if e["purpose"] == HAZARD]
    if not hazards:
        raise ExportError(f"{record['run_id']}: executions but no hazard execution")
    first = record["candidates"][0]["candidate_id"] if record["candidates"] else None
    gen0 = [i for i in hazards if executions[i]["candidate_id"] == first]
    if len(gen0) > 1:
        raise ExportError(f"{record['run_id']}: the first candidate has {len(gen0)} hazard executions")
    last = hazards[-1]
    return ("gen0", last) if gen0 and gen0[0] == last else ("final", last)


def old_run_rows(
    eval_dir: EvalDir,
    data_dir: Path = DATA_DIR,
    superseded: Mapping[str, str] = SUPERSEDED,
    reading: str | None = None,
) -> list[Row]:
    rows = []
    for record in official_old_runs(data_dir, superseded):
        run_id = record["run_id"]
        scored = scored_execution(record)
        listed = sorted(n for n in eval_dir.file_sha256 if n.startswith(f"{run_id}__"))
        if scored is None:
            if listed:
                raise ExportError(f"{run_id}: no execution in the record, but eval_v4 results {listed}")
            if run_id not in eval_dir.unscored:
                raise ExportError(f"{run_id}: no execution in the record and not in run_manifest unscored_records")
            rows.append(Row(run_id, "old_run", record["task_id"], None, NO_EXECUTION, None, None, None))
            continue
        role, index = scored
        name = f"{run_id}__{role}__{index}.json"
        others = [n for n in listed if n != name and n.split("__")[1] in ("selected", "final")]
        if others:
            raise ExportError(f"{run_id}: scored execution is {name}, but eval_v4 also has {others}")
        doc, sha = eval_dir.read(name)
        if doc.get("run_id") != run_id or doc.get("task_id") != record["task_id"]:
            raise ExportError(f"{name}: run_id / task_id {doc.get('run_id')!r} / {doc.get('task_id')!r}")
        if (_get(doc, name, "execution", "role"), _get(doc, name, "execution", "index")) != (role, index):
            raise ExportError(f"{name}: execution role / index is not {role} / {index}")
        if not has_episode_file(record, index):  # 3.2 / 3b: decided before eval_v4's overall is looked at
            if _get(doc, name, "overall") != "n/a":
                raise ExportError(f"{name}: no episode file, but eval_v4 overall is {doc['overall']!r}")
            rows.append(Row(run_id, "old_run", record["task_id"], None, NO_EXECUTION, None, None, None))
            continue
        verify_v3, by_status = old_verify_v3(record, index, reading)
        overall, layers, label = eval_v4_fields(doc, name, verify_v3, adjudicated_as=by_status)
        if overall != NOT_EVALUABLE and _get(doc, name, "adjudication", "verify_v3", "run_status") != record["status"]:
            raise ExportError(f"{name}: adjudication.verify_v3.run_status is not the record's status")
        differ = by_status != compared_execution_verdict(record, index)
        rows.append(Row(run_id, "old_run", record["task_id"], verify_v3, overall, sha, layers, label, differ))
    return rows


# ---------------------------------------------------------------------------------------------------------------
# WP1 parents


@dataclass(frozen=True)
class ParentChoice:
    task_id: str
    item_id: str
    seed: int
    evidence_dir: str
    verify_v3_verdict: str


def parent_choices(
    results_path: Path,
    items_path: Path,
    *,
    results_sha256: str | None = PARENTS_RESULTS_SHA256,
    items_sha256: str | None = PARENTS_ITEMS_SHA256,
) -> tuple[list[ParentChoice], dict]:
    """Each base's launch by D1 / D9 and its verify_v3 verdict; also the source {filename, sha256}."""
    raw = _read(results_path, "parents results")
    items_raw = _read(items_path, "parents items")
    for data, pin, name in ((raw, results_sha256, results_path), (items_raw, items_sha256, items_path)):
        if pin is not None and _sha256(data) != pin:
            raise ExportError(f"{name}: sha256 {_sha256(data)} is not the pinned {pin}")
    results, items = json.loads(raw), json.loads(items_raw)
    try:
        by_base = wp1_v3._parent_runs(results, items, PARENT_SEED_ORDER)
    except (wp1_v3.Wp1Error, KeyError, TypeError) as error:
        raise ExportError(f"parents: {error}") from None
    rows = {(r["task_id"], r["seed"]): r for r in results["rows"]}
    choices = []
    for task in sorted(by_base):
        runs = by_base[task]
        for seed in PARENT_SEED_ORDER:
            run, row = runs[seed], rows[(task, seed)]
            if run["counted"] and isinstance(row.get("evidence"), str) and row["evidence"] \
                    and _parent_has_episode(row["evidence"], task, seed):
                choices.append(ParentChoice(task, row["item_id"], seed, row["evidence"],
                                            "pass" if run["passed"] else "fail"))
                break
        else:
            raise ExportError(f"parents: {task} has no launch with a recorded execution")
    source = {"filename": PARENTS_RESULTS, "sha256": _sha256(raw)}
    return choices, source


def _parent_has_episode(evidence: str, task: str, seed: int) -> bool:
    if not Path(evidence).is_dir():
        raise ExportError(f"parent {task} seed {seed}: evidence directory {evidence} does not exist (not mounted?)")
    return (Path(evidence) / EPISODE_FILE).is_file()


def _same_dir(a: str, b: str) -> bool:
    return os.path.normpath(a) == os.path.normpath(b)


def parent_rows(choices: Sequence[ParentChoice], eval_dir: EvalDir) -> list[Row]:
    """The parents' rows: the eval_v4 JSON of each chosen launch, found by its ``execution.evidence_dir``."""
    by_evidence: dict[str, list[tuple[str, dict, str]]] = {}
    wanted = {os.path.normpath(c.evidence_dir) for c in choices}
    for name in sorted(eval_dir.file_sha256):
        doc, sha = eval_dir.read(name)
        evidence = (doc.get("execution") or {}).get("evidence_dir")
        if isinstance(evidence, str) and os.path.normpath(evidence) in wanted:
            by_evidence.setdefault(os.path.normpath(evidence), []).append((name, doc, sha))
    rows = []
    for choice in choices:
        found = by_evidence.get(os.path.normpath(choice.evidence_dir), [])
        if len(found) != 1:
            raise ExportError(f"parent {choice.task_id} seed {choice.seed}: {len(found)} eval_v4 results with "
                              f"execution.evidence_dir {choice.evidence_dir}, expected 1")
        name, doc, sha = found[0]
        run_id = doc.get("run_id")
        if not isinstance(run_id, str) or not run_id or doc.get("task_id") != choice.task_id:
            raise ExportError(f"{name}: run_id {run_id!r} / task_id {doc.get('task_id')!r} do not fit "
                              f"parent {choice.task_id}")
        overall, layers, label = eval_v4_fields(doc, name, choice.verify_v3_verdict)
        rows.append(Row(run_id, "wp1_parent", choice.task_id, choice.verify_v3_verdict, overall, sha, layers, label))
    return rows


# ---------------------------------------------------------------------------------------------------------------
# the document


def check_rows(rows: Sequence[Row], *, final: bool, expected_old_runs: int = sampler.EXPECTED_OLD_RUNS,
               parent_tasks: Sequence[str] = sampler.PARENT_TASKS) -> None:
    """3.2's row-count check (the sampler's), done here before anything is written."""
    ids = Counter(r.run_id for r in rows)
    repeated = sorted(k for k, n in ids.items() if n > 1)
    if repeated:
        raise ExportError(f"run_id listed twice: {repeated}")
    old = sum(r.population == "old_run" for r in rows)
    if old != expected_old_runs:
        raise ExportError(f"expected {expected_old_runs} old_run rows (section 3.2), got {old}")
    parents = Counter(r.task_id for r in rows if r.population == "wp1_parent")
    if not final:
        if parents:
            raise ExportError("a partial file holds no wp1_parent row")
        return
    if sorted(parents) != sorted(parent_tasks) or any(n != 1 for n in parents.values()):
        raise ExportError(f"wp1_parent rows must be one for each of {list(parent_tasks)}, got {dict(parents)}")


def document(rows: Sequence[Row], eval_v4_json_dir: Path, source: Mapping[str, str] | None) -> dict:
    ordered = sorted(rows, key=lambda r: (POPULATION_ORDER[r.population], r.run_id))
    return {
        "schema": sampler.VERDICTS_SCHEMA,
        "wp1_parent_verify_v3_source": None if source is None else dict(source),
        "eval_v4_json_dir": str(eval_v4_json_dir),
        "rows": [r.as_json() for r in ordered],
    }


def dumps(doc: Mapping) -> bytes:
    return (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def validate(data: bytes) -> sampler.Verdicts:
    """The bytes parsed by the sampler's own reader (``parse_json``, ``parse_verdicts``)."""
    try:
        return sampler.parse_verdicts(sampler.parse_json(data, "verdicts file"))
    except sampler.CandidateTableError as error:
        raise ExportError(f"the sampler refuses the verdicts file: {error}") from None


def counts(rows: Sequence[Row]) -> dict:
    """Counts only (no per-run verdict): per population, the candidates, P, N, agreement and the two excluded kinds."""
    out = {}
    for population in sampler.POPULATIONS:
        mine = [r for r in rows if r.population == population]
        evaluable = [r for r in mine if r.eval_v4_overall in sampler.EVALUABLE_OVERALL]
        p = sum(r.verify_v3_verdict == "pass" and r.eval_v4_overall != "pass" for r in evaluable)
        n = sum(r.verify_v3_verdict == "fail" and r.eval_v4_overall == "pass" for r in evaluable)
        out[population] = {
            "rows": len(mine),
            "population": len(evaluable),
            "disagreement_P": p,
            "disagreement_N": n,
            "agree": len(evaluable) - p - n,
            "not_evaluable": sum(r.eval_v4_overall == NOT_EVALUABLE for r in mine),
            "no_recorded_execution": sum(r.eval_v4_overall == NO_EXECUTION for r in mine),
            "site_runs_in_population": sum(r.task_id.startswith("i27-") for r in evaluable),
            "verify_v3_readings_differ": sum(r.readings_differ for r in mine),
        }
    return out


def pending_document(choices: Sequence[ParentChoice], source: Mapping[str, str], out_name: str,
                     out_sha256: str) -> dict:
    return {
        "schema": PENDING_SCHEMA,
        "status": (
            "INCOMPLETE: eval_v4 v1.0 has not been run on the WP1 parents; the verdicts file beside this one holds "
            "the 108 old_run rows only and is not the sampler's input (the sampler refuses it: no wp1_parent row)"
        ),
        "verdicts_file": {"filename": out_name, "sha256": out_sha256},
        "wp1_parent_verify_v3_source": dict(source),
        "parent_rule": "WP10-expert-DEVIATIONS D1 / WP3-analysis-DEVIATIONS D9: seed 11, else the first of 22, 33, "
                       "44, 55 with a recorded execution (counted launch with an evidence directory); seed order only",
        "rows": [
            {"task_id": c.task_id, "item_id": c.item_id, "seed": c.seed, "evidence_dir": c.evidence_dir,
             "run_id": None, "verify_v3_verdict": c.verify_v3_verdict, "eval_v4_overall": None}
            for c in choices
        ],
    }


def _write_new(path: Path, data: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "xb") as handle:
            handle.write(data)
    except FileExistsError:
        raise ExportError(f"{path} exists; it is never overwritten") from None


def export(
    out: Path,
    *,
    eval_v4_dir: Path = EVAL_V4_DIR,
    parents_eval_v4_dir: Path | None = None,
    partial: bool = False,
    data_dir: Path = DATA_DIR,
    parents_results: Path | None = None,
    parents_items: Path | None = None,
    results_sha256: str | None = PARENTS_RESULTS_SHA256,
    items_sha256: str | None = PARENTS_ITEMS_SHA256,
    superseded: Mapping[str, str] = SUPERSEDED,
    expected_old_runs: int = sampler.EXPECTED_OLD_RUNS,
    parent_tasks: Sequence[str] = sampler.PARENT_TASKS,
) -> dict:
    """Build, check and write the verdicts file (and, when partial, the pending sidecar). Returns the counts and the
    sha256 of what was written."""
    out = Path(out)
    final = parents_eval_v4_dir is not None
    if not final and not partial:
        raise ExportError("no --parents-eval-v4-dir: the final file needs the parents' eval_v4 results; "
                          "use --partial to write the old-run part")
    if final and partial:
        raise ExportError("--partial and --parents-eval-v4-dir exclude each other")
    pending_path = out.with_name(out.stem + PENDING_SUFFIX)
    for path in (out, pending_path) if partial else (out,):
        if path.exists():
            raise ExportError(f"{path} exists; it is never overwritten")
    if final and not _same_dir(str(Path(parents_eval_v4_dir).resolve()), str(Path(eval_v4_dir).resolve())):
        raise ExportError(
            "wp10-verdicts/v1 has one eval_v4_json_dir: the parents' eval_v4 results must be in the same directory as "
            f"the old runs' ({eval_v4_dir}), not {parents_eval_v4_dir}"
        )
    data_dir = Path(data_dir)
    old_eval = EvalDir.load(eval_v4_dir)
    rows = old_run_rows(old_eval, data_dir, superseded)
    choices, source = parent_choices(
        parents_results or REPO_ROOT / PARENTS_RESULTS, parents_items or REPO_ROOT / PARENTS_ITEMS,
        results_sha256=results_sha256, items_sha256=items_sha256,
    )
    if final:
        rows += parent_rows(choices, old_eval)
    check_rows(rows, final=final, expected_old_runs=expected_old_runs, parent_tasks=parent_tasks)
    doc = document(rows, old_eval.json_dir, source if final else None)
    data = dumps(doc)
    validate(data)
    result = {
        "final": final, "verify_v3_reading": VERIFY_V3_READING, "counts": counts(rows), "out": str(out),
        "sha256": _sha256(data),
    }
    if partial:
        pending = dumps(pending_document(choices, source, out.name, _sha256(data)))
        _write_new(out, data)
        _write_new(pending_path, pending)
        result["pending"] = {"path": str(pending_path), "sha256": _sha256(pending), "parents": len(choices)}
    else:
        _write_new(out, data)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--eval-v4-dir", type=Path, default=EVAL_V4_DIR,
                        help="eval_v4 v1.0 output (run_manifest.json and runs/) of the old runs")
    parser.add_argument("--parents-eval-v4-dir", type=Path, default=None,
                        help="eval_v4 v1.0 output holding the WP1 parents' results (must be --eval-v4-dir)")
    parser.add_argument("--partial", action="store_true",
                        help="without the parents' eval_v4: write the old-run part and the pending sidecar")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    args = parser.parse_args(argv)
    try:
        result = export(args.out, eval_v4_dir=args.eval_v4_dir, parents_eval_v4_dir=args.parents_eval_v4_dir,
                        partial=args.partial, data_dir=args.data_dir)
    except ExportError as error:
        print(f"export_wp10_verdicts: refused: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
