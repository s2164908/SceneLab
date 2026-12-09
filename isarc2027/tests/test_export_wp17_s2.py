"""analysis.export_wp17_s2 (A35): every agreement and fact is a stop condition; the real import is reproducible.

The synthetic store is made from the committed import (``data/v4/wp17_s2``: its rows and header) with fake registration
files, a fake exporter and a fake old repository; the real test re-exports Lane C's cold store."""

import copy
import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pytest

import analysis.export_wp17_s2 as export
from analysis.manifest import verify_manifest
from tests.append_only import reproduced_with_recorded_sha

REPO = Path(__file__).resolve().parent.parent
COLD_EXPORT = Path("/mnt/cold/scenelab-isarc27/v4/wp17-s2/export/wp17s2-runs-v1.json")
COMMITTED = REPO / export.OUT_DIR
EXPORTER_BYTES = b"# synthetic exporter\n"
DEVIATIONS_D3 = b"# DEVIATIONS\n## D3\n"
DEVIATIONS_D4 = DEVIATIONS_D3 + b"## D4\n"
PATCHED = ("PINS", "REGISTRATION_FILES", "DEVIATIONS_SHA256", "DEVIATIONS_BYTES", "DEVIATIONS_D3", "EXPORTER")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _dump(doc) -> bytes:
    return (json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode()


@pytest.fixture(autouse=True)
def _restore():
    saved = {name: copy.deepcopy(getattr(export, name)) for name in PATCHED}
    yield
    for name, value in saved.items():
        setattr(export, name, value)


def _committed(name: str) -> dict:
    return json.loads((COMMITTED / name).read_text(encoding="utf-8"))


def _attempts(rows: list[dict], smoke: str = "0.012892") -> list[dict]:
    out = [{"type": "event", "event": "start", "mode": "smoke"},
           {"type": "attempt", "mode": "smoke", "counted": False, "cell": "c02/W4/11", "export_cell": "s2/W4/11",
            "run_id": export.SMOKE["run_id"], "spend": {"actual_cumulative": smoke},
            "evidence_launch": {"dir": "smoke/x", "status": "launched", "tries": 1}}]
    total = Decimal(smoke)
    for row in rows:
        total += Decimal(str(row["cost_usd"]))
        if row["infeasible_for_robot"]:
            launch = ({"dir": None, "status": "no-evidence", "tries": 3} if row["evidence_launch_dir"] is None else
                      {"dir": row["evidence_launch_dir"].removeprefix(export.RAW_ROOT + "/"), "status": "launched",
                       "tries": 1})
        else:
            launch = {"dir": None, "status": "no-op", "tries": None}
        out.append({"type": "attempt", "mode": "counted", "cell": "c02/" + row["cell"].split("/", 1)[1],
                    "export_cell": row["cell"], "run_id": row["run_id"], "run_ids": [row["run_id"]],
                    "record_sha256": row["record_sha256"], "infra_retries": 0, "errored": False, "counted": True,
                    "attempt": 1, "evidence_launch": launch, "spend": {"actual_cumulative": format(total, "f")}})
    return out


class Fixture:
    def __init__(self, tmp_path: Path):
        self.tmp = tmp_path
        self.source, self.registration, self.root = tmp_path / "source", tmp_path / "registration", tmp_path / "root"
        self.rows = _committed("rows.json")["rows"]
        self.header = _committed("header.json")["header"]
        prov = _committed("provenance.json")
        self.commits = [f"{c['sha']} {c['subject']}" for c in prov["run_info"]["commits_since_wp6_checkout"]]
        self.files_changed = copy.deepcopy(prov["git_checks"]["files_changed"])
        self.unlisted: list[str] = []
        self.git_count = None
        self.limited = None
        self.is_ancestor = True
        self.exporter_bytes = EXPORTER_BYTES
        self.deviations = DEVIATIONS_D4
        self.smoke = {"mode": "smoke", "phase": "site", "exhausted": [], "no_valid_run": {},
                      "spend": {"actual_cumulative": "0.012892"}}
        self.counted = {"mode": "counted", "phase": "site", "exhausted": [], "no_valid_run": {},
                        "spend": {"actual_cumulative": "0.389808"}}
        self.attempts = _attempts(self.rows)
        self.r315 = "".join(n + "\n" for n in self.header["notes"] if n.startswith("s2/W"))
        self.tag = (export.EVAL_V4["tag_object"], export.EVAL_V4["commit"])

    # ---------- the static parts: registration, this repository ----------

    def write_static(self):
        self.registration.mkdir()
        files = {}
        for name in export.REGISTRATION_FILES:
            path = self.registration / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(f"sealed {name}\n".encode())
            files[name] = _sha(f"sealed {name}\n".encode())
        export.REGISTRATION_FILES = files
        (self.registration / export.DEVIATIONS_NAME).write_bytes(self.deviations)
        export.DEVIATIONS_SHA256, export.DEVIATIONS_BYTES = _sha(DEVIATIONS_D4), len(DEVIATIONS_D4)
        export.DEVIATIONS_D3 = {"through": "D3", "bytes": len(DEVIATIONS_D3), "sha256": _sha(DEVIATIONS_D3)}
        export.EXPORTER = {**export.EXPORTER, "sha256": _sha(EXPORTER_BYTES)}
        for rel in ("data/v4/wp6/header.json", "data/v4/wp6/provenance.json", "data/v4/wp6/rows.json",
                    "data/v4/wp17_s58/runs.json"):
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((REPO / rel).read_bytes())
        record = self.root / "data/site/records/s31-00000000000000000000.json"
        record.parent.mkdir(parents=True)
        record.write_text("{}\n")
        (self.root / "data/MANIFEST.json").write_text(json.dumps({"schema_version": 1, "files": {}}))

    # ---------- the export ----------

    def doc(self) -> dict:
        header = copy.deepcopy(self.header)
        header["registration"]["deviations"]["sha256"] = export.DEVIATIONS_SHA256
        header["registration"]["files"] = [{"file": n, "sha256": s} for n, s in export.REGISTRATION_FILES.items()]
        header["exporter"] = dict(export.EXPORTER)
        return {**header, "rows": copy.deepcopy(self.rows)}

    def run_info(self, doc: dict) -> dict:
        reg = doc["registration"]
        return {
            **copy.deepcopy(export.RUN_INFO_FACTS),
            "git_head": doc["head"]["site"], "branch": doc["branch"]["site"],
            "runtime_lock_sha256": doc["runtime_lock_sha256"]["site"],
            "models_lock_sha256": doc["models_lock_sha256"]["site"],
            "registration": {k: copy.deepcopy(reg[k]) for k in ("deviation_entries", "deviations", "files",
                                                               "reference_checkout")},
            "deviations": copy.deepcopy(reg["deviations"]), "deviations_sha256": reg["deviations"]["sha256"],
            "template_switch": copy.deepcopy(reg["template_switch"]),
            "feasibility_hook": copy.deepcopy(reg["feasibility_hook"]),
            "eval_v4": {**export.EVAL_V4, "verified_at": "2026-11-19T00:43:47+11:00"},
            "cells": [c["matrix_cell"] for c in export.CELLS.values()],
            "commits_since_wp6_checkout": list(self.commits), "water_rule": "(ii) in base",
            "pm_go": {"counted": "R312"}, "budget": {"clearance": "v4-3b"}, "written_at": "2026-11-19T00:43:47+11:00",
        }

    def write_source(self, doc: dict, run_info: dict | None = None):
        for sub in ("export", "site"):
            (self.source / sub).mkdir(parents=True, exist_ok=True)
        blobs = {
            export.EXPORT_FILE: _dump(doc),
            "site/run_info.json": _dump(self.run_info(doc) if run_info is None else run_info),
            "attempts.jsonl": "".join(json.dumps(a) + "\n" for a in self.attempts).encode(),
            "DONE.site.smoke": _dump(self.smoke),
            "DONE.site.counted": _dump(self.counted),
            export.NOTES_FILE: self.r315.encode(),
            export.NOTE_C_FILE: b"note\n",
        }
        lines = [f"{_sha(blobs[export.EXPORT_FILE])}  wp17s2-runs-v1.json",
                 f"{export.EXPORTER['sha256']}  {export.SUMS_EXPORTER_PATH}"]
        lines += [f"{_sha(data)}  ../{name}" for name, data in blobs.items() if not name.startswith("export/")]
        blobs[export.SUMS_FILE] = ("\n".join(lines) + "\n").encode()
        for name, data in blobs.items():
            (self.source / name).write_bytes(data)
        export.PINS = {name: _sha(blobs[name]) for name in export.PINS}

    # ---------- the old repository (object commands) ----------

    def show(self, repo: Path, spec: str) -> bytes:
        if spec == f"{export.EXPORTER['commit']}:{export.EXPORTER_PATH}":
            return self.exporter_bytes
        raise export.ExportError(f"git show {spec}: no such object")

    def rev_parse(self, repo: Path, spec: str) -> bytes:
        return ((self.tag[1] if spec.endswith("^{commit}") else self.tag[0]) + "\n").encode()

    def git(self, repo: Path, *args: str, stdin: bytes | None = None) -> bytes:
        listed = [c.split()[0] for c in self.commits]
        if args[:2] == ("rev-list", "--count"):
            return f"{self.git_count if self.git_count is not None else len(listed) + len(self.unlisted)}\n".encode()
        if args[0] == "rev-list":
            assert args[1] == f"{export.REFERENCE_CHECKOUT}..{export.HEADER_FACTS['head']['site']}"
            if len(args) > 2:
                assert args[2:] == ("--", *export.SINCE_PATHS)
                return ("\n".join(self.limited if self.limited is not None else listed) + "\n").encode()
            return ("\n".join(listed + self.unlisted) + "\n").encode()
        if args[0] == "diff-tree":
            return ("\n".join(self.files_changed.get(args[-1], ["tests/test_x.py"])) + "\n").encode()
        if args[0] == "merge-base":
            if not self.is_ancestor:
                raise export.ExportError("git merge-base --is-ancestor: rc=1")
            return b""
        raise AssertionError(f"unexpected git call {args}")

    def build(self, doc: dict | None = None, run_info: dict | None = None):
        self.write_source(self.doc() if doc is None else doc, run_info)
        return export.build(self.source, self.registration, self.root, old_repo=self.tmp, show=self.show,
                            rev_parse=self.rev_parse, git=self.git)


@pytest.fixture
def fx(tmp_path):
    fixture = Fixture(tmp_path)
    fixture.write_static()
    return fixture


def _refused(fx, doc=None, match="", run_info=None):
    with pytest.raises(export.ExportError, match=match):
        fx.build(doc, run_info)


def _row(doc: dict, cell: str) -> dict:
    return next(r for r in doc["rows"] if r["cell"] == cell)


def test_synthetic_export_builds_and_writes_registered_files(fx):
    files = fx.build()
    assert sorted(files) == ["header.json", "provenance.json", "rows.json"]
    rows = json.loads(files["rows.json"])["rows"]
    assert [r["cell"] for r in rows] == list(export.CELL_ORDER) and len(rows) == 21
    prov = json.loads(files["provenance.json"])
    assert prov["cost"]["rows_cost_usd"] == "0.376916" and prov["cost"]["batch_usd"] == "0.389808"
    assert prov["evidence_launch"]["s2/W4/11"] == {"status": "no-evidence", "tries": 3}
    assert prov["smoke"]["run_id"] == "s31-4e60411d174606cbc838" and prov["smoke"]["counted"] is False
    assert prov["eval_v4_scoring"]["status"] == "pending (Lane D, eval-v4-v1.3)"
    assert prov["r315_no_evidence"] == export.NO_EVIDENCE
    assert all(v["read"] == "hashed only (sealed)" for v in prov["pins"]["registration_files"].values())
    assert "rows" not in json.loads(files["header.json"])["header"]
    export.write(fx.root, files)
    manifest = json.loads((fx.root / "data/MANIFEST.json").read_text())["files"]
    for name in files:
        assert manifest[f"data/v4/wp17_s2/{name}"]["export_sha256"] == export.PINS[export.EXPORT_FILE]
    assert [p for p in verify_manifest(fx.root / "data/MANIFEST.json", fx.root) if "data/v4/wp17_s2/" in p] == []
    assert fx.build() == files  # deterministic


# ---------- pins ----------


def test_a_changed_source_file_is_refused(fx):
    fx.build()
    (fx.source / "DONE.site.smoke").write_bytes(b"{}")
    with pytest.raises(export.ExportError, match="sha256 is not the pinned"):
        export.build(fx.source, fx.registration, fx.root, old_repo=fx.tmp, show=fx.show, rev_parse=fx.rev_parse,
                     git=fx.git)


def test_a_changed_registration_file_is_refused(fx):
    (fx.registration / "WP17-wordings-v2/site-wp17-v2.json").write_bytes(b"other\n")
    _refused(fx, match="sha256 is not the pinned")


def test_sums_must_list_every_pinned_file_and_the_exporter(fx):
    fx.build()
    sums = (fx.source / export.SUMS_FILE).read_bytes()
    sums = b"\n".join(line for line in sums.splitlines() if b"v4_wp6_export.py" not in line) + b"\n"
    (fx.source / export.SUMS_FILE).write_bytes(sums)
    export.PINS[export.SUMS_FILE] = _sha(sums)
    with pytest.raises(export.ExportError, match="SHA256SUMS does not list exactly"):
        export.build(fx.source, fx.registration, fx.root, old_repo=fx.tmp, show=fx.show, rev_parse=fx.rev_parse,
                     git=fx.git)


def test_deviations_edit_is_refused_and_an_append_is_kept(fx):
    (fx.registration / export.DEVIATIONS_NAME).write_bytes(b"# DEVIATIONS\n## D3 edited\n## D4\n")
    _refused(fx, match="pinned prefix")
    (fx.registration / export.DEVIATIONS_NAME).write_bytes(DEVIATIONS_D4 + b"## D5\n")
    dev = json.loads(fx.build()["provenance.json"])["pins"]["deviations"]
    assert dev["sha256_at_export"] == _sha(DEVIATIONS_D4 + b"## D5\n") and dev["sha256"] == export.DEVIATIONS_SHA256


def test_the_export_s_deviations_sha_must_be_the_d4_pin(fx):
    doc = fx.doc()
    doc["registration"]["deviations"]["sha256"] = _sha(DEVIATIONS_D4 + b"## D5\n")
    _refused(fx, doc, "registration.deviations")


def test_deviations_must_start_with_a33_s_d3_prefix(fx):
    export.DEVIATIONS_D3 = {**export.DEVIATIONS_D3, "sha256": _sha(b"another D3")}
    _refused(fx, match="pinned prefix")


def test_a_later_append_changes_only_the_sha_at_export_and_the_real_test_tolerates_just_that(fx):
    """The committed provenance records the whole DEVIATIONS file's sha at the export; a re-export after a later append
    differs in that one value (``tests.append_only``), and an edited committed value is refused."""
    committed = fx.build()
    (fx.registration / export.DEVIATIONS_NAME).write_bytes(DEVIATIONS_D4 + b"## D5 appended later\n")
    again = fx.build()
    assert {n for n in again if again[n] != committed[n]} == {"provenance.json"}
    recorded = json.loads(committed["provenance.json"])["pins"]["deviations"]["sha256_at_export"]
    live = json.loads(again["provenance.json"])["pins"]["deviations"]["sha256_at_export"]
    assert recorded == export.DEVIATIONS_SHA256 != live == _sha(DEVIATIONS_D4 + b"## D5 appended later\n")
    assert reproduced_with_recorded_sha(again["provenance.json"], recorded, live, export.DEVIATIONS_SHA256) \
        == committed["provenance.json"]
    with pytest.raises(AssertionError, match="neither the pinned prefix's nor the live file's"):
        reproduced_with_recorded_sha(again["provenance.json"], _sha(b"edited"), live, export.DEVIATIONS_SHA256)


def test_eval_v4_tag_must_be_this_repository_s(fx):
    fx.tag = ("0" * 40, export.EVAL_V4["commit"])
    _refused(fx, match="eval-v4-v1.2")


# ---------- the header ----------


def test_schema_is_the_agreed_one(fx):
    doc = fx.doc()
    doc["schema_version"] = "isarc27-v4-wp6-runs/v1"
    _refused(fx, doc, "schema_version")


def test_top_level_keys_are_the_agreed_ones(fx):
    doc = fx.doc()
    doc["extra"] = 1
    _refused(fx, doc, "top-level keys")


@pytest.mark.parametrize("field", ["branch", "head", "runtime_lock_sha256", "models_lock_sha256", "unity_project_clean"])
def test_header_objects_have_exactly_site(fx, field):
    doc = fx.doc()
    doc[field]["stage31"] = doc[field]["site"]
    _refused(fx, doc, "exactly the key site")


def test_runtime_lock_must_be_wp6_s(fx):
    header = json.loads((fx.root / "data/v4/wp6/header.json").read_text())
    header["header"]["runtime_lock_sha256"]["site"] = "0" * 64
    (fx.root / "data/v4/wp6/header.json").write_text(json.dumps(header))
    _refused(fx, match="not WP6's site lock")


def test_old_record_source_must_be_null(fx):
    doc = fx.doc()
    doc["old_record_source"] = {"root": "data", "commit": "0" * 40}
    _refused(fx, doc, "old_record_source")


@pytest.mark.parametrize("key, value", [
    ("deviation_entries", ["D3"]),
    ("reference_checkout", "0" * 40),
    ("template_switch", {"commit": "0" * 40}),
    ("feasibility_hook", {"commit": "0" * 40}),
])
def test_registration_is_compared_to_the_pins_and_wp6(fx, key, value):
    doc = fx.doc()
    doc["registration"][key] = value
    _refused(fx, doc, f"registration.{key}")


def test_registration_files_must_be_the_three_pins(fx):
    doc = fx.doc()
    doc["registration"]["files"] = doc["registration"]["files"][:2]
    _refused(fx, doc, "registration.files")


def test_exporter_block_pinned(fx):
    doc = fx.doc()
    doc["exporter"]["checkout_head"] = "0" * 40
    _refused(fx, doc, "exporter")


def test_exporter_file_sha_from_git_show(fx):
    fx.exporter_bytes = b"# another exporter\n"
    _refused(fx, match="sha256 is not")


def test_exporter_commit_must_lie_on_the_history(fx):
    fx.is_ancestor = False
    _refused(fx, match="is-ancestor")


# ---------- run_info and git ----------


@pytest.mark.parametrize("key, value", [("run_id_salt", "wp6-rerun-v1"), ("physics_lock", False), ("memory", "on"),
                                        ("base", "0" * 40)])
def test_run_info_facts(fx, key, value):
    info = fx.run_info(fx.doc())
    info[key] = value
    _refused(fx, run_info=info, match=key)


def test_run_info_cells_are_the_21_matrix_cells(fx):
    info = fx.run_info(fx.doc())
    info["cells"] = info["cells"][:-1]
    _refused(fx, run_info=info, match="21 matrix cells")


def test_run_info_registration_must_be_the_export_s(fx):
    info = fx.run_info(fx.doc())
    info["registration"]["deviation_entries"] = ["D4"]
    _refused(fx, run_info=info, match="registration differs")


def test_commit_count_differs_from_the_recorded(fx):
    fx.commits = fx.commits[:4]
    _refused(fx, match="4 commits since the WP6 checkout")


def test_git_count_is_pinned(fx):
    fx.git_count = 6
    _refused(fx, match="not the pinned 5")


def test_recorded_list_must_be_gits_path_limited_list(fx):
    fx.limited = [c.split()[0] for c in fx.commits][::-1]
    _refused(fx, match="rev-list")


def test_no_commit_since_the_wp6_checkout_touches_the_runtime(fx):
    sha = fx.commits[1].split()[0]
    fx.files_changed[sha] = ["src/scenelab/stage31/feasibility_v4.py"]
    _refused(fx, match="touches the runtime")


def test_an_unlisted_commit_must_change_only_tests(fx):
    fx.unlisted = ["e" * 40]
    fx.git_count = 6
    export_commits = export.GIT_COMMITS
    export.GIT_COMMITS = 6
    try:
        fx.files_changed["e" * 40] = ["scripts/other.py"]
        _refused(fx, match="only paths under tests/")
        fx.files_changed["e" * 40] = ["tests/test_y.py"]
        prov = json.loads(fx.build()["provenance.json"])
        assert prov["git_checks"]["unlisted_only_tests"] == ["e" * 40]
    finally:
        export.GIT_COMMITS = export_commits


# ---------- rows ----------


def test_row_count_off_is_refused(fx):
    """20 rows with every count made consistent: only the fact stop (21 rows) is left to fire."""
    doc = fx.doc()
    doc["rows"] = doc["rows"][:-1]  # s2/W10/33, hook-ended
    counts = doc["counts"]
    counts.update(counted_runs=20, hook_ended_runs=18)
    counts["per_family"]["s2"].update(counted=20, hook_ended=18)
    counts["per_family"]["s2"]["hook"]["judged"] = 18
    _refused(fx, doc, "export: 20 rows, not 21$")


@pytest.mark.parametrize("field, value", [("old_run_id", "s31-" + "a" * 20), ("old_record_sha256", "a" * 64),
                                          ("old_supersedes", "s31-" + "b" * 20)])
def test_a_non_null_old_field_is_refused(fx, field, value):
    doc = fx.doc()
    doc["rows"][3][field] = value
    _refused(fx, doc, f"{field} is not null")


def test_batch_must_be_wp17_s2(fx):
    doc = fx.doc()
    doc["rows"][0]["batch"] = "wp6"
    _refused(fx, doc, "batch")


def test_a_cell_outside_d4_is_refused(fx):
    doc = fx.doc()
    doc["rows"][0].update(cell="s2/W3/11", task_id="i27-s2-w3", wording_unit="s2/W3")
    _refused(fx, doc, "not one of the 21 cells")


def test_task_id_must_be_the_cell_s(fx):
    doc = fx.doc()
    doc["rows"][0]["task_id"] = "i27-s2-w5"
    _refused(fx, doc, "task_id")


def test_a_hook_ended_run_without_evidence_must_be_an_r315_cell(fx):
    doc = fx.doc()
    _row(doc, "s2/W7/11").update(evidence_launch_dir=None, selected_execution=None)
    _refused(fx, doc, "R315")


def test_an_r315_cell_with_a_launch_is_refused(fx):
    doc = fx.doc()
    row = _row(doc, "s2/W5/11")
    row.update(evidence_launch_dir=row["evidence_dir"] + "/evidence-launch",
               selected_execution={"role": "gen0", "exec_index": 0})
    _refused(fx, doc, "evidence launch")


def test_hook_run_with_evidence_launch_reads_gen0_0(fx):
    doc = fx.doc()
    _row(doc, "s2/W4/22")["selected_execution"] = None
    _refused(fx, doc, "gen0, 0")


def test_margins_as_d2_states_them(fx):
    doc = fx.doc()
    _row(doc, "s2/W4/22")["worst_margin_m"] = -0.6
    _refused(fx, doc, "worst_margin_m")
    doc = fx.doc()
    _row(doc, "s2/W8/11")["worst_margin_m"] = -0.6
    _refused(fx, doc, "margins on a row")


def test_run_ids_disjoint_from_wp6_and_wp17_s58(fx):
    wp6_id = json.loads((REPO / "data/v4/wp6/rows.json").read_text())["rows"][0]["run_id"]
    doc = fx.doc()
    _row(doc, "s2/W8/11")["run_id"] = wp6_id  # a MODEL_REFUSAL row: no evidence launch path to follow
    _row(doc, "s2/W8/11")["evidence_dir"] = f"{export.RAW_ROOT}/site/raw/runs/{wp6_id}/evidence"
    _refused(fx, doc, "also a WP6 run id")
    s58_id = json.loads((REPO / "data/v4/wp17_s58/runs.json").read_text())["runs"][0]["run_id"]
    assert export.prior_run_ids(fx.root)[s58_id] == "WP17 s5/s8"


def test_counts_must_be_the_rows(fx):
    doc = fx.doc()
    doc["counts"]["per_family"]["s2"]["hook"]["judged"] = 18
    _refused(fx, doc, "counts")


def test_a_counts_family_other_than_s2_is_refused(fx):
    doc = fx.doc()
    doc["counts"]["per_family"]["c02"] = doc["counts"]["per_family"]["s2"]
    _refused(fx, doc, "counts")


def test_an_infra_retry_is_refused(fx):
    doc = fx.doc()
    doc["rows"][0]["infra_retries"] = 1
    fx.attempts = _attempts(doc["rows"])
    _refused(fx, doc, "infra retry")


# ---------- R315, cost, attempts ----------


def test_r315_lines_must_be_the_no_evidence_rows(fx):
    fx.r315 = fx.r315.replace("s31-cd57da99b2bfcd3ae7c1", "s31-" + "0" * 20, 1)
    _refused(fx, match="export-notes-R315.txt")


def test_r315_lines_must_be_in_the_export_s_notes(fx):
    doc = fx.doc()
    doc["notes"] = [n for n in doc["notes"] if not n.startswith("s2/W4/11")]
    _refused(fx, doc, "not in the export's notes")


def test_cost_sum_off_is_refused(fx):
    fx.counted["spend"]["actual_cumulative"] = "0.389809"
    _refused(fx, match="rows .* \\+ smoke .* is not the batch total")


def test_cost_must_be_c_s_numbers(fx):
    doc = fx.doc()
    doc["rows"][0]["cost_usd"] = 0.02293
    fx.attempts = _attempts(doc["rows"])
    fx.counted["spend"]["actual_cumulative"] = "0.390808"
    _refused(fx, doc, "rows_cost_usd")


def test_attempts_spend_increment_must_be_cost_usd(fx):
    fx.attempts[3]["spend"]["actual_cumulative"] = "0.050000"
    _refused(fx, match="spend increment")


def test_the_smoke_attempt_is_the_pinned_one(fx):
    fx.attempts[1]["run_id"] = "s31-" + "1" * 20
    _refused(fx, match="smoke attempt")


def test_driver_cells_map_to_export_cells(fx):
    fx.attempts[2]["cell"] = "c02/W5/11"
    _refused(fx, match="is not a cell of D4")


def test_no_evidence_needs_three_failed_tries(fx):
    entry = next(a for a in fx.attempts if a.get("export_cell") == "s2/W4/11" and a["mode"] == "counted")
    entry["evidence_launch"]["tries"] = 2
    _refused(fx, match="3 failed tries")


# ---------- the real import ----------


@pytest.mark.skipif(not COLD_EXPORT.is_file(), reason="needs /mnt/cold")
def test_real_export_reproduces_the_committed_import():
    # WP17-wordings DEVIATIONS is append-only: provenance.json records its whole-file sha at export time, so a later
    # append (D5, ...) changes a re-export's value and nothing else.  The committed value must be the pinned prefix's sha
    # (the file as it was at export) or the live file's; every other byte must reproduce (tests/append_only.py).
    files = export.build(export.SOURCE_DEFAULT, export.REGISTRATION_DIR_DEFAULT, REPO)
    committed = json.loads((COMMITTED / "provenance.json").read_bytes())["pins"]["deviations"]
    live = json.loads(files["provenance.json"])["pins"]["deviations"]["sha256_at_export"]
    files["provenance.json"] = reproduced_with_recorded_sha(files["provenance.json"], committed["sha256_at_export"], live,
                                                            export.DEVIATIONS_SHA256)
    for name, data in files.items():
        assert (COMMITTED / name).read_bytes() == data, name
    rows = json.loads(files["rows.json"])["rows"]
    assert len(rows) == 21 and all(r["counted"] and not r["errored"] and r["attempt"] == 1 for r in rows)
    codes = [r["result_code"] for r in rows]
    assert (codes.count("INFEASIBLE_FOR_ROBOT"), codes.count("MODEL_REFUSAL")) == (19, 2)
    assert [r["cell"] for r in rows if r["evidence_launch_dir"] is not None] == list(export.WITH_EVIDENCE)
    prov = json.loads(files["provenance.json"])
    assert prov["cost"] == {**prov["cost"], "rows_cost_usd": "0.376916", "smoke_usd": "0.012892", "batch_usd": "0.389808"}
    assert prov["git_checks"]["rev_list_count"] == 5 and prov["git_checks"]["unlisted_only_tests"] == []


def test_committed_import_shape():
    rows = _committed("rows.json")
    header = _committed("header.json")["header"]
    prov = _committed("provenance.json")
    assert rows["export_schema"] == export.EXPORT_SCHEMA and len(rows["rows"]) == 21
    assert header["old_record_source"] is None and header["eval_v4"]["tag"] == "eval-v4-v1.2"
    assert prov["pins"]["deviations"]["sha256_at_export"] in {export.DEVIATIONS_SHA256}
    assert prov["eval_v4_scoring"]["status"] == export.EVAL_V4_SCORING
    assert prov["derived"]["no_evidence"] == [c for c in export.CELL_ORDER if c in export.NO_EVIDENCE]
