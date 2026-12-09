"""Build the human spot-check: bundles, stratified sample, grids, items.csv, key and form script.

    uv run python -m study.build_items --vgr-sql <scratch>/visual_gate_reports.sql

The V verdicts come from the offline extract of table visual_gate_reports (pg_restore -a -t
visual_gate_reports of the cold-mirror dump); the extract stays outside the repository.  The
key (item id -> bundle) is written outside the repository and is never committed.  The
approved near-duplicate rule (docs/decisions.md, Q-a) is on by default; --no-dedupe gives the
plain stratified rule.
"""

import argparse
import csv
import hashlib
import io
import json
import random
import shutil
import subprocess
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

from analysis.human import NO, YES, item_titles
from analysis.manifest import sha256_file
from PIL import Image

from study import composite
from study.composite import (
    CAMERAS,
    THUMB_SIZE,
    TIMES,
    compose_grid,
    grey_thumbnail,
    make_grid,
    mean_abs_diff,
)
from study.sample import (
    DEFAULT_SEED,
    Accept,
    Bundle,
    bundles_to_json,
    form_versions,
    sample_bundles,
)

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "study" / "out"
FORM_DIR = REPO / "study" / "form"
TEMPLATE = FORM_DIR / "build_form.template.js"
GUIDE = FORM_DIR / "instructions_en.md"

RAW = Path("/data/scenelab-evidence/pilot-v1/raw")
DUMP = Path("/mnt/cold/scenelab-mirror/postgres/scenelab-20261102T033144.dump")
DUMP_SHA256 = "81546e401fa23ccaecedcbf9b65a13960ab7c9d700ee92fd2f5e3f6deb2fe2af"
CALIBRATION = Path("/mnt/cold/scenelab-mirror/checkout-artifacts/vision-calibration-linux")
HUMAN = Path("/mnt/cold/scenelab-isarc27/human")
PROMPTS_REPO = Path.home() / "Dev" / "projects" / "SceneLab-isarc27"
PROMPTS_REF = "pilot-v1:benchmarks/heldout_v1.jsonl"

VERDICTS = ("abstain", "fail", "pass")
# visual_gate_verdicts of condition A in the pilot report; the build stops if they differ.
EXPECTED_COUNTS = {"A": {"abstain": 59, "fail": 4, "pass": 26}}
PER_STRATUM = 10

# Near-duplicate rule (approved; on by default, --no-dedupe switches it off).  The seeded
# per-condition shuffle covers the whole pool as in the plain rule; a candidate is skipped when
# reached if its grid is within DEDUPE_THRESHOLD mean absolute grey difference (480x270, 0-255)
# of the unmodified reference scene or of any bundle already taken.  The same distance keeps
# every example/practice grid at least DEDUPE_THRESHOLD away from all sampled grids.
DEDUPE_REFERENCE = "cal-05"
DEDUPE_THRESHOLD = 2.0
# Cached thumbnails are named by this tag plus the frames' content hashes: changing the grid or
# thumbnail code (study/composite.py) or the frames never reuses a stale thumbnail.
_COMPOSITE_SHA = hashlib.sha256(Path(composite.__file__).read_bytes()).hexdigest()[:16]
THUMB_CACHE_TAG = (
    f"grey-grid-v2:{THUMB_SIZE[0]}x{THUMB_SIZE[1]}:BOX:tile640x360:composite={_COMPOSITE_SHA}"
)
N_VERSIONS = 3
ITEM_SEED = f"{DEFAULT_SEED}:items"

# Worked examples and practice, from the stage-2 calibration captures (ids recorded in the key).
EXAMPLES = (
    {
        "source": "cal-07",
        "title": "Example 1",
        "image": "example-1.jpg",
        "intro": "A worked example (not one of the 30 scenes). Nothing to answer on this page.",
        "scores": (
            "Q1 Prompt adherence: 5. Everything visible matches the request: a straight, dark"
            " metal pipe open at both ends, a small robot with lights driving through it and out"
            " into a bright daylit yard, the far opening clearly brighter than the inside, and"
            " all three requested views.\n"
            "Q2 Robot visibility in the expected views: 4. The robot can be identified in all"
            " six 'robot expected' frames, but in interior_fixed at t = 20 s it is only a small"
            " shape at the far opening.\n"
            "Q3 Enough to judge?: Yes.\n"
            "Q4 Accept overall?: Yes."
        ),
    },
    {
        "source": "cal-09",
        "title": "Example 2",
        "image": "example-2.jpg",
        "intro": (
            "A second worked example (not one of the 30 scenes). Nothing to answer on this page."
        ),
        "scores": (
            "Q1 Prompt adherence: 2. The pipe, the robot and the three views are there, but"
            " several requirements are wrong: the outside is a dim, dusky plain instead of a"
            " bright daylit yard, and the whole scene is so dark that the metal of the pipe and"
            " the robot's headlights cannot be made out.\n"
            "Q2 Robot visibility in the expected views: 3. The robot is identifiable in four or"
            " five of the six 'robot expected' frames: it cannot be made out in chase at"
            " t = 0 s, and in interior_fixed at t = 20 s it is only a speck.\n"
            "Q3 Enough to judge?: Yes.\n"
            "Q4 Accept overall?: No. The scene is far too dark to be the bright daylit scene"
            " the request asks for."
        ),
    },
)
PRACTICE = {
    "source": "cal-02",
    "title": "Practice",
    "image": "practice.jpg",
    "intro": (
        "A practice scene. Answer the four questions as you will for the 30 scenes that follow;"
        " your practice answers are not used."
    ),
}
# Voluntary-participation note, first on the first page, before the rating guide (user decision
# D37, 11/03; wording verbatim from the user).  No ethics text, no consent question, no rater id.
ABOUT_STUDY = (
    "About this study: This rating task is part of a research project on automatically generated"
    " simulation scenes. Taking part is voluntary, and you can stop at any time. We do not collect"
    " your name or email address. Your ratings will be analysed together with the other raters\u2019"
    " and may be reported in aggregate in a research paper."
)
SCORES_HEADING = "The scores an expert would give"
CONFIRMATION = "Thank you. Your answers have been recorded."
BACKGROUND = "Do you have experience with Unity or computer graphics?"
FORM_TITLE = "Scene rating study (form {v})"
DATA_PLACEHOLDER = "/*@DATA@*/"

_QUESTION_SECTIONS = {
    "Question 1": "adherence",
    "Question 2": "visibility",
    "Question 3": "enough",
    "Question 4": "accept",
}


# ---------- inputs ----------


def read_copy_table(text: str) -> list[dict[str, str]]:
    """Rows of the single COPY ... FROM stdin block of a pg_restore data-only extract."""
    lines = iter(text.splitlines())
    for line in lines:
        if line.startswith("COPY "):
            columns = line[line.index("(") + 1 : line.index(")")].split(", ")
            break
    else:
        raise ValueError("no COPY block in the extract")
    rows = []
    for line in lines:
        if line == "\\.":
            return rows
        values = line.split("\t")
        if len(values) != len(columns):
            raise ValueError(f"COPY row has {len(values)} fields, expected {len(columns)}")
        rows.append(dict(zip(columns, values)))
    raise ValueError("COPY block is not terminated by '\\.'")


def load_bundles(
    vgr_rows: Iterable[Mapping[str, str]], runs: Iterable[Mapping[str, str]], raw: Path
) -> list[Bundle]:
    """One bundle per V report whose run is in runs.csv; frames come from the judged job only."""
    by_run = {r["run_id"]: r for r in runs}
    bundles = []
    for row in vgr_rows:
        run = by_run.get(row["run_id"])
        if run is None:
            continue
        if row["status"] not in VERDICTS:
            raise ValueError(f"run {row['run_id']}: unknown status {row['status']!r}")
        frame_dir = raw / "workspaces" / row["run_id"] / f"{row['job_id']}-a1" / "frames"
        frames = {}
        for camera in CAMERAS:
            for t in TIMES:
                path = frame_dir / f"{camera}_t{t}.png"
                if not path.is_file():
                    raise FileNotFoundError(f"missing frame: {path}")
                frames[(camera, t)] = path
        bundles.append(
            Bundle(
                run_id=row["run_id"],
                condition=run["condition"],
                case_id=run["case_id"],
                seed=int(run["seed"]),
                replay=int(row["seed"]),
                verdict=row["status"],
                frames=frames,
            )
        )
    return bundles


def verdict_counts(bundles: Iterable[Bundle]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for b in bundles:
        out.setdefault(b.condition, dict.fromkeys(VERDICTS, 0))[b.verdict] += 1
    return dict(sorted(out.items()))


def assert_counts(
    bundles: Iterable[Bundle], expected: Mapping[str, Mapping[str, int]] = EXPECTED_COUNTS
) -> None:
    counts = verdict_counts(bundles)
    for condition, want in expected.items():
        got = counts.get(condition, dict.fromkeys(VERDICTS, 0))
        if dict(got) != dict(want):
            raise AssertionError(
                f"condition {condition}: verdict counts {got} differ from the report's {dict(want)}"
            )


def load_prompts(jsonl: str) -> dict[str, str]:
    prompts: dict[str, str] = {}
    for line in jsonl.splitlines():
        if not line.strip():
            continue
        case = json.loads(line)
        if case["case_id"] in prompts:
            raise ValueError(f"duplicate case_id {case['case_id']!r}")
        prompts[case["case_id"]] = case["prompt"]
    return prompts


def calibration_prompt(guide: str) -> str:
    """The request quoted in the first '>' block of the calibration rating guide."""
    block: list[str] = []
    for line in guide.splitlines():
        if line.startswith(">"):
            block.append(line[1:].strip())
        elif block:
            break
    if not block:
        raise ValueError("no quoted request in the guide")
    return " ".join(part for part in block if part)


# ---------- sample and ids ----------


def assign_item_ids(sampled: Sequence[Bundle], seed: str = ITEM_SEED) -> dict[str, Bundle]:
    """Opaque ids S01.. in a seeded shuffle of the sampled order (position hides the stratum)."""
    order = list(sampled)
    random.Random(seed).shuffle(order)
    return {f"S{k:02d}": b for k, b in enumerate(order, start=1)}


def assert_disjoint_frames(sampled: Iterable[Path], others: Iterable[Path]) -> None:
    """No example/practice frame may be byte-identical to a frame of the sampled bundles."""
    seen = {sha256_file(p) for p in sampled}
    clashes = [str(p) for p in others if sha256_file(p) in seen]
    if clashes:
        raise AssertionError(f"frames shared with the sample: {clashes}")


def check_key_path(key: Path, *, repo: Path, images: Path) -> None:
    resolved = key.resolve()
    if resolved.is_relative_to(repo.resolve()):
        raise ValueError(f"the key must not be written inside the repo: {key}")
    if resolved.is_relative_to(images.resolve()):
        raise ValueError(f"the key must not be written next to the form images: {key}")


def dedupe_accept(
    reference: Image.Image,
    thumb_of: Callable[[Bundle], Image.Image],
    *,
    threshold: float = DEDUPE_THRESHOLD,
    skipped: dict[tuple[str, int], tuple[str, str]],
) -> Accept:
    """`sample_bundles` predicate: reject a candidate near the reference or near a taken bundle.

    Rejected candidates are recorded as (run_id, replay) -> (verdict, reason), reason being
    "reference" or "within_sample".
    """

    def accept(candidate: Bundle, taken: Sequence[Bundle]) -> bool:
        thumb = thumb_of(candidate)
        if mean_abs_diff(thumb, reference) < threshold:
            reason = "reference"
        elif any(mean_abs_diff(thumb, thumb_of(other)) < threshold for other in taken):
            reason = "within_sample"
        else:
            return True
        skipped[(candidate.run_id, candidate.replay)] = (candidate.verdict, reason)
        return False

    return accept


def dedupe_summary(
    skipped: Mapping[tuple[str, int], tuple[str, str]], sampled: Sequence[Bundle]
) -> dict[str, dict[str, int]]:
    """Per stratum: candidates skipped when the seeded order reached them, and bundles sampled.

    Only candidates the order reached are counted; `reference_census` counts the whole pool.
    """
    out = {}
    for verdict in VERDICTS:
        reasons = [r for v, r in skipped.values() if v == verdict]
        out[verdict] = {
            "skipped_when_reached_vs_reference": reasons.count("reference"),
            "skipped_when_reached_within_sample": reasons.count("within_sample"),
            "sampled": sum(b.verdict == verdict for b in sampled),
        }
    return out


def reference_census(
    bundles: Sequence[Bundle],
    reference: Image.Image,
    thumb_of: Callable[[Bundle], Image.Image],
    threshold: float = DEDUPE_THRESHOLD,
) -> dict:
    """Every pool bundle with MAD < threshold to the reference, reached by the sampler or not."""
    near = [b for b in bundles if mean_abs_diff(thumb_of(b), reference) < threshold]
    return {
        "per_stratum": {v: sum(b.verdict == v for b in near) for v in VERDICTS},
        "total": len(near),
        "distinct_runs": len({b.run_id for b in near}),
        "pool_size": len(bundles),
    }


def dedupe_meta(
    *,
    used: bool,
    skipped: Mapping[tuple[str, int], tuple[str, str]],
    sampled: Sequence[Bundle],
    census: Mapping | None,
) -> dict:
    """The key's record of the near-duplicate rule: the rule, the census and the skip counts."""
    return {
        "used": used,
        "threshold": DEDUPE_THRESHOLD,
        "metric": (
            "mean absolute difference (0-255) of the composed grids converted to greyscale"
            f" and downscaled to {THUMB_SIZE[0]}x{THUMB_SIZE[1]} (PIL BOX)"
        ),
        "reference": DEDUPE_REFERENCE,
        "rule": (
            f"the seeded per-condition shuffle (seed {DEFAULT_SEED}) covers the whole pool of pilot"
            " bundles exactly as in the plain rule, and candidates are taken in that order; a"
            f" candidate is skipped when reached if its MAD < {DEDUPE_THRESHOLD} to"
            f" {DEDUPE_REFERENCE} (skipped_when_reached_vs_reference), else if its MAD <"
            f" {DEDUPE_THRESHOLD} to any bundle already taken"
            " (skipped_when_reached_within_sample); bundles the order never reached are not"
            " in those counts; reference_near_in_pool is the census of every pool bundle with"
            f" MAD < {DEDUPE_THRESHOLD} to {DEDUPE_REFERENCE}, none of which can be sampled;"
            " other sampling rules unchanged"
        ),
        "reference_near_in_pool": dict(census) if used and census is not None else None,
        "per_stratum": dedupe_summary(skipped, sampled) if used else None,
        "skipped_when_reached_total": len(skipped),
    }


def assert_examples_apart(
    examples: Mapping[str, Image.Image],
    sample: Mapping[str, Image.Image],
    threshold: float = DEDUPE_THRESHOLD,
) -> None:
    """Every example/practice grid must be at least `threshold` MAD from every sampled grid."""
    close = [
        f"{name} ~ {item_id} (MAD {mean_abs_diff(thumb, other):.2f})"
        for name, thumb in examples.items()
        for item_id, other in sample.items()
        if mean_abs_diff(thumb, other) < threshold
    ]
    if close:
        raise AssertionError(f"example/practice grids too close to the sample: {close}")


class ThumbCache:
    """Grey grid thumbnails, computed once; kept in memory and (optionally) as opaque-named PNGs.

    A thumbnail's name is the sha256 of THUMB_CACHE_TAG and the content hash of each frame, so a
    changed frame or changed grid/thumbnail parameters always give a new name (never a stale hit).
    """

    def __init__(self, directory: Path | None = None) -> None:
        self.directory = directory
        self._memory: dict[str, Image.Image] = {}
        self._frame_sha: dict[Path, str] = {}  # frames do not change during one build

    def _sha(self, path: Path) -> str:
        if path not in self._frame_sha:
            self._frame_sha[path] = sha256_file(path)
        return self._frame_sha[path]

    def __call__(self, bundle: Bundle) -> Image.Image:
        lines = [THUMB_CACHE_TAG]
        lines += [f"{c}@{t}={self._sha(p)}" for (c, t), p in sorted(bundle.frames.items())]
        name = hashlib.sha256("\n".join(lines).encode()).hexdigest()
        if name not in self._memory:
            path = self.directory / f"{name}.png" if self.directory else None
            if path is not None and path.is_file():
                with Image.open(path) as im:
                    thumb = im.convert("L")
            else:
                thumb = grey_thumbnail(compose_grid(bundle))
                if path is not None:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    thumb.save(path)
            self._memory[name] = thumb
        return self._memory[name]


# ---------- text ----------


def strip_provenance(md: str) -> str:
    """Drop the leading HTML provenance comment of the rater guide."""
    text = md.lstrip()
    if not text.startswith("<!--") or "-->" not in text:
        raise ValueError("the guide has no leading provenance comment")
    rest = text[text.index("-->") + 3 :].lstrip()
    if "<!--" in rest:
        raise ValueError("the guide has a second comment")
    return rest


def _blocks(md: str) -> list[tuple[str, str]]:
    """(kind, text) blocks: heading, para or bullet; wrapped lines are joined."""
    blocks: list[tuple[str, str]] = []
    current: list[str] = []
    kind = ""

    def flush() -> None:
        nonlocal current
        if current:
            blocks.append((kind, " ".join(current)))
        current = []

    for raw in md.splitlines():
        line = raw.strip()
        if not line:
            flush()
        elif line.startswith("#"):
            flush()
            blocks.append(("heading", line.lstrip("#").strip()))
        elif line.startswith(("* ", "- ")):
            flush()
            kind, current = "bullet", [line[2:].strip()]
        else:
            if not current:
                kind = "para"
            current.append(line)
    flush()
    return [(k, t.replace("**", "")) for k, t in blocks]


def _plain(blocks: Sequence[tuple[str, str]]) -> str:
    out = ""
    previous = ""
    for kind, text in blocks:
        if kind == "bullet":
            line = f"• {text}"
            sep = "\n" if previous == "bullet" else "\n\n"
        else:
            line, sep = text, "\n\n"
        out += (sep if out else "") + line
        previous = kind
    return out


def markdown_to_plain(md: str) -> str:
    """Plain text for a Forms description: no markup, bullets as '•', one line per paragraph."""
    return _plain(_blocks(md))


def question_help(md: str) -> dict[str, str]:
    """Body of each 'Question N' section of the guide, as plain text (help text of the question)."""
    out: dict[str, str] = {}
    name = None
    body: list[tuple[str, str]] = []
    for kind, text in _blocks(md) + [("heading", "")]:
        if kind == "heading":
            if name is not None:
                out[name] = _plain(body)
            name = next((v for k, v in _QUESTION_SECTIONS.items() if text.startswith(k)), None)
            body = []
        else:
            body.append((kind, text))
    if set(out) != set(_QUESTION_SECTIONS.values()):
        raise ValueError(f"guide sections found: {sorted(out)}")
    return out


# ---------- outputs ----------


def items_csv(
    key: Mapping[str, Bundle], prompts: Mapping[str, str], image_sha256: Mapping[str, str]
) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["item_id", "image", "prompt", "image_sha256"])
    for item_id in sorted(key):
        writer.writerow(
            [item_id, f"{item_id}.jpg", prompts[key[item_id].case_id], image_sha256[item_id]]
        )
    return buf.getvalue()


def form_data(
    *,
    versions: Sequence[Sequence[str]],
    requests: Mapping[str, str],
    instructions: str,
    question_help: Mapping[str, str],
    example_request: str,
) -> dict:
    """Everything the Apps Script needs; question titles come from analysis.human.item_titles."""
    ids = sorted(requests)
    for v, order in enumerate(versions, start=1):
        if sorted(order) != ids:
            raise ValueError(f"version {v} does not hold every item exactly once")
    n = len(ids)
    practice_titles = {
        name: title.replace("Scene 01 - ", "Practice - ") for name, title in item_titles(1).items()
    }
    return {
        "form_titles": [FORM_TITLE.format(v=v) for v in range(1, len(versions) + 1)],
        "about": ABOUT_STUDY,
        "instructions": instructions,
        "background": {"title": BACKGROUND, "choices": [YES, NO]},
        "examples": [
            {k: ex[k] for k in ("title", "image", "intro", "scores")} | {"request": example_request}
            for ex in EXAMPLES
        ],
        "scores_heading": SCORES_HEADING,
        "practice": {k: PRACTICE[k] for k in ("title", "image", "intro")}
        | {"request": example_request, "titles": practice_titles},
        "items": {i: {"image": f"{i}.jpg", "request": requests[i]} for i in ids},
        "versions": [list(v) for v in versions],
        "sections": [f"Scene {k:02d}" for k in range(1, n + 1)],
        "titles": [item_titles(k) for k in range(1, n + 1)],
        "help": dict(question_help),
        "yes": YES,
        "no": NO,
        "confirmation": CONFIRMATION,
    }


def render_form_script(template: str, data: Mapping) -> str:
    if template.count(DATA_PLACEHOLDER) != 1:
        raise ValueError(f"the template needs exactly one {DATA_PLACEHOLDER} placeholder")
    blob = json.dumps(data, ensure_ascii=False, sort_keys=True)
    return template.replace(DATA_PLACEHOLDER, f"const DATA = {blob};")


# ---------- the build ----------


def _calibration_frames(cal_id: str, root: Path) -> dict[tuple[str, int], Path]:
    bundle_dir = root / "rating-package" / "bundles" / cal_id
    return {(c, t): bundle_dir / f"{c}_t{t}.png" for c in CAMERAS for t in TIMES}


def build(args: argparse.Namespace) -> None:
    check_key_path(args.key, repo=REPO, images=args.images)
    dump_sha = sha256_file(args.dump)
    if dump_sha != DUMP_SHA256:
        raise AssertionError(f"dump sha256 {dump_sha} is not the pinned {DUMP_SHA256}")
    runs_csv = args.raw / "runs.csv"
    with open(runs_csv, newline="") as f:
        runs = list(csv.DictReader(f))
    vgr = read_copy_table(args.vgr_sql.read_text())
    bundles = load_bundles(vgr, runs, args.raw)
    counts = verdict_counts(bundles)
    print(f"bundles: {len(bundles)} from {len({b.run_id for b in bundles})} runs")
    assert_counts(bundles)
    print("condition A verdict counts match the report:", counts["A"])

    thumbs = ThumbCache(args.dedupe_cache)
    skipped: dict[tuple[str, int], tuple[str, str]] = {}
    accept = None
    reference_thumb = None
    if args.dedupe:
        reference_frames = _calibration_frames(DEDUPE_REFERENCE, args.calibration)
        reference = Bundle(DEDUPE_REFERENCE, "", "", 0, 0, "pass", reference_frames)
        reference_thumb = thumbs(reference)
        accept = dedupe_accept(reference_thumb, thumbs, skipped=skipped)
    sampled = sample_bundles(bundles, per_stratum=PER_STRATUM, seed=DEFAULT_SEED, accept=accept)
    print(f"dedupe {'on' if args.dedupe else 'OFF'}: skipped {len(skipped)} bundles when reached")
    census = None
    if reference_thumb is not None:
        census = reference_census(bundles, reference_thumb, thumbs)
        print(f"pool bundles near {DEDUPE_REFERENCE} (census, not sampleable):", census)
    key = assign_item_ids(sampled)
    versions = form_versions(list(key), n_versions=N_VERSIONS, seed=DEFAULT_SEED)

    prompts = load_prompts(
        subprocess.run(
            ["git", "-C", str(args.prompts_repo), "show", PROMPTS_REF],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    )
    guide = args.calibration / "rating-package" / "RATING_GUIDE.md"
    example_request = calibration_prompt(guide.read_text())

    sources = {ex["image"]: ex["source"] for ex in (*EXAMPLES, PRACTICE)}
    sampled_frames = [p for b in sampled for p in b.frames.values()]
    other_frames = [
        p for cal in sources.values() for p in _calibration_frames(cal, args.calibration).values()
    ]
    assert_disjoint_frames(sampled_frames, other_frames)
    example_bundles = {
        image: Bundle(cal, "", "", 0, 0, "pass", _calibration_frames(cal, args.calibration))
        for image, cal in sources.items()
    }
    assert_examples_apart(
        {image: thumbs(b) for image, b in example_bundles.items()},
        {item_id: thumbs(b) for item_id, b in key.items()},
    )

    args.out.mkdir(parents=True, exist_ok=True)
    image_sha: dict[str, str] = {}
    for item_id, bundle in key.items():
        make_grid(bundle, args.out / f"{item_id}.jpg")
        image_sha[item_id] = sha256_file(args.out / f"{item_id}.jpg")
    for image, cal_id in sources.items():
        frames = _calibration_frames(cal_id, args.calibration)
        make_grid(Bundle(cal_id, "", "", 0, 0, "pass", frames), args.out / image)

    (args.out / "items.csv").write_text(items_csv(key, prompts, image_sha))

    guide_text = strip_provenance(GUIDE.read_text())
    data = form_data(
        versions=versions,
        requests={i: prompts[b.case_id] for i, b in key.items()},
        instructions=markdown_to_plain(guide_text),
        question_help=question_help(guide_text),
        example_request=example_request,
    )
    (FORM_DIR / "build_form.gs").write_text(render_form_script(TEMPLATE.read_text(), data))

    args.images.mkdir(parents=True, exist_ok=True)
    for image in [f"{i}.jpg" for i in key] + list(sources):
        shutil.copyfile(args.out / image, args.images / image)

    meta = {
        "dump": {"file": str(args.dump), "sha256": dump_sha},
        "vgr_extract_sha256": sha256_file(args.vgr_sql),
        "runs_csv": {"file": str(runs_csv), "sha256": sha256_file(runs_csv)},
        "prompts": f"{args.prompts_repo.name}@{PROMPTS_REF}",
        "verdict_counts": counts,
        "sample_seed": DEFAULT_SEED,
        "per_stratum": {v: sum(b.verdict == v for b in sampled) for v in VERDICTS},
        "item_id_seed": ITEM_SEED,
        "version_seed": DEFAULT_SEED,
        "dedupe": dedupe_meta(
            used=bool(args.dedupe), skipped=skipped, sampled=sampled, census=census
        ),
        "examples": {ex["image"]: ex["source"] for ex in EXAMPLES},
        "practice": {PRACTICE["image"]: PRACTICE["source"]},
        "calibration_dir": str(args.calibration),
        "image_sha256": {f"{i}.jpg": s for i, s in sorted(image_sha.items())},
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    doc = {"meta": meta, "items": json.loads(bundles_to_json(key)), "versions": versions}
    args.key.parent.mkdir(parents=True, exist_ok=True)
    args.key.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    print("per stratum:", meta["per_stratum"])
    print(f"wrote {len(key)} grids + {len(sources)} example/practice images to {args.out}")
    print(f"copied images to {args.images}; key written to {args.key}")


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--vgr-sql", type=Path, required=True, help="pg_restore extract (scratch)")
    parser.add_argument("--dump", type=Path, default=DUMP)
    parser.add_argument("--raw", type=Path, default=RAW)
    parser.add_argument("--calibration", type=Path, default=CALIBRATION)
    parser.add_argument("--prompts-repo", type=Path, default=PROMPTS_REPO)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--images", type=Path, default=HUMAN / "form-images")
    parser.add_argument("--key", type=Path, default=HUMAN / "key.json")
    parser.add_argument(
        "--dedupe",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="near-duplicate rule when sampling (default on, as approved; --no-dedupe: plain rule)",
    )
    parser.add_argument("--dedupe-cache", type=Path, default=OUT / ".dedupe-cache")
    build(parser.parse_args(argv))


if __name__ == "__main__":
    main()
