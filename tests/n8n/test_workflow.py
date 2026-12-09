"""n8n workflow: static structure, no embedded secrets, and the Code-node JavaScript executed under Node.

The workflow has NOT been imported into a running n8n (n8n 2.41.6 is installed on the Windows
worker, but the import is pending). These tests check what can be checked without it: JSON
structure/graph, credential hygiene, and that the
VerifySignature/ValidateInput/Present* JavaScript behaves correctly and agrees with the Python signer.
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import time
from pathlib import Path
from uuid import uuid4

import pytest

from scenelab.callbacks import CallbackPayload, sign_message, signing_string
from scenelab.contracts.runs import BudgetUsage, CapUsage, RunStatus

REPO = Path(__file__).resolve().parents[2]
WORKFLOW = REPO / "n8n" / "scenelab.workflow.json"
GENERATOR = REPO / "scripts" / "make_n8n_workflow.py"
NODE = shutil.which("node")
SECRET = "n8n-test-secret-value"

HARNESS = r"""
const fs = require('fs');
const [,, wfPath, nodeName, scenarioPath] = process.argv;
const wf = JSON.parse(fs.readFileSync(wfPath, 'utf8'));
const node = wf.nodes.find((n) => n.name === nodeName);
const scenario = JSON.parse(fs.readFileSync(scenarioPath, 'utf8'));
const staticData = scenario.staticData || {};
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
const run = new AsyncFunction('$input', '$env', '$execution', '$', '$getWorkflowStaticData', 'require', node.parameters.jsCode);
(async () => {
  const out = [];
  for (const call of scenario.calls) {
    const nodes = Object.assign({}, scenario.nodes || {});
    const lookup = (name) => ({ first: () => ({ json: nodes[name] }) });
    try {
      const items = await run({ first: () => ({ json: call.input }) }, scenario.env || {}, { id: 'exec-1' }, lookup, () => staticData, require);
      out.push({ ok: true, items });
    } catch (e) {
      out.push({ ok: false, error: String(e.message || e) });
    }
  }
  console.log(JSON.stringify(out));
})();
"""


@pytest.fixture(scope="module")
def workflow() -> dict:
    return json.loads(WORKFLOW.read_text())


def run_node(tmp_path: Path, node_name: str, scenario: dict) -> list[dict]:
    if NODE is None:
        pytest.skip("node is not installed")
    (tmp_path / "harness.js").write_text(HARNESS)
    (tmp_path / "scenario.json").write_text(json.dumps(scenario))
    proc = subprocess.run(
        [
            NODE,
            str(tmp_path / "harness.js"),
            str(WORKFLOW),
            node_name,
            str(tmp_path / "scenario.json"),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


# --- static structure -----------------------------------------------------------------------------
def test_committed_workflow_matches_the_generator():
    spec = importlib.util.spec_from_file_location("make_n8n_workflow", GENERATOR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert WORKFLOW.read_text() == mod.render()


def test_plan_nodes_and_branches_exist_and_the_graph_is_closed(workflow):
    names = [n["name"] for n in workflow["nodes"]]
    ids = [n["id"] for n in workflow["nodes"]]
    assert len(set(names)) == len(names) and len(set(ids)) == len(ids)
    assert all(re.fullmatch(r"[0-9a-f-]{36}", i) for i in ids)
    for required in (
        "Webhook",
        "ValidateInput",
        "CreateRun",
        "WaitForTerminalCallback",
        "FetchResult",
        "PresentArtifacts",
    ):
        assert required in names
    for branch in (
        "PresentFailed",
        "PresentStopped",
        "NeedsOperator",
    ):  # failed / stopped / operator
        assert branch in names
    edges = {
        (src, e["node"])
        for src, c in workflow["connections"].items()
        for group in c["main"]
        for e in group
    }
    for src, dst in edges:
        assert src in names and dst in names, (src, dst)
    entries = {n["name"] for n in workflow["nodes"] if n["type"] == "n8n-nodes-base.webhook"}
    assert entries == {"Webhook", "WaitForTerminalCallback", "CancelWebhook"}
    reachable, frontier = set(entries), list(entries)
    while frontier:
        cur = frontier.pop()
        for src, dst in edges:
            if src == cur and dst not in reachable:
                reachable.add(dst)
                frontier.append(dst)
    assert reachable == set(names), set(names) - reachable
    terminals = {n for n in names if n not in {s for s, _ in edges}}
    assert terminals == {
        "RespondInvalid",
        "RespondAccepted",
        "PresentArtifacts",
        "NeedsOperator",
        "PresentStopped",
        "PresentFailed",
        "IgnoreInvalidCallback",
        "IgnoreDuplicateDelivery",
        "RespondCancel",
    }
    assert workflow["active"] is False  # never auto-activated on import


def test_the_workflow_can_be_imported_and_keeps_the_request_body(workflow):
    """A live import needs a stable id, and the Config set node must keep the webhook's body."""
    assert re.fullmatch(r"[0-9a-zA-Z]{8,24}", workflow["id"])
    config = next(n for n in workflow["nodes"] if n["name"] == "Config")
    assert config["parameters"]["includeOtherFields"] is True
    assert set(config["parameters"]["assignments"]["assignments"][0]) >= {"name", "value", "type"}
    # The cancel path reads its webhook node directly, so it needs no body passthrough.
    cancel = next(n for n in workflow["nodes"] if n["name"] == "CancelWebhook")
    assert cancel["parameters"]["responseMode"] == "responseNode"


def test_the_workflow_embeds_no_secrets_and_only_references_credentials(workflow):
    text = json.dumps(workflow)
    for needle in ("sk-ant", "Bearer ", "-----BEGIN", "password", "api_key", "apikey"):
        assert needle.lower() not in text.lower(), needle
    assert not re.search(r"\b[0-9a-fA-F]{40,}\b", text)  # no long hex tokens
    assert set(re.findall(r"\$env\.([A-Z0-9_]+)", text)) == {"SCENELAB_CALLBACK_SECRET_N8N"}
    for node in workflow["nodes"]:
        for cred in node.get("credentials", {}).values():
            assert set(cred) == {"id", "name"}  # a reference, never credential data
    for url in re.findall(r"https?://[^\s\"'`}]+", text):
        assert re.match(r"https?://(127\.0\.0\.1|localhost)(:\d+)?", url), url


def test_callback_destination_and_api_access_never_come_from_the_caller(workflow):
    validate = next(n for n in workflow["nodes"] if n["name"] == "ValidateInput")["parameters"][
        "jsCode"
    ]
    assert (
        "callback_id: cfg.callback_id" in validate
        and "'callback_id'" not in validate.split("allowed = new Set")[1].split(")")[0]
    )
    fetch = next(n for n in workflow["nodes"] if n["name"] == "FetchResult")["parameters"]["url"]
    assert "result_url" not in fetch  # the unsigned result_url is never trusted


# --- Code nodes under Node ---------------------------------------------------------------------------------
@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_validate_input_accepts_a_good_request_and_pins_the_callback(tmp_path):
    body = {"prompt": "Build the pipe", "condition": "F", "seed": 11, "request_id": "req-12345678"}
    cfg = {"api_base_url": "http://127.0.0.1:8000", "callback_id": "n8n_terminal"}
    good, with_cb, no_id = run_node(
        tmp_path,
        "ValidateInput",
        {
            "nodes": {"Config": cfg},
            "calls": [
                {"input": {"body": body}},
                {"input": {"body": {**body, "callback_id": "https://evil.example/x"}}},
                {"input": {"body": {k: v for k, v in body.items() if k != "request_id"}}},
            ],
        },
    )
    out = good["items"][0]["json"]
    assert out["valid"] is True and out["idempotencyKey"] == "req-12345678"
    assert (
        out["request"]["callback_id"] == "n8n_terminal"
        and out["request"]["benchmark_fixture"] is None
    )
    assert (
        with_cb["items"][0]["json"]["valid"] is False
    )  # a caller-chosen callback is an unknown field
    assert "unknown field: callback_id" in with_cb["items"][0]["json"]["errors"]
    assert no_id["items"][0]["json"]["idempotencyKey"] == "exec-exec-1"


@pytest.mark.skipif(NODE is None, reason="node is not installed")
@pytest.mark.parametrize(
    "mutation",
    [
        {"prompt": ""},
        {"prompt": "x" * 8001},
        {"condition": "G"},
        {"seed": -1},
        {"seed": 1.5},
        {"seed": "11"},
        {"benchmark_fixture": "../etc"},
        {"budget": [1]},
        {"extra": 1},
        {"seed": 2**31},
    ],
)
def test_validate_input_rejects_bad_requests(tmp_path, mutation):
    body = {"prompt": "p", "condition": "A", "seed": 1}
    cfg = {"api_base_url": "http://127.0.0.1:8000", "callback_id": "n8n_terminal"}
    (res,) = run_node(
        tmp_path,
        "ValidateInput",
        {"nodes": {"Config": cfg}, "calls": [{"input": {"body": {**body, **mutation}}}]},
    )
    assert res["items"][0]["json"]["valid"] is False and res["items"][0]["json"]["errors"]


def _signed_call(
    secret=SECRET,
    *,
    status=RunStatus.ACCEPTED,
    revision=9,
    manifest="d" * 64,
    delivery=None,
    run=None,
    skew=0,
):
    usage = BudgetUsage(
        candidates=CapUsage(cap=1),
        inference_usd=CapUsage(cap=1),
        unity_worker_s=CapUsage(cap=1),
        wall_time_s=CapUsage(cap=1),
        exploration_rounds=CapUsage(cap=1),
    )
    payload = CallbackPayload(
        delivery_id=delivery or uuid4(),
        run_id=run or uuid4(),
        status=status,
        terminal_revision=revision,
        result_url="http://x/y",
        manifest_sha256=manifest,
        budget_usage=usage,
    )
    ts = int(time.time()) + skew
    return (
        payload,
        ts,
        {
            "headers": {
                "x-scenelab-timestamp": str(ts),
                "x-scenelab-signature": sign_message(secret.encode(), signing_string(payload, ts)),
            },
            "body": payload.model_dump(mode="json"),
        },
    )


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_verify_signature_agrees_with_the_python_signer(tmp_path):
    env = {"SCENELAB_CALLBACK_SECRET_N8N": SECRET}
    _, _, good = _signed_call()
    _, _, no_manifest = _signed_call(status=RunStatus.FAILED, manifest=None)
    res = run_node(
        tmp_path,
        "VerifySignature",
        {"env": env, "calls": [{"input": good}, {"input": no_manifest}]},
    )
    assert [r["items"][0]["json"]["ok"] for r in res] == [True, True]
    assert (
        res[0]["items"][0]["json"]["status"] == "ACCEPTED"
        and res[1]["items"][0]["json"]["status"] == "FAILED"
    )


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_verify_signature_rejects_tampering_staleness_and_wrong_secrets(tmp_path):
    env = {"SCENELAB_CALLBACK_SECRET_N8N": SECRET}
    _, _, good = _signed_call()
    tampered_status = json.loads(json.dumps(good))
    tampered_status["body"]["status"] = "FAILED"
    tampered_manifest = json.loads(json.dumps(good))
    tampered_manifest["body"]["manifest_sha256"] = "e" * 64
    _, _, wrong_secret = _signed_call(secret="attacker-secret")
    _, _, stale = _signed_call(skew=-3600)
    calls = [
        good,
        tampered_status,
        tampered_manifest,
        wrong_secret,
        stale,
        {"headers": {}, "body": good["body"]},
    ]
    res = run_node(
        tmp_path, "VerifySignature", {"env": env, "calls": [{"input": c} for c in calls]}
    )
    assert [r["items"][0]["json"]["ok"] for r in res] == [True, False, False, False, False, False]
    missing_secret = run_node(tmp_path, "VerifySignature", {"env": {}, "calls": [{"input": good}]})
    assert missing_secret[0]["ok"] is False and "not set" in missing_secret[0]["error"]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_verify_signature_presents_each_delivery_and_each_terminal_revision_once(tmp_path):
    env = {"SCENELAB_CALLBACK_SECRET_N8N": SECRET}
    run, delivery = uuid4(), uuid4()
    _, _, first = _signed_call(run=run, delivery=delivery, revision=3)
    _, _, same_delivery = _signed_call(run=run, delivery=delivery, revision=3)
    _, _, retried_other_id = _signed_call(
        run=run, delivery=uuid4(), revision=3
    )  # a re-dispatch with a new delivery id
    _, _, next_revision = _signed_call(run=run, delivery=uuid4(), revision=4)
    res = run_node(
        tmp_path,
        "VerifySignature",
        {
            "env": env,
            "calls": [
                {"input": c} for c in (first, same_delivery, retried_other_id, next_revision)
            ],
        },
    )
    assert [r["items"][0]["json"]["duplicate"] for r in res] == [False, True, True, False]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_present_artifacts_refuses_anything_not_accepted(tmp_path):
    cfg = {"api_base_url": "http://127.0.0.1:8000", "callback_id": "n8n_terminal"}
    accepted = {
        "accepted": True,
        "status": "ACCEPTED",
        "run_id": "r1",
        "selected_candidate_id": "c1",
        "accepted_manifest_sha256": "f" * 64,
        "budget_usage": {},
        "limitations": ["kinematic motion"],
    }
    res = run_node(
        tmp_path,
        "PresentArtifacts",
        {
            "nodes": {"ConfigCallback": cfg},
            "calls": [
                {"input": accepted},
                {"input": {**accepted, "accepted": False}},
                {"input": {**accepted, "status": "FAILED"}},
            ],
        },
    )
    assert res[0]["ok"] and res[0]["items"][0]["json"]["presentation"] == "accepted"
    assert res[0]["items"][0]["json"]["limitations"] == ["kinematic motion"]
    assert not res[1]["ok"] and not res[2]["ok"] and "non-accepted" in res[1]["error"]
    failed = run_node(
        tmp_path,
        "PresentFailed",
        {
            "calls": [
                {
                    "input": {
                        "run_id": "r1",
                        "status": "FAILED",
                        "terminal_reason": "x",
                        "diagnostic_artifact_refs": [1, 2],
                    }
                }
            ]
        },
    )
    out = failed[0]["items"][0]["json"]
    assert out["accepted"] is False and out["diagnostic_artifact_count"] == 2


def test_the_n8n_container_listens_on_loopback_and_sees_only_the_variables_it_names():
    """compose.n8n.yaml (2026-10-14): n8n from a digest pinned in .env, host networking with its UI and
    webhooks on 127.0.0.1 only (DEC-20), the workflow's built-in and $env settings, and an environment
    of named variables only, none of them a model key, a database URL or an API token: with $env open
    to Code nodes, anything in n8n's environment is readable by a workflow."""
    import yaml

    service = yaml.safe_load((REPO / "compose.n8n.yaml").read_text("utf-8"))["services"]["n8n"]
    example = (REPO / ".env.example").read_text("utf-8")
    assert re.fullmatch(r"\$\{SCENELAB_N8N_IMAGE:\?[^}]+\}", service["image"])
    pinned = re.search(r"(?m)^# SCENELAB_N8N_IMAGE=(\S+)$", example)
    assert pinned and re.fullmatch(r"n8nio/n8n@sha256:[0-9a-f]{64}", pinned.group(1))
    assert service["network_mode"] == "host" and "ports" not in service
    assert service["restart"] == "unless-stopped"
    assert service["volumes"] == ["${HOME}/.n8n:/home/node/.n8n"]
    env = service["environment"]
    assert env["N8N_LISTEN_ADDRESS"] == "127.0.0.1" and env["N8N_PORT"] == "5678"
    assert env["NODE_FUNCTION_ALLOW_BUILTIN"] == "crypto"
    assert env["N8N_BLOCK_ENV_ACCESS_IN_NODE"] == "false"
    assert "env_file" not in service, "an env_file would pass every .env value to the workflows"
    forbidden = re.compile(r"DEEPSEEK|DATABASE|POSTGRES|_TOKEN$|OPERATOR|SEARXNG_SECRET")
    assert not [name for name in env if forbidden.search(name)]
    assert not [value for value in map(str, env.values()) if forbidden.search(value)]
