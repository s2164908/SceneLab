"""Accepted demonstration bundles stored as GitHub release assets (DEC-13, roadmap WS5 item 4).

``.gitignore`` keeps bundles and raw evidence out of Git, so a clean clone and CI cannot verify a
listed demonstration from the repository alone. DEC-13 publishes each one as an archive attached
to a release of this repository, with the archive's sha256 pinned in ``artifacts/release-v1.json``:

- :func:`pack_bundle` writes the archive deterministically (sorted entries, fixed times and owners,
  regular files only), so packing the same bundle twice gives the same hash;
- :func:`fetch_demonstrations` downloads each listed archive whose bundle is not on disk, refuses
  it unless its sha256 is the pinned one, and unpacks it where the manifest says the bundle lives,
  refusing any entry that is not a plain file or directory below that place.

Uploading an archive to a release is the operator's step (``gh release upload``); nothing here
publishes anything.
"""

from __future__ import annotations

import gzip
import hashlib
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

MAX_ASSET_BYTES = 2 * 1024**3  # GitHub's limit for one release file
API = "https://api.github.com"
_REPO = re.compile(r"github\.com[:/](?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?$")


class ReleaseAsset(BaseModel):
    """Where a demonstration's archive is published, and the hash it must have."""

    model_config = ConfigDict(extra="forbid")
    tag: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=255, pattern=r"^[A-Za-z0-9._-]+$")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


Download = Callable[[ReleaseAsset, Path], None]


class AssetError(ValueError):
    """An archive that cannot be fetched, does not match its pin, or is unsafe to unpack."""


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def pack_bundle(bundle_dir: Path, out: Path) -> str:
    """Write ``bundle_dir`` as a reproducible ``.tar.gz`` at ``out`` and return its sha256."""
    bundle_dir = Path(bundle_dir)
    if not (bundle_dir / "bundle.json").is_file():
        raise AssetError(f"{bundle_dir} is not a bundle (no bundle.json)")
    entries: list[Path] = []
    for path in sorted(
        bundle_dir.rglob("*"), key=lambda item: item.relative_to(bundle_dir).as_posix()
    ):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise AssetError(f"{path} is not a regular file or directory")
        entries.append(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    # mtime=0 and no file name in the gzip header keep the archive byte-for-byte reproducible.
    with (
        out.open("wb") as raw,
        gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as zipped,
        tarfile.open(fileobj=zipped, mode="w", format=tarfile.PAX_FORMAT) as archive,
    ):
        for path in entries:
            info = tarfile.TarInfo(path.relative_to(bundle_dir).as_posix())
            info.mtime, info.uid, info.gid, info.uname, info.gname = 0, 0, 0, "", ""
            if path.is_dir():
                info.type, info.mode = tarfile.DIRTYPE, 0o755
                archive.addfile(info)
            else:
                info.size, info.mode = path.stat().st_size, 0o644
                with path.open("rb") as handle:
                    archive.addfile(info, handle)
    return _sha256_file(out)


def unpack_bundle(archive_path: Path, target: Path) -> None:
    """Unpack a bundle archive into ``target``, refusing anything but files and directories below it."""
    if target.exists():
        raise AssetError(f"{target} already exists; a fetched bundle never overwrites one")
    staging = Path(tempfile.mkdtemp(prefix=".asset-", dir=target.parent))
    try:
        with tarfile.open(archive_path, mode="r:gz") as archive:
            for member in archive.getmembers():
                name = PurePosixPath(member.name)
                if (
                    name.is_absolute()
                    or ".." in name.parts
                    or not name.parts
                    or "\\" in member.name
                ):
                    raise AssetError(f"archive entry {member.name!r} leaves the bundle directory")
                if not (member.isfile() or member.isdir()):
                    raise AssetError(f"archive entry {member.name!r} is not a file or directory")
                destination = staging.joinpath(*name.parts)
                if member.isdir():
                    destination.mkdir(parents=True, exist_ok=True)
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                source = archive.extractfile(member)
                if source is None:
                    raise AssetError(f"archive entry {member.name!r} has no content")
                with source, destination.open("wb") as handle:
                    shutil.copyfileobj(source, handle)
        if not (staging / "bundle.json").is_file():
            raise AssetError("the archive holds no bundle.json at its top level")
        staging.rename(target)
    except (tarfile.TarError, OSError, EOFError) as exc:
        raise AssetError(f"cannot unpack {archive_path.name}: {exc}") from exc
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)


def fetch_demonstrations(
    demonstrations: list[Any], root: Path, *, download: Download | None = None
) -> list[str]:
    """Fetch and unpack each published demonstration whose bundle is not on disk.

    Returns one problem per demonstration that could not be restored; an empty list means every
    published bundle is in place. A bundle already on disk is left alone (``verify-release`` checks
    it against the manifest either way).
    """
    problems: list[str] = []
    fetch = download or github_download()
    for demo in demonstrations:
        asset: ReleaseAsset | None = getattr(demo, "asset", None)
        if asset is None:
            continue
        target = Path(root) / demo.bundle_path
        if (target / "bundle.json").is_file():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="scenelab-asset-") as scratch:
            archive = Path(scratch) / asset.name
            try:
                fetch(asset, archive)
                actual = _sha256_file(archive)
                if actual != asset.sha256:
                    raise AssetError(
                        f"{asset.name} has sha256 {actual}, not the pinned {asset.sha256}"
                    )
                unpack_bundle(archive, target)
            except (AssetError, OSError) as exc:
                problems.append(f"demonstration {demo.name}: {exc}")
    return problems


def repository_slug(root: Path | None = None) -> str | None:
    """``owner/name`` from ``GITHUB_REPOSITORY`` (CI) or the clone's ``origin`` remote."""
    if os.environ.get("GITHUB_REPOSITORY"):
        return os.environ["GITHUB_REPOSITORY"]
    try:
        url = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
            timeout=10,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    match = _REPO.search(url)
    return match.group("repo") if match else None


def github_token() -> str | None:
    """The repository token: ``GITHUB_TOKEN`` (CI), ``GH_TOKEN``, else the gh CLI's login."""
    for name in ("GITHUB_TOKEN", "GH_TOKEN"):
        if os.environ.get(name):
            return os.environ[name]
    if shutil.which("gh") is None:
        return None
    try:
        token = subprocess.run(
            ["gh", "auth", "token"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
            timeout=10,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return token or None


def github_download(
    *,
    repo: str | None = None,
    token: str | None = None,
    transport: Any = None,
) -> Download:
    """A downloader for release assets of this repository through the GitHub REST API."""

    def download(asset: ReleaseAsset, out: Path) -> None:
        import httpx

        slug = repo or repository_slug()
        if slug is None:
            raise AssetError("cannot tell which GitHub repository holds the release")
        secret = token or github_token()
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if secret:
            headers["Authorization"] = f"Bearer {secret}"
        # httpx drops the Authorization header when GitHub redirects the download to its storage host.
        with httpx.Client(
            base_url=API, headers=headers, transport=transport, follow_redirects=True, timeout=60
        ) as client:
            release = client.get(f"/repos/{slug}/releases/tags/{asset.tag}")
            if release.status_code != 200:
                raise AssetError(
                    f"release {asset.tag} of {slug} is not readable (HTTP {release.status_code})"
                )
            found = [
                item for item in release.json().get("assets", []) if item.get("name") == asset.name
            ]
            if not found:
                raise AssetError(f"release {asset.tag} has no asset named {asset.name}")
            if int(found[0].get("size", 0)) > MAX_ASSET_BYTES:
                raise AssetError(f"{asset.name} is larger than a release file may be")
            url = httpx.URL(str(found[0].get("url", "")))
            if (url.scheme, url.host) != ("https", httpx.URL(API).host):
                # The token is sent with this request, so it may only go to the GitHub API itself.
                raise AssetError(f"{asset.name} is not served by {API}; it is not downloaded")
            written = 0
            with client.stream(
                "GET", url, headers={"Accept": "application/octet-stream"}
            ) as response:
                if response.status_code != 200:
                    raise AssetError(f"{asset.name} did not download (HTTP {response.status_code})")
                with out.open("wb") as handle:
                    for block in response.iter_bytes():
                        written += len(block)
                        if written > MAX_ASSET_BYTES:
                            raise AssetError(f"{asset.name} is larger than a release file may be")
                        handle.write(block)

    return download


__all__ = [
    "AssetError",
    "ReleaseAsset",
    "fetch_demonstrations",
    "github_download",
    "pack_bundle",
    "unpack_bundle",
]
