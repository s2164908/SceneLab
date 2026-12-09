"""One locked-price test call for a stage 3 model (S3-B19 acceptance: "one locked-price test call").

Sends one tiny request to the role's model with the role's effort through the adapter of the
model's provider (no sampling parameters, SDK retries off), and checks that the cost computed from
the response's usage at the locked rates of ``config/models.stage3.lock.json`` stays within
``--budget-usd``.  Since DEC-43 every stage 3 role runs on Claude Haiku 5.5 through Anthropic's API.
It refuses to call while the lock's rates are not operator-verified, the model is not approved, or
the provider's credential is not set (``ANTHROPIC_API_KEY`` in ``.env``, read through
``uv run --env-file``); the call passes the monthly spend guard; and it writes ``price_check.json``
either way, so a blocked check is recorded too.

    uv run --frozen --env-file <repo>/.env python scripts/stage3_price_check.py --role offline_judge \\
        --budget-usd 0.01 --out artifacts/stage3-price-check-r1
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from scenelab.models.adapters import ProviderError, ProviderRequest
from scenelab.models.monthly_budget import MonthlyBudgetExhausted, MonthlySpendGuard
from scenelab.models.stage3_lock import Stage3Lock, call_cost_usd, load_stage3_lock, worst_case_usd
from scenelab.runs_v2.provider import adapter_for
from scenelab.runs_v2.turns import ENDPOINTS

PROMPT = "Reply with the single word OK."
SYSTEM = "You are a connectivity check. Answer with one word."
MAX_OUTPUT = 256  # room for the model's reasoning, which is billed as output, at low cost


def run_check(
    lock: Stage3Lock,
    role_name: str,
    budget_usd: Decimal,
    adapter: Any | None,
    guard: MonthlySpendGuard | None = None,
) -> dict[str, Any]:
    role = lock.roles[role_name]
    model = lock.model(role.model_id)
    source = lock.price_sources[model.price_source]
    report: dict[str, Any] = {
        "schema_version": "1.0",
        "role": role_name,
        "model_id": model.model_id,
        "effort": role.effort,
        "lock_sha256": lock.sha256(),
        "budget_usd": str(budget_usd),
        "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    reserve = worst_case_usd(model, prompt_tokens=200, max_output_tokens=MAX_OUTPUT)
    report["reserved_usd"] = str(reserve)
    if not source.verified_by_operator:
        return report | {
            "status": "blocked",
            "reason": "the stage 3 lock's rates are not operator-verified",
        }
    if reserve > budget_usd:
        return report | {"status": "blocked", "reason": "the worst case exceeds --budget-usd"}
    if not model.approved:
        return report | {"status": "blocked", "reason": f"{model.model_id} is not approved"}
    if adapter is None:
        credential = ENDPOINTS[model.provider][0]
        if not os.environ.get(credential):
            return report | {"status": "blocked", "reason": f"no {credential} in the environment"}
        adapter = adapter_for(model)
    held = None
    if guard is not None:
        try:
            held = guard.reserve(reserve, source=f"price-check:{role_name}")
        except MonthlyBudgetExhausted as exc:
            return report | {"status": "blocked", "reason": exc.message}
    try:
        result = adapter.complete(
            ProviderRequest(
                model_id=model.model_id,
                system=SYSTEM,
                user_text=PROMPT,
                max_output_tokens=MAX_OUTPUT,
                effort=role.effort,
                timeout_s=120.0,
            )
        )
    except ProviderError as exc:
        # A rejection bills nothing; an indeterminate call is booked at its reservation.
        if held is not None:
            guard.settle(held, reserve)  # type: ignore[union-attr]
        return report | {
            "status": "failed",
            "reason": type(exc).__name__,
            "charged_usd": str(reserve),
        }
    cost = call_cost_usd(
        model, input_tokens=result.input_tokens or 0, output_tokens=result.output_tokens or 0
    )
    if held is not None:
        guard.settle(held, cost)  # type: ignore[union-attr]
    ok = cost <= budget_usd and result.stop_reason in ("end_turn", "max_tokens")
    return report | {
        "status": "passed" if ok else "failed",
        "served_model": result.served_model,
        "request_id": result.request_id,
        "stop_reason": result.stop_reason,
        "input_tokens": result.input_tokens,
        "output_tokens": result.output_tokens,
        "cost_usd": str(cost),
        "text": result.text[:40],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--role", default="offline_judge")
    parser.add_argument("--budget-usd", type=Decimal, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.budget_usd <= 0:
        parser.error("--budget-usd must be positive")
    report = run_check(
        load_stage3_lock(), args.role, args.budget_usd, None, MonthlySpendGuard.from_env()
    )
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "price_check.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", newline="\n"
    )
    print(json.dumps({k: report.get(k) for k in ("status", "reason", "cost_usd")}))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
