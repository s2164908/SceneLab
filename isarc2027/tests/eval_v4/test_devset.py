import dataclasses
import json
from pathlib import Path

import pytest

from eval_v4.__main__ import main
from eval_v4.devset import (
    ALLOWED_CANDIDATE_KEYS, ALLOWED_EXECUTION_KEYS, ALLOWED_SELECTION_KEYS, ALLOWED_TOP_KEYS, DevsetError,
    counts_per_task, devset_index, entries_of, format_listing, load_records, parse_record, unscored_executions,
)

# Keys a record has that eval_v4 must never look at; their presence must not matter.
FORBIDDEN_TOP = {"outcome_code": "X", "status": "Y", "reason": "Z", "compile": {"ok": True}, "matrix": {}}
FORBIDDEN_EXEC = {"verification": {"verdict": "pass"}, "receipt_sha256": "0" * 64, "worker_seconds": 1.0}


def execution(candidate, purpose="hazard", seed=7, directory="/ev/x"):
    return {"candidate_id": candidate, "evidence_dir": directory, "purpose": purpose, "seed": seed,
            "perturbations": {}, **FORBIDDEN_EXEC}


def candidate(cid, generation=0, parent=None):
    return {"candidate_id": cid, "round": generation, "parent_id": parent, "scene_sha256": "f" * 64}


def record(run_id="r1", task_id="t1", seed=11, candidates=(), executions=(), selection=None):
    return {"run_id": run_id, "task_id": task_id, "capability": 1, "task_kind": "C", "seed": seed,
            "candidates": list(candidates), "executions": list(executions), "selection": selection,
            **FORBIDDEN_TOP}


def selection(cid, execution_index, replay_index):
    return {"candidate_id": cid, "execution_index": execution_index, "replay_index": replay_index,
            "passed": True, "failure": None, "replay_shares_selection_draw": True}


def parsed(raw, experiment="stage31"):
    return parse_record(raw, experiment=experiment, record_path=Path(f"{raw['run_id']}.json"))


def single_candidate_record(**kw):
    return record(candidates=[candidate("c0")], executions=[execution("c0"), execution("c0", "replay")],
                  selection=selection("c0", 0, 1), **kw)


class Spy(dict):
    """A dict that notes every key looked at, nested containers included."""

    def __init__(self, data, log, path=""):
        # `perturbations` is an allowed key whose whole value may be copied
        super().__init__({k: v if k == "perturbations" else self._wrap(v, log, f"{path}/{k}")
                          for k, v in data.items()})
        self._log, self._path = log, path

    @staticmethod
    def _wrap(value, log, path):
        if isinstance(value, dict):
            return Spy(value, log, path)
        if isinstance(value, list):
            return [Spy._wrap(v, log, path + "[]") for v in value]
        return value

    def _note(self, key):
        self._log.add(f"{self._path}/{key}")

    def __getitem__(self, key):
        self._note(key)
        return super().__getitem__(key)

    def get(self, key, default=None):
        self._note(key)
        return super().get(key, default)

    def __contains__(self, key):
        self._note(key)
        return super().__contains__(key)

    def keys(self):
        raise AssertionError("iterating the keys of a record is not allowed")

    items = values = __iter__ = keys


def test_roles_same_execution_listed_once_per_role():
    entries = entries_of(parsed(single_candidate_record()))
    assert [(e.role, e.index, e.same_execution) for e in entries] == [("gen0", 0, True), ("selected", 0, True)]
    assert entries[0].gen0 is entries[1].gen0 is entries[0].execution


def test_selected_can_be_a_later_candidate():
    raw = record(candidates=[candidate("c0"), candidate("c1", 1, "c0")],
                 executions=[execution("c0"), execution("c1"), execution("c1", "replay")],
                 selection=selection("c1", 1, 2))
    entries = entries_of(parsed(raw))
    assert [(e.role, e.index, e.same_execution, e.execution.candidate_id) for e in entries] == [
        ("gen0", 0, False, "c0"), ("selected", 1, False, "c1")]
    assert all(e.gen0.index == 0 for e in entries)


def test_no_selection_gives_gen0_and_the_last_executed_candidate_as_final():
    raw = record(candidates=[candidate("c0"), candidate("c1", 1, "c0"), candidate("c2", 2, "c1")],
                 executions=[execution("c0"), execution("c1"), execution("c2")])
    r = parsed(raw)
    entries = entries_of(r)
    assert [(e.role, e.index, e.execution.candidate_id, e.same_execution) for e in entries] == [
        ("gen0", 0, "c0", False), ("final", 2, "c2", False)]  # never "selected"
    assert all(e.gen0.index == 0 for e in entries) and r.final_index == 2 and r.selected_index is None
    assert [(x.index, why.split()[0]) for x, why in unscored_executions(r)] == [(1, "candidate")]


def test_final_is_the_last_executed_candidate_not_the_last_candidate():
    raw = record(candidates=[candidate("c0"), candidate("c1", 1, "c0"), candidate("c2", 2, "c1")],
                 executions=[execution("c0"), execution("c1")])  # c2 was never run
    assert [(e.role, e.index) for e in entries_of(parsed(raw))] == [("gen0", 0), ("final", 1)]


def test_a_one_candidate_record_without_selection_has_no_extra_final_entry():
    raw = record(candidates=[candidate("c0")], executions=[execution("c0")])
    r = parsed(raw)
    assert [e.role for e in entries_of(r)] == ["gen0"] and r.final_index == 0 == r.gen0_index
    assert unscored_executions(r) == []


def test_a_selection_means_no_final_entry():
    r = parsed(record(candidates=[candidate("c0"), candidate("c1", 1, "c0")],
                      executions=[execution("c0"), execution("c1"), execution("c1", "replay")],
                      selection=selection("c1", 1, 2)))
    assert r.final_index is None and [e.role for e in entries_of(r)] == ["gen0", "selected"]


def test_no_executed_candidate_means_no_final():
    r = parsed(record(candidates=[candidate("c0")]))
    assert r.final_index is None and entries_of(r) == []


def test_final_out_of_generation_order_is_an_error_not_a_guess():
    raw = record(candidates=[candidate("c0"), candidate("c1", 1, "c0")],
                 executions=[execution("c0"), execution("c1"), execution("c0")])
    with pytest.raises(DevsetError):  # also: two hazard executions of the first candidate
        parsed(raw)
    raw = record(candidates=[candidate("c0"), candidate("c1", 1, "c0"), candidate("c2", 2, "c1")],
                 executions=[execution("c0"), execution("c2"), execution("c1")])
    with pytest.raises(DevsetError, match="newest executed candidate"):
        parsed(raw)  # caught when the record is loaded


def test_roles_come_from_the_output_module_only():
    from eval_v4 import devset, output
    assert "final" in output.ROLES and not hasattr(devset, "ROLES")
    entry = entries_of(parsed(single_candidate_record()))[0]
    with pytest.raises(ValueError, match="role"):
        dataclasses.replace(entry, role="chosen")
    assert dataclasses.replace(entry, role="final").role == "final"


def test_replay_is_never_scored():
    r = parsed(single_candidate_record())
    assert [(x.index, why.split()[0]) for x, why in unscored_executions(r)] == [(1, "replay")]


def test_record_with_no_candidate_has_no_entries():
    r = parsed(record())
    assert entries_of(r) == [] and r.gen0_index is None


def test_first_candidate_never_executed_has_no_gen0():
    r = parsed(record(candidates=[candidate("c0")]))
    assert entries_of(r) == []


def test_selection_without_gen0_is_an_error_not_a_guess():
    raw = record(candidates=[candidate("c0"), candidate("c1", 1, "c0")],
                 executions=[execution("c1"), execution("c1", "replay")], selection=selection("c1", 0, 1))
    with pytest.raises(DevsetError, match="without a gen0"):
        entries_of(parsed(raw))


@pytest.mark.parametrize("mutate, message", [
    (lambda r: r["selection"].update(execution_index=5), "out of range"),
    (lambda r: r["selection"].update(candidate_id="other"), "does not point"),
    (lambda r: r["selection"].update(replay_index=0), "replay"),
    (lambda r: r["executions"].append(execution("c0")), "hazard executions"),
    (lambda r: r["candidates"][0].update(parent_id="p"), "generation-0 root"),
    (lambda r: r["candidates"][0].update(round=2), "generation-0 root"),
    (lambda r: r.update(seed="11"), "seed"),
    (lambda r: r.update(seed=True), "seed"),
    (lambda r: r["executions"][0].pop("evidence_dir"), "evidence_dir"),
])
def test_malformed_records_raise(mutate, message):
    raw = single_candidate_record()
    mutate(raw)
    with pytest.raises(DevsetError, match=message):
        parsed(raw)


def test_only_allowed_keys_are_read():
    log = set()
    raw = record(candidates=[candidate("c0"), candidate("c1", 1, "c0")],
                 executions=[execution("c0"), execution("c1"), execution("c1", "replay")],
                 selection=selection("c1", 1, 2))
    r = parse_record(Spy(raw, log), experiment="stage31", record_path=Path("r1.json"))
    entries_of(r)
    allowed = {
        *(f"/{k}" for k in ALLOWED_TOP_KEYS),
        *(f"/candidates[]/{k}" for k in ALLOWED_CANDIDATE_KEYS),
        *(f"/selection/{k}" for k in ALLOWED_SELECTION_KEYS),
        *(f"/executions[]/{k}" for k in ALLOWED_EXECUTION_KEYS),
    }
    assert log <= allowed, sorted(log - allowed)
    assert {"/run_id", "/executions[]/evidence_dir", "/selection/execution_index"} <= log


def write_records(root: Path, experiment: str, raws: list[dict]) -> None:
    folder = root / experiment / "records"
    folder.mkdir(parents=True)
    for raw in raws:
        (folder / f"{raw['run_id']}.json").write_text(json.dumps(raw), encoding="utf-8")


def test_relaunch_cell_only_the_file_with_executions_is_live(tmp_path):
    empty = record(run_id="a-first", candidates=[candidate("c0")])
    live = single_candidate_record()
    live["run_id"] = "b-second"
    write_records(tmp_path, "stage31", [empty, live])
    records = load_records(tmp_path, experiments=["stage31"])
    by_id = {r.run_id: r for r in records}
    assert by_id["a-first"].superseded_by == "b-second" and by_id["b-second"].superseded_by is None
    assert [e.run_id for e in devset_index(tmp_path) if e.experiment == "stage31"] == ["b-second", "b-second"]


def test_two_live_files_in_one_cell_are_ambiguous(tmp_path):
    first, second = single_candidate_record(), single_candidate_record()
    second["run_id"] = "r2"
    write_records(tmp_path, "stage31", [first, second])
    with pytest.raises(DevsetError, match="cannot tell which is live"):
        load_records(tmp_path, experiments=["stage31"])


def test_same_task_other_seed_is_another_cell(tmp_path):
    first, second = single_candidate_record(), single_candidate_record()
    second["run_id"], second["seed"] = "r2", 22
    write_records(tmp_path, "stage31", [first, second])
    assert all(r.superseded_by is None for r in load_records(tmp_path, experiments=["stage31"]))


def test_unknown_experiment_is_refused(tmp_path):
    with pytest.raises(ValueError, match="experiment"):
        load_records(tmp_path, experiments=["pilot"])


# ---- the real dev set -----------------------------------------------------------------------------

@pytest.fixture(scope="module")
def real_records():
    return load_records()


def test_real_dev_set_has_108_cells_in_109_files(real_records):
    cells = {r.cell for r in real_records}
    assert len(real_records) == 109 and len(cells) == 108
    assert sum(1 for c in cells if c[0] == "stage31") == 81 and sum(1 for c in cells if c[0] == "site") == 27
    assert [(r.run_id, r.superseded_by) for r in real_records if r.superseded_by] == [
        ("s31-98bb59b6ab8422b52a85", "s31-b13f559e5b3e2cbeb51a")]


def test_real_dev_set_entry_counts(real_records):
    entries = [e for r in real_records for e in entries_of(r)]
    assert sum(len(r.executions) for r in real_records) == 230
    by_role = {role: sum(e.role == role for e in entries) for role in ("gen0", "selected", "final")}
    assert by_role == {"gen0": 97, "selected": 71, "final": 19} and len(entries) == 187
    assert len({(e.run_id, e.index) for e in entries}) == 120
    # every execution is either scored or accounted for
    assert sum(len(unscored_executions(r)) for r in real_records) == 230 - 120
    assert sum(r.gen0_index is None for r in real_records) == 12 and sum(r.selection is None for r in real_records) == 38


def test_real_final_entries(real_records):
    finals = [(r, e) for r in real_records for e in entries_of(r) if e.role == "final"]
    assert len(finals) == 19 and all(r.selection is None and e.index != r.gen0_index for r, e in finals)
    # 15 + 1 stage31 records and 3 site records; all but one ran four candidates, the last is execution 3
    assert sorted(e.experiment for _, e in finals).count("site") == 3
    assert sorted(e.index for _, e in finals).count(3) == 18 and sorted(e.index for _, e in finals).count(1) == 1
    # the 7 one-candidate records without a selection get no final entry (the final is gen0 itself)
    assert sum(1 for r in real_records if r.selection is None and r.final_index == r.gen0_index and r.executions) == 7
    # no execution is both final and gen0/selected
    assert all((e.run_id, e.index) not in {(x.run_id, x.index) for x in entries_of(r) if x.role != "final"}
               for r, e in finals)


def test_real_selected_differs_from_gen0_in_four_records(real_records):
    different = [r.run_id for r in real_records if r.selected_index not in (None, r.gen0_index)]
    assert len(different) == 4


def test_real_counts_per_task_add_up(real_records):
    rows = counts_per_task(real_records)
    assert sum(r.records for r in rows) == 109 and sum(r.gen0 for r in rows) == 97
    assert sum(r.selected for r in rows) == 71 and sum(r.final for r in rows) == 19
    assert sum(r.executions for r in rows) == 230
    assert {r.task_id for r in rows if r.experiment == "site"} == {f"i27-s{s}-w{w}" for s in (2, 5, 8) for w in (1, 2, 3)}


def test_real_evidence_dirs_exist_when_the_data_disk_is_mounted(real_records):
    entries = [e for r in real_records for e in entries_of(r)]
    if not any(e.evidence_path.is_dir() for e in entries):
        pytest.skip("evidence directories are not mounted")
    assert all(e.evidence_path.is_dir() for e in entries)


def test_cli_list_and_entries(capsys):
    assert main(["devset", "--list"]) == 0
    out = capsys.readouterr().out
    assert "o2-c6" in out and "records: 109 files, 108 cells (stage31 81, site 27)" in out
    assert "entries to score: 187 (gen0 97, selected 71, final 19)" in out
    assert " final " in out.splitlines()[0]
    assert main(["devset", "--entries"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 187 and sum(" final execution=" in line for line in lines) == 19
    assert main(["devset"]) == 2


def test_cli_bad_root(capsys, tmp_path):
    assert main(["devset", "--list", "--root", str(tmp_path)]) == 0  # no records: an empty listing
    assert "records: 0 files, 0 cells" in capsys.readouterr().out
    write_records(tmp_path, "site", [record(run_id="bad", seed="x")])
    assert main(["devset", "--list", "--root", str(tmp_path)]) == 1
    assert "INVALID" in capsys.readouterr().out


def test_listing_text_for_a_small_set(tmp_path):
    write_records(tmp_path, "stage31", [single_candidate_record()])
    text = format_listing(load_records(tmp_path, experiments=["stage31"]))
    assert "t1" in text and "records: 1 files, 1 cells" in text
