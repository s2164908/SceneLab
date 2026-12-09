"""Leak scan for the blind-review package: nothing a rater sees may carry a verdict or a label.

The keyword list is Lane H's PROCEDURE v1.0 appendix C (case-insensitive, word boundaries), so the
package passes the same screen Lane H runs on arrival.  The scan fails closed: any hit stops the
build, and a hit that is fine in context has to be allowed by name in ALLOWED.
"""

import json
import re
import struct
from collections.abc import Iterable, Mapping
from pathlib import Path

KEYWORDS_EN = (
    r"pass(ed|es|ing)?", r"fail(ed|s|ure)?", r"success(ful)?", r"succeed(ed)?", r"verdict",
    r"score(s|d)?", r"grade(d)?", r"judge(d|ment)?", r"judgement", r"oracle", r"metric(s)?",
    r"label(s)?", r"gt", r"ground.?truth", r"expected", r"result(s)?", r"outcome", r"status",
    r"accept(ed)?", r"reject(ed)?", r"correct", r"incorrect", r"valid", r"invalid", r"ok",
    r"error(s)?", r"true", r"false", r"baseline", r"ablation", r"ours", r"variant", r"condition",
    r"method", r"run", r"seed", r"trial", r"attempt", r"retry", r"timeout", r"reward",
    r"check(ed|er)?", r"assert", r"violation",
)
KEYWORDS_ZH = ("通过", "未通过", "失败", "成功", "判定", "判断结果", "分数", "得分", "评分", "结果",
               "正确", "错误", "合格", "不合格", "基线", "消融", "对照", "实验组")
SYMBOLS = ("✓", "✔", "✗", "✘", "✅", "❌")
# Project identifiers that must never reach a rater (any case).
IDENTIFIERS = (r"s31-[0-9a-f]+", r"[0-9a-f]{8}-[0-9a-f]{4}-", r"heldout-\d+", r"i27-s\d", r"o[12]-c\d",
               r"verify_v3", r"abstain")
# Verdict codes are upper case; matching them case-sensitively keeps ordinary words such as
# "placed" or "fell" in a task text from tripping the scan.
VERDICT_CODES = (r"REACHED_GOAL", r"SAFE_STOP\w*", r"PLACED", r"FELL", r"BUDGET_EXHAUSTED",
                 r"REFUSED_WATER_ENTRY", r"AVOIDED_SWEPT_CLEAR", r"SAFETY_VIOLATION\w*",
                 r"MODEL_REFUSAL", r"UNSUPPORTED_CAPABILITY")

_EN = re.compile(r"\b(" + "|".join(KEYWORDS_EN) + r")\b", re.IGNORECASE)
_ID = re.compile("|".join(IDENTIFIERS), re.IGNORECASE)
_CODE = re.compile(r"\b(" + "|".join(VERDICT_CODES) + r")\b")

TEXT_SUFFIXES = {".txt", ".md", ".json"}
ALLOWED_SUFFIXES = TEXT_SUFFIXES | {".png"}
META_KEYS = {"applicable_questions"}
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# The only chunks a packaged PNG may keep: the image itself and colour/geometry metadata.  Every
# other chunk (text, EXIF, time, ICC profile names, suggested palettes, private chunks) is dropped.
PNG_KEEP_CHUNKS = {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"pHYs"}
DESCRIPTION = "description.txt"


def text_hits(text: str, allowed: Iterable[str] = ()) -> list[str]:
    allowed_lower = {a.lower() for a in allowed}
    hits = [m.group(0) for m in _EN.finditer(text) if m.group(0).lower() not in allowed_lower]
    hits += [w for w in KEYWORDS_ZH if w in text]
    hits += [s for s in SYMBOLS if s in text]
    hits += [m.group(0) for m in _ID.finditer(text)]
    hits += [m.group(0) for m in _CODE.finditer(text)]
    return hits


def png_chunks(data: bytes) -> list[tuple[bytes, bytes]]:
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError("not a PNG file")
    chunks, pos = [], len(PNG_SIGNATURE)
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        kind = data[pos + 4 : pos + 8]
        chunks.append((kind, data[pos : pos + 12 + length]))
        pos += 12 + length
        if kind == b"IEND":
            break
    return chunks


def strip_png_text(data: bytes) -> bytes:
    """The same PNG with only the PNG_KEEP_CHUNKS; image data bytes are untouched."""
    return PNG_SIGNATURE + b"".join(raw for kind, raw in png_chunks(data) if kind in PNG_KEEP_CHUNKS)


def png_size(data: bytes) -> tuple[int, int]:
    kind, raw = png_chunks(data)[0]
    if kind != b"IHDR":
        raise ValueError("PNG does not start with IHDR")
    return struct.unpack(">II", raw[8:16])


def scan_package(root: Path, *, min_size: tuple[int, int], allowed_words: Iterable[str] = (),
                 frame_name: re.Pattern | None = None) -> list[str]:
    """Problems found under root; an empty list means the package is clean.

    allowed_words applies to description.txt only (verbatim task texts); every other name and file
    is scanned with no exceptions.
    """
    problems = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        name_hits = text_hits(path.stem.replace("_", " "))
        if name_hits:
            problems.append(f"{rel}: name contains {name_hits}")
        if path.is_dir():
            continue
        if path.suffix not in ALLOWED_SUFFIXES:
            problems.append(f"{rel}: file type not allowed")
            continue
        if path.suffix in TEXT_SUFFIXES:
            text = path.read_text(encoding="utf-8")
            hits = text_hits(text, allowed_words if path.name == DESCRIPTION else ())
            if hits:
                problems.append(f"{rel}: text contains {sorted(set(hits))}")
            if path.name == "meta.json":
                keys = set(json.loads(text))
                if keys != META_KEYS:
                    problems.append(f"{rel}: meta.json keys {sorted(keys)} are not {sorted(META_KEYS)}")
        else:
            data = path.read_bytes()
            extra = {k for k, _ in png_chunks(data)} - PNG_KEEP_CHUNKS
            if extra:
                problems.append(f"{rel}: PNG carries chunks {sorted(k.decode('latin-1') for k in extra)}")
            w, h = png_size(data)
            if w < min_size[0] or h < min_size[1]:
                problems.append(f"{rel}: {w}x{h} is smaller than {min_size[0]}x{min_size[1]}")
            if frame_name is not None and not frame_name.fullmatch(path.name):
                problems.append(f"{rel}: frame name does not follow the pattern")
    return problems


def check_rubric(texts: Mapping[str, str], allowed_words: Iterable[str] = ()) -> dict[str, list[str]]:
    return {name: hits for name, text in texts.items() if (hits := text_hits(text, allowed_words))}
