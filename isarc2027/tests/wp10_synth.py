"""Synthetic WP10 expert-data inputs for the A39 tests (no real expert answer, key or eval_v4 output is read).

* ``synthetic_key``: a key_sealed.json made by main's sampler (``study.wp10.sample_pages.sample``) from synthetic
  renders and verdicts rows: 4 P and 3 N disagreement runs (so P has one over the cap), two regular site runs per
  hazard stratum (the water stratum's first one by hash cannot be rendered, so it is skipped), one ``not_evaluable``
  and one ``no_recorded_execution`` run.  10 pages: 6 disagreement, 3 regular, 1 repeat.
* ``write_eval_parts``: the WP10 eval_v4 folder layout (``RUNS.SHA256SUMS`` plus the parts ``site/`` and ``stage31/``,
  each with ``run_manifest.json`` and ``runs/<run_id>__<role>__<index>.json``); each run has a ``gen0`` and a
  ``selected`` file and the sealed sha256 is the selected one's.
* ``responses_csv``: a response CSV with the form snapshot's 62 headers, en_GB naive timestamps in ``NAIVE_TZ`` (a zone
  with the same DST rules as the response sheet's; the real zone is the importer's ``--naive-tz`` argument) and one
  respondent per exclusion rule (X5, X1, X3, X4, X2) plus the two flagged-but-kept cases.
* ``coding_sheets``: coder A's and coder D's sheets (``row,box,codes``) over every non-empty text box.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path

from analysis import wp10
from study.wp10 import sample_pages as sp

SAMPLER_COMMIT = "cab8bf7fedd7c08686dec1484a061a2fbe07833f"
VERDICTS_SHA = "bec87431c04fce0bac471aa8c5ecc42dc8509843f071f04840da9653a0c8ea34"  # the pinned verdicts file
NAIVE_FORMAT = "%d/%m/%Y %H:%M:%S"  # en_GB, the response sheet's locale (PM)
NAIVE_TZ = "Australia/Melbourne"  # synthetic stamps only: a DST zone with the response sheet's DST rules (A42)
# the PM's list of the real key_sealed v2's top-level keys
SEALED_TOP_KEYS = (
    "block_conflicts", "candidates", "counts", "created", "distinct_scenes", "eval_v4_runs", "fewer_than_9_scenes",
    "no_execution_evidence", "not_evaluable", "ordered_lists", "ordering", "over_cap", "pages", "pages_M",
    "registration_sha256", "renders_sha256", "sampler_commit", "seed", "skipped", "verdicts_sha256",
    "wp1_parent_verify_v3_source",
)


REPO = Path(__file__).resolve().parents[1]


def _real_ids() -> dict[str, str]:
    """A39b: the 7 synthetic disagreement runs carry run ids of real source (a) runs of table V (review_v1.json
    ``wp3_old_runs``), so that Table 3 after adjudication (C4) can join them: p0-p3 eval_v4 fail and verify_v3 pass,
    n0-n2 eval_v4 pass.  Only the ids (and the records' task_id) are real; every verdict, page and answer is synthetic."""
    clean = json.loads((REPO / "data/derived/review_v1.json").read_text(encoding="utf-8"))[
        "wp3_old_runs"]["false_alarms"]["clean_runs"]
    fail = sorted(r["run_id"] for r in clean if r["eval_v4"] == "fail" and r["verify_v3"] == "pass")
    ok = sorted(r["run_id"] for r in clean if r["eval_v4"] == "pass")
    return {**{f"p{i}": fail[i] for i in range(4)}, **{f"n{i}": ok[i] for i in range(3)}}


REAL_ID = _real_ids()
NAME_OF = {v: k for k, v in REAL_ID.items()}


def _record_task(run_id: str) -> str | None:
    for m in ("stage31", "site"):
        path = REPO / "data" / m / "records" / f"{run_id}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))["task_id"]
    return None


def name_of(run_id: str) -> str:
    """The synthetic name (p0, n2, rp1, ...) of a run id."""
    return NAME_OF.get(run_id, run_id)


def _h(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def eval_doc(run_id: str, role: str) -> bytes:
    """A synthetic eval_v4 per-run JSON with the R165-1 fields ``layers.scene`` and ``layers.safety``."""
    name = name_of(run_id)
    scene = "fail" if name.startswith("p") and name[-1] in "02" else "pass"
    safety = "fail" if name.startswith(("p1", "n0")) else ("n/a" if name.startswith("rw") else "pass")
    doc = {"eval_v4_version": "1.0.0", "run_id": run_id, "execution": {"role": role, "index": 0},
           "layers": {"scene": scene, "execution": "pass", "safety": safety}, "synthetic": True}
    return json.dumps(doc, sort_keys=True).encode("utf-8")


def _order_hash(run_id: str) -> str:
    return _h(f"{sp.SEED}:{run_id}")


def _rows() -> list[dict]:
    seeds = iter(range(1, 10_000))
    rows: list[dict] = []

    def add(name, *, verify, overall, family="edge", task="i27-s2-w1", render="ok", layer=None):
        run_id = REAL_ID.get(name, name)
        task = _record_task(run_id) or task
        distances = {k: None for k in sp.HAZARD_ORDER}
        distances[family] = 2.5
        no_exec = overall == "no_recorded_execution"
        excluded = overall in sp.EXCLUDED_OVERALL
        rows.append({
            "run_id": run_id, "task_id": task, "run_seed": next(seeds), "population": "old_run",
            "execution_role": None if no_exec else "selected",
            "anchor_rule": None if no_exec else "closest", "t_star_s": None if no_exec else 10.0,
            "episode_start_s": None if no_exec else 0.0, "episode_end_s": None if no_exec else 20.0,
            "hazard_distances_m": None if no_exec else distances, "render_status": None if no_exec else render,
            "render_sha256": None if no_exec or render != "ok"
            else {k: _h(f"{run_id}:{k}") for k in ("image_a", "image_b", "image_c", "clip")},
            "verify_v3_verdict": None if excluded else verify, "eval_v4_overall": overall,
            "eval_v4_json_sha256": None if no_exec else hashlib.sha256(eval_doc(run_id, "selected")).hexdigest(),
            "eval_v4_disagreement_layer": None if excluded else layer, "telemetry_behaviour_label": None,
        })

    for i in range(4):  # P: verify_v3 pass, eval_v4 not (one infeasible_for_robot)
        add(f"p{i}", verify="pass", overall="infeasible_for_robot" if i == 3 else "fail", task=f"s31-c{5 + i}",
            layer=["execution"])
    for i in range(3):  # N: verify_v3 fail, eval_v4 pass
        add(f"n{i}", verify="fail", overall="pass", task="i27-s8-w1", family="people_vehicle", layer=["safety"])
    for fam, tag in (("people_vehicle", "rp"), ("edge", "re")):
        for i in range(2):
            add(f"{tag}{i}", verify="pass", overall="pass", family=fam, task=f"i27-s{i + 2}-w1")
    # water: the first by order hash cannot be rendered (skipped, 3.5), the second is taken
    a, b = sorted(("rw0", "rw1"), key=_order_hash)
    add(a, verify="pass", overall="pass", family="water", task="i27-s5-w2", render="render_failed")
    add(b, verify="pass", overall="pass", family="water", task="i27-s5-w3")
    add("x-ne", verify=None, overall="not_evaluable", task="s31-c2")
    add("x-nx", verify=None, overall="no_recorded_execution", task="s31-c3")
    return rows


def renders_doc() -> dict:
    """The synthetic renders file (the sampler's input, with task_id and population per run)."""
    return {"schema": sp.RENDERS_SCHEMA, "rows": [{k: r[k] for k in sp.RENDERS_ROW_KEYS} for r in _rows()]}


def renders_bytes() -> bytes:
    return sp.dumps(renders_doc()).encode("utf-8")


def synthetic_key(eval_dir: Path | str = "/synthetic/eval_v4/wp10/v1.0") -> dict:
    rows = _rows()
    renders = renders_doc()
    verdicts = {"schema": sp.VERDICTS_SCHEMA, "wp1_parent_verify_v3_source": None, "eval_v4_json_dir": str(eval_dir),
                "rows": [{k: r[k] for k in sp.VERDICTS_ROW_KEYS} for r in rows]}
    table = sp.join(sp.parse_renders(renders), sp.parse_verdicts(verdicts), check_population=False)
    _pages, sealed = sp.sample(table, renders_sha256=hashlib.sha256(renders_bytes()).hexdigest(),
                               verdicts_sha256=VERDICTS_SHA,
                               registration_sha256=wp10.REGISTRATION_SHA256, sampler_commit=SAMPLER_COMMIT,
                               created="Wed Nov 18 23:32:22 AEDT 2026 (SYNTHETIC)")
    assert tuple(sorted(sealed)) == SEALED_TOP_KEYS
    return sealed


def key_bytes(sealed: dict) -> bytes:
    return sp.dumps(sealed).encode("utf-8")


def write_eval_parts(root: Path, sealed: dict) -> Path:
    """The WP10 eval_v4 folder layout under ``root``; returns ``root``."""
    sums = []
    for part in ("site", "stage31"):
        files = []
        (root / part / "runs").mkdir(parents=True, exist_ok=True)
        for run_id in sorted(sealed["eval_v4_runs"]["json_sha256"]):
            site = name_of(run_id).startswith(("r", "n"))
            if part == "site" and not site or part == "stage31" and site:
                continue
            for role in ("gen0", "selected"):
                name = f"{run_id}__{role}__0.json"
                data = eval_doc(run_id, role)
                (root / part / "runs" / name).write_bytes(data)
                sha = hashlib.sha256(data).hexdigest()
                files.append({"file": f"runs/{name}", "sha256": sha})
                sums.append(f"{sha}  ./{part}/runs/{name}")
        manifest = {"eval_v4_version": "1.0.0", "eval_v4_source_sha256": "f" * 64, "files": files,
                    "unscored_records": []}
        (root / part / "run_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    (root / "RUNS.SHA256SUMS").write_text("\n".join(sorted(sums, key=lambda s: s[66:])) + "\n", encoding="utf-8")
    return root


def write_renders_delivery(root: Path) -> dict[str, Path]:
    """The delivered-renders inputs of the import (A39b): the renders file, a render request (people_vehicle runs
    list the person body ``pedestrian``; ``rp1`` lists two, one of them not ringed: undetermined), one frames.json per
    rendered run (gear on the i27-s5 runs; on ``n2`` the pedestrian is not ringed) and the r7 sha list."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "wp10_renders.json").write_bytes(renders_bytes())
    entries, shas = [], ["run_id,file,v1_sha256,delivered_sha256"]
    for r in _rows():
        if r["execution_role"] is None or r["render_status"] != "ok":
            continue
        rid = r["run_id"]
        pv = r["hazard_distances_m"]["people_vehicle"] is not None
        persons = (["pedestrian", "parked_van"] if name_of(rid) == "rp1" else ["pedestrian"]) if pv else None
        entries.append({"run_id": rid, "task_id": r["task_id"],
                        "diagnostics": {"people_vehicle": {"persons": persons, "robot": "car"}} if pv else {}})
        actors = ["car"] + (["pedestrian"] if pv and name_of(rid) != "n2" else [])
        frames = {"run_id": rid, "schema_version": "video-wp10-frames/v1",
                  "redress_layers": {"gear_humanoid": 2 if r["task_id"].startswith("i27-s5") else 0},
                  "screen_marks": {"actors": [{"body_id": a} for a in actors],
                                   "frames": [{"file": "top_tstar.png", "marks": [{"body_id": a} for a in actors]}]}}
        data = json.dumps(frames, sort_keys=True).encode("utf-8")
        (root / "frames" / rid).mkdir(parents=True, exist_ok=True)
        (root / "frames" / rid / "frames.json").write_bytes(data)
        shas.append(f"{rid},frames.json,{'0' * 64},{hashlib.sha256(data).hexdigest()}")
    (root / "request.json").write_text(json.dumps({"entries": entries}, indent=1), encoding="utf-8")
    (root / "r7-sha-list.csv").write_text("\n".join(shas) + "\n", encoding="utf-8")
    return {"--renders": root / "wp10_renders.json", "--render-request": root / "request.json",
            "--frames-dir": root / "frames", "--r7-sha-list": root / "r7-sha-list.csv"}


SNAPSHOT_FIXTURE = REPO / "tests" / "fixtures" / "wp10_snapshot_placeholder10.json"


def snapshot_text() -> str:
    """The form snapshot as the builder writes it (placeholder build, 10 scene pages): the pinned 289d4706...

    A42: read from a committed copy of the builder's bytes, so this module (and the WP10 analysis tests) ship in the
    anonymous export without the form builder; ``tests/test_wp10_form.py`` checks the copy equals the build."""
    return SNAPSHOT_FIXTURE.read_bytes().decode("utf-8")


# ------------------------------------------------------------------------------------------------- responses

Y, N, C = wp10.YES, wp10.NO, wp10.CANT_TELL
BG = {"B2": "2–10", "B3": "Safety trainer", "B5": "Occasionally", "B7": "No"}
TH = {"T1": "Up to 10 km/h", "T3": "About 1 s", "T4": "About 15 m", "T9": "3.1–4 m", "T10": "Its feet or wheels"}


def _pattern(i: int, k: int) -> tuple[str, str, str, str]:
    """Respondent pattern i's answers on page k (distinct across i; mixed Yes / No / Can't tell)."""
    q1 = Y if (k + i) % 4 else C
    q2 = N if (k * (i + 1)) % 3 == 0 else Y
    q3 = Y if (k + 2 * i) % 3 else N
    adj = Y if (k * 7 + i) % 5 < 3 else (N if i % 2 else C)
    return (q1, q2, q3, adj)


def respondents(sealed: dict) -> list[dict]:
    """One dict per CSV data row: stamp (en_GB naive, in NAIVE_TZ), scene {page: answers}, bg, th, f1, comments, f2."""
    pages = sealed["pages"]
    rep = next(p for p in pages if p["kind"] == "repeat")
    orig = rep["repeat_of"]

    def scene(i, *, flips=0):
        out = {p["page_no"]: _pattern(i, p["page_no"]) for p in pages}
        a = list(out[orig])
        a = [Y if v == C else v for v in a]  # every pair comparable
        out[orig] = tuple(a)
        b = list(a)
        for j in range(flips):
            b[j] = N if b[j] == Y else Y
        out[rep["page_no"]] = tuple(b)
        return out

    every = {p["page_no"]: (Y, Y, Y, Y) for p in pages}
    cant = {p["page_no"]: (C, C, C, C) for p in pages}
    base = dict(bg=BG, th=TH, f1=Y, comments={}, f2="")
    r = [
        dict(base, stamp="24/11/2026 10:00:00", scene=scene(1), comments={1: "SYNTHETIC the light looks wrong"},
             f2="SYNTHETIC useful for toolbox talks"),
        dict(base, stamp="24/11/2026 12:00:00", scene=scene(2), th=dict(TH, T1="Up to 5 km/h", T9="2.5–3.1 m"),
             comments={2: "SYNTHETIC truck too close", 3: "SYNTHETIC ok"}),
        dict(base, stamp="25/11/2026 09:00:00", scene=scene(3), bg=dict(BG, B2="Prefer not to say"),
             th=dict(TH, T3="About 1.5 s", T10="The nearest part of the robot, including any arm or tool"), f1=N),
        dict(base, stamp="25/11/2026 15:00:00", scene=every, th=dict(TH, T4="About 20 m or more", T9="Not sure")),
        dict(base, stamp="26/11/2026 08:30:00", scene=scene(5, flips=1), bg=dict(BG, B5="Yes, regularly"),
             comments={4: "SYNTHETIC worker hidden"}),
        # X1: the first respondent again 10 minutes later, identical choice answers (text may differ)
        dict(base, stamp="24/11/2026 10:10:00", scene=scene(1), comments={1: "SYNTHETIC resubmitted"}),
        dict(base, stamp="27/11/2026 09:00:00", scene=scene(7), bg=dict(BG, B2="None", B3="Other")),  # X3
        dict(base, stamp="27/11/2026 12:00:00", scene=cant),  # X4
        dict(base, stamp="28/11/2026 10:00:00", scene=scene(9, flips=2)),  # X2
        # the X5 cutoff 2026-12-01T22:59:59+11:00 (NAIVE_TZ's offset that day; test_wp10_expert asserts it): inside ...
        dict(base, stamp="01/12/2026 22:59:59", scene=scene(10), th=dict(TH, T1="Up to 20 km/h"), f1=C,
             f2="SYNTHETIC last minute"),
        # ... and this one is late (X5)
        dict(base, stamp="01/12/2026 23:00:00", scene=scene(11)),
    ]
    return r


def responses_rows(sealed: dict, people: list[dict] | None = None, header: list[str] | None = None) -> list[list[str]]:
    people = respondents(sealed) if people is None else people
    if header is None:
        header = [c["header"] for c in json.loads(snapshot_text())["columns"]]
    n = sealed["pages_M"]
    out = [header]
    for p in people:
        cells = {"Timestamp": p["stamp"], **p["bg"], **p["th"], "F1": p["f1"], "F2": p["f2"]}
        for k in range(1, n + 1):
            for item, v in zip(wp10.SCENE_ITEMS, p["scene"][k]):
                cells[f"{item}@{k}"] = v
            cells[f"C{k}"] = p["comments"].get(k, "")
        out.append([cells[cid] for cid, _h in wp10.expected_columns(n)])
    return out


def to_csv(rows: list[list[str]]) -> bytes:
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\r\n").writerows(rows)
    return buf.getvalue().encode("utf-8")


def coding_sheets(sealed: dict, people: list[dict] | None = None) -> tuple[bytes, bytes]:
    """(A's sheet, D's sheet) covering every non-empty text box; D differs from A on a few codes."""
    people = respondents(sealed) if people is None else people
    a_rows, d_rows = [["row", "box", "codes"]], [["row", "box", "codes"]]
    choices = ("REAL;VIS", "HAZ", "PHYS;OTHER", "BEH", "TRAIN", "ID;HAZ")
    j = 0
    for r, p in enumerate(people, start=1):
        boxes = [f"C{k}" for k, t in sorted(p["comments"].items()) if t.strip()]
        boxes += ["F2"] if p["f2"].strip() else []
        for box in boxes:
            a = choices[j % len(choices)]
            d = a if j % 3 else (a.split(";")[0] + ";DEP")
            a_rows.append([str(r), box, a])
            d_rows.append([str(r), box, d])
            j += 1
    return to_csv(a_rows), to_csv(d_rows)
