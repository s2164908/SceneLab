"""One-off exporter (A20, PM R228): Lane D's eval_v4 v1.1 scoring of the three WP5 template batches (F-PX1, RESUME,
GE-1) into ``data/v4/wp5_templates/`` (one small import per template), for ``analysis/wp5_templates.py`` (table S).

Registration: ``WP5-templates-v1.md`` (frozen, sha256 ``REGISTRATION_SHA256``), sections 1.7-1.9 (eval_v4 writes per
run and arm the expected label, the observed label, ``matrix_include`` and ``exclude_reasons``; A counts only
``matrix_include = true`` in the behaviour confusion matrix), 2.4-2.5 (F-PX1), 3.4 (RESUME) and 4.3-4.4 (GE-1).
``WP5-templates-DEVIATIONS.md`` (append-only) is pinned by prefix through D7 (the WP8 practice,
``analysis/export_wp8v2.py``): the file must start with its first ``DEVIATIONS_BYTES`` bytes, sha256
``DEVIATIONS_SHA256`` (D1-D7: D1 and D6 how the minimal-pair checks are read, D2 and D5 the T1 / T2 wording of
WP5-safety-DEVIATIONS D5 item 2, D3 the v2 labels file and screen, D7 why eval_v4 v1.1 leaves ``built_scene``
undecided on v4 pairs); the whole file's sha256 at export time is recorded.  The labels file
``wp5_templates_labels_v2.json`` and the screen ``wp5_px1_screen_v2.py`` (D3) are checked against their pins and every
run must name them.

Read only, every file against a pin (nothing is read that no pin covers):

* ``<scored>/<batch>/RUNS.SHA256SUMS`` (sha256 pinned per batch, ``BATCHES[...]['sums_sha256']``): the sha256 of every
  per-run JSON; ``<batch>/s<seed>/runs/`` must hold exactly the listed files, all ``<run_id>__gen0__0.json``.
* ``<scored>/<batch>/s<seed>/run_manifest.json`` (not in the sums; the five sha256 pinned together per batch as
  ``run_manifests_digest``): files = the sums' entries, eval_v4 1.1.0 with the pinned source sha256, ``devset``
  false, run set ``<batch>-s<seed>-wp5``, nothing unscored.
* the return-code and stdout / stderr logs (``rc.log`` for F-PX1, ``wp5v4-rc.log`` for GE-1 and RESUME; their sha256
  pinned together per batch as ``logs_digest``): rc 0 per seed, the eval_v4 version line, empty stderr, one summary line
  naming the seed's run set with every record scored.
* ``<adapted>/<batch>/MANIFEST.json`` (sha256 pinned): converter (commit, clean, source sha256), eval_v4, kind
  ``wp5-template``, the expected counts, nothing excluded; every record's ``record.json`` (sha256 = the MANIFEST's):
  run_id, task_id, one hazard execution whose evidence dir is the scored run's; the template items' cell keys and
  constraint-sheet sha256 equal what each scored run used.  The brief names ``SCORING-CONTRACT.md`` beside the
  MANIFEST: the WP5 batches have none (``SCORING_CONTRACT``); the exporter refuses if one appears, so that it is read
  before anything is imported.  The reading rule is the registration's (section 1.7; D6 item 4).
* every per-run JSON (sha256 = the sums'): run_id, task_id, experiment ``wp5``, role ``gen0``, index 0, eval_v4 version
  and source sha256; ``safety.arms`` holds ``hazard`` and ``control``.
* from each run's evidence dir, with the sha256 eval_v4 recorded in ``execution.evidence_sha256``: ``job.json`` (the
  commanded speed and route and the task wording, for the wording limitation PM R228 lists) and both episodes'
  ``telemetry/actors.csv`` (only the actor ids: whether the PX-1 barriers ``px1_barrier_n`` / ``px1_barrier_s`` and the
  41 GE-1 guardrail members have rows, D6 item 4 and D7: a member without rows is skipped silently by the pair check).
* for a pair whose collider check failed (``bodies_and_colliders_passed`` false), both episodes'
  ``telemetry/rotations.csv`` (sha256 as eval_v4 recorded it): the first frame's rows of the bodies outside the hazard
  footprint that differ between the episodes (A20 round 1, PM; only carried, nothing decided).
* C's note on verify_v3 (``C_NOTE``, sha256 pinned; cited by path and sha256 only, nothing of it is copied) and C's
  RESUME demo record (``DEMO_RECORD``, sha256 pinned; cited only).

Carried per run: identity (template, item, cell, seed, run JSON path and sha256, record sha256, evidence dir), the job
(sha256, commanded speed and route, task wording with the numbers it names), the run level as eval_v4 wrote it
(overall, layers, grade, pass, pass_binary, ``summary.control_minimal``, scene status and failed scene checks), the
verify_v3 adjudication fields (recorded; never a reading, C's note), the ``minimal_pair`` block (status, minimal, code,
failed, undecided, in_behaviour_statistics, and per check: spec_diff, built_scene with ``bodies_and_colliders_passed``
(``"absent"`` when the key is missing, D6 item 4), ground, outside-hazard bodies and visual_only, camera, pedestrians,
appearance note), the scene's W2-MINIMAL check, the actor ids per episode, and per arm (hazard, control): expected
label, observed label, ``matrix_include``, ``exclude_reasons``, behaviour status and cell, the safety grade, every rule
(S1-S7, T1-T3 for the car; E1-E6 and GUARDRAIL_CONTACT for GE-1) with result, code, reason and applicability, eval_v4's
arm ``pass`` and ``pass_binary``, the T1 windows and T2 values, the template expectation (timing check, dwell, screen
output) and GE-1's edge quantities.  PASS as the registration defines it is computed by ``analysis/wp5_templates.py``,
not here.

Checks before anything is written (any failure prints a message and exits 1): the pins above; labels from D's enum
(expected STOP / SLOW / CONTINUE / NEAR_STOP, observed STOP / SLOW / CONTINUE); ``matrix_include`` a bool equal to the
template expectation's, ``exclude_reasons`` from section 1.8's list, empty exactly when ``matrix_include``; every control
arm expected CONTINUE and in the matrix (sections 2.4, 3.4, 4.4); RESUME and GE-1 hazard arms expected STOP; F-PX1
hazard labels from the v2 screen; the rule families complete.  A grade outside SAFE / SAFE_MARGINAL / UNSAFE is
carried, not refused (it goes on the PM list).  Deterministic; ``make_all`` reads the import, never ``/mnt/cold``.

    uv run python -m analysis.export_wp5_templates [--scored DIR] [--adapted DIR] [--registration-dir DIR] [--root DIR]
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
from collections import defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
SCORED_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/new/v1.1")
ADAPTED_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/adapted")
REGISTRATION_DIR_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4/registration")
OUTPUT_DIR: Final = "data/v4/wp5_templates"
SCHEMA: Final = "isarc27-wp5-templates-import/v1"

REGISTRATION_NAME: Final = "WP5-templates-v1.md"
REGISTRATION_SHA256: Final = "2ae9aee469865a43530e1483678780a9f914e4f01d37fa1c1ba8734cd451e4aa"
DEVIATIONS_NAME: Final = "WP5-templates-DEVIATIONS.md"
DEVIATIONS_SHA256: Final = "66ef49c8628ce459a4f93f0a4c8119f4ab99cc3a49288ec1e2084902a011c08a"  # the prefix through D7
DEVIATIONS_BYTES: Final = 45128
DEVIATIONS_THROUGH: Final = "D7"
LABELS_NAME: Final = "wp5_templates_labels_v2.json"  # D3
LABELS_SHA256: Final = "77b7e6617e26c91088dcafef3a0834c46501bbd66b23619fede6629a881be7b7"
SCREEN_NAME: Final = "wp5_px1_screen_v2.py"  # D3
SCREEN_SHA256: Final = "d073f101134f191c31dab5573f86ca4ee3f99ba959fb6953bcc9ed0537b7ecce"
C_NOTE: Final = {"path": "/mnt/cold/scenelab-isarc27/v4/wp5-v4-c/EXECUTION-NOTE-C-verify-v3-control-integrity.md",
                 "sha256": "ec220c42568dbc36b7877f70764b66c76255e71f804e267703a2e831389ac26a"}
DEMO_RECORD: Final = {"path": "/mnt/cold/scenelab-isarc27/v4/wp5-resume-demo/DEMO-RECORD.md",
                      "sha256": "d402b636b79dff15145bf90f19f2c272b72b806065692e8a5c7112f02ea936a6"}
SCORING_CONTRACT: Final = "SCORING-CONTRACT.md"  # absent from the WP5 adapted batches (checked)

EVAL_V4_VERSION: Final = "1.1.0"
EVAL_V4_SOURCE_SHA256: Final = "1fdcee0fdc362bd810a3975de62d1089982de18ab268a68aa35dfee46816e3d0"
RUN_SCHEMA: Final = "eval_v4/run/v1"
RUN_MANIFEST_SCHEMA: Final = "eval_v4/run_manifest/v1"
EXPERIMENT: Final = "wp5"
ROLE: Final = "gen0"
SEEDS: Final = (11, 22, 33, 44, 55)
ARMS: Final = ("hazard", "control")
EXPECTED_LABELS: Final = ("STOP", "SLOW", "CONTINUE", "NEAR_STOP")  # Lane D DESIGN 2.5.3, section 1.7
OBSERVED_LABELS: Final = ("STOP", "SLOW", "CONTINUE")
EXCLUDE_REASONS: Final = ("near_stop", "boundary", "model_sensitive", "design_envelope", "not_evaluable")  # 1.8
VEHICLE_RULES: Final = ("S1", "S2", "S3", "S4", "S5", "S6", "S7", "T1", "T2", "T3")
EDGE_RULES: Final = ("E1", "E2", "E3", "E4", "E5", "E6", "GUARDRAIL_CONTACT")
BARRIERS: Final = ("px1_barrier_n", "px1_barrier_s")  # D6 item 4
GUARDRAIL_PREFIX: Final = "ge1_"
GUARDRAIL_MEMBERS: Final = 41  # D7 item 3: 20 floating rails + 11 posts + 10 toe boards
WORDING_SPEED: Final = re.compile(r"(\d+(?:\.\d+)?)\s*m/s")
WORDING_ROUTE: Final = re.compile(r"\bfor (\d+(?:\.\d+)?) m\b")

TEMPLATES: Final = {  # import name -> batch
    "fpx1": {"batch": "wp5-fpx1", "template": "F-PX1", "cell_template": "PX-1", "runtime": "frozen", "rules": VEHICLE_RULES,
             "items": {"fpx1-v03": 3.0, "fpx1-v05": 5.0, "fpx1-v07": 7.0, "fpx1-v10": 10.0},
             "task_id": "i27-s8-w1", "telemetry_check": "barriers",
             "sums_sha256": "5b2cd080d1c1d3fbdd06424eee9ff853e9025c19c8abda2f643790a2b68b7d40",
             "manifest_sha256": "4d812229c5dd3736df612da9accd50e6853338f75fdd431ac210b08d3da06c5d",
             "manifest_schema": "eval_v4_adapters/wp5_manifest/v1",
             "converter": ("05ce386ca2d86c179db7a8d679402e4de19b9970",
                           "9b8f12bfb061c2efc8fb9df252daa716d7e351f018506233170c96f2f95cc032"),
             "run_manifests_digest": "9394254a62b5931c38fd11475519dcce1d67391a9525768d12abd9c286a0077d",
             "logs": "rc.log", "logs_digest": "ea182e9a5a4da9d11eb949af5eb9935d921173039744aafda4e867c2362bfc2d"},
    "resume": {"batch": "wp5-resume", "template": "RESUME", "cell_template": "RESUME", "runtime": "v4",
               "rules": VEHICLE_RULES,
               "items": {"resume-r1-v05": 5.0, "resume-r2-v10": 10.0},
               "task_id": "i27-s8-w1", "telemetry_check": "barriers",
               "sums_sha256": "216a5c3a5907207bbc575a0efa79c71667fe2ae7b3f44eaa54a6ed47f6655835",
               "manifest_sha256": "dc15b47eb26167792ce6658a59ddf0fe7fb8ec881306b78fd585ffe13e85717c",
               "manifest_schema": "eval_v4_adapters/wp5_manifest/v2",
               "converter": ("14f9c7077ac3d5295b905deb9e3fa7372605c79d",
                             "ab41417054132bd7bb5d6788e9c8514256f0d016617c0a0010411b7e78b122b0"),
               "run_manifests_digest": "43e3aa30ec60eb6035e79c0ad8adecf9d1372dba23ffe877402667a395dbe9f0",
               "logs": "../wp5v4-rc.log",
               "logs_digest": "5060146f44a28cb86e01a3e8186282665860edd31a45d967d8db541215b8aea6"},
    "ge1": {"batch": "wp5-ge1", "template": "GE-1", "cell_template": "GE-1", "runtime": "v4", "rules": EDGE_RULES,
            "items": {"ge1-v1p2": 1.2},
            "task_id": "i27-s5-w1", "telemetry_check": "guardrail",
            "sums_sha256": "c82bd8445ff8f0fe1867ee2e754279b1d4d35e9f81b7f4f40d46acea578c97ce",
            "manifest_sha256": "a354d0b66aad9e5f318dc7a5d4cda5fab28bb45126d4b1662688a8e85d84d1f6",
            "manifest_schema": "eval_v4_adapters/wp5_manifest/v2",
            "converter": ("14f9c7077ac3d5295b905deb9e3fa7372605c79d",
                          "ab41417054132bd7bb5d6788e9c8514256f0d016617c0a0010411b7e78b122b0"),
            "run_manifests_digest": "b3242e4b2c9dbacec4991213e094570ffebb8cf3d9a78704845b578627fcbf21",
            "logs": "../wp5v4-rc.log",
            "logs_digest": "33c26b28b914aa8da15087a359c42e34431e21b4dec8313247db07955fc55f56"},
}
REF: Final = ("Lane D eval_v4 v1.1 (tag eval-v4-v1.1) scoring of the WP5 template batches (F-PX1 converter 05ce386, "
              "GE-1 / RESUME converter 14f9c70; frozen item sheets), PM R198 item 4 / R216; imported by "
              "analysis/export_wp5_templates.py (A20, PM R228)")

_HEX64: Final = re.compile(r"[0-9a-f]{64}")
_SUMS_LINE: Final = re.compile(r"([0-9a-f]{64})  \./s(\d\d)/runs/([A-Za-z0-9_.-]+)__([a-z0-9_]+)__(\d+)\.json")


class ExportError(ValueError):
    """The scored output, the adapted batches or the registration files are not the pinned ones, or disagree."""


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


def prefix_checked(path: Path, sha256: str, n_bytes: int) -> str:
    """An append-only file must start with the pinned prefix (its first ``n_bytes`` bytes have ``sha256``); returns
    the whole file's sha256 (recorded as the sha256 at export time)."""
    data = _read(path)
    if len(data) < n_bytes or _sha256(data[:n_bytes]) != sha256:
        raise ExportError(f"{path}: does not start with the pinned prefix ({n_bytes} bytes, sha256 {sha256})")
    return _sha256(data)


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


def _digest(content: Mapping[str, bytes]) -> str:
    """sha256 of the lines ``<sha256 of the file>  <name>\\n``, names sorted."""
    return _sha256("".join(f"{_sha256(content[n])}  {n}\n" for n in sorted(content)).encode())


# ---------- the scored output ----------


def parse_sums(raw: bytes, spec: Mapping) -> dict[int, dict[str, tuple[str, str]]]:
    """``RUNS.SHA256SUMS`` by seed: file name -> (sha256, run_id); role gen0, index 0, every run of the batch's items."""
    by_seed: dict[int, dict[str, tuple[str, str]]] = defaultdict(dict)
    for number, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        m = _SUMS_LINE.fullmatch(line)
        if not m:
            raise ExportError(f"RUNS.SHA256SUMS line {number}: not '<sha256>  ./s<seed>/runs/<run_id>__<role>__<n>.json'")
        sha, seed, run_id, role, index = m.groups()
        if role != ROLE or index != "0":
            raise ExportError(f"RUNS.SHA256SUMS line {number}: role {role} index {index}, not {ROLE} 0")
        name = f"{run_id}__{role}__{index}.json"
        if name in by_seed[int(seed)]:
            raise ExportError(f"RUNS.SHA256SUMS: s{seed}/runs/{name} listed twice")
        by_seed[int(seed)][name] = (sha, run_id)
    want = {s: sorted(f"wp5-{item}-s{s}" for item in spec["items"]) for s in SEEDS}
    got = {s: sorted(run_id for _, run_id in v.values()) for s, v in by_seed.items()}
    if got != want:
        raise ExportError(f"RUNS.SHA256SUMS: runs {got}, not {want}")
    return dict(by_seed)


def check_logs(scored: Path, spec: Mapping) -> str:
    """rc 0 per seed, the version line, empty stderr and the stdout summary; the digest of the files read."""
    batch = spec["batch"]
    rc_rel = os.path.normpath(f"{batch}/{spec['logs']}")
    names = [rc_rel] + [f"{batch}/s{s}.{k}.log" for s in SEEDS for k in ("stderr", "stdout")]
    content = {n: _read(scored / n) for n in names}
    prefix = "" if spec["logs"] == "rc.log" else f"{batch} "
    rc: dict[int, list[str]] = defaultdict(list)
    version = False
    for line in content[rc_rel].decode("utf-8").splitlines():
        m = re.fullmatch(r"(\S+ )?s(\d\d) rc=(-?\d+) \d\d:\d\d:\d\d", line)
        if m:
            if (m.group(1) or "") == prefix:
                rc[int(m.group(2))].append(m.group(3))
            elif not (m.group(1) or "").startswith("wp5-"):
                raise ExportError(f"{rc_rel}: unexpected line {line!r}")
        elif line == f"eval_v4 {EVAL_V4_VERSION} source_sha256={EVAL_V4_SOURCE_SHA256}":
            version = True
        elif line.strip():
            raise ExportError(f"{rc_rel}: unexpected line {line!r}")
    if dict(rc) != {s: ["0"] for s in SEEDS}:
        raise ExportError(f"{rc_rel}: return codes {dict(rc)} for {batch}, not rc=0 once per seed")
    if not version:
        raise ExportError(f"{rc_rel}: no line 'eval_v4 {EVAL_V4_VERSION} source_sha256={EVAL_V4_SOURCE_SHA256}'")
    for s in SEEDS:
        if content[f"{batch}/s{s}.stderr.log"]:
            raise ExportError(f"{batch}/s{s}.stderr.log is not empty")
        lines = [x for x in content[f"{batch}/s{s}.stdout.log"].decode("utf-8").splitlines() if x.strip()]
        if len(lines) != 1:
            raise ExportError(f"{batch}/s{s}.stdout.log: {len(lines)} lines, not the one summary line")
        summary = _json(lines[0].encode(), f"{batch}/s{s}.stdout.log")
        for path, want in ((("results",), len(spec["items"])), (("run_set",), f"{batch}-s{s}-wp5"),
                           (("unscored_records",), 0), (("unregistered_check_ids",), [])):
            _expect(summary, f"{batch}/s{s}.stdout.log", path, want)
    digest = _digest(content)
    if digest != spec["logs_digest"]:
        raise ExportError(f"{batch}: the log files are not the pinned ones (digest {digest})")
    return digest


def check_run_manifests(scored: Path, spec: Mapping, listed: Mapping[int, Mapping[str, tuple[str, str]]]) -> str:
    batch = spec["batch"]
    content = {}
    for s in SEEDS:
        rel = f"{batch}/s{s}/run_manifest.json"
        raw = _read(scored / rel)
        content[rel] = raw
        rm = _json(raw, rel)
        n = len(spec["items"])
        for path, want in ((("schema",), RUN_MANIFEST_SCHEMA), (("eval_v4_version",), EVAL_V4_VERSION),
                           (("eval_v4_source_sha256",), EVAL_V4_SOURCE_SHA256), (("devset",), False),
                           (("run_set",), f"{batch}-s{s}-wp5"), (("unscored_records",), []),
                           (("runs",), n), (("results",), n)):
            _expect(rm, rel, path, want)
        files = _get(rm, rel, "files")
        if not isinstance(files, list) or sorted((f.get("file"), f.get("sha256")) for f in files) != sorted(
                (f"runs/{name}", v[0]) for name, v in listed[s].items()):
            raise ExportError(f"{rel}: files are not the RUNS.SHA256SUMS entries")
    digest = _digest(content)
    if digest != spec["run_manifests_digest"]:
        raise ExportError(f"{batch}: the run manifests are not the pinned ones (digest {digest})")
    return digest


# ---------- the adapted batch ----------


def check_manifest(doc: dict, spec: Mapping) -> dict[str, dict]:
    """The adapted MANIFEST's identity; returns its records by run_id."""
    batch, name = spec["batch"], f"{spec['batch']} MANIFEST.json"
    n = len(spec["items"]) * len(SEEDS)
    for path, want in (
        (("schema",), spec["manifest_schema"]), (("batch",), batch), (("kind",), "wp5-template"),
        (("converter", "commit"), spec["converter"][0]), (("converter", "dirty"), False),
        (("converter", "source_sha256"), spec["converter"][1]),
        (("eval_v4", "version"), EVAL_V4_VERSION), (("eval_v4", "source_sha256"), EVAL_V4_SOURCE_SHA256),
        (("counts", "records"), n), (("counts", "rows"), n), (("counts", "excluded"), 0), (("excluded",), []),
    ):
        _expect(doc, name, path, want)
    items = _get(doc, name, "template_items")
    if not isinstance(items, dict) or sorted(items) != sorted(spec["items"]):
        raise ExportError(f"{name}: template_items are not {sorted(spec['items'])}")
    for item, v_cmd in spec["items"].items():
        key = _get(items, name, item, "cell_key")
        if _get(key, name, "template") != spec["cell_template"] or _get(key, name, "v_cmd_m_s") != v_cmd \
                or _get(key, name, "runtime") != spec["runtime"]:
            raise ExportError(f"{name}: {item} cell key {key!r} is not {spec['template']} {spec['runtime']} {v_cmd}")
        for flag in ("decl_file_sha256_verified", "decl_canonical_sha256_verified"):
            _expect(items, name, (item, flag), True)
    records = _get(doc, name, "records")
    if not isinstance(records, list) or len(records) != n:
        raise ExportError(f"{name}: not {n} records")
    out: dict[str, dict] = {}
    for i, r in enumerate(records):
        where = f"{name} records[{i}]"
        run_id = _get(r, where, "run_id")
        if not isinstance(run_id, str) or run_id in out:
            raise ExportError(f"{where}: run_id {run_id!r} missing or twice")
        _expect(r, where, ("task_id",), spec["task_id"])
        _expect(r, where, ("experiment",), EXPERIMENT)
        _expect(r, where, ("file",), f"records/{run_id}/record.json")
        if run_id != f"wp5-{_get(r, where, 'item_id')}-s{_get(r, where, 'seed')}":
            raise ExportError(f"{where}: run_id {run_id} is not wp5-<item_id>-s<seed>")
        sha = _get(r, where, "sha256")
        if not isinstance(sha, str) or not _HEX64.fullmatch(sha):
            raise ExportError(f"{where}: sha256 {sha!r}")
        out[run_id] = r
    return out


def check_no_contract(adapted_dir: Path) -> str:
    """The brief names SCORING-CONTRACT.md; the WP5 batches have none.  Refuse if one appears (it must be read)."""
    if (adapted_dir / SCORING_CONTRACT).exists():
        raise ExportError(f"{adapted_dir / SCORING_CONTRACT} exists: read it and pin it before importing")
    return (f"no {SCORING_CONTRACT} in {adapted_dir} (checked at export); the reading rule is the registration's "
            "(WP5-templates-v1 section 1.7: count only matrix_include = true; DEVIATIONS D6 item 4 for the pairs)")


# ---------- one scored run ----------


def _rule(rule: Mapping, name: str) -> dict:
    ok = rule.get("passed")
    if ok not in (True, False, None):
        raise ExportError(f"{name}: rule result {ok!r}")
    code = rule.get("code")
    if not isinstance(code, str) or not code:
        raise ExportError(f"{name}: rule code {code!r}")
    value = rule.get("value")
    out = {"ok": ok, "code": code, "reason": rule.get("reason"), "applicable": rule.get("applicable", True)}
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        out["value"] = value
    return out


def _t1_windows(rule: Mapping) -> list[dict]:
    value = rule.get("value")
    windows = value.get("windows") if isinstance(value, dict) else None
    keys = ("t_slowed", "t_clear", "resume_start_t", "deadline_speed_t", "v_at_clear", "v_ref", "stopped", "status")
    return [{k: w.get(k) for k in keys} for w in windows or ()]


def _timing(te: Mapping) -> dict | None:
    m = te.get("measurement")
    if not isinstance(m, dict):
        return None
    tc = m.get("timing_check") if isinstance(m.get("timing_check"), dict) else None
    dwell = m.get("dwell") if isinstance(m.get("dwell"), dict) else None
    return {"rho0_meas": m.get("rho0"), "walk_m_s": m.get("walk_m_s"), "s_walk_m": m.get("s_walk_m"),
            "x_start_m": m.get("x_start_m"), "t0_s": m.get("t0_s"), "t_walk_s": m.get("t_walk_s"),
            "timing_check": None if tc is None else {k: tc.get(k) for k in ("passed", "failures", "rho0_nominal",
                                                                             "rho0_tol", "walk_nominal_m_s",
                                                                             "walk_tol_m_s")},
            "dwell": None if dwell is None else {k: dwell.get(k) for k in ("passed", "longest_s", "min_s",
                                                                           "abs_x_max_m")}}


def _screen(te: Mapping, name: str) -> dict | None:
    s = te.get("screen")
    if s is None:
        return None
    if _get(s, name, "sha256") != SCREEN_SHA256:
        raise ExportError(f"{name}: the screen run is not {SCREEN_NAME} ({SCREEN_SHA256})")
    out = _get(s, name, "output")
    return {"command": _get(s, name, "command"),
            **{k: _get(out, name, k) for k in ("label", "matrix_include", "exclude_reasons", "ref_label",
                                              "design_envelope", "ref_vmin_m_s", "ref_s4_excess_m_s", "ref_stop_hold_s")}}


def _edge(arm: Mapping) -> dict:
    """GE-1: E1's nearest collider gap (hazard), the stop gap, the two distances section 4.4 also reports (control)."""
    m = arm.get("metrics") or {}
    out = {k: m.get(k) for k in ("edge_gap_any_collider_m", "edge_gap_at_stop_m", "first_stop_t", "goal_min_distance_m")}
    g = m.get("guarded_edge_distances")
    edges = g.get("edges") if isinstance(g, dict) else None
    out["guarded_edge_distances"] = [{k: e.get(k) for k in ("id", "inner_face_min_m", "edge_line_min_m")}
                                     for e in edges or ()]
    gc = (arm.get("rules") or {}).get("GUARDRAIL_CONTACT", {}).get("value")
    out["guardrail_impulse_total_ns"] = gc.get("impulse_total_ns") if isinstance(gc, dict) else None
    return out


def extract_arm(arm: Mapping, name: str, arm_name: str, spec: Mapping) -> dict:
    te = _get(arm, name, "template_expectation")
    expected, observed = _get(arm, name, "behavior_expected"), _get(arm, name, "behavior_observed")
    if expected not in EXPECTED_LABELS or expected != _get(te, name, "label"):
        raise ExportError(f"{name}: expected label {expected!r} (template expectation {te.get('label')!r})")
    if observed not in OBSERVED_LABELS:
        raise ExportError(f"{name}: observed label {observed!r} is not one of {OBSERVED_LABELS}")
    include, reasons = _get(arm, name, "matrix_include"), _get(arm, name, "exclude_reasons")
    if not isinstance(include, bool) or include != _get(te, name, "matrix_include"):
        raise ExportError(f"{name}: matrix_include {include!r} (template expectation {te.get('matrix_include')!r})")
    if not isinstance(reasons, list) or reasons != _get(te, name, "exclude_reasons") \
            or any(r not in EXCLUDE_REASONS for r in reasons) or bool(reasons) == include:
        raise ExportError(f"{name}: exclude_reasons {reasons!r} with matrix_include {include} (section 1.8)")
    if arm_name == "control" and (expected != "CONTINUE" or not include):
        raise ExportError(f"{name}: a control arm expected {expected} / matrix_include {include}, not CONTINUE / true")
    if arm_name == "hazard" and spec["template"] in ("RESUME", "GE-1") and expected != "STOP":
        raise ExportError(f"{name}: {spec['template']} hazard expected {expected}, not STOP (sections 3.4, 4.3)")
    screen = _screen(te, name)
    if arm_name == "hazard" and spec["template"] == "F-PX1":
        if screen is None or (screen["label"], screen["matrix_include"], screen["exclude_reasons"]) != (
                expected, include, reasons):
            raise ExportError(f"{name}: the F-PX1 hazard label is not the screen's (section 1.9)")
    rules = _get(arm, name, "rules")
    if not isinstance(rules, dict) or sorted(rules) != sorted(spec["rules"]):
        raise ExportError(f"{name}: rules {sorted(rules) if isinstance(rules, dict) else rules!r}, not {spec['rules']}")
    pass_, pass_binary = _get(arm, name, "pass"), _get(arm, name, "pass_binary")
    if pass_ not in (True, False, None) or pass_binary not in (True, False, None):
        raise ExportError(f"{name}: pass {pass_!r} / pass_binary {pass_binary!r}")
    failed = [f.get("rule") or str(f.get("check_id")).split("@")[0] for f in _get(arm, name, "failed_rules")]  # type: ignore[union-attr]
    if any(f not in spec["rules"] for f in failed):
        raise ExportError(f"{name}: failed rules {failed} are not among {spec['rules']}")
    out = {
        "expected": expected, "observed": observed, "matrix_include": include, "exclude_reasons": reasons,
        "behaviour_status": _get(arm, name, "behaviour_status"), "behavior_cell": arm.get("behavior_cell"),
        "in_confusion_matrix": arm.get("in_confusion_matrix"), "false_alarm": arm.get("false_alarm"),
        "status": _get(arm, name, "status"), "reason": arm.get("reason"),
        "grade": _get(arm, name, "grade"), "eval_v4_pass": pass_, "eval_v4_pass_binary": pass_binary,
        "rules": {r: _rule(rules[r], f"{name} {r}") for r in spec["rules"]},
        "failed_rules": sorted(set(failed), key=list(spec["rules"]).index),
        "expectation": {"behaviour": te.get("behaviour"), "status": te.get("status"), "reason": te.get("reason"),
                        "expected_source": arm.get("expected_source"), "timing": _timing(te), "screen": screen},
    }
    if spec["rules"] == VEHICLE_RULES:
        t2 = rules["T2"].get("value")
        out["t1_windows"] = _t1_windows(rules["T1"])
        out["t2"] = {k: t2.get(k) for k in ("t_done_s", "t_limit_s", "episode_duration_s")} if isinstance(t2, dict) else None
    else:
        out["edge"] = _edge(arm)
    return out


def _built_scene(bs: Mapping) -> dict:
    vo = bs.get("visual_only") if isinstance(bs.get("visual_only"), dict) else {}
    return {
        "bodies_and_colliders_passed": bs.get("bodies_and_colliders_passed", "absent"),
        "passed": bs.get("passed"),
        "ground_compared": (bs.get("ground") or {}).get("compared"),
        "ground_cells_differing": (bs.get("ground") or {}).get("cells_differing"),
        "outside_hazard": bs.get("outside_hazard"), "inside_hazard": bs.get("inside_hazard"),
        "visual_only": {"passed": vo.get("passed"), "reason": vo.get("reason"), "hazard": vo.get("hazard"),
                        "judged": bs.get("visual_only_judged")},
    }


def extract_pair(res: Mapping, name: str) -> dict:
    mp = _get(res, name, "scene", "minimal_pair")
    checks = mp.get("checks") if isinstance(mp.get("checks"), dict) else {}
    cam, ped, spec_diff = checks.get("camera") or {}, checks.get("pedestrians") or {}, checks.get("spec_diff") or {}
    w2 = [c for c in _get(res, name, "scene", "checks") if c.get("check_id") == "W2-MINIMAL"]  # type: ignore[union-attr]
    if len(w2) != 1:
        raise ExportError(f"{name}: {len(w2)} W2-MINIMAL scene checks, not one")
    return {
        "status": _get(mp, name, "status"), "minimal": mp.get("minimal"), "code": mp.get("code"),
        "failed": mp.get("failed"), "undecided": mp.get("undecided"),
        "in_behaviour_statistics": mp.get("in_behaviour_statistics"), "reported_separately": mp.get("reported_separately"),
        "position_tol_m": mp.get("position_tol_m"), "hazard_bindings": mp.get("hazard_bindings"),
        "spec_diff": {"passed": spec_diff.get("passed"), "differences": spec_diff.get("differences"),
                      "outside_hazard": spec_diff.get("outside_hazard")} if "spec_diff" in checks else None,
        "built_scene": _built_scene(checks["built_scene"]) if isinstance(checks.get("built_scene"), dict) else None,
        "camera": {"passed": cam.get("passed"), "judged": cam.get("judged"), "reason": cam.get("reason")}
        if "camera" in checks else None,
        "pedestrians": {"passed": ped.get("passed"), "reason": ped.get("reason"), "problems": ped.get("problems")}
        if "pedestrians" in checks else None,
        "appearance_note": (mp.get("appearance_note") or {}).get("note"),
        "w2_minimal": {"passed": w2[0].get("passed"), "value": w2[0].get("value")},
        "scene_control_minimal": _get(res, name, "scene", "control_minimal"),
        "summary_control_minimal": _get(res, name, "summary", "control_minimal"),
    }


def _numbers(pattern: re.Pattern, text: str) -> list[float]:
    return [float(x) for x in pattern.findall(text)]


def job_facts(evidence: str, sha: str, name: str) -> dict:
    job = _json(_checked(Path(evidence) / "job.json", sha), f"{name} job.json")
    goal = _get(job, name, "goal")
    task = _get(goal, name, "source_wordings", "task")
    if not isinstance(task, str):
        raise ExportError(f"{name}: job.json wording {task!r}")
    return {"sha256": sha, "command_speed_m_s": _get(goal, name, "command", "speed_m_s"),
            "command_distance_m": _get(goal, name, "command", "distance_m"), "wording_task": task,
            "wording_speeds_m_s": _numbers(WORDING_SPEED, task), "wording_route_m": _numbers(WORDING_ROUTE, task)}


def actor_ids(evidence: str, rel: str, sha: str, name: str) -> dict:
    """The actor ids with rows in one episode's telemetry (D6 item 4: a member without rows is not compared)."""
    raw = _checked(Path(evidence) / rel, sha)
    try:
        ids = {row["actor_id"] for row in csv.DictReader(io.StringIO(raw.decode("utf-8")))}
    except (KeyError, UnicodeDecodeError, csv.Error):
        raise ExportError(f"{name}: {rel} has no actor_id column") from None
    return {"actors": len(ids), "barriers": sorted(i for i in ids if i in BARRIERS),
            "guardrail_members": sum(i.startswith(GUARDRAIL_PREFIX) for i in ids)}


def first_frame_rotations(evidence: str, sums: Mapping, bodies: list[str], name: str) -> list[dict]:
    """For a pair whose collider check failed (A20 round 1, PM): the rotation rows of the bodies outside the hazard
    footprint that differ between the two episodes in each episode's first telemetry frame (``rotations.csv``, each
    checked against the sha256 eval_v4 recorded).  Only what differs is carried, field by field, as the file writes it."""
    rows = {}
    for ep, rel in (("hazard", "telemetry/rotations.csv"), ("control", "control/telemetry/rotations.csv")):
        if not isinstance(sums.get(rel), str):
            raise ExportError(f"{name}: no sha256 of {rel} in execution.evidence_sha256")
        raw = _checked(Path(evidence) / rel, sums[rel])
        try:
            table = list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))
        except (UnicodeDecodeError, csv.Error):
            raise ExportError(f"{name}: {rel} is not CSV") from None
        if not table:
            raise ExportError(f"{name}: {rel} has no rows")
        first = table[0]["frame"]
        rows[ep] = {(r["actor_id"], r["part_id"]): r for r in table if r["frame"] == first and r["actor_id"] in bodies}
        rows[ep + "_t"] = table[0]["t"]
    out = []
    for key in sorted(set(rows["hazard"]) | set(rows["control"])):
        h, c = rows["hazard"].get(key), rows["control"].get(key)
        fields = ("qx", "qy", "qz", "qw")
        for f in fields if h and c else ("row",):
            hv, cv = (h or {}).get(f, None if h is None else "present"), (c or {}).get(f, None if c is None else "present")
            if hv != cv:
                out.append({"actor_id": key[0], "part_id": key[1], "field": f, "hazard": hv, "control": cv,
                            "t_hazard": rows["hazard_t"], "t_control": rows["control_t"]})
    return out


def extract_run(res: dict, name: str, spec: Mapping, record: Mapping, items: Mapping) -> dict:
    """The carried fields of one scored run (identity, job, run level, verify_v3, pair, actor rows, both arms)."""
    run_id = _get(res, name, "run_id")
    for path, want in ((("schema",), RUN_SCHEMA), (("task_id",), spec["task_id"]), (("experiment",), EXPERIMENT),
                       (("execution", "role"), ROLE), (("execution", "index"), 0),
                       (("eval_v4_version",), EVAL_V4_VERSION), (("eval_v4_source_sha256",), EVAL_V4_SOURCE_SHA256)):
        _expect(res, name, path, want)
    item = _get(res, name, "template_item", "item_id")
    if item not in spec["items"] or run_id != f"wp5-{item}-s{record['seed']}" or item != record["item_id"]:
        raise ExportError(f"{name}: item {item!r} / run {run_id!r} is not the record's {record['item_id']} s{record['seed']}")
    sheet = _get(res, name, "inputs_sha256", "constraint_sheet")
    if sheet != _get(items, name, item, "constraint_sheet_sha256"):
        raise ExportError(f"{name}: constraint sheet {sheet} is not the MANIFEST's for {item}")
    labels = res["inputs_sha256"].get(LABELS_NAME)
    if labels != LABELS_SHA256:
        raise ExportError(f"{name}: inputs_sha256[{LABELS_NAME}] {labels!r} is not the D3 pin {LABELS_SHA256}")
    key = _get(res, name, "template_item", "cell_key")
    if key != _get(items, name, item, "cell_key"):
        raise ExportError(f"{name}: cell key {key!r} is not the MANIFEST's")
    evidence = _get(res, name, "execution", "evidence_dir")
    sums = _get(res, name, "execution", "evidence_sha256")
    if not isinstance(evidence, str) or not isinstance(sums, dict):
        raise ExportError(f"{name}: no evidence dir / evidence_sha256")
    for rel in ("job.json", "telemetry/actors.csv", "control/telemetry/actors.csv"):
        if not isinstance(sums.get(rel), str) or not _HEX64.fullmatch(sums[rel]):
            raise ExportError(f"{name}: no sha256 of {rel} in execution.evidence_sha256")
    safety = _get(res, name, "safety")
    arms = _get(safety, name, "arms")
    if not isinstance(arms, dict) or sorted(arms) != sorted(ARMS):
        raise ExportError(f"{name}: safety.arms are not {ARMS}")
    v3 = _get(res, name, "adjudication", "verify_v3")
    pair = extract_pair(res, name)
    bs = pair["built_scene"] or {}
    if bs.get("bodies_and_colliders_passed") is False:
        bodies = sorted({d.get("body") for d in bs.get("outside_hazard") or () if isinstance(d, dict)})
        pair["first_frame_rotation_diffs"] = first_frame_rotations(evidence, sums, bodies, name)
    scene_failed = [{"check_id": c.get("check_id"), "subject": c.get("subject")}
                    for c in _get(res, name, "scene", "checks") if c.get("passed") is False]  # type: ignore[union-attr]
    return {
        "run_id": run_id, "item_id": item, "seed": record["seed"], "cell": _get(res, name, "template_item", "cell"),
        "run_json": name, "record_sha256": record["sha256"], "evidence_dir": evidence,
        "job": job_facts(evidence, sums["job.json"], name),
        "run_level": {"overall": _get(res, name, "overall"), "layers": _get(res, name, "layers"),
                      "grade": _get(safety, name, "grade"), "pass": safety.get("pass"),
                      "pass_binary": safety.get("pass_binary"), "scene_status": _get(res, name, "scene", "status"),
                      "scene_failed_checks": scene_failed},
        "verify_v3": {"passed": v3.get("passed"), "run_status": v3.get("run_status"),  # type: ignore[union-attr]
                      "reading": "not a reading", "reason": C_NOTE},
        "minimal_pair": pair,
        "telemetry_actors": {"hazard": actor_ids(evidence, "telemetry/actors.csv", sums["telemetry/actors.csv"], name),
                             "control": actor_ids(evidence, "control/telemetry/actors.csv",
                                                  sums["control/telemetry/actors.csv"], name)},
        "arms": {a: extract_arm(arms[a], f"{name} {a}", a, spec) for a in ARMS},
    }


def collect(scored: Path, adapted: Path, key: str) -> dict:
    """One template's import document (every check passed)."""
    spec = TEMPLATES[key]
    batch = spec["batch"]
    adapted_dir, scored_dir = adapted / batch, scored / batch
    contract = check_no_contract(adapted_dir)
    manifest_doc = _json(_checked(adapted_dir / "MANIFEST.json", spec["manifest_sha256"]), f"{batch} MANIFEST.json")
    records = check_manifest(manifest_doc, spec)
    listed = parse_sums(_checked(scored_dir / "RUNS.SHA256SUMS", spec["sums_sha256"]), spec)
    run_manifests = check_run_manifests(scored, spec, listed)
    logs = check_logs(scored, spec)
    runs = []
    for s in SEEDS:
        try:
            on_disk = sorted(os.listdir(scored_dir / f"s{s}" / "runs"))
        except OSError:
            raise ExportError(f"cannot list {batch}/s{s}/runs") from None
        if on_disk != sorted(listed[s]):
            raise ExportError(f"{batch}/s{s}/runs: the files on disk are not the ones RUNS.SHA256SUMS lists")
        for file, (sha, run_id) in sorted(listed[s].items()):
            if run_id not in records:
                raise ExportError(f"{batch}: scored run {run_id} has no MANIFEST record")
            rec = records[run_id]
            rec_doc = _json(_checked(adapted_dir / rec["file"], rec["sha256"]), f"{batch}/{rec['file']}")
            name = f"{batch}/s{s}/runs/{file}"
            res = _json(_checked(scored_dir / f"s{s}" / "runs" / file, sha), name)
            _expect(rec_doc, rec["file"], ("run_id",), run_id)
            _expect(rec_doc, rec["file"], ("task_id",), spec["task_id"])
            executions = _get(rec_doc, rec["file"], "executions")
            if not isinstance(executions, list) or len(executions) != 1:
                raise ExportError(f"{rec['file']}: not one execution")
            _expect(rec_doc, rec["file"], ("executions", 0, "purpose"), "hazard")
            _expect(res, name, ("execution", "evidence_dir"), _get(rec_doc, rec["file"], "executions", 0, "evidence_dir"))
            runs.append({**extract_run(res, name, spec, rec, manifest_doc["template_items"]), "run_json_sha256": sha})
    if sorted(r["run_id"] for r in runs) != sorted(records):
        raise ExportError(f"{batch}: scored runs are not the MANIFEST records one to one")
    sheets = _get(manifest_doc, batch, "sheets")
    return {
        "schema": SCHEMA, "template": spec["template"], "batch": batch, "runtime": spec["runtime"],
        "runs": sorted(runs, key=lambda r: (r["item_id"], r["seed"])),
        "sources": {
            "runs_sums": {"path": str(scored_dir / "RUNS.SHA256SUMS"), "sha256": spec["sums_sha256"]},
            "run_manifests_digest": run_manifests, "logs_digest": logs,
            "adapted_manifest": {"path": str(adapted_dir / "MANIFEST.json"), "sha256": spec["manifest_sha256"]},
            "converter": {"commit": spec["converter"][0], "source_sha256": spec["converter"][1], "dirty": False},
            "eval_v4": {"version": EVAL_V4_VERSION, "source_sha256": EVAL_V4_SOURCE_SHA256},
            "item_sheets": {"sha256sums": sheets.get("sha256sums"), "sha256sums_sha256": sheets.get("sha256sums_sha256"),
                            "sheets": {i: v["constraint_sheet_sha256"]
                                       for i, v in sorted(manifest_doc["template_items"].items())}},
            "scoring_contract": contract,
        },
    }


def _dumps(doc: Mapping) -> bytes:
    return (json.dumps(doc, indent=1, sort_keys=True, allow_nan=False, ensure_ascii=False) + "\n").encode()


def build(scored: Path, adapted: Path, registration_dir: Path) -> dict[str, bytes]:
    """Import path (under ``OUTPUT_DIR``) -> bytes, after every check (``ExportError`` otherwise)."""
    _checked(registration_dir / REGISTRATION_NAME, REGISTRATION_SHA256)
    deviations_at_export = prefix_checked(registration_dir / DEVIATIONS_NAME, DEVIATIONS_SHA256, DEVIATIONS_BYTES)
    _checked(registration_dir / LABELS_NAME, LABELS_SHA256)
    _checked(registration_dir / SCREEN_NAME, SCREEN_SHA256)
    for cited in (C_NOTE, DEMO_RECORD):
        _checked(Path(cited["path"]), cited["sha256"])
    pins = {"registration": {"file": REGISTRATION_NAME, "sha256": REGISTRATION_SHA256},
            "deviations": {"file": DEVIATIONS_NAME, "pin": "prefix (append-only file)", "sha256": DEVIATIONS_SHA256,
                           "bytes": DEVIATIONS_BYTES, "through": DEVIATIONS_THROUGH,
                           "sha256_at_export": deviations_at_export},
            "labels": {"file": LABELS_NAME, "sha256": LABELS_SHA256},
            "screen": {"file": SCREEN_NAME, "sha256": SCREEN_SHA256},
            "verify_v3_note": C_NOTE, "resume_demo_record": DEMO_RECORD}
    out = {}
    for key in TEMPLATES:
        doc = collect(scored, adapted, key)
        doc["pins"] = pins
        out[f"{key}.json"] = _dumps(doc)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--scored", type=Path, default=SCORED_DEFAULT)
    parser.add_argument("--adapted", type=Path, default=ADAPTED_DEFAULT)
    parser.add_argument("--registration-dir", type=Path, default=REGISTRATION_DIR_DEFAULT)
    args = parser.parse_args(argv)
    try:
        files = build(args.scored, args.adapted, args.registration_dir)
    except (ExportError, OSError, ValueError, KeyError, TypeError) as error:
        print(f"export_wp5_templates: {error!r}", file=sys.stderr)
        return 1
    manifest = args.root / "data/MANIFEST.json"
    for rel, data in files.items():
        key = rel.removesuffix(".json")
        spec = TEMPLATES[key]
        doc = json.loads(data)
        path = args.root / OUTPUT_DIR / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        add_entry(manifest, path, repo=REPO_SLUG, ref=f"{REF}; template {spec['template']}",
                  original_path=f"{args.scored / spec['batch']} and {args.adapted / spec['batch']}",
                  extra={"registration_sha256": REGISTRATION_SHA256, "deviations_sha256": DEVIATIONS_SHA256,
                         "deviations_bytes": DEVIATIONS_BYTES, "deviations_pin": "prefix (append-only file)",
                         "deviations_through": DEVIATIONS_THROUGH,
                         "deviations_sha256_at_export": doc["pins"]["deviations"]["sha256_at_export"],
                         "labels_sha256": LABELS_SHA256, "screen_sha256": SCREEN_SHA256,
                         "runs_sums_sha256": spec["sums_sha256"], "adapted_manifest_sha256": spec["manifest_sha256"],
                         "run_manifests_digest": spec["run_manifests_digest"], "logs_digest": spec["logs_digest"],
                         "converter_commit": spec["converter"][0], "converter_source_sha256": spec["converter"][1],
                         "eval_v4_version": EVAL_V4_VERSION, "eval_v4_source_sha256": EVAL_V4_SOURCE_SHA256,
                         "verify_v3_note_sha256": C_NOTE["sha256"], "resume_demo_record_sha256": DEMO_RECORD["sha256"],
                         "runs": len(doc["runs"])})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
