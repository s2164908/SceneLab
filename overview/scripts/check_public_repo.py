#!/usr/bin/env python3
"""Validate links, media, issue forms, and public-content boundaries."""

from __future__ import annotations

import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
MARKDOWN_FILES = [ROOT / "README.md", ROOT / "CONTRIBUTING.md", ROOT / "ASSET_CREDITS.md"]
MARKDOWN_FILES.extend(sorted((ROOT / "docs").glob("*.md")))
MARKDOWN_FILES.extend(sorted((ROOT / "docs/history").glob("*.md")))
GUIDES = ["HOW_IT_WORKS", "PROJECT_STATUS", "NEW_TEAM_GUIDE", "FAQ", "VISUAL_GUIDE"]
CURRENT_DIAGRAMS = {
    "project-structure": "architecture",
    "verification-pipeline": "workflow",
    "study-design": "tree",
}
CASE_IMAGES = [
    "case-a-parent.jpg",
    "case-a-mutant.jpg",
    "case-c-laydown.jpg",
    "case-e-featherweight.jpg",
]
CASE_IMAGE_BUDGET_BYTES = 300 * 1024
HISTORY_DIAGRAMS = {
    "system-map": "architecture",
    "evidence-loop": "workflow",
    "stage3-design": "tree",
}


def diagram_files(base: str, diagrams: dict[str, str]) -> list[Path]:
    files: list[Path] = []
    for name, kind in diagrams.items():
        files.append(ROOT / base / f"{name}.html")
        files.append(ROOT / base / "source" / f"{name}.{kind}.json")
        files.append(ROOT / base / "previews" / f"{name}.svg")
    return files


REQUIRED_FILES = [
    ROOT / "README.md",
    ROOT / "CONTRIBUTING.md",
    ROOT / "LICENSE",
    ROOT / "ASSET_CREDITS.md",
    *[ROOT / "docs" / f"{guide}.md" for guide in GUIDES],
    ROOT / "docs/CASES.md",
    *[ROOT / "docs/assets/cases" / name for name in CASE_IMAGES],
    ROOT / "docs/index.html",
    ROOT / "docs/.nojekyll",
    *diagram_files("docs/diagrams", CURRENT_DIAGRAMS),
    ROOT / "docs/history/README.md",
    *[ROOT / "docs/history" / f"{guide}.md" for guide in GUIDES],
    ROOT / "docs/history/index.html",
    *diagram_files("docs/history/diagrams", HISTORY_DIAGRAMS),
    ROOT / "docs/history/assets/loop.svg",
    ROOT / "docs/history/assets/verification.svg",
    ROOT / "docs/history/assets/scene-gallery.jpg",
    ROOT / "docs/history/assets/camera-comparison.jpg",
    ROOT.parent / ".github/ISSUE_TEMPLATE/question.yml",
    ROOT.parent / ".github/ISSUE_TEMPLATE/correction.yml",
    ROOT.parent / ".github/ISSUE_TEMPLATE/config.yml",
    ROOT.parent / ".github/workflows/overview-pages.yml",
]
TEXT_SUFFIXES = {".md", ".yml", ".yaml", ".html", ".svg"}
IMAGE_PATTERN = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
LINK_PATTERN = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HEADING_PATTERN = re.compile(r"^#{1,6}\s+(.+?)\s*$", re.MULTILINE)
EMAIL_PATTERN = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
STALE_PAGES_URL_PATTERN = re.compile(
    r"https://s2164908\.github\.io/SecneLab_Public(?:/|$)", re.IGNORECASE
)
SECRET_PATTERNS = [
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\b(?:ghp|github_pat)_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
]
BANNED_TEXT = {
    "/Users/": "absolute user path",
    "/data/scenelab": "private worker path",
    "~/Dev/": "private development path",
    "git@github.com": "SSH repository address",
    "github.com/s2164908/SceneLab_Prototype": "private implementation repository",
    "SceneLab-runs": "private run-worktree name",
    "SceneLab_Prototype": "private repository name",
    "DEC-": "internal decision identifier",
    "S3-B": "internal task identifier",
    ".env": "environment-file reference",
    "TODO": "unfinished marker",
    "TBD": "unfinished marker",
    "/home/": "absolute home path",
    "/mnt/": "local mount path",
    "example-local-name": "local user or machine name",
    "SceneLab_ISARC2027": "private paper repository name",
    "SceneLab-isarc27": "private runtime clone name",
    "scenelab-isarc27": "private evidence directory name",
    "pm-sealed": "sealed project-management material",
    "pm-verify": "sealed project-management material",
    "pm-inbox": "internal coordination inbox",
    "lane-inbox": "internal coordination inbox",
    "ledger.md": "internal decision ledger",
    "docs.google.com/forms": "review form link",
    "forms.gle": "review form link",
}
# A backticked hexadecimal string in prose is almost always a commit or file
# digest. Published pages must not carry private repository identifiers.
MARKDOWN_HEX_ID_PATTERN = re.compile(r"`[0-9a-f]{7,40}`")


def slugify(heading: str) -> str:
    text = re.sub(r"`([^`]*)`", r"\1", heading)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[*_~]", "", text)
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    return re.sub(r"[\s]+", "-", text)


def anchors_for(path: Path) -> set[str]:
    return {slugify(match) for match in HEADING_PATTERN.findall(path.read_text(encoding="utf-8"))}


def validate_link(source: Path, target: str, errors: list[str]) -> None:
    parsed = urllib.parse.urlsplit(target)
    if parsed.scheme in {"http", "https", "mailto"}:
        return
    if target.startswith("//"):
        errors.append(f"{source.relative_to(ROOT)}: protocol-relative URL {target!r}")
        return

    decoded_path = urllib.parse.unquote(parsed.path)
    destination = source if not decoded_path else (source.parent / decoded_path).resolve()
    try:
        destination.relative_to(ROOT.resolve())
    except ValueError:
        errors.append(f"{source.relative_to(ROOT)}: link escapes the repository: {target!r}")
        return
    if not destination.exists():
        errors.append(f"{source.relative_to(ROOT)}: missing link target {target!r}")
        return
    if parsed.fragment and destination.is_file() and destination.suffix.lower() == ".md":
        if urllib.parse.unquote(parsed.fragment).lower() not in anchors_for(destination):
            errors.append(f"{source.relative_to(ROOT)}: missing anchor {target!r}")


def report_publish_hold() -> None:
    hold = ROOT / "PUBLISH_HOLD"
    if not hold.exists():
        return
    banner = "!" * 72
    print(banner)
    print("PUBLISH HOLD: this checkout must not be published.")
    print("The Pages workflow stops while PUBLISH_HOLD exists.")
    print("Remove it only after peer review ends and the project owner approves.")
    print(banner)


def main() -> int:
    report_publish_hold()
    errors: list[str] = []

    for path in REQUIRED_FILES:
        if not path.exists():
            errors.append(f"missing required file: {path.relative_to(ROOT)}")

    for path in MARKDOWN_FILES:
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        headings = HEADING_PATTERN.findall(text)
        for line_number, line in enumerate(text.splitlines(), start=1):
            if line != line.rstrip():
                errors.append(
                    f"{path.relative_to(ROOT)}:{line_number}: trailing whitespace"
                )
        if len([line for line in text.splitlines() if line.startswith("# ")]) != 1:
            errors.append(f"{path.relative_to(ROOT)}: expected exactly one level-one heading")
        for match in MARKDOWN_HEX_ID_PATTERN.finditer(text):
            errors.append(
                f"{path.relative_to(ROOT)}: contains a commit-like identifier {match.group(0)}"
            )
        for alt, target in IMAGE_PATTERN.findall(text):
            if not alt.strip():
                errors.append(f"{path.relative_to(ROOT)}: image has empty alt text: {target!r}")
            validate_link(path, target, errors)
        for _, target in LINK_PATTERN.findall(text):
            validate_link(path, target, errors)
        if not headings and path.name != "CONTRIBUTING.md":
            errors.append(f"{path.relative_to(ROOT)}: no Markdown headings found")

    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        relative = path.relative_to(ROOT)
        if relative.parts[0] == ".git":
            continue
        text = path.read_text(encoding="utf-8")
        if STALE_PAGES_URL_PATTERN.search(text):
            errors.append(
                f"{relative}: links to the retired SecneLab_Public Pages site; "
                "use SceneLab_Overview"
            )
        for pattern, description in BANNED_TEXT.items():
            if pattern in text:
                errors.append(f"{relative}: contains {description} ({pattern!r})")
        if EMAIL_PATTERN.search(text):
            errors.append(f"{relative}: contains a public contact email address")
        for pattern in SECRET_PATTERNS:
            if pattern.search(text):
                errors.append(f"{relative}: contains a secret-like value")

    svg_paths = [ROOT / "docs/history/assets" / name for name in ("loop.svg", "verification.svg")]
    svg_paths.extend(sorted((ROOT / "docs" / "diagrams" / "previews").glob("*.svg")))
    svg_paths.extend(sorted((ROOT / "docs" / "history" / "diagrams" / "previews").glob("*.svg")))
    for svg_path in svg_paths:
        if not svg_path.exists():
            continue
        try:
            tree = ET.parse(svg_path)
        except ET.ParseError as exc:
            errors.append(f"{svg_path.relative_to(ROOT)}: invalid SVG: {exc}")
            continue
        root = tree.getroot()
        title = root.find("{http://www.w3.org/2000/svg}title")
        description = root.find("{http://www.w3.org/2000/svg}desc")
        if title is None or description is None:
            errors.append(f"{svg_path.relative_to(ROOT)}: SVG needs title and desc elements")

    gallery = ROOT / "docs/history/assets/scene-gallery.jpg"
    if gallery.exists() and gallery.stat().st_size > 800 * 1024:
        errors.append(
            f"{gallery.relative_to(ROOT)}: {gallery.stat().st_size} bytes exceeds the 800 KB budget"
        )

    for name in CASE_IMAGES:
        image = ROOT / "docs/assets/cases" / name
        if image.exists() and image.stat().st_size > CASE_IMAGE_BUDGET_BYTES:
            errors.append(
                f"{image.relative_to(ROOT)}: {image.stat().st_size} bytes exceeds the 300 KB budget"
            )

    if errors:
        print("Public-content checks failed:", file=sys.stderr)
        for error in errors:
            print(f" - {error}", file=sys.stderr)
        return 1

    print(
        f"Public-content checks passed: {len(MARKDOWN_FILES)} Markdown pages, "
        f"{len(REQUIRED_FILES)} required files."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
