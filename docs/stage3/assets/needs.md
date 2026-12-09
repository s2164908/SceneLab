# Stage 3 asset needs

Derived from the plan (05 sections 4 to 7, 03 section 11, 07 section 3.5) and confirmed with the E2 lane on 2026-10-15. Rendered from [`catalogue_manifest_draft.json`](catalogue_manifest_draft.json); every need has a package or a stated gap (the audit checks this).

| Need | What | Plan | Family | Filled by | Gap or owned | E2 |
|---|---|---|---|---|---|---|
| N01 | Clearpath Jackal URDF and meshes | 05 §5.1, §6.2 | both | [A01](packages/A01-clearpath-jackal.md) | n/a | confirmed (noetic primary) |
| N02 | Kinematic humanoid avatar: humanoid rig, Avatar, Idle/Walk/Run clips, blend-tree controller | 05 §5.2, T8; OD-11 | both | [A02](packages/A02-unity-starter-assets-thirdperson.md), [A03](packages/A03-kaykit-adventurers.md), [A04](packages/A04-kenney-animated-characters-protagonists.md) | n/a | confirmed; A02 primary, CC0 fallback |
| N03 | Limb, forearm and hand capsules | 05 §5.2 | both | n/a | owned primitives (no asset needed) | confirmed |
| N04 | Outdoor pedestrian mesh and walk clip | 05 §4.3 | street_yard_v1 | [A02](packages/A02-unity-starter-assets-thirdperson.md), [A03](packages/A03-kaykit-adventurers.md) | n/a | reuses the OD-11 humanoid |
| N05 | Apartment furniture, about 20 props (table, shelf, bookcase, counter, stove, fridge, sofa, armchair, bed, desk, chair, lamp, rug, potted plant) | 05 §4.2, §6.2 | apartment_v1 | [A05](packages/A05-kenney-furniture-kit.md) | n/a | confirmed with the listed must-haves |
| N06 | 2-4 detailed shadow casters (armchair, table, shelf, planter) | 05 §6.2 | apartment_v1 | [A10](packages/A10-polyhaven-ArmChair_01.md), [A11](packages/A11-polyhaven-wooden_bookshelf_worn.md), [A12](packages/A12-polyhaven-round_wooden_table_02.md), [A13](packages/A13-polyhaven-planter_box_01.md) | n/a | confirmed |
| N07 | Planter for D11 (R14) and Row members | 05 §9.2 D11; 03 §11 | both | [A13](packages/A13-polyhaven-planter_box_01.md), [A07](packages/A07-kenney-city-kit-suburban.md), [A05](packages/A05-kenney-furniture-kit.md) | n/a | confirmed |
| N08 | Indoor cart (D6 cleaning cart; scripted mover) | 05 §4.2, §9.2 D6 | apartment_v1 | n/a | owned primitive: no CC0 cart under 20k tris narrower than a 1.0 m door (see owned) | CC0 if one exists, else owned |
| N09 | Parcel payload visual | 05 §8.2 | both | [A05](packages/A05-kenney-furniture-kit.md) | n/a | confirmed (cardboard box) |
| N10 | Room shell, doors, door leaves, windows, thresholds, indoor ramp | 05 §4.2 | apartment_v1 | n/a | owned (exact geometry) | confirmed owned |
| N11 | Indoor floor, wall and kitchen-tile textures | E2 request (optional) | apartment_v1 | [A17](packages/A17-polyhaven-laminate_floor_02.md), [A18](packages/A18-polyhaven-painted_plaster_wall.md), [A19](packages/A19-polyhaven-floor_tiles_06.md) | n/a | optional, lowest priority; flat colours are the core |
| N12 | Yard tile grid (roads, sidewalks) | 05 §4.3, §6.2 | street_yard_v1 | [A06](packages/A06-kenney-city-kit-roads.md) | n/a | confirmed |
| N13 | Curbs and ramps | 05 §4.3 | street_yard_v1 | n/a | owned prefabs | confirmed owned |
| N14 | Buildings and fences | 05 §4.3 | street_yard_v1 | [A07](packages/A07-kenney-city-kit-suburban.md), [A08](packages/A08-kenney-nature-kit.md) | n/a | confirmed |
| N15 | Trees and rocks | 05 §4.3 | street_yard_v1 | [A08](packages/A08-kenney-nature-kit.md), [A07](packages/A07-kenney-city-kit-suburban.md) | n/a | confirmed |
| N16 | Parked and scripted cars, the delivery van | 05 §4.3; E2 | street_yard_v1 | [A09](packages/A09-kenney-car-kit.md) | n/a | confirmed (delivery van added) |
| N17 | Yard props: bench, planter, lamp post (RR2), signs, bins, traffic cones, barrier | 05 §4.3, §8.2, §9.5 | street_yard_v1 | [A05](packages/A05-kenney-furniture-kit.md), [A06](packages/A06-kenney-city-kit-roads.md), [A07](packages/A07-kenney-city-kit-suburban.md), [A09](packages/A09-kenney-car-kit.md) | n/a | confirmed (cone added) |
| N18 | Gate (RR1 mover, closes at t = 10 s) | 05 §9.5 RR1 | street_yard_v1 | [A08](packages/A08-kenney-nature-kit.md) | n/a | Kenney fence gate if one exists (Nature Kit fence_gate) |
| N19 | Outdoor delivery cart and carts | 05 §4.3, §8.2 | street_yard_v1 | n/a | owned primitive (as N08) | as N08 |
| N20 | Ground textures at 1K: asphalt, pavement or concrete, grass | 05 §4.3, §6.2 | street_yard_v1 | [A14](packages/A14-polyhaven-asphalt_02.md), [A15](packages/A15-polyhaven-pavement_02.md), [A16](packages/A16-polyhaven-leafy_grass.md) | n/a | confirmed |
| N21 | Motif members: Row (chairs, planters, bollards, cones), AgainstWall (shelves, bookcases, counters), TileGrid (yard tiles) | 03 §12; 07 S3-B28 | both | [A05](packages/A05-kenney-furniture-kit.md), [A06](packages/A06-kenney-city-kit-roads.md), [A07](packages/A07-kenney-city-kit-suburban.md), [A09](packages/A09-kenney-car-kit.md), [A11](packages/A11-polyhaven-wooden_bookshelf_worn.md), [A13](packages/A13-polyhaven-planter_box_01.md) | bollard is owned | confirmed |
| N22 | Humanoid robot for EXT-4 (PD hold, exploratory) | 05 §5.4 | apartment_v1 | [A20](packages/A20-unitree-g1.md) | n/a | not asked (EXT-4 only) |
| N23 | Bundle licence texts (LICENSES/: CC0, BSD-3, Apache-2.0, UCL) and ATTRIBUTION | 05 §6.2 | both | n/a | met by LICENSES/ and ATTRIBUTION.md in this folder (not an asset) | n/a |

## Owned (no third-party asset)

| What | Family | Why |
|---|---|---|
| Room shells, walls, door openings, hinged door leaves, window openings, thresholds (0.03 m; 0.12 m only as D12b), indoor ramp feature | apartment_v1 | Exact spec-controlled geometry on a 0.1 m grid (05 §4.2); E2 wants no Kenney wall or door meshes |
| Curb prefabs (0.05 m; 0.12 m only as D12a), ramps (slope_deg), yard ground base tiles | street_yard_v1 | Spec-controlled step and slope hazards; Unity Terrain is never built (05 §4.3) |
| Carts (indoor cleaning cart, outdoor delivery cart) | both | No Tier 1 cart under 20k triangles fits a 1.0 m door: Poly Haven industrial_storage_cart is 18,902 tris but 1.60 x 1.10 m; tool_cart 29,394, CoffeeCart_01 27,659 and portable_welding_cart 29,418 tris exceed the cap; no Kenney kit has a cart. 05 §6.2 allows primitives. |
| Bollard | street_yard_v1 | No downloaded kit has one (E2 asked for one if available) |
| Limb, forearm and hand capsules of the humanoid | both | Owned colliders on the Limb layer (05 §5.2) |
| Motif programs Row, AgainstWall, TileGrid | both | Owned code; members come from A05-A09 and A10-A13 |

## Tooling (recorded, not catalogue assets)

| Tool | Version | Licence | Use |
|---|---|---|---|
| URDF-Importer (com.unity.robotics.urdf-importer) | v0.5.2 | Apache-2.0 | Offline import project only (T1-T3); its Urdf* scripts are stripped from baked prefabs (05 §5.1). Fork c66e442 if T2 fails (E2 to name the fork's repository). |
| AI Navigation (com.unity.ai.navigation) | 2.0.14 (current template lock; 2.0.16 is E2's decision at S3-B24/B25) | n/a | NavMesh baking in the template. A Unity registry package: its licence file is read from the package cache by E2, not fetched by the lane. |

## Considered and not packaged

| What | Where | Why |
|---|---|---|
| Kenney Animated Characters Survivors 1.x and Retro 1.x | /data/scenelab-assets/considered/ | Same model and the same idle/run/jump clips as A04; no walk clip |
| Kenney Mini Characters 1.0 and Blocky Characters 2.0 (CC0) | /data/scenelab-assets/considered/ | Have walk clips but no forearm, hand or lower-leg bones (6 to 8 nodes), so Avatar.isHuman and the hand capsules would fail |
| Poly Haven carts: industrial_storage_cart, tool_cart, CoffeeCart_01, portable_welding_cart | not downloaded | Over 20k triangles, or 1.10 m wide (cannot pass a 1.0 m door) |
| Poly Haven street_lamp_01 (30,610 tris), large_iron_gate (38,140), potted_plant_01/02 (96,030 / 69,806), concrete_road_barrier (80,776) | not downloaded | Over the 20k-triangle cap; Kenney equivalents are packaged |
| Clearpath Husky (husky/husky, BSD-3) | not downloaded | Higher-curb fallback only (05 §5.4); package on demand |

## Excluded sources (no bytes fetched)

| Source | Why |
|---|---|
| Unity Asset Store EULA packs, including free Unity packs (Terrain Sample Asset Pack, URP Terrain sample) | No redistribution; AI-input clause (05 §6.4) |
| Mixamo | No redistribution of raw files; ML exclusion |
| Robot Kyle | Deprecated |
| Unity Simulation Pro | Unity Industry licence |
| Sketchfab | Being wound down; OAuth downloads; high polycounts |
| Quaternius (including its animation libraries) | Licence forbids standalone redistribution |
| Synty | Paid; Asset Store EULA |
| AWSIM assets, Unity-RL-Playground motion data, cloisim samples | Non-commercial, research-only or unclear terms |
| AI2-THOR meshes, HM3D | Unverified provenance; research-only |
