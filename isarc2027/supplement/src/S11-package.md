# S11 The reproducibility package

The anonymous package for the review is the export of the repository at the evidence-freeze tag. This section is generated from the copy of that export kept in the store (`<store>/lane-a/evidence-freeze/`: the package, its `MANIFEST.anon.json`, `SHA256SUMS`, `README.md` and `tests/NEEDS_CAMERA_READY_DATA.txt`, the export's report and bundle-test results), each file pinned by its sha256 in the renderer. The supplement itself is not part of the package; it is provided separately.

**What the package holds.** `analysis/export_anon.py` takes the files of the tagged commit that the allow-list (`analysis/anon_allowlist.txt`) keeps, reading each from git's object store, adds the registration files the allow-list names from the store under `registration/`, applies the replacement table to every text file and every path, and writes the files with a `README.md`, `MANIFEST.anon.json`, `SHA256SUMS` and `tests/NEEDS_CAMERA_READY_DATA.txt`. The exporter, its allow-list and the table hold the original strings and are not in the package.

{{generated:package-contents}}

**How the files relate to the original bytes.** `MANIFEST.anon.json` gives, for each file, `sha256` (the bytes in the package), `source_sha256` (the original bytes) and `table_hits` (how many replacements each rule of the table made in it); `SHA256SUMS` lists the bytes in the package (`sha256sum -c SHA256SUMS`). The table replaces identifying strings with placeholders; the rules that occur in the package are these (the strings themselves are not given):

{{generated:package-rules}}

A sha256 written inside a file (a data manifest, a registration document, this supplement) is of the original bytes, so it does not match a rewritten file in the package; the way back is the original file, whose sha256 is the `source_sha256` beside it.

**Registration files rewritten by the table (U152).** Inside the files of the deferred set (the WP17 registration files and a constraint file) the replacement table rewrote the system's name, the old repository's name and the store and data paths; in the other registration files from the store it rewrote strings of the same kinds (also other storage paths, the new repository's name and the names of a shared drive and a shared folder). So these files' bytes in the package differ from their original sha256: for a registered file that is the sha256 the registration's `SHA256SUMS` records (shipped verbatim as `registration/SHA256SUMS`), and for every file it is the `source_sha256` of `MANIFEST.anon.json`, so after the review each file can be checked against its original. The files and the rules that rewrote them (rule ids only, never the strings), generated from `MANIFEST.anon.json` (the files with replacements; the deferred set is the one the exporter names), first the files held back until the freeze, then every other registration file whose bytes differ:

{{generated:package-registration}}

**Rerunning.** The bundle README gives the environment:

{{quote:anon_readme:19}}

The analysis code (`analysis/`) reads the per-run summary rows under `data/`, and `uv run pytest` runs the shipped tests on them; every test not listed in `tests/NEEDS_CAMERA_READY_DATA.txt` passes on the package (README, "Tests").

{{generated:package-make-all}}

**Bundle tests.** The export ran the tests on two copies under a sandbox that hides the store, the package and the same files with the original bytes, so the only difference is the table; every failure of the package is filed in one category:

{{generated:package-tests}}

**Known limit (R369).** The nodes listed in `KNOWN-LIMIT-R369.txt` are labelled missing-input, but in the package they first hit a stale pin of a rewritten file; in a copy with the original bytes each fails on a real missing input, so no failure caused by the replacement hides under that label.

{{generated:package-known-limit}}
