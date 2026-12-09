# Workable Experimental Proposal for a Multi-Agent Automated Unity Scene-Generation System

## Deliverable

The complete proposal is available as a Markdown file:

**[Download the full `.md` proposal](sandbox:/mnt/data/SceneLab_Multi_Agent_Unity_Proposal.md)**

The document contains the requested executive summary, goals and measurable success criteria, Mermaid architecture and timeline diagrams, agent definitions and typed message schemas, interaction protocols, Unity/n8n/model/search integration, multimodal vision loops, automated evaluation, logging and provenance, sandboxing and robustness controls, compute/deployment alternatives, MVP plan, resource estimates, sample prompts, JSON examples, and an ablation experiment.

## Core architectural recommendation

The proposal's central recommendation is **not to extend the existing sequential workflow by simply adding more n8n nodes**. Instead, it proposes a three-layer system:

```text
n8n control plane
        ↓
persistent asynchronous agent/search orchestrator
        ↓
disposable Unity execution/render/test workers
        ↑
 compiler + tests + telemetry + renders
        └──────── feedback into reasoning
```

The crucial architectural object becomes a **candidate graph**, rather than a fixed pipeline. Each candidate Unity scene is treated as an experiment with a parent, mutations, execution results, critic reports and scores. Several candidates can be generated and executed concurrently. Failed candidates can spawn debugging branches; valid candidates can spawn lighting, geometry, physics or asset refinements; promising candidates compete in tournaments; and the best candidate can be replicated before acceptance.

That design is a direct synthesis of the uploaded papers. Co-Scientist uses asynchronous specialized agents for generation, reflection, ranking, evolution and meta-review, with tournament results fed back into further generation; its ablations specifically support external-search-assisted reflection, debate-based ranking and iterative evolution. fileciteturn0file0 Robin goes a step further by feeding empirical experimental results into the next hypothesis cycle and by aggregating multiple independent analysis trajectories into a consensus. fileciteturn0file1 The AI Scientist replaces sequential experimentation with parallel agentic tree search and explicitly distinguishes debugging, refinement, replication and aggregation nodes; importantly for this project, it also sends generated visualizations to a VLM and uses the visual critique to influence subsequent experimental nodes. fileciteturn0file2

For Unity specifically, UniGen provides the most useful implementation baseline: natural language becomes a structured blueprint, then C# runtime scripts, then Editor automation constructs the scene, followed by debugging. Its reported prototype evaluations achieved functional completeness of 100%, 93.8% and 89.5% on three test games while substantially reducing manual development effort, but the architecture remains predominantly Planning → Generation → Automation → Debugging. fileciteturn0file3 The public implementation confirms this four-agent structure and exposes a Python pipeline that generates Unity Editor helpers, runtime scripts and scene-construction logic. fileciteturn3file0

The proposal therefore treats **UniGen as the sequential baseline**, rather than as the final architecture.

## Proposed experimental system

The proposed prototype is named **SceneLab** in the document. For the first experiment, its agents are deliberately specialized rather than having many generic LLM personas:

| Role | Main responsibility |
|---|---|
| Supervisor / Goal Compiler | Convert the user's prompt into hard constraints, soft preferences, uncertainties and tests |
| Search & Evidence Agent | Resolve concrete Unity/API/asset questions from authoritative sources |
| Scene Planner | Maintain and mutate a typed `SceneSpec` |
| Unity Implementation Agent | Generate bounded C#/Editor patches |
| Unity Executor | Non-LLM process that compiles, tests, simulates and renders |
| Functional Critic | Inspect logs, hierarchy, tests, telemetry and physics |
| Vision Critic | Judge standardized rendered evidence against the prompt |
| Evolution Agent | Form a testable hypothesis for the next modification |
| Ranker / Arbiter | Compare valid candidates using metrics plus pairwise visual judgement |
| Meta-review / Stop Agent | Detect stalled search, redirect effort, stop, or invoke a human gate |

The most important distinction is that the **Unity Executor is not an LLM**. The model proposes a change; Unity determines what actually happened. The returned evidence then becomes part of the next reasoning state.

For example:

```text
Prompt
  ↓
GoalSpec
  ↓
┌──────── Candidate A ────────┐
├──────── Candidate B ────────┤
└──────── Candidate C ────────┘
       ↓       ↓       ↓
     Unity workers execute
       ↓       ↓       ↓
compile logs + PlayMode tests
robot trajectories + collisions
RGB/HDR/depth/object-ID renders
       ↓
functional + visual critics
       ↓
pairwise tournament / arbitration
       ↓
┌──── lighting mutation
├──── geometry mutation
└──── debugging mutation
       ↓
          Unity again
```

This produces the requested non-sequential behaviour: results feed back into reasoning, critics intervene during generation rather than only at the end, agents communicate around specific disagreements, external search is invoked when evidence is missing, and several alternatives can be explored concurrently.

The proposal deliberately recommends using **n8n as the outer control plane rather than the inner cognitive loop**. n8n can receive the prompt, create a run, enforce budgets, call SceneLab, wait for callbacks, request human approval when necessary and distribute final artifacts. Its queue-mode architecture is designed around a main instance, Redis and workers, which makes it appropriate for scaling this outer operational layer. citeturn14search4turn2search1 The rapidly changing candidate graph itself is better represented in an asynchronous Python state service with persistent typed state.

## Unity implementation direction

For a greenfield experiment, the proposal uses **Unity 6.3 LTS** as the default pinned editor while retaining Unity version as a configuration parameter; Unity identifies 6.3 as an LTS release with its corresponding long-term support window. citeturn1search0turn1search2

The MVP starts with **URP**, not HDRP, because the initial research question is whether feedback-driven agent search works. HDRP becomes a promoted high-fidelity rendering tier after the agent loop is reliable.

The language model does **not** directly manipulate `.unity` YAML. Instead:

```text
Natural language
      ↓
   GoalSpec
      ↓
   SceneSpec JSON
      ↓
deterministic C# SceneBuilder
      ↓
Unity scene / prefabs / materials
```

The supplied UniGen implementation already demonstrates why this is practical: its pipeline creates Editor-side utility scripts and structured blueprints instead of requiring manual scene binding. fileciteturn4file0 SceneLab tightens that idea by making the blueprint schema authoritative and using generated C# only within controlled extension points.

Unity workers run from the command line using batch execution and a custom `-executeMethod` entry point; Unity documents these command-line mechanisms for automated Editor execution. citeturn6search9 Automated EditMode/PlayMode validation is built around the Unity Test Framework, which supports command-line test execution. citeturn15search7turn15search11 Programmatic render evidence can be produced through Unity camera/render-target and screenshot facilities, with Recorder used where image sequences or video are helpful. citeturn15search0turn15search4turn15search14

For the initial pipe environment, the document recommends **deterministic procedural geometry**, rather than asking a generative 3D model to invent a pipe. A centreline is sampled and circular rings are swept along it to construct the mesh. The agent changes parameters such as radius, curvature, wall material, segment count and lighting strategy rather than hallucinating arbitrary geometry.

Similarly, the first robot should be a simple differential-drive/inspection-robot prefab with deterministic waypoint control. ROS is deferred until the agent loop works. A later robotics stage can use Unity Technologies' open-source ROS-TCP-Connector and URDF-Importer for ROS communication and robot-model import. citeturn6search0turn6search2

## Experimental design and acceptance criterion

The proposed first benchmark is deliberately centered on the user's example:

> Create a 20 m industrial pipe containing a mobile inspection robot. The pipe interior is dark and metallic, primarily illuminated by weak robot-mounted lighting. The far opening leads to a bright outdoor maintenance environment, with daylight spilling into the last section. The robot must autonomously reach the exit without hitting the wall. Generate chase, interior-fixed and exterior-fixed views.

The scene is then evaluated with both **objective tests** and **multimodal judgement**.

Hard gates include successful compilation, no missing scripts, required GameObjects/components, successful PlayMode tests, the robot reaching its destination, no wall penetration and no unhandled exceptions. A visually attractive scene cannot compensate for a physics failure.

Soft metrics include prompt adherence, interior/exterior luminance contrast, daylight spill near the opening, robot visibility, composition, material plausibility, physical stability and rendering performance.

Most importantly, the proposal specifies an ablation study:

| Configuration | Added mechanism |
|---|---|
| A | Sequential UniGen-like baseline |
| B | + Unity execution results fed back into reasoning |
| C | + multimodal render critique |
| D | + parallel candidate branching and tournament selection |
| E | + targeted external search |
| F | + multiple critic trajectories and meta-review consensus |

This structure makes it possible to answer the scientifically interesting question: **does non-sequential agentic interaction actually increase autonomous Unity-scene success, or merely consume more inference tokens?**

The AI Scientist reports improvement from deeper test-time experimental search, while Co-Scientist reports progressive hypothesis improvement through iterative feedback and tournament evolution; these make test-time-compute scaling an especially relevant quantity to measure here rather than assuming that more agents are automatically better. fileciteturn0file2 fileciteturn0file0

The downloadable proposal therefore recommends reporting **quality per unit of compute**, along with autonomous completion rate, first-pass success, number of debug/refinement cycles, Unity worker minutes, model cost, human interventions and parent-to-child score improvements.

## Build recommendation

The most defensible first implementation is:

**Unity 6.3 LTS + URP + typed `SceneSpec` + deterministic Unity Editor automation + Unity Test Framework + scripted render/telemetry capture + Python/FastAPI asynchronous candidate graph + PostgreSQL + Redis + MinIO/S3 + n8n as the external control plane + provider-neutral LLM/VLM routing.**

The open-source AI Scientist v2 implementation is particularly useful as a coding reference for the candidate-search layer: its repository exposes configurable parallel workers, tree-search budgets and debugging depth, and it explicitly warns that autonomous model-written code should be run inside a controlled sandbox. fileciteturn6file0 The public Robin repository is also available as an implementation reference for experiment-feedback-oriented multi-agent scientific workflows. fileciteturn7file0

The proposal makes the **six-week MVP milestone** very specific: SceneLab is successful when it can deliberately receive a robot-in-pipe scene containing a seeded geometry, lighting or physics defect, observe that defect through actual Unity execution/render evidence, produce a structured critique, autonomously modify the scene, rerun Unity, and demonstrate a measurable improvement without manual scene editing.

**[Download `SceneLab_Multi_Agent_Unity_Proposal.md`](sandbox:/mnt/data/SceneLab_Multi_Agent_Unity_Proposal.md)**