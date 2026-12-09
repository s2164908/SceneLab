# A02 (Unity Starter Assets, Third Person 2.0.1) — licence evidence (local files only, no download)

Result: licence = Unity Companion License v1.4 (SPDX LicenseRef-Unity-Companion-License-1.4), Tier 2. Found in DEC-40 / T8 records.
The package ships no licence file (T8 record: the .unitypackage has 207 entries, none a licence); the Asset Store listing's
Overview names UCL v1.4, and the public text was recorded as a reference copy whose normalised body hashes identically.

| evidence | path (all in the repo at tag stage31-rc3 and at 002a0e58) | sha256 (file) | git blob |
|---|---|---|---|
| UCL v1.4 legal text, from https://unity.com/legal/licenses/unity-companion-license, retrieved 2026-10-15 | docs/stage3/assets/LICENSES/UCL-1.4_unity-public-page.txt | 32bfa0bc0b5d22d5455622d969cf9e34846f693c0baf9ecc1cad87f89db94965 | 242c1fc8048639b8b3cecba1db3d915038d47315 |
| T8 licence hash record (operator's import, filled 2026-10-19; package sha256 187ebcab…, 80,374,048 bytes; normalised UCL body sha256 0e091315…) | docs/stage3/assets/t8_starter_assets_licence_record.md | d9b1bbd88edd582dd02fe8ecfceed44865d98dccc7c5da51bf54100f0345ee10 | 3e856a87fe1cd9c45a4f7dee3f48b3518e308e50 |
| A02 package page (licence table, attribution line, DEC-40 note) | docs/stage3/assets/packages/A02-unity-starter-assets-thirdperson.md | 896b626456d768e11cf96a81a5e12a7aa3d4b656a2b597f3d9416ff0bc2193fc | 4c5685492b48fc0a61bb8ff9173ec59b9b06f036 |
| extracted-set hash record (repo copy) | docs/stage3/assets/a02_extracted_hashes.json | 4ee76aad1acc4625bc26302264c86735ef933103d8e192866e0ba3d5eeb69b8f | 4b423780f2d1f898886fb5021bec5cd4c8dbbe96 |
| admitted-bytes hash record (/data, read-only) | /data/scenelab-assets/admitted/unity-starter-assets-thirdperson.hashes.json | 1dc8d532b7d6ce970903dc2ad9bed840f9185a7f757b7526157dc6c97a0afbb5 | — |
| admission decision | docs/status.md, DEC-40 row (2026-10-19, operator) | — | — |

Attribution line (from the package page): "Starter Assets (First Person + Third Person | Character Controllers, version 2.0.1) by
Unity Technologies, used under the Unity Companion License v1.4 (the package ships no licence file; the Asset Store listing names
the licence and its public text is recorded in this folder)."

Open point recorded in DEC-40 and still open: the Store terms (4 Dec 2024) have no explicit carve-out for Provider-licensed (UCL)
assets, so Tier 2 status is uncertain under the plan's conservative reading (05 §6.4(a), optional OD-18 query, draft
docs/stage3/assets/od18_unity_query_draft.md). The /data/scenelab-assets/tools/notes.json "pending" mark reflects that open point.
