"""The T11 calibration set: scenes, captures, the blinded rating package and the critic comparison.

Everything runs against the simulated executor, so these tests establish the plumbing, the blinding and
the arithmetic; the real captures and the human ratings are separate evidence.
"""

from __future__ import annotations

import csv
import json
import re
import uuid
from pathlib import Path
from typing import Any

import pytest

from scenelab import cli
from scenelab.agents.vision import VisionCritic
from scenelab.contracts.agents import AgentRole
from scenelab.eval.calibration import (
    DIMENSIONS,
    RATING_COLUMNS,
    blinded_ids,
    capture_suite,
    load_calibration_suite,
    load_ratings,
    pair_ratings,
    read_captures,
    scene_spec,
    write_rating_package,
)
from scenelab.eval.calibration_report import (
    SceneAssessment,
    assess_captures,
    build_report,
    compare_v,
)
from scenelab.eval.pipeline_support import scene_fixture_prompt
from scenelab.orchestration.pipeline import simulated_executor
from scenelab.policy import load_policy
from scenelab.storage.artifacts import LocalArtifactStore, StoreReader
from tests.fakes.models import FakeModelPort


@pytest.fixture(scope="module")
def captured(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """All twelve scenes captured once on the simulated executor (shared, read-only)."""
    root = tmp_path_factory.mktemp("calibration")
    capture_suite(
        simulated_executor,
        load_calibration_suite(),
        store=LocalArtifactStore(root / "store"),
        root=root,
    )
    return root


def test_the_suite_is_balanced_valid_and_every_scene_is_distinct():
    scenes = load_calibration_suite()
    assert len(scenes) == 12
    assert sorted({scene.klass for scene in scenes}) == ["camera_exposure", "lighting", "reference"]
    assert len({scene_spec(scene).sha256() for scene in scenes}) == 12
    assert scenes[0].scene_id == "ref-a" and scenes[0].patches == ()


def test_a_malformed_suite_is_refused_with_every_problem_named(tmp_path):
    suite = tmp_path / "suite.jsonl"
    lines = Path("benchmarks/vision_calibration.jsonl").read_text(encoding="utf-8").splitlines()
    suite.write_text("\n".join([*lines[:-1], lines[0]]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not unique"):
        load_calibration_suite(suite)
    suite.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="camera_exposure"):
        load_calibration_suite(suite)


def test_blinded_ids_are_stable_complete_and_not_grouped_by_class():
    scenes = load_calibration_suite()
    mapping = blinded_ids(scenes)
    assert mapping == blinded_ids(list(reversed(scenes))), "the order does not depend on file order"
    assert sorted(mapping.values()) == [f"cal-{n:02d}" for n in range(1, 13)]
    by_class = {scene.scene_id: scene.klass for scene in scenes}
    first_four = {by_class[scene] for scene, bundle in mapping.items() if bundle <= "cal-04"}
    assert len(first_four) > 1, "the first bundles must not all come from one class"


def test_every_scene_is_captured_with_a_manifest_and_resumes_without_recapturing(captured):
    records = read_captures(captured)
    assert len(records) == 12 and all(r["manifest_sha256"] for r in records.values())
    assert all(r["simulated"] for r in records.values())
    again = capture_suite(
        lambda *a, **k: pytest.fail("a captured scene was captured again"),
        load_calibration_suite(),
        store=LocalArtifactStore(captured / "store"),
        root=captured,
    )
    assert again == records


def test_a_failing_capture_is_recorded_not_raised(tmp_path):
    from scenelab.contracts.errors import ErrorCode, SceneLabError

    def broken(*args: Any, **kwargs: Any) -> Any:
        raise SceneLabError("the editor crashed", code=ErrorCode.UNITY_IMPORT_ERROR)

    scenes = load_calibration_suite()[:1]
    records = capture_suite(
        broken, scenes, store=LocalArtifactStore(tmp_path / "store"), root=tmp_path
    )
    record = records[scenes[0].scene_id]
    assert record["manifest_sha256"] is None and "editor crashed" in record["error"]


def test_a_retried_capture_keeps_the_failed_attempt_and_starts_clean(tmp_path):
    from scenelab.contracts.errors import ErrorCode, SceneLabError

    scene = load_calibration_suite()[:1]
    store = LocalArtifactStore(tmp_path / "store")

    def crashes_midway(job: Any, spec: Any, episode: Any, out_dir: Path, **kwargs: Any) -> Any:
        out_dir.mkdir(parents=True)
        (out_dir / "partial.log").write_text("half a capture", encoding="utf-8")
        raise SceneLabError("the editor crashed", code=ErrorCode.UNITY_IMPORT_ERROR)

    first = capture_suite(crashes_midway, scene, store=store, root=tmp_path)
    assert first[scene[0].scene_id]["manifest_sha256"] is None
    second = capture_suite(simulated_executor, scene, store=store, root=tmp_path)
    assert second[scene[0].scene_id]["manifest_sha256"], "the retry captured the scene"
    names = sorted(p.name for p in (tmp_path / "captures").iterdir())
    assert scene[0].scene_id in names and any("-attempt-" in name for name in names)


def _all_text(package: Path) -> str:
    return "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted(package.rglob("*"))
        if path.suffix in {".html", ".md", ".csv", ".txt"}
    )


def test_the_rating_package_is_blinded_complete_and_never_overwritten(captured, tmp_path):
    scenes = load_calibration_suite()
    reader = StoreReader(LocalArtifactStore(captured / "store"))
    package, key = tmp_path / "package", tmp_path / "answer-key.json"
    summary = write_rating_package(
        captured, package, key, scenes=scenes, reader=reader, prompt=scene_fixture_prompt()
    )
    assert summary["bundles"] == [f"cal-{n:02d}" for n in range(1, 13)]
    for bundle in summary["bundles"]:
        pngs = sorted(p.name for p in (package / "bundles" / bundle).glob("*.png"))
        assert len(pngs) == 9 and "chase_t0.png" in pngs and "exterior_fixed_t20.png" in pngs
    visible = _all_text(package) + " ".join(p.name for p in package.rglob("*"))
    # Words such as "lighting" legitimately occur in the rubric, so the check is for the identifiers
    # and descriptions that only the answer key knows.
    leaked = [
        token
        for token in (
            "camera_exposure",
            *(scene.scene_id for scene in scenes),
            *(scene.description for scene in scenes),
        )
        if token in visible
    ]
    assert leaked == [], f"the package gives the answer away: {leaked}"
    assert "ratings-template.csv" in {p.name for p in package.iterdir()}
    answers = json.loads(key.read_text(encoding="utf-8"))["bundles"]
    assert len(answers) == 12 and {a["class"] for a in answers} == {
        "reference",
        "lighting",
        "camera_exposure",
    }
    with pytest.raises(FileExistsError):
        write_rating_package(
            captured, package, key, scenes=scenes, reader=reader, prompt=scene_fixture_prompt()
        )


def test_the_rating_page_embeds_the_rubric_and_a_csv_download(captured, tmp_path):
    scenes = load_calibration_suite()
    reader = StoreReader(LocalArtifactStore(captured / "store"))
    write_rating_package(
        captured,
        tmp_path / "p",
        tmp_path / "k.json",
        scenes=scenes,
        reader=reader,
        prompt=scene_fixture_prompt(),
    )
    page = (tmp_path / "p" / "index.html").read_text(encoding="utf-8")
    for dimension in DIMENSIONS:
        assert dimension in page
    assert "Download my ratings (CSV)" in page and "rater id" in page
    assert page.count("<section") == 12 and page.count("<img") == 12 * 9
    # the CSV header the page produces is the one the loader reads
    assert json.dumps(list(RATING_COLUMNS)) in page


def test_a_rebuilt_package_does_not_restore_the_answers_saved_for_another(captured, tmp_path):
    """The page saves progress under a key; other captures must give another key."""
    scenes = load_calibration_suite()

    def page_key(root: Path, target: Path) -> str:
        reader = StoreReader(LocalArtifactStore(root / "store"))
        write_rating_package(
            root,
            target,
            target.with_suffix(".key.json"),
            scenes=scenes,
            reader=reader,
            prompt=scene_fixture_prompt(),
        )
        page = (target / "index.html").read_text(encoding="utf-8")
        match = re.search(r'const KEY = "scene-rating-" \+ "([0-9a-f]+)"', page)
        assert match is not None
        return match.group(1)

    again = tmp_path / "again"
    capture_suite(simulated_executor, scenes, store=LocalArtifactStore(again / "store"), root=again)
    first = page_key(captured, tmp_path / "one")
    assert first == page_key(captured, tmp_path / "one-again")
    assert first != page_key(again, tmp_path / "two"), "other captures, other key"


def _write_ratings(path: Path, rater: str, bundles: list[str], score: int = 4) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(RATING_COLUMNS)
        for bundle in bundles:
            writer.writerow(
                [bundle, rater, *([score] * len(DIMENSIONS)), "accept", "chase@t0;chase@t10", ""]
            )


def test_ratings_are_validated_and_paired(tmp_path):
    bundles = [f"cal-{n:02d}" for n in range(1, 13)]
    first, second = tmp_path / "a.csv", tmp_path / "b.csv"
    _write_ratings(first, "rater-1", bundles, 4)
    _write_ratings(second, "rater-2", bundles, 3)
    one, two = load_ratings(first, bundles), load_ratings(second, bundles)
    items = pair_ratings(one, two)
    assert (
        len(items) == 12
        and items[0].rater_a["composition"] == 4
        and items[0].rater_b["composition"] == 3
    )
    with pytest.raises(ValueError, match="same rater"):
        pair_ratings(one, one)


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda row: row.__setitem__(2, "6"), "must be 1-5"),
        (lambda row: row.__setitem__(6, "maybe"), "decision must be"),
        (lambda row: row.__setitem__(7, "chase@t99"), "unknown frame ids"),
        (lambda row: row.__setitem__(1, ""), "rater_id is empty"),
    ],
)
def test_bad_rating_rows_are_refused(tmp_path, mutate, message):
    bundles = [f"cal-{n:02d}" for n in range(1, 13)]
    path = tmp_path / "bad.csv"
    _write_ratings(path, "rater-1", bundles)
    rows = list(csv.reader(path.open(encoding="utf-8")))
    mutate(rows[1])
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle, lineterminator="\n").writerows(rows)
    with pytest.raises(ValueError, match=message):
        load_ratings(path, bundles)


def test_comments_may_contain_quotes_commas_and_newlines(tmp_path):
    """The rating page quotes a comment like this, and the loader must read it back whole."""
    bundles = [f"cal-{n:02d}" for n in range(1, 13)]
    path = tmp_path / "quoted.csv"
    _write_ratings(path, "rater-1", bundles)
    rows = list(csv.reader(path.open(encoding="utf-8")))
    rows[1][8] = 'a "quoted", comma\nnewline'
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle, lineterminator="\n").writerows(rows)
    ratings = load_ratings(path, bundles)
    assert ratings[0].comments == 'a "quoted", comma\nnewline'
    assert len(ratings) == 12 and ratings[0].cited_frames == ("chase@t0", "chase@t10")


def test_a_rating_file_missing_a_bundle_is_refused(tmp_path):
    bundles = [f"cal-{n:02d}" for n in range(1, 13)]
    path = tmp_path / "short.csv"
    _write_ratings(path, "rater-1", bundles[:-1])
    with pytest.raises(ValueError, match="exactly one row"):
        load_ratings(path, bundles)


def _vision_with_caveat(payload: dict[str, Any], context: Any) -> dict[str, Any]:
    del context
    return {
        "candidate_id": str(uuid.uuid4()),
        "evidence_manifest_sha256": payload["input"]["manifest_sha256"],
        "findings": [],
        "scores": {"prompt_adherence": 5, "expected_view_robot_visibility": 5, "composition": 4},
        "evidence_sufficiency": "medium",
        "decision": "pass",
        "uncertainties": ["could not tell whether the dark mark is the robot or a shadow"],
        "recommended_mutations": [],
    }


def test_amendment_two_ignores_only_the_critics_own_caveats(captured):
    """The same assessment abstains under the interim rule and passes once its caveats are only recorded."""
    scenes = [scene for scene in load_calibration_suite() if scene.scene_id == "ref-a"]
    model = FakeModelPort()
    model.always(AgentRole.VISION_CRITIC, _vision_with_caveat)
    reader = StoreReader(LocalArtifactStore(captured / "store"))
    [item] = assess_captures(
        VisionCritic(model),
        captured,
        scenes,
        reader=reader,
        prompt=scene_fixture_prompt(),
        run_id=uuid.uuid4(),
        policy_version=load_policy().policy_version,
    )
    assert item.error is None and item.uncertainties
    assert item.v_interim == "abstain" and item.v_amendment_2 == "pass"


def test_the_cli_runs_capture_package_and_calibrate_offline(tmp_path):
    out = tmp_path / "cal"
    assert cli.main(["capture-calibration", "--out", str(out)]) == 0
    assert cli.main(["rating-package", "--captures", str(out)]) == 2, "simulated captures refused"
    assert cli.main(["rating-package", "--captures", str(out), "--allow-simulated"]) == 0
    assert (out / "answer-key.json").is_file() and (out / "rating-package" / "index.html").is_file()
    bundles = [f"cal-{n:02d}" for n in range(1, 13)]
    first, second = tmp_path / "r1.csv", tmp_path / "r2.csv"
    _write_ratings(first, "rater-1", bundles, 4)
    _write_ratings(second, "rater-2", bundles, 3)
    report_path = tmp_path / "report.json"
    argv = [
        "calibrate-vision",
        "--captures",
        str(out),
        "--ratings",
        str(first),
        str(second),
        "--key",
        str(out / "answer-key.json"),
        "--out",
        str(report_path),
    ]
    # Who rated must be stated, so agent ratings (DEC-17) are never read as human ones.
    assert cli.main(argv) == cli.EXIT_INVALID and not report_path.exists()
    assert cli.main([*argv, "--rater-kind", "agent"]) == 0
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["frozen"] is False and report["simulated"] is True
    assert len(report["critic"]["scenes"]) == 12
    assert set(report["v_predicate"]) == {"interim", "amendment_2"}
    assert report["raters"]["kind"] == "agent"
    assert report["raters"]["raters"] == ["rater-1", "rater-2"]
    assert report["raters"]["agreement"]["mean_absolute_disagreement"]["composition"] == 1.0
    assert report["critic_vs_raters"]["decision_agreement"]["decided"] >= 1
    # V under each rule against the raters' decision on every scene (the DEC-7 check)
    assert set(report["v_vs_raters"]) == {"interim", "amendment_2"}
    for rule in report["v_vs_raters"].values():
        assert len(rule["scenes"]) == 12
        listed = rule["agreeing"] + rule["disagreeing"] + rule["undecided"]
        assert sorted(listed) == sorted(rule["scenes"])
    # without ratings the report covers the critic alone and says so
    alone = tmp_path / "alone.json"
    assert cli.main(["calibrate-vision", "--captures", str(out), "--out", str(alone)]) == 0
    alone_report = json.loads(alone.read_text(encoding="utf-8"))
    assert alone_report["raters"] is None and alone_report["v_vs_raters"] is None


def test_calibrate_vision_refuses_bad_ratings_and_a_mismatched_key(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    out = tmp_path / "cal"
    assert cli.main(["capture-calibration", "--out", str(out), "--only", "ref-a"]) == 0
    bad = tmp_path / "bad.csv"
    bad.write_text("bundle_id\ncal-01\n", encoding="utf-8")
    assert (
        cli.main(["calibrate-vision", "--captures", str(out), "--ratings", str(bad), str(bad)]) == 2
    )
    key = tmp_path / "key.json"
    key.write_text(
        json.dumps({"bundles": [{"bundle_id": "cal-01", "scene_id": "x"}]}), encoding="utf-8"
    )
    assert cli.main(["calibrate-vision", "--captures", str(out), "--key", str(key)]) == 2
    assert cli.main(["calibrate-vision", "--captures", str(out), "--budget-usd", "11"]) == 2
    assert cli.main(["calibrate-vision", "--captures", str(out), "--live"]) == 2, (
        "needs a database URL"
    )


def test_capture_calibration_refuses_unknown_scenes(tmp_path):
    assert cli.main(["capture-calibration", "--out", str(tmp_path), "--only", "nope"]) == 2


def test_the_rating_guide_covers_every_dimension_and_score():
    from scenelab.eval.calibration import RUBRIC, rating_guide_markdown

    guide = rating_guide_markdown("a prompt")
    assert "> a prompt" in guide
    for dimension, (_, anchors) in RUBRIC.items():
        assert f"## {dimension}" in guide and sorted(anchors) == [1, 2, 3, 4, 5]
    assert re.search(r"\*\*accept\*\*", guide)


# WS1 #9 preparation: optional windows remain calibration diagnostics, never a freeze.
def test_calibration_reports_an_explicit_exposure_window_without_freezing(captured, tmp_path):
    report_path = tmp_path / "with-window.json"
    code = cli.main(
        [
            "calibrate-vision",
            "--captures",
            str(captured),
            "--out",
            str(report_path),
            "--exposure-window",
            "1000000",
            "2000000",
            "1000000",
            "2000000",
        ]
    )
    assert code == 0
    report = json.loads(report_path.read_text("utf-8"))
    assert report["frozen"] is False and report["simulated"] is True
    assert report["exposure_window"] == {
        "exit_min": 1000000.0,
        "exit_max": 2000000.0,
        "mid_min": 1000000.0,
        "mid_max": 2000000.0,
    }
    assert report["v_predicate"]["amendment_2_exposure_window"]["reference_passing"] == 0
    assert all(
        item["v_amendment_2_exposure_window"] == "fail" for item in report["critic"]["scenes"]
    )
    assert any(item["v_amendment_2"] == "pass" for item in report["critic"]["scenes"])


def test_invalid_exposure_window_is_rejected_before_any_live_setup(tmp_path, capsys):
    code = cli.main(
        [
            "calibrate-vision",
            "--captures",
            str(tmp_path),
            "--live",
            "--exposure-window",
            "1",
            "0.1",
            "0.001",
            "0.01",
        ]
    )
    assert code == 2
    assert "exposure window" in capsys.readouterr().out


def test_v_is_compared_with_the_raters_decision_scene_by_scene():
    """The DEC-7 check: V agrees only with the raters' shared accept or reject; an abstaining V on a
    decided scene disagrees, and scenes the raters split on or were unsure about are undecided."""
    items = [
        SceneAssessment("ref-a", "cal-01", "reference", v_amendment_2="pass"),
        SceneAssessment("light-a", "cal-02", "lighting", v_amendment_2="pass"),
        SceneAssessment("ref-b", "cal-03", "reference", v_amendment_2="abstain"),
        SceneAssessment("cam-a", "cal-04", "camera_exposure", v_amendment_2="fail"),
        SceneAssessment("cam-b", "cal-05", "camera_exposure", v_amendment_2="pass"),
    ]
    raters = {
        "consensus": {
            "cal-01": {"decision": "pass"},
            "cal-02": {"decision": "fail"},
            "cal-03": {"decision": "pass"},
            "cal-04": {"decision": "disagree"},
            "cal-05": {"decision": "abstain"},
        }
    }
    result = compare_v(items, raters, "v_amendment_2")
    assert result["agreeing"] == ["cal-01"]
    assert result["disagreeing"] == ["cal-02", "cal-03"]
    assert result["undecided"] == ["cal-04", "cal-05"]
    assert result["scenes"]["cal-02"] == {
        "scene_id": "light-a",
        "class": "lighting",
        "raters": "fail",
        "v": "pass",
        "agrees": False,
    }


def test_a_report_with_ratings_must_say_who_rated():
    with pytest.raises(ValueError, match="rater kind"):
        build_report(
            [],
            key={},
            ratings=([], []),
            prompt_template_sha256=None,
            usd=None,
            simulated=True,
        )
