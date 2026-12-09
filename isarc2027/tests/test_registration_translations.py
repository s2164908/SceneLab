"""A10: the English translations of registration files, ``data/v4/registration/en/`` (rules in its README.md).

Each translation's first line names its original and the original's sha256, which must be the pinned sha256
(``data/v4/registration_pins/pins.json``) and, when the registration store is present, the original's current sha256
(skipped cleanly without the store).  With the store present the translation must also keep the original's heading
structure and its number of table rows, the same numbers the same number of times outside the header and the
translator's notes (decision numbers of the original aside), and every code span (after the README's path rule).
No file of the directory may carry an internal name (the patterns of ``tests/test_main_tex_generated_clean.py``; a decision-number
lookalike only if the README lists it as a kept id) or an entry of the paper's anonymity denylist; no translation (the
README, which explains the rules, is exempt) may carry the further forms of ``TRANSLATION_ONLY`` or a time-zone label
(``TIME_ZONE``, README R-5; left out of the original before the numbers are compared); and every file is in
``data/MANIFEST.json`` with its current sha256."""

import json
import re
from collections import Counter
from pathlib import Path

import pytest

from analysis.check_paper import load_rules, scan_text
from analysis.export_registration_pins import REGISTRATION_DIR, STORE_DEFAULT, stream_sha256
from analysis.manifest import sha256_file

REPO = Path(__file__).resolve().parent.parent
EN = REPO / "data/v4/registration/en"
README = EN / "README.md"
PINS = REPO / "data/v4/registration_pins/pins.json"
MANIFEST = REPO / "data/MANIFEST.json"
DENYLIST = REPO / "paper/anonymity_denylist.txt"
STORE_REG = STORE_DEFAULT / REGISTRATION_DIR

HEADER = re.compile(
    r"English translation of `(?P<name>[^`/]+\.md)` \(sha256 `(?P<sha>[0-9a-f]{64})`\)\. The Chinese original is "
    r"authoritative\. Translated by an LLM agent; reviewed against the original paragraph by paragraph by a second "
    r"LLM agent\. Internal names are replaced as listed in README\.md\.")
INTERNAL = {
    "Lane <X>": re.compile(r"\bLane [A-Z]\b"),
    # an agent's folder, branch or file name: lane-f/, lane_g_v1, laneD/, -laneB (not lanes, laneway, lane-keeping)
    "lane-<x>": re.compile(r"\blane[_-][A-Za-z](?![A-Za-z0-9])"),
    "lane<X>": re.compile(r"\blane[A-Z](?![a-z])"),
    "PM R": re.compile(r"PM R"),
    "/mnt/": re.compile(r"/mnt/"),
    "/home/": re.compile(r"/home/"),
    "/data/": re.compile(r"/data/"),
    "SceneLab": re.compile(r"SceneLab", re.I),
    "~/": re.compile(r"(?:^|[\s`(])~/", re.M),
}
# translations only (README.md names these forms to explain the rules): further forms of the internal names
TRANSLATION_ONLY = {
    "PM": re.compile(r"\bPM\b"),
    "pm/ path": re.compile(r"(?:^|[\s`(])pm/", re.M),
    "Lane": re.compile(r"\bLane\b"),
    "lane <X>": re.compile(r"\blane [A-Z]\b"),
    "user (Chinese)": re.compile("用户"),
}
# README R-5: time-zone labels and UTC offsets are left out (AEDT, AEST, +11:00, +1100, UTC+11, ...)
TIME_ZONE = re.compile(
    r"\b(?:Australia|Pacific|Asia|Europe|America|Africa|Atlantic|Indian|Antarctica|Etc)/[A-Za-z_+-]+"  # region names
    r"|\b(?:A[CEW][DS]T|AC?WST|AE?T|NZ[DS]?T|CHA[DS]T|LH[DS]T|[ECMP][DS]T|HST|AKST|AKDT|[BI]ST|EES?T|WET|CES?T|MSK|JST"
    r"|KST|HKT|SGT|PH[DS]T|WIB|NFT|NFDT)\b"  # abbreviations
    r"|\b(?:UTC|GMT)\s*[+\u2212-]\s*\d"  # UTC+11, GMT -5
    r"|\+\d{2}:?\d{2}\b"  # +11:00, +1100
    r"|(?<=\d)\s?\+\d{1,2}\b(?![.,:]?\d)"  # an offset without minutes after a clock time: 13:47+11, 16:38 +11
)
DECISION = re.compile(r"\b[URQ]\d+\b")
# the whole id a decision-number lookalike belongs to (R2-2: an item of a cited document)
DECISION_TOKEN = re.compile(r"\b[URQ]\d+(?:-\d+)*\b")
# README R-4: a relative path starting with an agent's own folder has that component replaced
AGENT_FOLDER = re.compile(r"^(?:pm|lane[_-][A-Za-z]|lane[A-Z])/")
NUMBER = re.compile(r"\d+(?:\.\d+)?")
CODE = re.compile(r"`([^`\n]+)`")
NOTE = re.compile(r"\[translator's note: [^\]]*\]")
# README R-4: a machine path keeps its tail; only its root (the machine directory, and the project folder in it whose
# name carries the system's name) becomes <path>
MACHINE_ROOT = re.compile(
    r"(?<![\w/~<])(?:/mnt/[A-Za-z0-9_.-]+|/data|/home/[A-Za-z0-9_.-]+|~/\.cache|~)"
    r"(?:/[A-Za-z0-9_.-]*scenelab[A-Za-z0-9_.-]*)?(?=/)", re.I)
# README R-4: a repository named by its directory name is replaced by a description (its digits go); the system's
# name becomes "the system", in a code span <system>.  ASCII only, so that no Chinese clause is swallowed.
REPOSITORY_NAME = re.compile(r"scenelab[_-][A-Za-z0-9]+", re.I)
SYSTEM_NAME = re.compile(r"scenelab", re.I)
# README R-6: the Chinese placeholders in code spans and their English forms
PLACEHOLDERS = {"<轮>": "<round>", "<尝试>": "<attempt>", "<时间>": "<time>", "<基点>": "<base>"}
# README R-7: inside a code span, an agent's name (lane-<letter>, pm / PM as a name part) becomes the agent's stand-in in
# angle brackets, a decision number (or a folder named after one, r and its number) becomes <decision record>
ROLES = {"a": "data-and-pipeline agent", "b": "paper-writing agent", "c": "simulation agent",
         "d": "second-implementation agent", "e": "rerun-and-checking agent", "f": "manual-baseline agent",
         "g": "site-safety agent", "h": "isolated drafting agent"}
LANE_IN_SPAN = re.compile(r"\blane[_-]([A-Za-z])(?![A-Za-z0-9])")
PM_IN_SPAN = re.compile(r"(?<![A-Za-z0-9])(?:pm|PM)(?![A-Za-z0-9])")
DECISION_IN_SPAN = re.compile(r"(?<![A-Za-z0-9])[URQ]\d+(?![0-9])")
DECISION_FOLDER = re.compile(r"(?<=/)r\d+(?=/)")


def translations() -> list[Path]:
    return sorted(EN.glob("*.en.md"))


def header(path: Path) -> re.Match:
    first = path.read_text(encoding="utf-8").split("\n", 1)[0]
    match = HEADER.fullmatch(first)
    assert match, f"{path.name}: the first line is not the translation header"
    return match


def pinned_sha256(name: str) -> str | None:
    pins = json.loads(PINS.read_text(encoding="utf-8"))
    for entry in pins["sha256sums"]["entries"]:
        if entry["path"] == f"{REGISTRATION_DIR}/{name}" and entry["check"] == "verified":
            return entry["sha256"]
    for entry in pins["deviations"]["files"]:
        if entry["name"] == name:
            return entry["sha256"]
    return None


def kept_ids() -> set[str]:
    """The ids of the README's "Kept ids" table."""
    section = re.search(r"^## Kept ids\n(.*?)(?=^## |\Z)", README.read_text(encoding="utf-8"), flags=re.M | re.S)
    assert section, "README.md has no 'Kept ids' section"
    return set(re.findall(r"^\| `([^`]+)` \|", section.group(1), flags=re.M))


def original(name: str) -> str:
    path = STORE_REG / name
    if not path.is_file():
        pytest.skip(f"registration store absent ({name})")
    return path.read_text(encoding="utf-8")


def test_there_are_translations_and_each_is_named_after_its_original():
    assert translations()
    for path in translations():
        assert path.name == header(path)["name"].removesuffix(".md") + ".en.md"


@pytest.mark.parametrize("path", translations(), ids=lambda p: p.name)
def test_the_header_sha256_is_the_pinned_sha256_of_the_original(path):
    match = header(path)
    assert pinned_sha256(match["name"]) == match["sha"]


@pytest.mark.parametrize("path", translations(), ids=lambda p: p.name)
def test_the_original_still_has_the_header_sha256(path):
    match = header(path)
    store_file = STORE_REG / match["name"]
    if not store_file.is_file():
        pytest.skip("registration store absent")
    assert stream_sha256(store_file)[0] == match["sha"]


@pytest.mark.parametrize("path", translations(), ids=lambda p: p.name)
def test_the_readme_lists_the_translation_with_its_original_and_sha256(path):
    match = header(path)
    rows = [line for line in README.read_text(encoding="utf-8").splitlines() if line.startswith(f"| `{path.name}` |")]
    assert any(f"`{match['name']}`" in row and f"`{match['sha']}`" in row for row in rows)


def _headings(text: str) -> list[int]:
    return [len(m.group(1)) for m in re.finditer(r"^(#{1,6}) ", text, flags=re.M)]


def _table_rows(text: str) -> int:
    return sum(line.startswith("|") for line in text.splitlines())


@pytest.mark.parametrize("path", translations(), ids=lambda p: p.name)
def test_the_translation_keeps_the_heading_structure_and_the_table_rows(path):
    zh = original(header(path)["name"])
    en = path.read_text(encoding="utf-8")
    assert _headings(en) == _headings(zh)
    assert _table_rows(en) == _table_rows(zh)


@pytest.mark.parametrize("path", translations(), ids=lambda p: p.name)
def test_the_translation_keeps_every_number_and_code_span(path):
    zh = original(header(path)["name"])
    en = path.read_text(encoding="utf-8")
    zh = normalised_original(zh)
    zh_numbers = Counter(NUMBER.findall(TIME_ZONE.sub("", DECISION_TOKEN.sub(
        lambda m: m.group(0) if m.group(0) in kept_ids() else "", REPOSITORY_NAME.sub("", zh)))))
    body = NOTE.sub("", en.split("\n", 1)[1])  # without the header line and the translator's notes
    en_numbers = Counter(NUMBER.findall(body))
    assert zh_numbers - en_numbers == Counter(), "numbers of the original missing, or fewer times"
    assert en_numbers - zh_numbers == Counter(), "numbers added"
    # spans that still carry an internal name are rewritten by hand (README R-1 to R-3)
    zh_code = {c for c in CODE.findall(zh) if not any(p.search(f"`{c}`") for p in INTERNAL.values())}
    assert zh_code - set(CODE.findall(en)) == set()


def normalised_original(zh: str) -> str:
    """The original with README R-4, R-6 and R-7 applied mechanically: machine roots -> <path>, an agent folder at the
    start of a code span -> <agent folder>, the system's name in a code span -> <system>, Chinese placeholders in a
    code span -> their English forms, agent names and decision numbers in a code span -> the agent's stand-in and
    <decision record>."""
    def span(match: re.Match) -> str:
        code = AGENT_FOLDER.sub("<agent folder>/", match.group(1))
        code = LANE_IN_SPAN.sub(lambda m: f"<{ROLES[m.group(1).lower()]}>", code)
        code = PM_IN_SPAN.sub("<coordinating agent>", code)
        code = DECISION_IN_SPAN.sub(lambda m: m.group(0) if m.group(0) in kept_ids() else "<decision record>", code)
        code = DECISION_FOLDER.sub("<decision record>", code)
        if not REPOSITORY_NAME.search(code):
            code = SYSTEM_NAME.sub("<system>", code)
        for zh_form, en_form in PLACEHOLDERS.items():
            code = code.replace(zh_form, en_form)
        return f"`{code}`"
    return CODE.sub(span, MACHINE_ROOT.sub("<path>", zh))


def test_the_readme_names_every_role_of_the_code_span_rule():
    text = README.read_text(encoding="utf-8")
    assert all(f"| the {role} |" in text for role in ROLES.values())


def test_the_readme_lists_every_placeholder_mapping():
    text = README.read_text(encoding="utf-8")
    assert all(f"`{zh_form}` becomes `{en_form}`" in text for zh_form, en_form in PLACEHOLDERS.items())


@pytest.mark.parametrize(("zh", "expected"), [
    ("`/mnt/cold/scenelab-isarc27/v4/wp4-before/`", "`<path>/v4/wp4-before/`"),
    ("`/data/scenelab-stage31/runs/x.json`", "`<path>/runs/x.json`"),
    ("`~/.cache/isarc27-wp4/rc3`", "`<path>/isarc27-wp4/rc3`"),
    ("`pm/review/x.md`", "`<agent folder>/review/x.md`"),
    ("`UnityProjectV3/Assets/SceneLabV3/`", "`UnityProjectV3/Assets/<system>V3/`"),
    ("`r<轮>-a<尝试>`", "`r<round>-a<attempt>`"),
    ("用 SceneLab_ISARC2027 的 12 个", "用 SceneLab_ISARC2027 的 12 个"),
    ("`v4/lane-e-checks/WP3-D11-review-E-r1.md`", "`v4/<rerun-and-checking agent>-checks/WP3-D11-review-E-r1.md`"),
    ("`lane-inbox/lane-e/`", "`lane-inbox/<rerun-and-checking agent>/`"),
    ("`pm-sealed/`", "`<coordinating agent>-sealed/`"),
    ("`drafts/x-D9-D10-draft-PM-d1.md`", "`drafts/x-D9-D10-draft-<coordinating agent>-d1.md`"),
    ("`eval_v4/r259/R259-wp1-note-D.md`", "`eval_v4/<decision record>/<decision record>-wp1-note-D.md`"),
    ("`20261123T1855-U173-x.md`", "`20261123T1855-<decision record>-x.md`"),
    ("`npm/x`, `rc3/r1`, `lane_preconditions.py`, `W2-LANE`", "`npm/x`, `rc3/r1`, `lane_preconditions.py`, `W2-LANE`"),
])
def test_the_original_is_normalised_as_the_readme_says(zh, expected):
    assert normalised_original(zh) == expected


def test_a_repository_name_does_not_swallow_chinese_or_its_numbers():
    assert REPOSITORY_NAME.sub("", "SceneLab_ISARC2027的 12 个") == "的 12 个"


def _files() -> list[Path]:
    return sorted(p for p in EN.rglob("*") if p.is_file())


@pytest.mark.parametrize("path", _files(), ids=lambda p: p.name)
@pytest.mark.parametrize("word", sorted(INTERNAL))
def test_no_file_has_an_internal_word(path, word):
    assert INTERNAL[word].findall(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("path", translations(), ids=lambda p: p.name)
@pytest.mark.parametrize("word", sorted(TRANSLATION_ONLY))
def test_no_translation_has_a_further_form_of_an_internal_name(path, word):
    assert TRANSLATION_ONLY[word].findall(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("path", translations(), ids=lambda p: p.name)
def test_no_translation_has_a_time_zone_label(path):
    assert TIME_ZONE.findall(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("text", ["16:38 AEDT", "AEST", "2026-11-06T13:47+11:00", "13:47 +1100", "UTC+11", "UTC +10",
                                  "GMT+11", "GMT-5", "13:47+11", "16:38 +11", "NZDT", "NZST", "ACDT", "AWST", "EST",
                                  "CEST", "Pacific/Auckland", "Europe/Berlin", "Etc/GMT-11"])
def test_the_time_zone_pattern_catches_labels(text):
    assert TIME_ZONE.search(text)


@pytest.mark.parametrize("text", ["2026-11-06 16:38 (local time)", "14 + 8 runs", "x + 1100 m", "UTC", "+5.0",
                                  "2026-11-06T13:47 (local time)", "3 + 3", "8 + 3 + 3 = 14", "(+0.3 m)", "x+1.5",
                                  "49 / 32", "WEST of the road", "a REST call", "FAST mode", "TEST", "EAST", "BEST",
                                  "and/or", "data/v4/x", "W2-SIZE", "c04/O1/22", "10^+3"])
def test_the_time_zone_pattern_leaves_other_text(text):
    assert not TIME_ZONE.search(text)


@pytest.mark.parametrize("path", _files(), ids=lambda p: p.name)
def test_decision_number_lookalikes_are_kept_ids_only(path):
    text = path.read_text(encoding="utf-8")
    tokens = {m.group(0) for m in DECISION_TOKEN.finditer(text)}
    assert tokens - kept_ids() == set()
    assert {m.group(0) for m in DECISION.finditer(text)} <= {DECISION.match(t).group(0) for t in tokens}


def test_every_kept_id_is_used_in_a_translation():
    used = {m.group(0) for p in translations() for m in DECISION_TOKEN.finditer(p.read_text(encoding="utf-8"))}
    assert kept_ids() and kept_ids() <= used


@pytest.mark.parametrize("path", _files(), ids=lambda p: p.name)
def test_no_file_has_a_denylist_entry(path):
    assert scan_text(path.read_text(encoding="utf-8"), path.name, load_rules(DENYLIST)) == set()


@pytest.mark.parametrize("path", _files(), ids=lambda p: p.name)
def test_every_file_is_in_the_manifest_with_its_sha256(path):
    files = json.loads(MANIFEST.read_text(encoding="utf-8"))["files"]
    key = path.relative_to(REPO).as_posix()
    assert files[key]["sha256"] == sha256_file(path)


@pytest.mark.parametrize(("text", "word"), [("Lane C confirmed", "Lane <X>"), ("lane-f/reviews", "lane-<x>"),
                                           ("`~/.cache/x`", "~/"), ("uses ~/x", "~/"),
                                           ("lane_g_v1", "lane-<x>"), ("lane_g/x", "lane-<x>"), ("`lane-a`", "lane-<x>"),
                                           ("branch lane-a/v5", "lane-<x>"), ("laneD/x", "lane<X>"),
                                           ("isarc-laneD", "lane<X>"), ("-laneB", "lane<X>"), ("laneD_v1", "lane<X>"),
                                           ("PM R117", "PM R"), ("/mnt/cold/x", "/mnt/"), ("SceneLab", "SceneLab")])
def test_the_patterns_catch_internal_usage(text, word):
    assert INTERNAL[word].search(text)


@pytest.mark.parametrize(("text", "word"), [("PM confirmed", "PM"), ("(PM)", "PM"), ("`pm/review/x.md`", "pm/ path"),
                                           ("pm/ledger.md", "pm/ path"), ("see (pm/x)", "pm/ path"),
                                           ("Video Lane", "Lane"), ("Lane", "Lane"), ("lane C", "lane <X>"),
                                           ("用户已批", "user (Chinese)")])
def test_the_translation_only_patterns_catch_internal_usage(text, word):
    assert TRANSLATION_ONLY[word].search(text)


@pytest.mark.parametrize("text", ["the lane edge", "the lane, before", "PMx", "npm/x", "<agent folder>/review",
                                  "lanes", "a laneway", "lane-keeping", "lane-change", "lane_width", "laneWidth",
                                  "off-lane", "lane 2", "the left lane."])
def test_the_patterns_leave_ordinary_words(text):
    assert not [word for word, pattern in {**INTERNAL, **TRANSLATION_ONLY}.items() if pattern.search(text)]


@pytest.mark.parametrize(("text", "tokens"), [("PM R114", {"R114"}), ("R2-2", {"R2-2"}), ("SR1, F13, W1", set()),
                                             ("(U41)", {"U41"}), ("Q3", {"Q3"})])
def test_the_decision_token_pattern(text, tokens):
    assert {m.group(0) for m in DECISION_TOKEN.finditer(text)} == tokens


def test_the_header_pattern_refuses_a_wrong_header():
    good = header(translations()[0]).group(0)
    assert HEADER.fullmatch(good)
    assert not HEADER.fullmatch(good.replace("The Chinese original is authoritative. ", ""))
    assert not HEADER.fullmatch(good.replace("sha256 `", "sha256 `0"))
