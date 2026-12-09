# Gap note: motion-time metrics (shadows, collisions, navigation staleness, feet, falls, wheel slip)

Written 2026-10-15 for the Stage 3 plan. It builds on unity_mechanics §3/§5/§6/§8/§11, evaluation_methodology §6/§11 q7-8, assets_robots_environments §5.3, single_agent_failure_theory S3/H4/§7 q3-4 and scenelab_stage2_map §4/§6, and does not repeat them.
**Tags:** `[V:Ux]` = verified today on the page listed in §8; `[S:Sx]` = secondary source; `[R]` = recalled, unverified; `[I]` = my inference or design choice. Every threshold is an `[I]` choice to preregister unless a source is given.

## 1. Summary

| # | Metric | Definition | Logged signals | APIs | Threshold | Status | +s/job warm | Conf. |
|---|---|---|---|---|---|---|---|---|
| M1a | Shadow presence | Shadowed share of each caster's predicted core footprint | 640×360 attenuation PNG every 0.5 s; caster OBBs; light pose | RenderObjects + `MainLightRealtimeShadow`; `SubmitRenderRequest` | ≥ 0.6 per measurable sample | Soft, then hard if validated | 2.2–5.5 | Med |
| M1b | Ghost shadow | Shadowed support pixels outside every footprint | same | same | ≤ 2 % | Soft, then hard | incl. | Med |
| M1c | Shadow direction / temporal | Bearing error; centroid motion vs caster motion | same | same | ≤ 15°; 0.8–1.25 | Soft | 0 | Med-low |
| M1d | Renderer vs geometry | Linecast caster grid vs attenuation | `lightgrid` 32×32 | `Physics.Linecast` | ≥ 0.9 agreement | Critic input | 0.1–0.3 | Med |
| M2a | Robot–obstacle penetration and contact | Max depth over t and pairs; pairs with separation ≤ 0 | `robot_max_pen_m`, `robot_obst_contacts` | `ComputePenetration`, `OverlapCapsule`, `ContactEvent` | ≤ 0.01 m; 0 contacts | **Hard** | 0.2–1.7 | High |
| M2b | Limb/prop penetration | same | `limb_max_pen_m`, `prop_max_pen_m` | same | ≤ 0.01 m after 0.5 s settle | **Hard** | incl. | High |
| M3 | Navigation staleness | Planned route crosses an inflated obstacle footprint; stale and stuck time | `navtrace.jsonl`, `objects.jsonl`, nav columns | `NavMeshAgent.path`, `CalculatePath`, `CheckCapsule` | Fails if blocked at t0; blocked run ≤ 1 s; stuck ≤ 3 s | **Hard** (t0, stuck); soft (stale_s) | 0.6–3.5 | Med-high |
| M4a | Foot skating | Share of steps with horizontal foot speed > 0.5 m/s while foot height < 5 cm | foot xyz, floor height | `GetBoneTransform`, `Raycast` | ≤ 0.10 | Soft | ≈ 0 | Med |
| M4b | Foot–floor penetration | Sole below the floor | same | same | ≤ 0.02 m sustained 0.2 s | **Hard** | ≈ 0 | Med-high |
| M5 | Tip-over / fall | Tilt > 45° or pelvis < 0.5 h for > 0.5 s; < 2 grounded wheels for > 0.5 s | `up_y`, `pelvis_y`, `w{i}_grounded` | `Transform.up`, `GetGroundHit` | none | **Hard** | ≈ 0 | High |
| M6 | Wheel slip | κ = (ωr − v)/max(\|v\|, \|ωr\|, 0.1); slip angle α | `w{i}_omega`, `w{i}_vlong/vlat`, raw slips | `WheelCollider.rpm`, `ArticulationBody.angularVelocity` | Report p95 \|κ\|; spin counts toward stuck | Soft | ≈ 0 | Med |

## 2. Metric specifications

### 2.1 M1: shadow consistency under motion

**What URP 17 / 6000.3 offers for a per-pixel shadow mask:**

| Route | What the sources say | Verdict |
|---|---|---|
| `SetReplacementShader` / `RenderWithShader` | Both pages exist in 6000.3 but say nothing about SRP [V:U1,U2]. Community reports say there is no URP equivalent, and a 2018 SRP bug was reportedly closed "By Design" [S:S2]. | **Reject** |
| RenderObjects feature | Material mode "will override all material properties with this material". Shader mode keeps properties but is "not SRPBatcher compatible and less performant" [V:U3]. | **Primary transport** |
| Custom renderer feature | Render Graph is the default in 6.3. A pass with `Execute` but no `RecordRenderGraph` will not run [S:S1]. | Only if RenderObjects fails |
| Shader functions | `TransformWorldToShadowCoord`, `MainLightRealtimeShadow`, `GetMainLightShadowFade`, `ComputeCascadeIndex`. They need a `ShadowCaster` pass on casters and `multi_compile _MAIN_LIGHT_SHADOWS…_CASCADE…_SCREEN` [V:U4]. | Used by the owned shader |
| `Light.shadows` on/off pair | `SubmitRenderRequest` "is processed sequentially within your script, and no callback mechanism is involved" [V:U6], so two back-to-back requests in one coroutine step see the same physics state [I]. `timeScale = 0` stops FixedUpdate [V:U9]; `Physics.Simulate` does not call FixedUpdate [V:U11,U12], which would break telemetry. | **Fallback**, and the only route for spot/point lights |
| CPU Linecast toward the light | An independent geometric prediction. Rays miss colliders that contain the origin [V:U21], so start 1 cm off the surface. | Cross-check (M1d) |

**Primary method [I].** Add a second Universal Renderer to the template. Its opaque filter is Nothing and it has one RenderObjects feature (Material mode) with an owned `ShadowProbe` HLSL material. The material outputs R = `MainLightRealtimeShadow(TransformWorldToShadowCoord(posWS))`, G = `GetMainLightShadowFade`, B = `ComputeCascadeIndex/4`.

To capture a probe, switch the chase camera with `UniversalAdditionalCameraData.SetRenderer(1)` [V:U42], render a `SingleCameraRequest` into 640×360 ARGB32 [V:U5], read it back and restore the camera. Keep the beauty camera's pose, because cascades depend on the camera. Leave Screen Space Shadows disabled: the feature exists [V:U43], and the `_MAIN_LIGHT_SHADOWS_SCREEN` variant [V:U4] would change what the shadow coordinate means [I].

Week-1 spike [I]: check that casters still render to the shadow map under the empty-filter renderer, and that cutout foliage needs Shader mode.

**Definitions** (main directional light; [I]):
- Shadowed means s_p = R < 0.5.
- Python projects each caster's logged collider OBB along the logged light direction onto the support plane, shrinks it 30 % to get the core footprint F_k, and projects F_k into the image with the `frames.json` matrices.
- **Presence:** P_k = |{p ∈ F_k ∩ support : s_p < 0.5}| / |F_k ∩ support|.
- **Ghost rate:** G = shadowed support pixels outside ⋃ dilate(full footprint, 10 px), divided by support pixels.
- **Direction error:** the angle between (shadow centroid − caster base) and the light's azimuth.
- **Temporal ratio:** ‖Δ shadow centroid‖ / ‖Δ caster base‖ between samples.

**Attribution.** The label mask identifies the *receiver*, not the caster. A shadowed support pixel inside F_k is attributed to caster k. Pixels inside two footprints are ambiguous and excluded. Pixels inside none are ghosts. Robot self-shadow is excluded. Non-planar receivers rely on M1d.

**Abstaining.** A sample with |F_k ∩ support| < 200 px, or with the caster occluded, abstains, mirroring Stage 2's 100-pixel rule. A sample past Max Distance (fade channel < 1) does *not* abstain, because that loss of shadow is the defect.

**Sampling.** The probe runs every 0.5 s from the chase camera (61 samples) and at full resolution at the nine canonical frames. Shadow-map resolution comes from the URP asset, not the target size [R], so the low-res probe is affordable.

**False positives and false negatives:**
- PCF soft penumbrae: absorbed by the core shrink.
- Cascade seams and Last Border fade: read the B and G channels.
- Peter-panning: the footprint comes from the collider.
- Alpha-cutout leaves: use Shader mode in the yard family.
- Exposure clipping: does not affect attenuation. It does affect the fallback ratio, which is undefined where both radiances are below 1e-4.

**Defect and control.** Defect: robot `ShadowCastingMode.Off` [V:U39]. Control: `On`.

**Cost.**
- Stream: 61 × (render ≈ 5 ms + `ReadPixels` ≈ 10 ms + PNG encode ≈ 15–40 ms) = 1.5–3.7 s.
- Nine full-res probes: 0.7–1.8 s.
- Linecasts: 62 k rays × 1–5 µs = 0.1–0.3 s.
- Memory: under 30 MB. Disk: about 6–10 MB per job as 8-bit PNG; do not use EXR.
- The fallback adds 2.5–5.5 s.

**Status.** Soft during the pilot. Promote M1a and M1b to hard gates only after 100 % recall on D1–D3 and 0 false positives on clean controls (3 seeds × 2 families).

### 2.2 M2: dynamic collision and penetration

**Definition.** Per step, for each non-allowed pair, d_ij = depth from `ComputePenetration`, which needs one Box, Sphere, Capsule or convex Mesh collider [V:U17].
- `max_pen = max over t and pairs of d_ij`.
- `contacts` = distinct pairs with a `ContactPairPoint.separation` ≤ 0 [V:U15]. Positive separation is only an anticipated contact [V:U16].
- Also report `time_to_first_violation`.

**Pairs.** An `OverlapCapsule` around each robot or limb collider gives the candidates. A tag matrix removes allowed pairs: wheel/foot–Support, resting prop–Support, robot self-pairs. Prop–prop pairs are checked every 5th step.

**Signals.** `robot_max_pen_m`, `limb_max_pen_m`, `prop_max_pen_m`, `robot_obst_contacts`, `pen_pair_id`, `metric_us` (self-timed overhead). `objects.jsonl` logs OBBs every 0.5 s.

**Why not callbacks alone.** Default Contact Pairs Mode excludes kinematic–kinematic and kinematic–static pairs [V:U10]. `ContactEvent` needs `providesContacts = true` [V:U13,U14]. So `ComputePenetration` is authoritative (it handles a kinematic agent walking into a kinematic door) and `ContactEvent` is a cross-check.

**Animator colliders.** Bone colliders moved in `Update` are unsynced until the next step [V:U18]. Pass the current Transform poses explicitly to `ComputePenetration`, which needs no spatial structures [V:U17].

**False positives and false negatives.** Overlap queries count touching (unity_mechanics §3). Tunnelling needs speed × 0.02 s > thickness, so flag walls under 4 cm at build time [I].

**Defect and control.** Defect: a table 0.10 m from the humanoid's path, clipped by the arm swing. Control: table at 0.40 m.

**Cost.** About 87 k calls × 2–20 µs [I; no published figure] = 0.2–1.7 s.

**Status.** Hard gate, extending Stage 2's contact count = 0 and penetration ≤ 0.01 m.

### 2.3 M3: navigation staleness (new definition)

Unity's `isPathStale` is set only on areaMask, OffMeshLink or area-cost changes [V:U31]. It does not see collider-layout changes, so SceneLab needs its own definition.

**Definition [I].** Π(t) = the agent's remaining `path.corners` [V:U35]; Π₀ = the `CalculatePath` result at t = 0 [V:U33]. F_j(t) = each obstacle's XZ OBB footprint within the agent's height band, inflated by r_a − v, where v is the voxel size (default r_a/3, unity_mechanics §3); subtracting v absorbs voxel error.
- `blocked(t) = 1` if any segment of Π(t) intersects any F_j(t).
- **Bake staleness:** blocked(0) on Π₀.
- **Route staleness:** `stale_s` = Σ blocked × 0.5 s, plus the longest blocked run.
- **Stuck:** speed < 0.05 m/s for > 3 s while `remainingDistance` > `stoppingDistance`, including Partial or Invalid status [V:U32].
- **Configuration check:** each spec-movable obstacle has carving on. Without carving, the agent avoids a moving obstacle but "will not plan paths around it" [V:U30].

**Recomputation.** Python recomputes blocked(t) with 2D segment–polygon tests, no PhysX. C# logs a `CheckCapsule` sweep as a cross-check, after `SyncTransforms` [V:U18].

**False positives and false negatives.** False positives come from the carve delay (hence the 1 s allowance). Low obstacles below the height band are caught by the stuck rule instead.

**Defect and control.** Defect: a chair moved 0.6 m into the corridor after the bake. Control: rebake (`NavMeshSurface.BuildNavMesh`, AI Navigation 2.0.16 [V:U36]).

**Cost.** EditMode reference bake 0.5–3 s [I], plus sweeps: 0.6–3.5 s.

### 2.4 M4: humanoid foot sliding and floor penetration

GMD defines the foot skating ratio as the "proportion of frames in which either foot skids more than a certain distance (2.5 cm)" while foot height is under 5 cm [V:A1]. It gives no frame rate. At HumanML3D's 20 fps [R] that is 0.5 m/s, whereas 2.5 cm per 50 Hz step would be 1.25 m/s, far too lenient [I].

**Definition.**
- h_f = y_toe − y_floor − h_rest. Toe or foot bone positions come from `GetBoneTransform`, which throws for non-humanoid avatars [V:U37]. y_floor comes from a downward raycast, and h_rest is measured at t = 0.
- **Skating** = share of steps with horizontal foot speed > 0.5 m/s while h_f < 0.05 m.
- **Penetration** = sole more than 0.02 m below the floor for more than 10 consecutive steps.

**Signals.** `lfoot_xyz`, `rfoot_xyz`, `l/rfloor_y`, `pelvis_y`, `torso_up_y`.

**False positives and false negatives.** Pivot turns and stairs.

**Defect and control.** Defect: agent speed 1.6 m/s with a 1.0 m/s clip. Control: matched speed.

**Status.** Skating is soft; penetration is a hard gate.

### 2.5 M5: tip-over and fall

**Wheeled.** acos(up_y) > 45° for > 0.5 s, or fewer than 2 grounded wheels (`GetGroundHit` returns false [V:U23]) for > 0.5 s.

**Humanoid** (physics drivers only; kinematic drivers cannot fall, assets §5.3). Pelvis below 0.5 × standing height, or torso tilt > 60°, for > 0.5 s.

**False positives.** Ramps: subtract the support-normal tilt.

**Defect and control.** Defect: payload centre of mass at 0.6 m on a 20° ramp. Control: centre of mass at 0.15 m.

**Status.** Hard gate.

### 2.6 M6: wheel slip

`WheelHit.forwardSlip`: "Acceleration slip is negative, braking slip is positive". `sidewaysSlip` has no stated units or normalisation [V:U22]. Log both, but do not gate on them.

**Definition [I].** κ = (ωr − v_long)/max(|v_long|, |ωr|, 0.1 m/s) and α = atan2(v_lat, |v_long|), with the contact-point velocity projected on `forwardDir`/`sidewaysDir`.
- WheelCollider: ω = rpm × 2π/60 [V:U24].
- ArticulationBody: ω = (ω_wheel − ω_chassis)·axle, from world-space `angularVelocity` in rad/s [V:U27]. `jointVelocity` (reduced space, rad/s [V:U26]) is the cross-check (see C6).

**False positives.** Skid-steer turns slip by design, so report straight segments separately. Pin solver iterations, which change WheelCollider behaviour [S:S4].

**Defect and control.** Defect: friction stiffness 0.1, so wheels spin and the robot gets stuck. Control: stiffness 1.

**Status.** Soft, plus spin counts toward the stuck gate.

## 3. Determinism and timing

- **`Time.captureDeltaTime` exists in 6000.3.** "Time.time increases at an interval of captureDeltaTime … regardless of real time"; it does not affect `unscaledTime` [V:U7]. `captureFramerate` is its rounded reciprocal [V:U8].
  - **Recommendation [I]:** set it to 0.02 = fixedDeltaTime. Each frame then advances exactly one step, capture stalls cannot cause catch-up, and probes land on exact steps. Assert this with the `step` column.
- **Enhanced Determinism, exact wording:** "Simulation in the scene is consistent regardless the actors present, provided that the game inserts the actors in a deterministic order. This mode sacrifices some performance to ensure this additional determinism" [V:U10].
- **Run-to-run reproducibility.** No official statement covers WheelCollider or ArticulationBody. A community post says the flag "should" make one machine repeatable [S:S3]; older posts report colliding vehicles diverging after 10–20 s [S:S4].
  - **Plan:** in burn-in, run 5 identical replays per family, hash the telemetry, and report the first divergent step and the maximum deviation. Set gate tolerances above that deviation.
- **`Physics.ContactEvent` exists in 6000.3.** It runs after the transform sync [V:U13] and is "a lot faster than OnCollisionEnter", with no numbers given [V:U13b]. No published `ComputePenetration` cost was found, so log `metric_us`.
- **When `SyncTransforms` is needed** [V:U18]: after Transform edits in Update, coroutines or EditMode code, before Overlap, Raycast, Linecast or CheckCapsule. That covers the Linecast grid, the nav sweep and the builder clearance checks. It is not needed in FixedUpdate or for `ComputePenetration` with explicit poses.

## 4. Job budget (timeout 165 s)

**Baseline.** S0 measured warm 70.2 s and cold 150.0 s for a *smoke* job (stage2_map §6); the cold full pipe run took ≈ 160 s (docs_status). **Cold jobs already have only 5–15 s of headroom.**

| Addition | +s (warm) |
|---|---|
| Telemetry v2 (~60 columns) and ContactEvent | 0.05–0.1 |
| M2 queries | 0.2–1.7 |
| M3 bake, sweeps, objects/navtrace | 0.6–3.5 |
| M1 stream, full-res probes, Linecasts | 2.2–5.5 |
| Physics drivers vs kinematic (+0.5–3 ms/step) | 0.8–4.5 |
| ~10 assert-only named tests | 1–5 |
| Per-label masks, 12 labels instead of 7 (45 × 30–60 ms) | 1.4–2.7 |
| Family scene load (pre-baked assets; unmeasured) | 5–20 |
| **Total** | **≈ 11–43** |

- **Warm:** 81–113 s, which fits.
- **Cold:** 161–203 s, which does **not** fit.
- **Decision [I]:** make the warm Library snapshot mandatory and equal across cells, or split capture into a second job, which costs worker-seconds under DEC-2's (12 + 3) × (timeout + 15) ≤ 2,700.
- **If still over, drop in this order:**
  1. the fallback;
  2. the M1 cadence, 0.5 s → 1 s;
  3. the full-res probes;
  4. the Linecast grid, to 16²;
  5. move prop–prop checks to every 10th step.
- **Never drop** M2, M4b or M5.
- **Storage:** about 11 MB per job, or ≈ 165 MB per run (relevant to DEC-13).

## 5. Seeded dynamic-defect library

Every defect passes static checks at t = 0 except D5, which is caught at t = 0 by design.

| ID | Defect (clean control) | Metric |
|---|---|---|
| D1 | Robot shadow casting Off (On) | M1a, M1d |
| D2 | `shadowDistance` 8 m (settable [V:U41]) while the robot drives 15 m from `interior_fixed` (40 m) | M1a at t = 20 (fade channel) |
| D3 | Sun parented to the robot (world-parented) | M1c, light-pose drift |
| D4 | Kinematic door closes across the route at t = 8 s, no obstacle carving (carving on) | M2a (kinematic pair), M3 |
| D5 | Chair moved 0.6 m after the bake (rebake) | M3 blocked(0), then M2a |
| D6 | Cart parks at t = 5 s with carving off (carving on) | M3 stale/stuck |
| D7 | Table 0.10 m from the humanoid path (0.40 m) | M2b |
| D8 | Agent 1.6 m/s vs a 1.0 m/s clip (matched) | M4a |
| D9 | `baseOffset` −0.05 m (0) | M4b |
| D10 | Centre of mass at 0.6 m on a 20° ramp; friction stiffness 0.1 variant (0.15 m; stiffness 1) | M5; M6 then stuck |

Labels stay hidden from prompts (DEC-9 lesson).

## 6. Contradictions between notes, resolved

- **C1.** unity_mechanics §5(a) uses a replacement-shader pass. It is unavailable in URP [S:S2]; use a RenderObjects override with the documented shadow functions [V:U3,U4].
- **C2.** evaluation_methodology §6(b) needs frozen time for its toggle. Two synchronous requests in one step need no freeze [V:U6, I]. Script mode bypasses FixedUpdate [V:U12]. Its "exposure-invariant" claim holds only above the radiance floor.
- **C3.** The `captureDeltaTime` page that 404'd in unity_mechanics §3/§11 is verified today [V:U7].
- **C4.** "Callbacks need a non-kinematic Rigidbody" and "Contact Pairs Mode enables kinematic pairs" are both true [V:U10]. M2 relies on `ComputePenetration` regardless.
- **C5.** GMD's 2.5 cm per frame must be normalised to 0.5 m/s [V:A1, R].
- **C6.** The Nav2 example converts wheel targets to degrees with `Rad2Deg` [V:S5], but the 6000.3 `ArticulationDrive.targetVelocity` page says rad/s [V:U29]. **Unresolved:** M6 uses `angularVelocity`, and an EditMode free-spin calibration test decides.
- **C7.** evaluation_methodology §10.2 uses 150 s per cold job; the full cold run measured ≈ 160 s.
- **C8.** The "verified" WheelHit slip fields (assets §5.3) are verified for sign only; units are undocumented [V:U22].

## 7. Open questions

1. Does an empty-filter renderer still render shadow casters? (spike)
2. Is today's PlayMode episode wall-clock-locked? This decides whether `captureDeltaTime` speeds the job up or slows it down.
3. What do `ComputePenetration` calls and probes cost on the RTX 3060?
4. How large is WheelCollider and ArticulationBody replay divergence?
5. Do spot/point-light shadows get a hard gate?
6. Can `ObjectIdRequest` (editor-only [V:U6]) replace the per-label mask passes?

## 8. Sources (fetched 2026-10-15 unless marked)

U1 https://docs.unity3d.com/6000.3/Documentation/ScriptReference/Camera.SetReplacementShader.html · U2 …/ScriptReference/Camera.RenderWithShader.html · U3 https://docs.unity3d.com/6000.3/Documentation/Manual/urp/renderer-features/renderer-feature-render-objects.html · U4 …/Manual/urp/use-built-in-shader-methods-shadows.html · U5 …/Manual/urp/User-Render-Requests.html · U6 …/ScriptReference/Rendering.RenderPipeline.SubmitRenderRequest.html · U7 …/ScriptReference/Time-captureDeltaTime.html · U8 …/ScriptReference/Time-captureFramerate.html · U9 …/ScriptReference/Time-timeScale.html · U10 …/Manual/class-PhysicsManager.html · U11 …/ScriptReference/SimulationMode.html · U12 …/ScriptReference/Physics.Simulate.html · U13 …/ScriptReference/Physics.ContactEvent.html · U13b https://docs.unity.com/en-us/engine/6000.3/script-reference/unityengine/physics/contactevent · U14 …/ScriptReference/Collider-providesContacts.html · U15 …/ScriptReference/ContactPairPoint.html · U16 …/ScriptReference/ContactPoint-separation.html · U17 …/ScriptReference/Physics.ComputePenetration.html · U18 …/ScriptReference/Physics.SyncTransforms.html · U19 …/ScriptReference/Physics.ClosestPoint.html · U20 …/ScriptReference/Physics.Linecast.html · U21 …/ScriptReference/Physics.Raycast.html · U22 …/ScriptReference/WheelHit.html · U23 …/ScriptReference/WheelCollider.GetGroundHit.html · U24 …/ScriptReference/WheelCollider-rpm.html · U25 …/Manual/class-WheelCollider.html · U26 …/ScriptReference/ArticulationBody-jointVelocity.html · U27 …/ScriptReference/ArticulationBody-angularVelocity.html · U28 …/ScriptReference/ArticulationBody-linearVelocity.html · U29 …/ScriptReference/ArticulationDrive-targetVelocity.html · U30 …/ScriptReference/AI.NavMeshObstacle-carving.html · U31 …/ScriptReference/AI.NavMeshAgent-isPathStale.html · U32 …/ScriptReference/AI.NavMeshAgent-pathStatus.html · U33 …/ScriptReference/AI.NavMesh.CalculatePath.html · U34 …/ScriptReference/AI.NavMesh.Raycast.html · U35 …/ScriptReference/AI.NavMeshPath-corners.html · U36 https://docs.unity3d.com/Packages/com.unity.ai.navigation@2.0/manual/NavMeshSurface.html · U37 …/ScriptReference/Animator.GetBoneTransform.html · U38 …/ScriptReference/Light-shadows.html · U39 …/ScriptReference/Rendering.ShadowCastingMode.html · U40 …/Manual/urp/universalrp-asset.html · U41 https://docs.unity3d.com/Packages/com.unity.render-pipelines.universal@17.3/api/UnityEngine.Rendering.Universal.UniversalRenderPipelineAsset.html · U42 …universal@17.3/api/UnityEngine.Rendering.Universal.UniversalAdditionalCameraData.html · U43 …/Manual/urp/renderer-feature-screen-space-shadows.html ("…" = https://docs.unity3d.com/6000.3/Documentation)

A1 Karunratanakul et al., "Guided Motion Diffusion for Controllable Human Motion Synthesis", https://arxiv.org/html/2305.12577 §6.1.
S1 [secondary] https://discussions.unity.com/t/render-graph-updates-in-unity-6-3/1668122 (oliverschnabel, "Official" tag, 2025-07-17).
S2 [secondary] https://discussions.unity.com/t/camera-renderwithshader-in-urp/919439 (2023). https://issuetracker.unity3d.com/issues/srp-camera-dot-setreplacementshader-does-not-work now returns 404; its "By Design" status comes from a search snippet only.
S3 [secondary] https://discussions.unity.com/t/struggles-reproducing-physics-simulation-with-physics-simulate/918136 (2023).
S4 [secondary] https://discussions.unity.com/t/replaying-physics-same-results-each-time-or-different/617355 (2016). Solver-iteration report, from a search snippet and not fetched: https://forum.unity.com/threads/bug-solver-iteration-count-vs-wheel-colliders-strange-relationship.285436/
S5 [verified code] https://raw.githubusercontent.com/Unity-Technologies/Robotics-Nav2-SLAM-Example/main/Nav2SLAMExampleProject/Assets/Scripts/AGVController.cs
