import difflib
import hashlib
import json
import re
from pathlib import Path

import pytest
from threshold_fixtures import REAL_REGISTRATION, REAL_THRESHOLDS, serialise, synthetic_thresholds, write_synthetic

from eval_v4 import sensitivity
from eval_v4.sensitivity import (MANIFEST_NAME, NON_REGISTERED_SETTINGS, REGISTERED_THRESHOLDS_SHA256,
                                 REGISTRATION_SHA256, SETTINGS, TOTAL_SETTINGS, derive_thresholds,
                                 derived_file_name, format_value, generate_sensitivity_set, non_registered)
from eval_v4.thresholds import ThresholdsError, load_thresholds, threshold

PEN = "checks.W2-PEN.threshold.depth_max_m"


def sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def flatten(node, prefix=()):
    """{path: (type name, value)} of every leaf; a test-side oracle independent of the library's diff."""
    if isinstance(node, dict):
        out = {}
        for key, value in node.items():
            out.update(flatten(value, prefix + (key,)))
        return out
    if isinstance(node, list):
        out = {}
        for i, value in enumerate(node):
            out.update(flatten(value, prefix + (i,)))
        return out
    return {prefix: (type(node).__name__, node)}


@pytest.fixture(params=["synthetic", "real"])
def base(request, tmp_path):
    """The registered file when present, else (and always, as the other parameter) a synthetic copy."""
    if request.param == "real":
        if not REAL_THRESHOLDS.exists():
            pytest.skip("registered wp2_thresholds_v2.json not available")
        return REAL_THRESHOLDS
    return write_synthetic(tmp_path / "base")


@pytest.fixture
def generated(base, tmp_path):
    out = tmp_path / "out"
    manifest = generate_sensitivity_set(base, out, expected_base_sha256=sha(base))
    return base, out, manifest


# the table -----------------------------------------------------------------------------------------------------

def test_table_has_25_settings_and_18_that_are_not_registered():
    assert sum(len(s.levels) for s in SETTINGS) == TOTAL_SETTINGS == 25
    assert len(non_registered()) == NON_REGISTERED_SETTINGS == 18
    assert all(s.registered in s.levels for s in SETTINGS)
    assert {s.check for s in SETTINGS} == {"W2-PEN", "W2-FLOAT", "W2-REST", "W2-WATER", "W2-MINIMAL"}
    assert len({s.key_path for s in SETTINGS}) == 7


def test_registration_hashes_are_the_frozen_ones():
    assert REGISTRATION_SHA256 == "f304d1b20f1f9b8d88fb90ffb2015f8140ec09b11071e123e80d82d818b88921"
    assert REGISTERED_THRESHOLDS_SHA256 == "0a22ce6308f18c784e0d93a86a549fd3c5188774f1c5d7f0960ad59309842465"


def test_table_matches_section_3_of_the_registration():
    if not REAL_REGISTRATION.exists():
        pytest.skip("registration not available")
    assert sha(REAL_REGISTRATION) == REGISTRATION_SHA256
    text = REAL_REGISTRATION.read_text(encoding="utf-8")
    rows = {}
    for line in text.split("## 3.")[1].split("## 4.")[0].splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        match = re.fullmatch(r"`(checks\.[^`]+)`", cells[1]) if len(cells) >= 3 else None
        if match:
            rows[match.group(1)] = cells[2]
    assert len(rows) == 7
    for setting in SETTINGS:
        levels, registered = [], None
        for token in rows[setting.key_path].split("、"):
            number = re.match(r"\d+(?:\.\d+)?", token.strip()).group(0)
            levels.append(float(number))
            if token.strip().replace(number, "", 1).startswith("*"):
                registered = float(number)
        assert tuple(levels) == tuple(float(v) for v in setting.levels), setting.key_path
        assert registered == float(setting.registered), setting.key_path


def test_table_registered_values_equal_the_real_file():
    if not REAL_THRESHOLDS.exists():
        pytest.skip("registered wp2_thresholds_v2.json not available")
    data = load_thresholds(REAL_THRESHOLDS, expected_sha256=REGISTERED_THRESHOLDS_SHA256)
    for setting in SETTINGS:
        assert threshold(data, setting.key_path) == setting.registered


# names ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("value,text", [
    (0.01, "0.01"), (0.0001, "0.0001"), (0.10, "0.1"), (0.20, "0.2"), (0.001, "0.001"), (2, "2.0"), (10.0, "10.0"),
    (1e-05, "0.00001"), (1.5e-07, "0.00000015"), (0.05, "0.05"), (1e16, "10000000000000000.0")])
def test_format_value(value, text):
    assert format_value(value) == text
    assert float(text) == float(value)


def test_format_value_refuses_non_finite():
    for bad in (float("nan"), float("inf")):
        with pytest.raises(ValueError):
            format_value(bad)


def test_distinct_values_give_distinct_names():
    values = [0.1, 0.10000000000000002, 0.01, 0.001, 0.0001, 1e-05, 10.0, 1.0, 100.0]
    names = {derived_file_name(PEN, v) for v in values}
    assert len(names) == len(values)
    assert derived_file_name(PEN, 0.01) == "W2-PEN.depth_max_m=0.01.json"


@pytest.mark.parametrize("path", ["checks.W2-PEN.source", "checks.W2-PEN.threshold", "threshold.depth_max_m",
                                  "checks.W2-PEN.threshold.a.b", "checks/W2.threshold.x"])
def test_name_needs_a_threshold_path(path):
    with pytest.raises(ThresholdsError):
        derived_file_name(path, 0.01)


# derive_thresholds ---------------------------------------------------------------------------------------------

def test_derive_changes_exactly_one_leaf(base, tmp_path):
    path, digest = derive_thresholds(base, PEN, 0.01, tmp_path / "out")
    assert path.name == "W2-PEN.depth_max_m=0.01.json" and digest == sha(path)
    before = json.loads(Path(base).read_text(encoding="utf-8"))
    after = json.loads(path.read_text(encoding="utf-8"))
    meta = after.pop("sensitivity_of")
    assert meta == {"base_sha256": sha(base), "check": "W2-PEN", "key": PEN, "value": 0.01}
    a, b = flatten(before), flatten(after)
    assert set(a) == set(b)
    assert [k for k in a if a[k] != b[k]] == [tuple(PEN.split("."))]
    assert b[tuple(PEN.split("."))] == ("float", 0.01)
    # key order: sensitivity_of right after schema; everything else in the base's order
    keys = list(json.loads(path.read_text(encoding="utf-8")))
    assert keys[:2] == ["schema", "sensitivity_of"] and keys[2:] == list(before)[1:]


def test_derived_text_differs_by_one_line_plus_the_sensitivity_block(base, tmp_path):
    path, _ = derive_thresholds(base, PEN, 0.03, tmp_path / "out")
    old = Path(base).read_text(encoding="utf-8").splitlines()
    new = path.read_text(encoding="utf-8").splitlines()
    removed = [line[2:].strip() for line in difflib.ndiff(old, new) if line.startswith("- ")]
    added = [line[2:].strip() for line in difflib.ndiff(old, new) if line.startswith("+ ")]
    assert removed == ['"depth_max_m": 0.02']
    assert len(added) == 1 + 6 and '"depth_max_m": 0.03' in added and '"sensitivity_of": {' in added


def test_derive_does_not_alter_the_base_file(base, tmp_path):
    before = Path(base).read_bytes()
    derive_thresholds(base, PEN, 0.05, tmp_path / "out")
    assert Path(base).read_bytes() == before


def test_derive_refuses_the_registered_value(tmp_path):
    base = write_synthetic(tmp_path)
    for same in (0.02, 2e-2):
        with pytest.raises(ThresholdsError, match="registered value"):
            derive_thresholds(base, PEN, same, tmp_path / "out")
    assert not (tmp_path / "out").exists() or not list((tmp_path / "out").iterdir())


@pytest.mark.parametrize("value", [True, "0.01", None, float("nan"), float("inf"), [0.01]])
def test_derive_refuses_a_non_number(tmp_path, value):
    base = write_synthetic(tmp_path)
    with pytest.raises(ThresholdsError, match="not a finite number"):
        derive_thresholds(base, PEN, value, tmp_path / "out")


@pytest.mark.parametrize("path", [
    "checks.W2-PEN.threshold.nope", "checks.NOPE.threshold.depth_max_m", "checks.W2-PEN.source",
    "checks.W2-FLOAT.threshold.com_inside_support", "checks.W2-SIZE.threshold.table_top_height_m",
    "checks.W2-PEN.pending_review", "schema", "checks.W2-PEN.threshold"])
def test_derive_refuses_a_path_that_is_not_a_numeric_threshold(tmp_path, path):
    base = write_synthetic(tmp_path)
    with pytest.raises(ThresholdsError):
        derive_thresholds(base, path, 0.5, tmp_path / "out")


def test_float_leaf_stays_float_and_int_leaf_stays_int(tmp_path):
    data = synthetic_thresholds()
    data["checks"]["W2-PEN"]["threshold"]["count_max"] = 3
    base = write_synthetic(tmp_path, data=data)
    path, _ = derive_thresholds(base, "checks.W2-REST.threshold.rotation_max_deg", 10, tmp_path / "out")
    assert path.name == "W2-REST.rotation_max_deg=10.0.json" and '"rotation_max_deg": 10.0' in path.read_text()
    path, _ = derive_thresholds(base, "checks.W2-PEN.threshold.count_max", 4.0, tmp_path / "out")
    assert '"count_max": 4\n' in path.read_text() and path.name == "W2-PEN.count_max=4.0.json"
    with pytest.raises(ThresholdsError, match="not an integer"):
        derive_thresholds(base, "checks.W2-PEN.threshold.count_max", 4.5, tmp_path / "out")


def test_derive_never_overwrites(tmp_path):
    base = write_synthetic(tmp_path)
    path, _ = derive_thresholds(base, PEN, 0.01, tmp_path / "out")
    before = path.read_bytes()
    with pytest.raises(FileExistsError):
        derive_thresholds(base, PEN, 0.01, tmp_path / "out")
    assert path.read_bytes() == before


def test_derive_checks_the_expected_base_hash(tmp_path):
    base = write_synthetic(tmp_path)
    with pytest.raises(ThresholdsError, match="differs"):
        derive_thresholds(base, PEN, 0.01, tmp_path / "out", expected_base_sha256="0" * 64)
    derive_thresholds(base, PEN, 0.01, tmp_path / "out", expected_base_sha256=sha(base))


def test_derive_refuses_a_derived_base(tmp_path):
    base = write_synthetic(tmp_path)
    derived, _ = derive_thresholds(base, PEN, 0.01, tmp_path / "out")
    with pytest.raises(ThresholdsError, match="sensitivity"):
        derive_thresholds(derived, PEN, 0.03, tmp_path / "out2")


# tampering and loading -----------------------------------------------------------------------------------------

def tampered(tmp_path, derived: Path, edit) -> Path:
    data = json.loads(derived.read_text(encoding="utf-8"))
    edit(data)
    path = tmp_path / "tampered" / derived.name
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(serialise(data))
    return path


TAMPERINGS = {
    "other leaf changed": lambda d: d["checks"]["W2-REST"]["threshold"].__setitem__("rotation_max_deg", 6.0),
    "other check changed": lambda d: d["checks"]["W2-FLOAT"]["threshold"].__setitem__("gap_max_m", 0.5),
    "bool flipped": lambda d: d["checks"]["W2-FLOAT"]["threshold"].__setitem__("com_inside_support", False),
    "list leaf changed": lambda d: d["checks"]["W2-SIZE"]["threshold"]["table_top_height_m"].__setitem__(0, 0.5),
    "list shortened": lambda d: d["checks"]["W2-SIZE"]["threshold"]["table_top_height_m"].pop(),
    "metadata changed": lambda d: d.__setitem__("note", "edited"),
    "key added": lambda d: d["checks"]["W2-PEN"].__setitem__("extra", 1),
    "key removed": lambda d: d["checks"]["W2-PEN"].pop("pending_review"),
    "check removed": lambda d: d["checks"].pop("W2-WATER"),
    "top-level key added": lambda d: d.__setitem__("extra", 1),
    "varied leaf changed type": lambda d: d["checks"]["W2-PEN"]["threshold"].__setitem__("depth_max_m", 1),
    "varied leaf restored to registered value": lambda d: d["checks"]["W2-PEN"]["threshold"].__setitem__(
        "depth_max_m", 0.02),
    "value field edited": lambda d: d["sensitivity_of"].__setitem__("value", 0.02),
    "value field wrong type": lambda d: d["sensitivity_of"].__setitem__("value", "0.01"),
    "base hash edited": lambda d: d["sensitivity_of"].__setitem__("base_sha256", "0" * 64),
    "check field edited": lambda d: d["sensitivity_of"].__setitem__("check", "W2-FLOAT"),
    "key points at another leaf": lambda d: d["sensitivity_of"].__setitem__(
        "key", "checks.W2-FLOAT.threshold.gap_max_m"),
    "key points outside thresholds": lambda d: d["sensitivity_of"].__setitem__("key", "checks.W2-PEN.pending_review"),
    "field added": lambda d: d["sensitivity_of"].__setitem__("note", "x"),
    "field removed": lambda d: d["sensitivity_of"].pop("check"),
    "sensitivity_of not an object": lambda d: d.__setitem__("sensitivity_of", "W2-PEN"),
}


@pytest.mark.parametrize("name", sorted(TAMPERINGS))
def test_a_tampered_derived_file_is_refused(tmp_path, name):
    base = write_synthetic(tmp_path)
    derived, _ = derive_thresholds(base, PEN, 0.01, tmp_path / "out")
    bad = tampered(tmp_path, derived, TAMPERINGS[name])
    with pytest.raises(ThresholdsError):
        load_thresholds(bad, sensitivity=True, base_path=base, expected_base_sha256=None)
    assert load_thresholds(derived, sensitivity=True, base_path=base, expected_base_sha256=None)["sensitivity_of"]["value"] == 0.01


def test_tampering_is_caught_on_the_real_file_too(tmp_path):
    if not REAL_THRESHOLDS.exists():
        pytest.skip("registered wp2_thresholds_v2.json not available")
    derived, _ = derive_thresholds(REAL_THRESHOLDS, PEN, 0.01, tmp_path / "out")
    for name in ("other leaf changed", "value field edited", "base hash edited", "metadata changed"):
        with pytest.raises(ThresholdsError):
            load_thresholds(tampered(tmp_path, derived, TAMPERINGS[name]), sensitivity=True,
                            base_path=REAL_THRESHOLDS)


def test_a_derived_file_against_the_wrong_base_is_refused(tmp_path):
    base = write_synthetic(tmp_path)
    derived, _ = derive_thresholds(base, PEN, 0.01, tmp_path / "out")
    other = synthetic_thresholds()
    other["version"] = "v2"
    other_base = write_synthetic(tmp_path, "other.json", other)
    with pytest.raises(ThresholdsError, match="base_sha256"):
        load_thresholds(derived, sensitivity=True, base_path=other_base, expected_base_sha256=None)


def test_a_non_derived_file_that_differs_from_the_base_is_refused(tmp_path):
    base = write_synthetic(tmp_path)
    edited = synthetic_thresholds()
    edited["checks"]["W2-PEN"]["threshold"]["depth_max_m"] = 0.01  # a hand-made copy, no sensitivity_of
    path = write_synthetic(tmp_path, "edited.json", edited)
    with pytest.raises(ThresholdsError, match="neither derived"):
        load_thresholds(path, sensitivity=True, base_path=base, expected_base_sha256=None)
    load_thresholds(path, sensitivity=True)  # without a base nothing says it is wrong; the primary loader takes it too
    load_thresholds(path)


def test_a_derived_file_needs_a_base_to_load(tmp_path):
    base = write_synthetic(tmp_path)
    derived, _ = derive_thresholds(base, PEN, 0.01, tmp_path / "out")
    with pytest.raises(ThresholdsError, match="base_path"):
        load_thresholds(derived, sensitivity=True)


def test_the_primary_loader_rejects_a_derived_file(tmp_path):
    base = write_synthetic(tmp_path)
    derived, _ = derive_thresholds(base, PEN, 0.01, tmp_path / "out")
    for kwargs in ({}, {"strict": True}, {"expected_sha256": sha(derived)}, {"sensitivity": False}):
        with pytest.raises(ThresholdsError, match="sensitivity"):
            load_thresholds(derived, **kwargs)
    with pytest.raises(ValueError, match="sensitivity mode"):
        load_thresholds(derived, base_path=base, expected_base_sha256=None)


def test_the_sensitivity_loader_on_the_registered_file_gives_identical_data(base):
    primary = load_thresholds(base)
    for kwargs in ({"sensitivity": True}, {"sensitivity": True, "base_path": base, "expected_base_sha256": None}):
        data = load_thresholds(base, **kwargs)
        assert data == primary and "sensitivity_of" not in data
        assert json.dumps(data, sort_keys=True) == json.dumps(primary, sort_keys=True)
    assert load_thresholds(base, sensitivity=True, expected_sha256=sha(base), strict=True) == load_thresholds(
        base, expected_sha256=sha(base), strict=True)


def test_strict_applies_to_derived_files(tmp_path):
    data = synthetic_thresholds()
    data["checks"]["W2-SIZE"]["pending_review"] = True
    base = write_synthetic(tmp_path, data=data)
    derived, _ = derive_thresholds(base, PEN, 0.01, tmp_path / "out")
    with pytest.raises(ThresholdsError, match="W2-SIZE"):
        load_thresholds(derived, sensitivity=True, base_path=base, expected_base_sha256=None, strict=True)
    assert load_thresholds(derived, sensitivity=True, base_path=base, expected_base_sha256=None)["_sha256"] == sha(derived)


# the whole set ---------------------------------------------------------------------------------------------------

def test_all_18_files_are_generated(generated):
    base, out, manifest = generated
    expected = {derived_file_name(s.key_path, v) for s, v in non_registered()}
    assert len(expected) == 18
    assert {p.name for p in out.iterdir()} == expected | {MANIFEST_NAME}
    assert manifest["count"] == 18 and [f["file"] for f in manifest["files"]] == [
        derived_file_name(s.key_path, v) for s, v in non_registered()]
    assert json.loads((out / MANIFEST_NAME).read_text(encoding="utf-8")) == manifest


def test_every_generated_file_differs_from_the_base_in_exactly_its_leaf(generated):
    base, out, manifest = generated
    before = flatten(json.loads(Path(base).read_text(encoding="utf-8")))
    for entry in manifest["files"]:
        data = json.loads((out / entry["file"]).read_text(encoding="utf-8"))
        meta = data.pop("sensitivity_of")
        key = tuple(entry["key_path"].split("."))
        after = flatten(data)
        assert set(after) == set(before)
        assert [k for k in before if before[k] != after[k]] == [key]
        assert after[key] == ("float", float(entry["value"]))
        assert meta == {"base_sha256": sha(base), "check": entry["check"], "key": entry["key_path"],
                        "value": float(entry["value"])}
        assert entry["file"] == f"{entry['check']}.{entry['key']}={format_value(entry['value'])}.json"


def test_the_manifest_records_hashes_names_and_values(generated):
    base, out, manifest = generated
    assert manifest["registration"] == {"file": sensitivity.REGISTRATION_FILE, "sha256": REGISTRATION_SHA256}
    assert manifest["base"]["sha256"] == sha(base)
    assert manifest["base"]["is_registered"] is (sha(base) == REGISTERED_THRESHOLDS_SHA256)
    assert manifest["base"]["registered_sha256"] == REGISTERED_THRESHOLDS_SHA256
    assert len(manifest["registered_levels_not_generated"]) == 7
    seen = set()
    for entry in manifest["files"]:
        assert set(entry) == {"file", "check", "key_path", "key", "value", "unit", "sha256", "base_sha256",
                              "registration_sha256"}
        assert entry["sha256"] == sha(out / entry["file"])
        assert entry["base_sha256"] == sha(base) and entry["registration_sha256"] == REGISTRATION_SHA256
        assert entry["key_path"] == f"checks.{entry['check']}.threshold.{entry['key']}"
        seen.add((entry["key_path"], entry["value"]))
    assert seen == {(s.key_path, float(v)) for s, v in non_registered()}
    assert len({e["sha256"] for e in manifest["files"]}) == 18


def test_every_generated_file_loads_only_in_sensitivity_mode(generated):
    base, out, manifest = generated
    primary = load_thresholds(base)
    for entry in manifest["files"]:
        path = out / entry["file"]
        with pytest.raises(ThresholdsError):
            load_thresholds(path)
        data = load_thresholds(path, sensitivity=True, base_path=base, expected_base_sha256=None, expected_sha256=entry["sha256"])
        assert data["_sha256"] == entry["sha256"]
        assert threshold(data, entry["key_path"]) == float(entry["value"]) != threshold(primary, entry["key_path"])
        rest = {k: v for k, v in data.items() if k not in ("_sha256", "sensitivity_of")}
        assert data["sensitivity_of"]["value"] == float(entry["value"])
        # every other setting keeps its registered value
        for setting in SETTINGS:
            if setting.key_path != entry["key_path"]:
                assert threshold(rest, setting.key_path) == threshold(primary, setting.key_path)


def test_the_registered_levels_are_not_generated(generated):
    base, out, manifest = generated
    for setting in SETTINGS:
        assert not (out / derived_file_name(setting.key_path, setting.registered)).exists()


def test_generation_checks_the_base_is_the_registered_file(tmp_path):
    base = write_synthetic(tmp_path)
    with pytest.raises(ThresholdsError, match="differs"):  # the default expectation is the registered sha256
        generate_sensitivity_set(base, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_generation_checks_the_base_holds_the_registered_levels(tmp_path):
    data = synthetic_thresholds()
    data["checks"]["W2-PEN"]["threshold"]["depth_max_m"] = 0.03
    base = write_synthetic(tmp_path, data=data)
    with pytest.raises(ThresholdsError, match="registered level"):
        generate_sensitivity_set(base, tmp_path / "out", expected_base_sha256=None)
    assert not (tmp_path / "out").exists()


def test_generation_refuses_to_overwrite_and_writes_nothing_then(tmp_path):
    base = write_synthetic(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    victim = out / "W2-MINIMAL.position_tol_m=0.05.json"  # the last file of the plan
    victim.write_text("keep me")
    with pytest.raises(FileExistsError, match="W2-MINIMAL.position_tol_m=0.05.json"):
        generate_sensitivity_set(base, out, expected_base_sha256=None)
    assert [p.name for p in out.iterdir()] == [victim.name] and victim.read_text() == "keep me"


def test_generation_is_deterministic(tmp_path):
    base = write_synthetic(tmp_path)
    a = generate_sensitivity_set(base, tmp_path / "a", expected_base_sha256=None)
    b = generate_sensitivity_set(base, tmp_path / "b", expected_base_sha256=None)
    assert [(e["file"], e["sha256"]) for e in a["files"]] == [(e["file"], e["sha256"]) for e in b["files"]]
    for entry in a["files"]:
        assert (tmp_path / "a" / entry["file"]).read_bytes() == (tmp_path / "b" / entry["file"]).read_bytes()


def test_generation_from_the_real_file_uses_the_registered_hash(tmp_path):
    if not REAL_THRESHOLDS.exists():
        pytest.skip("registered wp2_thresholds_v2.json not available")
    manifest = generate_sensitivity_set(REAL_THRESHOLDS, tmp_path / "out")  # default: must be the registered sha256
    assert manifest["base"]["is_registered"] is True and manifest["count"] == 18
    assert manifest["base"]["sha256"] == REGISTERED_THRESHOLDS_SHA256


def test_the_sensitivity_base_is_pinned_to_the_registered_file_by_default(tmp_path):
    """Task 9 (deferred from Task 2): a derived file is checked against the REGISTERED v2 base unless told otherwise."""
    from eval_v4.thresholds import REGISTERED_THRESHOLDS_SHA256
    assert REGISTERED_THRESHOLDS_SHA256.startswith("0a22ce63")
    base = write_synthetic(tmp_path)
    derived, _ = derive_thresholds(base, PEN, 0.01, tmp_path / "out")
    with pytest.raises(ThresholdsError, match="differs from expected"):
        load_thresholds(derived, sensitivity=True, base_path=base)
    with pytest.raises(ThresholdsError, match="differs from expected"):
        load_thresholds(base, sensitivity=True, base_path=base)  # the gate path pins the base as well
    assert load_thresholds(derived, sensitivity=True, base_path=base, expected_base_sha256=sha(base))["_sha256"] == sha(derived)
    if REAL_THRESHOLDS.exists():
        real, _ = derive_thresholds(REAL_THRESHOLDS, PEN, 0.01, tmp_path / "real")
        assert load_thresholds(real, sensitivity=True, base_path=REAL_THRESHOLDS)["sensitivity_of"]["value"] == 0.01
