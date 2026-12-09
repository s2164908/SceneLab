#!/usr/bin/env python3
"""Export the live-preview site from this repository.

Usage: python3 deploy/build_site.py <output directory> [<phrase file>]

Writes the three interactive diagrams, their static previews, and an index
page. Nothing else from the repository is exported. The output is built next
to the target and swapped in, so a running server never sees a half-written
site.

The optional phrase file, kept outside the repository, lists one phrase per
line that must not appear on exported pages (for example a venue name). Each
phrase is removed from the exported copies, and the build fails if the first
word of any phrase, in any case, is still there.
"""

from __future__ import annotations

import html
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIAGRAMS = [
    (
        "project-structure",
        "How the project is organised",
        "Three private repositories, four disks, and the path every paper number takes from run evidence to the page.",
    ),
    (
        "verification-pipeline",
        "From specification to a verdict",
        "Follow a scene from task wording to verdict, then see how seeded faults, a census of generated scenes, and rebuilds test the checker.",
    ),
    (
        "study-design",
        "How the study is set up",
        "Which part of the study answers which research question, what was registered in advance, and what was added afterwards.",
    ),
]
# A one-line notice shown above the gallery, or None for no notice.
UPDATE_NOTE = None
FORBIDDEN = [(re.compile(r"/home/|/mnt/|/Users/"), "local path")]
REMOVALS: list[re.Pattern] = []


def load_phrases(path: Path) -> None:
    for line in path.read_text(encoding="utf-8").splitlines():
        phrase = line.strip()
        if not phrase:
            continue
        REMOVALS.append(re.compile(re.escape(phrase) + r"\s?"))
        first_word = phrase.split()[0]
        FORBIDDEN.append((re.compile(re.escape(first_word), re.IGNORECASE), "listed phrase"))


def sanitise(text: str) -> str:
    for pattern in REMOVALS:
        text = pattern.sub("", text)
    return text


def index_page() -> str:
    cards = []
    for name, title, blurb in DIAGRAMS:
        cards.append(
            f"""      <article>
        <a href="diagrams/{name}.html"><img src="previews/{name}.svg" alt="Static preview of the diagram: {html.escape(title)}."></a>
        <div class="copy">
          <h2>{html.escape(title)}</h2>
          <p>{html.escape(blurb)}</p>
          <a class="open" href="diagrams/{name}.html">Open the interactive diagram</a>
        </div>
      </article>"""
        )
    cards_html = "\n".join(cards)
    note_html = f'    <p class="note" role="status">{html.escape(UPDATE_NOTE)}</p>\n' if UPDATE_NOTE else ""
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex, nofollow, noarchive">
  <meta name="referrer" content="no-referrer">
  <title>SceneLab · interactive diagrams</title>
  <style>
    :root {{ color-scheme: light dark; --page: #f5f7f6; --panel: #fff; --ink: #17201d; --muted: #53605b; --line: #ced9d5; --accent: #157f69; --note: #fff4d6; --note-ink: #5c4400; }}
    @media (prefers-color-scheme: dark) {{ :root {{ --page: #101614; --panel: #18211e; --ink: #eef6f3; --muted: #a7b9b2; --line: #33443e; --accent: #62d4b7; --note: #3a2f10; --note-ink: #f3dc9b; }} }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; background: var(--page); color: var(--ink); font: 16px/1.55 system-ui, -apple-system, "Segoe UI", sans-serif; }}
    main {{ max-width: 1120px; margin: 0 auto; padding: 32px 20px 48px; }}
    .note {{ background: var(--note); color: var(--note-ink); border-radius: 10px; padding: 10px 14px; margin: 0 0 24px; font-weight: 600; }}
    h1 {{ font-size: clamp(28px, 4vw, 40px); line-height: 1.15; margin: 0 0 10px; }}
    .lede {{ color: var(--muted); max-width: 760px; margin: 0 0 28px; }}
    .gallery {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 20px; }}
    article {{ background: var(--panel); border: 1px solid var(--line); border-radius: 14px; overflow: hidden; display: flex; flex-direction: column; }}
    article img {{ display: block; width: 100%; height: 220px; object-fit: contain; background: #fff; border-bottom: 1px solid var(--line); }}
    .copy {{ padding: 16px 18px 20px; }}
    h2 {{ font-size: 20px; margin: 0 0 6px; }}
    .copy p {{ color: var(--muted); margin: 0 0 12px; }}
    a {{ color: var(--accent); }}
    a.open {{ font-weight: 700; }}
    footer {{ color: var(--muted); font-size: 14px; margin-top: 32px; }}
  </style>
</head>
<body>
  <main>
{note_html}    <h1>Can a passing scene be trusted?</h1>
    <p class="lede">A language model writes robot simulation scenes for construction-site safety tasks; ordinary code builds, runs, and checks them. Open a diagram to search it, switch between light and dark themes, and trace routes between its parts.</p>
    <section class="gallery" aria-label="Interactive diagrams">
{cards_html}
    </section>
    <footer>SceneLab is a research prototype; all results come from one system and simulation only, and are descriptive. This page is shared with project collaborators only. Please do not forward the link.</footer>
  </main>
</body>
</html>
"""


def build(out: Path) -> None:
    out = out.resolve()
    staging = out.with_name(out.name + ".new")
    if staging.exists():
        shutil.rmtree(staging)
    (staging / "diagrams").mkdir(parents=True)
    (staging / "previews").mkdir()

    for name, _, _ in DIAGRAMS:
        page = (ROOT / "docs/diagrams" / f"{name}.html").read_text(encoding="utf-8")
        preview = (ROOT / "docs/diagrams/previews" / f"{name}.svg").read_text(encoding="utf-8")
        (staging / "diagrams" / f"{name}.html").write_text(sanitise(page), encoding="utf-8")
        (staging / "previews" / f"{name}.svg").write_text(sanitise(preview), encoding="utf-8")
    (staging / "index.html").write_text(index_page(), encoding="utf-8")

    problems = []
    for path in sorted(staging.rglob("*")):
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            for pattern, what in FORBIDDEN:
                if pattern.search(text):
                    problems.append(f"{path.relative_to(staging)}: contains a {what}")
    if problems:
        shutil.rmtree(staging)
        sys.exit("site not exported:\n" + "\n".join(problems))

    for path in staging.rglob("*"):
        path.chmod(0o755 if path.is_dir() else 0o644)
    staging.chmod(0o755)

    old = out.with_name(out.name + ".old")
    if old.exists():
        shutil.rmtree(old)
    if out.exists():
        out.rename(old)
    staging.rename(out)
    if old.exists():
        shutil.rmtree(old)
    count = sum(1 for p in out.rglob("*") if p.is_file())
    print(f"exported {count} files")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    if len(sys.argv) == 3:
        load_phrases(Path(sys.argv[2]))
    build(Path(sys.argv[1]))
