# Stage 3 asset catalogue: admission packages (WS-F)

## In plain terms

Stage 3's two new scene families (the apartment and the street yard) are built from freely licensed
3D models: a real robot's description files, a walking human figure and a few dozen props, ground and
wall textures. This folder holds one admission package per model or kit. Each package says where the
files came from (exact version and hashes), what licence covers them (the licence text is kept here,
with its hash), what the files are, how big they are, and what they will be used for. The operator
reads each package and admits or rejects it; the Unity engineer (E2) imports only admitted assets.
The packages were prepared on 2026-10-15 by the stage 3 procurement lane, which is an AI agent (FB12).
**On 2026-10-15 the operator admitted 17 of them** (the Jackal, the CC0 humanoid fallback, the Kenney
kits and the Poly Haven models and textures), did not admit one, deferred one, and left the Starter
Assets humanoid pending its T8 import; see [Decisions recorded](#decisions-recorded-2026-10-15).

## Where things are, and why here

The plan does not fix a path for the catalogue manifest. It says each family bundle ships a
`catalogue.json`, `LICENSES/` and `ATTRIBUTION.md` (05 §6.2), and names a "catalogue manifest with
provenance and licence-text hashes" as the deliverable (07 §3.5). This draft lives under
`docs/stage3/assets/` and not under `config/` for three reasons: `config/` holds pinned inputs of the
held-out pilot (`runtime.lock.json`, `models.lock.json`, `policy.yaml`), which this work must not
touch or be confused with; the draft is an operator review document that belongs next to the plan it
implements; and it is not a runtime input until the catalogue bake. At the bake (S3-B28, S3-B34) E2
copies the admitted files into `UnityProjectV2/Assets/SceneLabV2/Catalogue/<asset_id>/` and writes
each family's `catalogue.json` there, whose hash enters the runtime lock. The original stage 2
project `UnityProject/` stays byte-identical, because the pilot's runtime lock pins its hash.

Third-party bytes are not committed here; only licence texts are. The downloads live on the worker's
data disk:

| Path | What |
|---|---|
| `/data/scenelab-assets/incoming/<slug>/` | Downloads for each package (archive, extracted files, inventory). Untrusted data: never executed |
| `/data/scenelab-assets/incoming/_licences/` | Licence pages and texts as fetched |
| `/data/scenelab-assets/considered/` | Downloads examined and not packaged (see [needs](needs.md)) |
| `/data/scenelab-assets/admitted/<slug>/` | Read-only copy of an admitted package, made by the operator; E2's source |
| `/data/scenelab-assets/tools/` | The lane's one-off builder and measurement scripts (read JSON and bytes only) |

| In this folder | What |
|---|---|
| [`catalogue_manifest_draft.json`](catalogue_manifest_draft.json) | The source of truth: every package, licence text, need, owned item, tool and exclusion |
| [`packages/`](packages/README.md) | One page per asset, rendered from the manifest, with the operator's admission block |
| [`needs.md`](needs.md) | The asset needs derived from the plan and confirmed with E2, each with a package or a stated gap |
| [`LICENSES/`](LICENSES/) | Licence texts and source licence statements (LF copies; both hashes recorded) |
| [`ATTRIBUTION.md`](ATTRIBUTION.md) | Draft attribution lines, trimmed to the admitted assets at the freeze |
| [`t8_starter_assets_licence_record.md`](t8_starter_assets_licence_record.md) | The T8 licence hash record for the Starter Assets humanoid (operator fills it in) |
| [`od18_unity_query_draft.md`](od18_unity_query_draft.md) | The optional OD-18 written question to Unity |
| [`emails/`](emails/) | The OD-10 mesh-licence emails to Clearpath and Unitree (the operator sends them) |

## Policy (DEC-35)

- Tier 1 (permissive: CC0, MIT, BSD, Apache; CC-BY with attribution) and Tier 2 (the Unity Companion
  License v1.4) only. Tier 3 (the standard Asset Store EULA, Quaternius, Mixamo, Synty, non-commercial
  and research-only terms) is excluded, as bytes and as parameter sources (05 §6.1).
- No agent queries, scrapes or downloads anything from the Unity Asset Store, by any route. Store
  pages may be named only as inspiration for a human. The Starter Assets humanoid is the operator's
  import at T8.
- Gates (03 §11.3, tightened by E2 on 2026-10-15): at most 20,000 triangles per mesh; textures at
  most 1,024 px (2,048 px only for ground tiles); per-family bundles under 150 MB (apartment) and
  200 MB (yard); FBX first, OBJ acceptable for static props, no glTF; a scale check (door about
  2.0 m, chair seat about 0.45 m); convex or compound colliders on movers; data only, never scripts.
- The lane prepares; the operator admits. An asset counts as admitted only when its `admission`
  record carries the decision, the operator's name and the date.

## How the packages were made

- Sources: kenney.nl kit pages (one zip download each), the Poly Haven public API (with a unique
  User-Agent, as its terms 2.4 require; 1K files only, each checked against the API's md5 and size),
  and GitHub at pinned commits (codeload archive or raw files). Every download went into its own
  empty directory under `/data/scenelab-assets/incoming/` and was hashed (sha256 per archive and per
  file). Archives were unpacked by a script that rejects absolute paths, `..`, links and devices.
- Nothing downloaded was executed. Shell scripts in the Jackal repository, HTML overviews and
  `.url` shortcuts in the Kenney zips and a notebook in the Unitree repository are listed as not
  imported. The Jackal xacro was read, not run (xacro evaluates `${...}` as Python); its expansion
  stays E2's offline step.
- Measurements: triangle counts and native sizes come from the glTF/GLB copies (JSON accessor
  counts and min/max through the node hierarchy), STL triangle counts from the STL headers, texture
  sizes from the PNG and JPEG headers. FBX files were not parsed; their counts are the glTF twin's.
- Licence texts were fetched from each source and stored in `LICENSES/` with LF line endings (the
  repository forces LF); the manifest records the hash of the bytes as fetched and of the repository
  copy. The Unity Companion License copy is text extracted from Unity's public licence page, a
  reference only: T8 hashes the licence file inside the package itself.

## The licence audit

```bash
uv run --frozen python scripts/stage3_assets.py audit --incoming
```

On 2026-10-15 it reports 20 packages, tiers 1 and 2 only, 15 licence texts, the downloaded bytes
verified: **0 errors, 5 warnings**. The warnings are five Unitree G1 meshes over the triangle cap
(package A20, deferred to EXT-4). The audit fails on a Tier 3 or unknown licence, an AI-input
restriction, a licence text whose hash changed, a non-data file in a package, a mesh or texture over
its cap (only a warning for a deferred asset), a need with neither a package nor a stated gap, an
admission without the operator's name and date, unpackaged bytes in the incoming area, and any
tracked repository file with a 3D or package extension that no owned or admitted record covers
("no Tier 3 bytes"). Without `--incoming` it runs the repository-side checks only; that is what
`tests/test_stage3_assets.py` runs in CI, together with `render --check`, which fails when a package
page is out of date with the manifest.

## Findings the plan should know

1. **Jackal footprint.** The URDF at 0.8.10 gives a 0.420 x 0.310 x 0.184 m chassis collision box
   and wheels at x = +-0.131 m, y = +-0.1878 m (r = 0.098 m, width 0.040 m): a footprint of about
   0.458 x 0.416 m and a half-diagonal of about 0.309 m. The plan's recalled 0.51 x 0.43 m chassis
   (half-diagonal 0.334 m, navigation radius about 0.39 m) does not match; by the plan's own rule
   the radius would be about 0.36 m. T2 decides from the imported geometry; D11's 0.334 m
   turn-sweep number would move with it (05 §5.1, §9.2). Sent to E2.
2. **No CC0 Kenney humanoid with a walk clip.** The current kenney.nl Animated Characters packs
   (Protagonists, Survivors, Retro) ship idle, run and jump only; Mini and Blocky Characters walk
   but have no forearm or hand bones. The recommended CC0 fallback is KayKit Adventurers (Rogue),
   which has a full humanoid skeleton and walking clips: a departure from 05 §5.2's "Kenney rigged
   character", which the operator accepted on 2026-10-15 (OD-11, fallback source).
3. **Carts and the bollard are owned primitives.** No Tier 1 cart under 20k triangles fits a 1.0 m
   door, and no kit has a bollard (05 §6.2 allows primitives).
4. **Bundle sizes fit.** With the KayKit humanoid (19.5 MB of FBX), the files to import come to about
   42 MB for the apartment (furniture, four Poly Haven models, the optional textures, the Jackal) and
   about 38 MB for the yard (the bench and bin, four Kenney kits, three ground textures, the Jackal),
   against caps of 150 MB and 200 MB. The Starter Assets files are measured at T8.

## Decisions recorded (2026-10-15)

The operator decided in the manager session ("Stage 3 implementation setup"), which relayed the
decisions to this lane; the lane recorded them in each package's admission block (operator, date,
note) and in the manifest's `decisions_recorded`.

| Decision | What it means |
|---|---|
| **Admitted:** A01 Jackal, A03 KayKit Rogue, A05-A09 Kenney kits, A10-A13 Poly Haven models, A14-A16 ground textures, A17-A19 optional indoor textures | Read-only copies are in `/data/scenelab-assets/admitted/<slug>/`; E2 imports from there into `UnityProjectV2/Assets/SceneLabV2/Catalogue/<id>/` (each admitted asset's `repo_prefix`) |
| **Not admitted:** A04 Kenney Animated Characters | No walk clip |
| **Deferred:** A20 Unitree G1 | Until EXT-4 triggers |
| **Pending T8:** A02 Starter Assets | The operator imports it into their Unity account and runs T8 ([record](t8_starter_assets_licence_record.md)) |
| **Tier 2 storage** | Starter Assets bytes stay outside git (`/data/scenelab-assets/`) and are copied into the workspace at build; the repository keeps only hashes and the licence record. The audit rejects any asset bytes in the repository outside an admitted asset's `repo_prefix`, and A02 has none |
| **OD-10** | The operator sends the [Clearpath email](emails/clearpath_jackal_mesh_licence.md) now; the [Unitree email](emails/unitree_mesh_licence.md) waits until EXT-4 triggers |
| **OD-11 (fallback)** | The CC0 humanoid fallback is KayKit Adventurers Rogue (A03), the departure from 05 §5.2 noted above. OD-11 itself (Starter Assets or the fallback) is still decided at G1a after T8 |

Still open: T8 and A02's admission; OD-11 at G1a (Fri 6 Nov); the optional
[OD-18 query to Unity](od18_unity_query_draft.md); Clearpath's answer (record it in A01's note).

## How to admit or reject a package

1. Read the package page. Edit its `admission` record in the manifest: `decision` (`admitted` or
   `rejected`), `operator`, `date`, a `note`; set the asset's `status` to the same word.
2. Re-render and audit, then commit on a `ws-f/` branch:

   ```bash
   uv run --frozen python scripts/stage3_assets.py render
   uv run --frozen python scripts/stage3_assets.py audit --incoming
   ```

3. For an admitted package, make the read-only copy E2 imports from (`<slug>` is the package's slug):

   ```bash
   mkdir -p /data/scenelab-assets/admitted && cp -a /data/scenelab-assets/incoming/<slug> /data/scenelab-assets/admitted/ && chmod -R a-w /data/scenelab-assets/admitted/<slug>
   ```

4. When E2 commits an admitted asset's files to the v2 project, the asset's `repo_prefix` in the
   manifest names that folder (for example `UnityProjectV2/Assets/SceneLabV2/Catalogue/A05`); the
   audit then accepts those files, and still rejects asset bytes anywhere else.

The catalogue freezes at G2a (Fri 27 Nov 2026): a later admission is a recorded deviation and never
enters Study 1 runs (03 §11.3).
