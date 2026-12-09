"""``scenelab model-canary``: one budgeted live text canary and (given real frames) one vision canary.

The command never reports success without a live provider answer: with an unverified price table or
no credential it writes ``canary.json`` with ``status: "blocked"`` and exits 1.  ``--mock`` runs the
identical plumbing against the offline mock provider and is labelled ``mock_only`` (exit 0 means the
plumbing works, not that a live provider was exercised).
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register
from scenelab.contracts.agents import MAX_OUTPUT_TOKENS, AgentRole, InvocationContext, VerifiedFrame
from scenelab.contracts.common import canonical_json_bytes, sha256_hex
from scenelab.contracts.errors import SceneLabError
from scenelab.models.adapters import MockAdapter
from scenelab.models.gateway import ModelGateway, build_gateway
from scenelab.models.ledger import InMemoryInvocationLedger
from scenelab.models.registry import ModelsLock, load_models_lock
from scenelab.paths import artifacts_dir

TEXT_SYSTEM = (
    "You are a connectivity canary. Reply with the JSON object requested by the schema: "
    'winner "tie" and a one-sentence reason.'
)
VISION_SYSTEM = (
    "You are a connectivity canary. Compare the supplied frames' overall brightness and reply with the "
    'JSON object requested by the schema: winner "tie" and a one-sentence reason.'
)


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--budget-usd", type=float, default=0.50, help="hard spend cap for the canary"
    )
    parser.add_argument(
        "--out", type=Path, default=None, help="output directory (default artifacts/model-canary)"
    )
    parser.add_argument(
        "--evidence-dir",
        type=Path,
        default=None,
        help="directory with frames/*.png for the vision canary",
    )
    parser.add_argument(
        "--mock", action="store_true", help="run the plumbing against the offline mock provider"
    )


def _context(role: AgentRole, key: str) -> InvocationContext:
    return InvocationContext(
        run_id=uuid4(),
        agent_role=role,
        idempotency_key=key,
        input_hashes={"canary": sha256_hex(key)},
        policy_version="canary",
        max_output_tokens=MAX_OUTPUT_TOKENS[role],
        deadline_at=datetime.now(UTC) + timedelta(minutes=5),
    )


def _frames(evidence_dir: Path | None) -> tuple[list[VerifiedFrame], str | None]:
    if evidence_dir is None:
        return [], "no --evidence-dir with real verified frames was supplied"
    frames: list[VerifiedFrame] = []
    for path in sorted((evidence_dir / "frames").glob("*_t*.png"))[:3]:
        if path.stem.endswith("_mask"):
            continue
        camera, _, t = path.stem.rpartition("_t")
        data = path.read_bytes()
        frames.append(VerifiedFrame(f"{camera}@t{t}", camera, float(t), data, sha256_hex(data)))
    return (frames, None) if frames else ([], f"no frames found under {evidence_dir}/frames")


def run_canary(
    lock: ModelsLock, *, budget_usd: float, mock: bool, evidence_dir: Path | None
) -> dict[str, Any]:
    provider = "mock"
    if not mock:
        provider = lock.approved_model(lock.role(AgentRole.RANKER).model_id).provider
    report: dict[str, Any] = {
        "schema_version": "1.0",
        "provider": provider,
        "price_table_sha256": lock.table_sha256,
        "price_table_verified_by_operator": lock.price_source.verified_by_operator,
        "price_source_url": lock.price_source.url,
        "budget_usd": budget_usd,
        "checks": {},
    }
    if not mock:
        try:
            lock.assert_live_ready()
        except SceneLabError as exc:
            return {**report, "status": "blocked", "reason": exc.message}
    ledger = InMemoryInvocationLedger(str(budget_usd))
    if mock:
        data = lock.model_dump(mode="json")
        for cfg in data["roles"].values():
            cfg.update(model_id="mock-model-v1", effort=None, temperature=None)
        lock = ModelsLock.model_validate(data)
        adapter = MockAdapter().default(
            MockAdapter.ok('{"winner": "tie", "reason": "mock canary"}')
        )
        gateway = ModelGateway(lock, ledger, {"mock": adapter})
    else:
        try:
            gateway = build_gateway(lock, ledger, live=True)
        except SceneLabError as exc:
            return {**report, "status": "blocked", "reason": exc.message}

    def attempt(name: str, call: Any) -> None:
        try:
            response = call()
            ok = response.output.get("winner") == "tie"
            report["checks"][name] = {
                "status": "passed" if ok else "failed",
                "model_id": response.model_id,
                "input_tokens": response.input_tokens,
                "output_tokens": response.output_tokens,
                "cost_usd": response.actual_cost_usd,
                "request_id": response.provider_request_id,
            }
        except SceneLabError as exc:
            report["checks"][name] = {
                "status": "blocked" if exc.code == "POLICY_DENIED" else "failed",
                "code": exc.code,
                "reason": exc.message,
            }

    attempt(
        "text",
        lambda: gateway.generate_text(
            AgentRole.RANKER,
            {"system": TEXT_SYSTEM, "input": {"task": "canary"}},
            _context(AgentRole.RANKER, "canary-text"),
        ),
    )
    frames, why_no_frames = _frames(evidence_dir)
    if frames:
        attempt(
            "vision",
            lambda: gateway.generate_vision(
                AgentRole.RANKER,
                {"system": VISION_SYSTEM, "input": {"task": "canary"}},
                frames,
                _context(AgentRole.RANKER, "canary-vision"),
            ),
        )
    else:
        report["checks"]["vision"] = {"status": "not_run", "reason": why_no_frames}
    report["ledger"] = [
        {
            "invocation_id": str(r.invocation_id),
            "role": r.role.value,
            "model_id": r.model_id,
            "status": r.status.value,
            "reserved_usd": float(r.reserved_usd),
            "actual_usd": float(r.actual_usd or 0),
            "input_tokens": r.input_tokens,
            "output_tokens": r.output_tokens,
            "prompt_hash": r.prompt_hash,
        }
        for r in ledger.records()
    ]
    report["spent_usd"] = float(ledger.spent)
    statuses = {c["status"] for c in report["checks"].values()}
    if "failed" in statuses or "blocked" in statuses:
        report["status"] = "failed"
    elif "not_run" in statuses:
        report["status"] = "incomplete"  # the text canary passed but the vision canary did not run
    else:
        report["status"] = "passed"
    if mock:
        report["status"] = (
            "mock_only" if report["status"] in ("passed", "incomplete") else report["status"]
        )
    return report


def _run(args: argparse.Namespace) -> int:
    if args.budget_usd <= 0:
        print("--budget-usd must be positive")
        return EXIT_INVALID
    out = args.out or (artifacts_dir() / "model-canary")
    out.mkdir(parents=True, exist_ok=True)
    report = run_canary(
        load_models_lock(),
        budget_usd=args.budget_usd,
        mock=args.mock,
        evidence_dir=args.evidence_dir,
    )
    (out / "canary.json").write_bytes(
        json.dumps(json.loads(canonical_json_bytes(report)), indent=2, sort_keys=True).encode()
        + b"\n"
    )
    emit(
        {
            "status": report["status"],
            "reason": report.get("reason"),
            "out": str(out / "canary.json"),
        }
    )
    return EXIT_OK if report["status"] in ("passed", "mock_only") else EXIT_FAILURE


register(
    Command(
        "model-canary",
        "Run a budgeted live text/vision model canary (blocked without a verified price table and credential).",
        _configure,
        _run,
    )
)
