# Workflow script: stage3-write-files (resumable, dry-run first)

Launch with the Workflow tool, passing this script (without the fences). **Always launch first with `args.dryRun: true`** (plus the resume `state` and `reviewsDone`), read the returned plan, and only then launch for real with the same args minus `dryRun`. It stops early, with an `incomplete` list, whenever an agent fails (for example at a usage limit), so status lines stay truthful. Files whose status is `writing` are partial: leave them out of `state` so they are rewritten. Per-file reviews are saved in `out/reviews/<file>.<lens>.md`; list those ending with `<!-- review complete -->` in `args.reviewsDone`.

```js
export const meta = {
  name: 'stage3-write-files',
  description: 'Expand the Stage 3 design spine into the plan files (resumable): per-file writer, two-lens review and revision, cross-file consistency fixes, references, README, final checks',
  phases: [
    { title: 'Write', detail: 'one writer per plan file' },
    { title: 'Review', detail: 'accuracy lens + quality lens per file' },
    { title: 'Revise', detail: 'apply per-file findings' },
    { title: 'Consistency', detail: 'cross-file checker + targeted fixes' },
    { title: 'README', detail: 'references, index, executive summary, coverage matrix' },
    { title: 'Final check', detail: 'fact spot-check, then question coverage + links' },
  ],
}

// RESUMABLE. Everything lives in the durable folder below, never in /tmp.
// args = { reviewsDone: { "<file>.md": ["accuracy", "quality"] },  (reviews saved in out/reviews/<file>.<lens>.md ending with <!-- review complete -->)
//          state: { "<file>.md": "written" | "revised" | "consistent" }, consistencyDone: bool,
//          refsDone: bool, readmeDone: bool, factDone: bool, coverageDone: bool, spine: "<path>" }
// Compute state with:  grep -H -m1 'stage3-status:' "<DUR>/out/"*.md   (a 'writing' file is partial: leave it out of state so it is rewritten)
const DUR = '/Users/user/Desktop/Stage 3 Plan/_working'
const NOTES = DUR + '/notes'
const DIG = DUR + '/notes/digest'
const DES = DUR + '/design'
const OUT = DUR + '/out'
const BRIEF = DUR + '/BRIEF.md'
const A = args || {}
const STATE = A.state || {}
const SPINE = A.spine || (DES + '/spine_v2.md')
const RANK = { written: 1, revised: 2, consistent: 3 }
const atLeast = (f, s) => (RANK[STATE[f]] || 0) >= RANK[s]

const CONTEXT = `
PROJECT CONTEXT. SceneLab is a research prototype that builds, executes, critiques, branches and repairs Unity 6.3 LTS (URP) scenes from a prompt (typed SceneSpec -> deterministic C# builder -> real compile/test/telemetry/render evidence -> independent critics, evolution, pairwise-ranked tournament -> 3-seed replay -> verifiable bundles). Stage 2 is assumed implemented. The user asked for a Stage 3 plan that answers their research questions (verbatim in "${BRIEF}") and reaches a conference-letter level report. The plan has been designed already: the authoritative design is the SPINE at "${SPINE}" (read it fully; it wins on any decision). Research notes ("${NOTES}/*.md") and digests ("${DIG}/*.digest.md") back the facts. Today is 2026-10-15.
PATHS CONTAIN SPACES: always quote them in shell commands.

THE DELIVERABLE is a set of markdown files that will be placed in the user's folder "Stage 3 Plan":
  README.md, 01_research_framing.md, 02_inspirations_nature_papers.md, 03_agent_architecture.md, 04_single_agent_failure_modes_and_ablations.md, 05_environments_assets_and_benchmarks.md, 06_evaluation_protocol.md, 07_work_plan_timeline_and_risks.md, 08_paper_plan.md, 09_references.md
You are working on staged copies in "${OUT}/".
FINAL FOLDER LAYOUT (for links): the ten plan files sit at the top level; research/BRIEF.md is the brief; research/notes/<name>.md and research/notes/digest/<name>.digest.md are the research notes and digests (today they are at "${NOTES}/<name>.md", so a link research/notes/X.md is valid when that file exists); research/design_history/ holds the four drafts, spine_v1.md, spine_v2.md and judging_and_progress.md.

STATUS MARKER: the FIRST line of every staged file must be an HTML comment of the form <!-- stage3-status: STATUS --> (it is stripped before delivery). Writers set "writing" while drafting and "written" only when finished; revisers set "revised"; consistency fixers set "consistent"; the references and README writers set "final". Keep exactly one such line.

STYLE RULES for every file:
- Audience: the SceneLab research team (PI, two engineers, raters). Professional research-plan prose: precise, concrete, no filler, no marketing tone.
- Start (after the status line) with a title, then an "In plain terms" paragraph (3-6 sentences a newcomer can follow, no internal IDs), then a short "In this file" list. End with a "Decisions and open items" subsection where relevant.
- The spine uses many internal IDs and acronyms (DVC, MA, MA-static, MA-verdict, S*, S*-struct, B×3, Track G/R, H-E, H-O, C1/C2, KD#, FM#, CM1/CM2, P0-P9, DM1-DM6, OC#, OD-#, G#, W#, etc.). In each file, expand every acronym and ID the first time it appears in that file (e.g. "DVC (dynamic-valid completion: ...)") and link to the glossary in 01_research_framing.md. Never let a reader meet an undefined ID.
- Remove the spine's "[J]" markers; instead say "(design judgment)" where a choice is a judgment rather than a sourced fact.
- When citing a research note, link it relatively, e.g. ([research note](research/notes/unity_mechanics.md) §10). Never cite /tmp or scratchpad paths, or "notes/..." without the research/ prefix.
- Use tables for structured content (roles, hypotheses, cells, defects, metrics, timelines, risks). Use stable IDs exactly as the spine defines them. Never invent a new ID scheme that conflicts with the spine.
- Cross-link sibling files with relative links, e.g. [04](04_single_agent_failure_modes_and_ablations.md#section-anchor); do not duplicate long content that belongs in another file, summarise and link.
- Cite sources inline as (Author Year) or by name and make sure every cited work appears in 09_references.md (list any you add in your return value). Facts about Unity APIs, assets, licences, venues and numbers must match the notes; if the spine or notes mark something unverified, keep it marked ("to verify").
- Clearly separate what is assumed from Stage 2, what Stage 3 builds, and what is a research claim to be tested.
- Avoid em-dashes where a comma, colon or full stop works. No emojis.
- Do not modify anything outside "${OUT}/".
`

const FILES = [
  {
    name: '01_research_framing.md', sec: 'S0 and S1 (incl. the S0.4 glossary)', words: '3,500-5,500',
    spec: 'Spine S1 (and S0 decisions relevant to framing). It must also contain the plan-wide GLOSSARY section (heading "Glossary") defining every acronym and ID used anywhere in the spine (cells, tracks, outcomes, hypotheses, contrasts, failure modes, metrics, roles, phases, gates, weeks, decisions), each in one or two sentences, alphabetised. Contents: background in two paragraphs (what Stage 2 established, what it could not answer); the research questions RQ1..RQn mapped explicitly to the user\'s questions Q1-Q6 (include a mapping table quoting the user\'s words); thesis statement; contributions; every hypothesis with ID, statement, mechanism, cells compared, primary metric, expected direction, null, and pre-registered reading of a null; the claim -> evidence map; scope and explicit non-goals; Stage 2 entry preconditions (X1-X6, D/F slots, DEC-9 leakage removal) with the contingency if any is still open; the glossary.',
  },
  {
    name: '02_inspirations_nature_papers.md', sec: 'S2', words: '5,000-8,000',
    spec: 'Spine S2. For EACH of the three Nature papers (The AI Scientist, Nature 651:914-919, 2026; Co-Scientist, Nature 655:487-496, 2026; Robin, Nature 655:497-505, 2026): a short faithful summary (what it built, how it was validated, its own failure modes and limitations, quoting key numbers from the notes), then a mechanism-transfer table (mechanism as named in the paper -> SceneLab Stage 3 counterpart/role -> single-agent failure mode it answers -> the ablation/cell or offline study that tests it -> metric) and what not to copy and why. Then a cross-paper synthesis (common design patterns: generate-critique-rank-evolve loops, grounded retrieval, independent trajectories + meta-analysis, test-time compute scaling, human-in-the-loop boundaries) and how each pattern answers "why multi-agent". Then the fate of each Stage 2 component. Then positioning: UniGen (arXiv 2509.26161) as the sequential baseline (what condition A reproduces and how S* differs), and prior scene-generation work (Holodeck, LLMR, SceneCraft, SceneWeaver, LayoutVLM, I-Design, etc.) with a comparison table and an explicit "new vs cited" list. Use the paper notes (paper1/2/3, unigen_baseline, prior_work_scene_generation) for facts.',
  },
  {
    name: '03_agent_architecture.md', sec: 'S3', words: '7,000-10,000',
    spec: 'Spine S3. Contents: design principles; how Unity actually works as the constraint on role design (per-object vs global subsystems table: scene graph/prefabs, physics, NavMesh, animation, URP lighting/shadows, cameras/capture, assets/import, tests; batch-mode jobs vs live Editor/Unity CLI-Pipeline; why concurrency lives at the candidate level); the explicit answer to hierarchical-by-object vs functional-by-function (and the chosen organisation, with the organisation variants that become experimental conditions); how multiple agents add scenes, objects and their properties end to end (table plus a worked flow for one indoor prompt); the full role catalogue (one table plus a short card per role: Unity subsystem, inputs, outputs/contract, permissions/write scope, evidence produced, model/effort, conditions that include it); SceneSpec v2 and the typed patch protocol (schema sketch, write maps, allowlists, add/remove object ops, validation); build phases and the invalidation/event protocol for global state (static flags, lighting, NavMesh, shadows after motion; assumption ledger; blame map); supervisor/scheduler and budget accounting; information policy, independence rules and the prompt-leakage audit; asset/template/open-source scout agents and the asset admission workflow (Asset Store EULA constraint, licence tiers, provenance records, human at the store boundary, template re-bake); learning from templates/open-source projects (motifs/fragments) and its licence limits; the interactive refinement loop for motion-time checks (shadows, collisions, navigation) with a sequence diagram (mermaid allowed); safety/containment (generated C# policy); what changes vs Stage 2 contracts (migration table).',
  },
  {
    name: '04_single_agent_failure_modes_and_ablations.md', sec: 'S4', words: '6,000-9,000',
    spec: 'Spine S4. Contents: the definitional move (what "single agent" vs "multi-agent" means operationally; treatment = separate contexts/roles/information scopes, tools shared); the literature case (self-correction limits, compounding error, mode collapse, spatial/physical blindness, MAS failure taxonomy MAST, counter-evidence that a tool-equipped single agent may suffice, Kim et al. v3 and Tran & Kiela) with citations; the full failure-mode taxonomy table (ID, failure, mechanism, Unity symptom in the new families, component hypothesised to fix it, ablation cell, metric, whether already observed in Stage 1/2 runs); the "why multi-agent" argument as a chain of tests and what each contrast isolates; the "case for each Nature-paper element" (one subsection per element: interactive refinement/execution feedback, independent critics/reviewer ensembles, tournament ranking and evolution, grounded search/scouts, meta-review/supervisor, independent analysis trajectories, hierarchical/hybrid organisation) each stating the failure it answers, the cell or offline study that removes it, and the predicted signature; the hierarchical vs functional vs hybrid study; fairness and confound controls; the fully worked example of shadows and collisions under motion (exact seeded defects, scene, what each cell sees at t=0/10/20 and in probe frames, expected detection/repair behaviour, metric traces); pre-registered negative predictions (where multi-agent should NOT help).',
  },
  {
    name: '05_environments_assets_and_benchmarks.md', sec: 'S5', words: '6,000-9,000',
    spec: 'Spine S5. Contents: benchmark design goals; the families (indoor apartment, outdoor street yard, and pipe regression) with scene description, robot(s), motion driver, cameras/capture profile, lighting setup; robot options table (wheeled and humanoid, chosen and rejected) with source, licence, Unity driver (NavMeshAgent, CharacterController, WheelCollider, ArticulationBody, Animator root motion) and the evidence each enables; concrete asset bundles with licences (Kenney, Poly Haven, URDF robots, Unity Starter Assets, etc.), sizes, import notes, and what is excluded and why (Mixamo, Asset Store EULA, deprecated Robot Kyle, Simulation Pro licence, Sketchfab); online sources for inspiration and how the scouts use them (Unity Learn templates, Unity Robotics Hub/Nav2 example, ML-Agents, GitHub projects, OpenUPM, Poly Haven/Kenney); task and prompt sets (counts per family and track, how written and frozen, difficulty strata, held-out discipline); the seeded-defect library with lintability labels (ID, family, defect, injection, failure mode probed, detecting metric, which cells are expected to repair it), including shadows-under-motion and dynamic-collision defects; hard gates per family (test_profile registry) and soft metrics; exact algorithms for motion-time metrics (shadow probe pass and presence/ghost/direction, dynamic penetration/contacts, navigation staleness, foot sliding/penetration, tip-over, wheel slip, exposure), their telemetry/capture requirements and their cost inside the editor job budget; capture profile, determinism and replay perturbations.',
  },
  {
    name: '06_evaluation_protocol.md', sec: 'S6', words: '5,000-8,000',
    spec: 'Spine S6. Contents: the experimental matrix (studies, tracks, cells, blocks) with run counts and worker-hours under both timing scenarios and the outcome-blind design-size rule (S-full/S-mid/S-min); equal-budget definitions and which comparison uses which; primary outcome and the confirmatory contrasts with the multiplicity procedure; secondary outcomes; statistics for small n (paired task blocks, exact/McNemar or Bayesian beta-binomial, effect sizes with intervals, power figures, no overclaiming); blocking/randomisation/interleaving and warm/cold control; preregistration contents (what is frozen with hashes, analysis plan, fallbacks chosen before outcomes, leakage audit as a gate, burn-in boundary); judge validation (human raters, agreement statistics, position/self-preference bias checks, second model family) and the human preference study; offline studies on stored evidence (ensembles, meta-review, selection, judge family, test-time compute scaling curves) and Pareto reporting; MAS-failure coding (MAST categories) per run; reporting templates (tables/figures); reproducibility bundle and release; threats to validity with mitigations.',
  },
  {
    name: '07_work_plan_timeline_and_risks.md', sec: 'S7', words: '5,000-8,000',
    spec: 'Spine S7. Contents: Stage 3 start assumption and entry checklist (W0); workstreams (IDs, owner E1/E2/operator/raters, scope, exit evidence); a task backlog with IDs, dependencies, effort estimates and acceptance tests (in the style of the Stage 1/2 plan, e.g. named tests and artifacts); person-day budget and build cut ladder; a week-by-week timeline table from W0 to submission with gates (G#) and exit evidence; a mermaid gantt block; compute, worker-hour, US$ and human-time budget tables with the arithmetic shown; operator decisions required (numbered) with deadlines; risk register (risk, likelihood, impact, owner, mitigation, trigger); scope-cut ladder and fallback/kill criteria decided in advance; minimum publishable result; definition of done for Stage 3.',
  },
  {
    name: '08_paper_plan.md', sec: 'S8', words: '3,500-5,500',
    spec: 'Spine S8. Contents: the target venue and fallbacks with dates, page limits and fit (mark which dates are verified vs estimated, from the venue gap note); 3-5 title options; a draft abstract (~200 words, numbers as placeholders like [X/Y]); the core claims in priority order with the experiment that supports each; figure and table plan (each figure: purpose, data source, cells, layout); section-by-section outline with target lengths for a 6+2 page letter plus supplement; how the story changes under each result pattern (pre-written framings); reproducibility/artefact statement; ethics/licence statement (assets, Asset Store EULA, LLM use, human raters); internal review checklist before submission; related-work positioning paragraph sketch.',
  },
]

const REF_SPEC = 'A bibliography for the whole plan. Gather every work cited in the spine and in the plan files, plus the notes\' source lists the plan relies on, grouped: (1) the three Nature papers (full citation, DOI/URL); (2) UniGen and direct baselines; (3) LLM/agent scene generation and Unity/engine agents; (4) multi-agent systems and single-agent failure literature; (5) evaluation methodology, LLM-as-judge, statistics; (6) Unity documentation pages, packages and tools; (7) assets, robots and licences; (8) venues; (9) the research notes in research/notes/ (one line each on what they contain). Each external entry: authors (or organisation), year, title, venue, URL/DOI, and one line on why it is cited. Only include entries you can source from the notes/spine (do not invent URLs); mark any entry whose URL the notes flagged as unverified.'

const README_SPEC = 'The entry point. Contents: title "SceneLab Stage 3 Plan"; date and status (plan, assumes Stage 2 implemented); a one-page executive summary in plain language (what Stage 3 will answer, the central thesis, the architecture in one paragraph, the experiment in one paragraph, timeline and target venue in one paragraph, the minimum publishable result); a "Key decisions" table; a "Where each research question is answered" coverage matrix that quotes each of the user\'s questions/requests from the brief and links to the exact file and section that answers it; the file index with one-line descriptions and recommended reading order (including the research/ folder: notes, digests, design history, and how the plan was produced: research notes -> four independent drafts -> three judges -> synthesis -> adversarial review -> per-file writing and review); a short glossary pointer; the top risks and the decisions the operator must take first. 1,500-2,500 words. Every link must point to a real heading in the staged files (check anchors by reading them).'

const FINDINGS_SCHEMA = {
  type: 'object',
  properties: {
    file: { type: 'string' },
    lens: { type: 'string' },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          severity: { type: 'string', enum: ['critical', 'major', 'minor'] },
          location: { type: 'string' },
          issue: { type: 'string' },
          fix: { type: 'string' },
        },
        required: ['severity', 'location', 'issue', 'fix'],
      },
    },
  },
  required: ['file', 'lens', 'findings'],
}
const WRITE_SCHEMA = {
  type: 'object',
  properties: {
    file: { type: 'string' },
    words: { type: 'number' },
    citations_used: { type: 'array', items: { type: 'string' } },
    ids_defined_or_used: { type: 'array', items: { type: 'string' } },
    notes: { type: 'string' },
  },
  required: ['file', 'words', 'citations_used', 'ids_defined_or_used', 'notes'],
}

const writePrompt = (f) => `${CONTEXT}
TASK: Write "${OUT}/${f.name}" (target ${f.words} words). First line while writing: <!-- stage3-status: writing -->. Only when the whole file is finished, change that first line to <!-- stage3-status: written -->.
WHAT IT MUST CONTAIN: ${f.spec}
Read the spine "${SPINE}" fully first, then the digests/notes you need for accurate detail. Expand the spine's decisions into a complete, standalone, high-quality plan document; add detail from the notes where the spine is terse, but never contradict the spine (if you believe the spine is wrong, follow it and record the concern in your return notes). For a long file, write it in sections (create the file, then append) so partial progress is saved. Return file, approximate word count, works cited, IDs used, and notes (including any spine concerns).`

const reviewLenses = [
  { key: 'accuracy', text: 'LENS: accuracy and fidelity. Check every factual claim, number, ID, name, Unity API/package, licence, venue fact and citation in the file against the spine, the digests/notes. Flag contradictions with the spine, invented facts, wrong numbers or arithmetic, missing "to verify" labels, undefined IDs/acronyms, and citations that do not exist in the notes.' },
  { key: 'quality', text: "LENS: completeness, clarity and actionability for the research team. Check the file covers everything its specification requires, answers the relevant user research questions concretely (quote the brief), is well structured, has a plain-terms opening, avoids duplication with sibling files, uses tables well, defines terms, and gives engineers/raters enough detail to act. Flag vague passages and missing sub-topics." },
]

const todo = FILES.filter(f => !atLeast(f.name, 'revised'))
log(`Resume state: ${JSON.stringify(STATE)}; files needing write/review/revise: ${todo.map(f => f.name).join(', ') || 'none'}`)

// DRY RUN (always do this first on a relaunch): report exactly what would run, spawn no agents.
if (A.dryRun) {
  return {
    dryRun: true,
    spine: SPINE,
    would_write_from_scratch: todo.filter(f => !atLeast(f.name, 'written')).map(f => f.name),
    would_review_and_revise: todo.map(f => f.name),
    reviews_to_run: todo.flatMap(f => reviewLenses.filter(l => !(((A.reviewsDone || {})[f.name] || []).includes(l.key))).map(l => f.name + ':' + l.key)),
    untouched_already_revised: FILES.filter(f => atLeast(f.name, 'revised')).map(f => f.name),
    would_run_consistency: !A.consistencyDone,
    would_write_references: !A.refsDone,
    would_write_readme: !A.readmeDone,
    would_run_fact_check: !A.factDone,
    would_run_coverage_check: !A.coverageDone,
  }
}

phase('Write')
const perFile = await pipeline(
  todo,
  (f) => atLeast(f.name, 'written')
    ? Promise.resolve({ file: OUT + '/' + f.name, skipped: true })
    : agent(writePrompt(f), { label: `write:${f.name}`, phase: 'Write', schema: WRITE_SCHEMA }),
  (w, f) => w ? parallel(reviewLenses.map(l => () => {
    const rf = `${OUT}/reviews/${f.name}.${l.key}.md`
    const done = ((A.reviewsDone || {})[f.name] || []).includes(l.key)
    if (done) return Promise.resolve({ file: rf, lens: l.key, findings: [], cached: true })
    return agent(`${CONTEXT}
${l.text}
TASK: Review "${OUT}/${f.name}" (read it fully). Its specification: ${f.spec}
To save tokens, do NOT read the whole spine: consult only spine section(s) ${f.sec} of "${SPINE}" (locate them with grep -n '^## S' and read those line ranges) and the specific notes you need.
Report concrete findings with severity, location, issue and exact fix. Do not edit the plan file.
SAVE YOUR WORK: as your final step, write all findings to "${rf}" as a markdown table (#, severity, location, issue, fix) and make the very last line exactly: <!-- review complete -->`, { label: `review:${l.key}:${f.name}`, phase: 'Review', schema: FINDINGS_SCHEMA })
  })).then(rs => (rs.every(Boolean) ? { w, reviews: rs } : null)) : null,
  (r, f) => r ? agent(`${CONTEXT}
TASK: Revise "${OUT}/${f.name}" in place by applying the review findings saved in "${OUT}/reviews/${f.name}.accuracy.md" and "${OUT}/reviews/${f.name}.quality.md" (read both fully). An earlier revision attempt may have been interrupted part-way, so some findings may already be applied: check the current text before each change. Fix every critical and major finding; apply minor ones where they help. To save tokens, consult only spine section(s) ${f.sec} of "${SPINE}" (grep -n '^## S' to find them) when you need to check the design. When done, set the first line to <!-- stage3-status: revised -->. If you reject a finding, list it with the reason in your return notes.
Return file, word count, works cited, IDs used, notes.`, { label: `revise:${f.name}`, phase: 'Revise', schema: WRITE_SCHEMA }) : null,
)
const written = perFile.filter(Boolean)
log(`Revised this run: ${written.map(w => w.file).join(', ') || 'none'}`)

// Guard: never advance to cross-file stages unless every plan file reached "revised".
// (A usage-limit stop makes agents return null; stopping here keeps status lines truthful.)
const revisedNow = new Set(perFile.map((r, i) => (r ? todo[i].name : null)).filter(Boolean))
const notReady = FILES.map(f => f.name).filter(n => !atLeast(n, 'revised') && !revisedNow.has(n))
if (notReady.length) {
  log(`STOPPING EARLY: not yet revised: ${notReady.join(', ')}. Resume with args.state from the status lines.`)
  return { incomplete: notReady, revised_this_run: [...revisedNow] }
}

phase('Consistency')
const CONS_SCHEMA = {
  type: 'object',
  properties: {
    issues: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          files: { type: 'array', items: { type: 'string' } },
          issue: { type: 'string' },
          canonical_value: { type: 'string', description: 'the correct value per the spine' },
          fix_instructions: { type: 'string' },
        },
        required: ['files', 'issue', 'canonical_value', 'fix_instructions'],
      },
    },
  },
  required: ['issues'],
}
let nIssues = 0
if (!A.consistencyDone) {
  const cons = await agent(`${CONTEXT}
TASK: Cross-file consistency check. Read the spine "${SPINE}" and every staged plan file in "${OUT}/" (01-08). Find every inconsistency between files or with the spine: hypothesis IDs and wording, cell/condition names and definitions, role names, defect IDs, run counts, worker-hours, US$ budgets, week numbers and dates, gate names, venue/deadline facts, family names, metric definitions and thresholds, glossary entries vs usage, file cross-links pointing to missing anchors, and duplicated content that contradicts itself. For each issue give the files (file names only), the issue, the canonical value per the spine, and exact fix instructions per file.`, { label: 'consistency-check', phase: 'Consistency', schema: CONS_SCHEMA })
  const issues = (cons && cons.issues) || []
  nIssues = issues.length
  const byFile = {}
  for (const i of issues) for (const f of i.files) { const k = f.split('/').pop(); (byFile[k] = byFile[k] || []).push(i) }
  log(`Consistency issues: ${issues.length} across ${Object.keys(byFile).length} files`)
  if (!cons) {
    log('STOPPING EARLY: consistency checker did not finish. Resume with the same args.')
    return { incomplete: ['consistency-check'] }
  }
  const allNames = FILES.map(f => f.name)
  const fixed = await parallel(allNames.map(fname => () => agent(`${CONTEXT}
TASK: Apply these cross-file consistency fixes to "${OUT}/${fname}" in place (only the parts concerning this file; if the list is empty, make no content change). Use the canonical values given. Do not introduce new inconsistencies. Then set the first line to <!-- stage3-status: consistent -->.
ISSUES (JSON): ${JSON.stringify(byFile[fname] || [])}
Return file, word count, works cited, IDs used, notes.`, { label: `fix:${fname}`, phase: 'Consistency', schema: WRITE_SCHEMA })))
  const unfixed = allNames.filter((n, i) => !fixed[i])
  if (unfixed.length) {
    log(`STOPPING EARLY: consistency fixes unfinished for ${unfixed.join(', ')}. Resume without consistencyDone; the checker reruns.`)
    return { incomplete: unfixed.map(n => 'fix:' + n), consistency_issues: nIssues }
  }
}

phase('README')
if (!A.refsDone) {
  const refs = await agent(`${CONTEXT}
TASK: Write "${OUT}/09_references.md" (first line <!-- stage3-status: final -->). ${REF_SPEC}
Scan "${OUT}"/0*.md for every citation. Return file, word count, works cited, IDs used, notes (list any citation you could not source).`, { label: 'write:09_references.md', phase: 'README', schema: WRITE_SCHEMA })
  if (!refs) { log('STOPPING EARLY: references unfinished. Resume with consistencyDone: true.'); return { incomplete: ['09_references.md'] } }
}
if (!A.readmeDone) {
  const readme = await agent(`${CONTEXT}
TASK: Write "${OUT}/README.md" (first line <!-- stage3-status: final -->). ${README_SPEC}
Read the spine, the brief and ALL staged files in "${OUT}/" first. Return file, word count, works cited, IDs used, notes.`, { label: 'write:README.md', phase: 'README', schema: WRITE_SCHEMA })
  if (!readme) { log('STOPPING EARLY: README unfinished. Resume with consistencyDone and refsDone true.'); return { incomplete: ['README.md'] } }
}

phase('Final check')
const COVER_SCHEMA = {
  type: 'object',
  properties: {
    verdict: { type: 'string' },
    uncovered: { type: 'array', items: { type: 'string' } },
    broken_links: { type: 'array', items: { type: 'string' } },
    factual_errors: { type: 'array', items: { type: 'string' } },
    fixes_applied: { type: 'array', items: { type: 'string' } },
  },
  required: ['verdict', 'uncovered', 'broken_links', 'factual_errors', 'fixes_applied'],
}
// Sequential on purpose: both agents may edit the same staged files.
const factCheck = A.factDone ? null : await agent(`${CONTEXT}
TASK: Final factual spot-check, with authority to fix. Sample at least 30 high-stakes facts across "${OUT}"/*.md (Nature paper details and numbers, UniGen numbers, Stage 2 numbers like 0/6 vs 6/6 and job timings, Unity API/package names, asset licences, venue dates/page limits, run-count and worker-hour arithmetic) and verify each against the notes (and WebFetch for a few URLs in 09_references.md). Fix any error in place with targeted edits (keep status lines). Report what you checked, found and fixed.`, { label: 'final:fact-check', phase: 'Final check', schema: COVER_SCHEMA })
if (!A.factDone && !factCheck) { log('STOPPING EARLY: fact-check unfinished. Resume with consistencyDone, refsDone, readmeDone true.'); return { incomplete: ['final:fact-check'] } }
const coverage = A.coverageDone ? null : await agent(`${CONTEXT}
TASK: Final coverage and link check, with authority to fix. (1) Go through "${BRIEF}" sentence by sentence; for each request, find where the staged plan in "${OUT}/" answers it concretely; if any is answered only vaguely or not at all, FIX it by editing the most appropriate file (small targeted additions) and update README's coverage matrix. (2) Check every relative link and anchor in all staged files resolves: sibling files and GitHub-style heading anchors in "${OUT}/", and research/notes/X.md links against "${NOTES}/X.md". Fix broken ones. Keep status lines. Report what you found and fixed.`, { label: 'final:coverage-links', phase: 'Final check', schema: COVER_SCHEMA })

return { revised_this_run: written.map(w => ({ file: w.file, words: w.words, notes: w.notes })), consistency_issues: nIssues, factCheck, coverage }
```
