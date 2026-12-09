"""Shared test helpers for R42 cells and redress apply records (V11b-2 m4): one copy for the
builders' tests (physics_fix, adversarial, site) and render_sources'.

Imported by its basename (``import r42_cells``), as the tests already import ``test_make_physics_fix``
(pytest's default import mode puts ``tests/video`` on ``sys.path``). Not a test module: nothing here
is collected.
"""

import json

from video import clip_common as cc

APPLY_HEAD = "h" * 40  # the HEAD every fixture apply record names
TIMEOUT = "Timeout value of 180000 ms was exceeded."

# R25/U6 through an R42 cell. The fixtures' full size (96x54) stands for 1280x720 and SMALL_SIZE
# for 960x540; a small capture is taken only after exactly one earlier full-size launch whose
# PlayMode failures are all timeouts. R25_CASES: (earlier launches, they timed out, it is taken).
SMALL_SIZE = (48, 27)
R25_CASES = [(1, True, True), (0, False, False), (2, True, False), (1, False, False)]


def small_capture(reason="R25/U6: launch 1 timed out"):
    """``replay_doc`` changes (``a__b`` keys) of a small capture: its reason and the upscale."""
    return {"frames_capture__size_reason": reason, "frames_capture__upscale_to": [1280, 720]}


def redressed(expected):
    """``replay_doc`` changes of a replay made with an apply record: at its HEAD, clean, with the
    redress block ``expected`` (``apply_record``)."""
    return {"worktree": {"commit": APPLY_HEAD, "dirty": False}, "redress": expected}


def write_failed_launch(directory, *, exit_code=3, size=None, timeout=False, message=TIMEOUT):
    """A launch that did not match (replay_v3 ``exit_code``, by default 3): its ``replay.json``
    and, with ``timeout``, the ``playmode-results.xml`` of a PlayMode test that failed only on
    Unity Test Framework's per-test timeout (R25/U6), captured at ``size``."""
    directory.mkdir(parents=True)
    replay = {"exit_code": exit_code, "match": False}
    if size is not None:
        replay["frames_capture"] = {"size": list(size)}
    (directory / "replay.json").write_text(json.dumps(replay), encoding="utf-8")
    if timeout:
        (directory / "evidence").mkdir()
        (directory / "evidence" / "playmode-results.xml").write_text(
            '<test-run><test-case fullname="T.Episode" result="Failed" duration="180.2">'
            f"<failure><message><![CDATA[{message}]]></message></failure></test-case>"
            '<test-case fullname="T.Other" result="Passed" duration="1"/></test-run>',
            encoding="utf-8",
        )
    return directory


def write_cell(cell_dir, write_launch, *, earlier=0, earlier_size=None, timeout=False):
    """``cell_dir`` as ``video.replay_launches`` leaves an accepted cell: the launches that did not
    match (``earlier``: how many, each exit 3, or their exit codes; ``write_failed_launch``,
    captured at ``earlier_size``, timed out when ``timeout``), then the accepted launch, which
    ``write_launch(launch_dir)`` writes, and ``launches.json`` listing them all."""
    codes = [3] * earlier if isinstance(earlier, int) else list(earlier)
    rows = []
    for k, code in enumerate(codes, 1):
        write_failed_launch(cell_dir / f"launch-{k}", exit_code=code, size=earlier_size, timeout=timeout)
        rows.append({"launch": k, "exit": code, "match": False, "replay_exit_code": code})
    launch = cell_dir / f"launch-{len(codes) + 1}"
    write_launch(launch)
    rows.append({"launch": len(codes) + 1, "exit": 0, "match": True, "replay_exit_code": 0,
                 "replay_json": str(launch / "replay.json")})  # fmt: skip
    summary = {"schema": cc.LAUNCHES_SCHEMA, "max_launches": 5, "launches_used": len(rows),
               "accepted_launch": len(codes) + 1, "exit_code": 0, "launches": rows}  # fmt: skip
    (cell_dir / "launches.json").write_text(json.dumps(summary), encoding="utf-8")
    return cell_dir


def apply_record(path, target="rc3"):
    """A redress apply record (``video.redress`` schema) of ``target`` on its archived base, and
    what every replay made with it says (``provenance_block``)."""
    from video import redress

    base = redress.BASES[target]
    record = {"schema": redress.SCHEMA_APPLY, "version": "v1", "target": target,
              "base": {"name": base.name, "commit": base.commit},
              "patches": [{"n": 1, "file": f"patches/{target}/0001-a.patch", "sha256": "5" * 64, "result_tree": "7" * 40}],
              "head": APPLY_HEAD, "final_tree": "7" * 40, "template_sha256": {"base": "a" * 64, "redress": "b" * 64}}  # fmt: skip
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record), encoding="utf-8")
    return redress.provenance_block(record, path)
