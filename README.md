<h1 align="center">SceneLab</h1>

<p align="center"><b>A language model writes a robot-simulation scene. Unity builds and runs it. A checker decides from the engine's own evidence.<br/>Then we test how far that checker can be trusted.</b></p>

<p align="center">
  <a href="https://s2164908.github.io/SceneLab/"><img src="https://img.shields.io/badge/interactive_diagrams-open-0891b2?style=flat-square" alt="Interactive diagrams"/></a>
  <img src="https://img.shields.io/badge/Python-3.12-3776ab?style=flat-square" alt="Python 3.12"/>
  <img src="https://img.shields.io/badge/Unity-6000.3-222222?style=flat-square" alt="Unity 6000.3"/>
  <img src="https://img.shields.io/badge/status-research_prototype,_concluded_2026--12-6b7280?style=flat-square" alt="Research prototype, concluded December 2026"/>
</p>

<p align="center"><img src="overview/docs/assets/cases/case-e-featherweight.jpg" width="880" alt="A generated construction-site scene: an excavator behind a fence, a worker on the haul road, a pickup, a dump truck, barriers and a cone."/></p>

## Generated scenes

<table>
<tr>
<td width="50%"><img src="showcase/assets/generated-scenes.gif" alt="Animated tour of generated scenes: a robot in a pipe, an apartment and a yard"/></td>
<td width="50%"><img src="overview/docs/assets/cases/case-c-laydown.jpg" alt="A Jackal robot with a gripper next to a laydown table holding a red canister"/></td>
</tr>
<tr>
<td align="center">Stage 1–2: pipe, apartment and yard runs</td>
<td align="center">Stage 3.1: manipulation on a construction site</td>
</tr>
<tr>
<td><img src="isarc2027/data/figures/fig2/i27-s5-w1-2-11.88.png" alt="A worker in a hard hat next to an excavation pit, with a tower crane behind"/></td>
<td><img src="overview/docs/history/assets/scene-gallery.jpg" alt="Three early scenes side by side: pipe, apartment, yard"/></td>
</tr>
<tr>
<td align="center">Site tasks: humanoid workers near hazards</td>
<td align="center">Early benchmark scenes, one camera each</td>
</tr>
</table>

## How it works, in six interactive diagrams

Click a picture to open the interactive version: search, focus, trace a route, switch theme.

<table>
<tr>
<td width="50%" align="center"><a href="https://s2164908.github.io/SceneLab/diagrams/system-architecture.html"><img src="showcase/previews/system-architecture.png" alt="System architecture"/></a><br/><b>System architecture</b></td>
<td width="50%" align="center"><a href="https://s2164908.github.io/SceneLab/diagrams/run-loop.html"><img src="showcase/previews/run-loop.png" alt="One run, from a prompt to an accepted scene"/></a><br/><b>One run: prompt → accepted scene</b></td>
</tr>
<tr>
<td align="center"><a href="https://s2164908.github.io/SceneLab/overview/diagrams/verification-pipeline.html"><img src="overview/docs/diagrams/previews/verification-pipeline.svg" alt="Verification pipeline and the three tests of the checker"/></a><br/><b>Checking a scene, and testing the checker</b></td>
<td align="center"><a href="https://s2164908.github.io/SceneLab/overview/diagrams/study-design.html"><img src="overview/docs/diagrams/previews/study-design.svg" alt="Study design"/></a><br/><b>Study design (ISARC 2027)</b></td>
</tr>
<tr>
<td align="center"><a href="https://s2164908.github.io/SceneLab/diagrams/project-timeline.html"><img src="showcase/previews/project-timeline.png" alt="Project timeline"/></a><br/><b>Timeline, October–December 2026</b></td>
<td align="center"><a href="https://s2164908.github.io/SceneLab/diagrams/repo-map.html"><img src="showcase/previews/repo-map.png" alt="Repository map"/></a><br/><b>What is where in this repository</b></td>
</tr>
</table>

## What the checker sees

<p align="center"><img src="artifacts/s3b30-capture-rest-r1/figures/yard_ref_triplets_t10_t20.png" width="760" alt="Three cameras, each shown as colour, grayscale and per-object segmentation"/></p>
<p align="center"><sub>Each run records engine evidence (positions, contacts, frames). The verdict is recomputed from it, never from the model's own report.</sub></p>

## What the study found

| | Question | Finding |
|---|---|---|
| **RQ1** | Seeded faults: what does the checker catch? | Most faults are stopped before the engine runs. Faults that reach the engine fail, but often through a check that does not target them. |
| **RQ2** | Faults in generated scenes: why did some pass? | Vehicles started off the carriageway and 8 cm "tables" passed: the checker has no predicate for either. |
| **RQ3** | Rebuilds: does the verdict stay the same? | Not always, until a fix wrote the scene's objects in a fixed order. After it, no verdict changed on the tested machine and runtime. |

<sub>Simulation only; one system, one generation model, a small task set. Details: [overview](overview/README.md) · [paper project](isarc2027/README.md).</sub>

## Repository

| Path | What it holds | Start with |
|---|---|---|
| `/` | The prototype: Python service, LLM agents, Unity builders and runtime, tests, recorded run artifacts | [docs/PROTOTYPE.md](docs/PROTOTYPE.md) |
| [`isarc2027/`](isarc2027/) | The verification study: analysis, data with a SHA-256 manifest, independent checker, paper in one `main.tex` | [isarc2027/README.md](isarc2027/README.md) |
| [`overview/`](overview/) | The plain-language explainer and the diagram sources | [overview/README.md](overview/README.md) |

```bash
git clone https://github.com/s2164908/SceneLab.git && cd SceneLab
uv sync --frozen && uv run --frozen pytest tests -q     # prototype tests: no Unity, database server or model key needed
cd isarc2027 && uv sync --frozen && uv run --frozen pytest -q
```

<sub>Published 2026-12-09 from the project's three working repositories with a fresh history. Personal and machine identifiers were replaced for publication; [`REDACTIONS.tsv`](REDACTIONS.tsv) lists every changed file. Third-party assets keep their own licences ([attribution](docs/stage3/assets/ATTRIBUTION.md)).</sub>
