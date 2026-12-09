"""Lane C's redress deliveries (task 19 brief §3, U27): import one into this repository, apply it in
the lane's own clone of the old repository, and the preflight a redressed worktree must pass.

    python -m video.redress import-delivery v1
    python -m video.redress apply v1 --target rc3|site
    python -m video.redress check v1 --target rc3|site --stored-template <sha256>
    python -m video.redress editmode-command v1 --target rc3 [--filter <EditMode test filter>]
    python -m video.redress record-wp1 --worktree <capture worktree> --tip <redress tip> [--version v2] [--out apply-wp1.json]

The delivery format is Lane C's ``/mnt/cold/scenelab-isarc27/redress/FORMAT.md`` (read only; v1 has
sha256 ``KNOWN_FORMATS["FORMAT.md"]``). Its entry point is ``v<N>/MANIFEST.json``
(``isarc27-redress-delivery/v1``), which names the format it follows; an unknown schema, format or
format file refuses. Nothing of Lane C's is ever run: an ``apply/apply.sh`` is recorded (present,
sha256) and copied as text, never executed.

``import-delivery v<N>``:

* ``SHA256SUMS`` must be exactly what ``sha256sum -c`` accepts (``<hex>  <path>``, LF, sorted by
  path, no blank line) and cover every other file of ``v<N>/``; every sha256 must match, and the
  manifest's patch sha256 must agree with it. A tampered, unlisted or missing file, or a link,
  refuses the whole import before anything is written;
* refused outright (FORMAT §5): any file with A02 bytes (its sha256 in the A02 hash record), Unity
  ``Library/ Temp/ Logs/ UserSettings/``, ``var/ws``, ``.venv``, raw run evidence (telemetry,
  contacts, safety/joint/step logs, receipts, frames);
* each patch: UTF-8 text, numbered as the manifest says, and touching none of: a path
  of the A02 hash record (paths are parsed from the ``diff --git``, ``---``/``+++`` and rename/copy
  lines, unquoting git's ``"a/..."`` form with its octal escapes, so ``Starter Assets/...`` is
  seen), the A02 install target ``A02_TARGET_DIR`` and its generated files (they come only from
  ``a02_install``), ``config/`` or ``benchmarks/`` except ``config/runtime.v3.lock.json`` (R40);
  ``--full-index`` enforced (every ``index`` line two 40-hex ids), each added file's id equal to the
  git blob of the content the patch adds, and no new blob equal to an A02 file's (the git blob id
  of every A02 file is computed from ``/data``, read only), so A02 bytes are refused under any path;
  binary blocks (``GIT binary patch``, ruling R-V50: FORMAT §3.2 carries CC0 assets in git) only for
  a file the manifest lists as an in-git asset of that branch: the literal is decoded (base85 +
  zlib) or the delta applied to its base blob (from earlier in the series, else ``git cat-file`` in
  the lane clone, read only; a missing base refuses), and the bytes must be the index line's blob,
  not an A02 file, and the file's last content in the series the asset's sha256; a binary change
  without its bytes, or an unlisted binary file, refuses. A corrupt zlib stream, a truncated delta
  or one that writes past its declared size refuses; nothing is inflated or rebuilt past the
  declared size or ``MAX_BINARY_BYTES`` (512 MiB). All of it before anything is copied or applied;
  every git call runs with ``GIT_NO_LAZY_FETCH=1`` (git >= 2.44 required): the lane clone is
  blobless, and a missing object is a refusal, never a network fetch;
* the manifest's required fields (FORMAT §3), the in-git-false assets against ``a02_install``,
  ``generated`` only in the ignored A02 folder, ``refs/refs.json`` and ``compare/index.json``
  well-formed (a compare file must be in the delivery);
* text files are copied verbatim to ``video/redress/v<N>/`` (sha256 checked after the copy); files
  with an asset extension (the comparison PNGs) or binary content are referenced by path and sha256
  in ``video/redress/v<N>.import.json``, never committed. The record also holds the format, the
  manifest's sha256, every patch (n, file, sha256, subject, result_tree), the apply script's
  presence and sha256, ``refs/refs.json`` (every launch's verdict, the used launch, the R42 check)
  and ``compare/index.json``. Re-importing is a no-op; an import that differs is refused.

``apply v<N> --target rc3|site`` (in ``WORKTREES_ROOT/.repo`` only): the branch's ``base_commit``
must be the archived commit (rc3 aacb7a96, site 002a0e58; refs are hints and are only recorded);
a new local branch ``video/redress-v<N>-<target>`` in a new worktree
``WORKTREES_ROOT/redress-v<N>-<target>``; each patch in ``NNNN`` order with ``git am
--keep-non-patch`` (fixed committer, committer date = author date) and ``HEAD^{tree}`` checked
against its ``result_tree``, the last against ``final_tree`` (commit ids differ from C's by design).
The site series is applied alone on the site base. Then: the changed paths (git's own list) and
every changed blob are checked again for A02 content, the A02 install target and ``config/``; the
runtime lock's sha256 at base and HEAD and the base template are the manifest's; ``a02_install``
copies every file from ``/data`` (read only; sha256 before and after), writes the ``generated``
files from the manifest's text, requires the target directory to hold exactly those files and the
manifest's ``git_ignored_by`` to be what ignores them (``git check-ignore -v``), and the worktree's
template must then be the manifest's ``template_sha256.redress``. The ``config/``/``benchmarks/``
diffstat (by path and count) and every in-git asset's sha256 at HEAD are the manifest's.
The record ``VIDEO_ROOT/raw/redress/v<N>/apply-<target>.json`` holds all of it. A failure after
the worktree exists writes ``apply-<target>.failed.json`` and leaves the worktree for inspection;
to retry, remove it (``git -C .repo worktree remove --force <path>``, ``git -C .repo branch -D
<branch>``) and the failed record. Nothing is ever pushed.

``check`` / ``check_worktree`` (the preflight ``replay_v3 --redress-record`` runs): HEAD is the
record's and the tree is clean; the base is the archived commit and its template (from git objects)
is the archived run's and the manifest's; the commits since the base are exactly the manifest's
patches (each commit's tree = its ``result_tree``, the patch files' sha256 = manifest = SHA256SUMS =
record), HEAD's tree is ``final_tree``; untracked or ignored files under the template are exactly
the A02 install set (``git status --ignored``), each with its sha256; and the template on disk is
``template_sha256.redress``, which replay_v3 compares with the worktree it builds.

With ``tip`` (``replay_v3 --wp10 --redress-record R --capture-patch-base <redress tip>``) the worktree is the redress tip
plus the WP10 capture commits: the checks above run against the tip instead of HEAD, the worktree need only belong to
the apply record's repository, and the template on disk is not the manifest's (it carries the capture patch): the tip's
template from git objects plus the A02 install set is (see ``check_worktree``); ``replay_v3.check_capture_patch`` then
checks the capture commits and the template at HEAD, computed the same way.

The v4-frozen base (the WP1 parents, ``V4_BASE``) has no series of Lane C's: the site series of v2 was applied on it by
``git am --3way`` (outside this tool). ``record-wp1`` writes its apply record (target ``wp1``, ``derived_from`` the site
series) after ``check_worktree`` passes on the worktree, and ``check_worktree`` for such a record (``_check_v4``, against a
redress tip only) checks: the base is ``V4_BASE`` and its template (git objects) is the archived run's and the record's; the
commits since the base are the series' patches (each patch file's sha256 = manifest = SHA256SUMS = record, each commit's
subject the patch's); the tree delta from the base to the tip equals the delta of the site series on its own base (git's raw
listing, the runtime lock left out) and the record's; the A02 install set as above; the redress template, COMPUTED here
(git objects at the tip plus the install set; there is no manifest value) equals the record's, which is what a replay records
(and whether it is also Lane C's site template: ``equals_site_manifest_redress``); and the runtime lock the delta leaves out:
``config/runtime.v3.lock.json`` at the base and at the tip has the sha256 of the manifest's series (``runtime_v3_lock``) and of
the record, and the tip's pins the computed redress template.

``editmode-command`` prints (never runs) the command for Lane C's physics-dump EditMode test in the
redressed worktree (R42 item 4); V11b runs it under the worker lock.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

from video import preflight, replay_common
from video.frames import file_sha256

SCHEMA_DELIVERY: Final = "isarc27-redress-delivery/v1"
SCHEMA_ASSETS: Final = "isarc27-redress-assets/v1"
SCHEMA_IMPORT: Final = "isarc27-video-redress-import/v2"
SCHEMA_APPLY: Final = "isarc27-video-redress-apply/v2"
# the format files a manifest may name, with their sha256 (read beside the deliveries)
KNOWN_FORMATS: dict[str, str] = {
    "FORMAT.md": "4469a45b44136e52a8543175240a2f9af791543ed4a0bf6856303c2dc1dbd9af"
}
DELIVERY_ROOT: Final = Path("/mnt/cold/scenelab-isarc27/redress")
CLONE_ROOT: Final = Path(__file__).resolve().parents[1]
IMPORT_DIR: Final = "video/redress"  # relative to this clone
A02_HASHES: Path = Path("/data/scenelab-assets/admitted/unity-starter-assets-thirdperson.hashes.json")
ASSET_SOURCE_ROOTS: tuple[Path, ...] = (Path("/data/scenelab-assets"),)
A02_TARGET_DIR: Final = "UnityProjectV3/Assets/SceneLabV3/Redress/ThirdParty/A02"
ALLOWED_CONFIG_CHANGES: Final = frozenset({"config/runtime.v3.lock.json"})
RUNTIME_LOCK: Final = "config/runtime.v3.lock.json"
WORKTREES_ROOT: Path = Path.home() / "Dev" / "projects" / "SceneLab-video"
LANE_REPO_NAME: Final = ".repo"
PROJECT_DIR: Final = "UnityProjectV3"  # the template the Stage 3.1 / site suites build
TEMPLATE_DIRS: Final = ("Assets", "Packages", "ProjectSettings")
SUMS_NAME: Final = "SHA256SUMS"
MANIFEST_NAME: Final = "MANIFEST.json"
ASSETS_MANIFEST: Final = "assets/MANIFEST-assets.json"
APPLY_SCRIPT: Final = "apply/apply.sh"
COMMITTER: Final = ("SceneLab video lane", "video-lane@scenelab.invalid")
MAX_BINARY_BYTES: Final = 512 * 1024 * 1024  # no binary in a delivery is inflated or rebuilt past this
NO_LAZY_FETCH: Final = {"GIT_NO_LAZY_FETCH": "1"}  # reads of the blobless lane clone never go to the network
VERSION_PATTERN: Final = re.compile(r"v[1-9][0-9]*")
HEX40: Final = re.compile(r"[0-9a-f]{40}")
HEX64: Final = re.compile(r"[0-9a-f]{64}")
# Never committed: Unity and media assets (comparison images included), referenced instead.
ASSET_EXTENSIONS: Final = frozenset(
    {
        ".fbx", ".anim", ".png", ".jpg", ".jpeg", ".tga", ".psd", ".exr", ".hdr", ".tif",
        ".tiff", ".bmp", ".gif", ".webp", ".mat", ".prefab", ".asset", ".controller",
        ".overridecontroller", ".mask", ".unity", ".mesh", ".obj", ".blend", ".physicmaterial",
        ".cubemap", ".wav", ".mp3", ".ogg", ".mp4", ".mov", ".ttf", ".otf", ".unitypackage",
        ".zip", ".gz", ".tar", ".7z",
    }
)  # fmt: skip
# FORMAT §5: never in a delivery
FORBIDDEN_DIRS: Final = frozenset({"Library", "Temp", "Logs", "UserSettings", ".venv", "ShaderCache"})
EVIDENCE_NAMES: Final = frozenset(
    {
        "actors.csv", "rotations.csv", "telemetry.csv", "contacts.jsonl", "preroll_contacts.jsonl",
        "safety_events.jsonl", "joint_events.jsonl", "humanoid_steps.jsonl", "actuator_steps.jsonl",
        "episode_receipt.json", "build_receipt.json", "build_manifest.json", "job.json", "frames.json",
    }
)  # fmt: skip
FRAME_NAME: Final = re.compile(r"frame_\d+\.png")


@dataclass(frozen=True)
class Base:
    """Where a target's series applies: the archived commit (binding) and ref names (hints)."""

    refs: tuple[str, ...]
    commit: str
    name: str


BASES: dict[str, Base] = {
    "rc3": Base(("refs/tags/stage31-rc3",), "aacb7a9636bc293e814bcfeaf690f107b11ea83c", "stage31-rc3"),
    "site": Base(
        ("refs/tags/archive/isarc27/site-tasks", "refs/remotes/origin/isarc27/site-tasks"),
        "002a0e581220112ee14cf29c18e9beaf13871b2d",
        "archive/isarc27/site-tasks",
    ),
}  # fmt: skip


# Round 7 (the v4-frozen base of the WP1 parents). Lane C's manifest has no series for it: the site series (v2) was applied on it
# by ``git am --3way`` (outside this tool), so its redress is checked another way (``check_worktree`` with target ``wp1``): the
# base is this commit and its template the archived one, the redress commits are the site series' (by subject and patch file) and
# their tree delta is the site series' delta (``tree_delta``, the runtime lock excluded), and the redressed template is computed
# here (git objects plus the A02 install set), not read from a manifest.
V4_TARGET: Final = "wp1"
V4_SERIES: Final = "site"  # the series of the delivery the v4 redress is made of
V4_BASE: Final = Base((), "ad5085f545745818b2d85d644a732ad4982c9b79", "wp1-frozen")
V4_TEMPLATE_ORIGIN: Final = (
    "computed by video.redress: the redress tip's template from git objects plus the A02 install set; Lane C's manifest has no "
    "redress template for the v4 base"
)


class RedressRefused(ValueError):
    """A delivery, an apply or a redressed worktree that does not check out: nothing is guessed."""


# =============================================================================================
# small helpers
# =============================================================================================


MIN_GIT_NO_LAZY_FETCH: Final = (2, 44)  # GIT_NO_LAZY_FETCH exists from git 2.44 on
_git_checked: list[bool] = []


def require_no_lazy_fetch_git() -> None:
    """Refuse a git older than 2.44: it would ignore ``GIT_NO_LAZY_FETCH`` and fetch missing blobs of
    the blobless lane clone from the network without a word."""
    if _git_checked:
        return
    try:
        version = replay_common.run_git(Path("."), "--version")
    except replay_common.GitError as exc:
        raise RedressRefused(f"git --version failed: {exc}") from exc
    match = re.search(r"(\d+)\.(\d+)", str(version))
    if not match or (int(match.group(1)), int(match.group(2))) < MIN_GIT_NO_LAZY_FETCH:
        raise RedressRefused(f"{version}: video.redress needs git >= 2.44 (GIT_NO_LAZY_FETCH)")
    _git_checked.append(True)


def _git(root: Path, *args: str, stdin: bytes | None = None, env: Mapping[str, str] | None = None, binary: bool = False) -> Any:
    """``replay_common.run_git`` with ``GIT_NO_LAZY_FETCH=1`` on every call (the lane clone is
    blobless: a missing object is an error here, never a network fetch) and its failure as
    RedressRefused."""
    require_no_lazy_fetch_git()
    try:
        return replay_common.run_git(Path(root), *args, stdin=stdin, env={**dict(env or {}), **NO_LAZY_FETCH}, binary=binary)
    except replay_common.GitError as exc:
        raise RedressRefused(str(exc)) from exc


def check_version(version: str) -> str:
    if not VERSION_PATTERN.fullmatch(str(version)):
        raise RedressRefused(f"a delivery version is v<N> (v1, v2, ...), not {version!r}")
    return version


def check_target(target: str) -> Base:
    if target not in BASES:
        raise RedressRefused(f"target must be one of {sorted(BASES)}, not {target!r}")
    return BASES[target]


def canonical_sha256(value: Any) -> str:
    """``scenelab.contracts.common.hash_json``: sha256 of sorted-key, compact, UTF-8 JSON."""
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _relative(path: str, what: str) -> str:
    """A normalized relative POSIX path (no ``..``, not absolute), or RedressRefused."""
    if not isinstance(path, str) or not path or path.startswith("/") or "\\" in path:
        raise RedressRefused(f"{what}: {path!r} is not a relative path")
    if any(p in ("", ".", "..") for p in path.split("/")):
        raise RedressRefused(f"{what}: {path!r} is not a normalized relative path")
    return path


def _below(path: str, roots: Iterable[Path]) -> bool:
    return isinstance(path, str) and os.path.isabs(path) and any(
        os.path.commonpath([str(r), os.path.normpath(path)]) == str(r) for r in roots
    )


def _under(path: str, directory: str) -> bool:
    return path == directory or path.startswith(directory.rstrip("/") + "/")


def parse_sums(text: str) -> dict[str, str]:
    """``SHA256SUMS`` exactly as FORMAT §4 and ``sha256sum -c`` want it: ``<64 lowercase hex><two
    spaces><relative path>`` per line, LF, sorted by path (byte order), no blank line."""
    if not text.endswith("\n") or "\r" in text:
        raise RedressRefused(f"{SUMS_NAME} must be LF lines ending in a newline")
    sums: dict[str, str] = {}
    for number, line in enumerate(text[:-1].split("\n"), 1):
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if not match:
            raise RedressRefused(f"{SUMS_NAME} line {number} is not '<sha256>  <path>': {line!r}")
        path = _relative(match.group(2), f"{SUMS_NAME} line {number}")
        if path in sums:
            raise RedressRefused(f"{SUMS_NAME} lists {path} twice")
        sums[path] = match.group(1)
    names = list(sums)
    if [n.encode() for n in names] != sorted(n.encode() for n in names):
        raise RedressRefused(f"{SUMS_NAME} is not sorted by path")
    return sums


def read_sums(path: Path) -> dict[str, str]:
    """``parse_sums`` of the file's bytes (no newline translation: CR is refused)."""
    try:
        return parse_sums(Path(path).read_bytes().decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise RedressRefused(f"{path} is not UTF-8") from exc


def list_files(root: Path) -> list[str]:
    """Every regular file below ``root`` (relative POSIX paths, sorted); a link or anything else
    that is not a regular file or directory refuses."""
    found = []
    for directory, dirnames, filenames in os.walk(root, followlinks=False):
        for name in [*dirnames, *filenames]:
            if (Path(directory) / name).is_symlink():
                raise RedressRefused(f"{Path(directory) / name} is a link: plain files only")
        for name in filenames:
            path = Path(directory) / name
            if not path.is_file():
                raise RedressRefused(f"{path} is not a regular file")
            found.append(path.relative_to(root).as_posix())
    return sorted(found)


def load_a02(path: Path) -> dict[str, str]:
    """The A02 hash record (read only): {path relative to the install source: sha256}."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RedressRefused(f"cannot read the A02 hash record {path}: {exc}") from exc
    if not isinstance(data, dict) or not data or not all(isinstance(v, str) for v in data.values()):
        raise RedressRefused(f"{path} is not a {{path: sha256}} mapping")
    return {str(k): str(v) for k, v in data.items()}


def is_text(data: bytes) -> bool:
    if b"\x00" in data:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def git_blob_id(data: bytes) -> str:
    """The git object id (sha1) of a blob with these bytes."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def copy_verified(source: Path, dest: Path, sha256: str) -> None:
    """Copy ``source`` to ``dest`` (refused when they are the same file, or the source is not
    ``sha256``) via ``<dest>.tmp``; the moved ``dest`` is checked again (removed on a mismatch)."""
    source, dest = Path(source), Path(dest)
    if os.path.realpath(source) == os.path.realpath(dest):
        raise RedressRefused(f"{dest} is its own source")
    if file_sha256(source) != sha256:
        raise RedressRefused(f"{source} does not have sha256 {sha256}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_name(dest.name + ".tmp")
    try:
        shutil.copyfile(source, temp)
        os.replace(temp, dest)
    finally:
        temp.unlink(missing_ok=True)
    if file_sha256(dest) != sha256:
        dest.unlink()
        raise RedressRefused(f"the copy {dest} does not have sha256 {sha256}")


def _write_atomic(path: Path, text: str) -> None:
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)


# =============================================================================================
# patches: the paths they touch, as git writes them
# =============================================================================================

_ESCAPES: Final = {"n": 10, "t": 9, '"': 34, "\\": 92, "a": 7, "b": 8, "f": 12, "r": 13, "v": 11}


def unquote_path(token: str) -> str:
    """A path as git prints it: plain, or C-quoted (``"a/Starter Assets/\\303\\251.meta"``) with
    escapes and octal bytes (UTF-8)."""
    token = token.rstrip("\t")
    if not (len(token) >= 2 and token[0] == '"' and token[-1] == '"'):
        return token
    body, out, i = token[1:-1], bytearray(), 0
    while i < len(body):
        char = body[i]
        if char == "\\" and i + 1 < len(body):
            nxt = body[i + 1]
            if nxt in "01234567":
                out.append(int(body[i + 1 : i + 4], 8))
                i += 4
                continue
            out.append(_ESCAPES.get(nxt, ord(nxt)))
            i += 2
            continue
        out += char.encode("utf-8")
        i += 1
    return out.decode("utf-8", "replace")


def _strip_side(path: str) -> str | None:
    if path == "/dev/null":
        return None
    return path[2:] if path[:2] in ("a/", "b/") else path


def _quoted_token(text: str) -> tuple[str, str]:
    """The C-quoted token at the start of ``text`` and the rest after it."""
    i = 1
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == '"':
            return text[: i + 1], text[i + 1 :].lstrip(" ")
        i += 1
    raise RedressRefused(f"unterminated quoted path: {text!r}")


def _header_paths(rest: str) -> list[str]:
    """The two paths of ``diff --git <a> <b>``, quoted or plain (plain paths with spaces are read
    as two equal halves, which is what git writes without a rename)."""
    if rest.startswith('"'):
        first, second = _quoted_token(rest)
        return [unquote_path(first), unquote_path(second)]
    if ' "b/' in rest:
        first, _, second = rest.partition(' "b/')
        return [first, unquote_path('"b/' + second)]
    half = (len(rest) - 1) // 2
    if len(rest) % 2 == 1 and rest[half] == " " and rest[2:half] == rest[half + 3 :]:
        return [rest[:half], rest[half + 1 :]]
    first, _, second = rest.partition(" b/")
    return [first, "b/" + second]


def patch_paths(text: str) -> set[str]:
    """Every path a ``git format-patch`` file touches, from the ``diff --git`` headers, the
    ``---``/``+++`` lines and ``rename``/``copy`` from/to lines, unquoted."""
    paths: set[str] = set()
    in_header = False  # between ``diff --git`` and the first hunk: where git writes paths
    for line in text.split("\n"):
        candidates: list[str] = []
        if line.startswith("diff --git "):
            in_header = True
            candidates = _header_paths(line[len("diff --git ") :])
        elif line.startswith("@@") or not in_header:
            in_header = False
            continue
        elif line.startswith(("--- ", "+++ ")):
            candidates = [unquote_path(line[4:])]
        else:
            match = re.match(r"(?:rename|copy) (?:from|to) (.+)$", line)
            if match:
                candidates = [unquote_path(match.group(1))]
        for candidate in candidates:
            path = _strip_side(unquote_path(candidate))
            if path:
                paths.add(path)
    return paths


FULL_INDEX: Final = re.compile(r"index [0-9a-f]{40}\.\.[0-9a-f]{40}(?: [0-7]{6})?")
ZERO_ID: Final = "0" * 40


def diff_blocks(text: str) -> list[list[str]]:
    """The lines of each ``diff --git`` block of a patch (the commit message before the first one
    is dropped)."""
    blocks: list[list[str]] = []
    for line in text.split("\n"):
        if line.startswith("diff --git "):
            blocks.append([line])
        elif blocks:
            blocks[-1].append(line)
    return blocks


def added_content(block: Sequence[str]) -> bytes | None:
    """The bytes of a file a block adds (``new file mode``), rebuilt from its one hunk
    (``@@ -0,0 +1,N @@``, N ``+`` lines, ``\\ No newline at end of file``); b"" for an empty new
    file; None when the block is not a new text file."""
    if not any(line.startswith("new file mode") for line in block):
        return None
    if any(line.startswith("GIT binary patch") for line in block):
        return None  # a binary new file: ``binary_content`` rebuilds it
    hunks = [i for i, line in enumerate(block) if line.startswith("@@")]
    if not hunks:
        return b""
    match = re.match(r"@@ -0,0 \+1(?:,(\d+))? @@", block[hunks[0]])
    if len(hunks) != 1 or not match:
        raise ValueError("a new file's diff is not one @@ -0,0 +1,N @@ hunk")
    count = int(match.group(1) or 1)
    out: list[str] = []
    no_newline = False
    for line in block[hunks[0] + 1 :]:
        if len(out) == count:
            no_newline = line.startswith("\\ No newline at end of file")
            break
        if not line.startswith("+"):
            raise ValueError("a new file's hunk has a line that is not an added line")
        out.append(line[1:])
    if len(out) != count:
        raise ValueError(f"a new file's hunk has {len(out)} of its {count} lines")
    text = "\n".join(out) + ("" if no_newline else "\n")
    return text.encode("utf-8")


@dataclass
class BinaryContext:
    """What a series' binary blocks are checked against (R-V50): the in-git assets the manifest
    lists for this target ({repo_path: sha256}), a reader of base blobs from the lane clone (read
    only), the blobs earlier patches of the series produced, and the last content per path."""

    assets: Mapping[str, str]
    read_blob: Callable[[str], bytes | None]
    produced: dict[str, bytes]
    last: dict[str, str]


def _b85_hunk(lines: Sequence[str]) -> tuple[str, int, bytes]:
    """The first hunk of a ``GIT binary patch``: kind (literal/delta), inflated size, and the
    inflated bytes (git's base85 lines, each led by a length character, then zlib)."""
    import base64
    import zlib

    match = re.fullmatch(r"(literal|delta) (\d+)", lines[0]) if lines else None
    if not match:
        raise ValueError(f"no literal/delta line after 'GIT binary patch': {lines[:1]!r}")
    declared = int(match.group(2))
    if declared > MAX_BINARY_BYTES:
        raise ValueError(f"the {match.group(1)} hunk declares {declared} bytes, over the {MAX_BINARY_BYTES} cap")
    raw = bytearray()
    for line in lines[1:]:
        if not line:
            break
        first = line[0]
        length = ord(first) - ord("A") + 1 if "A" <= first <= "Z" else ord(first) - ord("a") + 27
        raw += base64.b85decode(line[1:])[:length]
    try:  # never inflate past the declared size (one byte more shows an overrun)
        inflater = zlib.decompressobj()
        data = inflater.decompress(bytes(raw), declared + 1)
        if not inflater.eof and len(data) <= declared:
            raise ValueError("the zlib stream is truncated")
    except zlib.error as exc:
        raise ValueError(f"the {match.group(1)} hunk is not a zlib stream: {exc}") from exc
    if len(data) > declared:
        raise ValueError(f"the {match.group(1)} hunk inflates to more than its declared {declared} bytes")
    if len(data) != declared:
        raise ValueError(f"the {match.group(1)} hunk inflates to {len(data)} bytes, not {declared}")
    return match.group(1), declared, data


def apply_delta(base: bytes, delta: bytes) -> bytes:
    """git's binary delta (pack delta format) applied to ``base``."""
    i = 0

    def varint() -> int:
        nonlocal i
        value = shift = 0
        while True:
            byte = delta[i]
            i += 1
            value |= (byte & 0x7F) << shift
            shift += 7
            if not byte & 0x80:
                return value

    if varint() != len(base):
        raise ValueError("the delta's source size is not the base blob's")
    size = varint()
    if size > MAX_BINARY_BYTES:
        raise ValueError(f"the delta declares {size} bytes, over the {MAX_BINARY_BYTES} cap")
    out = bytearray()
    while i < len(delta):
        op = delta[i]
        i += 1
        if op & 0x80:
            offset = length = 0
            for k in range(4):
                if op & (1 << k):
                    offset |= delta[i] << (8 * k)
                    i += 1
            for k in range(3):
                if op & (0x10 << k):
                    length |= delta[i] << (8 * k)
                    i += 1
            length = length or 0x10000
            if offset + length > len(base):
                raise ValueError("a delta copy reaches past the base blob")
            if len(out) + length > size:
                raise ValueError("a delta copy goes past the declared size")
            out += base[offset : offset + length]
        elif op:
            if i + op > len(delta):
                raise ValueError("a delta insert is truncated")
            if len(out) + op > size:
                raise ValueError("a delta insert goes past the declared size")
            out += delta[i : i + op]
            i += op
        else:
            raise ValueError("a delta has the reserved opcode 0")
    if len(out) != size:
        raise ValueError(f"the delta gives {len(out)} bytes, not {size}")
    return bytes(out)


def binary_content(block: Sequence[str], old: str, ctx: BinaryContext) -> bytes:
    """The new bytes of a ``GIT binary patch`` block: a literal decoded, a delta applied to the
    base blob ``old`` (from earlier in the series, else the lane clone; missing refuses)."""
    start = next(i for i, line in enumerate(block) if line.startswith("GIT binary patch"))
    kind, _size, data = _b85_hunk(block[start + 1 :])
    if kind == "literal":
        return data
    base = ctx.produced.get(old)
    if base is None:
        base = ctx.read_blob(old)
    if base is None:
        raise ValueError(f"the delta's base blob {old} is neither in the series nor in the lane clone")
    return apply_delta(base, data)


def _new_path(header: str) -> str | None:
    paths = _header_paths(header[len("diff --git ") :])
    return _strip_side(unquote_path(paths[1]))


def index_problems(name: str, text: str, a02: A02, ctx: BinaryContext | None = None) -> list[str]:
    """FORMAT §2's ``--full-index``, enforced: every ``index`` line carries two full 40-hex blob
    ids (and the mode where git writes one), every block with content has one, an added file's
    new id is the git blob id of the content the patch adds, and no new id is an A02 file's blob
    (A02 bytes under any path). Checked before anything is copied or applied."""
    problems: list[str] = []
    for block in diff_blocks(text):
        header = block[0]
        index_lines = [line for line in block if line.startswith("index ")]
        bad = [f"{name}: {line!r} is not a full-index line (FORMAT §2: --full-index)"
               for line in index_lines if not FULL_INDEX.fullmatch(line)]  # fmt: skip
        has_content = any(line.startswith(("@@", "GIT binary patch")) for line in block)
        if (has_content or any(line.startswith("new file mode") for line in block)) and not index_lines:
            bad.append(f"{name}: {header!r} has no index line")
        problems += bad
        if bad or not index_lines:  # this block only: every other block is still checked
            continue
        old, new = index_lines[0].split()[1].split("..")
        if new in a02.blob_ids:
            problems.append(f"{name}: {header!r} carries the git blob of an A02 source file")
        if any(line.startswith("GIT binary patch") for line in block):
            problems += binary_problems(name, header, block, old, new, a02, ctx)
            continue
        try:
            content = added_content(block)
        except ValueError as exc:
            problems.append(f"{name}: {header!r}: {exc}")
            continue
        if ctx is not None and content is not None:
            ctx.produced[new] = content
        if content is not None:
            if old != ZERO_ID or git_blob_id(content) != new:
                problems.append(f"{name}: {header!r}: the index line is not the blob of the added content")
            if git_blob_id(content) in a02.blob_ids or hashlib.sha256(content).hexdigest() in a02.sha256:
                problems.append(f"{name}: {header!r} adds the bytes of an A02 file")
    return problems


def binary_problems(
    name: str, header: str, block: Sequence[str], old: str, new: str, a02: A02, ctx: BinaryContext | None
) -> list[str]:
    """R-V50: a binary block is accepted only for a file the manifest lists as an in-git asset of
    this target; its literal is decoded (or its delta applied to the base blob), and the bytes must
    be the index line's new blob, not an A02 file. A deletion carries no bytes and is allowed. The
    last content per path must be the asset's sha256 (``series_binary_problems``)."""
    if new == ZERO_ID:
        return []
    path = _new_path(header)
    if ctx is None or path not in ctx.assets:
        return [f"{name}: {header!r} is a binary file the manifest does not list as an in-git asset"]
    try:
        content = binary_content(block, old, ctx)
    except (ValueError, IndexError, StopIteration) as exc:
        return [f"{name}: {header!r}: the binary patch cannot be rebuilt: {exc}"]
    problems = []
    if git_blob_id(content) != new:
        problems.append(f"{name}: {header!r}: the binary content is not the index line's blob {new}")
    if git_blob_id(content) in a02.blob_ids or hashlib.sha256(content).hexdigest() in a02.sha256:
        problems.append(f"{name}: {header!r} adds the bytes of an A02 file")
    ctx.produced[new] = content
    ctx.last[str(path)] = hashlib.sha256(content).hexdigest()
    return problems


def series_binary_problems(target: str, ctx: BinaryContext) -> list[str]:
    """After a whole series: every binary file's last content is its asset's sha256 (the manifest's
    sha256 is that of the bytes at repo_path at the branch head)."""
    return [
        f"{target}: the binary {path} ends as sha256 {sha}, the manifest's asset says {ctx.assets.get(path)}"
        for path, sha in sorted(ctx.last.items())
        if ctx.assets.get(path) != sha
    ]


@dataclass(frozen=True)
class A02:
    """What identifies A02 content: the record's paths and sha256 values, the git blob ids of the
    source files, the install target and its generated files."""

    paths: frozenset[str]
    sha256: frozenset[str]
    blob_ids: frozenset[str]
    target_dir: str
    generated: frozenset[str]


def path_problems(paths: Iterable[str], a02: A02, what: str) -> list[str]:
    """Paths a patch must not touch: A02 record paths (by suffix), the A02 install target and its
    generated files, ``config/`` and ``benchmarks/`` other than the runtime lock (R40)."""
    problems = []
    for path in sorted(paths):
        if any(path == a or path.endswith("/" + a) for a in a02.paths):
            problems.append(f"{what} touches the A02 file {path!r} (A02 bytes never enter git)")
        if _under(path, a02.target_dir) or path in a02.generated:
            problems.append(f"{what} touches {path!r} in the A02 install target (it comes only from a02_install)")
        if (_under(path, "config") or _under(path, "benchmarks")) and path not in ALLOWED_CONFIG_CHANGES:
            problems.append(f"{what} changes {path!r} under config/ or benchmarks/ (R40: only {RUNTIME_LOCK})")
    return problems


def patch_problems(name: str, data: bytes, a02: A02, ctx: BinaryContext | None = None) -> list[str]:
    """What makes a patch file unfit (empty: nothing). Binary blocks follow R-V50
    (``binary_problems``); without a ``ctx`` (no manifest asset list) every binary block refuses."""
    if not is_text(data):
        return [f"{name} is not UTF-8 text"]
    text = data.decode("utf-8")
    problems = []
    if re.search(r"^Binary files .* differ$", text, re.M):
        problems.append(f"{name} has a binary change without its bytes (format-patch without --binary)")
    paths = patch_paths(text)
    if not paths:
        problems.append(f"{name} is not a git format-patch file (no 'diff --git' line)")
    problems += path_problems(paths, a02, name)
    problems += index_problems(name, text, a02, ctx)
    return problems


# =============================================================================================
# the manifest
# =============================================================================================


def _need(ok: bool, problems: list[str], text: str) -> None:
    if not ok:
        problems.append(text)


def check_manifest(manifest: Any, version: str) -> list[str]:
    """The manifest's shape (FORMAT §3): schema, format, version, both branches with their
    patches, assets and a02_install. Empty: nothing wrong."""
    problems: list[str] = []
    if not isinstance(manifest, dict):
        return ["MANIFEST.json is not a JSON object"]
    _need(manifest.get("schema") == SCHEMA_DELIVERY, problems, f"MANIFEST.json schema {manifest.get('schema')!r}, not {SCHEMA_DELIVERY}")
    _need(manifest.get("format") in KNOWN_FORMATS, problems, f"MANIFEST.json format {manifest.get('format')!r} is not one of {sorted(KNOWN_FORMATS)}")
    _need(manifest.get("version") == version, problems, f"MANIFEST.json version {manifest.get('version')!r}, not {version}")
    branches = manifest.get("branches")
    if not isinstance(branches, dict) or set(branches) != set(BASES):
        return problems + [f"MANIFEST.json branches must be {sorted(BASES)}"]
    for target, branch in branches.items():
        if not isinstance(branch, dict):
            problems.append(f"branch {target} is not an object")
            continue
        _need(branch.get("base_commit") == BASES[target].commit, problems,
              f"branch {target} base_commit {branch.get('base_commit')!r}, not the archived {BASES[target].commit}")
        _need(bool(HEX40.fullmatch(str(branch.get("final_tree")))), problems, f"branch {target} final_tree")
        patches = branch.get("patches")
        if not isinstance(patches, list) or not patches:
            problems.append(f"branch {target} has no patches")
            continue
        if not all(isinstance(p, dict) for p in patches):
            problems.append(f"branch {target}: a patch entry is not an object")
            continue
        for i, patch in enumerate(patches, 1):
            file = str(patch.get("file"))
            _need(patch.get("n") == i, problems, f"branch {target} patch {i} has n {patch.get('n')!r}")
            _need(bool(re.fullmatch(rf"patches/{target}/{i:04d}-[A-Za-z0-9._-]+\.patch", file)), problems,
                  f"branch {target} patch {i} file {file!r} is not patches/{target}/{i:04d}-<subject>.patch")
            _need(bool(HEX64.fullmatch(str(patch.get("sha256")))), problems, f"{file}: sha256")
            _need(bool(HEX40.fullmatch(str(patch.get("result_tree")))), problems, f"{file}: result_tree")
        if patches:
            _need(patches[-1].get("result_tree") == branch.get("final_tree"), problems,
                  f"branch {target}: the last patch's result_tree is not final_tree")
        for key in ("runtime_v3_lock", "template_sha256", "editmode"):
            _need(isinstance(branch.get(key), dict), problems, f"branch {target} has no {key}")
        _need(isinstance(branch.get("config_benchmarks_diffstat"), str), problems, f"branch {target} config_benchmarks_diffstat")
    install = manifest.get("a02_install")
    if not isinstance(install, dict):
        return problems + ["MANIFEST.json has no a02_install"]
    _need(install.get("target_dir") == A02_TARGET_DIR, problems, f"a02_install target_dir {install.get('target_dir')!r}, not {A02_TARGET_DIR}")
    _need(_below(str(install.get("source_root")), ASSET_SOURCE_ROOTS), problems, "a02_install source_root is not below the asset store")
    _need(_below(str(install.get("hash_record")), ASSET_SOURCE_ROOTS), problems, "a02_install hash_record is not below the asset store")
    _need(bool(HEX64.fullmatch(str(install.get("hash_record_sha256")))), problems, "a02_install hash_record_sha256")
    files = install.get("files")
    if not isinstance(files, list) or not files:
        problems.append("a02_install lists no files")
    else:
        for f in files:
            try:
                _relative(f.get("source"), "a02_install source")
                _relative(f.get("target"), "a02_install target")
            except (RedressRefused, AttributeError) as exc:
                problems.append(str(exc))
                continue
            _need(bool(HEX64.fullmatch(str(f.get("sha256")))), problems, f"a02_install {f.get('target')}: sha256")
    for g in install.get("generated") or []:
        try:
            _relative(g.get("target"), "a02_install generated")
        except (RedressRefused, AttributeError) as exc:
            problems.append(str(exc))
            continue
        _need(g["target"] == A02_TARGET_DIR + ".meta" or _under(g["target"], A02_TARGET_DIR), problems,
              f"a02_install generated {g['target']!r} is not in the ignored A02 folder ({A02_TARGET_DIR}[.meta])")
        content = g.get("content_utf8")
        _need(isinstance(content, str) and hashlib.sha256(content.encode("utf-8")).hexdigest() == g.get("sha256"),
              problems, f"a02_install generated {g.get('target')}: content does not have its sha256")
    try:
        _relative(install.get("git_ignored_by"), "a02_install git_ignored_by")
        _need(str(install["git_ignored_by"]).endswith(".gitignore"), problems, "a02_install git_ignored_by is not a .gitignore")
    except RedressRefused as exc:
        problems.append(str(exc))
    for key, kind in (("created_at", str), ("producer", str), ("tests", dict), ("excluded", list)):
        _need(isinstance(manifest.get(key), kind), problems, f"MANIFEST.json {key} is missing or not a {kind.__name__}")
    for target, branch in branches.items():
        if not isinstance(branch, dict):
            continue
        _need(isinstance(branch.get("name"), str) and isinstance(branch.get("base_ref"), str), problems,
              f"branch {target} has no name or base_ref")
        _need(bool(HEX40.fullmatch(str(branch.get("head_commit")))), problems, f"branch {target} head_commit")
        for patch in branch.get("patches") or []:
            if isinstance(patch, dict):
                _need(isinstance(patch.get("subject"), str) and bool(HEX40.fullmatch(str(patch.get("source_commit")))),
                      problems, f"{patch.get('file')}: subject or source_commit")
    assets = manifest.get("assets")
    if not isinstance(assets, list):
        problems.append("MANIFEST.json has no assets list")
    else:
        installed = {f"{install.get('target_dir')}/{f.get('target')}": f.get("sha256")
                     for f in install.get("files") or [] if isinstance(f, dict)}
        for asset in assets:
            if not isinstance(asset, dict):
                problems.append("an asset entry is not an object")
                continue
            label = f"asset {asset.get('id')!r}"
            _need(isinstance(asset.get("in_git"), bool) and bool(HEX64.fullmatch(str(asset.get("sha256"))))
                  and isinstance(asset.get("repo_path"), str) and isinstance(asset.get("branches"), list)
                  and set(asset.get("branches") or []) <= set(BASES), problems, f"{label}: in_git, sha256, repo_path or branches")
            if asset.get("in_git") is False:
                _need(installed.get(asset.get("repo_path")) == asset.get("sha256"), problems,
                      f"{label} is not in git but is not an a02_install file with that sha256")
    return problems  # fmt: skip


def a02_identity(manifest: Mapping[str, Any], a02_record: Mapping[str, str]) -> A02:
    """The A02 identity of a delivery: record paths and sha256, the git blob id of every A02 file
    (each file of the hash record and of ``a02_install``, read from ``/data``, read only; a file
    that cannot be read or does not have its recorded sha256 refuses: without its blob id the
    patches cannot be checked), the install target and generated files."""
    install = manifest["a02_install"]
    blob_ids = set()
    wanted = {**dict(a02_record), **{f["source"]: f["sha256"] for f in install["files"]}}
    for rel, want in sorted(wanted.items()):
        source = Path(install["source_root"]) / rel
        try:
            data = source.read_bytes()
        except OSError as exc:
            raise RedressRefused(f"cannot read the A02 file {source} to compute its blob id: {exc}") from exc
        if hashlib.sha256(data).hexdigest() != want:
            raise RedressRefused(f"the A02 file {source} does not have its recorded sha256 {want}")
        blob_ids.add(git_blob_id(data))
    return A02(
        paths=frozenset(a02_record),
        sha256=frozenset(a02_record.values()) | {f["sha256"] for f in install["files"]},
        blob_ids=frozenset(blob_ids),
        target_dir=install["target_dir"],
        generated=frozenset(g["target"] for g in install.get("generated") or []),
    )


def forbidden(name: str) -> str | None:
    """Why a delivery file may not be there at all (FORMAT §5), or None."""
    parts = name.split("/")
    if FORBIDDEN_DIRS & set(parts[:-1]):
        return f"{name}: Unity/editor state ({sorted(FORBIDDEN_DIRS & set(parts[:-1]))[0]}/) is never delivered"
    if any(a == "var" and b == "ws" for a, b in zip(parts, parts[1:])):
        return f"{name}: a workspace (var/ws) is never delivered"
    if parts[-1] in EVIDENCE_NAMES or FRAME_NAME.fullmatch(parts[-1]) or {"telemetry", "frames", "evidence"} & set(parts[:-1]):
        return f"{name}: raw run evidence is referenced, never delivered"
    return None


def _json_file(data: Mapping[str, bytes], name: str) -> Any:
    try:
        return json.loads(data[name].decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise RedressRefused(f"{name} is not JSON: {exc}") from exc


def compare_entries(entries: Any, sums: Mapping[str, str]) -> list[dict[str, Any]]:
    """``compare/index.json`` (FORMAT §3.6): a list of objects whose ``file`` is in the delivery
    (listed in SHA256SUMS); recorded with each file's sha256."""
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        raise RedressRefused("compare/index.json is not a list of objects")
    missing = [e.get("file") for e in entries if e.get("file") not in sums]
    if missing:
        raise RedressRefused(f"compare/index.json names files that are not in the delivery: {missing[:3]}")
    return [{**e, "sha256": sums[e["file"]]} for e in entries]


def refs_summary(data: Any) -> dict[str, Any]:
    """``refs/refs.json`` as the provenance keeps it: per reference run its launches' verdicts, the
    used launch and whether R42 holds (<= 5 launches, the used one the first that equals the
    archive). Problems are recorded, not refused: the verdict table is Lane C's."""
    if not isinstance(data, list) or not all(
        isinstance(e, dict) and isinstance(e.get("launches", []), list)
        and all(isinstance(l, dict) for l in e.get("launches") or []) for e in data
    ):  # fmt: skip
        raise RedressRefused("refs/refs.json is not a list of runs with launch objects")
    rows, problems = [], []
    for entry in data:
        launches = entry.get("launches") or []
        first = next((l.get("n") for l in launches if l.get("verdict_equals_archive") is True), None)
        label = f"{entry.get('task_id')} seed {entry.get('seed')} {entry.get('variant')}"
        if len(launches) > 5:
            problems.append(f"{label}: {len(launches)} launches (R42: at most 5)")
        if entry.get("used_launch") != first:
            problems.append(f"{label}: used launch {entry.get('used_launch')!r}, first match {first!r}")
        rows.append({
            "task_id": entry.get("task_id"), "seed": entry.get("seed"), "variant": entry.get("variant"),
            "used_launch": entry.get("used_launch"),
            "launches": [{k: l.get(k) for k in ("n", "outcome_code", "control_outcome_code", "passed", "verdict_equals_archive")} for l in launches],
        })  # fmt: skip
    return {"runs": rows, "r42_problems": problems}


# =============================================================================================
# import-delivery
# =============================================================================================


def classify(name: str, data: bytes) -> str | None:
    """Why a delivery file is not committed (None: it is): an asset extension, or binary."""
    suffix = Path(name).suffix.lower()
    if suffix in ASSET_EXTENSIONS:
        return f"an asset file ({suffix}): referenced by path and sha256, not committed"
    if not is_text(data):
        return "binary content: referenced by path and sha256, not committed"
    return None


def blob_reader(repo: Path) -> Callable[[str], bytes | None]:
    """``git cat-file blob <id>`` in the lane clone (read only, no lazy fetch: the clone is
    ``--filter=blob:none``; None when the blob is not there)."""

    def read(blob_id: str) -> bytes | None:
        if not HEX40.fullmatch(blob_id) or not (Path(repo) / ".git").exists():
            return None
        try:  # the lane clone is blobless: never fetch a missing blob from the network
            return _git(repo, "cat-file", "blob", blob_id, binary=True, env=NO_LAZY_FETCH)
        except RedressRefused:
            return None

    return read


def plan_import(
    delivery: Path, a02_path: Path, delivery_root: Path, read_blob: Callable[[str], bytes | None] | None = None
) -> dict[str, Any]:
    """Check a delivery and decide every file (writes nothing). RedressRefused on any problem.
    ``read_blob`` gives delta bases from the lane clone (default: none, so a delta refuses)."""
    read_blob = read_blob or (lambda _blob_id: None)
    delivery = Path(delivery)
    if delivery.is_symlink() or not delivery.is_dir():
        raise RedressRefused(f"{delivery} is not a delivery directory")
    files = list_files(delivery)
    if SUMS_NAME not in files:
        raise RedressRefused(f"{delivery} has no {SUMS_NAME} (it is written last: the delivery is not complete)")
    sums = read_sums(delivery / SUMS_NAME)
    present = set(files) - {SUMS_NAME}
    problems: list[str] = []
    _need(SUMS_NAME not in sums, problems, f"{SUMS_NAME} lists itself")
    _need(not present - set(sums), problems, f"files not in {SUMS_NAME}: {sorted(present - set(sums))[:5]}")
    _need(not set(sums) - present - {SUMS_NAME}, problems, f"listed but missing: {sorted(set(sums) - present - {SUMS_NAME})[:5]}")
    data = {name: (delivery / name).read_bytes() for name in sorted(present)}
    for name, raw in data.items():
        sha = hashlib.sha256(raw).hexdigest()
        if sums.get(name) not in (None, sha):
            problems.append(f"{name} is tampered: sha256 {sha}, {SUMS_NAME} says {sums[name]}")
        reason = forbidden(name)
        if reason:
            problems.append(reason)
    if problems:
        raise RedressRefused(f"the delivery {delivery} is refused: " + "; ".join(problems))
    if MANIFEST_NAME not in data:
        raise RedressRefused(f"{delivery} has no {MANIFEST_NAME}")
    try:
        manifest = json.loads(data[MANIFEST_NAME].decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise RedressRefused(f"{MANIFEST_NAME} is not JSON: {exc}") from exc
    problems = check_manifest(manifest, delivery.name)
    if problems:
        raise RedressRefused(f"{delivery / MANIFEST_NAME} is refused: " + "; ".join(problems))
    format_name = manifest["format"]
    format_file = Path(delivery_root) / format_name
    format_sha = file_sha256(format_file) if format_file.is_file() else None
    _need(format_sha == KNOWN_FORMATS[format_name], problems,
          f"{format_file}: sha256 {format_sha}, not the known {format_name} {KNOWN_FORMATS[format_name]}")  # fmt: skip
    a02_record = load_a02(a02_path)
    install = manifest["a02_install"]
    _need(os.path.normpath(install["hash_record"]) == os.path.normpath(str(a02_path)), problems,
          f"a02_install hash_record {install['hash_record']}, this lane reads {a02_path}")
    _need(file_sha256(Path(a02_path)) == install["hash_record_sha256"], problems,
          "the A02 hash record's sha256 is not the manifest's hash_record_sha256")
    for f in install["files"]:
        _need(a02_record.get(f["source"]) == f["sha256"], problems,
              f"a02_install {f['source']}: sha256 {f['sha256']}, the hash record says {a02_record.get(f['source'])}")  # fmt: skip
    if problems:
        raise RedressRefused(f"the delivery {delivery} is refused: " + "; ".join(problems))
    a02 = a02_identity(manifest, a02_record)
    for name, raw in data.items():
        if hashlib.sha256(raw).hexdigest() in a02.sha256:
            problems.append(f"{name} holds A02 bytes (FORMAT §5: installed from /data, never delivered)")
    listed: dict[str, list[str]] = {}
    for target, branch in manifest["branches"].items():
        listed[target] = [p["file"] for p in branch["patches"]]
        on_disk = sorted(n for n in present if n.startswith(f"patches/{target}/"))
        _need(on_disk == listed[target], problems, f"the {target} patches on disk {on_disk} are not the manifest's {listed[target]}")
        ctx = BinaryContext(
            assets={a["repo_path"]: a["sha256"] for a in manifest["assets"] if a["in_git"] and target in a["branches"]},
            read_blob=read_blob, produced={}, last={},
        )  # fmt: skip
        for patch in branch["patches"]:
            file = patch["file"]
            if file not in data:
                continue
            _need(sums.get(file) == patch["sha256"], problems, f"{file}: the manifest's sha256 is not {SUMS_NAME}'s")
            problems += patch_problems(file, data[file], a02, ctx)
        problems += series_binary_problems(target, ctx)
    if ASSETS_MANIFEST in data:
        try:
            standalone = json.loads(data[ASSETS_MANIFEST].decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            standalone = None
        _need(isinstance(standalone, dict) and standalone.get("schema") == SCHEMA_ASSETS
              and standalone.get("assets") == manifest["assets"] and standalone.get("a02_install") == install,
              problems, f"{ASSETS_MANIFEST} differs from MANIFEST.json's assets / a02_install")  # fmt: skip
    for key in ("references", "compare"):
        path = manifest.get(key)
        _need(path is None or path in data, problems, f"MANIFEST.json {key} {path!r} is not in the delivery")
    if problems:
        raise RedressRefused(f"the delivery {delivery} is refused: " + "; ".join(problems))
    entries = []
    for name, raw in data.items():
        reason = classify(name, raw)
        entries.append({"path": name, "sha256": sums[name], "bytes": len(raw), "committed": reason is None, "reason": reason})
    references = manifest.get("references")
    compare = manifest.get("compare")
    return {
        "entries": entries,
        "manifest": manifest,
        "sums_sha256": file_sha256(delivery / SUMS_NAME),
        "format": {"name": format_name, "sha256": format_sha},
        "a02_hash_record": {"path": str(a02_path), "sha256": file_sha256(Path(a02_path))},
        "references": None if references is None else {
            "path": references, "sha256": sums[references], **refs_summary(_json_file(data, references))},
        "compare": None if compare is None else {
            "path": compare, "sha256": sums[compare], "entries": compare_entries(_json_file(data, compare), sums)},
        "apply_script": {"path": APPLY_SCRIPT, "present": APPLY_SCRIPT in data,
                         "sha256": sums.get(APPLY_SCRIPT), "run": False,
                         "note": "never executed: video.redress applies the series itself"},
    }  # fmt: skip


def import_delivery(
    version: str,
    *,
    delivery_root: Path = DELIVERY_ROOT,
    clone_root: Path = CLONE_ROOT,
    a02_path: Path | None = None,
    worktrees_root: Path | None = None,
    tool: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """``import-delivery v<N>`` (see the module docstring). Returns the import record. Delta bases of
    binary patches are read from the lane clone ``<worktrees_root>/.repo`` (read only)."""
    check_version(version)
    a02_path = A02_HASHES if a02_path is None else Path(a02_path)
    delivery = Path(delivery_root) / version
    repo = lane_repo(Path(WORKTREES_ROOT if worktrees_root is None else worktrees_root))
    plan = plan_import(delivery, a02_path, Path(delivery_root), blob_reader(repo))
    dest = Path(clone_root) / IMPORT_DIR / version
    record_file = Path(clone_root) / IMPORT_DIR / f"{version}.import.json"
    committed = [e for e in plan["entries"] if e["committed"]] + [{"path": SUMS_NAME, "sha256": plan["sums_sha256"]}]
    manifest = plan["manifest"]
    record = {
        "schema": SCHEMA_IMPORT,
        "version": version,
        "delivery": str(delivery),
        "format": plan["format"],
        "manifest": {"path": MANIFEST_NAME, "sha256": file_sha256(delivery / MANIFEST_NAME)},
        "sha256sums": {"path": SUMS_NAME, "sha256": plan["sums_sha256"]},
        "a02_hash_record": plan["a02_hash_record"],
        "imported_to": f"{IMPORT_DIR}/{version}",
        "files": plan["entries"],
        "not_committed": [e for e in plan["entries"] if not e["committed"]],
        "patches": {
            t: [{k: p.get(k) for k in ("n", "file", "sha256", "subject", "result_tree")} for p in b["patches"]]
            for t, b in manifest["branches"].items()
        },
        "final_trees": {t: b["final_tree"] for t, b in manifest["branches"].items()},
        "apply_script": plan["apply_script"],
        "references": plan["references"],
        "compare": plan["compare"],
        "tool": dict(tool or {}),
    }
    if record_file.exists() or dest.exists():
        have = {name: file_sha256(dest / name) for name in list_files(dest)} if dest.exists() else {}
        if have != {e["path"]: e["sha256"] for e in committed}:
            raise RedressRefused(f"{dest} exists and differs from the delivery (append-only: a new delivery is a new version)")
        try:
            old = json.loads(record_file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise RedressRefused(f"{record_file} is unreadable: {exc}") from exc
        if {k: v for k, v in old.items() if k != "tool"} != {k: v for k, v in record.items() if k != "tool"}:
            raise RedressRefused(f"{record_file} exists and differs (append-only)")
        return old
    for entry in committed:
        copy_verified(delivery / entry["path"], dest / entry["path"], entry["sha256"])
    record_file.parent.mkdir(parents=True, exist_ok=True)
    _write_atomic(record_file, json.dumps(record, indent=2, sort_keys=True) + "\n")
    return record


def load_import(version: str, clone_root: Path = CLONE_ROOT) -> tuple[dict[str, Any], dict[str, Any], Path]:
    """The import record and manifest of ``version`` and its verbatim directory, every committed
    file checked against the record and against the delivery's ``SHA256SUMS``."""
    check_version(version)
    directory = Path(clone_root) / IMPORT_DIR / version
    path = Path(clone_root) / IMPORT_DIR / f"{version}.import.json"
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        sums = read_sums(directory / SUMS_NAME)
    except (OSError, ValueError) as exc:
        raise RedressRefused(f"no import of {version}: {exc}") from exc
    if record.get("schema") != SCHEMA_IMPORT or record.get("version") != version:
        raise RedressRefused(f"{path} is not the import record of {version}")
    if file_sha256(directory / SUMS_NAME) != record["sha256sums"]["sha256"]:
        raise RedressRefused(f"{directory / SUMS_NAME} differs from the import record")
    for entry in record["files"]:
        if not entry["committed"]:
            continue
        if sums.get(entry["path"]) != entry["sha256"]:
            raise RedressRefused(f"{entry['path']}: the import record and {SUMS_NAME} disagree")
        if not (directory / entry["path"]).is_file() or file_sha256(directory / entry["path"]) != entry["sha256"]:
            raise RedressRefused(f"{directory / entry['path']} was changed after the import")
    manifest = json.loads((directory / MANIFEST_NAME).read_text(encoding="utf-8"))
    if file_sha256(directory / MANIFEST_NAME) != record["manifest"]["sha256"]:
        raise RedressRefused(f"{directory / MANIFEST_NAME} differs from the import record")
    return record, manifest, directory


# =============================================================================================
# apply
# =============================================================================================


def resolve_base(repo: Path, target: str) -> dict[str, Any]:
    """The archived base of ``target`` in ``repo`` (the commit is binding and must exist), and the
    first of its ref hints that peels to it (None if none does)."""
    base = check_target(target)
    try:
        _git(repo, "cat-file", "-e", f"{base.commit}^{{commit}}")
    except RedressRefused as exc:
        raise RedressRefused(f"the archived base {base.commit} of {target} is not in {repo}") from exc
    hint = None
    for ref in base.refs:
        try:
            commit = _git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
        except RedressRefused:
            continue
        if commit != base.commit:
            raise RedressRefused(f"{ref} is at {commit}, not the archived {base.commit}")
        hint = ref
        break
    return {"name": base.name, "ref": hint, "commit": base.commit}


def lane_repo(worktrees_root: Path) -> Path:
    return Path(worktrees_root) / LANE_REPO_NAME


def worktree_path(worktrees_root: Path, version: str, target: str) -> Path:
    return Path(worktrees_root) / f"redress-{version}-{target}"


def branch_name(version: str, target: str) -> str:
    return f"video/redress-{version}-{target}"


def record_path(version: str, target: str) -> Path:
    return Path(preflight.VIDEO_ROOT) / "raw" / "redress" / version / f"apply-{target}.json"


def failed_record_path(version: str, target: str) -> Path:
    return record_path(version, target).with_name(f"apply-{target}.failed.json")


def _batch_blobs(root: Path, specs: Sequence[str]) -> list[bytes | None]:
    """The contents of ``<rev>:<path>`` specs (``git cat-file --batch``); None for a missing one."""
    if not specs:
        return []
    data = _git(root, "cat-file", "--batch", stdin="".join(f"{s}\n" for s in specs).encode("utf-8"),
                binary=True, env=NO_LAZY_FETCH)  # fmt: skip
    out: list[bytes | None] = []
    offset = 0
    for _spec in specs:
        end = data.index(b"\n", offset)
        header = data[offset:end].split()
        if header[-1] == b"missing":
            out.append(None)
            offset = end + 1
            continue
        size = int(header[2])
        out.append(data[end + 1 : end + 1 + size])
        offset = end + 1 + size + 1
    return out


def changed_paths(root: Path, base: str, head: str) -> list[str]:
    raw = _git(root, "diff", "--name-only", "--no-renames", "-z", base, head, binary=True)
    return [p.decode("utf-8", "replace") for p in raw.split(b"\0") if p]


def check_applied_content(root: Path, base: str, head: str, a02: A02) -> list[str]:
    """Git's own list of changed paths, checked like a patch's, and every changed blob at HEAD:
    not A02 bytes (sha256) under any name."""
    paths = changed_paths(root, base, head)
    problems = path_problems(paths, a02, f"{base[:12]}..{head[:12]}")
    for path, blob in zip(paths, _batch_blobs(root, [f"{head}:{p}" for p in paths]), strict=True):
        if blob is not None and hashlib.sha256(blob).hexdigest() in a02.sha256:
            problems.append(f"{path} at {head[:12]} holds A02 bytes")
    return problems


def stat_counts(stat: str) -> dict[str, str]:
    """``git diff --stat`` text as {path: changed lines} (the graph and its width ignored; a path git
    shortened with ``...`` is kept as written)."""
    counts = {}
    for line in stat.splitlines():
        match = re.match(r"\s*(.+?)\s+\|\s+(\d+|Bin\b.*?)(?:\s+[+-]*)?\s*$", line)
        if match:
            counts[match.group(1)] = match.group(2).split()[0]
    return counts


def diffstat_problems(root: Path, base: str, head: str, stat: str, target: str) -> list[str]:
    """The manifest's ``config_benchmarks_diffstat`` against git's own for ``base..head``, by path
    and number of changed lines."""
    numstat = _git(root, "diff", "--numstat", "--no-renames", f"{base}..{head}", "--", "config/", "benchmarks/")
    ours = {}
    for line in numstat.splitlines():
        added, deleted, path = line.split("\t", 2)
        ours[path] = "Bin" if added == "-" else str(int(added) + int(deleted))
    theirs = stat_counts(stat)
    same = len(ours) == len(theirs) and all(
        any(ours_path == p or (p.startswith("...") and ours_path.endswith(p[3:])) for p in theirs if theirs[p] == n)
        for ours_path, n in ours.items()
    )
    return [] if same else [f"branch {target}: config/benchmarks diffstat {theirs} is not git's {ours}"]


def file_at(root: Path, rev: str, path: str) -> str | None:
    (blob,) = _batch_blobs(root, [f"{rev}:{path}"])
    return None if blob is None else hashlib.sha256(blob).hexdigest()


def install_a02(worktree: Path, install: Mapping[str, Any]) -> list[dict[str, Any]]:
    """``a02_install`` (FORMAT §3.3): every file copied from ``source_root`` (read only; sha256
    before and after), every generated file written from the manifest's text, the target directory
    then exactly those files, and git ignoring all of them. Returns what was installed."""
    worktree = Path(worktree)
    installed = []
    target_dir = worktree / install["target_dir"]
    for f in install["files"]:
        source = Path(install["source_root"]) / f["source"]
        dest = target_dir / f["target"]
        if not _below(str(source), ASSET_SOURCE_ROOTS):
            raise RedressRefused(f"{source} is not below the asset store")
        if dest.exists():
            raise RedressRefused(f"{dest} exists before the install")
        copy_verified(source, dest, f["sha256"])
        installed.append({"path": f"{install['target_dir']}/{f['target']}", "sha256": f["sha256"], "source": str(source)})
    for g in install.get("generated") or []:
        dest = worktree / g["target"]
        if dest.exists():
            raise RedressRefused(f"{dest} exists before the install")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(g["content_utf8"].encode("utf-8"))
        if file_sha256(dest) != g["sha256"]:
            raise RedressRefused(f"{dest} written from the manifest does not have its sha256")
        installed.append({"path": g["target"], "sha256": g["sha256"], "source": "manifest content_utf8"})
    expected = {i["path"] for i in installed if _under(i["path"], install["target_dir"])}
    have = {f"{install['target_dir']}/{n}" for n in list_files(target_dir)}
    if have != expected:
        raise RedressRefused(f"{target_dir} holds other files than a02_install: {sorted(have ^ expected)[:5]}")
    ignored_by = ignore_sources(worktree, [i["path"] for i in installed])
    wrong = sorted(p for p in (i["path"] for i in installed) if ignored_by.get(p) != install["git_ignored_by"])
    if wrong:
        raise RedressRefused(
            f"the installed A02 files {wrong[:3]} are not ignored by {install['git_ignored_by']} (they are"
            f" ignored by {sorted({str(ignored_by.get(p)) for p in wrong})}): they could be committed"
        )
    return installed


def ignore_sources(worktree: Path, paths: Sequence[str]) -> dict[str, str]:
    """For each path that git ignores, the ignore file whose pattern does it (``git check-ignore
    -v``; the source is given relative to the worktree when it is a tracked .gitignore)."""
    try:
        raw = _git(worktree, "check-ignore", "-v", "--stdin", "-z", stdin="\0".join(paths).encode() + b"\0", binary=True)
    except RedressRefused:
        return {}  # exit 1: nothing ignored
    fields = raw.split(b"\0")
    found = {}
    for i in range(0, len(fields) - 3, 4):
        source, _line, _pattern, path = (f.decode("utf-8", "replace") for f in fields[i : i + 4])
        found[path] = source
    return found


def template_sha256_dir(project: Path) -> str:
    """``scenelab.workers.runtime.template_sha256`` of a template on disk: sorted {path, sha256} of
    every regular file below Assets, Packages and ProjectSettings; a link refuses."""
    records = []
    for directory in TEMPLATE_DIRS:
        root = Path(project) / directory
        if root.is_symlink() or not root.is_dir():
            raise RedressRefused(f"{root} is not a real directory")
        for name in list_files(root):
            records.append({"path": f"{directory}/{name}", "sha256": file_sha256(root / name)})
    return canonical_sha256(sorted(records, key=lambda r: r["path"]))


def apply(
    version: str,
    target: str,
    *,
    worktrees_root: Path | None = None,
    clone_root: Path = CLONE_ROOT,
    tool: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """``apply v<N> --target`` (see the module docstring); returns the apply record."""
    worktrees_root = Path(WORKTREES_ROOT if worktrees_root is None else worktrees_root)
    check_target(target)
    imported, manifest, directory = load_import(version, clone_root)
    branch = manifest["branches"][target]
    out, failed = record_path(version, target), failed_record_path(version, target)
    preflight.check_output_path(out)
    for existing in (out, failed):
        if existing.exists():
            raise RedressRefused(f"{existing} exists: {version} was already applied (or failed) for {target}")
    repo = lane_repo(worktrees_root)
    if not (repo / ".git").exists():
        raise RedressRefused(f"{repo} is not the lane's clone")
    base = resolve_base(repo, target)
    if branch["base_commit"] != base["commit"]:
        raise RedressRefused(f"the manifest's {target} base {branch['base_commit']} is not the archived {base['commit']}")
    path, name = worktree_path(worktrees_root, version, target), branch_name(version, target)
    if path.exists():
        raise RedressRefused(f"{path} exists: never reuse or touch an existing worktree")
    try:
        _git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}")
    except RedressRefused:
        pass
    else:
        raise RedressRefused(f"the branch {name} exists already")
    a02 = a02_identity(manifest, load_a02(Path(manifest["a02_install"]["hash_record"])))
    _git(repo, "worktree", "add", "--no-track", "-b", name, str(path), base["commit"])
    committer, email = COMMITTER
    env = {"GIT_COMMITTER_NAME": committer, "GIT_COMMITTER_EMAIL": email}
    applied: list[dict[str, Any]] = []
    try:
        for patch in branch["patches"]:
            file = directory / patch["file"]
            if file_sha256(file) != patch["sha256"]:
                raise RedressRefused(f"{file} does not have the manifest's sha256")
            try:
                _git(path, "-c", f"user.name={committer}", "-c", f"user.email={email}", "am",
                     "--keep-non-patch", "--committer-date-is-author-date", str(file), env=env)  # fmt: skip
            except RedressRefused as exc:
                try:
                    _git(path, "am", "--abort")
                except RedressRefused:
                    pass
                raise RedressRefused(f"git am of {patch['file']} failed: {exc}") from exc
            tree = _git(path, "rev-parse", "HEAD^{tree}")
            if tree != patch["result_tree"]:
                raise RedressRefused(f"after {patch['file']} the tree is {tree}, the manifest's result_tree {patch['result_tree']}")
            applied.append({**{k: patch.get(k) for k in ("n", "file", "sha256", "subject", "result_tree")},
                            "commit": _git(path, "rev-parse", "HEAD")})  # fmt: skip
        head = _git(path, "rev-parse", "HEAD")
        if _git(path, "rev-parse", "HEAD^{tree}") != branch["final_tree"]:
            raise RedressRefused(f"the final tree is not the manifest's final_tree {branch['final_tree']}")
        problems = check_applied_content(path, base["commit"], head, a02)
        lock = branch["runtime_v3_lock"]
        for rev, key in ((base["commit"], "base_sha256"), (head, "redress_sha256")):
            if file_at(path, rev, RUNTIME_LOCK) != lock.get(key):
                problems.append(f"{RUNTIME_LOCK} at {rev[:12]} is not the manifest's {key}")
        base_template = template_sha256_at(path, base["commit"])
        if base_template != branch["template_sha256"].get("base"):
            problems.append(f"the base template {base_template} is not the manifest's {branch['template_sha256'].get('base')}")
        problems += diffstat_problems(path, base["commit"], head, branch["config_benchmarks_diffstat"], target)
        for asset in manifest["assets"]:
            if asset["in_git"] and target in asset["branches"] and file_at(path, head, asset["repo_path"]) != asset["sha256"]:
                problems.append(f"asset {asset.get('id')!r}: {asset['repo_path']} at HEAD is not its sha256")
        if problems:
            raise RedressRefused("; ".join(problems))
        installed = install_a02(path, manifest["a02_install"])
        redressed = template_sha256_dir(path / PROJECT_DIR)
        if redressed != branch["template_sha256"].get("redress"):
            raise RedressRefused(f"the redressed template {redressed} is not the manifest's {branch['template_sha256'].get('redress')}")
    except Exception as exc:
        replay_common.write_json(failed, {
            "schema": SCHEMA_APPLY, "version": version, "target": target, "failed": f"{type(exc).__name__}: {exc}",
            "worktree": str(path), "branch": name, "base": base, "applied": applied,
            "cleanup": [f"git -C {repo} worktree remove --force {path}", f"git -C {repo} branch -D {name}", f"rm {failed}"],
        })  # fmt: skip
        raise
    record = {
        "schema": SCHEMA_APPLY,
        "version": version,
        "target": target,
        "format": imported["format"],
        "manifest": imported["manifest"],
        "repo": str(repo),
        "worktree": str(path),
        "branch": name,
        "base": base,
        "patches": applied,
        "head": head,
        "final_tree": branch["final_tree"],
        "runtime_v3_lock": lock,
        "template_sha256": {"base": base_template, "redress": redressed, "how": "video.redress (= scenelab template_sha256)"},
        "a02_install": {"target_dir": manifest["a02_install"]["target_dir"],
                        "hash_record_sha256": manifest["a02_install"]["hash_record_sha256"], "installed": installed},
        "apply_script": imported["apply_script"],
        "references": imported["references"],
        "compare": None if imported["compare"] is None else {k: imported["compare"][k] for k in ("path", "sha256")},
        "import_record": {
            "path": str(Path(clone_root) / IMPORT_DIR / f"{version}.import.json"),
            "sha256": file_sha256(Path(clone_root) / IMPORT_DIR / f"{version}.import.json"),
            "delivery": imported["delivery"],
            "sha256sums_sha256": imported["sha256sums"]["sha256"],
        },
        "committer": {"name": committer, "email": email, "date": "author date"},
        "applied_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "pushed": False,
        "tool": dict(tool or {}),
    }  # fmt: skip
    replay_common.write_json(out, record)
    return record


# =============================================================================================
# the preflight of a redressed worktree
# =============================================================================================


def template_sha256_at(
    repo: Path, commit: str, project: str = PROJECT_DIR, *, extra: Mapping[str, str] | None = None
) -> str:
    """The Unity template hash of ``project`` at ``commit``, from git objects: the
    ``scenelab.workers.runtime.template_sha256`` of a clean checkout. A link refuses, as there.

    ``extra`` (a redressed worktree): files that are in the template on disk but not in git, ``{path below
    ``project`` (``Assets/...``): sha256}``; they are hashed with the files of ``commit`` (the A02 install set of
    ``check_worktree``). A path git also has refuses."""
    listing = _git(repo, "ls-tree", "-r", "-z", "--full-tree", commit, "--", *(f"{project}/{d}" for d in TEMPLATE_DIRS))
    blobs = []
    for item in filter(None, listing.split("\0")):
        meta, path = item.split("\t", 1)
        mode, kind, _sha = meta.split()
        if mode == "120000" or kind != "blob":
            raise RedressRefused(f"{path} at {commit[:12]} is a {kind} of mode {mode}: no template")
        blobs.append(path)
    for directory in TEMPLATE_DIRS:
        if not any(p.startswith(f"{project}/{directory}/") for p in blobs):
            raise RedressRefused(f"{project}/{directory} has no files at {commit[:12]}")
    contents = _batch_blobs(repo, [f"{commit}:{p}" for p in blobs])
    missing = [p for p, c in zip(blobs, contents, strict=True) if c is None]
    if missing:
        raise RedressRefused(f"blobs of the template at {commit[:12]} are not in {repo} (blobless clone): {missing[:3]}")
    records = [
        {"path": p[len(project) + 1 :], "sha256": hashlib.sha256(c or b"").hexdigest()}
        for p, c in zip(blobs, contents, strict=True)
    ]
    for path, sha in (extra or {}).items():
        if any(r["path"] == path for r in records):
            raise RedressRefused(f"{path} is in git at {commit[:12]} and also an extra template file")
        records.append({"path": path, "sha256": sha})
    return canonical_sha256(sorted(records, key=lambda r: r["path"]))


def untracked_in_template(root: Path, project: str = PROJECT_DIR) -> set[str]:
    """Every untracked or ignored file under the template (``git status --porcelain --ignored``,
    one line per file)."""
    raw = _git(root, "status", "--porcelain=v1", "-z", "--ignored=traditional", "--untracked-files=all",
               "--", *(f"{project}/{d}" for d in TEMPLATE_DIRS), binary=True)  # fmt: skip
    found = set()
    for entry in raw.split(b"\0"):
        if entry[:3] in (b"?? ", b"!! "):
            found.add(entry[3:].decode("utf-8", "replace"))
    return found


def load_record(path: Path) -> dict[str, Any]:
    try:
        record = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RedressRefused(f"cannot read the apply record {path}: {exc}") from exc
    if not isinstance(record, dict) or record.get("schema") != SCHEMA_APPLY:
        raise RedressRefused(f"{path} is not a redress apply record")
    return record


def tree_delta(root: Path, old: str, new: str, exclude: Iterable[str] = (RUNTIME_LOCK,)) -> dict[str, list[str]]:
    """What changes between two trees (any tree-ish), by git's own raw listing without rename detection: ``{path: [old mode,
    new mode, old blob, new blob, status]}``, full ids, ``exclude`` (the runtime lock, which Lane C re-pins per base) left out."""
    raw = _git(root, "diff", "--raw", "--no-renames", "--no-abbrev", "-z", old, new, binary=True)
    fields = raw.split(b"\0")
    skip = set(exclude)
    delta: dict[str, list[str]] = {}
    for i in range(0, len(fields) - 1, 2):
        old_mode, new_mode, old_blob, new_blob, status = fields[i].decode().lstrip(":").split()
        path = fields[i + 1].decode("utf-8", "replace")
        if path not in skip:
            delta[path] = [old_mode, new_mode, old_blob, new_blob, status]
    return delta


def install_set(manifest: Mapping[str, Any]) -> dict[str, str]:
    """``{path in the repository: sha256}`` of every file the A02 install puts in the worktree (the files and the generated
    ones); only those under the project are in the template."""
    install = manifest["a02_install"]
    expected = {f"{install['target_dir']}/{f['target']}": f["sha256"] for f in install["files"]}
    expected |= {g["target"]: g["sha256"] for g in install.get("generated") or []}
    return expected


def _check_v4(
    root: Path, record: Mapping[str, Any], *, stored_template_sha256: str | None, clone_root: Path,
    template_at: Callable[[Path, str], str], tip: str | None,
) -> dict[str, Any]:
    """``check_worktree`` for a record of target ``wp1`` (see ``V4_TARGET``): only against a redress tip. Checks: the repository
    (the apply record's), a clean tree, the tip is the record's HEAD, the base is ``V4_BASE`` and its template (git objects) is
    the archived run's and the record's, the commits since the base are the series' patches (patch files by sha256 = manifest =
    SHA256SUMS = record, each commit's subject the patch's), the tree delta from the base to the tip is the delta of Lane C's
    series on ITS base (``tree_delta``, the runtime lock left out) and the record's, the A02 install set exactly as in
    ``check_worktree``, and the redress template (tip from git objects plus the install set, COMPUTED: no manifest value) is
    the one the record says. ``info`` has what a replay records: ``redress_template_sha256`` (computed), its ``origin``,
    whether it is also Lane C's site template (``equals_site_manifest_redress``) and the delta.

    ``template_at`` (passed on by ``check_worktree``) computes the template of the BASE commit and nothing else. The redress tip's
    template never goes through it: it is always ``template_sha256_at(root, head, extra=<the A02 install set>)``, whatever
    ``template_at`` is."""
    failures: list[str] = []
    root = Path(root)
    derived = record.get("derived_from") or {}
    info: dict[str, Any] = {"version": record.get("version"), "target": record.get("target"), "base": record.get("base"),
                            "head": record.get("head"), "derived_from": derived}  # fmt: skip

    def need(ok: bool, text: str) -> None:
        if not ok:
            failures.append(text)

    if tip is None:
        need(False, f"the v4 redress (target {V4_TARGET}) has no worktree of its own: it is checked against its redress tip "
                    "(--capture-patch-base)")  # fmt: skip
        return {**info, "failures": failures}
    try:
        if str(tip).startswith("-"):
            raise RedressRefused(f"the redress tip {tip!r} looks like an option")
        head = _git(root, "rev-parse", "--verify", f"{tip}^{{commit}}")
        info |= {"tip": head, "worktree": str(root), "worktree_head": _git(root, "rev-parse", "HEAD")}
        common = _git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
        want = Path(str(record.get("repo"))) / ".git"
        need(os.path.realpath(common) == os.path.realpath(want),
             f"the worktree belongs to the repository {common}, the apply record's is {want}")  # fmt: skip
        need(not _git(root, "status", "--porcelain", "--untracked-files=no"), "the redressed worktree has uncommitted changes to tracked files")
        need(head == record.get("head"), f"the redress tip {head}, the apply record's {record.get('head')}")
        base = str((record.get("base") or {}).get("commit"))
        need(base == V4_BASE.commit, f"base {base}, not the v4 base {V4_BASE.commit}")
        need(derived.get("target") == V4_SERIES and derived.get("version") == record.get("version"),
             f"the record is derived from {derived}, not the {V4_SERIES} series of {record.get('version')}")  # fmt: skip
        _, manifest, directory = load_import(str(record.get("version")), clone_root)
        sums = read_sums(directory / SUMS_NAME)
        branch = manifest["branches"][V4_SERIES]
        need(file_sha256(directory / MANIFEST_NAME) == (record.get("manifest") or {}).get("sha256"),
             "the imported MANIFEST.json is not the one the apply record names")  # fmt: skip
        need((derived.get("base_commit"), derived.get("final_tree")) == (branch["base_commit"], branch["final_tree"]),
             "the record's derived_from is not the manifest's series base and final tree")  # fmt: skip
        commits = _git(root, "rev-list", "--reverse", f"{base}..{head}").split()
        need(len(commits) == len(branch["patches"]), f"{len(commits)} commits since the base, {len(branch['patches'])} patches")
        for i, patch in enumerate(branch["patches"]):
            file = directory / patch["file"]
            sha = file_sha256(file) if file.is_file() else None
            recorded = record.get("patches") or []
            mine = recorded[i] if i < len(recorded) else {}
            need(sha == patch["sha256"] == sums.get(patch["file"]) == mine.get("sha256"),
                 f"{patch['file']}: sha256 {sha}, manifest {patch['sha256']}, {SUMS_NAME} {sums.get(patch['file'])}, record {mine.get('sha256')}")  # fmt: skip
            if i < len(commits):
                subject = _git(root, "log", "-1", "--format=%s", commits[i])
                need(subject == patch["subject"] == mine.get("subject") and commits[i] == mine.get("commit"),
                     f"commit {i + 1} is {commits[i][:12]} '{subject}', {patch['file']}'s subject is '{patch['subject']}'")  # fmt: skip
        series_base = BASES[V4_SERIES].commit
        series = tree_delta(root, f"{series_base}^{{tree}}", branch["final_tree"])
        mine_delta = tree_delta(root, f"{base}^{{tree}}", f"{head}^{{tree}}")
        differing = sorted(p for p in set(series) | set(mine_delta) if series.get(p) != mine_delta.get(p))
        info["delta"] = {"files": len(mine_delta), "sha256": canonical_sha256(mine_delta), "excluded": [RUNTIME_LOCK]}
        need(not differing, f"the tree delta from the base to the tip is not the {V4_SERIES} series' delta ({len(differing)} paths differ, e.g. {differing[:3]})")
        need(info["delta"] == (record.get("delta") or {}), "the tree delta is not the one the apply record recorded")
        info["base_template_sha256"] = template_at(root, base)
        need(stored_template_sha256 is not None and info["base_template_sha256"] == stored_template_sha256,
             f"the base's template {info['base_template_sha256']} is not the archived {stored_template_sha256}")  # fmt: skip
        need(info["base_template_sha256"] == (record.get("template_sha256") or {}).get("base"), "the base's template is not the apply record's")
        expected = install_set(manifest)
        found = untracked_in_template(root)
        allowed = {p for p in expected if _under(p, PROJECT_DIR)}
        need(found == allowed, f"untracked or ignored files under the template are not the A02 install set: {sorted(found ^ allowed)[:5]}")
        for path, sha in expected.items():
            need((root / path).is_file() and file_sha256(root / path) == sha, f"the installed {path} is missing or changed")
        extra = {p[len(PROJECT_DIR) + 1 :]: sha for p, sha in expected.items() if _under(p, PROJECT_DIR)}
        info["template_extra_files"] = extra
        info["tip_template_sha256"] = info["redress_template_sha256"] = template_sha256_at(root, head, extra=extra)
        info["template_origin"] = V4_TEMPLATE_ORIGIN
        need(info["redress_template_sha256"] == (record.get("template_sha256") or {}).get("redress"),
             f"the redress tip's template {info['redress_template_sha256']} (git objects plus the A02 install set) is not the one the apply record recorded")  # fmt: skip
        info["equals_site_manifest_redress"] = info["redress_template_sha256"] == branch["template_sha256"].get("redress")
        # the runtime lock (the one file the delta leaves out, and the one replay_v3 hands to the suite): at the base and at the
        # tip it is the manifest's and the record's, and the template it pins is the computed redress template
        manifest_lock, mine_lock = branch.get("runtime_v3_lock") or {}, record.get("runtime_v3_lock") or {}
        base_lock, tip_lock = file_at(root, base, RUNTIME_LOCK), file_at(root, head, RUNTIME_LOCK)
        pinned = json.loads(_git(root, "cat-file", "blob", f"{head}:{RUNTIME_LOCK}")).get("template_sha256")
        info["runtime_v3_lock"] = {"path": RUNTIME_LOCK, "base_sha256": base_lock, "redress_sha256": tip_lock,
                                   "pinned_template_sha256": pinned}  # fmt: skip
        need(base_lock is not None and base_lock == manifest_lock.get("base_sha256") == mine_lock.get("base_sha256"),
             f"{RUNTIME_LOCK} at the base is {base_lock}, the manifest's {manifest_lock.get('base_sha256')}, the apply record's {mine_lock.get('base_sha256')}")  # fmt: skip
        need(tip_lock is not None and tip_lock == manifest_lock.get("redress_sha256") == mine_lock.get("redress_sha256"),
             f"{RUNTIME_LOCK} at the tip is {tip_lock}, the manifest's {manifest_lock.get('redress_sha256')}, the apply record's {mine_lock.get('redress_sha256')}")  # fmt: skip
        need(pinned == info["redress_template_sha256"] == mine_lock.get("pinned_template_sha256"),
             f"{RUNTIME_LOCK} at the tip pins the template {pinned}, not the computed redress template {info['redress_template_sha256']}")  # fmt: skip
    except (RedressRefused, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:  # a malformed record too
        failures.append(f"{type(exc).__name__}: {exc}")
    return {**info, "failures": failures}


def build_v4_record(
    root: Path, tip: str, *, site_record: Mapping[str, Any], clone_root: Path = CLONE_ROOT, tool: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The apply record of the v4 redress (target ``wp1``): what Lane C's site apply record says of the delivery, with this
    worktree's series (``root``, a worktree of the lane clone whose commits since ``V4_BASE`` up to ``tip`` are the site
    series' patches applied with ``git am --3way``), its delta and its computed redress template. It is checked with
    ``check_worktree`` before it is returned (``RedressRefused`` with every failure otherwise): a record is written only for a
    worktree that passes."""
    root = Path(root)
    head = _git(root, "rev-parse", "--verify", f"{tip}^{{commit}}")
    _, manifest, directory = load_import(str(site_record["version"]), clone_root)
    branch = manifest["branches"][V4_SERIES]
    commits = _git(root, "rev-list", "--reverse", f"{V4_BASE.commit}..{head}").split()
    patches = [
        {**{k: patch.get(k) for k in ("n", "file", "sha256", "subject")}, "commit": commit,
         "result_tree": _git(root, "rev-parse", f"{commit}^{{tree}}")}  # the tree on the v4 base, not the manifest's
        for patch, commit in zip(branch["patches"], commits, strict=False)
    ]
    delta = tree_delta(root, f"{V4_BASE.commit}^{{tree}}", f"{head}^{{tree}}")
    extra = {p[len(PROJECT_DIR) + 1 :]: sha for p, sha in install_set(manifest).items() if _under(p, PROJECT_DIR)}
    record = {
        "schema": SCHEMA_APPLY,
        "version": site_record["version"],
        "target": V4_TARGET,
        "derived_from": {"version": site_record["version"], "target": V4_SERIES, "base_commit": branch["base_commit"],
                         "final_tree": branch["final_tree"], "head": site_record.get("head")},  # fmt: skip
        "format": site_record.get("format"),
        "manifest": site_record.get("manifest"),
        "repo": site_record.get("repo"),
        "worktree": None,  # no redress-only worktree: the capture worktree is checked by its tip
        "branch": None,
        "base": {"commit": V4_BASE.commit, "name": V4_BASE.name, "ref": None},
        "patches": patches,
        "head": head,
        "final_tree": _git(root, "rev-parse", f"{head}^{{tree}}"),
        "runtime_v3_lock": {"path": RUNTIME_LOCK, "base_sha256": file_at(root, V4_BASE.commit, RUNTIME_LOCK),
                            "redress_sha256": file_at(root, head, RUNTIME_LOCK),
                            "pinned_template_sha256": json.loads(_git(root, "cat-file", "blob", f"{head}:{RUNTIME_LOCK}")).get("template_sha256")},  # fmt: skip
        "template_sha256": {
            "base": template_sha256_at(root, V4_BASE.commit),
            "redress": template_sha256_at(root, head, extra=extra),
            "origin": V4_TEMPLATE_ORIGIN,
            "site_manifest_redress": branch["template_sha256"].get("redress"),
            "how": "video.redress (= scenelab template_sha256)",
        },
        "delta": {"files": len(delta), "sha256": canonical_sha256(delta), "excluded": [RUNTIME_LOCK]},
        "a02_install": site_record.get("a02_install"),
        "apply_script": site_record.get("apply_script"),
        "references": site_record.get("references"),
        "compare": site_record.get("compare"),
        "import_record": site_record.get("import_record"),
        "applied_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "pushed": False,
        "tool": dict(tool or {}),
    }  # fmt: skip
    result = check_worktree(root, record, stored_template_sha256=record["template_sha256"]["base"], clone_root=clone_root, tip=head)
    if result["failures"]:
        raise RedressRefused("; ".join(result["failures"]))
    return record


def check_worktree(
    root: Path,
    record: Mapping[str, Any],
    *,
    stored_template_sha256: str | None,
    clone_root: Path = CLONE_ROOT,
    template_at: Callable[[Path, str], str] = template_sha256_at,
    tip: str | None = None,
) -> dict[str, Any]:
    """The preflight of a redressed worktree (see the module docstring): ``failures`` (empty when
    it passes), what was checked, and ``redress_template_sha256``: the template this worktree must
    build (the manifest's). Never raises for a failed check; the caller refuses.

    ``tip`` (WP10, ``replay_v3 --redress-record`` with ``--capture-patch-base``): the worktree is the redress tip plus
    the capture patch, so every check that names HEAD runs against this commit instead (the apply record's HEAD, the
    commits since the base, the final tree), and the checks of the worktree itself, which carries the capture
    patch on top, change in two places: it need not be the apply record's worktree (it must belong to the apply
    record's repository), and its template on disk is not the manifest's redress template. Instead the redress tip's
    template from git objects plus the A02 install set (``template_sha256_at(extra=...)``, files whose sha256 are
    checked on disk) must be the manifest's redress template, which ties the reconstruction to the manifest;
    ``template_extra_files`` returns that set for ``replay_v3.check_capture_patch`` (it computes the template at HEAD
    the same way), and ``observed_template_sha256`` is not computed here. The result then also has ``tip``,
    ``worktree``, ``worktree_head`` and ``tip_template_sha256``.

    ``template_at`` computes the template of the BASE commit (git objects), for a manifest series and for a v4 record
    (``_check_v4``) alike. It is not used for anything else: the redress tip's template (git objects plus the A02 install set)
    always goes through ``template_sha256_at(extra=...)``, whatever ``template_at`` is."""
    if record.get("target") == V4_TARGET:  # the v4-frozen base: no manifest series of its own (see ``V4_TARGET``)
        return _check_v4(root, record, stored_template_sha256=stored_template_sha256, clone_root=clone_root,
                         template_at=template_at, tip=tip)  # fmt: skip
    failures: list[str] = []
    root = Path(root)
    info: dict[str, Any] = {"version": record.get("version"), "target": record.get("target"),
                            "base": record.get("base"), "head": record.get("head")}  # fmt: skip

    def need(ok: bool, text: str) -> None:
        if not ok:
            failures.append(text)

    if tip is None:
        need(os.path.realpath(root) == os.path.realpath(str(record.get("worktree"))),
             f"the worktree is {root}, the apply record's is {record.get('worktree')}")  # fmt: skip
    try:
        if tip is None:
            head = _git(root, "rev-parse", "HEAD")
        else:
            if str(tip).startswith("-"):
                raise RedressRefused(f"the redress tip {tip!r} looks like an option")
            head = _git(root, "rev-parse", "--verify", f"{tip}^{{commit}}")
            info |= {"tip": head, "worktree": str(root), "worktree_head": _git(root, "rev-parse", "HEAD")}
            common = _git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
            want = Path(str(record.get("repo"))) / ".git"
            need(os.path.realpath(common) == os.path.realpath(want),
                 f"the worktree belongs to the repository {common}, the apply record's is {want}")  # fmt: skip
        status = _git(root, "status", "--porcelain", "--untracked-files=no")
        target = str(record.get("target"))
        base = str((record.get("base") or {}).get("commit"))
        need(head == record.get("head"),
             f"HEAD {head}, the apply record's {record.get('head')}" if tip is None
             else f"the redress tip {head}, the apply record's {record.get('head')}")  # fmt: skip
        need(not status, "the redressed worktree has uncommitted changes to tracked files")
        need(base == check_target(target).commit, f"base {base}, not the archived {check_target(target).commit}")
        _, manifest, directory = load_import(str(record.get("version")), clone_root)
        sums = read_sums(directory / SUMS_NAME)
        branch = manifest["branches"][target]
        need(file_sha256(directory / MANIFEST_NAME) == (record.get("manifest") or {}).get("sha256"),
             "the imported MANIFEST.json is not the one the apply record names")  # fmt: skip
        commits = _git(root, "rev-list", "--reverse", f"{base}..{head}").split()
        need(len(commits) == len(branch["patches"]), f"{len(commits)} commits since the base, {len(branch['patches'])} patches")
        for i, patch in enumerate(branch["patches"]):
            file = directory / patch["file"]
            sha = file_sha256(file) if file.is_file() else None
            recorded = record.get("patches") or []
            mine = recorded[i] if i < len(recorded) else {}
            need(sha == patch["sha256"] == sums.get(patch["file"]) == mine.get("sha256"),
                 f"{patch['file']}: sha256 {sha}, manifest {patch['sha256']}, {SUMS_NAME} {sums.get(patch['file'])}, record {mine.get('sha256')}")  # fmt: skip
            if i < len(commits):
                tree = _git(root, "rev-parse", f"{commits[i]}^{{tree}}")
                need(tree == patch["result_tree"], f"commit {i + 1} has tree {tree}, {patch['file']}'s result_tree is {patch['result_tree']}")
        need(_git(root, "rev-parse", f"{head}^{{tree}}" if tip is not None else "HEAD^{tree}") == branch["final_tree"],
             "HEAD's tree is not the manifest's final_tree" if tip is None
             else "the redress tip's tree is not the manifest's final_tree")  # fmt: skip
        info["base_template_sha256"] = template_at(root, base)
        need(stored_template_sha256 is not None and info["base_template_sha256"] == stored_template_sha256,
             f"the base's template {info['base_template_sha256']} is not the archived {stored_template_sha256}")  # fmt: skip
        need(info["base_template_sha256"] == branch["template_sha256"].get("base"), "the base's template is not the manifest's")
        expected = install_set(manifest)
        extra = untracked_in_template(root)
        allowed = {p for p in expected if _under(p, PROJECT_DIR)}
        need(extra == allowed, f"untracked or ignored files under the template are not the A02 install set: {sorted(extra ^ allowed)[:5]}")
        for path, sha in expected.items():
            need((root / path).is_file() and file_sha256(root / path) == sha, f"the installed {path} is missing or changed")
        info["redress_template_sha256"] = branch["template_sha256"].get("redress")
        if tip is None:
            info["observed_template_sha256"] = template_sha256_dir(root / PROJECT_DIR)
            need(info["observed_template_sha256"] == info["redress_template_sha256"],
                 f"the worktree's template {info['observed_template_sha256']} is not the manifest's redress {info['redress_template_sha256']}")  # fmt: skip
        else:
            extra = {p[len(PROJECT_DIR) + 1 :]: sha for p, sha in expected.items() if _under(p, PROJECT_DIR)}
            info["template_extra_files"] = extra
            info["tip_template_sha256"] = template_sha256_at(root, head, extra=extra)
            need(info["tip_template_sha256"] == info["redress_template_sha256"],
                 f"the redress tip's template {info['tip_template_sha256']} (git objects plus the A02 install set) is not the manifest's redress {info['redress_template_sha256']}")  # fmt: skip
    except (RedressRefused, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:  # a malformed record too
        failures.append(f"{type(exc).__name__}: {exc}")
    return {**info, "failures": failures}


def provenance_block(record: Mapping[str, Any], record_file: Path) -> dict[str, Any]:
    """What a replay.json / clip provenance says of the redress: FORMAT version, MANIFEST sha256,
    base tag and commit, every patch (file, sha256, result_tree), HEAD and final tree, the templates,
    the A02 hash record, the apply script, refs.json and compare/index.json, the apply record.
    ``RedressRefused`` for an apply record with a malformed field (e.g. ``manifest`` or a patch that
    is not a mapping), never a traceback: the one guard ``replay_v3`` (refusal, exit 2) and
    ``clip_common.redress_expectation`` (the builders and the renderer) share."""
    try:
        return _provenance_block(record, record_file)
    except (AttributeError, TypeError, KeyError) as exc:
        raise RedressRefused(f"{record_file} is a malformed apply record: {type(exc).__name__}: {exc}") from exc


def _provenance_block(record: Mapping[str, Any], record_file: Path) -> dict[str, Any]:
    block = {
        "version": record.get("version"),
        "target": record.get("target"),
        "format": record.get("format"),
        "manifest_sha256": (record.get("manifest") or {}).get("sha256"),
        "base": record.get("base"),
        "patches": [{k: p.get(k) for k in ("n", "file", "sha256", "result_tree")} for p in record.get("patches") or []],
        "head": record.get("head"),
        "final_tree": record.get("final_tree"),
        "template_sha256": {k: (record.get("template_sha256") or {}).get(k) for k in ("base", "redress")},  # the shape check_redress compares
        "a02_hash_record_sha256": (record.get("a02_install") or {}).get("hash_record_sha256"),
        "apply_script": record.get("apply_script"),
        "references": None if record.get("references") is None else {
            k: record["references"].get(k) for k in ("path", "sha256", "runs", "r42_problems")},
        "compare": record.get("compare"),
        "apply_record": {"path": str(record_file), "sha256": file_sha256(Path(record_file))},
    }  # fmt: skip
    # only the v4 redress (target wp1) has these; the block of a record without them is what it always was
    # (``clip_common.check_redress`` compares the block of a stored replay.json with this one, key by key)
    block |= {k: record[k] for k in ("derived_from", "delta") if record.get(k) is not None}
    if (origin := (record.get("template_sha256") or {}).get("origin")) is not None:
        block["template_origin"] = origin
    return block


# =============================================================================================
# the EditMode hook (R42 item 4): printed, never run here
# =============================================================================================


def editmode_command(record: Mapping[str, Any], test_filter: str, results_dir: Path) -> list[str]:
    """The Unity command for Lane C's physics-dump EditMode test in the redressed worktree: the
    worktree's own pinned editor (``config/runtime.v3.lock.json``), batch mode, its template, the
    filter; results and log under ``results_dir`` (below ``VIDEO_ROOT/raw``). V11b runs it under
    ``scenelab.ops.worker_lock`` with a calendar row; nothing here starts Unity."""
    root = Path(str(record["worktree"]))
    lock = json.loads((root / RUNTIME_LOCK).read_text(encoding="utf-8"))
    replay_common.require_under_raw(results_dir)
    stem = f"editmode-{record['target']}"
    return [
        str(lock["editor_path"]), "-batchmode", "-nographics",
        "-projectPath", str(root / str(lock.get("template_dir") or PROJECT_DIR)),
        "-runTests", "-testPlatform", "EditMode", "-testFilter", test_filter,
        "-testResults", str(Path(results_dir) / f"{stem}.xml"),
        "-logFile", str(Path(results_dir) / f"{stem}.log"),
    ]  # fmt: skip


# =============================================================================================
# command line
# =============================================================================================


def _tool() -> dict[str, Any]:
    return {**replay_common.git_head(CLONE_ROOT), "argv": list(sys.argv)}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="video.redress", description=(__doc__ or "").split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p_import = sub.add_parser("import-delivery", help="verify and import a delivery")
    p_import.add_argument("version")
    p_import.add_argument("--delivery-root", type=Path, default=DELIVERY_ROOT)
    p_wp1 = sub.add_parser("record-wp1", help="the apply record of the v4 redress (the site series on the WP1 base)")
    p_wp1.add_argument("--worktree", type=Path, required=True, help="a worktree of the lane clone at or above the redress tip")
    p_wp1.add_argument("--tip", required=True, help="the redress tip: the series' last commit on the v4 base")
    p_wp1.add_argument("--version", default="v2", help="the delivery whose site series it is (default v2)")
    p_wp1.add_argument("--out", type=Path, default=None, help="default VIDEO_ROOT/raw/redress/<version>/apply-wp1.json")
    for name, text in (("apply", "apply an imported delivery in the lane's clone"),
                       ("check", "the preflight of a redressed worktree"),
                       ("editmode-command", "print C's EditMode test command (not run)")):  # fmt: skip
        p = sub.add_parser(name, help=text)
        p.add_argument("version")
        p.add_argument("--target", required=True, choices=sorted(BASES))
        if name == "check":
            p.add_argument("--stored-template", required=True, help="the archived template_sha256")
        if name == "editmode-command":
            p.add_argument("--filter", default="PhysicsDump", help="the EditMode test filter")
    args = parser.parse_args(argv)
    try:
        if args.command == "import-delivery":
            result: Any = import_delivery(args.version, delivery_root=args.delivery_root, tool=_tool())
        elif args.command == "apply":
            result = apply(args.version, args.target, tool=_tool())
        elif args.command == "record-wp1":
            out = args.out or record_path(args.version, V4_TARGET)
            preflight.check_output_path(out)
            if out.exists():
                raise RedressRefused(f"{out} exists: the v4 redress was recorded already")
            result = build_v4_record(args.worktree, args.tip, site_record=load_record(record_path(args.version, "site")), tool=_tool())
            replay_common.write_json(out, result)
            print(f"redress: wrote {out}", file=sys.stderr)
        else:
            path = record_path(args.version, args.target)
            record = load_record(path)
            if args.command == "check":
                result = check_worktree(Path(record["worktree"]), record, stored_template_sha256=args.stored_template)
            else:
                result = editmode_command(record, args.filter, path.parent)
    except RedressRefused as exc:
        print(f"redress: refused: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 1 if isinstance(result, dict) and result.get("failures") else 0


if __name__ == "__main__":
    raise SystemExit(main())
