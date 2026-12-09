"""One-off exporter (A9; not part of ``make_all``): three facts about the runtime of the paper's runs, read from the old
repository at the refs that the committed data name, into ``data/v4/runtime_facts/runtime_facts.json``.

The old repository (``~/Dev/projects/SceneLab-isarc27``) is read ONLY through ``git -C <repo>`` object commands
(``ls-tree``, ``show <ref>:<path>``, ``log``, ``merge-base --is-ancestor``), never its working tree; nothing is written
to it, and no object is fetched (``GIT_NO_LAZY_FETCH``).  The refs are not typed here: each comes from a committed file
of this repository (``RUNTIME_REFS`` and the setup parameters' refs: file and key), so the output says
where every ref was found; ``named_commits`` audits every other commit under a commit-like key in the committed JSON
files (read where the old repository holds it, classified as runtime ref, harness code, pilot or other).

1. ``enhanced_determinism``: Unity's physics option *Enhanced Determinism* (``m_EnableEnhancedDeterminism`` of
   ``UnityProjectV3/ProjectSettings/DynamicsManager.asset``, the project the runtime lock names as its template) at
   every ref: its blob sha, line number and value (0 = off).  The two WP4-after worktrees were patched commits that
   are not in the repository; their base commit is read and the committed manifest's ``changed_files`` must not list
   the asset (the patch did not touch it).  ``commits_touching_path`` is every commit on any branch that changed the
   asset (``git log --all``), so a ref not listed here has the same file if it descends from the first of them.
2. ``seed``: what the seed of a launch changes, at the mutation batch's head: the job's ``seed`` goes to the Unity
   suite as ``-sceneLabSeed`` together with the frozen perturbation profile (``config/stage31_perturbations.json``),
   the episode refuses to start without the profile, and the profile's per-capability half-ranges of the uniform
   start-up draws (only the capabilities of the mutation batch's parents, every key kept).  The cited lines are found
   by a fixed text that must occur exactly once in the file.
3. ``object_order_fix``: the fix that writes the scene file's objects in a fixed order (the WP4-after manifest's
   ``fix.commits``): each commit's committer date and whether it is an ancestor of the mutation batch's head, and
   whether the fix's new file exists at that head.

Deterministic (no timestamp of the export).  Registered in ``data/MANIFEST.json``.  ``--check`` recomputes and exits 1
naming each difference from the committed file.

    uv run python -m analysis.export_runtime_facts [--old-repo DIR] [--root DIR] [--check]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final, Protocol

from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
OLD_REPO_DEFAULT: Final = Path.home() / "Dev" / "projects" / "SceneLab-isarc27"
OUTPUT_DIR: Final = "data/v4/runtime_facts"
OUTPUT_NAME: Final = "runtime_facts.json"
SCHEMA: Final = "isarc27-runtime-facts/v1"
EXPORTER: Final = "analysis/export_runtime_facts.py"

DYNAMICS: Final = "UnityProjectV3/ProjectSettings/DynamicsManager.asset"
DETERMINISM_KEY: Final = "m_EnableEnhancedDeterminism"
_DETERMINISM_LINE: Final = re.compile(rf"^  {DETERMINISM_KEY}: (\d+)$")
PROFILE: Final = "config/stage31_perturbations.json"
FIX_FILE: Final = "UnityProjectV3/Assets/SceneLabV3/Editor/Build/SceneFileOrderV3.cs"
BATCH: Final = "data/v4/wp1_batch1/mutants_results.json"
PARENTS_RESULTS: Final = "data/v4/wp1_batch1/parents_results.json"
WP4_BEFORE: Final = "data/v4/wp4_before/manifest.json"
WP4_AFTER: Final = "data/v4/wp4_after/manifest-after.json"
SETUP: Final = "data/v4/setup_params/params.json"
# the capabilities of the mutation batch's 8 parents (data/v4/wp1_batch1/mutants_manifest.json rows[*].capability)
PARENT_CAPABILITIES: Final = ("2", "5", "6", "7", "8")
# where a launch's seed goes (fixed text that must occur once in the file at the batch head) -> what the line does
SEED_LINES: Final = (
    ("src/scenelab/stage31/execute.py", '"seed": seed,', "the job file carries the launch's seed"),
    ("scripts/unity_v3_suite.py", 'seed = int(job.get("seed", 0))', "the Unity suite reads the job's seed"),
    ("scripts/unity_v3_suite.py", '"-sceneLabSeed",', "and passes it to the episode"),
    ("scripts/unity_v3_suite.py", '"-sceneLabV3Perturbations",', "with the frozen perturbation profile"),
    ("UnityProjectV3/Assets/SceneLabV3/Tests/PlayMode/ManualEpisodeTests.cs",
     '"-sceneLabV3Perturbations is required: the seed must draw the episode\'s jitter");',
     "an episode without the profile does not start"),
    ("UnityProjectV3/Assets/SceneLabV3/Runtime/Episode/EpisodeRunnerV3.cs",
     "EpisodePerturbationV3.Apply(root, seed, perturbation);", "the episode applies the seed's draws"),
    ("UnityProjectV3/Assets/SceneLabV3/Runtime/Episode/EpisodePerturbationV3.cs",
     "// Seed-owned perturbations of a V3 episode (plan §1: the seed draws the spawn, timing and",
     "the draws: spawn, timing and start-state jitter, written before the episode starts"),
)


class ExportError(ValueError):
    """A ref, file or line is not what the export expects."""


class Repo(Protocol):
    def blob(self, ref: str, path: str) -> str | None: ...

    def text(self, ref: str, path: str) -> str: ...

    def log_path(self, path: str) -> list[tuple[str, str]]: ...

    def is_ancestor(self, ancestor: str, ref: str) -> bool: ...

    def date(self, ref: str) -> str: ...


class GitRepo:
    """The old repository through git object commands only; no lazy fetch, no optional locks."""

    def __init__(self, directory: Path):
        self.directory = directory
        self.env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1"}

    def _run(self, *args: str) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(["git", "-C", str(self.directory), *args], capture_output=True, check=False,
                                  env=self.env)
        except OSError as error:
            raise ExportError(f"cannot run git: {error}") from None

    def _git(self, *args: str) -> str:
        done = self._run(*args)
        if done.returncode != 0:
            raise ExportError(f"git {' '.join(args)}: rc={done.returncode} "
                              f"{done.stderr.decode('utf-8', 'replace').strip()}")
        return done.stdout.decode("utf-8")

    def blob(self, ref: str, path: str) -> str | None:
        rows = self._git("ls-tree", ref, "--", path).splitlines()
        if not rows:
            return None
        meta, _, name = rows[0].partition("\t")
        _mode, kind, sha = meta.split()
        if len(rows) != 1 or kind != "blob" or name != path:
            raise ExportError(f"{ref[:8]}:{path}: ls-tree gives {rows}")
        return sha

    def text(self, ref: str, path: str) -> str:
        return self._git("show", f"{ref}:{path}")

    def log_path(self, path: str) -> list[tuple[str, str]]:
        out = self._git("log", "--all", "--format=%H %cI", "--", path)
        return [tuple(line.split(" ", 1)) for line in out.splitlines()]  # type: ignore[misc]

    def is_ancestor(self, ancestor: str, ref: str) -> bool:
        done = self._run("merge-base", "--is-ancestor", ancestor, ref)
        if done.returncode not in (0, 1):
            raise ExportError(f"git merge-base --is-ancestor {ancestor[:8]} {ref[:8]}: rc={done.returncode}")
        return done.returncode == 0

    def date(self, ref: str) -> str:
        return self._git("log", "-1", "--format=%cI", ref).strip()


def _read(root: Path, rel: str) -> Any:
    return json.loads((root / rel).read_text(encoding="utf-8"))


# A9 fix round 1: the runtime refs of every run set the paper or its data draw on, each from the committed file and
# key that names it: (file, dotted key, the run set).  The setup parameters' refs are added from their own list.
RUNTIME_REFS: Final = (
    (BATCH, "provenance.git_head", "the mutation batch (mutants)"),
    (PARENTS_RESULTS, "provenance.git_head", "the mutation batch (parents)"),
    (WP4_BEFORE, "worktrees.rc3.commit", "the rebuilds before the fix (rc3)"),
    (WP4_BEFORE, "worktrees.site.commit", "the rebuilds before the fix (site)"),
    ("data/v4/wp7_locked/stage31/run_info.json", "git_head", "the re-generation batch (benchmark tasks)"),
    ("data/v4/wp7_locked/site/run_info.json", "git_head", "the re-generation batch (site tasks), run info"),
    ("data/v4/wp7_locked/provenance.json", "segments.site.code_head_cells_ran_on",
     "the re-generation batch (site tasks), the head its cells ran on"),
    ("data/v4/wp6/header.json", "header.head.stage31", "the real-height rerun (benchmark tasks)"),
    ("data/v4/wp6/header.json", "header.head.site", "the real-height rerun (site tasks)"),
    ("data/v4/wp6/provenance.json", "run_info.site.base", "the real-height rerun (site tasks), checkout base"),
    ("data/v4/wp17_s2/header.json", "header.head.site", "the second new-wordings run set"),
    ("data/v4/wp8_frozen/speed.results.json", "provenance.git_head", "the vehicle speed and braking measurements"),
    ("data/v4/wp8v2/rays_only/measured.json", "export_summary.git_head", "the vehicle sweep (second version)"),
    ("data/site/w1-fidelity-recompute.json", "provenance.git_head", "the site fidelity recompute"),
    ("data/figures/fig2/provenance-fig2-t19b.json", "site_head", "the site figure's frames"),  # fix round 2
)
# fix round 2: harness code that launched a Unity project named beside it in the same file: (file, harness key, the
# key of its Unity project's commit); the audit classifies the harness commit by it
HARNESS: Final = (("data/stage31/c04_exec3_relaunch_diag.json", "code.harness_commit", "code.unity_project_commit"),)
# every other commit the committed data name (audit): a 40-hex value under a key like these, in any committed JSON
# file under data/ except the derived files and this export
# (fix round 2: any key ending in _head, _commit or _ref too, e.g. site_head, harness_commit, code_ref)
_NAMED_KEY: Final = re.compile(r"git_head|code_head|tool_head|(^|_)head$|checkout|^base$|(^|_)commit$|(^|_)ref$|^sha$")
PILOT_DYNAMICS: Final = "UnityProject/ProjectSettings/DynamicsManager.asset"


def _at(doc: Any, dotted: str) -> Any:
    for step in dotted.split("."):
        doc = doc[int(step)] if isinstance(doc, list) else doc[step]
    return doc


def ref_sources(root: Path) -> list[dict[str, Any]]:
    """Every runtime ref of ``RUNTIME_REFS`` and of the setup parameters, with the file and key it comes from (a ref
    named twice is kept once, with every source)."""
    found: list[tuple[str, str, str]] = [(_at(_read(root, rel), key), what, f"{rel} {key}")
                                         for rel, key, what in RUNTIME_REFS]
    for i, ref in enumerate(_read(root, SETUP)["refs"]):
        found.append((ref["sha"], f"setup parameters' ref {ref['name']}", f"{SETUP} refs[{i}].sha"))
    out: dict[str, dict[str, Any]] = {}
    for ref, what, source in found:
        if not isinstance(ref, str) or not re.fullmatch(r"[0-9a-f]{40}", ref):
            raise ExportError(f"{source}: {ref!r} is not a full commit sha")
        entry = out.setdefault(ref, {"ref": ref, "used_by": [], "sources": []})
        if what not in entry["used_by"]:
            entry["used_by"].append(what)
        entry["sources"].append(source)
    return [out[ref] for ref in sorted(out)]


def named_commits(root: Path) -> dict[str, list[str]]:
    """Audit: every 40-hex value under a key of ``_NAMED_KEY`` in the committed JSON files under data/ (not derived,
    not this export) -> the first file and key that names it (files and keys in sorted order)."""
    out: dict[str, list[str]] = {}

    def walk(node: Any, path: tuple) -> None:
        if isinstance(node, dict):
            for k in sorted(node):
                walk(node[k], (*path, k))
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, (*path, i))
        elif isinstance(node, str) and re.fullmatch(r"[0-9a-f]{40}", node):
            keys = [p for p in path if isinstance(p, str)]
            if keys and (_NAMED_KEY.search(keys[-1]) or (len(path) > 1 and path[-2] == "head")):
                out.setdefault(node, []).append(".".join(map(str, path)))

    for file in sorted((root / "data").rglob("*.json")):
        rel = file.relative_to(root).as_posix()
        if rel.startswith(("data/derived/", OUTPUT_DIR + "/")):
            continue
        try:
            doc = json.loads(file.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        before = set(out)
        walk(doc, ())
        for sha in set(out) - before:
            out[sha] = [f"{rel} {out[sha][0]}"]
    return {sha: out[sha] for sha in sorted(out)}


def _audit(repo: Repo, root: Path, runtime: set[str]) -> list[dict[str, Any]]:
    harness = {}
    for rel, key, project_key in HARNESS:
        doc = _read(root, rel)
        harness[_at(doc, key)] = {"unity_project": _at(doc, project_key), "source": f"{rel} {key}, {project_key}"}
    rows = []
    for sha, sources in named_commits(root).items():
        row: dict[str, Any] = {"commit": sha, "first_source": sources[0], "runtime_ref": sha in runtime}
        if sha in harness:
            if harness[sha]["unity_project"] not in runtime:
                raise ExportError(f"{sha[:8]}: the harness's Unity project {harness[sha]['unity_project']} is not a "
                                  "runtime ref")
            row["harness"] = harness[sha]
        if not _has_commit(repo, sha):
            row["status"] = "not in the old repository"
        elif repo.blob(sha, DYNAMICS) is not None:
            row |= {"status": "read", "project": "UnityProjectV3", **determinism_at(repo, sha)}
        elif repo.blob(sha, PILOT_DYNAMICS) is not None:
            row |= {"status": "read", "project": "UnityProject (pilot)", **determinism_at(repo, sha, PILOT_DYNAMICS)}
        else:
            row["status"] = "no project settings"
        row["role"] = ("runtime ref" if row["runtime_ref"] else "harness code" if sha in harness
                       else "pilot" if row.get("project") == "UnityProject (pilot)" else "other named commit")
        rows.append(row)
    return rows


def determinism_at(repo: Repo, ref: str, path: str = DYNAMICS) -> dict[str, Any]:
    blob = repo.blob(ref, path)
    if blob is None:
        raise ExportError(f"{ref[:8]}: no {path}")
    hits = [(n, int(m.group(1))) for n, line in enumerate(repo.text(ref, path).splitlines(), 1)
            if (m := _DETERMINISM_LINE.match(line))]
    if len(hits) != 1:
        raise ExportError(f"{ref[:8]}:{path}: {len(hits)} lines for {DETERMINISM_KEY}, not one")
    (line, value), = hits
    return {"blob": blob, "line": line, "value": value}


def enhanced_determinism(repo: Repo, root: Path) -> dict[str, Any]:
    refs = []
    for entry in ref_sources(root):
        refs.append({**entry, **determinism_at(repo, entry["ref"])})
    patched = []
    for name, wt in sorted(_read(root, WP4_AFTER)["worktrees"].items()):
        if DYNAMICS in wt["changed_files"]:
            raise ExportError(f"{WP4_AFTER} worktrees.{name}: the patch changed {DYNAMICS}")
        patched.append({"worktree": name, "commit": wt["commit"], "base": wt["base"],
                        "commit_in_repository": _has_commit(repo, wt["commit"]),
                        "changed_files_include_path": False,
                        "source": f"{WP4_AFTER} worktrees.{name} (base, commit, changed_files)",
                        "base_setting": determinism_at(repo, wt["base"])})
    commits = [{"commit": c, "date": d} for c, d in repo.log_path(DYNAMICS)]
    if not commits:
        raise ExportError(f"no commit touches {DYNAMICS}")
    audit = _audit(repo, root, {r["ref"] for r in refs})
    missing_runtime = [a["commit"] for a in audit if a["runtime_ref"] and a["status"] != "read"]
    if missing_runtime or not {r["ref"] for r in refs} <= {a["commit"] for a in audit}:
        raise ExportError(f"a runtime ref is not read in the audit: {missing_runtime}")
    values = ({r["value"] for r in refs} | {p["base_setting"]["value"] for p in patched}
              | {a["value"] for a in audit if a["status"] == "read"})
    return {
        "path": DYNAMICS, "key": DETERMINISM_KEY, "meaning": "0 = off, 1 = on (Unity's physics Enhanced Determinism)",
        "refs": refs, "wp4_after_worktrees": patched, "commits_touching_path": commits,
        "named_commits": audit,
        "named_commits_counts": {status: sum(a["status"] == status for a in audit)
                                 for status in ("read", "not in the old repository", "no project settings")},
        "named_commits_pilot": sum(a.get("project") == "UnityProject (pilot)" for a in audit),
        "named_commits_roles": {role: sum(a["role"] == role for a in audit)
                                for role in ("runtime ref", "harness code", "pilot", "other named commit")},
        "values": sorted(values),
    }


def _has_commit(repo: Repo, ref: str) -> bool:
    try:
        repo.date(ref)
    except ExportError:
        return False
    return True


def _line_of(text: str, fixed: str, where: str) -> int:
    lines = [n for n, line in enumerate(text.splitlines(), 1) if fixed in line]
    if len(lines) != 1:
        raise ExportError(f"{where}: {fixed!r} occurs on {len(lines)} lines, not one")
    return lines[0]


def seed_facts(repo: Repo, head: str) -> dict[str, Any]:
    lines = []
    for path, fixed, what in SEED_LINES:
        blob = repo.blob(head, path)
        if blob is None:
            raise ExportError(f"{head[:8]}: no {path}")
        lines.append({"path": path, "blob": blob, "line": _line_of(repo.text(head, path), fixed, f"{head[:8]}:{path}"),
                      "what": what})
    blob = repo.blob(head, PROFILE)
    if blob is None:
        raise ExportError(f"{head[:8]}: no {PROFILE}")
    profile = json.loads(repo.text(head, PROFILE))
    caps = profile["capabilities"]
    missing = [c for c in PARENT_CAPABILITIES if c not in caps]
    if missing:
        raise ExportError(f"{PROFILE}: no entry for capabilities {missing}")
    return {"ref": head, "source": f"{BATCH} provenance.git_head", "lines": lines,
            "profile": {"path": PROFILE, "blob": blob, "schema_version": profile["schema_version"],
                        "description": profile["description"],
                        "capabilities": {c: caps[c] for c in PARENT_CAPABILITIES}}}


def object_order_fix(repo: Repo, root: Path, head: str) -> dict[str, Any]:
    fix = _read(root, WP4_AFTER)["fix"]
    commits = [{"commit": c, "date": repo.date(c), "ancestor_of_batch_head": repo.is_ancestor(c, head)}
               for c in fix["commits"]]
    return {"source": f"{WP4_AFTER} fix.commits", "switch": fix["switch"], "commits": commits,
            "batch_head": head, "file": FIX_FILE, "file_at_batch_head": repo.blob(head, FIX_FILE) is not None}


def collect(repo: Repo, root: Path) -> dict[str, Any]:
    heads = {_read(root, rel)["provenance"]["git_head"] for rel in (BATCH, PARENTS_RESULTS)}
    if len(heads) != 1:
        raise ExportError(f"the mutation batch's mutants and parents ran at different heads {sorted(heads)}")
    head = heads.pop()
    return {"schema": SCHEMA, "repo": REPO_SLUG, "exporter": EXPORTER,
            "enhanced_determinism": enhanced_determinism(repo, root), "seed": seed_facts(repo, head),
            "object_order_fix": object_order_fix(repo, root, head)}


def _dump(doc: Mapping) -> str:
    return json.dumps(doc, indent=2, sort_keys=True, allow_nan=False) + "\n"


def write(doc: Mapping, root: Path) -> Path:
    out = root / OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    path = out / OUTPUT_NAME
    path.write_text(_dump(doc), encoding="utf-8", newline="\n")
    refs = ", ".join(r["ref"] for r in doc["enhanced_determinism"]["refs"])
    add_entry(root / "data/MANIFEST.json", path, repo=REPO_SLUG, ref=f"old repository at {refs}",
              original_path=f"{DYNAMICS}, {PROFILE} and the seed's code lines, read with git show at the refs of "
                            "the file", extra={"exporter": EXPORTER})
    return path


def differences(doc: Mapping, committed: Mapping, where: str = "") -> list[str]:
    if isinstance(doc, Mapping) and isinstance(committed, Mapping):
        out = []
        for key in sorted(set(doc) | set(committed)):
            if key not in doc or key not in committed:
                out.append(f"{where}/{key}: only in {'the export' if key in doc else 'the committed file'}")
            else:
                out += differences(doc[key], committed[key], f"{where}/{key}")
        return out
    if isinstance(doc, Sequence) and isinstance(committed, Sequence) and not isinstance(doc, str):
        if len(doc) != len(committed):
            return [f"{where}: {len(doc)} items, committed {len(committed)}"]
        return [d for i, (a, b) in enumerate(zip(doc, committed, strict=True)) for d in differences(a, b, f"{where}[{i}]")]
    return [] if doc == committed else [f"{where}: {doc!r}, committed {committed!r}"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--old-repo", type=Path, default=OLD_REPO_DEFAULT)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        doc = collect(GitRepo(args.old_repo), args.root)
    except ExportError as error:
        print(f"export_runtime_facts: {error}", file=sys.stderr)
        return 1
    if args.check:
        diff = differences(doc, _read(args.root, f"{OUTPUT_DIR}/{OUTPUT_NAME}"))
        for line in diff:
            print(f"export_runtime_facts: {line}", file=sys.stderr)
        return 1 if diff else 0
    path = write(doc, args.root)
    print(f"export_runtime_facts: {len(doc['enhanced_determinism']['refs'])} refs -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
