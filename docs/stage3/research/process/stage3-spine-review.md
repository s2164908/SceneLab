# Workflow script: stage3-spine-review (resumable via args.skip, dry-run first)

Reviews `design/spine_v1.md` with three lenses. Each review is saved to `design/review_<lens>.md`, ending with `<!-- review complete -->`. A reviser then writes `design/spine_v2.md`, ending with `<!-- spine v2 complete -->`. **To resume:** launch first with `args: {"dryRun": true, "skip": [<lenses whose review file ends with the marker>]}`, check the returned plan, then launch for real with the same `skip`.

```js
export const meta = {
  name: 'stage3-spine-review',
  description: 'Resumable: three adversarial reviews of spine_v1 (findings saved to files), then one revision producing spine_v2',
  phases: [
    { title: 'Review', detail: '3 lens reviewers; each saves findings to design/review_<lens>.md' },
    { title: 'Revise', detail: 'apply findings -> design/spine_v2.md' },
  ],
}

// Resumable via args.skip = ["question_coverage", ...] for reviews whose files end with the completion marker.
const DUR = '/Users/user/Desktop/Stage 3 Plan/_working'
const NOTES = DUR + '/notes'
const DIG = DUR + '/notes/digest'
const DES = DUR + '/design'
const BRIEF = DUR + '/BRIEF.md'
const SPINE1 = DES + '/spine_v1.md'
const SKIP = (args && args.skip) || []

const CONTEXT = `
PROJECT CONTEXT. SceneLab is a research prototype that builds, executes, critiques, branches and repairs Unity 6.3 LTS (URP) scenes from a prompt. Stage 2 is assumed implemented (exit gates X1-X6 closed). The user asked for a Stage 3 plan that answers their research questions (verbatim in "${BRIEF}") and reaches a conference-letter level report. A design SPINE has been synthesised from four independent drafts and three judges: "${SPINE1}". Research notes are in "${NOTES}/" and digests in "${DIG}/"; the four drafts and the judges' verdicts are in "${DES}/" (draft_*.md, judging_and_progress.md). Today is 2026-10-15. PATHS CONTAIN SPACES: always quote them in shell commands. Write only the file you are told to write; modify nothing else.
`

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

const LENSES = [
  { key: 'question_coverage', text: "LENS: literal coverage of the user's research questions and of the deliverable structure. Go through the brief sentence by sentence and check each request is answered concretely (not just mentioned): Nature-paper inspirations; multi-agent adding scenes/objects/properties; hierarchical vs functional with Unity-grounded roles; Asset Store/templates/open-source search agents; why single agents are insufficient via failure modes framed as ablations; the case for each Nature-paper element incl. interactive refinement with shadows and collisions under motion; humanoid/wheeled robots indoor/outdoor with online assets; conference-letter report. Also check that every deliverable file (README, 01-09) has enough material in the spine, and that the spine is understandable (undefined IDs/acronyms, jargon without definition)." },
  { key: 'reviewer_two', text: "LENS: 'Reviewer 2' at IROS/RA-L trying to reject the eventual paper. Attack validity: confounds (compute, information, model family, leakage DEC-9), weak controls, underpowered or mis-specified statistics, judge validity, overclaiming, novelty versus Holodeck/LLMR/SceneCraft/SceneWeaver/UniGen, preregistration gaps, outcome definitions, multiple comparisons, and whether hypotheses are actually falsifiable with the planned n." },
  { key: 'feasibility_and_facts', text: "LENS: engineering feasibility and factual accuracy. Check Unity facts (URP shadow settings and the shadow-probe route, ArticulationBody/WheelCollider/NavMesh/Animator usage, batch-mode capture, Unity CLI/Pipeline, Asset Store EULA, licences of named assets), arithmetic (run counts x minutes = worker-hours; weeks; budgets; power figures), consistency of numbers across sections, the realism of the week-by-week plan on one laptop with two engineers over the December holidays, and dependencies on Stage 2 contracts. Spot-check against notes/digests and, where needed, WebSearch/WebFetch." },
]

phase('Review')
const todo = LENSES.filter(l => !SKIP.includes(l.key))
log(`Reviews to run: ${todo.map(l => l.key).join(', ') || 'none (all cached in files)'}`)
// DRY RUN (always first on a relaunch): report what would run, spawn no agents.
if (args && args.dryRun) return { dryRun: true, would_review: todo.map(l => l.key), skipped: SKIP, would_revise: true }
const reviews = await parallel(todo.map(l => () => agent(`${CONTEXT}
${l.text}
TASK: Critically review the Stage 3 design spine "${SPINE1}" (read it fully) against the brief, the digests and the notes. Report concrete findings with severity, section, the issue, evidence (quote or cite), and an exact fix. Prefer fewer, high-value findings over many trivial ones, but do not omit any critical or major issue. Do not edit the spine.
SAVE YOUR WORK: as your final step, write your verdict and all findings to "${DES}/review_${l.key}.md" as markdown (a short verdict paragraph, then one table row or subsection per finding with severity, section, issue, evidence, fix), and make the very last line of that file exactly: <!-- review complete -->`,
  { label: `review:${l.key}`, phase: 'Review', schema: REVIEW_SCHEMA })))
const failed = todo.filter((l, i) => !reviews[i]).map(l => l.key)
if (failed.length) {
  log(`STOPPING EARLY: reviews unfinished: ${failed.join(', ')}. Relaunch with args.skip listing the finished ones.`)
  return { incomplete: failed }
}

phase('Revise')
const revised = await agent(`${CONTEXT}
TASK: Revise the Stage 3 design spine. Read "${SPINE1}" fully, then read ALL three review files: "${DES}/review_question_coverage.md", "${DES}/review_reviewer_two.md", "${DES}/review_feasibility_and_facts.md". Fix every critical and major finding; apply minor ones where they improve correctness or clarity. If you reject a finding, say why. Re-check internal consistency (cell names, hypothesis IDs, run counts, worker-hours, weeks, dates, file names) after editing. Make sure every internal ID and acronym is defined in a glossary section. Write the complete revised spine (not a diff) to "${DES}/spine_v2.md" — write it in several appends (create the file with the first sections, then append) so partial progress survives an interruption — and end it with a section "S11 Review resolution" listing each finding from each of the three lenses (by lens) and how it was handled. The very last line must be exactly: <!-- spine v2 complete -->
Return the file path, a 300-word summary, the key decisions, and unresolved items.`,
  { label: 'revise-spine', phase: 'Revise', schema: {
    type: 'object',
    properties: { file: { type: 'string' }, summary: { type: 'string' }, decisions: { type: 'array', items: { type: 'string' } }, unresolved: { type: 'array', items: { type: 'string' } } },
    required: ['file', 'summary', 'decisions', 'unresolved'],
  } })
if (!revised) { log('STOPPING EARLY: revision unfinished. Relaunch with args.skip = all three lenses.'); return { incomplete: ['revise-spine'] } }
return { reviews: reviews.filter(Boolean).map(r => ({ lens: r.lens, verdict: r.verdict, n: r.findings.length, critical: r.findings.filter(f => f.severity === 'critical').length, major: r.findings.filter(f => f.severity === 'major').length })), revised }
```
