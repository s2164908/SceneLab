#!/usr/bin/env python3
"""Probe: does the Messages API accept `output_config.format` (JSON schema) for our role schemas?

Sends tiny requests (max_tokens 64, effort low) so a schema rejection shows as a 400 and an accepted schema costs
a fraction of a cent.  Writes one JSON line per (model, schema) to --out.  Development only.

    uv run --frozen --env-file /home/user/Dev/projects/SceneLab/.env python scripts/stage31_structured_probe.py --out artifacts/stage31-structured-probe-r1/probe.jsonl
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import anthropic
from anthropic import transform_schema

from scenelab.contracts.v3.scene import SceneSpecV3
from scenelab.stage31.contracts import goal_model
from scenelab.stage31.factory import _reply_schema

PRICES = {  # USD per MTok (input, output) from the model lock rows
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-opus-5-5": (4.0, 20.0),
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", action="append", default=[])
    args = parser.parse_args()
    models = args.model or ["claude-haiku-5-5", "claude-opus-5-5"]
    goal = _reply_schema(
        goal_model(), system_fields=("goal_id", "prompt_sha256", "source_wordings")
    )
    schemas = {"goal": goal, "scene": SceneSpecV3.model_json_schema()}
    client = anthropic.Anthropic()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for model in models:
        for name, schema in schemas.items():
            sent = transform_schema(schema)
            row: dict[str, object] = {
                "model": model,
                "schema": name,
                "schema_bytes": len(json.dumps(sent)),
            }
            started = time.monotonic()
            try:
                message = client.messages.create(
                    model=model,
                    max_tokens=64,
                    output_config={
                        "effort": "low",
                        "format": {"type": "json_schema", "schema": sent},
                    },
                    messages=[
                        {
                            "role": "user",
                            "content": "Answer with the JSON the schema asks for, any plausible values.",
                        }
                    ],
                    timeout=120,
                )
                usage = message.usage
                price = PRICES[model]
                row.update(
                    accepted=True,
                    stop_reason=message.stop_reason,
                    input_tokens=usage.input_tokens,
                    output_tokens=usage.output_tokens,
                    usd=round(
                        (usage.input_tokens * price[0] + usage.output_tokens * price[1]) / 1e6, 6
                    ),
                )
            except anthropic.APIStatusError as exc:
                row.update(accepted=False, status=exc.status_code, error=str(exc)[:600])
            except Exception as exc:
                row.update(accepted=False, error=f"{type(exc).__name__}: {str(exc)[:400]}")
            row["seconds"] = round(time.monotonic() - started, 1)
            rows.append(row)
            print(json.dumps(row, sort_keys=True), flush=True)
    args.out.write_text(
        "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
