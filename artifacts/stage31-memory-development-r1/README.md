# Stage 3.1 development memory r1

The draft append-only ledger is stored outside git at
`/data/scenelab-stage31/memory/dev-memory-v2.jsonl` (mode 0600). It contains 23
DEC-62-permitted development records:

- 21 independently recomputed Stage 2 development outcomes from
  `artifacts/engineering-v1-df-r2/ledger.jsonl`;
- 2 typed repairs recomputed from 13 permitted Stage 3 v2 development `run_record.json`
  files.

The Stage 2 adapter reopens the exact source row named by `source_record_sha256` and verifies an
accepted result before returning its gates. The Stage 3 v2 adapter calls `RunRecordV2.recompute`.
No raw `io.jsonl`, held-out/validation, canonical, rehearsal, official, MEV, or Opus source is
used.

Checks run:

```text
uv run --frozen pytest tests/memory/test_recompute.py tests/memory/test_ingest.py \
  tests/memory/test_memory_cli.py -q
uv run --frozen scenelab memory audit \
  --ledger /data/scenelab-stage31/memory/dev-memory-v2.jsonl
```

The audit loads and verifies the entire hash chain; its only failing condition is the expected
`memory is not frozen` message. Freezing belongs to RC1 and is not performed here.
