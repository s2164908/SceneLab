"""Generate paper/overleaf/references.bib from docs/stage3/09_references.md (lane B, 23 Oct 2026).

09 keeps its references as Markdown: bullet entries ("- **Label**. Authors. "Title". venue, arXiv id, URL ...") and table rows whose first cell is
a bold label (the statistics) or a page name with a URL (Unity documentation, licences, asset sources, robots). Every entry becomes an @misc
with what the text records: title, authors as written, year, arXiv id, DOI and the first URL. The cited works whose venue 09 records become
@article or @inproceedings through VENUES below (the manager, 23 Oct); software, datasets, web pages and preprints stay @misc. Bullets that
only point to another section ("... is listed with ... in §5.1") are not entries. Nothing is invented: a field 09 does not record is
left out, and 09's markers ("[to verify]", "[secondary]", "†") go into the note field, so the bibliography's open checks stay visible. Keys
are stable slugs of the label (for example "Lu et al. 2026" -> lu2026, "UniGen 2025" -> unigen2025). Entries 09 does not hold (the
anonymised prior-work entry) live in paper/overleaf/references_extra.bib, which this script never writes.

    python3 scripts/paper_refs_to_bib.py            # writes paper/overleaf/references.bib
    python3 scripts/paper_refs_to_bib.py --check    # fails if paper/overleaf/references.bib is stale
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "stage3" / "09_references.md"
TARGET = ROOT / "paper" / "overleaf" / "references.bib"

QUOTE = re.compile(r"[\"“]([^\"”]{6,}?)[\"”]")
ARXIV = re.compile(r"arXiv[: ]+(\d{4}\.\d{4,5})")
DOI = re.compile(r"\b(10\.\d{4,9}/[^\s\)\];,]+)")
URL = re.compile(r"https?://[^\s\)\];,|]+")
YEAR = re.compile(r"\b(19|20)\d{2}\b")
ITALIC = re.compile(r"(?<!\*)\*([^*]{3,})\*(?!\*)")  # *italic*, never the halves of **bold**
VOLPAGES = re.compile(r"\b(\d+):(\d+)[\u2013-](\d+)\b")  # 09's "651:914\u2013919"
POINTER = re.compile(r"\b(?:is|are) (?:listed|described)\b")

# Entry types for the cited works whose venue 09 records: key -> (type, venue field, venue). The venue is 09's, as
# an IEEE-style short name; None takes 09's italic journal. Volume and pages are read from 09's "volume:first-last".
# Kept @misc: preprints with no stated venue, and Cemri et al. 2025, whose venue 09 says the arXiv record does not
# confirm.
VENUES: dict[str, tuple[str, str, str | None]] = {
    "lu2026": ("article", "journal", None),
    "gottweis2026": ("article", "journal", None),
    "ghareeb2026": ("article", "journal", None),
    "agenticdesigner2026": ("article", "journal", "IEEE Trans. Pattern Anal. Mach. Intell."),
    "kapoor2024": ("article", "journal", "Trans. Mach. Learn. Res."),
    "bradleyterry1952": ("article", "journal", None),
    "cohens1960": ("article", "journal", None),
    "holm1979": ("article", "journal", None),
    "mcnemar1947": ("article", "journal", None),
    "newcombe1998": ("article", "journal", None),
    "wilson1927": ("article", "journal", None),
    "chatscene2024": ("inproceedings", "booktitle", "Proc. CVPR 2024"),
    "holodeck2023": ("inproceedings", "booktitle", "Proc. CVPR 2024"),
    "infinigenindoors2024": ("inproceedings", "booktitle", "Proc. CVPR 2024"),
    "physcene2024": ("inproceedings", "booktitle", "Proc. CVPR 2024"),
    "layoutvlm2024": ("inproceedings", "booktitle", "Proc. CVPR 2025"),
    "idesign2024": ("inproceedings", "booktitle", "Proc. ECCV Workshops 2024"),
    "eureka2023": ("inproceedings", "booktitle", "Proc. ICLR 2024"),
    "physcensis2026": ("inproceedings", "booktitle", "Proc. ICLR 2026"),
    "scenethesis2025": ("inproceedings", "booktitle", "Proc. ICLR 2026"),
    "robogen2023": ("inproceedings", "booktitle", "Proc. ICML 2024"),
    "scenecraft2024": ("inproceedings", "booktitle", "Proc. ICML 2024"),
    "scenesmith2026": ("inproceedings", "booktitle", "Proc. ICML 2026"),
    "layoutgpt2023": ("inproceedings", "booktitle", "Proc. NeurIPS 2023"),
    "procthor2022": ("inproceedings", "booktitle", "Proc. NeurIPS 2022"),
    "panickssery2024": ("inproceedings", "booktitle", "Proc. NeurIPS 2024"),
    "sceneweaver2025": ("inproceedings", "booktitle", "Proc. NeurIPS 2025"),
    "llmr2023": ("inproceedings", "booktitle", "Proc. CHI 2024"),
    "scenegenagent2024": ("inproceedings", "booktitle", "Proc. ACL 2025"),
}
# Authors 09 records outside the entry's first sentence (UniGen: "**Authors** (arXiv listing, checked 2026-10-15): ...").
AUTHORS: dict[str, str] = {
    "unigen2025": "Runxin Yang and Yuxuan Wan and Shuqing Li and Michael R. Lyu"
}


def slug(label: str) -> str:
    text = label.lower().replace("&", " ").replace("'", "")
    year = YEAR.search(label)
    words = [
        w
        for w in re.split(r"[^a-z0-9]+", YEAR.sub(" ", text))
        if w and w not in {"et", "al", "the", "and", "of"}
    ]
    base = "".join(words[:3]) or "ref"
    return base + (year.group(0) if year else "")


def clean(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)  # Markdown links -> their text
    text = text.replace("**", "").replace("`", "")
    return re.sub(r"\s+", " ", text).strip()


def tex(text: str) -> str:
    text = clean(text)
    for a, b in (
        ("\\", r"\textbackslash{}"),
        ("&", r"\&"),
        ("%", r"\%"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("$", r"\$"),
        ("~", r"\~{}"),
        ("^", r"\^{}"),
        ("†", r"$\dagger$"),
        ("≥", r"$\geq$"),
        ("≤", r"$\leq$"),
        ("\u00d7", r"$\times$"),
        ("\u03b1", r"$\alpha$"),
        ("κ", r"$\kappa$"),
        ("δ", r"$\delta$"),
        ("\u2013", "--"),
        ("—", "---"),
        ("→", r"$\rightarrow$"),
        ("\u2212", "-"),
        ("…", r"\ldots{}"),
    ):
        text = text.replace(a, b)
    return text


def trim(text: str) -> str:
    """Strip spaces and a sentence-ending period, keeping the period of "et al." and of a final initial."""
    text = text.strip()
    while text.endswith(".") and not re.search(r"(?:\bal|\b[A-Z])\.$", text):
        text = text[:-1].strip()
    return text


def entry(label: str, body: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    title = QUOTE.search(body)
    if title:
        fields["title"] = "{" + tex(title.group(1)) + "}"
        before = body[: title.start()]
        # authors as 09 writes them: the text between the label's parenthesis (if any) and the title
        before = trim(re.sub(r"^\s*\([^)]*\)\.?", "", before))
        if (
            before
            and len(before) < 300
            and not before.lower().startswith(("see ", "named ", "url", "http"))
        ):
            before = re.sub(r"\s*\((?:19|20)\d{2}\).*$", "", before.replace("†", "")).strip()
            before = trim(
                re.sub(r"\s*\([^)]*\)$", "", before)
            )  # a trailing affiliation, as Kim et al.'s
            if before:
                fields["author"] = (
                    "{{" + tex(before) + "}}"
                )  # literal: 09 writes names as given, which BibTeX must not parse
    else:
        fields["title"] = "{" + tex(label) + "}"
    pages = VOLPAGES.search(body[title.end() :] if title else body)
    if pages:
        fields["_volpages"] = ":".join(pages.groups())  # used only by typed(), never written
    venue = ITALIC.search(body)
    if venue:
        fields["howpublished"] = "{" + tex(venue.group(1)) + "}"
    year = YEAR.search(label)
    arxiv = ARXIV.search(body)
    if year:
        fields["year"] = year.group(0)
    elif arxiv:
        fields["year"] = "20" + arxiv.group(1)[:2]
    else:
        y = YEAR.search(body)
        if y:
            fields["year"] = y.group(0)
    if arxiv:
        fields["eprint"] = "{" + arxiv.group(1) + "}"
        fields["archiveprefix"] = "{arXiv}"
    doi = DOI.search(body)
    if doi:
        fields["doi"] = "{" + doi.group(1).rstrip(".") + "}"
    url = URL.search(body)
    if url:
        fields["url"] = "{" + url.group(0).rstrip(".") + "}"
    marks = [m for m in ("[to verify]", "[secondary]", "[moderate confidence]") if m in body]
    if "†" in body:
        marks.append("details marked with a dagger in 09 must be confirmed (S3-B38)")
    fields["note"] = (
        "{" + tex("09 label: " + label + ("; " + "; ".join(marks) if marks else "")) + "}"
    )
    return fields


def parse(text: str) -> list[tuple[str, dict[str, str]]]:
    out: list[tuple[str, dict[str, str]]] = []
    for line in text.splitlines():
        m = re.match(r"^- \*\*([^*]+)\*\*\.?\s*(.*)$", line)
        if m and not QUOTE.search(m.group(2)) and POINTER.search(m.group(2)):
            continue  # a pointer to another section, not an entry
        if m:
            label = m.group(1).strip().rstrip(".")
            out.append((label, entry(label, m.group(2))))
            continue
        cells = (
            [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else []
        )
        if (
            len(cells) >= 3
            and not set(cells[0]) <= set("-: ")
            and cells[0]
            not in {"Label", "Item", "Page", "Source", "Convention", "No.", "Abbreviation"}
        ):
            first = cells[0]
            bold = re.match(r"^\*\*([^*]+)\*\*", first)
            if bold:
                label = bold.group(1).strip()
                out.append((label, entry(label, cells[1])))
            elif URL.search(cells[1]):
                label = clean(first)
                fields = entry(label, cells[1])
                fields["title"] = "{" + tex(label) + "}"
                fields.pop("author", None)
                out.append((label, fields))
    return out


def typed(key: str, fields: dict[str, str]) -> str:
    """Apply VENUES and AUTHORS to one entry; returns its BibTeX type."""
    volpages = fields.pop("_volpages", "")
    if key in AUTHORS:
        fields["author"] = "{" + AUTHORS[key] + "}"
    if key not in VENUES:
        if "eprint" in fields and "howpublished" not in fields:
            fields["howpublished"] = "{arXiv preprint arXiv:" + fields["eprint"].strip("{}") + "}"
        return "misc"
    kind, field, venue = VENUES[key]
    italic = fields.pop("howpublished", None)
    fields[field] = italic if venue is None and italic else "{" + tex(venue or "") + "}"
    year = YEAR.search(venue or "")
    if year:
        fields["year"] = year.group(0)  # the venue's year; the key keeps 09's label year
    if volpages:
        volume, first, last = volpages.split(":")
        fields["volume"] = volume
        fields["pages"] = "{" + first + "--" + last + "}"
    return kind


def render(entries: list[tuple[str, dict[str, str]]]) -> str:
    seen: dict[str, int] = {}
    chunks = [
        "% Generated by scripts/paper_refs_to_bib.py from docs/stage3/09_references.md; do not edit by hand.\n"
        "% Add entries that 09 does not hold to paper/overleaf/references_extra.bib.\n"
    ]
    for label, fields in entries:
        key = slug(label)
        if not YEAR.search(label) and "year" in fields:
            key += fields["year"]
        if key in seen:
            seen[key] += 1
            key = f"{key}{chr(ord('a') + seen[key] - 1)}"
        else:
            seen[key] = 1
        kind = typed(key, fields)
        body = ",\n".join(f"  {k} = {v}" for k, v in fields.items())
        chunks.append(f"@{kind}{{{key},\n{body}\n}}\n")
    return "\n".join(chunks)


def main(argv: list[str]) -> int:
    rendered = render(parse(SOURCE.read_text(encoding="utf-8")))
    if "--check" in argv:
        current = TARGET.read_text(encoding="utf-8") if TARGET.is_file() else ""
        if current != rendered:
            print(
                "paper/overleaf/references.bib is stale: run python3 scripts/paper_refs_to_bib.py",
                file=sys.stderr,
            )
            return 1
        return 0
    TARGET.write_text(rendered, encoding="utf-8")
    print(f"wrote {TARGET.relative_to(ROOT)}: {rendered.count(chr(10) + '@')} entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
