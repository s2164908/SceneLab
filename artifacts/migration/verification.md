# Migration handoff verification — 2026-10-04

This is historical **source-host** evidence for the Linux/RTX 3060 migration. The target was not
accessed. It is not evidence of licensed Unity execution, real rendering or production deployment.
Feature implementation is paused for the move.

## Source environment

- macOS arm64, MacBook Air M4, 16 GB RAM; checkout on external SSD.
- Python 3.12.15; uv 0.12.23; Node v24.21.0.
- Real disposable PostgreSQL 16.2 supplied by `pgserver`; random per-test schemas and explicit
  initial Alembic migration. No production database or model credential was used.
- Redis tests use fakeredis; S3 tests use moto/local fixtures; Unity runtime tests use controlled
  synthetic executables, sources and rendered fixture files.
- Base revision before this handoff: `b20934a23400ac0ee23b0c6f9fa7ad2e5ae15fd0`.
  The commit containing this record is the handoff revision; record its SHA on Linux with
  `git rev-parse HEAD`. Source/migration hashes are in [`source-hashes.json`](source-hashes.json).

## Fresh final verification

Executed after the persistence/runtime review fixes and portable temporary-path change:

| Command | Observed result |
|---|---|
| `.venv/bin/python -m pytest tests -q` | **306 passed in 23.66 s**; no skips, failures or setup errors. |
| `.venv/bin/ruff check src tests scripts migrations` | All checks passed. |
| `.venv/bin/ruff format --check src tests scripts migrations` | 84 files already formatted. |
| `.venv/bin/mypy src` | No issues in 42 source files. |
| `.venv/bin/scenelab export-schemas --check` | `stale: []`. |
| `.venv/bin/scenelab model-canary --mock --out var/migration/model-canary` | `status: mock_only`, `reason: null`; no live calls. |

The commands use the installed frozen-lock virtual environment. Equivalent Linux `uv run --frozen`
commands are in the README. Full pytest output is saved in [`pytest-output.txt`](pytest-output.txt).
The source macOS sandbox denies the process inspection used by `pgserver`; the full suite ran
with approved test-runner escalation. Earlier sandbox setup errors are superseded by this successful
run. No claim is made that Linux needs the same escalation.

There are 46 persistence/API cases and 52 runtime cases within the 306-test suite. Their fidelity
differs: persistence uses actual PostgreSQL, while runtime uses synthetic executables/templates.
[`../persistence/`](../persistence/) retains migration/idempotency/restart/API sample evidence.

## Review fixes included

Independent persistence review confirmed fixes for cross-run attribution constraints, invalid
PostgreSQL JSON text (NUL/invalid UTF-8), and idempotent retries after policy/registry changes.
Mutation snapshots and terminal reasons share the same text validation. API database failures
produce a sanitized typed envelope. Candidate creation checks the database deadline under lock.

Independent runtime review confirmed after-launch executable hashes; no-follow contained regular
evidence reads; validation/hashing of the same byte snapshot; bounded cleanup of owned POSIX
process groups; typed read/report-write failures; and rejection of a late unsafe report path.
Regression fixtures preserve unrelated processes and external target bytes. Windows launch fails
closed until a verified process-tree supervisor exists. Source presence is only a preflight check;
actual compilation/entrypoint/test/render validity remains a real Unity gate.

The PostgreSQL test fixture now uses platform temp handling (`tempfile`, honoring `TMPDIR`),
instead of a hardcoded macOS `/private/tmp`. Target Linux setup still requires a supported
architecture, writable short local temp paths and rerunning the suite as a normal user.

Read-only Linux handoff review checked commands, tool boundaries, runtime fields, service scope
and the pending checklist. The handoff is published on `main`, matching the README clone command.

## Unverified and pending

- Actual Linux tool installation, NVIDIA driver/display setup, service containers and API deployment.
- Unity account activation/licence entitlement, complete owned URP smoke template, exact native
  runtime/package pins, actual EditMode/PlayMode execution and RGB/HDR capture: T00/S0/H1a.
- Reference scene, full worker/lease/scheduler pipeline and process cancellation reconciliation.
- Live model credential/rates/spend canaries; actual n8n import and terminal result/callback wiring.
- Real calibration, repair/replay/evaluation/recovery/isolation/release gates and optional pilot.

Fill the [human checklist](../../docs/human_review_checklist.md), then save new Linux and real-gate
evidence. Historical source-host tests do not discharge those prerequisites.
