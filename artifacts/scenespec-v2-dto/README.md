# S3-B23 first real run (r1): the v2 builder and its EditMode suite

Run on the Linux worker on 2026-10-15 (19:03 to 19:07 local time, under the worker lock) by the E2 lane,
an AI agent session. The code was commit `fb1322b` on `ws-a/scenespec-v2-dto`, run by
`scripts/unity_v2_suite.py` under `config/runtime.lock.json` (Unity 6000.3.25f1, Vulkan, RTX 3060 Laptop).
There is one directory per canonical fixture (`fixtures/v2/scenes/*_canonical.json` with
`fixtures/v2/catalogues/*_dev.json`).

**Result: did not pass.** Both builds succeeded, cold, in 68.5 s and 69.9 s, with every phase P0 to P9
logged. `SceneSpecV2Dto_RoundTrips_CanonicalFixture` passed, and the DTO's `dto_roundtrip.json` was
byte-identical to the spec. Three of 24 EditMode tests failed in both runs, and the suite therefore failed:

- `Json_RejectsDuplicateKeysAndNonFiniteNumbers` and `Json_WritesFloatsAsPythonRepr(double.MaxValue)`
  failed because Mono's `double.Parse` (Unity's runtime) throws `OverflowException` for a value beyond
  float64 range, where CoreCLR, which the offline .NET check uses, returns infinity;
- `NavRole_DerivesLayerBakeAndObstacle` compared the spec's layer names (`shell`, `floor`,
  `furniture`) with the template's (`Shell`, `Support`, `Furniture`). That was a test defect.

Fixed in `21f00f7`. The passing re-run is `../scenespec-v2-dto-r2/`. Files: `summary.json` (the runner's
verdict), `build_receipt.json`, `build_phases.json`, `hierarchy.json`, `dto_roundtrip_report.json` and
`editmode.xml`. The editor logs and workspaces stayed on the worker.
