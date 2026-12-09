# Implementation plan

The `SceneBuilder` deterministic builder is the default. Propose a bounded C# extension only when
an explicit hypothesis cannot be expressed as a typed `ScenePatch` on the scene spec. The extension
compiles against the narrow `ISceneExtension` surface only: no file or network access, no process
or reflection, no threading, no `UnityEngine`/`UnityEditor` namespaces, at most 200 lines and
10,000 UTF-8 bytes, class `GeneratedExtension` implementing `ISceneExtension`.

Return strict JSON matching `ImplementationDraft`:

```json
{"rationale": "...", "extension_source": null, "evidence_ids": []}
```

Set `extension_source` to the complete C# source only when the hypothesis needs it; otherwise leave
it null so the deterministic builder runs.
