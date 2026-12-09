#!/usr/bin/env python3
"""Audit the public sets, the memory ledger and rendered memory against the sealed sets.

The report holds only counts and pass/fail. It never prints a prompt, an n-gram, a task id of a
hit or any sealed value, so a lane that can read this log learns nothing about the sealed sets.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json
from scenelab.memory.leakage import SealedFingerprint, fingerprint_leaks, ngrams
from scenelab.memory.records import MemoryRecordV1
from scenelab.paths import repo_root
from scenelab.stage31.sealed import SealedTaskError, validate_sealed_directory, validate_sealed_set
from scenelab.stage31.task_sets import load_task_set

SEALED_SETS = ("R1", "R2", "O1", "O2")
PUBLIC_SETS = ("C", "D", "D-fail", "MEV-dev", "MEV")
EXPECTED_SEALED_PROMPTS = len(SEALED_SETS) * 2 * 9


def string_leaves(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for item in value.values():
            yield from string_leaves(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from string_leaves(item)


def _grams(texts: Iterable[str], n: int) -> frozenset[tuple[str, ...]]:
    out: set[tuple[str, ...]] = set()
    for text in texts:
        out |= ngrams(text, n)
    return frozenset(out)


def overlap_counts(
    sealed_by_set: Mapping[str, frozenset[tuple[str, ...]]],
    sources: Mapping[str, Iterable[str]],
    n: int,
) -> dict[str, Any]:
    """How many source items share an n-gram with each sealed set, and how many n-grams."""
    items_hit = 0
    grams_hit = 0
    by_set = dict.fromkeys(sealed_by_set, 0)
    for texts in sources.values():
        item = _grams(texts, n)
        shared_item = False
        for set_name, grams in sealed_by_set.items():
            shared = item & grams
            if shared:
                shared_item = True
                grams_hit += len(shared)
                by_set[set_name] += len(shared)
        items_hit += shared_item
    return {
        "sources": len(sources),
        "sources_with_overlap": items_hit,
        "shared_ngrams": grams_hit,
        "shared_ngrams_by_sealed_set": by_set,
    }


def audit_overlap(
    *,
    sealed_prompts: Mapping[str, str],
    public_prompts: Mapping[str, str],
    records: Sequence[MemoryRecordV1] | None,
    rendered_blocks: Mapping[str, str],
    fingerprints: Sequence[SealedFingerprint],
    n: int = 8,
) -> dict[str, Any]:
    by_set: dict[str, frozenset[tuple[str, ...]]] = {}
    for name in SEALED_SETS:
        by_set[name] = _grams(
            (text for key, text in sealed_prompts.items() if key.split(".", 1)[0] == name), n
        )

    public = overlap_counts(by_set, {k: (v,) for k, v in public_prompts.items()}, n)
    identical = len(set(public_prompts.values()) & set(sealed_prompts.values()))
    rendered = overlap_counts(by_set, {k: (v,) for k, v in rendered_blocks.items()}, n)

    ledger: dict[str, Any] | None = None
    if records is not None:
        texts = {
            record.record_id: tuple(string_leaves(record.model_dump(mode="json")))
            for record in records
        }
        ledger = overlap_counts(by_set, texts, n)
        findings = fingerprint_leaks(records, fingerprints)
        ledger["records"] = len(records)
        ledger["fingerprint_findings"] = len(findings)
        ledger["fingerprint_findings_by_kind"] = {
            kind: sum(1 for f in findings if f.kind == kind)
            for kind in ("task_hash", "layout_hash", "feature_vector")
        }

    cross = 0
    names = list(by_set)
    for index, left in enumerate(names):
        for right in names[index + 1 :]:
            cross += len(by_set[left] & by_set[right])

    clean = (
        public["shared_ngrams"] == 0
        and identical == 0
        and rendered["shared_ngrams"] == 0
        and (
            ledger is None or (ledger["shared_ngrams"] == 0 and ledger["fingerprint_findings"] == 0)
        )
    )
    return {
        "schema_version": "stage31-sealed-overlap/v1",
        "ngram": n,
        "sealed_prompts": len(sealed_prompts),
        "public": {**public, "identical_prompts": identical},
        "ledger": ledger,
        "rendered_memory": rendered,
        "sealed_cross_set_shared_ngrams": cross,
        "pass": clean,
    }


def sealed_inputs(directory: Path) -> tuple[dict[str, str], list[SealedFingerprint]]:
    """Prompts and in-memory fingerprints of every sealed task; nothing here is ever printed."""
    from scenelab.memory.features import scene_features
    from scenelab.stage31.reference_factory import build_reference

    validate_sealed_directory(directory)
    prompts: dict[str, str] = {}
    fingerprints: list[SealedFingerprint] = []
    for set_name in SEALED_SETS:
        for suffix in ("json", "spare.json"):
            filename = f"{set_name}.{suffix}"
            task_set = validate_sealed_set(directory / filename, set_name=set_name)  # type: ignore[arg-type]
            for spec in task_set.tasks:
                prompts[f"{filename}:{spec.task_id}"] = spec.prompt
                task = spec.to_task()
                scene = build_reference(task)["scene"]
                fingerprints.append(
                    SealedFingerprint(
                        set_name=set_name,
                        task_sha256=hash_json(
                            {"task_id": task.task_id, "prompt": task.prompt, "truth": task.truth}
                        ),
                        layout_sha256=hash_json(
                            {
                                "hazards": scene.get("hazards"),
                                "ground": scene.get("ground"),
                                "initial_gaps_m": scene.get("initial_gaps_m"),
                            }
                        ),
                        feature_vector=scene_features(scene).vector(),
                    )
                )
    return prompts, fingerprints


def public_inputs(directory: Path) -> dict[str, str]:
    prompts: dict[str, str] = {}
    for name in PUBLIC_SETS:
        for spec in load_task_set(directory / f"{name}.json").tasks:
            prompts[f"{name}:{spec.task_id}"] = spec.prompt
    return prompts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--directory", type=Path, default=Path("/data/scenelab-stage31/sealed"))
    parser.add_argument("--public-dir", type=Path, default=repo_root() / "benchmarks" / "stage31")
    parser.add_argument("--ledger", type=Path, default=None, help="the frozen memory ledger")
    parser.add_argument(
        "--rendered-memory",
        type=Path,
        action="append",
        default=[],
        help="rendered memory block file; repeatable",
    )
    parser.add_argument(
        "--require-ledger",
        action="store_true",
        help="fail when no ledger is given (the Sat 7 Nov run)",
    )
    parser.add_argument("--ngram", type=int, default=8)
    args = parser.parse_args(argv)
    try:
        if args.require_ledger and args.ledger is None:
            raise ValueError("a ledger is required")
        records = None
        frozen = None
        if args.ledger is not None:
            from scenelab.memory.ledger import MemoryLedger

            ledger = MemoryLedger.load(args.ledger)  # verifies the hash chain
            frozen = ledger.audit().frozen
            records = ledger.records
        sealed_prompts, fingerprints = sealed_inputs(args.directory)
        if len(sealed_prompts) != EXPECTED_SEALED_PROMPTS:
            raise ValueError("unexpected number of sealed prompts")
        public_prompts = public_inputs(args.public_dir)
        if not public_prompts:
            raise ValueError("no public prompts loaded")
        rendered = {
            f"block{index}": path.read_text(encoding="utf-8")
            for index, path in enumerate(args.rendered_memory)
        }
        report = audit_overlap(
            sealed_prompts=sealed_prompts,
            public_prompts=public_prompts,
            records=records,
            rendered_blocks=rendered,
            fingerprints=fingerprints,
            n=args.ngram,
        )
        report["ledger_frozen"] = frozen
    except (OSError, ValueError, SealedTaskError) as exc:
        print(json.dumps({"pass": False, "error": type(exc).__name__}))
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
