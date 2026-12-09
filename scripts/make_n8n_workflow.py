"""Generate ``n8n/scenelab.workflow.json`` (plan T15).

n8n is only the *outer* control plane: it requests a run, reacts to the signed terminal callback and
presents the outcome. It owns no candidate search and no run state. The workflow embeds no secrets:
the API token lives in an n8n credential (referenced by id/name), the callback signing secret in the
environment variable ``SCENELAB_CALLBACK_SECRET_N8N`` (read with ``$env``; the n8n instance must allow
``NODE_FUNCTION_ALLOW_BUILTIN=crypto`` and env access in nodes).

The generated workflow has not been imported into a running n8n yet (n8n 2.41.6 is installed on
the Windows worker, but the import needs the operator credential and webhook URLs);
``tests/n8n`` validates the structure statically and executes the Code-node JavaScript under Node
against Python-signed samples.

    uv run python scripts/make_n8n_workflow.py            # write the file
    uv run python scripts/make_n8n_workflow.py --check    # fail if the file is stale
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path
from typing import Any

from scenelab.paths import repo_root

NS = uuid.UUID("5ce9e1ab-0000-4000-8000-00000000f015")
OUT = "n8n/scenelab.workflow.json"
API_CREDENTIAL = {
    "httpHeaderAuth": {"id": "scenelab-api-token", "name": "SceneLab API token (n8n role)"}
}


def nid(name: str) -> str:
    return str(uuid.uuid5(NS, name))


VALIDATE_INPUT_JS = """\
// ValidateInput: structural validation only. SceneLab re-validates everything; callers may only
// LOWER budget limits (the API enforces the operator ceiling) and can never pick a callback URL.
const item = $input.first().json;
const body = item.body ?? {};
const errors = [];
const allowed = new Set(['prompt', 'condition', 'seed', 'benchmark_fixture', 'budget', 'request_id']);
for (const key of Object.keys(body)) {
  if (!allowed.has(key)) errors.push(`unknown field: ${key}`);
}
if (typeof body.prompt !== 'string' || body.prompt.length < 1 || body.prompt.length > 8000) {
  errors.push('prompt must be a string of 1..8000 characters');
}
if (!['A', 'B', 'C', 'D', 'E', 'F'].includes(body.condition)) errors.push('condition must be one of A..F');
if (!Number.isInteger(body.seed) || body.seed < 0 || body.seed > 2147483647) {
  errors.push('seed must be an integer in [0, 2147483647]');
}
if (body.benchmark_fixture != null && !/^[a-z0-9_]{1,64}$/.test(String(body.benchmark_fixture))) {
  errors.push('benchmark_fixture is invalid');
}
if (body.budget != null && (typeof body.budget !== 'object' || Array.isArray(body.budget))) {
  errors.push('budget must be an object');
}
const requestId = typeof body.request_id === 'string' && /^[A-Za-z0-9_-]{8,64}$/.test(body.request_id)
  ? body.request_id
  : `exec-${$execution.id}`;
const cfg = $('Config').first().json;
const request = {
  prompt: body.prompt,
  condition: body.condition,
  seed: body.seed,
  benchmark_fixture: body.benchmark_fixture ?? null,
  callback_id: cfg.callback_id,
};
if (body.budget) request.budget = body.budget;
return [{ json: { valid: errors.length === 0, errors, request, idempotencyKey: requestId, apiBaseUrl: cfg.api_base_url } }];
"""

VERIFY_SIGNATURE_JS = """\
// VerifySignature: HMAC-SHA256 over the reproducible signing string
//   <timestamp>.<delivery_id>.<run_id>.<status>.<terminal_revision>.<manifest_sha256 or ''>
// Unsigned fields (budget, result_url, ...) are ignored: FetchResult reads the authoritative result
// from the SceneLab API with n8n's own credential.
const crypto = require('crypto');
const item = $input.first().json;
const headers = item.headers || {};
const body = item.body || {};
const secret = $env.SCENELAB_CALLBACK_SECRET_N8N;
if (!secret) throw new Error('SCENELAB_CALLBACK_SECRET_N8N is not set');
const timestamp = Number(headers['x-scenelab-timestamp']);
const signature = String(headers['x-scenelab-signature'] || '');
const message = [
  String(timestamp), body.delivery_id, body.run_id, body.status,
  String(body.terminal_revision), body.manifest_sha256 || '',
].join('.');
const expected = 'sha256=' + crypto.createHmac('sha256', secret).update(message).digest('hex');
const fresh = Number.isFinite(timestamp) && Math.abs(Date.now() / 1000 - timestamp) <= 300;
const a = Buffer.from(expected);
const b = Buffer.from(signature);
const authentic = fresh && a.length === b.length && crypto.timingSafeEqual(a, b);
if (!authentic) return [{ json: { ok: false, duplicate: false, reason: 'invalid signature or stale timestamp' } }];
// One terminal presentation per delivery and per (run, revision).
const store = $getWorkflowStaticData('global');
store.seen = store.seen || {};
const key = `${body.run_id}:${body.terminal_revision}`;
const duplicate = Boolean(store.seen[body.delivery_id] || store.seen[key]);
if (!duplicate) {
  store.seen[body.delivery_id] = Date.now();
  store.seen[key] = Date.now();
  const keys = Object.keys(store.seen);
  if (keys.length > 1000) keys.sort((x, y) => store.seen[x] - store.seen[y]).slice(0, keys.length - 1000).forEach((k) => delete store.seen[k]);
}
return [{ json: { ok: true, duplicate, run_id: body.run_id, status: body.status, terminal_revision: body.terminal_revision } }];
"""

PRESENT_ACCEPTED_JS = """\
// PresentArtifacts: only an ACCEPTED result (H and V on every replay) is presented as accepted.
const r = $input.first().json;
if (r.accepted !== true || r.status !== 'ACCEPTED') throw new Error('refusing to present a non-accepted result as accepted');
const cfg = $('ConfigCallback').first().json;
return [{ json: {
  presentation: 'accepted',
  run_id: r.run_id,
  selected_candidate_id: r.selected_candidate_id,
  accepted_manifest_sha256: r.accepted_manifest_sha256,
  budget_usage: r.budget_usage,
  limitations: r.limitations,
  artifact_index: `${cfg.api_base_url}/v1/runs/${r.run_id}/result`,
} }];
"""


def present_js(kind: str, note: str) -> str:
    return f"""\
// {note}
const r = $input.first().json;
return [{{ json: {{
  presentation: '{kind}',
  run_id: r.run_id,
  status: r.status,
  accepted: false,
  terminal_reason: r.terminal_reason,
  best_effort_candidate_id: r.best_effort_candidate_id,
  diagnostic_artifact_count: (r.diagnostic_artifact_refs || []).length,
  limitations: r.limitations,
}} }}];
"""


def webhook(name: str, path: str, pos: list[int], *, respond: str) -> dict[str, Any]:
    return {
        "parameters": {"httpMethod": "POST", "path": path, "responseMode": respond, "options": {}},
        "id": nid(name),
        "name": name,
        "type": "n8n-nodes-base.webhook",
        "typeVersion": 2,
        "position": pos,
        "webhookId": nid(name + ":webhook"),
    }


def code(name: str, js: str, pos: list[int]) -> dict[str, Any]:
    return {
        "parameters": {"jsCode": js},
        "id": nid(name),
        "name": name,
        "type": "n8n-nodes-base.code",
        "typeVersion": 2,
        "position": pos,
    }


def set_config(name: str, pos: list[int]) -> dict[str, Any]:
    def assign(field: str, value: str) -> dict[str, str]:
        return {"id": nid(f"{name}:{field}"), "name": field, "value": value, "type": "string"}

    return {
        "parameters": {
            "assignments": {
                "assignments": [
                    assign("api_base_url", "http://127.0.0.1:8000"),
                    assign("callback_id", "n8n_terminal"),
                ]
            },
            # The webhook's parsed body (and headers) must survive this assignment for ValidateInput.
            "includeOtherFields": True,
            "options": {},
        },
        "id": nid(name),
        "name": name,
        "type": "n8n-nodes-base.set",
        "typeVersion": 3.4,
        "position": pos,
    }


def http(
    name: str,
    method: str,
    url: str,
    pos: list[int],
    *,
    headers: list[tuple[str, str]] | None = None,
    body: str | None = None,
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "method": method,
        "url": url,
        "authentication": "genericCredentialType",
        "genericAuthType": "httpHeaderAuth",
        "options": {},
    }
    if headers:
        params["sendHeaders"] = True
        params["headerParameters"] = {"parameters": [{"name": n, "value": v} for n, v in headers]}
    if body is not None:
        params.update({"sendBody": True, "specifyBody": "json", "jsonBody": body})
    return {
        "parameters": params,
        "id": nid(name),
        "name": name,
        "type": "n8n-nodes-base.httpRequest",
        "typeVersion": 4.2,
        "position": pos,
        "credentials": API_CREDENTIAL,
    }


def respond(name: str, body: str, code_: int, pos: list[int]) -> dict[str, Any]:
    return {
        "parameters": {
            "respondWith": "json",
            "responseBody": body,
            "options": {"responseCode": code_},
        },
        "id": nid(name),
        "name": name,
        "type": "n8n-nodes-base.respondToWebhook",
        "typeVersion": 1.1,
        "position": pos,
    }


def if_node(
    name: str, left: str, op_type: str, operation: str, right: Any, pos: list[int]
) -> dict[str, Any]:
    cond: dict[str, Any] = {
        "id": nid(name + ":cond"),
        "leftValue": left,
        "rightValue": right,
        "operator": {"type": op_type, "operation": operation},
    }
    if op_type == "boolean":
        cond["operator"]["singleValue"] = True
    return {
        "parameters": {
            "conditions": {
                "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"},
                "conditions": [cond],
                "combinator": "and",
            },
            "options": {},
        },
        "id": nid(name),
        "name": name,
        "type": "n8n-nodes-base.if",
        "typeVersion": 2,
        "position": pos,
    }


def noop(name: str, pos: list[int]) -> dict[str, Any]:
    return {
        "parameters": {},
        "id": nid(name),
        "name": name,
        "type": "n8n-nodes-base.noOp",
        "typeVersion": 1,
        "position": pos,
    }


def build() -> dict[str, Any]:
    nodes = [
        # --- start: request a run -----------------------------------------------------------------
        webhook("Webhook", "scenelab-run", [0, 0], respond="responseNode"),
        set_config("Config", [220, 0]),
        code("ValidateInput", VALIDATE_INPUT_JS, [440, 0]),
        if_node("IsValid", "={{ $json.valid }}", "boolean", "true", True, [660, 0]),
        respond(
            "RespondInvalid",
            "={{ JSON.stringify({ code: 'VALIDATION_ERROR', errors: $json.errors }) }}",
            422,
            [880, 140],
        ),
        http(
            "CreateRun",
            "POST",
            "={{ $json.apiBaseUrl }}/v1/runs",
            [880, -80],
            headers=[("Idempotency-Key", "={{ $json.idempotencyKey }}")],
            body="={{ JSON.stringify($json.request) }}",
        ),
        respond(
            "RespondAccepted",
            "={{ JSON.stringify({ run_id: $json.run_id, status: $json.status }) }}",
            202,
            [1100, -80],
        ),
        # --- terminal callback -----------------------------------------------------------------------
        webhook("WaitForTerminalCallback", "scenelab-terminal", [0, 360], respond="onReceived"),
        code("VerifySignature", VERIFY_SIGNATURE_JS, [220, 360]),
        if_node("IsAuthentic", "={{ $json.ok }}", "boolean", "true", True, [440, 360]),
        if_node("IsNewDelivery", "={{ $json.duplicate }}", "boolean", "false", False, [660, 360]),
        set_config("ConfigCallback", [880, 360]),
        http(
            "FetchResult",
            "GET",
            "={{ $('ConfigCallback').first().json.api_base_url }}/v1/runs/{{ $('VerifySignature').first().json.run_id }}/result",
            [1100, 360],
        ),
        if_node("IsAccepted", "={{ $json.accepted }}", "boolean", "true", True, [1320, 360]),
        code("PresentArtifacts", PRESENT_ACCEPTED_JS, [1540, 280]),
        if_node(
            "IsOperatorNeeded",
            "={{ $json.status }}",
            "string",
            "equals",
            "NEEDS_OPERATOR",
            [1540, 480],
        ),
        code(
            "NeedsOperator",
            present_js(
                "needs_operator",
                "Human gate: a concrete licence/runtime problem or explicit policy exception. This grants no permission and raises no limit.",
            ),
            [1760, 420],
        ),
        if_node(
            "IsStopped", "={{ $json.status }}", "string", "equals", "STOPPED_BUDGET", [1760, 560]
        ),
        code(
            "PresentStopped",
            present_js(
                "stopped",
                "Budget/wall-time stop: best-effort diagnostics only, never an accepted result.",
            ),
            [1980, 500],
        ),
        code(
            "PresentFailed",
            present_js("failed", "Failed or cancelled run: diagnostics only, accepted=false."),
            [1980, 620],
        ),
        noop("IgnoreInvalidCallback", [660, 520]),
        noop("IgnoreDuplicateDelivery", [880, 520]),
        # --- cancel ------------------------------------------------------------------------------------
        webhook("CancelWebhook", "scenelab-cancel", [0, 760], respond="responseNode"),
        set_config("ConfigCancel", [220, 760]),
        http(
            "CancelRun",
            "POST",
            "={{ $('ConfigCancel').first().json.api_base_url }}/v1/runs/{{ $('CancelWebhook').first().json.body.run_id }}/cancel",
            [440, 760],
            headers=[
                (
                    "Idempotency-Key",
                    "={{ 'cancel-' + $('CancelWebhook').first().json.body.run_id }}",
                )
            ],
            body="={{ JSON.stringify({ reason: String($('CancelWebhook').first().json.body.reason || 'cancelled via n8n').slice(0, 500) }) }}",
        ),
        respond(
            "RespondCancel",
            "={{ JSON.stringify({ run_id: $json.run_id, status: $json.status }) }}",
            202,
            [660, 760],
        ),
    ]

    def main(*groups: list[str]) -> dict[str, Any]:
        return {
            "main": [[{"node": n, "type": "main", "index": 0} for n in group] for group in groups]
        }

    connections = {
        "Webhook": main(["Config"]),
        "Config": main(["ValidateInput"]),
        "ValidateInput": main(["IsValid"]),
        "IsValid": main(["CreateRun"], ["RespondInvalid"]),
        "CreateRun": main(["RespondAccepted"]),
        "WaitForTerminalCallback": main(["VerifySignature"]),
        "VerifySignature": main(["IsAuthentic"]),
        "IsAuthentic": main(["IsNewDelivery"], ["IgnoreInvalidCallback"]),
        "IsNewDelivery": main(["ConfigCallback"], ["IgnoreDuplicateDelivery"]),
        "ConfigCallback": main(["FetchResult"]),
        "FetchResult": main(["IsAccepted"]),
        "IsAccepted": main(["PresentArtifacts"], ["IsOperatorNeeded"]),
        "IsOperatorNeeded": main(["NeedsOperator"], ["IsStopped"]),
        "IsStopped": main(["PresentStopped"], ["PresentFailed"]),
        "CancelWebhook": main(["ConfigCancel"]),
        "ConfigCancel": main(["CancelRun"]),
        "CancelRun": main(["RespondCancel"]),
    }
    return {
        # A stable workflow id: the n8n CLI refuses to import a workflow without one (SQLITE
        # NOT NULL), and a fixed id keeps the import idempotent across regenerations.
        "id": uuid.uuid5(NS, "scenelab-workflow").hex[:16],
        "name": "SceneLab Run Control",
        "nodes": nodes,
        "connections": connections,
        "active": False,
        "settings": {"executionOrder": "v1"},
        "pinData": {},
        "meta": {
            "templateCredsSetupCompleted": False,
            "scenelab": {
                "generated_by": "scripts/make_n8n_workflow.py",
                "note": "Credential references only; no secrets. See docs/protocol.md for the n8n environment prerequisites.",
                "verified_in_n8n": False,
            },
        },
    }


def render() -> str:
    return json.dumps(build(), indent=2, sort_keys=False, ensure_ascii=False) + "\n"


def main_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    path = Path(repo_root()) / OUT
    text = render()
    if args.check:
        ok = path.is_file() and path.read_text() == text
        print("up to date" if ok else f"{OUT} is stale; run scripts/make_n8n_workflow.py")
        return 0 if ok else 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, newline="\n")  # LF on every host; write_text alone writes CRLF on Windows
    print(OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main_cli())
