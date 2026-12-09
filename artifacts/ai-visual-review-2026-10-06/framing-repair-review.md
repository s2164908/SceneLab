# AI visual review of the framing repair — 2026-10-06

**Decision: the repaired exterior view passes this engineering assessment; the un-repaired parent
fails it.** This is the follow-up the earlier review asked for ("reframe the exterior camera around
the complete exit and robot, then capture and review new evidence").

Reviewer: this Codex session's vision capabilities, at the operator's standing request for an AI
engineering check. It is one unblinded AI review, not two human raters, and it does not change the
research V calibration or any recorded run status.

## What was run

Run `65a278a9-ea1e-4c8a-a004-1624ca1e940a` (`artifacts/mvp-demo-r7-F-framing/`), condition F with the
live model gateway and real Unity on the RTX 3060. The seeded defect
(`fixtures/defects/camera_framed_out.json`) reproduces the latest F winner's exterior camera: raised
to y=1.35 at z=24.5, yaw 189, pitch -6 (tilted up), so the bottom of the pipe mouth and most of the
emerging robot fall outside the frame. The verifier measured the crop from the label masks
(`NumericMetrics.framing`): 86 robot pixels on the image border and 138 opening pixels on the bottom
edge at `exterior_fixed@t20`; `framing_ok = 0.0`. The live evolution role received those cited
findings and proposed moving the exterior camera to (x 0.0, y 0.4, z 25.0, yaw 185, pitch 8). The
child was re-rendered: all three refined children and all three final replay seeds measured
`framing_ok = 1.0` (no robot pixels on any border, opening 33,781 pixels fully inside the frame).

## Frames inspected

| Frame | SHA-256 | Assessment |
|---|---|---|
| `framing-r7-root-exterior_fixed.png` (parent, before) | `be30cae6ad3d0d64729c0bc8d15d36afdc63584d155b60896ca1434f6ff14612` | **fail**: the pipe mouth sits on the bottom border and the robot's base and wheels are outside the picture; only the upper robot and its lamp are visible. |
| `framing-r7-fixed-exterior_fixed.png` (repaired child, after) | `b5794bde41d5b49e23eebda8a0b314a1daca5731fa22d720418537a1959549a8` | **pass**: the whole mouth is inside the frame with margin, the complete robot (body, wheels, base and lamp) is visible emerging into the daylight yard, and the exit reads as a clear opening. |
| `framing-r7-root-chase.png` / `framing-r7-fixed-chase.png` | `966916c4c926142b914719a0405fe4aeca12b6b0aae73caa4a0007f7822264f1` | unchanged and readable; the chase camera follows the robot, so only the exterior camera needed the repair. |

The original-resolution images (1280×720) were inspected directly; the two chase frames are
byte-identical, as expected for a repair that touches only `exterior_fixed`.

## Limits

The run's terminal status stays FAILED: the research visual predicate is not frozen, and under the
recorded interim rule all three replays abstained on critic caveats, so no calibrated acceptance is
claimed. The measured framing half, the deterministic findings and the repaired evidence are in the
run's verified bundle. Cost: 27 live calls, US$0.169, 28 minutes wall clock, 1,152 worker-seconds,
7 Unity jobs.
