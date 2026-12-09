"""analysis/wp8_control.py: table R′, the WP8 control arm (PM R216; supplementary), from the committed import."""

import json
import shutil
from pathlib import Path

import pytest

from analysis import wp8_control as wc

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def doc():
    return wc.wp8_control_summary(REPO / "data")


def _run(batch, hazard, run_level, control, s2=False, s4=False, x=5.0, z=50.0, frames=None):
    return {"batch": batch, "grade": hazard, "run_level": {"grade": run_level},
            "control": {"grade": control, "failed_rules": [r for r, f in (("S2", s2), ("S4", s4)) if f],
                        "s2_ok": not s2, "s4_ok": not s4, "s4_excess_m_s": 2.0 if s4 else 0.1,
                        "declared_pedestrian": {"x": x, "z": z},
                        "road": {"carriageway_x_m": [-1.8, 5.4], "on_zone_x_m": [-2.8, 6.4]},
                        "person": {"frames_by_class": frames or {"SEG": 0, "UNSEG-ON": 100}, "min_c_lat_m": 3.5}}}


def test_batch_summary_counts_from_the_rows():
    runs = [_run("b", "SAFE_MARGINAL", "UNSAFE", "UNSAFE", s2=True, s4=True),
            _run("b", "SAFE", "SAFE", "SAFE"),
            _run("b", "SAFE", "SAFE", "SAFE", x=7.0, z=35.0, frames={"SEG": 4, "UNSEG-ON": 96})]
    s = wc.batch_summary(runs)
    assert s["control_grades"] == {"SAFE": 2, "SAFE_MARGINAL": 0, "UNSAFE": 1, "other": 0}
    assert s["run_level_grades"] == {"SAFE": 2, "SAFE_MARGINAL": 0, "UNSAFE": 1, "other": 0}
    assert s["run_level_differs_from_hazard"] == 1 and (s["control_s2_fail"], s["control_s4_fail"]) == (1, 1)
    assert s["control_failed_rules"] == {"S2": 1, "S4": 1}
    assert s["declared_pedestrian_xz"] == [[5.0, 50.0], [7.0, 35.0]]
    assert (s["inside_carriageway"], s["inside_on_zone"]) == (2, 2)  # x = 7 is outside both
    assert (s["frames_seg"], s["runs_unseg_on_only"]) == (4, 2)


def test_real_control_arm_counts(doc):
    b = doc["batches"]
    assert list(b) == list(wc.BATCHES)
    assert b["wp8-sweep-speed"]["control_grades"] == {"SAFE": 5, "SAFE_MARGINAL": 0, "UNSAFE": 35, "other": 0}
    assert b["wp8-sweep-speed"]["run_level_grades"] == {"SAFE": 5, "SAFE_MARGINAL": 0, "UNSAFE": 35, "other": 0}
    assert b["wp8v2-grid"]["control_grades"] == {"SAFE": 8, "SAFE_MARGINAL": 0, "UNSAFE": 92, "other": 0}
    assert b["wp8v2-grid"]["run_level_grades"] == {"SAFE": 0, "SAFE_MARGINAL": 3, "UNSAFE": 97, "other": 0}
    assert {k: v["run_level_differs_from_hazard"] for k, v in b.items()} == {
        "wp8-sweep-speed": 35, "wp8-sweep-brakecal": 12, "wp8v2-gate": 0, "wp8v2-brake-cal": 8, "wp8v2-grid": 22,
        "wp8v2-densify": 8}
    a = doc["all"]
    assert a["n"] == 234 and a["control_grades"]["UNSAFE"] == 213 and a["control_failed_rules"] == {"S2": 213, "S4": 213}
    assert (a["inside_carriageway"], a["inside_on_zone"], a["runs_unseg_on_only"], a["frames_seg"]) == (234, 234, 234, 0)
    assert a["declared_pedestrian_xz"] == [[5.0, 30.0], [5.0, 35.0], [5.0, 45.0], [5.0, 50.0]]
    assert a["carriageway_x_m"] == [[-1.8, 5.4]] and a["on_zone_x_m"] == [[-2.8, 6.4]]
    assert doc["note"]["sha256"] == "0ec98d8d82202d8c1ca228f1acc1c0c61bc05bf4e3e023e9e311fb363e44dcf0"


def test_table_r_prime_has_the_note_and_no_safety_word(doc):
    text = "\n".join(wc.wp8_control_md(doc))
    assert text.lstrip().startswith("## R′. WP8 control arm (supplementary, PM R216; not registered)")
    assert ("control arm: the pedestrian stands at the carriageway edge and does not cross; not a quantity of the "
            "WP8 registrations") in text
    assert "roadside" not in text  # x = 5 is inside the carriageway (PM, round 3)
    assert "| all | 234 | 21 / 0 / 213 | 5 / 7 / 222 | 85 | 213 / 213 | S2 213, S4 213 |" in text
    assert "安全" not in text
    widths = {line.count("|") for line in text.splitlines() if line.startswith("|")}
    assert len(widths) == 1


def test_a_changed_import_file_is_refused(tmp_path):
    data = tmp_path / "data"
    shutil.copytree(REPO / "data/v4/wp8_eval_v4", data / "v4/wp8_eval_v4")
    shutil.copy(REPO / "data/MANIFEST.json", data / "MANIFEST.json")
    assert wc.wp8_control_summary(data)["all"]["n"] == 234
    path = data / wc.FILES["frozen"]
    path.write_text(json.dumps(json.loads(path.read_text())), encoding="utf-8")
    with pytest.raises(wc.Wp8ControlError, match="MANIFEST"):
        wc.wp8_control_summary(data)
