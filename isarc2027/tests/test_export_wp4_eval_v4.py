import hashlib
import json
from pathlib import Path

import pytest

import analysis.export_wp4_eval_v4 as export
from analysis.export_wp4_eval_v4 import DEV_NAME, EXCLUDED_NAME, LAUNCHES_NAME, OUTPUT_DIR, main
from analysis.manifest import sha256_file

REPO = Path(__file__).resolve().parent.parent
R1, R2 = "s31-" + "1" * 20, "s31-" + "2" * 20
EXPERIMENT = {R1: "stage31", R2: "site"}
LAUNCH_ROOT = "/cold/v4/wp4-{phase}"
CONTRACT = b"Score role `selected` only; `gen0` ignored. Scoring: eval_v4 v1.1 + converter 251f9dd.\n"
PIN_NAMES = ("RUNS_SHA256SUMS", "ADAPTED_MANIFEST_SHA256", "RUN_MANIFESTS_DIGEST", "SCORING_CONTRACT_SHA256",
             "REGISTERED_INPUTS", "CANDIDATES", "ROUNDS", "DEV_RUNS_CSV_SHA256", "DEV_RUN_MANIFEST_SHA256",
             "NAMED_RUN_IDS")
DEV_HEADER = "run_id,task_id,experiment,role,exec_index,overall,safety.hazard.min_sep_m\n"
DEV_ROWS = [f"{R1},t1,stage31,gen0,0,fail,1.0", f"{R1},t1,stage31,selected,1,pass,1.0",
            f"{R2},t2,site,gen0,0,fail,", f"{R2},t2,site,final,2,n/a,",
            f"s31-{'3' * 20},t3,site,gen0,0,pass,"]


class _REAL:
    """The module's pins as committed (captured before the fixture replaces them)."""


for _name in PIN_NAMES:
    setattr(_REAL, _name, getattr(export, _name))


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture(autouse=True)
def _restore_pins():
    saved = {name: getattr(export, name) for name in PIN_NAMES}
    export.CANDIDATES, export.ROUNDS = 2, 2
    yield
    for name, value in saved.items():
        setattr(export, name, value)


def _slots():
    """(run_id, round, attempt, status, overall); R1 round 2 needed a second attempt (the first is excluded)."""
    return [(R1, 1, 1, "passed", "pass"), (R1, 2, 2, "passed", "fail"), (R2, 1, 1, "failed", "unconfirmable"),
            (R2, 2, 1, "passed", "pass")]


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _tree(tmp_path, *, selected_edit=None, record_edit=None, manifest_edit=None, rm_edit=None, extra_runs=(),
          drop_selected=(), contract=CONTRACT, pin=True):
    """A synthetic scored output and adapted batch for both phases; the pins are set to what was written."""
    scored, adapted = tmp_path / "scored", tmp_path / "adapted"
    pins = {"RUNS_SHA256SUMS": {}, "ADAPTED_MANIFEST_SHA256": {}, "RUN_MANIFESTS_DIGEST": {},
            "REGISTERED_INPUTS": {}}
    for phase in export.PHASES:
        ad, sc = adapted / f"wp4-{phase}", scored / f"wp4-{phase}"
        root = LAUNCH_ROOT.format(phase=phase)
        records, by_dir = [], {}
        for run_id, rnd, attempt, status, overall in _slots():
            index = 1 if run_id == R1 else 0
            src = f"launches/{run_id}/r{rnd:02d}-a{attempt}"
            evidence = f"{root}/{src}/evidence"
            record = {"run_id": run_id, "status": status, "selection": {"execution_index": index},
                      "executions": [{"evidence_dir": "/dev/gen0"}] * index + [{"evidence_dir": evidence}]}
            if record_edit:
                record_edit(phase, run_id, rnd, record)
            raw = json.dumps(record).encode()
            file = f"records/{run_id}/r{rnd:02d}-a{attempt}/record.json"
            _write(ad / file, raw)
            records.append({"run_id": run_id, "round": rnd, "attempt": attempt, "file": file, "sha256": _sha(raw),
                            "experiment": EXPERIMENT[run_id],
                            "source": {"dir": src, "round": rnd, "attempt": attempt}})
            directory = f"r{rnd:02d}-{EXPERIMENT[run_id]}"
            result = {"run_id": run_id, "experiment": EXPERIMENT[run_id], "overall": overall,
                      "execution": {"role": "selected", "index": index, "evidence_dir": evidence},
                      "eval_v4_version": export.EVAL_V4_VERSION, "eval_v4_source_sha256": export.EVAL_V4_SOURCE_SHA256,
                      "adjudication": {"verify_v3": {"run_status": status}}}
            if selected_edit:
                selected_edit(phase, run_id, rnd, result)
            files = by_dir.setdefault(directory, {})
            if (phase, run_id, rnd) not in drop_selected:
                files[f"{run_id}__selected__{index}.json"] = json.dumps(result).encode()
            files[f"{run_id}__gen0__0.json"] = b"not JSON: gen0 is never opened"
        for directory, name, data in extra_runs:
            by_dir[directory][name] = data
        inputs = [{"role": "launches_csv", "path": f"{root}/launches.csv", "sha256": "a" * 64},
                  {"role": "phase_manifest", "path": f"{root}/manifest.json", "sha256": "b" * 64}]
        manifest = {
            "schema": export.MANIFEST_SCHEMA, "batch": f"wp4-{phase}", "kind": "wp4-rebuild", "phase": phase,
            "converter": {"commit": export.CONVERTER_COMMIT, "dirty": False,
                          "source_sha256": export.CONVERTER_SOURCE_SHA256},
            "eval_v4": {"version": export.EVAL_V4_VERSION, "source_sha256": export.EVAL_V4_SOURCE_SHA256},
            "inputs": inputs, "counts": {"records": 4, "counted": 4, "excluded": 1},
            "excluded": [{"run_id": R1, "round": 2, "attempt": 1, "status": "incomplete", "exclusion": "unity_crash"}],
            "records": records,
        }
        if manifest_edit:
            manifest_edit(phase, manifest)
        raw = json.dumps(manifest).encode()
        _write(ad / "MANIFEST.json", raw)
        _write(ad / "SCORING-CONTRACT.md", contract)
        sums, digest = [], []
        for directory in sorted(by_dir):
            files = by_dir[directory]
            for name, data in sorted(files.items()):
                _write(sc / directory / "runs" / name, data)
                sums.append(f"{_sha(data)}  ./{directory}/runs/{name}\n")
            n = len({name.split("__")[0] for name in files})
            rm = {"schema": export.RUN_MANIFEST_SCHEMA, "eval_v4_version": export.EVAL_V4_VERSION,
                  "eval_v4_source_sha256": export.EVAL_V4_SOURCE_SHA256, "devset": False,
                  "run_set": f"wp4-{phase}-{directory}", "unscored_records": [], "runs": n, "results": len(files),
                  "files": [{"file": f"runs/{k}", "sha256": _sha(v)} for k, v in sorted(files.items())]}
            if rm_edit:
                rm_edit(phase, directory, rm)
            rm_raw = json.dumps(rm).encode()
            _write(sc / directory / "run_manifest.json", rm_raw)
            digest.append(f"{_sha(rm_raw)}  {directory}/run_manifest.json\n")
        sums_raw = "".join(sums).encode()
        _write(sc / "RUNS.SHA256SUMS", sums_raw)
        pins["RUNS_SHA256SUMS"][phase] = _sha(sums_raw)
        pins["ADAPTED_MANIFEST_SHA256"][phase] = _sha(raw)
        pins["RUN_MANIFESTS_DIGEST"][phase] = _sha("".join(digest).encode())
        pins["REGISTERED_INPUTS"][phase] = {"launches_csv": "a" * 64, "phase_manifest": "b" * 64}
    if pin:
        for name, value in pins.items():
            setattr(export, name, value)
        export.SCORING_CONTRACT_SHA256 = _sha(contract)
    return scored, adapted


def _dev(tmp_path, rows=DEV_ROWS, manifest_edit=None, pin=True):
    """A synthetic v1.0 dev run (eval_v4_runs.csv + run_manifest.json); R1 and R2 are the named runs."""
    dev = tmp_path / "dev"
    runs = (DEV_HEADER + "".join(r + "\n" for r in rows)).encode()
    manifest = {"eval_v4_version": export.DEV_EVAL_V4_VERSION,
                "eval_v4_source_sha256": export.DEV_EVAL_V4_SOURCE_SHA256, "devset": True,
                "csv": {"eval_v4_runs.csv": _sha(runs)}}
    if manifest_edit:
        manifest_edit(manifest)
    raw = json.dumps(manifest).encode()
    _write(dev / "eval_v4_runs.csv", runs)
    _write(dev / "run_manifest.json", raw)
    if pin:
        export.DEV_RUNS_CSV_SHA256, export.DEV_RUN_MANIFEST_SHA256 = _sha(runs), _sha(raw)
    export.NAMED_RUN_IDS = (R2, R1)
    return dev


def _run(tmp_path, scored, adapted, dev=None):
    root = tmp_path / "root"
    (root / "data").mkdir(parents=True, exist_ok=True)
    dev = dev if dev is not None else _dev(tmp_path)
    return main(["--root", str(root), "--scored", str(scored), "--adapted", str(adapted), "--dev", str(dev)]), root


def test_synthetic_export_writes_the_import_and_manifest_entries(tmp_path):
    scored, adapted = _tree(tmp_path)
    code, root = _run(tmp_path, scored, adapted)
    assert code == 0
    lines = (root / OUTPUT_DIR / LAUNCHES_NAME).read_text(encoding="utf-8").splitlines()
    assert lines[0] == ",".join(export.LAUNCH_FIELDS)
    assert len(lines) == 9 and [line.split(",")[0] for line in lines[1:]] == ["before"] * 4 + ["after"] * 4
    first = lines[1].split(",")
    assert first[:8] == ["before", R1, "1", "1", "stage31", "1", "pass",
                         f"wp4-before/r01-stage31/runs/{R1}__selected__1.json"]
    assert first[9] == "passed"
    assert lines[3].split(",")[6] == "unconfirmable"  # overall taken as it is
    assert lines[2].split(",")[3] == "2"  # R1 round 2 was counted at attempt 2
    excluded = (root / OUTPUT_DIR / EXCLUDED_NAME).read_text(encoding="utf-8").splitlines()
    assert excluded == ["phase,run_id,round,attempt,status,exclusion", f"before,{R1},2,1,incomplete,unity_crash",
                        f"after,{R1},2,1,incomplete,unity_crash"]
    files = json.loads((root / "data/MANIFEST.json").read_text())["files"]
    entry = files[f"{OUTPUT_DIR}/{LAUNCHES_NAME}"]
    assert entry["sha256"] == sha256_file(root / OUTPUT_DIR / LAUNCHES_NAME)
    assert entry["runs_sha256sums_before"] == export.RUNS_SHA256SUMS["before"]
    assert entry["adapted_manifest_sha256_after"] == export.ADAPTED_MANIFEST_SHA256["after"]
    assert (entry["eval_v4_version"], entry["converter_reviewed"], entry["score_role"]) == ("1.1.0", "251f9dd",
                                                                                            "selected")
    assert files[f"{OUTPUT_DIR}/{EXCLUDED_NAME}"]["scoring_contract_sha256"] == export.SCORING_CONTRACT_SHA256
    dev = (root / OUTPUT_DIR / DEV_NAME).read_text(encoding="utf-8").splitlines()
    # WP10 3.2: selected or final, else gen0; only the named runs, sorted; the third run is not named
    assert dev == ["run_id,experiment,role,exec_index,overall", f"{R1},stage31,selected,1,pass",
                   f"{R2},site,final,2,n/a"]
    entry = files[f"{OUTPUT_DIR}/{DEV_NAME}"]
    assert entry["source_sha256"] == export.DEV_RUNS_CSV_SHA256 and entry["eval_v4_version"] == "1.0.0"
    assert entry["original_path"].endswith("dev/eval_v4_runs.csv")


def test_synthetic_export_is_deterministic(tmp_path):
    scored, adapted = _tree(tmp_path)
    _, root = _run(tmp_path, scored, adapted)
    first = {p: (root / p).read_bytes() for p in (f"{OUTPUT_DIR}/{LAUNCHES_NAME}", f"{OUTPUT_DIR}/{EXCLUDED_NAME}",
                                                  f"{OUTPUT_DIR}/{DEV_NAME}", "data/MANIFEST.json")}
    _, root = _run(tmp_path, scored, adapted)
    assert first == {p: (root / p).read_bytes() for p in first}


def _refused(tmp_path, capsys, scored, adapted, message, dev=None):
    code, root = _run(tmp_path, scored, adapted, dev)
    assert code == 1
    assert message in capsys.readouterr().err
    assert not (root / OUTPUT_DIR).exists() and not (root / "data/MANIFEST.json").exists()


def test_gen0_files_are_never_opened(tmp_path):
    scored, adapted = _tree(tmp_path)  # every gen0 file is not JSON
    assert _run(tmp_path, scored, adapted)[0] == 0


def test_refuses_a_missing_selected_result(tmp_path, capsys):
    scored, adapted = _tree(tmp_path, drop_selected={("after", R2, 2)})
    _refused(tmp_path, capsys, scored, adapted, "not exactly one selected result per counted record")


def test_refuses_another_role(tmp_path, capsys):
    scored, adapted = _tree(tmp_path, extra_runs=[("r01-site", f"{R2}__final__0.json", b"{}")])
    _refused(tmp_path, capsys, scored, adapted, "role 'final' is neither selected nor gen0")


def test_refuses_a_result_for_a_run_that_is_not_counted(tmp_path, capsys):
    other = "s31-" + "9" * 20
    scored, adapted = _tree(tmp_path, extra_runs=[("r01-site", f"{other}__gen0__0.json", b"{}")])
    _refused(tmp_path, capsys, scored, adapted, f"run {other} is not a counted record of this index")


def test_refuses_a_sums_file_that_is_not_pinned(tmp_path, capsys):
    scored, adapted = _tree(tmp_path)
    export.RUNS_SHA256SUMS = {**export.RUNS_SHA256SUMS, "after": "0" * 64}
    _refused(tmp_path, capsys, scored, adapted, "RUNS.SHA256SUMS: sha256 is not the pinned")


def test_refuses_a_selected_json_that_is_not_the_listed_one(tmp_path, capsys):
    scored, adapted = _tree(tmp_path)
    path = scored / "wp4-before/r02-site/runs" / f"{R2}__selected__0.json"
    path.write_bytes(path.read_bytes().replace(b'"pass"', b'"fail"'))
    _refused(tmp_path, capsys, scored, adapted, "sha256 is not the pinned / listed")


def test_refuses_an_extra_file_on_disk(tmp_path, capsys):
    scored, adapted = _tree(tmp_path)
    (scored / "wp4-before/r01-site/runs/stray.json").write_bytes(b"{}")
    _refused(tmp_path, capsys, scored, adapted, "the files on disk are not the ones RUNS.SHA256SUMS lists")


def test_refuses_an_adapted_manifest_that_is_not_pinned(tmp_path, capsys):
    scored, adapted = _tree(tmp_path)
    export.ADAPTED_MANIFEST_SHA256 = {**export.ADAPTED_MANIFEST_SHA256, "before": "0" * 64}
    _refused(tmp_path, capsys, scored, adapted, "MANIFEST.json: sha256 is not the pinned")


def test_refuses_another_eval_v4_version(tmp_path, capsys):
    scored, adapted = _tree(tmp_path, rm_edit=lambda p, d, rm: rm.update(eval_v4_version="1.0.0"))
    _refused(tmp_path, capsys, scored, adapted, "eval_v4_version is '1.0.0', not '1.1.0'")


def test_refuses_run_manifests_that_are_not_pinned(tmp_path, capsys):
    scored, adapted = _tree(tmp_path)
    export.RUN_MANIFESTS_DIGEST = {**export.RUN_MANIFESTS_DIGEST, "after": "0" * 64}
    _refused(tmp_path, capsys, scored, adapted, "wp4-after: the run_manifest.json files are not the pinned ones")


def test_refuses_another_converter(tmp_path, capsys):
    scored, adapted = _tree(tmp_path, manifest_edit=lambda p, m: m["converter"].update(commit="f" * 40))
    _refused(tmp_path, capsys, scored, adapted, "converter.commit is")


def test_refuses_a_contract_without_the_reviewed_converter(tmp_path, capsys):
    scored, adapted = _tree(tmp_path, contract=CONTRACT.replace(b"251f9dd", b"0be49dc"))
    _refused(tmp_path, capsys, scored, adapted, "SCORING-CONTRACT.md: does not say '251f9dd'")


def test_refuses_inputs_that_are_not_the_registered_copies(tmp_path, capsys):
    scored, adapted = _tree(tmp_path)
    export.REGISTERED_INPUTS = {**export.REGISTERED_INPUTS, "after": {"launches_csv": "c" * 64,
                                                                      "phase_manifest": "b" * 64}}
    _refused(tmp_path, capsys, scored, adapted, "input launches_csv is not the registered copy's sha256")


def test_refuses_a_result_scored_on_other_evidence(tmp_path, capsys):
    def edit(phase, run_id, rnd, result):
        if (phase, run_id, rnd) == ("after", R1, 2):
            result["execution"]["evidence_dir"] = LAUNCH_ROOT.format(phase=phase) + f"/launches/{R1}/r02-a1/evidence"

    scored, adapted = _tree(tmp_path, selected_edit=edit)
    _refused(tmp_path, capsys, scored, adapted, "execution.evidence_dir is")


def test_refuses_a_record_status_that_is_not_a_verdict(tmp_path, capsys):
    def edit(phase, run_id, rnd, record):
        if (phase, run_id, rnd) == ("before", R2, 1):
            record["status"] = "error"

    scored, adapted = _tree(tmp_path, record_edit=edit)
    _refused(tmp_path, capsys, scored, adapted, "status 'error' is not one of ('passed', 'failed')")


def test_refuses_a_verify_v3_reading_that_is_not_the_records(tmp_path, capsys):
    def edit(phase, run_id, rnd, result):
        if (phase, run_id, rnd) == ("before", R2, 2):
            result["adjudication"]["verify_v3"]["run_status"] = "failed"

    scored, adapted = _tree(tmp_path, selected_edit=edit)
    _refused(tmp_path, capsys, scored, adapted, "adjudication.verify_v3.run_status is 'failed', not 'passed'")


def test_refuses_an_excluded_launch_that_is_also_counted(tmp_path, capsys):
    def edit(phase, manifest):
        manifest["excluded"][0]["attempt"] = 2

    scored, adapted = _tree(tmp_path, manifest_edit=edit)
    _refused(tmp_path, capsys, scored, adapted, "is also a counted record")


def test_refuses_a_missing_slot(tmp_path, capsys):
    def edit(phase, manifest):
        if phase == "before":
            manifest["records"][3]["round"] = 1
            manifest["records"][3]["source"]["round"] = 1
            manifest["records"][3]["source"]["dir"] = f"launches/{R2}/r01-a1"

    scored, adapted = _tree(tmp_path, manifest_edit=edit)
    _refused(tmp_path, capsys, scored, adapted, f"a second counted launch of run {R2} round 1")


def test_refuses_a_dev_csv_that_is_not_a15s_pin(tmp_path, capsys):
    scored, adapted = _tree(tmp_path)
    dev = _dev(tmp_path)
    path = dev / "eval_v4_runs.csv"
    path.write_bytes(path.read_bytes().replace(b"selected,1,pass", b"selected,1,fail"))  # not A15's file any more
    _refused(tmp_path, capsys, scored, adapted, "eval_v4_runs.csv: sha256 is not the pinned", dev)


def test_refuses_a_dev_manifest_of_another_version(tmp_path, capsys):
    scored, adapted = _tree(tmp_path)
    dev = _dev(tmp_path, manifest_edit=lambda m: m.update(eval_v4_version="1.1.0"))
    _refused(tmp_path, capsys, scored, adapted, "eval_v4_version is '1.1.0', not '1.0.0'", dev)


def test_refuses_a_dev_run_with_two_scored_rows(tmp_path, capsys):
    scored, adapted = _tree(tmp_path)
    dev = _dev(tmp_path, rows=[*DEV_ROWS, f"{R1},t1,stage31,final,2,fail,"])
    _refused(tmp_path, capsys, scored, adapted, f"run {R1} has 2 scored rows", dev)


def test_refuses_a_named_run_without_a_dev_row(tmp_path, capsys):
    scored, adapted = _tree(tmp_path)
    dev = _dev(tmp_path, rows=[r for r in DEV_ROWS if not r.startswith(R2)])
    _refused(tmp_path, capsys, scored, adapted, f"no row for the named run {R2}", dev)


def test_dev_gen0_is_used_only_without_selected_or_final(tmp_path):
    scored, adapted = _tree(tmp_path)
    dev = _dev(tmp_path, rows=[f"{R1},t1,stage31,gen0,0,fail,", f"{R2},t2,site,gen0,0,pass,"])
    code, root = _run(tmp_path, scored, adapted, dev)
    assert code == 0
    assert (root / OUTPUT_DIR / DEV_NAME).read_text().splitlines()[1:] == [f"{R1},stage31,gen0,0,fail",
                                                                           f"{R2},site,gen0,0,pass"]


COLD = Path("/mnt/cold/scenelab-isarc27/eval_v4")


@pytest.mark.skipif(not (COLD / "new/v1.1/wp4-before").is_dir(), reason="needs Lane D's eval_v4 output on /mnt/cold")
def test_real_export_reproduces_the_committed_import(tmp_path):
    for name in PIN_NAMES:  # the real pins, not the synthetic ones
        setattr(export, name, getattr(_REAL, name))
    root = tmp_path / "root"
    (root / "data").mkdir(parents=True)
    assert main(["--root", str(root)]) == 0
    committed = json.loads((REPO / "data/MANIFEST.json").read_text())["files"]
    written = json.loads((root / "data/MANIFEST.json").read_text())["files"]
    for name in (LAUNCHES_NAME, EXCLUDED_NAME, DEV_NAME):
        key = f"{OUTPUT_DIR}/{name}"
        assert (root / key).read_bytes() == (REPO / key).read_bytes()
        assert written[key] == committed[key]



def test_committed_import_pins():
    files = json.loads((REPO / "data/MANIFEST.json").read_text())["files"]
    entry = files[f"{OUTPUT_DIR}/{LAUNCHES_NAME}"]
    assert entry["sha256"] == sha256_file(REPO / OUTPUT_DIR / LAUNCHES_NAME)
    assert entry["runs_sha256sums_before"] == "74d20431ed530dc7876b4c00b98f9fd85e040fbb39fcdaa1872147c6589fe825"
    assert entry["runs_sha256sums_after"] == "aee3b4321ccc1e85c450a01fe7d9a5d5c29b67c318d535f7f429c0223f16124e"
    assert (entry["eval_v4_version"], entry["converter_reviewed"]) == ("1.1.0", "251f9dd")
    assert (_REAL.CANDIDATES, _REAL.ROUNDS) == (70, 10)
    lines = (REPO / OUTPUT_DIR / LAUNCHES_NAME).read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1 + 2 * 700
    excluded = (REPO / OUTPUT_DIR / EXCLUDED_NAME).read_text(encoding="utf-8").splitlines()[1:]
    assert [line.split(",")[0] for line in excluded].count("before") == 5
    assert [line.split(",")[0] for line in excluded].count("after") == 8
    dev = (REPO / OUTPUT_DIR / DEV_NAME).read_text(encoding="utf-8").splitlines()
    assert dev[0] == "run_id,experiment,role,exec_index,overall" and len(dev) == 1 + 12
    assert [line.split(",")[0] for line in dev[1:]] == sorted(_REAL.NAMED_RUN_IDS)
    dev_entry = files[f"{OUTPUT_DIR}/{DEV_NAME}"]
    assert dev_entry["source_sha256"] == "b9559882338620a5f1d42097771a933bafb544ff8e34ac7e1c883438f6b2b28d"
    assert dev_entry["sha256"] == sha256_file(REPO / OUTPUT_DIR / DEV_NAME)
    assert dev_entry["original_path"] == "/mnt/cold/scenelab-isarc27/eval_v4/dev/v1.0/eval_v4_runs.csv"
