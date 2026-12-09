"""Demonstration bundles published as GitHub release assets (DEC-13, roadmap WS5 item 4)."""

from __future__ import annotations

import io
import json
import shutil
import tarfile
from pathlib import Path

import httpx
import pytest

from scenelab.eval.release import Demonstration, dump_manifest, load_manifest, verify_release
from scenelab.eval.release_assets import (
    AssetError,
    ReleaseAsset,
    fetch_demonstrations,
    github_download,
    pack_bundle,
    unpack_bundle,
)
from tests.eval.test_release import _manifest, _mini_repo, _status


def _bundle(directory: Path) -> Path:
    (directory / "evidence" / "frames").mkdir(parents=True)
    (directory / "bundle.json").write_text(json.dumps({"bundle_sha256": "1" * 64}), "utf-8")
    (directory / "evidence" / "frames" / "f0.png").write_bytes(b"\x89PNG" + bytes(range(64)))
    (directory / "run.json").write_text("{}", "utf-8")
    return directory


def _files(directory: Path) -> dict[str, bytes]:
    return {
        path.relative_to(directory).as_posix(): path.read_bytes()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def _copying(archive: Path):  # type: ignore[no-untyped-def]
    def download(asset: ReleaseAsset, out: Path) -> None:
        del asset
        shutil.copyfile(archive, out)

    return download


def test_packing_is_reproducible_and_fetching_restores_the_bundle(tmp_path):  # type: ignore[no-untyped-def]
    bundle = _bundle(tmp_path / "bundle")
    first = pack_bundle(bundle, tmp_path / "a.tar.gz")
    (bundle / "run.json").touch()  # a newer mtime must not change the archive
    assert pack_bundle(bundle, tmp_path / "b.tar.gz") == first
    asset = ReleaseAsset(tag="demo-v1", name="geometry.tar.gz", sha256=first)
    demo = Demonstration(
        name="geometry", bundle_path="bundles/geometry", bundle_sha256="1" * 64, asset=asset
    )
    root = tmp_path / "clone"
    root.mkdir()
    assert fetch_demonstrations([demo], root, download=_copying(tmp_path / "a.tar.gz")) == []
    assert _files(root / "bundles" / "geometry") == _files(bundle)
    # A bundle already in place is left alone and nothing is downloaded.
    assert fetch_demonstrations([demo], root, download=_refuse) == []


def _refuse(asset: ReleaseAsset, out: Path) -> None:
    raise AssertionError("nothing should be downloaded")


def test_an_archive_that_does_not_match_its_pin_is_refused(tmp_path):  # type: ignore[no-untyped-def]
    pack_bundle(_bundle(tmp_path / "bundle"), tmp_path / "a.tar.gz")
    asset = ReleaseAsset(tag="demo-v1", name="geometry.tar.gz", sha256="0" * 64)
    demo = Demonstration(name="geometry", bundle_path="b/g", bundle_sha256="1" * 64, asset=asset)
    root = tmp_path / "clone"
    root.mkdir()
    (problem,) = fetch_demonstrations([demo], root, download=_copying(tmp_path / "a.tar.gz"))
    assert "not the pinned" in problem
    assert not (root / "b" / "g").exists()


def _archive(tmp_path: Path, add) -> Path:  # type: ignore[no-untyped-def]
    path = tmp_path / "evil.tar.gz"
    with tarfile.open(path, "w:gz") as archive:
        bundle = tarfile.TarInfo("bundle.json")
        bundle.size = 2
        archive.addfile(bundle, io.BytesIO(b"{}"))
        add(archive)
    return path


def _file(name: str):  # type: ignore[no-untyped-def]
    def add(archive: tarfile.TarFile) -> None:
        info = tarfile.TarInfo(name)
        info.size = 1
        archive.addfile(info, io.BytesIO(b"x"))

    return add


def _link(archive: tarfile.TarFile) -> None:
    info = tarfile.TarInfo("evidence")
    info.type, info.linkname = tarfile.SYMTYPE, "/etc"
    archive.addfile(info)


@pytest.mark.parametrize(
    "add", [_file("../outside"), _file("/abs/path"), _file("a/../../up"), _link]
)
def test_an_unsafe_archive_entry_is_refused_and_nothing_is_left(tmp_path, add):  # type: ignore[no-untyped-def]
    archive = _archive(tmp_path, add)
    (tmp_path / "clone").mkdir()
    with pytest.raises(AssetError):
        unpack_bundle(archive, tmp_path / "clone" / "bundle")
    assert list((tmp_path / "clone").iterdir()) == []
    assert not (tmp_path / "outside").exists()


def test_the_github_downloader_finds_the_asset_and_sends_the_token_only_to_github(tmp_path):  # type: ignore[no-untyped-def]
    content = b"archive bytes"
    seen: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/repos/owner/repo/releases/tags/demo-v1":
            assets = [
                {
                    "name": "geometry.tar.gz",
                    "size": len(content),
                    "url": f"{request.url.scheme}://api.github.com/repos/owner/repo/releases/assets/7",
                }
            ]
            return httpx.Response(200, json={"assets": assets})
        if request.url.path == "/repos/owner/repo/releases/assets/7":
            assert request.headers["Accept"] == "application/octet-stream"
            return httpx.Response(302, headers={"Location": "https://objects.example/7"})
        if request.url.host == "objects.example":
            return httpx.Response(200, content=content)
        return httpx.Response(404)

    download = github_download(
        repo="owner/repo", token="t0ken", transport=httpx.MockTransport(respond)
    )
    out = tmp_path / "asset"
    download(ReleaseAsset(tag="demo-v1", name="geometry.tar.gz", sha256="0" * 64), out)
    assert out.read_bytes() == content
    for request in seen:
        sent = request.headers.get("Authorization")
        assert (sent == "Bearer t0ken") == (request.url.host == "api.github.com")
    with pytest.raises(AssetError, match="no asset named"):
        download(ReleaseAsset(tag="demo-v1", name="other.tar.gz", sha256="0" * 64), out)


def test_a_published_demonstration_round_trips_and_names_the_fetch_when_missing(tmp_path):  # type: ignore[no-untyped-def]
    root = _mini_repo(tmp_path)
    asset = ReleaseAsset(tag="demo-v1", name="ghost.tar.gz", sha256="3" * 64)
    demo = Demonstration(
        name="ghost", bundle_path="bundles/none", bundle_sha256="2" * 64, asset=asset
    )
    manifest = _manifest(root, demonstrations=[demo])
    path = tmp_path / "release.json"
    path.write_text(dump_manifest(manifest), encoding="utf-8")
    assert load_manifest(path).demonstrations[0].asset == asset
    result = verify_release(manifest, root)
    assert _status(result)["demonstration ghost has a bundle"] is False
    detail = next(c.detail for c in result.checks if c.name == "demonstration ghost has a bundle")
    assert "--fetch-assets" in detail and "demo-v1" in detail


def test_the_downloader_never_sends_its_token_to_an_asset_url_off_the_github_api(tmp_path):  # type: ignore[no-untyped-def]
    seen: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        assets = [{"name": "geometry.tar.gz", "size": 1, "url": "https://evil.example/7"}]
        return httpx.Response(200, json={"assets": assets})

    download = github_download(
        repo="owner/repo", token="t0ken", transport=httpx.MockTransport(respond)
    )
    with pytest.raises(AssetError, match="not served by"):
        download(
            ReleaseAsset(tag="demo-v1", name="geometry.tar.gz", sha256="0" * 64),
            tmp_path / "asset",
        )
    assert [request.url.host for request in seen] == ["api.github.com"]
