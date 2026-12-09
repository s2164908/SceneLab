# S3-B23 acceptance run (r2): SceneSpecV2Dto_RoundTrips_CanonicalFixture under real Unity

Run on the Linux worker on 2026-10-15 (20:43 to 20:48 local time, under the worker lock) by the E2 lane,
an AI agent session. The code was commit `21f00f7` on `ws-a/scenespec-v2-dto`, run by
`scripts/unity_v2_suite.py` under `config/runtime.lock.json` (Unity 6000.3.25f1, Vulkan, NVIDIA GeForce
RTX 3060 Laptop GPU). The v2 template `UnityProjectV2/` hashed to `83001c80520e...` (in `summary.json`).
There is one directory per canonical fixture: `fixtures/v2/scenes/{apartment,street_yard}_canonical.json`
with `fixtures/v2/catalogues/*_dev.json`. The runner filled `template_ref.template_sha256` with that hash
before the job.

**Result: passed, for both fixtures.**

| Fixture | Build (cold) | EditMode | DTO round trip |
|---|---|---|---|
| apartment | 62.5 s, success | 24 of 24 passed, none skipped | byte-identical (`dto_sha256` == `spec_sha256` == `c08f8aa4...`) |
| street_yard | 62.2 s, success | 24 of 24 passed, none skipped | byte-identical (`fb247858...`) |

- `build_phases.json`: ten phase records, P0 to P9, none failed. P0 verified the template and catalogue
  hashes. P2 has nothing pending; the others are `partial` (P9 `pending`), and each names the later
  backlog item that owns the missing part.
- `hierarchy.json`: every spec entity has its `obj:<id>`-style name and spec pointer, and every GameObject
  under the root is listed, with no missing scripts.
- `dto_roundtrip_report.json` and `editmode.xml`: the round trip and the NUnit results.
- `summary.json`: the runner's verdict (stages, test names, hashes).

It supersedes the failing first run, `../scenespec-v2-dto/` (Mono overflow handling and a test defect,
fixed in `21f00f7`). The editor logs and workspaces stayed on the worker.
