import itertools
from collections import Counter
from pathlib import Path

import pytest
from PIL import Image

from study.composite import make_grid
from study.sample import (
    Bundle,
    bundles_from_json,
    bundles_to_json,
    form_versions,
    sample_bundles,
)

CAMERAS = ("chase", "interior_fixed", "exterior_fixed")
TIMES = (0, 10, 20)


def _frames(root: Path | None = None, tag: str = "x") -> dict[tuple[str, int], Path]:
    return {(c, t): Path(f"{tag}/{c}_{t}.png") for c in CAMERAS for t in TIMES}


def _pool(n_runs: int = 12) -> list[Bundle]:
    """3 conditions x n_runs runs x 3 replays, verdicts cycling over the bundles."""
    verdicts = itertools.cycle(["pass", "fail", "abstain"])
    out = []
    for cond in "ABC":
        for k in range(n_runs):
            for replay in (11, 22, 33):
                run_id = f"{cond}-{k:02d}"
                out.append(
                    Bundle(
                        run_id=run_id,
                        condition=cond,
                        case_id=f"case{k % 4}",
                        seed=k,
                        replay=replay,
                        verdict=next(verdicts),
                        frames=_frames(tag=f"{run_id}-{replay}"),
                    )
                )
    return out


def test_sample_is_stratified_and_deterministic():
    pool = _pool()
    first = sample_bundles(pool)
    again = sample_bundles(list(reversed(pool)))
    assert first == again
    assert len(first) == 30
    assert Counter(b.verdict for b in first) == {"pass": 10, "fail": 10, "abstain": 10}
    # strata come out in the fixed order fail, abstain, pass
    assert [b.verdict for b in first] == ["fail"] * 10 + ["abstain"] * 10 + ["pass"] * 10
    assert len({b.run_id for b in first}) == 30
    # conditions are taken round-robin within a stratum
    fails = [b.condition for b in first[:10]]
    assert Counter(fails) == {"A": 4, "B": 3, "C": 3}
    assert sample_bundles(pool, seed=1) != first


def test_sample_raises_when_stratum_too_small():
    pool = [b for b in _pool(2) if b.verdict != "fail"]
    with pytest.raises(ValueError, match="fail"):
        sample_bundles(pool)


def test_sample_skips_exhausted_conditions():
    # condition B has a single failing run; the fail stratum must still reach 10 from A.
    pool = (
        [Bundle(f"A-{k}", "A", "c", k, 11, "fail", _frames()) for k in range(12)]
        + [Bundle("B-0", "B", "c", 0, 11, "fail", _frames())]
        + [Bundle(f"A-{k}", "A", "c", k, 11, "abstain", _frames()) for k in range(20, 30)]
        + [Bundle(f"A-{k}", "A", "c", k, 11, "pass", _frames()) for k in range(40, 50)]
    )
    fails = [b for b in sample_bundles(pool) if b.verdict == "fail"]
    assert len(fails) == 10
    assert sum(b.condition == "B" for b in fails) == 1


def test_sample_takes_a_run_only_once_across_strata():
    # run X-0 has a bundle in every stratum (different replays); it may be used once only.
    pool = [
        Bundle("X-0", "A", "c", 0, r, v, _frames())
        for r, v in ((11, "fail"), (22, "abstain"), (33, "pass"))
    ]
    pool += [
        Bundle(f"Y-{v}-{k}", "A", "c", k, 11, v, _frames())
        for v in ("fail", "abstain", "pass")
        for k in range(10)
    ]
    got = sample_bundles(pool)
    assert len(got) == 30
    assert len({b.run_id for b in got}) == 30
    assert sum(b.run_id == "X-0" for b in got) <= 1


def test_form_versions_are_deterministic_permutations():
    ids = [f"i{k}" for k in range(1, 11)]
    versions = form_versions(ids)
    assert len(versions) == 3
    assert all(sorted(v) == sorted(ids) for v in versions)
    assert versions == form_versions(ids)
    assert len({tuple(v) for v in versions}) == 3
    assert form_versions(ids, n_versions=2) == versions[:2]
    assert form_versions(ids, seed=1) != versions
    assert ids == [f"i{k}" for k in range(1, 11)]  # input untouched


def test_bundles_json_round_trip_is_exact():
    key = {f"i{k}": b for k, b in enumerate(_pool(1)[:4], start=1)}
    text = bundles_to_json(key)
    assert '"chase@10"' in text
    assert text.index('"chase@0"') < text.index('"chase@10"')  # sorted keys
    assert bundles_from_json(text) == key
    assert bundles_to_json(bundles_from_json(text)) == text


def _write_frames(root: Path) -> dict[tuple[str, int], Path]:
    colours = itertools.cycle([(200, 30, 30), (30, 200, 30), (30, 30, 200)])
    frames = {}
    for c in CAMERAS:
        for t in TIMES:
            p = root / f"{c}_{t}.png"
            Image.new("RGB", (1280, 720), next(colours)).save(p)
            frames[(c, t)] = p
    return frames


def test_grid_size(tmp_path):
    bundle = Bundle("A-00", "A", "case0", 0, 11, "pass", _write_frames(tmp_path))
    out = tmp_path / "grid.png"
    make_grid(bundle, out)
    with Image.open(out) as im:
        assert im.size == (1920, 1080)
        assert im.format == "PNG"


def test_grid_custom_tile_and_label_box(tmp_path):
    bundle = Bundle("A-00", "A", "case0", 0, 11, "pass", _write_frames(tmp_path))
    out = tmp_path / "grid.png"
    make_grid(bundle, out, tile=(320, 180))
    with Image.open(out).convert("RGB") as im:
        assert im.size == (960, 540)
        # the label box darkens the top-left corner of a tile; the tile's centre is its frame colour
        corner, centre = im.getpixel((2, 2)), im.getpixel((160, 100))
        assert sum(corner) < sum(centre)
        assert centre == (200, 30, 30)  # row 0, col 0 = chase@0


def test_sample_takes_each_condition_in_shuffled_order():
    import random

    pool = [
        Bundle(f"A-{v}-{k:02d}", "A", "c", k, 11, v, _frames())
        for v in ("fail", "abstain", "pass")
        for k in range(12)
    ]
    got = [b for b in sample_bundles(pool) if b.verdict == "fail"]
    fails = sorted((b for b in pool if b.verdict == "fail"), key=lambda b: b.run_id)
    random.Random("20261113:fail:A").shuffle(fails)
    assert got == fails[:10]


def test_grid_format_follows_extension(tmp_path):
    bundle = Bundle("A-00", "A", "case0", 0, 11, "pass", _write_frames(tmp_path))
    out = tmp_path / "grid.jpg"
    make_grid(bundle, out)
    with Image.open(out) as im:
        assert im.format == "JPEG"
        assert im.size == (1920, 1080)
        assert not im.getexif()
        assert "comment" not in im.info
    # quality 90: a flat-colour grid must come back nearly exact
    with Image.open(out).convert("RGB") as im:
        r, g, b = im.getpixel((320, 200))
        assert abs(r - 200) + abs(g - 30) + abs(b - 30) < 12


def test_sample_accept_none_and_always_true_match_the_plain_rule():
    pool = _pool()
    plain = sample_bundles(pool)
    assert sample_bundles(pool, accept=None) == plain
    assert sample_bundles(pool, accept=lambda cand, taken: True) == plain


def test_sample_accept_vetoes_candidates_and_keeps_the_rules():
    pool = _pool()
    plain = sample_bundles(pool)
    vetoed = {plain[0].run_id, plain[12].run_id, plain[25].run_id}
    seen_taken: list[int] = []

    def accept(cand, taken):
        seen_taken.append(len(taken))
        return cand.run_id not in vetoed

    got = sample_bundles(pool, accept=accept)
    assert not vetoed & {b.run_id for b in got}
    assert Counter(b.verdict for b in got) == {"pass": 10, "fail": 10, "abstain": 10}
    assert len({b.run_id for b in got}) == 30
    # the predicate sees the bundles taken so far, across strata, and is not consulted once
    # all 30 are taken
    assert max(seen_taken) == 29


def test_sample_accept_sees_previous_picks():
    # veto any candidate sharing a case with an already-taken bundle: at most one per case
    pool = []
    for v in ("fail", "abstain", "pass"):
        for k in range(40):
            pool.append(Bundle(f"{v}-{k}", "A", f"case{k}", k, 11, v, _frames()))
    got = sample_bundles(pool, accept=lambda c, taken: all(t.case_id != c.case_id for t in taken))
    assert len({b.case_id for b in got}) == 30


def test_grey_thumbnail_and_mean_abs_diff(tmp_path):
    from study.composite import compose_grid, grey_thumbnail, mean_abs_diff

    bundle = Bundle("A-00", "A", "case0", 0, 11, "pass", _write_frames(tmp_path))
    thumb = grey_thumbnail(compose_grid(bundle))
    assert thumb.mode == "L" and thumb.size == (480, 270)
    assert mean_abs_diff(thumb, thumb.copy()) == 0.0
    other = Image.new("L", (480, 270), 0)
    flat = Image.new("L", (480, 270), 10)
    assert mean_abs_diff(other, flat) == 10.0
    assert mean_abs_diff(thumb, other) > 0
    with pytest.raises(ValueError):
        mean_abs_diff(thumb, Image.new("L", (10, 10)))
