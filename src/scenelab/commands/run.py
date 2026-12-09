"""``scenelab run``: take one prompt through the whole pipeline (plan T13).

The prompt goes to the goal compiler, the planner proposes the initial scenes (three variants for
conditions D-F), and execution, the critics, exploration and the three-seed replay follow, offline
against the simulated executor or on the real editor with ``--executor unity``.  Nothing is injected:
the run rests on what the models propose and what the evidence measures.  The command always waits
for a terminal state, writes ``run.json`` and a verified bundle, and exits 0 only for an accepted
run.  The frozen hard gates describe the benchmark family (a 20 m pipe), so a prompt for another scene
fails them by design.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from uuid import UUID

from scenelab.agents.visual_gate import visual_gate_note
from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register
from scenelab.commands.wiring import (
    add_runtime_arguments,
    announce_run,
    build_live_gateway,
    build_unity_executor,
    check_runtime_arguments,
    database_url,
    export_verified_bundle,
)

MAX_PROMPT_CHARS = 8000  # RunRequest.prompt


def _configure(parser: argparse.ArgumentParser) -> None:
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--prompt", default=None, help="the scene request (default: pipe20's)")
    source.add_argument(
        "--prompt-file", type=Path, default=None, help="read the request from a file"
    )
    parser.add_argument("--fixture", default="pipe20", help="benchmark fixture for the fallbacks")
    parser.add_argument("--condition", default=None, choices=list("ABCDEF"), help="default: F")
    parser.add_argument("--seed", type=int, default=None, help="default: 11")
    parser.add_argument("--out", type=Path, default=Path("artifacts/run"))
    parser.add_argument(
        "--resume",
        type=UUID,
        default=None,
        metavar="RUN_ID",
        help="continue an interrupted run instead of creating one; use the same --out, --executor "
        "and --live; the run keeps its prompt, condition, seed and caps",
    )
    parser.add_argument(
        "--rounds",
        type=int,
        default=None,
        help="exploration rounds for conditions D-F (default and ceiling: config/policy.yaml)",
    )
    parser.add_argument(
        "--candidate-cap",
        type=int,
        default=None,
        help="most candidates in the run (default and ceiling: config/policy.yaml)",
    )
    parser.add_argument("--max-steps", type=int, default=24, help="pipeline steps before giving up")
    parser.add_argument(
        "--search",
        action="store_true",
        help="conditions E and F: retrieve cited primary sources for one clarification question "
        "(sends the question text to a public search engine, restricted to the domains in "
        "config/search_domains.yaml)",
    )
    add_runtime_arguments(parser)


def _prompt(args: argparse.Namespace) -> str:
    from scenelab.eval.prompt_run import default_prompt

    if args.prompt_file is not None:
        return str(args.prompt_file.read_text(encoding="utf-8")).strip()
    if args.prompt is not None:
        return str(args.prompt).strip()
    return default_prompt()


def _check_arguments(args: argparse.Namespace) -> str | None:
    """The first problem with the flags that need no I/O, or None."""
    from scenelab.policy import load_policy

    problem = check_runtime_arguments(args)
    if problem is not None:
        return problem
    if args.resume is not None:
        fixed = {
            "--prompt": args.prompt,
            "--prompt-file": args.prompt_file,
            "--condition": args.condition,
            "--seed": args.seed,
            "--budget-usd": args.budget_usd,
            "--rounds": args.rounds,
            "--candidate-cap": args.candidate_cap,
        }
        given = [flag for flag, value in fixed.items() if value is not None]
        if given:
            return f"--resume continues the run as it was created; do not pass {', '.join(given)}"
    if not 1 <= args.max_steps <= 200:
        return "--max-steps must be between 1 and 200"
    ceiling = load_policy().budget_ceiling
    if args.rounds is not None and not 0 <= args.rounds <= ceiling.exploration_rounds:
        return f"--rounds must be between 0 and {ceiling.exploration_rounds}"
    if args.candidate_cap is not None and not 1 <= args.candidate_cap <= ceiling.candidate_cap:
        return f"--candidate-cap must be between 1 and {ceiling.candidate_cap}"
    return None


def _run(args: argparse.Namespace) -> int:
    problem = _check_arguments(args)
    if problem is not None:
        emit({"error": problem})
        return EXIT_INVALID
    prompt = ""
    if args.resume is None:
        try:
            prompt = _prompt(args)
        except OSError as exc:
            emit({"error": f"cannot read the prompt: {exc}"})
            return EXIT_INVALID
        if not 1 <= len(prompt) <= MAX_PROMPT_CHARS:
            emit({"error": f"the prompt must have 1 to {MAX_PROMPT_CHARS} characters"})
            return EXIT_INVALID
    url = database_url(args)
    if not url:
        emit({"error": "DATABASE_URL is required (or pass --database-url)"})
        return EXIT_INVALID

    from scenelab.agents.planner import load_reference_scene
    from scenelab.contracts.errors import SceneLabError
    from scenelab.eval.offline_model import OfflineDefectModel
    from scenelab.eval.pipeline_support import simulation_policy
    from scenelab.eval.prompt_run import resume_prompt_case, run_prompt_case
    from scenelab.policy import load_policy
    from scenelab.storage.artifacts import LocalArtifactStore
    from scenelab.storage.database import create_database_engine
    from scenelab.storage.models import RunRow

    try:
        load_reference_scene(args.fixture)  # validates the id and that the fallback scene exists
    except SceneLabError as exc:
        emit({"error": exc.message})
        return EXIT_INVALID
    engine = create_database_engine(url)
    if args.resume is not None:
        from sqlalchemy.orm import Session

        with Session(engine) as session:
            known = session.get(RunRow, args.resume) is not None
        if not known:
            engine.dispose()
            emit({"error": f"run {args.resume} does not exist in this database"})
            return EXIT_INVALID
    executor = None
    policy = simulation_policy()
    if args.executor == "unity":
        try:
            executor = build_unity_executor(args)
        except Exception as exc:
            engine.dispose()
            emit({"error": f"unity executor unavailable: {exc}"})
            return EXIT_FAILURE
        policy = load_policy()
    model = OfflineDefectModel()
    if args.live:
        try:
            model = build_live_gateway(engine)
        except Exception as exc:
            engine.dispose()
            emit({"error": f"live gateway is unavailable: {exc}"})
            return EXIT_FAILURE
    search = None
    if args.search:
        from scenelab.agents.search import HttpSearchFetcher, SearchAgent

        # With a live gateway the search role writes the query (clamped to the operator allowlist);
        # the offline path stays deterministic so an offline run needs no model.
        search = SearchAgent(model if args.live else None, HttpSearchFetcher())
    args.out.mkdir(parents=True, exist_ok=True)
    store = LocalArtifactStore(args.out / "store")
    try:
        if args.resume is not None:
            report = resume_prompt_case(
                engine,
                model,
                args.resume,
                live=args.live,
                policy=policy,
                store=store,
                workspace_root=args.out / "workspaces",
                executor=executor,
                search=search,
                max_steps=args.max_steps,
            )
        else:
            report = run_prompt_case(
                engine,
                model,
                prompt=prompt,
                fixture=args.fixture,
                condition=args.condition or "F",
                seed=11 if args.seed is None else args.seed,
                live=args.live,
                policy=policy,
                store=store,
                workspace_root=args.out / "workspaces",
                executor=executor,
                search=search,
                budget_usd=args.budget_usd,
                exploration_rounds=args.rounds,
                candidate_cap=args.candidate_cap,
                max_steps=args.max_steps,
                on_created=announce_run,
            )
        bundle = export_verified_bundle(
            engine,
            store,
            report.run_id,
            args.out / "bundles" / str(report.run_id),
            allow_simulated=args.executor == "simulated",
        )
    except Exception as exc:  # a failed run is reported, not hidden
        failure = {"error": f"{type(exc).__name__}: {exc}"}
        if isinstance(exc, SceneLabError):  # STALE_LEASE: another driver or recovery holds the run
            failure["code"] = str(exc.code)
        emit(failure)
        return EXIT_FAILURE
    finally:
        engine.dispose()
    payload = {
        "schema_version": "1.0",
        "executor": args.executor,
        "live": args.live,
        "search": args.search,
        "budget_usd": args.budget_usd,
        "resumed": args.resume is not None,
        "visual_gate_note": visual_gate_note(report.v_calibrated),
        "note": (
            "simulated evidence: this shows the mechanism end to end; it is not a real Unity "
            "result and cannot be an accepted research finding"
            if args.executor == "simulated"
            else "real Unity GPU evidence through the fenced job/commit path"
        ),
        **report.as_dict(),
        "bundle": bundle,
    }
    (args.out / "run.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", newline="\n", encoding="utf-8"
    )
    emit(payload)
    return EXIT_OK if report.accepted else EXIT_FAILURE


register(
    Command(
        "run",
        "Take one prompt through goal, planner variants, execution, critics, exploration and "
        "replay, and export a verified bundle (T13).",
        _configure,
        _run,
    )
)
