# Resolved findings: the logged evolution inputs replayed through the new rule (r1, 23 Oct 2026)

**Why.** In the audit lane's Bx3 dev run (`artifacts/track-r-baselines-dev-r1/b3-d15-r1/`), chain 1's repair passed every
gate. Evolution was then asked six times for a *refine* child, answered `debug` each time, and was refused each time. Chain 1
spent 8 calls on its single execution. Each ask showed 7 "live" findings filed on the seeded root:
- **4 blocking findings** about hard gates that now pass on the repaired parent: OB-PROX, `H.dyn_stuck`, `H.dyn_arrival`,
  `H.dyn_tipover`.
- **3 advisory notes:** OB-SHADOW and DM1a, which are soft and not evaluated, and a telemetry note.

They were live because a finding goes stale only when a field it depends on changes (03 §8.4), and these depend on
`/robots/jackal_0`, which the door fix did not touch. Evolution's hypothesis cited exactly the four ("reduce the tipover and
stall").

**The rule** (the manager's design judgment, 23 Oct; `contracts/v2/ledger.resolved`, Prereg-1 checklist §4): a *blocking*
finding whose gate *passes* on the parent's report, as the cell sees it, is resolved for that parent. Like a stale finding,
it leaves the live findings that feed evolution.
- **Per parent:** it stays live for a parent where the gate fails, and the ledger keeps every finding.
- **Unaffected:** advisory findings, findings naming no gate, and gates the cell does not see or that were not evaluated.
- **Grounds:** a refine child is defined by its parent having no visible failure (03 §9.1), and the gate, not the critic,
  decides pass or fail (03 §6, 05 §10.2).

**The replay** (`scripts/stage3_stale_findings_offline.py`, `results.json`): every evolution call that has an `io.jsonl` log,
22 calls in four runs (`ma-g-apartment-r14`, the replay dev run `ma-g-apartment-replays-r1`, `a-d15-r1`, `b3-d15-r1`). Each
call's logged live findings go through `ledger.resolved` with the parent's visible passing gates.

| | count |
|---|---|
| evolution calls | 22 |
| kind mismatches (asked refine, replied debug) | 6 (all Bx3 chain 1) |
| blocking findings shown / resolved by the rule | 54 / 25 |
| refine asks left with no blocking finding | 6 |
| kind mismatches left with no blocking finding | **6 of 6** |

All six refused refine asks would have been shown only the three advisory notes, so they would most likely have been saved.
That cannot be proved without asking the model again. MA's two logged runs showed no blocking finding about a passing gate.

**Coverage:**
- The Study 2 dry runs use construction roles, not evolution, and hold no ledger findings.
- The earlier dev runs (r4 to r12) have no `io.jsonl`.
- The replay dev run's `io.jsonl` is read from lane A's run worktree (it is 22 MB, not committed).
