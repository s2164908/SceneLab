"""Build, lock and check the Study 3 inputs: the Study 3b exemplar pools and ``config/study3.lock.json``
(S3-B37; 06 §8.1: "3a needs, arms ... 3b exemplar pools, k, retrieval code and canary" freeze in Prereg-2).

    uv run --frozen python scripts/study3_pools.py yard                   # owned TileGrid layouts
    uv run --frozen python scripts/study3_pools.py indoor \\
        --procthor /data/scenelab-assets/templates/procthor-10k/val.jsonl.gz \\
        --light-rig /data/scenelab-assets/templates/aws-small-house/small_house.world \\
        --light-rig-licence /data/scenelab-assets/templates/aws-small-house/LICENSE
    uv run --frozen python scripts/study3_pools.py lock                   # rewrite the lock
    uv run --frozen python scripts/study3_pools.py check [--strict]       # exit 1 on any problem

``yard`` and ``indoor`` write ``exemplars/study3b/<family>.json``; ``lock`` records every frozen input's
hash; ``check`` verifies the pools against their records and the lock against the tree (``--strict``
also re-audits each fragment against today's constants and validates its carrier against today's
catalogue: the freeze check, run on the worker).  The sources are the operator's downloads under
``/data/scenelab-assets/templates/``; only the extracted fragments are committed.  Nothing downloaded
is executed: the JSONL is parsed as JSON.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.study3 import (
    TemplateLicence,
    TemplateSource,
)
from scenelab.paths import repo_root
from scenelab.runs_v2 import study3a_run, study3b
from scenelab.templates_v2 import extractor, pool
from scenelab.templates_v2.audit import AUDIT_VERSION, CANARY, family_constants
from scenelab.templates_v2.build import admit, admit_light_rig, check_pool

REPO = repo_root()
CANARY_REFERENCE = REPO / "docs" / "stage3" / "study3" / "canary_reference_floorplan1.json"
LOCK = REPO / pool.LOCK_PATH
YARD_COUNT = 60
YARD_SEED = 20261022
RETRIEVED_AT = "2026-10-22"
PROCTHOR = {
    "url": "https://github.com/allenai/procthor-10k",
    "commit": "439193522244720b86d8c81cde2e51e3a4d150cf",
    "spdx": "Apache-2.0",
    "archive_sha256": "d808540514e26b6726cd2790490e669b572eeb94febb5188a2f403591dd21721",
    "bytes": 5094681,
}
PROCTHOR_LICENCE_SHA256 = "c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4"
SMALL_HOUSE = {
    "url": "https://github.com/aws-robotics/aws-robomaker-small-house-world",
    "commit": "dd44be6205b2e6577bf641300dacc1699cb2ca81",
    "world_sha256": "8eef40841c462e3f015dc092f24a1b696ea10f8f05b662b529b76ddd720b544f",
    "world_bytes": 29365,
    "licence_sha256": "ddf9b5d9dd2fded18653e0ca4c5934008d4faea1161d754493b54a23c25eac14",
    "licence_bytes": 931,
}
PROVENANCE = REPO / pool.POOL_DIR / "apartment_v1.provenance.json"
OWNED_URL = "https://github.com/s2164908/SceneLab_Prototype"
CODE = (
    "src/scenelab/contracts/v2/study3.py",
    "src/scenelab/runs_v2/scout_tools.py",
    "src/scenelab/runs_v2/study3a.py",
    "src/scenelab/runs_v2/study3b.py",
    "src/scenelab/runs_v2/study3a_run.py",
    "src/scenelab/commands/study3a.py",
    "src/scenelab/runs_v2/canary_probe.py",
    "src/scenelab/templates_v2/ithor_scene.py",
    "src/scenelab/templates_v2/extractor.py",
    "src/scenelab/templates_v2/audit.py",
    "src/scenelab/templates_v2/pool.py",
    "src/scenelab/templates_v2/build.py",
)


def _family(family: str) -> tuple[Catalogue, SceneSpec]:
    base = REPO / "catalogue" / family
    catalogue = Catalogue.model_validate_json((base / "catalogue.json").read_bytes())
    reference = SceneSpec.model_validate_json((base / "reference" / "scene.json").read_bytes())
    if reference.template_ref.catalogue_sha256 != catalogue.sha256():
        raise SystemExit(f"{family}: the reference scene names another catalogue")
    return catalogue, reference


def _file_sha(path: Path) -> str:
    return sha256_hex(path.read_bytes())


def build_yard(count: int, seed: int) -> dict[str, Any]:
    catalogue, reference = _family("street_yard_v1")
    constants = family_constants("street_yard_v1")
    reasons: Counter[str] = Counter()
    frags, recs = [], []
    for n in range(count):
        eid = f"ex-yard-{n:03d}"
        ex = extractor.owned_yard_fragment(
            seed + n, exemplar_id=eid, catalogue=catalogue, reference=reference
        )
        got = admit(
            ex,
            source=TemplateSource(
                url=OWNED_URL,
                commit=None,
                archive_sha256=None,
                retrieved_at="generated",
                item=f"seed:{seed + n}",
            ),
            licence=TemplateLicence(
                spdx="LicenseRef-SceneLab-owned", tier="owned", text_sha256=None
            ),
            extractor=extractor.YARD_EXTRACTOR,
            catalogue=catalogue,
            reference=reference,
            constants=constants,
        )
        if isinstance(got, str):
            reasons[got] += 1
            continue
        reasons["admitted"] += 1
        frags.append(got[0])
        recs.append(got[1])
    return pool.pool_doc(
        family="street_yard_v1",
        pool_id="study3b-yard-draft",
        catalogue_sha256=catalogue.sha256(),
        sources=[
            {
                "kind": "owned_tilegrid",
                "url": OWNED_URL,
                "extractor": extractor.YARD_EXTRACTOR.model_dump(),
                "seeds": [seed, seed + count - 1],
            }
        ],
        counts={"considered": count, **dict(sorted(reasons.items()))},
        records=recs,
        fragments=frags,
    )


def build_indoor(
    path: Path, licence_sha256: str, light_rig: Path | None, light_rig_licence: Path | None
) -> dict[str, Any]:
    catalogue, reference = _family("apartment_v1")
    constants = family_constants("apartment_v1")
    archive = _file_sha(path)
    if archive != PROCTHOR["archive_sha256"]:
        raise SystemExit(f"{path} is not the approved file (sha256 {archive})")
    reasons: Counter[str] = Counter()
    frags, recs = [], []
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for line_no, line in enumerate(fh):
            if not line.strip():
                continue
            house = json.loads(line)
            eid = f"ex-apt-val-{line_no:04d}"
            ex = extractor.procthor_fragment(
                house, exemplar_id=eid, catalogue=catalogue, reference=reference
            )
            got = admit(
                ex,
                source=TemplateSource(
                    url=PROCTHOR["url"],
                    commit=PROCTHOR["commit"],
                    archive_sha256=archive,
                    retrieved_at=RETRIEVED_AT,
                    item=f"{path.name}:{line_no}",
                ),
                licence=TemplateLicence(
                    spdx=PROCTHOR["spdx"], tier="tier1", text_sha256=licence_sha256
                ),
                extractor=extractor.PROCTHOR_EXTRACTOR,
                catalogue=catalogue,
                reference=reference,
                constants=constants,
            )
            if isinstance(got, str):
                reasons[got] += 1
                continue
            reasons["admitted"] += 1
            frags.append(got[0])
            recs.append(got[1])
    dropped_total: Counter[str] = Counter()
    for rec in recs:
        dropped_total.update(rec.dropped)
    sources: list[dict[str, Any]] = [
        {
            "kind": "procthor_10k",
            "url": PROCTHOR["url"],
            "commit": PROCTHOR["commit"],
            "spdx": PROCTHOR["spdx"],
            "file": path.name,
            "archive_sha256": archive,
            "licence_text_sha256": licence_sha256,
            "extractor": extractor.PROCTHOR_EXTRACTOR.model_dump(),
            "dropped_in_admitted_fragments": dict(sorted(dropped_total.items())),
        }
    ]
    doc = pool.pool_doc(
        family="apartment_v1",
        pool_id="study3b-apartment-draft",
        catalogue_sha256=catalogue.sha256(),
        sources=sources,
        counts={**dict(sorted(reasons.items()))},
        records=recs,
        fragments=frags,
    )
    if light_rig is not None and light_rig_licence is not None:
        world = _file_sha(light_rig)
        if world != SMALL_HOUSE["world_sha256"]:
            raise SystemExit(f"{light_rig} is not the approved file (sha256 {world})")
        lights, dropped = extractor.sdf_light_rig(light_rig.read_bytes())
        kept, record = admit_light_rig(
            lights,
            exemplar_id="ex-apt-rig-small-house",
            family="apartment_v1",
            dropped=dropped,
            source=TemplateSource(
                url=SMALL_HOUSE["url"],
                commit=SMALL_HOUSE["commit"],
                archive_sha256=world,
                retrieved_at=RETRIEVED_AT,
                item=f"worlds/{light_rig.name}",
            ),
            licence=TemplateLicence(
                spdx="MIT-0", tier="tier1", text_sha256=_file_sha(light_rig_licence)
            ),
            extractor=extractor.SDF_EXTRACTOR,
            catalogue=catalogue,
            constants=constants,
        )
        # Not in retrieval: the world has no room polygons, so it yields no layout fragment for EX-ret.
        doc["light_rigs"] = {
            record.exemplar_id: {"record": record.model_dump(mode="json"), "lights": kept}
        }
    return doc


def provenance_doc(licence_sha256: str, light_rig_licence: Path | None) -> dict[str, Any]:
    """The record of the operator-approved downloads behind the indoor pool (kept next to it)."""
    downloads: list[dict[str, Any]] = [
        {
            "what": "ProcTHOR-10K validation split (houses as JSON lines)",
            "file": "val.jsonl.gz",
            "stored_at": "/data/scenelab-assets/templates/procthor-10k/val.jsonl.gz (outside git, read-only)",
            "source_url": f"https://media.githubusercontent.com/media/allenai/procthor-10k/{PROCTHOR['commit']}/val.jsonl.gz",
            "repository": "allenai/procthor-10k",
            "commit": PROCTHOR["commit"],
            "git_lfs_oid_sha256": PROCTHOR["archive_sha256"],
            "bytes": PROCTHOR["bytes"],
            "sha256": PROCTHOR["archive_sha256"],
            "licence": {
                "spdx": "Apache-2.0",
                "text_sha256": licence_sha256,
                "how": "the repository's LICENSE (11,357 bytes) read through GitHub's licence API at the commit; not stored",
            },
            "downloaded_at": RETRIEVED_AT,
            "executed": False,
        },
        {
            "what": "AWS RoboMaker Small House world (SDF) and its licence",
            "files": ["worlds/small_house.world", "LICENSE"],
            "stored_at": "/data/scenelab-assets/templates/aws-small-house/ (outside git, read-only)",
            "repository": "aws-robotics/aws-robomaker-small-house-world (branch ros1, archived)",
            "commit": SMALL_HOUSE["commit"],
            "bytes": {
                "small_house.world": SMALL_HOUSE["world_bytes"],
                "LICENSE": SMALL_HOUSE["licence_bytes"],
            },
            "sha256": {
                "small_house.world": SMALL_HOUSE["world_sha256"],
                "LICENSE": _file_sha(light_rig_licence)
                if light_rig_licence
                else SMALL_HOUSE["licence_sha256"],
            },
            "licence": {
                "spdx": "MIT-0",
                "file": "LICENSE",
                "note": "MIT text without the notice clause",
            },
            "downloaded_at": RETRIEVED_AT,
            "executed": False,
            "use": "a light-rig record only: the world has no room polygons (its rooms are meshes), so it gives no layout fragment for EX-ret; no mesh was downloaded",
        },
    ]
    return {
        "schema": "scenelab.study3b.provenance/v1",
        "family": "apartment_v1",
        "downloads": downloads,
        "approval": {
            "by": "the operator, through the manager session's decision bar",
            "date": RETRIEVED_AT,
            "words": "Approve (a) and (b) (Recommended)",
            "covers": ["ProcTHOR-10K val.jsonl.gz", "small_house.world", "its LICENSE"],
            "not_approved": [
                "ProcTHOR-10K test split (offered, declined)",
                "ProcTHOR-10K train split",
            ],
        },
    }


def lock_doc() -> dict[str, Any]:
    pools: dict[str, Any] = {}
    for family in ("apartment_v1", "street_yard_v1"):
        path = pool.pool_path(family)
        if not path.is_file():
            pools[family] = None
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        pools[family] = {
            "path": path.relative_to(REPO).as_posix(),
            "sha256": pool.pool_sha256(doc),
            "fragments": len(doc["fragments"]),
            "catalogue_sha256": doc["catalogue_sha256"],
            "counts": doc["counts"],
            "light_rigs": sorted(doc.get("light_rigs", {})),
        }
        prov = path.with_name(f"{family}.provenance.json")
        if prov.is_file():
            pools[family]["provenance_sha256"] = _file_sha(prov)
    return {
        "schema": "scenelab.study3.lock/v1",
        "status": "DRAFT until Prereg-2 (G3b, Fri 8 Jan 2027): pools rebuilt after the catalogue (G2a) and constants (Prereg-1) freeze",
        "study3a": study3a_run.lock_section(REPO),
        "study3b": {
            "arms": list(pool.ARMS),
            "k": pool.K,
            "roots_per_arm": study3b.ROOTS,
            "retrieval_version": pool.RETRIEVAL_VERSION,
            "near_duplicate_distance": pool.NEAR_DUPLICATE,
            "canary": list(CANARY),
            "canary_reference_sha256": _file_sha(CANARY_REFERENCE),
            "audit_version": AUDIT_VERSION,
            "heading_sha256": pool.heading_text()[1],
            "pools": pools,
        },
        "code_sha256": {rel: _file_sha(REPO / rel) for rel in CODE},
    }


def write_lock() -> dict[str, Any]:
    doc = lock_doc()
    LOCK.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return doc


def check(strict: bool) -> list[str]:
    problems: list[str] = []
    for family in ("apartment_v1", "street_yard_v1"):
        path = pool.pool_path(family)
        if not path.is_file():
            continue
        catalogue, reference = _family(family)
        constants = family_constants(family) if strict else []
        problems += [
            f"{family}: {p}"
            for p in check_pool(
                path, catalogue=catalogue, reference=reference, constants=constants, strict=strict
            )
        ]
    committed = json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.is_file() else None
    if committed != lock_doc():
        problems.append(f"{LOCK.relative_to(REPO)} is stale: run scripts/study3_pools.py lock")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    yard = sub.add_parser("yard")
    yard.add_argument("--count", type=int, default=YARD_COUNT)
    yard.add_argument("--seed", type=int, default=YARD_SEED)
    indoor = sub.add_parser("indoor")
    indoor.add_argument("--procthor", type=Path, required=True)
    indoor.add_argument(
        "--procthor-licence-sha256",
        default=PROCTHOR_LICENCE_SHA256,
        help="SHA-256 of the repository's LICENSE (read through GitHub's licence API)",
    )
    indoor.add_argument("--light-rig", type=Path, default=None, help="AWS Small House SDF world")
    indoor.add_argument("--light-rig-licence", type=Path, default=None, help="its LICENSE file")
    sub.add_parser("lock")
    chk = sub.add_parser("check")
    chk.add_argument("--strict", action="store_true")
    args = parser.parse_args(argv)
    if args.cmd in ("yard", "indoor"):
        if args.cmd == "yard":
            doc = build_yard(args.count, args.seed)
        else:
            doc = build_indoor(
                args.procthor, args.procthor_licence_sha256, args.light_rig, args.light_rig_licence
            )
            PROVENANCE.write_text(
                json.dumps(
                    provenance_doc(args.procthor_licence_sha256, args.light_rig_licence),
                    indent=1,
                    sort_keys=True,
                )
                + "\n",
                encoding="utf-8",
            )
        digest = pool.write_pool(pool.pool_path(doc["family"]), doc)
        print(json.dumps({"family": doc["family"], "sha256": digest, "counts": doc["counts"]}))
        write_lock()
        return 0
    if args.cmd == "lock":
        print(json.dumps(write_lock()["study3b"]["pools"], indent=1))
        return 0
    problems = check(args.strict)
    for p in problems:
        print(p)
    print(json.dumps({"problems": len(problems), "strict": args.strict}))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
