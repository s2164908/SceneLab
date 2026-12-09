"""WP10 expert-review form generator (Lane D): WP10-expert-v1 sections 1 and 2.

    uv run python -m study.wp10.form.build_wp10_form --out-dir DIR \
        --key-pages key_pages.json --links form_links.json --tasks task.txt
    uv run python -m study.wp10.form.build_wp10_form --out-dir DIR --placeholder [--scenes N]

Python writes a data file into one self-contained Apps Script (`build_wp10_form.gs`, no external
includes) that builds the form in the account of whoever runs it (HOWTO.md), and
`snapshot.json`: every question title and option in form order, as the header of the exported
response CSV will show them (Timestamp first).  The question text is `questions_v3.json`, a
transcription of WP10-items-draft-D-v5 section 1 plus two intro sentences, one on the white
circles and one on the display models (WP10-expert-DEVIATIONS D4).  `questions_v1.json` is the
frozen transcription without them and `questions_v2.json` has the circles sentence only; pass
either with `--questions` (v2 is the form when the display models are not used).  The scene
materials come from three files made after the registration is frozen:

- `key_pages.json` (from the PM, sampler output, section 3.7): which pages and file names exist.
  Only `pages[*].page_no`, `form_page` and the file names are read; nothing else is copied.
- the links file (`wp10-form-links/v1`, from the PM):

      {"schema": "wp10-form-links/v1",
       "images": {"p01_a.png": "<Drive file id>", ... 3 per page},
       "clips":  {"clip_01.mp4": "<Drive share link of the file>", ... 1 per page}}

  The keys must be exactly the file names of key_pages.json.  The images are opened by id in the
  Drive of the account that runs the script and copied into the form; they need no sharing.  The
  clip links are shown to the experts as they are.
- `task.txt` (section 2): one line per scene page, the task text, line k for page k.

`--placeholder` builds the same form with grey stand-in images, stand-in clip links and stand-in
task lines, to test the layout; the script then says so in the log and names the Drive file of
the form as a test build.  The snapshot does not depend on the materials, so it is identical in
both modes for the same number of scene pages.

The output holds Drive ids and clip links (not for the paper or the repository): write it outside
the repository.  An existing output file is never overwritten unless `--overwrite` is given.
"""

import argparse
import base64
import hashlib
import json
import os
import re
import struct
import sys
import zlib
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
QUESTIONS = HERE / "questions_v3.json"
TEMPLATE = HERE / "build_wp10_form.template.js"
DENYLIST = REPO / "paper" / "anonymity_denylist.txt"

GS_NAME = "build_wp10_form.gs"
SNAPSHOT_NAME = "snapshot.json"
DATA_PLACEHOLDER = "/*@DATA@*/"

MAX_SCENES = 10  # WP10-expert-v1 section 3.3: M is at most 10 scene pages
PAGE_KINDS = ("intro", "info", "scene", "questions", "questions")
TEXT_HELP = "Optional. Please do not include names or other identifying details."
IMAGE_KEYS = ("a", "b", "c")
PLACEHOLDER_GREY = {"a": 200, "b": 160, "c": 120}
PLACEHOLDER_SIZE = (1280, 720)
PLACEHOLDER_CLIP_URL = "https://example.com/placeholder/{file}"
LINKS_SCHEMA = "wp10-form-links/v1"
SPEC_SCHEMAS = ("wp10-questions/v1", "wp10-questions/v2", "wp10-questions/v3")  # exactly these
SNAPSHOT_SCHEMA = "wp10-form-snapshot/v1"

HEX64 = re.compile(r"[0-9a-f]{64}")
DRIVE_ID = re.compile(r"[A-Za-z0-9_-]{20,100}")
CLIP_URL = re.compile(
    r"https://drive\.google\.com/(?:file/d/[A-Za-z0-9_-]{20,100}/view(?:\?usp=[a-z_]+)?"
    r"|open\?id=[A-Za-z0-9_-]{20,100}(?:&resourcekey=[A-Za-z0-9_-]+)?)"
)

# Leak scan, WP10-expert-v1 section 2: case-insensitive.  `eval`, `PASS` and `FAIL` are read as
# whole words (and `eval_v4` as a substring): as plain substrings they would hit "evaluate",
# "compass" and, in the frozen threshold item T1, "passes" and "passing".
LEAK_SUBSTRINGS = (
    "SceneLab",
    "verifier",
    "checker",
    "verify",
    "eval_v4",
    "mutation",
    "mutant",
    "mutated",
    "injected",
    "defect",
    "calibration",
    "condition",
    "baseline",
)
LEAK_WORDS = ("eval", "PASS", "FAIL")


class FormError(ValueError):
    """An input file or the questions spec breaks a rule; nothing is written."""


# ---------- the leak scan ----------


@dataclass(frozen=True)
class LeakRule:
    label: str
    pattern: re.Pattern[str]


def _word_rule(word: str) -> LeakRule:
    return LeakRule(
        f"{word} (whole word)",
        re.compile(rf"(?<![A-Za-z0-9_]){re.escape(word)}(?![A-Za-z0-9_])", re.IGNORECASE),
    )


def parse_denylist(text: str) -> list[LeakRule]:
    """paper/anonymity_denylist.txt: literal substrings, `re:` lines are regexes, `#` comments."""
    rules = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("re:"):
            rules.append(LeakRule(line, re.compile(line[3:], re.IGNORECASE)))
        else:
            rules.append(LeakRule(line, re.compile(re.escape(line), re.IGNORECASE)))
    return rules


def leak_rules(denylist: Path | None = DENYLIST) -> list[LeakRule]:
    """The registration's word list plus the anonymity denylist file when it exists.

    `build` requires the file for a real (non-placeholder) form; here a missing file only means
    that its rules are left out.
    """
    rules = [LeakRule(t, re.compile(re.escape(t), re.IGNORECASE)) for t in LEAK_SUBSTRINGS]
    rules += [_word_rule(w) for w in LEAK_WORDS]
    if denylist is not None and denylist.is_file():
        rules += parse_denylist(denylist.read_text(encoding="utf-8"))
    return rules


def leak_hits(texts: Sequence[tuple[str, str]], rules: Sequence[LeakRule]) -> list[str]:
    """['<where>: <rule>', ...] for every (where, text) that a rule matches."""
    hits = []
    for where, text in texts:
        for rule in rules:
            if rule.pattern.search(text):
                hits.append(f"{where}: {rule.label}")
    return hits


def plan_texts(plan: Mapping) -> Iterator[tuple[str, str]]:
    """Every string an expert can see or a file name; the Drive ids and clip links are opaque."""
    form = plan["form"]
    for key in ("title", "confirmation", "description"):
        yield f"form {key}", form[key]
    for n, item in enumerate(plan["items"], start=1):
        for key in ("title", "caption", "help", "file_name", "id"):
            value = item.get(key)
            if value:
                yield f"item {n} {item['op']} {key}", value
        for option in item.get("options") or ():
            yield f"item {n} {item['op']} option", option


# ---------- the questions spec ----------


def _exact_keys(obj: object, keys: Sequence[str], where: str) -> Mapping:
    if not isinstance(obj, dict):
        raise FormError(f"{where} must be an object")
    if set(obj) != set(keys):
        missing = sorted(set(keys) - set(obj))
        extra = sorted(set(obj) - set(keys))
        raise FormError(f"{where}: missing keys {missing}, unknown keys {extra}")
    return obj


def _text(value: object, where: str, *, one_line: bool = True) -> str:
    if not isinstance(value, str) or not value:
        raise FormError(f"{where} must be a non-empty string")
    if value != value.strip():
        raise FormError(f"{where} has leading or trailing white space: {value!r}")
    if one_line and ("\n" in value or "  " in value):
        raise FormError(f"{where} has a line break or a double space: {value!r}")
    return value


def _check_question(q: object, where: str) -> None:
    _exact_keys(q, ("id", "title", "type", "options", "help", "required"), where)
    _text(q["id"], f"{where}.id")
    _text(q["title"], f"{where}.title")
    if q["help"] is not None:
        _text(q["help"], f"{where}.help")
    if q["type"] == "choice":
        options = q["options"]
        if not isinstance(options, list) or len(options) < 2:
            raise FormError(f"{where}.options must be a list of at least two options")
        for option in options:
            _text(option, f"{where}.options item")
        if len(set(options)) != len(options):
            raise FormError(f"{where}.options has a repeated option")
        if q["required"] is not True:
            raise FormError(f"{where}: every choice question is required (section 1)")
    elif q["type"] == "paragraph":
        if q["options"] is not None:
            raise FormError(f"{where}: a text box has no options")
        if q["required"] is not False:
            raise FormError(f"{where}: every text box is optional (section 1)")
        if not q["help"] or not q["help"].startswith(TEXT_HELP):
            raise FormError(f"{where}: the help line of a text box must start with {TEXT_HELP!r}")
    else:
        raise FormError(f"{where}.type must be 'choice' or 'paragraph'")


def validate_spec(spec: object) -> Mapping:
    _exact_keys(spec, ("schema", "registration", "items_draft", "form", "pages"), "spec")
    if spec["schema"] not in SPEC_SCHEMAS:
        raise FormError(f"spec schema must be one of {list(SPEC_SCHEMAS)}")
    form = _exact_keys(spec["form"], ("title", "confirmation", "description"), "spec.form")
    for key in form:
        _text(form[key], f"spec.form.{key}", one_line=False)
    pages = spec["pages"]
    kinds = tuple(p.get("kind") if isinstance(p, dict) else None for p in pages)
    if not isinstance(pages, list) or kinds != PAGE_KINDS:
        raise FormError(f"spec.pages must be the kinds {list(PAGE_KINDS)} in this order")
    intro, info, scene, rules, last = pages
    _exact_keys(intro, ("kind", "heading", "questions"), "pages[0]")
    _text(intro["heading"], "pages[0].heading")
    _exact_keys(info, ("kind", "title", "paragraphs"), "pages[1]")
    _text(info["title"], "pages[1].title")
    if not isinstance(info["paragraphs"], list) or not info["paragraphs"]:
        raise FormError("pages[1].paragraphs must be a non-empty list")
    for p in info["paragraphs"]:
        _text(p, "pages[1] paragraph", one_line=False)
    _exact_keys(scene, ("kind", "title", "task_prefix", "images", "clip", "questions"), "pages[2]")
    _text(scene["title"], "pages[2].title")
    if scene["task_prefix"] != "Task: ":
        raise FormError("pages[2].task_prefix must be 'Task: '")
    if not isinstance(scene["images"], list) or len(scene["images"]) != len(IMAGE_KEYS):
        raise FormError("pages[2].images must list images A, B and C")
    for key, image in zip(IMAGE_KEYS, scene["images"], strict=True):
        _exact_keys(image, ("file", "caption"), f"pages[2].images {key}")
        if image["file"] != f"p{{kk}}_{key}.png":
            raise FormError(f"pages[2] image {key} must be the file p{{kk}}_{key}.png")
        _text(image["caption"], f"pages[2].images {key}.caption")
    clip = _exact_keys(scene["clip"], ("file", "label"), "pages[2].clip")
    if clip["file"] != "clip_{kk}.mp4":
        raise FormError("pages[2].clip.file must be clip_{kk}.mp4")
    _text(clip["label"], "pages[2].clip.label")
    for page, where in ((rules, "pages[3]"), (last, "pages[4]")):
        _exact_keys(page, ("kind", "title", "intro", "questions"), where)
        _text(page["title"], f"{where}.title")
        if page["intro"] is not None:
            _text(page["intro"], f"{where}.intro", one_line=False)
    seen = set()
    for page, where in zip(pages, ("pages[0]", "pages[1]", "pages[2]", "pages[3]", "pages[4]")):
        for n, q in enumerate(page.get("questions", ()), start=1):
            _check_question(q, f"{where}.questions[{n}]")
            if q["id"] in seen:
                raise FormError(f"{where}: question id {q['id']!r} appears twice")
            seen.add(q["id"])
    return spec


def load_spec(path: Path) -> tuple[Mapping, str]:
    raw = path.read_bytes()
    try:
        spec = json.loads(raw.decode("utf-8"))
    except ValueError as err:
        raise FormError(f"{path}: not valid JSON ({err})") from err
    return validate_spec(spec), hashlib.sha256(raw).hexdigest()


# ---------- the materials ----------


def file_names(spec: Mapping, page_no: int) -> list[str]:
    """The four file names of a scene page, in the order A, B, C, clip."""
    scene = spec["pages"][2]
    kk = f"{page_no:02d}"
    return [i["file"].replace("{kk}", kk) for i in scene["images"]] + [
        scene["clip"]["file"].replace("{kk}", kk)
    ]


def load_key_pages(path: Path, spec: Mapping) -> tuple[int, str]:
    """(number of scene pages M, sha256 of the file) after the checks of section 3.7."""
    raw = path.read_bytes()
    try:
        doc = json.loads(raw.decode("utf-8"))
    except ValueError as err:
        raise FormError(f"{path}: not valid JSON ({err})") from err
    pages = doc.get("pages") if isinstance(doc, dict) else None
    if not isinstance(pages, list) or not 1 <= len(pages) <= MAX_SCENES:
        raise FormError(f"{path}: pages must be a list of 1 to {MAX_SCENES} scene pages")
    for n, page in enumerate(pages, start=1):
        where = f"{path} pages[{n}]"
        if not isinstance(page, dict):
            raise FormError(f"{where} must be an object")
        if page.get("page_no") != n or page.get("form_page") != n + 2:
            raise FormError(f"{where}: page_no must be {n} and form_page {n + 2}")
        files = page.get("files")
        if not isinstance(files, dict) or sorted(files) != sorted(file_names(spec, n)):
            raise FormError(f"{where}: files must be exactly {file_names(spec, n)}")
        for name, sha in files.items():
            if not isinstance(sha, str) or not HEX64.fullmatch(sha):
                raise FormError(f"{where}: the sha256 of {name} is not 64 lowercase hex digits")
    return len(pages), hashlib.sha256(raw).hexdigest()


def load_links(path: Path, spec: Mapping, scenes: int) -> tuple[dict, dict, str]:
    """(image ids, clip links, sha256 of the file); exactly the files of the scene pages."""
    raw = path.read_bytes()
    try:
        doc = json.loads(raw.decode("utf-8"))
    except ValueError as err:
        raise FormError(f"{path}: not valid JSON ({err})") from err
    _exact_keys(doc, ("schema", "images", "clips"), str(path))
    if doc["schema"] != LINKS_SCHEMA:
        raise FormError(f"{path}: schema must be {LINKS_SCHEMA!r}")
    want_images, want_clips = [], []
    for n in range(1, scenes + 1):
        names = file_names(spec, n)
        want_images += names[:-1]
        want_clips.append(names[-1])
    for key, want in (("images", want_images), ("clips", want_clips)):
        got = doc[key]
        if not isinstance(got, dict) or set(got) != set(want):
            missing = sorted(set(want) - set(got if isinstance(got, dict) else ()))
            extra = sorted(set(got if isinstance(got, dict) else ()) - set(want))
            raise FormError(f"{path}: {key} must list exactly the page files; "
                            f"missing {missing}, not a page file {extra}")
    for name, value in doc["images"].items():
        if not isinstance(value, str) or not DRIVE_ID.fullmatch(value):
            raise FormError(f"{path}: {name} needs a Drive file id (letters, digits, - and _)")
    for name, value in doc["clips"].items():
        if not isinstance(value, str) or not CLIP_URL.fullmatch(value):
            raise FormError(f"{path}: {name} needs a drive.google.com share link of the file")
    for key in ("images", "clips"):
        if len(set(doc[key].values())) != len(doc[key]):
            raise FormError(f"{path}: two {key} entries have the same id or link")
    return doc["images"], doc["clips"], hashlib.sha256(raw).hexdigest()


def load_tasks(path: Path, scenes: int) -> tuple[list[str], str]:
    raw = path.read_bytes()
    lines = raw.decode("utf-8").splitlines()
    if len(lines) != scenes:
        raise FormError(f"{path}: {len(lines)} lines for {scenes} scene pages")
    for n, line in enumerate(lines, start=1):
        if not line or line != line.strip():
            raise FormError(f"{path} line {n}: empty, or white space at either end")
    return lines, hashlib.sha256(raw).hexdigest()


def solid_png(width: int, height: int, grey: int) -> bytes:
    """A plain grey 8-bit PNG, written by hand so that the same input gives the same bytes."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    row = b"\x00" + bytes([grey]) * width  # filter type 0, then the pixels
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(row * height, 9))
        + chunk(b"IEND", b"")
    )


def placeholder_pngs() -> dict[str, str]:
    return {
        key: base64.b64encode(solid_png(*PLACEHOLDER_SIZE, PLACEHOLDER_GREY[key])).decode("ascii")
        for key in IMAGE_KEYS
    }


# ---------- the plan: every form item in order ----------


def _expand(text: str, *, k: int | None = None, scenes: int | None = None) -> str:
    out = text
    if scenes is not None:
        out = out.replace("{M}", str(scenes))
    if k is not None:
        out = out.replace("{k}", str(k))
    if "{" in out or "}" in out:
        raise FormError(f"unfilled placeholder in {text!r}")
    return out


def _question_item(q: Mapping, *, k: int | None = None) -> dict:
    item = {
        "op": q["type"],
        "id": _expand(q["id"], k=k),
        "title": _expand(q["title"], k=k),
    }
    if q["type"] == "choice":
        item["options"] = list(q["options"])
    item["help"] = q["help"]
    item["required"] = q["required"]
    return item


def build_plan(
    spec: Mapping,
    tasks: Sequence[str],
    *,
    image_ids: Mapping[str, str] | None,
    clip_urls: Mapping[str, str] | None,
) -> dict:
    """The form: settings text plus every item (page breaks, images, questions) in order.

    With `image_ids` and `clip_urls` None the images and clip links are stand-ins.
    """
    scenes = len(tasks)
    intro, info, scene, rules, last = spec["pages"]
    items: list[dict] = [
        {"op": "section_header", "title": intro["heading"], "help": None},
        *[_question_item(q) for q in intro["questions"]],
        {
            "op": "page_break",
            "title": info["title"],
            "help": "\n\n".join(_expand(p, scenes=scenes) for p in info["paragraphs"]),
        },
    ]
    for k in range(1, scenes + 1):
        kk = f"{k:02d}"
        items.append(
            {
                "op": "page_break",
                "title": _expand(scene["title"], k=k, scenes=scenes),
                "help": scene["task_prefix"] + tasks[k - 1],
            }
        )
        for key, image in zip(IMAGE_KEYS, scene["images"], strict=True):
            name = image["file"].replace("{kk}", kk)
            entry = {"op": "image", "caption": image["caption"], "file_name": name}
            if image_ids is None:
                entry["placeholder"] = key
            else:
                entry["drive_id"] = image_ids[name]
            items.append(entry)
        clip_name = scene["clip"]["file"].replace("{kk}", kk)
        url = (
            PLACEHOLDER_CLIP_URL.format(file=clip_name)
            if clip_urls is None
            else clip_urls[clip_name]
        )
        items.append({"op": "clip_link", "title": scene["clip"]["label"], "url": url})
        items += [_question_item(q, k=k) for q in scene["questions"]]
    for page in (rules, last):
        items.append({"op": "page_break", "title": page["title"], "help": page["intro"]})
        items += [_question_item(q) for q in page["questions"]]
    plan = {"form": dict(spec["form"]), "items": items}
    expected = expected_counts(scenes)
    counts = question_counts(plan)
    if counts != expected:
        raise FormError(f"the plan has {counts}, section 1 gives {expected} for {scenes} scenes")
    return plan


def expected_counts(scenes: int) -> dict[str, int]:
    """Section 1 for M scene pages (14 pages and 61 questions, 50 required, for M = 10)."""
    return {
        "pages": 4 + scenes,
        "questions": 11 + 5 * scenes,
        "required": 10 + 4 * scenes,
        "optional": 1 + scenes,
    }


def question_counts(plan: Mapping) -> dict[str, int]:
    items = plan["items"]
    questions = [i for i in items if i["op"] in ("choice", "paragraph")]
    return {
        "pages": 1 + sum(1 for i in items if i["op"] == "page_break"),
        "questions": len(questions),
        "required": sum(1 for q in questions if q["required"]),
        "optional": sum(1 for q in questions if not q["required"]),
    }


def snapshot(plan: Mapping, *, scenes: int, questions_sha256: str) -> dict:
    """The columns of the response CSV: Timestamp, then every question in form order."""
    columns = [{"position": 1, "id": "Timestamp", "header": "Timestamp", "options": None}]
    questions = [i for i in plan["items"] if i["op"] in ("choice", "paragraph")]
    for position, q in enumerate(questions, start=2):
        columns.append(
            {
                "position": position,
                "id": q["id"],
                "header": q["title"],
                "options": list(q["options"]) if q["op"] == "choice" else None,
            }
        )
    return {
        "schema": SNAPSHOT_SCHEMA,
        "registration": "WP10-expert-v1",
        "form_title": plan["form"]["title"],
        "n_scene_pages": scenes,
        "n_columns": len(columns),
        "questions_sha256": questions_sha256,
        "columns": columns,
    }


# ---------- the Apps Script and the files ----------


def render_script(template: str, data: Mapping) -> str:
    if template.count(DATA_PLACEHOLDER) != 1:
        raise FormError(f"the template needs exactly one {DATA_PLACEHOLDER} placeholder")
    blob = json.dumps(data, ensure_ascii=False, indent=1)
    return template.replace(DATA_PLACEHOLDER, f"const DATA = {blob};")


def script_data(plan: Mapping, build: Mapping, *, placeholder: bool) -> dict:
    data = {"build": dict(build), "form": plan["form"], "items": plan["items"]}
    if placeholder:
        data["placeholder_png"] = placeholder_pngs()
    return data


def dumps(doc: object) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def build(
    *,
    spec_path: Path = QUESTIONS,
    key_pages: Path | None = None,
    links: Path | None = None,
    tasks: Path | None = None,
    placeholder_scenes: int | None = None,
    denylist: Path | None = DENYLIST,
) -> tuple[str, str, dict]:
    """(Apps Script text, snapshot text, summary).  Real materials, or placeholders when
    `placeholder_scenes` is given; never both."""
    spec, spec_sha = load_spec(spec_path)
    template = TEMPLATE.read_text(encoding="utf-8")
    if placeholder_scenes is None and (denylist is None or not denylist.is_file()):
        raise FormError(
            f"the anonymity denylist {denylist} is missing: a real form is never leak-scanned "
            "without the author and university names in it (give --denylist)"
        )
    if placeholder_scenes is not None:
        if key_pages or links or tasks:
            raise FormError("--placeholder takes no key-pages, links or tasks file")
        if not 1 <= placeholder_scenes <= MAX_SCENES:
            raise FormError(f"--scenes must be 1 to {MAX_SCENES}")
        scenes = placeholder_scenes
        task_lines = [f"Placeholder task text for scene {k}." for k in range(1, scenes + 1)]
        image_ids = clip_urls = None
        hashes = {"key_pages_sha256": None, "links_sha256": None, "tasks_sha256": None}
    else:
        if not (key_pages and links and tasks):
            raise FormError("give --key-pages, --links and --tasks, or --placeholder")
        scenes, key_sha = load_key_pages(key_pages, spec)
        image_ids, clip_urls, links_sha = load_links(links, spec, scenes)
        task_lines, tasks_sha = load_tasks(tasks, scenes)
        hashes = {"key_pages_sha256": key_sha, "links_sha256": links_sha, "tasks_sha256": tasks_sha}
    plan = build_plan(spec, task_lines, image_ids=image_ids, clip_urls=clip_urls)
    rules = leak_rules(denylist)
    found = leak_hits(list(plan_texts(plan)), rules)
    found += leak_hits([("script template", template)], rules)
    if found:
        raise FormError("leak scan hits (section 2); nothing written:\n  " + "\n  ".join(found))
    counts = question_counts(plan)
    build_info = {
        "generator": "study/wp10/form/build_wp10_form.py",
        "placeholder": placeholder_scenes is not None,
        "scenes": scenes,
        "questions_sha256": spec_sha,
        **hashes,
        **counts,
    }
    data = script_data(plan, build_info, placeholder=placeholder_scenes is not None)
    script = render_script(template, data)
    snap = dumps(snapshot(plan, scenes=scenes, questions_sha256=spec_sha))
    summary = {
        **counts,
        "scenes": scenes,
        "placeholder": build_info["placeholder"],
        "script_sha256": hashlib.sha256(script.encode("utf-8")).hexdigest(),
        "snapshot_sha256": hashlib.sha256(snap.encode("utf-8")).hexdigest(),
    }
    return script, snap, summary


def _create(path: Path, text: str, *, overwrite: bool) -> None:
    flags = os.O_WRONLY | os.O_CREAT | (os.O_TRUNC if overwrite else os.O_EXCL)
    fd = os.open(path, flags, 0o644)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def write_outputs(out_dir: Path, script: str, snap: str, *, overwrite: bool = False) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = [out_dir / GS_NAME, out_dir / SNAPSHOT_NAME]
    if not overwrite:
        taken = [str(p) for p in paths if p.exists()]
        if taken:
            raise FormError(f"output exists, not overwritten (use --overwrite): {taken}")
    for path, text in zip(paths, (script, snap), strict=True):
        _create(path, text, overwrite=overwrite)
    return paths


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out-dir", required=True, type=Path, help="where the two files go")
    parser.add_argument(
        "--questions", type=Path, default=QUESTIONS, help="questions_v3.json (v1 or v2 can be passed)"
    )
    parser.add_argument("--key-pages", type=Path, help="key_pages.json (from the PM)")
    parser.add_argument("--links", type=Path, help="wp10-form-links/v1 file (from the PM)")
    parser.add_argument("--tasks", type=Path, help="task.txt, one task per scene page")
    parser.add_argument("--placeholder", action="store_true", help="stand-in images and links")
    parser.add_argument("--scenes", type=int, default=MAX_SCENES, help="with --placeholder")
    parser.add_argument("--overwrite", action="store_true", help="replace existing output files")
    parser.add_argument(
        "--denylist",
        type=Path,
        default=DENYLIST,
        help="anonymity denylist (default: paper/anonymity_denylist.txt; required for a real form)",
    )
    args = parser.parse_args(argv)
    try:
        script, snap, summary = build(
            spec_path=args.questions,
            key_pages=args.key_pages,
            links=args.links,
            tasks=args.tasks,
            placeholder_scenes=args.scenes if args.placeholder else None,
            denylist=args.denylist,
        )
        paths = write_outputs(args.out_dir, script, snap, overwrite=args.overwrite)
    except FormError as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    print(json.dumps(summary, indent=2))
    for path in paths:
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
