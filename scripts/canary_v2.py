"""Run the differential canary of the leakage audit (S3-B17; ``scenelab.eval.canary``).

Asks every stage 3 role, under its study system text and under a neutral prompt, which defect is
present in each canary item, on the locked model (Claude Haiku 5.5 since DEC-43) behind the monthly
spend guard, and writes ``reports/canary_v2.json``.  About a thousand short calls (US$2 to 3).

    uv run --frozen --env-file .env python scripts/canary_v2.py --out reports/canary_v2.json
"""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

from scenelab.contracts.common import sha256_hex
from scenelab.eval import canary
from scenelab.paths import repo_root
from scenelab.runs_v2.ma_roles import RoleCall
from scenelab.runs_v2.provider import jsonl_sink, locked_model_call

EFFORT = "high"
MAX_OUTPUT_TOKENS = 16384


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=repo_root() / "reports" / "canary_v2.json")
    parser.add_argument("--calls-log", type=Path, default=None, help="every call, as JSON lines")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args(argv)
    root = repo_root()
    items = canary.build_items(root)
    sink = jsonl_sink(args.calls_log) if args.calls_log else None
    model = locked_model_call(sink=sink)

    def ask(role: str, prompt: str, system: str, user: str) -> tuple[str, Decimal]:
        call = RoleCall(
            f"canary:{prompt}",
            sha256_hex(system.encode()),
            system,
            [{"type": "text", "text": user}],
            EFFORT,
            MAX_OUTPUT_TOKENS,
        )
        raw, cost = model(call)
        return raw, cost.usd

    asked = canary.run(items, ask, workers=args.workers)
    body = canary.report(items, asked, canary.study_systems()) | {
        "model_id": model.model.model_id,
        "effort": EFFORT,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(body, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({k: body[k] for k in ("verdict", "library_pairs", "calls", "usd")}))
    for row in body["roles"]:
        print(json.dumps(row, sort_keys=True))
    return 0 if body["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
