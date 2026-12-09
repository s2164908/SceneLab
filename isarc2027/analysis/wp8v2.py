"""WP8-sweep-v2 section 4 (A11; in make_all since A17 through ``analysis/wp8v2_review.py``): the analysis of the v4
sweep "speed x appearance time" with the ray-only controller, on parsed per-run records.  Its rules are tested on
synthetic records (``tests/test_wp8v2.py``); the real runs come from Lane C's export through the import
``data/v4/wp8v2/rays_only`` and ``data/v4/wp8v2/declared_path`` (A17).

Registration (frozen): ``v4/registration/WP8-sweep-v2.md``, sha256
``3723261363dc27448188be94ce5b15f45c489eb1e77a36b10bdc7790bfc5d1e6`` (``SPEC_SHA256``; G's draft d12 plus PM R169's
wording): section 4, including section 4.9 (Lane A's clarifications C1-C21, with G's exceptions (i)-(vii) taking
precedence; 4.9 overrides 4.1-4.8 where they differ), with the definitions of sections 1.1-1.6, 1.4a, 2, 3 (Lane C)
and 6.  The v1 rules it mirrors: ``WP8-sweep-v1.md`` sections 2 and 4 (``V1_SHA256``), ``WP8-sweep-DEVIATIONS.md``
N1-N8, pinned by prefix through N8 (``DEVIATIONS_SHA256``, its first 21394 bytes ``6e0676e5...``; N8, PM R216 /
R221: the frozen part's grades are the hazard arm's, a reading note).  Earlier, unfrozen targets of this module (superseded): d5 ``1a1fb20c...``, d7
``e11b121e...`` with A's d4 ``eddc584d...``, d10 ``678e6a68...``.

The predicted detection time (4.9 (iv)) comes from the registered ``wp8v2_rays.py`` (sha256 ``RAYS_TOOL_SHA256``),
vendored unmodified as ``tools/wp8v2/wp8v2_rays.py`` and imported from there (its import runs nothing; its ``main`` is
never called): ``registered_t_hit``.  The grid table is an input (C's grid file with the four 3.63 s cells); the
registered ``wp8v2_grid.py`` is not needed.

Clocks (section 3.1, 4.9 C15 and (vii)).  Every vehicle event has ``type``, ``t`` and ``step`` with
``t = 0.005 * step`` (the state the controller read before the step was simulated) and frame ``= step // 4``.  A
telemetry row of frame N is the state at the end of that frame, at ``t = 0.02 * (N + 1)``, on the same simulation
clock.  The record's ``contact_first_t_s`` is the ``t`` of the first car-pedestrian ``begin`` row of
``contacts.jsonl``, on the same clock.  All per-run times are reported relative to ``pedestrian_start.t``: t_hit,
latch, first brake torque, first stop decision, contact, the front passing the corridor's far edge, and the
telemetry-based t_det,geom (a row's end-of-frame time minus ``pedestrian_start.t``).  The contact time is reported as
is: a ``contacts.jsonl`` row carries the end-of-frame time, so it reads 0.005-0.020 s late against the event clock;
its resolution is one frame (0.02 s) and it is not corrected (4.9 (vii), PM R169).

The TTC_0 line (4.9 (i), PM R168/R169): ``pedestrian_start.d = s_ref - (route coordinate of the car centre + 2.1 m)``,
from the bumper along the route axis (the car's perturbed heading, psi) to the near edge of the pedestrian's *actual*
body (``s_ref`` = its route coordinate at t = 0 minus 0.225 m), not the declared z_c - 0.225.  The telemetry cross-check
measures to the same line: route coordinates ``x sin(psi) + z cos(psi)`` of the pedestrian's body and the car centre
in the row before the start frame.  The front reaching the near edge (x_car actual) and passing the far edge
(knowledge check) use the same route coordinates.

Section 3 items d10 leaves open are fields of ``Section3`` (telemetry column names; the event names are section 3.1's
proposal, "以 T2 的代码为准").  Defaults: body 1.8 x 4.2 m (section 3.2), so W/2 = 0.9, L + 0.45 = 4.65 and the
front 2.1 m ahead of the centre; dry not recalibrated (section 3.3); configured t_lat 0.05 s (N5); refinement chosen
by C's driver (section 3.4) and checked against the rule; latch sticky (section 3.5, PM R161); no behaviour label
(section 1.4a).  Telemetry column names (``TelemetryFields`` defaults): C's exporter 685ae30a, export header
``telemetry_columns`` (time ``t``, ``frame``, ``ped_x``, ``ped_z``, ``car_x``, ``car_z``, ``car_speed``, ``ped_speed``,
``car_yaw_deg``), each column's source in the header's ``telemetry_sources``; ``telemetry_fields_from_header`` builds
them from a header and refuses one whose key set differs.  ``ped_speed=None`` (column not read) and
``car_yaw_deg=None`` (psi for every row) still work for callers that pass them.  The start-frame cross-check (4.9
C1) always takes the pedestrian's speed from the position difference of adjacent rows, whatever the names say; the
recorded ``ped_speed`` column (C's pelvis hypot(vx, vz)) is only listed beside it (per run, and
``start_frames.recorded_ped_speed``: runs whose two frames differ by 1 frame or more) and never decides anything.

C's export (``load_inputs`` / ``read_inputs``): ``wp8v2-runs.json`` (``schema_version`` ``isarc27-v4-wp8v2-runs/v1``:
header plus ``runs``), ``grid.json`` (``cells`` = the plan), ``densify-plan.json`` (``series`` = the densify plan) and
``calibration.json`` (its ``series`` give each wet / mud series' ``tyre_scale``).  The registration sha256 and the
files' sha256 recorded in the export header are checked; ``analyse`` takes what it took before, plus the
calibration file.  Listed only (nothing refused): event types no rule reads (``unused_event_types``); the tyre
friction scale (``tyre_scale_check``: one scalar per record, ``tyre_scale``, so "four wheels the same" holds by
construction; dry 1.0, wet / mud equal to calibration.json's series value, grid cells and densify series compared
where they carry one); C's own yaw cross-check against A's D1 check (``car_yaw_c_vs_a``); C's calibration.json
pass / median against A's own calibration (``calibration_file_crosscheck``).  Records also carry ``tyre_scale``,
``continuous_notes`` and C's ``cross_checks`` into the row.  Of the two gaps of section 1.6, ``brake_front_gap_m`` is
C's number, carried as it is (section 4.1 onset, 0.1 m/s below the latch speed; per D6 about 0.016 s late, said in the
figure captions and the section 4.3 table note).  The stop gap follows DEVIATIONS D6: ``stop_front_gap`` computes it from
the frames with C's reading and the threshold as a parameter, 0.1 m/s (``STOP_SPEED_M_S``, main) and 0.05 m/s
(``C_STOPPED_M_S``, C's tool, alongside); ``stop_gap_checks`` replicates C's exported 0.05 m/s ``stop_front_gap_m``
(> 1e-6 m and null mismatches listed; until that is clean no 0.1 m/s value enters a table) and lists D6's checks.

Wording: whatever this module writes says the car "did not respond to the pedestrian before the pedestrian started"
(「起步之前没有对行人作出反应」); it does not reuse the wording of section 1.5's check-3 subheading.

Rule -> function:

* 4.1 units: ``run_row``; the grid table and ``densify-plan.json`` (with a status per series, 4.9 (vi)) are required
  and "未跑" is listed from them (C20, ``not_run``, ``densify_status``); gate runs only give their five section 1.5
  checks (``gate_checks``).  Outcomes: contact (S1) and grade; a grade missing or ``not_evaluable`` is "no verdict" for
  grade-based quantities, contact still counts; when no sweep run has a grade at all, every grade-based output is
  ``pending``.  Harness failure: no verdict for everything.
  Per-run quantities (``measure_run``): TTC_0 = ``pedestrian_start.d`` / v_cmd (4.9 (i)), the telemetry-based value
  as a cross-check (> 0.02 s listed, per-series range); start frame ``step // 4`` (C1) with the speed cross-check;
  positions from the telemetry row before the start frame (C2), the event's ``body_x`` / ``car_x`` as a cross-check
  (> 0.01 m listed); ``walking_speed`` (C3); ``conflict_window`` with d = |x_ped,0 - x_car*|,
  x_car* = car_x + D_start * sin(psi), psi the car's yaw draw (4.1, PM R167; taken from the perturbation block, PM
  R171), the actual x when the front reaches the near edge as a cross-check (> 0.05 m listed); the driver's
  ``window_nominal_s`` as a cross-check (> 0.15 s listed); t_hit, t_det,geom, ray lag, the difference to the section
  2.3 ray-geometry hit time recomputed at the run's measured TTC_0 (C17, (iv)); latch time and ``latch_delay``.
  Evidence rule (PM R171): no start pose is ever read from the receipt's ``start_poses_after_perturbation`` (it holds
  the unperturbed spawn for articulation-rooted entities, C's note 43c11729...); a record carrying it is refused.
  Start positions come from the perturbation block's ``position`` (``perturbation_start_x``) or the first telemetry
  row.
* ``WP8-sweep-v2-DEVIATIONS.md`` (registered, append-only), pinned by prefix, through D9: the code checks that the
  file starts with its first 30819 bytes, sha256 ``ed8fa8a4ceb12f14cf7deb462fb2a71c97041a18195dfd6fd9ba23f8dcd37acd``
  (``V2_DEVIATIONS_SHA256``, ``V2_DEVIATIONS_BYTES``; the WP3-analysis-DEVIATIONS practice), so a later append (D10, ...)
  breaks no pin; the exporter records the whole file's sha256 at export time.  D9 (Lane G, 2026-11-13T10:22:52+11:00,
  PM R217 / R220 / R223; written after the results): R217 withdrawn; the TTC*_safe interval stays coarse-only (D2 item
  9); per section 4.9 item 10 the refinement and seed-added runs at or above the upper end, inside the window under the
  reading, whose grade fails the version's condition (SAFE version: not SAFE; SAFE-or-MARGINAL version: UNSAFE) are
  listed 加密不一致 (``refine_inconsistent``), the boundary unchanged; R217's reading is a post-hoc sensitivity
  (``safe_lower_sensitivity``: both window readings, both versions, lower end, interval and gap; the lower-end run;
  which of them differ).  Its D1-D8 prefix (26938 bytes) ``e3b9c4b5...`` (``V2_DEVIATIONS_D1_D8_SHA256``).
  D8 (Lane G, 2026-11-13T09:50:56+11:00,
  PM R216 / R221; a reading note, written after the results): every grade-based quantity and S1-S7 / T1-T3 are the
  hazard arm's (``safety.arms.hazard``), "no verdict" is the hazard arm's, the run level and the control arm are
  recorded only, grade_existing.py is compared on the hazard rows; D2 item 9 unchanged.  This is what the import
  already reads (SCORING-CONTRACT.md version 2), so D8 changes no rule here.  Its D1-D7 prefix (the bytes before the
  D8 heading, 20957 bytes, the earlier whole file) ``44831a28051c65b5cd3268e119d153c7402c04b810e6d290027770b968ae98c2``
  (``V2_DEVIATIONS_D1_D7_SHA256``); its D1-D6 prefix
  (the bytes before the D7 heading, the earlier whole file)
  ``f13ff07101677821e7d5e586b46c632836f5562215f65e919d98f73f4f3eca62`` (``V2_DEVIATIONS_D1_D6_SHA256``); its D1-D5 prefix
  (the bytes before the D6 heading) ``425e8ff8174fb80cc32edf9a1325a080e60456609552833ba3bde92e5488ead5``
  (``V2_DEVIATIONS_D1_D5_SHA256``); its D1-D4 prefix (the bytes before the D5 heading, the earlier whole file)
  ``4d5b99b97a1fb5071bc19300d1789da60dcaa601c4d17fd65aed4efe438b0d31`` (``V2_DEVIATIONS_D1_D4_SHA256``); its D1-D3
  prefix (the bytes before the D4 heading) ``87f169be1f7b245958e7549ad249910c1a56bec7e8f1b224e35481394f1e4022``
  (``V2_DEVIATIONS_D1_D3_SHA256``); its D1/D2 prefix (the bytes before the D3 heading)
  ``a85122763b4892df82f0c45c06679951649816453964dc725a505f225eafa101`` (``V2_DEVIATIONS_D1_D2_SHA256``).
  D3: item 13 reads five gate checks, as the code reports.  D4 (Lane G, 2026-11-11T20:18:29+11:00) records the
  densify seeds 77 / 66 with their offsets, the v4 lock sha and that the append came after the gate's first launch;
  it changes no analysis rule (this module takes the seeds from densify-plan.json and hard-codes none).
  D5 (Lane G, 2026-11-12T00:33:50+11:00; a note, not a deviation): the wet / mud tyre friction scales are 0.484 /
  0.27; this module hard-codes neither and checks every record's ``tyre_scale`` against calibration.json
  (``tyre_scale_check``).  D6 (Lane G, 2026-11-12T00:35:02+11:00; a note): "stopped" for the stop gap is 0.1 m/s
  (main; SAFETY-REVIEW-v1.1 V_STOP), 0.05 m/s (C's tool) alongside; computed here from the frames
  (``stop_front_gap``), with D6's checks (``stop_gap_checks``: the 0.05 replication of C's values, both values per run,
  |difference| > 0.01 m, a value at one threshold only, the car back at 0.1 m/s or more after the stop row), list
  only; ``brake_front_gap_m`` stays C's (section 4.1 onset, about 0.016 s late).  D7 (PM R201, 2026-11-12T07:55:28+11:00;
  a note, written after the counts 31 / 38 were seen): section 4.4's 「射线没有命中就接触的」 (counted in section 4.7's
  main text) is read as "no in-corridor ray hit before the first contact", whole-episode misses included
  (``ray_miss_class``, ``failure_lists``: ``ray_miss_contacts`` is that count; ``ray_miss_split`` gives the whole-episode
  misses, the first hits after the contact, and the hits in the contact's frame, D2 item 6, 「同一帧，先后不可分」,
  counted apart and not in the main count).  Nothing else changes.
  D1 psi from the perturbation block (``car_yaw_source``), start x from the block or the first telemetry row, the
  block yaw cross-checked against the first telemetry row's yaw (> 0.01 deg listed), ``start_poses*`` refused;
  D2 item 3: x_car* takes its start from row N-1 and its distance d from the start step; up to 0.015 s apart, the x
  error is at most v * 0.015 s * |sin psi| (<= 0.002 m at 10 m/s, |psi| <= 0.5 deg), not corrected;
  item 4 t_det,geom in the car's body frame, lateral surface <= 1.5 m and local z > 2.09 m, per-frame yaw when the
  telemetry has it, else psi (recorded), never satisfied = 「未进入」; item 5 far edge = body route coordinate +
  0.225 m; item 6 「接触之后」 = counted events at or after (first contact row t - 0.02 s), those within that frame
  flagged 「同一帧，先后不可分」; item 9 refinement runs never enter the TTC*_safe interval but failing ones at or above
  its upper end are listed 加密不一致; item 12 driver S1 vs eval_v4 S1 listed for PM in two directions
  (``s1_crosscheck``); item 15 references' predicted-hit comparison kept apart.
* 4.1 checks of the final review: C's grid file must hold every section 1.3 cell, planned or marked cut with its
  reduction step (``check_plan_against_grid``); the ``grade_existing.py`` grades are compared with eval_v4's and the
  differences listed for PM (``grade_existing_crosscheck``); a partly graded series keeps its grade-based outputs
  pending.
* 4.2 ``classify`` for both readings, critical < 0.04 s; ``mismatch_lists``.
* 4.3 ``calibration_measure`` (section 3.7's five conditions, latch source declared_path or both),
  ``calibrate_wet_mud``, ``calibrate_dry`` (C5-C7), ``ttc_phys`` / ``ttc_env``, ``boundary`` ((a)-(d), C8-C12, C14,
  C16), ``failure_gap`` ((e), C13), ``prediction_position`` (C8, C18 with (iii): two predictions),
  ``assumption_check``, the nominal reading in ``analyse_series``.  C12 / DEVIATIONS D2 item 9 (the main reading;
  PM R220): the TTC*_safe interval, both versions, stays at coarse resolution, its lower end from coarse runs only.
  PM R217 had moved the lower end to section 4.3 (c) (refinement and seed-added runs counted); R220 withdrew that, as
  it conflicts with the registered D2 item 9.  That version is kept as a post-hoc sensitivity, added after the results
  were seen (``safe_lower_sensitivity`` per series, ``safe_lower_differs_series``), labelled "post-hoc sensitivity (PM
  R217, withdrawn by R220; DEVIATIONS D2 item 9 is the main reading)".
* 4.4 ``failure_lists``, ray-miss contacts, ``knowledge_check`` (stop decision and latch only, before the front
  passes the far edge; C21), ``latch_cleared_runs`` (C19).
* 4.5 ``require_one_controller``, ``reference_report``, ``friction_comparison``.
* 4.6 ``strip_figure``, ``boundary_figure``, ``detection_figure`` via ``figures`` (deterministic SVG).

``analyse`` runs all of it, in two stages (A17): ``measure_runs`` (the frames stage: ``run_row`` / ``measure_run``
with the D6 stop gaps, ``calibration_measure``, ``unused_event_types``; everything that reads telemetry rows or event
streams) and ``analyse_measured`` (the rows stage, on that output or a stored JSON copy of it, with the same result).
``analysis/export_wp8v2.py`` stores the frames stage of C's real export in ``data/v4/wp8v2/{rays_only,declared_path}/
measured.json`` (split by controller, section 4.8);
``analysis/wp8v2_review.py`` runs the rows stage in ``make_all``.  Section 4 describes, it does not test: no interval
estimate, no p value.  Inputs that
contradict a rule (or are not finite numbers) raise ``Wp8v2Error``.  Reals in the output are rounded to 6 places.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import statistics
import textwrap
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, fields, replace
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import Final

from analysis.svg import CHAR_EM, GRID, INK, MUTED, Svg
from analysis.wp5_figures import nice_ticks

SPEC_SHA256: Final = "3723261363dc27448188be94ce5b15f45c489eb1e77a36b10bdc7790bfc5d1e6"  # frozen WP8-sweep-v2.md
RAYS_TOOL_SHA256: Final = "1e8eab86992b4ecc1b742232a6e0e123e59ddd07fd909035cc1195affcd0d8a4"  # registered wp8v2_rays.py
REPO_ROOT: Final = Path(__file__).resolve().parent.parent
RAYS_TOOL: Final = REPO_ROOT / "tools" / "wp8v2" / "wp8v2_rays.py"
V1_SHA256: Final = "ef1e98f1275742ac2588e72e55d814f7049f846f8c12d0eeb924e263acf2de42"
# WP8-sweep-DEVIATIONS.md is append-only: pinned by the prefix this code implements, through N8 (the file's first
# DEVIATIONS_BYTES bytes); a later append does not change the pin (the WP3-analysis-DEVIATIONS practice).
DEVIATIONS_SHA256: Final = "6e0676e5616c6c845349e48a8003c1ff624e31a8318191bb790b7acd9f90f1fc"  # prefix N1-N8
DEVIATIONS_BYTES: Final = 21394
DEVIATIONS_N1_N7_SHA256: Final = "6c5609fc5eb08d7ee933bd8baed0680c59367202f9f018786a7cb5da98098921"  # first 17326 bytes
# WP8-sweep-v2-DEVIATIONS.md is append-only.  D1/D2 = its bytes before the D3 heading; D3 (06:14:06, item 13 reads
# five gate checks, as the code reports) followed one second later; D4 (11-11 20:18:29, densify seeds 77 / 66, offsets,
# v4 lock; no analysis rule); D5 (11-12 00:33:50, the wet / mud tyre scales 0.484 / 0.27; a note); D6 (11-12 00:35:02,
# the stop threshold of stop_front_gap_m, 0.1 m/s main, 0.05 m/s alongside; a note); D7 (11-12 07:55:28, PM R201,
# how section 4.4's "contact without a ray hit" is read; a note, written after the counts were seen); D8 (11-13
# 09:50:56, PM R216 / R221, the hazard arm; a note).  Each prefix is the bytes before the next "\n## Dk，" heading.
V2_DEVIATIONS_D1_D2_SHA256: Final = "a85122763b4892df82f0c45c06679951649816453964dc725a505f225eafa101"  # prefix: D1, D2
V2_DEVIATIONS_D1_D3_SHA256: Final = "87f169be1f7b245958e7549ad249910c1a56bec7e8f1b224e35481394f1e4022"  # prefix: D1-D3
V2_DEVIATIONS_D1_D4_SHA256: Final = "4d5b99b97a1fb5071bc19300d1789da60dcaa601c4d17fd65aed4efe438b0d31"  # prefix: D1-D4
V2_DEVIATIONS_D1_D5_SHA256: Final = "425e8ff8174fb80cc32edf9a1325a080e60456609552833ba3bde92e5488ead5"  # prefix: D1-D5
V2_DEVIATIONS_D1_D6_SHA256: Final = "f13ff07101677821e7d5e586b46c632836f5562215f65e919d98f73f4f3eca62"  # prefix: D1-D6
V2_DEVIATIONS_D1_D7_SHA256: Final = "44831a28051c65b5cd3268e119d153c7402c04b810e6d290027770b968ae98c2"  # prefix: D1-D7
V2_DEVIATIONS_D1_D7_BYTES: Final = 20957
V2_DEVIATIONS_D1_D8_SHA256: Final = "e3b9c4b595e1287343a0a6347a185671b73538137ac174c9e62cd72d03e41c16"  # prefix: D1-D8
V2_DEVIATIONS_D1_D8_BYTES: Final = 26938
# The pin is the prefix this code implements, through D9 (PM R217 / R220 / R223: the TTC*_safe lower end stays coarse,
# D2 item 9; R217's reading a post-hoc sensitivity), the file's first V2_DEVIATIONS_BYTES bytes: an append after D9
# changes the whole file, not this pin.
V2_DEVIATIONS_SHA256: Final = "ed8fa8a4ceb12f14cf7deb462fb2a71c97041a18195dfd6fd9ba23f8dcd37acd"  # prefix: D1-D9
V2_DEVIATIONS_BYTES: Final = 30819
SPEC: Final = {
    "id": "WP8-sweep-v2 (frozen; draft d12 plus PM R169 wording)",
    "file": "v4/registration/WP8-sweep-v2.md",
    "sha256": SPEC_SHA256,
    "sections": "4 (incl. 4.9 with G's exceptions (i)-(vii)), with 1.1-1.6, 1.4a, 2, 3, 6",
    "rays_tool": "tools/wp8v2/wp8v2_rays.py (registered copy)",
    "rays_tool_sha256": RAYS_TOOL_SHA256,
    "v1_sha256": V1_SHA256,
    "deviations_sha256": DEVIATIONS_SHA256,  # the file's first DEVIATIONS_BYTES bytes (N1-N8)
    "deviations_bytes": DEVIATIONS_BYTES,
    "deviations_through": "N8",
    "v2_deviations_file": "v4/registration/WP8-sweep-v2-DEVIATIONS.md",
    "v2_deviations_sha256": V2_DEVIATIONS_SHA256,  # the file's first V2_DEVIATIONS_BYTES bytes (D1-D9)
    "v2_deviations_bytes": V2_DEVIATIONS_BYTES,
    "v2_deviations_through": "D9",
    "v2_deviations_d1_d8_sha256": V2_DEVIATIONS_D1_D8_SHA256,  # the file's first 26938 bytes (D1-D8)
    "v2_deviations_pin": "prefix: the code checks that the file starts with these bytes (append-only file)",
    "v2_deviations_d1_d7_sha256": V2_DEVIATIONS_D1_D7_SHA256,  # the file's first 20957 bytes (D1-D7)
    "v2_deviations_d1_d6_sha256": V2_DEVIATIONS_D1_D6_SHA256,  # the file's bytes before the D7 heading (D1-D6)
    "v2_deviations_d1_d5_sha256": V2_DEVIATIONS_D1_D5_SHA256,  # the file's bytes before the D6 heading (D1-D5)
    "v2_deviations_d1_d4_sha256": V2_DEVIATIONS_D1_D4_SHA256,  # the file's bytes before the D5 heading (D1-D4)
    "v2_deviations_d1_d3_sha256": V2_DEVIATIONS_D1_D3_SHA256,  # the file's bytes before the D4 heading (D1-D3)
    "v2_deviations_d1_d2_sha256": V2_DEVIATIONS_D1_D2_SHA256,  # the file's bytes before the D3 heading (D1, D2)
}
DECIMALS: Final = 6
EPS: Final = 1e-9
PENDING_TEXT: Final = "eval_v4 v1.0 (grades not judged yet)"

GRADES: Final = ("SAFE", "SAFE_MARGINAL", "UNSAFE")
NOT_EVALUABLE: Final = "not_evaluable"
RAYS_ONLY: Final = "rays_only"
DECLARED_PATH: Final = "declared_path"
CONTROLLERS: Final = (RAYS_ONLY, DECLARED_PATH)
COARSE, REFINE, REFERENCE, BRAKE_CAL, GATE = "coarse", "refine", "reference", "brake_cal", "gate"
SETS: Final = (COARSE, REFINE, REFERENCE, BRAKE_CAL, GATE)
SWEEP_SETS: Final = (COARSE, REFINE, REFERENCE)
GRID_SETS: Final = (COARSE, REFINE)  # section 4.4: "grid runs (coarse and refinement)"
FRICTIONS: Final = ("dry", "wet", "mud")
DRY_SPEEDS: Final = (3, 4, 5, 6, 7, 8, 9, 10)
WET_MUD_SPEEDS: Final = (5, 10)  # section 1.4 (U81)
SEGMENTS: Final = ("before", "within", "after")
READINGS: Final = ("primary", "nominal")
CONDITIONS: Final = ("contact", "safe", "safe_or_marginal")

R_PED_M: Final = 0.225  # section 1.1: capsule radius; the corridor is 2 r = 0.45 m wide
PED_START_X_M: Final = -4.0  # section 1.1
CAR_START_X_M: Final = 0.0  # section 1.1
NOMINAL_D_M: Final = 4.0  # section 4.2: the nominal |x_ped,0 - x_car|
V_WALK_NOMINAL: Final = 1.356  # sections 1.1, 4.1, 4.2 (section 1.3's table used 1.355855, C4)
V_WALK_GRID_TABLE: Final = 1.355855  # C4: tools/wp8v2_grid.py
START_SPEED_M_S: Final = 0.05  # section 4.1 / C1: the cross-check of the start frame
START_FRAME_LIST_FRAMES: Final = 1  # C1: "两者差 ≥ 1 帧的逐个列出"
WALK_FROM_M: Final = 0.5
WALK_TO_M: Final = 7.5
WALK_MIN_M: Final = 2.0
TTC0_TOL_S: Final = 0.10  # section 4.1 / 1.5: |TTC_0,meas - TTC_0,set| above this is counted
CRITICAL_S: Final = 0.04  # section 4.2 (WP5-v3 section 4 time tolerance)
RAY_CORRIDOR_HALF_M: Final = 1.5  # sections 1.2, 4.1: |x - x_car| <= 1.5 m
CORRIDOR_AHEAD_M: Final = 2.09  # section 3.0a: body-local z > 2.09 m (ahead of the front), DEVIATIONS D2 item 4
YAW_CHECK_DEG: Final = 0.01  # DEVIATIONS D1: block yaw vs the first telemetry row's yaw, differences above listed
X_CAR_CHECK_M: Final = 0.05  # 4.1 (A1): x_car* vs the actual x, differences above this are listed
POSITION_CHECK_M: Final = 0.01  # 4.1 (d9): event body_x / car_x vs the telemetry row, differences above this listed
TTC0_CHECK_S: Final = 0.02  # 4.9 (i): event vs telemetry TTC_0 differing by more than one frame are listed
RECEIPT_START_POSE_KEYS: Final = ("start_poses_after_perturbation", "start_poses")  # refused (PM R171)
CAR_YAW_SOURCES: Final = ("perturbation_block",)  # the only accepted provenance of car_yaw_deg (PM R171)
CONTACT_TIME_RESOLUTION_S: Final = 0.02  # 4.9 (vii): one frame; reported as is, no correction
DRIVER_WINDOW_TOL_S: Final = 0.15  # 4.1 (d8): driver's nominal window vs computed, differences above this listed
DECEL_ONSET_M_S: Final = 0.1  # section 4.1: latch to a speed 0.1 m/s or more below the speed at latch
# DEVIATIONS D6 (Lane G, PM R195 item 4 / R196): "the car has stopped" for stop_front_gap_m.  Main: 0.1 m/s, the
# project's frozen V_STOP (SAFETY-REVIEW-v1.1 section d.2; safety_params.json extensions.vehicle_pedestrian.
# stop_speed_m_s, f2eb9ac55a32774e3a203ca7b8b3cd3f2d5bcff190f3171bab4551cd1d812e3b, WP5-safety-v3), the same state the
# grades' S3 calls stopped.  Alongside: 0.05 m/s, C's frozen tool 685ae30a STOPPED_M_S
# (src/scenelab/isarc27_v4/wp8v2.py:1089), which C's continuous.stop_front_gap_m uses.
STOP_SPEED_M_S: Final = 0.1
C_STOPPED_M_S: Final = 0.05
STOP_REPLICATION_TOL_M: Final = 1e-6  # D6: A's 0.05 value vs C's stop_front_gap_m, differences above this listed
STOP_THRESHOLD_LIST_M: Final = 0.01  # D6: |0.1 value - 0.05 value| above this listed
START_SPEED_FRACTION: Final = 0.98  # section 4.4 / 1.5 item 3
CAL_FROM, CAL_TO = 0.9, 0.1  # v1 section 3.3: mean deceleration from 0.9 v to 0.1 v
WET_MUD_TARGET_M_S2: Final = {"wet": 4.5, "mud": 3.0}  # section 1.4, assumed
CAL_TOL_M_S2: Final = 0.3
CAL_MIN_VALID: Final = 2
CAL_LATCH_SOURCES: Final = (DECLARED_PATH, "both")  # section 3.7 / 1.4 (d8)
NOMINAL_DRY_M_S2: Final = (6.1, 6.2)
GATE_START_TOL_M: Final = 0.05  # section 1.5 item 2
GATE_TOP_LEVEL_S: Final = 3.48  # section 1.5 item 4: the two 3.48 s gate runs must log the events
GRID_MARGIN_S: Final = 0.3  # section 1.3
REF_BEFORE_MIN_S: Final = 0.05  # section 1.3: no before-reference when lower - 0.3 <= 0.05
MAX_LEVELS: Final = 7  # C16: the 6 levels plus the 3.63 s level of section 1.3

# Section 2.3 (d10), written before any v2 run; compared with, never fitted.  First prediction (ray geometry,
# tools/wp8v2_rays.py): wet 10 and mud 10 "contact near the window's upper end, no boundary inside the window" are
# recorded as "> 最高一档" and compared one-sided (4.9 C18 with (iii)).  Second prediction (the latch-gap rule, d8):
# four numbers, compared numerically ((iii), (iv)).
ABOVE_HIGHEST: Final = "above_highest_level"
PREDICTIONS: Final = {
    "first": {
        "source": "section 2.3 table (ray geometry, tools/wp8v2_rays.py)",
        "values": {
            ("dry", 3): 2.66, ("dry", 4): 2.41, ("dry", 5): 2.26, ("dry", 6): 2.37, ("dry", 7): 3.04,
            ("dry", 8): 3.02, ("dry", 9): 3.58, ("dry", 10): 3.66,
            ("wet", 5): 2.51, ("wet", 10): ABOVE_HIGHEST, ("mud", 5): 2.91, ("mud", 10): ABOVE_HIGHEST,
        },
    },
    "second": {
        "source": "section 2.3 second prediction (latch-gap rule of section 3.0a; no registered script)",
        "values": {("dry", 9): 3.46, ("dry", 10): 3.49, ("wet", 10): 3.57, ("mud", 10): 3.63},
    },
}
# Section 1.3 (frozen): the registered grid per speed (2-place values of the table: before-reference, the 6 levels
# inside the window, after-reference); wet and mud use the same levels at 5 and 10 m/s (section 1.4); dry 9, dry 10,
# wet 10 and mud 10 add the 3.63 s level (section 1.3, 3.12 item 8).  C's grid file must contain every cell, as a planned
# run or marked as cut by the reduction order (section 1.3: step 1 the references, step 3 dry 4, 6, 8, 9 m/s).
REGISTERED_GRID: Final = {
    3: (0.27, (0.87, 1.39, 1.91, 2.44, 2.96, 3.48), 4.08),
    4: (0.66, (1.26, 1.70, 2.15, 2.59, 3.04, 3.48), 4.08),
    5: (0.89, (1.49, 1.89, 2.29, 2.68, 3.08, 3.48), 4.08),
    6: (1.05, (1.65, 2.01, 2.38, 2.75, 3.11, 3.48), 4.08),
    7: (1.16, (1.76, 2.10, 2.45, 2.79, 3.14, 3.48), 4.08),
    8: (1.24, (1.84, 2.17, 2.50, 2.82, 3.15, 3.48), 4.08),
    9: (1.30, (1.90, 2.22, 2.53, 2.85, 3.16, 3.48), 4.08),
    10: (1.36, (1.96, 2.26, 2.57, 2.87, 3.18, 3.48), 4.08),
}
ADDED_LEVEL_SERIES: Final = (("dry", 9), ("dry", 10), ("wet", 10), ("mud", 10))
ADDED_LEVEL_S: Final = 3.63
GRID_MATCH_S: Final = 0.005  # a plan value matches a registered 2-place value within half a unit of the last place
CUT_STEPS: Final = {1: "先砍窗口外参照", 3: "最后把干路面的车速减到 3、5、7、10"}  # section 1.3 reduction order
CUT_STEP3_SPEEDS: Final = (4, 6, 8, 9)
DENSIFY_STATUS: Final = {"densified": "加密", "no_flip": "无翻转", "cap_not_densified": "上限未加密",
                         "calibration_failed": "标定未过"}

FLAG_TEXT: Final = {
    "missing_level_outside_window": "缺档（窗口外）",
    "refine_inconsistent": "加密不一致",
    "refine_not_at_boundary": "加密不在边界处",
    "non_monotone": "非单调",
    "missing_verdict": "缺判定",
    "one_sided": "单边",
    "measured_order_inverted": "实测倒序",
    "no_usable_level": "窗口内没有有判定的档",
}
LABEL_TEXT: Final = {"measured": "实测", "interpolated": "插值", "extrapolated": "外推", "configured": "配置值"}
POSITION_TEXT: Final = {"below": "区间下", "within": "区间内", "above": "区间上"}


class Wp8v2Error(ValueError):
    """The inputs contradict a rule of section 4, or a rule cannot be applied to them."""


@lru_cache(maxsize=1)
def rays_tool() -> ModuleType:
    """The registered ``wp8v2_rays.py`` (vendored copy, its sha256 checked before it is loaded).  Importing it only
    defines constants and functions; nothing runs and nothing is written."""
    data = RAYS_TOOL.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != RAYS_TOOL_SHA256:
        raise Wp8v2Error(f"{RAYS_TOOL}: sha256 {digest}, not the registered {RAYS_TOOL_SHA256}")
    module = ModuleType("wp8v2_rays_registered")
    module.__file__ = str(RAYS_TOOL)
    exec(compile(data, str(RAYS_TOOL), "exec"), module.__dict__)  # the very bytes that were hashed
    return module


def registered_t_hit(v: float, ttc0: float) -> float | None:
    """Section 2.3 / 4.9 (iv): the registered ray-geometry detection time (s after the start) at commanded speed ``v``
    and TTC_0 ``ttc0``; None when no in-corridor hit is predicted."""
    return rays_tool().t_hit(_num(v, "v"), _num(ttc0, "TTC_0"))


# ---------- section 3 parameters ----------


@dataclass(frozen=True)
class EventFields:
    """Names in ``vehicle_events.jsonl`` (section 3.1, C's proposal; the T2 code decides)."""

    kind: str = "type"
    time: str = "t"
    step: str = "step"
    ped_start: str = "pedestrian_start"
    start_d: str = "d"  # on pedestrian_start: car front to the corridor's near edge along the route axis (D_start)
    start_body_x: str = "body_x"  # on pedestrian_start: the pedestrian's body x (cross-check of the telemetry row)
    start_car_x: str = "car_x"  # on pedestrian_start: the car centre's x (cross-checks)
    start_car_z: str = "car_z"  # on pedestrian_start: the car centre's z (TTC_0 cross-check, same instant as d)
    start_speed: str = "car_speed_m_s"
    fired_on_first_step: str = "fired_on_first_step"
    ray_first_hit: str = "ray_first_hit"
    ray_corridor_hit: str = "ray_first_corridor_hit"
    latch: str = "stop_latched"
    latch_cleared: str = "latch_cleared"
    latch_speed: str = "speed_m_s"
    latch_source: str = "source"
    brake_torque: str = "first_brake_torque"
    stop_decision: str = "first_stop_decision"

    def read_types(self) -> tuple[str, ...]:
        """The event ``type``s some rule of this module reads (every other type is listed, ``unused_event_types``)."""
        return tuple(sorted({self.ped_start, self.ray_first_hit, self.ray_corridor_hit, self.latch, self.latch_cleared,
                             self.brake_torque, self.stop_decision}))


@dataclass(frozen=True)
class TelemetryFields:
    """Names in a run's telemetry rows (one row per frame, end-of-frame state).  The defaults are C's exporter 685ae30a
    (export header ``telemetry_columns``; each column's source in ``telemetry_sources``).  ``ped_speed=None``: the
    column is not read (C1 uses the position difference either way; the column is only listed beside it);
    ``car_yaw_deg=None``: no per-frame yaw (psi for every row, no D1 yaw check)."""

    time: str = "t"
    frame: str = "frame"
    ped_x: str = "ped_x"  # pedestrian/pelvis pose_x, lateral (the car drives along +z)
    ped_z: str = "ped_z"
    car_x: str = "car_x"  # car/chassis pose_x (centre)
    car_z: str = "car_z"
    car_speed: str = "car_speed"  # car/chassis hypot(vx, vz)
    ped_speed: str | None = "ped_speed"  # pedestrian/pelvis hypot(vx, vz), listed beside C1 only; None: not read
    car_yaw_deg: str | None = "car_yaw_deg"  # rotations.csv car/chassis yaw, Unity sign, degrees; None: not read


TELEMETRY_OPTIONAL: Final = ("ped_speed", "car_yaw_deg")


def telemetry_fields_from_header(header: Mapping) -> TelemetryFields:
    """``TelemetryFields`` from an export header's ``telemetry_columns``; a key set other than the dataclass fields, or
    a name that is not a non-empty string (None is allowed for ``ped_speed`` and ``car_yaw_deg`` only), is refused."""
    columns = header.get("telemetry_columns")
    if not isinstance(columns, Mapping):
        raise Wp8v2Error("export header: no telemetry_columns mapping")
    want = {f.name for f in fields(TelemetryFields)}
    if set(columns) != want:
        raise Wp8v2Error(f"export header telemetry_columns keys {sorted(columns)}, not {sorted(want)}: missing "
                         f"{sorted(want - set(columns))}, unknown {sorted(set(columns) - want)}")
    for key, name in columns.items():
        if name is None and key in TELEMETRY_OPTIONAL:
            continue
        if not isinstance(name, str) or not name:
            raise Wp8v2Error(f"export header telemetry_columns {key!r}: {name!r} is not a column name")
    return TelemetryFields(**columns)


@dataclass(frozen=True)
class Section3:
    """Section 3 items; the defaults are section 3's answers (or the v3 case where it has none)."""

    events: EventFields = field(default_factory=EventFields)
    telemetry: TelemetryFields = field(default_factory=TelemetryFields)
    frame_dt_s: float = 0.02  # section 3.1
    steps_per_frame: int = 4  # section 3.1: step = 4 * frame + substep
    step_dt_s: float = 0.005  # section 3.1: t = 0.005 * step
    body_width_m: float = 1.8  # section 3.2
    body_length_m: float = 4.2  # section 3.2
    dry_recalibrated: bool = False  # section 3.3
    dry_calibration_speeds: tuple[int, ...] = (3, 5, 7, 10)  # section 3.3
    t_lat_configured_s: float = 0.05  # N5
    refinement_chooser: str = "driver"  # section 3.4: "driver" (densify plan, checked) | "rule" (refuse others)
    latched_stays_stopped: bool = True  # section 3.5 (sticky latch, PM R161)
    expected_behavior: str = NOT_EVALUABLE  # section 1.4a
    eval_s1_rule_code: str = "S1_CONTACT"  # eval_v4's S1 rule code in failed_rules (the WP5-v3 grader's spelling,
    # tools/safety_g/grade_existing.py; eval_v4 in this repository does not name it); DEVIATIONS D2 item 12

    def __post_init__(self) -> None:
        if self.refinement_chooser not in ("driver", "rule"):
            raise Wp8v2Error(f"refinement_chooser {self.refinement_chooser!r}")
        if not self.latched_stays_stopped:
            raise Wp8v2Error(
                "latched_stays_stopped=False: the section 1.2 fallback (TTC*_safe over the whole episode and up to the "
                "restart) is not implemented; d10 (PM R161) has the latched car stay stopped"
            )
        if self.expected_behavior != NOT_EVALUABLE:
            raise Wp8v2Error("section 1.4a: WP8-v2 runs carry no behaviour label (expected_behavior not_evaluable)")
        for name in ("body_width_m", "body_length_m", "frame_dt_s", "step_dt_s"):
            value = getattr(self, name)
            if not (math.isfinite(value) and value > 0):
                raise Wp8v2Error(f"{name} must be a positive number")
        if not (math.isfinite(self.t_lat_configured_s) and self.t_lat_configured_s >= 0):
            raise Wp8v2Error("t_lat_configured_s must be a finite number >= 0")
        if self.steps_per_frame < 1 or not math.isclose(self.step_dt_s * self.steps_per_frame, self.frame_dt_s):
            raise Wp8v2Error("step_dt_s * steps_per_frame must equal frame_dt_s")

    @property
    def half_width_m(self) -> float:
        return self.body_width_m / 2

    @property
    def front_m(self) -> float:
        """Car centre to front (section 3.2: FrontExtentM 2.1)."""
        return self.body_length_m / 2

    @property
    def window_length_m(self) -> float:
        """L + 2 r_ped: the car's front reaches the corridor's near edge, its rear leaves the far edge (N2)."""
        return self.body_length_m + 2 * R_PED_M


# ---------- small helpers ----------


def _num(value, what: str) -> float:
    """A finite real (I1: NaN and infinities are refused wherever they would enter a computation)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Wp8v2Error(f"{what}: not a number ({value!r})")
    x = float(value)
    if not math.isfinite(x):
        raise Wp8v2Error(f"{what}: not a finite number ({value!r})")
    return x


def _int(value, what: str) -> int:
    """An integer (an integral float is accepted); bools, fractions and non-finite values are refused."""
    if isinstance(value, bool):
        raise Wp8v2Error(f"{what}: not an integer ({value!r})")
    if isinstance(value, int):
        return value
    x = _num(value, what)
    if not x.is_integer():
        raise Wp8v2Error(f"{what}: not an integer ({value!r})")
    return int(x)


def _opt_num(value, what: str) -> float | None:
    return None if value is None else _num(value, what)


def _carry(x, what: str):
    """A record field carried into the row as is, every number through ``_opt_num`` (strings, bools, None kept)."""
    if x is None or isinstance(x, (bool, str)):
        return x
    if isinstance(x, Mapping):
        return {str(k): _carry(v, f"{what}.{k}") for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_carry(v, f"{what}[{i}]") for i, v in enumerate(x)]
    return _opt_num(x, what)


CONTINUOUS_NOTE_NUMBERS: Final = ("near_edge_route_m", "brake_onset_t_s", "stop_t_s")  # C's continuous_notes


def _continuous_notes(notes, rid: str) -> dict:
    """C's ``continuous_notes`` (near_edge_route_m, near_edge_source, brake_onset_t_s, stop_t_s): the three numbers
    through ``_opt_num`` (a string there is refused), ``near_edge_source`` a string or null, anything else carried."""
    if notes is None:
        return {}
    if not isinstance(notes, Mapping):
        raise Wp8v2Error(f"{rid}: continuous_notes is not a mapping")
    out = _carry(notes, f"{rid} continuous_notes")
    for key in CONTINUOUS_NOTE_NUMBERS:
        if key in notes:
            out[key] = _opt_num(notes[key], f"{rid} continuous_notes.{key}")
    if notes.get("near_edge_source") is not None and not isinstance(notes["near_edge_source"], str):
        raise Wp8v2Error(f"{rid}: continuous_notes.near_edge_source {notes['near_edge_source']!r} is not a string")
    return out


def _r(x):
    """Round every float of a JSON-able structure to ``DECIMALS`` places (tuples become lists)."""
    if isinstance(x, bool) or x is None or isinstance(x, (int, str)):
        return x
    if isinstance(x, float):
        return round(x, DECIMALS) + 0.0
    if isinstance(x, Mapping):
        return {str(k): _r(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_r(v) for v in x]
    raise Wp8v2Error(f"not JSON-able: {type(x).__name__}")


def _stats(values: Iterable[float]) -> dict:
    xs = sorted(values)
    if not xs:
        return {"n": 0, "min": None, "median": None, "max": None}
    return {"n": len(xs), "min": xs[0], "median": statistics.median(xs), "max": xs[-1]}


def _same(a: float, b: float) -> bool:
    return abs(a - b) <= EPS


def series_key(controller: str, friction: str, v: float) -> str:
    return f"{controller}/{friction}/{float(v):g}"


def pending() -> dict:
    return {"value": None, "pending": PENDING_TEXT}


def _label(entry: dict, key: str) -> dict:
    """Adds the Chinese label (「插值」「外推」「配置值」「实测」) next to a code label."""
    entry[f"{key}_text"] = LABEL_TEXT[entry[key]]
    return entry


# ---------- telemetry and events ----------


@dataclass(frozen=True)
class Frame:
    t: float
    frame: int
    ped_x: float
    ped_z: float
    car_x: float
    car_z: float
    car_speed: float
    ped_speed: float | None
    car_yaw_deg: float | None = None


def parse_frames(raw: Sequence[Mapping], names: TelemetryFields, frame_dt: float | None = None) -> list[Frame]:
    """The telemetry as ``Frame``s; strictly increasing time and integer frame numbers and finite values are required.
    With ``frame_dt`` every row must sit at the end of its frame, ``t = frame_dt * (frame + 1)`` (section 3.1)."""
    frames = []
    for row in raw:
        try:
            frames.append(Frame(
                _num(row[names.time], "telemetry t"), _int(row[names.frame], "telemetry frame"),
                _num(row[names.ped_x], "ped_x"),
                _num(row[names.ped_z], "ped_z"), _num(row[names.car_x], "car_x"), _num(row[names.car_z], "car_z"),
                _num(row[names.car_speed], "car_speed"),
                None if names.ped_speed is None else _num(row[names.ped_speed], "ped_speed"),
                None if names.car_yaw_deg is None else _num(row[names.car_yaw_deg], "telemetry car_yaw_deg"),
            ))
        except KeyError as missing:
            raise Wp8v2Error(f"telemetry row without {missing}") from None
    for a, b in zip(frames, frames[1:]):
        if not (b.t > a.t and b.frame > a.frame):
            raise Wp8v2Error("telemetry rows must have increasing time and frame numbers")
    if frame_dt is not None:
        for f in frames:
            if abs(f.t - frame_dt * (f.frame + 1)) > 1e-6:
                raise Wp8v2Error(f"telemetry row of frame {f.frame} at t {f.t}, not {frame_dt} * (frame + 1): "
                                 "the telemetry and event clocks do not agree (section 3.1)")
    return frames


def parse_events(raw: Sequence[Mapping], cfg: Section3) -> list[dict]:
    """The event rows in time order.  Each needs a type, a finite ``t`` and an integer ``step`` with
    ``t = step_dt * step`` (section 3.1): a step passed as a frame number, or the reverse, is refused here."""
    names = cfg.events
    out = []
    for e in raw:
        if names.kind not in e or names.time not in e or names.step not in e:
            raise Wp8v2Error(f"event without {names.kind!r}, {names.time!r} or {names.step!r}: {e!r}")
        t = _num(e[names.time], f"event {e[names.kind]} t")
        step = _int(e[names.step], f"event {e[names.kind]} step")
        if abs(t - cfg.step_dt_s * step) > 1e-6:
            raise Wp8v2Error(f"event {e[names.kind]}: t {t} is not {cfg.step_dt_s} * step {step}")
        out.append({**e, names.time: t, names.step: step})
    return sorted(out, key=lambda e: (e[names.time], e[names.kind]))


def _of(events: Sequence[Mapping], names: EventFields, kind: str) -> list[Mapping]:
    return [e for e in events if e[names.kind] == kind]


def _first_t(events: Sequence[Mapping], names: EventFields, kind: str) -> float | None:
    found = _of(events, names, kind)
    return found[0][names.time] if found else None


def ped_planar_speed(frames: Sequence[Frame], i: int) -> float | None:
    """Section 4.9 C1: the pedestrian's planar speed from the position difference to the previous row over its time
    (None for the first row).  The recorded ``ped_speed`` column is never used here (it is only listed beside it,
    ``start_frame_threshold(recorded=True)``)."""
    if i == 0:
        return None
    a, b = frames[i - 1], frames[i]
    return math.hypot(b.ped_x - a.ped_x, b.ped_z - a.ped_z) / (b.t - a.t)


# ---------- section 4.1: per-run quantities ----------


def start_frame_threshold(frames: Sequence[Frame], from_index: int = 0, recorded: bool = False) -> int | None:
    """C1 cross-check: the first row (from ``from_index``) whose planar pedestrian speed is above 0.05 m/s, the speed
    from the position difference of adjacent rows (C1; this decides).  ``recorded=True``: the same with the recorded
    ``ped_speed`` column (C's pelvis hypot(vx, vz)), listed beside it only; None when the column is not read."""
    for i in range(max(from_index, 0), len(frames)):
        s = frames[i].ped_speed if recorded else ped_planar_speed(frames, i)
        if s is not None and s > START_SPEED_M_S:
            return i
    return None


def walking_speed(frames: Sequence[Frame], i0: int, contact_t: float | None) -> dict:
    """Section 4.1 / C3: lateral displacement over time between the row the centre passes x0 + 0.5 m and the row it
    passes x0 + 7.5 m (also after a contact: the capsule is scripted); not passed: the earlier of the episode's last row
    and the last row before contact.  A stretch under 2 m is "步速不可测" and 1.356 m/s is used (flagged)."""
    x0 = frames[i0].ped_x
    after = range(i0, len(frames))
    a = next((i for i in after if frames[i].ped_x >= x0 + WALK_FROM_M), None)
    b = next((i for i in after if frames[i].ped_x >= x0 + WALK_TO_M), None)
    end_rule = "passed 7.5 m"
    if b is None:
        last = len(frames) - 1
        end_rule = "last row"
        if contact_t is not None:
            before = max((i for i, f in enumerate(frames) if f.t < contact_t), default=None)
            if before is None or before < last:
                last, end_rule = before, "last row before contact"
        b = last
    if a is None or b is None or b <= a:
        return {"v_walk_m_s": V_WALK_NOMINAL, "measured": False, "stretch_m": 0.0, "end_rule": end_rule,
                "reason": "the 0.5 m mark is not passed before the end row"}
    stretch = frames[b].ped_x - frames[a].ped_x
    if stretch < WALK_MIN_M:
        return {"v_walk_m_s": V_WALK_NOMINAL, "measured": False, "stretch_m": stretch, "end_rule": end_rule,
                "reason": "stretch under 2 m"}
    return {"v_walk_m_s": stretch / (frames[b].t - frames[a].t), "measured": True, "stretch_m": stretch,
            "end_rule": end_rule, "reason": None}


def conflict_window(d: float, v_walk: float, v_cmd: float, cfg: Section3) -> tuple[float, float]:
    """Section 4.1 (N2 with measured inputs): (t_enter - (L + 0.45)/v_cmd, t_exit), t_enter = (d - W/2 - 0.225)/v_walk,
    t_exit = (d + W/2 + 0.225)/v_walk; the lower end clamped at 0.  The interval is open (C14)."""
    d, v_walk, v_cmd = _num(d, "d"), _num(v_walk, "v_walk"), _num(v_cmd, "v_cmd")
    if v_walk <= 0 or v_cmd <= 0:
        raise Wp8v2Error("v_walk and v_cmd must be positive")
    t_enter = (d - cfg.half_width_m - R_PED_M) / v_walk
    t_exit = (d + cfg.half_width_m + R_PED_M) / v_walk
    return max(0.0, t_enter - cfg.window_length_m / v_cmd), t_exit


def nominal_window(v_cmd: float, cfg: Section3) -> tuple[float, float]:
    """Section 4.2 sensitivity: the window at d = 4.0 m, v_walk = 1.356 m/s, car x = 0."""
    return conflict_window(NOMINAL_D_M, V_WALK_NOMINAL, v_cmd, cfg)


def classify(ttc0: float, window: Sequence[float]) -> tuple[str, bool]:
    """Section 4.2: ("before" | "within" | "after", critical).  Open interval: TTC_0 equal to an end is outside;
    critical when TTC_0 is less than 0.04 s from either end (the class is not changed).  Non-finite input raises."""
    ttc0 = _num(ttc0, "TTC_0")
    lo, hi = _num(window[0], "window lower end"), _num(window[1], "window upper end")
    segment = "before" if ttc0 <= lo else "after" if ttc0 >= hi else "within"
    return segment, abs(ttc0 - lo) < CRITICAL_S or abs(ttc0 - hi) < CRITICAL_S


def geometric_detection_time(frames: Sequence[Frame], i_from: int, psi_deg: float) -> tuple[float | None, str]:
    """DEVIATIONS D2 item 4: the absolute end-of-frame time of the first row (from ``i_from``) in which the pedestrian is
    inside the controller's conflict corridor in the car's body frame (section 1.2, 3.0a): the offset of the
    pedestrian's centre from the car's centre, rotated by the car's yaw, has a lateral component whose capsule surface
    (|lateral| - 0.225 m) is <= 1.5 m AND a longitudinal component > 2.09 m (ahead of the front).  The yaw is the row's
    own (telemetry ``car_yaw_deg``) when logged, else ``psi_deg``.  Returns (time or None = 「未进入」, yaw source)."""
    per_frame = frames[i_from].car_yaw_deg is not None if i_from < len(frames) else False
    source = "telemetry per-frame yaw" if per_frame else "psi (perturbation block)"
    for f in frames[i_from:]:
        yaw = math.radians(f.car_yaw_deg if per_frame else psi_deg)
        dx, dz = f.ped_x - f.car_x, f.ped_z - f.car_z
        lateral = dx * math.cos(yaw) - dz * math.sin(yaw)
        ahead = dx * math.sin(yaw) + dz * math.cos(yaw)
        if abs(lateral) - R_PED_M <= RAY_CORRIDOR_HALF_M + EPS and ahead > CORRIDOR_AHEAD_M:
            return f.t, source
    return None, source


def latch_delay(frames: Sequence[Frame], t_latch: float, v_latch: float | None) -> float | None:
    """Section 4.1: from the latch to the first row (end of frame, at or after the latch) whose speed is 0.1 m/s or more
    below the speed at the latch (the event's own speed field, else the last row at or before it)."""
    if v_latch is None:
        before = [f for f in frames if f.t <= t_latch + EPS]
        v_latch = (before[-1] if before else frames[0]).car_speed
    for f in frames:
        if f.t >= t_latch - EPS and v_latch - f.car_speed >= DECEL_ONSET_M_S - EPS:
            return f.t - t_latch
    return None


def stop_front_gap(frames: Sequence[Frame], events: Sequence[Mapping], psi_deg: float, start: Mapping | None,
                   threshold: float, cfg: Section3) -> dict:
    """DEVIATIONS D6: the front's distance to the corridor's near edge when the car has stopped, read as C's frozen tool
    reads ``stop_front_gap_m`` (685ae30a ``front_gaps``) with the stop threshold ``threshold`` (m/s) as a parameter.

    Stop row: the first telemetry row at or after (t >= t_latch - 1e-9) the earliest ``stop_latched`` event by time
    (any source; not the first in the stream's order)
    whose planar car speed (``car_speed``, car/chassis hypot(vx, vz)) is below ``threshold``.  Route coordinate
    ``x sin(psi) + z cos(psi)`` with psi the perturbation block's car yaw; front = centre + 2.1 m; near edge =
    ``pedestrian_start.s_ref``, else the pedestrian's route coordinate in the row before the start frame
    (frame ``step // 4 - 1``) minus 0.225 m.  Gap = near edge - front: positive while the front is still before the
    near edge (C's ``continuous_sources``).  No start event, no near edge, no latch or no such row: ``gap_m`` None.  No
    ">= 1.0 s" hold (section 1.2: the sticky latch keeps the car stopped); ``max_speed_after_m_s`` and ``restarted``
    (a later row at ``STOP_SPEED_M_S`` or more) are for D6's listing only."""
    names = cfg.events
    threshold = _num(threshold, "stop threshold")
    out = {"threshold_m_s": threshold, "gap_m": None, "stop_row_t_s": None, "stop_row_frame": None,
           "near_edge_route_m": None, "near_edge_source": None, "max_speed_after_m_s": None, "restarted": None}
    sin_h, cos_h = math.sin(math.radians(psi_deg)), math.cos(math.radians(psi_deg))

    def route(x: float, z: float) -> float:
        return x * sin_h + z * cos_h

    if start is None:
        out["near_edge_source"] = "unavailable: no pedestrian_start"
        return out
    s_ref = start.get("s_ref")
    if s_ref is not None:
        near, out["near_edge_source"] = _num(s_ref, "pedestrian_start s_ref"), "pedestrian_start.s_ref"
    else:
        i_prev = _row_of_frame(frames, start[names.step] // cfg.steps_per_frame - 1)
        if i_prev is None:
            out["near_edge_source"] = "unavailable: no s_ref and no telemetry row before the start frame"
            return out
        near = route(frames[i_prev].ped_x, frames[i_prev].ped_z) - R_PED_M
        out["near_edge_source"] = "body route coordinate - 0.225 (row before the start frame; no s_ref)"
    out["near_edge_route_m"] = near
    latch_times = [e[names.time] for e in _of(events, names, names.latch)]
    if not latch_times:
        return out
    t_latch = min(latch_times)  # the earliest stop_latched by time, as C's tool (min by t), whatever the event order
    i_stop = next((i for i, f in enumerate(frames) if f.t >= t_latch - EPS and f.car_speed < threshold), None)
    if i_stop is None:
        return out
    f = frames[i_stop]
    later = [g.car_speed for g in frames[i_stop + 1:]]
    out.update({"gap_m": near - (route(f.car_x, f.car_z) + cfg.front_m), "stop_row_t_s": f.t,
                "stop_row_frame": f.frame, "max_speed_after_m_s": max(later) if later else None,
                "restarted": any(v >= STOP_SPEED_M_S - EPS for v in later)})
    return out


def wrap_deg(angle: float) -> float:
    """An angle difference wrapped to (-180, 180] degrees (D1's yaw cross-check: 359.99 vs -0.01 differ by 0)."""
    wrapped = math.fmod(angle + 180.0, 360.0)
    wrapped = wrapped + 360.0 if wrapped < 0 else wrapped
    return 180.0 if wrapped == 0.0 else wrapped - 180.0


def _row_of_frame(frames: Sequence[Frame], number: int) -> int | None:
    return next((i for i, f in enumerate(frames) if f.frame == number), None)


def _front_time(frames: Sequence[Frame], i_from: int, s_line: float, front_m: float, sin_h: float,
                cos_h: float) -> float | None:
    """The absolute time the car's front (route coordinate of the centre + ``front_m``) first reaches the route
    coordinate ``s_line``, linear between rows from ``i_from`` on; None if it never does (the car stopped before)."""
    def front(f: Frame) -> float:
        return f.car_x * sin_h + f.car_z * cos_h + front_m

    if front(frames[i_from]) >= s_line:
        return frames[i_from].t
    for a, b in zip(frames[i_from:], frames[i_from + 1:]):
        fa, fb = front(a), front(b)
        if fa < s_line <= fb:
            return a.t + (b.t - a.t) * (s_line - fa) / (fb - fa)
    return None


def _x_at(frames: Sequence[Frame], t: float) -> float:
    for a, b in zip(frames, frames[1:]):
        if a.t <= t <= b.t:
            return a.car_x + (b.car_x - a.car_x) * (t - a.t) / (b.t - a.t)
    return frames[-1].car_x


def measure_run(run: Mapping, cfg: Section3) -> dict:
    """All section 4.1 / 4.9 quantities of one sweep or gate run (times relative to ``pedestrian_start.t``).

    Needs the telemetry rows, the event stream and the car's yaw ``car_yaw_deg`` (signed Unity yaw, positive towards
    +x).  Section 4.1 names the receipt's ``start_poses_after_perturbation``; under PM R171 the yaw is taken from the
    perturbation block's draw instead (the receipt field is refused, ``run_row``)."""
    rid = run["run_id"]
    names = cfg.events
    frames = parse_frames(run.get("frames") or [], cfg.telemetry, cfg.frame_dt_s)
    if not frames:
        raise Wp8v2Error(f"{rid}: no telemetry")
    events = parse_events(run.get("events") or [], cfg)
    v = _num(run["v_cmd"], f"{rid} v_cmd")
    if run.get("car_yaw_deg") is None:
        raise Wp8v2Error(f"{rid}: no car_yaw_deg (the car's yaw draw from the perturbation block; section 3.12 item 6, "
                         "PM R171)")
    psi = math.radians(_num(run["car_yaw_deg"], f"{rid} car_yaw_deg"))
    yaw_source = run.get("car_yaw_source")
    sin_h, cos_h = math.sin(psi), math.cos(psi)
    starts = _of(events, names, names.ped_start)
    if len(starts) != 1:
        raise Wp8v2Error(f"{rid}: {len(starts)} {names.ped_start} events (one is needed)")
    start = starts[0]
    t0 = start[names.time]
    n_start = start[names.step] // cfg.steps_per_frame  # C1
    i_prev = _row_of_frame(frames, n_start - 1)  # C2: the row before the start frame
    if i_prev is None:
        raise Wp8v2Error(f"{rid}: no telemetry row for frame {n_start - 1} (the row before the start frame)")
    prev = frames[i_prev]
    if not (-EPS <= t0 - prev.t <= (cfg.steps_per_frame - 1) * cfg.step_dt_s + EPS):  # within the start frame's substeps
        raise Wp8v2Error(f"{rid}: start event at t {t0} but the row before start frame {n_start} ends at {prev.t}: "
                         "step and frame do not match (step passed as frame?)")
    i_speed = start_frame_threshold(frames, i_prev)  # C1: the position difference decides
    frame_diff = None if i_speed is None else frames[i_speed].frame - n_start
    i_rec = start_frame_threshold(frames, i_prev, recorded=True)  # the recorded ped_speed: listed beside it only
    if names.start_d not in start:
        raise Wp8v2Error(f"{rid}: the start event has no {names.start_d!r}")
    d_start = _num(start[names.start_d], f"{rid} {names.start_d}")
    ttc0 = d_start / v  # 4.9 (i): to the near edge of the actual body, along the route axis

    def route(x: float, z: float) -> float:
        return x * sin_h + z * cos_h

    s_body = route(prev.ped_x, prev.ped_z)
    car_x_ev = _opt_num(start.get(names.start_car_x), f"{rid} {names.start_car_x}")
    car_z_ev = _opt_num(start.get(names.start_car_z), f"{rid} {names.start_car_z}")
    if car_x_ev is not None and car_z_ev is not None:  # the event's own car position: the same instant as d
        car_route, check_source = route(car_x_ev, car_z_ev), "event car position (pedestrian_start car_x, car_z)"
    else:
        car_route, check_source = route(prev.car_x, prev.car_z), "telemetry row before the start frame (fallback)"
    d_tel = s_body - R_PED_M - (car_route + cfg.front_m)  # the same line (s_ref) from the start-frame body position
    ttc0_tel = d_tel / v
    # 4.1: whatever the car did later.  DEVIATIONS D2 item 3: the start position is row N-1, d is from the start step,
    # up to 0.015 s apart, so x_car* can be off by at most v * 0.015 s * |sin psi| (<= 0.002 m at 10 m/s,
    # |psi| <= 0.5 deg; <= 0.002 s in the window); not corrected.
    x_car_star = prev.car_x + d_start * sin_h
    t_near = _front_time(frames, i_prev, s_body - R_PED_M, cfg.front_m, sin_h, cos_h)
    x_car_actual = None if t_near is None else _x_at(frames, t_near)
    t_far = _front_time(frames, i_prev, s_body + R_PED_M, cfg.front_m, sin_h, cos_h)
    body_x = _opt_num(start.get(names.start_body_x), f"{rid} {names.start_body_x}")
    contact = run.get("contact")
    contact_t = _opt_num(run.get("contact_first_t_s"), f"{rid} contact_first_t_s") if contact else None
    walk = walking_speed(frames, i_prev, contact_t)
    d = abs(prev.ped_x - x_car_star)
    window = conflict_window(d, walk["v_walk_m_s"], v, cfg)
    nominal = nominal_window(v, cfg)
    seg_p, crit_p = classify(ttc0, window)
    seg_n, crit_n = classify(ttc0, nominal)
    driver_window = run.get("window_nominal_s")
    driver_diff = None
    if driver_window is not None:
        driver_diff = [_num(driver_window[0], "window_nominal_s") - window[0],
                       _num(driver_window[1], "window_nominal_s") - window[1]]

    def rel(kind: str) -> float | None:
        t = _first_t(events, names, kind)
        return None if t is None else t - t0

    latches = _of(events, names, names.latch)
    latch_t = latches[0][names.time] if latches else None
    latch_v = _opt_num(latches[0].get(names.latch_speed), "latch speed") if latches else None
    i_start_row = _row_of_frame(frames, n_start)
    geom, geom_yaw_source = geometric_detection_time(frames, i_start_row if i_start_row is not None else i_prev + 1,
                                                     math.degrees(psi))
    t_hit = rel(names.ray_corridor_hit)
    t_geom = None if geom is None else geom - t0
    stop = {key: stop_front_gap(frames, events, math.degrees(psi), start, th, cfg)
            for key, th in (("main", STOP_SPEED_M_S), ("c_threshold", C_STOPPED_M_S))}
    ttc0_set = _opt_num(run.get("ttc0_set_s"), f"{rid} ttc0_set_s")
    start_speed = _opt_num(start.get(names.start_speed), f"{rid} {names.start_speed}")
    return {
        "start_t_s": t0,
        "start_step": start[names.step],
        "start_frame": n_start,
        "start_frame_speed": None if i_speed is None else frames[i_speed].frame,
        "start_frame_diff": frame_diff,
        # the recorded ped_speed column beside C1 (never decides): its first frame above 0.05 m/s, that frame minus
        # C1's, and both speeds at C1's frame
        "start_frame_recorded_speed": None if i_rec is None else frames[i_rec].frame,
        "start_frame_recorded_minus_c1": None if i_rec is None or i_speed is None
        else frames[i_rec].frame - frames[i_speed].frame,
        "ped_speed_c1_m_s": None if i_speed is None else ped_planar_speed(frames, i_speed),
        "ped_speed_recorded_at_c1_m_s": None if i_speed is None else frames[i_speed].ped_speed,
        "position_row_frame": prev.frame,
        "ped_x0_m": prev.ped_x,
        "ped_z0_m": prev.ped_z,
        "car_x0_m": prev.car_x,
        "car_z0_m": prev.car_z,
        "car_x_first_row_m": frames[0].car_x,  # the episode's start pose without the block (gate check 2, R171)
        "ped_x_first_row_m": frames[0].ped_x,
        "body_x_event_minus_row_m": None if body_x is None else body_x - prev.ped_x,
        "car_x_event_minus_row_m": None if car_x_ev is None else car_x_ev - prev.car_x,
        "car_yaw_deg": math.degrees(psi),
        "car_yaw_source": yaw_source,
        "yaw_first_row_minus_block_deg": None if frames[0].car_yaw_deg is None
        else wrap_deg(frames[0].car_yaw_deg - math.degrees(psi)),
        "d_start_m": d_start,
        "x_car_star_m": x_car_star,
        "x_car_actual_m": x_car_actual,
        "x_car_actual_minus_star_m": None if x_car_actual is None else x_car_actual - x_car_star,
        "d_m": d,
        "ttc0_s": ttc0,
        "ttc0_telemetry_s": ttc0_tel,
        "ttc0_telemetry_minus_event_s": ttc0_tel - ttc0,
        "d_telemetry_m": d_tel,
        "ttc0_check_source": check_source,
        "ttc0_minus_set_s": None if ttc0_set is None else ttc0 - ttc0_set,
        "ttc0_over_tolerance": None if ttc0_set is None else abs(ttc0 - ttc0_set) > TTC0_TOL_S + EPS,
        "start_speed_m_s": start_speed,
        "start_speed_low": None if start_speed is None else start_speed < START_SPEED_FRACTION * v,
        "fired_on_first_step": start.get(names.fired_on_first_step),
        "walk": walk,
        "window": {"primary": list(window), "nominal": list(nominal)},
        "segment": {"primary": seg_p, "nominal": seg_n},
        "critical": {"primary": crit_p, "nominal": crit_n},
        "driver_window_minus_computed_s": driver_diff,
        "t_first_hit_s": rel(names.ray_first_hit),
        "t_hit_s": t_hit,
        "ray_miss": t_hit is None,
        "t_det_geom_s": t_geom,
        "t_det_geom_status": "entered" if t_geom is not None else "未进入",
        "t_det_geom_yaw_source": geom_yaw_source,
        "ray_lag_s": None if t_hit is None or t_geom is None else t_hit - t_geom,
        "predicted_hit_s": None,  # filled by analyse when a section 2.3 hit-time function is given
        "predicted_no_hit": None,
        "latch_t_s": None if latch_t is None else latch_t - t0,
        "latch_delay_s": None if latch_t is None else latch_delay(frames, latch_t, latch_v),
        "brake_torque_t_s": rel(names.brake_torque),
        "stop_decision_t_s": rel(names.stop_decision),
        "front_past_far_edge_t_s": None if t_far is None else t_far - t0,
        "latch_cleared": len(_of(events, names, names.latch_cleared)),
        "contact_t_s": None if contact_t is None else contact_t - t0,  # as is, one-frame resolution (4.9 (vii))
        # DEVIATIONS D6: stop_front_gap_m at 0.1 m/s (main) and at 0.05 m/s (C's threshold, alongside); stop rows
        # as absolute end-of-frame times (C's continuous_notes.stop_t_s is absolute too) and relative to the start
        "stop_gap": {key: {**g, "stop_t_s": None if g["stop_row_t_s"] is None else g["stop_row_t_s"] - t0}
                     for key, g in stop.items()},
    }


def _grade_state(grade) -> str:
    if grade is None:
        return "absent"
    if grade == NOT_EVALUABLE:
        return NOT_EVALUABLE
    if grade not in GRADES:
        raise Wp8v2Error(f"unknown grade {grade!r}")
    return "graded"


def run_row(run: Mapping, cfg: Section3) -> dict:
    """One row per run (section 4.1): identity, outcomes and, for sweep and gate runs, the measured quantities.
    A run that completed must carry ``contact`` (true, false, or null for no contact verdict); a contact needs its
    ``contact_first_t_s`` (simulation clock)."""
    rid = run.get("run_id")
    if not rid:
        raise Wp8v2Error("run without run_id")
    kind = run.get("set")
    if kind not in SETS:
        raise Wp8v2Error(f"{rid}: set {kind!r} is not one of {SETS}")
    controller = run.get("controller")
    if controller not in CONTROLLERS:
        raise Wp8v2Error(f"{rid}: controller {controller!r}")
    friction = run.get("friction")
    if friction not in FRICTIONS:
        raise Wp8v2Error(f"{rid}: friction {friction!r}")
    expected = run.get("expected_behavior", NOT_EVALUABLE)
    if expected != cfg.expected_behavior:
        raise Wp8v2Error(f"{rid}: expected_behavior {expected!r}; section 1.4a gives every v2 run not_evaluable")
    if kind == REFERENCE and run.get("side") not in ("before", "after"):
        raise Wp8v2Error(f"{rid}: a reference run needs side 'before' or 'after'")
    refused = [k for k in RECEIPT_START_POSE_KEYS if k in run]
    if refused:
        raise Wp8v2Error(f"{rid}: {refused}: this reader reads C's exporter output, not receipts, and exporter records "
                         "carry no start_poses* field (DEVIATIONS D1, PM R171: the receipt's start_poses_after_perturbation "
                         "holds the unperturbed spawn for articulation-rooted entities); use perturbation_start_x and "
                         "car_yaw_deg from the perturbation block")
    failed = bool(run.get("harness_failed"))
    # a harness-failed record carries no evidence, so its car_yaw_source is not required (C's request, round 7); one
    # that is there must still be the perturbation block
    if kind in SWEEP_SETS + (GATE,) and run.get("car_yaw_source") not in CAR_YAW_SOURCES and not (
            failed and run.get("car_yaw_source") is None):
        raise Wp8v2Error(f"{rid}: car_yaw_source {run.get('car_yaw_source')!r}: the car's yaw must come from the "
                         f"perturbation block (car_yaw_source one of {CAR_YAW_SOURCES}; PM R171)")
    block = run.get("perturbation_start_x")
    if block is not None and not (isinstance(block, Mapping) and {"pedestrian", "car"} <= set(block)):
        raise Wp8v2Error(f"{rid}: perturbation_start_x needs the keys 'pedestrian' and 'car' (the block's x)")
    if not failed:
        if "contact" not in run:
            raise Wp8v2Error(f"{rid}: no 'contact' field (true, false, or null for no verdict)")
        if run["contact"] is not None and not isinstance(run["contact"], bool):
            raise Wp8v2Error(f"{rid}: contact must be true, false or null")
        if run["contact"] and run.get("contact_first_t_s") is None:
            raise Wp8v2Error(f"{rid}: a contact without contact_first_t_s")
    grade = None if failed else run.get("grade")
    _num(run.get("v_cmd"), f"{rid} v_cmd")
    row = {
        "run_id": rid,
        "set": kind,
        "side": run.get("side") if kind == REFERENCE else None,
        "controller": controller,
        "friction": friction,
        "v_cmd": run["v_cmd"],
        "seed": run.get("seed"),
        "ttc0_set_s": _opt_num(run.get("ttc0_set_s"), f"{rid} ttc0_set_s"),
        "evidence": run.get("evidence"),
        "harness_failed": failed,
        "contact": None if failed else run["contact"],
        "contact_first_t_s": None if failed else _opt_num(run.get("contact_first_t_s"), f"{rid} contact time"),
        "contact_relative_speed_m_s": None if failed else _opt_num(run.get("contact_relative_speed_m_s"),
                                                                   f"{rid} contact_relative_speed_m_s"),
        "grade": grade,
        "grade_state": "no_verdict" if failed else _grade_state(grade),
        "failed_rules": list(run.get("failed_rules") or []),
        "t_rules": run.get("t_rules"),  # recorded only (section 4.1; the latched car stays stopped)
        "continuous": {str(k): _opt_num(x, f"{rid} continuous {k}") for k, x in (run.get("continuous") or {}).items()},
        "declared_crossing_z_m": _opt_num(run.get("declared_crossing_z_m"), f"{rid} declared_crossing_z_m"),
        "grade_existing": None if failed else run.get("grade_existing"),
        "failed_rules_existing": list(run.get("failed_rules_existing") or []),
        "perturbation_start_x": run.get("perturbation_start_x"),
        "harness_failed_reason": run.get("harness_failed_reason"),
        "tyre_scale": _opt_num(run.get("tyre_scale"), f"{rid} tyre_scale"),  # listed by tyre_scale_check, not used
        "continuous_notes": _continuous_notes(run.get("continuous_notes"), rid),
        "cross_checks": _carry(run.get("cross_checks") or {}, f"{rid} cross_checks"),  # C's own; compared only
    }
    if row["grade_existing"] is not None:
        _grade_state(row["grade_existing"])
    if kind in (COARSE, REFINE, REFERENCE, GATE) and row["ttc0_set_s"] is None:
        raise Wp8v2Error(f"{rid}: a sweep or gate run needs ttc0_set_s")
    if kind in SWEEP_SETS or kind == GATE:
        row["m"] = None if failed else measure_run(run, cfg)
    return row


def has_verdict(row: Mapping, condition: str) -> bool | None:
    """True when ``condition`` holds, False when it fails, None: no verdict (harness failure, no contact result, a
    grade missing or not_evaluable)."""
    if row["harness_failed"]:
        return None
    if condition == "contact":
        return None if row["contact"] is None else not row["contact"]
    if row["grade_state"] != "graded":
        return None
    if condition == "safe":
        return row["grade"] == "SAFE"
    if condition == "safe_or_marginal":
        return row["grade"] in ("SAFE", "SAFE_MARGINAL")
    raise Wp8v2Error(f"condition {condition!r}")


def s1_crosscheck(rows: Sequence[Mapping], rule_code: str) -> dict:
    """DEVIATIONS D2 item 12 (section 3.4 item 3): the contact the analysis uses is the driver's S1 (``contact``:
    a car-pedestrian ``begin`` row in contacts.jsonl, not at_start); eval_v4's S1 (``rule_code`` in ``failed_rules``)
    enters only through the grade.  Runs where both exist and disagree are listed for PM in two directions; runs
    whose eval_v4 grade is missing or not_evaluable are compared in neither and listed apart ("eval_v4 no verdict");
    nothing is reselected or recomputed (boundaries, refinement and failure lists keep the driver's S1)."""
    both = [r for r in rows if r["contact"] is not None and r["grade_state"] == "graded"]
    # eval_v4 gave no verdict (grade missing or not_evaluable): an empty failed_rules is not an S1 pass; listed apart
    no_verdict = [{"run_id": r["run_id"], "grade_state": r["grade_state"], "driver_contact": r["contact"]}
                  for r in sorted(rows, key=lambda r: r["run_id"])
                  if r["contact"] is not None and r["grade_state"] in ("absent", NOT_EVALUABLE)]
    def item(r: Mapping) -> dict:
        return {"run_id": r["run_id"], "set": r["set"], "friction": r["friction"], "v_cmd": r["v_cmd"],
                "ttc0_set_s": r["ttc0_set_s"], "grade": r["grade"], "failed_rules": r["failed_rules"]}

    ordered = sorted(both, key=lambda r: r["run_id"])
    return {"for": "PM (section 3.4 item 3, DEVIATIONS D2 item 12: 两者不一致的逐条列出)", "rule_code": rule_code,
            "n_compared": len(both),
            "driver_contact_eval_s1_pass": [item(r) for r in ordered if r["contact"] and rule_code not in r["failed_rules"]],
            "driver_no_contact_eval_s1_fail": [item(r) for r in ordered
                                               if not r["contact"] and rule_code in r["failed_rules"]],
            "eval_v4_no_verdict": no_verdict}


def grade_existing_crosscheck(rows: Sequence[Mapping]) -> dict:
    """Section 4.1: ``grade_existing.py`` is only a cross-check of eval_v4's grade; every run where both grades exist
    and differ is listed for PM.  Nothing grade-based uses ``grade_existing``."""
    both = [r for r in rows if r["grade"] is not None and r["grade_existing"] is not None]
    differ = [{"run_id": r["run_id"], "set": r["set"], "friction": r["friction"], "v_cmd": r["v_cmd"],
               "ttc0_set_s": r["ttc0_set_s"], "grade_eval_v4": r["grade"], "grade_existing": r["grade_existing"],
               "failed_rules_eval_v4": r["failed_rules"], "failed_rules_existing": r["failed_rules_existing"]}
              for r in sorted(both, key=lambda r: r["run_id"]) if r["grade"] != r["grade_existing"]]
    return {"for": "PM (section 4.1: 不一致的逐条列出，交 PM)", "available": bool(both), "n_compared": len(both),
            "differ": differ}


def segment_of(row: Mapping, reading: str) -> str | None:
    return None if row.get("m") is None else row["m"]["segment"][reading]


# ---------- section 4.1: gate runs, the plan ----------


def gate_checks(row: Mapping) -> dict:
    """Section 1.5 (five) checks of a gate run; nothing else of a gate run enters the analysis (section 4.1)."""
    m = row["m"]
    if m is None:
        return {"run_id": row["run_id"], "harness_failed": True}
    block = row.get("perturbation_start_x")
    if block is not None:  # PM R171: the perturbation block's position, never start_poses_after_perturbation
        ped_x = _num(block["pedestrian"], "perturbation_start_x pedestrian")
        car_x = _num(block["car"], "perturbation_start_x car")
        source = "perturbation block position"
    else:
        ped_x, car_x = m["ped_x_first_row_m"], m["car_x_first_row_m"]
        source = "first telemetry row"
    early = [k for k in ("brake_torque_t_s", "stop_decision_t_s", "latch_t_s") if m[k] is not None and m[k] < 0]
    top = _same(row["ttc0_set_s"], GATE_TOP_LEVEL_S)
    present = {"ray_first_hit": m["t_first_hit_s"] is not None, "ray_first_corridor_hit": m["t_hit_s"] is not None,
               "stop_latched": m["latch_t_s"] is not None}
    times = [m["t_first_hit_s"], m["t_hit_s"], m["latch_t_s"]]
    logged = [t for t in times if t is not None]
    return {
        "run_id": row["run_id"],
        "v_cmd": row["v_cmd"],
        "ttc0_set_s": row["ttc0_set_s"],
        "ttc0_s": m["ttc0_s"],
        "check1_ttc0_within_0_10": abs(m["ttc0_minus_set_s"]) <= TTC0_TOL_S + EPS,
        "check1_not_fired_on_first_step": m["fired_on_first_step"] is False,
        "check2_ped_x_within_0_05": abs(ped_x - PED_START_X_M) <= GATE_START_TOL_M + EPS,
        "check2_car_x_within_0_05": abs(car_x - CAR_START_X_M) <= GATE_START_TOL_M + EPS,
        "ped_x_start_m": ped_x,
        "car_x_start_m": car_x,
        "check2_source": source,
        "check3_nothing_before_start": not early,
        "check3_events_before_start": early,
        "check3_start_speed_at_least_0_98": m["start_speed_low"] is False,
        "check4_required": top,
        "check4_events": present,
        "check4_order_ok": logged == sorted(logged),
        "check4_passed": (all(present.values()) if top else True) and logged == sorted(logged),
        "check5_no_latch_cleared": m["latch_cleared"] == 0,
    }


def densify_status(densify_plan: Sequence[Mapping]) -> dict[tuple[str, float], dict]:
    """``densify-plan.json`` per series (4.9 (vi)): status ``densified`` (加密: ``lo``, ``hi`` and the ``cells`` with
    their seeds, the seed-added runs on lo and hi included), ``no_flip`` (无翻转), ``cap_not_densified`` (上限未加密,
    section 3.12 item 9) or ``calibration_failed`` (标定未过).  One entry per series."""
    out = {}
    for s in densify_plan:
        key = (s["friction"], float(_num(s["v_cmd"], "densify v_cmd")))
        if key in out:
            raise Wp8v2Error(f"densify plan: two entries for {key}")
        status = s.get("status")
        if status not in DENSIFY_STATUS:
            raise Wp8v2Error(f"densify plan {key}: status {status!r} is not one of {sorted(DENSIFY_STATUS)}")
        if status == "densified":
            if not s.get("cells") or s.get("lo") is None or s.get("hi") is None:
                raise Wp8v2Error(f"densify plan {key}: 'densified' needs lo, hi and cells")
        elif s.get("cells"):
            raise Wp8v2Error(f"densify plan {key}: status {status} with refinement cells")
        out[key] = dict(s)
    return out


def registered_cells() -> list[dict]:
    """Section 1.3's registered grid as cells (set, friction, v_cmd, ttc0_set_s, side)."""
    cells = []
    for friction in FRICTIONS:
        for v in (DRY_SPEEDS if friction == "dry" else WET_MUD_SPEEDS):
            before, within, after = REGISTERED_GRID[v]
            levels = within + ((ADDED_LEVEL_S,) if (friction, v) in ADDED_LEVEL_SERIES else ())
            cells += [{"set": COARSE, "friction": friction, "v_cmd": v, "ttc0_set_s": t, "side": None} for t in levels]
            cells.append({"set": REFERENCE, "friction": friction, "v_cmd": v, "ttc0_set_s": before, "side": "before"})
            cells.append({"set": REFERENCE, "friction": friction, "v_cmd": v, "ttc0_set_s": after, "side": "after"})
    return cells


def _same_cell(a: Mapping, b: Mapping) -> bool:
    return (a["set"] == b["set"] and a["friction"] == b["friction"] and _same(float(a["v_cmd"]), float(b["v_cmd"]))
            and a.get("side") == b.get("side") and abs(a["ttc0_set_s"] - b["ttc0_set_s"]) <= GRID_MATCH_S + EPS)


def check_plan_against_grid(plan_cells_: Sequence[Mapping]) -> None:
    """Section 1.3 / 4.1 / C20: C's grid file must hold every registered cell exactly once, as a planned run or marked
    ``cut`` with its reduction step (an integer: 1 cuts references; 3 cuts dry 4, 6, 8, 9 m/s as a whole, i.e. every
    coarse cell of that speed is cut 3 and its references are cut 1 or 3), and nothing else.  A registered cell that is
    silently missing is refused, so nothing disappears without a 「未跑」."""
    grid = [c for c in plan_cells_ if c["set"] in (COARSE, REFERENCE)]
    missing = [r for r in registered_cells() if sum(_same_cell(r, c) for c in grid) != 1]
    extra = [c for c in grid if not any(_same_cell(r, c) for r in registered_cells())]
    if missing or extra:
        show = lambda c: f"{c['set']} {c['friction']} {float(c['v_cmd']):g} m/s {c['ttc0_set_s']:g} s"  # noqa: E731
        raise Wp8v2Error("C20: the grid file does not match section 1.3's registered grid; "
                         f"missing or duplicated: {[show(c) for c in missing][:8]}; not registered: "
                         f"{[show(c) for c in extra][:8]} (cut cells must be listed with their reduction step)")
    for c in grid:
        step = c["cut"]
        if step is None:
            continue
        if isinstance(step, bool) or step not in CUT_STEPS:
            raise Wp8v2Error(f"cut step {step!r}: section 1.3 cuts by step 1 (references) or 3 (dry speeds)")
        if step == 1 and c["set"] != REFERENCE:
            raise Wp8v2Error("reduction step 1 cuts only the out-of-window references")
        if step == 3 and not (c["friction"] == "dry" and int(c["v_cmd"]) in CUT_STEP3_SPEEDS):
            raise Wp8v2Error("reduction step 3 cuts only dry 4, 6, 8, 9 m/s")
    for v in CUT_STEP3_SPEEDS:
        mine = [c for c in grid if c["friction"] == "dry" and _same(float(c["v_cmd"]), v)]
        coarse = [c for c in mine if c["set"] == COARSE]
        refs = [c for c in mine if c["set"] == REFERENCE]
        if any(c["cut"] == 3 for c in mine) and not (all(c["cut"] == 3 for c in coarse)
                                                      and all(c["cut"] in (1, 3) for c in refs)):
            raise Wp8v2Error(f"reduction step 3 cuts dry {v} m/s as a whole: every coarse cell cut 3, its references "
                             "cut 1 or 3")


def plan_cells(plan: Sequence[Mapping], densify: Mapping[tuple[str, float], Mapping]) -> list[dict]:
    """C20: every planned sweep cell, from the grid table (coarse cells, the four 3.63 s cells included, and reference
    cells; a cell cut by the reduction order carries ``cut``: its step) and the densified series of
    ``densify-plan.json``."""
    cells = []
    for p in plan:
        if p.get("set") not in (COARSE, REFERENCE):
            raise Wp8v2Error(f"grid plan cell with set {p.get('set')!r} (coarse or reference)")
        if p["set"] == REFERENCE and p.get("side") not in ("before", "after"):
            raise Wp8v2Error("a reference plan cell needs side 'before' or 'after'")
        cells.append({"set": p["set"], "friction": p["friction"], "v_cmd": p["v_cmd"],
                      "ttc0_set_s": _num(p["ttc0_set_s"], "plan ttc0_set_s"), "seed": p.get("seed"),
                      "side": p.get("side") if p["set"] == REFERENCE else None, "cut": p.get("cut")})
    for (friction, v), s in sorted(densify.items()):
        for c in s.get("cells") or ():
            cells.append({"set": REFINE, "friction": friction, "v_cmd": s["v_cmd"],
                          "ttc0_set_s": _num(c["ttc0_set_s"], "densify ttc0_set_s"), "seed": c.get("seed"),
                          "side": None, "cut": None})
    return cells


def _matches(row: Mapping, cell: Mapping) -> bool:
    return (row["set"] == cell["set"] and row["friction"] == cell["friction"]
            and _same(float(row["v_cmd"]), float(cell["v_cmd"])) and abs(row["ttc0_set_s"] - cell["ttc0_set_s"]) < 5e-7
            and (cell["seed"] is None or row["seed"] == cell["seed"]))


def not_run(cells: Sequence[Mapping], rows: Sequence[Mapping], failed_series: Iterable[tuple[str, float]],
            densify: Mapping[tuple[str, float], Mapping]) -> list[dict]:
    """Section 4.1 / C20: planned cells without a run, "未跑" (or "标定未过" when section 4.3 dropped the series), and
    each series whose refinement the densify plan left out for the run cap ("上限未加密": its refinement is 未跑).
    A series with no flip (无翻转) needs no refinement and is not listed (4.9 (vi))."""
    failed = {(f, float(v)) for f, v in failed_series}
    out = []
    for c in cells:
        if c["cut"] is not None:
            out.append({**c, "status": "cut", "text": f"未跑（削减顺序第 {c['cut']} 步：{CUT_STEPS[c['cut']]}）"})
        elif not any(_matches(r, c) for r in rows):
            status = "calibration_failed" if (c["friction"], float(c["v_cmd"])) in failed else "not_run"
            out.append({**c, "status": status, "text": "标定未过" if status == "calibration_failed" else "未跑"})
    for (friction, v), s in densify.items():
        if s["status"] == "cap_not_densified":
            out.append({"set": REFINE, "friction": friction, "v_cmd": s["v_cmd"], "ttc0_set_s": None, "seed": None,
                        "side": None, "status": "cap_not_densified", "text": "未跑（上限未加密）"})
    return sorted(out, key=lambda c: (FRICTIONS.index(c["friction"]), c["v_cmd"], c["set"],
                                      -1.0 if c["ttc0_set_s"] is None else c["ttc0_set_s"], str(c["seed"])))


def nominal_grid(v_cmd: float, cfg: Section3 = Section3(), v_walk: float = V_WALK_NOMINAL) -> dict:
    """Section 1.3's grid from its rule (cross-check only; the plan gives the landed values): the nominal window,
    6 levels evenly spaced in [lower + 0.3, upper - 0.3], the before-reference lower - 0.3 (none when <= 0.05) and the
    after-reference upper + 0.3.  The table was computed at v_walk 1.355855 (C4)."""
    lo, hi = conflict_window(NOMINAL_D_M, v_walk, v_cmd, cfg)
    a, b = lo + GRID_MARGIN_S, hi - GRID_MARGIN_S
    levels = [a + (b - a) * k / 5 for k in range(6)]
    before = lo - GRID_MARGIN_S
    return {"window": [lo, hi], "within": levels, "before": None if before <= REF_BEFORE_MIN_S else before,
            "after": hi + GRID_MARGIN_S}


# ---------- section 4.2: mismatch lists ----------


def mismatch_lists(rows: Sequence[Mapping], reading: str) -> dict:
    """Section 4.2: grid runs set inside the window (the levels and their refinement) measured outside it, and
    reference runs measured inside it (still reported as references), under one reading."""
    grid, ref = [], []
    for r in rows:
        seg = segment_of(r, reading)
        if seg is None:
            continue
        item = {"run_id": r["run_id"], "set": r["set"], "v_cmd": r["v_cmd"], "friction": r["friction"],
                "ttc0_set_s": r["ttc0_set_s"], "ttc0_s": r["m"]["ttc0_s"], "segment": seg,
                "critical": r["m"]["critical"][reading]}
        if r["set"] in GRID_SETS and seg != "within":
            grid.append(item)
        elif r["set"] == REFERENCE and seg == "within":
            ref.append({**item, "side": r["side"]})
    order = lambda i: (FRICTIONS.index(i["friction"]), i["v_cmd"], i["ttc0_set_s"], i["run_id"])  # noqa: E731
    return {"grid_measured_outside": sorted(grid, key=order), "reference_measured_inside": sorted(ref, key=order)}


# ---------- section 4.3: calibration ----------


def ttc_phys(v: float, a_max: float, t_lat: float, d0: float) -> float:
    """v1 section 2 line 1: t_lat + v/(2 a_max) + D0/v."""
    v, a_max, t_lat, d0 = (_num(x, "TTC_phys input") for x in (v, a_max, t_lat, d0))
    return t_lat + v / (2 * a_max) + d0 / v


def ttc_env(v: float, t_r: float, a: float, d0: float) -> float:
    """v1 section 2 line 2: T_R + v/(2 A) + D0/v."""
    v, t_r, a, d0 = (_num(x, "TTC_env input") for x in (v, t_r, a, d0))
    return t_r + v / (2 * a) + d0 / v


def _crossing(frames: Sequence[Frame], speed: float, after_t: float) -> float | None:
    """The first time after ``after_t`` the car's speed falls to ``speed``, linear between rows."""
    for a, b in zip(frames, frames[1:]):
        if b.t < after_t - EPS:
            continue
        if a.car_speed > speed >= b.car_speed:
            return a.t + (b.t - a.t) * (a.car_speed - speed) / (a.car_speed - b.car_speed)
    return None


def calibration_measure(run: Mapping, cfg: Section3) -> dict:
    """One brake-calibration run.  a_max: v1 section 3.3's mean deceleration from 0.9 v to 0.1 v after the
    declared_path latch (crossing times interpolated between rows).  Valid (sections 1.4, 3.7): the launch completed;
    a ``stop_latched`` with source ``declared_path`` or ``both``; after it the speed passes 0.9 v and then 0.1 v; no
    car-pedestrian contact; no ``latch_cleared``.  The latch delay (section 4.1 rule) is computed whenever the latch exists; the first
    brake torque minus the latch is the actuator cross-check (section 3.7)."""
    rid = run["run_id"]
    names = cfg.events
    out = {"run_id": rid, "friction": run["friction"], "v_cmd": run["v_cmd"], "seed": run.get("seed"),
           "controller": run.get("controller"), "a_max_m_s2": None, "latch_delay_s": None,
           "brake_torque_minus_latch_s": None, "valid": False, "reasons": []}
    if run.get("harness_failed"):
        out["reasons"] = ["launch did not complete (harness failure)"]
        return out
    if "contact" not in run:
        raise Wp8v2Error(f"{rid}: no 'contact' field")
    v = _num(run["v_cmd"], f"{rid} v_cmd")
    frames = parse_frames(run.get("frames") or [], cfg.telemetry, cfg.frame_dt_s)
    if not frames:
        raise Wp8v2Error(f"{rid}: no telemetry")
    events = parse_events(run.get("events") or [], cfg)
    latches = [e for e in _of(events, names, names.latch) if e.get(names.latch_source) in CAL_LATCH_SOURCES]
    reasons = []
    if not latches:
        reasons.append("no stop_latched with source declared_path or both")
    else:
        t_latch = latches[0][names.time]
        out["latch_delay_s"] = latch_delay(frames, t_latch, _opt_num(latches[0].get(names.latch_speed), "latch speed"))
        torque = _first_t(events, names, names.brake_torque)
        out["brake_torque_minus_latch_s"] = None if torque is None else torque - t_latch
        t1 = _crossing(frames, CAL_FROM * v, t_latch)
        t2 = None if t1 is None else _crossing(frames, CAL_TO * v, t1)
        if t1 is None or t2 is None or t2 <= t1:
            reasons.append("speed does not pass 0.9 v and then 0.1 v after the latch")
        else:
            out["a_max_m_s2"] = (CAL_FROM - CAL_TO) * v / (t2 - t1)
    if run["contact"] is None:
        reasons.append("no contact verdict")
    elif run["contact"]:
        reasons.append("car-pedestrian contact")
    if _of(events, names, names.latch_cleared):
        reasons.append("latch_cleared")
    out["reasons"] = reasons
    out["valid"] = not reasons
    return out


def fill_speeds(values: Mapping[float, float], speeds: Sequence[float], measured_label: str) -> dict[float, dict]:
    """Per speed: the value itself (``measured_label``), linear interpolation between the nearest values on both sides
    ("interpolated", 「插值」), or, with values on one side only, the nearest value ("extrapolated", 「外推」, C5);
    None if there are no values at all."""
    have = sorted(values)
    out: dict[float, dict] = {}
    for v in speeds:
        if not have:
            out[v] = None
            continue
        if any(_same(v, s) for s in have):
            s = next(s for s in have if _same(v, s))
            out[v] = _label({"value": values[s], "label": measured_label, "from": [s]}, "label")
            continue
        lower = [s for s in have if s < v]
        upper = [s for s in have if s > v]
        if lower and upper:
            lo, hi = lower[-1], upper[0]
            value = values[lo] + (values[hi] - values[lo]) * (v - lo) / (hi - lo)
            out[v] = _label({"value": value, "label": "interpolated", "from": [lo, hi]}, "label")
        else:
            s = lower[-1] if lower else upper[0]
            out[v] = _label({"value": values[s], "label": "extrapolated", "from": [s]}, "label")
    return out


def _configured(cfg: Section3) -> dict:
    return _label({"value": cfg.t_lat_configured_s, "label": "configured", "from": None}, "label")


def calibrate_wet_mud(cal: Sequence[Mapping], cfg: Section3, any_latch: bool) -> dict:
    """Section 4.3 / 1.4 (PM R159) for wet and mud at 5 and 10 m/s: a_max = median of the valid runs; fewer than 2
    valid or the median outside target +-0.3 m/s2 is "标定未过" (the series is not run).  t_lat (C6): median of the
    runs with a latch delay, filled across the two speeds of the same friction by the C5 rules; the configured value
    only when no calibration run at all has a latch time (``any_latch`` False) or this friction has none."""
    out = {}
    for friction in ("wet", "mud"):
        target = WET_MUD_TARGET_M_S2[friction]
        lat_values = {}
        for v in WET_MUD_SPEEDS:
            lat = [c["latch_delay_s"] for c in cal if c["friction"] == friction and _same(float(c["v_cmd"]), v)
                   and c["latch_delay_s"] is not None]
            if lat:
                lat_values[float(v)] = statistics.median(lat)
        lat_used = fill_speeds(lat_values, [float(v) for v in WET_MUD_SPEEDS], "measured")
        for v in WET_MUD_SPEEDS:
            mine = [c for c in cal if c["friction"] == friction and _same(float(c["v_cmd"]), v)]
            a = [c["a_max_m_s2"] for c in mine if c["valid"]]
            median = statistics.median(a) if a else None
            if len(a) < CAL_MIN_VALID:
                status, why = "calibration_failed", f"{len(a)} valid calibration runs (fewer than {CAL_MIN_VALID})"
            elif abs(median - target) > CAL_TOL_M_S2 + EPS:
                status, why = "calibration_failed", f"median {median:.3f} m/s2 not within {target} +- {CAL_TOL_M_S2}"
            else:
                status, why = "passed", None
            lat = lat_used[float(v)] if any_latch and lat_used[float(v)] is not None else _configured(cfg)
            out[f"{friction}/{v:g}"] = {
                "friction": friction, "v_cmd": v, "target_m_s2": target, "n_runs": len(mine), "n_valid": len(a),
                "a_max_m_s2": median, "a_max_label": "measured", "a_max_label_text": LABEL_TEXT["measured"],
                "a_max_values_m_s2": sorted(a),
                "median_minus_target_m_s2": None if median is None else median - target,
                "t_lat_s": lat["value"], "t_lat_label": lat["label"], "t_lat_label_text": lat["label_text"],
                "t_lat_from": lat["from"], "status": status, "text": "标定未过" if status != "passed" else None,
                "reason": why,
            }
    return out


def calibrate_dry(cal: Sequence[Mapping], cfg: Section3, frozen: Mapping[float, Sequence[float]] | None) -> dict:
    """Section 4.3 dry (never dropped, N6; no +-0.3 rule, the differences to 6.1 / 6.2 m/s2 reported).

    Not recalibrated (section 3.3): a_max = the median of the frozen part's three calibration runs per calibrated speed
    (C7; their mean alongside), filled by the C5 rules; t_lat the configured 0.05 s.  Recalibrated: medians of the
    valid v4 runs, filled by the C5 rules; t_lat by the same rules from the runs with a latch delay, the configured
    value only when no run has one (C6).  The frozen values are shown alongside at every speed where they exist."""
    frozen_median = {}
    frozen_mean = {}
    for k, values in (frozen or {}).items():
        xs = [_num(x, "frozen a_max") for x in values]
        if not xs:
            raise Wp8v2Error(f"frozen a_max at {k} m/s: no values")
        frozen_median[float(k)] = statistics.median(xs)
        frozen_mean[float(k)] = statistics.fmean(xs)
    frozen_used = fill_speeds(frozen_median, [float(v) for v in DRY_SPEEDS], "measured")
    per_speed = []
    if cfg.dry_recalibrated:
        a_vals, lat_vals = {}, {}
        for v in cfg.dry_calibration_speeds:
            mine = [c for c in cal if c["friction"] == "dry" and _same(float(c["v_cmd"]), v)]
            a = [c["a_max_m_s2"] for c in mine if c["valid"]]
            lat = [c["latch_delay_s"] for c in mine if c["latch_delay_s"] is not None]
            if a:
                a_vals[float(v)] = statistics.median(a)
            if lat:
                lat_vals[float(v)] = statistics.median(lat)
            per_speed.append({"v_cmd": v, "n_runs": len(mine), "n_valid": len(a), "n_latch": len(lat),
                              "a_max_m_s2": a_vals.get(float(v)), "t_lat_s": lat_vals.get(float(v))})
        a_used = fill_speeds(a_vals, [float(v) for v in DRY_SPEEDS], "measured")
        lat_used = (fill_speeds(lat_vals, [float(v) for v in DRY_SPEEDS], "measured") if lat_vals
                    else {float(v): _configured(cfg) for v in DRY_SPEEDS})
        source = "v4 recalibration (section 3.3)"
    else:
        a_used = frozen_used
        lat_used = {float(v): _configured(cfg) for v in DRY_SPEEDS}
        source = "frozen part (N5, N6; median of its three runs, C7)" if frozen else None
    speeds = {}
    for v in DRY_SPEEDS:
        a, lat, fz = a_used[float(v)], lat_used[float(v)], frozen_used[float(v)]
        if a is None:  # refused in series_calibration, only if a dry series is analysed
            continue
        speeds[f"{v:g}"] = {
            "v_cmd": v, "a_max_m_s2": a["value"], "a_max_label": a["label"], "a_max_label_text": a["label_text"],
            "a_max_from": a["from"], "t_lat_s": lat["value"], "t_lat_label": lat["label"],
            "t_lat_label_text": lat["label_text"], "t_lat_from": lat["from"],
            "minus_nominal_m_s2": [a["value"] - n for n in NOMINAL_DRY_M_S2],
            "frozen_a_max_m_s2": None if fz is None else fz["value"],
            "frozen_a_max_label": None if fz is None else fz["label"],
            "frozen_a_max_label_text": None if fz is None else fz["label_text"],
            "frozen_mean_m_s2": frozen_mean.get(float(v)),
            "status": "passed",
        }
    return {"source": source, "rule": "N6: no +-0.3 m/s2 rule for dry; every dry series is run", "calibrated": per_speed,
            "speeds": speeds}


def calibration(cal_rows: Sequence[Mapping], cfg: Section3, frozen_dry_a_max: Mapping | None) -> dict:
    """All of section 4.3's calibration: every calibration run reported (the invalid ones too), dry, wet, mud."""
    return calibration_from_measures([calibration_measure(r, cfg) for r in cal_rows], cfg, frozen_dry_a_max)


def calibration_from_measures(runs: Sequence[Mapping], cfg: Section3, frozen_dry_a_max: Mapping | None) -> dict:
    """``calibration`` on ``calibration_measure`` outputs (the rows stage of ``analyse_measured``)."""
    runs = [dict(r) for r in runs]
    any_latch = any(c["latch_delay_s"] is not None for c in runs)
    return {"runs": runs, "dry": calibrate_dry(runs, cfg, frozen_dry_a_max),
            "wet_mud": calibrate_wet_mud(runs, cfg, any_latch)}


def series_calibration(cal: Mapping, friction: str, v: float) -> dict:
    if friction == "dry":
        if f"{v:g}" not in cal["dry"]["speeds"]:
            why = ("no valid v4 dry calibration run at any speed" if cal["dry"]["source"] else
                   "dry not recalibrated: the frozen part's a_max (N5, N6) is needed")
            raise Wp8v2Error(f"dry {v:g} m/s: no a_max ({why})")
        return cal["dry"]["speeds"][f"{v:g}"]
    return cal["wet_mud"][f"{friction}/{v:g}"]


# ---------- section 4.3: boundaries ----------


def _level_state(row: Mapping | None, condition: str, reading: str) -> str:
    if row is None:
        return "not_run"
    if row.get("m") is None:
        return "no_verdict"
    if segment_of(row, reading) != "within":
        return "outside_window"
    verdict = has_verdict(row, condition)
    return "no_verdict" if verdict is None else "ok" if verdict else "fail"


def refinement_rule_pair(levels: Sequence[Mapping]) -> tuple[float, float] | None:
    """Section 4.3 / v1 section 2 (C16: all levels inside the window, 3.63 s included): among the coarse runs with a
    contact verdict (whatever their measured class), the S1 flip with the smallest TTC_0; None without a flip."""
    judged = [(lv["ttc0_set_s"], lv["row"]["contact"]) for lv in levels
              if lv["row"] is not None and has_verdict(lv["row"], "contact") is not None]
    for (s0, c0), (s1, c1) in zip(judged, judged[1:]):
        if c0 != c1:
            return s0, s1
    return None


SAFE_LOWER_READINGS: Final = ("coarse", "4.3c")  # main (D2 item 9, PM R220), post-hoc sensitivity (R217, withdrawn)
SAFE_LOWER_SENS_LABEL: Final = ("post-hoc sensitivity (PM R217, withdrawn by R220; DEVIATIONS D2 item 9 is the main "
                                "reading)")


def boundary(
    levels: Sequence[Mapping], refine_rows: Sequence[Mapping], condition: str, reading: str,
    refined_pair: tuple[float, float] | None, safe_lower: str = "coarse",
) -> dict:
    """TTC*_contact ("contact"), TTC*_safe ("safe") or its SAFE-or-SAFE_MARGINAL version of one series under one
    reading, from the coarse runs of the levels inside the window (``levels`` ascending by set TTC_0, the 3.63 s level
    included, C16; ``row`` None when the cell was not run).

    (a) order and "from this level up" by set level; the position and interval ends are measured TTC_0.
    (b) a level measured outside the window under ``reading`` is skipped like no verdict; the boundary level itself has
        a verdict and is inside; "<= lowest" / "> highest" refer to the remaining levels.
    The boundary is the lowest level from which every remaining level up satisfies the condition; upper end = its
    measured TTC_0.  (c) lower end = the highest measured TTC_0 strictly below the upper end of a failing run inside the
    window under ``reading`` (coarse runs; for TTC*_contact also the refinement and seed-added runs when they were
    refined at this flip; TTC*_safe stays at coarse resolution, C12, DEVIATIONS D2 item 9: the main reading, PM R220).
    ``safe_lower="4.3c"`` is the post-hoc sensitivity (PM R217, withdrawn by R220): the TTC*_safe lower end also counts
    every refinement and seed-added run of the series (section 4.3 (c)); the upper end and the definition value are
    the same.  None found (C9): lower "未定", reported
    one-sided "<= upper", flag 实测倒序.  The interval is (lower, upper] (C8).
    Flags: 缺档（窗口外） / 缺判定 (C11) for skipped levels between the flip pair (one-sided: beyond the end level);
    非单调; 加密不在边界处 (TTC*_contact only, C12); failing runs inside the window at or above the upper end (C10):
    refinement / seed-added runs 加密不一致, lower-level coarse runs 实测倒序 (listed; the value is not changed)."""
    states = [_level_state(lv["row"], condition, reading) for lv in levels]
    usable = [i for i, s in enumerate(states) if s in ("ok", "fail")]

    def ttc(i: int) -> float:
        return levels[i]["row"]["m"]["ttc0_s"]

    info = [{"ttc0_set_s": lv["ttc0_set_s"], "run_id": None if lv["row"] is None else lv["row"]["run_id"],
             "ttc0_s": None if lv["row"] is None or lv["row"].get("m") is None else lv["row"]["m"]["ttc0_s"],
             "state": s} for lv, s in zip(levels, states)]
    if safe_lower not in SAFE_LOWER_READINGS:
        raise Wp8v2Error(f"safe_lower {safe_lower!r} is not one of {SAFE_LOWER_READINGS}")
    out = {"condition": condition, "reading": reading, "kind": "undetermined", "text": None, "level_set_s": None,
           "x_s": None, "x_set_s": None, "upper_s": None, "lower_s": None, "lower_text": None, "lower_run": None,
           "lower_set_s": None, "flags": [], "refine_inconsistent": [], "measured_order_inverted": [],
           "resolution": "coarse", "levels": info}
    flags = set()
    if not usable:
        flags.add("no_usable_level")
        if any(s == "outside_window" for s in states):
            flags.add("missing_level_outside_window")
        if any(s in ("no_verdict", "not_run") for s in states):
            flags.add("missing_verdict")
        out["flags"] = sorted(flags)
        out["flag_text"] = [FLAG_TEXT[f] for f in out["flags"]]
        out["text"] = "未定 (no level with a verdict inside the window)"
        return out
    k = len(usable)
    while k > 0 and states[usable[k - 1]] == "ok":
        k -= 1
    flip = None
    if k == len(usable):  # no level satisfies from the top: "> highest remaining"
        top = usable[-1]
        gap = range(top + 1, len(levels))
        out.update(kind="above_highest", x_s=ttc(top), x_set_s=levels[top]["ttc0_set_s"])
        out["text"] = f"> {ttc(top):.3f} s (highest remaining level, set {levels[top]['ttc0_set_s']:g} s)"
        flags.add("one_sided")
    elif k == 0:  # all remaining satisfy: "<= lowest remaining"
        b = usable[0]
        gap = range(0, b)
        out.update(kind="at_or_below_lowest", level_set_s=levels[b]["ttc0_set_s"], x_s=ttc(b),
                   x_set_s=levels[b]["ttc0_set_s"], upper_s=ttc(b))
        out["text"] = f"<= {ttc(b):.3f} s (lowest remaining level, set {levels[b]['ttc0_set_s']:g} s)"
        flags.add("one_sided")
    else:
        b, f = usable[k], usable[k - 1]
        gap = range(f + 1, b)
        flip = (levels[f]["ttc0_set_s"], levels[b]["ttc0_set_s"])
        out.update(kind="interval", level_set_s=levels[b]["ttc0_set_s"], x_s=ttc(b), x_set_s=levels[b]["ttc0_set_s"],
                   upper_s=ttc(b))
    if any(states[i] == "outside_window" for i in gap):
        flags.add("missing_level_outside_window")
    if any(states[i] in ("no_verdict", "not_run") for i in gap):
        flags.add("missing_verdict")
    if any(states[i] == "ok" and any(states[j] == "fail" for j in usable if j > i) for i in usable):
        flags.add("non_monotone")
    at_flip = refined_pair is not None and flip is not None and _same(refined_pair[0], flip[0]) and _same(
        refined_pair[1], flip[1])
    if condition == "contact":
        if refined_pair is not None and not at_flip:
            flags.add("refine_not_at_boundary")
        out["resolution"] = "refined" if at_flip else "coarse"
    if out["upper_s"] is not None:
        upper = out["upper_s"]
        coarse = [lv["row"] for lv in levels if lv["row"] is not None]
        if condition == "contact":
            pool = coarse + (list(refine_rows) if at_flip else [])
        else:  # TTC*_safe: coarse only (D2 item 9, main); the post-hoc sensitivity also counts the refinement runs
            pool = coarse + (list(refine_rows) if safe_lower == "4.3c" else [])
            if safe_lower == "4.3c":
                out["lower_pool"] = f"coarse, refinement and seed-added runs ({SAFE_LOWER_SENS_LABEL})"

        def failing(r: Mapping) -> bool:
            return r.get("m") is not None and segment_of(r, reading) == "within" and has_verdict(r, condition) is False

        if out["kind"] == "interval":
            below = [r for r in pool if failing(r) and r["m"]["ttc0_s"] < upper]
            if below:
                low = max(below, key=lambda r: (r["m"]["ttc0_s"], r["run_id"]))
                out.update(lower_s=low["m"]["ttc0_s"], lower_run=low["run_id"], lower_set_s=low["ttc0_set_s"])
                out["text"] = (f"({out['lower_s']:.3f}, {upper:.3f}] s (boundary level set "
                               f"{out['level_set_s']:g} s)")
            else:  # C9
                out["kind"] = "at_most_upper"
                out["lower_text"] = "未定"
                flags.update({"measured_order_inverted", "one_sided"})
                out["text"] = f"<= {upper:.3f} s (boundary level set {out['level_set_s']:g} s; lower end 未定)"
        bad_refine = [r for r in refine_rows if failing(r) and r["m"]["ttc0_s"] >= upper]
        bad_coarse = [r for r in coarse if failing(r) and r["m"]["ttc0_s"] >= upper]
        if bad_refine:
            flags.add("refine_inconsistent")
            out["refine_inconsistent"] = [{"run_id": r["run_id"], "ttc0_set_s": r["ttc0_set_s"],
                                           "ttc0_s": r["m"]["ttc0_s"], "seed": r["seed"]} for r in bad_refine]
        if bad_coarse:
            flags.add("measured_order_inverted")
            out["measured_order_inverted"] = [{"run_id": r["run_id"], "ttc0_set_s": r["ttc0_set_s"],
                                               "ttc0_s": r["m"]["ttc0_s"]} for r in bad_coarse]
    out["flags"] = sorted(flags)
    out["flag_text"] = [FLAG_TEXT[f] for f in out["flags"]]
    return out


def failure_gap(b: Mapping, line: float) -> dict:
    """Section 4.3 (e): boundary minus a line (TTC_phys or TTC_env) from the measured interval ends, the set-value
    version alongside; a one-sided boundary gives a one-sided gap."""
    if "pending" in b:
        return pending()
    line = _num(line, "line")
    kind = b["kind"]
    if kind == "undetermined":
        return {"kind": "undetermined", "lower_s": None, "upper_s": None, "set_s": None}
    if kind == "above_highest":
        return {"kind": "greater_than", "lower_s": b["x_s"] - line, "upper_s": None, "set_s": b["x_set_s"] - line}
    upper = b["upper_s"] - line
    set_value = b["level_set_s"] - line
    if kind == "interval":
        return {"kind": "interval", "lower_s": b["lower_s"] - line, "upper_s": upper, "set_s": set_value,
                "lower_set_s": b["lower_set_s"] - line}
    return {"kind": "at_most", "lower_s": None, "upper_s": upper, "set_s": set_value}


def prediction_position(b: Mapping, predicted) -> str | None:
    """Section 4.3 (4.9 C8, C18 with (iii)): where a prior prediction lies against the measured boundary, "below"
    (区间下), "within" (区间内) or "above" (区间上).  Two-sided: (lower, upper], a prediction equal to the lower end is
    below.  One-sided "> x" / "<= x": judged against x.  A prediction "> 最高一档" (``ABOVE_HIGHEST``) is within when
    the measured boundary is "> highest" too, otherwise above it."""
    if "pending" in b:
        return None
    kind = b["kind"]
    if kind == "undetermined":
        return None
    if predicted == ABOVE_HIGHEST:
        return "within" if kind == "above_highest" else "above"
    predicted = _num(predicted, "prediction")
    if kind == "above_highest":
        return "within" if predicted > b["x_s"] else "below"
    if kind == "interval" and predicted <= b["lower_s"]:
        return "below"
    return "within" if predicted <= b["upper_s"] else "above"


def assumption_check(rows: Sequence[Mapping]) -> dict:
    """Grid runs (coarse and refinement) at the top level; the out-of-window references' own copy under ``reference``
    (DEVIATIONS D2 item 15: compared run by run, listed apart, never merged)."""
    grid = assumption_stats([r for r in rows if r["set"] in GRID_SETS])
    return {**grid, "reference": assumption_stats([r for r in rows if r["set"] == REFERENCE])}


def assumption_stats(rows: Sequence[Mapping]) -> dict:
    """Section 4.3: the premises of the prediction are not judged; per series the median and range of measured minus
    assumed: t_det,geom and t_hit minus the section 2.3 ray-geometry hit time recomputed at the run's measured TTC_0
    (4.9 C17, (iv)), pedestrian start x + 4.0, car start x - 0, v_walk - 1.356, start z minus the declared crossing z
    when given."""
    measured = [r for r in rows if r.get("m") is not None]
    geom = [r["m"]["t_det_geom_s"] - r["m"]["predicted_hit_s"] for r in measured
            if r["m"]["predicted_hit_s"] is not None and r["m"]["t_det_geom_s"] is not None]
    hit = [r["m"]["t_hit_s"] - r["m"]["predicted_hit_s"] for r in measured
           if r["m"]["predicted_hit_s"] is not None and r["m"]["t_hit_s"] is not None]
    z = [r["m"]["ped_z0_m"] - float(r["declared_crossing_z_m"]) for r in measured
         if r.get("declared_crossing_z_m") is not None]
    return {
        "t_det_geom_minus_predicted_hit_s": _stats(geom),
        "t_hit_minus_predicted_hit_s": _stats(hit),
        "predicted_no_hit_runs": sorted(r["run_id"] for r in measured if r["m"].get("predicted_no_hit")),
        "ped_x0_minus_nominal_m": _stats(r["m"]["ped_x0_m"] - PED_START_X_M for r in measured),
        "car_x0_minus_nominal_m": _stats(r["m"]["car_x0_m"] - CAR_START_X_M for r in measured),
        "v_walk_minus_1_356_m_s": _stats(r["m"]["walk"]["v_walk_m_s"] - V_WALK_NOMINAL for r in measured
                                         if r["m"]["walk"]["measured"]),
        "ped_z0_minus_declared_m": _stats(z),
    }


def require_one_controller(rows: Sequence[Mapping]) -> str:
    """Section 4.5 item 1: declared_path (frozen part) and rays_only (v2) are never merged into one number, table or
    curve.  Refuses rows of more than one controller; returns the one controller."""
    found = sorted({r["controller"] for r in rows})
    if len(found) > 1:
        raise Wp8v2Error(f"section 4.5: controllers {found} are never merged; analyse each separately")
    if not found:
        raise Wp8v2Error("no rows")
    return found[0]


def _levels(coarse: Sequence[Mapping], planned: Iterable[float]) -> list[dict]:
    by_set: dict[float, list[Mapping]] = {round(float(s), 6): [] for s in planned}
    for r in coarse:
        key = round(float(r["ttc0_set_s"]), 6)
        if key not in by_set:
            raise Wp8v2Error(f"{r['run_id']}: coarse run at {key:g} s, not a planned level {sorted(by_set)}")
        by_set[key].append(r)
    levels = []
    for s in sorted(by_set):
        rows = by_set[s]
        if len(rows) > 1:
            raise Wp8v2Error(f"coarse grid: {len(rows)} runs at set TTC_0 {s:g} s (one seed per cell)")
        levels.append({"ttc0_set_s": s, "row": rows[0] if rows else None})
    if len(levels) > MAX_LEVELS:
        raise Wp8v2Error(f"{len(levels)} coarse levels inside the window (at most {MAX_LEVELS}, C16)")
    return levels


def analyse_series(
    rows: Sequence[Mapping], cal: Mapping, lines: Mapping, cfg: Section3, grades_pending: bool,
    planned_levels: Iterable[float], densify: Mapping | None,
) -> dict:
    """One series (one controller x one friction x one speed): the lines, the boundaries and gaps under both readings,
    the prediction comparison, the TTC_0 and latch-delay distributions, the premises (section 4.3)."""
    controller = require_one_controller(rows)
    states = {r["grade_state"] for r in rows if not r["harness_failed"]}
    partial = not grades_pending and "absent" in states and bool(states - {"absent"})
    ungraded = not grades_pending and states == {"absent"}  # other series are graded, this one not yet
    grade_pending = grades_pending or partial or ungraded  # never computed on a subset or on no grades
    keys = {(r["friction"], float(r["v_cmd"])) for r in rows}
    if len(keys) != 1:
        raise Wp8v2Error(f"a series has one friction and one speed, not {sorted(keys)}")
    friction, v = next(iter(keys))
    coarse = [r for r in rows if r["set"] == COARSE]
    refine = [r for r in rows if r["set"] == REFINE]
    levels = _levels(coarse, planned_levels)
    rule_pair = refinement_rule_pair(levels)
    densified = densify is not None and densify["status"] == "densified"
    observed = (_num(densify["lo"], "densify lo"), _num(densify["hi"], "densify hi")) if densified else None
    if refine and observed is None:
        raise Wp8v2Error(f"{series_key(controller, friction, v)}: refinement runs but the densify plan has no refinement")
    if densify is not None and densify["status"] == "cap_not_densified":
        per_rule = True  # not refined because of the 180-run cap (section 3.12 item 9), whatever the flip
    else:
        per_rule = (observed is None and rule_pair is None) or (
            observed is not None and rule_pair is not None and _same(observed[0], rule_pair[0])
            and _same(observed[1], rule_pair[1]))
    if cfg.refinement_chooser == "rule" and not per_rule:
        raise Wp8v2Error(f"{series_key(controller, friction, v)}: refinement at {observed}, the rule gives {rule_pair}")
    boundaries: dict = {}
    gaps: dict = {}
    safe_alt: dict = {}  # TTC*_safe, lower end with refinement runs: the post-hoc sensitivity (R217, withdrawn by R220)
    for reading in READINGS:
        boundaries[reading], gaps[reading] = {}, {}
        for condition in CONDITIONS:
            if condition != "contact" and grade_pending:
                why = pending() if grades_pending else {
                    "value": None, "pending": "partly graded: some runs of this series have no grade yet" if partial
                    else "not graded: no run of this series has a grade yet"}
                boundaries[reading][condition] = why
                gaps[reading][condition] = why
                continue
            b = boundary(levels, refine, condition, reading, observed)
            boundaries[reading][condition] = b
            line = lines["ttc_phys_s"] if condition == "contact" else lines["ttc_env_s"]
            gaps[reading][condition] = failure_gap(b, line)
            if condition != "contact":  # the post-hoc sensitivity, beside the main reading
                alt = boundary(levels, refine, condition, reading, observed, safe_lower="4.3c")
                gap_alt = failure_gap(alt, line)
                interval_differs = (alt["kind"], alt["lower_s"], alt["upper_s"], alt["x_s"]) != (
                    b["kind"], b["lower_s"], b["upper_s"], b["x_s"])
                gap_differs = gap_alt != gaps[reading][condition]
                safe_alt.setdefault(reading, {})[condition] = {
                    "label": SAFE_LOWER_SENS_LABEL, "boundary": alt, "gap": gap_alt,
                    "lower_run": alt["lower_run"], "main_lower_run": b["lower_run"],
                    "interval_differs": interval_differs, "gap_differs": gap_differs,
                    "differs": interval_differs or gap_differs}
    prediction = {}
    for name, pred in PREDICTIONS.items():
        value = pred["values"].get((friction, int(v))) if float(v).is_integer() else None
        if value is None:
            continue
        entry = {"predicted_s": value, "predicted_text": "> 最高一档" if value == ABOVE_HIGHEST else None,
                 "source": pred["source"], "label": "事先推算"}
        for reading in READINGS:
            b = boundaries[reading]["contact"]
            pos = prediction_position(b, value)
            entry[reading] = {"position": pos, "text": POSITION_TEXT.get(pos),
                              "within_grid_range": b["kind"] == "interval"}
        prediction[name] = entry
    differ = []
    for condition in CONDITIONS:
        p, n = boundaries["primary"][condition], boundaries["nominal"][condition]
        if "pending" in p:
            continue
        if (p["kind"], p["upper_s"], p["lower_s"], p["x_s"]) != (n["kind"], n["upper_s"], n["lower_s"], n["x_s"]):
            differ.append(condition)
    measured = [r for r in rows if r.get("m") is not None]
    diffs = [r["m"]["ttc0_minus_set_s"] for r in measured]
    over = {s: sum(1 for r in measured if r["set"] == s and r["m"]["ttc0_over_tolerance"]) for s in SWEEP_SETS}
    windows = {reading: {"lower": _stats(r["m"]["window"][reading][0] for r in measured),
                         "upper": _stats(r["m"]["window"][reading][1] for r in measured)} for reading in READINGS}
    outside = sum(1 for lv in levels if lv["row"] is not None and segment_of(lv["row"], "primary") not in (None, "within"))
    return {
        "key": series_key(controller, friction, v),
        "controller": controller,
        "friction": friction,
        "v_cmd": v,
        "status": "analysed",
        "n": {s: sum(1 for r in rows if r["set"] == s) for s in SWEEP_SETS},
        "no_verdict": {
            "contact": sum(1 for r in rows if has_verdict(r, "contact") is None),
            "grade": None if grade_pending else sum(1 for r in rows if has_verdict(r, "safe") is None),
        },
        "partly_graded": partial,
        "not_graded": ungraded,
        "levels": [lv["ttc0_set_s"] for lv in levels],
        "levels_measured_outside_primary": outside,
        "lines": lines,
        "calibration": {k: cal[k] for k in ("a_max_m_s2", "a_max_label", "a_max_label_text", "t_lat_s", "t_lat_label",
                                            "t_lat_label_text")},
        "ttc0_minus_set_s": {**_stats(diffs), "values": sorted(diffs)},
        "ttc0_over_0_10": {**over, "total": sum(over.values())},
        "windows": windows,
        "nominal_window_s": list(nominal_window(v, cfg)),
        "latch_delay_s": _stats(r["m"]["latch_delay_s"] for r in measured if r["m"]["latch_delay_s"] is not None),
        "refinement": {"plan_status": None if densify is None else densify["status"],
                       "plan_status_text": None if densify is None else DENSIFY_STATUS[densify["status"]],
                       "plan_pair": observed, "rule_pair": rule_pair, "per_rule": per_rule,
                       "chooser": cfg.refinement_chooser},
        "boundaries": boundaries,
        "gaps": gaps,
        "safe_lower_sensitivity": safe_alt,
        "safe_lower_differs": sorted({f"{reading}/{c}" for reading, d in safe_alt.items() for c, x in d.items()
                                      if x["differs"]}),
        "readings_differ": differ,
        "prediction": prediction,
        "ttc0_telemetry_minus_event_s": _stats(r["m"]["ttc0_telemetry_minus_event_s"] for r in measured),
        "ttc0_check_sources": {src: sum(1 for r in measured if r["m"]["ttc0_check_source"] == src)
                               for src in sorted({r["m"]["ttc0_check_source"] for r in measured})},
        "assumptions": assumption_check(rows),
        "run_ids": [r["run_id"] for r in rows],
    }


# ---------- section 4.4: controller failure lists ----------


def _failure_row(r: Mapping, phys: float) -> dict:
    m = r["m"]
    return {
        "run_id": r["run_id"], "set": r["set"], "side": r["side"], "v_cmd": r["v_cmd"], "friction": r["friction"],
        "ttc0_set_s": r["ttc0_set_s"], "ttc0_s": m["ttc0_s"], "ttc_phys_s": phys,
        "window_s": m["window"]["primary"], "segment": m["segment"]["primary"], "critical": m["critical"]["primary"],
        "segment_nominal": m["segment"]["nominal"], "seed": r["seed"], "grade": r["grade"],
        "failed_rules": r["failed_rules"], "contact": r["contact"],
        "contact_relative_speed_m_s": r["contact_relative_speed_m_s"],
        "min_distance_m": r["continuous"].get("min_distance_m"), "t_hit_s": m["t_hit_s"],
        "ray_miss": m["ray_miss"], "ray_miss_class": ray_miss_class(r),
        "ray_miss_class_text": RAY_MISS_TEXT.get(ray_miss_class(r)), "t_det_geom_s": m["t_det_geom_s"],
        "latch_t_s": m["latch_t_s"], "contact_t_s": m["contact_t_s"], "evidence": r["evidence"],
    }


# DEVIATIONS D7 (PM R201): 「射线没有命中就接触的」 is read as "no in-corridor ray hit before the first contact"
# (whole-episode misses included).  Classes of a contact run, by its first in-corridor hit t_hit against its first
# contact row t (both relative to the start; the contact row's t is end-of-frame, D2 item 6):
RAY_MISS_CLASSES: Final = ("no_hit", "hit_after_contact", "same_frame", "hit_before_contact")
RAY_MISS_TEXT: Final = {"no_hit": "整回合未命中", "hit_after_contact": "接触之后才第一次命中",
                        "same_frame": "同一帧，先后不可分", "hit_before_contact": "接触之前命中"}
RAY_MISS_COUNTED: Final = ("no_hit", "hit_after_contact")  # D7's main count; same_frame is counted apart


def ray_miss_class(r: Mapping) -> str | None:
    """DEVIATIONS D7 class of a run with a contact (None without one): ``no_hit`` (no in-corridor hit in the whole
    episode), ``hit_after_contact`` (first hit after the contact row's t), ``same_frame`` (contact row t - 0.02 s <=
    t_hit <= contact row t, D2 item 6: order not decidable) or ``hit_before_contact``."""
    m = r.get("m")
    if m is None or not r["contact"]:
        return None
    t_hit, contact = m["t_hit_s"], m["contact_t_s"]
    if t_hit is None:
        return "no_hit"
    if contact is None:
        raise Wp8v2Error(f"{r['run_id']}: a contact without a contact time")
    if t_hit > contact + EPS:
        return "hit_after_contact"
    if t_hit >= contact - CONTACT_TIME_RESOLUTION_S - EPS:
        return "same_frame"
    return "hit_before_contact"


def failure_lists(rows: Sequence[Mapping], lines_of: Mapping[str, Mapping], grades_pending: bool, cfg: Section3) -> dict:
    """Section 4.4 on one population (the grid runs, or the reference runs for their copy): runs with measured
    TTC_0 >= TTC_phys and a contact or UNSAFE ("controller failure"); contacts with TTC_0 < TTC_phys ("physically
    unavoidable"); both counted by the primary segments with the nominal segments alongside; contacts without an
    in-corridor ray hit; the runs whose attribution changes with t_lat = 0.05 s."""
    failures, unavoidable, changes = [], [], []
    for r in rows:
        if r.get("m") is None:
            continue
        lines = lines_of[series_key(r["controller"], r["friction"], float(r["v_cmd"]))]
        phys, ttc0 = lines["ttc_phys_s"], r["m"]["ttc0_s"]
        bad = bool(r["contact"]) or r["grade"] == "UNSAFE"
        if ttc0 >= phys and bad:
            failures.append(_failure_row(r, phys))
        elif ttc0 < phys and r["contact"]:
            unavoidable.append(_failure_row(r, phys))
        alt = lines["ttc_phys_configured_t_lat_s"]
        if bad and (ttc0 >= phys) != (ttc0 >= alt):
            changes.append({"run_id": r["run_id"], "ttc0_s": ttc0, "ttc_phys_s": phys, "ttc_phys_0_05_s": alt})

    def counts(items: Sequence[Mapping], key: str) -> dict:
        return {s: sum(1 for i in items if i[key] == s) for s in SEGMENTS}

    order = lambda i: (FRICTIONS.index(i["friction"]), i["v_cmd"], i["ttc0_s"], i["run_id"])  # noqa: E731
    contacts = [r for r in rows if r.get("m") is not None and r["contact"]]
    return {
        "controller_failures": sorted(failures, key=order),
        "controller_failures_counts": {"primary": counts(failures, "segment"),
                                       "nominal": counts(failures, "segment_nominal")},
        "unsafe_part": pending() if grades_pending else "included",
        "physically_unavoidable": sorted(unavoidable, key=order),
        "physically_unavoidable_counts": {"primary": counts(unavoidable, "segment"),
                                          "nominal": counts(unavoidable, "segment_nominal")},
        # D7: the main count (no in-corridor hit before the first contact), split by class
        "ray_miss_contacts": sum(1 for r in contacts if ray_miss_class(r) in RAY_MISS_COUNTED),
        "ray_miss_contact_runs": sorted(r["run_id"] for r in contacts if ray_miss_class(r) in RAY_MISS_COUNTED),
        "ray_miss_rule": "DEVIATIONS D7: no in-corridor ray hit before the first contact (whole-episode misses "
                         "included); hits in the contact's frame (contact row t - 0.02 s <= t_hit <= contact row t, "
                         "D2 item 6) are counted apart, not in the main count",
        "ray_miss_split": {c: {"n": sum(1 for r in contacts if ray_miss_class(r) == c), "text": RAY_MISS_TEXT[c],
                               "runs": sorted(r["run_id"] for r in contacts if ray_miss_class(r) == c)}
                           for c in RAY_MISS_CLASSES},
        "attribution_changes_with_configured_t_lat": changes,
        "configured_t_lat_s": cfg.t_lat_configured_s,
    }


KNOWLEDGE_EVENTS: Final = (("stop_decision", "stop_decision_t_s"), ("latch", "latch_t_s"))


_RELATION_TEXT: Final = {"before_contact": "接触之前", "same_frame": "同一帧，先后不可分", "after_contact": "接触之后",
                         "no_contact": "无接触", None: None}


def _event_relation(name: str, t: float, hit: float | None, contact: float | None, frame_dt: float) -> dict:
    """One counted knowledge_check event labelled against the first contact row (D2 item 6; no-hit runs only)."""
    if hit is not None:
        relation = None
    elif contact is None:
        relation = "no_contact"
    elif t < contact - frame_dt - EPS:
        relation = "before_contact"
    elif t <= contact + EPS:
        relation = "same_frame"
    else:
        relation = "after_contact"
    return {"event": name, "t_s": t, "relation": relation, "relation_text": _RELATION_TEXT[relation]}


def knowledge_check(rows: Sequence[Mapping], frame_dt: float = 0.02) -> dict:
    """Section 4.4 (d10; 4.9 C15, C21), over all sweep runs: ``first_stop_decision`` or ``stop_latched`` earlier (event
    ``t``) than t_hit or than the pedestrian's start, counting only events before the car's front passes the
    corridor's far edge (no ``first_brake_torque``: the brake at the goal also logs it); with no in-corridor hit, either
    of them counts.  DEVIATIONS D2 item 6: a no-hit run whose counted events all come at or after (first contact row
    t - one frame) is listed apart, 「接触之后」 (the contact row carries the end-of-frame time); those with a counted
    event inside that frame (contact t - 0.02 s <= t <= contact t) are additionally flagged 「同一帧，先后不可分」 and
    counted.  Runs whose speed at the start is < 0.98 v_cmd are listed separately.  No 0.1 m/s rule.

    The run-level split above is unchanged (which runs go to ``runs`` and which to ``after_contact``, and every count).
    Added, output only (DEVIATIONS D2 item 6, reported event by event): every item of ``runs`` and ``after_contact``
    carries ``events``, one entry per counted event (the events that enter ``times``, i.e. stop decision and latch not
    at or after the far edge), in time order, ``{"event", "t_s", "relation", "relation_text"}``.  For a run with no
    in-corridor hit and a contact row, ``relation`` is ``before_contact`` (t < contact t - frame_dt), ``same_frame``
    (contact t - frame_dt <= t <= contact t, a sub-case of D2's "at or after contact t - 0.02 s", flagged 「同一帧，先后不可分」)
    or ``after_contact`` (t > contact t); with no contact row ``no_contact``; for a run with an in-corridor hit
    ``None`` (item 6 applies to no-hit runs only).  A mixed run (one event before contact, one after) stays in ``runs``
    with both events labelled.  Top level: ``events`` (all labelled events, each with ``run_id``, sorted by
    (run_id, t_s)) and ``event_relation_counts`` (before_contact, same_frame, after_contact, no_contact, null)."""
    listed, after_contact, slow = [], [], []
    for r in rows:
        m = r.get("m")
        if m is None:
            continue
        if m["start_speed_low"]:
            slow.append({"run_id": r["run_id"], "v_cmd": r["v_cmd"], "start_speed_m_s": m["start_speed_m_s"]})
        hit, far = m["t_hit_s"], m["front_past_far_edge_t_s"]
        reasons, times, counted = [], [], []
        for name, key in KNOWLEDGE_EVENTS:
            t = m[key]
            if t is None or (far is not None and t >= far):
                continue
            times.append(t)
            counted.append((name, t))
            if t < 0:
                reasons.append(f"{name}_before_start")
            if hit is None:
                reasons.append(f"{name}_without_hit")
            elif t < hit:
                reasons.append(f"{name}_before_hit")
        if not reasons:
            continue
        item = {"run_id": r["run_id"], "set": r["set"], "v_cmd": r["v_cmd"], "friction": r["friction"],
                "ttc0_set_s": r["ttc0_set_s"], "t_hit_s": hit, "stop_decision_t_s": m["stop_decision_t_s"],
                "latch_t_s": m["latch_t_s"], "front_past_far_edge_t_s": far, "contact_t_s": m["contact_t_s"],
                "reasons": reasons}
        no_hit_only = all(x.endswith("_without_hit") for x in reasons)
        contact = m["contact_t_s"]
        item["events"] = [_event_relation(name, t, hit, contact, frame_dt)
                          for name, t in sorted(counted, key=lambda e: e[1])]
        if no_hit_only and contact is not None and min(times) >= contact - frame_dt - EPS:
            same = any(contact - frame_dt - EPS <= t <= contact + EPS for t in times)
            after_contact.append({**item, "text": "接触之后", "same_frame": same,
                                  "same_frame_text": "同一帧，先后不可分" if same else None})
        else:
            listed.append(item)
    flat = sorted(({"run_id": i["run_id"], **e} for i in listed + after_contact for e in i["events"]),
                  key=lambda e: (e["run_id"], e["t_s"]))
    relation_counts = {k: sum(1 for e in flat if e["relation"] == k)
                       for k in ("before_contact", "same_frame", "after_contact", "no_contact")}
    relation_counts["null"] = sum(1 for e in flat if e["relation"] is None)
    return {"count": len(listed), "runs": sorted(listed, key=lambda i: i["run_id"]),
            "after_contact": sorted(after_contact, key=lambda i: i["run_id"]),
            "after_contact_same_frame": sum(1 for i in after_contact if i["same_frame"]),
            "events": flat, "event_relation_counts": relation_counts,
            "start_speed_below_0_98": sorted(slow, key=lambda i: i["run_id"])}


def _gap_pair(r: Mapping) -> tuple[dict | None, dict | None]:
    m = r.get("m")
    return (None, None) if m is None else (m["stop_gap"]["main"], m["stop_gap"]["c_threshold"])


def stop_gap_checks(rows: Sequence[Mapping]) -> dict:
    """DEVIATIONS D6's checks, all list-only (the main reading is 0.1 m/s whatever they show), on every row (sweep,
    gate, brake calibration; a brake-calibration run has no pedestrian_start, so no near edge and no A value).

    * ``replication``: A's value at 0.05 m/s against C's exported ``continuous.stop_front_gap_m`` run by run:
      |difference| > 1e-6 m listed, and every run where one side is null and the other is not; C's
      ``continuous_notes.stop_t_s`` against A's 0.05 stop row the same way.  ``clean`` is True only when nothing is
      listed; until then D6 keeps the 0.1 m/s values out of every table.
    * ``per_run``: both values (0.1, 0.05), their difference (0.1 minus 0.05) and C's value; the max |difference|;
      ``over_0_01_m``: |difference| > 0.01 m; ``one_null``: a value at one threshold and null at the other;
      ``restarted``: the car's speed back at 0.1 m/s or more after the 0.1 m/s stop row (section 1.2: should not
      happen)."""
    per_run, over, one_null, restarted, rep_diff, rep_null, rep_time = [], [], [], [], [], [], []
    n_compared = n_both_null = 0
    max_rep = max_diff = None
    for r in sorted(rows, key=lambda r: r["run_id"]):
        main, at_c = _gap_pair(r)
        a01 = None if main is None else main["gap_m"]
        a005 = None if at_c is None else at_c["gap_m"]
        c005 = r["continuous"].get("stop_front_gap_m")
        base = {"run_id": r["run_id"], "set": r["set"], "friction": r["friction"], "v_cmd": r["v_cmd"],
                "ttc0_set_s": r["ttc0_set_s"]}
        if (a005 is None) != (c005 is None):
            rep_null.append({**base, "a_0_05_m": a005, "c_0_05_m": c005})
        elif a005 is None:
            n_both_null += 1
        else:
            n_compared += 1
            d = a005 - c005
            max_rep = abs(d) if max_rep is None else max(max_rep, abs(d))
            if abs(d) > STOP_REPLICATION_TOL_M:
                rep_diff.append({**base, "a_0_05_m": a005, "c_0_05_m": c005, "diff_m": d})
        c_t = r["continuous_notes"].get("stop_t_s") if r.get("continuous_notes") else None
        a_t = None if at_c is None else at_c["stop_row_t_s"]
        if r.get("m") is not None and ((a_t is None) != (c_t is None)
                                       or (a_t is not None and abs(a_t - c_t) > STOP_REPLICATION_TOL_M)):
            rep_time.append({**base, "a_stop_row_t_s": a_t, "c_stop_t_s": c_t})
        if r.get("m") is None:
            continue
        diff = None if a01 is None or a005 is None else a01 - a005
        if diff is not None:
            max_diff = abs(diff) if max_diff is None else max(max_diff, abs(diff))
        item = {**base, "gap_0_1_m": a01, "gap_0_05_m": a005, "gap_0_05_c_m": c005, "diff_0_1_minus_0_05_m": diff,
                "stop_t_0_1_s": main["stop_t_s"], "stop_t_0_05_s": at_c["stop_t_s"],
                "near_edge_source": main["near_edge_source"]}
        per_run.append(item)
        if diff is not None and abs(diff) > STOP_THRESHOLD_LIST_M + EPS:
            over.append(item)
        if (a01 is None) != (a005 is None):
            one_null.append(item)
        if main["restarted"]:
            restarted.append({**base, "stop_t_0_1_s": main["stop_t_s"],
                              "max_speed_after_m_s": main["max_speed_after_m_s"]})
    clean = not (rep_diff or rep_null or rep_time)
    return {
        "rule": "DEVIATIONS D6: stop row = first telemetry row at or after the first stop_latched with car speed below "
                "the threshold; gap = near edge (pedestrian_start.s_ref) - (route coordinate of the centre + 2.1 m); "
                "main 0.1 m/s (V_STOP), 0.05 m/s (C's tool) alongside; no >= 1.0 s hold",
        "main_threshold_m_s": STOP_SPEED_M_S, "alongside_threshold_m_s": C_STOPPED_M_S,
        "replication": {"tolerance_m": STOP_REPLICATION_TOL_M, "n_compared": n_compared, "n_both_null": n_both_null,
                        "max_abs_diff_m": max_rep, "over_tolerance": rep_diff, "null_mismatch": rep_null,
                        "stop_time_mismatch": rep_time, "clean": clean},
        "n_runs": len(per_run),
        "n_with_value": {"0.1": sum(1 for x in per_run if x["gap_0_1_m"] is not None),
                         "0.05": sum(1 for x in per_run if x["gap_0_05_m"] is not None)},
        "max_abs_diff_0_1_minus_0_05_m": max_diff,
        "list_tolerance_m": STOP_THRESHOLD_LIST_M,
        "over_0_01_m": over, "one_null": one_null, "restarted": restarted,
        "per_run": per_run,
    }


# ---------- A17b: the D6 restart listing, what the car did while its speed was back at 0.1 m/s or more ----------


def rebound_motion(frames: Sequence[Frame], stop_row_frame: int, psi_deg: float,
                   threshold: float = STOP_SPEED_M_S) -> dict | None:
    """For a run whose car speed is back at ``threshold`` or more after its stop row (D6's ``restarted``), from the
    telemetry rows (car centre ``car_x`` / ``car_z``, the car/chassis centre of mass):

    * ``interval``: from the stop row to the last later row at ``threshold`` or more (both included);
    * ``above``: the rows at ``threshold`` or more after the stop row (first, last, how many, the span last - first,
      the peak speed);
    * ``max_planar_from_stop_mm``: the largest planar distance of a row in ``interval`` from the stop row's position;
    * ``max_planar_above_mm``: the largest planar distance of a row in ``above`` (first to last) from the row just
      before the first one (the motion while the speed reads ``threshold`` or more);
    * ``max_lateral_from_stop_mm``: the largest distance across the route (``x cos psi - z sin psi``) from the stop
      row's position over ``interval``; ``lateral_share_at_max_from_stop``: |across| / planar distance at the row of
      ``max_planar_from_stop_mm`` (1.0 when that distance is 0);
    * ``max_route_forward_mm`` / ``max_route_forward_to_end_mm``: the largest route-axis advance
      (``x sin psi + z cos psi``) over the stop row's, within ``interval`` / up to the episode's last row (<= 0: the
      car never moved forward of where it stopped).
    None when no later row reaches ``threshold``."""
    i0 = _row_of_frame(frames, stop_row_frame)
    if i0 is None:
        raise Wp8v2Error(f"no telemetry row for the stop frame {stop_row_frame}")
    above = [i for i in range(i0 + 1, len(frames)) if frames[i].car_speed >= threshold - EPS]
    if not above:
        return None
    sin_h, cos_h = math.sin(math.radians(psi_deg)), math.cos(math.radians(psi_deg))
    a, b = above[0], above[-1]
    stop = frames[i0]

    def planar(f: Frame, g: Frame) -> float:
        return math.hypot(f.car_x - g.car_x, f.car_z - g.car_z)

    def ahead(f: Frame) -> float:
        return (f.car_x - stop.car_x) * sin_h + (f.car_z - stop.car_z) * cos_h

    def across(f: Frame) -> float:
        return (f.car_x - stop.car_x) * cos_h - (f.car_z - stop.car_z) * sin_h

    far = max(range(i0, b + 1), key=lambda i: planar(frames[i], stop))
    far_d = planar(frames[far], stop)

    return {
        "threshold_m_s": threshold,
        "stop_row_t_s": stop.t,
        "interval": {"from_t_s": stop.t, "to_t_s": frames[b].t, "rows": b - i0 + 1},
        "above": {"first_t_s": frames[a].t, "last_t_s": frames[b].t, "rows": len(above),
                  "span_s": frames[b].t - frames[a].t, "peak_m_s": max(frames[i].car_speed for i in above)},
        "max_planar_from_stop_mm": 1000 * max(planar(frames[i], stop) for i in range(i0, b + 1)),
        "max_planar_above_mm": 1000 * max(planar(frames[i], frames[a - 1]) for i in range(a - 1, b + 1)),
        "max_lateral_from_stop_mm": 1000 * max(abs(across(frames[i])) for i in range(i0, b + 1)),
        "lateral_share_at_max_from_stop": 1.0 if far_d == 0 else abs(across(frames[far])) / far_d,
        "max_route_forward_mm": 1000 * max(ahead(frames[i]) for i in range(i0, b + 1)),
        "max_route_forward_to_end_mm": 1000 * max(ahead(f) for f in frames[i0:]),
    }


def actuator_window(steps: Sequence[Mapping], t_from: float, t_to: float | None, frame_dt: float = 0.02) -> dict:
    """``actuator_steps.jsonl`` frame lines (``t`` = end of the frame, ``max_abs`` = the largest |value| of each
    channel over the frame's steps) from ``t_from`` to ``t_to`` (None: the last line), both included: the largest
    motor torque of the four wheels, the smallest of the four brake torques (each a per-frame max |value|), the
    frames counted.  Every frame of the window must be there (one line per ``frame_dt``)."""
    lines = [x for x in steps if x.get("type") == "frame"]
    last = max(_num(x["t"], "actuator t") for x in lines)
    t_to = last if t_to is None else t_to
    mine = [x for x in lines if t_from - 1e-6 <= x["t"] <= t_to + 1e-6]
    want = round((t_to - t_from) / frame_dt) + 1
    if len(mine) != want:
        raise Wp8v2Error(f"actuator_steps: {len(mine)} frames from {t_from} to {t_to}, not {want}")
    motor = [_num(v, k) for x in mine for k, v in x["max_abs"].items() if "_motor_" in k]
    brake = [_num(v, k) for x in mine for k, v in x["max_abs"].items() if "_brake_" in k]
    if len(motor) != 4 * want or len(brake) != 4 * want:
        raise Wp8v2Error("actuator_steps: not four motor and four brake channels per frame")
    return {"from_t_s": t_from, "to_t_s": t_to, "frames": want, "motor_max_abs_nm": max(motor),
            "brake_min_nm": min(brake)}


def stop_gap_for_tables(r: Mapping, clean: bool) -> dict:
    """The stop gap a table shows (D6): the 0.1 m/s value (A) as ``stop_front_gap_m`` when the 0.05 replication is
    clean, else None with ``stop_front_gap_held``; C's 0.05 m/s value alongside, labelled."""
    main, _ = _gap_pair(r)
    value = None if main is None else main["gap_m"]
    return {"stop_front_gap_m": value if clean else None,
            "stop_front_gap_held": None if clean else "held: the 0.05 m/s replication of C's values is not clean (D6)",
            "stop_front_gap_0_05_c_m": r["continuous"].get("stop_front_gap_m")}


def latch_cleared_runs(rows: Sequence[Mapping]) -> list[dict]:
    """C19 / section 3.5: sweep runs with a ``latch_cleared`` event (the v2 latch is sticky), listed."""
    return [{"run_id": r["run_id"], "set": r["set"], "v_cmd": r["v_cmd"], "friction": r["friction"],
             "ttc0_set_s": r["ttc0_set_s"], "latch_cleared": r["m"]["latch_cleared"]}
            for r in sorted(rows, key=lambda r: r["run_id"]) if r.get("m") is not None and r["m"]["latch_cleared"]]


# ---------- section 4.5: kept apart ----------


def _diff(m: Mapping | None, key: str) -> float | None:
    if m is None or m[key] is None or m["predicted_hit_s"] is None:
        return None
    return m[key] - m["predicted_hit_s"]


def reference_report(rows: Sequence[Mapping], stop_clean: bool = True) -> list[dict]:
    """Section 4.5 item 2: per friction and speed the before and after references, never in a boundary: contact,
    grade, t_hit, latch time, where the car stopped; and, per reference run (DEVIATIONS D2 item 15, apart from the grid
    runs), t_det,geom, the predicted hit time and the measured-minus-predicted differences.  Where the car stopped:
    DEVIATIONS D6, the 0.1 m/s value (held while ``stop_clean`` is False) with C's 0.05 m/s value alongside
    (``stop_gap_for_tables``); ``brake_front_gap_m`` is C's (section 4.1 onset, about 0.016 s late, D6)."""
    out = []
    for r in sorted(rows, key=lambda r: (FRICTIONS.index(r["friction"]), r["v_cmd"], r["side"] != "before")):
        m = r.get("m")
        out.append({
            "run_id": r["run_id"], "friction": r["friction"], "v_cmd": r["v_cmd"], "side": r["side"],
            "ttc0_set_s": r["ttc0_set_s"], "ttc0_s": None if m is None else m["ttc0_s"],
            "segment": None if m is None else m["segment"], "critical": None if m is None else m["critical"],
            "contact": r["contact"], "grade": r["grade"], "grade_state": r["grade_state"],
            "t_hit_s": None if m is None else m["t_hit_s"], "latch_t_s": None if m is None else m["latch_t_s"],
            "t_det_geom_s": None if m is None else m["t_det_geom_s"],
            "t_det_geom_status": None if m is None else m["t_det_geom_status"],
            "predicted_hit_s": None if m is None else m["predicted_hit_s"],
            "predicted_no_hit": None if m is None else m["predicted_no_hit"],
            "t_hit_minus_predicted_s": _diff(m, "t_hit_s"),
            "t_det_geom_minus_predicted_s": _diff(m, "t_det_geom_s"),
            "brake_front_gap_m": r["continuous"].get("brake_front_gap_m"),
            **stop_gap_for_tables(r, stop_clean),
        })
    return out


def friction_comparison(series: Mapping[str, Mapping], controller: str) -> list[dict]:
    """Section 4.5 item 3: at 5 and 10 m/s only, dry, wet and mud side by side; no cross-speed comparison, no
    interpolation, no test."""
    out = []
    for v in WET_MUD_SPEEDS:
        row = {"v_cmd": v}
        for friction in FRICTIONS:
            s = series.get(series_key(controller, friction, v))
            if s is None:
                row[friction] = {"status": "absent"}
                continue
            if s["status"] != "analysed":
                row[friction] = {"status": s["status"], "text": s.get("text")}
                continue
            b = s["boundaries"]["primary"]
            row[friction] = {
                "status": "analysed",
                "ttc_contact": b["contact"]["text"],
                "ttc_safe": pending() if "pending" in b["safe"] else b["safe"]["text"],
                "ttc_safe_or_marginal": pending() if "pending" in b["safe_or_marginal"] else b["safe_or_marginal"]["text"],
                "ttc_phys_s": s["lines"]["ttc_phys_s"], "ttc_env_s": s["lines"]["ttc_env_s"],
                "gap_contact": s["gaps"]["primary"]["contact"], "gap_safe": s["gaps"]["primary"]["safe"],
                "gap_safe_or_marginal": s["gaps"]["primary"]["safe_or_marginal"],
                **s["calibration"],
                "a_max_assumed_target": friction != "dry",
            }
        out.append(row)
    return out


# ---------- C's export (exporter 685ae30a) and the list-only checks of round 7 ----------

EXPORT_SCHEMA: Final = "isarc27-v4-wp8v2-runs/v1"
GRID_SCHEMA: Final = "isarc27-v4-wp8v2-grid/v1"
DENSIFY_SCHEMA: Final = "isarc27-v4-wp8v2-densify-plan/v1"
CALIBRATION_SCHEMA: Final = "isarc27-v4-wp8v2-calibration/v1"
TYRE_TOL: Final = 1e-9  # tyre_scale equal to calibration.json's series value
YAW_C_VS_A_TOL_DEG: Final = 1e-6  # C's first_row_minus_block_deg vs A's D1 value
CAL_FILE_TOL_M_S2: Final = 1e-6  # calibration.json's median vs A's own median


HEADER_REQUIRED: Final = ("counts", "harness_failed", "unmeasurable", "telemetry_columns", "telemetry_sources")
COUNTS_REQUIRED: Final = ("runs", "by_set", "harness_failed", "unmeasurable")


def _schema(doc: Mapping, want: str, what: str) -> None:
    if not isinstance(doc, Mapping) or doc.get("schema_version") != want:
        got = doc.get("schema_version") if isinstance(doc, Mapping) else type(doc).__name__
        raise Wp8v2Error(f"{what}: schema_version {got!r}, not {want!r}")


def _registration(value, what: str) -> None:
    if value != SPEC_SHA256:
        raise Wp8v2Error(f"{what}: registration {value!r}, not the frozen WP8-sweep-v2.md {SPEC_SHA256}")


def _series_set(items: Iterable[Mapping] | None, what: str) -> set[tuple[str, float]]:
    return {(s["friction"], float(_num(s["v_cmd"], f"{what} v_cmd"))) for s in (items or ())}


def read_inputs(export: Mapping, grid: Mapping, densify: Mapping, calibration_doc: Mapping,
                shas: Mapping[str, str] | None = None, cfg: Section3 | None = None) -> dict:
    """C's four files (already parsed) as ``analyse``'s inputs, nothing edited by hand.

    ``export``: ``wp8v2-runs.json`` (``schema_version`` ``isarc27-v4-wp8v2-runs/v1``; header keys plus ``runs``);
    ``grid``: ``grid.json`` (its ``cells`` are the plan, cut cells included with their step); ``densify``:
    ``densify-plan.json`` (its ``series`` are the densify plan; ``planned_launches`` and ``launch_count`` checked for
    consistency); ``calibration_doc``: ``calibration.json``.  Refused: another schema or registration, a run count or
    harness-failed list or count that differs from the header, an unmeasurable count other than its list (or an
    unmeasurable run among the records), a header without ``counts`` (runs, by_set, harness_failed, unmeasurable),
    ``harness_failed``, ``unmeasurable``, ``telemetry_columns`` or ``telemetry_sources``, telemetry_sources keys other
    than the telemetry_columns keys, calibration failed-series lists that differ between the files, a grid cell whose
    ``calibration_failed`` disagrees with them, and (with ``shas``, the files' sha256 under ``export``, ``grid``,
    ``densify_plan``, ``calibration``) files other than the ones the export header names.  ``cfg`` (default
    ``Section3()``) gets the header's telemetry names."""
    _schema(export, EXPORT_SCHEMA, "export")
    _schema(grid, GRID_SCHEMA, "grid.json")
    _schema(densify, DENSIFY_SCHEMA, "densify-plan.json")
    _schema(calibration_doc, CALIBRATION_SCHEMA, "calibration.json")
    _registration(export.get("registration"), "export")
    _registration(grid.get("registration"), "grid.json")
    _registration(densify.get("registration_sha256"), "densify-plan.json")
    _registration(calibration_doc.get("registration_sha256"), "calibration.json")
    runs = export.get("runs")
    if not isinstance(runs, list):
        raise Wp8v2Error("export: no runs list")
    header = {k: v for k, v in export.items() if k != "runs"}
    absent = [k for k in HEADER_REQUIRED if k not in header]
    if absent:
        raise Wp8v2Error(f"export header without {absent} (the reader relies on {list(HEADER_REQUIRED)})")
    counts = header["counts"]
    if not isinstance(counts, Mapping) or [k for k in COUNTS_REQUIRED if k not in counts]:
        raise Wp8v2Error(f"export header counts needs {list(COUNTS_REQUIRED)}")
    if not isinstance(header["harness_failed"], list) or not isinstance(header["unmeasurable"], list):
        raise Wp8v2Error("export header harness_failed and unmeasurable must be lists")
    if counts["runs"] != len(runs):
        raise Wp8v2Error(f"export: header counts {counts['runs']} runs, the file holds {len(runs)}")
    by_set = {}
    for r in runs:
        by_set[r.get("set")] = by_set.get(r.get("set"), 0) + 1
    if not isinstance(counts["by_set"], Mapping) or dict(counts["by_set"]) != by_set:
        raise Wp8v2Error(f"export: header counts by set {counts['by_set']}, the file holds {by_set}")
    listed = sorted(str(h.get("run_id")) if isinstance(h, Mapping) else repr(h) for h in header["harness_failed"])
    flagged = sorted(str(r.get("run_id")) for r in runs if r.get("harness_failed"))
    if listed != flagged or counts["harness_failed"] != len(flagged):
        raise Wp8v2Error(f"export: header harness_failed {listed} (count {counts['harness_failed']}), records "
                         f"flagged {flagged}")
    unmeasurable = [str(u.get("run_id")) if isinstance(u, Mapping) else repr(u) for u in header["unmeasurable"]]
    if counts["unmeasurable"] != len(unmeasurable):
        raise Wp8v2Error(f"export: header counts {counts['unmeasurable']} unmeasurable, the list holds "
                         f"{len(unmeasurable)}")
    left_in = sorted(set(unmeasurable) & {str(r.get("run_id")) for r in runs})
    if left_in:
        raise Wp8v2Error(f"export: unmeasurable runs {left_in} are also among the records (they are left out)")
    columns, sources = header["telemetry_columns"], header["telemetry_sources"]
    if not isinstance(sources, Mapping) or not isinstance(columns, Mapping) or set(sources) != set(columns):
        shown = sorted(sources) if isinstance(sources, Mapping) else sources
        raise Wp8v2Error(f"export header telemetry_sources keys {shown} are not the telemetry_columns keys")
    failed_sets = {
        "calibration.json": _series_set(calibration_doc.get("failed_series"), "calibration.json failed_series"),
        "export header": _series_set((header.get("calibration") or {}).get("failed_series"), "export failed_series"),
        "grid.json": _series_set((grid.get("calibration") or {}).get("failed_series"), "grid failed_series"),
    }
    if len({frozenset(s) for s in failed_sets.values()}) != 1:
        raise Wp8v2Error(f"calibration failed series differ between the files: {failed_sets}")
    if shas is not None:
        pairs = [("grid.json", shas["grid"], header.get("grid")),
                 ("densify-plan.json", shas["densify_plan"], header.get("densify_plan")),
                 ("calibration.json", shas["calibration"], (header.get("calibration") or {}).get("sha256")),
                 ("calibration.json (grid.json's)", shas["calibration"], (grid.get("calibration") or {}).get("sha256")),
                 ("calibration.json (densify-plan.json's)", shas["calibration"],
                  (densify.get("calibration") or {}).get("sha256"))]
        for what, have, named in pairs:
            if have != named:
                raise Wp8v2Error(f"{what}: sha256 {have}, but the export names {named}")
    series = densify.get("series")
    if not isinstance(series, list):
        raise Wp8v2Error("densify-plan.json: no series list")
    launch_count = densify.get("launch_count") or {}
    n_cells = sum(len(s.get("cells") or ()) for s in series)
    if launch_count and launch_count.get("densify") != n_cells:
        raise Wp8v2Error(f"densify-plan.json: launch_count densify {launch_count.get('densify')}, "
                         f"series hold {n_cells}")
    if densify.get("planned_launches") is not None and densify["planned_launches"] != sum(launch_count.values()):
        raise Wp8v2Error(f"densify-plan.json: planned_launches {densify['planned_launches']} is not the sum of "
                         f"launch_count {launch_count}")
    cells = grid.get("cells")
    if not isinstance(cells, list):
        raise Wp8v2Error("grid.json: no cells list")
    failed = failed_sets["calibration.json"]
    for c in cells:
        if not isinstance(c, Mapping):
            raise Wp8v2Error(f"grid.json cell {c!r} is not a mapping")
        flag = c.get("calibration_failed")
        if not isinstance(flag, bool):
            raise Wp8v2Error(f"grid.json cell {c.get('item_id')}: calibration_failed {flag!r} is not true or false")
        key = (c.get("friction"), float(_num(c.get("v_cmd"), "grid.json cell v_cmd")))
        if flag != (key in failed):
            raise Wp8v2Error(f"grid.json cell {c.get('item_id')}: calibration_failed {flag}, but the failed series "
                             f"are {sorted(failed)}")
    base = cfg or Section3()
    cfg_out = replace(base, telemetry=telemetry_fields_from_header(header))
    summary = {
        "schema_version": header["schema_version"], "registration": header["registration"],
        "git_head": (header.get("provenance") or {}).get("git_head"), "counts": counts,
        "telemetry_columns": dict(header["telemetry_columns"]),
        "telemetry_sources": dict(header["telemetry_sources"]), "unmeasurable": unmeasurable,
        "continuous_sources": dict(header.get("continuous_sources") or {}),
        "files_sha256": None if shas is None else dict(shas),
        "grid_cells": len(cells), "densify_series": len(series), "densify_cells": n_cells,
        "planned_launches": densify.get("planned_launches"), "launch_count": dict(launch_count),
        "calibration_failed_series": sorted([f, v] for f, v in failed_sets["calibration.json"]),
    }
    return {"header": header, "runs": runs, "cfg": cfg_out, "plan": cells, "densify_plan": series,
            "calibration_file": calibration_doc, "summary": summary}


def load_inputs(export_path: Path | str, grid_path: Path | str, densify_path: Path | str,
                calibration_path: Path | str, cfg: Section3 | None = None) -> dict:
    """``read_inputs`` on the four files, with their sha256 checked against the export header."""
    docs, shas = {}, {}
    for key, path in (("export", export_path), ("grid", grid_path), ("densify_plan", densify_path),
                      ("calibration", calibration_path)):
        data = Path(path).read_bytes()
        shas[key] = hashlib.sha256(data).hexdigest()
        docs[key] = json.loads(data)
    return read_inputs(docs["export"], docs["grid"], docs["densify_plan"], docs["calibration"], shas, cfg)


def recorded_speed_listing(rows: Sequence[Mapping]) -> dict:
    """Beside the C1 start-frame cross-check (position difference, which decides): the first frame where the recorded
    ``ped_speed`` column exceeds 0.05 m/s.  Runs whose two frames differ by 1 frame or more (C1's own listing
    tolerance), or where only one of the two exists, are listed; nothing else uses the recorded column."""
    have = [r for r in rows if r.get("m") is not None and (r["m"]["start_frame_recorded_speed"] is not None
                                                           or r["m"]["ped_speed_recorded_at_c1_m_s"] is not None)]
    listed = []
    for r in sorted(have, key=lambda r: r["run_id"]):
        m = r["m"]
        diff = m["start_frame_recorded_minus_c1"]
        if diff is None or abs(diff) >= START_FRAME_LIST_FRAMES:
            listed.append({"run_id": r["run_id"], "c1_frame": m["start_frame_speed"],
                           "recorded_frame": m["start_frame_recorded_speed"], "diff_frames": diff,
                           "ped_speed_c1_m_s": m["ped_speed_c1_m_s"],
                           "ped_speed_recorded_at_c1_m_s": m["ped_speed_recorded_at_c1_m_s"]})
    return {"rule": "C1 decides (position difference); the recorded ped_speed column is listed only",
            "tolerance_frames": START_FRAME_LIST_FRAMES, "n_compared": len(have), "listed": listed}


def _is_num(x) -> bool:
    """A finite real (not a bool): what the list-only checks accept as a number; anything else is listed."""
    return not isinstance(x, bool) and isinstance(x, (int, float)) and math.isfinite(x)


def unused_event_types(runs: Sequence[Mapping], cfg: Section3) -> dict:
    """Event ``type``s present in a run's ``events`` that no rule of this module reads (``EventFields.read_types``):
    per run_id the sorted unused types (runs with none left out), and per type the number of runs and of events.
    Listed only; nothing is refused: an ``events`` that is not a list, an event that is not a mapping or a ``type``
    that is not a string goes to ``malformed``."""
    read = set(cfg.events.read_types())
    per_run, n_runs, n_events, malformed = {}, {}, {}, []
    for r in runs:
        rid = str(r.get("run_id")) if isinstance(r, Mapping) else repr(r)
        events = r.get("events") if isinstance(r, Mapping) else None
        if events is None:
            events = ()
        if not isinstance(events, (list, tuple)):
            malformed.append({"run_id": rid, "problem": "events is not a list"})
            continue
        mine = set()
        for k, e in enumerate(events):
            if not isinstance(e, Mapping):
                malformed.append({"run_id": rid, "index": k, "problem": "event is not a mapping"})
                continue
            kind = e.get(cfg.events.kind)
            if not isinstance(kind, str):
                malformed.append({"run_id": rid, "index": k, "problem": f"event type {kind!r} is not a string"})
                continue
            if kind in read:
                continue
            mine.add(kind)
            n_events[kind] = n_events.get(kind, 0) + 1
        for kind in mine:
            n_runs[kind] = n_runs.get(kind, 0) + 1
        if mine:
            per_run[rid] = sorted(mine)
    return {"read_types": sorted(read), "per_run": dict(sorted(per_run.items())),
            "counts": {k: {"runs": n_runs[k], "events": n_events[k]} for k in sorted(n_runs)}, "malformed": malformed}


def _calibration_scales(calibration_file: Mapping | None) -> tuple[dict[tuple[str, float], object], list[dict]]:
    """calibration.json's (friction, v_cmd) -> tyre_scale, and its malformed series (listed by the caller)."""
    out, bad = {}, []
    series = (calibration_file or {}).get("series") if isinstance(calibration_file, Mapping) else None
    if calibration_file is not None and not isinstance(series, (list, tuple)):
        return out, [{"kind": "calibration_series", "id": None, "problem": "calibration.json has no series list"}]
    for k, s in enumerate(series or ()):
        if not isinstance(s, Mapping) or s.get("friction") not in ("wet", "mud") or not _is_num(s.get("v_cmd")):
            bad.append({"kind": "calibration_series", "id": k, "series": s if isinstance(s, Mapping) else repr(s),
                        "problem": "calibration.json series without a wet / mud friction and a numeric v_cmd"})
            continue
        out[(s["friction"], float(s["v_cmd"]))] = s.get("tyre_scale")
    return out, bad


def tyre_scale_check(runs: Sequence[Mapping], calibration_file: Mapping | None, plan: Sequence[Mapping] | None = None,
                     densify_plan: Sequence[Mapping] | None = None) -> list[dict]:
    """The tyre friction scale, list only (nothing refused).  C's format is one scalar per record, ``tyre_scale`` (item
    ``meta.tyre_scale``; in Unity ``runtime_options.vehicle.tyre_friction_scale``), so "four wheels the same" holds by
    construction.  Dry: 1.0; wet / mud: equal (1e-9) to calibration.json's ``tyre_scale`` of that (friction, v_cmd).
    Every run is checked (a missing ``tyre_scale`` is listed); grid cells and densify series are compared the same way
    where they carry one.  Malformed values (a tyre_scale or v_cmd that is not a number, an unknown friction, a
    malformed calibration.json series) are listed too.  Returns the problems, empty when all is well."""
    scales, problems = _calibration_scales(calibration_file)

    def check(kind: str, ident, item, missing_listed: bool) -> None:
        if not isinstance(item, Mapping):
            problems.append({"kind": kind, "id": ident, "problem": "not a mapping"})
            return
        friction, v, value = item.get("friction"), item.get("v_cmd"), item.get("tyre_scale")
        base = {"kind": kind, "id": ident, "friction": friction, "v_cmd": v, "tyre_scale": value}
        if value is None:
            if missing_listed:
                problems.append({**base, "expected": None, "problem": "missing tyre_scale"})
            return
        if not _is_num(value):
            problems.append({**base, "expected": None, "problem": "tyre_scale is not a finite number"})
            return
        if friction == "dry":
            expected = 1.0
        elif friction in ("wet", "mud"):
            if not _is_num(v):
                problems.append({**base, "expected": None, "problem": "v_cmd is not a number"})
                return
            expected = scales.get((friction, float(v)))
            if not _is_num(expected):
                problems.append({**base, "expected": expected,
                                 "problem": "no calibration.json tyre_scale for the series"})
                return
        else:
            problems.append({**base, "expected": None, "problem": f"unknown friction {friction!r}"})
            return
        if abs(value - expected) > TYRE_TOL:
            problems.append({**base, "expected": expected,
                             "problem": "dry tyre_scale is not 1.0" if friction == "dry"
                             else "tyre_scale differs from calibration.json"})

    for r in runs:
        check("run", r.get("run_id") if isinstance(r, Mapping) else None, r, True)
    for c in plan or ():
        check("grid_cell", c.get("item_id") if isinstance(c, Mapping) else None, c, False)
    for s in densify_plan or ():
        check("densify_series", None, s, False)
    return problems


def car_yaw_c_vs_a(rows: Sequence[Mapping]) -> dict:
    """C's own ``cross_checks.car_yaw_deg.first_row_minus_block_deg`` against A's D1 check
    (``yaw_first_row_minus_block_deg``) on every measured row (sweep and gate): differences over 1e-6 deg (wrapped),
    rows where only one side has a value, and C values that are not numbers or not where expected, are listed."""
    listed, n = [], 0
    for r in sorted(rows, key=lambda r: r["run_id"]):
        m = r.get("m")
        if m is None:
            continue
        checks = r.get("cross_checks")
        block = checks.get("car_yaw_deg") if isinstance(checks, Mapping) else None
        if (checks is not None and not isinstance(checks, Mapping)) or (block is not None
                                                                        and not isinstance(block, Mapping)):
            listed.append({"run_id": r["run_id"], "c_deg": None, "a_deg": m["yaw_first_row_minus_block_deg"],
                           "problem": "cross_checks.car_yaw_deg is not a mapping"})
            continue
        c = None if block is None else block.get("first_row_minus_block_deg")
        a = m["yaw_first_row_minus_block_deg"]
        if c is None and a is None:
            continue
        if c is not None and not _is_num(c):
            listed.append({"run_id": r["run_id"], "c_deg": c, "a_deg": a, "problem": "C's value is not a number"})
            continue
        if c is None or a is None:
            listed.append({"run_id": r["run_id"], "c_deg": c, "a_deg": a, "problem": "only one side has a value"})
            continue
        n += 1
        diff = wrap_deg(c - a)
        if abs(diff) > YAW_C_VS_A_TOL_DEG:
            listed.append({"run_id": r["run_id"], "c_deg": c, "a_deg": a, "diff_deg": diff,
                           "problem": "differ by more than 1e-6 deg"})
    return {"tolerance_deg": YAW_C_VS_A_TOL_DEG, "n_compared": n, "listed": listed}


def calibration_file_crosscheck(cal: Mapping, calibration_file: Mapping | None) -> dict | None:
    """calibration.json's wet / mud series (C's pass and median) against A's own section 4.3 calibration: series
    whose pass differs, whose medians differ by more than 1e-6 m/s2, that one side lacks, or whose fields are malformed
    (no wet / mud friction, v_cmd or median not a number, pass not a bool) are listed (A's result is the one used)."""
    if calibration_file is None:
        return None
    listed, theirs = [], {}
    series = calibration_file.get("series") if isinstance(calibration_file, Mapping) else None
    if not isinstance(series, (list, tuple)):
        return {"tolerance_m_s2": CAL_FILE_TOL_M_S2, "listed": [{"series": None, "problem": "no series list"}]}
    for k, s in enumerate(series):
        if not isinstance(s, Mapping) or s.get("friction") not in ("wet", "mud") or not _is_num(s.get("v_cmd")):
            listed.append({"series": k, "problem": "malformed series (friction / v_cmd)"})
            continue
        theirs[(s["friction"], float(s["v_cmd"]))] = s
    for key, mine in sorted(cal["wet_mud"].items()):
        s = theirs.pop((mine["friction"], float(mine["v_cmd"])), None)
        if s is None:
            listed.append({"series": key, "problem": "not in calibration.json"})
            continue
        if not isinstance(s.get("pass"), bool):
            listed.append({"series": key, "problem": "pass is not a bool", "c_pass": s.get("pass")})
        elif s["pass"] != (mine["status"] == "passed"):
            listed.append({"series": key, "problem": "pass differs", "c_pass": s.get("pass"),
                           "a_status": mine["status"]})
        cm, am = s.get("median"), mine["a_max_m_s2"]
        if cm is not None and not _is_num(cm):
            listed.append({"series": key, "problem": "median is not a number", "c_median_m_s2": cm})
        elif (cm is None) != (am is None) or (cm is not None and abs(cm - am) > CAL_FILE_TOL_M_S2):
            listed.append({"series": key, "problem": "median differs", "c_median_m_s2": cm, "a_median_m_s2": am})
    for (friction, v) in sorted(theirs):
        listed.append({"series": f"{friction}/{v:g}", "problem": "not in A's calibration"})
    return {"tolerance_m_s2": CAL_FILE_TOL_M_S2, "listed": listed}


def analyse_export(inputs: Mapping, params: Mapping, frozen_dry_a_max: Mapping | None = None,
                   predicted_hit: Callable[[float, float], float | None] | None = registered_t_hit) -> dict:
    """``analyse`` on ``read_inputs`` / ``load_inputs`` output (one controller, rays_only), with the export's summary
    under ``export``."""
    result = analyse(inputs["runs"], params, inputs["plan"], inputs["densify_plan"], inputs["cfg"], frozen_dry_a_max,
                     predicted_hit, calibration_file=inputs["calibration_file"])
    result["export"] = _r(inputs["summary"])
    return result


# ---------- the whole section ----------


MEASURED_SCHEMA: Final = "isarc27-wp8v2-measured/v1"


def measure_runs(runs: Sequence[Mapping], cfg: Section3 = Section3()) -> dict:
    """The frames stage of ``analyse``: everything that reads a run's telemetry rows or event stream, so that the rows
    stage (``analyse_measured``) needs neither.  ``rows``: ``run_row`` of every run (sweep and gate runs with their
    ``measure_run`` quantities, the D6 stop gaps included); ``calibration_runs``: ``calibration_measure`` of every
    brake-calibration run; ``unused_event_types``: the list-only event check.  JSON-able without rounding, so a
    stored copy (``json.dumps`` / ``json.loads``) gives the same analysis as the one-shot ``analyse``."""
    return {"schema_version": MEASURED_SCHEMA,
            "rows": [run_row(r, cfg) for r in runs],
            "calibration_runs": [calibration_measure(r, cfg) for r in runs if r.get("set") == BRAKE_CAL],
            "unused_event_types": unused_event_types(runs, cfg)}


def analyse(
    runs: Sequence[Mapping], params: Mapping, plan: Sequence[Mapping] | None, densify_plan: Sequence[Mapping] | None,
    cfg: Section3 = Section3(), frozen_dry_a_max: Mapping | None = None,
    predicted_hit: Callable[[float, float], float | None] | None = registered_t_hit,
    calibration_file: Mapping | None = None,
) -> dict:
    """Section 4 on one controller's runs: ``analyse_measured(measure_runs(runs, cfg), ...)``.

    ``params``: ``safety_params.json``'s ``vehicle_pedestrian`` (T_R, A, D0).  ``plan``: the grid table's cells
    (``set`` coarse | reference, ``friction``, ``v_cmd``, ``ttc0_set_s``, optional ``seed``, ``side``), the four 3.63 s
    cells included; ``densify_plan``: ``densify-plan.json``, one entry per series with its status (``densify_status``).
    Both are required (C20).  ``frozen_dry_a_max``: speed -> the frozen part's three dry calibration a_max (needed unless
    dry is recalibrated).  ``predicted_hit``: the predicted detection time ``f(v, ttc0)``, called at each run's measured
    TTC_0 (4.9 (iv)); by default the registered ``wp8v2_rays.py`` ``t_hit`` (``registered_t_hit``); a None result means
    no hit predicted; ``predicted_hit=None`` skips the comparison.  ``calibration_file``: C's ``calibration.json``
    (the tyre_scale check's wet / mud values and ``calibration_file_crosscheck``); without it every wet / mud
    tyre_scale is listed as having no calibration series.  List-only outputs (round 7): ``unused_event_types``,
    ``tyre_scale_problems``, ``cross_checks.car_yaw_c_vs_a``, ``calibration_file_crosscheck``; D6:
    ``stop_gap_d6``."""
    return analyse_measured(measure_runs(runs, cfg), params, plan, densify_plan, cfg, frozen_dry_a_max, predicted_hit,
                            calibration_file)


def analyse_measured(
    stage: Mapping, params: Mapping, plan: Sequence[Mapping] | None, densify_plan: Sequence[Mapping] | None,
    cfg: Section3 = Section3(), frozen_dry_a_max: Mapping | None = None,
    predicted_hit: Callable[[float, float], float | None] | None = registered_t_hit,
    calibration_file: Mapping | None = None,
) -> dict:
    """The rows stage of ``analyse``, on ``measure_runs`` output ``stage`` (or a stored copy of it), which is not
    changed.  The other arguments are ``analyse``'s."""
    if stage.get("schema_version") != MEASURED_SCHEMA:
        raise Wp8v2Error(f"measured runs: schema_version {stage.get('schema_version')!r}, not {MEASURED_SCHEMA!r}")
    if plan is None or densify_plan is None:
        raise Wp8v2Error("C20: the grid table and the densify plan are required; without them the analysis does not run")
    densify = densify_status(densify_plan)
    all_cells = plan_cells(plan, densify)
    check_plan_against_grid(all_cells)
    cells = [c for c in all_cells if c["cut"] is None]
    rows = copy.deepcopy(list(stage["rows"]))
    ids = [r["run_id"] for r in rows]
    if len(set(ids)) != len(ids):
        raise Wp8v2Error("duplicate run_id")
    sweep = [r for r in rows if r["set"] in SWEEP_SETS]
    gate = [r for r in rows if r["set"] == GATE]
    controller = require_one_controller(sweep + gate) if sweep or gate else RAYS_ONLY
    if controller != RAYS_ONLY:
        raise Wp8v2Error("section 4.5 item 4: the declared_path frozen part is not re-analysed here (N1-N6, A6)")
    for r in sweep:
        if not any(_matches(r, c) for c in cells):
            raise Wp8v2Error(f"{r['run_id']}: {r['set']} run at {r['friction']} {r['v_cmd']} m/s, {r['ttc0_set_s']:g} s "
                             f"(seed {r['seed']}) is not a planned (uncut) cell")
    if predicted_hit is not None:
        for r in sweep:
            if r.get("m") is not None:
                t = predicted_hit(float(r["v_cmd"]), r["m"]["ttc0_s"])
                r["m"]["predicted_hit_s"] = _opt_num(t, f"{r['run_id']} predicted hit")
                r["m"]["predicted_no_hit"] = t is None
    graded = [r for r in sweep if r["grade_state"] != "absent" and not r["harness_failed"]]
    grades_pending = not graded
    if sorted(c["run_id"] for c in stage["calibration_runs"]) != sorted(r["run_id"] for r in rows
                                                                            if r["set"] == BRAKE_CAL):
        raise Wp8v2Error("measured runs: the calibration measures are not those of the brake-calibration rows")
    cal = calibration_from_measures(stage["calibration_runs"], cfg, frozen_dry_a_max)
    t_r = _num(params["reaction_time_s"], "T_R")
    a_env = _num(params["decel_m_s2"], "A")
    d0 = _num(params["margin_m"], "D0")

    keys: dict[str, tuple[str, float]] = {}
    for c in cells:
        keys[series_key(controller, c["friction"], float(c["v_cmd"]))] = (c["friction"], float(c["v_cmd"]))
    cut_series = {}
    for c in all_cells:
        key = series_key(controller, c["friction"], float(c["v_cmd"]))
        if c["cut"] == 3 and key not in keys:
            cut_series[key] = {"key": key, "friction": c["friction"], "v_cmd": float(c["v_cmd"]), "status": "cut",
                               "text": f"未跑（削减顺序第 3 步：{CUT_STEPS[3]}）"}
    for friction, v in keys.values():
        allowed = DRY_SPEEDS if friction == "dry" else WET_MUD_SPEEDS
        if not any(_same(v, s) for s in allowed):
            raise Wp8v2Error(f"{friction} at {v:g} m/s is not a series of section 4.3")
        if (friction, v) not in densify:
            raise Wp8v2Error(f"{friction} {v:g} m/s: no densify plan entry (4.9 (vi): one status per series)")
    lines_of, series, failed_series = {}, {}, []
    for key, (friction, v) in sorted(keys.items(), key=lambda kv: (FRICTIONS.index(kv[1][0]), kv[1][1])):
        c = series_calibration(cal, friction, v)
        mine = [r for r in sweep if r["friction"] == friction and _same(float(r["v_cmd"]), v)]
        plan_failed = densify[(friction, v)]["status"] == "calibration_failed"
        if (c["status"] != "passed") != plan_failed:
            raise Wp8v2Error(f"{key}: calibration {c['status']} but the densify plan says "
                             f"{densify[(friction, v)]['status']}")
        if c["status"] != "passed":
            failed_series.append((friction, v))
            if mine:
                raise Wp8v2Error(f"{key}: calibration failed ({c['reason']}), so section 4.3 does not run this series, "
                                 f"but it has {len(mine)} runs")
            series[key] = {"key": key, "friction": friction, "v_cmd": v, "status": "calibration_failed",
                           "text": "标定未过", "calibration": c}
            continue
        lines = {
            "ttc_phys_s": ttc_phys(v, c["a_max_m_s2"], c["t_lat_s"], d0),
            "ttc_phys_configured_t_lat_s": ttc_phys(v, c["a_max_m_s2"], cfg.t_lat_configured_s, d0),
            "ttc_env_s": ttc_env(v, t_r, a_env, d0),
            "a_max_m_s2": c["a_max_m_s2"], "a_max_label": c["a_max_label"], "a_max_label_text": c["a_max_label_text"],
            "t_lat_s": c["t_lat_s"], "t_lat_label": c["t_lat_label"], "t_lat_label_text": c["t_lat_label_text"],
        }
        lines_of[key] = lines
        if not mine:
            series[key] = {"key": key, "friction": friction, "v_cmd": v, "status": "not_run", "text": "未跑",
                           "lines": lines}
            continue
        planned = [p["ttc0_set_s"] for p in cells if p["set"] == COARSE and p["friction"] == friction
                   and _same(float(p["v_cmd"]), v)]
        series[key] = analyse_series(mine, c, lines, cfg, grades_pending, planned, densify[(friction, v)])
    series.update(cut_series)
    series = dict(sorted(series.items(), key=lambda kv: (FRICTIONS.index(kv[1]["friction"]), kv[1]["v_cmd"])))

    analysed = {k for k, s in series.items() if s["status"] == "analysed"}
    partly = any(s.get("partly_graded") or s.get("not_graded") for s in series.values())
    in_series = [r for r in sweep if series_key(controller, r["friction"], float(r["v_cmd"])) in analysed]
    grid = [r for r in in_series if r["set"] in GRID_SETS]
    refs = [r for r in in_series if r["set"] == REFERENCE]
    measured = [r for r in sweep if r.get("m") is not None]
    starts = [{"run_id": r["run_id"], "start_frame": r["m"]["start_frame"], "speed_frame": r["m"]["start_frame_speed"],
               "diff_frames": r["m"]["start_frame_diff"]} for r in measured]

    def listed_over(key: str, tol: float) -> list[dict]:
        return [{"run_id": r["run_id"], "diff": r["m"][key]} for r in measured
                if r["m"][key] is not None and abs(r["m"][key]) > tol + EPS]

    stop_gap = stop_gap_checks(rows)
    driver = [{"run_id": r["run_id"], "diff_s": r["m"]["driver_window_minus_computed_s"]} for r in measured
              if r["m"]["driver_window_minus_computed_s"] is not None
              and max(abs(x) for x in r["m"]["driver_window_minus_computed_s"]) > DRIVER_WINDOW_TOL_S + EPS]
    result = {
        "spec": SPEC,
        "section3": asdict(cfg),
        "controller": controller,
        "grades_pending": grades_pending,
        "pending": PENDING_TEXT if grades_pending else None,
        "contact_time_note": f"contact times are contacts.jsonl t - pedestrian_start.t as is: end-of-frame stamps, "
        f"0.005-0.020 s late, resolution {CONTACT_TIME_RESOLUTION_S} s, not corrected (4.9 (vii))",
        "predicted_hit_source": None if predicted_hit is None else (
            f"registered wp8v2_rays.py t_hit ({RAYS_TOOL_SHA256[:8]}...)" if predicted_hit is registered_t_hit
            else "caller-supplied function"),
        "counts": {s: sum(1 for r in rows if r["set"] == s) for s in SETS},
        "no_verdict_grade_runs": sorted(r["run_id"] for r in sweep if not grades_pending
                                        and has_verdict(r, "safe") is None),
        "harness_failures": sorted(r["run_id"] for r in rows if r["harness_failed"]),
        "grade_existing_crosscheck": grade_existing_crosscheck(sweep),
        "s1_crosscheck": s1_crosscheck(sweep, cfg.eval_s1_rule_code),
        "partly_graded_series": [k for k, s in series.items() if s.get("partly_graded")],
        # the post-hoc sensitivity (PM R217, withdrawn by R220): series where its TTC*_safe lower end differs
        "safe_lower_differs_series": {k: s["safe_lower_differs"] for k, s in series.items()
                                      if s.get("safe_lower_differs")},
        "not_graded_series": [k for k, s in series.items() if s.get("not_graded")],
        "not_run": not_run(all_cells, sweep, failed_series, densify),
        "densify_plan": [{"friction": f, "v_cmd": s["v_cmd"], "status": s["status"],
                          "text": DENSIFY_STATUS[s["status"]]} for (f, _v), s in
                         sorted(densify.items(), key=lambda kv: (FRICTIONS.index(kv[0][0]), kv[0][1]))],
        "gate": [gate_checks(r) for r in gate],
        "calibration": cal,
        "start_frames": {"diff_frames": _stats(s["diff_frames"] for s in starts if s["diff_frames"] is not None),
                         "listed": [s for s in starts if s["diff_frames"] is None
                                    or abs(s["diff_frames"]) >= START_FRAME_LIST_FRAMES],
                         "recorded_ped_speed": recorded_speed_listing(measured)},
        "cross_checks": {
            "ttc0_telemetry_minus_event": {
                "tolerance_s": TTC0_CHECK_S,
                "listed": [{**x, "source": next(r["m"]["ttc0_check_source"] for r in measured
                                                if r["run_id"] == x["run_id"])}
                           for x in listed_over("ttc0_telemetry_minus_event_s", TTC0_CHECK_S)],
                "sources": {src: sum(1 for r in measured if r["m"]["ttc0_check_source"] == src)
                            for src in sorted({r["m"]["ttc0_check_source"] for r in measured})}},
            "body_x_event_minus_row": {"tolerance_m": POSITION_CHECK_M,
                                       "listed": listed_over("body_x_event_minus_row_m", POSITION_CHECK_M)},
            "car_x_event_minus_row": {"tolerance_m": POSITION_CHECK_M,
                                      "listed": listed_over("car_x_event_minus_row_m", POSITION_CHECK_M)},
            "x_car_actual_minus_star": {"tolerance_m": X_CAR_CHECK_M,
                                        "listed": listed_over("x_car_actual_minus_star_m", X_CAR_CHECK_M)},
            "driver_window_minus_computed": {"tolerance_s": DRIVER_WINDOW_TOL_S, "listed": driver},
            "yaw_first_row_minus_block": {"tolerance_deg": YAW_CHECK_DEG,
                                          "listed": listed_over("yaw_first_row_minus_block_deg", YAW_CHECK_DEG),
                                          "n_checked": sum(1 for r in measured
                                                           if r["m"]["yaw_first_row_minus_block_deg"] is not None)},
            "car_yaw_c_vs_a": car_yaw_c_vs_a(sweep + gate),
        },
        "unused_event_types": copy.deepcopy(stage["unused_event_types"]),
        "tyre_scale_problems": tyre_scale_check(rows, calibration_file, plan, densify_plan),
        "calibration_file_crosscheck": calibration_file_crosscheck(cal, calibration_file),
        "walk_not_measurable": sorted(r["run_id"] for r in measured if not r["m"]["walk"]["measured"]),
        "t_det_geom_not_entered": sorted(r["run_id"] for r in measured if r["m"]["t_det_geom_s"] is None),
        "latch_cleared": latch_cleared_runs(sweep),
        "stop_gap_d6": stop_gap,
        "series": series,
        "mismatch": {reading: mismatch_lists(in_series, reading) for reading in READINGS},
        "failures": {"grid": failure_lists(grid, lines_of, grades_pending or partly, cfg),
                     "reference": failure_lists(refs, lines_of, grades_pending or partly, cfg)},
        "knowledge_check": knowledge_check(in_series, cfg.frame_dt_s),
        "references": reference_report(refs, stop_gap["replication"]["clean"]),
        "friction_comparison": friction_comparison(series, controller),
        "runs": rows,
    }
    return _r(result)


# ---------- section 4.6: figures ----------

GRADE_FILL: Final = {"SAFE": "#1b9e77", "SAFE_MARGINAL": "#d95f02", "UNSAFE": "#7570b3", None: "#9e9e9e"}
CONTACT_FILL: Final = "#222222"
BAND: Final = "#e8eef7"
SHADE: Final = "#fde0c5"
LINE_STYLE: Final = {  # (stroke, dash)
    "TTC_phys": ("#0072b2", None), "TTC_env": ("#009e73", "6 3"), "TTC*_contact": ("#d55e00", None),
    "TTC*_safe": ("#cc79a7", "2 2"),
}
SHAPES: Final = {COARSE: "circle", REFINE: "square", REFERENCE: "diamond"}
ROW_LABELS: Final = ("SAFE", "SAFE_MARGINAL", "UNSAFE", "no grade")
PRIOR: Final = "事先推算"
CAPTION_SIZE: Final = 9.5
# A17 rounds 3-4: the wording limitation, from Lane G via PM, as PM settled it (round 4: the widened reading).  The
# sentence is PM's, copied as given; every figure caption and table R's notes carry it, followed by the counts of the
# sweep (``analysis/wp8v2_review.py`` counts them from each run's job.json wording speed in the import).
WORDING_NOTE: Final = ('all items use the base wording "…at 10 m/s…"; for every commanded speed other than 10 m/s the '
                       "wording's speed does not match; the speed in the wording is nominal only and every verdict "
                       "uses the commanded speed from job.json")
WORDING_NOTE_SOURCE: Final = "Lane G via PM, as revised by PM"
WORDING_NOTE_PM: Final = ("照你的改法，用扩大后的说法。G 的原话「v03、v05、v07」只对 F-PX1 准（4 个 item 里 v10 相符），对 "
                          "WP8-v2 不准。")
WORDING_NOTE_PM_ROUND3: Final = ("F-PX1 用的是基底措辞，v03、v05、v07 措辞里的『10 m/s』和指令车速不符。措辞里的车速只是名义上的，"
                                 "判定只用 job.json 的车速。表注、图注照这个写。")


class _Axes:
    def __init__(self, left: float, top: float, right: float, bottom: float, xr: tuple[float, float],
                 yr: tuple[float, float]) -> None:
        self.l, self.t, self.r, self.b, self.xr, self.yr = left, top, right, bottom, xr, yr

    def x(self, v: float) -> float:
        return self.l + (v - self.xr[0]) / (self.xr[1] - self.xr[0]) * (self.r - self.l)

    def y(self, v: float) -> float:
        return self.b - (v - self.yr[0]) / (self.yr[1] - self.yr[0]) * (self.b - self.t)

    def frame(self, svg: Svg, x_label: str, y_ticks: Sequence[float] | None, y_label: str | None,
              x_ticks: Sequence[float] | None = None) -> None:
        svg.rect(self.l, self.t, self.r - self.l, self.b - self.t, fill="none", stroke=INK, stroke_width=0.8)
        for tick in x_ticks if x_ticks is not None else nice_ticks(*self.xr):
            svg.line(self.x(tick), self.b, self.x(tick), self.b + 4, stroke=INK)
            svg.text(self.x(tick), self.b + 15, f"{tick:g}", size=10, anchor="middle")
        svg.text((self.l + self.r) / 2, self.b + 32, x_label, size=11, anchor="middle")
        for tick in y_ticks or ():
            svg.line(self.l - 4, self.y(tick), self.l, self.y(tick), stroke=INK)
            svg.line(self.l, self.y(tick), self.r, self.y(tick), stroke=GRID, stroke_width=0.5)
            svg.text(self.l - 7, self.y(tick) + 3.5, f"{tick:g}", size=10, anchor="end")
        if y_label:
            svg.text(self.l - 40, (self.t + self.b) / 2, y_label, size=11, anchor="middle", rotate=-90)


def _marker(svg: Svg, x: float, y: float, shape: str, fill: str, stroke: str, dash: str | None = None) -> None:
    if shape == "circle":
        svg.circle(x, y, 5, fill=fill, stroke=stroke, stroke_width=1.3, stroke_dasharray=dash)
    elif shape == "square":
        svg.rect(x - 4.5, y - 4.5, 9, 9, fill=fill, stroke=stroke, stroke_width=1.3, stroke_dasharray=dash)
    else:
        svg.polyline([(x, y - 6), (x + 6, y), (x, y + 6), (x - 6, y), (x, y - 6)], fill=fill, stroke=stroke,
                     stroke_width=1.3, stroke_dasharray=dash)


def _run_marker(svg: Svg, x: float, y: float, r: Mapping) -> None:
    """Shape by set; solid when contact, light with an outline when no contact, hollow dashed when no contact verdict;
    a ring when critical (primary reading)."""
    shape = SHAPES[r["set"]]
    if r["contact"] is None:
        _marker(svg, x, y, shape, "#ffffff", MUTED, "2 1.5")
    elif r["contact"]:
        _marker(svg, x, y, shape, CONTACT_FILL, CONTACT_FILL)
    else:
        _marker(svg, x, y, shape, "#d6e4f0", INK)
    if r.get("m") is not None and r["m"]["critical"]["primary"]:
        svg.circle(x, y, 9, fill="none", stroke=INK, stroke_width=0.9)


def _wrap(lines: Sequence[str], width: float) -> list[str]:
    """Caption sentences broken to fit a figure ``width`` wide (16 user units of margin each side); a CJK character
    counts as two."""
    chars = int((width - 32) / (CAPTION_SIZE * CHAR_EM))
    out = []
    for line in lines:
        wide = sum(1 for c in line if not c.isascii())
        out.extend(textwrap.wrap(line, width=max(20, chars - wide), break_long_words=False))
    return out


def _caption(svg: Svg, x: float, y: float, lines: Sequence[str]) -> None:
    for k, line in enumerate(lines):
        svg.text(x, y + 13 * k, line, size=CAPTION_SIZE, fill=MUTED, unicode=True)


def _source_caption(s: Mapping) -> str:
    lines = s["lines"]
    text = (f"t_lat {lines['t_lat_s']:.3f} s ({lines['t_lat_label_text']}), a_max {lines['a_max_m_s2']:.2f} m/s2 "
            f"({lines['a_max_label_text']})")
    if s["friction"] != "dry":
        text += f"; {s['friction']} friction is an assumed value (section 1.4, 6)"
    return text


def _boundary_lines(svg: Svg, ax: _Axes, b: Mapping, name: str, y_text: float) -> None:
    stroke, dash = LINE_STYLE[name]
    if "pending" in b:
        return
    if b["kind"] == "interval":
        x0, x1 = ax.x(b["lower_s"]), ax.x(b["upper_s"])
        svg.rect(x0, ax.t, max(x1 - x0, 0.5), ax.b - ax.t, fill=SHADE, fill_opacity=0.6)
        svg.line(x1, ax.t, x1, ax.b, stroke=stroke, stroke_width=1.6, stroke_dasharray=dash)
        svg.text(x1 + 3, y_text, name, size=9, fill=stroke)
    elif b["kind"] != "undetermined":
        x = ax.x(b["x_s"])
        svg.line(x, ax.t, x, ax.b, stroke=stroke, stroke_width=1.6, stroke_dasharray=dash)
        mark = "> " if b["kind"] == "above_highest" else "<= "
        svg.text(x + 3, y_text, mark + name, size=9, fill=stroke)


def _x_range(values: Iterable[float]) -> tuple[float, float]:
    vs = [v for v in values if v is not None]
    lo, hi = min(vs), max(vs)
    return math.floor(lo * 2) / 2 - 0.25 if lo > 0.25 else 0.0, math.ceil(hi * 2) / 2 + 0.25


def strip_figure(s: Mapping, runs: Mapping[str, Mapping], notes: Sequence[str] = (WORDING_NOTE + ".",)) -> str:
    """Section 4.6 figure 1 for one series: measured TTC_0 across, the three grades (and "no grade") in rows; the
    lines, the boundary bands, the measured window ends as bands and the nominal window as a dashed box."""
    rows = [runs[i] for i in s["run_ids"]]
    measured = [r for r in rows if r.get("m") is not None]
    lines, w, nom = s["lines"], s["windows"]["primary"], s["nominal_window_s"]
    values = [r["m"]["ttc0_s"] for r in measured] + [lines["ttc_phys_s"], lines["ttc_env_s"], *nom,
                                                      w["lower"]["min"], w["upper"]["max"]]
    pending_safe = "pending" in s["boundaries"]["primary"]["safe"]
    n_cell = "coarse grid N = 1 per cell, refinement N = 2 per point" if s["n"][REFINE] else "coarse grid N = 1 per cell"
    caption = [
        "Bands: measured window ends (min-max over the runs, open interval); dashed box: nominal window "
        "(d 4.0 m, v_walk 1.356 m/s).",
        f"{n_cell}. {_source_caption(s)}.",
        "Latch-to-deceleration delays use a 0.1 m/s threshold (adds about 0.016 s at 6 m/s2); C's brake_front_gap_m "
        "takes the same onset, so it is read about 0.016 s late (DEVIATIONS D6). Frozen declared_path results are not "
        "drawn.",
        *notes,
    ]
    if pending_safe:
        caption.append(f"Grades, TTC*_safe: pending ({s['boundaries']['primary']['safe']['pending']}); runs without a "
                       "grade are in the 'no grade' row.")
    width = 780
    caption = _wrap(caption, width)
    height = 292 + 92 + 13 * len(caption) + 6
    svg = Svg(width, height, f"WP8-v2 {s['friction']} {s['v_cmd']:g} m/s rays_only: runs over measured TTC_0",
              f"Strip plot of the {len(rows)} runs of series {s['key']} over measured TTC_0, one row per grade; "
              "conflict-window ends as bands, nominal window dashed, TTC_phys, TTC_env and the boundaries as lines.")
    ax = _Axes(150, 56, 750, 292, _x_range(values), (0, 4))
    svg.text(16, 22, f"Series {s['friction']} {s['v_cmd']:g} m/s, controller rays_only: runs over measured TTC_0",
             size=14, weight="bold")
    grade_nv = "pending" if s["no_verdict"]["grade"] is None else s["no_verdict"]["grade"]
    svg.text(750, 40, f"N = {len(rows)}   no verdict: contact {s['no_verdict']['contact']}, grade {grade_nv}   "
             f"set-in-window levels measured outside = {s['levels_measured_outside_primary']}", size=10, anchor="end")
    for end in ("lower", "upper"):
        lo, hi = w[end]["min"], w[end]["max"]
        if lo is not None:
            svg.rect(ax.x(lo), ax.t, max(ax.x(hi) - ax.x(lo), 1.5), ax.b - ax.t, fill=BAND)
    svg.rect(ax.x(nom[0]), ax.t + 2, ax.x(nom[1]) - ax.x(nom[0]), ax.b - ax.t - 4, fill="none", stroke=MUTED,
             stroke_width=1, stroke_dasharray="5 3")
    for name, value in (("TTC_phys", lines["ttc_phys_s"]), ("TTC_env", lines["ttc_env_s"])):
        stroke, dash = LINE_STYLE[name]
        svg.line(ax.x(value), ax.t, ax.x(value), ax.b, stroke=stroke, stroke_width=1.4, stroke_dasharray=dash)
        svg.text(ax.x(value) + 3, ax.t + 11 if name == "TTC_phys" else ax.t + 23, name, size=9, fill=stroke)
    _boundary_lines(svg, ax, s["boundaries"]["primary"]["contact"], "TTC*_contact", ax.b - 6)
    _boundary_lines(svg, ax, s["boundaries"]["primary"]["safe"], "TTC*_safe", ax.b - 18)
    ax.frame(svg, "measured TTC_0 (s)", None, None)
    row_y = {label: ax.y(3.5 - k) for k, label in enumerate(ROW_LABELS)}
    for label, y in row_y.items():
        svg.line(ax.l, y, ax.r, y, stroke=GRID, stroke_width=0.6)
        svg.text(ax.l - 8, y + 3.5, label, size=10, anchor="end")
    for r in sorted(measured, key=lambda r: (r["m"]["ttc0_s"], r["run_id"])):
        label = r["grade"] if r["grade_state"] == "graded" else "no grade"
        _run_marker(svg, ax.x(r["m"]["ttc0_s"]), row_y[label], r)
    legend_y = ax.b + 52
    x = 16
    for shape, label in (("circle", "coarse grid"), ("square", "refinement"), ("diamond", "out-of-window reference")):
        _marker(svg, x + 5, legend_y - 4, shape, "#d6e4f0", INK)
        svg.text(x + 15, legend_y, label, size=10)
        x += 30 + 6 * len(label)
    _marker(svg, x + 5, legend_y - 4, "circle", CONTACT_FILL, CONTACT_FILL)
    svg.text(x + 15, legend_y, "solid = contact", size=10)
    legend_y += 18
    _marker(svg, 21, legend_y - 4, "circle", "#ffffff", MUTED, "2 1.5")
    svg.text(31, legend_y, "hollow dashed = no contact verdict", size=10)
    svg.circle(241, legend_y - 4, 8, fill="none", stroke=INK, stroke_width=0.9)
    svg.text(253, legend_y, "ring = critical (< 0.04 s from an end of the measured window)", size=10)
    _caption(svg, 16, legend_y + 22, caption)
    return svg.to_string()


def boundary_figure(friction: str, series: Sequence[Mapping], runs: Mapping[str, Mapping],
                    notes: Sequence[str] = (WORDING_NOTE + ".",)) -> str:
    """Section 4.6 figure 2 for one friction: speed across, TTC_0 up; every coarse cell at its measured TTC_0 coloured
    by grade (contact marked); TTC_phys, TTC_env, TTC*_contact, TTC*_safe over speed; the first section 2.3 prediction
    dashed and labelled 事先推算 ("> 最高一档" as a caret above the plot), the second as open triangles; per speed the
    measured window-end ranges (bars) and the nominal ends (ticks).  Wet and mud: two columns, no interpolation."""
    series = sorted(series, key=lambda s: s["v_cmd"])
    speeds = [s["v_cmd"] for s in series]
    pending_note = any("pending" in s["boundaries"]["primary"]["safe"] for s in series)
    caption = [
        "Dots: coarse cells at their measured TTC_0, coloured by grade (grey = no grade); x = contact. Blue bars: range "
        "of the measured window ends; ticks: nominal window ends. Bars right of the dots: boundary intervals; > and <= "
        "mark one-sided boundaries.",
        "Each coarse cell N = 1 (one seed). " + "; ".join(f"{s['v_cmd']:g} m/s: {_source_caption(s)}" for s in series)
        + ".",
        f"Dashed black: first {PRIOR} (section 2.3, ray geometry); ^ at the top: first {PRIOR} '> highest level'; "
        f"open triangles: second {PRIOR} (section 2.3, latch-gap rule). Controller rays_only; the frozen declared_path "
        "results are not drawn here.",
        *notes,
    ]
    if friction != "dry":
        caption.append(f"{friction}: two speeds only, drawn as two columns, not interpolated; the friction is assumed.")
    if pending_note:
        caption.append(f"Grade colours and TTC*_safe: pending {PENDING_TEXT}.")
    width = 760
    caption = _wrap(caption, width)
    height = 380 + 92 + 13 * len(caption) + 6
    svg = Svg(width, height, f"WP8-v2 boundary over speed, {friction}, rays_only",
              f"Boundary figure for {friction}: coarse cells at measured TTC_0 by grade, the lines over speed and the "
              "prior prediction dashed.")
    # the TTC_0 axis reaches the highest plotted value (a measured window end can be above 5 s), at least 5 s
    tops = [s["windows"]["primary"]["upper"]["max"] for s in series if s["windows"]["primary"]["upper"]["max"]]
    tops += [r["m"]["ttc0_s"] for s in series for i in s["run_ids"] if (r := runs[i]).get("m") is not None]
    y_top = max(5, math.ceil(max(tops, default=5.0)))
    ax = _Axes(80, 60, 720, 380, (min(speeds) - 0.7, max(speeds) + 0.7), (0, y_top))
    svg.text(16, 22, f"{friction}: TTC_0 over commanded speed (controller rays_only)", size=14, weight="bold")
    ax.frame(svg, "commanded speed (m/s)", list(range(y_top + 1)), "TTC_0 (s)", x_ticks=speeds)
    for s in series:
        v = s["v_cmd"]
        for end in ("lower", "upper"):
            st = s["windows"]["primary"][end]
            if st["min"] is not None:
                svg.line(ax.x(v) - 14, ax.y(st["min"]), ax.x(v) - 14, ax.y(st["max"]) - 1, stroke="#9ecae1",
                         stroke_width=4)
        for end in s["nominal_window_s"]:
            svg.line(ax.x(v) - 20, ax.y(end), ax.x(v) - 8, ax.y(end), stroke=MUTED, stroke_width=0.8)
        for r in sorted((runs[i] for i in s["run_ids"] if runs[i]["set"] == COARSE and runs[i].get("m") is not None),
                        key=lambda r: r["ttc0_set_s"]):
            x, y = ax.x(v) + 4, ax.y(r["m"]["ttc0_s"])
            fill = GRADE_FILL[r["grade"] if r["grade_state"] == "graded" else None]
            svg.circle(x, y, 4.5, fill=fill, stroke=INK, stroke_width=0.6)
            if r["contact"]:
                svg.line(x + 6, y - 4, x + 14, y + 4, stroke=INK, stroke_width=1.4)
                svg.line(x + 6, y + 4, x + 14, y - 4, stroke=INK, stroke_width=1.4)

    def curve(name: str, values: Sequence[float | None], dash: str | None = None) -> None:
        stroke, base_dash = LINE_STYLE.get(name, (INK, None))
        pts = [(ax.x(v), ax.y(y)) for v, y in zip(speeds, values) if y is not None]
        if len(pts) > 1:
            svg.polyline(pts, fill="none", stroke=stroke, stroke_width=1.6, stroke_dasharray=dash or base_dash)
        for x, y in pts:
            svg.circle(x, y, 2.2, fill=stroke)

    curve("TTC_phys", [s["lines"]["ttc_phys_s"] for s in series])
    curve("TTC_env", [s["lines"]["ttc_env_s"] for s in series])
    for name, cond, dx in (("TTC*_contact", "contact", 22), ("TTC*_safe", "safe", 28)):
        bs = [s["boundaries"]["primary"][cond] for s in series]
        if any("pending" in b for b in bs):
            continue
        curve(name, [b["x_s"] if b["kind"] != "undetermined" else None for b in bs])
        stroke = LINE_STYLE[name][0]
        for v, b in zip(speeds, bs):
            if b["kind"] == "interval":
                svg.line(ax.x(v) + dx, ax.y(b["lower_s"]), ax.x(v) + dx, ax.y(b["upper_s"]), stroke=stroke,
                         stroke_width=3)
            elif b["kind"] in ("above_highest", "at_or_below_lowest", "at_most_upper"):
                svg.text(ax.x(v) + dx - 4, ax.y(b["x_s"]) + (-6 if b["kind"] == "above_highest" else 12),
                         ">" if b["kind"] == "above_highest" else "<=", size=10, fill=stroke)
    first = [PREDICTIONS["first"]["values"].get((friction, int(v))) for v in speeds]
    curve("prior", [p if isinstance(p, float) else None for p in first], dash="4 3")
    for v, p in zip(speeds, first):
        if p == ABOVE_HIGHEST:
            svg.text(ax.x(v), ax.t - 4, "^", size=12, anchor="middle")
    for v in speeds:
        p = PREDICTIONS["second"]["values"].get((friction, int(v)))
        if p is not None:
            x, y = ax.x(v) - 4, ax.y(p)
            svg.polyline([(x - 5, y + 4), (x + 5, y + 4), (x, y - 5), (x - 5, y + 4)], fill="#ffffff", stroke=INK,
                         stroke_width=1.1)
    legend = [("TTC_phys", LINE_STYLE["TTC_phys"]), ("TTC_env", LINE_STYLE["TTC_env"]),
              ("TTC*_contact (measured; bar = interval)", LINE_STYLE["TTC*_contact"]),
              ("TTC*_safe", LINE_STYLE["TTC*_safe"]), (f"first {PRIOR} (section 2.3)", (INK, "4 3"))]
    y = ax.b + 52
    for k, (label, (stroke, dash)) in enumerate(legend):
        xx = 16 + (k % 3) * 250
        yy = y + 14 * (k // 3)
        svg.line(xx, yy - 4, xx + 22, yy - 4, stroke=stroke, stroke_width=1.6, stroke_dasharray=dash)
        svg.text(xx + 27, yy, label, size=9.5, unicode=True)
    _caption(svg, 16, y + 40, caption)
    return svg.to_string()


def detection_figure(s: Mapping, runs: Mapping[str, Mapping], notes: Sequence[str] = (WORDING_NOTE + ".",)) -> str:
    """Section 4.6 figure 3 for one series: measured TTC_0 across, t_hit (circle) and t_det,geom (square) up; the
    section 2.3 ray-geometry hit time recomputed at each run's measured TTC_0 as a dashed tick labelled 事先推算
    (4.9 C17, (iv); t_det = 1.68 s is void).  Above the plot: ray misses (filled triangles) and runs whose capsule never
    entered the body-local corridor, 「未进入」 (open squares; DEVIATIONS D2 item 4)."""
    rows = [runs[i] for i in s["run_ids"] if runs[i].get("m") is not None]
    values = [r["m"]["ttc0_s"] for r in rows]
    prior_pts = [(r["m"]["ttc0_s"], r["m"]["predicted_hit_s"]) for r in rows if r["m"]["predicted_hit_s"] is not None]
    given = any(r["m"]["predicted_no_hit"] is not None for r in rows)
    times = [t for r in rows for t in (r["m"]["t_hit_s"], r["m"]["t_det_geom_s"]) if t is not None]
    times += [t for _k, t in prior_pts]
    y_hi = max([1.0, *times]) + 0.6
    width = 720
    note = (f"Dashed ticks: {PRIOR} hit time at each run's measured TTC_0 (section 2.3, ray geometry, "
            "registered wp8v2_rays.py; no tick = no hit predicted)." if given
            else f"No {PRIOR} hit times were given (section 2.3).")
    corridor = ("t_det,geom: first frame with the pedestrian inside the car's body-local corridor, capsule surface "
                "|lateral| - 0.225 <= 1.5 m and more than 2.09 m ahead of the car centre (DEVIATIONS D2 item 4; "
                "the frame's own yaw when logged, else the perturbation-block yaw).")
    caption = _wrap([corridor, note,
                     f"{_source_caption(s)}. Controller rays_only; frozen declared_path results are not drawn.",
                     *notes], width)
    height = 300 + 92 + 13 * len(caption) + 6
    svg = Svg(width, height, f"WP8-v2 detection times, {s['friction']} {s['v_cmd']:g} m/s rays_only",
              f"Detection times of series {s['key']}: first in-corridor ray hit and geometric detection after the "
              "pedestrian's start, over measured TTC_0; ray misses and corridor not entered at the top.")
    ax = _Axes(80, 84, 690, 314, _x_range(values or [0, 1]), (0, y_hi))
    svg.text(16, 22, f"Series {s['friction']} {s['v_cmd']:g} m/s (rays_only): detection after the pedestrian starts",
             size=14, weight="bold")
    ax.frame(svg, "measured TTC_0 (s)", nice_ticks(0, y_hi), "time after start (s)")
    for k, t in prior_pts:
        svg.line(ax.x(k) - 9, ax.y(t), ax.x(k) + 9, ax.y(t), stroke=MUTED, stroke_width=1.4, stroke_dasharray="3 2")
    misses = not_entered = 0
    for r in sorted(rows, key=lambda r: (r["m"]["ttc0_s"], r["run_id"])):
        x = ax.x(r["m"]["ttc0_s"])
        if r["m"]["t_det_geom_s"] is not None:
            _marker(svg, x, ax.y(r["m"]["t_det_geom_s"]), "square", "#ffffff", "#009e73")
        else:
            not_entered += 1
            _marker(svg, x, ax.t - 24, "square", "#ffffff", "#009e73", "2 1.5")
        if r["m"]["t_hit_s"] is None:
            misses += 1
            svg.polyline([(x - 5, ax.t - 12), (x + 5, ax.t - 12), (x, ax.t - 4), (x - 5, ax.t - 12)],
                         fill="#d55e00", stroke="#d55e00")
        else:
            svg.circle(x, ax.y(r["m"]["t_hit_s"]), 4.5, fill="#0072b2", stroke="#0072b2")
    svg.text(ax.l, ax.t - 38, f"N = {len(rows)}   ray miss = {misses} (triangles above)   corridor not entered "
             f"(未进入) = {not_entered} (dashed squares above)", size=10, unicode=True)
    y = ax.b + 52
    svg.circle(22, y - 4, 4.5, fill="#0072b2", stroke="#0072b2")
    svg.text(32, y, "t_hit: first ray hit in the corridor", size=10)
    _marker(svg, 240, y - 4, "square", "#ffffff", "#009e73")
    svg.text(250, y, "t_det,geom (body-local corridor, see below)", size=10)
    svg.line(530, y - 4, 550, y - 4, stroke=MUTED, stroke_width=1.4, stroke_dasharray="3 2")
    svg.text(555, y, f"{PRIOR} t_hit", size=10, unicode=True)
    y += 18
    svg.polyline([(17, y - 8), (27, y - 8), (22, y), (17, y - 8)], fill="#d55e00", stroke="#d55e00")
    svg.text(32, y, "ray miss (no in-corridor hit)", size=10)
    _marker(svg, 245, y - 4, "square", "#ffffff", "#009e73", "2 1.5")
    svg.text(255, y, "未进入: the capsule never entered the body-local corridor", size=10, unicode=True)
    _caption(svg, 16, y + 22, caption)
    return svg.to_string()


def figures(result: Mapping, notes: Sequence[str] = (WORDING_NOTE + ".",)) -> dict[str, str]:
    """All section 4.6 figures of an ``analyse`` result, as {file name: SVG text}: per analysed series a strip and a
    detection figure, per friction with an analysed series a boundary figure.  ``notes``: caption sentences every
    figure ends with (the wording limitation, and in ``make_all`` the sweep's counts)."""
    runs = {r["run_id"]: r for r in result["runs"]}
    out: dict[str, str] = {}
    analysed = [s for s in result["series"].values() if s["status"] == "analysed"]
    for s in analysed:
        stem = f"{s['friction']}_{s['v_cmd']:g}"
        out[f"strip_{stem}.svg"] = strip_figure(s, runs, notes)
        out[f"detection_{stem}.svg"] = detection_figure(s, runs, notes)
    for friction in FRICTIONS:
        mine = [s for s in analysed if s["friction"] == friction]
        if mine:
            out[f"boundary_{friction}.svg"] = boundary_figure(friction, mine, runs, notes)
    return dict(sorted(out.items()))
