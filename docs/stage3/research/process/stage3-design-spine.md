# Workflow script: stage3-design-spine (run wf_0203017b-49b)

Original location: `~/.claude/projects/-Users-user-Desktop-Stage-3-Plan/23ec46f3-b9a4-4b69-baa7-7a6e755b2b91/workflows/scripts/stage3-design-spine-wf_0203017b-49b.js`. It uses scratchpad paths under /private/tmp; see ../RECOVERY.md for how to finish its last steps from the durable copies if /tmp is gone.

```js
export const meta = {
  name: 'stage3-design-spine',
  description: 'Gap-fill + digest research notes, draft 4 independent Stage 3 plans, judge them, synthesize one design spine, adversarially review and revise it',
  phases: [
    { title: 'Gaps & digests', detail: 'completeness critic + gap fillers; per-note digests' },
    { title: 'Draft', detail: '4 independent Stage 3 plan spines from different angles' },
    { title: 'Judge', detail: '3 lens judges score all drafts and pick grafts' },
    { title: 'Synthesize', detail: 'one definitive design spine' },
    { title: 'Review', detail: '3 adversarial reviewers on the spine' },
    { title: 'Revise', detail: 'apply review findings to produce spine v2' },
  ],
}

const SP = '/private/tmp/claude-501/-Users-user-Desktop-Stage-3-Plan/23ec46f3-b9a4-4b69-baa7-7a6e755b2b91/scratchpad'
const SRC = SP + '/sources'
const NOTES = SP + '/notes'
const DIG = SP + '/notes/digest'
const DES = SP + '/design'

const CONTEXT = `
PROJECT CONTEXT (read carefully).
SceneLab is a research prototype that builds, executes, critiques, branches and repairs Unity 6.3 LTS (URP) scenes from a prompt: n8n -> FastAPI/PostgreSQL run graph -> Redis -> disposable Unity workspaces; a typed SceneSpec drives a deterministic C# builder; real compiler/test/telemetry/render evidence drives independent critics, evolution and a pairwise-ranked tournament; winners are replayed on 3 seeds and exported as verifiable bundles. All model roles run DeepSeek V4 Flash. One Windows 11 worker (RTX 3060 Laptop 6 GB, 16 GB RAM, Unity Personal, one seat); editor job 150 s cold / 70 s warm; per-run caps 12 candidates, 60 min wall, US$10, 45 worker-min. One benchmark family so far (robot in a 20 m pipe). Ablation ladder A-F (A = UniGen-like sequential chain without execution feedback ... F = +3 vision trajectories + meta-review). Stage 1 closed 07 Oct 2026; Stage 2 = workstreams WS1-WS6 with exit gates X1 (visual gate V frozen with two human raters), X2 (accepted real repair bundle), X3 (cited retrieval in a real E/F run), X4 (run-ownership lease), X5 (independent clean-clone replay), X6 (reviewed PR + CI). The 24-run engineering A/B is done (A repaired 0/6 hard failures vs B 6/6; first-pass 6/12 both). Known confound DEC-9: evolution prompt leaked seeded-defect target constants.

THE USER'S TASK: "assume Stage 2 of SceneLab is implemented, make a Stage 3 plan to answer our research questions and achieve a conference-letter level report." The research questions are in ${SRC}/BRIEF.md (verbatim). In short: (Q1) learn inspirations from three 2026 Nature papers (The AI Scientist; Co-Scientist; Robin) and think how to use multiple agents to add scenes, objects and their properties; (Q2) compare organizing agents hierarchically to control different objects vs by function (scene generation, object placement, motion, physics); (Q3) agents that search the Unity Asset Store for suitable models and learn from templates or existing open-source projects; design agent roles based on how Unity actually works; (Q4) the fundamental question: why multi-agent, i.e. why a single agent is insufficient - identify single-agent failure modes, frame them like ablation tests of the multi-agent components, and build the case for each element borrowed from the Nature papers (e.g. why interactive refinement: lighting location and spatial relations can be specified, but only when things move can we check whether shadows still make sense or whether there are collisions in complex setups); (Q5) use SceneLab to test a couple of environments with humanoid or wheeled robots in indoor rooms or outdoor environments, using assets available online for inspiration; (Q6) reach a conference-letter level report.

TODAY is 2026-10-15. The Stage 2 sprint is planned to end 23 Oct 2026. Do NOT modify any repository; the deliverable is a plan.

FINAL DELIVERABLE STRUCTURE (the design spine you help produce will later be expanded into these markdown files in the user's folder):
  README.md (index + one-page executive summary + key decisions)
  01_research_framing.md (RQs, thesis, contributions, hypotheses with nulls, claim->evidence map, scope, Stage 2 entry preconditions)
  02_inspirations_nature_papers.md (mechanism-by-mechanism transfer from AI Scientist, Co-Scientist, Robin; UniGen and prior-work positioning; what not to copy)
  03_agent_architecture.md (Unity-grounded multi-agent design: hierarchical vs functional vs hybrid; role catalogue; SceneSpec v2 and patch protocol; invalidation/event protocol; supervisor; information policy; asset/template scouts and admission workflow; interactive refinement loop; organisation variants used as experimental conditions)
  04_single_agent_failure_modes_and_ablations.md (failure taxonomy; the "why multi-agent" argument; cell design; fairness controls; worked example: shadows and collisions under motion)
  05_environments_assets_and_benchmarks.md (families, robots, asset bundles and licences, prompts, seeded-defect library, gates and metrics per family, capture profiles, dynamic-consistency metric definitions)
  06_evaluation_protocol.md (matrix sizing, equal-budget definitions, statistics, preregistration, judge validation and human rating, reporting, reproducibility, threats to validity)
  07_work_plan_timeline_and_risks.md (workstreams, week-by-week plan with gates, compute/time/cost budget, staffing, decisions needed, risk register, fallback/kill criteria, definition of done)
  08_paper_plan.md (venue, title options, abstract draft, figures/tables, section outline with claim->evidence, result-pattern -> story, checklists)
  09_references.md (bibliography with URLs)

RESEARCH NOTES. Detailed notes are in ${NOTES}/ (paper1_ai_scientist.md, paper2_co_scientist.md, paper3_robin.md, unigen_baseline.md, scenelab_stage2_map.md, scenelab_stage2_pm_report_2026-10-09.md, unity_mechanics.md, prior_work_scene_generation.md, assets_robots_environments.md, single_agent_failure_theory.md, evaluation_methodology.md, plus gap_*.md notes) and compact digests in ${DIG}/. Raw sources are in ${SRC}/.

RULES. Use Bash (cat/sed/grep/python3 -I) or Read to read files. Write ONLY inside ${SP}. Do not modify anything else. Be concrete and faithful; cite note files/sections or URLs for facts; mark your own judgments clearly. Never claim a Unity API, asset, licence or venue fact the notes do not support without saying it is unverified.
`

// ---------- Phase 1: gaps & digests ----------
phase('Gaps & digests')

const EXISTING = [
  'paper1_ai_scientist', 'paper2_co_scientist', 'paper3_robin', 'unigen_baseline',
  'scenelab_stage2_map', 'scenelab_stage2_pm_report_2026-10-09', 'unity_mechanics',
  'prior_work_scene_generation', 'assets_robots_environments', 'single_agent_failure_theory',
  'evaluation_methodology',
]

const DIGEST_SCHEMA = {
  type: 'object',
  properties: {
    key: { type: 'string' },
    file: { type: 'string' },
    words: { type: 'number' },
  },
  required: ['key', 'file', 'words'],
}

const digestPrompt = (key) => `${CONTEXT}
TASK: Write a compact but information-dense DIGEST of the research note ${NOTES}/${key}.md. Read the whole note first. The digest is what Stage 3 plan drafters will read first, so it must preserve: every concrete number (costs, timings, counts, sizes, scores, page limits, dates), every named mechanism/agent/role and what it does, every recommendation and decision option with its rationale, every hypothesis/ablation/metric definition, every licence/API/asset fact with its confidence label, every verified-vs-inference distinction, and every open question. Drop prose, repetition and background. Use terse bullets and tables; keep section pointers like (note §3.2) so drafters can jump to the full text. Target 1,200-2,500 words (longer only if the note is unusually dense). Write to ${DIG}/${key}.digest.md. Return key, file and approximate word count.`

const GAP_SCHEMA = {
  type: 'object',
  properties: {
    assessment: { type: 'string' },
    gaps: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          key: { type: 'string', description: 'short snake_case slug' },
          why_it_matters: { type: 'string' },
          task: { type: 'string', description: 'complete, self-contained research task prompt' },
        },
        required: ['key', 'why_it_matters', 'task'],
      },
    },
  },
  required: ['assessment', 'gaps'],
}

const NOTE_SCHEMA = {
  type: 'object',
  properties: {
    key: { type: 'string' },
    file: { type: 'string' },
    summary: { type: 'string' },
  },
  required: ['key', 'file', 'summary'],
}

const FIXED_GAPS = [
  {
    key: 'venues_2027_deadlines',
    why_it_matters: 'The timeline must land on a real submission date for a conference-letter report.',
    task: `Verify, with WebSearch/WebFetch on official pages, the 2027-cycle submission options and dates for a ~6-8 page "letter" on multi-agent LLM systems for Unity scene generation with robots: (1) IEEE RA-L (year-round; and the RA-L + IROS 2027 presentation option deadline), (2) IROS 2027 (dates, page limit), (3) ICRA 2027 (likely already passed: check) and ICRA 2028 if announced, (4) AAMAS 2027 (deadline, page limits), (5) IEEE CoG 2027, (6) CVPR 2027 and ICCV/ECCV 2027 workshop timelines (typical), (7) ICLR 2027 workshops (typical timing), (8) NeurIPS 2027 Datasets & Benchmarks (typical timing), (9) AAAI-27 (likely passed) and IJCAI 2027, (10) any 2026-2027 workshops specifically on LLM agents for embodied AI / simulation / 3D scene generation / game AI. For each give the URL, the exact or typical deadline, page limit, review model, and whether a dated fact is verified (official page) or estimated from previous years. Then recommend a primary target and two fallbacks for a plan that starts ~2 Nov 2026 and runs ~12-16 weeks, explaining the date arithmetic. Write to ${NOTES}/gap_venues_2027_deadlines.md (800-2,000 words).`,
  },
]

const criticPrompt = `${CONTEXT}
TASK: You are the completeness critic for the research phase. Read ${SRC}/BRIEF.md and then EVERY note in ${NOTES}/ (ls it; read each fully, they are long - use sed ranges). Ask what a Stage 3 planner still does NOT know in order to (1) design Unity-grounded agent roles (hierarchical vs functional vs hybrid; asset/template/open-source search agents; interactive refinement) , (2) build the "why multi-agent vs single agent" case with a failure-mode taxonomy and ablations, (3) map the three Nature papers' mechanisms onto SceneLab with testable claims, (4) specify two new environment families (indoor + outdoor, humanoid or wheeled robots) with concrete assets AND concrete, implementable motion-time verification metrics (shadow consistency under motion, dynamic collisions/penetration, navigation staleness, foot sliding, tip-over, wheel slip) that fit inside SceneLab's ~165 s editor job, (5) define a feasible experiment matrix on one worker and a conference-letter report. Also flag contradictions between notes and claims that look unverified or wrong (for example Unity API names, licences, numbers). Venue deadlines for 2027 are ALREADY being researched separately - do not list that gap. Return 2-6 gaps that would CHANGE the plan's design or feasibility, each with a complete self-contained task prompt for a fresh research agent that names the output file ${NOTES}/gap_<key>.md, a 1,000-3,000 word target, and says to use WebSearch/WebFetch and the notes. Do not list gaps already well covered.`

const [digests1, gapNotes] = await Promise.all([
  parallel(EXISTING.map(k => () => agent(digestPrompt(k), { label: `digest:${k}`, phase: 'Gaps & digests', schema: DIGEST_SCHEMA, effort: 'medium' }))),
  (async () => {
    const critic = await agent(criticPrompt, { label: 'completeness-critic', phase: 'Gaps & digests', schema: GAP_SCHEMA })
    const gaps = [...FIXED_GAPS, ...((critic && critic.gaps) || []).slice(0, 6)]
    log(`Gap tasks: ${gaps.map(g => g.key).join(', ')}`)
    const filled = await parallel(gaps.map(g => () =>
      agent(`${CONTEXT}\nTASK (gap-filling; why it matters: ${g.why_it_matters}):\n${g.task}\nIf the task did not name an output file, write to ${NOTES}/gap_${g.key}.md. Separate verified facts (with URLs) from inferences. Return key, file, and a 150-300 word summary.`,
        { label: `gap:${g.key}`, phase: 'Gaps & digests', schema: NOTE_SCHEMA })
        .then(r => r ? agent(digestPrompt(`gap_${g.key}`).replace(`${NOTES}/gap_${g.key}.md`, r.file || `${NOTES}/gap_${g.key}.md`), { label: `digest:gap_${g.key}`, phase: 'Gaps & digests', schema: DIGEST_SCHEMA, effort: 'medium' }).then(d => ({ note: r, digest: d })) : null)))
    return { critic, filled: filled.filter(Boolean) }
  })(),
])
const okDigests = digests1.filter(Boolean)
log(`Digests: ${okDigests.length}/${EXISTING.length} base notes; gap notes: ${gapNotes.filled.length}`)
const gapList = gapNotes.filled.map(x => `${x.note.file} -- ${x.note.summary}`).join('\n')

// ---------- Phase 2: independent drafts ----------
phase('Draft')

const DRAFT_SCHEMA = {
  type: 'object',
  properties: {
    angle: { type: 'string' },
    file: { type: 'string' },
    summary: { type: 'string', description: '300-500 words' },
    key_decisions: { type: 'array', items: { type: 'string' } },
    distinctive_ideas: { type: 'array', items: { type: 'string' } },
  },
  required: ['angle', 'file', 'summary', 'key_decisions', 'distinctive_ideas'],
}

const SPINE_SPEC = `
WHAT TO WRITE: a complete Stage 3 PLAN SPINE (a decision record detailed enough that ten plan files could be written from it without further research). Length 7,000-11,000 words. Organise it with these numbered sections, each mapping to the deliverable files:
 S0 Executive summary (<= 400 words) and the 8-12 key decisions in a table (decision, choice, rationale, alternative rejected).
 S1 Research framing: the precise research questions (rephrase the user's Q1-Q6 into RQs), the thesis, 3-5 contributions, falsifiable hypotheses with nulls and the pre-registered reading of a null, claim -> evidence map, scope and non-goals, Stage 2 entry preconditions (X1-X6 etc.) and what to do if one is still open.
 S2 Inspirations: for EACH of the three Nature papers, the mechanisms worth transferring (named precisely, with how the paper validated them), how each maps onto a SceneLab Stage 3 role/mechanism, which single-agent failure mode it addresses, the ablation that tests it, and what not to copy. Position against UniGen and prior scene-generation work (what is new vs cited).
 S3 Agent architecture grounded in how Unity works: answer hierarchical-by-object vs functional-by-function explicitly; the role catalogue (for each role: Unity subsystem it touches, inputs, outputs/contract, permissions, evidence it produces, model/effort, which conditions include it); SceneSpec v2 and the typed patch protocol; how global-state invalidation (lighting/navmesh/static flags) is coordinated; supervisor/scheduling; information policy and prompt-leakage audit; the asset/template/open-source search agents and the asset admission workflow (respecting the Unity Asset Store EULA, licences, provenance); the interactive refinement loop (what is checked when objects move: shadows, collisions, navigation); which organisation variants become experimental conditions.
 S4 Single-agent failure modes and ablations: the taxonomy (failure -> mechanism -> Unity symptom -> component that fixes it -> ablation -> metric), the "why multi-agent" argument including the strongest single-agent control (a tool-equipped monolithic agent at matched budget) and a retry/best-of-k control, leave-one-out cells, the hierarchical vs functional vs hybrid comparison, fairness/confound controls, and a fully worked example of the shadows/collisions-under-motion case (exact defect, what each condition sees, what the metric shows).
 S5 Environments and benchmarks: the families (with pipe regression if kept), robots (wheeled/humanoid) and motion drivers, concrete asset bundles with licences, prompt sets (counts, how written, held-out discipline), the seeded-defect library (each defect, which failure mode it probes, how it is injected, which metric detects it), hard gates and metrics per family, capture profiles, and exact algorithms for motion-time metrics, all fitting inside the editor job budget.
 S6 Evaluation protocol: cells x families x prompts x seeds with run counts and worker-hours, equal-budget definitions, primary outcome(s) and primary contrast, statistics for small n, preregistration contents, judge validation and human rating, reporting tables/figures, reproducibility, threats to validity.
 S7 Work plan: workstreams, week-by-week timeline from Stage 3 start to submission with gates and exit evidence, staffing (two engineers E1/E2 plus operator/raters), compute/time/US$ budget, decisions the operator must take (numbered), risk register, fallback and kill criteria, definition of done.
 S8 Paper plan: target venue and fallbacks (with dates - use ${NOTES}/gap_venues_2027_deadlines.md if present), title options, a draft abstract, figure/table list, section outline with which experiment supports which claim, and how the story changes under positive / mixed / null results.
 S9 Reference list (key works with URLs).
Write in clear technical English with tables where useful. Be specific: names, numbers, file/contract names, gate thresholds, run counts, weeks. Where you rely on a note, cite it like (notes/unity_mechanics.md §10).`

const ANGLES = [
  {
    key: 'science_first',
    brief: `ANGLE: "Science-first, reviewer-proof." Organise everything around falsifiable hypotheses and the controls a hostile reviewer will demand (tool-equipped single agent S*, retry/best-of-k, compute matching, information matching, leakage audit, judge validation, preregistration). Keep the architecture as small as possible while still answering the user's architecture questions; every component must earn its place through a hypothesis. Prefer depth of evidence on fewer cells over breadth.`,
  },
  {
    key: 'unity_systems_first',
    brief: `ANGLE: "Unity-systems-first." Organise the plan around how Unity actually works (scene graph and prefabs, per-object vs global subsystems: lighting/baking, NavMesh, physics settings, cameras; batch-mode jobs vs a live Editor via the Unity CLI/Pipeline; asset import pipeline). Design the richest credible agent architecture (per-object owners + functional services + independent cross-object critics + procurement/scout agents + supervisor), the SceneSpec v2 contract and the invalidation/event protocol in detail, and make the interactive-refinement loop (shadows and collisions under motion) concrete down to metrics and test names. Then derive the experiments from the architecture.`,
  },
  {
    key: 'feasibility_first',
    brief: `ANGLE: "Feasibility-first on one worker." Start from the hard constraints (one RTX 3060 laptop, one Unity Personal seat, 70-150 s per editor job, 60-min run cap, two engineers, raters' availability, DeepSeek V4 Flash) and the calendar to a real 2027 submission date. Size every family, cell and prompt set to what fits; specify burn-in, scope-cut ladders, fallback designs chosen before outcomes, and what is the minimum publishable result. Make sure the plan still answers every research question, but stage the ambitious parts (hierarchical organisation, second model family, physics humanoid) as optional tiers with explicit triggers.`,
  },
  {
    key: 'mechanism_first',
    brief: `ANGLE: "Nature-paper-mechanism-first." Use the three Nature papers (AI Scientist: template vs template-free modes, staged agentic tree search, automated reviewer ensemble + area-chair meta-review, journal notes; Co-Scientist: supervisor with asynchronous task queue and statistics, generation/reflection (6 review types)/ranking (Elo tournament with debates)/proximity/evolution (operators)/meta-review, test-time compute scaling curves, expert-in-the-loop; Robin: Crow/Falcon grounded literature agents, Finch data-analysis agent with 8 independent trajectories + meta-analysis, LLM-judged pairwise tournaments, lab-in-the-loop iterations, ablations) as the organising principle. For each transferred mechanism define the SceneLab Stage 3 counterpart, the single-agent failure mode it answers, the ablation and the metric, and produce test-time-compute scaling experiments (quality vs candidates/rounds/dollars) analogous to Co-Scientist's Elo curves and the AI Scientist's tree-search budget curve.`,
  },
]

const drafts = await parallel(ANGLES.map(a => () => agent(`${CONTEXT}
${a.brief}
READ FIRST: ${SRC}/BRIEF.md; every digest in ${DIG}/ (ls it); then the full notes most relevant to your angle (and any others you need); gap notes written in this run:
${gapList || '(none)'}
${SPINE_SPEC}
Write your draft to ${DES}/draft_${a.key}.md. Work independently; do not read other drafts. Return angle, file, a 300-500 word summary, your key decisions and your most distinctive ideas.`,
  { label: `draft:${a.key}`, phase: 'Draft', schema: DRAFT_SCHEMA })))
const okDrafts = drafts.filter(Boolean)
log(`Drafts written: ${okDrafts.map(d => d.angle).join(', ')}`)

// ---------- Phase 3: judges (barrier: each judge compares all drafts) ----------
phase('Judge')

const JUDGE_SCHEMA = {
  type: 'object',
  properties: {
    lens: { type: 'string' },
    scores: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          draft: { type: 'string' },
          answers_user_questions: { type: 'number' },
          scientific_rigor: { type: 'number' },
          unity_grounding: { type: 'number' },
          feasibility: { type: 'number' },
          novelty_publishability: { type: 'number' },
          builds_on_stage2: { type: 'number' },
          actionability: { type: 'number' },
          total: { type: 'number' },
          strengths: { type: 'array', items: { type: 'string' } },
          weaknesses: { type: 'array', items: { type: 'string' } },
        },
        required: ['draft', 'answers_user_questions', 'scientific_rigor', 'unity_grounding', 'feasibility', 'novelty_publishability', 'builds_on_stage2', 'actionability', 'total', 'strengths', 'weaknesses'],
      },
    },
    winner: { type: 'string' },
    grafts: {
      type: 'array',
      items: {
        type: 'object',
        properties: { from_draft: { type: 'string' }, idea: { type: 'string' }, why: { type: 'string' } },
        required: ['from_draft', 'idea', 'why'],
      },
    },
    must_fix: { type: 'array', items: { type: 'string' }, description: 'problems the final spine must fix regardless of which draft wins (errors, contradictions, missing answers, infeasibilities)' },
    factual_concerns: { type: 'array', items: { type: 'string' }, description: 'specific claims in any draft that look wrong or unverified, with where' },
  },
  required: ['lens', 'scores', 'winner', 'grafts', 'must_fix', 'factual_concerns'],
}

const LENSES = [
  { key: 'program_committee', text: 'LENS: a senior program-committee member at a top robotics/AI venue (RA-L/IROS/AAMAS) reviewing the eventual paper. Weight scientific rigor, novelty versus prior work (Holodeck, LLMR, SceneCraft, UniGen, etc.), whether the "why multi-agent" claim would survive a skeptical reviewer, and whether the contribution is clear.' },
  { key: 'research_pi', text: "LENS: the research PI who wrote the user's questions. Weight whether EVERY research question is answered literally and thoroughly: inspirations from the three Nature papers; adding scenes, objects and their properties with multiple agents; hierarchical-by-object vs functional (scene generation, object placement, motion, physics); Asset Store / templates / open-source search agents; roles designed from how Unity works; why single agents are insufficient (failure modes framed as ablations of multi-agent components, building the case for each Nature-paper element, e.g. interactive refinement with shadows and collisions under motion); test environments with humanoid or wheeled robots indoors/outdoors with online assets; a conference-letter report." },
  { key: 'engineering_lead', text: 'LENS: the Unity/robotics engineering lead who must build it on one RTX 3060 laptop with one Unity Personal seat and two engineers. Weight Unity correctness (APIs, subsystems, URP shadows, physics, NavMesh, humanoid/wheeled drivers, asset import), contract compatibility with Stage 2 (SceneSpec, gates, evidence, A-F harness), realistic timeline and compute budget, and actionable tasks with exit evidence.' },
]

const draftList = okDrafts.map(d => `${d.file} (angle ${d.angle})`).join('\n')
const judgments = await parallel(LENSES.map(l => () => agent(`${CONTEXT}
${l.text}
TASK: Read ${SRC}/BRIEF.md and ALL of these Stage 3 plan drafts in full:
${draftList}
Score each draft 1-10 on: answers_user_questions, scientific_rigor, unity_grounding, feasibility, novelty_publishability, builds_on_stage2, actionability (total = sum). Name the winner for your lens, list the best ideas to graft from the other drafts into the winner, list must-fix problems for the final spine, and list factual concerns (spot-check claims against the notes in ${NOTES}/ and digests in ${DIG}/). Be specific and critical; do not average away differences.`,
  { label: `judge:${l.key}`, phase: 'Judge', schema: JUDGE_SCHEMA })))
const okJudgments = judgments.filter(Boolean)
const tally = {}
for (const j of okJudgments) for (const s of j.scores) tally[s.draft] = (tally[s.draft] || 0) + s.total
log(`Judge totals: ${JSON.stringify(tally)}; winners by lens: ${okJudgments.map(j => j.lens + '=' + j.winner).join(', ')}`)

// ---------- Phase 4: synthesis ----------
phase('Synthesize')
const SPINE_RESULT = {
  type: 'object',
  properties: {
    file: { type: 'string' },
    summary: { type: 'string' },
    decisions: { type: 'array', items: { type: 'string' } },
    unresolved: { type: 'array', items: { type: 'string' } },
  },
  required: ['file', 'summary', 'decisions', 'unresolved'],
}
const spine = await agent(`${CONTEXT}
TASK: You are the synthesizer. Produce the single definitive Stage 3 DESIGN SPINE.
Inputs: the four drafts:
${draftList}
The judges' structured verdicts (JSON):
${JSON.stringify(okJudgments, null, 1)}
Digests in ${DIG}/ and notes in ${NOTES}/ (verify any fact you keep that a judge flagged).
Method: start from the overall strongest draft (consider the judge totals and lens winners), graft the best ideas listed by the judges, fix EVERY must_fix item and resolve EVERY factual_concern (correct it, or mark it unverified with what must be checked), and make sure every one of the user's research questions (Q1-Q6) is answered explicitly in a clearly labelled place. Resolve contradictions between drafts with a stated decision. Keep the spine internally consistent (run counts, worker-hours, weeks, cell names, hypothesis IDs, file/contract names must agree everywhere).
${SPINE_SPEC.replace('Length 7,000-11,000 words.', 'Length 10,000-15,000 words.')}
Add a final section S10 "Decision log and open items" listing each decision with its source draft(s) and anything left unresolved.
Write to ${DES}/spine_v1.md. Return the file, a 300-word summary, the key decisions and unresolved items.`,
  { label: 'synthesize-spine', phase: 'Synthesize', schema: SPINE_RESULT })

// ---------- Phase 5: adversarial review of the spine ----------
phase('Review')
const REVIEW_SCHEMA = {
  type: 'object',
  properties: {
    lens: { type: 'string' },
    verdict: { type: 'string' },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          severity: { type: 'string', enum: ['critical', 'major', 'minor'] },
          section: { type: 'string' },
          issue: { type: 'string' },
          evidence: { type: 'string' },
          fix: { type: 'string' },
        },
        required: ['severity', 'section', 'issue', 'evidence', 'fix'],
      },
    },
  },
  required: ['lens', 'verdict', 'findings'],
}
const REVIEW_LENSES = [
  { key: 'question_coverage', text: "LENS: literal coverage of the user's research questions and of the deliverable structure. Go through BRIEF.md sentence by sentence and check each request is answered concretely (not just mentioned): Nature-paper inspirations; multi-agent adding scenes/objects/properties; hierarchical vs functional with Unity-grounded roles; Asset Store/templates/open-source search agents; why single agents are insufficient via failure modes framed as ablations; the case for each Nature-paper element incl. interactive refinement with shadows and collisions under motion; humanoid/wheeled robots indoor/outdoor with online assets; conference-letter report. Also check every deliverable file has enough material in the spine." },
  { key: 'reviewer_two', text: "LENS: 'Reviewer 2' at RA-L/AAMAS trying to reject the eventual paper. Attack validity: confounds (compute, information, model family, leakage DEC-9), weak controls, underpowered or mis-specified statistics, judge validity, overclaiming, novelty versus Holodeck/LLMR/SceneCraft/SceneWeaver/UniGen, preregistration gaps, outcome definitions that depend on the uncalibrated V, multiple comparisons, and whether hypotheses are actually falsifiable with the planned n." },
  { key: 'feasibility_and_facts', text: "LENS: engineering feasibility and factual accuracy. Check Unity facts (URP shadow settings, ArticulationBody/WheelCollider/NavMesh/Animator usage, batch-mode capture, Unity CLI/Pipeline, Asset Store EULA, licences of named assets), arithmetic (run counts x minutes = worker-hours; weeks; budgets), consistency of numbers across sections, the realism of the week-by-week plan on one laptop with two engineers, and dependencies on Stage 2 contracts. Spot-check against notes/digests and, where needed, WebSearch/WebFetch." },
]
const reviews = await parallel(REVIEW_LENSES.map(l => () => agent(`${CONTEXT}
${l.text}
TASK: Critically review the Stage 3 design spine ${spine ? spine.file : DES + '/spine_v1.md'} (read it fully) against ${SRC}/BRIEF.md, the digests in ${DIG}/ and the notes in ${NOTES}/. Report concrete findings with severity, section, the issue, evidence (quote or cite), and an exact fix. Prefer fewer, high-value findings over many trivial ones, but do not omit any critical or major issue. Do not edit the spine.`,
  { label: `review:${l.key}`, phase: 'Review', schema: REVIEW_SCHEMA })))
const okReviews = reviews.filter(Boolean)
const nFind = okReviews.reduce((n, r) => n + r.findings.length, 0)
log(`Review findings: ${nFind} (${okReviews.map(r => r.lens + ':' + r.findings.filter(f => f.severity !== 'minor').length + ' major+').join(', ')})`)

// ---------- Phase 6: revise ----------
phase('Revise')
const revised = await agent(`${CONTEXT}
TASK: Revise the Stage 3 design spine. Read ${spine ? spine.file : DES + '/spine_v1.md'} fully, then apply the review findings below. Fix every critical and major finding; apply minor ones where they improve correctness or clarity. If you reject a finding, say why in the decision log. Re-check internal consistency (cell names, hypothesis IDs, run counts, worker-hours, weeks, file names) after editing. Write the complete revised spine (not a diff) to ${DES}/spine_v2.md and append a section "S11 Review resolution" listing each finding and how it was handled.
REVIEW FINDINGS (JSON):
${JSON.stringify(okReviews, null, 1)}
Return the file, a 300-word summary, the key decisions and any unresolved items.`,
  { label: 'revise-spine', phase: 'Revise', schema: SPINE_RESULT })

return {
  digests: okDigests.map(d => d.file),
  gap_notes: gapNotes.filled.map(x => ({ file: x.note.file, summary: x.note.summary })),
  critic_assessment: gapNotes.critic ? gapNotes.critic.assessment : null,
  drafts: okDrafts.map(d => ({ angle: d.angle, file: d.file, key_decisions: d.key_decisions })),
  judge_totals: tally,
  judge_winners: okJudgments.map(j => ({ lens: j.lens, winner: j.winner, must_fix: j.must_fix })),
  spine_v1: spine,
  review_counts: okReviews.map(r => ({ lens: r.lens, verdict: r.verdict, n: r.findings.length, major_plus: r.findings.filter(f => f.severity !== 'minor').length })),
  spine_v2: revised,
}```
