"""Hash of the eval_v4 source, so every output names the exact code that produced it."""

import hashlib
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent


def source_files(root: Path) -> list[Path]:
    """Every *.py under root (recursive, __pycache__ excluded), in sorted relative-path order."""
    files = [p for p in root.rglob("*.py") if "__pycache__" not in p.relative_to(root).parts]
    return sorted(files, key=lambda p: p.relative_to(root).as_posix())


def source_sha256(root: Path | None = None) -> str:
    """sha256 over relpath + NUL + bytes + NUL of each source file; root defaults to this package."""
    root = PACKAGE_DIR if root is None else Path(root)
    digest = hashlib.sha256()
    for path in source_files(root):
        digest.update(path.relative_to(root).as_posix().encode("utf-8") + b"\0")
        digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()
