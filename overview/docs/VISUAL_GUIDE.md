# SceneLab visual guide

[Home](../README.md) · [How it works](HOW_IT_WORKS.md) · [Case studies](CASES.md) · [Project status](PROJECT_STATUS.md) · [New team guide](NEW_TEAM_GUIDE.md) · [FAQ](FAQ.md)

These three diagrams answer different questions. Start with the project structure to see where things live, follow the pipeline to see how a scene is checked and how the checks are tested, then open the study design to see what was registered in advance, what was added afterwards, and what the paper leaves out.

The interactive versions support theme switching, search, and route tracing. The images below are static light-theme previews, so the essential meaning stays visible without JavaScript.

## Opening the interactive diagrams

The interactive diagrams are not published on a website. They are kept in this private repository, so only people with access to it can open them.

The quickest way is the live preview: the pinned issue [Live preview: current link](https://github.com/s2164908/SceneLab/issues) holds a link that opens all three diagrams in a browser, with nothing to download. The link works while the computer that hosts it is on, and it changes when the preview restarts, so always take it from the issue. Anyone who has the link can open it without signing in, so please do not forward it.

Otherwise, download a diagram. GitHub shows an HTML file as source code, not as a page, so open it like this:

1. Sign in to GitHub and follow one of the "Open the interactive …" links below. It leads to the diagram's file page in this repository.
2. On that page, choose **Download raw file**.
3. Open the downloaded `.html` file in a web browser. Each diagram is a single file and works offline.

To get all three at once, download `interactive-diagrams.zip` from the [latest release](https://github.com/s2164908/SceneLab/releases/latest), unzip it, and open `index.html`.

## 1. How the project is organised

Three private repositories and four disks. Run evidence lands on the cold disk. The paper repository imports it, records a SHA-256 for every file, and computes every table and number in one step, `make_all`, which writes them into the paper and the supplement.

![Project structure. The Unity runtime writes run evidence to the cold disk. The paper repository's import step copies that evidence and earlier runs into data/, whose manifest records a SHA-256 for each file. make_all reads data/ and writes the paper's numbers and the supplement's tables.](diagrams/previews/project-structure.svg)

[Open the interactive project structure](diagrams/project-structure.html)

## 2. From specification to a verdict

An LLM edits only a typed scene specification. Pre-engine checks test it before anything is built; rule-based code builds and runs the scene and records evidence; and the checker recomputes the verdict from that evidence. Above the loop, three tests of the checker answer the paper's three research questions: seeded faults, a census of generated scenes, and rebuilds.

![Verification pipeline. Task wording goes to an LLM (goal compiler, planner, repair), which edits a typed scene specification. Pre-engine checks reject it or pass it to the builder and executor, which run it in Unity and record engine evidence. The checker recomputes the verdict; failed checks go back to the LLM for repair, and a passing scene is accepted. Above the loop, seeded faults feed RQ1, the census feeds RQ2, and rebuilds feed RQ3.](diagrams/previews/verification-pipeline.svg)

[Open the interactive verification pipeline](diagrams/verification-pipeline.html)

## 3. How the study is set up

One question splits into three research questions, each with the parts of the study that answer it. A fourth branch shows what was registered in advance. A fifth names the registered analyses that the paper does not report, so they are not assumed.

![Study design. The question "Can a passing scene be trusted?" branches into registration (files, operators and checks, outcomes and tests, deviation records), RQ1 seeded faults (failure classes, operators, parents and seeds, matched detection, equivalent mutants), RQ2 observed faults (census, off-carriageway starts, table sizes, specification gap, author check), RQ3 rebuild stability (rebuilds, object-order fix, cause traced in one scene), and analyses registered but not reported here (added checks, speed and timing sweep, threshold sensitivity, repair audit, human review).](diagrams/previews/study-design.svg)

[Open the interactive study design](diagrams/study-design.html)

## Reading the evidence boundary

The diagrams follow the paper draft of 26 November 2026 and state results in words, without counts. All results come from one system and simulation only, and are descriptive. The split of matched detections by layer and the census were added after the registered analyses.

The diagrams do not claim that:

- a scene that passes the checker is correct;
- a verdict that survives rebuilds is correct;
- the results transfer to real robots or sites; or
- several agents are better than one.

Read [Project status](PROJECT_STATUS.md) and the [FAQ](FAQ.md) before quoting a result.

## Case studies

The diagrams show the design. The [case studies](CASES.md) follow three single runs from the task wording to the verdict, each with a recorded or replayed frame, and describe two further situations in general terms.

## Project history

The Stage 1 to Stage 3 diagrams (the earlier system map, evidence loop, and retired Stage 3 design) are kept in the [project history](history/VISUAL_GUIDE.md).
