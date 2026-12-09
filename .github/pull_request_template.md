## What and why

<!-- One coherent change. Name the workstream from docs/stage3_roadmap.md and the plan task it serves. -->

Workstream: WS? · Plan task: T??

## Evidence

<!-- The tests that fail without this change, and any real Unity, GPU or live-model run with the path of
its sanitised evidence under artifacts/. Say what was NOT verified. -->

## Checklist

- [ ] The checks in CONTRIBUTING.md pass (ruff, format, mypy on the win32, linux and darwin views, `export-schemas --check`, `verify-release`, `pytest tests -q`), and every skip states its reason
- [ ] The task's row in `docs/status.md` says what was and was not verified, or this change does not alter project state
- [ ] Real results are under `artifacts/` and listed in `artifacts/README.md`; nothing simulated is presented as real
- [ ] Generated files were regenerated, not edited by hand, and `artifacts/release-v1.json` was rebuilt last if a file it pins changed
- [ ] No secret, `.env` value or raw evidence is committed
