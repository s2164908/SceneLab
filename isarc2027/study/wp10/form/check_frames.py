"""Check or strip the metadata of the 30 form frames (WP10-expert-v1 section 2, "去 EXIF 和 PNG 文本块").

    python3 -I study/wp10/form/check_frames.py verify FRAMES_DIR [--key-pages key_pages.json]
    python3 -I study/wp10/form/check_frames.py strip FRAMES_DIR --out-dir NEW_DIR

Standard library only, so it runs with `python3 -I` (isolated: nothing from the directory it is
started in is imported).  Nothing is modified in place.

`verify` reads every file in FRAMES_DIR and reports a problem for: a directory without any PNG
(unless `--allow-empty`); a file that is not a PNG with
valid chunk checksums; any chunk outside the allowed list (IHDR, PLTE, tRNS, IDAT, IEND, and the
colour/size chunks sRGB, gAMA, cHRM, pHYs), which covers the text chunks tEXt / zTXt / iTXt, the
EXIF chunk eXIf, tIME, iCCP and anything private; bytes after IEND; an image smaller than
1280 x 720; a file name that is not p{kk}_{a,b,c}.png.  A file over 5 MB is a warning only.
With `--key-pages` the set of file names must be exactly the PNG names in key_pages.json and each
sha256 must be the content hash recorded there (the hash of the final, stripped material).

`strip` writes copies without the chunks outside the list into NEW_DIR and then verifies them.
NEW_DIR must be new or empty (otherwise it stops and says so).  If anything goes wrong, before or
while writing or in the final verification, what this run wrote is removed again and the exit
status is 1.  The image data (IDAT) is copied byte for byte, so the picture does not change, but
the file, and therefore its sha256, does: tell the PM, whose key_pages.json records the hash of
the stripped file.

Exit status 0 when there is no problem, 1 otherwise.
"""

import argparse
import hashlib
import json
import re
import struct
import sys
import zlib
from pathlib import Path

SIGNATURE = b"\x89PNG\r\n\x1a\n"
ALLOWED = (b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND", b"sRGB", b"gAMA", b"cHRM", b"pHYs")
MIN_SIZE = (1280, 720)
WARN_BYTES = 5 * 1024 * 1024
NAME = re.compile(r"p\d\d_[abc]\.png")


class PngError(ValueError):
    """The bytes are not a well-formed PNG."""


def chunks(data: bytes) -> tuple[list[tuple[bytes, bytes, bytes]], bytes]:
    """([(type, data, raw chunk bytes), ...] up to and including IEND, bytes after IEND)."""
    if not data.startswith(SIGNATURE):
        raise PngError("not a PNG (bad signature)")
    out = []
    pos = len(SIGNATURE)
    while True:
        if pos + 12 > len(data):
            raise PngError("truncated: no IEND chunk")
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        end = pos + 12 + length
        if end > len(data):
            raise PngError("truncated chunk")
        kind, body = data[pos + 4 : pos + 8], data[pos + 8 : pos + 8 + length]
        (crc,) = struct.unpack(">I", data[end - 4 : end])
        if zlib.crc32(kind + body) != crc:
            raise PngError(f"bad checksum in chunk {kind.decode('latin-1')}")
        out.append((kind, body, data[pos:end]))
        pos = end
        if kind == b"IEND":
            return out, data[pos:]
        if len(out) == 1 and kind != b"IHDR":
            raise PngError("the first chunk is not IHDR")


def png_size(parsed: list[tuple[bytes, bytes, bytes]]) -> tuple[int, int]:
    if not parsed or parsed[0][0] != b"IHDR" or len(parsed[0][1]) != 13:
        raise PngError("no valid IHDR chunk")
    return struct.unpack(">II", parsed[0][1][:8])


def check_png(name: str, data: bytes) -> tuple[list[str], list[str]]:
    """(problems, warnings) for one file."""
    problems, warnings = [], []
    if not NAME.fullmatch(name):
        problems.append("the file name is not p{kk}_a/b/c.png")
    try:
        parsed, trailing = chunks(data)
        width, height = png_size(parsed)
    except PngError as err:
        return [*problems, str(err)], warnings
    extra = sorted({k.decode("latin-1") for k, _, _ in parsed if k not in ALLOWED})
    if extra:
        problems.append("chunks to strip: " + ", ".join(extra))
    if trailing:
        problems.append(f"{len(trailing)} bytes after IEND")
    if width < MIN_SIZE[0] or height < MIN_SIZE[1]:
        problems.append(f"{width}x{height} is smaller than {MIN_SIZE[0]}x{MIN_SIZE[1]}")
    if len(data) > WARN_BYTES:
        warnings.append(f"{len(data) / 2**20:.1f} MB (over 5 MB)")
    return problems, warnings


def strip_png(data: bytes) -> tuple[bytes, list[str]]:
    """(the PNG without the chunks outside ALLOWED and without bytes after IEND, removed chunks)."""
    parsed, trailing = chunks(data)
    kept = [raw for kind, _, raw in parsed if kind in ALLOWED]
    removed = [kind.decode("latin-1") for kind, _, _ in parsed if kind not in ALLOWED]
    if trailing:
        removed.append(f"{len(trailing)} bytes after IEND")
    return SIGNATURE + b"".join(kept), removed


def expected_from_key_pages(path: Path) -> dict[str, str]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    expected = {}
    for page in doc["pages"]:
        for name, sha in page["files"].items():
            if name.endswith(".png"):
                expected[name] = sha
    return expected


def verify(directory: Path, key_pages: Path | None, allow_empty: bool = False) -> int:
    if not directory.is_dir():
        print(f"PROBLEM {directory} is not a directory")
        return 1
    files = sorted(directory.iterdir())
    bad = 0
    names = [p.name for p in files]
    expected: dict[str, str] = {}
    if key_pages is not None:
        try:
            expected = expected_from_key_pages(key_pages)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as err:
            print(f"PROBLEM cannot read the PNG file names from {key_pages} ({err!r})")
            return 1
        if sorted(names) != sorted(expected):
            missing = sorted(set(expected) - set(names))
            extra = sorted(set(names) - set(expected))
            print(f"PROBLEM file set: missing {missing}, not in key_pages.json {extra}")
            bad += 1
    if not any(p.suffix.lower() == ".png" for p in files) and not allow_empty:
        print(f"PROBLEM no PNG file in {directory} (--allow-empty if that is meant)")
        bad += 1
    for path in files:
        if not path.is_file():
            print(f"PROBLEM {path.name}: not a file")
            bad += 1
            continue
        data = path.read_bytes()
        problems, warnings = check_png(path.name, data)
        sha = hashlib.sha256(data).hexdigest()
        if expected and path.name in expected and expected[path.name] != sha:
            problems.append("sha256 differs from key_pages.json")
        status = "PROBLEM" if problems else "ok     "
        try:
            width, height = png_size(chunks(data)[0])
            size = f"{width}x{height}, {len(data) / 2**20:.2f} MB"
        except PngError:
            size = f"{len(data) / 2**20:.2f} MB"
        print(f"{status} {path.name}: {size}" + "".join(f"; {p}" for p in problems)
              + "".join(f"; WARNING {w}" for w in warnings))
        bad += bool(problems)
    print(f"{len(files)} files, {bad} with a problem")
    return 1 if bad else 0


def write_new(path: Path, data: bytes) -> None:
    with open(path, "xb") as handle:  # never replaces a file
        handle.write(data)


def strip(directory: Path, out_dir: Path) -> int:
    if not directory.is_dir():
        print(f"PROBLEM {directory} is not a directory")
        return 1
    if out_dir.exists() and (not out_dir.is_dir() or any(out_dir.iterdir())):
        print(
            f"PROBLEM {out_dir} already exists and is not empty: nothing written, nothing "
            "replaced (give a new directory)"
        )
        return 1
    # Everything is read and stripped in memory first: a bad file stops the run before any write.
    done = []
    for path in sorted(directory.iterdir()):
        if not path.is_file():
            print(f"PROBLEM {path.name}: not a file; nothing written")
            return 1
        data = path.read_bytes()
        try:
            stripped, removed = strip_png(data)
        except PngError as err:
            print(f"PROBLEM {path.name}: {err}; nothing written")
            return 1
        done.append((path.name, data, stripped, removed))
    if not done:
        print(f"PROBLEM no file in {directory}; nothing written")
        return 1
    created = not out_dir.exists()
    written: list[Path] = []
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        for name, data, stripped, removed in done:
            write_new(out_dir / name, stripped)
            written.append(out_dir / name)
            print(
                f"{name}: removed {', '.join(removed) or 'nothing'}; "
                f"sha256 {hashlib.sha256(data).hexdigest()[:12]} -> "
                f"{hashlib.sha256(stripped).hexdigest()[:12]}"
            )
        print(f"written to {out_dir}; the sha256 of every changed file is new (tell the PM)")
        status = verify(out_dir, None)
    except BaseException:
        _remove(written, out_dir, created)
        raise
    if status:
        print(f"the stripped copies still have problems: removed what this run wrote in {out_dir}")
        _remove(written, out_dir, created)
    return status


def _remove(written: list[Path], out_dir: Path, created: bool) -> None:
    for path in written:
        path.unlink(missing_ok=True)
    if created:
        try:
            out_dir.rmdir()
        except OSError:
            pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    v = sub.add_parser("verify", help="report metadata chunks, size and hashes; changes nothing")
    v.add_argument("frames", type=Path)
    v.add_argument("--key-pages", type=Path, help="also compare the file set and the sha256")
    v.add_argument("--allow-empty", action="store_true", help="a directory without PNG is not a problem")
    s = sub.add_parser("strip", help="write metadata-free copies into a new directory")
    s.add_argument("frames", type=Path)
    s.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args(argv)
    if args.command == "verify":
        return verify(args.frames, args.key_pages, args.allow_empty)
    return strip(args.frames, args.out_dir)


if __name__ == "__main__":
    sys.exit(main())
