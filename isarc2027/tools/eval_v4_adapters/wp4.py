"""WP4 rebuild launches (Lane E: v4/wp4-before, v4/wp4-after) -> v3-form run records + eval_v4 run indices.

Input (one phase directory, registrations v4/registration/WP4-before.md section 4, 5, 9 and WP4-after.md section 4, 9):
    <phase>/launches.csv                       one row per ATTEMPT (excluded ones included); `counted` True on the valid
                                               launch of a slot, slot = (round, run_id), at most 3 attempts per slot
    <phase>/launches/<run_id>/rNN-aN/          launch.json (Lane E's per-attempt record, the CSV is built from it) and
                                               evidence/ (the suite output: job.json, telemetry/, control/, ...)
    <phase>/manifest.json | manifest-after.json  the 70 candidates (the selected execution of each dev run) and the
                                               plan (10 rounds x 70 slots)

PM ruling R197 E: a WP4 rebuild is a LEGACY run: it keeps the dev run_id, and eval_v4 v1.1 (ruling R-D10b',
devset.legacy_run) keeps it legacy because the scored job.json scene_sha256 is one of its dev record's. Checked for
every converted launch (refused otherwise), and stricter: the launch's job.json scene_sha256 must equal the job.json
scene_sha256 of the dev record's SELECTED execution (the rebuild is of the selected candidate), the CSV spec_sha256 and
the phase manifest's spec_scene_sha256. Only launches with `counted == True` are converted; every other attempt is
listed in the MANIFEST `excluded` with its CSV `exclusion` (and `status`), never scored.

Record of a counted launch (one per launch). It MIRRORS the run's dev record, so that eval_v4 scores the launch under
the role the dev set scores the archived execution it rebuilds (`selected`; faithfulness compares a selected execution
with its gen0 job, FAITH.deviation and W2-PHYS locked, which a lone `gen0` record would skip):
  run_id, task_id, capability, task_kind, seed   the dev record (eval_v4.devset, allowed keys only); cross-checked with
                          the phase manifest, launches.csv, launch.json and the launch's job.json
  candidates, selection   the dev record's, verbatim ({candidate_id, round, parent_id}; {candidate_id, execution_index,
                          replay_index})
  executions              the dev record's executions in order ({candidate_id, evidence_dir, purpose, seed,
                          perturbations}), except executions[selection.execution_index]: its evidence_dir is the
                          launch's <phase>/launches/<run_id>/rNN-aN/evidence (absolute, normalised) and it carries
                          `verification` (below). The other executions keep the dev evidence_dir and carry no
                          verification (nothing of the dev record's verdict is copied). eval_v4 then scores gen0 +
                          selected exactly as for the dev record: 66 of the 70 runs select their first candidate (gen0
                          and selected are both the launch, two results, `same_execution`), the other 4 score their
                          archived gen0 execution again (an unconfirmable gen0 result) and the launch as `selected`
  status, outcome_code    the launch's own verdict: launch.json `passed` true -> "passed", false -> "failed" (PM R6;
                          anything but a boolean is refused); launch.json `outcome_code` (string or null)
  executions[sel].verification   launch.json verification.{outcome_code, control_outcome_code, control_passed}: the
                          three keys eval_v4.adjudicate reads (R-T9a), nothing else of `verification`

Scoring contract (how WP4 results are read): ONLY the role `selected` (<run_id>__selected__<index>.json) is a WP4
result. `gen0` is never one: for a run whose selection is its gen0 execution (66 of 70) the gen0 result duplicates the
launch (same execution, same evidence); for the 4 runs whose selected candidate is an evolved one
(s31-3ba031d84d3ffd909acf, s31-4daea7a580b2b69bb719, s31-8d523aa7eee1c7374de6, s31-b22676b34701649ad6b0) it is the
ARCHIVED gen0 execution (the dev evidence directory, scored again; always adjudicated unconfirmable since it is not the
execution the verdict is about). MANIFESTs from schema v2 on carry `score_role: "selected"` and
`gen0_archived_run_ids` (the run_ids of the batch whose gen0 result is the archived execution, from the dev records).

Attempts (WP4-before.md section 5, WP4-after.md section 5, fail closed): the attempts of a slot are numbered 1..n with
n <= 3 (an interrupted attempt is renamed and is not an attempt); the counted attempt, when there is one, is the last
(nothing after it); a not-counted attempt has an `exclusion` from EXCLUSIONS (suite_timeout, unity_crash,
harness_defect, suite_failure). Every planned slot must have its counted launch.

Data root: the dev records (and R-D10b''s dev set) are read from eval_v4's own data/ (devset.DATA_ROOT); the CLI refuses
another --data-root unless --allow-test-data-root is given (tests only). MANIFESTs from schema v2 on record it
(`data_root`); the dev-record contents are pinned by their sha256 in `inputs`.

Authoritative verdict source: launch.json (WP4-before.md section 4: every attempt writes launch.json, launches.csv is
the per-attempt summary built from it; only launch.json has control_outcome_code). Fail closed: `passed` a boolean,
`verification` an object with the three keys, codes a string or null, control_passed true / false / null, launch.json
top-level outcome_code and control_passed equal to verification's, control_passed a boolean exactly when the launch has
a control arm (evidence/control/telemetry/actors.csv, eval_v4.evidence's test), and the CSV columns passed,
outcome_code, control_passed equal to launch.json (null = empty cell). Values are compared and copied
programmatically, never printed, logged, put into an error message or into the MANIFEST.

Layout (eval_v4 names a result <run_id>__<role>__<index>.json and refuses an existing target, and a run index holds
one experiment): one run index per (round, experiment), each run_id at most once in it (one counted launch per slot):
    <out_root>/<batch>/records/<run_id>/rNN-aN/record.json        (mirrors launches/<run_id>/rNN-aN)
    <out_root>/<batch>/run_index.rNN.<experiment>.json            run_set <batch>-rNN-<experiment>
    <out_root>/<batch>/MANIFEST.json
One `evaluate --runs <index> --out <own dir>` per index file: 10 rounds x 2 experiments = 20 per phase.

Isolation (R132, R197): of launches.csv only CSV_KEYS_READ (+ CSV_VERDICT_KEYS, compared with launch.json and never
copied) are read, never false_predicates, predicates_differing, verdict_match, safety_violation, ...; of launch.json
only LAUNCH_KEYS_READ and verification's VERIFICATION_KEYS_READ; of the phase manifest only MANIFEST_KEYS_READ (never
archive_passed / archive_outcome_code); of job.json what eval_v4.evidence.read_job parses.
"""

import csv
import io
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from eval_v4 import devset
from eval_v4.adjudicate import PASSED_STATUS
from eval_v4.evidence import EvidenceError, read_job
from tools.eval_v4_adapters import convert as C

KIND = C.WP4_KIND  # "wp4-rebuild"
MANIFEST_SCHEMA = "eval_v4_adapters/wp4_manifest/v2"  # v2: score_role, gen0_archived_run_ids, data_root, rules +3
MANIFEST_SCHEMA_V1 = "eval_v4_adapters/wp4_manifest/v1"  # the published wp4-before / wp4-after (commit 0be49dc)
SCORE_ROLE = "selected"
MAX_ATTEMPTS = 3  # WP4-before.md section 5: at most 3 attempts per slot
EXCLUSIONS = ("suite_timeout", "unity_crash", "harness_defect", "suite_failure")  # WP4-before.md section 5 table
LAUNCHES_CSV = "launches.csv"
LAUNCH_JSON = "launch.json"
EVIDENCE = "evidence"
SOURCE_EXPERIMENT = {"s31": "stage31", "site": "site"}
COMPLETE = "complete"
CSV_KEYS_READ = ("run_id", "round", "attempt", "source", "capability", "task_id", "candidate_id", "status", "counted",
                 "exclusion", "spec_sha256", "dir")
CSV_VERDICT_KEYS = ("passed", "outcome_code", "control_passed")  # compared with launch.json only
LAUNCH_ID_KEYS = ("run_id", "round", "attempt", "source", "capability", "task_id", "candidate_id", "status")
LAUNCH_KEYS_READ = ("schema",) + LAUNCH_ID_KEYS + ("passed", "outcome_code", "control_passed", "verification")
VERIFICATION_KEYS_READ = ("outcome_code", "control_outcome_code", "control_passed")
MANIFEST_KEYS_READ = ("run_id", "source", "task_id", "capability", "task_kind", "seed", "candidate_id",
                      "execution_index", "job_seed", "spec_scene_sha256", "stored_evidence")
DIGITS = re.compile(r"[1-9][0-9]*")


@dataclass(frozen=True)
class Phase:
    manifest_name: str
    manifest_schema: str
    launch_schema: str


PHASES = {
    "before": Phase("manifest.json", "isarc27-wp4-manifest/v1", "isarc27-wp4-launch/v1"),
    "after": Phase("manifest-after.json", "isarc27-wp4-after-manifest/v1", "isarc27-wp4-after-launch/v1"),
}

FIELD_SOURCES = {
    "run_id, task_id, capability, task_kind, seed": "the dev record of the run_id (eval_v4.devset); equal to the phase "
                                                     "manifest, launches.csv, launch.json and job.json",
    "candidates, selection": "the dev record's, verbatim",
    "executions": "the dev record's, verbatim, except executions[selection.execution_index]",
    "executions[selection.execution_index].evidence_dir": "<phase>/launches/<run_id>/rNN-aN/evidence (counted launch)",
    "executions[selection.execution_index].verification": "launch.json verification.{outcome_code, "
                                                          "control_outcome_code, control_passed}, verbatim",
    "status": "launch.json passed: true -> passed, false -> failed (PM R6)",
    "outcome_code": "launch.json outcome_code, verbatim (equal to verification.outcome_code)",
}
RULES = {
    "legacy": "PM R197 E / eval_v4 R-D10b': devset.legacy_run(run_id, job.json scene_sha256) is (True, None) for every "
              "converted launch, and the scene_sha256 equals the dev record's selected execution's job.json "
              "scene_sha256, launches.csv spec_sha256 and the phase manifest's spec_scene_sha256",
    "counted": "only launches.csv counted == True is converted (one per slot (round, run_id), every planned slot); the "
               "other attempts are listed in `excluded` with their exclusion column, not scored",
    "verdict_source": "launch.json (launches.csv is built from it); launches.csv passed / outcome_code / "
                      "control_passed checked equal",
    "layout": "one run index per (round, experiment); a run_id at most once per index, so eval_v4's "
              "<run_id>__<role>__<index>.json targets never collide within one output directory",
    "evaluate": "one `python -m eval_v4 evaluate --runs <index> --out <its own directory>` per index file",
}
RULES_V1_KEYS = tuple(RULES)  # the rules of a v1 MANIFEST, word for word
RULES.update({
    "scoring": "WP4 results are read from role `selected` only; `gen0` duplicates the launch when the dev record "
               "selected its gen0 execution, and is the ARCHIVED gen0 execution (dev evidence, always unconfirmable) "
               "for the runs listed in gen0_archived_run_ids",
    "attempts": "WP4 registrations section 5: per slot, attempts 1..n with n <= 3, the counted attempt last, a "
                "not-counted attempt's exclusion one of suite_timeout, unity_crash, harness_defect, suite_failure",
    "data_root": "the dev records are eval_v4's data/ (devset.DATA_ROOT; another root only with the test-only CLI "
                 "flag); their sha256 are in inputs",
})


@dataclass
class WP4Batch:
    batch: str
    phase: str
    phase_root: Path
    records: list  # [C.Converted], source = {row, dir, round, attempt, launch_json_sha256, job_json_sha256}
    inputs: list = field(default_factory=list)
    rows: int = 0
    planned: int = 0
    excluded: list = field(default_factory=list)
    data_root: str = ""
    gen0_archived_run_ids: list = field(default_factory=list)  # the selected execution is not the gen0 one


# ---- reading -------------------------------------------------------------------------------------------------------

def _positive(text: object, where: str) -> int:
    if not isinstance(text, str) or not DIGITS.fullmatch(text):
        raise C.AdapterError(f"{where} must be a positive integer")
    return int(text)


def read_launches_csv(path: Path) -> list[dict]:
    """The rows of launches.csv, each reduced to CSV_KEYS_READ + CSV_VERDICT_KEYS (every one required)."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise C.AdapterError(f"{path}: cannot read: {exc}") from exc
    reader = csv.reader(io.StringIO(text, newline=""))
    header = next(reader, None)
    wanted = CSV_KEYS_READ + CSV_VERDICT_KEYS
    if header is None or len(set(header)) != len(header) or not set(wanted) <= set(header):
        raise C.AdapterError(f"{path}: the header must name each of {', '.join(wanted)} once")
    pos = {k: header.index(k) for k in wanted}
    rows = []
    for n, raw in enumerate(reader):
        if len(raw) != len(header):
            raise C.AdapterError(f"{path}: row {n} has {len(raw)} cells, the header {len(header)}")
        rows.append({k: raw[i] for k, i in pos.items()})
    return rows


def read_phase_manifest(path: Path, phase: Phase) -> tuple[int, dict, set]:
    """(rounds, {run_id: candidate view}, {(round, run_id)} planned)."""
    if not path.is_file():
        raise C.AdapterError(f"{path}: the phase manifest is missing (is this the right phase?)")
    doc = C._read_strict(path, "the phase manifest")
    if not isinstance(doc, Mapping) or doc.get("schema") != phase.manifest_schema:
        raise C.AdapterError(f"{path}: manifest schema must be {phase.manifest_schema!r}")
    rounds = C._int(doc.get("rounds"), f"{path}: rounds")
    cands = {}
    for n, c in enumerate(doc.get("candidates") or ()):
        if not isinstance(c, Mapping) or any(k not in c for k in MANIFEST_KEYS_READ):
            raise C.AdapterError(f"{path}: candidates[{n}] needs {', '.join(MANIFEST_KEYS_READ)}")
        view = {k: c[k] for k in MANIFEST_KEYS_READ}
        if view["run_id"] in cands:
            raise C.AdapterError(f"{path}: candidate {view['run_id']} is listed twice")
        cands[view["run_id"]] = view
    plan = set()
    for n, p in enumerate(doc.get("plan") or ()):
        if not isinstance(p, Mapping) or p.get("run_id") not in cands:
            raise C.AdapterError(f"{path}: plan[{n}] does not name a candidate")
        slot = (C._int(p.get("round"), f"{path}: plan[{n}].round"), p["run_id"])
        if not 1 <= slot[0] <= rounds or slot in plan:
            raise C.AdapterError(f"{path}: plan[{n}] round out of range or slot listed twice")
        plan.add(slot)
    if plan != {(r, i) for r in range(1, rounds + 1) for i in cands}:
        raise C.AdapterError(f"{path}: the plan is not every candidate in every round")
    return rounds, cands, plan


def _launch_view(lj: Mapping) -> dict:
    out = {k: lj[k] for k in LAUNCH_KEYS_READ if k in lj and k != "verification"}
    v = lj.get("verification")
    out["verification"] = {k: v[k] for k in VERIFICATION_KEYS_READ if k in v} if isinstance(v, Mapping) else v
    return out


def read_launch(launch_dir: Path, phase: Phase, row: Mapping, where: str) -> tuple[dict, str]:
    """(launch.json view, its sha256): schema of the phase, ids equal to the CSV row's."""
    path = launch_dir / LAUNCH_JSON
    if not path.is_file():
        raise C.AdapterError(f"{where}: {path} is missing")
    raw = C._read_strict(path, "launch.json")
    if not isinstance(raw, Mapping):
        raise C.AdapterError(f"{path}: not a JSON object")
    lj = _launch_view(raw)
    if lj.get("schema") != phase.launch_schema:
        raise C.AdapterError(f"{path}: launch.json schema must be {phase.launch_schema!r}")
    for key in LAUNCH_ID_KEYS:
        if key not in lj or str(lj[key]) != row[key]:
            raise C.AdapterError(f"{where}: launch.json {key} is not the CSV row's {key} {row[key]!r}")
    return lj, C.sha256_file(path)


# ---- one counted launch --------------------------------------------------------------------------------------------

def _code(value: object) -> bool:
    return value is None or isinstance(value, str)


def _cell(value: object) -> str:
    """How launches.csv writes a launch.json value (null -> empty cell)."""
    return "" if value is None else str(value)


def launch_verdict(lj: Mapping, row: Mapping, evidence: Path, where: str) -> tuple[bool, object, dict]:
    """(passed, outcome_code, verification{3 keys}) of a counted launch, fail closed (module docstring). No value is
    ever put into a message."""
    passed = lj.get("passed")
    if not isinstance(passed, bool):
        raise C.AdapterError(f"{where}: launch.json passed must be a boolean")
    v = lj.get("verification")
    if not isinstance(v, Mapping):
        raise C.AdapterError(f"{where}: launch.json verification must be an object")
    for key in VERIFICATION_KEYS_READ:
        if key not in v:
            raise C.AdapterError(f"{where}: launch.json verification has no {key}")
    for key in ("outcome_code", "control_outcome_code"):
        if not _code(v[key]):
            raise C.AdapterError(f"{where}: launch.json verification.{key} must be a string or null")
    if not (v["control_passed"] is None or isinstance(v["control_passed"], bool)):
        raise C.AdapterError(f"{where}: launch.json verification.control_passed must be a boolean or null")
    if "outcome_code" not in lj or lj["outcome_code"] != v["outcome_code"] or not _code(lj["outcome_code"]):
        raise C.AdapterError(f"{where}: launch.json outcome_code differs from verification.outcome_code")
    if "control_passed" not in lj or lj["control_passed"] is not v["control_passed"]:
        raise C.AdapterError(f"{where}: launch.json control_passed differs from verification.control_passed")
    has_control = (evidence / "control" / "telemetry" / "actors.csv").is_file()  # evidence.Evidence.has_sub_episode
    if has_control != (v["control_passed"] is not None):
        raise C.AdapterError(f"{where}: a control verdict (control_passed) must be a boolean exactly when the launch "
                             f"has a control arm (evidence/control), and null otherwise")
    for key, value in (("passed", passed), ("outcome_code", lj["outcome_code"]),
                       ("control_passed", lj["control_passed"])):
        if row[key] != _cell(value):
            raise C.AdapterError(f"{where}: launches.csv {key} differs from launch.json {key}")
    return passed, lj["outcome_code"], {k: v[k] for k in VERIFICATION_KEYS_READ}


def _selected_scene_sha256(dev: devset.RunRecord, where: str) -> str:
    execution = dev.executions[dev.selection.execution_index]
    try:
        job, _ = read_job(execution.evidence_dir)
    except (EvidenceError, OSError) as exc:
        raise C.AdapterError(f"{where}: the dev record's selected execution job.json cannot be read: {exc}") from exc
    return job.scene_sha256


def convert_launch(phase_root: Path, row: Mapping, lj: Mapping, cand: Mapping, dev: devset.RunRecord, *,
                   root: Path | str | None = None) -> tuple[dict, str]:
    """(record, job.json sha256) of one counted launch (module docstring)."""
    run_id = row["run_id"]
    where = f"{run_id} {row['dir']}"
    if dev.selection is None or dev.superseded_by is not None:
        raise C.AdapterError(f"{where}: the dev record has no selection or is superseded")
    sel = dev.selection.execution_index
    selected = dev.executions[sel]
    experiment = SOURCE_EXPERIMENT.get(row["source"])
    if experiment != dev.experiment or cand["source"] != row["source"]:
        raise C.AdapterError(f"{where}: source {row['source']!r} is not the dev record's experiment {dev.experiment}")
    want = {"task_id": dev.task_id, "capability": dev.capability, "task_kind": dev.task_kind, "seed": dev.seed,
            "candidate_id": dev.selection.candidate_id, "execution_index": sel, "job_seed": selected.seed,
            "stored_evidence": selected.evidence_dir}
    for key, value in want.items():
        if cand[key] != value:
            raise C.AdapterError(f"{where}: phase manifest {key} {cand[key]!r} is not the dev record's {value!r}")
    for key in ("task_id", "candidate_id", "capability"):
        if row[key] != str(want[key]):
            raise C.AdapterError(f"{where}: launches.csv {key} {row[key]!r} is not the dev record's {want[key]!r}")
    evidence = C.normalised_evidence(str(phase_root / row["dir"] / EVIDENCE), where)
    if not Path(evidence).is_dir():
        raise C.AdapterError(f"{where}: {evidence} is not a directory")
    try:
        job, hashes = read_job(evidence)
    except (EvidenceError, OSError) as exc:
        raise C.AdapterError(f"{where}: job.json cannot be read: {exc}") from exc
    for key, value in (("task_id", dev.task_id), ("capability", dev.capability), ("seed", selected.seed),
                       ("candidate_id", dev.selection.candidate_id)):
        if getattr(job, key) != value:
            raise C.AdapterError(f"{where}: job.json {key} {getattr(job, key)!r} is not the dev record's {value!r}")
    scene = job.scene_sha256
    if not isinstance(scene, str):
        raise C.AdapterError(f"{where}: job.json has no scene_sha256 (R-D10b' cannot tell a legacy run)")
    if scene != row["spec_sha256"] or scene != cand["spec_scene_sha256"]:
        raise C.AdapterError(f"{where}: job.json scene_sha256 differs from launches.csv spec_sha256 or the phase "
                             f"manifest's spec_scene_sha256")
    gen0 = dev.gen0_index
    if gen0 is None or (gen0 != sel and not Path(dev.executions[gen0].evidence_dir).is_dir()):
        raise C.AdapterError(f"{where}: the dev record's gen0 evidence is missing (eval_v4 scores the archived gen0 "
                             f"execution as gen0 of this record)")
    try:
        legacy, note = devset.legacy_run(run_id, scene, root)
    except devset.DevsetError as exc:
        raise C.AdapterError(f"{where}: R-D10b' cannot tell whether the launch is legacy: {exc}") from exc
    if legacy is not True or note is not None:
        raise C.AdapterError(f"{where}: not a legacy run under R-D10b' (run_id in the dev set and job.json "
                             f"scene_sha256 one of its dev record's): PM R197 E needs every WP4 launch legacy")
    if scene != _selected_scene_sha256(dev, where):
        raise C.AdapterError(f"{where}: job.json scene_sha256 is not the dev record's selected execution's (a WP4 "
                             f"launch rebuilds the selected candidate)")
    passed, outcome, verification = launch_verdict(lj, row, Path(evidence), where)
    executions = []
    for e in dev.executions:
        ex = {"candidate_id": e.candidate_id, "evidence_dir": e.evidence_dir, "purpose": e.purpose, "seed": e.seed,
              "perturbations": dict(e.perturbations)}
        if e.index == sel:
            ex["evidence_dir"] = evidence
            ex["verification"] = verification
        executions.append(ex)
    record = {
        "run_id": run_id, "task_id": dev.task_id, "capability": dev.capability, "task_kind": dev.task_kind,
        "seed": dev.seed,
        "candidates": [{"candidate_id": c.candidate_id, "round": c.generation, "parent_id": c.parent_id}
                       for c in dev.candidates],
        "executions": executions,
        "selection": {"candidate_id": dev.selection.candidate_id, "execution_index": sel,
                      "replay_index": dev.selection.replay_index},
        "status": PASSED_STATUS if passed else C.NOT_PASSED_STATUS,
        "outcome_code": outcome,
    }
    return record, hashes["job.json"]


# ---- a phase -------------------------------------------------------------------------------------------------------

def _dev_records(root: Path | str | None) -> dict[str, devset.RunRecord]:
    out: dict[str, devset.RunRecord] = {}
    for r in devset.load_records(root):
        if r.run_id in out:
            raise C.AdapterError(f"two dev records carry run_id {r.run_id}")
        out[r.run_id] = r
    return out


def build_batch(phase: str, phase_root: Path | str, *, batch: str, root: Path | str | None = None) -> WP4Batch:
    """Every launches.csv row checked; the counted ones converted, the others listed as excluded (nothing written)."""
    if phase not in PHASES:
        raise C.AdapterError(f"phase must be one of {sorted(PHASES)}, got {phase!r}")
    spec = PHASES[phase]
    batch = C._plain_name(batch, "batch")
    phase_root = Path(phase_root).resolve()
    manifest_path, csv_path = phase_root / spec.manifest_name, phase_root / LAUNCHES_CSV
    rounds, cands, plan = read_phase_manifest(manifest_path, spec)
    rows = read_launches_csv(csv_path)
    try:
        dev = _dev_records(root)
    except devset.DevsetError as exc:
        raise C.AdapterError(f"the dev records cannot be read: {exc}") from exc
    missing = sorted(set(cands) - set(dev))
    if missing:
        raise C.AdapterError(f"phase manifest run_id(s) without a dev record: {', '.join(missing[:6])}")
    records, excluded, attempts, counted = [], [], set(), {}
    for n, row in enumerate(rows):
        run_id = C._plain_name(row["run_id"], f"{csv_path} row {n} run_id")
        where = f"{csv_path.name} row {n} ({run_id})"
        rnd = _positive(row["round"], f"{where}: round")
        attempt = _positive(row["attempt"], f"{where}: attempt")
        if row["dir"] != f"launches/{run_id}/r{rnd:02d}-a{attempt}":
            raise C.AdapterError(f"{where}: dir {row['dir']!r} is not launches/<run_id>/rNN-aN of its row")
        if (rnd, run_id) not in plan:
            raise C.AdapterError(f"{where}: slot (round {rnd}) is not in the phase manifest's plan")
        if (rnd, run_id, attempt) in attempts:
            raise C.AdapterError(f"{where}: attempt {attempt} of round {rnd} appears twice")
        attempts.add((rnd, run_id, attempt))
        if row["counted"] not in ("True", "False"):
            raise C.AdapterError(f"{where}: counted must be True or False")
        launch_dir = phase_root / row["dir"]
        lj, lj_sha = read_launch(launch_dir, spec, row, where)
        if row["counted"] == "False":
            if row["exclusion"] not in EXCLUSIONS:
                raise C.AdapterError(f"{where}: a launch that is not counted needs its exclusion reason, one of "
                                     f"{', '.join(EXCLUSIONS)} (registration section 5)")
            excluded.append({"run_id": run_id, "round": rnd, "attempt": attempt, "dir": row["dir"],
                             "status": row["status"], "exclusion": row["exclusion"], "row": n})
            continue
        if row["status"] != COMPLETE or row["exclusion"]:
            raise C.AdapterError(f"{where}: a counted launch must have status {COMPLETE!r} and no exclusion")
        if (rnd, run_id) in counted:
            raise C.AdapterError(f"{where}: two counted launches of slot (round {rnd}) (rows {counted[(rnd, run_id)]} "
                                 f"and {n})")
        counted[(rnd, run_id)] = n
        record, job_sha = convert_launch(phase_root, row, lj, cands[run_id], dev[run_id], root=root)
        source = {"row": n, "dir": row["dir"], "round": rnd, "attempt": attempt, "launch_json_sha256": lj_sha,
                  "job_json_sha256": job_sha}
        records.append(C.Converted(run_id, dev[run_id].experiment, dev[run_id].task_id, record, source))
    by_slot: dict[tuple, list[int]] = {}
    for rnd, run_id, attempt in attempts:
        by_slot.setdefault((rnd, run_id), []).append(attempt)
    for (rnd, run_id), numbers in sorted(by_slot.items()):
        last = max(numbers)
        if sorted(numbers) != list(range(1, last + 1)) or last > MAX_ATTEMPTS:
            raise C.AdapterError(f"{run_id} round {rnd}: attempts must be 1..n with n <= {MAX_ATTEMPTS} (registration "
                                 f"section 5), got {sorted(numbers)}")
        if (rnd, run_id) in counted and rows[counted[(rnd, run_id)]]["attempt"] != str(last):
            raise C.AdapterError(f"{run_id} round {rnd}: an attempt after the counted one (the slot is settled by its "
                                 f"first complete attempt)")
    if set(counted) != plan:
        gone = sorted(plan - set(counted))
        raise C.AdapterError(f"{len(gone)} planned slot(s) without a counted launch: "
                             + ", ".join(f"round {r} {i}" for r, i in gone[:6]))
    inputs = [{"role": "launches_csv", "path": str(csv_path), "sha256": C.sha256_file(csv_path)},
              {"role": "phase_manifest", "path": str(manifest_path), "sha256": C.sha256_file(manifest_path)},
              {"role": "devset_run_ids", "path": str(devset.PINNED_RUN_IDS_PATH),
               "sha256": devset.pinned_devset()["_sha256"]}]
    for run_id in sorted(cands):
        path = Path(dev[run_id].record_path)
        inputs.append({"role": f"dev_record:{run_id}", "path": str(path), "sha256": C.sha256_file(path)})
    records.sort(key=lambda c: (c.source["round"], c.experiment, c.run_id))
    excluded.sort(key=lambda e: (e["round"], e["run_id"], e["attempt"]))
    archived = sorted(i for i in cands if dev[i].gen0_index != dev[i].selection.execution_index)
    data_root = str(Path(devset.DATA_ROOT if root is None else root).resolve())
    return WP4Batch(batch, phase, phase_root, records, inputs, len(rows), len(plan), excluded, data_root, archived)


# ---- rendering and writing -----------------------------------------------------------------------------------------

def render_batch(b: WP4Batch) -> C.Rendered:
    files, records, groups = {}, [], {}
    for c in b.records:
        rnd, attempt = c.source["round"], c.source["attempt"]
        rel = f"records/{c.run_id}/r{rnd:02d}-a{attempt}/{C.RECORD_NAME}"
        files[rel] = C.dumps(c.record)
        records.append({"run_id": c.run_id, "round": rnd, "attempt": attempt, "file": rel,
                        "sha256": C.sha256_text(files[rel]), "experiment": c.experiment, "task_id": c.task_id,
                        "source": c.source})
        groups.setdefault((rnd, c.experiment), []).append((c.run_id, rel))
    indices, expected, by_round = [], {}, {}
    for (rnd, experiment), group in sorted(groups.items()):
        ids = [r for r, _ in group]
        if len(ids) != len(set(ids)):
            raise C.AdapterError(f"round {rnd} {experiment}: a run_id twice in one index (output names would collide)")
        name = f"run_index.r{rnd:02d}.{experiment}.json"
        run_set = f"{b.batch}-r{rnd:02d}-{experiment}"
        files[name] = C.dumps(C._index(run_set, experiment, [rel for _, rel in sorted(group)]))
        indices.append({"file": name, "sha256": C.sha256_text(files[name]), "round": rnd, "experiment": experiment,
                        "run_set": run_set, "records": len(group)})
        expected[name] = {"runs": set(ids), "may_be_unscored": set()}
        by_round.setdefault(f"r{rnd:02d}", {})[experiment] = len(group)
    reasons: dict[str, int] = {}
    for e in b.excluded:
        reasons[e["exclusion"]] = reasons.get(e["exclusion"], 0) + 1
    counts = {"launches": b.rows, "planned": b.planned, "counted": len(b.records), "excluded": len(b.excluded),
              "excluded_by_reason": dict(sorted(reasons.items())), "records": len(records), "indices": len(indices),
              "evaluate_invocations": len(indices), "by_round": by_round}
    return C.Rendered(files, records, indices, expected, {"counts": counts})


def write_batch(b: WP4Batch, out_dir: Path | str, *, converter: Mapping, created: str | None = None) -> dict:
    """Write the records, one run index per (round, experiment) and MANIFEST.json into out_dir (must not exist)."""
    out_dir = Path(out_dir).resolve()
    rendered = render_batch(b)

    def manifest_of() -> dict:
        return {
            "schema": MANIFEST_SCHEMA, "batch": b.batch, "kind": KIND, "phase": b.phase,
            "created": created or C._now(), "converter": C._converter_block(converter), "eval_v4": C._eval_v4_block(),
            "score_role": SCORE_ROLE, "gen0_archived_run_ids": b.gen0_archived_run_ids, "data_root": b.data_root,
            "inputs": b.inputs, "rules": RULES, "field_sources": FIELD_SOURCES, "counts": rendered.extra["counts"],
            "excluded": b.excluded, "indices": rendered.indices, "records": rendered.records,
        }

    return C._write_out(out_dir, rendered, manifest_of)


def _input_key(i: Mapping) -> tuple:
    """What `check` compares of an input: role and sha256 always; the path of the phase inputs (the dev-record and
    pinned-list paths depend on the checkout, their contents are pinned by sha256)."""
    keep_path = i.get("role") in ("launches_csv", "phase_manifest")
    return (i.get("role"), i.get("sha256"), i.get("path") if keep_path else None)


def identity_check(published: Path, m: Mapping, *, root: Path | str | None = None) -> dict:
    """Rebuild a published WP4 batch from the phase directory its MANIFEST names; compare records, exclusions, indices,
    bytes, inputs (launches.csv, phase manifest, pinned dev set, dev records), counts, rules and field sources, and for
    a v2 MANIFEST score_role and gen0_archived_run_ids. A v1 MANIFEST (published at 0be49dc) has the RULES_V1_KEYS rules
    only, word for word, and none of the v2 keys. Returns counts; AdapterError on any difference."""
    schema = m.get("schema")
    v2_keys = ("score_role", "gen0_archived_run_ids", "data_root")
    if schema == MANIFEST_SCHEMA_V1:
        want_rules = {k: RULES[k] for k in RULES_V1_KEYS}
        if any(k in m for k in v2_keys):
            raise C.AdapterError(f"{published}: a v1 MANIFEST carries v2 keys")
    elif schema == MANIFEST_SCHEMA:
        want_rules = RULES
    else:
        raise C.AdapterError(f"{published}: MANIFEST schema {schema!r} is not {MANIFEST_SCHEMA_V1} or "
                             f"{MANIFEST_SCHEMA}")
    inputs = {i["role"]: i["path"] for i in m["inputs"]}
    b = build_batch(m["phase"], Path(inputs["launches_csv"]).parent, batch=m["batch"], root=root)
    rendered = render_batch(b)
    if [_input_key(i) for i in b.inputs] != [_input_key(i) for i in m["inputs"]]:
        raise C.AdapterError(f"{published}: the inputs (launches.csv, phase manifest, dev set, dev records) differ "
                             f"from the MANIFEST")
    if rendered.extra["counts"] != m.get("counts"):
        raise C.AdapterError(f"{published}: the counts differ from the MANIFEST")
    if m.get("rules") != want_rules or m.get("field_sources") != FIELD_SOURCES:
        raise C.AdapterError(f"{published}: the rules or field sources differ from this converter's")
    if schema == MANIFEST_SCHEMA and (m.get("score_role") != SCORE_ROLE
                                      or m.get("gen0_archived_run_ids") != b.gen0_archived_run_ids):
        raise C.AdapterError(f"{published}: score_role or gen0_archived_run_ids differ from the MANIFEST")
    if [(r["run_id"], r["file"], r["sha256"]) for r in rendered.records] \
            != [(r["run_id"], r["file"], r["sha256"]) for r in m["records"]]:
        raise C.AdapterError(f"{published}: the rebuilt records differ from the MANIFEST")
    if b.excluded != m.get("excluded"):
        raise C.AdapterError(f"{published}: the excluded launches differ from the MANIFEST")
    if [(i["file"], i["sha256"]) for i in rendered.indices] != [(i["file"], i["sha256"]) for i in m["indices"]]:
        raise C.AdapterError(f"{published}: the rebuilt indices differ from the MANIFEST")
    for rel, text in rendered.files.items():
        if C.sha256_file(published / rel) != C.sha256_text(text):
            raise C.AdapterError(f"{published / rel}: published bytes differ from the rebuilt ones")
    return {"records": len(rendered.records), "indices": len(rendered.indices), "entries": len(rendered.records)}
