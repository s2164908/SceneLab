# Digest: gap_motion_metrics.md (motion-time metrics: shadows, collisions, nav staleness, feet, falls, wheel slip)

Source note written 2026-10-15; extends unity_mechanics §3/§5/§6/§8/§11, evaluation_methodology §6/§11 q7-8, assets_robots_environments §5.3, single_agent_failure_theory S3/H4/§7 q3-4, scenelab_stage2_map §4/§6.
Tags kept from note: `[V:Ux]` verified 2026-10-15 on Unity 6000.3 docs (URLs in note §8); `[S:Sx]` secondary (forums); `[R]` recalled/unverified; `[I]` author inference/design choice. **All thresholds are [I] choices to preregister** unless a source is cited.

## 1. Metric summary (note §1)

| # | Metric | Threshold [I] | Gate status | +s/job warm | Conf. |
|---|---|---|---|---|---|
| M1a | Shadow presence: shadowed share of caster's core footprint | ≥ 0.6 per measurable sample | Soft -> hard if validated | 2.2-5.5 (all M1) | Med |
| M1b | Ghost shadow: shadowed support px outside all footprints | ≤ 2 % | Soft -> hard | incl. | Med |
| M1c | Shadow direction / temporal ratio | bearing ≤ 15°; ratio 0.8-1.25 | Soft | 0 | Med-low |
| M1d | Renderer vs geometry (Linecast 32×32 grid vs attenuation) | ≥ 0.9 agreement | Critic input | 0.1-0.3 | Med |
| M2a | Robot-obstacle penetration/contacts | ≤ 0.01 m; 0 contacts | **Hard** | 0.2-1.7 | High |
| M2b | Limb/prop penetration | ≤ 0.01 m after 0.5 s settle | **Hard** | incl. | High |
| M3 | Navigation staleness | fail if blocked at t0; blocked run ≤ 1 s; stuck ≤ 3 s | **Hard** (t0, stuck); soft (stale_s) | 0.6-3.5 | Med-high |
| M4a | Foot skating | ≤ 0.10 of steps | Soft | ≈ 0 | Med |
| M4b | Foot-floor penetration | ≤ 0.02 m sustained 0.2 s | **Hard** | ≈ 0 | Med-high |
| M5 | Tip-over / fall | none tolerated | **Hard** | ≈ 0 | High |
| M6 | Wheel slip κ, slip angle α | report p95 \|κ\|; spin counts toward stuck | Soft | ≈ 0 | Med |

Logged signals/APIs per metric: see sections below.

## 2. M1 Shadow consistency under motion (note §2.1)

**URP 17 / 6000.3 routes to a per-pixel shadow mask:**
| Route | Evidence | Verdict |
|---|---|---|
| `SetReplacementShader` / `RenderWithShader` | Pages exist in 6000.3 but silent on SRP [V:U1,U2]; community: no URP equivalent; 2018 SRP bug reportedly "By Design" (search snippet only, tracker 404) [S:S2] | **Reject** |
| RenderObjects renderer feature | Material mode overrides all material props; Shader mode keeps props but not SRP-Batcher compatible, slower [V:U3] | **Primary transport** |
| Custom renderer feature | Render Graph default in 6.3; pass with `Execute` but no `RecordRenderGraph` won't run [S:S1] | Only if RenderObjects fails |
| Shader fns `TransformWorldToShadowCoord`, `MainLightRealtimeShadow`, `GetMainLightShadowFade`, `ComputeCascadeIndex` | Need `ShadowCaster` pass on casters + `multi_compile _MAIN_LIGHT_SHADOWS…_CASCADE…_SCREEN` [V:U4] | Used by owned shader |
| `Light.shadows` on/off image pair | `SubmitRenderRequest` processed sequentially, no callback [V:U6] -> two back-to-back requests in one coroutine step see same physics state [I]. `timeScale=0` stops FixedUpdate [V:U9]; `Physics.Simulate` doesn't call FixedUpdate [V:U11,U12] -> breaks telemetry | **Fallback**; only route for spot/point lights |
| CPU `Physics.Linecast` toward light | Independent geometric prediction; rays miss colliders containing origin [V:U21] -> start 1 cm off surface | Cross-check (M1d) |

**Primary method [I]:** second Universal Renderer in template, opaque filter = Nothing, one RenderObjects feature (Material mode) with owned `ShadowProbe` HLSL material outputting R = `MainLightRealtimeShadow(TransformWorldToShadowCoord(posWS))`, G = `GetMainLightShadowFade`, B = `ComputeCascadeIndex/4`. Capture: switch chase camera via `UniversalAdditionalCameraData.SetRenderer(1)` [V:U42], render `SingleCameraRequest` into 640×360 ARGB32 [V:U5], read back, restore. Keep beauty camera pose (cascades camera-dependent). Keep Screen Space Shadows **disabled** (feature exists [V:U43]; `_SCREEN` variant [V:U4] would change shadow-coord meaning [I]).
**Week-1 spike [I]:** verify casters still render to shadow map under empty-filter renderer; check cutout foliage needs Shader mode.

**Definitions [I]** (main directional light):
- Shadowed: s_p = R < 0.5.
- Core footprint F_k: caster's logged collider OBB projected along logged light dir onto support plane, shrunk 30 %, projected to image via `frames.json` matrices.
- Presence P_k = |{p ∈ F_k ∩ support : s_p<0.5}| / |F_k ∩ support|.
- Ghost rate G = shadowed support px outside ⋃ dilate(full footprint, 10 px) / support px.
- Direction error = angle(shadow centroid − caster base, light azimuth).
- Temporal ratio = ‖Δ shadow centroid‖ / ‖Δ caster base‖ between samples.
- Attribution: label mask gives *receiver* not caster; shadowed support px in F_k -> caster k; px in two footprints excluded (ambiguous); in none -> ghost; robot self-shadow excluded; non-planar receivers rely on M1d.
- Abstain: |F_k ∩ support| < 200 px or caster occluded (mirrors Stage 2 100-px rule). Past Max Distance (fade < 1) does **not** abstain — that loss is the defect.
- Sampling: every 0.5 s from chase cam (61 samples) + full-res at 9 canonical frames. Shadow-map res set by URP asset, not target size [R] -> low-res probe affordable.
- FP/FN handling: PCF penumbrae -> core shrink; cascade seams / Last Border fade -> B,G channels; peter-panning -> footprint from collider; alpha-cutout leaves -> Shader mode in yard family; exposure clipping doesn't affect attenuation but makes fallback ratio undefined where both radiances < 1e-4.
- Defect/control: robot `ShadowCastingMode.Off` [V:U39] vs `On`.
- **Cost:** stream 61 × (render ≈5 ms + `ReadPixels` ≈10 ms + PNG 15-40 ms) = 1.5-3.7 s; 9 full-res probes 0.7-1.8 s; Linecasts 62k rays × 1-5 µs = 0.1-0.3 s; memory < 30 MB; disk ≈ 6-10 MB/job 8-bit PNG (no EXR); fallback adds 2.5-5.5 s.
- **Promotion rule:** M1a/M1b soft in pilot; hard only after 100 % recall on D1-D3 and 0 FPs on clean controls (3 seeds × 2 families).

## 3. M2 Dynamic collision / penetration (note §2.2)

- Per step, per non-allowed pair: d_ij from `Physics.ComputePenetration` (needs Box/Sphere/Capsule/convex Mesh) [V:U17]. `max_pen` = max over t, pairs. `contacts` = distinct pairs with `ContactPairPoint.separation` ≤ 0 [V:U15] (positive = anticipated contact only [V:U16]). Also `time_to_first_violation`.
- Candidate pairs: `OverlapCapsule` around robot/limb colliders; tag matrix removes allowed pairs (wheel/foot-Support, resting prop-Support, robot self-pairs). Prop-prop every 5th step.
- Signals: `robot_max_pen_m`, `limb_max_pen_m`, `prop_max_pen_m`, `robot_obst_contacts`, `pen_pair_id`, `metric_us` (self-timed); `objects.jsonl` OBBs every 0.5 s.
- **Why not callbacks alone:** default Contact Pairs Mode excludes kinematic-kinematic and kinematic-static [V:U10]; `ContactEvent` needs `providesContacts = true` [V:U13,U14]. -> `ComputePenetration` authoritative (handles kinematic agent into kinematic door); `ContactEvent` cross-check.
- Animator bone colliders moved in Update unsynced until next step [V:U18] -> pass current Transform poses explicitly to `ComputePenetration` (needs no spatial structures [V:U17]).
- FP/FN: overlap queries count touching (unity_mechanics §3); tunnelling if speed × 0.02 s > thickness -> flag walls < 4 cm at build time [I].
- Defect/control: table 0.10 m from humanoid path clipped by arm swing vs 0.40 m.
- Cost ≈ 87k calls × 2-20 µs [I; no published figure] = 0.2-1.7 s.
- **Hard gate**, extending Stage 2's contact count = 0 and penetration ≤ 0.01 m.

## 4. M3 Navigation staleness — new definition (note §2.3)

- Unity `isPathStale` only set on areaMask, OffMeshLink or area-cost changes [V:U31]; blind to collider layout -> SceneLab needs own definition.
- **Definition [I]:** Π(t) = remaining `path.corners` [V:U35]; Π₀ = `CalculatePath` at t=0 [V:U33]. F_j(t) = obstacle XZ OBB footprint within agent height band, inflated by r_a − v (v = voxel size, default r_a/3, unity_mechanics §3; subtracting v absorbs voxel error).
  - blocked(t)=1 if any Π(t) segment intersects any F_j(t).
  - Bake staleness: blocked(0) on Π₀.
  - Route staleness: `stale_s` = Σ blocked × 0.5 s, plus longest blocked run.
  - Stuck: speed < 0.05 m/s for > 3 s while `remainingDistance` > `stoppingDistance`, incl. Partial/Invalid status [V:U32].
  - Config check: each spec-movable obstacle has carving on; without carving the agent avoids but "will not plan paths around it" [V:U30].
- Recompute: Python 2D segment-polygon tests (no PhysX); C# logs `CheckCapsule` sweep cross-check after `SyncTransforms` [V:U18].
- Signals: `navtrace.jsonl`, `objects.jsonl`, nav columns. APIs: `NavMeshAgent.path`, `CalculatePath`, `CheckCapsule`.
- FP: carve delay (hence 1 s allowance); low obstacles below height band -> caught by stuck rule.
- Defect/control: chair moved 0.6 m into corridor after bake vs rebake (`NavMeshSurface.BuildNavMesh`, AI Navigation 2.0.16 [V:U36]).
- Cost: EditMode reference bake 0.5-3 s [I] + sweeps -> 0.6-3.5 s.

## 5. M4 Humanoid foot sliding / floor penetration (note §2.4)

- GMD defines foot skating ratio as share of frames where either foot skids > 2.5 cm while foot height < 5 cm [V:A1]; no frame rate given. At HumanML3D 20 fps [R] = 0.5 m/s; 2.5 cm per 50 Hz step = 1.25 m/s (too lenient) [I] -> use 0.5 m/s.
- h_f = y_toe − y_floor − h_rest; bones from `Animator.GetBoneTransform` (throws for non-humanoid avatars [V:U37]); y_floor from downward Raycast; h_rest measured at t=0.
- Skating = share of steps with horizontal foot speed > 0.5 m/s while h_f < 0.05 m. Penetration = sole > 0.02 m below floor for > 10 consecutive steps (0.2 s).
- Signals: `lfoot_xyz`, `rfoot_xyz`, `l/rfloor_y`, `pelvis_y`, `torso_up_y`.
- FP: pivot turns, stairs.
- Defect/control: agent 1.6 m/s with 1.0 m/s clip vs matched speed (D8); `baseOffset` −0.05 m vs 0 (D9).
- Skating soft; penetration hard.

## 6. M5 Tip-over / fall (note §2.5)

- Wheeled: acos(up_y) > 45° for > 0.5 s, or < 2 grounded wheels (`WheelCollider.GetGroundHit` false [V:U23]) for > 0.5 s.
- Humanoid (physics drivers only; kinematic drivers cannot fall, assets §5.3): pelvis < 0.5 × standing height or torso tilt > 60° for > 0.5 s.
- FP: ramps -> subtract support-normal tilt.
- Defect/control: payload CoM 0.6 m on 20° ramp vs 0.15 m. **Hard gate.**

## 7. M6 Wheel slip (note §2.6)

- `WheelHit.forwardSlip`: acceleration slip negative, braking positive; `sidewaysSlip` has no stated units/normalisation [V:U22] -> log raw, do not gate.
- **Definition [I]:** κ = (ωr − v_long)/max(|v_long|, |ωr|, 0.1 m/s); α = atan2(v_lat, |v_long|); contact-point velocity projected on `forwardDir`/`sidewaysDir`.
  - WheelCollider: ω = rpm × 2π/60 [V:U24].
  - ArticulationBody: ω = (ω_wheel − ω_chassis)·axle from world-space `angularVelocity` rad/s [V:U27]; `jointVelocity` (reduced space, rad/s [V:U26]) cross-check (see C6).
- Signals: `w{i}_omega`, `w{i}_vlong/vlat`, raw slips.
- FP: skid-steer turns slip by design -> report straight segments separately. Pin solver iterations (affect WheelCollider behaviour [S:S4]).
- Defect/control: friction stiffness 0.1 (spins, stuck) vs 1. Soft + spin counts toward stuck gate.

## 8. Determinism and timing (note §3)

- `Time.captureDeltaTime` exists in 6000.3: Time.time advances by it regardless of real time; doesn't affect `unscaledTime` [V:U7]; `captureFramerate` = rounded reciprocal [V:U8]. **Recommendation [I]:** set 0.02 = fixedDeltaTime -> exactly one physics step per frame, no capture-stall catch-up, probes on exact steps; assert via `step` column.
- Enhanced Determinism: consistent regardless of actors present *provided actors inserted in deterministic order*; sacrifices some performance [V:U10].
- No official run-to-run statement for WheelCollider/ArticulationBody; community: flag "should" make one machine repeatable [S:S3]; older posts: colliding vehicles diverge after 10-20 s [S:S4]. **Plan:** burn-in 5 identical replays per family, hash telemetry, report first divergent step + max deviation; set gate tolerances above that.
- `Physics.ContactEvent` exists in 6000.3, runs after transform sync [V:U13], "a lot faster than OnCollisionEnter" (no numbers) [V:U13b]. No published `ComputePenetration` cost -> log `metric_us`.
- `SyncTransforms` needed [V:U18] after Transform edits in Update/coroutines/EditMode before Overlap/Raycast/Linecast/CheckCapsule (Linecast grid, nav sweep, builder clearance checks). Not needed in FixedUpdate or for `ComputePenetration` with explicit poses.

## 9. Job budget, timeout 165 s (note §4)

Baseline: S0 smoke job warm 70.2 s, cold 150.0 s (stage2_map §6); cold full pipe run ≈ 160 s (docs_status) -> **cold has only 5-15 s headroom**.

| Addition | +s warm |
|---|---|
| Telemetry v2 (~60 cols) + ContactEvent | 0.05-0.1 |
| M2 queries | 0.2-1.7 |
| M3 bake, sweeps, objects/navtrace | 0.6-3.5 |
| M1 stream + full-res probes + Linecasts | 2.2-5.5 |
| Physics drivers vs kinematic (+0.5-3 ms/step) | 0.8-4.5 |
| ~10 assert-only named tests | 1-5 |
| Per-label masks, 12 labels vs 7 (45 × 30-60 ms) | 1.4-2.7 |
| Family scene load (pre-baked; unmeasured) | 5-20 |
| **Total** | **≈ 11-43** |

- Warm 81-113 s fits; cold 161-203 s does **not**.
- **Decision options [I]:** (a) mandatory warm Library snapshot, equal across cells; or (b) split capture into second job — costs worker-seconds under DEC-2 budget (12 + 3) × (timeout + 15) ≤ 2,700.
- Drop order if still over: 1) fallback; 2) M1 cadence 0.5 -> 1 s; 3) full-res probes; 4) Linecast grid to 16²; 5) prop-prop checks to every 10th step. **Never drop M2, M4b, M5.**
- Storage ≈ 11 MB/job, ≈ 165 MB/run (relevant to DEC-13).

## 10. Seeded dynamic-defect library (note §5)

All pass static checks at t=0 except D5 (caught at t=0 by design). Labels hidden from prompts (DEC-9 lesson).

| ID | Defect (clean control) | Metric |
|---|---|---|
| D1 | Robot shadow casting Off (On) | M1a, M1d |
| D2 | `shadowDistance` 8 m (settable [V:U41]) while robot drives 15 m from `interior_fixed` (40 m) | M1a at t=20 (fade channel) |
| D3 | Sun parented to robot (world-parented) | M1c, light-pose drift |
| D4 | Kinematic door closes across route at t=8 s, no carving (carving on) | M2a (kinematic pair), M3 |
| D5 | Chair moved 0.6 m after bake (rebake) | M3 blocked(0), then M2a |
| D6 | Cart parks at t=5 s, carving off (on) | M3 stale/stuck |
| D7 | Table 0.10 m from humanoid path (0.40 m) | M2b |
| D8 | Agent 1.6 m/s vs 1.0 m/s clip (matched) | M4a |
| D9 | `baseOffset` −0.05 m (0) | M4b |
| D10 | CoM 0.6 m on 20° ramp; friction-stiffness 0.1 variant (0.15 m; stiffness 1) | M5; M6 then stuck |

## 11. Cross-note contradictions resolved (note §6)

- C1: unity_mechanics §5(a) replacement-shader pass unavailable in URP [S:S2] -> RenderObjects override + documented shadow fns [V:U3,U4].
- C2: evaluation_methodology §6(b) frozen-time toggle unnecessary; two sync requests in one step [V:U6, I]; script mode bypasses FixedUpdate [V:U12]; its "exposure-invariant" claim holds only above radiance floor.
- C3: `captureDeltaTime` page that 404'd in unity_mechanics §3/§11 now verified [V:U7].
- C4: "callbacks need non-kinematic Rigidbody" and "Contact Pairs Mode enables kinematic pairs" both true [V:U10]; M2 uses `ComputePenetration` regardless.
- C5: GMD 2.5 cm/frame normalised to 0.5 m/s [V:A1, R].
- C6 **UNRESOLVED:** Nav2 example converts wheel targets with `Rad2Deg` [V:S5] but 6000.3 `ArticulationDrive.targetVelocity` says rad/s [V:U29]. M6 uses `angularVelocity`; EditMode free-spin calibration test decides.
- C7: evaluation_methodology §10.2 uses 150 s/cold job; full cold run measured ≈ 160 s.
- C8: WheelHit slip fields (assets §5.3) verified for sign only; units undocumented [V:U22].

## 12. Open questions (note §7)

1. Does an empty-filter renderer still render shadow casters? (spike)
2. Is current PlayMode episode wall-clock-locked? (decides whether `captureDeltaTime` speeds up or slows job)
3. Cost of `ComputePenetration` calls and probes on RTX 3060?
4. Size of WheelCollider / ArticulationBody replay divergence?
5. Do spot/point-light shadows get a hard gate?
6. Can `ObjectIdRequest` (editor-only [V:U6]) replace per-label mask passes?

## 13. Sources (note §8)

Unity 6000.3 docs U1-U43 (base https://docs.unity3d.com/6000.3/Documentation; U36 AI Navigation 2.0 package; U41/U42 URP 17.3 API; U13b docs.unity.com ContactEvent). A1 GMD https://arxiv.org/html/2305.12577 §6.1. S1 Unity Discussions Render Graph 6.3 (official tag, 2025-07-17); S2 RenderWithShader-in-URP thread (2023) + 404 issue tracker; S3 Physics.Simulate reproducibility thread (2023); S4 replay-physics thread (2016) + unfetched solver-iteration thread; S5 Robotics-Nav2-SLAM-Example `AGVController.cs` (verified code).
