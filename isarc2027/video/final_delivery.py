"""The ``final/`` delivery (task V10b, plan V10 Step 3): the delivered single clips byte-copied
next to the final overall demo, each checked against its pinned sha256 before the copy and the
copy after it, and ``README.md`` generated from the provenance files (never typed), so it cannot
drift from them.

``final/`` (or another folder below ``VIDEO_ROOT``)::

    overall_demo.mp4, overall_demo.json, overall_demo/   the final cut (make_overall_demo --final)
    clips/<clip>.mp4, clips/<clip>.json,                 each delivered clip as delivered (R-V43:
    clips/<clip>-contact-sheet.png                       no re-encode; its U18 stills kept)
    README.md                                            internal: what each file is and rests on

Not delivered: the memory clip (U24); the README's cut list says why, from the diagnosis summary
``raw/memory/diag-summary.json`` (pinned sha256).

Every source is pinned (mp4, provenance and contact sheet of each clip, the memory summary); a
missing pin refuses. ``make_overall_demo --final`` runs ``check_sources`` before it renders, so a
delivery that would be refused leaves ``final/`` untouched; ``deliver`` checks again and copies.
A re-run on an existing ``final/`` overwrites each file in place (via ``<file>.tmp``, moved).
"""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from video import clip_common as cc
from video import preflight
from video.clip_common import dig

# The single clips in final/clips/, in the order of the plan (V10 Step 3); no memory (U24).
DELIVERED_CLIPS: Final = (
    "system_walkthrough",
    "pipe_a_vs_d",
    "pipe_d_lineage",
    "physics_montage",
    "site_tasks",
    "physics_fix",
    "adversarial",
)
CLIPS_DIR: Final = "clips"
README_NAME: Final = "README.md"
# The delivered provenance file and contact sheet of each clip (sha256 as delivered; the mp4 pins
# are make_overall_demo.SOURCE_SHA256). A clip without all three pins is not delivered.
PROVENANCE_SHA256: Final = {
    "system_walkthrough": "a62efe945d23d66756666225720fcbf4f263803ee98e3c70eba2a9fd16af7f9b",
    "pipe_a_vs_d": "e0a4ebfe44c6f397c691fe57a04361cce05edfed3b2794d8b596e67b69f4e324",
    "pipe_d_lineage": "c3416fbe5b4655542d8fd22844a64ae0e93aff3a01755cb881b9e414e03ac9ca",
    "physics_montage": "c4543b1de8bd9bedafc3f8677fe47c8ee54d4041d718ee7c835538ae69def2c9",
    "site_tasks": "8448d03345301dc6c32a94ddc8cadab98de8c2cd57a23e78b7b39518201a6fd6",
    "physics_fix": "d81b259fce21e400da30a7070e3ee42dacbde03aa9126fb32cff78c42e8a411f",
    "adversarial": "8d126dc032a46d745dde2bf28a7f4d3c99d2738cca4e8ff346666c1f06dcbdcc",
}
CONTACT_SHEET_SHA256: Final = {
    "system_walkthrough": "40f3265ce8326f4c49bff3ddbc4769ee34fd619ea665d33751eabc30166764bc",
    "pipe_a_vs_d": "ea8fc59fa69ae1d039a910300786fce9c14b46253812711f3684117b5ae05029",
    "pipe_d_lineage": "f9ee4efc68f87e401b3d9857aa0ce808411e8938dcbf78cf33e5d0819d0bf76c",
    "physics_montage": "bd162e0f3dd6b3ed7de1b3593bfb48d8e8df4c5dfb98649ff71dcf3600c87dd7",
    "site_tasks": "4b41323a468c63f2751f446f9f3129827a58fced1bcc7736cacdcbf6be455bb9",
    "physics_fix": "4fbf8bc596519295b0aeea045a4c97e5bf4e67c50d7f0ca18bcfbb28b9617d7e",
    "adversarial": "02c338a8c013260ff57cb085edef53f6e39e23005b5d75873b3057f90b5a9784",
}
# U24: the memory clip is cut; this is the evidence the cut list cites (its sha256 as reported).
MEMORY_SUMMARY: Final = ("raw", "memory", "diag-summary.json")
MEMORY_SUMMARY_SHA256: Final = "331b440519f12ff4d6ce074eb6aa3f0a4324dcb7a9472faba3ecb83caf368e5c"


class DeliveryRefused(ValueError):
    """A file that must not be delivered (wrong or missing sha256 pin, wrong provenance), with
    what is wrong."""


def _need(ok: bool, problem: str) -> None:
    if not ok:
        raise DeliveryRefused(problem)


# =============================================================================================
# the sources, checked before anything is written
# =============================================================================================


def _pin(pins: Mapping[str, Any], clip_id: str, what: str) -> str:
    value = pins.get(clip_id)
    _need(isinstance(value, str) and len(value) == 64, f"{clip_id}: no {what} sha256 pin ({value!r}); not delivered")
    return value


def clip_sources(clip_id: str, clips_root: Path, pinned_mp4: Mapping[str, str]) -> dict[str, Any]:
    """The three files of a delivered clip and their pins, every one checked: the mp4 (its pin, also
    its provenance's output.sha256), its provenance (``PROVENANCE_SHA256``, of this clip) and its
    contact sheet (the provenance's ``output.contact_sheet``, ``CONTACT_SHEET_SHA256``). A missing
    pin or file refuses."""
    clips_root = Path(clips_root)
    pins = {
        "mp4": _pin(pinned_mp4, clip_id, "mp4"),
        "json": _pin(PROVENANCE_SHA256, clip_id, "provenance"),
        "contact_sheet": _pin(CONTACT_SHEET_SHA256, clip_id, "contact sheet"),
    }
    provenance_path = clips_root / f"{clip_id}.json"
    try:
        doc = json.loads(provenance_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DeliveryRefused(f"cannot read {provenance_path}: {exc}") from exc
    _need(doc.get("clip_id") == clip_id, f"{provenance_path} is the provenance of {doc.get('clip_id')!r}")
    _need(
        dig(doc, "output", "sha256") == pins["mp4"],
        f"{provenance_path} says output sha256 {dig(doc, 'output', 'sha256')!r}, pinned {pins['mp4']}",
    )
    sheet = dig(doc, "output", "contact_sheet")
    _need(isinstance(sheet, str) and Path(sheet).is_file(), f"{clip_id}: no contact sheet {sheet!r}")
    files = {"mp4": clips_root / f"{clip_id}.mp4", "json": provenance_path, "contact_sheet": Path(sheet)}
    for key, path in files.items():
        try:
            actual = cc.file_sha256(path)
        except OSError as exc:
            raise DeliveryRefused(f"cannot read {path}: {exc}") from exc
        _need(actual == pins[key], f"{path}: sha256 {actual}, pinned {pins[key]}")
    return {"files": files, "pins": pins}


def check_sources(clips_root: Path, pinned_mp4: Mapping[str, str], memory_summary: Path) -> dict[str, Any]:
    """Everything the delivery copies or cites, checked against its pin (``clip_sources`` for each
    of ``DELIVERED_CLIPS``, ``memory_cut`` for the memory summary); ``make_overall_demo --final``
    runs this before it renders, so a refused delivery leaves ``final/`` untouched."""
    _need("memory" not in pinned_mp4, f"pins {sorted(pinned_mp4)} name the memory clip (U24: cut)")
    return {
        "clips": {clip_id: clip_sources(clip_id, clips_root, pinned_mp4) for clip_id in DELIVERED_CLIPS},
        "memory": memory_cut(memory_summary),
    }


# =============================================================================================
# copies
# =============================================================================================


def copy_verified(source: Path, dest: Path, expected_sha256: str) -> dict[str, Any]:
    """Byte-copy ``source`` to ``dest`` (below ``VIDEO_ROOT``, not ``source`` itself): refused
    unless ``source`` has ``expected_sha256``; copied to ``<dest>.tmp`` and moved, and ``dest``
    must then have it too (else it is removed and refused). No ``.tmp`` is left behind. Returns both
    files' records."""
    source, dest = Path(source), Path(dest)
    preflight.check_output_path(dest)
    _need(
        os.path.realpath(source) != os.path.realpath(dest),
        f"{dest} is the source itself; a delivery copies, it does not replace",
    )
    actual = cc.file_sha256(source)
    _need(actual == expected_sha256, f"{source}: sha256 {actual}, pinned {expected_sha256}; not copied")
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_name(dest.name + ".tmp")
    try:
        shutil.copyfile(source, temp)
        os.replace(temp, dest)
    finally:
        temp.unlink(missing_ok=True)
    copied = cc.file_sha256(dest)
    if copied != expected_sha256:
        dest.unlink()
        raise DeliveryRefused(f"{dest}: the copy has sha256 {copied}, not {expected_sha256}")
    return {"source": cc.file_record(source), "copy": cc.file_record(dest)}


def deliver_clip(clip_id: str, sources: Mapping[str, Any], out_dir: Path) -> dict[str, Any]:
    """The checked files of a clip (``clip_sources``) copied to ``out_dir/clips/``: the mp4, its
    provenance and its contact sheet, each against its pin."""
    target = Path(out_dir) / CLIPS_DIR
    names = {"mp4": f"{clip_id}.mp4", "json": f"{clip_id}.json", "contact_sheet": f"{clip_id}-contact-sheet.png"}
    return {
        "clip_id": clip_id,
        **{key: copy_verified(sources["files"][key], target / name, sources["pins"][key]) for key, name in names.items()},
    }


def deliver(
    out_dir: Path,
    clips_root: Path,
    pinned: Mapping[str, str],
    demo_doc: Mapping[str, Any],
    memory_summary: Path,
) -> dict[str, Any]:
    """``check_sources`` again (the files may not change between the check before the render and
    the copies), each clip's provenance must be the one ``demo_doc`` records it was built from (a
    missing record refuses), then every clip of ``DELIVERED_CLIPS`` copied (``deliver_clip``) and
    ``README.md`` written from the copies' provenance, the demo's and the memory summary. Returns
    what was copied and the README's path."""
    out_dir = Path(out_dir)
    checked = check_sources(clips_root, pinned, memory_summary)
    for clip_id, sources in checked["clips"].items():
        built_from = dig(demo_doc, "sources", clip_id, "provenance_json", "sha256")
        _need(
            built_from == sources["pins"]["json"],
            f"{clip_id}: the demo records it was built from provenance sha256 {built_from!r}, the"
            f" delivered one is {sources['pins']['json']}",
        )
    copies = {clip_id: deliver_clip(clip_id, sources, out_dir) for clip_id, sources in checked["clips"].items()}
    clip_docs = {
        clip_id: json.loads((out_dir / CLIPS_DIR / f"{clip_id}.json").read_text(encoding="utf-8"))
        for clip_id in DELIVERED_CLIPS
    }
    text = readme_text(demo_doc, clip_docs, checked["memory"])
    readme = out_dir / README_NAME
    preflight.check_output_path(readme)
    temp = readme.with_name(readme.name + ".tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, readme)
    return {"copies": copies, "readme": cc.file_record(readme)}


# =============================================================================================
# the README, from the provenance files
# =============================================================================================


def _v(value: Any) -> str:
    """A value as the provenance has it (JSON spelling: true, null, "text")."""
    return json.dumps(value, ensure_ascii=False)


def _cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _code(value: Any) -> str:
    """A table value in backticks, or ``not recorded`` where the provenance has none."""
    return "not recorded" if value is None else f"`{_cell(value)}`"


def memory_cut(path: Path) -> dict[str, Any]:
    """The cut list's memory line from the diagnosis summary: per (task, arm, round) whose replays
    did not reproduce the stored verdict, how many of its replays did not. The file must be the
    pinned one."""
    path = Path(path)
    try:
        sha = cc.file_sha256(path)
    except OSError as exc:
        raise DeliveryRefused(f"cannot read the memory summary {path}: {exc}") from exc
    _need(sha == MEMORY_SUMMARY_SHA256, f"{path}: sha256 {sha}, pinned {MEMORY_SUMMARY_SHA256}")
    doc = json.loads(path.read_text(encoding="utf-8"))
    groups: dict[tuple[str, str, int], list[bool]] = {}
    for replay in (doc.get("replays") or {}).values():
        key = (replay["task_id"], replay["arm"], replay["round"])
        groups.setdefault(key, []).append(replay["match"] is True)
    failing = [
        {"task_id": t, "arm": a, "round": r, "not_reproduced": matches.count(False), "replays": len(matches)}
        for (t, a, r), matches in sorted(groups.items())
        if not all(matches)
    ]
    _need(bool(failing), f"{path}: every replay reproduced its stored verdict; nothing explains the cut")
    return {"path": "/".join(MEMORY_SUMMARY), "sha256": sha, "failing": failing}


def decisions_lines(doc: Mapping[str, Any]) -> list[str]:
    """The user decisions (and rulings) a file follows, as its provenance names them."""
    lines = []
    decision = doc.get("decision")
    if isinstance(decision, Mapping):
        related = decision.get("related") or []
        lines.append(f"decision `{decision.get('id')}`" + (f"; related: {', '.join(map(str, related))}" if related else ""))
    approval = doc.get("approval")
    if isinstance(approval, Mapping):
        lines.append(f"approval: {_v(dict(approval))}")
    text_decision = dig(doc, "on_screen_text", "decision")
    if isinstance(text_decision, str):
        lines.append(f"on-screen text: {text_decision}")
    for key, value in (dig(doc, "sources", "decisions") or {}).items():
        lines.append(f"{key}: {value}")
    if not lines:
        lines.append("no decision is named in the provenance")
    return lines


def _commit_line(name: str, block: Mapping[str, Any]) -> str:
    bits = [f"commit `{block.get('commit')}`"]
    for key in ("describe", "path", "repo", "ref", "formal_run_commit", "sha256"):
        if block.get(key) is not None:
            bits.append(f"{key} `{block[key]}`")
    if "dirty" in block:
        bits.append(f"dirty {_v(block['dirty'])}")
    return f"{name}: " + ", ".join(bits)


def commit_lines(doc: Mapping[str, Any]) -> list[str]:
    """The code commits the provenance records: the builder, every source block with a commit
    (worktrees, records, derived data) and the demo's results data."""
    tool = doc.get("tool") or {}
    lines = [f"builder `{tool.get('script')}`: commit `{tool.get('commit')}`, branch `{tool.get('branch')}`, dirty {_v(tool.get('dirty'))}"]
    for name, block in (doc.get("sources") or {}).items():
        if not isinstance(block, Mapping):
            continue
        if "commit" in block:
            lines.append(_commit_line(f"sources.{name}", block))
        elif isinstance(block.get("worktree"), Mapping) and "commit" in block["worktree"]:
            lines.append(_commit_line(f"sources.{name}.worktree", block["worktree"]))
    for name, block in (dig(doc, "on_screen_text", "data", "derived") or {}).items():
        lines.append(_commit_line(f"results data {name}", block))
    return lines


def episodes(doc: Mapping[str, Any]) -> list[tuple[str, Mapping[str, Any], Mapping[str, Any] | None]]:
    """``(label, episode, verdict)`` of every recorded episode, wherever the clip kind keeps them:
    ``sources.recordings`` (pipe, physics_fix), ``sources.cells`` (site_tasks),
    ``sources.recording`` (adversarial), ``segments[].verdict`` (physics_montage)."""
    sources = doc.get("sources") or {}
    found: list[tuple[str, Mapping[str, Any], Mapping[str, Any] | None]] = []
    for key in ("recordings", "cells"):
        for label, episode in (sources.get(key) or {}).items():
            found.append((label, episode, episode.get("verdict_comparison")))
    if isinstance(sources.get("recording"), Mapping):
        found.append(("recording", sources["recording"], sources["recording"].get("verdict_comparison")))
    for segment in doc.get("segments") or []:
        if isinstance(segment, Mapping) and "capability" in segment and "verdict" in segment:
            found.append((f"c{segment['capability']} {segment.get('title', '')}".strip(), segment, segment["verdict"]))
    return found


def episode_source(doc: Mapping[str, Any], episode: Mapping[str, Any]) -> dict[str, Any]:
    """Run, candidate, seeds, evidence paths and replay commits of one episode, as recorded. A
    physics_montage segment from V11a-2 on keeps its replay under ``recording`` (R42 launches)."""
    candidate = episode.get("candidate_id") or dig(episode, "candidate", "id")
    stored_job = dig(episode, "verdict_comparison", "stored_h", "job_id")  # pipe: the stored H job
    recording = episode.get("recording")
    if isinstance(recording, Mapping):
        return {
            "run": episode.get("run_id"),
            "candidate": candidate,
            "seed": episode.get("cell_seed", dig(episode, "cell", "seed")),
            "job_seed": episode.get("execution_seed"),
            "recording": recording.get("launch_dir"),
            "evidence": dig(episode, "event", "source_file", "path"),
            "replay_json": dig(recording, "replay_json", "path"),
            "replay_tool": dig(recording, "replay_tool", "commit"),
            "replay_worktree": dig(recording, "replay_worktree", "commit"),
        }
    return {
        "run": episode.get("run_id") or dig(doc, "sources", "record", "run_id"),
        "candidate": candidate,
        "seed": episode.get("seed", episode.get("cell_seed")),
        "job_seed": episode.get("job_seed", episode.get("execution_seed")),
        "recording": episode.get("directory"),
        "evidence": episode.get("stored_evidence_dir")
        or episode.get("evidence_dir")
        or (f"stored job {stored_job}" if stored_job else None),
        "replay_json": dig(episode, "replay_json", "path"),
        "replay_tool": dig(episode, "replay_tool", "commit"),
        "replay_worktree": dig(episode, "replay_worktree", "commit"),
    }


def _fields(block: Mapping[str, Any] | None, keys: Sequence[str]) -> str:
    block = block or {}
    return ", ".join(f"{k} {_v(block[k])}" for k in keys if k in block) or "not recorded"


def verdict_row(verdict: Mapping[str, Any] | None) -> tuple[str, str, str]:
    """``(stored, replay, match)`` of one episode as its provenance records them (the four shapes
    the delivered clips use); a shape without a recorded comparison says so."""
    if not verdict:
        return "not recorded", "not recorded", "not recorded"
    if "stored_h" in verdict:  # pipe: the gate H, stored vs replayed
        return (
            "H " + _fields(verdict["stored_h"], ("passed", "source")),
            "H " + _fields(verdict.get("replay_h"), ("passed",)),
            _v(verdict.get("h_matches")) + " (h_matches)",
        )
    if "stored_verdict" in verdict:  # replay_v3: the whole verdict, stored vs replayed
        keys = ("passed", "outcome_code")
        return (
            _fields(verdict["stored_verdict"], keys),
            _fields(verdict.get("replayed_verdict"), keys),
            _v(verdict.get("match")) + " (match)",
        )
    if "replay_match" in verdict:  # montage c7: the formal record replayed
        return (
            _fields(verdict, ("stored_passed", "stored_outcome_code")),
            _fields(verdict, ("replayed_passed", "replayed_outcome_code")),
            _v(verdict["replay_match"]) + " (replay_match)",
        )
    stored = _fields(verdict, ("demo_report_status", "demo_report_outcome_code", "execution_outcome_code"))
    replay = _fields(verdict, ("replay_outcome_code",))
    note = verdict.get("note")
    return stored, replay, "not recorded in the provenance" + (f" (note: {note})" if note else "")


def launches_lines(doc: Mapping[str, Any]) -> list[str]:
    """For segments recorded with R42 launches (physics_montage from V11a-2): per segment the run
    and execution, every launch's exit and match, the accepted launch, the replay tool and
    worktree commits, the redress (base tag and commit, patch sha256) and the evidence file."""
    rows = []
    for segment in doc.get("segments") or []:
        recording = segment.get("recording") if isinstance(segment, Mapping) else None
        if not isinstance(recording, Mapping):
            continue
        launches = ", ".join(
            f"{row.get('launch')}: exit {_v(row.get('exit'))} match {_v(row.get('match'))}"
            for row in recording.get("launches") or []
        )
        redress = recording.get("redress")
        if isinstance(redress, Mapping):
            patches = "; ".join(f"{p.get('file')} {p.get('sha256')}" for p in redress.get("patches") or [])
            redress_text = (
                f"{redress.get('version')} base {dig(redress, 'base', 'name')} {dig(redress, 'base', 'commit')};"
                f" patches {patches}"
            )
        else:
            redress_text = "none (archived build)"
        rows.append(
            f"| c{segment.get('capability')} | {_code(segment.get('run_id'))} | {_v(segment.get('execution_index'))} |"
            f" {_cell(launches)} | {_v(recording.get('accepted_launch'))} | {_code(dig(recording, 'replay_tool', 'commit'))} |"
            f" {_code(dig(recording, 'replay_worktree', 'commit'))} | {_cell(redress_text)} |"
            f" {_code(dig(segment, 'event', 'source_file', 'path'))} |"
        )
    if not rows:
        return []
    return [
        "", "Recordings (R42 launches, redress):", "",
        "| segment | run | execution | launches | accepted | replay tool | worktree | redress | evidence |",
        "|---|---|---|---|---|---|---|---|---|", *rows,
    ]  # fmt: skip


def made_from_lines(doc: Mapping[str, Any]) -> list[str]:
    """For a clip made of delivered clips (no recording of its own): which ones, by sha256."""
    lines = []
    for name, block in (doc.get("sources") or {}).items():
        if isinstance(block, Mapping) and isinstance(block.get("mp4"), Mapping):
            lines.append(
                f"`{name}` mp4 sha256 `{block['mp4'].get('sha256')}`, provenance sha256"
                f" `{dig(block, 'provenance_json', 'sha256')}`"
            )
    return lines


def clip_section(title: str, doc: Mapping[str, Any], files: Mapping[str, str]) -> list[str]:
    """One file's README section: file, duration, frames, sha256, decisions, sources, verdicts."""
    output = doc.get("output") or {}
    out = [f"## {title}", ""]
    out += [f"- {what}: `{path}`" for what, path in files.items()]
    out += [
        f"- duration: {output.get('duration_s')} s, {output.get('frames')} frames",
        f"- sha256: `{output.get('sha256')}`",
        f"- generated: {doc.get('generated_at')}",
        "- decisions:",
        *[f"  - {line}" for line in decisions_lines(doc)],
        "- code commits:",
        *[f"  - {line}" for line in commit_lines(doc)],
    ]
    made_from = made_from_lines(doc)
    if made_from:
        out += ["- made from the delivered clips (their episodes and verdicts are under each):"]
        out += [f"  - {line}" for line in made_from]
    found = episodes(doc)
    if found:
        out += ["", "Sources (recorded episodes):", ""]
        out += ["| episode | run | candidate | seed / job seed | recording | stored evidence | replay.json | replay tool / worktree |"]
        out += ["|---|---|---|---|---|---|---|---|"]
        for label, episode, _verdict in found:
            s = episode_source(doc, episode)
            out.append(
                f"| {_cell(label)} | {_code(s['run'])} | {_code(s['candidate'])} |"
                f" {_v(s['seed'])} / {_v(s['job_seed'])} | {_code(s['recording'])} | {_code(s['evidence'])} |"
                f" {_code(s['replay_json'])} | {_code(s['replay_tool'])} / {_code(s['replay_worktree'])} |"
            )
        out += ["", "Verdict comparison (stored vs replay, per recorded episode):", ""]
        out += ["| episode | stored | replay | match |", "|---|---|---|---|"]
        for label, _episode, verdict in found:
            stored, replay, match = verdict_row(verdict)
            out.append(f"| {_cell(label)} | {_cell(stored)} | {_cell(replay)} | {_cell(match)} |")
        out += launches_lines(doc)
    elif not made_from:
        out += ["- recorded episodes: none in the provenance"]
    return [*out, ""]


def windows_section(doc: Mapping[str, Any]) -> list[str]:
    """The demo's windows: part, source clip, source frames, rule, evidence and fallback."""
    out = ["## Overall demo windows", ""]
    out += ["| part | source | source frames | frames | rule | evidence | fallback |", "|---|---|---|---|---|---|---|"]
    for w in dig(doc, "window_rule", "windows") or []:
        evidence = "; ".join(
            f"{role}: {e.get('kind')} t {e.get('t_s')} s ({dig(e, 'file', 'path') or e.get('source')})"
            for role, e in (w.get("evidence") or {}).items()
            if isinstance(e, Mapping)
        )
        fallback = w.get("fallback")
        out.append(
            f"| {_cell(w.get('part'))} | {_cell(w.get('source_clip'))} | {w.get('source_frames')} |"
            f" {w.get('frames')} | {_cell(w.get('rule'))} | {_cell(evidence or 'none')} |"
            f" {_cell('none' if fallback is None else fallback)} |"
        )
    return [*out, ""]


def readme_text(
    demo_doc: Mapping[str, Any], clip_docs: Mapping[str, Mapping[str, Any]], memory: Mapping[str, Any]
) -> str:
    """``final/README.md``: every value from the provenance documents given (the demo's, each
    delivered clip's) and the memory summary (``memory_cut``)."""
    demo_name = Path(str(dig(demo_doc, "output", "path"))).stem
    out = [
        "# SceneLab ISARC 2027 video: final delivery",
        "",
        "Internal document (not on-screen text). Generated by `video/final_delivery.py` from the"
        " provenance JSON next to each file; every value below is read from those files.",
        "",
    ]
    out += clip_section(
        f"Overall demo ({demo_doc.get('clip_id')})",
        demo_doc,
        {"file": f"{demo_name}.mp4", "provenance": f"{demo_name}.json",
         "contact sheet": f"{demo_name}/contact-sheet.png"},
    )  # fmt: skip
    out += [f"- sections (s): {_v(demo_doc.get('sections_seconds'))}", ""]
    for clip_id, doc in clip_docs.items():
        out += clip_section(
            clip_id,
            doc,
            {"file": f"{CLIPS_DIR}/{clip_id}.mp4", "provenance": f"{CLIPS_DIR}/{clip_id}.json",
             "contact sheet": f"{CLIPS_DIR}/{clip_id}-contact-sheet.png"},
        )  # fmt: skip
    out += windows_section(demo_doc)
    out += ["## Cut list", ""]
    for f in memory["failing"]:
        out.append(
            f"- memory clip (U24): {f['task_id']} {f['arm']} round {f['round']} did not reproduce its"
            f" stored verdict in {f['not_reproduced']} of {f['replays']} replays; evidence"
            f" {memory['path']} sha256 {memory['sha256']}"
        )
    out += [
        "",
        "## Notes",
        "",
        "- Internal only, not public before ISARC 3/14.",
        "- R-V43: U26 (no interior still pairs) is for the overall demo only. The single clips"
        " pipe_d_lineage and system_walkthrough are delivered as they were (with their U18 still"
        " pairs), not re-encoded.",
        f"- Every file in `{CLIPS_DIR}/` is a byte copy of the delivered clip, its provenance and its"
        " contact sheet (sha256 checked before and after the copy); the paths inside a copied"
        " provenance name where the clip was made.",
        "",
    ]
    return "\n".join(out)
