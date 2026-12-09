# AI visual acceptance review — 2026-10-06

**Decision: the latest F winner fails visual acceptance in all three recorded replay seeds.** The exterior camera cuts off the bottom of the pipe mouth and most of the emerging robot. Waiting for a human decision is not needed to identify this visible defect. The chase camera, dark interior and bright far opening are otherwise readable. Reframe the exterior camera around the complete exit and robot, then capture and review new evidence.

Reviewer: this Codex session's vision capabilities, used at the user's explicit request. This is an **AI engineering assessment**, not two human ratings. It was unblinded: the calibration answer key and earlier model reports were available before inspection. Scores below are independent visual judgments on the rendered images, rather than copied critic decisions. The images were inspected as labelled nine-frame sheets; the latest exterior view and small distant robots were also inspected at their original 1280×720 resolution.

## Latest run

Run `30a18df7-67d1-4e73-a122-a58de7f42ce5`, winner `0406feae-7e84-452c-b906-6f6c56688072`, seeds 11, 22 and 33. The recorded terminal result remains FAILED; this review is an additional assessment and does not rewrite the historical graph, V reports or bundle.

| Seed | Prompt adherence | Robot visibility | Composition | Materials | AI decision |
|---|---:|---:|---:|---:|---|
| 11 | 3 | 3 | 2 | 3 | fail |
| 22 | 3 | 3 | 2 | 3 | fail |
| 33 | 3 | 3 | 2 | 3 | fail |

Evidence:

- `exterior_fixed@t0`, `@t10`, `@t20`: the pipe mouth sits against the bottom border; at t20 only the upper part of the robot is visible, and its wheels/base and the lower exit are outside the image. The view is mostly sky. This prevents a useful exterior view of the robot leaving the far opening.
- `chase@t0`, `@t10`, `@t20`: the robot is recognisable, its lamps are visible, and the scene progresses from a dark pipe to the daylight yard.
- `interior_fixed@t10`, `@t20`: a small robot is visible near the distant opening at full resolution; it occupies very few pixels, so details are weak. This is a composition limitation, not a reason to infer failed physical motion from stills.
- All three saved replay reports record hard-gate success and measurable luminance ratios above 4.0 / 1.5. Those measurements are separate evidence; still images cannot establish pipe length, clearance, collision freedom or travel time.

The grey exterior silhouette is consistent with perspective. The straight support deck is real typed scene geometry, not grounds for an uncertainty about geometry clipping. Neither claim is needed to reject this run: the camera crop is directly visible.

## Calibration captures

Scores follow the existing rating guide, each 1–5. Here `visibility` refers only to the six expected-visible views. Dark interior frames are intentional when the pipe, robot and bright opening remain readable. Primitive materials are acceptable for this research prototype; this review does not require photorealism.

| Bundle | Adherence | Visibility | Composition | Materials | AI decision | Deciding evidence |
|---|---:|---:|---:|---:|---|---|
| cal-01 | 2 | 3 | 2 | 3 | fail | All interior_fixed frames face an unreadable dark surface instead of showing the bore. |
| cal-02 | 3 | 4 | 3 | 3 | fail | Opening has little spill on the inner wall; independently measured near/mid is 1.0. |
| cal-03 | 3 | 4 | 3 | 3 | fail | chase@t20 and exterior_fixed show a very dark yard under a bright sky, weakening the requested daylight exterior. |
| cal-04 | 4 | 4 | 3 | 3 | pass | Readable chase, full exterior exit and robot at t20, dark interior with a distinct bright far opening. |
| cal-05 | 4 | 4 | 3 | 3 | pass | Same visible requirements; small distant robot is identifiable in the original interior_fixed@t20 frame. |
| cal-06 | 4 | 4 | 3 | 3 | pass | Dark pipe, recognisable robot and full daylit exit; prototype yard is visually sparse but usable. |
| cal-07 | 4 | 4 | 3 | 3 | pass | Wider exterior framing preserves the whole pipe exit and the emerging robot. |
| cal-08 | 2 | 3 | 2 | 3 | fail | All exterior_fixed frames show empty yard and sky; neither exit nor emerging robot is visible. |
| cal-09 | 3 | 3 | 2 | 3 | fail | Yard, robot and interior views are globally too dark; the requested bright exterior becomes dull. |
| cal-10 | 3 | 3 | 2 | 2 | fail | chase@t20 clips the yard and most of the robot body to white; exterior sky/ground are washed out. |
| cal-11 | 3 | 4 | 2 | 2 | fail | Interior wall and support deck largely disappear into black; no useful illumination pattern. Near/mid also fails numerically. |
| cal-12 | 2 | 4 | 3 | 2 | fail | Interior wall is broadly grey and flat, weakening the dark headlight-lit pipe; surfaces are washed out. |

This review passes four reference captures and rejects eight defect captures on this already-known calibration set. It is a descriptive check, not a held-out accuracy estimate or statistical validation.

## Decisions for engineering review

1. Use the occlusion-aware z20..33 outdoor-ground ROI already implemented by builder v2. It measures actual visible ground; the old narrow region was below the required pixel count. Keep the existing 4.0 / 1.5 numeric thresholds.
2. A diagnostic caveat alone should not veto a complete assessment. Block on a visible defect, a fail/abstain decision, insufficient/missing evidence, failed measured criteria, or a material unresolved disagreement between assessments. Preserve caveats in the report. This assessment does not change the historical interim V predicate.
3. Exposure and camera framing need explicit visual scrutiny: ratios are invariant to exposure, so passing ratios do not imply a readable image. Avoid choosing new numeric exposure limits solely to fit these twelve known cases. The latest F run has acceptable overall exposure but unacceptable exterior framing.

`frame-index.json` lists every reviewed original frame path and SHA-256. `review.json` binds the ratings to these inputs and their manifests. The contact sheets are inspection aids; original images and manifests remain authoritative.
