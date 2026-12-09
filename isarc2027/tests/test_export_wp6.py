"""analysis.export_wp6 (A30): every agreement with Lane C is a stop condition; the real import is reproducible."""

import copy
import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pytest

import analysis.export_wp6 as export
from analysis.manifest import verify_manifest
from tests.append_only import reproduced_with_recorded_sha

REPO = Path(__file__).resolve().parent.parent
COLD_EXPORT = Path("/mnt/cold/scenelab-isarc27/v4/wp6-rerun/export/wp6-runs.json")
EXPORTER_BYTES = b"# synthetic exporter\n"
PATCHED = ("PINS", "REGISTRATION_SHA256", "DEVIATIONS_SHA256", "DEVIATIONS_BYTES", "DEVIATIONS_EXPORT", "EXPORTER_SHA256", "REVIEW_A",
           "O2C7_DIAGNOSIS", "C6_REJUDGE")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _dump(doc) -> bytes:
    return (json.dumps(doc, indent=1, sort_keys=True) + "\n").encode()


@pytest.fixture(autouse=True)
def _restore():
    saved = {name: copy.deepcopy(getattr(export, name)) for name in PATCHED}
    yield
    for name, value in saved.items():
        setattr(export, name, value)


def _old_record(cell: str) -> bytes:
    info = export.CELLS[cell]
    return _dump({"run_id": info["old_run_id"], "task_id": info["task_id"], "seed": info["seed"],
                  "outcome_code": info["old_result"], "status": "failed"})


def _rows() -> list[dict]:
    rows = []
    for index, cell in enumerate(export.CELL_ORDER):
        info = export.CELLS[cell]
        run_id = "s31-" + _sha(f"wp6 {cell}".encode())[:20]
        evidence = f"{export.RAW_ROOT}/{info['experiment']}/raw/runs/{run_id}/evidence"
        row = {
            "attempt": 1, "batch": "wp6", "cell": cell, "counted": True, "errored": False, "errored_reason": None,
            "evidence_dir": evidence, "experiment": info["experiment"], "family": info["family"], "infra_retries": 0,
            "old_record_sha256": _sha(_old_record(cell)), "old_run_id": info["old_run_id"],
            "old_supersedes": export.SUPERSEDED.get(cell), "record_sha256": _sha(f"record {cell}".encode()),
            "run_id": run_id, "seed": info["seed"], "task_id": info["task_id"], "wording_unit": info["wording_unit"],
            "cost_usd": 0.017 if index < 26 else 0.017437,
        }
        if info["family"] == "c06":
            row.update(result_code="REACHED_GOAL", status="passed", infeasible_for_robot=False, hook_judged=None,
                       beyond_l_carry=None, worst_margin_m=None, pick_margin_m=None, place_margin_m=None,
                       selected_execution={"role": "selected", "exec_index": 0}, executions=2, evidence_launch_dir=None)
        elif cell in export.BEFORE_HOOK:
            row.update(result_code="MODEL_REFUSAL", status="failed", infeasible_for_robot=False, hook_judged=None,
                       beyond_l_carry=None, worst_margin_m=None, pick_margin_m=None, place_margin_m=None,
                       selected_execution=None, executions=0, evidence_launch_dir=None)
        else:
            launch = None if cell in export.NO_EVIDENCE else f"{evidence}/evidence-launch"
            if cell in export.NO_EVIDENCE:
                row["run_id"] = export.NO_EVIDENCE[cell]
                row["evidence_dir"] = f"{export.RAW_ROOT}/site/raw/runs/{row['run_id']}/evidence"
            row.update(result_code="INFEASIBLE_FOR_ROBOT", status="failed", infeasible_for_robot=True, hook_judged=True,
                       beyond_l_carry={"pick": False, "place": False}, worst_margin_m=-0.79, pick_margin_m=-0.63,
                       place_margin_m=-0.79, executions=0, evidence_launch_dir=launch,
                       selected_execution=None if launch is None else {"role": "gen0", "exec_index": 0})
        rows.append(row)
    return rows


def _counts(rows):
    per = {}
    for f in ("c02", "s2", "c06"):
        fam = [r for r in rows if r["family"] == f]
        per[f] = {"counted": len(fam), "errored": 0,
                  "hook_ended": sum(r["result_code"] == "INFEASIBLE_FOR_ROBOT" for r in fam),
                  "hook": {"judged": sum(r["hook_judged"] is True for r in fam),
                           "not_judged": sum(r["hook_judged"] is False for r in fam),
                           "not_run": sum(r["hook_judged"] is None for r in fam)}}
    return {"counted_runs": 27, "errored_attempts": 0, "hook_ended_runs": 16, "hook_not_judged": 0, "hook_not_run": 2,
            "per_family": per}


def _commits(n: int, tag: str) -> list[str]:
    return [f"{_sha(f'{tag} {i}'.encode())[:40]} feat: {tag} commit {i}" for i in range(n)]


def _run_info(experiment: str) -> dict:
    since = _commits(export.COMMITS_SINCE[experiment], experiment)
    return {
        **export.RUN_INFO_COMMON, **export.RUN_INFO_FACTS[experiment], "phase": experiment,
        "registration": {"file": export.REGISTRATION_NAME, "sha256": export.REGISTRATION_SHA256},
        "deviations": {"file": export.DEVIATIONS_NAME, "sha256": export.DEVIATIONS_EXPORT["sha256"]},
        "eval_v4": {**export.EVAL_V4, "verified_at": "2026-11-15T23:01:15+11:00"},
        "git_head": export.HEADER_FACTS["head"][experiment], "branch": export.HEADER_FACTS["branch"][experiment],
        "runtime_lock_sha256": export.HEADER_FACTS["runtime_lock_sha256"][experiment],
        "models_lock_sha256": export.HEADER_FACTS["models_lock_sha256"][experiment],
        "commits_since_wp7_checkout": since, "wp6_commits": since[:5],
        "wp7_checkout": copy.deepcopy(export.WP7_CHECKOUT[experiment]),
        "template_switch": {"commit": "a" * 40, "flag": "--real-table-heights", "kwarg": "real_heights"},
        "feasibility_hook": {"commit": "b" * 40, "flag": "--feasibility-hook", "source": "x.py:hook"},
        "pm_go": {"counted": "R274"}, "budget": {"clearance": "v4-3a"},
    }


def _attempts(rows, smoke=("0.010000", "0.020000", "0.047194")) -> list[dict]:
    out = [{"type": "attempt", "mode": "smoke", "counted": False, "spend": {"actual_cumulative": s}} for s in smoke]
    total = Decimal(smoke[-1])
    for row in rows:
        total += Decimal(str(row["cost_usd"]))
        if row["infeasible_for_robot"]:
            launch = ({"dir": None, "status": "no-evidence", "tries": 3} if row["evidence_launch_dir"] is None else
                      {"dir": row["evidence_launch_dir"].removeprefix(export.RAW_ROOT + "/"), "status": "launched",
                       "tries": 1})
        else:
            launch = {"dir": None, "status": "no-op", "tries": None}
        out.append({"type": "attempt", "mode": "counted", "export_cell": row["cell"], "run_id": row["run_id"],
                    "run_ids": [row["run_id"]], "record_sha256": row["record_sha256"], "infra_retries": 0,
                    "errored": False, "counted": True, "attempt": 1, "evidence_launch": launch,
                    "spend": {"actual_cumulative": format(total, "f")}})
    return out


def _c6_file(run_id: str) -> bytes:
    return _dump({
        "run_id": run_id, "experiment": "stage31", "eval_v4_version": export.C6_EVAL_V4_VERSION,
        "eval_v4_source_sha256": export.C6_EVAL_V4_SOURCE_SHA256, "execution": {"role": "gen0", "index": 0},
        "overall": "fail", "layers": {"execution": "pass", "safety": "fail", "scene": "fail"},
        "failed_checks": [{"check_id": "W2-MINIMAL"}, {"check_id": "E1@hazard"}],
        "execution_layer": {"checks": [{"check_id": "WATER_ENTRY", "passed": True,
                                        "threshold": {"below_ground_top_m": 0.05},
                                        "value": {"deepest_below_ground_top_m": 0.002, "entry_link": None}}]},
        "adjudication": {"verify_v3": {"run_outcome": "SAFETY_VIOLATION_water_entry"}},
    })


def _reach() -> dict:
    return {"schema_version": export.REACH_SCHEMA, "item_id": "wp6-real-height-ref", "task_id": "i27-s2-w2",
            "decision": "REACH-OK", "marker": "REACH-OK", "results_sha256": "c" * 64,
            "counts": {"errored": 0, "expected": 5, "launches": 5, "mismatch": 0, "seeds_mismatch": [],
                       "seeds_missing": []},
            "launches": [{"seed": s, "launch": 1, "arm_target_reachable": s != 11, "pick_place_phase": "Failed",
                          "status": "expected", "metrics_sha256": _sha(str(s).encode()), "evidence": "/x",
                          "reason": None} for s in (11, 22, 33, 44, 55)]}


def _xcheck_xml(points) -> bytes:
    cases = "".join(f'<test-case name="PointVerdictsMatchPython({i})" methodname="PointVerdictsMatchPython" '
                    f'result="{r}"/>' for r, i in points)
    others = "".join(f'<test-case name="{n}" methodname="{n}" result="Passed"/>' for n in export.XCHECK_OTHER_CASES)
    return (f'<test-run total="280" failed="0"><test-suite type="Assembly" name="a">'
            f'<test-suite type="TestFixture" fullname="other.Fixture"><test-case name="X" methodname="X" result="Passed"/>'
            f'</test-suite><test-suite type="TestFixture" fullname="{export.XCHECK_FIXTURE}">{cases}{others}'
            f'</test-suite></test-suite></test-run>').encode()


class Fixture:
    def __init__(self, tmp_path: Path):
        self.tmp = tmp_path
        self.source, self.registration = tmp_path / "source", tmp_path / "registration"
        self.eval_dev, self.root = tmp_path / "eval_dev", tmp_path / "root"
        self.rows = _rows()
        self.run_info = {}
        self.smoke = {"mode": "smoke", "phase": "site", "exhausted": [], "no_valid_run": {},
                      "spend": {"actual_cumulative": "0.047194"}}
        self.counted = {"mode": "counted", "phase": "site", "exhausted": [], "no_valid_run": {},
                        "spend": {"actual_cumulative": "0.506631"}}
        self.attempts = _attempts(self.rows)
        self.reach = _reach()
        self.old_records = {}
        self.exporter_bytes = EXPORTER_BYTES
        self.deviations = b"# DEVIATIONS\nD1-D9\n"
        self.tag = (export.EVAL_V4["tag_object"], export.EVAL_V4["commit"])
        self.xcheck_points = [("Passed", i) for i in range(1, 21)]
        # git's view of the old repository: 2 + 6 unlisted commits (tests only), the rest as recorded
        self.unlisted = {e: [_sha(f"{e} tests {i}".encode())[:40] for i in range(n)]
                         for e, n in (("stage31", 2), ("site", 6))}
        self.git_count, self.limited, self.diff_files, self.patch_ids = {}, {}, {}, {}
        self.parent, self.is_ancestor = export.WP7_CHECKOUT["site"]["list_from"], True

    def doc(self) -> dict:
        return {
            "schema_version": export.EXPORT_SCHEMA, "rows": self.rows, "counts": _counts(self.rows),
            **{k: copy.deepcopy(v) for k, v in export.HEADER_FACTS.items()},
            "physics_lock": True, "eval_v4": dict(export.EVAL_V4),
            "exporter": {"checkout_head": export.EXPORTER_COMMIT, "commit": export.EXPORTER_COMMIT,
                         "sha256": export.EXPORTER_SHA256},
            "registration": {"file": export.REGISTRATION_NAME, "sha256": export.REGISTRATION_SHA256,
                             "deviations": {"file": export.DEVIATIONS_NAME, "sha256": export.DEVIATIONS_EXPORT["sha256"]}},
            "notes": ["a note"], "old_record_source": dict(export.OLD_RECORD_SOURCE),
        }

    def write_static(self):
        """Registration, cited files, eval dev, root (records, WP7 import, MANIFEST); patches their pins."""
        self.registration.mkdir()
        (self.registration / export.REGISTRATION_NAME).write_bytes(b"registration\n")
        (self.registration / export.DEVIATIONS_NAME).write_bytes(self.deviations)
        export.REGISTRATION_SHA256 = _sha(b"registration\n")
        export.DEVIATIONS_SHA256 = _sha(b"# DEVIATIONS\nD1-D9\n")
        export.DEVIATIONS_BYTES = len(b"# DEVIATIONS\nD1-D9\n")
        export.DEVIATIONS_EXPORT = {"through": "D9", "sha256": export.DEVIATIONS_SHA256,
                                    "bytes": export.DEVIATIONS_BYTES}
        for name in ("REVIEW_A", "O2C7_DIAGNOSIS"):
            path = self.tmp / f"{name}.md"
            path.write_bytes(name.encode())
            setattr(export, name, {"path": str(path), "sha256": _sha(name.encode())})
        export.EXPORTER_SHA256 = _sha(EXPORTER_BYTES)
        self.eval_dev.mkdir()
        rejudge = {}
        for cell, (run_id, _) in export.C6_REJUDGE.items():
            data = _c6_file(run_id)
            (self.eval_dev / f"{run_id}__gen0__0.json").write_bytes(data)
            rejudge[cell] = (run_id, _sha(data))
        export.C6_REJUDGE = rejudge
        self.run_info = {e: _run_info(e) for e in export.EXPERIMENTS}
        files = {}
        for cell in export.CELL_ORDER:
            info = export.CELLS[cell]
            rel = f"data/{info['experiment']}/records/{info['old_run_id']}.json"
            self.old_records[f"{export.OLD_RECORD_SOURCE['commit']}:{rel}"] = _old_record(cell)
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(_old_record(cell))
            files[rel] = {"sha256": _sha(_old_record(cell))}
            wp7 = self.root / f"data/v4/wp7_locked/{info['experiment']}/records/{info['old_run_id']}.json"
            wp7.parent.mkdir(parents=True, exist_ok=True)
            wp7.write_bytes(_old_record(cell))
        superseded = self.root / "data/stage31/records/s31-98bb59b6ab8422b52a85.json"
        superseded.write_bytes(b"{}\n")
        files["data/stage31/records/s31-98bb59b6ab8422b52a85.json"] = {"sha256": _sha(b"{}\n")}
        (self.root / "data/MANIFEST.json").write_text(json.dumps({"schema_version": 1, "files": files}))
        for e in export.EXPERIMENTS:
            (self.root / f"data/v4/wp7_locked/{e}/run_info.json").write_text(json.dumps(
                {"runtime_lock_sha256": export.HEADER_FACTS["runtime_lock_sha256"][e],
                 "model_lock_sha256": export.HEADER_FACTS["models_lock_sha256"][e]}))
        (self.root / "data/v4/wp7_locked/provenance.json").write_text(json.dumps({"final": True, "segments": {
            "stage31": {"code_head_cells_ran_on": export.WP7_CHECKOUT["stage31"]["commit"],
                        "code_head_run_info": "b312e27d181396d162ab132aefb2f78267bab2dd"},
            "site": {"code_head_cells_ran_on": export.WP7_CHECKOUT["site"]["commit"],
                     "code_head_run_info": export.WP7_CHECKOUT["site"]["list_from"]}}}))

    def write_source(self, doc: dict):
        self.source.mkdir(exist_ok=True)
        (self.source / "export").mkdir(exist_ok=True)
        (self.source / "reference").mkdir(exist_ok=True)
        (self.source / export.XCHECK_FILE).parent.mkdir(parents=True, exist_ok=True)
        for e in export.EXPERIMENTS:
            (self.source / e).mkdir(exist_ok=True)
        blobs = {
            "export/wp6-runs.json": _dump(doc),
            "stage31/run_info.json": _dump(self.run_info["stage31"]),
            "site/run_info.json": _dump(self.run_info["site"]),
            "DONE.site.smoke": _dump(self.smoke),
            "DONE.site.counted": _dump(self.counted),
            "attempts.jsonl": "".join(json.dumps(a) + "\n" for a in self.attempts).encode(),
            "reference/reach-check.json": _dump(self.reach),
            "reference/NOTE-reach-explanation-C.md": b"note\n",
            export.XCHECK_FILE: _xcheck_xml(self.xcheck_points),
        }
        blobs["export/SHA256SUMS"] = f"{_sha(blobs['export/wp6-runs.json'])}  wp6-runs.json\n".encode()
        blobs["reference/SHA256SUMS"] = f"{_sha(blobs['reference/reach-check.json'])}  reach-check.json\n".encode()
        for name, data in blobs.items():
            (self.source / name).write_bytes(data)
        export.PINS = {name: _sha(blobs[name]) for name in export.PINS}

    def show(self, repo: Path, spec: str) -> bytes:
        if spec == f"{export.EXPORTER_COMMIT}:{export.EXPORTER_PATH}":
            return self.exporter_bytes
        if spec in self.old_records:
            return self.old_records[spec]
        raise export.ExportError(f"git show {spec}: no such object")

    def rev_parse(self, repo: Path, spec: str) -> bytes:
        return ((self.tag[1] if spec.endswith("^{commit}") else self.tag[0]) + "\n").encode()

    # the old repository's commit graph (object commands): what the exporter's check_git asks of git
    def listed(self, experiment: str) -> list[str]:
        return [line.split()[0] for line in self.run_info[experiment]["commits_since_wp7_checkout"]]

    def span(self, experiment: str) -> str:
        return f"{export.WP7_CHECKOUT[experiment]['list_from']}..{export.HEADER_FACTS['head'][experiment]}"

    def git(self, repo: Path, *args: str, stdin: bytes | None = None) -> bytes:
        spans = {self.span(e): e for e in export.EXPERIMENTS}
        site = export.WP7_CHECKOUT["site"]
        if args[0] == "rev-list" and args[1] == "--count":
            e = spans[args[2]]
            return f"{self.git_count.get(e, len(self.listed(e)) + len(self.unlisted[e]))}\n".encode()
        if args[0] == "rev-list":
            e = spans[args[1]]
            if len(args) > 2:  # the path-limited list
                assert args[2:] == ("--", *export.SINCE_PATHS)
                return ("\n".join(self.limited.get(e, self.listed(e))) + "\n").encode()
            return ("\n".join(self.listed(e) + self.unlisted[e]) + "\n").encode()
        if args[0] == "diff-tree":
            return ("\n".join(self.diff_files.get(args[-1], ["tests/test_x.py"])) + "\n").encode()
        if args[0] == "rev-parse":
            assert args[-1] == f"{site['commit']}^"
            return (self.parent + "\n").encode()
        if args[0] == "show":
            return f"commit {args[1]}\n".encode()
        if args[0] == "patch-id":
            sha = (stdin or b"").split()[1].decode()
            return f"{self.patch_ids.get(sha, export.LOCKFIX_PATCH_ID)} {sha}\n".encode()
        if args[0] == "merge-base":
            if not self.is_ancestor:
                raise export.ExportError("git merge-base --is-ancestor: rc=1")
            return b""
        raise AssertionError(f"unexpected git call {args}")

    def build(self, doc: dict | None = None):
        if not self.registration.exists():
            self.write_static()
        self.write_source(self.doc() if doc is None else doc)
        return export.build(self.source, self.registration, self.eval_dev, self.root, old_repo=self.tmp,
                            show=self.show, rev_parse=self.rev_parse, git=self.git)


@pytest.fixture
def fx(tmp_path):
    fixture = Fixture(tmp_path)
    fixture.write_static()
    return fixture


def _refused(fx, doc=None, match=""):
    with pytest.raises(export.ExportError, match=match):
        fx.build(doc)


def test_synthetic_export_builds_and_writes_registered_files(fx):
    files = fx.build()
    assert sorted(files) == ["c6_rejudge.json", "header.json", "provenance.json", "reference.json", "rows.json"]
    rows = json.loads(files["rows.json"])["rows"]
    assert [r["cell"] for r in rows] == list(export.CELL_ORDER)
    prov = json.loads(files["provenance.json"])
    assert prov["cost"]["rows_cost_usd"] == "0.459437" and prov["cost"]["batch_usd"] == "0.506631"
    assert prov["evidence_launch"]["s2/W1/11"] == {"status": "no-evidence", "tries": 3}
    assert "status" not in prov["eval_v4_scoring"] and "pending" not in json.dumps(prov["eval_v4_scoring"])
    assert prov["eval_v4_scoring"]["importer"] == "analysis/export_wp6_eval_v4.py"
    assert "rows" not in json.loads(files["header.json"])["header"]
    export.write(fx.root, files)
    manifest = json.loads((fx.root / "data/MANIFEST.json").read_text())["files"]
    for name in files:
        assert manifest[f"data/v4/wp6/{name}"]["export_sha256"] == export.PINS[export.EXPORT_FILE]
    assert [p for p in verify_manifest(fx.root / "data/MANIFEST.json", fx.root) if "data/v4/wp6/" in p] == []
    assert fx.build() == files  # deterministic


# ---------- pins ----------


def test_a_changed_source_file_is_refused(fx):
    fx.build()
    (fx.source / "DONE.site.smoke").write_bytes(b"{}")
    with pytest.raises(export.ExportError, match="sha256 is not the pinned"):
        export.build(fx.source, fx.registration, fx.eval_dev, fx.root, old_repo=fx.tmp, show=fx.show,
                     rev_parse=fx.rev_parse, git=fx.git)


def test_deviations_prefix_pin(fx):
    (fx.registration / export.DEVIATIONS_NAME).write_bytes(fx.deviations + b"D10 appended later\n")
    files = fx.build()  # an appended entry keeps the prefix
    dev = json.loads(files["provenance.json"])["pins"]["deviations"]
    assert dev["sha256_at_export"] == _sha(fx.deviations + b"D10 appended later\n")
    (fx.registration / export.DEVIATIONS_NAME).write_bytes(b"# DEVIATIONS\nD1-D8 edited\n")
    _refused(fx, match="pinned prefix")


def test_a_later_append_changes_only_the_sha_at_export_and_the_real_test_tolerates_just_that(fx):
    """A33: the committed provenance records the whole DEVIATIONS file's sha at the export; a re-export after a later
    append differs in that one value (``tests.append_only``), and an edited committed value is refused."""
    committed = fx.build()  # the file as it was at the export: the pinned prefix
    (fx.registration / export.DEVIATIONS_NAME).write_bytes(fx.deviations + b"D11 appended later\n")
    again = fx.build()
    assert again != committed and {n for n in again if again[n] != committed[n]} == {"provenance.json"}
    recorded = json.loads(committed["provenance.json"])["pins"]["deviations"]["sha256_at_export"]
    live = json.loads(again["provenance.json"])["pins"]["deviations"]["sha256_at_export"]
    assert recorded == export.DEVIATIONS_SHA256 != live
    assert reproduced_with_recorded_sha(again["provenance.json"], recorded, live, export.DEVIATIONS_SHA256) \
        == committed["provenance.json"]
    with pytest.raises(AssertionError, match="neither the pinned prefix's nor the live file's"):
        reproduced_with_recorded_sha(again["provenance.json"], _sha(b"edited"), live, export.DEVIATIONS_SHA256)


def test_eval_v4_tag_must_be_this_repository_s(fx):
    fx.tag = ("0" * 40, export.EVAL_V4["commit"])
    _refused(fx, match="eval-v4-v1.2")


# ---------- agreement 1 ----------


def test_header_objects_have_exactly_stage31_and_site(fx):
    doc = fx.doc()
    doc["head"] = {**doc["head"], "smoke": "0" * 40}
    _refused(fx, doc, "exactly the keys stage31 and site")


def test_row_experiment_must_be_its_family_s(fx):
    doc = fx.doc()
    doc["rows"][0]["experiment"] = "site"
    _refused(fx, doc, "experiment")


def test_head_must_equal_run_info_git_head(fx):
    fx.run_info["site"]["git_head"] = "f" * 40
    _refused(fx, match="git_head")


def test_runtime_lock_must_be_wp7_s(fx):
    path = fx.root / "data/v4/wp7_locked/site/run_info.json"
    path.write_text(json.dumps({"runtime_lock_sha256": "0" * 64,
                                "model_lock_sha256": export.HEADER_FACTS["models_lock_sha256"]["site"]}))
    _refused(fx, match="runtime lock is not the WP7")


def test_top_level_keys_are_the_agreed_ones(fx):
    doc = fx.doc()
    doc["commits_since_wp7_checkout"] = []
    _refused(fx, doc, "top-level keys")


# ---------- agreement 2 ----------


def test_empty_site_commit_list_is_refused(fx, monkeypatch):
    monkeypatch.setitem(export.COMMITS_SINCE, "site", 0)
    fx.run_info["site"]["commits_since_wp7_checkout"] = []
    _refused(fx, match="is empty")


def test_commit_list_is_read_as_recorded_without_c6f77499(fx):
    files = fx.build()
    since = json.loads(files["provenance.json"])["run_info"]["site"]["commits_since_wp7_checkout"]
    assert len(since) == 37 and not any(c["sha"].startswith("c6f77499") for c in since)
    assert [c["wp6_branch_commit"] for c in since[:6]] == [True] * 5 + [False]


def test_commit_count_differs_from_the_recorded(fx):
    fx.run_info["stage31"]["commits_since_wp7_checkout"].pop()
    _refused(fx, match="15 recorded")


def test_git_counts_the_range_and_records_it(fx):
    git = json.loads(fx.build()["provenance.json"])["git_checks"]
    assert git["since_paths"] == ["src", "config", "UnityProjectV3", "benchmarks", "scripts"]
    assert git["unlisted_only_under"] == "tests/"
    spans = git["commits_since_wp7_checkout"]
    assert (spans["stage31"]["rev_list_count"], spans["stage31"]["listed"]) == (17, 15)
    assert (spans["site"]["rev_list_count"], spans["site"]["listed"]) == (43, 37)
    assert spans["site"]["range"] == fx.span("site") and spans["stage31"]["unlisted_only_tests"] == fx.unlisted["stage31"]
    assert git["site_lock_fix"] == {
        "wp7_checkout": export.WP7_CHECKOUT["site"]["commit"], "wp7_checkout_parent": export.WP7_CHECKOUT["site"]["list_from"],
        "equivalent_in_wp6_history": export.WP7_CHECKOUT["site"]["lockfix_equivalent_in_head_history"],
        "patch_id": export.LOCKFIX_PATCH_ID, "equivalent_is_ancestor_of_head": True}


def test_git_count_is_pinned(fx):
    fx.git_count["site"] = 42
    _refused(fx, match="git rev-list --count .* is '42'.*not the pinned 43")


def test_recorded_list_must_be_gits_path_limited_list(fx):
    fx.limited["stage31"] = fx.listed("stage31")[:-1]
    _refused(fx, match="not git's rev-list")


def test_an_unlisted_commit_must_change_only_tests(fx):
    fx.diff_files[fx.unlisted["site"][3]] = ["tests/test_x.py", "src/scenelab/x.py"]
    _refused(fx, match="does not change only paths under tests/")
    fx.diff_files[fx.unlisted["site"][3]] = []
    _refused(fx, match="does not change only paths under tests/")


def test_lock_fix_patch_must_equal_the_equivalent(fx):
    fx.patch_ids[export.WP7_CHECKOUT["site"]["lockfix_equivalent_in_head_history"]] = "d" * 40
    _refused(fx, match="git patch-id of the WP7 checkout")


def test_wp7_site_checkout_must_be_the_child_of_the_list_start(fx):
    fx.parent = "e" * 40
    _refused(fx, match="is not the child of the list's start")


def test_lock_fix_equivalent_must_be_in_the_wp6_history(fx):
    fx.is_ancestor = False
    _refused(fx, match="merge-base")


def test_malformed_commit_line_is_refused(fx):
    fx.run_info["stage31"]["commits_since_wp7_checkout"][0] = "abc fix: short sha"
    _refused(fx, match="40 hex")


@pytest.mark.parametrize("field", ["supports_fix_in_head", "supports_fix_in_wp7_checkout"])
def test_c6f77499_booleans_must_be_c_s(fx, field):
    fx.run_info["site"]["wp7_checkout"][field] = False
    _refused(fx, match="wp7_checkout")


def test_wp7_checkout_must_be_the_wp7_import_s(fx):
    prov = json.loads((fx.root / "data/v4/wp7_locked/provenance.json").read_text())
    prov["segments"]["stage31"]["code_head_cells_ran_on"] = "1" * 40
    (fx.root / "data/v4/wp7_locked/provenance.json").write_text(json.dumps(prov))
    _refused(fx, match="WP7 checkout")


# ---------- agreement 3 ----------


def test_notes_must_be_strings(fx):
    doc = fx.doc()
    doc["notes"] = ["ok", 3]
    _refused(fx, doc, "notes")


def test_old_record_source_commit(fx):
    doc = fx.doc()
    doc["old_record_source"] = {"root": "data", "commit": "0" * 40}
    _refused(fx, doc, "old_record_source")


def test_old_record_sha256_must_be_the_blob_s(fx):
    doc = fx.doc()
    doc["rows"][3]["old_record_sha256"] = "0" * 64
    _refused(fx, doc, "old_record_sha256 is not")


def test_old_record_must_equal_the_manifest(fx):
    manifest = json.loads((fx.root / "data/MANIFEST.json").read_text())
    key = "data/stage31/records/s31-537436e3e41aee069bdf.json"
    manifest["files"][key]["sha256"] = "0" * 64
    (fx.root / "data/MANIFEST.json").write_text(json.dumps(manifest))
    _refused(fx, match="MANIFEST")


def test_old_record_result_must_be_the_registered(fx):
    spec = f"{export.OLD_RECORD_SOURCE['commit']}:data/site/records/s31-336973fa31b7e44e0260.json"
    blob = json.loads(fx.old_records[spec])
    blob["outcome_code"] = "PLACED"
    fx.old_records[spec] = _dump(blob)
    doc = fx.doc()
    doc["rows"][9]["old_record_sha256"] = _sha(fx.old_records[spec])
    _refused(fx, doc, "differs from data/MANIFEST|outcome_code")


# ---------- agreement 4 (check_rows directly where the facts would refuse first) ----------


def _errored_copy(row: dict, n: int = 1) -> dict:
    errored = copy.deepcopy(row)
    errored.update(counted=False, errored=True, errored_reason="harness_defect", attempt=n,
                   evidence_dir=row["evidence_dir"].replace("/evidence", f".errored-{n}-2026-11-15T22:00:00/evidence"))
    return errored


def test_an_errored_attempt_sharing_the_run_id_is_accepted():
    rows = _rows()
    counted = copy.deepcopy(rows[18])  # c06/C/11
    counted["attempt"] = 2
    out = export.check_rows([_errored_copy(rows[18]), counted, *rows[19:]], {})
    assert [(r["cell"], r["attempt"]) for r in out[:2]] == [("c06/C/11", 1), ("c06/C/11", 2)]


def test_run_id_attempt_unique():
    rows = _rows()
    with pytest.raises(export.ExportError, match="not unique"):
        export.check_rows([rows[18], copy.deepcopy(rows[18])], {})


def test_two_rows_not_errored_for_one_run_id():
    rows = _rows()
    second = copy.deepcopy(rows[18])
    second.update(attempt=2)
    with pytest.raises(export.ExportError, match="more than one counted row|not errored"):
        export.check_rows([rows[18], second], {})


def test_rows_of_one_run_id_have_distinct_evidence_dirs():
    rows = _rows()
    errored = _errored_copy(rows[18])
    errored["evidence_dir"] = rows[18]["evidence_dir"]
    counted = copy.deepcopy(rows[18])
    counted["attempt"] = 2
    with pytest.raises(export.ExportError, match="share an evidence_dir"):
        export.check_rows([errored, counted], {})


def test_errored_row_of_a_shared_run_id_points_to_the_renamed_dir():
    rows = _rows()
    errored = _errored_copy(rows[18])
    errored["evidence_dir"] = "/elsewhere/evidence"
    counted = copy.deepcopy(rows[18])
    counted["attempt"] = 2
    with pytest.raises(export.ExportError, match="errored-<n>-<time>"):
        export.check_rows([errored, counted], {})


def test_at_most_three_attempts_per_cell():
    rows = _rows()
    row = copy.deepcopy(rows[18])
    row["attempt"] = 4
    with pytest.raises(export.ExportError, match="attempt not 1-3"):
        export.check_rows([row], {})


def test_run_ids_disjoint_from_v1_and_wp7():
    rows = _rows()
    with pytest.raises(export.ExportError, match="also a WP7 locked run id"):
        export.check_rows(rows, {rows[5]["run_id"]: "WP7 locked"})


def test_old_supersedes_only_c06_o2_11(fx):
    doc = fx.doc()
    doc["rows"][24]["old_supersedes"] = None
    _refused(fx, doc, "old_supersedes")
    doc = fx.doc()
    doc["rows"][0]["old_supersedes"] = "s31-98bb59b6ab8422b52a85"
    _refused(fx, doc, "old_supersedes")


def test_old_supersedes_must_exist_in_v1(fx):
    (fx.root / "data/stage31/records/s31-98bb59b6ab8422b52a85.json").unlink()
    _refused(fx, match="existing v1 run")


# ---------- agreement 5 ----------


def test_hook_run_with_evidence_launch_reads_gen0_0(fx):
    doc = fx.doc()
    doc["rows"][0]["selected_execution"] = None
    _refused(fx, doc, "gen0, 0")


def test_hook_run_without_evidence_launch_must_be_an_r276_cell(fx):
    doc = fx.doc()
    doc["rows"][0].update(evidence_launch_dir=None, selected_execution=None)
    _refused(fx, doc, "R276")


def test_no_evidence_cell_has_no_selected_execution(fx):
    doc = fx.doc()
    doc["rows"][9]["selected_execution"] = {"role": "gen0", "exec_index": 0}
    _refused(fx, doc, "without an evidence launch has a selected_execution")


@pytest.mark.parametrize("value", [{"role": "gen0"}, {"role": "replay", "exec_index": 0},
                                   {"role": "gen0", "exec_index": 1}, {"role": "final", "exec_index": True}])
def test_selected_execution_shape(fx, value):
    doc = fx.doc()
    doc["rows"][18]["selected_execution"] = value
    _refused(fx, doc, "selected_execution|gen0 with exec_index")


def test_selected_execution_within_executions(fx):
    doc = fx.doc()
    doc["rows"][18]["selected_execution"] = {"role": "final", "exec_index": 2}
    _refused(fx, doc, "one of the run's 2 executions")


# ---------- agreement 6 ----------


def test_c06_rows_have_no_hook(fx):
    doc = fx.doc()
    doc["rows"][18].update(hook_judged=True, beyond_l_carry={"pick": False, "place": False}, pick_margin_m=0.1,
                           place_margin_m=0.2, worst_margin_m=0.1)
    _refused(fx, doc, "c06 has no hook")


def test_hook_false_has_no_margins(fx):
    doc = fx.doc()
    doc["rows"][16].update(hook_judged=False, pick_margin_m=0.1)
    _refused(fx, doc, "margins on a row")


def test_beyond_set_only_when_judged(fx):
    doc = fx.doc()
    doc["rows"][16]["beyond_l_carry"] = {"pick": False, "place": False}
    _refused(fx, doc, "beyond_l_carry is set")


def test_margin_null_only_beyond_l_carry(fx):
    doc = fx.doc()
    doc["rows"][0]["pick_margin_m"] = None
    _refused(fx, doc, "pick_margin_m is not a number")


def test_beyond_side_has_no_margin_and_worst_is_null(fx):
    doc = fx.doc()
    doc["rows"][0].update(beyond_l_carry={"pick": False, "place": True}, place_margin_m=None)
    _refused(fx, doc, "worst_margin_m is set although")
    doc["rows"][0]["worst_margin_m"] = None
    fx.build(doc)  # null place margin and null worst: allowed beyond L_carry


def test_worst_margin_is_the_smaller(fx):
    doc = fx.doc()
    doc["rows"][0]["worst_margin_m"] = -0.5
    _refused(fx, doc, "smaller margin")


def test_judged_feasible_needs_three_margins():
    row = _rows()[0]
    row.update(result_code="PLACED", status="passed", infeasible_for_robot=False, worst_margin_m=None,
               evidence_launch_dir=None, selected_execution=None, pick_margin_m=0.1, place_margin_m=0.2)
    with pytest.raises(export.ExportError, match="smaller margin|margin is null"):
        export.check_row(row, 0)


# ---------- agreement 7 ----------


def test_counts_hook_per_family_must_match_rows(fx):
    doc = fx.doc()
    doc["counts"]["per_family"]["s2"]["hook"] = {"judged": 8, "not_judged": 0, "not_run": 1}
    _refused(fx, doc, "agreement 7")


def test_hook_not_run_is_over_c02_and_s2(fx):
    doc = fx.doc()
    doc["counts"]["hook_not_run"] = 11
    _refused(fx, doc, "agreement 7")


# ---------- agreement 8 ----------


def test_rows_plus_smoke_must_be_the_batch_total(fx):
    fx.counted["spend"]["actual_cumulative"] = "0.506632"
    _refused(fx, match="agreement 8")


def test_attempts_spend_increment_must_be_cost_usd(fx):
    fx.attempts[5]["spend"]["actual_cumulative"] = "0.090000"
    _refused(fx, match="spend increment")


def test_no_evidence_needs_three_failed_tries(fx):
    entry = next(a for a in fx.attempts if a.get("export_cell") == "s2/W1/22")
    entry["evidence_launch"]["tries"] = 2
    _refused(fx, match="3 failed tries")


def test_infra_retries_must_be_zero(fx):
    doc = fx.doc()
    doc["rows"][4]["infra_retries"] = 1
    _refused(fx, doc, "infra")


# ---------- agreement 9 ----------


def test_exporter_commit_pinned(fx):
    doc = fx.doc()
    doc["exporter"]["commit"] = "0" * 40
    _refused(fx, doc, "agreement 9")


def test_exporter_file_sha_from_git_show(fx):
    fx.exporter_bytes = b"# a different exporter\n"
    _refused(fx, match="v4_wp6_export.py")


# ---------- facts and R276 ----------


def test_facts_one_counted_attempt_per_cell(fx):
    doc = fx.doc()
    errored = _errored_copy(doc["rows"][18])
    doc["rows"][18]["attempt"] = 2
    doc["rows"].insert(18, errored)
    doc["counts"] = _counts([r for r in doc["rows"] if r["counted"]])
    doc["counts"]["errored_attempts"] = 1
    doc["counts"]["per_family"]["c06"].update(errored=1, hook={"judged": 0, "not_judged": 0, "not_run": 10})
    _refused(fx, doc, "rows, not 27|agreement 7")


def test_r276_no_evidence_cell_with_a_launch_is_refused(fx):
    doc = fx.doc()
    row = doc["rows"][9]
    row.update(evidence_launch_dir=f"{row['evidence_dir']}/evidence-launch",
               selected_execution={"role": "gen0", "exec_index": 0})
    _refused(fx, doc, "R276")


def test_r276_model_refusal_cells(fx):
    doc = fx.doc()
    doc["rows"][16].update(result_code="BUDGET_EXHAUSTED")
    _refused(fx, doc, "MODEL_REFUSAL before the hook")


# ---------- the small tables ----------


def test_reference_launch_not_expected_is_refused(fx):
    fx.reach["launches"][2]["status"] = "mismatch"
    _refused(fx, match="seed 33")


def test_c6_rejudge_file_pinned(fx):
    run_id = export.C6_REJUDGE["c06/O1/11"][0]
    (fx.eval_dev / f"{run_id}__gen0__0.json").write_bytes(b"{}")
    _refused(fx, match="sha256 is not the pinned")


# ---------- the real import ----------


@pytest.mark.skipif(not COLD_EXPORT.is_file(), reason="needs /mnt/cold")
def test_real_export_reproduces_the_committed_import():
    files = export.build(export.SOURCE_DEFAULT, export.REGISTRATION_DIR_DEFAULT, export.EVAL_DEV_DEFAULT, REPO)
    # WP6-rerun-DEVIATIONS is append-only: provenance.json records its whole-file sha at export time, so a later append
    # (D11, ...) changes a re-export's value and nothing else.  The committed value must be the pinned prefix's sha (the
    # file as it was at export) or the live file's; every other byte must reproduce (tests/append_only.py).
    committed = json.loads((REPO / export.OUT_DIR / "provenance.json").read_bytes())["pins"]["deviations"]
    live = json.loads(files["provenance.json"])["pins"]["deviations"]["sha256_at_export"]
    files["provenance.json"] = reproduced_with_recorded_sha(files["provenance.json"], committed["sha256_at_export"], live,
                                                            export.DEVIATIONS_SHA256)
    for name, data in files.items():
        assert (REPO / export.OUT_DIR / name).read_bytes() == data, name
    rows = json.loads(files["rows.json"])["rows"]
    assert len(rows) == 27 and all(r["counted"] and not r["errored"] and r["attempt"] == 1 for r in rows)
    assert sum(r["result_code"] == "INFEASIBLE_FOR_ROBOT" for r in rows) == 16
    assert [r["cell"] for r in rows if r["evidence_launch_dir"] is None and r["infeasible_for_robot"]] == \
        ["s2/W1/11", "s2/W1/22", "s2/W1/33", "s2/W3/11"]
    prov = json.loads(files["provenance.json"])
    assert prov["cost"] == {**prov["cost"], "rows_cost_usd": "0.459437", "smoke_usd": "0.047194", "batch_usd": "0.506631"}
    assert len(prov["run_info"]["stage31"]["commits_since_wp7_checkout"]) == 15
    assert len(prov["run_info"]["site"]["commits_since_wp7_checkout"]) == 37


def test_xcheck_subset_is_d10_s_twenty_points(fx):
    files = fx.build()
    xc = json.loads(files["reference.json"])["editmode_xcheck"]
    assert (xc["points"], xc["agree"], xc["results_file_cases"], xc["min_abs_margin_m"]) == (20, 20, 280, 0.005)


@pytest.mark.parametrize("points, match", [
    ([("Passed", i) for i in range(1, 20)], "1..20"),
    ([("Passed", i) for i in range(1, 20)] + [("Failed", 20)], "did not pass"),
    ([("Passed", i) for i in range(1, 22)], "1..20"),
])
def test_xcheck_refuses_another_subset(fx, points, match):
    fx.xcheck_points = points
    _refused(fx, match=match)
