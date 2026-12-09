"""A48: the 12/01 WP10 import after WP10-expert-DEVIATIONS D8 (``analysis/export_wp10_expert.py``, the render side
``analysis/wp10_expert.py``, the macros), on the synthetic stand-ins of ``tests/wp10_counts_synth.py``: the four counts
(schema, provenance, the D8 item 5 gate, the consistency refusals), a D15-style count table (parse, the prefix pin,
the cross-check with the layers), the renders check, the whole import and what make_all reads of it.  A49: the form
closed early (WP10-expert-DEVIATIONS D9): ``counts.json`` v2 with ``form_closed_at``, its stops, the import-time
future warning and the close-date macros.

The first tests (to the C11 heading) are A39's tests of input pieces of ``analysis/wp10.py`` (C5 eval_v4 parts layout,
C6 naive timestamps, C7 coding sheets): that module stays as frozen, tested library code, but since D8 nothing in the
WP10 chain calls it (no response CSV, no key_sealed.json, no coding; D8 items 2, 4, 6, 7)."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Final

import pytest

from analysis import wp10
from analysis.wp10 import EvalV4Runs, Wp10Error
from tests import wp10_synth as syn


@pytest.fixture(scope="module")
def sealed():
    return syn.synthetic_key()


# --------------------------------------------------------------------------------------------- hooks on Page


def test_pages_carry_hazard_family_and_an_uncomputed_gear_slot(sealed):
    pages = wp10.pages_from_key_sealed(sealed)
    assert [p.hazard_family for p in pages] == [e["hazard_family"] for e in sealed["pages"]]
    assert all(p.gear_humanoid is None for p in pages)
    subs = wp10.parse_form_rows(syn.responses_rows(sealed)[:4], 10, naive_format=syn.NAIVE_FORMAT,
                                naive_tz=syn.NAIVE_TZ)
    s = wp10.wp10_summary(subs, pages, labels={}, wp5_changes={})
    assert [p["hazard_family"] for p in s["pages"]] == [e["hazard_family"] for e in sealed["pages"]]
    assert {p["gear_humanoid"] for p in s["pages"]} == {None}
    assert "by_hazard" not in json.dumps(s)  # carried, never aggregated (R1 waits)


# --------------------------------------------------------------------------------------------- C6 timestamps


def test_en_gb_naive_timestamps_on_both_sides_of_the_x5_cutoff():
    kw = dict(naive_format=syn.NAIVE_FORMAT, naive_tz=syn.NAIVE_TZ)
    inside = wp10.parse_timestamp("01/12/2026 22:59:59", **kw)
    late = wp10.parse_timestamp("01/12/2026 23:00:00", **kw)
    # the expected instants come from the zone itself; that 22:59:59 there is the registered cutoff is asserted, so the
    # synthetic responses' X5 pair (wp10_synth.respondents) straddles it under NAIVE_TZ (A42)
    zone = ZoneInfo(syn.NAIVE_TZ)
    assert inside == datetime(2026, 12, 1, 22, 59, 59, tzinfo=zone).astimezone(UTC)
    assert late == datetime(2026, 12, 1, 23, 0, 0, tzinfo=zone).astimezone(UTC)
    assert inside == wp10.X5_CUTOFF == datetime(2026, 12, 1, 11, 59, 59, tzinfo=UTC)
    assert late > wp10.X5_CUTOFF
    # day first, never guessed: 02/12 is 2 December, and 13/12 parses while 12/13 is refused
    assert wp10.parse_timestamp("02/12/2026 10:00:00", **kw).month == 12
    with pytest.raises(Wp10Error, match="does not match"):
        wp10.parse_timestamp("12/13/2026 10:00:00", **kw)
    with pytest.raises(Wp10Error, match="no time zone"):
        wp10.parse_timestamp("01/12/2026 22:59:59")
    # the zone-aware Forms download still parses without the options, AM/PM in either case (en_GB may write "pm")
    assert wp10.parse_timestamp("2026/12/01 10:59:59 PM GMT+11") == wp10.X5_CUTOFF
    assert wp10.parse_timestamp("2026/12/01 10:59:59 pm GMT+11") == wp10.X5_CUTOFF
    assert wp10.parse_timestamp("2026/12/01 12:00:00 am GMT+11") == wp10.parse_timestamp("2026/12/01 12:00:00 AM GMT+11")
    assert wp10.parse_timestamp("2026/12/01 12:00:00 am GMT+11") == datetime(2026, 11, 30, 13, 0, tzinfo=UTC)


def _dst_edge(local: datetime, zone: ZoneInfo) -> str | None:
    """'fold' (the wall-clock time occurs twice), 'gap' (it is skipped) or None, from the zone's own rules."""
    early, late = local.replace(tzinfo=zone, fold=0), local.replace(tzinfo=zone, fold=1)
    if early.utcoffset() == late.utcoffset():
        return None
    return "fold" if early.astimezone(UTC).astimezone(zone).replace(tzinfo=None) == local else "gap"


def test_naive_local_times_in_a_dst_change_are_refused():
    kw = dict(naive_format=syn.NAIVE_FORMAT, naive_tz=syn.NAIVE_TZ)
    zone = ZoneInfo(syn.NAIVE_TZ)
    # the stamps below are DST edges in NAIVE_TZ (asserted, not assumed: A42)
    assert _dst_edge(datetime(2026, 4, 5, 2, 30), zone) == "fold"
    assert _dst_edge(datetime(2026, 10, 4, 2, 30), zone) == "gap"
    with pytest.raises(Wp10Error, match="ambiguous"):
        wp10.parse_timestamp("05/04/2026 02:30:00", **kw)  # clocks go back 03:00 -> 02:00
    with pytest.raises(Wp10Error, match="does not exist"):
        wp10.parse_timestamp("04/10/2026 02:30:00", **kw)  # clocks go forward 02:00 -> 03:00
    with pytest.raises(Wp10Error, match="time zone"):
        wp10.parse_timestamp("01/12/2026 10:00:00", naive_format=kw["naive_format"], naive_tz="Mars/Base")


# --------------------------------------------------------------------------------------------- C7 coding sheets


def _subs(sealed):
    return wp10.parse_form_rows(syn.responses_rows(sealed), 10, naive_format=syn.NAIVE_FORMAT, naive_tz=syn.NAIVE_TZ)


def test_coding_sheet_maps_rows_to_unit_ids(tmp_path, sealed):
    subs = _subs(sealed)
    a, _d = syn.coding_sheets(sealed)
    (tmp_path / "a.csv").write_bytes(a)
    coder = wp10.load_coding_sheet(tmp_path / "a.csv", subs)
    units = {(s.sid, box) for s in subs for box in s.text_boxes()}
    assert set(coder) == units
    assert coder[("r001", "C1")] == frozenset({"REAL", "VIS"}) and coder[("r001", "F2")] == frozenset({"HAZ"})


@pytest.mark.parametrize(
    ("rows", "match"),
    [
        ([["row", "box", "codes"], ["1", "C2", "HAZ"]], "not a non-empty text box"),  # row 1's C2 is empty
        ([["row", "box", "codes"], ["99", "C1", "HAZ"]], "no data row 99"),
        ([["row", "box", "codes"], ["1", "C11", "HAZ"]], "box"),
        ([["row", "box", "codes"], ["1", "C1", "HAZ;GLARE"]], "unknown code"),
        ([["row", "box", "codes"], ["1", "C1", ""]], "no code"),
        ([["row", "box", "codes"], ["1", "C1", "HAZ;HAZ"]], "twice"),
        ([["row", "box", "codes"], ["1", "C1", "HAZ"], ["1", "C1", "VIS"]], "twice"),
        ([["row", "box", "code"], ["1", "C1", "HAZ"]], "columns"),
        ([["row", "box", "codes"], ["x", "C1", "HAZ"]], "row"),
    ],
)
def test_coding_sheet_refusals(tmp_path, sealed, rows, match):
    (tmp_path / "s.csv").write_bytes(syn.to_csv(rows))
    with pytest.raises(Wp10Error, match=match):
        wp10.load_coding_sheet(tmp_path / "s.csv", _subs(sealed))


# --------------------------------------------------------------------------------------------- C5 eval_v4 parts


def test_eval_v4_labels_from_the_parts_layout(tmp_path, sealed):
    root = syn.write_eval_parts(tmp_path / "v1.0", sealed)
    pages = wp10.pages_from_key_sealed(sealed)
    runs = EvalV4Runs.from_key_sealed(sealed, dir_override=root)
    paths = wp10.resolve_eval_v4_files(runs, [p.run_id for p in pages])
    assert all(paths[p.run_id].name == f"{p.run_id}__selected__0.json" for p in pages)
    assert {paths[p.run_id].parent.parent.name for p in pages} == {"site", "stage31"}
    q2 = wp10.eval_v4_field_labels(runs, pages, ("layers", "scene"), file_name=None)
    q3 = wp10.eval_v4_field_labels(runs, pages, ("layers", "safety"), file_name=None)
    for p in pages:
        doc = json.loads(syn.eval_doc(p.run_id, "selected"))
        assert (q2[p.page_no], q3[p.page_no]) == (doc["layers"]["scene"], doc["layers"]["safety"])


def test_eval_v4_parts_without_sums_use_the_run_manifests(tmp_path, sealed):
    root = syn.write_eval_parts(tmp_path / "v1.0", sealed)
    (root / "RUNS.SHA256SUMS").unlink()
    runs = EvalV4Runs.from_key_sealed(sealed, dir_override=root)
    pages = wp10.pages_from_key_sealed(sealed)
    assert wp10.resolve_eval_v4_files(runs, [p.run_id for p in pages]).keys() == {p.run_id for p in pages}


def test_eval_v4_resolution_refusals(tmp_path, sealed):
    root = syn.write_eval_parts(tmp_path / "v1.0", sealed)
    pages = wp10.pages_from_key_sealed(sealed)
    run = pages[1].run_id
    shas = dict(sealed["eval_v4_runs"]["json_sha256"])
    # no listed file of the run has the sealed sha256
    bad = EvalV4Runs(root, {**shas, run: "0" * 64})
    with pytest.raises(Wp10Error, match="sha256 differs"):
        wp10.resolve_eval_v4_files(bad, [run])
    # no file of the run at all
    with pytest.raises(Wp10Error, match="no eval_v4 file"):
        wp10.resolve_eval_v4_files(EvalV4Runs(root, {"ghost": "0" * 64}), ["ghost"])
    # two listed files with the sealed sha256
    sums = root / "RUNS.SHA256SUMS"
    line = next(x for x in sums.read_text().splitlines() if f"/{run}__selected__0.json" in x)
    sums.write_text(sums.read_text() + line.replace("__selected__", "__final__") + "\n")
    with pytest.raises(Wp10Error, match="2 files"):
        wp10.resolve_eval_v4_files(EvalV4Runs(root, shas), [run])
    # the file on disk changed after it was listed
    syn.write_eval_parts(tmp_path / "v2", sealed)
    target = next((tmp_path / "v2").glob(f"*/runs/{run}__selected__0.json"))
    target.write_bytes(target.read_bytes() + b" ")
    with pytest.raises(Wp10Error, match="sha256"):
        wp10.eval_v4_field_labels(EvalV4Runs(tmp_path / "v2", shas), pages, ("layers", "scene"), file_name=None)
    # a malformed sums line
    sums.write_text("nothing here\n")
    with pytest.raises(Wp10Error, match="RUNS.SHA256SUMS"):
        wp10.resolve_eval_v4_files(EvalV4Runs(root, shas), [run])


# --------------------------------------------------------------------------------------------- C11 pins (A48)

import dataclasses  # noqa: E402

from analysis import export_wp10_expert as ex  # noqa: E402
from analysis import paper_numbers  # noqa: E402
from analysis import wp3_old  # noqa: E402
from analysis import wp10_expert as we  # noqa: E402
from analysis.paper_numbers import numbers_tex  # noqa: E402
from analysis.tex_blocks import MAIN_TEX, read_blocks  # noqa: E402
from tests import wp10_counts_synth as cs  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
COLD_REG = Path("/mnt/cold/scenelab-isarc27/v4/registration")
REAL_VERDICTS = Path("/mnt/cold/scenelab-isarc27/lane-a/wp10/wp10_verdicts.json")  # Lane A's own export (bec87431)
REAL_RENDERS = Path("/mnt/cold/scenelab-isarc27/v4/wp10/intake-v2/wp10_renders.json")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_pins_are_the_named_values():
    p = we.PINS
    assert p.registration == wp10.REGISTRATION_SHA256 == "44f93e1184334aa3a2668ac0a6db4b4ab0988be159a10581e72de25a7f6ee15e"
    # append-only file: pinned by prefix through D8, which the import implements; the PM appends one more entry on
    # 12/01, so the whole file's sha256 is recorded at import, never pinned
    assert (p.deviations_prefix_sha256, p.deviations_prefix_bytes) == we.DEVIATIONS_THROUGH_D8 == (
        "03a97cfbdf8fda011ab2ce3029256d478b253f5f1b422ea2b7581fa51e7f1760", 91144)
    assert we.DEVIATIONS_THROUGH_D7 == ("9dccfb52e352fc7084b14346926ab71e166c452cdb75f515ed9ca98f9ec86593", 59752)
    assert we.DEVIATIONS_THROUGH_D6 == ("1dee3a812cb4cbc86a6e9046ca47085fd268f89109dd74c5bc622e08b5a4ad54", 50463)
    assert we.DEVIATIONS_THROUGH_D5 == ("c97335a21708cb86d7b94f195ade3d36b732e301b390481703b0c20e85556170", 38582)
    assert we.DEVIATIONS_THROUGH_D4 == ("eb8aade82833f62bb1dc0fc26b5534dc0a2a49fefcf823aa35247787698911d5", 28846)
    assert p.verdicts == "bec87431c04fce0bac471aa8c5ecc42dc8509843f071f04840da9653a0c8ea34"
    assert p.renders == "58030772a3c4c82943fdb59c706eb5c5cee4ccc1f5c2cfcc3fc53e67176df067"
    # D8 items 4, 6, 7: neither the response CSV nor key_sealed.json (nor the form snapshot it was read with) is an input
    assert {f.name for f in dataclasses.fields(p)} == {"registration", "deviations_prefix_sha256",
                                                       "deviations_prefix_bytes", "verdicts", "renders"}
    assert (wp3_old.D15_BYTES, wp3_old.D15_SHA256[:8]) == (54256, "198ea956")  # the count table's prefix pin


@pytest.mark.skipif(not COLD_REG.exists(), reason="registration not on this machine")
def test_real_registration_files_have_the_pinned_prefixes():
    assert _sha((COLD_REG / "WP10-expert-v1.md").read_bytes()) == we.PINS.registration
    raw = (COLD_REG / "WP10-expert-DEVIATIONS.md").read_bytes()
    for sha, n in (we.DEVIATIONS_THROUGH_D8, we.DEVIATIONS_THROUGH_D7, we.DEVIATIONS_THROUGH_D6,
                   we.DEVIATIONS_THROUGH_D5, we.DEVIATIONS_THROUGH_D4):
        assert len(raw) >= n and _sha(raw[:n]) == sha
    assert we.deviation_entries(raw[:we.PINS.deviations_prefix_bytes].decode())[-1] == we.D8_ENTRY
    assert raw[we.DEVIATIONS_THROUGH_D7[1]:].startswith("\n## D8（".encode())


@pytest.mark.skipif(not REAL_VERDICTS.exists() or not REAL_RENDERS.exists(), reason="WP10 files not on this machine")
def test_real_verdicts_and_renders_files_have_their_pins():
    assert _sha(REAL_VERDICTS.read_bytes()) == we.PINS.verdicts
    assert _sha(REAL_RENDERS.read_bytes()) == we.PINS.renders
    rows = we.verdict_rows(REAL_VERDICTS.read_bytes())
    assert all(r["stratum"] is None for r in rows.values() if r["eval_v4_overall"] not in we.EVALUABLE)


# --------------------------------------------------------------------------------------------- counts.json


def test_synthetic_counts_pass_and_come_back_with_their_entries():
    out = we.check_counts(cs.counts_doc())
    assert out["counts"] == {"agreed": 7, "withdrew": 3, "on_time": 2, "late": 0}
    assert out["entries"] == [8, 9] and out["provenance"]["given_by"] == "PM"
    assert set(out["provenance"]["sources"]) == set(we.COUNT_KEYS)
    assert out["form_closed_at"] == cs.counts_doc()["form_closed_at"]
    assert (out["consistent"], out["early_count"], out["warnings"], out["import_warnings"]) == (True, False, [], [])
    assert out["import_now"] is None  # no clock without the import


@pytest.mark.parametrize(("changes", "message"), [
    ({"schema": "wp10-counts/v0"}, "schema"),
    ({"schema": "wp10-counts/v1"}, "schema"),  # A49: v1 is refused like any other wrong schema
    ({"extra": 1}, "keys"),
    ({"agreed": True}, "agreed is not a count"),
    ({"late": -1}, "late is not a count"),
    ({"on_time": 1.0}, "on_time is not a count"),
    ({"provenance.given_by": "user"}, "given_by is not PM"),
    ({"provenance.counted_at": "1/12/2026 10:00"}, "ISO timestamp with an offset"),
    ({"provenance.counted_at": "2026-12-02"}, "ISO timestamp with an offset"),  # a date only
    ({"provenance.counted_at": "2026-12-02T09:30:00"}, "ISO timestamp with an offset"),  # no offset
    ({"provenance.counted_at": 20261202}, "ISO timestamp with an offset"),
    ({"provenance.counted_at": "20261202T093000+1100"}, "ISO timestamp with an offset"),  # A49 r1 item 7
    ({"provenance.counted_at": "2026-12-02T09:30+11:00"}, "ISO timestamp with an offset"),
    ({"provenance.counted_on": "2026-12-02"}, "provenance keys"),  # counted_at replaces it
    ({"provenance.registration_entries": ["WP10-expert-DEVIATIONS D8"]}, "appends after it"),
    ({"provenance.registration_entries": ["WP10-expert-DEVIATIONS D9"]}, "appends after it"),
    ({"provenance.registration_entries": ["WP10-expert-DEVIATIONS D8", "WP10-expert-DEVIATIONS D8"]}, "twice"),
    ({"provenance.registration_entries": ["WP10-expert-DEVIATIONS D8", "WP3-analysis-DEVIATIONS D16"]}, "is not"),
    ({"provenance.sources": {"agreed": {"by": "user", "record": "x"}}}, "sources keys"),
])
def test_counts_schema_and_provenance_refusals(changes, message):
    doc = cs.counts_doc()
    for key, value in changes.items():
        if key.startswith("provenance."):
            doc["provenance"][key.removeprefix("provenance.")] = value
        else:
            doc[key] = value
    with pytest.raises(we.Wp10ExpertError, match=message):
        we.check_counts(doc)


@pytest.mark.parametrize(("count", "by"), [("agreed", "pm_timestamp_column"), ("on_time", "user"), ("late", "user")])
def test_each_count_names_who_gave_it(count, by):
    doc = cs.counts_doc()
    doc["provenance"]["sources"][count]["by"] = by
    with pytest.raises(we.Wp10ExpertError, match=f"sources.{count}.by"):
        we.check_counts(doc)
    doc = cs.counts_doc()
    doc["provenance"]["sources"][count]["record"] = " "
    with pytest.raises(we.Wp10ExpertError, match="record is empty"):
        we.check_counts(doc)


@pytest.mark.parametrize("on_time", [3, 4, 9])
def test_the_d8_gate_refuses_three_or_more_in_time(on_time):
    """D8 item 5: at 3 or more submissions in time D8 does not apply; refused even when the counts are consistent."""
    with pytest.raises(we.D8NotApplicable, match="does not apply"):
        we.check_counts(cs.counts_doc(agreed=12, withdrew=0, on_time=on_time, late=0))


@pytest.mark.parametrize("changes", [
    {"schema": "wp10-counts/v0"}, {"extra": 1}, {"late": -1}, {"agreed": 1, "withdrew": 2},
    {"provenance.counted_at": "not a time"}, {"provenance.given_by": "user"}, {"provenance": None},
    {"late": 1}, {"form_closed_at": "not a time"}, {"form_closed_at": "2026-12-05T09:00:00+11:00"},  # A49's stops
    {"provenance.counted_at": "2026-11-24T09:00:00+11:00"},
])
def test_the_d8_gate_comes_before_every_other_check(changes):
    """N3: a file with on_time >= 3 always stops as "D8 does not apply" (exit 3), whatever else is wrong in it."""
    with pytest.raises(we.D8NotApplicable):
        we.check_counts(cs.counts_doc(on_time=3, **changes))


def test_withdrew_more_than_agreed_is_refused():
    with pytest.raises(we.Wp10ExpertError, match="more reviewers withdrew than agreed"):
        we.check_counts(cs.counts_doc(agreed=2, withdrew=3, on_time=0, late=0))


@pytest.mark.parametrize("changes", [
    {"agreed": 4, "withdrew": 3, "on_time": 2, "late": 0},
    {"agreed": 2, "withdrew": 2, "on_time": 1, "late": 0},
])
def test_counts_that_do_not_add_up_are_a_warning_not_a_stop(changes):
    """PM R384 2: on_time + late > agreed - withdrew is a warning; D8 still applies (its item 5 looks at on_time only),
    the counts are reported as given and flagged."""
    out = we.check_counts(cs.counts_doc(**changes))
    assert out["counts"] == {k: changes[k] for k in we.COUNT_KEYS}
    assert out["consistent"] is False and out["warnings"] == [we.WARN_INCONSISTENT]
    rec = we.counts_check_record(out)
    assert rec["consistent"] is False and rec["warnings"] == [we.WARN_INCONSISTENT]


# --------------------------------------------------------------------------------------------- A49: the early close (D9)


def test_the_schema_is_v2_and_a_v1_file_is_refused():
    """A49: v2 adds form_closed_at at the top level; a v1 file (no form_closed_at) is refused by the keys check, and
    with form_closed_at added but still named v1, by the schema check."""
    assert we.COUNTS_SCHEMA == "wp10-counts/v2" and "form_closed_at" in we.COUNTS_TOP_KEYS
    assert "form_closed_at" not in we.PROVENANCE_KEYS
    v1 = cs.counts_doc(schema="wp10-counts/v1")
    del v1["form_closed_at"]
    with pytest.raises(we.Wp10ExpertError, match="keys"):
        we.check_counts(v1)
    with pytest.raises(we.Wp10ExpertError, match="schema 'wp10-counts/v1' is not wp10-counts/v2"):
        we.check_counts(cs.counts_doc(schema="wp10-counts/v1"))


@pytest.mark.parametrize("value", [
    None, 20261125, "", "2026-11-25", "2026-11-25T18:00:00", "2026-11-25 18:00:00+11:00", "25/11/2026 18:00",
    "2026-11-25T18:00:00+11:00:30",  # an offset with seconds
    # fix round 1 (review item 7): forms Python's fromisoformat takes but the registered format is not
    "20261125T180000+1100", "2026-W48-3T18:00:00+11:00", "2026-11-25T18:00+11:00", "2026-11-25T18:00:00.5+11:00",
    "2026-11-25T18:00:00+11", "2026-11-25T18:00:00 +11:00", "2026-11-25T18:00:00+1100", "2026-11-25t18:00:00+11:00",
    "2026-11-25T18:00:00z", " 2026-11-25T18:00:00+11:00", "2026-11-25T18:00:00+11:00\n",
    "2026-11-25T18:00:00+11:00:00",  # a whole-minute offset written with seconds: the regex must match the whole string
])
def test_stop_1_form_closed_at_must_be_an_iso_timestamp_with_an_offset(value):
    with pytest.raises(we.Wp10ExpertError, match="form_closed_at is not an ISO timestamp with an offset"):
        we.check_counts(cs.counts_doc(form_closed_at=value))


def test_stop_1_a_missing_form_closed_at_is_refused():
    doc = cs.counts_doc()
    del doc["form_closed_at"]
    with pytest.raises(we.Wp10ExpertError, match="form_closed_at"):
        we.check_counts(doc)


@pytest.mark.parametrize("closed", ["2026-12-01T23:00:00+11:00", "2026-12-01T12:00:00Z", "2026-12-05T09:00:00+11:00"])
def test_stop_2_a_close_after_the_x5_cutoff_is_refused(closed):
    """A close after X5 is not an early close: refused (the counts are counted after it, so stop 3 does not apply)."""
    doc = cs.counts_doc(form_closed_at=closed, **{"provenance.counted_at": "2026-12-06T09:30:00+11:00"})
    with pytest.raises(we.Wp10ExpertError, match="form_closed_at is later than the X5 cutoff"):
        we.check_counts(doc)


def test_stop_2_a_close_at_the_cutoff_itself_is_accepted():
    doc = cs.counts_doc(form_closed_at="2026-12-01T22:59:59+11:00")
    assert we.check_counts(doc)["form_closed_at"] == "2026-12-01T22:59:59+11:00"


@pytest.mark.parametrize("counted", ["2026-11-25T17:59:59+11:00", "2026-11-25T06:59:59Z", "2026-11-24T09:00:00+11:00"])
def test_stop_3_a_count_made_before_the_form_was_closed_is_refused(counted):
    doc = cs.counts_doc(**{"provenance.counted_at": counted})  # the form closed 2026-11-25T18:00:00+11:00
    with pytest.raises(we.Wp10ExpertError, match="counted_at is earlier than form_closed_at"):
        we.check_counts(doc)


@pytest.mark.parametrize("counted", ["2026-11-25T18:00:00+11:00", "2026-11-25T07:00:00Z", "2026-11-26T09:00:00+11:00"])
def test_stop_3_a_count_at_or_after_the_close_is_accepted(counted):
    assert we.check_counts(cs.counts_doc(**{"provenance.counted_at": counted}))["warnings"] == []


@pytest.mark.parametrize("late", [1, 3])
def test_stop_4_a_late_submission_after_an_early_close_is_refused(late):
    """The form closed before X5, so no Timestamp can be after X5: a late count means the data or a time is wrong."""
    with pytest.raises(we.Wp10ExpertError, match="late is more than 0"):
        we.check_counts(cs.counts_doc(late=late))


def test_the_new_stops_name_the_field_and_the_rule_never_a_value():
    docs = [cs.counts_doc(form_closed_at="2026-11-27T10:11:12"),
            cs.counts_doc(form_closed_at="2026-12-05T09:00:00+11:00",
                          **{"provenance.counted_at": "2026-12-06T09:30:00+11:00"}),
            cs.counts_doc(**{"provenance.counted_at": "2026-11-24T09:00:00+11:00"}), cs.counts_doc(late=3)]
    for doc in docs:
        with pytest.raises(we.Wp10ExpertError) as error:
            we.check_counts(doc)
        message = str(error.value)
        assert doc["form_closed_at"] not in message and doc["provenance"]["counted_at"] not in message, message
        assert re.search(r"\b(?:form_closed_at|counted_at|late)\b", message), message
    assert "3" not in str(pytest.raises(we.Wp10ExpertError, we.check_counts, docs[-1]).value)


@pytest.mark.parametrize(("closed", "counted"), [
    ("2026-11-25T18:00:00+11:00", "2026-11-25T18:00:00+11:00"),  # counted the moment the form closed
    ("2026-11-25T18:00:00+11:00", "2026-11-26T09:00:00+11:00"),  # after the close, before X5
    ("2026-12-01T22:59:59+11:00", "2026-12-01T11:59:59Z"),  # closed at the cutoff, counted at it
    ("2026-11-25T18:00:00+11:00", "2026-12-02T09:30:00+11:00"),  # after X5
])
def test_the_early_count_warning_does_not_fire_on_a_valid_v2_file(closed, counted):
    """The PM-approved rule (counted_at earlier than min(form_closed_at, X5)) is kept; under stops 2 and 3 it cannot
    fire on a file that passes."""
    out = we.check_counts(cs.counts_doc(form_closed_at=closed, **{"provenance.counted_at": counted}))
    assert out["early_count"] is False and we.WARN_EARLY_COUNT not in out["warnings"] and out["warnings"] == []
    rec = we.counts_check_record(out)
    assert (rec["counted_at"], rec["form_closed_at"], rec["early_count"]) == (counted, closed, False)


def test_the_early_count_rule_is_the_earlier_of_the_close_and_x5():
    t = lambda text: datetime.fromisoformat(text)  # noqa: E731
    closed = t("2026-11-25T18:00:00+11:00")
    assert we.early_count(t("2026-11-25T17:59:59+11:00"), closed) is True
    assert we.early_count(t("2026-11-25T18:00:00+11:00"), closed) is False
    late_close = t("2026-12-05T09:00:00+11:00")  # (refused by stop 2) the rule then takes X5
    assert we.early_count(t("2026-12-01T11:59:58Z"), late_close) is True
    assert we.early_count(t("2026-12-01T11:59:59Z"), late_close) is False
    assert "before the form was closed" in we.WARN_EARLY_COUNT and "X5" in we.WARN_EARLY_COUNT


FUTURE_CLOSED: Final = we.WARN_FUTURE.format(field="form_closed_at")
FUTURE_COUNTED: Final = we.WARN_FUTURE.format(field="provenance.counted_at")


@pytest.mark.parametrize(("now", "expected"), [
    (datetime(2026, 12, 3, tzinfo=UTC), []),
    (datetime(2026, 12, 1, 22, 30, tzinfo=UTC), []),  # the moment counted_at names: not later
    (datetime(2026, 11, 30, tzinfo=UTC), [FUTURE_COUNTED]),
    (datetime(2026, 11, 25, 7, 0, tzinfo=UTC), [FUTURE_COUNTED]),  # the moment the form closed: not later
    (datetime(2026, 11, 24, 12, 0, tzinfo=UTC), [FUTURE_CLOSED, FUTURE_COUNTED]),
])
def test_the_future_warning_for_each_time_field(now, expected):
    """WARN_FUTURE (import only): form_closed_at or counted_at later than the moment the import runs."""
    out = we.check_counts(cs.counts_doc(), now=now)
    assert out["import_warnings"] == expected and out["warnings"] == []
    assert we.counts_check_record(out)["import_warnings"] == expected
    assert out["import_now"] == now.isoformat() and we.counts_check_record(out)["import_now"] == out["import_now"]


def test_import_now_is_recorded_in_utc_to_the_second_and_the_check_uses_what_is_recorded():
    """Fix round 1 (item 8): the recorded import_now is the time the future check used, so load_import can recompute
    it exactly."""
    now = datetime(2026, 12, 2, 9, 30, 0, 700000, tzinfo=ZoneInfo("Australia/Sydney"))  # = counted_at + 0.7 s
    out = we.check_counts(cs.counts_doc(), now=now)
    assert out["import_now"] == "2026-12-01T22:30:00+00:00" and out["import_warnings"] == []
    earlier = datetime(2026, 12, 2, 9, 29, 59, 900000, tzinfo=ZoneInfo("Australia/Sydney"))
    assert we.check_counts(cs.counts_doc(), now=earlier)["import_warnings"] == [FUTURE_COUNTED]  # 09:29:59 < 09:30
    assert FUTURE_CLOSED != FUTURE_COUNTED and set(we.FUTURE_WARNINGS) == {FUTURE_CLOSED, FUTURE_COUNTED}


def test_without_now_the_future_check_is_skipped_and_a_naive_now_is_refused():
    out = we.check_counts(cs.counts_doc(form_closed_at="2026-11-30T10:00:00+11:00",
                                        **{"provenance.counted_at": "2099-12-02T09:30:00+11:00"}))
    assert out["import_warnings"] == []
    with pytest.raises(we.Wp10ExpertError, match="now"):
        we.check_counts(cs.counts_doc(), now=datetime(2026, 12, 3))


def test_wp10_expert_never_reads_the_clock():
    """make_all (load_import) must not read the clock: only the import does (export_wp10_expert)."""
    import inspect

    source = inspect.getsource(we)
    assert not re.search(r"\b(?:now|today|utcnow|time)\(", source)


@pytest.mark.parametrize(("at", "date", "offset", "aoe"), [
    ("2026-11-25T18:00:00+11:00", "25 November 2026", "UTC+11", "24 November 2026"),  # 07:00Z: the AoE day before
    ("2026-11-26T22:59:59+11:00", "26 November 2026", "UTC+11", "25 November 2026"),  # 11:59:59Z: AoE 23:59:59
    ("2026-11-26T23:00:00+11:00", "26 November 2026", "UTC+11", "26 November 2026"),  # 12:00Z: AoE 00:00 that day
    ("2026-11-28T09:15:00+10:30", "28 November 2026", "UTC+10:30", "27 November 2026"),
    ("2026-11-29T20:00:00-05:00", "29 November 2026", "UTC\u221205", "29 November 2026"),
    ("2026-11-29T23:30:00-03:30", "29 November 2026", "UTC\u221203:30", "29 November 2026"),
    ("2026-11-30T23:00:00Z", "30 November 2026", "UTC+00", "30 November 2026"),
    ("2026-12-05T09:00:00+11:00", "5 December 2026", "UTC+11", "4 December 2026"),  # no leading zero
])
def test_form_closed_is_derived_from_form_closed_at_only(at, date, offset, aoe):
    assert we.form_closed(at) == {"at": at, "date": date, "offset": offset, "date_aoe": aoe}


def test_expert_numbers_carry_form_closed():
    table = _parse(cs.d15_table_lines())["table"]
    counts = {"agreed": 7, "withdrew": 3, "on_time": 2, "late": 0}
    n = we.expert_numbers(counts, table, "2026-11-25T18:00:00+11:00")
    assert n["form_closed"] == we.form_closed("2026-11-25T18:00:00+11:00")


def test_deviation_entries_reads_both_heading_styles():
    assert we.deviation_entries("## D7，x\n## D8（y）\n### D9 not a heading\n## D10，z\n") == [7, 8, 10]


# --------------------------------------------------------------------------------------------- the D15 count table


def test_the_d15_table_is_parsed_from_the_prefix_and_not_from_d13():
    raw, n, sha = cs.wp3_deviations()
    out = we.parse_d15_table(raw, n, sha)
    lay = cs.layers()
    for (s, src), (sent, over) in cs.SENT_OVER.items():
        assert out["table"][s][src] == {"layer": len(lay[(s, src)]), "sent": sent, "over_cap": over}
    assert out["table"]["N"]["parents"] == {"layer": 0, "sent": 0, "over_cap": 0}  # no row: 0
    assert out["total"] == {c: sum(r[c] for d in out["table"].values() for r in d.values()) for c in we.COLUMNS}
    by = we.by_stratum(out["table"])
    assert by["layer"]["total"] == out["total"]["layer"] and by["sent"]["P"] + by["sent"]["N"] == out["total"]["sent"]


def test_a_tampered_copy_is_refused_by_the_prefix_pin():
    raw, n, sha = cs.wp3_deviations()
    i = raw.index("| 3 | 2 |".encode())
    bad = raw[:i] + "| 4 | 1 |".encode() + raw[i + len("| 3 | 2 |"):]
    with pytest.raises(we.Wp10ExpertError, match="pinned prefix"):
        we.parse_d15_table(bad, n, sha)
    with pytest.raises(we.Wp10ExpertError, match="pinned prefix"):
        we.parse_d15_table(raw[:n - 1], n, sha)
    # an append after the prefix is accepted (append-only file)
    assert we.parse_d15_table(raw + b"\n## D17\n", n, sha)["total"] == we.parse_d15_table(raw, n, sha)["total"]


def _parse(lines: list[str]) -> dict:
    raw, n, sha = cs.wp3_deviations(lines)
    return we.parse_d15_table(raw, n, sha)


@pytest.mark.parametrize(("edit", "message"), [
    (lambda t: t[:2] + ["  | P | 父场景 | 3 | 2 | 1 |"] + t[2:], "not one of D15's four"),
    (lambda t: t[:2] + ["  | Q | 来源 (a) | 3 | 2 | 1 |"] + t[2:], "not P or N"),
    (lambda t: t[:3] + [t[2]] + t[3:], "given twice"),
    (lambda t: t[:2] + ["  | N | C 类父场景 | 3 | 2 | 2 |"] + t[2:], "not sent \\+ over_cap"),
    (lambda t: t[:2] + ["  | N | C 类父场景 | x | 2 | 2 |"] + t[2:], "not a count"),
    (lambda t: t[:-1] + ["  | 合计 | | 1 | 1 | 0 |"], "not the sum"),
    (lambda t: t[:-1], "no total row"),
    (lambda t: t + ["", *t], "2 tables"),
    (lambda t: [t[0].replace("送审", "sent")] + t[1:], "0 tables"),
])
def test_count_table_refusals(edit, message):
    with pytest.raises(we.Wp10ExpertError, match=message):
        _parse(edit(cs.d15_table_lines()))


def test_no_d15_entry_is_refused():
    head = "# x\n\n## D14，y\n".encode()
    with pytest.raises(we.Wp10ExpertError, match="no D15 entry"):
        we.parse_d15_table(head, len(head), _sha(head))


def test_the_cross_check_refuses_a_layer_mismatch():
    table = _parse(cs.d15_table_lines())["table"]
    sizes = {s: {src: table[s][src]["layer"] for src in we.SOURCES} for s in we.STRATA}
    we.cross_check_layers(table, sizes)
    sizes["P"]["known_errors"] -= 1
    with pytest.raises(we.Wp10ExpertError, match="P/known_errors"):
        we.cross_check_layers(table, sizes)
    with pytest.raises(we.Wp10ExpertError, match="outside"):
        we.cross_check_layers(table, {"P": {"deck": 1}})


def test_the_stratum_rule_is_the_samplers():
    assert we.wp10_stratum("pass", "fail") == "P" and we.wp10_stratum("pass", "infeasible_for_robot") == "P"
    assert we.wp10_stratum("fail", "pass") == "N" and we.wp10_stratum(None, "pass") == "N"
    assert we.wp10_stratum("pass", "pass") is None and we.wp10_stratum("fail", "fail") is None
    assert we.wp10_stratum("pass", "not_evaluable") is None and we.wp10_stratum(None, "no_recorded_execution") is None
    from study.wp10 import sample_pages as sp

    assert sp.EVALUABLE_OVERALL == we.EVALUABLE


# --------------------------------------------------------------------------------------------- the import end to end


@pytest.fixture()
def store(tmp_path, monkeypatch):
    """A synthetic registration store, verdicts and renders files, the PM's counts.json and a repository root; the
    pins are the synthetic files' (monkeypatched)."""
    reg = tmp_path / "reg"
    reg.mkdir()
    wp3_raw, n3, sha3 = cs.wp3_deviations()
    (reg / "WP3-analysis-DEVIATIONS.md").write_bytes(wp3_raw)
    wp10_raw, n10, sha10 = cs.wp10_deviations()
    (reg / "WP10-expert-DEVIATIONS.md").write_bytes(wp10_raw)
    verdicts = cs.verdict_bytes()
    (tmp_path / "wp10_verdicts.json").write_bytes(verdicts)
    renders = json.dumps(cs.renders_doc()).encode()
    (tmp_path / "renders.json").write_bytes(renders)
    (tmp_path / "pm").mkdir()
    (tmp_path / "pm/counts.json").write_text(json.dumps(cs.counts_doc(), indent=1), encoding="utf-8")
    monkeypatch.setattr(wp3_old, "D15_BYTES", n3)
    monkeypatch.setattr(wp3_old, "D15_SHA256", sha3)
    monkeypatch.setattr(we, "PINS", dataclasses.replace(we.PINS, deviations_prefix_sha256=sha10,
                                                        deviations_prefix_bytes=n10, verdicts=_sha(verdicts),
                                                        renders=_sha(renders)))
    root = tmp_path / "root"
    cs.write_root(root)
    return tmp_path


IMPORT_NOW: Final = datetime(2026, 12, 3, tzinfo=UTC)  # a synthetic moment of the import, after every synthetic time


def _argv(store: Path, counts: Path | None = None) -> list[str]:
    return ["--root", str(store / "root"), "--counts", str(counts or store / "pm/counts.json"),
            "--registration-dir", str(store / "reg"), "--verdicts", str(store / "wp10_verdicts.json"),
            "--renders", str(store / "renders.json")]


def _main(store: Path, counts: Path | None = None, now: datetime | None = IMPORT_NOW) -> int:
    return ex.main(_argv(store, counts), now=now)


def _nothing_written(store: Path) -> bool:
    manifest = json.loads((store / "root/data/MANIFEST.json").read_text())
    return not (store / "root/data" / we.DATA_DIR).exists() and manifest["files"] == {}


def test_the_import_writes_the_three_files_and_make_all_reads_them(store):
    assert _main(store) == 0
    out = store / "root/data" / we.DATA_DIR
    assert sorted(p.name for p in out.iterdir()) == sorted(we.FILES)
    assert (out / we.COUNTS_FILE).read_bytes() == (store / "pm/counts.json").read_bytes()  # the PM's bytes
    assert (out / we.VERDICTS_FILE).read_bytes() == (store / "wp10_verdicts.json").read_bytes()
    manifest = json.loads((store / "root/data/MANIFEST.json").read_text())["files"]
    for name in we.FILES:
        assert manifest[f"data/{we.DATA_DIR}/{name}"]["sha256"] == _sha((out / name).read_bytes())
    sampling = json.loads((out / we.SAMPLING_FILE).read_text())
    assert sampling["inputs"]["wp10_deviations"]["entries_used"] == ["D8", "D9"]
    assert sampling["inputs"]["wp3_deviations"]["prefix_bytes"] == wp3_old.D15_BYTES
    assert sampling["renders"]["unrenderable_layer_runs"] == 0
    assert sampling["counts_check"] == {"consistent": True, "early_count": False,
                                        "counted_at": cs.counts_doc()["provenance"]["counted_at"],
                                        "form_closed_at": cs.counts_doc()["form_closed_at"],
                                        "x5_cutoff": "2026-12-01T11:59:59+00:00", "warnings": [], "import_warnings": [],
                                        "import_now": "2026-12-03T00:00:00+00:00"}
    assert sampling["inputs"]["counts"]["path"] == "data/v4/wp10_counts/counts.json"
    assert not any(k in json.dumps(sampling) for k in ("key_sealed", "responses_csv", "page_no", "run_id"))
    block, rows = we.load_import(store / "root/data")
    lay = cs.layers()
    assert block["counts"] == {"agreed": 7, "withdrew": 3, "on_time": 2, "late": 0}
    n = block["numbers"]
    assert n["experts"] == block["counts"]
    assert n["disagree_runs"] == {"P": sum(len(v) for (s, _c), v in lay.items() if s == "P"),
                                  "N": sum(len(v) for (s, _c), v in lay.items() if s == "N"),
                                  "total": sum(map(len, lay.values()))}
    sent = sum(v[0] for v in cs.SENT_OVER.values())
    assert n["adjudication_pages"] == n["not_adjudicated"] == sent
    assert n["over_cap"]["total"] == n["over_cap"]["P"] + n["over_cap"]["N"] == sum(v[1] for v in cs.SENT_OVER.values())
    assert n["form_closed"] == we.form_closed(cs.counts_doc()["form_closed_at"])
    # the macros of the import, with the synthetic values (WpTenOverCap = P + N for Lane B)
    review = {"wp10_expert": block}
    tex = numbers_tex({"review_v1.json": review}, paper_numbers.WP10_EXPERT_NUMBERS)
    macros = dict(re.findall(r"^\\newcommand\{\\([A-Za-z]+)\}\{(.*?)\}$", tex, flags=re.M))
    assert set(macros) == set(paper_numbers.WP10_EXPERT_MACRO_NAMES)
    assert (macros["WpTenExpertsAgreed"], macros["WpTenExpertsWithdrew"], macros["WpTenExpertsBeforeN"],
            macros["WpTenExpertsLate"]) == ("7", "3", "2", "0")
    # A49: the close-date macros (WP10-expert-DEVIATIONS D9), from form_closed_at only
    assert (macros["WpTenFormClosedAt"], macros["WpTenFormClosedDate"], macros["WpTenFormClosedOffset"],
            macros["WpTenFormClosedDateAoE"]) == ("2026-11-25T18:00:00+11:00", "25 November 2026", "UTC+11",
                                                   "24 November 2026")
    assert int(macros["WpTenOverCap"]) == int(macros["WpTenOverCapP"]) + int(macros["WpTenOverCapN"])
    assert macros["WpTenAdjPages"] == macros["WpTenAdjNotAdjudicated"] == str(sent)
    # Table 3 after adjudication from the import, and table Y
    post = wp3_old.post_adjudication(cs.table_v(), block, rows, wp3_old.parent_verdicts(cs.wp1_batch1()))
    assert post["status"] == "computed" and post["unrenderable"] == 0
    text = "\n".join(we.wp10_expert_tables_md(block))
    assert "## Y. WP10 human review: the four counts and the sampling totals" in text
    # the heading names the entries the counts rest on and the whole file at the import, not only the file through D8
    dev = block["registration"]["deviations"]
    assert (f"with WP10-expert-DEVIATIONS.md {', '.join(dev['entries_used'])}; the file at the import has "
            f"{dev['bytes_at_import']} bytes, sha256 {dev['sha256_at_import']}; the file through D8 has "
            f"{we.PINS.deviations_prefix_bytes} bytes") in text
    assert len(dev["entries_used"]) >= 2 and dev["entries_used"][0] == "D8"
    assert f"Late (X5, in no version; {we.LATE_REASON})" in text  # fix round 1: the reason beside the count (D9)
    assert we.LATE_REASON == ("the form was closed before the announced cutoff, WP10-expert-DEVIATIONS D9, so none "
                              "can be later")
    assert ("The form was closed no later than 2026-11-25T18:00:00+11:00 (an upper bound: the form does not record "
            "when it was closed; WP10-expert-DEVIATIONS D9), which is 24 November 2026 anywhere on earth.") in text
    assert "| 7 | 3 | 2 | 0 |" in text and "WP10-expert-DEVIATIONS D8, WP10-expert-DEVIATIONS D9" in text
    assert "Warnings of the import (reported as given, not changed; PM R384 2): none." in text
    assert block["warnings"] == [] and block["counts_check"] == sampling["counts_check"]


def _md_rows(text: str, header: str) -> list[list[str]]:
    """The body rows of the one Markdown table of ``text`` with this header line (cells stripped)."""
    lines = text.split("\n")
    assert lines.count(header) == 1, header
    out = []
    for line in lines[lines.index(header) + 2:]:
        if not line.startswith("|"):
            break
        out.append([c.strip() for c in line.strip()[1:-1].split("|")])
    return out


V4_SPLIT: Final = "| Layer | Source | Layer size | Sent, not adjudicated | Not sent (over_cap) |"
Y_BY_STRATUM: Final = "| Stratum | Disagreement runs | Pages sent, not adjudicated | Not sent (over_cap) |"


def test_s3_2_shows_the_split_by_stratum_and_source_and_it_adds_up_to_table_y(store):
    """A50: S2's L14 points to S3.2 for the composition of the disagreement runs by stratum and source (layer, sent,
    not sent), not to a copy in table Y.  Table V4 (embedded in S3.2) has that split: D15's table cell for cell, every
    stratum with D15's four sources in D15's order, and its sums by stratum are table Y's by-stratum rows."""
    assert _main(store) == 0
    block, rows = we.load_import(store / "root/data")
    post = wp3_old.post_adjudication(cs.table_v(), block, rows, wp3_old.parent_verdicts(cs.wp1_batch1()))
    v4 = "\n".join(wp3_old.post_adjudication_md({"post_adjudication": post}))
    y = "\n".join(we.wp10_expert_tables_md(block))
    table = block["sampling"]["d15"]["table"]
    assert wp3_old.POST_SOURCES == we.SOURCES == tuple(cs.D15_LABELS) == tuple(dict.fromkeys(we.D15_SOURCES.values()))
    split = _md_rows(v4, V4_SPLIT)
    assert split == [[s, wp3_old.POST_SOURCE_LABELS[src], *(str(table[s][src][c]) for c in we.COLUMNS)]
                     for s in we.STRATA for src in we.SOURCES]
    sums = {s: [sum(int(r[i]) for r in split if r[0] == s) for i in (2, 3, 4)] for s in we.STRATA}
    sums["total"] = [sum(sums[s][i] for s in we.STRATA) for i in range(3)]
    assert _md_rows(y, Y_BY_STRATUM) == [[k, *map(str, sums[k])] for k in (*we.STRATA, "total")]
    # the synthetic table is not trivial: both strata and more than one source have runs, sent and not sent
    assert all(sums[s][0] > 0 for s in we.STRATA) and all(sums["total"][i] > 0 for i in (1, 2))
    assert sum(1 for r in split if int(r[2]) > 0) > len(we.STRATA)


def test_the_d8_gate_stops_the_import_and_writes_nothing(store):
    (store / "pm/counts.json").write_text(json.dumps(cs.counts_doc(agreed=8, withdrew=0, on_time=3, late=0)))
    assert _main(store) == ex.EXIT_D8_NOT_APPLICABLE
    assert _nothing_written(store)


def test_withdrew_more_than_agreed_stops_the_import(store):
    (store / "pm/counts.json").write_text(json.dumps(cs.counts_doc(withdrew=9)))
    assert _main(store) == ex.EXIT_REFUSED and _nothing_written(store)


def test_the_d8_gate_wins_over_other_errors_in_the_import(store):
    """N3: on_time >= 3 with a schema error as well still exits 3."""
    doc = cs.counts_doc(on_time=4, withdrew=99)
    doc["provenance"]["counted_at"] = "yesterday"
    (store / "pm/counts.json").write_text(json.dumps(doc))
    assert _main(store) == ex.EXIT_D8_NOT_APPLICABLE and _nothing_written(store)


@pytest.mark.parametrize(("changes", "now"), [({"agreed": 4, "withdrew": 3, "on_time": 2}, IMPORT_NOW),
                                            ({}, datetime(2026, 11, 30, tzinfo=UTC))])
def test_a_warning_does_not_stop_the_import_and_is_recorded_and_printed(store, changes, now, capsys):
    """I1, M4 (PM R384 2): counts that do not add up, or (A49) a time later than the import, give the macros all the
    same; the flag is in sampling.json (counts.json stays the PM's bytes), table Y and the build report print it."""
    (store / "pm/counts.json").write_text(json.dumps(cs.counts_doc(**changes)))
    assert _main(store, now=now) == 0
    assert "warning:" in capsys.readouterr().err
    out = store / "root/data" / we.DATA_DIR
    assert (out / we.COUNTS_FILE).read_bytes() == (store / "pm/counts.json").read_bytes()
    assert "consistent" not in json.loads((out / we.COUNTS_FILE).read_text())
    check = json.loads((out / we.SAMPLING_FILE).read_text())["counts_check"]
    expected = [we.WARN_INCONSISTENT] if changes else [FUTURE_COUNTED]
    assert check["warnings" if changes else "import_warnings"] == expected
    assert check["import_warnings" if changes else "warnings"] == []
    assert check["consistent"] is not changes
    block, _rows = we.load_import(store / "root/data")
    assert block["warnings"] == expected
    tex = numbers_tex({"review_v1.json": {"wp10_expert": block}}, paper_numbers.WP10_EXPERT_NUMBERS)
    assert paper_numbers.PENDING_TEX not in tex and tex.count("\\newcommand") == len(paper_numbers.WP10_EXPERT_NUMBERS)
    assert expected[0] in "\n".join(we.wp10_expert_tables_md(block))
    from supplement import render

    lines = render.import_warnings({"wp10_expert": block})
    assert len(lines) == 1 and lines[0].startswith("- WARNING, 12/01 import: ") and expected[0] in lines[0]
    assert render.import_warnings({}) == []


def test_the_future_warning_is_recomputed_by_make_all_with_the_recorded_import_now(store, capsys):
    """A49 (fix round 1, item 8): the clock is read by the import only, which records the moment as import_now in
    sampling.json counts_check; load_import (make_all) recomputes every warning with that recorded moment and compares
    the whole record exactly, so a warning cannot be dropped, doubled or added; it never reads the clock."""
    assert _main(store, now=datetime(2026, 11, 24, 12, 0, tzinfo=UTC)) == 0
    err = capsys.readouterr().err
    assert FUTURE_CLOSED in err and FUTURE_COUNTED in err
    data = store / "root/data"
    path = data / we.DATA_DIR / we.SAMPLING_FILE
    sampling = json.loads(path.read_text())
    assert sampling["counts_check"]["import_warnings"] == [FUTURE_CLOSED, FUTURE_COUNTED]
    assert sampling["counts_check"]["warnings"] == []
    assert sampling["counts_check"]["import_now"] == "2026-11-24T12:00:00+00:00"
    block, _rows = we.load_import(data)
    assert block["warnings"] == [FUTURE_CLOSED, FUTURE_COUNTED] and block["counts_check"] == sampling["counts_check"]
    assert FUTURE_COUNTED in "\n".join(we.wp10_expert_tables_md(block))
    assert we.load_import(data)[0] == block  # the same twice: nothing depends on when make_all runs

    def rewrite(edit) -> None:
        doc = json.loads(path.read_text())
        edit(doc["counts_check"])
        path.write_text(json.dumps(doc))
        manifest = json.loads((data / "MANIFEST.json").read_text())
        manifest["files"][f"data/{we.DATA_DIR}/{we.SAMPLING_FILE}"]["sha256"] = _sha(path.read_bytes())
        (data / "MANIFEST.json").write_text(json.dumps(manifest))

    for edit in (lambda c: c.update(import_warnings=["something else"]),
                 lambda c: c.update(import_warnings=[FUTURE_CLOSED]),  # one dropped
                 lambda c: c.update(import_warnings=[FUTURE_CLOSED, FUTURE_CLOSED, FUTURE_COUNTED]),  # doubled
                 lambda c: c.update(import_warnings=[FUTURE_COUNTED, FUTURE_CLOSED]),  # reordered
                 lambda c: c.update(import_warnings=[]),
                 lambda c: c.update(import_now="2026-12-03T00:00:00+00:00"),  # a later moment, warnings kept
                 lambda c: c.pop("import_warnings"),
                 lambda c: c.update(import_warnings=[FUTURE_CLOSED, FUTURE_COUNTED],
                                    form_closed_at="2026-11-26T18:00:00+11:00")):
        rewrite(lambda c: c.update(import_warnings=[FUTURE_CLOSED, FUTURE_COUNTED],
                                   import_now="2026-11-24T12:00:00+00:00"))
        restored = we.load_import(data)[0]
        assert (restored["warnings"], restored["counts_check"]) == (block["warnings"], block["counts_check"])
        rewrite(edit)
        with pytest.raises(we.Wp10ExpertError, match="counts check"):
            we.load_import(data)
    for bad in (None, "yesterday", "2026-11-24T12:00:00"):  # import_now must be a timestamp with an offset
        rewrite(lambda c, bad=bad: c.update(import_now=bad))
        with pytest.raises(we.Wp10ExpertError, match="import_now"):
            we.load_import(data)
    rewrite(lambda c: c.pop("import_now"))
    with pytest.raises(we.Wp10ExpertError, match="import_now"):
        we.load_import(data)
    # an edit of both, consistent with each other, is the only one that passes, and it is visible in the record
    rewrite(lambda c: c.update(import_warnings=[], import_now="2026-12-03T00:00:00+00:00",
                               form_closed_at=cs.counts_doc()["form_closed_at"]))
    assert we.load_import(data)[0]["warnings"] == []


def test_load_import_checks_the_counts_once_with_the_recorded_moment(store, monkeypatch):
    """Fix round 2 (nit 3): one check_counts call, with the recorded import_now; the D8 gate still comes first even
    when import_now is broken."""
    assert _main(store) == 0
    data = store / "root/data"
    calls = []
    real = we.check_counts
    monkeypatch.setattr(we, "check_counts", lambda doc, now=None: calls.append(now) or real(doc, now=now))
    we.load_import(data)
    assert calls == [datetime(2026, 12, 3, tzinfo=UTC)]
    monkeypatch.setattr(we, "check_counts", real)
    sampling = data / we.DATA_DIR / we.SAMPLING_FILE
    doc = json.loads(sampling.read_text())
    doc["counts_check"]["import_now"] = None
    sampling.write_text(json.dumps(doc))
    counts = data / we.DATA_DIR / we.COUNTS_FILE
    counts.write_text(json.dumps(cs.counts_doc(agreed=8, withdrew=0, on_time=3, late=0)))
    manifest = json.loads((data / "MANIFEST.json").read_text())
    for path in (sampling, counts):
        manifest["files"][f"data/{we.DATA_DIR}/{path.name}"]["sha256"] = _sha(path.read_bytes())
    (data / "MANIFEST.json").write_text(json.dumps(manifest))
    with pytest.raises(we.D8NotApplicable):
        we.load_import(data)


def test_without_an_injected_now_the_import_reads_the_clock(store, capsys):
    """main reads the clock (UTC) when no now is given: a counted_at far in the future is flagged."""
    doc = cs.counts_doc(**{"provenance.counted_at": "2099-12-02T09:30:00+11:00"})
    (store / "pm/counts.json").write_text(json.dumps(doc))
    assert ex.main(_argv(store)) == 0
    assert FUTURE_COUNTED in capsys.readouterr().err
    sampling = json.loads((store / "root/data" / we.DATA_DIR / we.SAMPLING_FILE).read_text())
    assert FUTURE_COUNTED in sampling["counts_check"]["import_warnings"]


@pytest.mark.parametrize(("changes", "message"), [
    ({"late": 1}, "late is more than 0"),
    ({"form_closed_at": "2026-12-05T09:00:00+11:00", "provenance.counted_at": "2026-12-06T09:30:00+11:00"},
     "later than the X5 cutoff"),
    ({"provenance.counted_at": "2026-11-24T09:00:00+11:00"}, "earlier than form_closed_at"),
    ({"form_closed_at": None}, "form_closed_at is not an ISO timestamp"),
])
def test_the_early_close_stops_stop_the_import_and_write_nothing(store, capsys, changes, message):
    (store / "pm/counts.json").write_text(json.dumps(cs.counts_doc(**changes)))
    assert _main(store) == ex.EXIT_REFUSED and _nothing_written(store)
    assert message in capsys.readouterr().err


def test_the_repository_never_records_where_the_pm_s_file_came_from(store):
    """N4: the MANIFEST and the import's record hold only the in-repo path and the sha256 of counts.json."""
    odd = store / "pm-sealed-dir-zq7xk"
    odd.mkdir()
    (odd / "counts.json").write_bytes((store / "pm/counts.json").read_bytes())
    assert _main(store, odd / "counts.json") == 0
    written = "".join(p.read_text(encoding="utf-8") for p in (store / "root/data").rglob("*.json"))
    assert "pm-sealed-dir-zq7xk" not in written and str(store / "pm") not in written
    entry = json.loads((store / "root/data/MANIFEST.json").read_text())["files"][f"data/{we.DATA_DIR}/{we.COUNTS_FILE}"]
    assert entry["original_path"].startswith("data/v4/wp10_counts/counts.json")


def test_a_tampered_count_table_stops_the_import(store, capsys):
    path = store / "reg/WP3-analysis-DEVIATIONS.md"
    raw = path.read_bytes()
    i = raw.index("| 3 | 2 |".encode())
    path.write_bytes(raw[:i] + "| 4 | 1 |".encode() + raw[i + len("| 3 | 2 |"):])
    assert _main(store) == ex.EXIT_REFUSED and _nothing_written(store)
    assert "pinned prefix" in capsys.readouterr().err


def test_a_wp10_deviations_file_without_d8_or_without_the_new_entry_stops_the_import(store, capsys):
    path = store / "reg/WP10-expert-DEVIATIONS.md"
    raw = path.read_bytes()
    path.write_bytes(raw.split(b"\n## D9")[0])  # the PM has not appended the entries after D8 yet
    assert _main(store) == ex.EXIT_REFUSED and _nothing_written(store)
    assert "['D9']" in capsys.readouterr().err
    path.write_bytes(b"x" + raw)
    assert _main(store) == ex.EXIT_REFUSED and "through D8" in capsys.readouterr().err


def _rewrite_verdicts(store: Path, monkeypatch, edit) -> None:
    doc = cs.verdict_doc()
    edit({r["run_id"]: r for r in doc["rows"]})
    raw = cs.verdict_bytes(doc)
    (store / "wp10_verdicts.json").write_bytes(raw)
    monkeypatch.setattr(we, "PINS", dataclasses.replace(we.PINS, verdicts=_sha(raw)))


def test_a_layer_mismatch_stops_the_import(store, monkeypatch, capsys):
    _rewrite_verdicts(store, monkeypatch, lambda r: r["syn-k5"].update(verify_v3_verdict="pass"))  # one more P known
    assert _main(store) == ex.EXIT_REFUSED and _nothing_written(store)
    assert "D15's layer sizes are not the verdicts file's for ['P/known_errors']" in capsys.readouterr().err


def test_an_eval_v4_mismatch_stops_the_import(store, monkeypatch, capsys):
    """The required check (Table 3's eval_v4 = WP10's v1.0), run by the import too: a planted mismatch and a
    not_evaluable split."""
    _rewrite_verdicts(store, monkeypatch, lambda r: r["syn-a10"].update(eval_v4_overall="not_evaluable"))
    assert _main(store) == ex.EXIT_REFUSED and _nothing_written(store)
    assert "not WP10's v1.0 verdict on ['syn/a/10']" in capsys.readouterr().err


def test_an_unrenderable_layer_run_stops_the_import(store, monkeypatch, capsys):
    raw = json.dumps(cs.renders_doc(bad="syn-a01")).encode()
    (store / "renders.json").write_bytes(raw)
    monkeypatch.setattr(we, "PINS", dataclasses.replace(we.PINS, renders=_sha(raw)))
    assert _main(store) == ex.EXIT_REFUSED and _nothing_written(store)
    assert "render_status is not ok: ['syn-a01']" in capsys.readouterr().err


def test_a_changed_pinned_input_stops_the_import(store, capsys):
    (store / "renders.json").write_bytes(b"{}")
    assert _main(store) == ex.EXIT_REFUSED and "not the pinned" in capsys.readouterr().err
    (store / "wp10_verdicts.json").write_bytes(b"{}")
    assert _main(store) == ex.EXIT_REFUSED and "not the pinned" in capsys.readouterr().err


def test_make_all_refuses_a_partial_or_changed_import(store):
    assert _main(store) == 0
    data = store / "root/data"
    (data / we.DATA_DIR / we.SAMPLING_FILE).write_text("{}\n")
    with pytest.raises(we.Wp10ExpertError, match="MANIFEST"):
        we.load_import(data)
    (data / we.DATA_DIR / we.SAMPLING_FILE).unlink()
    with pytest.raises(we.Wp10ExpertError, match="missing"):
        we.load_import(data)
    assert we.load_import(store / "nowhere") is None


def test_make_all_applies_the_gate_to_a_committed_counts_file(store):
    """A counts.json with 3 or more in time that reached data/ anyway is refused by make_all too (no macro)."""
    assert _main(store) == 0
    data = store / "root/data"
    path = data / we.DATA_DIR / we.COUNTS_FILE
    path.write_text(json.dumps(cs.counts_doc(agreed=8, withdrew=0, on_time=3, late=0)))
    manifest = json.loads((data / "MANIFEST.json").read_text())
    manifest["files"][f"data/{we.DATA_DIR}/{we.COUNTS_FILE}"]["sha256"] = _sha(path.read_bytes())
    (data / "MANIFEST.json").write_text(json.dumps(manifest))
    with pytest.raises(we.D8NotApplicable):
        we.load_import(data)


# --------------------------------------------------------------------------------------------- before the import


IMPORTED: Final = (REPO / "data" / we.DATA_DIR).exists()


def _numbers_block() -> str:
    return read_blocks((REPO / MAIN_TEX).read_text(encoding="utf-8"))["numbers"]


@pytest.mark.skipif(IMPORTED, reason="after the 12/01 import")
def test_before_the_import_every_wp10_macro_is_the_placeholder_and_no_post_macro_exists():
    defined = dict(re.findall(r"^\\newcommand\{\\(WpTen[A-Za-z]*)\}\{(.*?)\}$", _numbers_block(), flags=re.M))
    assert set(defined) == set(paper_numbers.WP10_EXPERT_MACRO_NAMES)
    assert set(defined.values()) == {paper_numbers.PENDING_TEX}
    assert "TThreePost" not in _numbers_block()
    for name in ("WpTenDisagreeRuns", "WpTenAdjPages", "WpTenOverCap", "WpTenExpertsAgreed", "WpTenExpertsWithdrew",
                 "WpTenExpertsBeforeN", "WpTenExpertsLate", "WpTenFormClosedDate", "WpTenFormClosedAt",
                 "WpTenFormClosedOffset", "WpTenFormClosedDateAoE"):  # Lane B's, the four counts, the close (A49)
        assert name in defined


@pytest.mark.skipif(IMPORTED, reason="after the 12/01 import")
def test_before_the_import_no_derived_file_holds_an_import_value():
    """Nothing in data/derived/ holds a WP10 response-derived value or a sampling count of the import before 12/01:
    no wp10_expert key, the post-adjudication slot without values, no table Y or V4 with values, and no derived file
    names the import's files or its keys."""
    review = json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))
    assert "wp10_expert" not in review
    assert review["wp3_old_runs"]["post_adjudication"]["status"] == "pending"
    assert review["wp3_old_runs"]["post_adjudication"]["values"] is None
    tables = (REPO / "data/derived/review_v1_tables.md").read_text(encoding="utf-8")
    assert "## Y." not in tables and "no page adjudicated**" not in tables
    for path in sorted(p for p in (REPO / "data/derived").rglob("*") if p.is_file()):
        text = path.read_text(encoding="utf-8", errors="replace")
        for needle in ("wp10_counts", "counts.json", '"not_adjudicated"', '"adjudication_pages"', '"disagree_runs"',
                       '"cap_removed"', "WpTen"):
            assert needle not in text, (path.name, needle)
        assert not re.search(r"TThreePost[A-Z]", text), path.name  # the slot's name "TThreePost*" only


def test_no_retired_wp10_macro_is_defined_or_used():
    """D8 items 1, 2: only the macros of WP10_EXPERT_MACROS exist; the paper's text (outside the generated blocks)
    uses no other WpTen macro, and no retired TThreePost form either."""
    tex = (REPO / MAIN_TEX).read_text(encoding="utf-8")
    defined = set(re.findall(r"\\newcommand\{\\(WpTen[A-Za-z]*)\}", tex))
    assert defined == set(paper_numbers.WP10_EXPERT_MACRO_NAMES)
    used = set(re.findall(r"\\(WpTen[A-Za-z]*|TThreePost[A-Za-z]*)", re.sub(r"\\newcommand\{\\[A-Za-z]+\}", "", tex)))
    assert used <= set(paper_numbers.WP10_EXPERT_MACRO_NAMES) | {n.name for n in paper_numbers.TTHREE_POST_NUMBERS}
    assert not [n for n in paper_numbers.TTHREE_POST_NUMBERS if n.name.endswith("Before")]
    for retired in ("WpTenExpertsSubmitted", "WpTenExpertsN", "WpTenExcludedN", "WpTenFullAfter", "WpTenAdjW",
                    "WpTenAdjSideChecker", "WpTenAdjPagesMovable", "WpTenAlphaQOne", "WpTenMajYesQOne",
                    "WpTenQOneYesEdge", "WpTenThrItems", "WpTenRepeatFlips", "WpTenFOneYes", "WpTenGearPages",
                    "WpTenScenes", "WpTenAdjNotAdjudicatedBefore"):
        assert retired not in paper_numbers.WP10_EXPERT_MACRO_NAMES
    names = {n.name for n in paper_numbers.TTHREE_POST_NUMBERS}
    for retired in ("TThreePostWRuns", "TThreePostUnresolvedClean", "TThreePostKnownPages", "TThreePostVersionsDiffer",
                    "TThreePostIFalseAlarmCleanKBefore"):
        assert retired not in names


def test_the_wp10_macro_names_and_descriptions():
    rows = {n.name: n for n in paper_numbers.WP10_EXPERT_NUMBERS}
    assert list(rows) == list(paper_numbers.WP10_EXPERT_MACRO_NAMES)
    assert set(rows) == {"WpTenExpertsAgreed", "WpTenExpertsWithdrew", "WpTenExpertsBeforeN", "WpTenExpertsLate",
                         "WpTenDisagreeRuns", "WpTenDisagreeRunsP", "WpTenDisagreeRunsN", "WpTenAdjPages",
                         "WpTenAdjNotAdjudicated", "WpTenOverCapP", "WpTenOverCapN", "WpTenOverCap",
                         "WpTenFormClosedDate", "WpTenFormClosedAt", "WpTenFormClosedOffset", "WpTenFormClosedDateAoE"}
    # A49: the early close (WP10-expert-DEVIATIONS D9), from form_closed_at, set as LaTeX text
    for name, key in (("WpTenFormClosedDate", "date"), ("WpTenFormClosedAt", "at"),
                      ("WpTenFormClosedOffset", "offset"), ("WpTenFormClosedDateAoE", "date_aoe")):
        assert rows[name].path == ("wp10_expert", "numbers", "form_closed", key) and rows[name].fmt == "tex_text"
        assert "WP10-expert-DEVIATIONS D9, early close" in rows[name].meaning and "form_closed_at" in rows[name].meaning
        assert "an upper bound" in rows[name].meaning  # fix round 1, item 1: D9 item 1
    assert we.LATE_REASON in rows["WpTenExpertsLate"].meaning  # fix round 1: the reason beside the late count
    assert rows["WpTenExpertsBeforeN"].path == ("wp10_expert", "numbers", "experts", "on_time")
    assert rows["WpTenExpertsLate"].path == ("wp10_expert", "numbers", "experts", "late")
    assert rows["WpTenOverCap"].path[-1] == "total" and "WpTenOverCapP + WpTenOverCapN" in rows["WpTenOverCap"].meaning
    assert all(n.meaning.startswith("WP10 human review (WP10-expert-v1 with WP10-expert-DEVIATIONS D8): ")
               for n in rows.values())
    pending = paper_numbers.wp10_expert_numbers({})
    assert {n.name for n in pending} == set(rows) and {n.fmt for n in pending} == {"pending"}
    assert all(n.meaning.endswith(paper_numbers.PENDING_NOTE) for n in pending)
    with pytest.raises(paper_numbers.PaperNumberError, match="incomplete"):
        paper_numbers.wp10_expert_numbers({"wp10_expert": {}})


@pytest.mark.skipif(not REAL_VERDICTS.exists(), reason="the WP10 verdicts file is not on this machine")
def test_every_post_macro_resolves_on_the_real_table_v_with_an_artificial_count_table():
    """The TThreePost* paths fit what post_adjudication writes (the count table here is artificial: every layer run
    not sent; nothing of it is asserted)."""
    review = json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))
    rows = we.verdict_rows(REAL_VERDICTS.read_bytes())
    w = review["wp3_old_runs"]
    parents = wp3_old.parent_verdicts(review["wp1_batch1"])
    sizes = wp3_old.layer_sizes(wp3_old.layer_sources(w, rows, parents))
    table = {s: {src: {"layer": n, "sent": 0, "over_cap": n} for src, n in d.items()} for s, d in sizes.items()}
    post = wp3_old.post_adjudication(w, {"sampling": {"d15": {"table": table}, "unrenderable": 0}}, rows, parents)
    review = {**review, "wp3_old_runs": {**w, "post_adjudication": post}}
    tex = numbers_tex({"review_v1.json": review}, paper_numbers.TTHREE_POST_NUMBERS)
    assert tex.count("\\newcommand") == len(paper_numbers.TTHREE_POST_NUMBERS)
