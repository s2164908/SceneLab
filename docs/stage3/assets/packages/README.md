# Stage 3 asset admission packages

Rendered from [`../catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by `scripts/stage3_assets.py render`. See the [folder README](../README.md) for the policy, the workflow and what the operator decides.

| Package | Kind | Licence | Tier | Use | Recommendation | Status | Decision |
|---|---|---|---|---|---|---|---|
| [A01 Clearpath Jackal URDF and meshes (jackal_description 0.8.10)](A01-clearpath-jackal.md) | robot | BSD-3-Clause | 1 | apartment_v1, street_yard_v1 | admit | admitted | admitted |
| [A02 Unity Starter Assets: Third Person 2.0.1 (humanoid armature, Avatar, clips, Animator Controller)](A02-unity-starter-assets-thirdperson.md) | humanoid | LicenseRef-Unity-Companion-License-1.4 | 2 | apartment_v1, street_yard_v1 | admitted 2026-10-19 (DEC-40); the template humanoid for the apartment and yard families; A03 stays the qualified CC0 fallback | admitted | admitted |
| [A03 KayKit Character Pack: Adventurers 1.0, Rogue (CC0 humanoid fallback)](A03-kaykit-adventurers.md) | humanoid | CC0-1.0 | 1 | apartment_v1, street_yard_v1 | admit as the CC0 fallback (qualify in W1) | admitted | admitted |
| [A04 Kenney Animated Characters Protagonists 1.1 (plan-named CC0 fallback)](A04-kenney-animated-characters-protagonists.md) | humanoid | CC0-1.0 | 1 | both | do not admit unless A02 and A03 are both rejected | rejected | rejected |
| [A05 Kenney Furniture Kit 2.0 (34 selected models)](A05-kenney-furniture-kit.md) | prop_kit | CC0-1.0 | 1 | apartment_v1, street_yard_v1 | admit | admitted | admitted |
| [A06 Kenney City Kit (Roads) 2.2 (24 selected models)](A06-kenney-city-kit-roads.md) | prop_kit | CC0-1.0 | 1 | street_yard_v1 | admit | admitted | admitted |
| [A07 Kenney City Kit (Suburban) 2.0 (18 selected models)](A07-kenney-city-kit-suburban.md) | prop_kit | CC0-1.0 | 1 | street_yard_v1 | admit | admitted | admitted |
| [A08 Kenney Nature Kit 1.0 (14 selected models)](A08-kenney-nature-kit.md) | prop_kit | CC0-1.0 | 1 | street_yard_v1 | admit | admitted | admitted |
| [A09 Kenney Car Kit 3.1 (11 selected models)](A09-kenney-car-kit.md) | prop_kit | CC0-1.0 | 1 | street_yard_v1 | admit | admitted | admitted |
| [A10 Poly Haven ArmChair_01 (FBX 1K)](A10-polyhaven-ArmChair_01.md) | model | CC0-1.0 | 1 | apartment_v1 | admit | admitted | admitted |
| [A11 Poly Haven wooden_bookshelf_worn (FBX 1K)](A11-polyhaven-wooden_bookshelf_worn.md) | model | CC0-1.0 | 1 | apartment_v1 | admit | admitted | admitted |
| [A12 Poly Haven round_wooden_table_02 (FBX 1K)](A12-polyhaven-round_wooden_table_02.md) | model | CC0-1.0 | 1 | apartment_v1 | admit | admitted | admitted |
| [A13 Poly Haven planter_box_01 (FBX 1K)](A13-polyhaven-planter_box_01.md) | model | CC0-1.0 | 1 | apartment_v1 | admit | admitted | admitted |
| [A14 Poly Haven texture asphalt_02 (1K JPG maps)](A14-polyhaven-asphalt_02.md) | texture | CC0-1.0 | 1 | street_yard_v1 | admit | admitted | admitted |
| [A15 Poly Haven texture pavement_02 (1K JPG maps)](A15-polyhaven-pavement_02.md) | texture | CC0-1.0 | 1 | street_yard_v1 | admit | admitted | admitted |
| [A16 Poly Haven texture leafy_grass (1K JPG maps)](A16-polyhaven-leafy_grass.md) | texture | CC0-1.0 | 1 | street_yard_v1 | admit | admitted | admitted |
| [A17 Poly Haven texture laminate_floor_02 (1K JPG maps)](A17-polyhaven-laminate_floor_02.md) | texture | CC0-1.0 | 1 | apartment_v1 | admit only if E2 uses textured shells | admitted | admitted |
| [A18 Poly Haven texture painted_plaster_wall (1K JPG maps)](A18-polyhaven-painted_plaster_wall.md) | texture | CC0-1.0 | 1 | apartment_v1 | admit only if E2 uses textured shells | admitted | admitted |
| [A19 Poly Haven texture floor_tiles_06 (1K JPG maps)](A19-polyhaven-floor_tiles_06.md) | texture | CC0-1.0 | 1 | apartment_v1 | admit only if E2 uses textured shells | admitted | admitted |
| [A20 Unitree G1 23-DOF URDF and meshes (EXT-4 only)](A20-unitree-g1.md) | robot | BSD-3-Clause | 1 | apartment_v1 | defer: admit only if EXT-4 runs (capacity-triggered, 07 §9.5) | deferred | pending |
