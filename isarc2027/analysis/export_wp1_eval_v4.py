"""One-off exporter (A23; not registered): Lane D's eval_v4 v1.2 scoring of WP1 mutation batch 1 into
``data/v4/wp1_eval_v4/``, the input of the eval_v4 and augmented columns of table K (``analysis/wp1_eval_v4.py``).

Read only, under ``<scored>`` (``/mnt/cold/scenelab-isarc27/eval_v4/new/v1.2``), for each batch ``wp1-batch1-parents`` and
``wp1-batch1-mutants`` and each experiment ``stage31`` and ``site``:

* ``<batch>/RUNS.SHA256SUMS`` (sha256 pinned): one line ``<sha256>  <experiment>/runs/<run_id>__gen0__0.json`` per
  result; the files on disk under each ``<experiment>/runs/`` must be exactly the listed ones, each with its sha256;
* ``<batch>/rc.log`` (sha256 pinned: ``stage31 rc=0``, ``site rc=0`` and the eval_v4 version line), ``<experiment>
  .stdout.log`` (the run summary, one JSON line; sha256 pinned) and ``<experiment>.stderr.log`` (empty);
* ``<experiment>/run_manifest.json`` (sha256 pinned, the 8-hex prefixes of the brief checked): schema, eval_v4 1.2.0
  with the pinned source sha256, run set ``<batch>-<experiment>``, not a dev set, no sensitivity input, no unregistered
  check id, no unscored record, its ``files`` = the sums' entries for that experiment, its ``csv`` = the two CSVs'
  sha256 (pinned too), its ``counts`` recomputed from the results;
* ``eval_v4_runs.csv`` and ``eval_v4_failed_checks.csv``: the row of each run must agree with its JSON on every
  whitelisted field it carries; the failed-check rows' ids must be the JSON's ``failed_checks`` ids.

Read only, besides: the adapted batches ``<adapted>/wp1-batch1-{mutants,parents}/MANIFEST.json`` (sha256 pinned;
records 299 / 40, ``excluded`` 1 / 0, converter 3be2f88 = 175f911, ``PROVENANCE.md`` pinned; no ``SCORING-CONTRACT``
may exist in either directory, and none is read); the comparison ``<compare>`` of Lane D (R247: the registered
eval_v4 v1.0 and v1.2 agree file by file; ``SHA256SUMS`` checked line by line, ``compare-parents.json`` and
``compare-mutants.json`` copied); the registration files ``wp1_operator_checks_v2.json`` and
``eval_v4_check_ids_v2.json`` (sha256 pinned, copied); ``WP3-analysis-DEVIATIONS.md`` (append-only: the pinned prefix
through D10, 22074 bytes, sha256 26ef3549...; a later append does not fail the pin; the whole file's sha256 at export
time is stored) and ``WP3-analysis-v1.md`` (sha256 pinned).
Never opened: any ``record.json``, any ``pm-sealed`` path, any key file; nothing is written under ``/mnt/cold``.

The join (every check is an ``ExportError``, never a guess): each eval_v4 result is joined to ``data/v4/wp1_batch1``
through its adapted record's ``source`` (``results`` file, ``row`` index, ``item_id``, ``seed``): the row must be that
launch row (item, seed, ``launch`` 1), counted (not errored, with a boolean verdict) and agree with the result's
``adjudication.verify_v3.passed``; the task is the item's base (mutants) or the parent's task. Every counted
verify_v3 launch has exactly one result (one row, role ``gen0``, index 0), except the launches of the mutants blocked
at the contract layer (no launch at all) and the adapted ``excluded`` entry (the one errored launch); no result
belongs to a blocked mutant; the differences are listed in ``provenance.json``.

The whitelist (decided after looking at the key names of the run JSONs and the CSV header only). Taken from each run
JSON, with type and vocabulary checked: ``run_id``, ``task_id``, ``experiment``, ``execution.{role, index}``,
``overall``, ``layers.{scene, execution, safety}``, ``scene.status``, ``execution_layer.status``,
``scene.infeasible.{status, pipeline_declared}``, ``summary.{infeasible_run_level, counted_separately}``,
``adjudication.verify_v3.{passed, run_status}``, ``failed_checks[*].check_id`` (ids only; ``layer`` is read to check
the id against the registration, not written), ``schema``, ``eval_v4_version``, ``eval_v4_source_sha256``,
``inputs_sha256.*`` (checked, written once; the constraint sheet per task) and the file's own sha256. Never taken: any
``reason``, ``detail``, ``message``, ``span``, ``text``, evidence path or sha256, ``disagreement`` entry,
``fields_read``, ``source``, check values and thresholds, metrics, events, scene content or other free text.

Writes ``results.json`` (one row per run, sorted), ``provenance.json`` and byte copies of the four registration and
comparison files, all registered in ``data/MANIFEST.json`` with the original paths. Every committed string passes
``check_shape``. Deterministic; nothing is written if a check fails. Not part of ``make_all``
(``analysis/wp1_eval_v4.py`` reads the import). Prints counts only.

    uv run python -m analysis.export_wp1_eval_v4 [--scored DIR] [--adapted DIR] [--compare DIR] [--registration DIR]
        [--root DIR]
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from analysis.export_pilot_design import REPO_SLUG
from analysis.export_wp17 import _META, _SHA, check_shape
from analysis.export_wp17_eval_v4 import (
    EXECUTION_STATUS,
    LAYER_NAMES,
    LAYER_VALUES,
    OVERALL,
    SCENE_STATUS,
    ExportError,
    _bool,
    _enum,
    _expect,
    _get,
    _json,
    _pattern,
    _registered,
    _sha256,
    cell,
    prefix_checked,
)
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
SCORED_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/new/v1.2")
ADAPTED_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/adapted")
COMPARE_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/new/wp1-batch1-v1.0-vs-v1.2")
REGISTRATION_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4/registration")
WP3_ANALYSIS_NAME: Final = "WP3-analysis-v1.md"
WP3_ANALYSIS_SHA256: Final = "3c5a17cf99c32507bd11ec967daaf5c285c4c8cbbc4ea3e8f5ba8a9aeec2ab86"  # as the verify_v3 import
DEVIATIONS_NAME: Final = "WP3-analysis-DEVIATIONS.md"
# the prefix through D10 (appended 2026-11-15T12:39:22+11:00, PM R259 and R260; the whole file at the time of this pin)
DEVIATIONS_SHA256: Final = "26ef35491ca7c8ddc3674ae19b25cd04b1ede69ab785bb086cdfc5e588d629b7"
DEVIATIONS_BYTES: Final = 22074
DEVIATIONS_THROUGH: Final = "D10"
OUTPUT_DIR: Final = "data/v4/wp1_eval_v4"
RESULTS_NAME: Final = "results.json"
PROVENANCE_NAME: Final = "provenance.json"
RESULTS_SCHEMA: Final = "isarc27-wp1-eval-v4-results/v1"
PROVENANCE_SCHEMA: Final = "isarc27-wp1-eval-v4-provenance/v1"
RUN_SCHEMA: Final = "eval_v4/run/v1"
RUN_MANIFEST_SCHEMA: Final = "eval_v4/run_manifest/v1"
ADAPTED_SCHEMA: Final = "eval_v4_adapters/manifest/v1"
ROLE: Final = "gen0"
EXEC_INDEX: Final = 0
SEEDS: Final = (11, 22, 33, 44, 55)
BATCHES: Final = ("parents", "mutants")
EXPERIMENTS: Final = ("stage31", "site")
SUMS_NAME: Final = "RUNS.SHA256SUMS"
RC_NAME: Final = "rc.log"
MANIFEST_NAME: Final = "run_manifest.json"
RUNS_CSV: Final = "eval_v4_runs.csv"
FAILED_CSV: Final = "eval_v4_failed_checks.csv"
CHECK_IDS_FILE: Final = "eval_v4_check_ids_v2.json"
MAPPING_FILE: Final = "wp1_operator_checks_v2.json"
COMPARE_FILES: Final = ("compare-parents.json", "compare-mutants.json")
COMPARE_SUMS: Final = "SHA256SUMS"
V3_DIR: Final = "data/v4/wp1_batch1"
V3_RESULTS: Final = {"mutants": "mutants_results.json", "parents": "parents_results.json"}
V3_MANIFEST: Final = "mutants_manifest.json"
REF: Final = ("Lane D eval_v4 v1.2 scoring of WP1 mutation batch 1 (wp1-batch1-parents, wp1-batch1-mutants; adapted "
              "records, no SCORING-CONTRACT)")
FILTER: Final = "analysis/export_wp1_eval_v4.py field whitelist"
INFEASIBLE_STATUS: Final = ("feasible", "infeasible", "unknown", "not_applicable")
V3_STATUS: Final = ("passed", "failed")
_RUN_LEVEL: Final = r"[a-z_]{1,60}"
TASK: Final = r"(i27-s\d{1,2}-w\d{1,2}|s31-c\d{1,2})"
ITEM: Final = rf"([a-z0-9_]+__{TASK}__(scene_only|goal_and_scene)|parent__{TASK})"
RUN_ID: Final = rf"wp1-(parent-{TASK}|[a-z0-9_]+__{TASK}__(scene_only|goal_and_scene))-s\d{{2}}"
SUMS_LINE: Final = re.compile(rf"([0-9a-f]{{64}})  ((stage31|site)/runs/({RUN_ID})__gen0__0\.json)")
_REFUSED_PARTS: Final = ("pm-sealed", "sealed", "key_sealed", "key_pages")
COMPARE_KEYS: Final = ("files", "identical_except_version", "differ", "only_in")


@dataclass(frozen=True)
class SubPins:
    """The pinned identity of one (batch, experiment): its run manifest, CSVs, stdout log and size."""

    run_manifest: str
    runs_csv: str
    failed_csv: str
    stdout: str
    runs: int


@dataclass(frozen=True)
class Pins:
    """What the brief and the first read of the files fix in advance (overridable by the tests, which build a
    synthetic store). The batch sums and the first 8 hex digits of each run manifest are the brief's."""

    batch_sums: Mapping[str, str] = field(default_factory=lambda: {
        "parents": "4c8585a7d55c18a0b5a4ff27de9a81c5e19d32b3c85a92bb2b958d62639fee34",
        "mutants": "1670df4ec19e2828d7abb78f6de1a9bc282ac3067a6116f2e5c9b5c954c296cd",
    })
    rc: Mapping[str, str] = field(default_factory=lambda: {
        "parents": "5acb5230f8e3c07fc37b0441252051c0ccc4b33465d7223bb5409aa3678fbfa7",
        "mutants": "3c8e98008b3cad687540137e527de81896c75da394b4c5c7fb1110aaa6b6c136",
    })
    stderr: str = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"  # empty
    sub: Mapping[tuple[str, str], SubPins] = field(default_factory=lambda: {
        ("parents", "stage31"): SubPins(
            "0449f726699ac721399ad7fc3191f40f6b01379c98d01fc2cb2a9306758d8304",
            "97ef683c118e7b4ece748984e258051355fe48668ba855538c2321d330c6f838",
            "c972adeedce7616658a30e55e49c8a56987fe830369c14fdb21dbeda89f61c49",
            "a7670656c395ac8a0fbcb71aa1ca2ebd1b517cd4ab1732d54b4470a9680c04c1", 25),
        ("parents", "site"): SubPins(
            "f783e71bd5e36ecf4a8acd077fdad4d28c6de29e925ff8b55736596b580db3a5",
            "2303ab4c6f079fd96f2c0eb3975a1524fb4f349353609232cba0dacd67706114",
            "a7bc5399064ef4fd43ba41e81051a96d2eeef002e1b074d240776d4b37a9be20",
            "bd1fc16d090b6303e8f6c1ccddb0625d7afc18173687cc751f8de76283280190", 15),
        ("mutants", "stage31"): SubPins(
            "ae193b4dae6ac7fdbc21390c7d966e3233e2dfa54fad079008e353617d7c75ac",
            "bee934c545b899d2c8f4728a487bf3bebf816c64d74b0932bbc2e594434209d4",
            "1c70763761f2f617bcebcfc2c36b98d7607063c4d6383e50cc3c91ed89712b9a",
            "7556d93d30dd61f4e7a64a27503afce70669677c78154bfffc37b1aa666c7d0d", 159),
        ("mutants", "site"): SubPins(
            "5e11b03702f19a3e59c8b035fc30e7c34f62ad71cbbfde81b80ebac7fae6c01a",
            "192c6017747995294b9b350b56d0021f3b95b64831c18becc821e94ed9f9b5e7",
            "ca3430182b04b3ad2daa4afe4bb6ccfbb280356ec819ec75246c8dbe148c8b76",
            "d2c8bd9001b67a249c120905680ce8096c194f4bcafb2aff59c549c784ce342b", 140),
    })
    eval_v4_version: str = "1.2.0"
    eval_v4_source_sha256: str = "8a60d79aae766f42b185e4b7aa2c96bce2b5d295cfc1ca071d5da1d66ac2daba"
    check_ids_sha256: str = "fbe02961ba375088fb7251b735167ec8df3d11b0cf68635e7729570a49c10c03"
    mapping_sha256: str = "943208de884e7fac854400395991150405adf23a4217f54fdae11d6db843a11a"
    # the adapted batches (Lane D, converter 3be2f88 = 175f911 + 5d6f319; scored with eval_v4 v1.0 and v1.2 alike)
    adapted_manifest: Mapping[str, str] = field(default_factory=lambda: {
        "parents": "4f58e92716c700d2f54b0942164544a4259a1a3b40fbb6b7167920170106665b",
        "mutants": "86705f6a3a6423dc789dd89ba1a3024742b20bea7473d4388e2d4e53561f7a30",
    })
    adapted_provenance: str = "5694ab2330084a50055a0049089b9c4ad7c84f064477a1b51179191f644f5468"  # both batches
    adapted_records: Mapping[str, int] = field(default_factory=lambda: {"parents": 40, "mutants": 299})
    adapted_excluded: Mapping[str, int] = field(default_factory=lambda: {"parents": 0, "mutants": 1})
    converter_commit: str = "3be2f884b4cb00482ebe42e9aa43639262c3dd95"
    converter_source_sha256: str = "60557fb8a09331a927fc9f27df4f2be0733f62711d42abae21d24686d944e595"
    # R247: Lane D's comparison of the registered v1.0 with v1.2
    compare_sums: str = "185a3c5b7985cd37e96a97923f2e4712c5616229f90a61394985804fac5c3fe4"
    compare: Mapping[str, str] = field(default_factory=lambda: {
        "compare-parents.json": "3163dd64fb1779412fabc7f4d5e037cfda3f7506a840570b069863cc8009dd05",
        "compare-mutants.json": "d97d13d0bef47c889b12cb390c69b56abddfab93d481e612e1f3b9ba46f7e891",
    })
    compare_files: Mapping[str, int] = field(default_factory=lambda: {"compare-parents.json": 40,
                                                                      "compare-mutants.json": 299})
    deviations: tuple[str, int] = (DEVIATIONS_SHA256, DEVIATIONS_BYTES)
    wp3_analysis_sha256: str = WP3_ANALYSIS_SHA256
    excluded_item: str = "eq_sun_elevation__s31-c8__scene_only"
    excluded_seed: int = 44


PINS: Final = Pins()


# ---------- reading ----------


def _read(path: Path) -> bytes:
    """The bytes of an input file; never a sealed path or a raw record."""
    if any(p in _REFUSED_PARTS for p in path.parts) or path.name == "record.json":
        raise ExportError(f"refusing to read {path.name}: a sealed path or a raw record")
    try:
        return path.read_bytes()
    except OSError:
        raise ExportError(f"cannot read {path}") from None


def _checked(path: Path, sha256: str) -> bytes:
    data = _read(path)
    if _sha256(data) != sha256:
        raise ExportError(f"{path.name}: sha256 is not the pinned / listed one")
    return data


def _list_dir(path: Path) -> list[str]:
    """The names directly in one named directory (never recursive)."""
    try:
        return sorted(e.name for e in os.scandir(path))
    except OSError:
        raise ExportError(f"cannot list {path.name}") from None


def parse_sums(raw: bytes) -> dict[str, tuple[str, str, str]]:
    """A batch's ``RUNS.SHA256SUMS``: ``<experiment>/runs/<file>`` -> (sha256, experiment, run_id)."""
    out: dict[str, tuple[str, str, str]] = {}
    for number, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        m = SUMS_LINE.fullmatch(line)
        if not m:
            raise ExportError(f"{SUMS_NAME} line {number}: not '<sha256>  <experiment>/runs/<run_id>__gen0__0.json'")
        sha, name, experiment, run_id = m.group(1), m.group(2), m.group(3), m.group(4)
        if name in out:
            raise ExportError(f"{SUMS_NAME}: {name} listed twice")
        out[name] = (sha, experiment, run_id)
    return out


def check_logs(batch_dir: Path, batch: str, pins: Pins) -> None:
    """``rc.log`` (pinned) says ``<experiment> rc=0`` for both experiments and the eval_v4 version line; stderr is empty;
    stdout's summary names the run set (all pinned)."""
    raw = _checked(batch_dir / RC_NAME, pins.rc[batch]).decode("utf-8").splitlines()
    want = [re.compile(rf"{e} rc=0 \d\d:\d\d:\d\d") for e in EXPERIMENTS]
    version = f"eval_v4 {pins.eval_v4_version} source_sha256={pins.eval_v4_source_sha256}"
    if len(raw) != len(EXPERIMENTS) + 1 or raw[-1] != version or not all(
        rx.fullmatch(line) for rx, line in zip(want, raw, strict=False)
    ):
        raise ExportError(f"{batch}/{RC_NAME}: not 'stage31 rc=0', 'site rc=0' and the pinned eval_v4 version line")
    for experiment in EXPERIMENTS:
        sub = pins.sub[(batch, experiment)]
        if _checked(batch_dir / f"{experiment}.stderr.log", pins.stderr):
            raise ExportError(f"{batch}/{experiment}.stderr.log: not empty")
        lines = _checked(batch_dir / f"{experiment}.stdout.log", sub.stdout).decode("utf-8").splitlines()
        if len(lines) != 1:
            raise ExportError(f"{batch}/{experiment}.stdout.log: not one summary line")
        summary = _json(lines[0].encode("utf-8"), f"{batch}/{experiment}.stdout.log summary")
        if summary.get("run_set") != f"wp1-batch1-{batch}-{experiment}" or summary.get("unregistered_check_ids") != [] \
                or summary.get("unscored_records") != 0 or summary.get("results") != sub.runs:
            raise ExportError(f"{batch}/{experiment}.stdout.log: the summary is not the pinned run set's")


def check_run_manifest(doc: dict, sums: Mapping[str, tuple], batch: str, experiment: str, pins: Pins) -> None:
    """One run manifest's identity and files."""
    name = f"{batch}/{experiment}/{MANIFEST_NAME}"
    sub = pins.sub[(batch, experiment)]
    for path, want in (
        (("schema",), RUN_MANIFEST_SCHEMA), (("eval_v4_version",), pins.eval_v4_version),
        (("eval_v4_source_sha256",), pins.eval_v4_source_sha256), (("devset",), False),
        (("run_set",), f"wp1-batch1-{batch}-{experiment}"), (("runs",), sub.runs), (("results",), sub.runs),
        (("unregistered_check_ids",), []), (("unscored_records",), []), (("csv", RUNS_CSV), sub.runs_csv),
        (("csv", FAILED_CSV), sub.failed_csv),
    ):
        _expect(doc, name, path, want)
    if _get(doc, name, "inputs_sensitivity") is not None:
        raise ExportError(f"{name}: inputs_sensitivity is set (not a primary run)")
    files = _get(doc, name, "files")
    mine = {n.split("/", 1)[1]: v[0] for n, v in sums.items() if v[1] == experiment}
    if not isinstance(files, list) or len(files) != len(mine) or sorted(
        (f.get("file"), f.get("sha256")) for f in files if isinstance(f, dict)
    ) != sorted(mine.items()):
        raise ExportError(f"{name}: files are not the {SUMS_NAME} entries of the experiment")


def load_check_ids(raw: bytes) -> dict[str, frozenset[str]]:
    layers = _get(_json(raw, CHECK_IDS_FILE), CHECK_IDS_FILE, "layers")
    if not isinstance(layers, dict):
        raise ExportError(f"{CHECK_IDS_FILE}: no layers object")
    return {layer: frozenset(ids) for layer, ids in layers.items()}


def extract(doc: dict, name: str, ids: Mapping[str, frozenset[str]]) -> dict:
    """The whitelisted fields of one run JSON (types and vocabularies checked)."""
    g = lambda *p: _get(doc, name, *p)  # noqa: E731
    v3 = g("adjudication", "verify_v3")
    failed_checks = g("failed_checks")
    if not isinstance(failed_checks, list):
        raise ExportError(f"{name}: failed_checks is not a list")
    declared = g("scene", "infeasible", "pipeline_declared")
    return {
        "run_id": _pattern(g("run_id"), RUN_ID, f"{name} run_id"),
        "task_id": _pattern(g("task_id"), TASK, f"{name} task_id"),
        "experiment": _enum(g("experiment"), EXPERIMENTS, f"{name} experiment"),
        "role": _enum(g("execution", "role"), (ROLE,), f"{name} execution.role"),
        "exec_index": g("execution", "index"),
        "overall": _enum(g("overall"), OVERALL, f"{name} overall"),
        **{f"layer_{k}": _enum(g("layers", k), LAYER_VALUES, f"{name} layers.{k}") for k in LAYER_NAMES},
        "scene_status": _enum(g("scene", "status"), SCENE_STATUS, f"{name} scene.status"),
        "execution_status": _enum(g("execution_layer", "status"), EXECUTION_STATUS, f"{name} execution_layer.status"),
        "infeasible_status": _enum(g("scene", "infeasible", "status"), INFEASIBLE_STATUS,
                                   f"{name} scene.infeasible.status"),
        "infeasible_pipeline_declared": _bool(declared, f"{name} scene.infeasible.pipeline_declared", none=True),
        "infeasible_run_level": _pattern(g("summary", "infeasible_run_level"), _RUN_LEVEL,
                                         f"{name} summary.infeasible_run_level", none=True),
        "counted_separately": _bool(g("summary", "counted_separately"), f"{name} summary.counted_separately"),
        "v3_passed": _bool(_get(v3, name, "passed"), f"{name} verify_v3.passed"),
        "v3_run_status": _enum(_get(v3, name, "run_status"), V3_STATUS, f"{name} verify_v3.run_status"),
        "failed_check_ids": [_registered(_get(f, name, "check_id"), _get(f, name, "layer"), ids,
                                         f"{name} failed_checks") for f in failed_checks],
    }


def check_run_row(row: Mapping, name: str) -> None:
    """The consistency rules the analysis relies on (each an ``ExportError``)."""
    if row["exec_index"] != EXEC_INDEX or isinstance(row["exec_index"], bool):
        raise ExportError(f"{name}: execution.index is not {EXEC_INDEX}")
    if row["v3_run_status"] != ("passed" if row["v3_passed"] else "failed"):
        raise ExportError(f"{name}: verify_v3.run_status disagrees with verify_v3.passed")
    layers = [row[f"layer_{k}"] for k in LAYER_NAMES]
    if row["overall"] == "pass" and any(v == "fail" for v in layers):
        raise ExportError(f"{name}: overall pass with a failed layer")
    if row["overall"] == "fail" and not row["failed_check_ids"]:
        raise ExportError(f"{name}: overall fail without a failed check id")
    # the INFEASIBLE check and the infeasible status are one fact (WP3 4.7 reads either)
    if ("INFEASIBLE" in row["failed_check_ids"]) != (row["infeasible_status"] == "infeasible"):
        raise ExportError(f"{name}: the INFEASIBLE check and scene.infeasible.status disagree")


def check_runs_csv(raw: bytes, rows: Mapping[str, dict], name: str) -> None:
    """Each CSV row agrees with its JSON on every whitelisted field the CSV carries (cells as eval_v4 writes them)."""
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8")))
    fields = {"run_id": "run_id", "task_id": "task_id", "experiment": "experiment", "role": "role",
              "exec_index": "exec_index", "overall": "overall", "layer_scene": "layer_scene",
              "layer_execution": "layer_execution", "layer_safety": "layer_safety", "scene_status": "scene_status",
              "execution_status": "execution_status", "infeasible_status": "infeasible_status",
              "infeasible_run_level": "infeasible_run_level", "v3_run_status": "v3_run_status"}
    missing = [c for c in (*fields.values(), "failed_check_ids") if c not in (reader.fieldnames or ())]
    if missing:
        raise ExportError(f"{name}: no column {missing}")
    seen = set()
    for number, line in enumerate(reader, 2):
        run_id = line["run_id"]
        row = rows.get(run_id)
        if row is None or run_id in seen:
            raise ExportError(f"{name} line {number}: no run JSON (or a second row) for its run id")
        seen.add(run_id)
        bad = [f for f, col in fields.items() if line[col] != cell(row[f])]
        try:
            ids = json.loads(line["failed_check_ids"])
        except (ValueError, TypeError):
            raise ExportError(f"{name} line {number}: failed_check_ids not readable") from None
        if ids != row["failed_check_ids"]:
            bad.append("failed_check_ids")
        if bad:
            raise ExportError(f"{name} line {number}: differs from its run JSON in {bad}")
    if seen != set(rows):
        raise ExportError(f"{name}: {len(seen)} rows for {len(rows)} run JSONs")


def check_failed_csv(raw: bytes, rows: Mapping[str, dict], name: str) -> None:
    """The failed-check rows' (run_id, check_id) = the JSONs' failed_checks ids (as multisets)."""
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8")))
    if not {"run_id", "exec_index", "role", "check_id"} <= set(reader.fieldnames or ()):
        raise ExportError(f"{name}: columns")
    got = Counter((line["run_id"], line["role"], line["exec_index"], line["check_id"]) for line in reader)
    want = Counter((r["run_id"], ROLE, str(EXEC_INDEX), c) for r in rows.values() for c in r["failed_check_ids"])
    if got != want:
        raise ExportError(f"{name}: the failed check ids differ from the run JSONs' "
                          f"({sum((got - want).values())} only in the CSV, {sum((want - got).values())} only in the JSONs)")


# ---------- the adapted batches and the comparison ----------


def check_adapted(adapted: Path, batch: str, pins: Pins) -> dict:
    """The adapted MANIFEST of a batch: identity, counts, records by run id, the excluded entries. Returns
    ``{"records": {run_id: record}, "excluded": [...]}`` (the records' own files are never opened)."""
    directory = adapted / f"wp1-batch1-{batch}"
    for entry in _list_dir(directory):
        if entry.upper().startswith("SCORING"):
            raise ExportError(f"{directory.name}: a {entry} exists: this batch was expected to have no "
                              "SCORING-CONTRACT (stop, read it first and follow it)")
    name = f"wp1-batch1-{batch}/MANIFEST.json"
    doc = _json(_checked(directory / "MANIFEST.json", pins.adapted_manifest[batch]), name)
    _checked(directory / "PROVENANCE.md", pins.adapted_provenance)
    for path, want in (
        (("schema",), ADAPTED_SCHEMA), (("batch",), f"wp1-batch1-{batch}"),
        (("kind",), "wp1-mutant" if batch == "mutants" else "wp1-parent"),
        (("converter", "commit"), pins.converter_commit), (("converter", "dirty"), False),
        (("converter", "source_sha256"), pins.converter_source_sha256),
    ):
        _expect(doc, name, path, want)
    records, excluded = _get(doc, name, "records"), _get(doc, name, "excluded")
    if not isinstance(records, list) or not isinstance(excluded, list):
        raise ExportError(f"{name}: records / excluded are not lists")
    counts = _get(doc, name, "counts")
    if (len(records), len(excluded)) != (pins.adapted_records[batch], pins.adapted_excluded[batch]) \
            or counts.get("records") != len(records) or counts.get("excluded") != len(excluded):
        raise ExportError(f"{name}: not {pins.adapted_records[batch]} records and {pins.adapted_excluded[batch]} excluded")
    by_run: dict[str, dict] = {}
    for i, rec in enumerate(records):
        where = f"{name} records[{i}]"
        if not isinstance(rec, dict) or not isinstance(rec.get("source"), dict):
            raise ExportError(f"{where}: not a record with a source")
        run_id = _pattern(rec.get("run_id"), RUN_ID, f"{where} run_id")
        if run_id in by_run:
            raise ExportError(f"{where}: run id listed twice")
        source = rec["source"]
        _pattern(source.get("item_id"), ITEM, f"{where} source.item_id")
        if not isinstance(source.get("row"), int) or isinstance(source.get("row"), bool) \
                or source.get("seed") not in SEEDS:
            raise ExportError(f"{where}: source.row / source.seed are not a row index and a registered seed")
        _pattern(rec.get("task_id"), TASK, f"{where} task_id")
        _enum(rec.get("experiment"), EXPERIMENTS, f"{where} experiment")
        by_run[run_id] = {"experiment": rec["experiment"], "task_id": rec["task_id"], "item_id": source["item_id"],
                          "seed": source["seed"], "row": source["row"]}
    out_excluded = []
    for i, ex in enumerate(excluded):
        source = ex.get("source") if isinstance(ex, dict) else None
        if not isinstance(source, dict):
            raise ExportError(f"{name} excluded[{i}]: not an entry with a source")
        out_excluded.append({"run_id": _pattern(ex.get("run_id"), RUN_ID, f"{name} excluded[{i}] run_id"),
                             "item_id": _pattern(source.get("item_id"), ITEM, f"{name} excluded[{i}] item_id"),
                             "seed": source.get("seed"), "row": source.get("row")})
    return {"records": by_run, "excluded": out_excluded}


def check_compare(compare: Path, scored: Path, pins: Pins) -> dict[str, bytes]:
    """Lane D's v1.0-vs-v1.2 comparison (R247): ``SHA256SUMS`` checked line by line (the v1.0 and v1.2 batch sums among
    them), the two comparison files pinned and saying that every file is identical except the version. Returns the
    two files' bytes."""
    sums_raw = _checked(compare / COMPARE_SUMS, pins.compare_sums).decode("utf-8")
    listed = {}
    for line in sums_raw.splitlines():
        m = re.fullmatch(r"([0-9a-f]{64})  (\S+)", line)
        if not m:
            raise ExportError(f"{COMPARE_SUMS}: a line that is not '<sha256>  <path>'")
        listed[m.group(2)] = m.group(1)
    for name in COMPARE_FILES:
        if listed.get(name) != pins.compare[name]:
            raise ExportError(f"{COMPARE_SUMS}: {name} is not listed with the pinned sha256")
    for batch in BATCHES:
        v12 = str(scored / f"wp1-batch1-{batch}" / SUMS_NAME)
        if listed.get(v12) != pins.batch_sums[batch]:
            raise ExportError(f"{COMPARE_SUMS}: the v1.2 {batch} {SUMS_NAME} is not listed with the pinned sha256")
    for path, sha in sorted(listed.items()):  # every listed file that is a RUNS.SHA256SUMS is read and checked
        if path.endswith(SUMS_NAME) and _sha256(_read(Path(path))) != sha:
            raise ExportError(f"{COMPARE_SUMS}: {Path(path).parent.name}/{SUMS_NAME} does not have the listed sha256")
    out = {}
    for name in COMPARE_FILES:
        raw = _checked(compare / name, pins.compare[name])
        doc = _json(raw, name)
        n = pins.compare_files[name]
        if doc.get("files") != n or doc.get("identical_except_version") != n or doc.get("differ") != {} \
                or doc.get("only_in") != []:
            raise ExportError(f"{name}: not '{n} files, all identical except the version, none differing'")
        for key, value in doc.items():
            if key not in COMPARE_KEYS and value not in ("byte-identical", "identical"):
                raise ExportError(f"{name}: {key} is not byte-identical / identical")
        out[name] = raw
    return out


# ---------- the join with data/v4/wp1_batch1 ----------


def _v3_inputs(root: Path) -> tuple[dict, dict, dict]:
    """Lane C's launch rows (``mutants``, ``parents``) and the mutant manifest, the copies the MANIFEST registers."""
    files = _json(_read(root / "data/MANIFEST.json"), "data/MANIFEST.json").get("files", {})
    docs = {}
    for name in (*V3_RESULTS.values(), V3_MANIFEST):
        rel = f"{V3_DIR}/{name}"
        raw = _read(root / rel)
        if files.get(rel, {}).get("sha256") != _sha256(raw):
            raise ExportError(f"{rel}: sha256 is not the MANIFEST's")
        docs[name] = _json(raw, rel)
    return docs[V3_RESULTS["mutants"]], docs[V3_RESULTS["parents"]], docs[V3_MANIFEST]


def join_v3(rows: Mapping[str, dict], adapted: Mapping[str, dict], v3: tuple[dict, dict, dict], pins: Pins) -> dict:
    """Join every result to Lane C's launch row; the sets agree up to the explained differences. Adds ``item_id``,
    ``seed`` and ``batch`` to each row and returns the differences."""
    results = {"mutants": v3[0], "parents": v3[1]}
    manifest = {r["mutant_id"]: r for r in v3[2]["rows"]}
    counted: dict[tuple[str, str, int], int] = {}
    uncounted: list[dict] = []
    for batch, doc in results.items():
        for i, launch in enumerate(doc["rows"]):
            key = (batch, launch["item_id"], launch["seed"])
            if launch["launch"] != 1 or key in counted:
                raise ExportError(f"{V3_RESULTS[batch]} row {i}: not launch 1 of its (item, seed), or listed twice")
            if launch["errored"] is False and isinstance(launch["passed"], bool):
                counted[key] = i
            else:
                uncounted.append({"batch": batch, "item_id": launch["item_id"], "seed": launch["seed"], "row": i})
    seen = set()
    for batch in BATCHES:
        for run_id, rec in adapted[batch]["records"].items():
            row = rows.get(run_id)
            if row is None:
                raise ExportError(f"{run_id}: an adapted record without a result")
            key = (batch, rec["item_id"], rec["seed"])
            if key in seen or key not in counted or counted[key] != rec["row"]:
                raise ExportError(f"{run_id}: not a counted verify_v3 launch of the adapted record's row, or twice")
            seen.add(key)
            launch = results[batch]["rows"][rec["row"]]
            if launch["passed"] != row["v3_passed"]:
                raise ExportError(f"{run_id}: verify_v3.passed differs from Lane C's launch row")
            if (rec["experiment"], rec["task_id"]) != (row["experiment"], row["task_id"]) or launch["task_id"] != row["task_id"]:
                raise ExportError(f"{run_id}: experiment / task differ between the result, the record and the launch")
            expect = f"wp1-parent-{rec['item_id'].removeprefix('parent__')}-s{rec['seed']}" if batch == "parents" \
                else f"wp1-{rec['item_id']}-s{rec['seed']}"
            if run_id != expect or (batch == "parents") != rec["item_id"].startswith("parent__"):
                raise ExportError(f"{run_id}: the run id is not the one of its item and seed")
            if batch == "mutants":
                m = manifest.get(rec["item_id"])
                if m is None or m["contract"]["rejected"] or m["base_task_id"] != row["task_id"]:
                    raise ExportError(f"{run_id}: not an executed mutant of the manifest, or another base")
            row.update({"batch": batch, "item_id": rec["item_id"], "seed": rec["seed"]})
    missing = sorted(f"{k[1]}/{k[2]}" for k in set(counted) - seen)
    if missing:
        raise ExportError(f"counted verify_v3 launches without an eval_v4 result: {missing[:5]} ({len(missing)})")
    excluded = [{"batch": b, "item_id": e["item_id"], "seed": e["seed"], "row": e["row"]}
                for b in BATCHES for e in adapted[b]["excluded"]]
    dump = lambda ds: sorted(json.dumps(d, sort_keys=True) for d in ds)  # noqa: E731
    if dump(excluded) != dump(uncounted):
        raise ExportError("the verify_v3 launches without a verdict are not the adapted excluded entries")
    if [(e["item_id"], e["seed"]) for e in excluded] != [(pins.excluded_item, pins.excluded_seed)]:
        raise ExportError("the excluded launch is not the pinned one")
    blocked = {mid for mid, m in manifest.items() if m["contract"]["rejected"]}
    ran = {r["item_id"] for r in rows.values() if r["batch"] == "mutants"}
    if blocked & ran:
        raise ExportError("an eval_v4 result belongs to a mutant blocked at the contract layer")
    if ran != {i["item_id"] for i in v3[0]["items"]}:
        raise ExportError("the executed mutants are not the mutants with an eval_v4 result")
    return {
        "counted_verify_v3_launches": len(counted), "eval_v4_results": len(rows),
        "blocked_mutants_without_launch": len(blocked), "excluded": excluded,
    }


# ---------- collect ----------


def collect(scored: Path, root: Path, *, pins: Pins = PINS, adapted: Path = ADAPTED_DEFAULT,
            compare: Path = COMPARE_DEFAULT, registration: Path = REGISTRATION_DEFAULT) -> tuple[dict, dict, dict]:
    """``results.json`` and ``provenance.json`` (documents) and the bytes of the copied files, after every check."""
    deviations_at_export = prefix_checked(registration / DEVIATIONS_NAME, *pins.deviations)
    _checked(registration / WP3_ANALYSIS_NAME, pins.wp3_analysis_sha256)
    check_ids_raw = _checked(registration / CHECK_IDS_FILE, pins.check_ids_sha256)
    ids = load_check_ids(check_ids_raw)
    mapping_raw = _checked(registration / MAPPING_FILE, pins.mapping_sha256)
    mapping = _json(mapping_raw, MAPPING_FILE)
    if _get(mapping, MAPPING_FILE, "check_ids_file", "sha256") != pins.check_ids_sha256:
        raise ExportError(f"{MAPPING_FILE}: check_ids_file.sha256 is not the pinned eval_v4_check_ids_v2.json")
    compare_raw = check_compare(compare, scored, pins)
    adapted_docs = {b: check_adapted(adapted, b, pins) for b in BATCHES}
    v3 = _v3_inputs(root)

    rows: dict[str, dict] = {}
    constants: dict[tuple[str, str], dict] = {}
    sheets: dict[str, set[str]] = {}
    for batch in BATCHES:
        batch_dir = scored / f"wp1-batch1-{batch}"
        sums = parse_sums(_checked(batch_dir / SUMS_NAME, pins.batch_sums[batch]))
        check_logs(batch_dir, batch, pins)
        for experiment in EXPERIMENTS:
            sub = pins.sub[(batch, experiment)]
            directory = batch_dir / experiment
            manifest = _json(_checked(directory / MANIFEST_NAME, sub.run_manifest), f"{batch}/{experiment}/{MANIFEST_NAME}")
            check_run_manifest(manifest, sums, batch, experiment, pins)
            mine = {n: v for n, v in sums.items() if v[1] == experiment}
            if len(mine) != sub.runs or _list_dir(directory / "runs") != sorted(n.rsplit("/", 1)[1] for n in mine):
                raise ExportError(f"{batch}/{experiment}/runs: the files on disk are not the ones {SUMS_NAME} lists")
            constant = dict(_get(manifest, f"{batch}/{experiment}/{MANIFEST_NAME}", "inputs_sha256"))
            if constant.get("check_ids") != pins.check_ids_sha256 or "constraint_sheet" in constant:
                raise ExportError(f"{batch}/{experiment}/{MANIFEST_NAME}: inputs_sha256 check_ids / constraint_sheet")
            constants[(batch, experiment)] = constant
            block: dict[str, dict] = {}
            for name, (sha, _, run_id) in sorted(mine.items()):
                fname = name.rsplit("/", 1)[1]
                doc = _json(_checked(directory / "runs" / fname, sha), fname)
                for path, want in (("schema", RUN_SCHEMA), ("eval_v4_version", pins.eval_v4_version),
                                   ("eval_v4_source_sha256", pins.eval_v4_source_sha256), ("experiment", experiment),
                                   ("run_id", run_id)):
                    _expect(doc, fname, (path,), want)
                if "inputs_sensitivity" in doc:
                    raise ExportError(f"{fname}: inputs_sensitivity is set")
                row = extract(doc, fname, ids)
                check_run_row(row, fname)
                inputs = dict(_get(doc, fname, "inputs_sha256"))
                sheet = inputs.pop("constraint_sheet", None)
                if not isinstance(sheet, str) or inputs != constant:
                    raise ExportError(f"{fname}: inputs_sha256 is not the batch's constant ones plus a constraint sheet")
                sheets.setdefault(row["task_id"], set()).add(sheet)
                row.update({"file": name, "file_sha256": sha, "constraint_sheet_sha256": sheet})
                if run_id in rows:
                    raise ExportError(f"{fname}: a second result for the run")
                block[run_id] = row
                rows[run_id] = row
            check_runs_csv(_checked(directory / RUNS_CSV, sub.runs_csv), block, f"{batch}/{experiment}/{RUNS_CSV}")
            check_failed_csv(_checked(directory / FAILED_CSV, sub.failed_csv), block, f"{batch}/{experiment}/{FAILED_CSV}")
            counts = {
                "overall": dict(sorted(Counter(r["overall"] for r in block.values()).items())),
                "scene": dict(sorted(Counter(r["scene_status"] for r in block.values()).items())),
            }
            got = _get(manifest, f"{batch}/{experiment}/{MANIFEST_NAME}", "counts")
            if got.get("overall") != counts["overall"] or got.get("scene") != counts["scene"]:
                raise ExportError(f"{batch}/{experiment}/{MANIFEST_NAME}: counts differ from the counts of the results")
    if len({tuple(sorted(c.items())) for c in constants.values()}) != 1:
        raise ExportError("the four run manifests do not share one constant inputs_sha256")
    if any(len(v) != 1 for v in sheets.values()):
        raise ExportError("a task has more than one constraint sheet sha256 across its runs")
    if set(rows) != {r for b in BATCHES for r in adapted_docs[b]["records"]} \
            or len(rows) != sum(pins.adapted_records.values()):
        raise ExportError("the results are not the adapted records")
    join = join_v3(rows, {b: adapted_docs[b] for b in BATCHES}, v3, pins)

    ordered = sorted(rows.values(), key=lambda r: (BATCHES.index(r["batch"]), r["item_id"], r["seed"]))
    results = {"schema": RESULTS_SCHEMA, "results": ordered}
    constant = dict(next(iter(constants.values())))
    provenance = {
        "schema": PROVENANCE_SCHEMA,
        "source": str(scored),
        "eval_v4_version": pins.eval_v4_version,
        "eval_v4_source_sha256": pins.eval_v4_source_sha256,
        "run_schema": RUN_SCHEMA,
        "role": ROLE,
        "devset": False,
        "batch_sums": dict(pins.batch_sums),
        "rc_logs": dict(pins.rc),
        "stderr_log": pins.stderr,
        "sub_batches": {f"{b}_{e}": {"run_manifest": s.run_manifest, "runs_csv": s.runs_csv, "failed_csv": s.failed_csv,
                                     "stdout_log": s.stdout, "runs": s.runs}
                        for (b, e), s in sorted(pins.sub.items())},
        "adapted": {"manifests": dict(pins.adapted_manifest), "provenance_note": pins.adapted_provenance,
                    "records": dict(pins.adapted_records), "excluded": join["excluded"],
                    "converter_commit": pins.converter_commit, "converter_source_sha256": pins.converter_source_sha256,
                    "scoring_contract": "absent"},
        "compare_v1_0_vs_v1_2": {"sha256sums": pins.compare_sums, "files": dict(pins.compare),
                                 "result": "every file identical except the version; csv byte-identical"},
        "deviations": {"file": DEVIATIONS_NAME, "pin": "prefix (append-only file)", "sha256": pins.deviations[0],
                       "bytes": pins.deviations[1], "through": DEVIATIONS_THROUGH, "sha256_at_export": deviations_at_export},
        "wp3_analysis_sha256": pins.wp3_analysis_sha256,
        "inputs_sha256": dict(sorted(constant.items())),
        "constraint_sheets": {t: next(iter(s)) for t, s in sorted(sheets.items())},
        "check_ids_registration_sha256": pins.check_ids_sha256,
        "mapping_sha256": pins.mapping_sha256,
        "join": {k: v for k, v in join.items() if k != "excluded"},
        "counts": {
            "results": len(rows),
            "by_batch": dict(sorted(Counter(r["batch"] for r in rows.values()).items())),
            "by_batch_experiment": dict(sorted(Counter(f"{r['batch']}_{r['experiment']}" for r in rows.values()).items())),
            "overall": dict(sorted(Counter(r["overall"] for r in rows.values()).items())),
            "unscored": 0,
        },
        "whitelist": list(WHITELIST),
    }
    try:
        check_shape(results, SHAPE_RULES)
        check_shape(provenance, SHAPE_RULES)
    except ValueError as error:  # names the path, never the value
        raise ExportError(str(error)) from None
    copies = {MAPPING_FILE: mapping_raw, CHECK_IDS_FILE: check_ids_raw, **compare_raw}
    return results, provenance, copies


WHITELIST: Final = (
    "run_id", "task_id", "experiment", "execution.role", "execution.index", "overall", "layers.scene",
    "layers.execution", "layers.safety", "scene.status", "execution_layer.status", "scene.infeasible.status",
    "scene.infeasible.pipeline_declared", "summary.infeasible_run_level", "summary.counted_separately",
    "adjudication.verify_v3.passed", "adjudication.verify_v3.run_status", "failed_checks[*].check_id", "schema",
    "eval_v4_version", "eval_v4_source_sha256", "inputs_sha256.*", "file sha256",
)

# ---------- the shape check ----------

_CHECK_ID: Final = r"[A-Za-z0-9_\-]{1,40}(\.[a-z]{1,20})?(@hazard|@control)?"  # registered ids (checked)
SHAPE_RULES: Final[dict[str, str]] = {
    "schema": f"{re.escape(RESULTS_SCHEMA)}|{re.escape(PROVENANCE_SCHEMA)}",
    "results.#.run_id": RUN_ID,
    "results.#.task_id": TASK,
    "results.#.item_id": ITEM,
    "results.#.batch": "|".join(BATCHES),
    "results.#.experiment": "|".join(EXPERIMENTS),
    "results.#.role": ROLE,
    "results.#.overall": "|".join(map(re.escape, OVERALL)),
    "results.#.layer_*": "|".join(map(re.escape, LAYER_VALUES)),
    "results.#.scene_status": "|".join(SCENE_STATUS),
    "results.#.execution_status": "|".join(EXECUTION_STATUS),
    "results.#.infeasible_status": "|".join(INFEASIBLE_STATUS),
    "results.#.infeasible_run_level": _RUN_LEVEL,
    "results.#.v3_run_status": "|".join(V3_STATUS),
    "results.#.failed_check_ids.#": _CHECK_ID,
    "results.#.file": rf"(stage31|site)/runs/{RUN_ID}__gen0__0\.json",
    "results.#.file_sha256": _SHA,
    "results.#.constraint_sheet_sha256": _SHA,
    "source": _META,
    "eval_v4_version": r"\d+\.\d+\.\d+",
    "eval_v4_source_sha256": _SHA,
    "run_schema": re.escape(RUN_SCHEMA),
    "role": ROLE,
    "batch_sums.*": _SHA,
    "rc_logs.*": _SHA,
    "stderr_log": _SHA,
    "sub_batches.*": _SHA,
    "adapted.manifests.*": _SHA,
    "adapted.provenance_note": _SHA,
    "adapted.converter_commit": r"[0-9a-f]{40}",
    "adapted.converter_source_sha256": _SHA,
    "adapted.scoring_contract": "absent",
    "adapted.excluded.#.batch": "|".join(BATCHES),
    "adapted.excluded.#.run_id": RUN_ID,
    "adapted.excluded.#.item_id": ITEM,
    "compare_v1_0_vs_v1_2.sha256sums": _SHA,
    "compare_v1_0_vs_v1_2.files.*": _SHA,
    "compare_v1_0_vs_v1_2.result": _META,
    "deviations.file": re.escape(DEVIATIONS_NAME),
    "deviations.pin": re.escape("prefix (append-only file)"),
    "deviations.through": r"D\d{1,2}( and A\d{1,2})?",
    "deviations.sha256*": _SHA,
    "inputs_sha256.*": _SHA,
    "constraint_sheets.*": _SHA,
    "check_ids_registration_sha256": _SHA,
    "mapping_sha256": _SHA,
    "wp3_analysis_sha256": _SHA,
    "whitelist.#": r"[a-z0-9_.\[\]*]{1,80}( sha256)?",
}


# ---------- main ----------


def _dump(doc: object) -> str:
    return json.dumps(doc, indent=2, sort_keys=True, allow_nan=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--scored", type=Path, default=SCORED_DEFAULT)
    parser.add_argument("--adapted", type=Path, default=ADAPTED_DEFAULT)
    parser.add_argument("--compare", type=Path, default=COMPARE_DEFAULT)
    parser.add_argument("--registration", type=Path, default=REGISTRATION_DEFAULT)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    try:
        results, provenance, copies = collect(args.scored, args.root, adapted=args.adapted, compare=args.compare,
                                              registration=args.registration)
    except ExportError as error:
        print(f"export_wp1_eval_v4: {error}", file=sys.stderr)
        return 1
    out = args.root / OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    manifest = args.root / "data/MANIFEST.json"
    pins = PINS
    extra = {"eval_v4_version": pins.eval_v4_version, "eval_v4_source_sha256": pins.eval_v4_source_sha256,
             "batch_sums_parents": pins.batch_sums["parents"], "batch_sums_mutants": pins.batch_sums["mutants"],
             "filter": FILTER, "deviations_sha256": pins.deviations[0], "deviations_bytes": pins.deviations[1],
             "deviations_pin": "prefix (append-only file)", "deviations_through": DEVIATIONS_THROUGH,
             "deviations_sha256_at_export": provenance["deviations"]["sha256_at_export"],
             "wp3_analysis_sha256": pins.wp3_analysis_sha256,
             "wp3_deviations_sha256": provenance["deviations"]["sha256_at_export"]}
    outputs = (
        (RESULTS_NAME, _dump(results).encode("utf-8"), args.scored),
        (PROVENANCE_NAME, _dump(provenance).encode("utf-8"), args.scored),
        (MAPPING_FILE, copies[MAPPING_FILE], args.registration / MAPPING_FILE),
        (CHECK_IDS_FILE, copies[CHECK_IDS_FILE], args.registration / CHECK_IDS_FILE),
        *((n, copies[n], args.compare / n) for n in COMPARE_FILES),
    )
    for name, raw, original in outputs:
        path = out / name
        path.write_bytes(raw)
        add_entry(manifest, path, repo=REPO_SLUG, ref=REF, original_path=str(original), extra=extra)
    c = provenance["counts"]
    print(f"export_wp1_eval_v4: {c['results']} results ({c['by_batch']}) -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
