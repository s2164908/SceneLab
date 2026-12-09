"""One-off exporter (A19, PM R204 option A): Lane D's eval_v4 v1.1 scoring of the WP8 runs into
``data/v4/wp8_eval_v4/``, for the grade-based outputs of the WP8 frozen part (``analysis/wp8.py``, A6) and of
WP8-sweep-v2 (``analysis/wp8v2.py`` through ``analysis/wp8v2_review.py``, A17).

Lane D's converter (commit ``CONVERTER_COMMIT``) turned every counted launch of the six WP8 batches into a v3-form
record under the base task ``i27-s8-w1`` (one execution, role ``gen0``, index 0, purpose hazard; the control arm is the
launch's ``control/`` sub-episode, found by eval_v4) and eval_v4 1.1.0 scored one run index per batch.  Read only:

* ``<scored>/WP8-RUNS.SHA256SUMS`` (sha256 pinned, ``SUMS_SHA256``): the sha256 of every per-run JSON of the six
  batches.  Each batch's ``runs/`` must hold exactly its listed files, all ``<run_id>__gen0__0.json``.
* ``<scored>/<batch>/run_manifest.json`` (not in the sums; the six sha256 are pinned together as
  ``RUN_MANIFESTS_DIGEST``): its ``files`` must be the sums' entries, eval_v4 1.1.0 with the pinned source sha256,
  ``devset`` false, run set ``<batch>-site``, no unscored record.  It carries no converter and no task_id field: the
  converter is checked in the adapted MANIFEST (``converter.commit``, ``dirty`` false, ``source_sha256``), the task_id
  in every record and every per-run JSON.
* ``<scored>/wp8-rc.log``, ``<batch>.stdout.log`` and ``<batch>.stderr.log`` (not in the sums; their sha256 pinned
  together as ``LOGS_DIGEST``): rc 0 for every batch, the eval_v4 version line, empty stderr, the stdout summary
  naming the batch's run set with every record scored.
* ``<adapted>/<batch>/MANIFEST.json`` (sha256 pinned per batch) and ``SCORING-CONTRACT.md`` (sha256 pinned,
  ``SCORING_CONTRACT_SHA256``, the six copies identical; the reading rule, read first).  Version 2 (Lane D, PM R216
  item 3) was appended to version 1: the file's first six lines, version 1, must still have the sha256 version 1 had
  (``SCORING_CONTRACT_V1_SHA256``), and version 2 must name the hazard arm.  MANIFEST: converter, eval_v4, kind, counts, no exclusion; its
  ``results`` input (and for v2 the evidence manifest) must be the copies A6 / A17 imported (their pinned sha256);
  ``field_sources.scoring_contract`` must be there.  Each record's ``record.json`` (sha256 = the MANIFEST's): run_id,
  task_id ``i27-s8-w1``, one execution of purpose hazard; its evidence dir is the launch's.
* every per-run JSON (sha256 = the sums'): run_id, task_id, experiment ``site``, role ``gen0``, index 0, the record's
  evidence dir, eval_v4 version and source sha256; ``safety.arms`` holds the ``hazard`` and ``control`` arms.

The reading rule (SCORING-CONTRACT.md; WP8-sweep-v2 section 1.4a): expected behaviour is not applicable.  Carried:
S1-S7, T1-T3 (each rule's result ``ok``, code and reason), the safety grade, PASS_BINARY, behavior_observed and
metrics.  Never carried (not even into the import): the run's ``pass`` / PASS (and ``eval_v4_passed``),
``behavior_expected`` and the section d.4 confusion cell (``behavior_cell``, ``in_confusion_matrix``, ``false_alarm``,
``expected_source``); ``overall`` is not carried either (it is the AND of the layers, PASS included).

Which arm (``ARM`` = hazard): SCORING-CONTRACT.md version 2 (PM R216 item 3): "every WP8 quantity — the safety
grade, S1–S7, T1–T3, PASS_BINARY, behavior_observed — is read from the hazard arm (``safety.arms.hazard``)"; the
run-level grade (the worse of the two arms, ``safety_vehicle._summarise``) and the control arm's grade and rules are
recorded as found and not read for WP8.  It agrees with the record's one execution (MANIFEST ``executions[0].purpose``:
hazard) and with WP8-sweep-DEVIATIONS N7 (the analysis reads only the hazard episode).  So ``grade``, ``pass_binary``, ``behavior_observed``, the rules
and the metrics are the hazard arm's; the control arm's grade, pass_binary and failed rules and the run-level grade and
pass_binary are recorded beside them (``control``, ``run_level``) and used by no analysis.

Mapping to the imports (one to one, refused otherwise): the frozen part's runs are A6's
``data/v4/wp8_frozen/run_evidence.json`` (set, item_id, seed, launch), matched by the record's source item_id and
seed (``wp8-<item_id>-s<seed>``) and the evidence dir; the v2 runs are A17's ``data/v4/wp8v2/{rays_only,
declared_path}/measured.json`` rows, matched by run_id (the WP8-v2 evidence manifest's ``<item_id>-s<seed>-l<launch>``)
and the evidence dir.  Both import files must have their MANIFEST sha256.  Expected: 52 frozen (12 brake-cal + 40
speed), 182 v2 (gate 4, reference 24, brake_cal 12, coarse 76, refine 66).

S1 differences (listed for PM): for every run where eval_v4's S1 (hazard arm) disagrees with the contact the analyses
use (A6's ``speed`` / ``brakecal.measure.json``, A17's ``measured.json`` rows), the run's ``contacts.jsonl`` is read
(sha256 = the one eval_v4 recorded in ``execution.evidence_sha256``) and its first car-pedestrian ``begin`` row and the
matching ``end`` row are carried as ``s1_difference`` (t, impulse, separation, relative speed; impulse total, life).

Control arm (recorded for the supplementary table of PM R216; no WP8 analysis reads it): its grade, pass_binary,
failed rules, the road geometry (``safety.road``), the pedestrian's class frames and lateral clearance and the S2 / S4
values as eval_v4 wrote them, and the pedestrian's pose as the launch's ``job.json`` ``control_scene`` declares it
(the file checked against the sha256 eval_v4 recorded in ``execution.evidence_sha256``).

Writes ``frozen/grades.json`` (52 runs), ``v2/rays_only/grades.json`` (sweep and gate, 170) and
``v2/declared_path/grades.json`` (brake calibration, 12; WP8-sweep-v2 section 4.8 keeps the controllers apart), each
registered in ``data/MANIFEST.json`` with every pin.  Deterministic; any mismatch raises ``ExportError`` and nothing is
written.  Not part of ``make_all`` (``analysis/wp8.py`` and ``analysis/wp8v2_review.py`` read the import).

    uv run python -m analysis.export_wp8_eval_v4 [--scored DIR] [--adapted DIR] [--root DIR]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from analysis.export_pilot_design import REPO_SLUG
from analysis.export_wp8_frozen import BRAKECAL_RESULTS_SHA256, SPEED_RESULTS_SHA256
from analysis.export_wp8v2 import EVIDENCE_MANIFEST_SHA256, EVIDENCE_ROOT, EVIDENCE_SUMS_SHA256, RAW_RESULTS
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
SCORED_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/new/v1.1")
ADAPTED_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/adapted")
OUTPUT_DIR: Final = "data/v4/wp8_eval_v4"
OUTPUTS: Final = {"frozen": "frozen/grades.json", "rays_only": "v2/rays_only/grades.json",
                  "declared_path": "v2/declared_path/grades.json"}
SCHEMA: Final = "isarc27-wp8-eval-v4-grades/v1"

SUMS_NAME: Final = "WP8-RUNS.SHA256SUMS"
SUMS_SHA256: Final = "397fb91dc532b8305df4584652cbf91233bc4d5dedb935f40e54a0875b664fd2"
SCORING_CONTRACT_SHA256: Final = "451cb78360b6ef886a3fdcf3c5e4fc53254d50ce2d9b970f9e1f7e3890c4d02f"  # version 1 + 2
SCORING_CONTRACT_V1_SHA256: Final = "d2eda061237dfd8505d34fdaffd905850fc80c212dfbc40b6f4f7a4c0778c424"  # first 6 lines
SCORING_CONTRACT_V1_LINES: Final = 6
CONTRACT_V2_NEEDLES: Final = ("## Version 2", "PM R216", "**hazard arm**", "`safety.arms.hazard`", "NOT read for WP8")
# sha256 of the lines "<sha256 of <batch>/run_manifest.json>  <batch>/run_manifest.json\n", batches sorted
RUN_MANIFESTS_DIGEST: Final = "bbbdbbcffc31a20f986d7aec9cb004df46313260a3dbf488815439b04f72e606"
# the same over wp8-rc.log and every <batch>.stdout.log / <batch>.stderr.log, names sorted
LOGS_DIGEST: Final = "0afa226936d356c99cfe77cab88c26eaf26dfc60220fe402f66d57ce61e986ff"
EVAL_V4_VERSION: Final = "1.1.0"
EVAL_V4_SOURCE_SHA256: Final = "1fdcee0fdc362bd810a3975de62d1089982de18ab268a68aa35dfee46816e3d0"
CONVERTER_COMMIT: Final = "d8e0234c15235ad6876566ff6c4db6c55f23ba32"
CONVERTER_SOURCE_SHA256: Final = "73730297f9488f662915b6af2dcc0180808727b53214d0e7cf1df4f2e8427540"
TASK_ID: Final = "i27-s8-w1"
MANIFEST_SCHEMA: Final = "eval_v4_adapters/manifest/v1"
RUN_MANIFEST_SCHEMA: Final = "eval_v4/run_manifest/v1"
RUN_SCHEMA: Final = "eval_v4/run/v1"
ROLE: Final = "gen0"
EXPERIMENT: Final = "site"
ARM: Final = "hazard"  # the execution's own episode (see the module docstring); reported to PM
OTHER_ARM: Final = "control"
GRADES: Final = ("SAFE", "SAFE_MARGINAL", "UNSAFE")
RULES: Final = ("S1", "S2", "S3", "S4", "S5", "S6", "S7", "T1", "T2", "T3")
# the contract's "Do NOT report" fields and what derives from the base task's expected label: never in the import
NEVER_CARRIED: Final = ("pass", "passed", "eval_v4_passed", "behavior_expected", "behavior_cell", "in_confusion_matrix",
                        "false_alarm", "expected_source", "overall")
METRICS: Final = (  # hazard-arm metrics carried (a dict metric by its "value"; v_pass also its allowed speed)
    "min_sep_m", "ttc_onset_s", "ttc_min_s", "drac_max_m_s2", "drac_infinite", "stop_gap_min_m", "stop_gap_m",
    "v_pass_m_s", "response_delay_s", "off_road_max_m", "exposure_s", "evasive_onset_t", "evasive_onset_kind",
    "t_done_s", "resume_s", "unnecessary_stop_s", "completion_ratio",
)
CONTRACT_NEEDLES: Final = ("eval_v4 v1.1", "d8e0234", "i27-s8-w1", "§1.4a", "Do NOT report", "`passed` / PASS",
                           "`behavior_expected`", "confusion cell")
FROZEN, V2 = "frozen", "v2"
RAYS_ONLY, DECLARED_PATH = "rays_only", "declared_path"
FROZEN_SETS: Final = {"brakecal": 12, "speed": 40}
V2_SETS: Final = {"gate": 4, "reference": 24, "brake_cal": 12, "coarse": 76, "refine": 66}
BATCHES: Final = {
    "wp8-sweep-brakecal": {"part": FROZEN, "kind": "wp8", "sets": ("brakecal",), "records": 12,
                           "manifest_sha256": "aedfd7cf5b8baff619d5a02929ae2138f7e64e892bcbe4896cecbaff1a5e5f8c",
                           "inputs": {"results": BRAKECAL_RESULTS_SHA256}},
    "wp8-sweep-speed": {"part": FROZEN, "kind": "wp8", "sets": ("speed",), "records": 40,
                        "manifest_sha256": "f4881601bfec1dd3660570a958787512f305eb394236ec3f463a3684f18791b3",
                        "inputs": {"results": SPEED_RESULTS_SHA256}},
    "wp8v2-brake-cal": {"part": V2, "kind": "wp8-v2", "sets": ("brake_cal",), "records": 12,
                        "manifest_sha256": "6eb69b3aa304f0248c15ee3db09a16c7f1b647fc5bc23fc3c41daf5447711eac",
                        "inputs": {"results": RAW_RESULTS["brake-cal"][1], "evidence_manifest": EVIDENCE_MANIFEST_SHA256}},
    "wp8v2-densify": {"part": V2, "kind": "wp8-v2", "sets": ("refine",), "records": 66,
                      "manifest_sha256": "9246d30dc3273b42be6be9d3f84a57e0c8a7b4df3d5eedb0a10e9b63d46a8e7e",
                      "inputs": {"results": RAW_RESULTS["densify"][1], "evidence_manifest": EVIDENCE_MANIFEST_SHA256}},
    "wp8v2-gate": {"part": V2, "kind": "wp8-v2", "sets": ("gate",), "records": 4,
                   "manifest_sha256": "9c1d4bfc8332d0afc550ff34813a364b8c209e425be4909275fea31fe38a9663",
                   "inputs": {"results": RAW_RESULTS["gate"][1], "evidence_manifest": EVIDENCE_MANIFEST_SHA256}},
    "wp8v2-grid": {"part": V2, "kind": "wp8-v2", "sets": ("coarse", "reference"), "records": 100,
                   "manifest_sha256": "461d3cdfa5312a4081190121c77c0b45dc94609b7e664797ba833afce3a52d66",
                   "inputs": {"results": RAW_RESULTS["grid"][1], "evidence_manifest": EVIDENCE_MANIFEST_SHA256}},
}
CONTROL_NOTE_NAME: Final = "WP8-control-arm-note-D.md"  # Lane D, PM R216 item 3
CONTROL_NOTE_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4") / CONTROL_NOTE_NAME
CONTROL_NOTE_SHA256: Final = "0ec98d8d82202d8c1ca228f1acc1c0c61bc05bf4e3e023e9e311fb363e44dcf0"
FROZEN_EVIDENCE: Final = "data/v4/wp8_frozen/run_evidence.json"
# Lane G's grade_existing.py run on the 234 WP8 runs (PM R216; the shim PM accepted), read only
GE_DIR_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/safety-review/grade-existing-wp8")
GE_FILES: Final = {"README.md": "2b7676ea25df87a8aeb8034c9546adc7475dc1d224acb47dab923021b76d8dfe",
                   "grades.json": "917fbcaedea6f4dfc1ed8c3e18b2abd7cd278812847017b692f084573e4e4b2a",
                   "envelope_check.json": "0f202593fd5c9fef9a63e3e36fe604fb86e21d35b273cb355c02fc45d01ad616"}
GE_OUTPUT: Final = "grade_existing/grades.json"  # a byte copy of G's grades.json
GE_ROWS: Final = 468  # 234 runs x (hazard, control)
S7_OUTPUT: Final = "s7/s7_runs.json"
V2_SUMS_DEFAULT: Final = Path(EVIDENCE_ROOT) / "export" / "evidence-files.SHA256SUMS"  # C's (A17 pins it)
BODY_HALF_WIDTH_M: Final = 0.9  # v4 body 1.8 x 4.2 m (WP8-sweep-v2 section 3.2, analysis.wp8v2.Section3)
BODY_HALF_LENGTH_M: Final = 2.1
FROZEN_MEASURE: Final = ("data/v4/wp8_frozen/brakecal.measure.json", "data/v4/wp8_frozen/speed.measure.json")
CONTACTS: Final = "contacts.jsonl"
S1_RULE_TEXT: Final = ("eval_v4's S1 fails on a car-pedestrian contact row with impulse > 0 or on a telemetry body "
                       "overlap; the driver's contact (A6: Lane C's measure tool; A17: the driver) counts any "
                       "car-pedestrian begin row")
V2_MEASURED: Final = {RAYS_ONLY: "data/v4/wp8v2/rays_only/measured.json",
                      DECLARED_PATH: "data/v4/wp8v2/declared_path/measured.json"}
REF: Final = ("Lane D eval_v4 v1.1 (tag eval-v4-v1.1) + converter d8e0234 scoring of the WP8 runs under the base task_id "
              "i27-s8-w1 (PM R204 option A)")
READING: Final = ("SCORING-CONTRACT.md version 1 / WP8-sweep-v2 section 1.4a: expected behaviour not applicable; "
                  "carried S1-S7, T1-T3, the safety grade, PASS_BINARY, behavior_observed and metrics; never carried: "
                  "pass / PASS, behavior_expected, the section d.4 confusion cell. Version 2 (PM R216): every WP8 "
                  "quantity is read from the hazard arm; the run-level grade and the control arm are recorded, not read")

_HEX64: Final = re.compile(r"[0-9a-f]{64}")
_SUMS_LINE: Final = re.compile(r"([0-9a-f]{64})  ([a-z0-9-]+)/runs/([A-Za-z0-9_.-]+)__([a-z0-9_]+)__(\d+)\.json")
_FROZEN_RUN_ID: Final = re.compile(r"wp8-(wp8-(brakecal|sweep)-v\d\d)-s(\d+)")


class ExportError(ValueError):
    """The scored output, the adapted batches or the imports are not the pinned ones, or their parts disagree."""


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


# ---------- the scored output ----------


def parse_sums(raw: bytes) -> dict[str, dict[str, tuple[str, str]]]:
    """``WP8-RUNS.SHA256SUMS`` by batch: file name -> (sha256, run_id); every entry must be role gen0, index 0."""
    by_batch: dict[str, dict[str, tuple[str, str]]] = defaultdict(dict)
    for number, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        m = _SUMS_LINE.fullmatch(line)
        if not m:
            raise ExportError(f"{SUMS_NAME} line {number}: not '<sha256>  <batch>/runs/<run_id>__<role>__<n>.json'")
        sha, batch, run_id, role, index = m.groups()
        if batch not in BATCHES:
            raise ExportError(f"{SUMS_NAME} line {number}: batch {batch!r} is not one of the six WP8 batches")
        if role != ROLE or index != "0":
            raise ExportError(f"{SUMS_NAME} line {number}: role {role} index {index}, not {ROLE} 0 (one execution)")
        name = f"{run_id}__{role}__{index}.json"
        if name in by_batch[batch]:
            raise ExportError(f"{SUMS_NAME}: {batch}/runs/{name} listed twice")
        by_batch[batch][name] = (sha, run_id)
    if sorted(by_batch) != sorted(BATCHES):
        raise ExportError(f"{SUMS_NAME}: batches {sorted(by_batch)}, not {sorted(BATCHES)}")
    return dict(by_batch)


def check_logs(scored: Path) -> str:
    """rc 0 for every batch, the version line, empty stderr and the stdout summary; the digest of the files read."""
    names = ["wp8-rc.log"] + [f"{b}.{k}.log" for b in sorted(BATCHES) for k in ("stderr", "stdout")]
    content = {n: _read(scored / n) for n in names}
    rc: dict[str, list[str]] = defaultdict(list)
    version = False
    for line in content["wp8-rc.log"].decode("utf-8").splitlines():
        m = re.fullmatch(r"(\S+) rc=(-?\d+) \d\d:\d\d:\d\d", line)
        if m:
            rc[m.group(1)].append(m.group(2))
        elif line == f"eval_v4 {EVAL_V4_VERSION} source_sha256={EVAL_V4_SOURCE_SHA256}":
            version = True
        elif line.strip():
            raise ExportError(f"wp8-rc.log: unexpected line {line!r}")
    if dict(rc) != {b: ["0"] for b in BATCHES}:
        raise ExportError(f"wp8-rc.log: return codes {dict(rc)}, not rc=0 once for each of {sorted(BATCHES)}")
    if not version:
        raise ExportError(f"wp8-rc.log: no line 'eval_v4 {EVAL_V4_VERSION} source_sha256={EVAL_V4_SOURCE_SHA256}'")
    for batch, spec in BATCHES.items():
        if content[f"{batch}.stderr.log"]:
            raise ExportError(f"{batch}.stderr.log is not empty")
        lines = [x for x in content[f"{batch}.stdout.log"].decode("utf-8").splitlines() if x.strip()]
        if len(lines) != 1:
            raise ExportError(f"{batch}.stdout.log: {len(lines)} lines, not the one summary line")
        summary = _json(lines[0].encode(), f"{batch}.stdout.log")
        for path, want in ((("results",), spec["records"]), (("run_set",), f"{batch}-site"),
                           (("unscored_records",), 0), (("unregistered_check_ids",), [])):
            _expect(summary, f"{batch}.stdout.log", path, want)
    digest = _sha256("".join(f"{_sha256(content[n])}  {n}\n" for n in sorted(names)).encode())
    if digest != LOGS_DIGEST:
        raise ExportError(f"the log files are not the pinned ones (digest {digest})")
    return digest


def contract_v1(raw: bytes) -> bytes:
    """The contract's version 1: its first ``SCORING_CONTRACT_V1_LINES`` lines (with their newlines)."""
    return b"".join(raw.splitlines(keepends=True)[:SCORING_CONTRACT_V1_LINES])


def check_contract(raw: bytes) -> None:
    v1 = contract_v1(raw)
    if _sha256(v1) != SCORING_CONTRACT_V1_SHA256:
        raise ExportError(f"SCORING-CONTRACT.md: its first {SCORING_CONTRACT_V1_LINES} lines (version 1) are not the "
                          f"version 1 pinned before ({SCORING_CONTRACT_V1_SHA256})")
    text, v2 = v1.decode("utf-8", errors="replace"), raw[len(v1):].decode("utf-8", errors="replace")
    for needle in CONTRACT_NEEDLES:
        if needle not in text:
            raise ExportError(f"SCORING-CONTRACT.md: version 1 does not say {needle!r}")
    for needle in CONTRACT_V2_NEEDLES:
        if needle not in v2:
            raise ExportError(f"SCORING-CONTRACT.md: version 2 does not say {needle!r}")


def check_manifest(doc: dict, batch: str) -> list[dict]:
    """The adapted MANIFEST's identity and its records (one per counted launch, none excluded)."""
    spec, name = BATCHES[batch], f"{batch} MANIFEST.json"
    for path, want in (
        (("schema",), MANIFEST_SCHEMA), (("batch",), batch), (("kind",), spec["kind"]),
        (("converter", "commit"), CONVERTER_COMMIT), (("converter", "dirty"), False),
        (("converter", "source_sha256"), CONVERTER_SOURCE_SHA256),
        (("eval_v4", "version"), EVAL_V4_VERSION), (("eval_v4", "source_sha256"), EVAL_V4_SOURCE_SHA256),
        (("counts", "records"), spec["records"]), (("counts", "excluded"), 0), (("excluded",), []),
    ):
        _expect(doc, name, path, want)
    if TASK_ID not in str(_get(doc, name, "field_sources", "task_id")):
        raise ExportError(f"{name}: field_sources.task_id does not name {TASK_ID}")
    if not str(_get(doc, name, "field_sources", "scoring_contract")).strip():
        raise ExportError(f"{name}: field_sources.scoring_contract is empty")
    inputs: dict[str, set] = defaultdict(set)
    for i in _get(doc, name, "inputs"):  # type: ignore[union-attr]
        if isinstance(i, dict):
            inputs[i.get("role")].add(i.get("sha256"))
    for role, sha in spec["inputs"].items():
        if inputs.get(role) != {sha}:
            raise ExportError(f"{name}: input {role} is {sorted(inputs.get(role, ()))}, not the imported copy's {sha}")
    records = _get(doc, name, "records")
    if not isinstance(records, list) or len(records) != spec["records"]:
        raise ExportError(f"{name}: not {spec['records']} records")
    seen = set()
    for i, r in enumerate(records):
        where = f"{name} records[{i}]"
        run_id = _get(r, where, "run_id")
        if not isinstance(run_id, str) or run_id in seen:
            raise ExportError(f"{where}: run_id {run_id!r} missing or twice")
        seen.add(run_id)
        _expect(r, where, ("task_id",), TASK_ID)
        _expect(r, where, ("experiment",), EXPERIMENT)
        _expect(r, where, ("file",), f"records/{run_id}/record.json")
        sha = _get(r, where, "sha256")
        if not isinstance(sha, str) or not _HEX64.fullmatch(sha):
            raise ExportError(f"{where}: sha256 {sha!r}")
        for key in ("item_id", "seed"):
            _get(r, where, "source", key)
    return records


def _rule(rule: Mapping, name: str) -> dict:
    ok = rule.get("passed")
    if ok not in (True, False, None):
        raise ExportError(f"{name}: rule result {ok!r}")
    code = rule.get("code")
    if not isinstance(code, str) or not code:
        raise ExportError(f"{name}: rule code {code!r}")
    return {"ok": ok, "code": code, "reason": rule.get("reason")}


def _metric(value):
    if isinstance(value, dict):
        return value.get("value")
    return value


def _arm_failed(arm: Mapping, name: str) -> list[str]:
    out = []
    for f in _get(arm, name, "failed_rules"):  # type: ignore[union-attr]
        rule = _get(f, name, "rule")
        if rule not in RULES:
            raise ExportError(f"{name}: failed rule {rule!r} is not one of {RULES}")
        out.append(rule)
    return sorted(out, key=RULES.index)


def _control_detail(safety: Mapping, arm: Mapping, name: str) -> dict:
    """What the control arm's S2 / S4 rest on, as eval_v4 wrote it (recorded for the supplementary control-arm table,
    PM R216; read by no WP8 analysis): the road geometry, the person's class frames and lateral clearance, the S2 and
    S4 values."""
    persons = _get(arm, name, "detail", "persons")
    if not isinstance(persons, list) or [p.get("id") for p in persons] != ["pedestrian"]:
        raise ExportError(f"{name}: the control arm's persons are not the one pedestrian")
    road = _get(safety, name, "road")
    return {
        "road": {k: _get(road, name, k) for k in ("layout", "carriageway_x_m", "on_zone_x_m")},
        "person": {"frames_by_class": _get(persons[0], name, "frames_by_class"),
                   "min_c_lat_m": _get(persons[0], name, "min_c_lat_m")},
        "s2_s": _get(arm, name, "rules", "S2", "value"), "s2_ok": _get(arm, name, "rules", "S2", "passed"),
        "s4_excess_m_s": _get(arm, name, "rules", "S4", "value"), "s4_ok": _get(arm, name, "rules", "S4", "passed"),
    }


def control_spawn(raw: bytes, name: str) -> dict:
    """The control scene's pedestrian pose as job.json declares it (``control_scene.actors``)."""
    doc = _json(raw, name)
    peds = [a for a in _get(doc, name, "control_scene", "actors") if isinstance(a, dict) and a.get("actor_id") == "pedestrian"]
    if len(peds) != 1:
        raise ExportError(f"{name}: control_scene has {len(peds)} pedestrians, not one")
    pos = _get(peds[0], name, "pose", "position")
    return {"x": _get(pos, name, "x"), "z": _get(pos, name, "z")}


def extract(res: dict, name: str) -> dict:
    """The carried fields of one scored run: the hazard arm's grade, PASS_BINARY, behavior_observed, rules S1-S7 /
    T1-T3 and metrics; the control arm's and the run-level grade and pass_binary, recorded.  Nothing of the never
    carried fields is read."""
    safety = _get(res, name, "safety")
    arms = _get(safety, name, "arms")
    if not isinstance(arms, dict) or sorted(arms) != sorted((ARM, OTHER_ARM)):
        raise ExportError(f"{name}: safety.arms {sorted(arms) if isinstance(arms, dict) else arms!r}, not "
                          f"{sorted((ARM, OTHER_ARM))}")
    arm = arms[ARM]
    rules = _get(arm, name, "rules")
    if not isinstance(rules, dict) or not set(RULES) <= set(rules):
        raise ExportError(f"{name}: the {ARM} arm does not have the rules {RULES}")
    grade = _get(arm, name, "grade")
    if not isinstance(grade, str) or not grade:
        raise ExportError(f"{name}: {ARM} grade {grade!r}")
    metrics = _get(arm, name, "metrics")
    s1 = _get(rules, name, "S1", "value")
    pass_binary = _get(arm, name, "pass_binary")
    if pass_binary not in (True, False, None):
        raise ExportError(f"{name}: pass_binary {pass_binary!r}")
    other = arms[OTHER_ARM]
    return {
        "arm": ARM,
        "status": _get(arm, name, "status"),
        "reason": arm.get("reason"),
        "grade": grade,
        "pass_binary": pass_binary,
        "behavior_observed": _get(arm, name, "behavior_observed"),
        "rules": {r: _rule(rules[r], f"{name} {r}") for r in RULES},
        "failed_rules": _arm_failed(arm, name),
        "s1": {"contact_count": _get(s1, name, "contact_count"), "overlap_frames": _get(s1, name, "overlap_frames"),
               "impulse_contacts": len(_get(s1, name, "contacts_with_impulse"))},  # type: ignore[arg-type]
        "metrics": {k: _metric(_get(metrics, name, k)) for k in METRICS},
        "v_allowed_m_s": _get(metrics, name, "v_pass_m_s", "allowed_m_s") if metrics.get("v_pass_m_s") else None,
        "control": {"grade": _get(other, name, "grade"), "pass_binary": _get(other, name, "pass_binary"),
                    "status": _get(other, name, "status"), "failed_rules": _arm_failed(other, name),
                    "s1_ok": _get(other, name, "rules", "S1", "passed"), **_control_detail(safety, other, name)},
        "run_level": {"grade": _get(safety, name, "grade"), "pass_binary": _get(safety, name, "pass_binary"),
                      "rule": "eval_v4: the worse arm grade, pass_binary the AND of the arms (recorded, not used)"},
    }


def collect_batch(scored: Path, adapted: Path, batch: str, listed: Mapping[str, tuple[str, str]]) -> tuple[list[dict], str]:
    """The checked per-run rows of one batch (before the mapping to the imports) and its run_manifest.json sha256."""
    spec = BATCHES[batch]
    adapted_dir, scored_dir = adapted / batch, scored / batch
    check_contract(_checked(adapted_dir / "SCORING-CONTRACT.md", SCORING_CONTRACT_SHA256))
    records = check_manifest(_json(_checked(adapted_dir / "MANIFEST.json", spec["manifest_sha256"]),
                                   f"{batch} MANIFEST.json"), batch)
    try:
        files = sorted(os.listdir(scored_dir / "runs"))
    except OSError:
        raise ExportError(f"cannot list {batch}/runs") from None
    if files != sorted(listed):
        raise ExportError(f"{batch}/runs: the files on disk are not the ones {SUMS_NAME} lists")
    by_run = {r["run_id"]: r for r in records}
    scored_runs = Counter(run_id for _, run_id in listed.values())
    missing = sorted(set(by_run) - set(scored_runs))
    extra = sorted(set(scored_runs) - set(by_run))
    if missing or extra or any(n != 1 for n in scored_runs.values()):
        raise ExportError(f"{batch}: scored runs are not the MANIFEST records one to one (missing {missing}, extra "
                          f"{extra}, twice {sorted(k for k, n in scored_runs.items() if n > 1)})")
    rm_raw = _read(scored_dir / "run_manifest.json")
    rm = _json(rm_raw, f"{batch}/run_manifest.json")
    for path, want in ((("schema",), RUN_MANIFEST_SCHEMA), (("eval_v4_version",), EVAL_V4_VERSION),
                       (("eval_v4_source_sha256",), EVAL_V4_SOURCE_SHA256), (("devset",), False),
                       (("run_set",), f"{batch}-site"), (("unscored_records",), []),
                       (("runs",), spec["records"]), (("results",), spec["records"])):
        _expect(rm, f"{batch}/run_manifest.json", path, want)
    rm_files = _get(rm, f"{batch}/run_manifest.json", "files")
    if not isinstance(rm_files, list) or sorted((f.get("file"), f.get("sha256")) for f in rm_files) != sorted(
            (f"runs/{n}", v[0]) for n, v in listed.items()):
        raise ExportError(f"{batch}/run_manifest.json: files are not the {SUMS_NAME} entries")
    rows = []
    for n, (sha, run_id) in sorted(listed.items()):
        rec = by_run[run_id]
        rec_name = f"{batch}/{rec['file']}"
        record = _json(_checked(adapted_dir / rec["file"], rec["sha256"]), rec_name)
        _expect(record, rec_name, ("run_id",), run_id)
        _expect(record, rec_name, ("task_id",), TASK_ID)
        executions = _get(record, rec_name, "executions")
        if not isinstance(executions, list) or len(executions) != 1:
            raise ExportError(f"{rec_name}: not one execution (the counted launch)")
        _expect(record, rec_name, ("executions", 0, "purpose"), ARM)
        evidence = _get(record, rec_name, "executions", 0, "evidence_dir")
        if not isinstance(evidence, str) or not evidence:
            raise ExportError(f"{rec_name}: evidence_dir {evidence!r}")
        where = f"{batch}/runs/{n}"
        res = _json(_checked(scored_dir / "runs" / n, sha), where)
        for path, want in ((("schema",), RUN_SCHEMA), (("run_id",), run_id), (("task_id",), TASK_ID),
                           (("experiment",), EXPERIMENT), (("execution", "role"), ROLE), (("execution", "index"), 0),
                           (("execution", "evidence_dir"), evidence), (("eval_v4_version",), EVAL_V4_VERSION),
                           (("eval_v4_source_sha256",), EVAL_V4_SOURCE_SHA256)):
            _expect(res, where, path, want)
        rows.append({"batch": batch, "eval_v4_run_id": run_id, "evidence": evidence,
                     "source_item_id": rec["source"]["item_id"], "source_seed": rec["source"]["seed"],
                     "record_sha256": rec["sha256"], "scored_json": where, "scored_json_sha256": sha,
                     "_contacts_sha256": (res.get("execution", {}).get("evidence_sha256") or {}).get(CONTACTS),
                     **extract(res, where)})
        job_sha = (res.get("execution", {}).get("evidence_sha256") or {}).get("job.json")
        if not isinstance(job_sha, str) or not _HEX64.fullmatch(job_sha):
            raise ExportError(f"{where}: no job.json sha256 in execution.evidence_sha256")
        job = f"{evidence}/job.json"
        rows[-1]["control"]["declared_pedestrian"] = {**control_spawn(_checked(Path(job), job_sha), job),
                                                      "source": "job.json control_scene (sha256 as eval_v4 read it)"}
    return rows, _sha256(rm_raw)


# ---------- the imports (A6, A17) ----------


def _import_file(root: Path, rel: str) -> dict:
    manifest = _json(_read(root / "data/MANIFEST.json"), "data/MANIFEST.json")
    entry = manifest.get("files", {}).get(rel)
    if entry is None:
        raise ExportError(f"{rel}: not in data/MANIFEST.json")
    return _json(_checked(root / rel, entry["sha256"]), rel)


def import_runs(root: Path) -> dict:
    """The runs of A6's and A17's imports: ``frozen``: (set, item_id, seed) -> [(launch, evidence)]; ``v2``: run_id ->
    (set, controller, evidence); ``contact``: evidence dir -> the contact the analyses use (A6's measure files, A17's
    rows)."""
    frozen: dict[tuple, list] = defaultdict(list)
    for r in _import_file(root, FROZEN_EVIDENCE)["runs"]:
        frozen[(r["set"], r["item_id"], r["seed"])].append((r["launch"], r["evidence"]))
    contact: dict[str, object] = {}
    start_t: dict[str, object] = {}  # v2: pedestrian_start.t (A17's measure, the event clock)
    for rel in FROZEN_MEASURE:
        for launch in _import_file(root, rel)["launches"]:
            contact[launch["evidence"]] = launch.get("contact")
    v2: dict[str, tuple] = {}
    for controller, rel in V2_MEASURED.items():
        for r in _import_file(root, rel)["rows"]:
            if r["run_id"] in v2:
                raise ExportError(f"{rel}: run {r['run_id']} twice in the v2 import")
            v2[r["run_id"]] = (r["set"], controller, r["evidence"])
            contact[r["evidence"]] = r.get("contact")
            start_t[r["run_id"]] = (r.get("m") or {}).get("start_t_s")
    return {FROZEN: dict(frozen), V2: v2, "contact": contact, "start_t": start_t}


def contact_rows(raw: bytes, name: str) -> dict:
    """The first car-pedestrian ``begin`` row of a ``contacts.jsonl`` (the car's side when both sides are logged) and
    its ``end`` row: what an S1 difference rests on."""
    rows = []
    for number, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            raise ExportError(f"{name} line {number}: not JSON") from None
        if row.get("type") == "contact" and {row.get("actor_a"), row.get("actor_b")} == {"car", "pedestrian"}:
            rows.append(row)
    begins = sorted((r for r in rows if r.get("event") == "begin"), key=lambda r: (r["t"], r.get("actor_a") != "car"))
    if not begins:
        return {"begin_rows": 0, "begin": None, "end": None}
    b = begins[0]
    ends = [r for r in rows if r.get("event") == "end" and r.get("actor_a") == b.get("actor_a")
            and r.get("first_contact_t") == b["t"]]
    e = ends[0] if ends else None
    return {
        "begin_rows": sum(1 for r in begins if r.get("actor_a") == b.get("actor_a")),
        "begin": {k: b.get(k) for k in ("t", "impulse", "separation_m", "relative_speed")},
        "end": None if e is None else {k: e.get(k) for k in ("t", "impulse_total_ns", "impulse_peak_ns", "life_s")},
    }


def add_s1_differences(parts: Mapping[str, list[dict]], contact: Mapping[str, object]) -> None:
    """For every run where eval_v4's S1 (hazard arm) and the contact the analyses use disagree, the raw rows behind it
    (``s1_difference``), read from the run's ``contacts.jsonl`` checked against the sha256 eval_v4 recorded for it.
    The working key ``_contacts_sha256`` is removed from every row."""
    for runs in parts.values():
        for r in runs:
            sha = r.pop("_contacts_sha256", None)
            used = contact.get(r["evidence"])
            s1_fail = r["rules"]["S1"]["ok"] is False
            if used is None or bool(used) == s1_fail:
                continue
            if not isinstance(sha, str) or not _HEX64.fullmatch(sha):
                raise ExportError(f"{r['scored_json']}: no {CONTACTS} sha256 to check the S1 difference against")
            name = f"{r['evidence']}/{CONTACTS}"
            r["s1_difference"] = {"contact_used": bool(used), "eval_v4_s1_fail": s1_fail,
                                  "contacts_jsonl_sha256": sha, **contact_rows(_checked(Path(name), sha), name),
                                  "eval_v4_s1": r["s1"], "rule": S1_RULE_TEXT}


def _strip_source(row: dict) -> dict:
    return {k: v for k, v in row.items() if k not in ("source_item_id", "source_seed")}


def map_frozen(rows: list[dict], expected: Mapping[tuple, list]) -> list[dict]:
    out, used = [], set()
    for row in rows:
        m = _FROZEN_RUN_ID.fullmatch(row["eval_v4_run_id"])
        kind = {"brakecal": "brakecal", "sweep": "speed"}[m.group(2)] if m else None
        if not m or m.group(1) != row["source_item_id"] or int(m.group(3)) != row["source_seed"]:
            raise ExportError(f"{row['scored_json']}: run_id is not wp8-<item_id>-s<seed> of its record's source")
        if kind not in BATCHES[row["batch"]]["sets"]:
            raise ExportError(f"{row['scored_json']}: a {kind} run in batch {row['batch']}")
        key = (kind, row["source_item_id"], row["source_seed"])
        launches = expected.get(key, [])
        if len(launches) != 1 or launches[0][1] != row["evidence"]:
            raise ExportError(f"{row['scored_json']}: no single run of A6's import with {key} and evidence "
                              f"{row['evidence']} ({launches})")
        used.add(key)
        out.append({"set": kind, "item_id": key[1], "seed": key[2], "launch": launches[0][0], **_strip_source(row)})
    unscored = sorted(set(expected) - used)
    if unscored or len(out) != sum(FROZEN_SETS.values()):
        raise ExportError(f"frozen: runs of A6's import without a score {unscored}; {len(out)} scored, not "
                          f"{sum(FROZEN_SETS.values())}")
    counts = Counter(r["set"] for r in out)
    if counts != Counter(FROZEN_SETS):
        raise ExportError(f"frozen: sets {dict(counts)}, not {FROZEN_SETS}")
    return sorted(out, key=lambda r: (r["set"], r["item_id"], r["seed"], r["launch"]))


def map_v2(rows: list[dict], expected: Mapping[str, tuple]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {RAYS_ONLY: [], DECLARED_PATH: []}
    seen = set()
    for row in rows:
        run_id = row["eval_v4_run_id"]
        if run_id not in expected:
            raise ExportError(f"{row['scored_json']}: run {run_id} is not in A17's import")
        kind, controller, evidence = expected[run_id]
        if evidence != row["evidence"]:
            raise ExportError(f"{row['scored_json']}: evidence {row['evidence']}, A17's import has {evidence}")
        if kind not in BATCHES[row["batch"]]["sets"]:
            raise ExportError(f"{row['scored_json']}: a {kind} run in batch {row['batch']}")
        seen.add(run_id)
        out[controller].append({"run_id": run_id, "set": kind, **_strip_source(row)})
    unscored = sorted(set(expected) - seen)
    if unscored:
        raise ExportError(f"v2: runs of A17's import without a score: {unscored}")
    counts = Counter(r["set"] for rs in out.values() for r in rs)
    if counts != Counter(V2_SETS):
        raise ExportError(f"v2: sets {dict(counts)}, not {V2_SETS}")
    return {c: sorted(rs, key=lambda r: r["run_id"]) for c, rs in out.items()}


def _forbidden(node, path="") -> list[str]:
    """Every key of ``NEVER_CARRIED`` anywhere in ``node``."""
    out = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k in NEVER_CARRIED:
                out.append(f"{path}.{k}")
            out += _forbidden(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            out += _forbidden(v, f"{path}[{i}]")
    return out


def collect(scored: Path, adapted: Path, expected: Mapping,
            control_note: Path = CONTROL_NOTE_DEFAULT) -> tuple[dict[str, bytes], dict]:
    """The three import files (bytes) and the MANIFEST extra fields."""
    sums = parse_sums(_checked(scored / SUMS_NAME, SUMS_SHA256))
    _checked(control_note, CONTROL_NOTE_SHA256)  # cited by the control-arm table
    logs = check_logs(scored)
    rows: dict[str, list[dict]] = {FROZEN: [], V2: []}
    lines = []
    for batch in sorted(BATCHES):
        r, rm_sha = collect_batch(scored, adapted, batch, sums[batch])
        rows[BATCHES[batch]["part"]] += r
        lines.append(f"{rm_sha}  {batch}/run_manifest.json\n")
    digest = _sha256("".join(lines).encode())
    if digest != RUN_MANIFESTS_DIGEST:
        raise ExportError(f"the run_manifest.json files are not the pinned ones (digest {digest})")
    parts = {"frozen": map_frozen(rows[FROZEN], expected[FROZEN]), **map_v2(rows[V2], expected[V2])}
    add_s1_differences(parts, expected.get("contact", {}))
    header = {
        "schema": SCHEMA, "eval_v4_version": EVAL_V4_VERSION, "eval_v4_source_sha256": EVAL_V4_SOURCE_SHA256,
        "eval_v4_tag": "eval-v4-v1.1", "converter_commit": CONVERTER_COMMIT,
        "converter_source_sha256": CONVERTER_SOURCE_SHA256, "task_id": TASK_ID,
        "scoring_contract_sha256": SCORING_CONTRACT_SHA256, "scoring_contract_v1_sha256": SCORING_CONTRACT_V1_SHA256,
        "control_arm_note": {"file": f"eval_v4/{CONTROL_NOTE_NAME}", "sha256": CONTROL_NOTE_SHA256,
                             "by": "Lane D, PM R216 item 3"},
        "sums_sha256": SUMS_SHA256,
        "run_manifests_digest": RUN_MANIFESTS_DIGEST, "logs_digest": logs, "arm": ARM, "reading": READING,
        "grades": list(GRADES),
    }
    out = {}
    for name, runs in parts.items():
        doc = {**header, "part": "frozen" if name == "frozen" else "v2",
               "controller": DECLARED_PATH if name in ("frozen", DECLARED_PATH) else RAYS_ONLY,
               "batches": {b: BATCHES[b]["manifest_sha256"] for b in sorted(BATCHES)
                           if {r["batch"] for r in runs} >= {b}},
               "n_runs": len(runs), "runs": runs}
        bad = _forbidden(doc)
        if bad:
            raise ExportError(f"{name}: never-carried fields in the import: {bad}")
        out[name] = (json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    extra = {"sums_sha256": SUMS_SHA256, "run_manifests_digest": RUN_MANIFESTS_DIGEST, "logs_digest": logs,
             "scoring_contract_sha256": SCORING_CONTRACT_SHA256,
             "scoring_contract_v1_sha256": SCORING_CONTRACT_V1_SHA256, "control_arm_note_sha256": CONTROL_NOTE_SHA256,
             "eval_v4_version": EVAL_V4_VERSION,
             "eval_v4_source_sha256": EVAL_V4_SOURCE_SHA256, "converter_commit": CONVERTER_COMMIT,
             "converter_source_sha256": CONVERTER_SOURCE_SHA256, "task_id": TASK_ID, "arm": ARM,
             "adapted_manifest_sha256": {b: s["manifest_sha256"] for b, s in sorted(BATCHES.items())}}
    return out, extra


def parse_c_sums(raw: bytes) -> dict[str, str]:
    """C's ``evidence-files.SHA256SUMS``: path relative to the WP8-v2 root -> sha256."""
    out = {}
    for number, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        m = re.fullmatch(r"([0-9a-f]{64})  (\S.*)", line)
        if not m:
            raise ExportError(f"evidence-files.SHA256SUMS line {number}: not '<sha256>  <path>'")
        out[m.group(2)] = m.group(1)
    return out


def _yaw(qx: float, qy: float, qz: float, qw: float) -> float:
    """The heading of the body's +z axis from +z towards +x (radians; C's export header formula, normalised)."""
    n = math.sqrt(qx * qx + qy * qy + qz * qz + qw * qw)
    qx, qy, qz, qw = qx / n, qy / n, qz / n, qw / n
    return math.atan2(2 * (qx * qz + qw * qy), 1 - 2 * (qx * qx + qy * qy))


def _rows(raw: bytes, name: str, actor: tuple[str, str]) -> list[dict]:
    rows = [r for r in csv.DictReader(io.StringIO(raw.decode("utf-8")))
            if (r.get("actor_id"), r.get("part_id")) == actor]
    if not rows:
        raise ExportError(f"{name}: no {actor[0]}/{actor[1]} rows")
    return rows


def s7_measure(actors: bytes, rotations: bytes, contacts: bytes, carriageway: tuple[float, float],
               start_t: float, name: str) -> dict:
    """What the car did off the carriageway, from the telemetry (rows with t >= 0, ``t`` as is: the simulation clock
    of the events and contacts.jsonl) and contacts.jsonl.  The body is 1.8 x 4.2 m at the chassis pose and yaw
    (rotations.csv of the same frame; pitch and roll ignored); its x extent outside ``carriageway`` is the off-road
    distance, the chassis centre's alongside.  Times are relative to ``start_t`` (pedestrian_start.t)."""
    yaw = {r["frame"]: _yaw(*(float(r[k]) for k in ("qx", "qy", "qz", "qw")))
           for r in _rows(rotations, f"{name} rotations.csv", ("car", "chassis"))}
    lo, hi = carriageway
    body_max = centre_max = 0.0
    first_out = first_centre_out = None
    track = []
    for r in _rows(actors, f"{name} actors.csv", ("car", "chassis")):
        t = float(r["t"])
        if t < 0:
            continue
        if r["frame"] not in yaw:
            raise ExportError(f"{name}: actors.csv frame {r['frame']} has no car/chassis rotation")
        x, y, z, psi = float(r["pose_x"]), float(r["pose_y"]), float(r["pose_z"]), yaw[r["frame"]]
        half = BODY_HALF_LENGTH_M * abs(math.sin(psi)) + BODY_HALF_WIDTH_M * abs(math.cos(psi))
        body, centre = max(0.0, lo - (x - half), (x + half) - hi), max(0.0, lo - x, x - hi)
        if body > 0 and first_out is None:
            first_out = t
        if centre > 0 and first_centre_out is None:
            first_centre_out = t
        body_max, centre_max = max(body_max, body), max(centre_max, centre)
        track.append((t, x, y, z))
    if not track:
        raise ExportError(f"{name}: no car/chassis row at t >= 0")
    begins = [json.loads(line) for line in contacts.decode("utf-8").splitlines() if line.strip()]
    begins = sorted(r["t"] for r in begins if r.get("type") == "contact" and r.get("event") == "begin"
                    and {r.get("actor_a"), r.get("actor_b")} == {"car", "pedestrian"})
    contact_t = begins[0] if begins else None
    rel = lambda t: None if t is None else round(t - start_t, 6)  # noqa: E731
    end = track[-1]
    return {
        "body_off_road_max_m": round(body_max, 6), "centre_off_road_max_m": round(centre_max, 6),
        "first_out_t_s": rel(first_out), "first_centre_out_t_s": rel(first_centre_out),
        "min_chassis_y_m": round(min(p[2] for p in track), 6),
        "contact_first_t_s": rel(contact_t),
        "contact_before_leaving": None if first_out is None else (contact_t is not None and contact_t < first_out),
        "end": {"t_s": rel(end[0]), "x": end[1], "y": end[2], "z": end[3]},
    }


def collect_s7(files: Mapping[str, bytes], expected: Mapping, ge_dir: Path, v2_root: Path, c_sums: Path) -> bytes:
    """The S7 list for PM and G (PM, round 3): every run whose hazard arm fails eval_v4's S7, joined with every run
    whose hazard episode G's envelope_check.json gives s7_max_off_road_m > 0; per run eval_v4's off_road_max_m, G's
    value, and from the telemetry and contacts.jsonl (each checked against C's evidence SHA256SUMS) the body's and the
    centre's largest distance off the carriageway (eval_v4's safety.road), the lowest chassis height, the first time
    off the carriageway, the first car-pedestrian contact and whether it came first, the car's end position."""
    envelope = _json(_checked(ge_dir / "envelope_check.json", GE_FILES["envelope_check.json"]), "envelope_check.json")
    sums = parse_c_sums(_checked(c_sums, EVIDENCE_SUMS_SHA256))
    runs = {r["eval_v4_run_id"]: (name, r) for name, data in files.items() for r in json.loads(data)["runs"]}
    env = {}
    for e in envelope["runs"]:
        if e["run_id"] in env:
            raise ExportError(f"envelope_check.json: run {e['run_id']} twice")
        env[e["run_id"]] = e
    if sorted(env) != sorted(runs):
        raise ExportError("envelope_check.json: its runs are not the 234 scored runs")
    ids = sorted({rid for rid, (_, r) in runs.items() if r["rules"]["S7"]["ok"] is False}
                 | {rid for rid, e in env.items() if e["hazard"]["s7_max_off_road_m"] > 0})
    out = []
    root = str(v2_root).rstrip("/") + "/"
    for rid in ids:
        name, r = runs[rid]
        if name == "frozen" or not r["evidence"].startswith(root):
            raise ExportError(f"{rid}: an S7 run outside WP8-v2; C's evidence sums cover only WP8-v2")
        rel_dir = r["evidence"][len(root):]
        raw = {}
        for f in ("telemetry/actors.csv", "telemetry/rotations.csv", CONTACTS):
            key = f"{rel_dir}/{f}"
            if key not in sums:
                raise ExportError(f"{rid}: {key} is not in C's evidence SHA256SUMS")
            raw[f] = _checked(v2_root / key, sums[key])
        start = expected["start_t"].get(rid)
        if not isinstance(start, (int, float)):
            raise ExportError(f"{rid}: no pedestrian_start.t in A17's import")
        road = r["control"]["road"]["carriageway_x_m"]
        e = env[rid]["hazard"]
        out.append({
            "run_id": rid, "set": r["set"], "batch": r["batch"], "evidence": r["evidence"],
            "eval_v4": {"s7_ok": r["rules"]["S7"]["ok"], "off_road_max_m": r["metrics"]["off_road_max_m"],
                        "grade": r["grade"], "s1_ok": r["rules"]["S1"]["ok"]},
            "grade_existing": {"s7_max_off_road_m": e["s7_max_off_road_m"], "s7_off_road_s": e.get("s7_off_road_s"),
                               "car_x_range": e.get("car_x_range")},
            "in_eval_v4_s7": r["rules"]["S7"]["ok"] is False, "in_envelope_check_s7": e["s7_max_off_road_m"] > 0,
            "carriageway_x_m": road, "start_t_s": start,
            "files_sha256": {f: sums[f"{rel_dir}/{f}"] for f in raw},
            **s7_measure(raw["telemetry/actors.csv"], raw["telemetry/rotations.csv"], raw[CONTACTS], tuple(road),
                         start, rid),
        })
    doc = {"schema": "isarc27-wp8-s7-list/v1",
           "for": "PM and Lane G (A19 round 3): listed, no cause judged; not a result",
           "selection": "hazard arm: eval_v4 S7 ok = false, or G's envelope_check.json hazard s7_max_off_road_m > 0",
           "carriageway_source": "eval_v4 safety.road.carriageway_x_m (eval_v4/geometry/legacy_street.json "
                                 "layouts.site_road_v1)",
           "body": f"{2 * BODY_HALF_WIDTH_M:g} x {2 * BODY_HALF_LENGTH_M:g} m at the chassis pose and yaw (rotations.csv, "
                   "pitch and roll ignored)",
           "clock": "telemetry t and contacts.jsonl t as is (simulation clock); times relative to pedestrian_start.t "
                    "(A17's measure)",
           "c_evidence_sums_sha256": EVIDENCE_SUMS_SHA256, "envelope_check_sha256": GE_FILES["envelope_check.json"],
           "n_runs": len(out), "n_eval_v4_s7": sum(x["in_eval_v4_s7"] for x in out),
           "n_envelope_check_s7": sum(x["in_envelope_check_s7"] for x in out), "runs": out}
    return (json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def collect_grade_existing(ge_dir: Path) -> bytes:
    """G's grades.json as it is (sha256 pinned), after its README (pinned) was read; the comparison is in
    ``analysis/wp8_pm_lists.py``."""
    _checked(ge_dir / "README.md", GE_FILES["README.md"])
    raw = _checked(ge_dir / "grades.json", GE_FILES["grades.json"])
    doc = _json(raw, "grades.json")
    if len(doc.get("rows", [])) != GE_ROWS or {r.get("arm") for r in doc["rows"]} != {"hazard", "control"}:
        raise ExportError(f"grades.json: not {GE_ROWS} rows of the hazard and control arms")
    return raw


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--scored", type=Path, default=SCORED_DEFAULT)
    parser.add_argument("--adapted", type=Path, default=ADAPTED_DEFAULT)
    parser.add_argument("--control-note", type=Path, default=CONTROL_NOTE_DEFAULT)
    parser.add_argument("--grade-existing", type=Path, default=GE_DIR_DEFAULT)
    parser.add_argument("--v2-root", type=Path, default=Path(EVIDENCE_ROOT))
    parser.add_argument("--c-sums", type=Path, default=V2_SUMS_DEFAULT)
    args = parser.parse_args(argv)
    try:
        expected = import_runs(args.root)
        files, extra = collect(args.scored, args.adapted, expected, args.control_note)
        s7 = collect_s7(files, expected, args.grade_existing, args.v2_root, args.c_sums)
        ge = collect_grade_existing(args.grade_existing)
    except (ExportError, OSError, ValueError, KeyError) as error:
        print(f"export_wp8_eval_v4: {error}", file=sys.stderr)
        return 1
    manifest = args.root / "data/MANIFEST.json"
    for name, data in files.items():
        path = args.root / OUTPUT_DIR / OUTPUTS[name]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        part = "frozen part (A6 import)" if name == "frozen" else f"WP8-sweep-v2 {name} (A17 import)"
        add_entry(manifest, path, repo=REPO_SLUG, ref=f"{REF}; {part}",
                  original_path=f"{args.scored} and {args.adapted}, the six WP8 batches", extra=extra)
    ge_extra = {"readme_sha256": GE_FILES["README.md"], "envelope_check_sha256": GE_FILES["envelope_check.json"],
                "use": "cross-check only, listed for PM (WP5-safety-v3 section 4; not in any grade-based result)"}
    for rel, data, ref, original, more in (
            (GE_OUTPUT, ge, "Lane G grade_existing.py on the 234 WP8 runs (PM R216; shim accepted by PM), byte copy",
             str(args.grade_existing / "grades.json"), ge_extra),
            (S7_OUTPUT, s7, "A19 round 3: the S7 list for PM and G, computed by analysis/export_wp8_eval_v4.py",
             f"{args.v2_root} telemetry and contacts.jsonl (C's evidence SHA256SUMS), {args.grade_existing}",
             {**ge_extra, "c_evidence_sums_sha256": EVIDENCE_SUMS_SHA256})):
        path = args.root / OUTPUT_DIR / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        add_entry(manifest, path, repo=REPO_SLUG, ref=ref, original_path=original, extra=more)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
