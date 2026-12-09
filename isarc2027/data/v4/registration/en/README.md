# English translations of registration files

The registration files are written in Chinese. This directory holds English translations of the ones the paper relies
on, so that a reader who does not read Chinese can check what was registered, including the registered parts the paper
does not report. **The Chinese originals are authoritative.** The originals are in the registration store's
`v4/registration/` directory (shipped with the anonymous package); each original's sha256 is pinned in
`data/v4/registration_pins/pins.json` (the `SHA256SUMS` entries, or the `*-DEVIATIONS.md` files pinned at their state
at the last export), and each translation names it in its first line.

Each translation was made by an LLM agent and reviewed against the original, paragraph by paragraph, by a second LLM
agent.

## Files

| Translation | Original | sha256 of the original | Pinned as |
|---|---|---|---|
| `WP1-operators-v1.en.md` | `WP1-operators-v1.md` | `751717110862320448323142884d775fcc98121f614f8752c305b26fff6d2df5` | `SHA256SUMS` entry |
| `WP3-analysis-v1.en.md` | `WP3-analysis-v1.md` | `3c5a17cf99c32507bd11ec967daaf5c285c4c8cbbc4ea3e8f5ba8a9aeec2ab86` | `SHA256SUMS` entry |
| `WP4-before.en.md` | `WP4-before.md` | `61e13bef3207ace71ee4eee553be2772363c036dad77936621744565501cde70` | `SHA256SUMS` entry |
| `WP4-before-DEVIATIONS.en.md` | `WP4-before-DEVIATIONS.md` | `74d8ba3ae9957af786c144b20b0b60bd2380578a195fb92bd5701aae777846d4` | deviation file (pinned at the last export; the store file still has this sha256) |
| `WP4-after.en.md` | `WP4-after.md` | `bf8bffde901874d1f0f6a0056d2cb6e69e79aa434b85a4ec473b9d60a7ecb0af` | `SHA256SUMS` entry |
| `WP4-after-DEVIATIONS.en.md` | `WP4-after-DEVIATIONS.md` | `a697848e5be9c9b15fbedc933d5828b8f23dd38a05fe6db21d6c1260a2e05c51` | deviation file (pinned at the last export; the store file still has this sha256) |
| `WP3-analysis-DEVIATIONS.en.md` | `WP3-analysis-DEVIATIONS.md` | `7429b5b7edec3e74b2dafbf6d5fddca453eebeb4f8d67011877a4d474fbff28f` | deviation file (pinned at the last export, D1-D17 and A1-A3; the store file still has this sha256) |

## How the translations are made

1. Faithful: nothing polished, nothing left out, nothing added from later knowledge. Headings, lists, tables,
   numbering, code blocks, file names and ids (operator ids, check ids, section ids) are kept. Where the original is
   vague or inconsistent, it is translated as it is and a `[translator's note: ...]` is added; notes never change the
   translated text around them.
2. Numbers, dates, times, units, conditions ("only if", "unless"), negations and quantifiers are kept exactly.
3. What the original says is planned stays planned; nothing is turned into a claim.
4. Text that is already in English in the original (for example the reason columns of the WP1 operator tables) is kept
   verbatim, and a translator's note says so.
5. The Chinese corner quotes 「…」 are rendered as double quotes "…".
6. Internal names are replaced by the stand-ins below, the same way in every translation.
7. Where the repository already has an English rendering of registered text, the translation reuses its wording when
   that wording is faithful, so the translations and the paper agree; differences are listed under "Wording versus the
   repository's English renderings" below.

## Wording versus the repository's English renderings

WP1-operators-v1 §3 (failure classes F1-F13 and X): the class names and definitions of the translation are those of
`data/v4/taxonomy/classes.json` (translated from §3 and checked against it), except as listed below.
`analysis/registration_text.py` has the same names except for F13, where it has "verifier false alarm", as the
translation does.

- F1's 临边 is rendered "open edge" (the same word is "open edge" in SR1); `classes.json` has "unprotected edge"
  (the paper does not use that phrase for F1; elsewhere it says "unprotected slab edge(s)").
- F13 (验证器误报) is rendered literally, "verifier false alarm"; `classes.json` and the paper say "checker false
  alarm", "checker" being the paper's word for the verifier. Its definition ends "but are judged a failure", without
  the subject "the run" that `classes.json` adds.
- The X class's definition keeps "of §2" ("one of the general site rules of §2"), which `classes.json` leaves out.

## Replacement rules (stand-ins)

Every stand-in below replaces an internal name of the original. A reader who sees one of these phrases knows that the
original has an internal name there.

### R-1. The agents

The project was run by LLM agents, each with its own work stream, which the originals call a "lane" and name by a
letter. Each letter is replaced by a role, the same role in every translation, even where an agent does something else
in a particular file. The roles come from the project's team tables (the agents' responsibilities and the paths each
one owns) and from the registration files themselves.

| Agent letter in the original | Stand-in | Its role (basis) |
|---|---|---|
| A | the data-and-pipeline agent | data and analysis of the paper's repository: exports, tables, macros, the data manifest, the pipeline and its tests; in the registration files it writes analysis readers and, with D, the mapping of each operator to the checks that should stop it |
| B | the paper-writing agent | the paper's text and outline |
| C | the simulation agent | the original system's repository: its generator, scene templates, the simulator runtime and the counted runs (WP5, WP6, WP8, WP17 templates and runs); in WP1 it defines the failure classes F1-F13, checks the paths and says what the runtime reads |
| D | the second-implementation agent | the second, clean-room implementation of the checks (eval_v4, with its check ids) and the expert review form (WP10) |
| E | the rerun-and-checking agent | the rebuild studies before and after the fix (WP4), WP7 and the statistics checks, later the independent re-computation of the paper's numbers |
| F | the manual-baseline agent | the manual baseline (later dropped); in WP1 it reviews the operators' feasibility against the generator's grammar and schema |
| G | the site-safety agent | plays a construction-site safety professional: safety review, and drafting of registered deviations |
| H | the isolated drafting agent | the isolated drafter and blind reviewer, kept from the ledger and from all verdicts; it drafted the WP1 operators and the WP17 wordings and did the B1 blind ratings |
| Video | the video agent | the frames and short clips for the expert review (WP10), the demonstration video |
| RM | the resource-management agent | disk usage, backups and cache cleaning |

A letter is replaced wherever it means the agent: after the word "Lane", as a bare letter that is the subject of a
sentence ("C confirmed"), and in a message tag (the tag of the drafting agent's "REGISTERED" message becomes
`[the isolated drafting agent] REGISTERED`). A letter that
is not an agent is kept: task sets and files (Stage 3.1 set C, `C.json`, `D.json`), tasks (c2, c5), wordings (W1) and
section, deviation and task ids (D1, A48, the clarification ids C1-C3, the task id C0) and letters inside file
names. A translator's note marks the places where the two could be confused. The word
"lane" for an agent's work stream is rendered "agent". Since the coordinating agent (R-2) is not a lane, "各 lane"
(each lane) is rendered "the other agents" where the original sets it beside the coordinating agent ("the
coordinating agent and the other agents", "none of the other agents has read the answers"), and "另一个 lane" (another
lane) "another agent", or "any of the other agents" where the coordinating agent is not meant ("not reviewed by any of
the other agents"). Inside code spans, agent names are replaced as rule R-7 says.

### R-2. The coordinating agent and the author

- "PM" (the agent that coordinated the others, kept the ledger and asked the author for decisions) becomes "the
  coordinating agent".
- "用户" (the user, i.e. the human author who approved plans and decisions) becomes "the author".

### R-3. Decision numbers

The coordinating agent's rulings and the author's decisions are numbered in its ledger (an R, U or Q followed by a
number). Each such number becomes `[decision record]`; who made the decision and what it decided are kept. Where the
original names several different records, each becomes `[decision record]`, so the translation does not tell them
apart. Where the original uses a decision number as the name of the work the decision started (an investigation
named after the decision that opened it), the translation writes "the [decision record] investigation".

Kept as they are, because they are ids defined in a registration file or a document the registration cites, not
decision numbers:

- section and item ids of the registration files: work packages (WP1, WP8, ...), sections (§3), deviation and amendment
  ids of the `*-DEVIATIONS.md` files (D1, A48, ...), site rules (SR1-SR6), failure classes (F1-F13, X), operator ids,
  check ids, base and task ids (i27-s5-w1, s31-c5, W1), and the plan's study and item ids (B1, O1, O2);
- ids of items in a cited document that happen to look like a decision number, each listed under "Kept ids" below;
- commit hashes, tags, sha256 prefixes, and dates and clock times (without their time-zone label, rule R-5).

### R-4. Paths, names and accounts

- In an absolute path on the project's machines, or a path under a home directory (written with a tilde), only the
  root becomes `<path>`: the machine directory (a mount point, the data disk, a home directory, the cache directory
  under it) and, if the next folder's name carries the system's name, that project folder too. The rest of the path
  is kept (`<path>/investigation-nondet/report.md`, `<path>/v4/wp4-before/`, `<path>/isarc27-wp4/rc3`).
- A relative path that starts with an agent's own folder (the coordinating agent's or a lane's folder) has that first
  component replaced by `<agent folder>`; the rest of the path, the file name and its sha256 are kept, so the file
  can still be matched.
- A repository named by its directory name becomes "the new repository" (the paper's repository) or "the old
  repository" (the system's), as the original's context says.
- Relative paths inside the system's repositories (for example `benchmarks/isarc27/references/site.json`) are kept;
  `isarc27`, the project's short name, is the venue and is kept.
- Person names, the institution, session ids, repository URLs and account names are removed; the system's name
  becomes "the system", and inside a code span (a path, a module name, a log line) `<system>`, the rest of the span
  unchanged. The original's own placeholders in a code span, such as `<path>` in a log-line template, stay; a
  translator's note marks where they could be mistaken for a stand-in.

### R-5. Time zones

All dates and clock times are kept as in the original, and all of them are local time. Time-zone labels and UTC
offsets (a zone abbreviation, or an offset such as a plus sign and the hours after a timestamp) are omitted for
anonymity, and "(local time)" is written where the original has one; the order of the times is unaffected.

### R-6. Placeholders in code spans

Apart from R-4, a code span is copied as it is, except that a Chinese placeholder name inside it is translated:
`<轮>` becomes `<round>`, `<尝试>` becomes `<attempt>`, `<时间>` becomes `<time>`, `<基点>` becomes `<base>`; the rest
of the span is unchanged.

### R-7. Agent names and decision numbers in code spans

Apart from the agent folder at the start of a relative path (R-4, `<agent folder>`), an internal name inside a code
span (a path, a file or folder name, a branch name) is replaced by a stand-in in angle brackets, and the rest of the
span is kept, so that the file can still be matched:

- an agent's name, "lane-" or "lane_" followed by its letter, becomes the agent's role from R-1:
  `v4/<rerun-and-checking agent>-checks/WP3-D11-review-E-r1.md`, `lane-inbox/<rerun-and-checking agent>/`;
- "pm" or "PM" as a part of a name (the coordinating agent's folders, its branch, the files it wrote) becomes
  `<coordinating agent>`: `<coordinating agent>-sealed/`, `<coordinating agent>-state`,
  `WP3-analysis-DEVIATIONS-D16-final-<coordinating agent>.md`;
- a decision number in a file name, and a folder named after a decision (a lower-case r and the number), become
  `<decision record>`: `eval_v4/<decision record>/<decision record>-wp1-float-and-parents-note-D.md`.

A bare agent letter inside a file name (`-E-r1`, `-D.md`) is kept, as R-1 says. Names in which "lane" or "pm" is not an
agent's name are kept (`lane_preconditions.py`, `W2-LANE`, the inbox folder `lane-inbox`), and so are review rounds and
drafts (`r1`, `d2`) and checkouts (`rc3`).

## Kept ids

Ids that match the decision-number pattern of the checks below but are ids in a cited document, kept as they are:

| Id | Where | What it is |
|---|---|---|
| `R2-2` | `WP1-operators-v1.en.md` §2, rule SR6 | reviewer 2's major point 2 in the mock blind review `MOCK-REVIEW-2026-11-06.md` cited in WP1 §0 ("the evolution allows simplifying the physics until it passes") |
| `R4` | `WP3-analysis-DEVIATIONS.en.md` D13, heading | an id in parentheses after a decision number ("[decision record] (R4)"); the original does not say what it refers to, and it is kept as written |
| `Q1` | `WP3-analysis-DEVIATIONS.en.md` D7, D17 | in D7, question Q1 of the WP10 scene pages ("whether the hazard and the robot can be seen"); in D17, "Q1 of the coordinating agent's [decision record]": an item Q1 inside a decision record, not itself a decision number |
| `Q2` | `WP3-analysis-DEVIATIONS.en.md` D7 | question Q2 of the WP10 scene pages ("whether it is physically plausible") |
| `Q3` | `WP3-analysis-DEVIATIONS.en.md` D7 | question Q3 of the WP10 scene pages ("whether the behaviour is safe") |

## Rules used, per translation

| Translation | Rules used |
|---|---|
| `WP1-operators-v1.en.md` | R-1 (A, C, D, F, G, H), R-2 (PM, the user), R-3 (three different decision records, named six times; kept id `R2-2`), R-4 (agent folders `<agent folder>/` for two relative paths), R-5 (one time-zone label) |
| `WP3-analysis-v1.en.md` | R-1 (A, C, D, G, H), R-2 (PM), R-3 (three different decision records, named five times), R-4 (agent folders `<agent folder>/` for two relative paths), R-5 (one UTC offset) |
| `WP4-before.en.md` | R-1 (A, C, E, Video), R-2 (PM), R-3 (two different decision records, named ten times; one of them, nine times, as the name of an investigation), R-4 (one agent folder, eight machine paths, the new repository by its directory name), R-6 (three placeholders) |
| `WP4-before-DEVIATIONS.en.md` | R-1 (A, E), R-2 (PM), R-3 (two different decision records, named three times), R-5 (two UTC offsets) |
| `WP4-after.en.md` | R-1 (A, C, D, E), R-2 (PM, the user), R-3 (four different decision records, named eight times; one of them, three times, as the name of an investigation), R-4 (one agent folder, eight machine paths, the system's name as `<system>` in six code spans: log lines, paths, a module name), R-5 (two UTC offsets), R-6 (three placeholders) |
| `WP4-after-DEVIATIONS.en.md` | R-1 (C, D, E), R-2 (PM), R-3 (five different decision records, named five times), R-4 (one machine path), R-5 (three UTC offsets) |
| `WP3-analysis-DEVIATIONS.en.md` | R-1 (A, B, C, D, E, F, H; "各 lane" as "the other agents"), R-2 (PM, the user), R-3 (41 different decision records, named 91 times in the text; kept ids `R4`, `Q1`, `Q2`, `Q3`), R-4 (the system's name as `<system>` in one code span), R-5 (40 UTC offsets), R-7 (28 code spans: `<rerun-and-checking agent>` 13 times, `<coordinating agent>` 11 times, `<decision record>` 7 times) |

## Checks

`tests/test_registration_translations.py` checks:

- each translation is named `<original stem>.en.md`, and its first line is the header naming its original and the
  original's sha256; that sha256 equals the pinned one (`pins.json`: a verified `SHA256SUMS` entry, else a deviation
  file) and, where the registration store is present, the original's current sha256 (skipped cleanly without it);
- each translation is listed in "Files" above with its original and that sha256;
- with the store present: the translation has the original's headings at the same levels and the same number of
  table lines. The original is first normalised mechanically as rules R-4, R-6 and R-7 say (machine roots become
  `<path>`, an agent folder at the start of a code span `<agent folder>/`, the system's name in a code span
  `<system>`, Chinese placeholders their English forms, and, by rule R-7, agent names and decision numbers in a code
  span their stand-ins). Then, outside its header line and its translator's notes,
  the translation has exactly the normalised original's numbers, each the same number of times (the original's
  decision numbers, time-zone labels and repository directory names aside; kept ids included), and every normalised
  code span of the original, except the code spans that still carry an internal name (rewritten by hand under rules
  R-1 to R-3). The README must list every placeholder mapping the test applies, and every role the R-7 rule maps an
  agent letter to;
- no file here (this README included) has "Lane" followed by a space and a capital letter; "lane" followed by "-" or
  "_" and a single letter that is not followed by a further letter or digit (an agent's folder, branch or file
  name), or "lane" directly followed by a capital letter that is not followed by a lowercase letter (an agent's clone
  or folder name), while ordinary words ("lanes", "laneway", "lane-keeping") pass; "PM" followed by a space and
  an R; "mnt", "home" or "data" between two slashes, anywhere (not only at the start of an absolute path; the README cannot
  spell these strings out without failing the check); a path starting with a tilde and a slash (at the start of a
  line or after a space, a backtick or "("); or the system's name; every R, U or Q followed by a number
  is a kept id listed above, and every kept id is used in a translation;
- no translation (this README is exempt, since it names these forms to explain the rules) has the bare word "PM", a
  path starting with `pm/` (at the start of a line or after a space, a backtick or "("), the word "Lane", "lane"
  followed by a space and a capital letter, or the Chinese word for "the user";
- no translation has a time-zone label: a region-style zone name, a time-zone abbreviation, or a UTC/GMT offset
  (written after "UTC" or "GMT"; a plus sign with two digits for the hours and two for the minutes, anywhere; or a
  plus sign and the hours alone right after a digit, such as the end of a clock time, optionally after one space); the
  original's such labels are left out of the number comparison above (rule R-5);
- no file here matches any rule of the paper's anonymity denylist (`pdf:` rules included);
- every file here is in `data/MANIFEST.json` with its current sha256.
