# S0 How to read this supplement

This supplement holds what the paper points to ("supplement" in the text, a table note or a caption), the text moved out of the paper, the human review (WP10) in full, the full Table 3, an index of every registration document and deviation entry, and an index of the repository tables. It is generated from Markdown sources by a small renderer: every number below comes from the paper's generated macros, from the generated results file `data/derived/review_v1.json` or from a generated repository table embedded verbatim; no number was typed by hand. The same source gives this document and its Markdown copy in the anonymous package.

## Where the paper's pointers land

| The paper | This supplement |
|---|---|
| System, physics and robots: the parameter table; robot, humanoid and pedestrian parameters | S14.1, S14.2 |
| Testbed, Table 1: the literature sources marked [L] and the thresholds not in Table 1 | S14.3 |
| Verification: the coverage matrix of failure classes and checks | S15 |
| Verification, Table 2: Wilson intervals, rows by failure class and placement, templates with a known error | S16 |
| Verification, human review: question wording, exclusion rules, the registered coding scheme (not used, WP10-expert-DEVIATIONS D8), page order, limitations L14–L16 (L13 as registered, with no object under D8), the deviation on display models and rings | S2.1, S8 |
| Verification: deviations; exposures | S8; S17 |
| Results, RQ2: Table 3 before and after adjudication (no page was adjudicated, so the after-adjudication version differs only by how the runs not adjudicated are treated, WP3-analysis-DEVIATIONS D16) | S3 |
| Results, RQ2: the human review: who agreed, withdrew and submitted, why nothing of the response is reported (WP10-expert-DEVIATIONS D8), and the sampling totals | S2.2 |
| Results, RQ2: site cells of the locked re-run | S1.3 |
| Results, RQ2: the site rules the verifier does not check; the offline reachability cross-check | S18.1, S18.2 |
| Results, RQ2: the supplementary rule for non-physical failures; the WP5 templates | S18.3, S18.4 |
| Results, RQ2: the pilot's conditions and counts; the human check of the visual gate; Table 4 (WP16) | S19.1, S19.2, S19.3 |
| Results, RQ3: the second registered prediction of WP8-v2; per-setting intervals, mud and SAFE gaps; control-episode grades; braking calibration | S5, S20.1, S20.2, S20.3 |
| Results, RQ3: WP5 sensitivity grades | S20.4 |
| Threats: the slab-edge stop distances of the three groups | S1.4 |

S4 (Table F), S6 (the WP8 scoring version), S7 (the eval_v4 v1.3 errata) and S9 (the repository tables) complete the record. S10 (WP17) and S11 (the package) were written after the evidence freeze: S10 from the WP17 registration files and the constraint sheets' digests, S11 from the anonymous export at the evidence-freeze tag.

## Digests, placeholders and languages

- Every sha256 value in the paper and in this supplement refers to the original bytes of the file it names. In the anonymous package identifying strings were replaced, so a file there need not match a digest given here; the package's own integrity is its `SHA256SUMS` and `MANIFEST.anon.json`, which give each file's digest in the package next to the original's.
- The placeholders are the package's: `AnonSys` for the system; `<old-repo>` and `<new-repo>` for its two repositories; `<store>`, `<data>`, `<home>`, `<projects>`, `<cache>`, `<config>`, `<tmp>` and `<drive>` for storage locations; `<tz>` for a time zone name; `<user>` for an account id; `<removed>` for anything else. Where a repository table names a path, the path appears with these placeholders.
- The registration documents, their DEVIATIONS files and many code comments are written in Chinese and are kept verbatim; this supplement cites them by file name, section (§) and entry id (D13, D4 item 5, ...) and quotes them only where it says so.
- A value that comes with the WP10 import is shown as a bracketed mark "12/01" until then (a table as "12/01: table" and its name); the build report lists every such mark. The import was registered for 12/01; since the form was closed early, it runs once the PM has appended WP10-expert-DEVIATIONS D10 (D9). It brings only the four counts of D8 (reviewers who agreed and withdrew, submissions in time and late), the moment by which the form was closed (D9) and the sampling totals with the post-adjudication version of Table 3 that rests on them; nothing of the review's response is reported (D8).
- The review is called human review and its participants reviewers (WP10-expert-DEVIATIONS D7, user U140); registration file names (WP10-expert-v1, WP10-expert-DEVIATIONS) and macro names keep the earlier word. Quoted text keeps its own words.

## Who read what before writing

- Before the evidence freeze, Lane A, which wrote this supplement, knew the deferred file `eval_v4/constraints/SOURCES.md` only through the one line that erratum E1 of Lane D's errata quotes (`errata-v1.3-D.md`, sha256 7d805ef4…; PM R357); that line is about hook runs without an evidence launch, not a WP17 wording. The WP17 registration files were not opened for this supplement before the freeze either. After the freeze (PM R370) `SOURCES.md` and the constraint sheets' `SHA256SUMS` were opened for it as they stand at the evidence-freeze tag, and the WP17 registration files from the registration store (S7, S10); of the constraint sheets only names and digests are used. Lane A itself had read WP17-wordings-DEVIATIONS before the freeze, for its WP17 analysis (the code of tables T and W; table T's notes pin the file through D3, table W's through D4).
- WP3-analysis-DEVIATIONS D13–D15 and WP10-expert-DEVIATIONS D5–D7 were written before any WP10 answer existed (their headings say so); D13 and D15 were written after the pre-adjudication Table 3 (D15 also Table 2) had been seen. WP10-expert-DEVIATIONS D8 and WP3-analysis-DEVIATIONS D16 were appended after the response came in; their headings record that their rules were set before the PM or any lane read it, that the PM read it before they were appended, and that no lane has read it.
- There is no coding of the free text (WP10-expert-DEVIATIONS D8 item 2), so Lane D codes nothing. Lane D did not read the composition of the pages sent to the reviewers until the PM lifted that restriction, explicitly, after WP10-expert-DEVIATIONS D10 was appended (2026-11-23; D9 item 5 and D10; WP3-analysis-DEVIATIONS D16 with D17, the file through D17: sha256 7429b5b7…). The source of this supplement holds no count of the sampled pages by kind or source, and those counts reach S2.2 and S3.2 only through macros that have values after the WP10 import.
