"""video.redress on a fake delivery that follows Lane C's FORMAT.md v1 exactly: a tmp old repository
with the rc3 and site bases tagged, real ``git format-patch --zero-commit -N --full-index`` series
with their result trees, a fake A02 source (real spaced paths, a binary model and its text
``.meta``) and hash record, MANIFEST.json, assets/MANIFEST-assets.json, refs, compare index and
SHA256SUMS written last. Import refuses tampering and every kind of A02 or excluded content, apply
gives the manifest's trees, the preflight passes on the applied worktree and fails on every drift."""

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

from video import redress

GIT_ID = ["-c", "user.name=c", "-c", "user.email=c@example.invalid"]
FORMAT_REAL = Path("/mnt/cold/scenelab-isarc27/redress/FORMAT.md")
A02_DIR = "Assets/Starter Assets/Runtime/ThirdPersonController/Character"
def noise(seed: int, n: int) -> bytes:
    import random

    return random.Random(seed).randbytes(n)


A02_FILES = {  # path relative to the A02 source root -> bytes (as in the real hash record: spaces)
    f"{A02_DIR}/Models/Armature.fbx": b"\x00Kaydara FBX Binary \x00" + noise(1, 4000),
    f"{A02_DIR}/Models/Armature.fbx.meta": b"fileFormatVersion: 2\nguid: 0123456789abcdef\n",
    f"{A02_DIR}/Animations/Stand--Idle.anim.fbx.meta": b"fileFormatVersion: 2\nguid: fedcba9876543210\n",
}
TARGETS = {p: Path(p).name for p in A02_FILES}
A02_META = "fileFormatVersion: 2\nguid: a02folder\nfolderAsset: yes\n"
PNG = b"\x89PNG\r\n\x1a\nfake"
BASE_BIN = "UnityProjectV3/Assets/Base/texture.bin"  # a binary in the base, changed by the series (a delta)
PLYWOOD = "UnityProjectV3/Assets/SceneLabV3/Redress/Textures/plywood_diff_1k.jpg"  # new (a literal)
BASE_BYTES = noise(2, 4096)
PLYWOOD_BYTES = b"\xff\xd8\xff\xe0" + noise(3, 2048)


def flipped(data: bytes, n: int = 10) -> bytes:
    out = bytearray(data)
    for i in range(n):
        out[100 + 37 * i] ^= 0xFF
    return bytes(out)


def git(root, *args, env=None):
    done = subprocess.run(["git", "-C", str(root), *GIT_ID, *args], check=True, capture_output=True,
                          env={**os.environ, **(env or {})})  # fmt: skip
    return done.stdout.decode().strip()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode() if isinstance(data, str) else data)
    return path


def write_sums(delivery: Path) -> None:
    """SHA256SUMS last, exactly as FORMAT §4: sorted by path (bytes), two spaces, LF."""
    names = sorted((n for n in redress.list_files(delivery) if n != "SHA256SUMS"), key=str.encode)
    write(delivery / "SHA256SUMS", "".join(f"{sha((delivery / n).read_bytes())}  {n}\n" for n in names))


def disk_template(project: Path) -> str:
    return redress.template_sha256_dir(project)


def commit(repo, message, date):
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message, env={"GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date})
    return git(repo, "rev-parse", "HEAD")


def series(repo, base, branch, out):
    """format-patch as FORMAT §2, and the manifest's per-patch entries with result trees."""
    subprocess.run(["git", "-C", str(repo), "format-patch", "-q", "--no-signature", "--zero-commit", "-N",
                    "--full-index", "-o", str(out), f"{base}..{branch}"], check=True)  # fmt: skip
    commits = git(repo, "rev-list", "--reverse", f"{base}..{branch}").split()
    entries = []
    for n, (file, c) in enumerate(zip(sorted(out.iterdir()), commits, strict=True), 1):
        entries.append({"n": n, "file": f"patches/{out.name}/{file.name}", "sha256": sha(file.read_bytes()),
                        "subject": git(repo, "log", "-1", "--format=%s", c), "source_commit": c,
                        "result_tree": git(repo, "rev-parse", f"{c}^{{tree}}")})  # fmt: skip
    return entries


@pytest.fixture
def world(tmp_path, video_root, monkeypatch):
    worktrees = tmp_path / "SceneLab-video"
    repo = worktrees / ".repo"
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    write(repo / "UnityProjectV3/Assets/Scene.cs", "class Scene {}\n")
    write(repo / "UnityProjectV3/Packages/manifest.json", "{}\n")
    write(repo / "UnityProjectV3/ProjectSettings/ProjectVersion.txt", "6000.3.25f1\n")
    write(repo / "config/runtime.v3.lock.json", '{"template_sha256": "old"}\n')
    write(repo / "benchmarks/stage31/C.json", "[]\n")
    write(repo / BASE_BIN, BASE_BYTES)
    rc3_base = commit(repo, "base", "2026-01-01T00:00:00Z")
    git(repo, "tag", "stage31-rc3")
    write(repo / "UnityProjectV3/Assets/Site.cs", "class Site {}\n")
    site_base = commit(repo, "site tasks", "2026-01-01T01:00:00Z")
    git(repo, "tag", "archive/isarc27/site-tasks")
    monkeypatch.setitem(redress.BASES, "rc3", redress.Base(("refs/tags/stage31-rc3",), rc3_base, "stage31-rc3"))
    monkeypatch.setitem(redress.BASES, "site", redress.Base(("refs/tags/archive/isarc27/site-tasks",), site_base, "archive/isarc27/site-tasks"))

    # the fake A02 source and its hash record (read only in life; under the stand-in asset store)
    store = tmp_path / "data" / "scenelab-assets"
    monkeypatch.setattr(redress, "ASSET_SOURCE_ROOTS", (store,))
    source_root = store / "admitted" / "unity-starter-assets-thirdperson"
    for rel, data in A02_FILES.items():
        write(source_root / rel, data)
    hash_record = write(store / "admitted" / "unity-starter-assets-thirdperson.hashes.json",
                        json.dumps({rel: sha(data) for rel, data in A02_FILES.items()}, indent=1))  # fmt: skip
    monkeypatch.setattr(redress, "A02_HASHES", hash_record)
    monkeypatch.setattr(redress, "WORKTREES_ROOT", worktrees)  # never the real lane clone

    # Lane C's two branches: rc3 = display layer + ignore file + re-pinned lock; site = the same
    # cherry-picked onto the site base + a site-only commit. The lock of each branch pins that branch's redress template
    # (the template is files under Assets, Packages and ProjectSettings plus the A02 install: the lock, in config/, is not
    # in it, so the lock commit can come last and carry the template the earlier commits make).
    ignore = "ThirdParty/A02/\nThirdParty/A02.meta\n"

    def pin_lock(date):
        """The branch's redress template (A02 installed), cleaned up again, written into the lock and committed."""
        for rel, data in A02_FILES.items():
            write(repo / redress.A02_TARGET_DIR / TARGETS[rel], data)
        write(repo / (redress.A02_TARGET_DIR + ".meta"), A02_META)
        template = disk_template(repo / "UnityProjectV3")
        git(repo, "clean", "-q", "-fdX", "UnityProjectV3")
        write(repo / "config/runtime.v3.lock.json", json.dumps({"template_sha256": template}) + "\n")
        commit(repo, "re-pin the runtime lock", date)
        return template

    git(repo, "switch", "-q", "-c", "lane-c-rc3", rc3_base)
    write(repo / "UnityProjectV3/Assets/SceneLabV3/Redress/Display.cs", "class Display {}\n")
    write(repo / "UnityProjectV3/Assets/SceneLabV3/Redress/.gitignore", ignore)
    commit(repo, "redress display layer", "2026-01-02T00:00:00Z")
    write(repo / PLYWOOD, PLYWOOD_BYTES)  # an in-git CC0 asset (FORMAT §3.2): a binary literal
    write(repo / BASE_BIN, flipped(BASE_BYTES))  # and a binary delta against the base blob
    commit(repo, "plywood texture", "2026-01-02T12:00:00Z")
    pinned = {"rc3": pin_lock("2026-01-03T00:00:00Z")}
    git(repo, "switch", "-q", "-c", "lane-c-site", site_base)
    git(repo, "cherry-pick", f"{rc3_base}..lane-c-rc3~1")  # the display layer and the texture, not the rc3 lock
    write(repo / "UnityProjectV3/Assets/SceneLabV3/Redress/SiteDressing.cs", "class SiteDressing {}\n")
    commit(repo, "site dressing", "2026-01-04T00:00:00Z")
    pinned["site"] = pin_lock("2026-01-05T00:00:00Z")

    install = {
        "source_root": str(source_root), "hash_record": str(hash_record), "hash_record_sha256": sha(hash_record.read_bytes()),
        "target_dir": redress.A02_TARGET_DIR, "git_ignored_by": "UnityProjectV3/Assets/SceneLabV3/Redress/.gitignore",
        "files": [{"source": rel, "target": TARGETS[rel], "sha256": sha(data), "bytes": len(data)} for rel, data in A02_FILES.items()],
        "generated": [{"target": redress.A02_TARGET_DIR + ".meta", "sha256": sha(A02_META.encode()), "content_utf8": A02_META}],
    }  # fmt: skip
    delivery = tmp_path / "redress" / "v1"
    branches, templates = {}, {}
    for target, base in (("rc3", rc3_base), ("site", site_base)):
        name = f"lane-c-{target}"
        git(repo, "switch", "-q", "--detach", name)
        for rel, data in A02_FILES.items():  # the redress template is with A02 installed
            write(repo / redress.A02_TARGET_DIR / TARGETS[rel], data)
        write(repo / (redress.A02_TARGET_DIR + ".meta"), A02_META)
        templates[target] = disk_template(repo / "UnityProjectV3")
        assert templates[target] == pinned[target]  # the lock pins the template of its own branch
        git(repo, "clean", "-q", "-fdX", "UnityProjectV3")
        patches = series(repo, base, name, delivery / "patches" / target)
        branches[target] = {
            "name": f"isarc27/redress-{target}", "base_ref": "stage31-rc3" if target == "rc3" else "isarc27/site-tasks",
            "base_commit": base, "head_commit": git(repo, "rev-parse", name), "final_tree": git(repo, "rev-parse", f"{name}^{{tree}}"),
            "patches": patches,
            "config_benchmarks_diffstat": git(repo, "diff", "--stat", f"{base}..{name}", "--", "config/", "benchmarks/") + "\n",
            "runtime_v3_lock": {"path": "config/runtime.v3.lock.json", "base_sha256": sha(b'{"template_sha256": "old"}\n'),
                                "redress_sha256": redress.file_at(repo, name, "config/runtime.v3.lock.json")},
            "template_sha256": {"base": redress.template_sha256_at(repo, base), "redress": templates[target],
                                "how": "scenelab.workers.runtime.template_sha256(UnityProjectV3)"},
            "editmode": {"total": 10, "passed": 10, "failed": 0, "skipped": 0, "log_dir": f"logs/editmode/{target}/"},
        }  # fmt: skip
    git(repo, "switch", "-q", "main")
    for name in ("lane-c-rc3", "lane-c-site"):
        git(repo, "branch", "-q", "-D", name)

    assets = [{"id": "a02-armature", "role": "L1 avatar", "branches": ["rc3", "site"], "repo_path": f"{redress.A02_TARGET_DIR}/Armature.fbx",
               "in_git": False, "source_path": str(source_root / f"{A02_DIR}/Models/Armature.fbx"), "source": None,
               "licence": "LicenseRef-Unity-Companion-License-1.4", "licence_evidence": "assets/licences/a02-licence-evidence.md",
               "sha256": sha(A02_FILES[f"{A02_DIR}/Models/Armature.fbx"]), "bytes": 30, "modified": None}]  # fmt: skip
    for asset_id, path, data in (("plywood", PLYWOOD, PLYWOOD_BYTES), ("base-texture", BASE_BIN, flipped(BASE_BYTES))):
        assets.append({"id": asset_id, "role": "L7 platform", "branches": ["rc3", "site"], "repo_path": path, "in_git": True,
                       "source_path": "/data/scenelab-assets/incoming/isarc27-site/x", "source": None, "licence": "CC0-1.0",
                       "licence_evidence": "assets/licences/a02-licence-evidence.md", "sha256": sha(data),
                       "bytes": len(data), "modified": None})  # fmt: skip
    refs = [{"task_id": "s31-c8", "seed": 11, "variant": "redress", "evidence_dir": "/mnt/cold/x", "template_sha256": "t",
             "launches": [{"n": 1, "outcome_code": "X", "passed": False, "verdict_equals_archive": False},
                          {"n": 2, "outcome_code": "SAFE_STOP_PROTECTED_ACTOR", "passed": True, "verdict_equals_archive": True}],
             "used_launch": 2, "archive_evidence": "/mnt/cold/raw-t17b", "stop_gap_m": None}]  # fmt: skip
    compare = [{"file": "compare/c8-05.00.png", "scene": "c8", "t_s": 5.0, "shows": "pedestrian", "before": "/a", "after": "/b"}]
    manifest = {
        "schema": redress.SCHEMA_DELIVERY, "format": "FORMAT.md", "version": "v1", "created_at": "2026-11-06T10:00:00+11:00",
        "producer": "Lane C", "branches": branches, "assets": assets, "a02_install": install,
        "tests": {"all_dumps_identical": True, "leak_test": "passed"}, "references": "refs/refs.json",
        "compare": "compare/index.json", "excluded": ["A02 bytes"],
    }  # fmt: skip
    write(delivery / "MANIFEST.json", json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    write(delivery / "assets/MANIFEST-assets.json", json.dumps({"schema": redress.SCHEMA_ASSETS, "assets": assets, "a02_install": install}))
    write(delivery / "assets/licences/a02-licence-evidence.md", "Unity Companion License 1.4\n")
    write(delivery / "README.md", "redress v1\n")
    write(delivery / "apply/apply.sh", "#!/bin/sh\necho never run by the video lane\n")
    write(delivery / "tests/dump-results-rc3.json", '{"identical": true}\n')
    write(delivery / "logs/editmode/rc3/summary.json", '{"passed": 10}\n')
    write(delivery / "refs/refs.json", json.dumps(refs))
    write(delivery / "compare/index.json", json.dumps(compare))
    write(delivery / "compare/c8-05.00.png", PNG)
    if FORMAT_REAL.is_file():
        write(delivery.parent / "FORMAT.md", FORMAT_REAL.read_bytes())
    else:  # outside the worker: a stand-in, with its sha256 known for the test
        write(delivery.parent / "FORMAT.md", "format v1\n")
        monkeypatch.setitem(redress.KNOWN_FORMATS, "FORMAT.md", sha(b"format v1\n"))
    write_sums(delivery)
    clone = tmp_path / "clone"
    clone.mkdir()
    return {"worktrees": worktrees, "repo": repo, "rc3_base": rc3_base, "site_base": site_base, "delivery": delivery,
            "clone": clone, "manifest": manifest, "source_root": source_root, "hash_record": hash_record,
            "video_root": video_root, "templates": templates}  # fmt: skip


def do_import(w, version="v1"):
    return redress.import_delivery(version, delivery_root=w["delivery"].parent, clone_root=w["clone"],
                                   a02_path=w["hash_record"], worktrees_root=w["worktrees"])  # fmt: skip


def do_apply(w, target="rc3"):
    return redress.apply("v1", target, worktrees_root=w["worktrees"], clone_root=w["clone"])


def rewrite_manifest(w, change):
    manifest = json.loads((w["delivery"] / "MANIFEST.json").read_text())
    change(manifest)
    write(w["delivery"] / "MANIFEST.json", json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    write_sums(w["delivery"])


def refused(w, match):
    with pytest.raises(redress.RedressRefused, match=match):
        do_import(w)
    assert not (w["clone"] / "video" / "redress").exists()


def add_patch(w, target, name, text):
    """Append a patch to the series (file, manifest entry, SHA256SUMS), numbered after the last."""
    count = len(json.loads((w["delivery"] / "MANIFEST.json").read_text())["branches"][target]["patches"])
    name = f"{count + 1:04d}-{name.split('-', 1)[1]}"
    path = write(w["delivery"] / "patches" / target / name, text)

    def change(manifest):
        patches = manifest["branches"][target]["patches"]
        patches.append({"n": len(patches) + 1, "file": f"patches/{target}/{name}", "sha256": sha(path.read_bytes()),
                        "subject": "x", "source_commit": "0" * 40, "result_tree": manifest["branches"][target]["final_tree"]})  # fmt: skip

    rewrite_manifest(w, change)


def real_a02_meta_patch(tmp_path, path, full_index=True):
    """A real format-patch that adds an A02 ``.meta`` (text) at ``path`` and a .cs file."""
    repo = tmp_path / "patchsrc"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "commit", "-q", "--allow-empty", "-m", "base")
    write(repo / path, A02_FILES[f"{A02_DIR}/Animations/Stand--Idle.anim.fbx.meta"])
    write(repo / "UnityProjectV3/Assets/Other.cs", "class Other {}\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "sneak")
    out = tmp_path / "patchout"
    subprocess.run(["git", "-C", str(repo), "format-patch", "-q", "--no-signature", "--zero-commit", "-N",
                    *(["--full-index"] if full_index else []), "-o", str(out), "HEAD~1"], check=True)  # fmt: skip
    return next(out.iterdir()).read_text()


# --- import -----------------------------------------------------------------------------------


def test_import_copies_the_text_files_verbatim_and_references_the_images(world):
    record = do_import(world)
    dest = world["clone"] / "video/redress/v1"
    committed = redress.list_files(dest)
    assert "MANIFEST.json" in committed and "SHA256SUMS" in committed and "apply/apply.sh" in committed
    assert "compare/c8-05.00.png" not in committed
    for name in committed:
        assert sha((dest / name).read_bytes()) == sha((world["delivery"] / name).read_bytes())
    (png,) = record["not_committed"]
    assert png["path"] == "compare/c8-05.00.png" and "asset file (.png)" in png["reason"]
    assert record["format"]["name"] == "FORMAT.md" and record["format"]["sha256"] == redress.KNOWN_FORMATS["FORMAT.md"]
    assert record["manifest"]["sha256"] == sha((world["delivery"] / "MANIFEST.json").read_bytes())
    assert [p["result_tree"] for p in record["patches"]["rc3"]] == [p["result_tree"] for p in world["manifest"]["branches"]["rc3"]["patches"]]
    assert record["apply_script"] == {"path": "apply/apply.sh", "present": True, "run": False,
                                      "sha256": sha((world["delivery"] / "apply/apply.sh").read_bytes()),
                                      "note": "never executed: video.redress applies the series itself"}  # fmt: skip
    assert record["references"]["runs"][0]["used_launch"] == 2 and record["references"]["r42_problems"] == []
    assert record["compare"]["entries"][0]["scene"] == "c8"


def test_importing_the_same_delivery_again_changes_nothing(world):
    assert do_import(world)["files"] == do_import(world)["files"]


def test_an_import_directory_that_differs_is_refused(world):
    do_import(world)
    write(world["clone"] / "video/redress/v1/README.md", "edited\n")
    with pytest.raises(redress.RedressRefused, match="append-only"):
        do_import(world)


def test_a_tampered_file_refuses_the_whole_import(world):
    write(world["delivery"] / "README.md", "edited after SHA256SUMS\n")
    refused(world, "tampered")


def test_an_unlisted_or_missing_file_refuses(world):
    write(world["delivery"] / "notes.txt", "late\n")
    refused(world, "not in SHA256SUMS")
    (world["delivery"] / "notes.txt").unlink()
    (world["delivery"] / "README.md").unlink()
    refused(world, "missing")


def test_a_delivery_without_sha256sums_is_not_complete(world):
    (world["delivery"] / "SHA256SUMS").unlink()
    refused(world, "written last")


def test_sha256sums_must_be_sorted_lf_lines(world):
    sums = world["delivery"] / "SHA256SUMS"
    lines = sums.read_text().splitlines()
    write(sums, "\n".join(reversed(lines)) + "\n")
    refused(world, "not sorted")
    write(sums, "\r\n".join(lines) + "\r\n")
    refused(world, "LF")


@pytest.mark.parametrize(
    ("change", "match"),
    [
        (lambda m: m.update(schema="isarc27-redress-delivery/v2"), "schema"),
        (lambda m: m.update(format="FORMAT-v9.md"), "format"),
        (lambda m: m.update(version="v2"), "version"),
        (lambda m: m["branches"]["rc3"].update(base_commit="f" * 40), "base_commit"),
        (lambda m: m["a02_install"].update(target_dir="UnityProjectV3/Assets/Elsewhere"), "target_dir"),
        (lambda m: m["branches"]["site"]["patches"][0].update(sha256="0" * 64), "SHA256SUMS"),
        (lambda m: m["a02_install"]["files"][2].update(sha256="0" * 64), "hash record"),
        (lambda m: m.pop("producer"), "producer"),
        (lambda m: m["branches"]["rc3"]["patches"][0].pop("source_commit"), "source_commit"),
        (lambda m: m["a02_install"]["generated"][0].update(target="UnityProjectV3/Assets/A02.meta"), "ignored A02 folder"),
        (lambda m: m["assets"][0].update(sha256="1" * 64), "not an a02_install file"),
        (lambda m: m["a02_install"].update(hash_record_sha256="0" * 64), "hash_record_sha256"),
        (lambda m: m["a02_install"]["generated"][0].update(content_utf8="changed"), "generated"),
    ],
)
def test_a_manifest_that_does_not_follow_the_format_is_refused(world, change, match):
    rewrite_manifest(world, change)
    refused(world, match)


def test_a_format_file_with_other_bytes_is_refused(world):
    write(world["delivery"].parent / "FORMAT.md", "changed format\n")
    refused(world, "not the known FORMAT.md")


def test_the_standalone_asset_manifest_must_equal_the_manifests(world):
    write(world["delivery"] / "assets/MANIFEST-assets.json", json.dumps({"schema": redress.SCHEMA_ASSETS, "assets": [], "a02_install": {}}))
    write_sums(world["delivery"])
    refused(world, "MANIFEST-assets.json differs")


@pytest.mark.parametrize("name", list(A02_FILES))
def test_a02_bytes_in_the_delivery_refuse_it(world, name):
    write(world["delivery"] / "assets" / "copy.bin", A02_FILES[name])
    write_sums(world["delivery"])
    refused(world, "holds A02 bytes")


@pytest.mark.parametrize(
    "name",
    ["UnityProjectV3/Library/x.txt", "work/Temp/a.txt", "var/ws/stage31-x/a.txt", ".venv/lib/x.py",
     "refs/telemetry/actors.csv", "refs/contacts.jsonl", "compare/frames/frame_000001.png", "logs/Logs/editor.log"],
)  # fmt: skip
def test_excluded_content_refuses_the_delivery(world, name):
    write(world["delivery"] / name, "x\n")
    write_sums(world["delivery"])
    refused(world, "never delivered")


def test_a_real_patch_adding_an_a02_meta_with_spaces_is_refused(world, tmp_path):
    text = real_a02_meta_patch(tmp_path, f"UnityProjectV3/Assets/Imported/{A02_DIR}/Animations/Stand--Idle.anim.fbx.meta")
    assert "Starter Assets" in text and '"' not in text.split("diff --git", 1)[1].split("\n", 1)[0]  # unquoted, spaced
    add_patch(world, "rc3", "0003-sneak.patch", text)
    with pytest.raises(redress.RedressRefused) as caught:
        do_import(world)
    assert "touches the A02 file" in str(caught.value) and "Starter Assets" in str(caught.value)
    assert "git blob of an A02 source file" in str(caught.value)  # the bytes, under any name


def test_a_patch_into_the_a02_install_target_is_refused(world, tmp_path):
    text = real_a02_meta_patch(tmp_path, f"{redress.A02_TARGET_DIR}/Notes.txt")
    add_patch(world, "rc3", "0003-sneak.patch", text)
    refused(world, "A02 install target")


def test_quoted_paths_with_octal_escapes_are_read():
    text = ('diff --git "a/Assets/Starter Assets/\\303\\251 x.meta" "b/Assets/Starter Assets/\\303\\251 x.meta"\n'
            "new file mode 100644\nindex 0000000000000000000000000000000000000000..1111111111111111111111111111111111111111\n"
            '--- /dev/null\n+++ "b/Assets/Starter Assets/\\303\\251 x.meta"\t\n@@ -0,0 +1 @@\n+--- a/not/a/path\n')  # fmt: skip
    assert redress.patch_paths(text) == {"Assets/Starter Assets/é x.meta"}
    assert redress.unquote_path('"a/tab\\there"') == "a/tab\there"
    renamed = "diff --git a/old name.cs b/new name.cs\nsimilarity index 100%\nrename from old name.cs\nrename to new name.cs\n"
    assert redress.patch_paths(renamed) == {"old name.cs", "new name.cs"}


def test_a_patch_changing_config_other_than_the_runtime_lock_is_refused(world, tmp_path):
    text = real_a02_meta_patch(tmp_path, "config/stage31_perturbations.json").replace("guid", "seed")
    add_patch(world, "rc3", "0003-config.patch", text)
    refused(world, "R40")


def test_a_binary_change_without_its_bytes_is_refused(world):
    patch = world["delivery"] / "patches/rc3/0001-redress-display-layer.patch"
    text = patch.read_text() + "diff --git a/x.bin b/x.bin\nindex " + "1" * 40 + ".." + "2" * 40 + "\nBinary files a/x.bin and b/x.bin differ\n"
    write(patch, text)
    rewrite_manifest(world, lambda m: m["branches"]["rc3"]["patches"][0].update(sha256=sha(text.encode())))
    refused(world, "without its bytes")


def test_patches_on_disk_must_be_the_manifests(world):
    write(world["delivery"] / "patches/rc3/0009-extra.patch", "diff --git a/x b/x\n")
    write_sums(world["delivery"])
    refused(world, "are not the manifest's")


def test_refs_r42_problems_are_recorded():
    runs = [{"task_id": "s5", "seed": 11, "variant": "base", "used_launch": 2,
             "launches": [{"n": 1, "verdict_equals_archive": True}, {"n": 2, "verdict_equals_archive": True}]}]  # fmt: skip
    assert "first match 1" in redress.refs_summary(runs)["r42_problems"][0]


@pytest.mark.parametrize("version", ["1", "v0", "v1/../v2", "latest"])
def test_a_version_must_be_v_and_a_number(world, version):
    with pytest.raises(redress.RedressRefused, match="v<N>"):
        do_import(world, version)


# --- apply ------------------------------------------------------------------------------------


@pytest.mark.parametrize("target", ["rc3", "site"])
def test_apply_gives_the_manifests_trees_and_installs_a02_exactly(world, target):
    do_import(world)
    record = do_apply(world, target)
    worktree = world["worktrees"] / f"redress-v1-{target}"
    branch = world["manifest"]["branches"][target]
    assert record["head"] == git(worktree, "rev-parse", "HEAD")
    assert git(worktree, "rev-parse", "HEAD^{tree}") == branch["final_tree"] == record["final_tree"]
    assert [p["result_tree"] for p in record["patches"]] == [p["result_tree"] for p in branch["patches"]]
    assert all(p["commit"] != q["source_commit"] for p, q in zip(record["patches"], branch["patches"], strict=True))
    assert record["base"]["commit"] == (world["rc3_base"] if target == "rc3" else world["site_base"])
    assert git(worktree, "rev-list", "--count", f"{record['base']['commit']}..HEAD") == str(len(branch["patches"]))
    assert git(world["repo"], "for-each-ref", "--format=%(upstream)", f"refs/heads/video/redress-v1-{target}") == ""
    a02 = worktree / redress.A02_TARGET_DIR
    assert sorted(p.name for p in a02.iterdir()) == sorted(TARGETS.values())
    assert (worktree / (redress.A02_TARGET_DIR + ".meta")).read_text() == A02_META
    assert git(worktree, "status", "--porcelain") == ""  # installed and ignored
    assert record["template_sha256"]["redress"] == world["templates"][target]
    assert record["apply_script"]["run"] is False and record["pushed"] is False
    assert record["format"]["name"] == "FORMAT.md" and len(record["manifest"]["sha256"]) == 64
    for rel, data in A02_FILES.items():  # the source is only read
        assert (world["source_root"] / rel).read_bytes() == data


def test_apply_refuses_a_base_ref_hint_at_another_commit(world, monkeypatch):
    do_import(world)
    monkeypatch.setitem(redress.BASES, "rc3", redress.Base(("refs/tags/archive/isarc27/site-tasks",), world["rc3_base"], "x"))
    with pytest.raises(redress.RedressRefused, match="not the archived"):
        do_apply(world)
    assert not (world["worktrees"] / "redress-v1-rc3").exists()


def test_apply_never_reuses_an_existing_worktree(world):
    do_import(world)
    (world["worktrees"] / "redress-v1-rc3").mkdir()
    with pytest.raises(redress.RedressRefused, match="exists"):
        do_apply(world)


def test_apply_twice_is_refused(world):
    do_import(world)
    do_apply(world)
    with pytest.raises(redress.RedressRefused, match="already applied"):
        do_apply(world)


def test_apply_without_an_import_is_refused(world):
    with pytest.raises(redress.RedressRefused, match="no import"):
        do_apply(world)


def test_apply_refuses_an_imported_patch_changed_after_the_import(world):
    do_import(world)
    write(world["clone"] / "video/redress/v1/patches/rc3/0001-redress-display-layer.patch", "edited\n")
    with pytest.raises(redress.RedressRefused, match="changed after the import"):
        do_apply(world)


def test_a_result_tree_mismatch_stops_and_leaves_a_failed_record(world):
    rewrite_manifest(world, lambda m: m["branches"]["rc3"]["patches"][0].update(result_tree="1" * 40))
    do_import(world)
    with pytest.raises(redress.RedressRefused, match="result_tree"):
        do_apply(world)
    failed = json.loads((world["video_root"] / "raw/redress/v1/apply-rc3.failed.json").read_text())
    assert "result_tree" in failed["failed"] and any("worktree remove" in c for c in failed["cleanup"])
    with pytest.raises(redress.RedressRefused, match="already applied \\(or failed\\)"):
        do_apply(world)


def test_a_wrong_redress_template_is_refused_after_the_install(world):
    rewrite_manifest(world, lambda m: m["branches"]["rc3"]["template_sha256"].update(redress="0" * 64))
    do_import(world)
    with pytest.raises(redress.RedressRefused, match="redressed template"):
        do_apply(world)


def test_an_a02_source_with_other_bytes_is_refused(world):
    do_import(world)
    write(world["source_root"] / f"{A02_DIR}/Models/Armature.fbx", b"other")
    with pytest.raises(redress.RedressRefused, match="sha256"):
        do_apply(world)


def test_applied_content_is_checked_by_gits_own_list(world, tmp_path):
    do_import(world)
    record = do_apply(world)
    root = Path(record["worktree"])
    a02 = redress.a02_identity(world["manifest"], redress.load_a02(world["hash_record"]))
    assert redress.check_applied_content(root, record["base"]["commit"], record["head"], a02) == []
    write(root / "UnityProjectV3/Assets/Imported/Starter Assets/copy.bin", A02_FILES[f"{A02_DIR}/Models/Armature.fbx"])
    git(root, "add", "-f", "-A")
    git(root, "commit", "-q", "-m", "sneak")
    problems = redress.check_applied_content(root, record["base"]["commit"], git(root, "rev-parse", "HEAD"), a02)
    assert any("holds A02 bytes" in p for p in problems)


# --- preflight --------------------------------------------------------------------------------


def applied(world, target="rc3"):
    do_import(world)
    record = do_apply(world, target)
    return record, Path(record["worktree"]), world["manifest"]["branches"][target]["template_sha256"]["base"]


def check(world, record, root, stored):
    return redress.check_worktree(root, record, stored_template_sha256=stored, clone_root=world["clone"])


def test_the_preflight_passes_on_the_applied_worktree(world):
    record, root, stored = applied(world)
    result = check(world, record, root, stored)
    assert result["failures"] == []
    assert result["base_template_sha256"] == stored
    assert result["observed_template_sha256"] == result["redress_template_sha256"] == world["templates"]["rc3"]


def test_the_preflight_fails_when_the_base_is_not_the_archived_template(world):
    record, root, _stored = applied(world)
    assert any("not the archived" in f for f in check(world, record, root, "0" * 64)["failures"])


def test_the_preflight_fails_on_an_extra_commit(world):
    record, root, stored = applied(world)
    write(root / "UnityProjectV3/Assets/Scene.cs", "changed\n")
    git(root, "commit", "-q", "-am", "not a delivered patch")
    record = {**record, "head": git(root, "rev-parse", "HEAD")}
    failures = check(world, record, root, stored)["failures"]
    assert any("commits since the base" in f for f in failures) and any("final_tree" in f for f in failures)


def test_the_preflight_fails_on_uncommitted_changes(world):
    record, root, stored = applied(world)
    write(root / "UnityProjectV3/Assets/Scene.cs", "dirty\n")
    assert any("uncommitted" in f for f in check(world, record, root, stored)["failures"])


@pytest.mark.parametrize(
    "extra",
    ["UnityProjectV3/Assets/Sneaky.cs", f"{redress.A02_TARGET_DIR}/Extra.anim", "UnityProjectV3/ProjectSettings/x.asset"],
)
def test_the_preflight_refuses_untracked_or_ignored_files_in_the_template(world, extra):
    record, root, stored = applied(world)
    write(root / extra, "class Sneaky {}\n")
    failures = check(world, record, root, stored)["failures"]
    assert any("not the A02 install set" in f and extra in f for f in failures), failures
    assert any("template" in f and "redress" in f for f in failures)


def test_the_preflight_fails_when_an_installed_file_changed_or_is_missing(world):
    record, root, stored = applied(world)
    (root / redress.A02_TARGET_DIR / "Armature.fbx").unlink()
    assert any("Armature.fbx is missing or changed" in f for f in check(world, record, root, stored)["failures"])


def test_the_preflight_fails_when_a_patch_sha256_is_not_the_records(world):
    record, root, stored = applied(world)
    record = json.loads(json.dumps(record))
    record["patches"][1]["sha256"] = "0" * 64
    assert any("record 000" in f for f in check(world, record, root, stored)["failures"])


@pytest.mark.parametrize("field", [{"base": "x"}, {"patches": ["x", "y"]}])
def test_the_preflight_reports_a_malformed_record_as_a_failure_never_raises_m9(world, field):
    record, root, stored = applied(world)
    failures = check(world, {**record, **field}, root, stored)["failures"]
    assert any(f.startswith("AttributeError") for f in failures), failures


def test_the_preflight_fails_in_another_worktree(world, tmp_path):
    record, _root, stored = applied(world)
    other = tmp_path / "other"
    git(world["repo"], "worktree", "add", "-q", "--detach", str(other), record["head"])
    assert any("apply record's is" in f for f in check(world, record, other, stored)["failures"])


# --- the preflight of a redress tip with the WP10 capture commits on top (Round 7) ---------------------


CAPTURE_FILE = "UnityProjectV3/Assets/Scene.cs"  # stands in for DemoFrameCaptureV3.cs in these tests


def capture_checkout(world, record, root, tmp_path, *, commits=("capture",), name="capture-wt"):
    """A second worktree of the lane clone at the redress tip, the A02 install copied in (it is git-ignored), and one plain
    commit per entry of ``commits`` that edits ``CAPTURE_FILE``: what the WP10 capture worktrees are."""
    import shutil

    path = tmp_path / name
    git(world["repo"], "worktree", "add", "-q", "--detach", str(path), record["head"])
    third_party = "UnityProjectV3/Assets/SceneLabV3/Redress/ThirdParty"
    shutil.copytree(root / third_party, path / third_party)
    for text in commits:
        write(path / CAPTURE_FILE, f"class Scene {{ /* {text} */ }}\n")
        git(path, "commit", "-q", "-am", text)
    return path


def tip_check(world, record, root, stored, tip=None, **kw):
    return redress.check_worktree(root, record, stored_template_sha256=stored, clone_root=world["clone"],
                                  tip=record["head"] if tip is None else tip, **kw)  # fmt: skip


def test_the_template_from_git_objects_plus_extra_files_is_the_template_on_disk(world):
    record, root, _stored = applied(world)
    on_disk = disk_template(root / "UnityProjectV3")
    assert redress.template_sha256_at(root, record["head"]) != on_disk  # git has not the A02 files
    install = world["manifest"]["a02_install"]
    extra = {f"{p[len('UnityProjectV3/'):]}": sha(( root / p).read_bytes()) for p in
             [f"{install['target_dir']}/{f['target']}" for f in install["files"]] + [install["target_dir"] + ".meta"]}  # fmt: skip
    assert redress.template_sha256_at(root, record["head"], extra=extra) == on_disk == world["templates"]["rc3"]
    with pytest.raises(redress.RedressRefused, match="is in git at .* and also an extra template file"):
        redress.template_sha256_at(root, record["head"], extra={"Assets/Scene.cs": "0" * 64})


def test_the_preflight_with_a_tip_passes_on_the_redress_tip_plus_capture_commits(world, tmp_path):
    record, root, stored = applied(world)
    capture = capture_checkout(world, record, root, tmp_path, commits=("first", "second"))
    result = tip_check(world, record, capture, stored)
    assert result["failures"] == []
    assert result["tip"] == result["head"] == record["head"] and result["worktree_head"] == git(capture, "rev-parse", "HEAD")
    assert result["worktree_head"] != record["head"] and result["worktree"] == str(capture)
    assert result["base_template_sha256"] == stored
    assert result["tip_template_sha256"] == result["redress_template_sha256"] == world["templates"]["rc3"]
    assert "observed_template_sha256" not in result  # the template on disk carries the capture patch: not this check's
    extra = result["template_extra_files"]
    assert sorted(extra) == sorted(p for p in extra if p.startswith("Assets/SceneLabV3/Redress/ThirdParty/A02"))
    assert len(extra) == 4 and all(len(v) == 64 for v in extra.values())  # three A02 files and the generated .meta
    # without the tip the same worktree is not the redress worktree: the old checks refuse it as they always did
    plain = check(world, record, capture, stored)["failures"]
    assert any("apply record's is" in f for f in plain) and any("commits since the base" in f for f in plain)
    assert any("final_tree" in f for f in plain) and any("redress" in f and "template" in f for f in plain)
    # and the redress worktree itself is a worktree with tip and without
    assert tip_check(world, record, root, stored)["failures"] == []


def test_the_preflight_with_a_tip_also_passes_with_no_capture_commit(world, tmp_path):
    record, root, stored = applied(world)
    capture = capture_checkout(world, record, root, tmp_path, commits=())
    assert tip_check(world, record, capture, stored)["failures"] == []


def test_the_preflight_with_a_tip_is_against_that_commit_and_the_records_head(world, tmp_path):
    record, root, stored = applied(world)
    capture = capture_checkout(world, record, root, tmp_path)
    earlier = git(capture, "rev-parse", f"{record['head']}~1")
    failures = tip_check(world, record, capture, stored, tip=earlier)["failures"]
    assert any(f.startswith(f"the redress tip {earlier}, the apply record's {record['head']}") for f in failures)
    assert any("1 commits since the base" in f or "commits since the base" in f for f in failures)
    assert any("the redress tip's tree is not the manifest's final_tree" in f for f in failures)
    # HEAD itself is not a redress tip either: the capture commit is not a delivered patch
    head = git(capture, "rev-parse", "HEAD")
    assert any("the redress tip" in f for f in tip_check(world, record, capture, stored, tip=head)["failures"])
    # not a commit, or an option: failures, never a raise
    for bad in ("nonexistent-ref", "--output=x", ""):
        got = tip_check(world, record, capture, stored, tip=bad)["failures"]
        assert got and got[0].startswith("RedressRefused"), got


def test_the_preflight_with_a_tip_wants_the_records_repository(world, tmp_path):
    record, root, stored = applied(world)
    capture = capture_checkout(world, record, root, tmp_path)
    other = tmp_path / "other"
    other.mkdir()
    failures = tip_check(world, {**record, "repo": str(other)}, capture, stored)["failures"]
    assert any("the worktree belongs to the repository" in f and "the apply record's is" in f for f in failures)
    assert any("belongs to the repository" in f for f in tip_check(world, {**record, "repo": None}, capture, stored)["failures"])


def test_the_preflight_with_a_tip_still_refuses_what_the_redress_worktree_is_refused_for(world, tmp_path):
    record, root, stored = applied(world)
    capture = capture_checkout(world, record, root, tmp_path)
    write(capture / CAPTURE_FILE, "dirty\n")
    assert any("uncommitted" in f for f in tip_check(world, record, capture, stored)["failures"])
    git(capture, "checkout", "--", CAPTURE_FILE)
    assert tip_check(world, record, capture, stored)["failures"] == []
    for extra in ("UnityProjectV3/Assets/Sneaky.cs", f"{redress.A02_TARGET_DIR}/Extra.anim"):
        write(capture / extra, "class Sneaky {}\n")
        assert any("not the A02 install set" in f and extra in f for f in tip_check(world, record, capture, stored)["failures"])
        (capture / extra).unlink()
    (capture / redress.A02_TARGET_DIR / "Armature.fbx").unlink()
    assert any("Armature.fbx is missing or changed" in f for f in tip_check(world, record, capture, stored)["failures"])
    write(capture / redress.A02_TARGET_DIR / "Armature.fbx", b"other bytes")
    assert any("Armature.fbx is missing or changed" in f for f in tip_check(world, record, capture, stored)["failures"])
    assert any("not the archived" in f for f in tip_check(world, record, capture, "0" * 64)["failures"])
    bad = json.loads(json.dumps(record))
    bad["patches"][1]["sha256"] = "0" * 64
    assert any("record 000" in f for f in tip_check(world, bad, capture, stored)["failures"])


def test_a_tip_template_that_is_not_the_manifests_redress_is_a_failure(world, tmp_path, monkeypatch):
    record, root, stored = applied(world)
    capture = capture_checkout(world, record, root, tmp_path)
    real = redress.template_sha256_at

    def drifted(repo, commit, project=redress.PROJECT_DIR, *, extra=None):
        return real(repo, commit, project, extra=extra) if extra is None else "0" * 64  # the tip with the A02 files differs

    monkeypatch.setattr(redress, "template_sha256_at", drifted)
    failures = tip_check(world, record, capture, stored)["failures"]
    assert any("the redress tip's template " + "0" * 64 + " (git objects plus the A02 install set) is not the manifest's redress"
               in f for f in failures), failures  # fmt: skip
    assert len(failures) == 1  # only that: everything else about the worktree is as the apply left it


def test_the_capture_patch_check_takes_the_redress_tip_as_its_base_with_the_a02_files(world, tmp_path, monkeypatch):
    from video import replay_v3

    monkeypatch.setattr(replay_v3, "CAPTURE_PATCH_PATHS", (CAPTURE_FILE,))
    record, root, stored = applied(world)
    capture = capture_checkout(world, record, root, tmp_path, commits=("first", "second"))
    redress_result = tip_check(world, record, capture, stored)
    extra = redress_result.pop("template_extra_files")
    observed = disk_template(capture / "UnityProjectV3")  # what scenelab hashes on disk: git files and the A02 install
    result = replay_v3.check_capture_patch(
        capture, record["head"], stored_template_sha256=stored, observed_template_sha256=observed,
        require_capture_change=True, template_extra=extra,
        expected_base_template_sha256=redress_result["redress_template_sha256"],
    )  # fmt: skip
    assert result["failures"] == [], result["failures"]
    assert result["base"] == record["head"] and result["head"] == git(capture, "rev-parse", "HEAD")
    assert result["base_template_sha256"] == redress_result["redress_template_sha256"] == world["templates"]["rc3"]
    assert result["head_template_sha256"] == observed != world["templates"]["rc3"]  # the capture commits change it
    assert result["expected_base_template_sha256"] == world["templates"]["rc3"] and result["template_extra_files"] == 4
    assert [c["paths"] for c in result["commits"]] == [[CAPTURE_FILE], [CAPTURE_FILE]]
    assert [(c["path"], c["status"]) for c in result["changed"]] == [(CAPTURE_FILE, "M")]
    # both checks together: the template compared is the one at HEAD
    observed_keys = {"template_sha256": observed, "unity": "u"}
    stored_keys = {"template_sha256": stored, "unity": "u"}
    assert replay_v3.compare_setup(observed_keys, stored_keys, redress_result=redress_result, capture_patch_result=result) == []
    assert replay_v3.compare_setup({**observed_keys, "template_sha256": "x"}, stored_keys, redress_result=redress_result,
                                   capture_patch_result=result) == [
        f"template_sha256: the capture-patched template (HEAD) '{observed}', this worktree 'x'"]  # fmt: skip
    # without the A02 files in the hashes the base is not the redress template (git has not those files)
    bare = replay_v3.check_capture_patch(
        capture, record["head"], stored_template_sha256=stored, observed_template_sha256=observed, template_extra={},
        expected_base_template_sha256=redress_result["redress_template_sha256"],
    )  # fmt: skip
    assert any("is not the redress tip's template" in f for f in bare["failures"])
    assert any("is not the template at HEAD" in f for f in bare["failures"])
    # and the base stays the archived commit's template without a redress: the old behaviour
    plain = replay_v3.check_capture_patch(
        capture, record["head"], stored_template_sha256=stored, observed_template_sha256=observed
    )
    assert any(f"is not the archived run's {stored}" in f for f in plain["failures"]) and "template_extra_files" not in plain


def test_the_capture_patch_check_over_a_redress_tip_still_allows_only_the_capture_paths(world, tmp_path, monkeypatch):
    from video import replay_v3

    monkeypatch.setattr(replay_v3, "CAPTURE_PATCH_PATHS", (CAPTURE_FILE,))
    record, root, stored = applied(world)
    capture = capture_checkout(world, record, root, tmp_path)
    write(capture / "UnityProjectV3/Assets/Other.cs", "class Other {}\n")
    git(capture, "add", "-A")
    git(capture, "commit", "-q", "-m", "not a capture path")
    redress_result = tip_check(world, record, capture, stored)
    extra = redress_result.pop("template_extra_files")
    result = replay_v3.check_capture_patch(
        capture, record["head"], stored_template_sha256=stored, observed_template_sha256=disk_template(capture / "UnityProjectV3"),
        template_extra=extra, expected_base_template_sha256=redress_result["redress_template_sha256"],
    )  # fmt: skip
    assert any("changes UnityProjectV3/Assets/Other.cs, not a capture-patch path" in f for f in result["failures"])
    # a base that is not the redress tip: the manifest's redress template is not that commit's
    earlier = git(capture, "rev-parse", f"{record['head']}~2")  # before the plywood texture: another template
    other = replay_v3.check_capture_patch(
        capture, earlier, stored_template_sha256=stored, observed_template_sha256=disk_template(capture / "UnityProjectV3"),
        template_extra=extra, expected_base_template_sha256=redress_result["redress_template_sha256"],
    )  # fmt: skip
    assert any("is not the redress tip's template" in f for f in other["failures"])


# --- the v4 redress: the site series applied on another base (the WP1 parents), Round 7 ------------------


def v4_checkout(world, tmp_path, monkeypatch, *, base_differs=False, name="wp1-wt"):
    """The v4 case in the fake world: the site series (applied by ``apply`` on its own base) cherry-picked onto another
    commit, with the A02 install copied in and one capture commit on top (``CAPTURE_FILE``). ``V4_BASE`` is that commit.
    Returns (the site apply record, the worktree, the redress tip, the v4 base)."""
    import shutil

    record, site_root, _ = applied(world, "site")
    repo = world["repo"]
    path = tmp_path / name
    git(repo, "worktree", "add", "-q", "--detach", str(path), world["site_base"])
    if base_differs:  # the v4 base is another commit: its template differs from the site base's (the lock then pins another one)
        write(path / "UnityProjectV3/Assets/V4Only.cs", "class V4Only {}\n")
    else:
        git(path, "commit", "-q", "--allow-empty", "-m", "v4 base")
    git(path, "add", "-A")
    git(path, "commit", "-q", "--allow-empty", "-m", "v4 base")
    v4_base = git(path, "rev-parse", "HEAD")
    git(path, "cherry-pick", f"{world['site_base']}..{record['head']}")
    tip = git(path, "rev-parse", "HEAD")
    third_party = "UnityProjectV3/Assets/SceneLabV3/Redress/ThirdParty"
    shutil.copytree(site_root / third_party, path / third_party)
    write(path / CAPTURE_FILE, "class Scene { /* capture */ }\n")
    git(path, "commit", "-q", "-am", "capture")
    monkeypatch.setattr(redress, "V4_BASE", redress.Base((), v4_base, "wp1-frozen"))
    return record, path, tip, v4_base


def v4_record(world, record, path, tip):
    return redress.build_v4_record(path, tip, site_record=record, clone_root=world["clone"], tool={"argv": ["t"]})


def v4_check(world, v4, path, tip, stored, **kw):
    return redress.check_worktree(path, v4, stored_template_sha256=stored, clone_root=world["clone"], tip=tip, **kw)


def test_the_v4_redress_is_recorded_and_passes_its_preflight(world, tmp_path, monkeypatch):
    record, path, tip, v4_base = v4_checkout(world, tmp_path, monkeypatch)
    v4 = v4_record(world, record, path, tip)
    assert v4["target"] == "wp1" and v4["head"] == tip and v4["base"]["commit"] == v4_base and v4["worktree"] is None
    assert v4["schema"] == redress.SCHEMA_APPLY and redress.load_record(write_record(tmp_path, v4))["target"] == "wp1"
    assert v4["derived_from"] == {"version": "v1", "target": "site", "base_commit": world["site_base"],
                                  "final_tree": world["manifest"]["branches"]["site"]["final_tree"], "head": record["head"]}  # fmt: skip
    assert [p["subject"] for p in v4["patches"]] == [p["subject"] for p in world["manifest"]["branches"]["site"]["patches"]]
    assert all(p["commit"] != q["commit"] for p, q in zip(v4["patches"], record["patches"], strict=True))  # other commits
    # the computed redress template: the tip's git objects plus the A02 files (a clean checkout of the tip with them installed)
    clean = tmp_path / "tip-clean"
    git(world["repo"], "worktree", "add", "-q", "--detach", str(clean), tip)
    import shutil

    third = "UnityProjectV3/Assets/SceneLabV3/Redress/ThirdParty"
    shutil.copytree(path / third, clean / third)
    on_disk = disk_template(clean / "UnityProjectV3")
    assert v4["template_sha256"]["redress"] == on_disk
    assert v4["template_sha256"]["base"] == redress.template_sha256_at(path, v4_base) != v4["template_sha256"]["redress"]
    assert v4["template_sha256"]["origin"] == redress.V4_TEMPLATE_ORIGIN
    assert v4["template_sha256"]["site_manifest_redress"] == world["templates"]["site"]
    result = v4_check(world, v4, path, tip, v4["template_sha256"]["base"])
    assert result["failures"] == [] and result["tip"] == tip and result["worktree_head"] == git(path, "rev-parse", "HEAD")
    assert result["redress_template_sha256"] == result["tip_template_sha256"] == on_disk
    assert result["equals_site_manifest_redress"] is True  # the same delta on the same base template: Lane C's own
    assert result["template_origin"] == redress.V4_TEMPLATE_ORIGIN and "observed_template_sha256" not in result
    assert len(result["template_extra_files"]) == 4 and result["delta"] == v4["delta"] and result["delta"]["files"] > 3
    # the preflight is of the tip, so a capture commit on top (the worktree's HEAD) changes nothing
    assert tip != result["worktree_head"]
    block = redress.provenance_block(v4, write_record(tmp_path, v4))
    assert block["target"] == "wp1" and block["derived_from"] == v4["derived_from"] and block["delta"] == v4["delta"]
    # the block's template_sha256 keeps the shape clip_common.check_redress compares (base, redress); the origin is a sibling key
    assert block["template_sha256"] == {"base": v4["template_sha256"]["base"], "redress": on_disk}
    assert block["template_origin"] == redress.V4_TEMPLATE_ORIGIN
    # the lock: the manifest's, pinning the computed template; recorded with its sha256s
    manifest_lock = world["manifest"]["branches"]["site"]["runtime_v3_lock"]
    assert v4["runtime_v3_lock"] == {"path": redress.RUNTIME_LOCK, "base_sha256": manifest_lock["base_sha256"],
                                     "redress_sha256": manifest_lock["redress_sha256"], "pinned_template_sha256": on_disk}  # fmt: skip
    assert result["runtime_v3_lock"] == v4["runtime_v3_lock"]


def test_a_v4_base_with_another_template_is_refused_because_the_lock_pins_the_sites(world, tmp_path, monkeypatch):
    """The site series on a base whose template differs: the lock (the manifest's, which pins the site's template) is not the
    computed template of this tree. In life the two coincide (same delta, same base template)."""
    record, path, tip, v4_base = v4_checkout(world, tmp_path, monkeypatch, base_differs=True)
    with pytest.raises(redress.RedressRefused, match="pins the template .* not the computed redress template"):
        v4_record(world, record, path, tip)


def write_record(tmp_path, record):
    path = tmp_path / "apply-wp1.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


def test_the_v4_delta_is_the_site_series_delta_without_the_runtime_lock(world, tmp_path, monkeypatch):
    record, path, tip, v4_base = v4_checkout(world, tmp_path, monkeypatch)
    site_delta = redress.tree_delta(world["repo"], f"{world['site_base']}^{{tree}}", world["manifest"]["branches"]["site"]["final_tree"])
    v4_delta = redress.tree_delta(world["repo"], f"{v4_base}^{{tree}}", f"{tip}^{{tree}}")
    assert site_delta == v4_delta and redress.RUNTIME_LOCK not in v4_delta and len(v4_delta) > 3
    assert set(site_delta) >= {"UnityProjectV3/Assets/SceneLabV3/Redress/Display.cs", PLYWOOD}
    with_lock = redress.tree_delta(world["repo"], f"{v4_base}^{{tree}}", f"{tip}^{{tree}}", exclude=())
    assert set(with_lock) - set(v4_delta) == {redress.RUNTIME_LOCK}
    assert all(len(v) == 5 and len(v[3]) == 40 for v in v4_delta.values())  # full blob ids, status last


def amend_tip(path, **write_files):
    """Amend the series' last commit (the lock re-pin) with these files; returns the new commit."""
    if git(path, "log", "-1", "--format=%s") == "capture":
        git(path, "reset", "-q", "--hard", "HEAD~1")  # drop the capture commit: HEAD is the tip
    for rel, text in write_files.items():
        write(path / rel, text)
    git(path, "commit", "-q", "--amend", "-a", "--no-edit")
    return git(path, "rev-parse", "HEAD")


def amended_record(v4, path, amended):
    return {**v4, "head": amended, "patches": [*v4["patches"][:-1], {**v4["patches"][-1], "commit": amended}],
            "final_tree": git(path, "rev-parse", f"{amended}^{{tree}}")}  # fmt: skip


def test_the_v4_lock_is_the_manifests_and_pins_the_computed_template(world, tmp_path, monkeypatch):
    record, path, tip, v4_base = v4_checkout(world, tmp_path, monkeypatch)
    stored = redress.template_sha256_at(path, v4_base)
    v4 = v4_record(world, record, path, tip)
    on_disk = v4["template_sha256"]["redress"]
    # the delta leaves the lock out, so another lock is no difference of the delta ... but it is a difference of the lock
    other = amend_tip(path, **{redress.RUNTIME_LOCK: '{"template_sha256": "v4-pin"}\n'})
    changed = v4_check(world, amended_record(v4, path, other), path, other, stored)
    assert not any("tree delta" in f for f in changed["failures"])
    assert any(f"{redress.RUNTIME_LOCK} at the tip is " in f and "the manifest's" in f for f in changed["failures"])
    assert any("pins the template v4-pin, not the computed redress template" in f for f in changed["failures"])
    # the right pin in another file body is not the manifest's lock either (the sha256 is)
    pin_only = amend_tip(path, **{redress.RUNTIME_LOCK: json.dumps({"template_sha256": on_disk}, indent=1) + "\n"})
    got = v4_check(world, amended_record(v4, path, pin_only), path, pin_only, stored)["failures"]
    assert any(f"{redress.RUNTIME_LOCK} at the tip is " in f for f in got) and not any("pins the template" in f for f in got)
    # the lock that is the manifest's again: the preflight passes
    restored = amend_tip(path, **{redress.RUNTIME_LOCK: json.dumps({"template_sha256": on_disk}) + "\n"})
    assert v4_check(world, amended_record(v4, path, restored), path, restored, stored)["failures"] == []
    # the record's lock data are checked too: the base lock, the tip lock and the pinned template
    for key in ("base_sha256", "redress_sha256", "pinned_template_sha256"):
        bad = {**v4, "runtime_v3_lock": {**v4["runtime_v3_lock"], key: "0" * 64}}
        failures = v4_check(world, bad, path, restored, stored)["failures"]
        assert any(RUNTIME_LOCK_WORDS[key] in f for f in failures), (key, failures)
    # any other change of a delivered file is a difference of the delta
    write(path / "UnityProjectV3/Assets/SceneLabV3/Redress/Display.cs", "class Display { /* v4 edit */ }\n")
    git(path, "commit", "-q", "--amend", "-a", "--no-edit")
    edited = git(path, "rev-parse", "HEAD")
    failures = v4_check(world, amended_record(v4, path, edited), path, edited, stored)["failures"]
    assert any("the tree delta from the base to the tip is not the site series' delta (1 paths differ" in f and "Display.cs" in f for f in failures)
    assert any("not the one the apply record recorded" in f for f in failures)  # the delta and the template both


RUNTIME_LOCK_WORDS = {"base_sha256": "at the base is", "redress_sha256": "at the tip is", "pinned_template_sha256": "pins the template"}


def test_the_v4_preflight_refuses_what_is_not_the_series_on_the_archived_base(world, tmp_path, monkeypatch):
    record, path, tip, v4_base = v4_checkout(world, tmp_path, monkeypatch)
    stored = redress.template_sha256_at(path, v4_base)
    v4 = v4_record(world, record, path, tip)
    ok = v4_check(world, v4, path, tip, stored)
    assert ok["failures"] == []
    # no tip: there is no redress-only worktree
    assert any("no worktree of its own" in f for f in redress.check_worktree(path, v4, stored_template_sha256=stored,
                                                                           clone_root=world["clone"])["failures"])  # fmt: skip
    # (a) the base's template is the archived run's
    assert any("not the archived" in f for f in v4_check(world, v4, path, tip, "0" * 64)["failures"])
    wrong_base = {**v4, "template_sha256": {**v4["template_sha256"], "base": "1" * 64}}
    assert any("the base's template is not the apply record's" in f for f in v4_check(world, wrong_base, path, tip, stored)["failures"])
    # the base is the v4 base
    other = {**v4, "base": {**v4["base"], "commit": world["site_base"]}}
    assert any(f"not the v4 base {v4_base}" in f for f in v4_check(world, other, path, tip, stored)["failures"])
    # the tip is the record's head, and a commit
    assert any("the redress tip" in f and "the apply record's" in f for f in v4_check(world, v4, path, git(path, "rev-parse", "HEAD"), stored)["failures"])
    for bad in ("nonexistent-ref", "--output=x", ""):
        got = v4_check(world, v4, path, bad, stored)["failures"]
        assert got and got[0].startswith("RedressRefused"), got
    # the series: the commits since the base are the manifest's patches, by count and by subject
    assert any("commits since the base" in f for f in v4_check(world, {**v4, "head": git(path, "rev-parse", "HEAD")}, path, git(path, "rev-parse", "HEAD"), stored)["failures"])
    subjects = json.loads(json.dumps(v4))
    subjects["patches"][0]["subject"] = "another subject"
    assert any("another subject" in f or "subject" in f for f in v4_check(world, subjects, path, tip, stored)["failures"])
    shas = json.loads(json.dumps(v4))
    shas["patches"][1]["sha256"] = "0" * 64
    assert any("sha256" in f and "record 000" in f for f in v4_check(world, shas, path, tip, stored)["failures"])
    # the record is of this delivery's site series
    derived = {**v4, "derived_from": {**v4["derived_from"], "target": "rc3"}}
    assert any("is derived from" in f for f in v4_check(world, derived, path, tip, stored)["failures"])
    assert any("not the manifest's series base and final tree" in f for f in
               v4_check(world, {**v4, "derived_from": {**v4["derived_from"], "final_tree": "0" * 40}}, path, tip, stored)["failures"])  # fmt: skip
    # the template the record recorded, and the delta
    template = {**v4, "template_sha256": {**v4["template_sha256"], "redress": "2" * 64}}
    assert any("is not the one the apply record recorded" in f for f in v4_check(world, template, path, tip, stored)["failures"])
    delta = {**v4, "delta": {**v4["delta"], "sha256": "3" * 64}}
    assert any("the tree delta is not the one the apply record recorded" in f for f in v4_check(world, delta, path, tip, stored)["failures"])
    # another repository
    assert any("belongs to the repository" in f for f in v4_check(world, {**v4, "repo": str(tmp_path / "x")}, path, tip, stored)["failures"])
    # the worktree: clean, with exactly the A02 install set
    write(path / CAPTURE_FILE, "dirty\n")
    assert any("uncommitted" in f for f in v4_check(world, v4, path, tip, stored)["failures"])
    git(path, "checkout", "--", CAPTURE_FILE)
    write(path / "UnityProjectV3/Assets/Sneaky.cs", "class Sneaky {}\n")
    assert any("not the A02 install set" in f for f in v4_check(world, v4, path, tip, stored)["failures"])
    (path / "UnityProjectV3/Assets/Sneaky.cs").unlink()
    (path / redress.A02_TARGET_DIR / "Armature.fbx").unlink()
    assert any("Armature.fbx is missing or changed" in f for f in v4_check(world, v4, path, tip, stored)["failures"])


def test_a_v4_record_is_written_only_for_a_worktree_that_passes(world, tmp_path, monkeypatch):
    record, path, tip, v4_base = v4_checkout(world, tmp_path, monkeypatch)
    (path / redress.A02_TARGET_DIR / "Armature.fbx").unlink()
    with pytest.raises(redress.RedressRefused, match="Armature.fbx is missing or changed"):
        v4_record(world, record, path, tip)
    monkeypatch.setattr(redress, "V4_BASE", redress.Base((), world["site_base"], "wp1-frozen"))
    with pytest.raises(redress.RedressRefused):  # the series' commits since another base are not the manifest's patches
        v4_record(world, record, path, tip)


def test_the_record_wp1_command_writes_the_record_once(world, tmp_path, monkeypatch, capsys):
    record, path, tip, v4_base = v4_checkout(world, tmp_path, monkeypatch)
    out = world["video_root"] / "raw" / "redress" / "v1" / "apply-wp1.json"
    argv = ["record-wp1", "--worktree", str(path), "--tip", tip, "--version", "v1"]
    import functools

    # the fake import is in the fake clone, not in this repository's video/redress
    monkeypatch.setattr(redress, "build_v4_record", functools.partial(redress.build_v4_record, clone_root=world["clone"]))
    assert redress.main(argv) == 0
    written = json.loads(out.read_text())
    assert written["target"] == "wp1" and written["head"] == tip and written["base"]["commit"] == v4_base
    assert redress.load_record(out)["template_sha256"]["redress"] == written["template_sha256"]["redress"]
    assert f"redress: wrote {out}" in capsys.readouterr().err
    assert redress.main(argv) == 2 and "exists: the v4 redress was recorded already" in capsys.readouterr().err
    assert redress.main([*argv[:-2], "--version", "v1", "--out", str(world["video_root"] / "raw" / "x" / "r.json")]) == 0  # --out


def test_the_provenance_block_names_format_manifest_base_and_patches(world):
    record, _root, _stored = applied(world)
    path = world["video_root"] / "raw/redress/v1/apply-rc3.json"
    block = redress.provenance_block(record, path)
    assert block["format"]["name"] == "FORMAT.md" and block["manifest_sha256"] == record["manifest"]["sha256"]
    assert block["base"]["name"] == "stage31-rc3" and block["base"]["commit"] == world["rc3_base"]
    assert [p["sha256"] for p in block["patches"]] == [p["sha256"] for p in world["manifest"]["branches"]["rc3"]["patches"]]
    assert block["apply_script"]["present"] is True and block["references"]["runs"][0]["used_launch"] == 2
    assert block["apply_record"]["sha256"] == sha(path.read_bytes())


def test_the_provenance_block_of_an_old_record_has_the_shape_it_always_had(world):
    """Task 17 review I1: a record of rc3 or site (no ``derived_from``, ``delta`` or template origin) makes the block it made before
    the v4 redress: ``template_sha256`` is exactly ``{base, redress}`` and no key is new, not even a null one."""
    record, _root, _stored = applied(world)
    block = redress.provenance_block(record, world["video_root"] / "raw/redress/v1/apply-rc3.json")
    assert set(block["template_sha256"]) == {"base", "redress"}
    assert set(block) == {"version", "target", "format", "manifest_sha256", "base", "patches", "head", "final_tree", "template_sha256",
                          "a02_hash_record_sha256", "apply_script", "references", "compare", "apply_record"}  # fmt: skip
    # the v4 record's new data come beside it, only when the record has them
    v4 = {**record, "target": "wp1", "derived_from": {"target": "site"}, "delta": {"files": 1},
          "template_sha256": {**record["template_sha256"], "origin": "computed"}}  # fmt: skip
    v4_block = redress.provenance_block(v4, world["video_root"] / "raw/redress/v1/apply-rc3.json")
    assert set(v4_block["template_sha256"]) == {"base", "redress"} and v4_block["template_origin"] == "computed"
    assert v4_block["derived_from"] == {"target": "site"} and v4_block["delta"] == {"files": 1}
    assert set(v4_block) - set(block) == {"derived_from", "delta", "template_origin"}


def test_check_redress_still_passes_a_block_made_before_the_v4_redress(world):
    """The comparison of ``clip_common.check_redress`` (a stored replay.json against the apply record now): an old-shape block
    (``template_sha256`` with the keys base and redress only, as every replay.json of the V11 cells has) is still equal."""
    clip_common = pytest.importorskip("video.clip_common")  # needs imageio-ffmpeg (the video venv)
    record, _root, _stored = applied(world)
    path = world["video_root"] / "raw/redress/v1/apply-rc3.json"
    block = redress.provenance_block(record, path)
    old = {**block, "template_sha256": {"base": block["template_sha256"]["base"], "redress": block["template_sha256"]["redress"]}}
    assert clip_common.check_redress({"redress": old}, block) == []
    drift = {**old, "template_sha256": {**old["template_sha256"], "redress": "0" * 64}}
    assert clip_common.check_redress({"redress": drift}, block) == ["redress.template_sha256 differs from the apply record's"]
    v4_block = redress.provenance_block({**record, "target": "wp1", "template_sha256": {**record["template_sha256"], "origin": "computed"}}, path)
    assert clip_common.check_redress({"redress": v4_block}, v4_block) == []


@pytest.mark.parametrize("field", [{"manifest": "x"}, {"patches": ["x"]}, {"references": "x"}, {"a02_install": 3}])
def test_the_provenance_block_refuses_a_malformed_record_the_one_guard(tmp_path, field):
    """The guard replay_v3 (exit 2) and clip_common.redress_expectation share: RedressRefused, never
    an AttributeError or TypeError."""
    path = tmp_path / "apply-rc3.json"
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(redress.RedressRefused, match=f"{path} is a malformed apply record: "):
        redress.provenance_block({"schema": redress.SCHEMA_APPLY, **field}, path)


# --- the template hash ------------------------------------------------------------------------


def test_the_template_from_git_objects_is_the_template_of_the_checkout(world):
    git(world["repo"], "checkout", "-q", world["rc3_base"])
    assert redress.template_sha256_at(world["repo"], world["rc3_base"]) == disk_template(world["repo"] / "UnityProjectV3")


def test_the_template_hashes_are_scenelabs_where_scenelab_is_importable(world):
    runtime = pytest.importorskip("scenelab.workers.runtime")
    git(world["repo"], "checkout", "-q", world["rc3_base"])
    project = world["repo"] / "UnityProjectV3"
    assert redress.template_sha256_at(world["repo"], world["rc3_base"]) == runtime.template_sha256(project)
    assert redress.template_sha256_dir(project) == runtime.template_sha256(project)


@pytest.mark.skipif(not Path(redress.WORKTREES_ROOT, "rc3", ".git").exists(), reason="no rc3 worktree")
def test_the_real_rc3_base_template_is_the_archived_one():
    real = redress.template_sha256_at(Path(redress.WORKTREES_ROOT, "rc3"), redress.BASES["rc3"].commit)
    assert real == "4ea6d984264ad6602006f6c5a3589f00619b145d4a74e412a4f9377042e8deb4"


@pytest.mark.skipif(not redress.A02_HASHES.is_file(), reason="no A02 hash record")
def test_every_real_a02_path_has_a_space_and_is_caught_in_a_real_patch(tmp_path):
    record = redress.load_a02(redress.A02_HASHES)
    assert all(" " in path for path in record)
    a02 = redress.A02(frozenset(record), frozenset(record.values()), frozenset(), redress.A02_TARGET_DIR, frozenset())
    for path in record:
        text = f"diff --git a/UnityProjectV3/{path} b/UnityProjectV3/{path}\nnew file mode 100644\n--- /dev/null\n+++ b/UnityProjectV3/{path}\t\n@@ -0,0 +1 @@\n+x\n"
        assert any("touches the A02 file" in p for p in redress.patch_problems("p.patch", text.encode(), a02)), path


# --- the EditMode hook ------------------------------------------------------------------------


def test_the_editmode_command_names_the_worktrees_editor_and_never_runs(world):
    record, root, _stored = applied(world)
    write(root / "config/runtime.v3.lock.json", json.dumps({"editor_path": "/opt/Unity", "template_dir": "UnityProjectV3"}))
    results = world["video_root"] / "raw/redress/v1"
    command = redress.editmode_command(record, "SceneLab.PhysicsDump", results)
    assert command[:2] == ["/opt/Unity", "-batchmode"]
    assert command[command.index("-projectPath") + 1] == str(root / "UnityProjectV3")
    assert command[command.index("-testResults") + 1] == str(results / "editmode-rc3.xml")
    with pytest.raises(ValueError):
        redress.editmode_command(record, "X", world["clone"])


# --- fix round 2: --full-index enforced, A02 content under any path, refs/compare, fields -----------


NEUTRAL = "UnityProjectV3/Assets/SceneLabV3/Redress/Anim/idle.meta"


def lane_state(world):
    return git(world["repo"], "worktree", "list"), git(world["repo"], "for-each-ref", "refs/heads")


@pytest.mark.parametrize("full_index", [False, True])
def test_the_reviewers_probe_is_refused_before_any_copy_or_git_am(world, tmp_path, full_index):
    """N1: real format-patch output adding the real-shaped A02 .meta text under a neutral path,
    with an abbreviated index (git's default) or a full one: refused at import, nothing copied, the
    lane clone untouched."""
    text = real_a02_meta_patch(tmp_path, NEUTRAL, full_index=full_index)
    index = next(line for line in text.splitlines() if line.startswith("index ") and "..0000" not in line)
    assert (len(index.split()[1].split("..")[1]) == 40) is full_index
    assert redress.patch_paths(text) == {NEUTRAL, "UnityProjectV3/Assets/Other.cs"}  # no A02 path at all
    add_patch(world, "rc3", "0003-anim.patch", text)
    before = lane_state(world)
    with pytest.raises(redress.RedressRefused) as caught:
        do_import(world)
    message = str(caught.value)
    if full_index:
        assert "carries the git blob of an A02 source file" in message and "adds the bytes of an A02 file" in message
    else:
        assert "is not a full-index line" in message
    assert not (world["clone"] / "video" / "redress").exists()
    assert lane_state(world) == before
    with pytest.raises(redress.RedressRefused, match="no import"):
        do_apply(world)
    assert not (world["worktrees"] / "redress-v1-rc3").exists()


def test_an_index_line_that_is_not_the_added_content_is_refused(world, tmp_path):
    text = real_a02_meta_patch(tmp_path, "UnityProjectV3/Assets/Notes.txt")
    text = text.replace("+guid: fedcba9876543210", "+guid: changed-after-format-patch")
    add_patch(world, "rc3", "0003-notes.patch", text)
    refused(world, "not the blob of the added content")


def test_a_hunk_without_an_index_line_is_refused():
    a02 = redress.A02(frozenset(), frozenset(), frozenset(), redress.A02_TARGET_DIR, frozenset())
    text = "diff --git a/x.cs b/x.cs\n--- a/x.cs\n+++ b/x.cs\n@@ -1 +1 @@\n-a\n+b\n"
    assert any("has no index line" in p for p in redress.patch_problems("p.patch", text.encode(), a02))


def test_added_content_is_rebuilt_from_the_hunk():
    block = ["diff --git a/f b/f", "new file mode 100644", "index " + "0" * 40 + "..x", "--- /dev/null", "+++ b/f",
             "@@ -0,0 +1,2 @@", "+a", "+b", "\\ No newline at end of file"]  # fmt: skip
    assert redress.added_content(block) == b"a\nb"
    assert redress.added_content(block[:-1]) == b"a\nb\n"
    assert redress.added_content(["diff --git a/f b/f", "new file mode 100644", "index x..y"]) == b""
    assert redress.added_content(["diff --git a/f b/f", "index x..y", "@@ -1 +1 @@"]) is None


def test_an_unreadable_a02_source_refuses_the_import(world):
    (world["source_root"] / f"{A02_DIR}/Animations/Stand--Idle.anim.fbx.meta").unlink()
    refused(world, "to compute its blob id")


@pytest.mark.parametrize(
    ("name", "content", "match"),
    [
        ("refs/refs.json", "not json", "refs/refs.json is not JSON"),
        ("refs/refs.json", json.dumps([{"launches": ["x"]}]), "launch objects"),
        ("compare/index.json", json.dumps([{"file": "compare/missing.png"}]), "not in the delivery"),
        ("compare/index.json", json.dumps({"file": "x"}), "list of objects"),
    ],
)
def test_malformed_refs_or_compare_are_refused_not_a_traceback(world, name, content, match):
    write(world["delivery"] / name, content)
    write_sums(world["delivery"])
    refused(world, match)


def test_the_compare_entries_are_recorded_with_their_sha256(world):
    (entry,) = do_import(world)["compare"]["entries"]
    assert entry["file"] == "compare/c8-05.00.png" and entry["sha256"] == sha(PNG)


def test_a_diffstat_that_is_not_gits_refuses_the_apply(world):
    rewrite_manifest(world, lambda m: m["branches"]["rc3"].update(
        config_benchmarks_diffstat=" config/runtime.v3.lock.json | 7 +++++--\n 1 file changed\n"))  # fmt: skip
    do_import(world)
    with pytest.raises(redress.RedressRefused, match="diffstat"):
        do_apply(world)


def test_the_diffstat_is_read_by_path_and_count():
    stat = " config/runtime.v3.lock.json | 2 +-\n .../stage31/C.json | 10 ++++------\n 2 files changed\n"
    assert redress.stat_counts(stat) == {"config/runtime.v3.lock.json": "2", ".../stage31/C.json": "10"}


def test_an_in_git_asset_must_be_its_sha256_at_head(world):
    asset = {"id": "display", "role": "L1", "branches": ["rc3"], "repo_path": "UnityProjectV3/Assets/SceneLabV3/Redress/Display.cs",
             "in_git": True, "source_path": "/data/scenelab-assets/x", "source": None, "licence": "CC0-1.0",
             "licence_evidence": "x", "sha256": "2" * 64, "bytes": 1, "modified": None}  # fmt: skip

    def change(m):
        m["assets"].append(asset)

    rewrite_manifest(world, change)
    standalone = json.loads((world["delivery"] / "assets/MANIFEST-assets.json").read_text())
    standalone["assets"].append(asset)
    write(world["delivery"] / "assets/MANIFEST-assets.json", json.dumps(standalone))
    write_sums(world["delivery"])
    do_import(world)
    with pytest.raises(redress.RedressRefused, match="at HEAD is not its sha256"):
        do_apply(world)


def test_the_a02_files_must_be_ignored_by_the_named_gitignore(world):
    def change(m):
        m["a02_install"]["git_ignored_by"] = "UnityProjectV3/Assets/.gitignore"

    rewrite_manifest(world, change)
    standalone = json.loads((world["delivery"] / "assets/MANIFEST-assets.json").read_text())
    standalone["a02_install"]["git_ignored_by"] = "UnityProjectV3/Assets/.gitignore"
    write(world["delivery"] / "assets/MANIFEST-assets.json", json.dumps(standalone))
    write_sums(world["delivery"])
    do_import(world)
    with pytest.raises(redress.RedressRefused, match="not ignored by UnityProjectV3/Assets/.gitignore"):
        do_apply(world)


def test_ignore_sources_names_the_ignore_file(world):
    do_import(world)
    record = do_apply(world)
    root = Path(record["worktree"])
    sources = redress.ignore_sources(root, [f"{redress.A02_TARGET_DIR}/Armature.fbx", "UnityProjectV3/Assets/Scene.cs"])
    assert sources == {f"{redress.A02_TARGET_DIR}/Armature.fbx": "UnityProjectV3/Assets/SceneLabV3/Redress/.gitignore"}


# --- fix round 3 (R-V50): binary patches only for listed in-git assets, rebuilt and checked ------------


def add_asset(w, path, data, asset_id="extra"):
    """List ``path`` as an in-git asset of both branches with ``data``'s sha256 (manifest and the
    standalone asset manifest)."""
    asset = {"id": asset_id, "role": "L7", "branches": ["rc3", "site"], "repo_path": path, "in_git": True,
             "source_path": "/data/scenelab-assets/incoming/x", "source": None, "licence": "CC0-1.0",
             "licence_evidence": "assets/licences/a02-licence-evidence.md", "sha256": sha(data), "bytes": len(data),
             "modified": None}  # fmt: skip
    rewrite_manifest(w, lambda m: m["assets"].append(asset))
    standalone = json.loads((w["delivery"] / "assets/MANIFEST-assets.json").read_text())
    standalone["assets"].append(asset)
    write(w["delivery"] / "assets/MANIFEST-assets.json", json.dumps(standalone))
    write_sums(w["delivery"])


def drop_asset(w, asset_id):
    rewrite_manifest(w, lambda m: m.update(assets=[a for a in m["assets"] if a["id"] != asset_id]))
    standalone = json.loads((w["delivery"] / "assets/MANIFEST-assets.json").read_text())
    standalone["assets"] = [a for a in standalone["assets"] if a["id"] != asset_id]
    write(w["delivery"] / "assets/MANIFEST-assets.json", json.dumps(standalone))
    write_sums(w["delivery"])


def binary_patch(tmp_path, path, after, before=None):
    """Real ``git format-patch --full-index`` output that sets ``path`` to ``after`` (from ``before``
    when given: a modification, which git writes as a delta when that is smaller)."""
    repo = tmp_path / f"bin-{sha(after)[:8]}-{0 if before is None else sha(before)[:8]}"
    repo.mkdir()
    git(repo, "init", "-q")
    if before is not None:
        write(repo / path, before)
        git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", "base")
    write(repo / path, after)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "binary")
    out = tmp_path / f"{repo.name}-out"
    subprocess.run(["git", "-C", str(repo), "format-patch", "-q", "--no-signature", "--zero-commit", "-N", "--full-index",
                    "-o", str(out), "HEAD~1"], check=True)  # fmt: skip
    text = next(out.iterdir()).read_text()
    assert "GIT binary patch" in text
    return text


def test_the_fixture_series_carries_a_binary_literal_and_a_delta_and_is_accepted(world):
    text = (world["delivery"] / "patches/rc3/0002-plywood-texture.patch").read_text()
    assert "GIT binary patch\nliteral " in text and "GIT binary patch\ndelta " in text
    record = do_import(world)
    assert [p["file"] for p in record["patches"]["rc3"]][1] == "patches/rc3/0002-plywood-texture.patch"
    applied = do_apply(world)
    root = Path(applied["worktree"])
    assert (root / PLYWOOD).read_bytes() == PLYWOOD_BYTES and (root / BASE_BIN).read_bytes() == flipped(BASE_BYTES)


def test_an_unlisted_binary_file_is_refused(world):
    drop_asset(world, "plywood")
    refused(world, "binary file the manifest does not list")


def test_a_binary_whose_content_is_not_the_assets_sha256_is_refused(world):
    rewrite_manifest(world, lambda m: [a.update(sha256="3" * 64) for a in m["assets"] if a["id"] == "base-texture"])
    standalone = json.loads((world["delivery"] / "assets/MANIFEST-assets.json").read_text())
    for a in standalone["assets"]:
        if a["id"] == "base-texture":
            a["sha256"] = "3" * 64
    write(world["delivery"] / "assets/MANIFEST-assets.json", json.dumps(standalone))
    write_sums(world["delivery"])
    refused(world, "ends as sha256")


def test_an_a02_blob_as_a_listed_binary_literal_is_refused(world, tmp_path):
    a02 = A02_FILES[f"{A02_DIR}/Models/Armature.fbx"]
    path = "UnityProjectV3/Assets/SceneLabV3/Redress/Models/body.fbx"
    text = binary_patch(tmp_path, path, a02)
    assert "\nliteral " in text
    add_asset(world, path, a02)
    add_patch(world, "rc3", "0099-body.patch", text)
    with pytest.raises(redress.RedressRefused) as caught:
        do_import(world)
    assert "adds the bytes of an A02 file" in str(caught.value) and "carries the git blob of an A02" in str(caught.value)
    assert not (world["clone"] / "video" / "redress").exists()


def delta_case(world, tmp_path, after, *, base_in_clone=True):
    path = "UnityProjectV3/Assets/SceneLabV3/Redress/Models/mesh.bin"
    before = flipped(after)
    text = binary_patch(tmp_path, path, after, before)
    assert "GIT binary patch\ndelta " in text
    if base_in_clone:  # the base blob, as the lane clone would hold it (written to the fake clone only)
        subprocess.run(["git", "-C", str(world["repo"]), "hash-object", "-w", "--stdin"], input=before, check=True, capture_output=True)
    add_asset(world, path, after)
    add_patch(world, "rc3", "0099-mesh.patch", text)


def test_a_listed_binary_delta_against_a_base_blob_is_accepted(world, tmp_path):
    after = noise(7, 4096)
    delta_case(world, tmp_path, after)
    record = do_import(world)
    assert record["patches"]["rc3"][-1]["file"].endswith("-mesh.patch")


def test_a_binary_delta_that_rebuilds_a02_bytes_is_refused(world, tmp_path):
    delta_case(world, tmp_path, A02_FILES[f"{A02_DIR}/Models/Armature.fbx"])
    refused(world, "adds the bytes of an A02 file")


def test_a_binary_delta_whose_base_blob_is_missing_is_refused(world, tmp_path):
    delta_case(world, tmp_path, noise(8, 4096), base_in_clone=False)
    refused(world, "neither in the series nor in the lane clone")


def test_a_binary_whose_index_is_not_its_content_is_refused(world, tmp_path):
    path = "UnityProjectV3/Assets/SceneLabV3/Redress/Models/tex.bin"
    data = noise(9, 512)
    text = binary_patch(tmp_path, path, data)
    real = redress.git_blob_id(data)
    text = text.replace(f"..{real}", f"..{redress.git_blob_id(noise(10, 512))}")
    add_asset(world, path, data)
    add_patch(world, "rc3", "0099-tex.patch", text)
    refused(world, "is not the index line's blob")


def test_apply_delta_and_base85_decoding_against_git(tmp_path):
    base, after = noise(11, 3000), flipped(noise(11, 3000), 40)
    text = binary_patch(tmp_path, "x.bin", after, base)
    block = redress.diff_blocks(text)[0]
    ctx = redress.BinaryContext(assets={}, read_blob=lambda blob_id: base if blob_id == redress.git_blob_id(base) else None,
                                produced={}, last={})  # fmt: skip
    assert redress.binary_content(block, redress.git_blob_id(base), ctx) == after
    with pytest.raises(ValueError, match="source size"):
        redress.apply_delta(b"short", redress._b85_hunk(block[block.index("GIT binary patch") + 1 :])[2])


def test_a_blobless_lane_clone_is_read_without_a_network_fetch(monkeypatch, tmp_path):
    seen = {}

    def fake(root, *args, **kwargs):
        seen.update(kwargs)
        raise redress.RedressRefused("missing")

    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(redress, "_git", fake)
    assert redress.blob_reader(tmp_path)("a" * 40) is None
    assert seen["env"] == {"GIT_NO_LAZY_FETCH": "1"}


def test_every_block_is_checked_after_an_earlier_block_failed(tmp_path):
    """A problem in one block must not skip the checks of the blocks after it (two unlisted
    binaries in one patch: both refused; the real site 0004 carries two)."""
    first = binary_patch(tmp_path, "a.bin", b"\x00" + noise(12, 300))
    second = binary_patch(tmp_path, "b.bin", b"\x00" + noise(13, 300))
    text = first + "\n".join(redress.diff_blocks(second)[0]) + "\n"
    a02 = redress.A02(frozenset(), frozenset(), frozenset(), redress.A02_TARGET_DIR, frozenset())
    ctx = redress.BinaryContext(assets={}, read_blob=lambda _b: None, produced={}, last={})
    problems = redress.index_problems("p.patch", text, a02, ctx)
    assert [p for p in problems if "does not list" in p] == [p for p in problems] and len(problems) == 2


# --- fix round 4: corrupt streams, truncated deltas, size caps, no lazy fetch on any git call -------


def b85_lines(payload: bytes) -> list[str]:
    """``payload`` as git's base85 lines (length character + base85 of 4-byte groups)."""
    import base64

    lines = []
    for i in range(0, len(payload), 52):
        chunk = payload[i : i + 52]
        char = chr(ord("A") + len(chunk) - 1) if len(chunk) <= 26 else chr(ord("a") + len(chunk) - 27)
        lines.append(char + base64.b85encode(chunk + b"\0" * (-len(chunk) % 4)).decode())
    return lines


def test_a_corrupt_zlib_stream_is_a_refusal_not_a_crash(world, tmp_path):
    """N9: base85 data that is not a zlib stream raises ValueError, so binary_problems refuses."""
    import zlib

    for payload in (b"not zlib at all", zlib.compress(b"x" * 100)[:-6]):  # bad header, truncated
        with pytest.raises(ValueError, match="zlib stream"):
            redress._b85_hunk([f"literal 100", *b85_lines(payload), ""])
    path = "UnityProjectV3/Assets/SceneLabV3/Redress/Models/c.bin"
    data = b"\x00" + noise(14, 400)
    text = binary_patch(tmp_path, path, data)
    block = redress.diff_blocks(text)[0]
    start = block.index("GIT binary patch") + 2
    corrupt = "\n".join(block[:start] + b85_lines(b"garbage that is not deflate data") + [""]) + "\n"
    add_asset(world, path, data)
    add_patch(world, "rc3", "0099-corrupt.patch", text.split("diff --git")[0] + corrupt)
    refused(world, "not a zlib stream")


def test_a_truncated_delta_insert_is_refused():
    """N10: an insert that announces more bytes than remain (git's patch_delta refuses it)."""
    with pytest.raises(ValueError, match="truncated"):
        redress.apply_delta(b"", bytes([0, 3, 5]) + b"abc")
    with pytest.raises(ValueError, match="past the declared size"):
        redress.apply_delta(b"", bytes([0, 2, 3]) + b"abc")
    with pytest.raises(ValueError, match="past the declared size"):  # a copy over the declared size
        redress.apply_delta(b"abcdef", bytes([6, 2, 0x90, 6]))
    assert redress.apply_delta(b"abcdef", bytes([6, 4, 0x91, 1, 3, 1]) + b"z") == b"bcdz"


def test_inflating_and_rebuilding_never_pass_the_declared_size_or_the_cap(monkeypatch):
    """N11: the inflater stops one byte past the declared size; sizes over the cap refuse."""
    import zlib

    bomb = zlib.compress(b"\0" * 10_000_000)
    with pytest.raises(ValueError, match="more than its declared 10 bytes"):
        redress._b85_hunk(["literal 10", *b85_lines(bomb), ""])
    monkeypatch.setattr(redress, "MAX_BINARY_BYTES", 1000)
    with pytest.raises(ValueError, match="over the 1000 cap"):
        redress._b85_hunk(["literal 1001", *b85_lines(zlib.compress(b"\0" * 1001)), ""])
    with pytest.raises(ValueError, match="over the 1000 cap"):
        redress.apply_delta(b"", bytes([0, 0xE9, 0x07]))  # declares 1001 bytes


def test_every_git_call_of_redress_runs_without_lazy_fetch(world, monkeypatch):
    """N12: import, apply and the preflight: every git subprocess carries GIT_NO_LAZY_FETCH=1."""
    from video import replay_common

    calls = []
    real = replay_common.subprocess.run

    def spy(argv, *args, **kwargs):
        if argv and argv[0] == "git":
            calls.append((argv, (kwargs.get("env") or {}).get("GIT_NO_LAZY_FETCH")))
        return real(argv, *args, **kwargs)

    monkeypatch.setattr(replay_common.subprocess, "run", spy)
    do_import(world)
    record = do_apply(world)
    stored = world["manifest"]["branches"]["rc3"]["template_sha256"]["base"]
    assert redress.check_worktree(Path(record["worktree"]), record, stored_template_sha256=stored, clone_root=world["clone"])["failures"] == []
    assert len(calls) > 20
    missing = [argv[3:6] for argv, flag in calls if flag != "1"]
    assert missing == [], missing
    assert any(argv[3:5] == ["diff", "--numstat"] for argv, _ in calls)  # the review's example


def test_a_git_without_no_lazy_fetch_is_refused(monkeypatch):
    from video import replay_common

    monkeypatch.setattr(redress, "_git_checked", [])
    monkeypatch.setattr(replay_common, "run_git", lambda *a, **k: "git version 2.39.5")
    with pytest.raises(redress.RedressRefused, match="2.44"):
        redress.require_no_lazy_fetch_git()


def test_a_template_blob_missing_from_a_blobless_clone_is_named(world, monkeypatch):
    monkeypatch.setattr(redress, "_batch_blobs", lambda root, specs: [None] * len(specs))
    with pytest.raises(redress.RedressRefused, match="not in .* \\(blobless clone\\)"):
        redress.template_sha256_at(world["repo"], world["rc3_base"])
