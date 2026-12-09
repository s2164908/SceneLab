"""One-off exporter (A18, PM R207; not registered; supplementary): Lane D's eval_v4 scoring of the WP4 rebuilds into
``data/v4/wp4_eval_v4/``.

Lane D scored the counted launches of WP4 "before the fix" and "after the fix" with eval_v4 v1.1 + converter 251f9dd
(PM R197): its converter turned each counted launch into a legacy v3-form record of the dev run_id (the selected
execution's evidence swapped for the launch, the launch's own verify_v3 verdict attached), one run index per (round,
experiment), one ``evaluate`` per index. Read only, for each phase (``before``, ``after``):

* ``<adapted>/wp4-<phase>/MANIFEST.json`` (sha256 pinned, ``ADAPTED_MANIFEST_SHA256``): ``records`` = the counted
  launches (70 candidates x 10 rounds; run_id, round, attempt, experiment, record file and its sha256, source dir),
  ``excluded`` = the launches not scored (PM R197 E). Its converter (commit ``CONVERTER_COMMIT``, not dirty, source
  sha256 ``CONVERTER_SOURCE_SHA256``) and eval_v4 (``EVAL_V4_VERSION``, ``EVAL_V4_SOURCE_SHA256``) are checked, and
  its two inputs (``launches_csv``, ``phase_manifest``) must be the registered copies' pinned sha256 (A2 / A13).
* ``<adapted>/wp4-<phase>/SCORING-CONTRACT.md`` (sha256 pinned, ``SCORING_CONTRACT_SHA256``; must name the converter
  ``CONVERTER_REVIEWED`` and ``eval_v4 v1.1``): score role ``selected`` only; ``gen0`` duplicates the launch (66 runs)
  or is the archived dev gen0 (4 evolved runs), ignored.
* each counted record's ``record.json`` (sha256 = the MANIFEST's): its ``status`` is the launch's verify_v3 verdict
  (``passed`` / ``failed``, PM R6) and its selected execution's evidence dir is the launch's.
* ``<scored>/wp4-<phase>/RUNS.SHA256SUMS`` (sha256 pinned, ``RUNS_SHA256SUMS``): the sha256 of every per-run JSON of
  the 20 output directories ``rNN-<stage31|site>``. Each directory's ``runs/`` must hold exactly its listed files, and
  its ``run_manifest.json`` (not in the sums; the sha256 of the 20 are pinned together as ``RUN_MANIFESTS_DIGEST``)
  must list the same files with the same sha256, eval_v4 1.1.0 with the pinned source sha256, ``devset`` false, the
  run set ``wp4-<phase>-rNN-<experiment>``, no unscored record, one ``selected`` and one ``gen0`` result per record.
* the ``selected`` JSON of every counted launch (sha256 = the sums'): run_id, experiment, role, execution index and
  evidence dir must be the record's, eval_v4 version and source sha256 the pinned ones, the verify_v3 run status
  eval_v4 read the record's; ``overall`` is taken as it is (a non-empty string). A ``gen0`` file is never opened: its
  name only has to match a counted record of the same directory (so nothing else is scored).

The run_manifest.json files carry no converter field. Converter 251f9dd is checked like this: the MANIFEST records
0be49dc, which is an ancestor of 251f9dd, and the pinned SCORING-CONTRACT.md names 251f9dd and says the two give the
same outputs (``check`` at 251f9dd identical). The ancestry was checked once by hand with git (A18); this code does
not check it, only the MANIFEST commit and the contract text.

Writes ``launches.csv`` (one row per counted launch: phase, run_id, round, attempt, experiment, execution index,
``overall`` of the selected result, its JSON path and sha256, the record's verify_v3 status and the record's sha256)
and ``excluded.csv`` (one row per excluded launch, as the MANIFEST lists it), sorted by phase (before, after), run_id,
round.

The archive reference of item 3 (the controller's ruling on A18's open question): eval_v4 v1.0's ``overall`` on the
dev run for the named candidates only (``NAMED_RUN_IDS``: the 7 that flipped before the fix, registered WP4-after.md
6.5, and the 5 car candidates of R184). ``data/v4/eval_v4_dev_v1_0`` (A15) holds the edge gaps only and is not
changed; the value is taken from its source, ``<dev>/eval_v4_runs.csv``, whose sha256 must be A15's pin
(``analysis.export_eval_v4_dev.RUNS_CSV_SHA256``), as must ``<dev>/run_manifest.json`` (eval_v4 1.0.0 with A15's
source sha256, a dev-set run, naming the CSV by that sha256). The row of a run is the execution eval_v4 scored by
WP10 section 3.2 (as A14 / A15): role ``selected`` or ``final``, else ``gen0``; every run of the CSV must have
exactly one such row, and every named run a row. Written to ``dev_v1_0_overall.csv`` (run_id, experiment, role,
exec_index, overall as eval_v4 wrote it), sorted by run_id.

All three files are registered in ``data/MANIFEST.json`` with every pin. Deterministic; any mismatch raises
``ExportError`` and nothing is written. Not part of ``make_all`` (``analysis/wp4_eval_v4.py`` reads the import).

    uv run python -m analysis.export_wp4_eval_v4 [--scored DIR] [--adapted DIR] [--dev DIR] [--root DIR]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Final

from analysis.export_eval_v4_dev import EVAL_V4_SOURCE_SHA256 as DEV_EVAL_V4_SOURCE_SHA256
from analysis.export_eval_v4_dev import EVAL_V4_VERSION as DEV_EVAL_V4_VERSION
from analysis.export_eval_v4_dev import RUN_MANIFEST_SHA256 as DEV_RUN_MANIFEST_SHA256
from analysis.export_eval_v4_dev import RUNS_CSV_SHA256 as DEV_RUNS_CSV_SHA256
from analysis.export_pilot_design import REPO_SLUG
from analysis.export_v4_rebuilds import WP4_LAUNCHES_SHA256 as BEFORE_LAUNCHES_SHA256
from analysis.export_v4_rebuilds import WP4_MANIFEST_SHA256 as BEFORE_MANIFEST_SHA256
from analysis.export_wp4_after import LAUNCHES_SHA256 as AFTER_LAUNCHES_SHA256
from analysis.export_wp4_after import MANIFEST_SHA256 as AFTER_MANIFEST_SHA256
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
SCORED_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/new/v1.1")
ADAPTED_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/adapted")
OUTPUT_DIR: Final = "data/v4/wp4_eval_v4"
LAUNCHES_NAME: Final = "launches.csv"
EXCLUDED_NAME: Final = "excluded.csv"
DEV_NAME: Final = "dev_v1_0_overall.csv"
DEV_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/dev/v1.0")
DEV_RUNS_FILE: Final = "eval_v4_runs.csv"
DEV_MANIFEST_FILE: Final = "run_manifest.json"
DEV_SCORED_ROLES: Final = ("selected", "final")  # else gen0 (WP10 section 3.2, as A14 / A15)
DEV_FIELDS: Final = ("run_id", "experiment", "role", "exec_index", "overall")
# item 3: the 7 candidates that flipped before the fix (wp4_after.before_flip_run_ids, WP4-after.md 6.5) and the 5
# car candidates of R184 (8d523aa7, a674f76b, b22676b3, 98b15a91, ee096e4a); no overlap, 12 run ids
NAMED_RUN_IDS: Final = (
    "s31-3ba031d84d3ffd909acf", "s31-4daea7a580b2b69bb719", "s31-fc7cad059e6014d52013", "s31-9a62e904de3c76c86211",
    "s31-a62121eb0d3b44adfff3", "s31-cb4c3a0f1b89306db2ce", "s31-ed187ed7d8937960e5ae",
    "s31-8d523aa7eee1c7374de6", "s31-a674f76bcd659b8afde1", "s31-b22676b34701649ad6b0", "s31-98b15a9132cd12431c0b",
    "s31-ee096e4a15a1b0b87c64",
)

PHASES: Final = ("before", "after")
RUNS_SHA256SUMS: Final = {
    "before": "74d20431ed530dc7876b4c00b98f9fd85e040fbb39fcdaa1872147c6589fe825",
    "after": "aee3b4321ccc1e85c450a01fe7d9a5d5c29b67c318d535f7f429c0223f16124e",
}
ADAPTED_MANIFEST_SHA256: Final = {
    "before": "2d18ba6e1446422974e2b65f71ac154173f507d74a8860a49ce809e3207787e7",
    "after": "4de87e0acb23ebe960500011652369191ecc713bdc9b3bda8e0a7cdcd5479b3a",
}
# sha256 of the lines "<sha256 of rNN-x/run_manifest.json>  rNN-x/run_manifest.json\n", directories sorted
RUN_MANIFESTS_DIGEST: Final = {
    "before": "b7718e16627403da84568a8c134fbe58cbe0333b67d132d4d8f3e8fc32429e2b",
    "after": "5e74186698e105fb553f34f6fa26639b09edf97b5a6e8568fbffbc0dabb4d269",
}
SCORING_CONTRACT_SHA256: Final = "dfc67674236e4f5ed3e7b337dfa4e2dea1f56cdd5161b82a794ddffc1c686b42"
# the registered copies the converter must have read (A2: data/v4/wp4_before, A13: data/v4/wp4_after)
REGISTERED_INPUTS: Final = {
    "before": {"launches_csv": BEFORE_LAUNCHES_SHA256, "phase_manifest": BEFORE_MANIFEST_SHA256},
    "after": {"launches_csv": AFTER_LAUNCHES_SHA256, "phase_manifest": AFTER_MANIFEST_SHA256},
}
EVAL_V4_VERSION: Final = "1.1.0"
EVAL_V4_SOURCE_SHA256: Final = "1fdcee0fdc362bd810a3975de62d1089982de18ab268a68aa35dfee46816e3d0"
CONVERTER_COMMIT: Final = "0be49dcd405565e452c3b2963d6209ac2ef02064"
CONVERTER_SOURCE_SHA256: Final = "d822d885a59919fbc58639d0840d35ab7152d3428149ac5781e6d4d02c7181df"
CONVERTER_REVIEWED: Final = "251f9dd"
MANIFEST_SCHEMA: Final = "eval_v4_adapters/wp4_manifest/v1"
RUN_MANIFEST_SCHEMA: Final = "eval_v4/run_manifest/v1"
SCORE_ROLE: Final = "selected"
IGNORED_ROLE: Final = "gen0"
EXPERIMENTS: Final = ("stage31", "site")
CANDIDATES: Final = 70
ROUNDS: Final = 10
VERDICTS: Final = ("passed", "failed")  # record status, PM R6
REF: Final = "Lane D eval_v4 v1.1 + converter 251f9dd scoring of the WP4 rebuilds (PM R197, R207)"

LAUNCH_FIELDS: Final = ("phase", "run_id", "round", "attempt", "experiment", "exec_index", "overall", "selected_json",
                        "selected_json_sha256", "verify_v3_status", "record_sha256")
EXCLUDED_FIELDS: Final = ("phase", "run_id", "round", "attempt", "status", "exclusion")

_HEX64: Final = re.compile(r"[0-9a-f]{64}")
_RUN_ID: Final = re.compile(r"s31-[0-9a-f]{20}")
_SUMS_LINE: Final = re.compile(
    r"([0-9a-f]{64})  \./(r(\d\d)-(stage31|site))/runs/(s31-[0-9a-f]{20})__([a-z0-9_]+)__(\d+)\.json"
)


class ExportError(ValueError):
    """The scored output or the adapted batch is not the pinned one, or its parts disagree."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError:
        raise ExportError(f"cannot read {path}") from None


def _checked(path: Path, sha256: str) -> bytes:
    data = _read(path)
    if _sha256(data) != sha256:
        raise ExportError(f"{path}: sha256 is not the pinned / listed {sha256}")
    return data


def _json(raw: bytes, name: str) -> dict:
    try:
        doc = json.loads(raw)
    except ValueError as error:
        raise ExportError(f"{name}: not JSON ({error})") from None
    if not isinstance(doc, dict):
        raise ExportError(f"{name}: not a JSON object")
    return doc


def _get(doc: object, name: str, *path: str | int) -> object:
    node = doc
    for key in path:
        try:
            node = node[key]  # type: ignore[index]
        except (KeyError, IndexError, TypeError):
            raise ExportError(f"{name}: no {'.'.join(map(str, path))}") from None
    return node


def _expect(doc: object, name: str, path: tuple, want: object) -> None:
    got = _get(doc, name, *path)
    if got != want or type(got) is not type(want):
        raise ExportError(f"{name}: {'.'.join(map(str, path))} is {got!r}, not {want!r}")


def _int(value: object, name: str, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ExportError(f"{name}: {value!r} is not an integer in {low}..{high}")
    return value


def parse_sums(raw: bytes, phase: str) -> dict[str, dict[str, tuple]]:
    """``RUNS.SHA256SUMS`` by directory: file name -> (sha256, run_id, role, index)."""
    by_dir: dict[str, dict[str, tuple]] = defaultdict(dict)
    for number, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        m = _SUMS_LINE.fullmatch(line)
        if not m:
            raise ExportError(f"wp4-{phase} RUNS.SHA256SUMS line {number}: not '<sha256>  ./rNN-x/runs/<file>.json'")
        sha, directory, _, _, run_id, role, index = m.groups()
        name = f"{run_id}__{role}__{index}.json"
        if name in by_dir[directory]:
            raise ExportError(f"wp4-{phase} RUNS.SHA256SUMS: {directory}/runs/{name} listed twice")
        by_dir[directory][name] = (sha, run_id, role, int(index))
    return dict(by_dir)


def check_contract(raw: bytes) -> None:
    text = raw.decode("utf-8", errors="replace")
    for needle in (CONVERTER_REVIEWED, "eval_v4 v1.1", "`selected`", "`gen0`"):
        if needle not in text:
            raise ExportError(f"SCORING-CONTRACT.md: does not say {needle!r}")


def check_manifest(doc: dict, phase: str) -> tuple[list[dict], list[dict], str]:
    """The adapted MANIFEST's identity, its records (the counted launches) and excluded launches, and the launch
    directory root its sources are relative to."""
    name = f"wp4-{phase} MANIFEST.json"
    for path, want in (
        (("schema",), MANIFEST_SCHEMA), (("batch",), f"wp4-{phase}"), (("phase",), phase), (("kind",), "wp4-rebuild"),
        (("converter", "commit"), CONVERTER_COMMIT), (("converter", "dirty"), False),
        (("converter", "source_sha256"), CONVERTER_SOURCE_SHA256),
        (("eval_v4", "version"), EVAL_V4_VERSION), (("eval_v4", "source_sha256"), EVAL_V4_SOURCE_SHA256),
    ):
        _expect(doc, name, path, want)
    inputs = {i.get("role"): i for i in _get(doc, name, "inputs") if isinstance(i, dict)}
    for role, sha in REGISTERED_INPUTS[phase].items():
        if role not in inputs or inputs[role].get("sha256") != sha:
            raise ExportError(f"{name}: input {role} is not the registered copy's sha256 {sha}")
    launches_csv = inputs["launches_csv"].get("path")
    if not isinstance(launches_csv, str) or not launches_csv.endswith("/launches.csv"):
        raise ExportError(f"{name}: launches_csv path {launches_csv!r}")
    launch_root = launches_csv[: -len("/launches.csv")]
    records = _get(doc, name, "records")
    excluded = _get(doc, name, "excluded")
    if not isinstance(records, list) or not isinstance(excluded, list):
        raise ExportError(f"{name}: records / excluded are not lists")
    n = CANDIDATES * ROUNDS
    for path, want in ((("counts", "records"), n), (("counts", "counted"), n), (("counts", "excluded"), len(excluded))):
        _expect(doc, name, path, want)
    if len(records) != n:
        raise ExportError(f"{name}: {len(records)} records, not {n}")
    slots: dict[tuple[str, int], dict] = {}
    experiment_of: dict[str, str] = {}
    for i, r in enumerate(records):
        where = f"{name} records[{i}]"
        run_id = _get(r, where, "run_id")
        if not isinstance(run_id, str) or not _RUN_ID.fullmatch(run_id):
            raise ExportError(f"{where}: run_id {run_id!r}")
        rnd = _int(_get(r, where, "round"), f"{where} round", 1, ROUNDS)
        attempt = _int(_get(r, where, "attempt"), f"{where} attempt", 1, 99)
        experiment = _get(r, where, "experiment")
        if experiment not in EXPERIMENTS:
            raise ExportError(f"{where}: experiment {experiment!r}")
        if experiment_of.setdefault(run_id, experiment) != experiment:
            raise ExportError(f"{where}: run {run_id} in two experiments")
        sha = _get(r, where, "sha256")
        if not isinstance(sha, str) or not _HEX64.fullmatch(sha):
            raise ExportError(f"{where}: sha256 {sha!r}")
        src = f"launches/{run_id}/r{rnd:02d}-a{attempt}"
        _expect(r, where, ("source", "dir"), src)
        _expect(r, where, ("source", "round"), rnd)
        _expect(r, where, ("source", "attempt"), attempt)
        if not isinstance(_get(r, where, "file"), str):
            raise ExportError(f"{where}: file")
        if (run_id, rnd) in slots:
            raise ExportError(f"{where}: a second counted launch of run {run_id} round {rnd}")
        slots[(run_id, rnd)] = r
    rounds_of: dict[str, list[int]] = defaultdict(list)
    for run_id, rnd in slots:
        rounds_of[run_id].append(rnd)
    if len(rounds_of) != CANDIDATES or any(sorted(v) != list(range(1, ROUNDS + 1)) for v in rounds_of.values()):
        raise ExportError(f"{name}: the records are not {CANDIDATES} candidates x rounds 1..{ROUNDS}")
    counted_attempts = {(r["run_id"], r["round"], r["attempt"]) for r in records}
    for i, x in enumerate(excluded):
        where = f"{name} excluded[{i}]"
        key = (_get(x, where, "run_id"), _get(x, where, "round"), _get(x, where, "attempt"))
        for field in ("status", "exclusion"):
            if not isinstance(_get(x, where, field), str) or not x[field]:
                raise ExportError(f"{where}: {field}")
        if key in counted_attempts:
            raise ExportError(f"{where}: {key} is also a counted record")
    return records, excluded, launch_root


def collect_phase(scored: Path, adapted: Path, phase: str) -> tuple[list[dict], list[dict], dict]:
    """The checked per-launch rows and excluded rows of one phase, and the sha256 of what was read."""
    adapted_dir, scored_dir = adapted / f"wp4-{phase}", scored / f"wp4-{phase}"
    manifest_raw = _checked(adapted_dir / "MANIFEST.json", ADAPTED_MANIFEST_SHA256[phase])
    check_contract(_checked(adapted_dir / "SCORING-CONTRACT.md", SCORING_CONTRACT_SHA256))
    records, excluded, launch_root = check_manifest(_json(manifest_raw, f"wp4-{phase} MANIFEST.json"), phase)
    sums = parse_sums(_checked(scored_dir / "RUNS.SHA256SUMS", RUNS_SHA256SUMS[phase]), phase)

    by_dir: dict[str, dict[str, dict]] = defaultdict(dict)
    for r in records:
        by_dir[f"r{r['round']:02d}-{r['experiment']}"][r["run_id"]] = r
    try:
        on_disk = sorted(e.name for e in os.scandir(scored_dir) if e.is_dir())
    except OSError:
        raise ExportError(f"cannot list {scored_dir}") from None
    if on_disk != sorted(by_dir) or sorted(sums) != sorted(by_dir):
        raise ExportError(f"wp4-{phase}: output directories {on_disk} / listed {sorted(sums)} are not the record "
                          f"indices {sorted(by_dir)}")

    rows: list[dict] = []
    digest_lines = []
    for directory in sorted(by_dir):
        where = f"wp4-{phase}/{directory}"
        listed, recs = sums[directory], by_dir[directory]
        try:
            files = sorted(os.listdir(scored_dir / directory / "runs"))
        except OSError:
            raise ExportError(f"cannot list {where}/runs") from None
        if files != sorted(listed):
            raise ExportError(f"{where}/runs: the files on disk are not the ones RUNS.SHA256SUMS lists")
        roles: dict[str, Counter] = defaultdict(Counter)
        for n, (_, run_id, role, _) in listed.items():
            if role not in (SCORE_ROLE, IGNORED_ROLE):
                raise ExportError(f"{where}/runs/{n}: role {role!r} is neither {SCORE_ROLE} nor {IGNORED_ROLE}")
            if run_id not in recs:
                raise ExportError(f"{where}/runs/{n}: run {run_id} is not a counted record of this index")
            roles[role][run_id] += 1
        for role in (SCORE_ROLE, IGNORED_ROLE):
            if roles[role] != Counter(dict.fromkeys(recs, 1)):
                missing = sorted(set(recs) - set(roles[role]))
                raise ExportError(f"{where}: not exactly one {role} result per counted record (missing {missing}, "
                                  f"twice {sorted(k for k, v in roles[role].items() if v > 1)})")
        rm_raw = _read(scored_dir / directory / "run_manifest.json")
        digest_lines.append(f"{_sha256(rm_raw)}  {directory}/run_manifest.json\n")
        rm = _json(rm_raw, f"{where}/run_manifest.json")
        rnd, experiment = int(directory[1:3]), directory[4:]
        for path, want in (
            (("schema",), RUN_MANIFEST_SCHEMA), (("eval_v4_version",), EVAL_V4_VERSION),
            (("eval_v4_source_sha256",), EVAL_V4_SOURCE_SHA256), (("devset",), False),
            (("run_set",), f"wp4-{phase}-r{rnd:02d}-{experiment}"), (("unscored_records",), []),
            (("runs",), len(recs)), (("results",), 2 * len(recs)),
        ):
            _expect(rm, f"{where}/run_manifest.json", path, want)
        rm_files = _get(rm, f"{where}/run_manifest.json", "files")
        if not isinstance(rm_files, list) or sorted((f.get("file"), f.get("sha256")) for f in rm_files) != sorted(
                (f"runs/{n}", v[0]) for n, v in listed.items()):
            raise ExportError(f"{where}/run_manifest.json: files are not the RUNS.SHA256SUMS entries")
        for n, (sha, run_id, role, index) in sorted(listed.items()):
            if role != SCORE_ROLE:
                continue  # gen0 is never read (SCORING-CONTRACT.md)
            rec = recs[run_id]
            evidence = f"{launch_root}/{rec['source']['dir']}/evidence"
            raw = _checked(scored_dir / directory / "runs" / n, sha)
            res = _json(raw, f"{where}/runs/{n}")
            for path, want in (
                (("run_id",), run_id), (("experiment",), experiment), (("execution", "role"), SCORE_ROLE),
                (("execution", "index"), index), (("execution", "evidence_dir"), evidence),
                (("eval_v4_version",), EVAL_V4_VERSION), (("eval_v4_source_sha256",), EVAL_V4_SOURCE_SHA256),
            ):
                _expect(res, f"{where}/runs/{n}", path, want)
            overall = _get(res, f"{where}/runs/{n}", "overall")
            if not isinstance(overall, str) or not overall.strip() or overall != overall.strip() or "," in overall:
                raise ExportError(f"{where}/runs/{n}: overall {overall!r} is not a plain non-empty string")
            rec_name = f"wp4-{phase}/{rec['file']}"
            record = _json(_checked(adapted_dir / rec["file"], rec["sha256"]), rec_name)
            _expect(record, rec_name, ("run_id",), run_id)
            _expect(record, rec_name, ("selection", "execution_index"), index)
            _expect(record, rec_name, ("executions", index, "evidence_dir"), evidence)
            status = _get(record, rec_name, "status")
            if status not in VERDICTS:
                raise ExportError(f"{rec_name}: status {status!r} is not one of {VERDICTS}")
            _expect(res, f"{where}/runs/{n}", ("adjudication", "verify_v3", "run_status"), status)
            rows.append({
                "phase": phase, "run_id": run_id, "round": rnd, "attempt": rec["attempt"], "experiment": experiment,
                "exec_index": index, "overall": overall, "selected_json": f"wp4-{phase}/{directory}/runs/{n}",
                "selected_json_sha256": sha, "verify_v3_status": status, "record_sha256": rec["sha256"],
            })
    digest = _sha256("".join(digest_lines).encode())
    if digest != RUN_MANIFESTS_DIGEST[phase]:
        raise ExportError(f"wp4-{phase}: the run_manifest.json files are not the pinned ones (digest {digest})")
    if len(rows) != len(records):
        raise ExportError(f"wp4-{phase}: {len(rows)} selected results for {len(records)} counted launches")
    excl = [{"phase": phase, "run_id": x["run_id"], "round": x["round"], "attempt": x["attempt"],
             "status": x["status"], "exclusion": x["exclusion"]} for x in excluded]
    pins = {"runs_sha256sums": RUNS_SHA256SUMS[phase], "adapted_manifest_sha256": ADAPTED_MANIFEST_SHA256[phase],
            "run_manifests_digest": digest}
    return rows, excl, pins


def _csv(fields: tuple[str, ...], rows: list[dict]) -> bytes:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode("utf-8")


def _order(row: dict) -> tuple:
    return PHASES.index(row["phase"]), row["run_id"], row["round"], row["attempt"]


def collect(scored: Path, adapted: Path) -> tuple[bytes, bytes, dict]:
    """The two CSV files (bytes) and the MANIFEST extra fields."""
    rows, excluded, extra = [], [], {}
    for phase in PHASES:
        r, x, pins = collect_phase(scored, adapted, phase)
        rows += r
        excluded += x
        extra.update({f"{k}_{phase}": v for k, v in pins.items()})
    extra.update({
        "scoring_contract_sha256": SCORING_CONTRACT_SHA256, "eval_v4_version": EVAL_V4_VERSION,
        "eval_v4_source_sha256": EVAL_V4_SOURCE_SHA256, "converter_commit": CONVERTER_COMMIT,
        "converter_source_sha256": CONVERTER_SOURCE_SHA256, "converter_reviewed": CONVERTER_REVIEWED,
        "score_role": SCORE_ROLE,
    })
    return _csv(LAUNCH_FIELDS, sorted(rows, key=_order)), _csv(EXCLUDED_FIELDS, sorted(excluded, key=_order)), extra


def collect_dev(dev: Path) -> tuple[bytes, dict]:
    """``dev_v1_0_overall.csv`` (bytes) for ``NAMED_RUN_IDS`` from the v1.0 dev run, and its MANIFEST fields."""
    manifest = _json(_checked(dev / DEV_MANIFEST_FILE, DEV_RUN_MANIFEST_SHA256), "dev run_manifest.json")
    for path, want in ((("eval_v4_version",), DEV_EVAL_V4_VERSION),
                       (("eval_v4_source_sha256",), DEV_EVAL_V4_SOURCE_SHA256), (("devset",), True),
                       (("csv", DEV_RUNS_FILE), DEV_RUNS_CSV_SHA256)):
        _expect(manifest, "dev run_manifest.json", path, want)
    raw = _checked(dev / DEV_RUNS_FILE, DEV_RUNS_CSV_SHA256)
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8")))
    missing = [f for f in DEV_FIELDS if f not in (reader.fieldnames or ())]
    if missing:
        raise ExportError(f"dev {DEV_RUNS_FILE}: no column {missing}")
    by_run: dict[str, list[dict]] = defaultdict(list)
    for row in reader:
        by_run[row["run_id"]].append(row)
    chosen: dict[str, dict] = {}
    for run_id, rows in by_run.items():
        rows_ = [r for r in rows if r["role"] in DEV_SCORED_ROLES] or [r for r in rows if r["role"] == "gen0"]
        if len(rows_) != 1:
            raise ExportError(f"dev {DEV_RUNS_FILE}: run {run_id} has {len(rows_)} scored rows (selected or final, "
                              "else gen0), not one")
        chosen[run_id] = rows_[0]
    out = []
    for run_id in sorted(NAMED_RUN_IDS):
        if run_id not in chosen:
            raise ExportError(f"dev {DEV_RUNS_FILE}: no row for the named run {run_id}")
        row = chosen[run_id]
        if not row["overall"] or not row["exec_index"].isdigit():
            raise ExportError(f"dev {DEV_RUNS_FILE}: run {run_id}: overall {row['overall']!r}, exec_index "
                              f"{row['exec_index']!r}")
        out.append({f: row[f] for f in DEV_FIELDS})
    extra = {"source_sha256": DEV_RUNS_CSV_SHA256, "source_run_manifest_sha256": DEV_RUN_MANIFEST_SHA256,
             "eval_v4_version": DEV_EVAL_V4_VERSION, "eval_v4_source_sha256": DEV_EVAL_V4_SOURCE_SHA256,
             "row_rule": "WP10 section 3.2: role selected or final, else gen0; exactly one per run",
             "run_ids": "the 12 named candidates of A18 item 3 (7 flipped before the fix, 5 car R184)"}
    return _csv(DEV_FIELDS, out), extra


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--scored", type=Path, default=SCORED_DEFAULT)
    parser.add_argument("--adapted", type=Path, default=ADAPTED_DEFAULT)
    parser.add_argument("--dev", type=Path, default=DEV_DEFAULT)
    args = parser.parse_args(argv)
    try:
        launches, excluded, extra = collect(args.scored, args.adapted)
        dev, dev_extra = collect_dev(args.dev)
    except (ExportError, OSError, ValueError) as error:
        print(f"export_wp4_eval_v4: {error}", file=sys.stderr)
        return 1
    manifest = args.root / "data/MANIFEST.json"
    out = args.root / OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    for name, data in ((LAUNCHES_NAME, launches), (EXCLUDED_NAME, excluded)):
        (out / name).write_bytes(data)
        add_entry(manifest, out / name, repo=REPO_SLUG, ref=REF,
                  original_path=f"{args.scored} and {args.adapted}, wp4-before and wp4-after",
                  extra=extra)
    (out / DEV_NAME).write_bytes(dev)
    add_entry(manifest, out / DEV_NAME, repo=REPO_SLUG,
              ref="eval_v4 1.0.0 dev run (archive reference of A18 item 3; controller ruling)",
              original_path=str(args.dev / DEV_RUNS_FILE), extra=dev_extra)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
