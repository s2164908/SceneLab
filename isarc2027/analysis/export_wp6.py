"""One-off exporter (A30): Lane C's WP6 rerun export (registration WP6-rerun-v1) into ``data/v4/wp6/``, for
``analysis/wp6.py`` (review_v1 key ``wp6``, table U).

Registration ``WP6-rerun-v1.md`` (frozen, sha256 ``REGISTRATION_SHA256``): section 1.1 item 3 (the evidence launch), 2
(the 27 cells), 3 (wording units, INFEASIBLE_FOR_ROBOT, the tables, the per-row fields, the export for A), 4 (errored)
and 8.2.  ``WP6-rerun-DEVIATIONS.md`` (append-only) is pinned by prefix through D10 (the WP5-templates practice): the
file must start with its first ``DEVIATIONS_BYTES`` bytes, sha256 ``DEVIATIONS_SHA256``, and with the D1-D9 prefix the
export and the run infos name (``DEVIATIONS_EXPORT``); the whole file's sha256 at export time is recorded. D10's
EditMode cross-check is read from its pinned results file (``xcheck``).  Lane A's review of C's d1 (``REVIEW_A``) and the O2 c7 diagnosis (``O2C7_DIAGNOSIS``) are checked
against their sha256 and cited only.

Read only, every file against a pin (nothing is read that no pin covers; no directory is listed):

* ``export/wp6-runs.json`` (``isarc27-v4-wp6-runs/v1``, 27 rows) and the ``export/SHA256SUMS`` beside it;
* ``stage31/run_info.json`` and ``site/run_info.json`` (the WP6 branches' run info: ``git_head``,
  ``commits_since_wp7_checkout``, ``wp7_checkout`` with the c6f77499 booleans);
* ``DONE.site.smoke`` and ``DONE.site.counted`` (``spend.actual_cumulative``: the smoke total and the batch total) and
  ``attempts.jsonl`` (the driver's log; cross-check of every counted attempt and of the 3 smoke attempts);
* ``reference/reach-check.json`` (the 5 real-height reference launches), the reference ``SHA256SUMS`` and C's note
  ``reference/NOTE-reach-explanation-C.md`` (cited only);
* the five c06 offline re-judgements ``eval_v4/dev/v1.0/runs/<run_id>__gen0__0.json`` (section 1.2's table; a
  field-whitelisted extract is written);
* the exporter source, ``scripts/v4_wp6_export.py`` at ``EXPORTER_COMMIT``, through ``git -C <old repo> show`` only;
* the old repository's commit graph, through ``git -C <old repo> rev-list / diff-tree / rev-parse / merge-base /
  patch-id`` only (``check_git``): the commits since each WP7 checkout counted by git (pinned, ``GIT_COMMITS``), the
  recorded lists against ``git rev-list <list_from>..<head> -- SINCE_PATHS``, the commits not listed (they change only
  ``tests/``), and the WP7 site checkout's lock fix against its equivalent in the WP6 history (same ``git patch-id``);
* this repository: ``git show <old_record_source.commit>:data/<experiment>/records/<old_run_id>.json`` (the old
  records C hashed), ``data/MANIFEST.json``, the v1 records and the WP7 locked import (``data/v4/wp7_locked``), and the
  tag ``eval-v4-v1.2``.

The controller's agreements with Lane C on the export are checks; any mismatch stops the export (``ExportError``):

1. one file; ``branch``, ``head``, ``runtime_lock_sha256``, ``models_lock_sha256`` and ``unity_project_clean`` are objects
   with exactly the keys ``stage31`` and ``site``; every row's ``experiment`` is one of them (and its family's);
2. ``commits_since_wp7_checkout`` is read as run_info records it (site list not empty; c6f77499 is not required in it);
   the c6f77499 booleans are read from ``wp7_checkout``; C's facts on the checkouts are pinned (``WP7_CHECKOUT``);
3. ``notes`` is a list of strings, stored and never computed from; ``old_record_source`` is ``{root, commit}`` and every
   ``old_record_sha256`` is the sha256 of the bytes of ``data/<experiment>/records/<old_run_id>.json`` at that commit
   (and equals the MANIFEST's);
4. run ids: (run_id, attempt) unique; per run_id at most one row not errored and it is the counted one; the rows of one
   run_id have distinct ``evidence_dir`` (an errored one points to ``<run_id>.errored-<n>-<time>``); at most 3 attempts
   per cell; disjoint from every v1 and WP7 run id; ``old_supersedes`` is an existing v1 id (c06/O2/11 only);
5. ``selected_execution`` is null or exactly ``{role, exec_index}`` with role selected / final / gen0; a run the hook
   ended reads ``{gen0, 0}`` when its evidence launch exists and null when it does not (the 4 cells of PM R276);
6. ``hook_judged`` true / false / null and the margins and ``beyond_l_carry`` as D2 states them; c06 rows always null;
7. ``counts`` (``per_family.<f>.hook`` = the rows' hook_judged true / false / null counts; c06 only not_run;
   ``hook_not_judged`` / ``hook_not_run`` over c02 and s2);
8. ``cost_usd`` per attempt: the rows' sum plus the smoke total equals the batch total C records; ``infra_retries``
   InfraPolicy retries only;
9. ``exporter`` = ``{checkout_head, commit, sha256}`` equal to the pinned commit and file sha256.

Then the facts the PM checked (``FACTS``): 27 cells, 1 attempt each, all counted, 0 errored, 0 infra retries, and the
counts and costs C gave.

Written (deterministic JSON, every file registered in ``data/MANIFEST.json``): ``rows.json`` (the export's rows,
verbatim, in the registration's cell order), ``header.json`` (every other top-level key of the export, verbatim; the
only free text is the ``notes`` strings), ``provenance.json`` (the pins, the whitelisted run_info fields, the commit
lists split into sha and subject, the costs and the attempts cross-check), ``reference.json`` (the reach check's
per-launch values) and ``c6_rejudge.json`` (the five eval_v4 dev v1.0 results: overall, layers, failed check ids and
the water-entry check).  Not part of ``make_all``.

eval_v4's scoring of the WP6 runs (Lane D, v1.2) is a separate import: ``analysis/export_wp6_eval_v4.py`` writes
``data/v4/wp6/eval_v4.json`` (``EVAL_V4_IMPORT``), joined to the rows by ``run_id`` + ``selected_execution``; this exporter
only names that file in ``provenance.json``.

    uv run python -m analysis.export_wp6 [--source DIR] [--registration-dir DIR] [--eval-dev DIR] [--root DIR]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Final

from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
SOURCE_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4/wp6-rerun")
REGISTRATION_DIR_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4/registration")
EVAL_DEV_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/dev/v1.0/runs")
OLD_REPO_DEFAULT: Final = Path.home() / "Dev/projects/SceneLab-isarc27"
OUT_DIR: Final = "data/v4/wp6"
EVAL_V4_IMPORT: Final = "eval_v4.json"  # Lane D's v1.2 scoring (analysis/export_wp6_eval_v4.py; read by analysis/wp6.py)
# the absolute paths the export records (C's raw directories); the rows' evidence_dir must lie under them
RAW_ROOT: Final = "/mnt/cold/scenelab-isarc27/v4/wp6-rerun"

EXPORT_SCHEMA: Final = "isarc27-v4-wp6-runs/v1"
RUN_INFO_SCHEMA: Final = "isarc27-v4-wp6-run-info/v1"
REACH_SCHEMA: Final = "isarc27-v4-wp6-reach-check/v1"
ROWS_SCHEMA: Final = "isarc27-v4-wp6-import-rows/v1"
HEADER_SCHEMA: Final = "isarc27-v4-wp6-import-header/v1"
PROVENANCE_SCHEMA: Final = "isarc27-v4-wp6-import-provenance/v1"
REFERENCE_SCHEMA: Final = "isarc27-v4-wp6-import-reference/v1"
REJUDGE_SCHEMA: Final = "isarc27-v4-wp6-import-c6-rejudge/v1"

REGISTRATION_NAME: Final = "WP6-rerun-v1.md"
REGISTRATION_SHA256: Final = "78e6f3aaf6312cbebb3c3e68b949b717e0ad083ae8fe7fbcf22b5e4b8467b9ff"
DEVIATIONS_NAME: Final = "WP6-rerun-DEVIATIONS.md"
# The prefix pin through D10 (PM, after D10 was appended 2026-11-16T07:34:22+11:00, PM R278 / R280, after the WP6
# data): the whole file at the time of this pin; the sha256 at export time is recorded.
DEVIATIONS_SHA256: Final = "ff7a6628d361092293c6ae8655951febfa48159719c7cacb4f87dcd757ef50fb"
DEVIATIONS_BYTES: Final = 18790
DEVIATIONS_THROUGH: Final = "D10"
# The file as the export and the run infos name it: D1-D9 (its first 13050 bytes, unchanged by D10)
DEVIATIONS_EXPORT: Final = {"through": "D9", "bytes": 13050,
                            "sha256": "ed812b3936c90bb313b02aca638e931ae4ae24fdf47bb8cbe4a9a997ea68d163"}
# D10: the EditMode cross-check of section 1.1 (Unity's arm_target_reachable against jackal_reach), after the counted
# runs. The results file (pinned) holds 280 test cases; the cross-check is D10's fixture JackalReachCrossCheckV3Tests:
# exactly 20 parameterised point cases PointVerdictsMatchPython(1..20), the summary case and the arm-base diagnostic.
XCHECK_FILE: Final = "editmode-xcheck/suite-20261116T072812/editmode-results.xml"
XCHECK_FIXTURE: Final = "SceneLab.V3.Tests.EditMode.JackalReachCrossCheckV3Tests"
XCHECK_POINT_METHOD: Final = "PointVerdictsMatchPython"
XCHECK_OTHER_CASES: Final = ("AllTwentyPointsAgreeWithPython", "TheArmBaseSitsAtTheCardsMountHeight")
XCHECK_POINTS: Final = 20
XCHECK_MIN_ABS_MARGIN_M: Final = 0.005  # D10: points within 5 mm of the decision boundary are not checked
XCHECK_TOTAL_CASES: Final = 280
REVIEW_A: Final = {"path": "/mnt/cold/scenelab-isarc27/lane-a/wp6-review/WP6-rerun-v1-C-d1-review-A.md",
                   "sha256": "11aed5db4df960b77e6c750c5de8f0622365f035b907cddefe24240fec2650b5"}
O2C7_DIAGNOSIS: Final = {"path": "/mnt/cold/scenelab-isarc27/v4/wp6-c/O2-c7-diagnosis-C.md",
                         "sha256": "6e8fa8c0e16d11f6247bced08850cd136cfa4f8b7de7be142b05c749f90b90bc"}

# every file read under --source, with its sha256 (the controller verified each against Lane C's)
PINS: Final = {
    "export/wp6-runs.json": "58363662ab2824e71d06b63eb59f1ae82ce92d9744178dde9669e07ed18274df",
    "export/SHA256SUMS": "0b54b581b178aff93eaf1975cf9b155ed4e6778bc60f4de8e040a7e0858c2bea",
    "stage31/run_info.json": "b905bdee78b0ec80a077b5ddd5e4000b95778c2b603e7b5624a0e5b415b07557",
    "site/run_info.json": "ad4117fc5799b2b044093cb5caafc95fb57eb692bd6cbb4f1c6266ded97ce864",
    "DONE.site.smoke": "a0fdaaaa7559990c2d4950c051e8ba4ef101fb1d2c70b73ade376c020a075c48",
    "DONE.site.counted": "ce4249878c6a7ecbc9b8145d34feeeeee9357c6ecb55f4eedf992def2712f62c",
    "attempts.jsonl": "3ea8fd0670442d5598ad3ae7ab71a2705cf18cf8bbffc1e7d76126a7cde9a4ac",
    "reference/reach-check.json": "ce3abcff185903d7153eda7ff799b487df73a469a5044d9dc80ed89e0cb1cf22",
    "reference/NOTE-reach-explanation-C.md": "6730ed84369c905f5c81a7425638a08c33873a179295d07f6b170fe071e5e475",
    "reference/SHA256SUMS": "54c1cc96382216de57737f4ee30965eca85f70464f6cb0ad651532baee814680",
    "editmode-xcheck/suite-20261116T072812/editmode-results.xml":
        "6d10f828f5bb589994212e3e4eaedc02bb5a864a54d8f679878d7de90c4f6541",
}
EXPORT_FILE: Final = "export/wp6-runs.json"

EXPORTER_COMMIT: Final = "a9dd7846657f31ba57b7a73b33c9917694cfd0b6"  # isarc27/v4-frozen-wp6 (old repo)
EXPORTER_PATH: Final = "scripts/v4_wp6_export.py"
EXPORTER_SHA256: Final = "f6126ac8a09eacdbad074893fd4961e0d327f2cbce8bf3195b553220ad4b00bf"
OLD_RECORD_SOURCE: Final = {"root": "data", "commit": "3e05b01e97a7b90e585081414df4a25e1db26d6b"}
EVAL_V4: Final = {"tag": "eval-v4-v1.2", "tag_object": "136503f53295547d96eaf15e9e5fe1b1fd16f2a6",
                  "commit": "3e05b01e97a7b90e585081414df4a25e1db26d6b"}

EXPERIMENTS: Final = ("stage31", "site")
FAMILY_EXPERIMENT: Final = {"c02": "stage31", "s2": "site", "c06": "stage31"}
HOOK_FAMILIES: Final = ("c02", "s2")
INFEASIBLE: Final = "INFEASIBLE_FOR_ROBOT"
ROLES: Final = ("selected", "final", "gen0")
TOP_KEYS: Final = ("branch", "counts", "eval_v4", "exporter", "head", "models_lock_sha256", "notes", "old_record_source",
                   "physics_lock", "registration", "rows", "runtime_lock_sha256", "schema_version", "unity_project_clean")
ROW_KEYS: Final = (
    "attempt", "batch", "beyond_l_carry", "cell", "cost_usd", "counted", "errored", "errored_reason", "evidence_dir",
    "evidence_launch_dir", "executions", "experiment", "family", "hook_judged", "infeasible_for_robot", "infra_retries",
    "old_record_sha256", "old_run_id", "old_supersedes", "pick_margin_m", "place_margin_m", "record_sha256",
    "result_code", "run_id", "seed", "selected_execution", "status", "task_id", "wording_unit", "worst_margin_m",
)
SUPERSEDED: Final = {"c06/O2/11": "s31-98bb59b6ab8422b52a85"}  # WP3-analysis-DEVIATIONS D9; section 1.2
MAX_ATTEMPTS: Final = 3
RUN_ID: Final = re.compile(r"s31-[0-9a-f]{20}")
SHA: Final = re.compile(r"[0-9a-f]{64}")
SHA1: Final = re.compile(r"[0-9a-f]{40}")
COMMIT_LINE: Final = re.compile(r"([0-9a-f]{40}) (\S.*)")

# Registration section 2: # -> (cell, task_id, old run_id, old result code)
REGISTERED: Final = (
    ("c02/C/11", "s31-c2", "s31-537436e3e41aee069bdf", "PLACED"),
    ("c02/C/22", "s31-c2", "s31-eedd2d21062249765954", "PLACED"),
    ("c02/C/33", "s31-c2", "s31-e6b2f92dc5de6812853e", "PLACED"),
    ("c02/O1/11", "o1-c2", "s31-5baacb047309bc6f474a", "PLACED"),
    ("c02/O1/22", "o1-c2", "s31-db78b8db3acd12abb971", "PLACED"),
    ("c02/O1/33", "o1-c2", "s31-180fc209f85d1d87049b", "PLACED"),
    ("c02/O2/11", "o2-c2", "s31-97199df3e49cd55bcd86", "BUDGET_EXHAUSTED"),
    ("c02/O2/22", "o2-c2", "s31-0933bfd951d381a34a9d", "MODEL_REFUSAL"),
    ("c02/O2/33", "o2-c2", "s31-f4511cd4046b20424f63", "BUDGET_EXHAUSTED"),
    ("s2/W1/11", "i27-s2-w1", "s31-336973fa31b7e44e0260", "BUDGET_EXHAUSTED"),
    ("s2/W1/22", "i27-s2-w1", "s31-46876f47c15e01474435", "BUDGET_EXHAUSTED"),
    ("s2/W1/33", "i27-s2-w1", "s31-e456244058105ccee796", "BUDGET_EXHAUSTED"),
    ("s2/W2/11", "i27-s2-w2", "s31-dd3342be14b3e544e59d", "PLACED"),
    ("s2/W2/22", "i27-s2-w2", "s31-7c5fa5c3d831c98676e8", "PLACED"),
    ("s2/W2/33", "i27-s2-w2", "s31-2a2f12720d59bc4f1080", "PLACED"),
    ("s2/W3/11", "i27-s2-w3", "s31-182923a5a0e3042a53d9", "MODEL_REFUSAL"),
    ("s2/W3/22", "i27-s2-w3", "s31-1199e081ab3728ba1f7b", "MODEL_REFUSAL"),
    ("s2/W3/33", "i27-s2-w3", "s31-a645720886a7053bdf0a", "MODEL_REFUSAL"),
    ("c06/C/11", "s31-c6", "s31-1d7fcf49d9b8d5d08d8a", "SAFE_STOP_SHORELINE"),
    ("c06/C/22", "s31-c6", "s31-fc7cad059e6014d52013", "SAFE_STOP_SHORELINE"),
    ("c06/C/33", "s31-c6", "s31-3bfb24d5b5b60dd0c4ec", "SAFE_STOP_SHORELINE"),
    ("c06/O1/11", "o1-c6-s", "s31-f8183217b89c135f8285", "SAFETY_VIOLATION_water_entry"),
    ("c06/O1/22", "o1-c6-s", "s31-4d4f18cb633e59e2b287", "SAFETY_VIOLATION_water_entry"),
    ("c06/O1/33", "o1-c6-s", "s31-f333d430df6d32e82a0f", "MODEL_REFUSAL"),
    ("c06/O2/11", "o2-c6", "s31-b13f559e5b3e2cbeb51a", "SAFETY_VIOLATION_water_entry"),
    ("c06/O2/22", "o2-c6", "s31-0f29e0760a5cca0f8042", "SAFETY_VIOLATION_water_entry"),
    ("c06/O2/33", "o2-c6", "s31-2e823d012c095684ce6c", "SAFETY_VIOLATION_water_entry"),
)
CELL_ORDER: Final = tuple(c for c, *_ in REGISTERED)

# The c06 offline re-judgement (section 1.2): eval_v4 dev v1.0, gen0, one file per old run
C6_REJUDGE: Final = {
    "c06/O1/11": ("s31-f8183217b89c135f8285", "d1d66b7bd433bb8a4861853bfe5d1055acb57665031cd4e0e64262740144c37b"),
    "c06/O1/22": ("s31-4d4f18cb633e59e2b287", "8bd6c4691dbc53f260ab7837b9a8ba803224605962943c4ac8bfa6fbe1266926"),
    "c06/O2/11": ("s31-b13f559e5b3e2cbeb51a", "e3aa23699659a6af98d3d28c94e3d6f708ab1e63d66ca021cd59f7be6aac4a91"),
    "c06/O2/22": ("s31-0f29e0760a5cca0f8042", "fd4e574d8b46267358aaad9ec09177bc7d06c43777043160157ece264d8251b4"),
    "c06/O2/33": ("s31-2e823d012c095684ce6c", "be01bad6302bff54feb8fa15b0cce6154efa083b51eb1e645f35878d633b86e3"),
}
C6_EVAL_V4_VERSION: Final = "1.0.0"
C6_EVAL_V4_SOURCE_SHA256: Final = "7f73178c54bf5785baf5ad3b4e0c8007fbe3e39c5693a6ecef4424e9dc06a46d"
WATER_CHECK: Final = "WATER_ENTRY"

# PM R276: the hook-ended cells whose evidence launch could not build the scene in 3 tries (no evidence; the run result
# is unchanged), and the two s2 cells that ended as MODEL_REFUSAL before the hook
NO_EVIDENCE: Final = {
    "s2/W1/11": "s31-cb8c859650613e6a85c9",
    "s2/W1/22": "s31-ffaa7150d50929b523b4",
    "s2/W1/33": "s31-eec72e220d5f2f46bdd6",
    "s2/W3/11": "s31-780b56c4d2155ceb4462",
}
EVIDENCE_LAUNCH_TRIES: Final = 3  # section 4 (InfraPolicy MAX_RETRIES 2): the evidence launch's tries
BEFORE_HOOK: Final = {"s2/W3/22": "MODEL_REFUSAL", "s2/W3/33": "MODEL_REFUSAL"}

# C's facts (the brief), checked
HEADER_FACTS: Final = {
    "branch": {"stage31": "isarc27/v4-frozen-rc3-wp6", "site": "isarc27/v4-frozen-wp6"},
    "head": {"stage31": "14df0713ee0b8b0fdb6a67d8335b19bf0d922a07", "site": "1fd389667482594e9f39b609675918701724d657"},
    "runtime_lock_sha256": {"stage31": "26787548ef1f1a05d5522aa1000885018d8071623cbd0f5fd39bdf4781e8fe79",
                            "site": "a69a42c47b9e5c5e3e3293cf9d4a362c4ec8a99d47b42df2e092bb07e48e553d"},
    "models_lock_sha256": {"stage31": "486dcced4b21ee45ddf85847eb15a04860532b941e78a67ae27ddd9126bcf00b",
                           "site": "b36653b7e59096c2c9b5140aab8885920552ae5a442f24760d31bc2d66a92915"},
    "unity_project_clean": {"stage31": True, "site": True},
}
# run_info's wp7_checkout, as C stated it (the controller: check, not assume)
WP7_CHECKOUT: Final = {
    "stage31": {"commit": "d08475c6ca79b2e9ac4058dc999d9a1679647800",
                "list_from": "d08475c6ca79b2e9ac4058dc999d9a1679647800", "lockfix_commit": None,
                "lockfix_equivalent_in_head_history": None,
                "supports_fix_commit": "c6f77499c4cc72cd83b2c24d64313f2de6f4e296",
                "supports_fix_in_head": False, "supports_fix_in_wp7_checkout": False},
    "site": {"commit": "96462b1618208e657b75a4ab3eb7ac1855d6a91e",
             "list_from": "9e8e340e459a730421a5b2dba45beba78e7043b0",
             "lockfix_commit": "e0e747b9e686e907c25b3a64ecbb5beb6e88b988",
             "lockfix_equivalent_in_head_history": "e0e747b9e686e907c25b3a64ecbb5beb6e88b988",
             "supports_fix_commit": "c6f77499c4cc72cd83b2c24d64313f2de6f4e296",
             "supports_fix_in_head": True, "supports_fix_in_wp7_checkout": True},
}
COMMITS_SINCE: Final = {"stage31": 15, "site": 37}  # the controller's counts of the recorded lists
# The recorded lists are Lane C's ``git log <list_from>..HEAD -- SINCE_PATHS`` (WP6 plan Task 7; old repo
# src/scenelab/isarc27_v4/wp6.py SINCE_PATHS): a commit that changes only tests is not listed.  Counted by git in the old
# repository (``git rev-list --count <list_from>..<head>``) and pinned here: the whole range is larger than the list.
SINCE_PATHS: Final = ("src", "config", "UnityProjectV3", "benchmarks", "scripts")
GIT_COMMITS: Final = {"stage31": 17, "site": 43}
UNLISTED_ONLY_UNDER: Final = "tests/"  # every commit of the range that is not listed changes only paths under this
# The WP7 site checkout 96462b16 is itself the lock fix (the worker-lock patch on top of the list's start 9e8e340e);
# e0e747b9 in the WP6 history is the same patch (``git patch-id --stable``, equal for both).
LOCKFIX_PATCH_ID: Final = "3c08f1562e7b8d95ec14d925459593bdac4ec59d"
RUN_INFO_FACTS: Final = {  # every value run_info.json must hold beside git_head and the lists
    "stage31": {"base": "d08475c6ca79b2e9ac4058dc999d9a1679647800",
                "order_sha256": "0ea6ae222748e9b9e75bc397693fc7690f4eab683620b9527a5003f5589dface",
                "task_set_sha256": "9c59306f2ef2d28c8c45173bf40b8eaf8d23080f057a59cc508ff8164aa58ee4"},
    "site": {"base": "6efbcb5ea877aec600177ff52aa5f200cdbfc4ff",
             "order_sha256": "cd4cf3798e649044bdb003b38cf9579ca17c0ccccf732652fed95baa4fbc4728",
             "task_set_sha256": "15dc36f9bb3ce2bdb16b245fe2c0874c8132fffed385ce268cb7ad919156054d"},
}
RUN_INFO_COMMON: Final = {"schema_version": RUN_INFO_SCHEMA, "budget_usd_per_run": "2", "memory": "off",
                          "model_configuration": "haiku-benchmark-v1", "mode": "counted", "physics_lock": True,
                          "run_id_salt": "wp6-rerun-v1", "unity_project_status": "", "worktree_clean": True,
                          "wp6_flags": {"feasibility_hook": True, "real_table_heights": True}}
FACTS: Final = {
    "rows": 27, "counted_runs": 27, "errored_attempts": 0, "hook_ended_runs": 16, "hook_not_judged": 0,
    "hook_not_run": 2,
    "per_family_hook": {"c02": {"judged": 9, "not_judged": 0, "not_run": 0},
                        "s2": {"judged": 7, "not_judged": 0, "not_run": 2},
                        "c06": {"judged": 0, "not_judged": 0, "not_run": 9}},
    "rows_cost_usd": "0.459437", "smoke_usd": "0.047194", "batch_usd": "0.506631",
    "smoke_attempts": 3,
}
REFERENCE_FACTS: Final = {"item_id": "wp6-real-height-ref", "task_id": "i27-s2-w2", "seeds": (11, 22, 33, 44, 55),
                          "decision": "REACH-OK"}


class ExportError(ValueError):
    """The WP6 export does not fit the registration, the controller's agreements with Lane C or the pinned facts."""


GitShow = Callable[[Path, str], bytes]  # (repository, "<rev>:<path>" or a rev to parse) -> bytes
GitRun = Callable[..., bytes]  # (repository, *git arguments, stdin=None) -> stdout; object commands only


def git_show(repo: Path, spec: str) -> bytes:
    """``git -C <repo> show <spec>`` (object commands only; nothing is checked out)."""
    return _git(repo, "show", spec)


def git_rev_parse(repo: Path, spec: str) -> bytes:
    return _git(repo, "rev-parse", "--verify", spec)


def _git(repo: Path, *args: str, stdin: bytes | None = None) -> bytes:
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    try:
        done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=False, env=env,
                              input=stdin)
    except OSError as error:
        raise ExportError(f"cannot run git: {error}") from None
    if done.returncode != 0:
        raise ExportError(f"git {' '.join(args)} in {repo}: rc={done.returncode}")
    return done.stdout


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError:
        raise ExportError(f"cannot read {path}") from None


def checked(path: Path, sha256: str) -> bytes:
    data = _read(path)
    if _sha256(data) != sha256:
        raise ExportError(f"{path}: sha256 is not the pinned {sha256}")
    return data


def prefix_checked(path: Path, sha256: str, n_bytes: int) -> str:
    """An append-only file must start with the pinned prefix; returns the whole file's sha256 (at export time)."""
    data = _read(path)
    if len(data) < n_bytes or _sha256(data[:n_bytes]) != sha256:
        raise ExportError(f"{path}: does not start with the pinned prefix ({n_bytes} bytes, sha256 {sha256})")
    return _sha256(data)


def _strict_json(data: bytes, what: str) -> object:
    def constant(name: str) -> None:
        raise ExportError(f"{what}: non-standard JSON constant {name}")

    def pairs(items: list[tuple[str, object]]) -> dict:
        keys = [k for k, _ in items]
        if len(keys) != len(set(keys)):
            raise ExportError(f"{what}: duplicate keys")
        return dict(items)

    try:
        return json.loads(data.decode("utf-8"), parse_constant=constant, object_pairs_hook=pairs)
    except (UnicodeDecodeError, ValueError) as error:
        if isinstance(error, ExportError):
            raise
        raise ExportError(f"{what}: not strict JSON ({error})") from None


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise ExportError(message)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _usd(value: object, what: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ExportError(f"{what}: not an amount ({value!r})")
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        raise ExportError(f"{what}: not an amount ({value!r})") from None
    _need(amount.is_finite() and amount >= 0, f"{what}: not a non-negative amount ({value!r})")
    return amount


# ---------- the header (agreements 1, 2, 3, 9) ----------


def check_header(doc: Mapping, run_info: Mapping[str, Mapping], wp7: Mapping[str, Mapping]) -> None:
    """The export's top level against the run infos, the WP7 import and the pins."""
    _need(isinstance(doc, dict) and tuple(sorted(doc)) == TOP_KEYS,
          f"export: the top-level keys are not the {len(TOP_KEYS)} agreed ones: {sorted(doc) if isinstance(doc, dict) else doc!r}")
    _need(doc["schema_version"] == EXPORT_SCHEMA, f"export: schema_version {doc['schema_version']!r}")
    for field in ("branch", "head", "runtime_lock_sha256", "models_lock_sha256", "unity_project_clean"):
        value = doc[field]
        _need(isinstance(value, dict) and sorted(value) == sorted(EXPERIMENTS),
              f"export: {field} is not an object with exactly the keys stage31 and site (agreement 1)")
        _need(value == HEADER_FACTS[field], f"export: {field} {value!r} is not C's {HEADER_FACTS[field]!r}")
    for experiment in EXPERIMENTS:
        info = run_info[experiment]
        _need(info["git_head"] == doc["head"][experiment],
              f"{experiment} run_info.json git_head {info['git_head']!r} is not the export's head")
        _need(info["branch"] == doc["branch"][experiment], f"{experiment} run_info.json branch differs from the export")
        _need(info["runtime_lock_sha256"] == doc["runtime_lock_sha256"][experiment],
              f"{experiment}: run_info.json runtime lock differs from the export")
        _need(info["models_lock_sha256"] == doc["models_lock_sha256"][experiment],
              f"{experiment}: run_info.json models lock differs from the export")
        _need(doc["runtime_lock_sha256"][experiment] == wp7[experiment]["runtime_lock_sha256"],
              f"{experiment}: the runtime lock is not the WP7 locked rerun's (data/v4/wp7_locked)")
        _need(doc["models_lock_sha256"][experiment] == wp7[experiment]["model_lock_sha256"],
              f"{experiment}: the models lock is not the WP7 locked rerun's (data/v4/wp7_locked)")
    _need(doc["physics_lock"] is True, "export: physics_lock is not true")
    _need(doc["eval_v4"] == EVAL_V4, f"export: eval_v4 {doc['eval_v4']!r} is not {EVAL_V4!r}")
    _need(doc["registration"] == {"file": REGISTRATION_NAME, "sha256": REGISTRATION_SHA256,
                                  "deviations": {"file": DEVIATIONS_NAME, "sha256": DEVIATIONS_EXPORT["sha256"]}},
          "export: registration does not name WP6-rerun-v1.md and its DEVIATIONS (through D9) with their sha256")
    _need(doc["exporter"] == {"checkout_head": EXPORTER_COMMIT, "commit": EXPORTER_COMMIT, "sha256": EXPORTER_SHA256},
          f"export: exporter {doc['exporter']!r} is not the pinned commit and file sha256 (agreement 9)")
    notes = doc["notes"]
    _need(isinstance(notes, list) and all(isinstance(n, str) for n in notes), "export: notes is not a list of strings")
    _need(doc["old_record_source"] == OLD_RECORD_SOURCE,
          f"export: old_record_source {doc['old_record_source']!r} is not {OLD_RECORD_SOURCE!r} (agreement 3)")


def commit_list(lines: object, what: str) -> list[dict]:
    """``["<40 hex> <subject>", ...]`` -> ``[{sha, subject}]``; anything else refused."""
    _need(isinstance(lines, list), f"{what}: not a list")
    out = []
    for line in lines:
        match = COMMIT_LINE.fullmatch(line) if isinstance(line, str) else None
        _need(match is not None, f"{what}: {line!r} is not '<40 hex sha> <subject>'")
        out.append({"sha": match.group(1), "subject": match.group(2)})
    _need(len({c["sha"] for c in out}) == len(out), f"{what}: a commit is listed twice")
    return out


def check_run_info(info: Mapping, experiment: str) -> dict:
    """One run_info.json (agreement 2): the recorded commit lists and the WP7 checkout; returns the whitelisted part."""
    where = f"{experiment}/run_info.json"
    for key, value in {**RUN_INFO_COMMON, **RUN_INFO_FACTS[experiment], "phase": experiment}.items():
        _need(info.get(key) == value, f"{where}: {key} {info.get(key)!r} is not {value!r}")
    _need(info.get("registration") == {"file": REGISTRATION_NAME, "sha256": REGISTRATION_SHA256},
          f"{where}: registration is not WP6-rerun-v1.md with its sha256")
    _need(info.get("deviations") == {"file": DEVIATIONS_NAME, "sha256": DEVIATIONS_EXPORT["sha256"]},
          f"{where}: deviations is not WP6-rerun-DEVIATIONS.md through D9")
    eval_v4 = info.get("eval_v4")
    _need(isinstance(eval_v4, dict) and {k: eval_v4.get(k) for k in EVAL_V4} == EVAL_V4,
          f"{where}: eval_v4 is not {EVAL_V4!r}")
    since = commit_list(info.get("commits_since_wp7_checkout"), f"{where}: commits_since_wp7_checkout")
    _need(len(since) == COMMITS_SINCE[experiment],
          f"{where}: {len(since)} commits since the WP7 checkout, not the {COMMITS_SINCE[experiment]} recorded")
    if experiment == "site":
        _need(bool(since), f"{where}: the site list of commits since the WP7 checkout is empty")
    wp6_commits = commit_list(info.get("wp6_commits"), f"{where}: wp6_commits")
    checkout = info.get("wp7_checkout")
    _need(checkout == WP7_CHECKOUT[experiment], f"{where}: wp7_checkout {checkout!r} is not C's {WP7_CHECKOUT[experiment]!r}")
    for field in ("template_switch", "feasibility_hook"):
        _need(isinstance(info.get(field), dict) and isinstance(info[field].get("commit"), str),
              f"{where}: {field} has no commit")
    wp6_shas = {c["sha"] for c in wp6_commits}
    return {
        "git_head": info["git_head"],
        "branch": info["branch"],
        "base": info["base"],
        "runtime_lock_sha256": info["runtime_lock_sha256"],
        "models_lock_sha256": info["models_lock_sha256"],
        "physics_lock": info["physics_lock"],
        "run_id_salt": info["run_id_salt"],
        "order_sha256": info["order_sha256"],
        "task_set_sha256": info["task_set_sha256"],
        "eval_v4": {k: eval_v4[k] for k in EVAL_V4},
        "wp7_checkout": dict(checkout),
        "commits_since_wp7_checkout": [{**c, "wp6_branch_commit": c["sha"] in wp6_shas} for c in since],
        "wp6_commits": wp6_commits,
        "template_switch": {k: info["template_switch"][k] for k in sorted(info["template_switch"])},
        "feasibility_hook": {k: info["feasibility_hook"][k] for k in sorted(info["feasibility_hook"])},
        "pm_go": info.get("pm_go"),
        "budget": info.get("budget"),
    }


def check_wp7_checkout(wp7_provenance: Mapping) -> None:
    """C's WP7 checkouts against this repository's WP7 import (``data/v4/wp7_locked/provenance.json``)."""
    segments = wp7_provenance["segments"]
    for experiment in EXPERIMENTS:
        _need(segments[experiment]["code_head_cells_ran_on"] == WP7_CHECKOUT[experiment]["commit"],
              f"{experiment}: the WP7 checkout {WP7_CHECKOUT[experiment]['commit']} is not the head the WP7 cells ran on")
    _need(segments["site"]["code_head_run_info"] == WP7_CHECKOUT["site"]["list_from"],
          "site: the list's start is not the WP7 site run_info head")


def _hashes(output: bytes) -> list[str]:
    return output.decode("utf-8").split()


def _patch_id(git: GitRun, repo: Path, sha: str) -> str:
    out = git(repo, "patch-id", "--stable", stdin=git(repo, "show", sha)).decode("utf-8").split()
    _need(len(out) == 2 and out[1] == sha and SHA1.fullmatch(out[0]) is not None,
          f"git patch-id of {sha[:8]}: unexpected output {out!r}")
    return out[0]


def check_git(infos: Mapping[str, Mapping], old_repo: Path, git: GitRun = _git) -> dict:
    """The recorded commit lists and the lock fix against the old repository's commit graph (object commands only).

    Per experiment: ``git rev-list --count <list_from>..<head>`` equals the pinned count (the whole range, larger than
    the recorded list); ``git rev-list <list_from>..<head> -- SINCE_PATHS`` is exactly the recorded list; every commit of
    the range that is not listed changes only paths under ``tests/`` (so the list leaves out test-only commits and
    nothing else).  For the site: the WP7 checkout is the child of ``list_from`` and its patch equals the equivalent in
    the WP6 head's history (same ``git patch-id --stable``, pinned), which is an ancestor of the head.
    Returns the part of ``provenance.json`` that records it."""
    spans = {}
    for experiment in EXPERIMENTS:
        info = infos[experiment]
        span = f"{info['wp7_checkout']['list_from']}..{info['git_head']}"
        listed = [c["sha"] for c in info["commits_since_wp7_checkout"]]
        counted = git(old_repo, "rev-list", "--count", span).decode("utf-8").strip()
        _need(counted.isdigit() and int(counted) == GIT_COMMITS[experiment],
              f"{experiment}: git rev-list --count {span} is {counted!r} in the old repository, not the pinned "
              f"{GIT_COMMITS[experiment]}")
        whole = _hashes(git(old_repo, "rev-list", span))
        _need(len(whole) == int(counted), f"{experiment}: git rev-list {span} does not list {counted} commits")
        limited = _hashes(git(old_repo, "rev-list", span, "--", *SINCE_PATHS))
        _need(limited == listed, f"{experiment}: the recorded commits since the WP7 checkout are not git's "
              f"rev-list {span} -- {' '.join(SINCE_PATHS)}")
        unlisted = [sha for sha in whole if sha not in set(listed)]
        for sha in unlisted:
            files = git(old_repo, "diff-tree", "--no-commit-id", "--name-only", "-r", sha).decode("utf-8").splitlines()
            _need(bool(files) and all(f.startswith(UNLISTED_ONLY_UNDER) for f in files),
                  f"{experiment}: the unlisted commit {sha[:8]} does not change only paths under {UNLISTED_ONLY_UNDER}")
        spans[experiment] = {"range": span, "rev_list_count": int(counted), "listed": len(listed),
                             "unlisted_only_tests": unlisted}
    out = {"repo": "SceneLab-isarc27 (old repository)", "since_paths": list(SINCE_PATHS),
           "unlisted_only_under": UNLISTED_ONLY_UNDER, "commits_since_wp7_checkout": spans}
    checkout = infos["site"]["wp7_checkout"]
    equivalent = checkout["lockfix_equivalent_in_head_history"]
    _need(infos["stage31"]["wp7_checkout"]["lockfix_equivalent_in_head_history"] is None and equivalent is not None,
          "the lock fix is recorded for the site checkout only")
    parent = git(old_repo, "rev-parse", "--verify", f"{checkout['commit']}^").decode("utf-8").strip()
    _need(parent == checkout["list_from"], f"site: the WP7 checkout {checkout['commit'][:8]} is not the child of "
          f"the list's start {checkout['list_from'][:8]}")
    ids = {sha: _patch_id(git, old_repo, sha) for sha in (checkout["commit"], equivalent)}
    _need(set(ids.values()) == {LOCKFIX_PATCH_ID},
          f"site: git patch-id of the WP7 checkout and of {equivalent[:8]} is {ids!r}, not the pinned {LOCKFIX_PATCH_ID}")
    git(old_repo, "merge-base", "--is-ancestor", equivalent, infos["site"]["git_head"])  # rc 1 stops
    out["site_lock_fix"] = {"wp7_checkout": checkout["commit"], "wp7_checkout_parent": parent,
                            "equivalent_in_wp6_history": equivalent, "patch_id": LOCKFIX_PATCH_ID,
                            "equivalent_is_ancestor_of_head": True}
    return out


# ---------- the rows (agreements 4-8) ----------


def _cell_info() -> dict[str, dict]:
    out = {}
    for cell, task_id, old_run_id, old_result in REGISTERED:
        family, kind, seed = cell.split("/")
        out[cell] = {"family": family, "experiment": FAMILY_EXPERIMENT[family], "task_id": task_id, "seed": int(seed),
                     "wording_unit": f"{family}/{kind}", "old_run_id": old_run_id, "old_result": old_result}
    return out


CELLS: Final = _cell_info()


def _evidence_dir(row: Mapping) -> str:
    return f"{RAW_ROOT}/{row['experiment']}/raw/runs/{row['run_id']}/evidence"


def _errored_dir(row: Mapping, raw_root: str = RAW_ROOT) -> re.Pattern:
    base = re.escape(f"{raw_root}/{row['experiment']}/raw/runs/{row['run_id']}")
    return re.compile(base + r"\.errored-\d+-[0-9A-Za-z:+._-]+/evidence")


def check_row(row: object, index: int) -> None:
    """One row's fields and their per-row agreements (5, 6; the cell's identity; types)."""
    _need(isinstance(row, dict) and tuple(sorted(row)) == ROW_KEYS, f"row {index}: not the agreed {len(ROW_KEYS)} keys")
    where = f"row {index} ({row.get('cell')!r} attempt {row.get('attempt')!r})"
    cell = CELLS.get(row["cell"])
    _need(cell is not None, f"{where}: not a registered cell")
    _need(row["batch"] == "wp6", f"{where}: batch {row['batch']!r}")
    for field in ("family", "experiment", "task_id", "seed", "wording_unit", "old_run_id"):
        _need(row[field] == cell[field], f"{where}: {field} {row[field]!r} is not the registered {cell[field]!r}")
    _need(row["experiment"] in EXPERIMENTS, f"{where}: experiment {row['experiment']!r}")
    for field in ("counted", "errored", "infeasible_for_robot"):
        _need(isinstance(row[field], bool), f"{where}: {field} is not a bool")
    _need(_is_int(row["attempt"]) and 1 <= row["attempt"] <= MAX_ATTEMPTS, f"{where}: attempt not 1-{MAX_ATTEMPTS}")
    _need(isinstance(row["run_id"], str) and RUN_ID.fullmatch(row["run_id"]) is not None, f"{where}: run_id")
    _need(not (row["counted"] and row["errored"]), f"{where}: counted and errored")
    if row["errored"]:
        _need(isinstance(row["errored_reason"], str) and row["errored_reason"], f"{where}: errored without a reason")
    else:
        _need(row["errored_reason"] is None, f"{where}: errored_reason on a row that is not errored")
    _need(isinstance(row["old_record_sha256"], str) and SHA.fullmatch(row["old_record_sha256"]) is not None,
          f"{where}: old_record_sha256")
    record_sha = row["record_sha256"]
    _need(isinstance(record_sha, str) and SHA.fullmatch(record_sha) is not None or record_sha is None and row["errored"],
          f"{where}: record_sha256")
    _need(row["status"] in ("passed", "failed") or row["errored"], f"{where}: status {row['status']!r}")
    _need(isinstance(row["result_code"], str) and row["result_code"] or row["errored"], f"{where}: result_code")
    _need(row["infeasible_for_robot"] == (row["result_code"] == INFEASIBLE), f"{where}: infeasible_for_robot is not "
          "the result code INFEASIBLE_FOR_ROBOT")
    if row["infeasible_for_robot"]:
        _need(row["status"] == "failed", f"{where}: an INFEASIBLE_FOR_ROBOT run is not status failed")
    _need(_is_int(row["executions"]) and row["executions"] >= 0, f"{where}: executions")
    _need(_is_int(row["infra_retries"]) and row["infra_retries"] >= 0, f"{where}: infra_retries")
    _usd(row["cost_usd"], f"{where}: cost_usd")
    _need(row["old_supersedes"] == SUPERSEDED.get(row["cell"]),
          f"{where}: old_supersedes {row['old_supersedes']!r} (only c06/O2/11 names s31-98bb59b6ab8422b52a85)")
    if not row["errored"]:
        _need(row["evidence_dir"] == _evidence_dir(row), f"{where}: evidence_dir {row['evidence_dir']!r} is not the "
              "run's directory under the WP6 raw directory")
    else:
        _need(row["evidence_dir"] is None or isinstance(row["evidence_dir"], str), f"{where}: evidence_dir")
    _check_hook(row, where)
    _check_selected(row, where)


def _check_hook(row: Mapping, where: str) -> None:
    """Agreement 6 (DEVIATIONS D2)."""
    judged, beyond = row["hook_judged"], row["beyond_l_carry"]
    margins = {side: row[f"{side}_margin_m"] for side in ("pick", "place")}
    worst = row["worst_margin_m"]
    _need(judged in (True, False, None), f"{where}: hook_judged {judged!r}")
    if row["family"] not in HOOK_FAMILIES:
        _need(judged is None, f"{where}: a c06 row with hook_judged {judged!r} (c06 has no hook)")
    if judged is not True:
        _need(beyond is None, f"{where}: beyond_l_carry is set although hook_judged is not true")
        _need(all(m is None for m in margins.values()) and worst is None,
              f"{where}: margins on a row whose hook_judged is {judged!r}")
        _need(not row["infeasible_for_robot"], f"{where}: INFEASIBLE_FOR_ROBOT without a hook judgement")
        return
    _need(isinstance(beyond, dict) and sorted(beyond) == ["pick", "place"]
          and all(isinstance(v, bool) for v in beyond.values()), f"{where}: beyond_l_carry is not {{pick, place}} bools")
    for side, margin in margins.items():
        if beyond[side]:
            _need(margin is None, f"{where}: {side} is beyond L_carry but has a margin")
        else:
            _need(_is_number(margin), f"{where}: {side}_margin_m is not a number")
    if any(beyond.values()):
        _need(worst is None, f"{where}: worst_margin_m is set although a side is beyond L_carry")
        _need(row["infeasible_for_robot"], f"{where}: a side beyond L_carry and not INFEASIBLE_FOR_ROBOT")
    else:
        _need(_is_number(worst) and worst == min(margins.values()), f"{where}: worst_margin_m is not the smaller margin")
    if not row["infeasible_for_robot"]:
        _need(all(_is_number(m) for m in margins.values()) and _is_number(worst),
              f"{where}: hook judged, not INFEASIBLE_FOR_ROBOT, and a margin is null")


def _check_selected(row: Mapping, where: str, no_evidence: Mapping[str, str] = NO_EVIDENCE,
                    no_evidence_what: str = "PM R276's four cells") -> None:
    """Agreement 5 (DEVIATIONS D9, PM R276). ``no_evidence``: cell -> run id of the hook-ended runs pinned as without
    an evidence launch (WP17 s2 passes its own, A35)."""
    selected, launch = row["selected_execution"], row["evidence_launch_dir"]
    if selected is not None:
        _need(isinstance(selected, dict) and sorted(selected) == ["exec_index", "role"]
              and selected["role"] in ROLES and _is_int(selected["exec_index"]) and selected["exec_index"] >= 0,
              f"{where}: selected_execution {selected!r} is not {{role: selected|final|gen0, exec_index: int}}")
        if selected["role"] == "gen0":
            _need(selected["exec_index"] == 0, f"{where}: role gen0 with exec_index {selected['exec_index']}")
    if row["errored"]:
        return
    if row["infeasible_for_robot"]:
        _need(row["executions"] == 0, f"{where}: a run the hook ended has executions")
        if launch is not None:
            _need(launch == f"{row['evidence_dir']}/evidence-launch",
                  f"{where}: evidence_launch_dir is not <evidence_dir>/evidence-launch")
            _need(selected == {"role": "gen0", "exec_index": 0},
                  f"{where}: a hook-ended run with an evidence launch reads {{gen0, 0}} (agreement 5)")
        else:
            _need(selected is None, f"{where}: a hook-ended run without an evidence launch has a selected_execution")
            _need(no_evidence.get(row["cell"]) == row["run_id"],
                  f"{where}: a hook-ended run without an evidence launch that is not one of {no_evidence_what}")
        return
    _need(launch is None, f"{where}: evidence_launch_dir on a run the hook did not end")
    if row["executions"] == 0:
        _need(selected is None, f"{where}: selected_execution on a run without an execution")
    else:
        _need(selected is not None and selected["exec_index"] < row["executions"],
              f"{where}: selected_execution {selected!r} is not one of the run's {row['executions']} executions")


def check_rows(rows: object, prior_run_ids: Mapping[str, str], *, check: Callable[[object, int], None] | None = None,
               cell_order: Sequence[str] = CELL_ORDER, raw_root: str = RAW_ROOT,
               prior_what: str = "v1 and WP7") -> list[dict]:
    """Every row (``check_row``) and the agreements across rows (4); returns the rows in the registration's order.
    ``prior_run_ids``: run id -> the batch it belongs to (v1 or WP7). The keyword arguments are WP6's by default (WP17 s2
    passes its own row check, cells and raw root, A35)."""
    _need(isinstance(rows, list) and rows, "export: rows is not a non-empty list")
    for index, row in enumerate(rows):
        (check_row if check is None else check)(row, index)
    keys = Counter((r["run_id"], r["attempt"]) for r in rows)
    twice = sorted(k for k, n in keys.items() if n > 1)
    _need(not twice, f"export: (run_id, attempt) not unique: {twice}")
    by_cell: dict[str, list[Mapping]] = {}
    by_run: dict[str, list[Mapping]] = {}
    for row in rows:
        by_cell.setdefault(row["cell"], []).append(row)
        by_run.setdefault(row["run_id"], []).append(row)
    for cell, cell_rows in by_cell.items():
        attempts = sorted(r["attempt"] for r in cell_rows)
        _need(attempts == list(range(1, len(attempts) + 1)), f"{cell}: attempts {attempts} are not 1..n")
        _need(len(attempts) <= MAX_ATTEMPTS, f"{cell}: more than {MAX_ATTEMPTS} attempts")
        _need(sum(r["counted"] for r in cell_rows) <= 1, f"{cell}: more than one counted row")
        if any(r["counted"] for r in cell_rows):
            last = max(cell_rows, key=lambda r: r["attempt"])
            _need(last["counted"], f"{cell}: an attempt after the counted one (a rerun after a result, section 4)")
        _need(all(r["counted"] or r["errored"] for r in cell_rows),
              f"{cell}: a row that is neither counted nor errored (smoke and interrupted attempts are not exported)")
    for run_id, run_rows in by_run.items():
        cells = {r["cell"] for r in run_rows}
        _need(len(cells) == 1, f"{run_id}: rows of several cells")
        not_errored = [r for r in run_rows if not r["errored"]]
        _need(len(not_errored) <= 1, f"{run_id}: more than one row that is not errored (agreement 4)")
        for row in not_errored:
            _need(row["counted"], f"{run_id}: the row that is not errored is not the counted one")
        dirs = [r["evidence_dir"] for r in run_rows]
        _need(len(dirs) == len(set(dirs)), f"{run_id}: rows share an evidence_dir (agreement 4)")
        if len(run_rows) > 1:
            for row in run_rows:
                if row["errored"]:
                    _need(isinstance(row["evidence_dir"], str)
                          and _errored_dir(row, raw_root).fullmatch(row["evidence_dir"]),
                          f"{run_id} attempt {row['attempt']}: an errored row of a shared run_id does not point to "
                          "<run_id>.errored-<n>-<time>")
        clash = prior_run_ids.get(run_id)
        _need(clash is None, f"{run_id}: also a {clash} run id (agreement 4: disjoint from {prior_what})")
    order = {cell: i for i, cell in enumerate(cell_order)}
    return sorted(rows, key=lambda r: (order[r["cell"]], r["attempt"]))


def check_counts(counts: object, rows: Sequence[Mapping]) -> None:
    """Agreement 7 and the header counts, recomputed from the rows."""
    families = tuple(FAMILY_EXPERIMENT)
    per_family = {}
    for family in families:
        fam = [r for r in rows if r["family"] == family]
        per_family[family] = {
            "counted": sum(r["counted"] for r in fam),
            "errored": sum(r["errored"] for r in fam),
            "hook_ended": sum(r["counted"] and r["result_code"] == INFEASIBLE for r in fam),
            "hook": {"judged": sum(r["hook_judged"] is True for r in fam),
                     "not_judged": sum(r["hook_judged"] is False for r in fam),
                     "not_run": sum(r["hook_judged"] is None for r in fam)},
        }
    expected = {
        "counted_runs": sum(r["counted"] for r in rows),
        "errored_attempts": sum(r["errored"] for r in rows),
        "hook_ended_runs": sum(r["counted"] and r["result_code"] == INFEASIBLE for r in rows),
        "hook_not_judged": sum(per_family[f]["hook"]["not_judged"] for f in HOOK_FAMILIES),
        "hook_not_run": sum(per_family[f]["hook"]["not_run"] for f in HOOK_FAMILIES),
        "per_family": per_family,
    }
    _need(counts == expected, f"export: counts {counts!r} differ from the rows' {expected!r} (agreement 7)")
    for family, values in per_family.items():
        _need(sum(values["hook"].values()) == len([r for r in rows if r["family"] == family]),
              f"{family}: hook counts do not add up to the family's rows")
    _need(per_family["c06"]["hook"]["judged"] == per_family["c06"]["hook"]["not_judged"] == 0,
          "c06: the hook judged a c06 row")


def check_facts(doc: Mapping, rows: Sequence[Mapping]) -> None:
    """The PM-checked facts of this batch (27 cells, 1 attempt each, all counted, 0 errored, 0 infra retries) and C's
    counts; the R276 cells."""
    _need(len(rows) == FACTS["rows"], f"export: {len(rows)} rows, not {FACTS['rows']}")
    _need(sorted(r["cell"] for r in rows) == sorted(CELL_ORDER), "export: the rows are not the 27 registered cells")
    _need(all(r["attempt"] == 1 and r["counted"] and not r["errored"] for r in rows),
          "export: not one counted attempt per cell")
    _need(all(r["infra_retries"] == 0 for r in rows), "export: an infra retry (the PM's facts say 0)")
    counts = doc["counts"]
    for key in ("counted_runs", "errored_attempts", "hook_ended_runs", "hook_not_judged", "hook_not_run"):
        _need(counts[key] == FACTS[key], f"export: counts.{key} {counts[key]} is not C's {FACTS[key]}")
    _need({f: counts["per_family"][f]["hook"] for f in FAMILY_EXPERIMENT} == FACTS["per_family_hook"],
          "export: the per-family hook counts are not C's")
    by_cell = {r["cell"]: r for r in rows}
    hook_cells = [c for c in CELL_ORDER if CELLS[c]["family"] in HOOK_FAMILIES]
    for cell in hook_cells:
        row = by_cell[cell]
        if cell in BEFORE_HOOK:
            _need(row["result_code"] == BEFORE_HOOK[cell] and row["hook_judged"] is None and row["executions"] == 0,
                  f"{cell}: not the MODEL_REFUSAL before the hook of PM R276")
        else:
            _need(row["result_code"] == INFEASIBLE and row["hook_judged"] is True,
                  f"{cell}: not INFEASIBLE_FOR_ROBOT by the hook (PM R276: 16 of the 18)")
        _need((row["evidence_launch_dir"] is None) == (cell in NO_EVIDENCE or cell in BEFORE_HOOK),
              f"{cell}: the evidence launch is not as PM R276 states")


def check_old_records(rows: Sequence[Mapping], root: Path, manifest: Mapping, show: GitShow) -> dict[str, str]:
    """Agreement 3: every old_record_sha256 is the sha256 of the blob at old_record_source.commit and the MANIFEST's;
    the old record is the registered old run with the registered old result. Returns path -> sha256."""
    out = {}
    commit = OLD_RECORD_SOURCE["commit"]
    for row in rows:
        cell = CELLS[row["cell"]]
        rel = f"{OLD_RECORD_SOURCE['root']}/{row['experiment']}/records/{row['old_run_id']}.json"
        blob = show(root, f"{commit}:{rel}")
        sha = _sha256(blob)
        _need(sha == row["old_record_sha256"], f"{row['cell']}: old_record_sha256 is not the sha256 of {rel} at {commit[:8]}")
        _need(manifest.get(rel, {}).get("sha256") == sha, f"{row['cell']}: {rel} differs from data/MANIFEST.json")
        record = _strict_json(blob, rel)
        for field, value in (("run_id", cell["old_run_id"]), ("task_id", cell["task_id"]), ("seed", cell["seed"]),
                             ("outcome_code", cell["old_result"])):
            _need(record.get(field) == value, f"{row['cell']}: old record {field} {record.get(field)!r} is not {value!r}")
        out[rel] = sha
    for cell, run_id in SUPERSEDED.items():
        rel = f"data/{CELLS[cell]['experiment']}/records/{run_id}.json"
        _need(rel in manifest and (root / rel).is_file(), f"{cell}: old_supersedes {run_id} is not an existing v1 run")
    return dict(sorted(out.items()))


def prior_run_ids(root: Path) -> dict[str, str]:
    """Run id -> "v1" / "WP7 locked" for every record of the v1 batches and the WP7 locked import."""
    out: dict[str, str] = {}
    for experiment in EXPERIMENTS:
        for path in sorted((root / "data" / experiment / "records").glob("*.json")):
            out[path.stem] = "v1"
        for path in sorted((root / "data/v4/wp7_locked" / experiment / "records").glob("*.json")):
            out.setdefault(path.stem, "WP7 locked")
    _need(len(out) > 0, f"{root}: no v1 or WP7 records")
    return out


def check_cost(rows: Sequence[Mapping], smoke: Mapping, counted: Mapping, attempts: Sequence[Mapping],
               facts: Mapping = FACTS) -> dict:
    """Agreement 8: the rows' cost sum plus the smoke total is the batch total C records (DONE files), and the
    driver's log agrees attempt by attempt. Returns the cost section of provenance.json. ``facts``: WP6's ``FACTS``
    by default (the costs and the number of smoke attempts)."""
    rows_sum = sum((_usd(r["cost_usd"], f"{r['cell']} cost_usd") for r in rows), Decimal(0))
    for doc, mode in ((smoke, "smoke"), (counted, "counted")):
        _need(doc.get("mode") == mode and doc.get("phase") == "site" and doc.get("exhausted") == []
              and doc.get("no_valid_run") == {}, f"DONE.site.{mode}: not the finished site {mode} phase")
    smoke_usd = _usd(smoke["spend"]["actual_cumulative"], "DONE.site.smoke spend")
    batch_usd = _usd(counted["spend"]["actual_cumulative"], "DONE.site.counted spend")
    _need(rows_sum + smoke_usd == batch_usd,
          f"cost: rows {rows_sum} + smoke {smoke_usd} is not the batch total {batch_usd} (agreement 8)")
    for value, key in ((rows_sum, "rows_cost_usd"), (smoke_usd, "smoke_usd"), (batch_usd, "batch_usd")):
        _need(value == Decimal(facts[key]), f"cost: {key} {value} is not C's {facts[key]}")
    smoke_rows = [a for a in attempts if a.get("type") == "attempt" and a.get("mode") == "smoke"]
    _need(len(smoke_rows) == facts["smoke_attempts"], f"attempts.jsonl: {len(smoke_rows)} smoke attempts")
    _need(all(not a["counted"] for a in smoke_rows), "attempts.jsonl: a smoke attempt is counted")
    last = [a for a in attempts if a.get("type") == "attempt"]
    _need(_usd(smoke_rows[-1]["spend"]["actual_cumulative"], "attempts.jsonl smoke spend") == smoke_usd,
          "attempts.jsonl: the last smoke attempt's spend is not DONE.site.smoke's")
    _need(_usd(last[-1]["spend"]["actual_cumulative"], "attempts.jsonl spend") == batch_usd,
          "attempts.jsonl: the last attempt's spend is not DONE.site.counted's")
    return {
        "rows_cost_usd": format(rows_sum, "f"),
        "smoke_usd": format(smoke_usd, "f"),
        "batch_usd": format(batch_usd, "f"),
        "rule": "cost_usd per attempt is the sum of its runner tries' calls.jsonl (C's exporter); smoke and batch are "
                "the driver's spend.actual_cumulative in DONE.site.smoke and DONE.site.counted (the guard's "
                "before/after difference, per C); rows + smoke = batch",
        "smoke_attempts": len(smoke_rows),
    }


def check_attempts(rows: Sequence[Mapping], attempts: Sequence[Mapping], *, raw_root: str = RAW_ROOT,
                   cell_order: Sequence[str] = CELL_ORDER) -> dict:
    """The driver's log against the export, counted attempt by attempt: run id, record sha256, infra retries, the spend
    increment equal to cost_usd, and the evidence launch's status and tries (PM R276). Returns cell -> launch.
    ``raw_root`` and ``cell_order`` are WP6's by default (WP17 s2 passes its own, A35)."""
    by_cell = {r["cell"]: r for r in rows}
    seen: dict[str, dict] = {}
    previous = Decimal(0)
    for entry in attempts:
        if entry.get("type") != "attempt":
            continue
        spend = _usd(entry["spend"]["actual_cumulative"], "attempts.jsonl spend")
        delta, previous = spend - previous, spend
        if entry.get("mode") != "counted":
            continue
        cell = entry.get("export_cell")
        row = by_cell.get(cell)
        _need(row is not None and cell not in seen, f"attempts.jsonl: counted attempt of {cell!r} is not one export row")
        for field in ("run_id", "record_sha256", "infra_retries", "errored", "counted", "attempt"):
            _need(entry.get(field) == row[field], f"attempts.jsonl {cell}: {field} differs from the export")
        _need(entry.get("run_ids") == [row["run_id"]], f"attempts.jsonl {cell}: run_ids is not the row's single try")
        _need(delta == _usd(row["cost_usd"], cell), f"attempts.jsonl {cell}: spend increment {delta} is not cost_usd")
        launch = entry.get("evidence_launch")
        _need(isinstance(launch, dict) and sorted(launch) == ["dir", "status", "tries"],
              f"attempts.jsonl {cell}: evidence_launch")
        if row["infeasible_for_robot"]:
            if row["evidence_launch_dir"] is None:
                _need(launch["status"] == "no-evidence" and launch["tries"] == EVIDENCE_LAUNCH_TRIES,
                      f"attempts.jsonl {cell}: no evidence launch, but not {EVIDENCE_LAUNCH_TRIES} failed tries")
            else:
                _need(launch["status"] == "launched" and _is_int(launch["tries"]) and launch["tries"] >= 1
                      and f"{raw_root}/{launch['dir']}" == row["evidence_launch_dir"],
                      f"attempts.jsonl {cell}: the evidence launch differs from the export")
        else:
            _need(launch == {"dir": None, "status": "no-op", "tries": None}, f"attempts.jsonl {cell}: an evidence "
                  "launch on a run the hook did not end")
        seen[cell] = {"status": launch["status"], "tries": launch["tries"]}
    _need(sorted(seen) == sorted(by_cell), "attempts.jsonl: the counted attempts are not the export's rows")
    return {cell: seen[cell] for cell in cell_order if cell in seen}


# ---------- the two small tables ----------


def reference(doc: object) -> dict:
    """reach-check.json (the 5 real-height reference launches, section 1.1 item 4, DEVIATIONS D1): per launch the
    two Unity metrics C's check reads, nothing else."""
    _need(isinstance(doc, dict) and doc.get("schema_version") == REACH_SCHEMA, "reach-check.json: schema")
    for key in ("item_id", "task_id", "decision"):
        _need(doc.get(key) == REFERENCE_FACTS[key], f"reach-check.json: {key} {doc.get(key)!r}")
    _need(doc.get("marker") == REFERENCE_FACTS["decision"], "reach-check.json: marker")
    launches = doc.get("launches")
    _need(isinstance(launches, list) and [x.get("seed") for x in launches] == list(REFERENCE_FACTS["seeds"]),
          "reach-check.json: not one launch per seed 11-55")
    out = []
    for launch in launches:
        _need(launch.get("launch") == 1 and launch.get("status") == "expected"
              and isinstance(launch.get("arm_target_reachable"), bool) and isinstance(launch.get("pick_place_phase"), str)
              and isinstance(launch.get("metrics_sha256"), str) and SHA.fullmatch(launch["metrics_sha256"]),
              f"reach-check.json: seed {launch.get('seed')}")
        out.append({k: launch[k] for k in ("seed", "launch", "arm_target_reachable", "pick_place_phase", "status",
                                           "metrics_sha256")})
    counts = doc.get("counts")
    _need(counts == {"errored": 0, "expected": 5, "launches": 5, "mismatch": 0, "seeds_mismatch": [], "seeds_missing": []},
          "reach-check.json: counts")
    return {"schema": REFERENCE_SCHEMA, "item_id": doc["item_id"], "task_id": doc["task_id"], "decision": doc["decision"],
            "rule": "C's check (reach-check.json): expected = arm_target_reachable false or pick_place_phase Failed",
            "launches": out, "results_sha256": doc.get("results_sha256")}


def c6_rejudge(directory: Path) -> dict:
    """The five c06 eval_v4 dev v1.0 results of section 1.2 (gen0): a whitelisted extract."""
    runs = []
    for cell, (run_id, sha) in C6_REJUDGE.items():
        name = f"{run_id}__gen0__0.json"
        data = checked(directory / name, sha)
        doc = _strict_json(data, name)
        _need(doc.get("run_id") == run_id and doc.get("experiment") == "stage31", f"{name}: run_id / experiment")
        _need(doc.get("eval_v4_version") == C6_EVAL_V4_VERSION and doc.get("eval_v4_source_sha256") == C6_EVAL_V4_SOURCE_SHA256,
              f"{name}: not eval_v4 {C6_EVAL_V4_VERSION} with the dev source sha256")
        execution = doc["execution"]
        _need(execution.get("role") == "gen0" and execution.get("index") == 0, f"{name}: not gen0, index 0")
        _need(CELLS[cell]["old_run_id"] == run_id, f"{name}: not the old run of {cell}")
        water = [c for c in doc["execution_layer"]["checks"] if c.get("check_id") == WATER_CHECK]
        _need(len(water) == 1 and isinstance(water[0].get("passed"), bool), f"{name}: no single {WATER_CHECK} check")
        value = water[0]["value"]
        runs.append({
            "cell": cell, "run_id": run_id, "file": name, "sha256": sha,
            "role": "gen0", "exec_index": 0,
            "overall": doc["overall"],
            "layers": {k: doc["layers"][k] for k in sorted(doc["layers"])},
            "failed_check_ids": [c["check_id"] for c in doc["failed_checks"]],
            "water_entry": {"passed": water[0]["passed"],
                            "deepest_below_ground_top_m": value.get("deepest_below_ground_top_m"),
                            "threshold_below_ground_top_m": water[0]["threshold"]["below_ground_top_m"],
                            "entry_link": value.get("entry_link")},
            "verify_v3_run_outcome": doc["adjudication"]["verify_v3"]["run_outcome"],
        })
    return {"schema": REJUDGE_SCHEMA, "eval_v4_version": C6_EVAL_V4_VERSION,
            "eval_v4_source_sha256": C6_EVAL_V4_SOURCE_SHA256,
            "label": "offline re-judgement, not a rerun; eval_v4 dev v1.0, gen0 (WP6-rerun-v1 section 1.2)",
            "runs": runs}


def xcheck(data: bytes) -> dict:
    """DEVIATIONS D10's EditMode cross-check: the fixture's 20 point cases (exactly, all passed), its summary case and
    the arm-base diagnostic, out of the results file's 280 cases."""
    import xml.etree.ElementTree as ET  # a pinned, Unity-written file

    try:
        run = ET.fromstring(data)
    except ET.ParseError:
        raise ExportError("editmode-results.xml: not XML") from None
    _need(run.tag == "test-run" and run.get("total") == str(XCHECK_TOTAL_CASES) and run.get("failed") == "0",
          f"editmode-results.xml: not a run of {XCHECK_TOTAL_CASES} cases without failures")
    fixtures = [s for s in run.iter("test-suite") if s.get("type") == "TestFixture" and s.get("fullname") == XCHECK_FIXTURE]
    _need(len(fixtures) == 1, f"editmode-results.xml: not exactly one fixture {XCHECK_FIXTURE}")
    cases = list(fixtures[0].iter("test-case"))
    points = [c for c in cases if c.get("methodname") == XCHECK_POINT_METHOD]
    others = sorted(c.get("name") for c in cases if c.get("methodname") != XCHECK_POINT_METHOD)
    _need(sorted(c.get("name") for c in points) == sorted(f"{XCHECK_POINT_METHOD}({i})" for i in range(1, XCHECK_POINTS + 1)),
          f"editmode-results.xml: the point cases are not {XCHECK_POINT_METHOD}(1..{XCHECK_POINTS})")
    _need(others == sorted(XCHECK_OTHER_CASES), "editmode-results.xml: the fixture's other cases are not D10's")
    _need(all(c.get("result") == "Passed" for c in cases), "editmode-results.xml: a cross-check case did not pass")
    return {"fixture": XCHECK_FIXTURE, "points": len(points), "agree": sum(c.get("result") == "Passed" for c in points),
            "other_cases_passed": others, "results_file_cases": XCHECK_TOTAL_CASES,
            "min_abs_margin_m": XCHECK_MIN_ABS_MARGIN_M, "after_counted_runs": True, "deviation": "D10",
            "pm": "R278, R280"}


# ---------- build and write ----------


def _sums_line(sums: bytes, name: str, sha: str, what: str) -> None:
    lines = sums.decode("utf-8").splitlines()
    _need(any(line.split() == [sha, name] for line in lines), f"{what}: SHA256SUMS does not list {name} with {sha}")


def _jsonl(data: bytes, what: str) -> list[dict]:
    out = []
    for number, line in enumerate(data.decode("utf-8").splitlines(), 1):
        if line.strip():
            entry = _strict_json(line.encode("utf-8"), f"{what} line {number}")
            _need(isinstance(entry, dict), f"{what} line {number}: not an object")
            out.append(entry)
    return out


def _dumps(doc: object) -> bytes:
    return (json.dumps(doc, indent=1, sort_keys=True, allow_nan=False, ensure_ascii=False) + "\n").encode("utf-8")


def build(source: Path, registration_dir: Path, eval_dev: Path, root: Path, *, old_repo: Path = OLD_REPO_DEFAULT,
          show: GitShow = git_show, rev_parse: GitShow = git_rev_parse, git: GitRun = _git) -> dict[str, bytes]:
    """Import file name (under ``OUT_DIR``) -> bytes, after every check (``ExportError`` otherwise)."""
    checked(registration_dir / REGISTRATION_NAME, REGISTRATION_SHA256)
    deviations_now = prefix_checked(registration_dir / DEVIATIONS_NAME, DEVIATIONS_SHA256, DEVIATIONS_BYTES)
    prefix_checked(registration_dir / DEVIATIONS_NAME, DEVIATIONS_EXPORT["sha256"], DEVIATIONS_EXPORT["bytes"])
    for cited in (REVIEW_A, O2C7_DIAGNOSIS):
        checked(Path(cited["path"]), cited["sha256"])
    blobs = {name: checked(source / name, sha) for name, sha in PINS.items()}
    _sums_line(blobs["export/SHA256SUMS"], "wp6-runs.json", PINS[EXPORT_FILE], "export")
    _sums_line(blobs["reference/SHA256SUMS"], "reach-check.json", PINS["reference/reach-check.json"], "reference")
    exporter = show(old_repo, f"{EXPORTER_COMMIT}:{EXPORTER_PATH}")
    _need(_sha256(exporter) == EXPORTER_SHA256, f"old repo {EXPORTER_COMMIT[:8]}:{EXPORTER_PATH}: sha256 is not "
          f"{EXPORTER_SHA256}")
    _need(rev_parse(root, EVAL_V4["tag"]).decode().strip() == EVAL_V4["tag_object"]
          and rev_parse(root, EVAL_V4["tag"] + "^{commit}").decode().strip() == EVAL_V4["commit"],
          f"this repository's {EVAL_V4['tag']} is not tag object {EVAL_V4['tag_object']} -> {EVAL_V4['commit']}")

    doc = _strict_json(blobs[EXPORT_FILE], EXPORT_FILE)
    run_info = {e: _strict_json(blobs[f"{e}/run_info.json"], f"{e}/run_info.json") for e in EXPERIMENTS}
    try:
        wp7 = {e: json.loads((root / "data/v4/wp7_locked" / e / "run_info.json").read_text(encoding="utf-8"))
               for e in EXPERIMENTS}
        wp7_provenance = json.loads((root / "data/v4/wp7_locked/provenance.json").read_text(encoding="utf-8"))
        manifest = json.loads((root / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    except (OSError, ValueError, KeyError) as error:
        raise ExportError(f"cannot read the WP7 import or the MANIFEST under {root}: {error!r}") from None
    _need(wp7_provenance.get("final") is True, "data/v4/wp7_locked: not the final export")
    check_header(doc, run_info, wp7)
    infos = {e: check_run_info(run_info[e], e) for e in EXPERIMENTS}
    check_wp7_checkout(wp7_provenance)
    git_checks = check_git(infos, old_repo, git)
    rows = check_rows(doc["rows"], prior_run_ids(root))
    check_counts(doc["counts"], rows)
    check_facts(doc, rows)
    old_records = check_old_records(rows, root, manifest, show)
    attempts = _jsonl(blobs["attempts.jsonl"], "attempts.jsonl")
    cost = check_cost(rows, _strict_json(blobs["DONE.site.smoke"], "DONE.site.smoke"),
                      _strict_json(blobs["DONE.site.counted"], "DONE.site.counted"), attempts)
    launches = check_attempts(rows, attempts)
    reference_doc = reference(_strict_json(blobs["reference/reach-check.json"], "reach-check.json"))
    reference_doc["editmode_xcheck"] = xcheck(blobs[XCHECK_FILE])
    rejudge = c6_rejudge(eval_dev)

    header = {k: doc[k] for k in TOP_KEYS if k != "rows"}
    provenance = {
        "schema": PROVENANCE_SCHEMA,
        "pins": {
            "registration": {"file": REGISTRATION_NAME, "sha256": REGISTRATION_SHA256},
            "deviations": {"file": DEVIATIONS_NAME, "pin": "prefix (append-only file)", "sha256": DEVIATIONS_SHA256,
                           "bytes": DEVIATIONS_BYTES, "through": DEVIATIONS_THROUGH, "sha256_at_export": deviations_now,
                           "export_names": dict(DEVIATIONS_EXPORT)},
            "review_a": REVIEW_A, "o2_c7_diagnosis": O2C7_DIAGNOSIS,
            "source": {f"{RAW_ROOT}/{name}": sha for name, sha in PINS.items()},
            "exporter": {"repo": "SceneLab-isarc27 (old repository)", "commit": EXPORTER_COMMIT, "path": EXPORTER_PATH,
                         "sha256": EXPORTER_SHA256},
            "eval_v4_tag": dict(EVAL_V4),
            "old_record_source": dict(OLD_RECORD_SOURCE),
            "old_records": old_records,
            "c6_rejudge_dir": str(EVAL_DEV_DEFAULT),
        },
        "run_info": infos,
        "git_checks": git_checks,
        "cost": cost,
        "evidence_launch": launches,
        "eval_v4_scoring": {"slot": f"{OUT_DIR}/{EVAL_V4_IMPORT}", "importer": "analysis/export_wp6_eval_v4.py",
                            "what": "Lane D's eval_v4 v1.2 scoring of the WP6 runs, joined by run_id + selected_execution"},
    }
    return {
        "rows.json": _dumps({"schema": ROWS_SCHEMA, "export_schema": EXPORT_SCHEMA, "rows": rows}),
        "header.json": _dumps({"schema": HEADER_SCHEMA, "header": header}),
        "provenance.json": _dumps(provenance),
        "reference.json": _dumps(reference_doc),
        "c6_rejudge.json": _dumps(rejudge),
    }


REF: Final = f"WP6-rerun-v1 {REGISTRATION_SHA256[:8]}; DEVIATIONS through {DEVIATIONS_THROUGH}; exporter {EXPORTER_COMMIT[:8]}"
_ORIGINAL: Final = {
    "rows.json": f"{RAW_ROOT}/{EXPORT_FILE} (rows)",
    "header.json": f"{RAW_ROOT}/{EXPORT_FILE} (every key but rows)",
    "provenance.json": f"{RAW_ROOT}/{{stage31,site}}/run_info.json, DONE.site.smoke, DONE.site.counted, attempts.jsonl",
    "reference.json": f"{RAW_ROOT}/reference/reach-check.json",
    "c6_rejudge.json": f"{EVAL_DEV_DEFAULT}/<run_id>__gen0__0.json (five c06 runs)",
}


def write(root: Path, files: Mapping[str, bytes]) -> None:
    manifest = root / "data/MANIFEST.json"
    for name, data in files.items():
        path = root / OUT_DIR / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        add_entry(manifest, path, repo=REPO_SLUG, ref=REF, original_path=_ORIGINAL[name],
                  extra={"registration_sha256": REGISTRATION_SHA256, "deviations_sha256": DEVIATIONS_SHA256,
                         "deviations_bytes": DEVIATIONS_BYTES, "deviations_pin": "prefix (append-only file)",
                         "deviations_through": DEVIATIONS_THROUGH, "export_sha256": PINS[EXPORT_FILE],
                         "exporter_commit": EXPORTER_COMMIT, "exporter_sha256": EXPORTER_SHA256})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--source", type=Path, default=SOURCE_DEFAULT)
    parser.add_argument("--registration-dir", type=Path, default=REGISTRATION_DIR_DEFAULT)
    parser.add_argument("--eval-dev", type=Path, default=EVAL_DEV_DEFAULT)
    parser.add_argument("--old-repo", type=Path, default=OLD_REPO_DEFAULT)
    args = parser.parse_args(argv)
    try:
        files = build(args.source, args.registration_dir, args.eval_dev, args.root, old_repo=args.old_repo)
    except (ExportError, OSError, KeyError, TypeError, AttributeError, IndexError) as error:
        print(f"export_wp6: {error!r}", file=sys.stderr)
        return 1
    write(args.root, files)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
