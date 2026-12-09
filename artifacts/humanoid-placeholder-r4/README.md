# S3-B26 acceptance run (r4): the humanoid placeholder's PlayMode suite passes

Run on the Linux worker on 2026-10-16 (01:26 to 01:30 local time, under the worker lock) by the E2 lane, an AI
agent session. The code was commit `8428c51` on `ws-a/humanoid`, run by `scripts/unity_v2_suite.py` under
`config/runtime.lock.json` (Unity 6000.3.25f1, Vulkan, NVIDIA GeForce RTX 3060 Laptop GPU): the street_yard
canonical fixture with `--playmode`, and the apartment canonical fixture for EditMode. The v2 template hashed
to `d94e6195...` (`summary.json`); the fixtures are those of `main` at the merge (their spec hashes differ from
r3's because E1's fixtures moved).

**Result: passed, for both fixtures.**

| Fixture | Build | EditMode | PlayMode (4 tests) | `ProjectSettings` changed by the job |
|---|---|---|---|---|
| street_yard | 61.6 s, success | 27 of 27, none skipped | 4 of 4 passed (27.0 s) | none |
| apartment | 56.8 s, success | 27 of 27, none skipped | not run | none |

It supersedes `../humanoid-placeholder-r3/` (3 of 4: no complete path through the 1.0 m doorway). The cause was
the bake, not the door rule: it used the default agent radius 0.5 m instead of r_h = 0.45 m (the diagnosis is
`../humanoid-doorway-sweep-r1/`); the fix is a registered NavMesh agent type, `humanoid_kin_v1`, in
`ProjectSettings/NavMeshAreas.asset`, which the job left byte-identical (`project_settings_changed` is empty,
so Unity accepted the hand-written entry as it stands).

`humanoid_placeholder.json` (street_yard), labelled placeholder (a capsule rig with a procedural walk, not the
admitted avatar):

- **Doorway:** a 1.0 m door (`max(1.0, 2 r_h + 0.10)` at r_h = 0.45 m) in a 0.02 m wall, a NavMesh baked for
  radius 0.45 m, height 1.8 m and a 0.025 m voxel (read back from the surface, asserted by the test): the
  humanoid walked through in 239 steps (4.78 s) with no limb penetration, and its smallest limb-to-wall margin
  was 0.145 m (the left hand against the north jamb), above the 0.05 m requirement (`margin_ok_0_05`).
- **Envelope:** 0.315 m on straight walking and 0.357 m on turns of up to 90 degrees, so the placeholder's
  measured r_h is 0.407 m (envelope + 0.05 m), inside the template's 0.45 m.
- **Replays:** two doorway walks, both arriving, took 239 steps and identical root traces
  (`trace_sha256` `b7078c8b...`).

The A03 qualification (`../humanoid-a03-qualification-r2/`) gives a wider envelope for the CC0 fallback avatar,
r_h = 0.567 m at the template height from the `Walking_A` clip on straight walking; the operator decides what
that means for the doors (05 section 5.2). `playmode.xml`, `editmode.xml`, `summary.json`, `build_receipt.json`,
`build_phases.json`, `hierarchy.json` and `dto_roundtrip_report.json` are as for S3-B23. The second doorway
sweep, `../humanoid-doorway-sweep-r2/`, maps door width against voxel size for this bake.
