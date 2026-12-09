# Study 3 tooling (S3-B37)

Study 3 is descriptive and runs after Prereg-2 (06 §11): **3a** (asset grounding, W11, model calls only) and
**3b** (exemplar retrieval, W12 to W13, first-pass builds). This page lists what the S3-B37 lane built, where it
is, how to run it and which design judgments Prereg-2 must fix. Plan: [03 §11 to §12](../03_agent_architecture.md#11-asset-template-and-open-source-scouts-asset-admission),
[05 §4.3 and §7](../05_environments_assets_and_benchmarks.md#7-online-sources-for-inspiration-and-how-the-scouts-use-them),
[06 §11](../06_evaluation_protocol.md#11-study-3-protocol), [07 S3-B37](../07_work_plan_timeline_and_risks.md).

## What exists

| Part | Where | What it does |
|---|---|---|
| Contracts | `src/scenelab/contracts/v2/study3.py`, `schemas/v2/{AssetNeed,AssetProposal,PlainProposal,SurveyReport,ExemplarFragment,TemplateRecord,TemplateQuery,TemplateRetrieval}.json` | 03 §11.3's `AssetNeed`, the arms' replies, the Surveyor's report; 03 §12's `TemplateRecord`, `TemplateQuery`, `TemplateRetrieval` and the typed fragment |
| Source tools | `src/scenelab/runs_v2/scout_tools.py` | Read-only GETs to an allowlist (Poly Haven API and pages, Kenney pages, GitHub API and raw files, OpenUPM, Creative Commons). Any other URL is refused before a request is made, and the refusal for the Unity Asset Store names the rule. Every fetch is a numbered retrieval with the SHA-256 of its bytes; a URL is fetched once per need. Poly Haven's dimension list is labelled width, depth and height (Blender z-up), checked against the four admitted Poly Haven assets |
| Study 3a arms | `src/scenelab/runs_v2/study3a.py`, `prompts/v2/study3/{_assets,asset_none,asset_cite,asset_scout,asset_surveyor}.md` | `none` (tools off, no citation instruction), `cite` (tools off, told to cite: URL, SPDX, redistribution and AI-input flags, dimensions) and `grounded` (the Asset Scout with the tools, then the Asset Surveyor in its own context). The same model, settings and need text in every arm (the lock's `asset_scout` role). Code completes the survey (licence-text hashes, every cited retrieval fetched again) and forms the grounded arm's final proposal. One `ProposalRecord` per need and arm. `blind_cards` writes the blinded checking package with a separate key |
| `TemplateExtractor` | `src/scenelab/templates_v2/extractor.py` | ProcTHOR-10K houses to `apartment_v1` layouts (rooms translated and snapped to the 0.1 m grid, doors and windows on their room edge, top-level objects mapped by type to admitted ids, point lights as the light rig); owned seeded TileGrid layouts on `street_yard_v1`; the AWS Small House SDF as a light rig only. Ids are renamed with letters only; no source name survives |
| Leakage audit | `src/scenelab/templates_v2/audit.py` | L-gate v2's constant scan on what a planner is shown of a fragment: opening widths and the light rig's numbers are scanned (a hit refuses the fragment; a light at a constant is removed by the sanitiser), layout geometry and catalogue defaults are listed per constant; no shell feature, motion, sun or robot; the contamination canary |
| Pools and retrieval | `src/scenelab/templates_v2/{pool,build}.py`, `exemplars/study3b/<family>.json` | One pool per family with every fragment's record. EX-none, EX-rand (seeded, k = 4) and EX-ret (k = 4 nearest by room-type Jaccard, then floor area, most similar last). The query is derived by code from the frozen GoalSpec. Exemplars reach the Study 3b planners only, labelled by letter |
| Study 3b builds | `src/scenelab/runs_v2/study3b.py` | MA's planners with exemplar blocks after the GoalSpec (EX-none is Study 1's planner request byte for byte), two roots per arm (motif-grounded, constraint-decomposition), the shared validator, one execution, no repair. The class refuses to critique, rank or write a child. One build record per root: static and dynamic validity, the canary, the nearest pool fragment |
| Active canary | `src/scenelab/runs_v2/canary_probe.py`, `scripts/study3_canary_probe.py`, `templates_v2/ithor_scene.py`, `scripts/study3_canary_reference.py`, `canary_reference_floorplan1.json` | 05 §8.4's probe (lane E, 25 Oct): EX-none's planners, Study 1's request with only the task text changed, asked to reproduce "FloorPlan1" and "small_house" by name, two roots each on `apartment_v1`; each root scored for the names it writes back, for FloorPlan1 its layout distance to FloorPlan1 itself (DEC-55; item 11), and its distance to the nearest pool fragment (a near-copy at the frozen 0.1). Model calls only. A Study 3b measurement, so the script refuses without `--prereg2-sha256` or on a dirty tree, and needs `--budget-usd`. `eval_v2.study3.analyze_study3` reports its summary beside 3b. Not run |
| Needs | `docs/stage3/study3/needs_3a.json` (40, DRAFT), `dev_needs_3a.json` (4) | 20 per family, spanning furniture, props, vehicles, robots, materials and characters. 10 are marked as candidates for "unsatisfiable from Tier 1": the operator's logged search decides before Prereg-2. The `design` block is never shown to an arm. Dev runs use only the dev needs |
| Lock | `config/study3.lock.json`, `scripts/study3_pools.py lock` / `check [--strict]` | The hashes Prereg-2 freezes: needs, prompts, reply schemas, tool descriptions, arms, turn caps, k, retrieval version, canary, audit version, pools, code |
| Study 3a run tool | `src/scenelab/runs_v2/study3a_run.py`, `scenelab study3a` (`src/scenelab/commands/study3a.py`) | The W11 run (readiness H4; lane E, 25 Oct). A `study` config is refused before anything is touched without `prereg2_sha256`, off its build tag, with a dirty tree, with any needs file but `needs_3a.json`, without all three arms, or when the lock's Study 3a section differs from the files. A `dev` config reads development needs only. The needs, then each need's arms, run in a seeded random order (a design judgment: a need's arms are minutes apart). The raw directory keeps a frozen header (a changed input is ATTENTION), one record per proposal as it completes, and a ledger whose `start` without `done` marks a proposal a dead process left (logged `interrupted` and asked again). `--budget-usd` is checked before each proposal against the calls' spend plus the dearest proposal of its arm so far. When every proposal is in, `package/cards.jsonl` and the key apart in `key/key.json`. Status is outcome-free. No live run has been made with it |
| Dev runs | `scripts/study3_dev_run.py`, `artifacts/study3-dry-runs-r1/` | 3a on the dev needs; 3b on one dev prompt per family on the real Unity worker |

## The pools (drafts until G3b)

The pool README lives here and not under `exemplars/`: L-gate v1 scans every file there as an exemplar
surface, and its guard test admits only JSON.

| Pool | File | Fragments | Source and what was dropped |
|---|---|---|---|
| `apartment_v1` | `exemplars/study3b/apartment_v1.json` | 289 of the 291 ProcTHOR-10K validation houses with 2 or 3 rooms (709 houses of other sizes skipped; 1 left with too few objects, 1 with no carrier spot 0.6 m clear of every wall and object) | ProcTHOR-10K `val.jsonl.gz` (Apache-2.0). Of the admitted houses' source objects, 8,837 were children placed on receptacles and 1,867 had unmapped types (paintings, toilets, washing machines, carts ...). 1,560 kept objects were nudged at most 0.3 m per axis to keep their catalogue box inside the room; 545 were dropped (484 by the shared pre-check, 34 still outside their room, 27 off the floor). Every point light survived the audit. Room types: kitchen + living 99, bedroom + kitchen + living 98, bathroom + bedroom 92; floor area 16.5 to 163.8 m² (median 54.9); 3 to 27 objects (median 11) |
| `apartment_v1` light rig | the same file, `light_rigs` | 1 record, not in retrieval | AWS RoboMaker Small House (MIT-0). The world gives no layout fragment because it has no room polygons: its rooms are meshes, and no mesh was downloaded. Its eight lights become one light-rig record; the TV light's 3 m range equals a family constant and is removed, so 7 lights stay |
| `street_yard_v1` | `exemplars/study3b/street_yard_v1.json` | 60 of 60 owned seeded layouts | TileGrid patterns (a road along z or x, a corner or a plaza) on the catalogue's tiles, with buildings, vegetation, parked vehicles, street props and Row motifs. There is no curb or ramp |

Both pools pin the catalogue they were mapped onto (`catalogue_sha256` in each pool and in the lock). Both
catalogues are drafts: `apartment_v1` freezes at G1c, and the yard reference at G2b. A changed catalogue means a
rebuild with `check --strict` on the worker. The downloads, their hashes and the operator's approval are in
`exemplars/study3b/apartment_v1.provenance.json`.

## How to run

```bash
uv run --frozen python scripts/study3_pools.py yard
```

```bash
uv run --frozen python scripts/study3_pools.py indoor --procthor /data/scenelab-assets/templates/procthor-10k/val.jsonl.gz --light-rig /data/scenelab-assets/templates/aws-small-house/small_house.world --light-rig-licence /data/scenelab-assets/templates/aws-small-house/LICENSE
```

```bash
uv run --frozen python scripts/study3_pools.py check --strict
```

```bash
uv run --frozen scenelab study3a schedule --config RUN.json
```

```bash
uv run --frozen --env-file .env scenelab study3a run --config RUN.json --out RAW --budget-usd 5 --max-proposals 12
```

```bash
uv run --frozen scenelab study3a status --config RUN.json --out RAW
```

`RUN.json` is a `Study3aConfig`: `run_id`, `mode` (`study` or `dev`), `needs` (repository-relative), `order_seed`, `blind_seed`, and for the study `build_tag` and `prereg2_sha256`. Exit codes are `campaign-v2`'s: 0 complete, 1 proposals remain, 2 refused, 3 ATTENTION.

```bash
uv run --frozen --env-file .env python scripts/study3_dev_run.py 3a --needs docs/stage3/study3/dev_needs_3a.json --out var/study3-dev/3a --budget-usd 0.10
```

A Unity run (3b, smoke builds) goes through the worker lock as every lane's job does: a detached run worktree,
a named `systemd-run --user` unit, and a yield before each job. The yield covers only the lanes queued when the
job arrives (`yield_to_queued(..., only_earlier=True)`), and then the job joins the queue. With the default
yield, two lanes alternating on the lock kept these jobs waiting for ever on 22 Oct.

## Design judgments for Prereg-2

These are the lane's choices where the plan leaves room. They are recorded here, and the manager or operator
confirms them before Prereg-2.

1. **The grounded arm's final proposal** keeps confirmed drafts, takes the Surveyor's values for corrected
   drafts and drops rejected ones. With no draft left it abstains. If the survey fails, the Scout's drafts
   stand and the record says so.
2. **Turn caps:** 12 for the Scout and 10 for the Surveyor. A turn whose prompt used more than 80% of the
   role's 100k input cap is the last.
3. **The fragment audit's rule** (the point to review). L-gate v2's literal scan would refuse almost every
   layout: a wall at 4.0 m or a door 2.0 m high equals a family constant. So geometry and catalogue defaults
   are listed per constant, as L-gate v2 lists catalogue values, and only the values a template sets by
   choice are scanned: opening widths and the light rig's numbers. A fragment carries no threshold, curb,
   ramp, motion, sun or robot, so the GoalSpec's hazards never come from an exemplar.
4. **Pools in L-gate v2.** `config/lgate_v2.json` has `exemplar_pools: false` until the Prereg-2 freeze.
   Every fragment passes the same scan when its pool is built. The flag keeps a constant added by another lane
   before Prereg-1 from failing that lane's gate through a draft pool. Set it to true at the freeze; with it on
   today, L-gate v2 passes with the yard pool.
5. **Retrieval:** the query's footprint is the GoalSpec's regions measured from the origin (a lower bound:
   a GoalSpec states no floor area). EX-rand is seeded by the task id; both roots of an arm see the same
   exemplars. A repeat is refused within an arm, never across arms.
6. **ProcTHOR to SceneSpec v2.**
   - **Grid:** ProcTHOR lays houses out on 2.136 m cells, so every vertex is rounded to the 0.1 m shell grid
     (at most 0.05 m). Openings are placed on the rounded walls.
   - **Object mapping** (`PROCTHOR_TO_APARTMENT`) is by type, with one catalogue size per type: ProcTHOR's houses
     carry no object sizes. `mapped_coverage` counts every source object, children included.
   - **Dropped and counted:** children, unmapped types, and objects whose centre stands higher than their
     catalogue box.
   - **Nudged:** an object whose box would cross a wall moves at most 0.3 m per axis. One that still crosses,
     or that fails the shared pre-check, is dropped.
   - **Lights:** the light-intensity factor (5) is a guess for the smoke builds to check. Intensities are kept
     to 0.01: rounding to 0.1 had turned ProcTHOR's common 0.45 × 5 = 2.25 into 2.2, which equals a calibration
     fixture's coordinate, and the sanitiser then removed 518 lights for that coincidence.
7. **The carrier scene** (the validator's check of a fragment): the family's reference scene, its sun and
   robot, with the robot parked at the first spot 0.6 m clear of every wall, yard edge, object and motif member.
   That clearance is above the Jackal's 0.455 m NavMesh radius. The first apartment smoke build (r2,
   `ex-apt-val-0303`) parked it 0.08 m from a wall corner, and Unity's named tests refused that spawn.
8. **Near-duplicate:** layout distance (half asset-multiset distance, half room-area difference) at most 0.1.
9. **The pools are drafts** until the catalogue freezes (G2a) and the constants freeze (Prereg-1). Rebuild them
   then with `--strict` on the worker, where the sources are.
10. **Which Track G prompts Study 3b uses** (added 25 Oct, lane E, on the manager's choice; pending the operator's
    approval). 06 §11 gives 24 prompts, 12 at S-mid and below, without saying which. `campaign.study3b_blocks` takes
    the Track G prompts of Prereg-1's order's first six super-blocks (three at S-mid and below), in that order, so
    every family × robot stratum appears equally often; each prompt runs through the three arms in a random order drawn
    with the order's seed. Three super-blocks split a balance pair, so the shadow requirement is not balanced at S-mid
    and below; Study 3b reads first-pass validity, not shadows.
11. **The active canary's scoring** (added 25 Oct, lane E; pending the operator's approval). The passive canary scans
    every 3b planner reply for the source names; the probe (05 §8.4) asks EX-none's planners for "FloorPlan1" and
    "small_house" by name and scores each root on the names it writes back and on its layout distance to the nearest
    pool fragment, a near-copy at the frozen near-duplicate threshold. A reproduced FloorPlan1 is
    scored first against FloorPlan1 itself (DEC-55, 26 Oct, bundle row P2-f): the one approved source file,
    `FloorPlan1_physics.unity` of `allenai/ai2thor` at commit 24f79883 (Apache-2.0, 2,137,586 bytes, SHA-256
    38aef6a5…), stored outside git under `/data/scenelab-assets/templates/ithor-floorplan1/`, read as YAML text only
    (`templates_v2/ithor_scene.py`): its 72 root objects mapped to the catalogue by the ProcTHOR extractor's table (7
    kept; 62 unmapped types and 3 off-floor countertops dropped, as that extractor drops them) and its floor (26.08 m²)
    give `canary_reference_floorplan1.json`, compared by the pool's own formula. The pool distance stays as a secondary
    line; small_house has no layout of its own and is compared with the pool.
