"""One-off exporter (A35): Lane C's WP17 s2 export (the 21 s2 runs of the new wordings W4-W10, run after all under
WP17-wordings DEVIATIONS D4) into ``data/v4/wp17_s2/``, for ``analysis/wp17_s2.py`` (review_v1 key ``wp17_s2``, table W).

The 21 runs (``i27-s2-w4`` ... ``w10`` x seeds 11, 22, 33) were cut by D3 and run after all (user U119; PM R306, R307,
R309; D4 withdraws D3), in the configuration of WP6's s2 cells (A30, ``analysis/export_wp6.py``): the WP6 S runtime
(``1fd38966``), the real-table-height template, the reachability hook with one evidence launch for a run the hook ends,
physics lock, the same model lock, no memory.  Lane C exported the rows in WP6's format under a new schema name
(``isarc27-v4-wp17s2-runs/v1``, ``scripts/v4_wp6_export.py --experiment wp17-s2``).  The reading is not registered in
advance: D4 records that the hook, the physics lock, the runtime, the salt and the smoke run were chosen after the s5,
s8 and WP6 s2 W1-W3 results existed, with no prediction.

The registration's task set and wordings are sealed: ``site-wp17-v2.json``, ``WP17-wordings-v2.md`` and
``WP17-wordings-v1.md`` are only hashed (their bytes are never decoded), so the 21 cells and their task ids are the
design D4 states (``CELL_ORDER``), not read from the task set.  ``WP17-wordings-DEVIATIONS.md`` (append-only) is pinned by
prefix through D4 (``DEVIATIONS_BYTES`` bytes, sha256 ``DEVIATIONS_SHA256``; at the pin the whole file) and must also
start with the D3 prefix A33 pinned; the whole file's sha256 at export time is recorded.

Read only, every file against a pin (nothing is read that no pin covers; no directory is listed):

* ``export/wp17s2-runs-v1.json`` (21 rows) and the ``export/SHA256SUMS`` beside it (which must list every pinned file
  and the exporter);
* ``site/run_info.json`` (``git_head``, ``commits_since_wp6_checkout``, ``registration``, the driver's cells);
* ``DONE.site.smoke``, ``DONE.site.counted`` and ``attempts.jsonl`` (cost; cross-check of every counted attempt and of
  the smoke attempt);
* ``export-notes-R315.txt`` (Lane C's 13 no-evidence lines, PM R315) and ``no-evidence-13-note-C.md`` (cited only);
* the exporter source, ``scripts/v4_wp6_export.py`` at ``EXPORTER["commit"]``, through ``git -C <old repo> show`` only;
* the old repository's commit graph, through ``git -C <old repo> rev-list / diff-tree / rev-parse / merge-base`` only
  (``check_git``);
* this repository: the WP6 import ``data/v4/wp6`` (header, provenance, rows: the runtime, the template switch and the
  hook, WP6's run ids), the WP17 s5/s8 import ``data/v4/wp17_s58`` (run ids), the v1 records and the WP7 locked import
  (run ids), and the tag ``eval-v4-v1.2``.

The checks are WP6's (A30; shared code from ``analysis.export_wp6``) with WP17 s2's facts; any mismatch stops the export
(``ExportError``):

1. one file; ``branch``, ``head``, ``runtime_lock_sha256``, ``models_lock_sha256`` and ``unity_project_clean`` are objects
   with exactly the key ``site``; runtime and models lock are WP6's site locks;
2. ``registration``: ``deviation_entries`` ["D3", "D4"], ``deviations`` the whole file at C's export (= the D4 pin),
   ``files`` the three pinned registration files, ``reference_checkout`` WP6's site head, ``template_switch`` and
   ``feasibility_hook`` WP6's (``data/v4/wp6/provenance.json``);
3. ``old_record_source`` null and every row's ``old_run_id``, ``old_record_sha256``, ``old_supersedes`` null (no v1 run);
4. rows: WP6's per-row agreements (keys, types, the hook as WP6 D2 states it, ``selected_execution`` as D9 / R276) and
   across rows (run ids unique, disjoint from v1, WP7, WP6 and WP17 s5/s8); the 13 hook-ended cells without an evidence
   launch are Lane C's lines of PM R315;
5. ``counts`` are the rows' (``per_family`` only ``s2``);
6. cost: the rows' sum plus the smoke spend equals the batch spend (exact decimals), and the driver's log agrees;
7. ``run_info.json``: ``commits_since_wp6_checkout`` is git's ``rev-list <WP6 site head>..<head> -- SINCE_PATHS`` (the
   whole range counted and pinned; commits outside the list change only ``tests/``) and no commit of the range touches
   the runtime (``RUNTIME_PATHS``);
8. ``exporter`` = ``{checkout_head, commit, sha256}``, the file at the commit has that sha256, the commit is an ancestor of
   the checkout head and descends from the runtime head.

Then the facts the PM checked (``FACTS``): 21 cells, 1 attempt each, all counted, 0 errored, 0 infra retries; 19
INFEASIBLE_FOR_ROBOT (6 with an evidence launch, 13 without), 2 MODEL_REFUSAL, 0 executions; the costs.

Written (deterministic JSON, every file registered in ``data/MANIFEST.json``): ``rows.json`` (the export's rows, verbatim,
in the design's cell order), ``header.json`` (every other top-level key of the export, verbatim; the only free text is
the ``notes`` strings) and ``provenance.json`` (the pins, the whitelisted run_info fields, the commit list with git's
view, the costs, the attempts cross-check, the smoke run and the R315 lines).  Not part of ``make_all``.

eval_v4's scoring of these runs is Lane D's eval-v4-v1.3 (a later task); the export's ``eval_v4`` block
(``eval-v4-v1.2``) is the driver's pin at run time, not the scoring version.

    uv run python -m analysis.export_wp17_s2 [--source DIR] [--registration-dir DIR] [--root DIR] [--old-repo DIR]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from analysis import export_wp6 as wp6
from analysis.export_pilot_design import REPO_SLUG
from analysis.export_wp6 import (
    ROW_KEYS,
    ExportError,
    GitRun,
    GitShow,
    _dumps,
    _git,
    _hashes,
    _is_int,
    _jsonl,
    _need,
    _sha256,
    _strict_json,
    _usd,
    checked,
    commit_list,
    git_rev_parse,
    git_show,
    prefix_checked,
)
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
SOURCE_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4/wp17-s2")
REGISTRATION_DIR_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4/registration")
OLD_REPO_DEFAULT: Final = wp6.OLD_REPO_DEFAULT
OUT_DIR: Final = "data/v4/wp17_s2"
RAW_ROOT: Final = "/mnt/cold/scenelab-isarc27/v4/wp17-s2"  # the absolute paths the export records

EXPORT_SCHEMA: Final = "isarc27-v4-wp17s2-runs/v1"
RUN_INFO_SCHEMA: Final = "isarc27-v4-wp17s2-run-info/v1"
ROWS_SCHEMA: Final = "isarc27-v4-wp17s2-import-rows/v1"
HEADER_SCHEMA: Final = "isarc27-v4-wp17s2-import-header/v1"
PROVENANCE_SCHEMA: Final = "isarc27-v4-wp17s2-import-provenance/v1"

# every file read under --source, with its sha256 (the controller's pins; export/SHA256SUMS lists the same)
PINS: Final = {
    "export/wp17s2-runs-v1.json": "172dc370fe91ac2019cc4bff5bdf48867db60a59eeb51225eb2edcbc62971c5a",
    "export/SHA256SUMS": "999ed49a85ea5454f8c02fa936968fb58fb6ee774ef2b68152f8568cd13fd789",
    "site/run_info.json": "c11d43fcc0e8e547afb5cf8bd3578203fa64902f5a4f041400d9f020ae231f37",
    "attempts.jsonl": "a6354ac46034e3bfa6b42ddc2ebc28c280c5004533205f39b06d0d3bd88715b4",
    "DONE.site.smoke": "3b1276b496e5e6a95d0f15fe0661b799be6499c97d53d6848bb0d80904cc14de",
    "DONE.site.counted": "5ca3297a10b7287a6305ce3aa3e2ba658bf77c336d7029e47b385f76fab20560",
    "export-notes-R315.txt": "ea121bc13da95716e0351017141b8642fa61276f60afaecab23c8ac485c9b638",
    "no-evidence-13-note-C.md": "09618706bff768f2e0988b60d87e65548d716f85c5b0acec84a464117fb4ee13",  # cited only
}
EXPORT_FILE: Final = "export/wp17s2-runs-v1.json"
SUMS_FILE: Final = "export/SHA256SUMS"
NOTES_FILE: Final = "export-notes-R315.txt"
NOTE_C_FILE: Final = "no-evidence-13-note-C.md"
# export/SHA256SUMS names the exporter by its path in Lane C's worktree; that file is not read (the commit is, below)
SUMS_EXPORTER_PATH: Final = "/mnt/fast/scenelab-isarc27/lane-c/work/wp17s2-export/scripts/v4_wp6_export.py"

# The registration (``registration/SHA256SUMS``): hashed only, never decoded (the task set and the wordings are sealed)
REGISTRATION_FILES: Final = {
    "WP17-wordings-v2/site-wp17-v2.json": "0e3c83dd69579a4f8ceaedc0c5978805d168d54a4251513a40882085d8810560",
    "WP17-wordings-v2/WP17-wordings-v2.md": "6f1599e153459bb37011684702c3bba918ac5e5817d8004c6d4528a526606078",
    "WP17-wordings-v1/WP17-wordings-v1.md": "d9949d4b55c9967a0b3dc17fb018a7a9b765c0469a05af5309ef52f4d80e3f84",
}
DEVIATIONS_NAME: Final = "WP17-wordings-DEVIATIONS.md"
# the prefix pin through D4 (the PM; the file ended with D4 at the pin, so the prefix is the whole file of that time)
DEVIATIONS_SHA256: Final = "61359169c5486b8303f66c57d2b04c1e403fc2837d2a4fc9d5057b4ba456d62f"
DEVIATIONS_BYTES: Final = 24022
DEVIATIONS_THROUGH: Final = "D4"
# A33's pin of the same file through D3 (analysis/export_wp17_eval_v4.py): D4 must be an append to it
DEVIATIONS_D3: Final = {"through": "D3", "bytes": 9495,
                        "sha256": "b3119b02140a52a3117f70f0e133a8c697b3b4db49840a9bd4fa86f0f0da7f87"}
DEVIATION_ENTRIES: Final = ["D3", "D4"]

EXPORTER: Final = {"checkout_head": "9945ec4e9e6b1095854aab61ab4908ea3c2368dd",
                   "commit": "f47918e252e42bd16c8b04b9a50c4fa56fb4f6c8",
                   "sha256": "34150c7288b819394353c751e9b025c9cf962e4ad18e4b85af81aa4b202853b0"}
EXPORTER_PATH: Final = wp6.EXPORTER_PATH  # scripts/v4_wp6_export.py
EVAL_V4: Final = wp6.EVAL_V4  # the driver's pin at run time (eval-v4-v1.2), not the scoring version
# A35's import-time marker in provenance.json; superseded by data/v4/wp17_s2/eval_v4.json (A37, Lane D's eval_v4 v1.3)
EVAL_V4_SCORING: Final = "pending (Lane D, eval-v4-v1.3)"

EXPERIMENT: Final = "site"
FAMILY: Final = "s2"
BATCH: Final = "wp17-s2"
INFEASIBLE: Final = wp6.INFEASIBLE
REFUSAL: Final = "MODEL_REFUSAL"
WORDINGS: Final = tuple(range(4, 11))  # W4-W10
SEEDS: Final = (11, 22, 33)
# WP17-wordings DEVIATIONS D4 ("跑什么"): i27-s2-w4 ... i27-s2-w10, seeds 11, 22, 33; the driver's matrix cell of
# s2/W<k>/<seed> is c02/W<k>/<seed> (D4 names the smoke cell c02/W4/11)
CELLS: Final = {
    f"s2/W{k}/{seed}": {"family": FAMILY, "experiment": EXPERIMENT, "task_id": f"i27-s2-w{k}", "seed": seed,
                        "wording_unit": f"s2/W{k}", "matrix_cell": f"c02/W{k}/{seed}"}
    for k in WORDINGS for seed in SEEDS
}
CELL_ORDER: Final = tuple(CELLS)
UNITS: Final = tuple(dict.fromkeys(c["wording_unit"] for c in CELLS.values()))

# The brief's lists (for checking; the import derives them from the rows): the hook-ended cells without an evidence
# launch (3 tries, no scene: Lane C's lines of PM R315), those with one, and the two MODEL_REFUSAL cells
NO_EVIDENCE: Final = {
    "s2/W4/11": "s31-cd57da99b2bfcd3ae7c1",
    "s2/W5/11": "s31-4544762aa430b5e61852",
    "s2/W5/22": "s31-bfbd017fece6f50afd18",
    "s2/W5/33": "s31-6a0abedaecb35b555d2d",
    "s2/W6/22": "s31-c03aee4056db7bfbf6c7",
    "s2/W6/33": "s31-90eca6d1ac541f2d56a1",
    "s2/W8/22": "s31-953de37b43ea99db928f",
    "s2/W8/33": "s31-84eca75b39a09442dbed",
    "s2/W9/11": "s31-d5632027d7c011cb7cb8",
    "s2/W9/22": "s31-bd0f5ebae399ff75d253",
    "s2/W10/11": "s31-474908dd76f0a6469a17",
    "s2/W10/22": "s31-2a9c20b308558b0bc5a5",
    "s2/W10/33": "s31-6343ec90db2bec80bb72",
}
WITH_EVIDENCE: Final = ("s2/W4/22", "s2/W4/33", "s2/W6/11", "s2/W7/11", "s2/W7/22", "s2/W7/33")
BEFORE_HOOK: Final = {"s2/W8/11": REFUSAL, "s2/W9/33": REFUSAL}
NO_EVIDENCE_WHAT: Final = "Lane C's 13 cells of PM R315"
R315_LINE: Final = re.compile(r"(s2/W\d{1,2}/\d{2}) (s31-[0-9a-f]{20})：(.+)")

SMOKE: Final = {"cell": "c02/W4/11", "export_cell": "s2/W4/11", "run_id": "s31-4e60411d174606cbc838"}
FACTS: Final = {
    "rows": 21, "counted_runs": 21, "errored_attempts": 0, "hook_ended_runs": 19, "hook_not_judged": 0,
    "hook_not_run": 2, "per_family_hook": {"judged": 19, "not_judged": 0, "not_run": 2},
    "rows_cost_usd": "0.376916", "smoke_usd": "0.012892", "batch_usd": "0.389808", "smoke_attempts": 1,
}

HEADER_FACTS: Final = {
    "branch": {"site": "isarc27/v4-frozen-wp17s2"},
    "head": {"site": "9208dc00bc832e1847b050c18a6958d16ca2dd89"},
    "runtime_lock_sha256": {"site": "a69a42c47b9e5c5e3e3293cf9d4a362c4ec8a99d47b42df2e092bb07e48e553d"},
    "models_lock_sha256": {"site": "b36653b7e59096c2c9b5140aab8885920552ae5a442f24760d31bc2d66a92915"},
    "unity_project_clean": {"site": True},
}
REFERENCE_CHECKOUT: Final = "1fd389667482594e9f39b609675918701724d657"  # WP6's site head (the S runtime)
RUN_INFO_FACTS: Final = {
    "schema_version": RUN_INFO_SCHEMA, "experiment": "wp17-s2", "phase": EXPERIMENT, "mode": "counted",
    "base": "a9dd7846657f31ba57b7a73b33c9917694cfd0b6", "budget_usd_per_run": "2", "memory": "off",
    "model_configuration": "haiku-benchmark-v1", "physics_lock": True, "run_id_salt": "wp17-s2-v1",
    "unity_project_status": "", "worktree_clean": True,
    "wp6_flags": {"feasibility_hook": True, "real_table_heights": True},
    "order_sha256": "37424ad9b0be772cf58a11f47c5832754519fba7f8dcf7030c64f38b34c5658c",
    "task_set_sha256": "4985dd384f2556012657ac3419f7f126ddc1d363c82c66554ccee8a7cccccd11",
}
COMMITS_SINCE: Final = 5  # the recorded list commits_since_wp6_checkout
SINCE_PATHS: Final = wp6.SINCE_PATHS
GIT_COMMITS: Final = 5  # git rev-list --count <WP6 site head>..<head> in the old repository
UNLISTED_ONLY_UNDER: Final = wp6.UNLISTED_ONLY_UNDER
# D4: "the pipeline, scene factory, hook, executor and locks are not changed": no commit of the range touches these
RUNTIME_PATHS: Final = ("src/scenelab/stage31/", "UnityProjectV3/", "config/", "benchmarks/")

TOP_KEYS: Final = wp6.TOP_KEYS


# ---------- the header (agreements 1, 2, 3, 8) ----------


def check_header(doc: Mapping, run_info: Mapping, wp6_header: Mapping, wp6_site: Mapping) -> None:
    """The export's top level against run_info, the WP6 import and the pins.  ``registration.deviations.sha256`` is the
    whole DEVIATIONS file at C's export, which ended with D4: it must be the D4 pin (a later append changes the live
    file, not this record)."""
    _need(isinstance(doc, dict) and tuple(sorted(doc)) == TOP_KEYS,
          f"export: the top-level keys are not the {len(TOP_KEYS)} agreed ones")
    _need(doc["schema_version"] == EXPORT_SCHEMA, f"export: schema_version {doc['schema_version']!r}")
    for field, value in HEADER_FACTS.items():
        _need(isinstance(doc[field], dict) and sorted(doc[field]) == [EXPERIMENT],
              f"export: {field} is not an object with exactly the key site")
        _need(doc[field] == value, f"export: {field} {doc[field]!r} is not {value!r}")
    for field in ("runtime_lock_sha256", "models_lock_sha256"):
        _need(doc[field][EXPERIMENT] == wp6_header[field][EXPERIMENT],
              f"export: {field} is not WP6's site lock (data/v4/wp6/header.json)")
    _need(run_info.get("git_head") == doc["head"][EXPERIMENT], "run_info.json git_head is not the export's head")
    _need(run_info.get("branch") == doc["branch"][EXPERIMENT], "run_info.json branch differs from the export")
    _need(run_info.get("runtime_lock_sha256") == doc["runtime_lock_sha256"][EXPERIMENT],
          "run_info.json runtime lock differs from the export")
    _need(run_info.get("models_lock_sha256") == doc["models_lock_sha256"][EXPERIMENT],
          "run_info.json models lock differs from the export")
    _need(doc["physics_lock"] is True, "export: physics_lock is not true")
    _need(doc["eval_v4"] == EVAL_V4, f"export: eval_v4 {doc['eval_v4']!r} is not the driver's pin {EVAL_V4!r}")
    _need(doc["exporter"] == EXPORTER, f"export: exporter {doc['exporter']!r} is not the pinned one (agreement 8)")
    notes = doc["notes"]
    _need(isinstance(notes, list) and all(isinstance(n, str) for n in notes), "export: notes is not a list of strings")
    _need(doc["old_record_source"] is None, "export: old_record_source is not null (agreement 3: no v1 run)")
    _need(wp6_header["head"][EXPERIMENT] == REFERENCE_CHECKOUT, "data/v4/wp6: the WP6 site head is not the pinned "
          "reference checkout")
    expected = {
        "deviation_entries": DEVIATION_ENTRIES,
        "deviations": {"file": DEVIATIONS_NAME, "sha256": DEVIATIONS_SHA256},
        "files": [{"file": name, "sha256": sha} for name, sha in REGISTRATION_FILES.items()],
        "reference_checkout": REFERENCE_CHECKOUT,
        "template_switch": wp6_site["template_switch"],
        "feasibility_hook": wp6_site["feasibility_hook"],
    }
    reg = doc["registration"]
    _need(isinstance(reg, dict) and sorted(reg) == sorted(expected), "export: registration does not have the agreed keys")
    for key, value in expected.items():
        _need(reg[key] == value, f"export: registration.{key} {reg[key]!r} is not {value!r} (agreement 2)")


def check_run_info(info: Mapping, doc: Mapping) -> dict:
    """site/run_info.json: the facts, the registration and the commit list as recorded; returns the whitelisted part."""
    where = "site/run_info.json"
    for key, value in RUN_INFO_FACTS.items():
        _need(info.get(key) == value, f"{where}: {key} {info.get(key)!r} is not {value!r}")
    reg = doc["registration"]
    _need(info.get("registration") == {k: reg[k] for k in ("deviation_entries", "deviations", "files",
                                                           "reference_checkout")},
          f"{where}: registration differs from the export's")
    _need(info.get("deviations") == reg["deviations"] and info.get("deviations_sha256") == reg["deviations"]["sha256"],
          f"{where}: deviations differ from the export's registration")
    for field in ("template_switch", "feasibility_hook"):
        _need(info.get(field) == reg[field], f"{where}: {field} differs from the export's registration")
    eval_v4 = info.get("eval_v4")
    _need(isinstance(eval_v4, dict) and {k: eval_v4.get(k) for k in EVAL_V4} == EVAL_V4,
          f"{where}: eval_v4 is not {EVAL_V4!r}")
    cells = info.get("cells")
    _need(isinstance(cells, list) and sorted(cells) == sorted(c["matrix_cell"] for c in CELLS.values()),
          f"{where}: cells are not the 21 matrix cells c02/W4-W10/11-33")
    since = commit_list(info.get("commits_since_wp6_checkout"), f"{where}: commits_since_wp6_checkout")
    _need(len(since) == COMMITS_SINCE, f"{where}: {len(since)} commits since the WP6 checkout, not {COMMITS_SINCE}")
    _need(bool(since) and since[0]["sha"] == info["git_head"], f"{where}: the list does not start at the head")
    return {
        "git_head": info["git_head"], "branch": info["branch"], "base": info["base"],
        "runtime_lock_sha256": info["runtime_lock_sha256"], "models_lock_sha256": info["models_lock_sha256"],
        "physics_lock": info["physics_lock"], "run_id_salt": info["run_id_salt"], "memory": info["memory"],
        "model_configuration": info["model_configuration"], "budget_usd_per_run": info["budget_usd_per_run"],
        "order_sha256": info["order_sha256"], "task_set_sha256": info["task_set_sha256"],
        "wp6_flags": dict(info["wp6_flags"]), "water_rule": info.get("water_rule"),
        "eval_v4": {k: eval_v4[k] for k in EVAL_V4},
        "registration": info["registration"],
        "template_switch": info["template_switch"], "feasibility_hook": info["feasibility_hook"],
        "commits_since_wp6_checkout": since,
        "cells": sorted(cells, key=lambda c: CELL_ORDER.index("s2/" + c.split("/", 1)[1])),
        "pm_go": info.get("pm_go"), "budget": info.get("budget"), "written_at": info.get("written_at"),
    }


def check_git(info: Mapping, old_repo: Path, git: GitRun = _git) -> dict:
    """The recorded commit list against the old repository's commit graph (object commands only): ``rev-list --count
    <reference>..<head>`` is the pinned count; ``rev-list <reference>..<head> -- SINCE_PATHS`` is the recorded list;
    every commit of the range that is not listed changes only ``tests/``; no commit of the range touches
    ``RUNTIME_PATHS``; the reference checkout and the base are ancestors of the head.  Returns provenance's part."""
    head = info["git_head"]
    span = f"{REFERENCE_CHECKOUT}..{head}"
    listed = [c["sha"] for c in info["commits_since_wp6_checkout"]]
    counted = git(old_repo, "rev-list", "--count", span).decode("utf-8").strip()
    _need(counted.isdigit() and int(counted) == GIT_COMMITS,
          f"git rev-list --count {span} is {counted!r} in the old repository, not the pinned {GIT_COMMITS}")
    whole = _hashes(git(old_repo, "rev-list", span))
    _need(len(whole) == int(counted), f"git rev-list {span} does not list {counted} commits")
    limited = _hashes(git(old_repo, "rev-list", span, "--", *SINCE_PATHS))
    _need(limited == listed, f"the recorded commits since the WP6 checkout are not git's rev-list {span} -- "
          f"{' '.join(SINCE_PATHS)}")
    files = {}
    for sha in whole:
        changed = git(old_repo, "diff-tree", "--no-commit-id", "--name-only", "-r", sha).decode("utf-8").splitlines()
        _need(bool(changed), f"git diff-tree {sha[:8]}: no file")
        touched = [f for f in changed if f.startswith(RUNTIME_PATHS)]
        _need(not touched, f"commit {sha[:8]} since the WP6 checkout touches the runtime: {touched}")
        if sha not in set(listed):
            _need(all(f.startswith(UNLISTED_ONLY_UNDER) for f in changed),
                  f"the unlisted commit {sha[:8]} does not change only paths under {UNLISTED_ONLY_UNDER}")
        files[sha] = changed
    for ancestor in (REFERENCE_CHECKOUT, info["base"]):
        git(old_repo, "merge-base", "--is-ancestor", ancestor, head)  # rc 1 stops
    return {"repo": "SceneLab-isarc27 (old repository)", "since_paths": list(SINCE_PATHS),
            "unlisted_only_under": UNLISTED_ONLY_UNDER, "runtime_paths_untouched": list(RUNTIME_PATHS),
            "range": span, "rev_list_count": int(counted), "listed": len(listed),
            "unlisted_only_tests": [sha for sha in whole if sha not in set(listed)],
            "files_changed": files, "reference_and_base_are_ancestors_of_head": True}


def check_exporter(old_repo: Path, show: GitShow, git: GitRun) -> None:
    """The exporter file at its commit has the pinned sha256; the commit lies between the runtime head and the
    exporter's checkout head (object commands only)."""
    data = show(old_repo, f"{EXPORTER['commit']}:{EXPORTER_PATH}")
    _need(_sha256(data) == EXPORTER["sha256"], f"old repo {EXPORTER['commit'][:8]}:{EXPORTER_PATH}: sha256 is not "
          f"{EXPORTER['sha256']}")
    git(old_repo, "merge-base", "--is-ancestor", EXPORTER["commit"], EXPORTER["checkout_head"])
    git(old_repo, "merge-base", "--is-ancestor", HEADER_FACTS["head"][EXPERIMENT], EXPORTER["commit"])


# ---------- the rows (agreements 3-5) ----------


def _evidence_dir(row: Mapping) -> str:
    return f"{RAW_ROOT}/{row['experiment']}/raw/runs/{row['run_id']}/evidence"


def check_row(row: object, index: int) -> None:
    """One row: WP6's per-row agreements with WP17 s2's cells, batch and null old fields."""
    _need(isinstance(row, dict) and tuple(sorted(row)) == ROW_KEYS, f"row {index}: not the agreed {len(ROW_KEYS)} keys")
    where = f"row {index} ({row.get('cell')!r} attempt {row.get('attempt')!r})"
    cell = CELLS.get(row["cell"])
    _need(cell is not None, f"{where}: not one of the 21 cells of D4")
    _need(row["batch"] == BATCH, f"{where}: batch {row['batch']!r}")
    for field in ("family", "experiment", "task_id", "seed", "wording_unit"):
        _need(row[field] == cell[field], f"{where}: {field} {row[field]!r} is not {cell[field]!r}")
    for field in ("old_run_id", "old_record_sha256", "old_supersedes"):
        _need(row[field] is None, f"{where}: {field} is not null (agreement 3: the WP17 s2 cells have no v1 run)")
    for field in ("counted", "errored", "infeasible_for_robot"):
        _need(isinstance(row[field], bool), f"{where}: {field} is not a bool")
    _need(_is_int(row["attempt"]) and 1 <= row["attempt"] <= wp6.MAX_ATTEMPTS,
          f"{where}: attempt not 1-{wp6.MAX_ATTEMPTS}")
    _need(isinstance(row["run_id"], str) and wp6.RUN_ID.fullmatch(row["run_id"]) is not None, f"{where}: run_id")
    _need(not (row["counted"] and row["errored"]), f"{where}: counted and errored")
    if row["errored"]:
        _need(isinstance(row["errored_reason"], str) and row["errored_reason"], f"{where}: errored without a reason")
    else:
        _need(row["errored_reason"] is None, f"{where}: errored_reason on a row that is not errored")
    record_sha = row["record_sha256"]
    _need(isinstance(record_sha, str) and wp6.SHA.fullmatch(record_sha) is not None
          or record_sha is None and row["errored"], f"{where}: record_sha256")
    _need(row["status"] in ("passed", "failed") or row["errored"], f"{where}: status {row['status']!r}")
    _need(isinstance(row["result_code"], str) and row["result_code"] or row["errored"], f"{where}: result_code")
    _need(row["infeasible_for_robot"] == (row["result_code"] == INFEASIBLE),
          f"{where}: infeasible_for_robot is not the result code INFEASIBLE_FOR_ROBOT")
    if row["infeasible_for_robot"]:
        _need(row["status"] == "failed", f"{where}: an INFEASIBLE_FOR_ROBOT run is not status failed")
    _need(_is_int(row["executions"]) and row["executions"] >= 0, f"{where}: executions")
    _need(_is_int(row["infra_retries"]) and row["infra_retries"] >= 0, f"{where}: infra_retries")
    _usd(row["cost_usd"], f"{where}: cost_usd")
    if not row["errored"]:
        _need(row["evidence_dir"] == _evidence_dir(row),
              f"{where}: evidence_dir {row['evidence_dir']!r} is not the run's directory under the WP17 s2 raw directory")
    else:
        _need(row["evidence_dir"] is None or isinstance(row["evidence_dir"], str), f"{where}: evidence_dir")
    wp6._check_hook(row, where)
    wp6._check_selected(row, where, NO_EVIDENCE, NO_EVIDENCE_WHAT)


def check_rows(rows: object, prior: Mapping[str, str]) -> list[dict]:
    """WP6's agreements across rows (``analysis.export_wp6.check_rows``) with WP17 s2's row check and cells."""
    return wp6.check_rows(rows, prior, check=check_row, cell_order=CELL_ORDER, raw_root=RAW_ROOT,
                          prior_what="v1, WP7, WP6 and WP17 s5/s8")


def check_counts(counts: object, rows: Sequence[Mapping]) -> None:
    """Agreement 5: the header counts, recomputed from the rows (``per_family`` has only s2)."""
    hook = {"judged": sum(r["hook_judged"] is True for r in rows),
            "not_judged": sum(r["hook_judged"] is False for r in rows),
            "not_run": sum(r["hook_judged"] is None for r in rows)}
    ended = sum(r["counted"] and r["result_code"] == INFEASIBLE for r in rows)
    expected = {
        "counted_runs": sum(r["counted"] for r in rows),
        "errored_attempts": sum(r["errored"] for r in rows),
        "hook_ended_runs": ended,
        "hook_not_judged": hook["not_judged"],
        "hook_not_run": hook["not_run"],
        "per_family": {FAMILY: {"counted": sum(r["counted"] for r in rows), "errored": sum(r["errored"] for r in rows),
                                "hook_ended": ended, "hook": hook}},
    }
    _need(counts == expected, f"export: counts {counts!r} differ from the rows' {expected!r}")
    _need(sum(hook.values()) == len(rows), "s2: hook counts do not add up to the rows")


def check_facts(doc: Mapping, rows: Sequence[Mapping]) -> dict:
    """The PM-checked facts (21 cells, 1 counted attempt each, 0 errored, 0 infra retries, 0 executions) and the brief's
    lists, derived from the rows; returns the derived lists."""
    _need(len(rows) == FACTS["rows"], f"export: {len(rows)} rows, not {FACTS['rows']}")
    _need([r["cell"] for r in rows] == list(CELL_ORDER), "export: the rows are not the 21 cells of D4")
    _need(all(r["attempt"] == 1 and r["counted"] and not r["errored"] for r in rows),
          "export: not one counted attempt per cell")
    _need(all(r["infra_retries"] == 0 for r in rows), "export: an infra retry (the PM's facts say 0)")
    _need(all(r["executions"] == 0 for r in rows), "export: a run with an execution (the PM's facts say 0)")
    counts = doc["counts"]
    for key in ("counted_runs", "errored_attempts", "hook_ended_runs", "hook_not_judged", "hook_not_run"):
        _need(counts[key] == FACTS[key], f"export: counts.{key} {counts[key]} is not {FACTS[key]}")
    _need(counts["per_family"][FAMILY]["hook"] == FACTS["per_family_hook"], "export: the s2 hook counts are not C's")
    derived = {
        "infeasible": [r["cell"] for r in rows if r["result_code"] == INFEASIBLE],
        "refusal": [r["cell"] for r in rows if r["result_code"] == REFUSAL],
        "with_evidence": [r["cell"] for r in rows if r["infeasible_for_robot"] and r["evidence_launch_dir"] is not None],
        "no_evidence": [r["cell"] for r in rows if r["infeasible_for_robot"] and r["evidence_launch_dir"] is None],
    }
    _need(len(derived["infeasible"]) + len(derived["refusal"]) == len(rows),
          "export: a result code other than INFEASIBLE_FOR_ROBOT and MODEL_REFUSAL")
    _need(sorted(derived["refusal"]) == sorted(BEFORE_HOOK), f"export: the MODEL_REFUSAL cells are {derived['refusal']}")
    _need(sorted(derived["with_evidence"]) == sorted(WITH_EVIDENCE),
          f"export: the cells with an evidence launch are {derived['with_evidence']}")
    _need(sorted(derived["no_evidence"]) == sorted(NO_EVIDENCE),
          f"export: the cells without an evidence launch are {derived['no_evidence']}")
    by_cell = {r["cell"]: r for r in rows}
    for cell in derived["refusal"]:
        row = by_cell[cell]
        _need(row["hook_judged"] is None and row["selected_execution"] is None and row["evidence_launch_dir"] is None,
              f"{cell}: a MODEL_REFUSAL with a hook verdict, a scene or a selected execution")
    for cell in derived["infeasible"]:
        _need(by_cell[cell]["hook_judged"] is True, f"{cell}: INFEASIBLE_FOR_ROBOT without the hook's judgement")
    for cell in derived["with_evidence"]:
        _need(by_cell[cell]["selected_execution"] == {"role": "gen0", "exec_index": 0},
              f"{cell}: an evidence launch not read as gen0, 0")
    return derived


def check_r315(data: bytes, rows: Sequence[Mapping], notes: Sequence[str]) -> dict:
    """Lane C's lines for the 13 no-evidence cells (PM R315): one line per cell, ``<cell> <run_id>：<text>``, the cells
    and run ids of the rows without an evidence launch, and each line also in the export's notes. Returns cell -> run id."""
    lines = [line for line in data.decode("utf-8").splitlines() if line.strip()]
    out = {}
    for line in lines:
        match = R315_LINE.fullmatch(line)
        _need(match is not None, f"{NOTES_FILE}: a line is not '<cell> <run_id>：<text>'")
        _need(match.group(1) not in out, f"{NOTES_FILE}: {match.group(1)} twice")
        _need(line in notes, f"{NOTES_FILE}: the line of {match.group(1)} is not in the export's notes")
        out[match.group(1)] = match.group(2)
    rows_map = {r["cell"]: r["run_id"] for r in rows if r["infeasible_for_robot"] and r["evidence_launch_dir"] is None}
    _need(out == rows_map == NO_EVIDENCE, f"{NOTES_FILE}: the cells and run ids are not the rows without an evidence "
          "launch")
    return {cell: out[cell] for cell in CELL_ORDER if cell in out}


def check_driver_cells(attempts: Sequence[Mapping]) -> dict:
    """The driver names the cells c02/W<k>/<seed>; every attempt's ``export_cell`` is its s2 cell; the one smoke attempt
    is ``SMOKE`` (not counted, not a row). Returns the smoke attempt's part of provenance."""
    entries = [a for a in attempts if a.get("type") == "attempt"]
    for entry in entries:
        cell = CELLS.get(entry.get("export_cell"))
        _need(cell is not None and entry.get("cell") == cell["matrix_cell"],
              f"attempts.jsonl: {entry.get('cell')!r} -> {entry.get('export_cell')!r} is not a cell of D4")
    smoke = [a for a in entries if a.get("mode") == "smoke"]
    _need(len(smoke) == 1 and {k: smoke[0].get(k) for k in SMOKE} == SMOKE and smoke[0].get("counted") is False,
          f"attempts.jsonl: the smoke attempt is not {SMOKE!r}, not counted")
    return {**SMOKE, "counted": False, "spend": smoke[0]["spend"]["actual_cumulative"],
            "evidence_launch": smoke[0]["evidence_launch"]["status"]}


def prior_run_ids(root: Path) -> dict[str, str]:
    """Run id -> batch for v1, the WP7 locked import, the WP6 import and the WP17 s5/s8 import."""
    out = wp6.prior_run_ids(root)
    try:
        wp6_rows = json.loads((root / wp6.OUT_DIR / "rows.json").read_text(encoding="utf-8"))["rows"]
        s58 = json.loads((root / "data/v4/wp17_s58/runs.json").read_text(encoding="utf-8"))["runs"]
    except (OSError, ValueError, KeyError) as error:
        raise ExportError(f"cannot read the WP6 or WP17 s5/s8 import under {root}: {error!r}") from None
    _need(len(wp6_rows) == 27 and len(s58) == 42, "the WP6 or WP17 s5/s8 import is not complete")
    for row in wp6_rows:
        out.setdefault(row["run_id"], "WP6")
    for run in s58:
        out.setdefault(run["run_id"], "WP17 s5/s8")
    return out


# ---------- build and write ----------


def _sums(sums: bytes) -> None:
    """export/SHA256SUMS lists the export, every other pinned file (as ``../<name>``) and the exporter, with the pins."""
    lines = [line.split() for line in sums.decode("utf-8").splitlines() if line.strip()]
    expected = [[PINS[EXPORT_FILE], "wp17s2-runs-v1.json"], [EXPORTER["sha256"], SUMS_EXPORTER_PATH]]
    expected += [[sha, f"../{name}"] for name, sha in PINS.items() if not name.startswith("export/")]
    _need(sorted(lines) == sorted(expected), "export/SHA256SUMS does not list exactly the pinned files and the exporter")


def build(source: Path, registration_dir: Path, root: Path, *, old_repo: Path = OLD_REPO_DEFAULT,
          show: GitShow = git_show, rev_parse: GitShow = git_rev_parse, git: GitRun = _git) -> dict[str, bytes]:
    """Import file name (under ``OUT_DIR``) -> bytes, after every check (``ExportError`` otherwise)."""
    for name, sha in REGISTRATION_FILES.items():
        checked(registration_dir / name, sha)  # hashed only: sealed
    deviations_now = prefix_checked(registration_dir / DEVIATIONS_NAME, DEVIATIONS_SHA256, DEVIATIONS_BYTES)
    prefix_checked(registration_dir / DEVIATIONS_NAME, DEVIATIONS_D3["sha256"], DEVIATIONS_D3["bytes"])
    blobs = {name: checked(source / name, sha) for name, sha in PINS.items()}
    _sums(blobs[SUMS_FILE])
    check_exporter(old_repo, show, git)
    _need(rev_parse(root, EVAL_V4["tag"]).decode().strip() == EVAL_V4["tag_object"]
          and rev_parse(root, EVAL_V4["tag"] + "^{commit}").decode().strip() == EVAL_V4["commit"],
          f"this repository's {EVAL_V4['tag']} is not tag object {EVAL_V4['tag_object']} -> {EVAL_V4['commit']}")

    doc = _strict_json(blobs[EXPORT_FILE], EXPORT_FILE)
    run_info = _strict_json(blobs["site/run_info.json"], "site/run_info.json")
    _need(isinstance(doc, dict) and isinstance(run_info, dict), "export or run_info.json: not an object")
    try:
        wp6_header = json.loads((root / wp6.OUT_DIR / "header.json").read_text(encoding="utf-8"))["header"]
        wp6_site = json.loads((root / wp6.OUT_DIR / "provenance.json").read_text(encoding="utf-8"))["run_info"]["site"]
    except (OSError, ValueError, KeyError) as error:
        raise ExportError(f"cannot read the WP6 import under {root}: {error!r}") from None
    check_header(doc, run_info, wp6_header, wp6_site)
    info = check_run_info(run_info, doc)
    git_checks = check_git(info, old_repo, git)
    rows = check_rows(doc["rows"], prior_run_ids(root))
    check_counts(doc["counts"], rows)
    derived = check_facts(doc, rows)
    r315 = check_r315(blobs[NOTES_FILE], rows, doc["notes"])
    attempts = _jsonl(blobs["attempts.jsonl"], "attempts.jsonl")
    smoke = check_driver_cells(attempts)
    cost = wp6.check_cost(rows, _strict_json(blobs["DONE.site.smoke"], "DONE.site.smoke"),
                          _strict_json(blobs["DONE.site.counted"], "DONE.site.counted"), attempts, FACTS)
    launches = wp6.check_attempts(rows, attempts, raw_root=RAW_ROOT, cell_order=CELL_ORDER)
    _need(smoke["run_id"] not in {r["run_id"] for r in rows}, "the smoke run is a row")

    header = {k: doc[k] for k in TOP_KEYS if k != "rows"}
    provenance = {
        "schema": PROVENANCE_SCHEMA,
        "pins": {
            "registration_files": {name: {"sha256": sha, "read": "hashed only (sealed)"}
                                   for name, sha in REGISTRATION_FILES.items()},
            "deviations": {"file": DEVIATIONS_NAME, "pin": "prefix (append-only file)", "sha256": DEVIATIONS_SHA256,
                           "bytes": DEVIATIONS_BYTES, "through": DEVIATIONS_THROUGH, "sha256_at_export": deviations_now,
                           "also_starts_with": dict(DEVIATIONS_D3)},
            "source": {f"{RAW_ROOT}/{name}": sha for name, sha in PINS.items()},
            "cited": {"no_evidence_note_c": f"{RAW_ROOT}/{NOTE_C_FILE}"},
            "exporter": {"repo": "SceneLab-isarc27 (old repository)", **EXPORTER, "path": EXPORTER_PATH},
            "eval_v4_tag": dict(EVAL_V4),
            "wp6_import": {"header": f"{wp6.OUT_DIR}/header.json", "provenance": f"{wp6.OUT_DIR}/provenance.json",
                           "reference_checkout": REFERENCE_CHECKOUT},
        },
        "run_info": info,
        "git_checks": git_checks,
        "cost": cost,
        "smoke": smoke,
        "evidence_launch": launches,
        "derived": derived,
        "r315_no_evidence": r315,
        "eval_v4_scoring": {"status": EVAL_V4_SCORING,
                            "driver_pin": "the export's eval_v4 block (eval-v4-v1.2) is the driver's pin at run time, "
                                          "not the version that will score these runs"},
    }
    return {
        "rows.json": _dumps({"schema": ROWS_SCHEMA, "export_schema": EXPORT_SCHEMA, "rows": rows}),
        "header.json": _dumps({"schema": HEADER_SCHEMA, "header": header}),
        "provenance.json": _dumps(provenance),
    }


REF: Final = (f"WP17-wordings DEVIATIONS through {DEVIATIONS_THROUGH} ({DEVIATIONS_SHA256[:8]}); "
              f"exporter {EXPORTER['commit'][:8]}")
_ORIGINAL: Final = {
    "rows.json": f"{RAW_ROOT}/{EXPORT_FILE} (rows)",
    "header.json": f"{RAW_ROOT}/{EXPORT_FILE} (every key but rows)",
    "provenance.json": f"{RAW_ROOT}/site/run_info.json, DONE.site.smoke, DONE.site.counted, attempts.jsonl, {NOTES_FILE}",
}


def write(root: Path, files: Mapping[str, bytes]) -> None:
    manifest = root / "data/MANIFEST.json"
    for name, data in files.items():
        path = root / OUT_DIR / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        add_entry(manifest, path, repo=REPO_SLUG, ref=REF, original_path=_ORIGINAL[name],
                  extra={"deviations_sha256": DEVIATIONS_SHA256, "deviations_bytes": DEVIATIONS_BYTES,
                         "deviations_pin": "prefix (append-only file)", "deviations_through": DEVIATIONS_THROUGH,
                         "export_sha256": PINS[EXPORT_FILE], "exporter_commit": EXPORTER["commit"],
                         "exporter_sha256": EXPORTER["sha256"]})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--source", type=Path, default=SOURCE_DEFAULT)
    parser.add_argument("--registration-dir", type=Path, default=REGISTRATION_DIR_DEFAULT)
    parser.add_argument("--old-repo", type=Path, default=OLD_REPO_DEFAULT)
    args = parser.parse_args(argv)
    try:
        files = build(args.source, args.registration_dir, args.root, old_repo=args.old_repo)
    except (ExportError, OSError, KeyError, TypeError, AttributeError, IndexError) as error:
        print(f"export_wp17_s2: {error!r}", file=sys.stderr)
        return 1
    write(args.root, files)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
