"""The vision-critic calibration set (plan T11): twelve scenes, their captures and blinded ratings.

The set is the reference scene plus eleven deliberate variations: four acceptable ones (the critic and
the raters should accept them), four with a lighting defect and four with a camera or exposure defect.
Each scene is captured on the same executor path as a candidate; two human raters then score the nine
frames of each *blinded* bundle on the ordinal rubric, and the critic's scores are compared with theirs.

The suite file is the pre-registered design.  The answer key (which blinded bundle is which scene) is
written beside, never inside, the package given to the raters.
"""

from __future__ import annotations

import csv
import hashlib
import html
import json
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scenelab.agents.vision import CalibrationItem
from scenelab.contracts.common import sha256_hex
from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
from scenelab.contracts.errors import SceneLabError
from scenelab.contracts.evidence import (
    EXPECTED_ROBOT_VISIBLE,
    FRAME_IDS,
    EvidenceManifest,
    ExecutionJob,
    JobKind,
    JobStatus,
)
from scenelab.contracts.scene import ScenePatch, SceneSpec, apply_scene_patch, validate_scene
from scenelab.evidence.frames import verified_frames
from scenelab.storage.artifacts import ArtifactReader

REPO = Path(__file__).resolve().parents[3]
CALIBRATION_SUITE = REPO / "benchmarks" / "vision_calibration.jsonl"
REFERENCE_SPEC = REPO / "fixtures" / "scenes" / "pipe20.json"

CLASSES = ("reference", "lighting", "camera_exposure")
SCENES_PER_CLASS = 4
DIMENSIONS = (
    "prompt_adherence",
    "expected_view_robot_visibility",
    "composition",
    "material_plausibility",
)
DECISIONS = {"accept": "pass", "reject": "fail", "unsure": "abstain"}
RATING_COLUMNS = ("bundle_id", "rater_id", *DIMENSIONS, "decision", "cited_frames", "comments")
BLINDING_SEED = "scenelab-calibration-v1"
_NAMESPACE = uuid.UUID("5ce1ab00-0000-5000-8000-000000000011")


@dataclass(frozen=True)
class CalibrationScene:
    scene_id: str
    klass: str
    seed: int
    description: str
    patches: tuple[ScenePatch, ...]


def load_calibration_suite(path: Path = CALIBRATION_SUITE) -> list[CalibrationScene]:
    """The twelve scenes; a malformed or unbalanced suite is refused with every problem named."""
    scenes: list[CalibrationScene] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        row = json.loads(line)
        try:
            scenes.append(
                CalibrationScene(
                    scene_id=str(row["scene_id"]),
                    klass=str(row["class"]),
                    seed=int(row["seed"]),
                    description=str(row["description"]),
                    patches=tuple(ScenePatch.model_validate(patch) for patch in row["patches"]),
                )
            )
        except (KeyError, ValueError, TypeError) as exc:
            raise ValueError(f"{path.name} line {number}: {exc}") from exc
    problems: list[str] = []
    ids = [scene.scene_id for scene in scenes]
    if len(set(ids)) != len(ids):
        problems.append("scene ids are not unique")
    for klass in CLASSES:
        count = sum(1 for scene in scenes if scene.klass == klass)
        if count != SCENES_PER_CLASS:
            problems.append(f"class {klass!r} has {count} scenes, expected {SCENES_PER_CLASS}")
    if {scene.klass for scene in scenes} - set(CLASSES):
        problems.append("a scene has an unknown class")
    if not problems:
        hashes = [scene_spec(scene).sha256() for scene in scenes]
        if len(set(hashes)) != len(hashes):
            problems.append("two scenes build the same spec")
    if problems:
        raise ValueError("invalid calibration suite: " + "; ".join(problems))
    return scenes


def suite_sha256(path: Path = CALIBRATION_SUITE) -> str:
    return sha256_hex(path.read_bytes())


def scene_spec(scene: CalibrationScene, base: SceneSpec | None = None) -> SceneSpec:
    """The reference scene with the scene's patches applied (every patch is allowlisted)."""
    base = base or validate_scene(json.loads(REFERENCE_SPEC.read_text(encoding="utf-8")))
    return apply_scene_patch(base, list(scene.patches)) if scene.patches else base


def blinded_ids(scenes: Sequence[CalibrationScene]) -> dict[str, str]:
    """``scene_id -> cal-NN``: a fixed order derived from hashes, not from the class or the names."""
    ranked = sorted(
        scenes,
        key=lambda scene: hashlib.sha256(f"{BLINDING_SEED}:{scene.scene_id}".encode()).hexdigest(),
    )
    return {scene.scene_id: f"cal-{index:02d}" for index, scene in enumerate(ranked, start=1)}


# --- capture ----------------------------------------------------------------------------------------
@dataclass(frozen=True)
class CaptureRecord:
    scene_id: str
    spec_sha256: str
    manifest_sha256: str | None
    simulated: bool
    elapsed_s: float
    error: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "scene_id": self.scene_id,
            "spec_sha256": self.spec_sha256,
            "manifest_sha256": self.manifest_sha256,
            "simulated": self.simulated,
            "elapsed_s": round(self.elapsed_s, 1),
            "error": self.error,
        }


def capture_scene(
    executor: Any,
    scene: CalibrationScene,
    *,
    store: Any,
    root: Path,
    template_sha256: str = "c" * 64,
    runtime_lock_sha256: str = "d" * 64,
) -> CaptureRecord:
    """Run one scene through an execution port and keep its manifest; a failure is recorded."""
    spec = scene_spec(scene)
    episode = make_episode_inputs(spec, EPISODE_V1, scene.seed)
    job = ExecutionJob(
        job_id=uuid.uuid5(_NAMESPACE, f"job:{scene.scene_id}"),
        run_id=uuid.uuid5(_NAMESPACE, "run"),
        candidate_id=uuid.uuid5(_NAMESPACE, f"candidate:{scene.scene_id}"),
        candidate_snapshot_sha256=spec.sha256(),
        kind=JobKind.REFERENCE,
        seed=scene.seed,
        attempt=1,
        status=JobStatus.RUNNING,
        lease_owner="calibration-capture",
        fencing_token=1,
    )
    out_dir = root / "captures" / scene.scene_id
    if out_dir.exists() and any(out_dir.iterdir()):
        # A failed earlier attempt: keep it as a diagnostic, never overwrite captured evidence.
        out_dir.rename(out_dir.with_name(f"{scene.scene_id}-attempt-{time.time_ns()}"))
    started = time.monotonic()
    try:
        manifest = executor(
            job,
            spec,
            episode,
            out_dir,
            store=store,
            worker_id="calibration-capture",
            template_sha256=template_sha256,
            runtime_lock_sha256=runtime_lock_sha256,
        )
    except SceneLabError as exc:
        return CaptureRecord(
            scene.scene_id,
            spec.sha256(),
            None,
            False,
            time.monotonic() - started,
            error=f"{exc.code}: {exc.message[:240]}",
        )
    except Exception as exc:  # one failed scene must not end a batch of twelve; it is recorded
        return CaptureRecord(
            scene.scene_id,
            spec.sha256(),
            None,
            False,
            time.monotonic() - started,
            error=f"{type(exc).__name__}: {str(exc)[:240]}",
        )
    manifests = root / "manifests"
    manifests.mkdir(parents=True, exist_ok=True)
    (manifests / f"{scene.scene_id}.json").write_text(
        json.dumps(manifest.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return CaptureRecord(
        scene.scene_id,
        spec.sha256(),
        manifest.sha256(),
        bool(manifest.hardware_profile.simulated),
        time.monotonic() - started,
    )


def read_captures(root: Path) -> dict[str, dict[str, Any]]:
    path = root / "captures.json"
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {str(record["scene_id"]): record for record in payload["captures"]}


def write_captures(root: Path, records: dict[str, dict[str, Any]], suite: Path) -> None:
    payload = {
        "schema_version": "1.0",
        "suite_sha256": suite_sha256(suite),
        "captures": [records[key] for key in sorted(records)],
    }
    root.mkdir(parents=True, exist_ok=True)
    (root / "captures.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )


def capture_suite(
    executor: Any,
    scenes: Sequence[CalibrationScene],
    *,
    store: Any,
    root: Path,
    suite: Path = CALIBRATION_SUITE,
    template_sha256: str = "c" * 64,
    runtime_lock_sha256: str = "d" * 64,
    on_record: Callable[[CaptureRecord], None] | None = None,
) -> dict[str, dict[str, Any]]:
    """Capture every scene not yet captured (resumable); the index is rewritten after each one."""
    records = read_captures(root)
    for scene in scenes:
        done = records.get(scene.scene_id)
        if done is not None and done.get("manifest_sha256"):
            continue
        record = capture_scene(
            executor,
            scene,
            store=store,
            root=root,
            template_sha256=template_sha256,
            runtime_lock_sha256=runtime_lock_sha256,
        )
        records[scene.scene_id] = record.as_dict()
        write_captures(root, records, suite)
        if on_record is not None:
            on_record(record)
    return records


def load_manifest(root: Path, scene_id: str) -> EvidenceManifest:
    return EvidenceManifest.model_validate_json(
        (root / "manifests" / f"{scene_id}.json").read_text(encoding="utf-8")
    )


# --- ratings -------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Rating:
    bundle_id: str
    rater_id: str
    scores: dict[str, int]
    decision: str  # pass | fail | abstain
    cited_frames: tuple[str, ...]
    comments: str


def load_ratings(path: Path, bundle_ids: Sequence[str]) -> list[Rating]:
    """One rater's CSV, validated: every bundle once, scores 1-5, a decision, real frame ids."""
    problems: list[str] = []
    ratings: list[Rating] = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = [column for column in RATING_COLUMNS if column not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{path.name}: missing columns {missing}")
        for number, row in enumerate(reader, start=2):
            where = f"{path.name} line {number}"
            scores: dict[str, int] = {}
            for dimension in DIMENSIONS:
                raw = (row.get(dimension) or "").strip()
                if not raw.isdigit() or not 1 <= int(raw) <= 5:
                    problems.append(f"{where}: {dimension} must be 1-5, got {raw!r}")
                else:
                    scores[dimension] = int(raw)
            decision = DECISIONS.get((row.get("decision") or "").strip().lower())
            if decision is None:
                problems.append(f"{where}: decision must be one of {sorted(DECISIONS)}")
            cited = tuple(
                part.strip() for part in (row.get("cited_frames") or "").split(";") if part.strip()
            )
            unknown = [frame for frame in cited if frame not in FRAME_IDS]
            if unknown:
                problems.append(f"{where}: unknown frame ids {unknown}")
            if not (row.get("rater_id") or "").strip():
                problems.append(f"{where}: rater_id is empty")
            if len(scores) == len(DIMENSIONS) and decision is not None:
                ratings.append(
                    Rating(
                        bundle_id=(row.get("bundle_id") or "").strip(),
                        rater_id=(row.get("rater_id") or "").strip(),
                        scores=scores,
                        decision=decision,
                        cited_frames=cited,
                        comments=(row.get("comments") or "").strip(),
                    )
                )
    seen = [rating.bundle_id for rating in ratings]
    if sorted(seen) != sorted(bundle_ids):
        problems.append(
            f"{path.name}: expected exactly one row for each of the {len(bundle_ids)} bundles, "
            f"got {len(seen)} valid rows"
        )
    if len({rating.rater_id for rating in ratings}) > 1:
        problems.append(f"{path.name}: more than one rater_id")
    if problems:
        raise ValueError("; ".join(problems))
    return ratings


def pair_ratings(first: Sequence[Rating], second: Sequence[Rating]) -> list[CalibrationItem]:
    """The two raters' scores per bundle, for ``calibrate_rubric``."""
    if first and second and first[0].rater_id == second[0].rater_id:
        raise ValueError("the two rating files come from the same rater")
    by_bundle = {rating.bundle_id: rating for rating in second}
    return [
        CalibrationItem(
            bundle_id=rating.bundle_id,
            rater_a=dict(rating.scores),
            rater_b=dict(by_bundle[rating.bundle_id].scores),
        )
        for rating in first
    ]


# --- the blinded package -----------------------------------------------------------------------------
RUBRIC: dict[str, tuple[str, dict[int, str]]] = {
    "prompt_adherence": (
        "Does the picture show the scene the request describes?",
        {
            5: "Everything visible matches the request: a straight, dark metal pipe open at both "
            "ends, a small robot with headlights inside it, a bright daylit yard outside, and the "
            "three requested views.",
            4: "It matches, with only minor deviations that do not change what the scene is.",
            3: "Recognisably the requested scene, but one clear requirement is weak or missing "
            "(for example the far opening is not clearly brighter than the inside).",
            2: "Several requirements are missing or wrong.",
            1: "Not the requested scene.",
        },
    ),
    "expected_view_robot_visibility": (
        "In the six frames marked 'robot expected', can you see the robot?",
        {
            5: "The robot is clearly identifiable in all six frames.",
            4: "Identifiable in all six, but hard to make out in one.",
            3: "Identifiable in four or five of the six.",
            2: "Identifiable in one to three of the six.",
            1: "Not identifiable in any of them.",
        },
    ),
    "composition": (
        "Are the views framed and exposed so that each one is readable?",
        {
            5: "All nine frames are well framed and well exposed; each view shows what it is for.",
            4: "Good, with one frame that is slightly off.",
            3: "Usable, but several frames are poorly framed or badly exposed.",
            2: "Most frames are hard to read.",
            1: "The frames are unreadable.",
        },
    ),
    "material_plausibility": (
        "Do the surfaces and the lighting look like what they should be?",
        {
            5: "The pipe reads as metal, the yard as ground, and the light falls on them plausibly.",
            4: "Plausible, with one surface or light effect that looks slightly off.",
            3: "Acceptable but flat or odd in places.",
            2: "Several surfaces or light effects look wrong.",
            1: "The surfaces are unrecognisable or implausible.",
        },
    ),
}
DECISION_HELP = {
    "accept": "I would accept this scene for the request as it stands.",
    "reject": "I would not accept it: something visible is wrong.",
    "unsure": "The images do not let me decide.",
}


def frame_label(frame_id: str) -> str:
    camera, _, time_part = frame_id.partition("@")
    expected = "robot expected" if frame_id in EXPECTED_ROBOT_VISIBLE else "robot not expected"
    return f"{camera} view, t = {time_part.removeprefix('t')} s ({expected})"


def frame_file(frame_id: str) -> str:
    return frame_id.replace("@", "_") + ".png"


def rating_guide_markdown(prompt: str) -> str:
    lines = [
        "# Rating guide",
        "",
        "You will rate twelve scenes. Each scene is shown as nine frames: three cameras (chase, "
        "interior_fixed, exterior_fixed) at three simulated times (0, 10 and 20 seconds). "
        "The scenes were generated for this request:",
        "",
        f"> {prompt}",
        "",
        "Judge only what the images show. Physical measurements (pipe length, clearance, travel "
        "time) are checked by software and cannot be seen in a still image, so do not guess at "
        "them. In frames marked 'robot not expected' the robot may legitimately be absent; do not "
        "lower a score for that.",
        "",
        "Score each of the four dimensions from 1 (worst) to 5 (best), say whether you would accept "
        "the scene, and list the frames that decided your scores (always for a score of 2 or lower).",
        "",
    ]
    for dimension, (question, anchors) in RUBRIC.items():
        lines += [f"## {dimension}", "", question, ""]
        lines += [f"* **{score}** - {anchors[score]}" for score in (5, 4, 3, 2, 1)]
        lines.append("")
    lines += ["## Decision", ""]
    lines += [f"* **{name}** - {text}" for name, text in DECISION_HELP.items()]
    lines += [
        "",
        "Work alone and do not compare notes with the other rater until both files are submitted.",
        "",
    ]
    return "\n".join(lines)


def _grid(bundle_id: str) -> str:
    cells = []
    for frame_id in FRAME_IDS:
        cells.append(
            f'<figure><img loading="lazy" src="bundles/{bundle_id}/{frame_file(frame_id)}" '
            f'alt="{html.escape(frame_label(frame_id))}">'
            f"<figcaption>{html.escape(frame_label(frame_id))}</figcaption></figure>"
        )
    return '<div class="grid">' + "".join(cells) + "</div>"


def _controls(bundle_id: str) -> str:
    parts: list[str] = []
    for dimension in DIMENSIONS:
        radios = "".join(
            f'<label><input type="radio" name="{bundle_id}__{dimension}" value="{score}"> '
            f"{score}</label>"
            for score in range(1, 6)
        )
        parts.append(f'<div class="row"><span class="name">{dimension}</span>{radios}</div>')
    decisions = "".join(
        f'<label title="{html.escape(text)}"><input type="radio" name="{bundle_id}__decision" '
        f'value="{name}"> {name}</label>'
        for name, text in DECISION_HELP.items()
    )
    parts.append(f'<div class="row"><span class="name">decision</span>{decisions}</div>')
    frames = "".join(
        f'<label class="frame"><input type="checkbox" name="{bundle_id}__frames" '
        f'value="{frame_id}"> {html.escape(frame_id)}</label>'
        for frame_id in FRAME_IDS
    )
    parts.append(f'<div class="row"><span class="name">deciding frames</span>{frames}</div>')
    parts.append(
        f'<div class="row"><span class="name">comments</span>'
        f'<textarea name="{bundle_id}__comments" rows="2"></textarea></div>'
    )
    return "".join(parts)


_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Scene rating</title>
<style>
body{font-family:system-ui,sans-serif;margin:0 auto;max-width:1180px;padding:16px;line-height:1.45}
h1,h2{margin:.6em 0 .3em} details{margin:.5em 0} summary{cursor:pointer;font-weight:600}
.prompt{background:#f3f3f3;border-left:4px solid #888;padding:8px 12px}
section{border-top:2px solid #444;margin-top:28px;padding-top:6px}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:6px}
figure{margin:0} img{width:100%;height:auto;display:block;background:#222}
figcaption{font-size:12px;color:#555}
.row{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:6px 0}
.name{min-width:190px;font-weight:600} .frame{font-size:12px} textarea{flex:1;min-width:260px}
#bar{position:sticky;top:0;background:#fff;border-bottom:1px solid #ccc;padding:8px 0;z-index:5}
button{padding:6px 14px;font-size:15px} input[type=text]{padding:4px;font-size:15px}
@media (prefers-color-scheme:dark){body{background:#181818;color:#ddd}.prompt{background:#262626}
#bar{background:#181818}figcaption{color:#aaa}}
</style></head><body>
<h1>Scene rating</h1>
<p class="prompt">__PROMPT__</p>
<details open><summary>How to rate</summary>__GUIDE__</details>
<div id="bar">
  <label>Your rater id: <input type="text" id="rater" placeholder="e.g. rater-1" size="16"></label>
  <span id="progress"></span>
  <button id="download" type="button">Download my ratings (CSV)</button>
</div>
__SECTIONS__
<script>
const BUNDLES = __BUNDLES__;
const DIMENSIONS = __DIMENSIONS__;
const COLUMNS = __COLUMNS__;
const DECISIONS = __DECISIONS__;
const KEY = "scene-rating-" + __KEY__;
function field(name){return Array.from(document.getElementsByName(name));}
function value(name){const hit=field(name).find(e=>e.checked);return hit?hit.value:"";}
function csv(v){v=String(v);return /[",\\n]/.test(v)?'"'+v.replace(/"/g,'""')+'"':v;}
function snapshot(){
  const state={rater:document.getElementById("rater").value,rows:{}};
  for(const b of BUNDLES){
    const row={};
    for(const d of DIMENSIONS)row[d]=value(b+"__"+d);
    row.decision=value(b+"__decision");
    row.frames=field(b+"__frames").filter(e=>e.checked).map(e=>e.value);
    row.comments=field(b+"__comments")[0].value;
    state.rows[b]=row;
  }
  return state;
}
function missing(state){
  return BUNDLES.filter(b=>{const r=state.rows[b];return DIMENSIONS.some(d=>!r[d])||!r.decision;});
}
function refresh(){
  const state=snapshot(),left=missing(state);
  document.getElementById("progress").textContent=(BUNDLES.length-left.length)+" of "+BUNDLES.length+" rated";
  try{localStorage.setItem(KEY,JSON.stringify(state));}catch(e){}
}
function restore(){
  let state=null;
  try{state=JSON.parse(localStorage.getItem(KEY)||"null");}catch(e){}
  if(!state)return;
  document.getElementById("rater").value=state.rater||"";
  for(const b of BUNDLES){
    const r=state.rows[b];if(!r)continue;
    for(const d of DIMENSIONS)field(b+"__"+d).forEach(e=>{e.checked=e.value===r[d];});
    field(b+"__decision").forEach(e=>{e.checked=e.value===r.decision;});
    field(b+"__frames").forEach(e=>{e.checked=(r.frames||[]).includes(e.value);});
    field(b+"__comments")[0].value=r.comments||"";
  }
}
document.addEventListener("change",refresh);
document.addEventListener("input",refresh);
document.getElementById("download").addEventListener("click",()=>{
  const state=snapshot(),rater=state.rater.trim(),left=missing(state);
  if(!rater){alert("Enter your rater id first.");return;}
  if(left.length){alert("Please finish: "+left.join(", "));return;}
  const lines=[COLUMNS.join(",")];
  for(const b of BUNDLES){
    const r=state.rows[b];
    lines.push([b,rater,...DIMENSIONS.map(d=>r[d]),r.decision,r.frames.join(";"),r.comments].map(csv).join(","));
  }
  const blob=new Blob([lines.join("\\n")+"\\n"],{type:"text/csv"});
  const link=document.createElement("a");
  link.href=URL.createObjectURL(blob);link.download="ratings-"+rater.replace(/[^A-Za-z0-9_-]/g,"_")+".csv";
  document.body.appendChild(link);link.click();link.remove();
});
restore();refresh();
</script></body></html>
"""


def _guide_html() -> str:
    parts = [
        "<p>Each scene is nine frames: three cameras at three simulated times. Judge only what "
        "the images show. In frames marked <em>robot not expected</em> the robot may legitimately "
        "be absent. Score each dimension from 1 (worst) to 5 (best), choose a decision, and tick "
        "the frames that decided your scores (always for a score of 2 or lower). Work alone.</p>"
    ]
    for dimension, (question, anchors) in RUBRIC.items():
        items = "".join(
            f"<li><b>{score}</b> - {html.escape(anchors[score])}</li>" for score in (5, 4, 3, 2, 1)
        )
        parts.append(f"<h3>{dimension}</h3><p>{html.escape(question)}</p><ul>{items}</ul>")
    items = "".join(
        f"<li><b>{name}</b> - {html.escape(text)}</li>" for name, text in DECISION_HELP.items()
    )
    parts.append(f"<h3>decision</h3><ul>{items}</ul>")
    return "".join(parts)


def render_rating_page(bundle_order: Sequence[str], prompt: str, package_key: str) -> str:
    sections = "".join(
        f'<section id="{bundle}"><h2>{bundle}</h2>{_grid(bundle)}{_controls(bundle)}</section>'
        for bundle in bundle_order
    )
    replacements = {
        "__PROMPT__": html.escape(prompt),
        "__GUIDE__": _guide_html(),
        "__SECTIONS__": sections,
        "__BUNDLES__": json.dumps(list(bundle_order)),
        "__DIMENSIONS__": json.dumps(list(DIMENSIONS)),
        "__COLUMNS__": json.dumps(list(RATING_COLUMNS)),
        "__DECISIONS__": json.dumps(sorted(DECISIONS)),
        "__KEY__": json.dumps(package_key),
    }
    page = _PAGE
    for token, text in replacements.items():
        page = page.replace(token, text)
    return page


def write_rating_package(
    root: Path,
    package_dir: Path,
    key_path: Path,
    *,
    scenes: Sequence[CalibrationScene],
    reader: ArtifactReader,
    prompt: str,
) -> dict[str, Any]:
    """Blinded images, the rating page, a CSV template and a guide for the raters, plus the key."""
    captured = read_captures(root)
    absent = [
        scene.scene_id
        for scene in scenes
        if not (captured.get(scene.scene_id) or {}).get("manifest_sha256")
    ]
    if absent:
        raise ValueError(f"these scenes have no capture yet: {absent}")
    if package_dir.exists() and any(package_dir.iterdir()):
        raise FileExistsError(f"{package_dir} is not empty; a package is never overwritten")
    mapping = blinded_ids(scenes)
    order = sorted(mapping.values())
    by_blinded = {mapping[scene.scene_id]: scene for scene in scenes}
    key_entries: list[dict[str, Any]] = []
    for bundle_id in order:
        scene = by_blinded[bundle_id]
        manifest = load_manifest(root, scene.scene_id)
        folder = package_dir / "bundles" / bundle_id
        folder.mkdir(parents=True, exist_ok=True)
        for frame in verified_frames(manifest, reader):
            (folder / frame_file(frame.frame_id)).write_bytes(frame.rgb_png)
        key_entries.append(
            {
                "bundle_id": bundle_id,
                "scene_id": scene.scene_id,
                "class": scene.klass,
                "description": scene.description,
                "spec_sha256": captured[scene.scene_id]["spec_sha256"],
                "manifest_sha256": manifest.sha256(),
                "simulated": bool(manifest.hardware_profile.simulated),
            }
        )
    # The page saves a rater's progress in the browser under this key; deriving it from the evidence
    # keeps a rebuilt package (other captures, same bundle ids) from restoring an old package's answers.
    package_key = hashlib.sha256(
        "|".join(
            f"{entry['bundle_id']}:{entry['manifest_sha256']}" for entry in key_entries
        ).encode()
    ).hexdigest()[:16]
    (package_dir / "index.html").write_text(
        render_rating_page(order, prompt, package_key), encoding="utf-8", newline="\n"
    )
    (package_dir / "RATING_GUIDE.md").write_text(
        rating_guide_markdown(prompt), encoding="utf-8", newline="\n"
    )
    with (package_dir / "ratings-template.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(RATING_COLUMNS)
        for bundle_id in order:
            writer.writerow([bundle_id, "", *([""] * (len(RATING_COLUMNS) - 2))])
    (package_dir / "README.txt").write_text(
        "Open index.html in a browser, read the guide at the top, rate all twelve scenes and press\n"
        "'Download my ratings (CSV)'. Send the downloaded file back. If you prefer, fill\n"
        "ratings-template.csv by hand following RATING_GUIDE.md (decision is accept, reject or\n"
        "unsure; cited_frames are separated by semicolons, for example chase@t0;exterior_fixed@t20).\n"
        "Please work alone and do not compare notes before both files are submitted.\n",
        encoding="utf-8",
        newline="\n",
    )
    key_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "note": "the answer key: never give this file to a rater before both have submitted",
                "blinding": f"sha256('{BLINDING_SEED}:<scene_id>') order",
                "bundles": key_entries,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return {"package": str(package_dir), "key": str(key_path), "bundles": order}
