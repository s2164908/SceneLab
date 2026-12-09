"""Shared fixtures for the video lane's tests."""

import pytest

# Planted secrets of every kind R17 names (fake values; the last is a userinfo URL under a
# harmless name).
PLANTED_SECRETS = {
    "ANTHROPIC_API_KEY": "sk-fake",
    "POSTGRES_PASSWORD": "fake",
    "SCENELAB_CALLBACK_SECRET_N8N": "fake",
    "X_SECRET_Y": "fake",
    "PGPASSWORD": "fake",
    "DATABASE_URL": "postgresql+psycopg://scenelab:fake@127.0.0.1:5432/scenelab",
    "MIRROR_HOME_PAGE": "https://bob:hunter2@mirror.example.invalid/simple",
}


@pytest.fixture
def planted_secrets(monkeypatch):
    """PLANTED_SECRETS set in os.environ for the test (monkeypatch restores them)."""
    for name, value in PLANTED_SECRETS.items():
        monkeypatch.setenv(name, value)
    return dict(PLANTED_SECRETS)


@pytest.fixture
def planted_secrets_but_the_database_url(monkeypatch):
    """As ``planted_secrets``, but the real ``DATABASE_URL`` stays (the test reads the pilot
    database first); the returned names still include ``DATABASE_URL``, which must not reach a
    child either."""
    for name, value in PLANTED_SECRETS.items():
        if name != "DATABASE_URL":
            monkeypatch.setenv(name, value)
    return dict(PLANTED_SECRETS)


# --- real-ffmpeg test media (lazy imports: most test modules run without PIL / imageio-ffmpeg) ---


@pytest.fixture
def video_root(tmp_path, monkeypatch):
    """A tmp dir standing in for ``VIDEO_ROOT`` (R10); the writers read it at call time."""
    import video.preflight as preflight

    root = tmp_path / "video"
    root.mkdir()
    monkeypatch.setattr(preflight, "VIDEO_ROOT", str(root))
    return root


@pytest.fixture
def write_frames():
    """Factory: ``write(dir, count, size=(96, 54), color=None, start=0)`` writes solid-colour
    ``frame_<n:06d>.png`` files (n from ``start``); ``color(n)`` is the RGB of frame n."""
    from PIL import Image

    def write(directory, count, *, size=(96, 54), color=None, start=0):
        directory.mkdir(parents=True, exist_ok=True)
        for n in range(start, start + count):
            rgb = color(n) if color else (40, 120, 200)
            Image.new("RGB", size, rgb).save(directory / f"frame_{n:06d}.png")
        return directory

    return write


@pytest.fixture
def ffmpeg_info():
    """Factory: the raw ``ffmpeg -i <file>`` stderr (an independent reading of a produced file)."""
    import subprocess

    import imageio_ffmpeg

    def info(path):
        run = subprocess.run(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-nostdin", "-i", str(path)],
            capture_output=True,
            text=True,
            check=False,
        )
        return run.stderr

    return info


@pytest.fixture
def decode_frame(tmp_path):
    """Factory: ``decode(mp4, index)`` is frame ``index`` of an MP4 as an RGB PIL image."""
    import subprocess

    import imageio_ffmpeg
    from PIL import Image

    def decode(mp4, index):
        out = tmp_path / f"decoded-{mp4.stem}-{index}.png"
        subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error",
                "-y", "-i", str(mp4), "-vf", f"select=eq(n\\,{index})", "-frames:v", "1",
                "-fps_mode", "passthrough", "-pix_fmt", "rgb24", str(out),
            ],
            check=True,
            capture_output=True,
        )
        with Image.open(out) as image:
            return image.convert("RGB")

    return decode


@pytest.fixture
def make_video():
    """Factory: ``make(path, extra_args)`` writes a 1 s ``testsrc`` MP4 with plain ffmpeg flags, to
    build clips that break the output contract (wrong size, fps, an audio track, ...)."""
    import subprocess

    import imageio_ffmpeg

    def make(path, *extra, size="1280x720", rate=25):
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error",
                "-y", "-f", "lavfi", "-i", f"testsrc=size={size}:rate={rate}:duration=1",
                *extra, "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path),
            ],
            check=True,
            capture_output=True,
        )
        return path

    return make


@pytest.fixture
def make_repo():
    """Factory: ``make(path, remote=...)`` is a tiny git repo with one commit on branch ``main``
    (and ``origin`` pointing at ``remote``, never contacted)."""
    import subprocess

    def make(path, *, remote="git@example.invalid:o/r.git"):
        path.mkdir(parents=True, exist_ok=True)

        def git(*args):
            subprocess.run(
                ["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                check=True, capture_output=True,
            )

        git("init", "-q", "-b", "main")
        (path / "a.txt").write_text("one\n", encoding="utf-8")
        git("add", "a.txt")
        git("commit", "-q", "-m", "first")
        if remote:
            git("remote", "add", "origin", remote)
        return path

    return make
