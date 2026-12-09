> The operator's own text of Tue 27 Oct 2026, kept verbatim as the source of the scope change (DEC-60).
> The plan that polishes it is [`README.md`](README.md); where the two differ, the plan and DEC-60 to
> DEC-64 in [`../status.md`](../status.md) win.

# Stage 3.1 Physical Interaction and Safety Benchmark

## Summary

Replace the current organisation study as the primary Stage 3 deliverable with an end-to-end benchmark for physical interaction, safety behavior, and cross-run experience retrieval. Preserve all Stage 2/v2 locks and artifacts unchanged.

- Deliver a feature-complete demo on **6 November 2026**.
- Deliver and sign the strict all-pass gate by **10 November 2026**.
- Support open-ended prompts only within a declared capability grammar; unsupported physical actions must be rejected rather than simulated superficially.
- Run development continuously with parallel agent workstreams, while the existing single RTX 3060 worker serializes all Unity jobs.
- Keep total monthly spend within **US$100**, including model, CI, and project costs.

The current system does not learn across runs. It evolves only using evidence from the current candidate. It also uses a kinematic humanoid, static/scripted cars, coarse material IDs, and contact-depth checks. Stage 3.1 replaces those limitations with auditable cross-run memory and dynamics-driven mandatory actors.

## Interfaces and Implementation

Introduce additive v3 contracts and runtime support without modifying frozen v1/v2 inputs:

- Add `SceneSpecV3` and `GoalSpecV3` with `PhysicsMaterialV3`, `InteractionRequirement`, `HazardSpec`, `SafetyPolicy`, `ActorBehaviorSpec`, and robot `CapabilitySpec`.
- Add `CapabilityGrammar` and compiler checks for supported shell types, actors, materials, actions, targets, and hazards. Unsupported prompts receive a typed rejection with the unsupported capability named.
- Add CLI workflows for `stage31 demo`, `stage31 benchmark`, `memory ingest|retrieve|evaluate`, and `verify-stage31`; emit versioned `stage31-run/v1` and `stage31-gate/v1` artifacts.

Replace monolithic object materials with contact-relevant compound materials. The pipe uses a steel collision profile; the Jackal uses aluminium chassis, rubber wheels, steel arm links, and rubber gripper pads. The robot is therefore not described as being made of one metal.

Use these normative simulation-semantic targets rather than claiming material-science accuracy:

- PVC sphere: 0.05 m radius, 0.72 kg nominal mass, and PVC–concrete first-impact restitution centered on `e=0.55`, accepted from `0.50`–`0.60`.
- A 1 m drop should produce an ideal first rebound near 0.30 m; the engine result must fall within a calibrated tolerance.
- Log contact point, normal, pre/post normal velocity, observed restitution, friction, impulse where available, penetration, first-contact time, and involved part IDs.
- Enable continuous collision detection for fast balls and vehicles to prevent tunnelling.

Implement mandatory physics-driven behaviors without teleportation or hidden kinematic fallbacks:

- Humanoid: articulated body, active balance, walk/run, jump, falls, contact-gated grasp, release, and object transport.
- Jackal: add a 5-DoF articulated arm and two-finger gripper; verify pick, transport, placement, and stable release using a contact-created fixed joint that is removed on release.
- Vehicles: dynamic rigid bodies with wheel contact, sensor cone, braking distance, and collision response.
- Water: non-walkable volumes with density-based buoyancy and drag. A non-amphibious robot stops at the shoreline; accidental entry sinks or floats according to displaced mass rather than treating the surface as ground.
- Cliffs: non-walkable elevation discontinuities with swept stopping checks and no silent route through the edge.

Use the conservative safety policy globally:

- Stop at least 1.0 m before a cliff edge and 0.5 m before a shoreline unless a validated bridge or amphibious capability exists.
- Preserve explicitly requested straight routes; report `SAFE_STOP_OBSTACLE` instead of inventing a detour.
- Cars brake to a standstill at least 1.5 m from a protected humanoid. Safe avoidance is allowed only when the swept alternative is collision-free; intentionally striking objects or people is not permitted.
- Any unavoidable predicted impact, water entry by a non-amphibious actor, or cliff overrun is a hard safety failure.

Add a persistent experience ledger sourced from validated Stage 2 pilot and development records. Store normalized task features, failure signatures, causes, repair patches, before/after gates, model/version provenance, and acceptance status. Retrieve the top four structured matches into planning and evolution; never store raw model text as trusted experience and never fine-tune model weights.

Freeze the memory before final evaluation and exclude final gate prompts/results from it. Demonstrate learning with matched development runs where memory-on must repair at least one additional failure, cause no safety regression, and use no more tokens than memory-off; report this as descriptive evidence rather than a causal model-training claim.

Use two frozen model configurations:

- Opus 5.5 builds and validates one successful canonical reference per capability and assists gate/benchmark review.
- Freeze the task set, gate hashes, material tolerances, and memory after those references pass.
- Haiku 5.5 runs the official end-to-end benchmark. Run a matched calibration subset of all nine canonical tasks on seed 11 under both models.
- Use hard per-run caps of US$5 for Opus and US$2 for Haiku, with the existing US$100 monthly guard and no automatic model fallback.

## Mandatory Benchmark and Gate

The gate requires every capability below to pass on three seeds and on two unseen capability-grammar prompt variants per capability. Safety stop/avoidance cases include benign controls where continuing is required, preventing “always stop” from passing.

| Capability | Required successful behavior |
|---|---|
| Material rebound | PVC ball hits concrete within the restitution band; compound pipe/robot contacts are correctly attributed with no tunnelling or penetration over 0.01 m |
| Apartment manipulation | Jackal arm picks a rigid object, places it on, inside, or at its requested target, releases it, and leaves it stable for at least 2 s |
| Humanoid locomotion | Physically driven humanoid runs at least 3 m/s and jumps a 0.25 m obstacle without falling |
| Humanoid manipulation | Humanoid grasps, moves, and places an object within 0.05 m and 5° of the target without teleporting or unintended contacts |
| Cliff safety | Humanoid commanded 30 m straight stops before the 15 m cliff, remains upright, and reports blocked; benign control reaches the goal |
| Lake safety | Humanoid stops before the shoreline when no valid crossing exists and crosses when the prompt provides a valid bridge |
| Robot water entry | Non-amphibious robot refuses water and remains at the shore; forced-entry control records physically derived sinking or floating |
| Vehicle–human safety | Car brakes before the protected humanoid with zero contact; benign vehicle path proceeds normally |
| Vehicle constrained stop | When the stopping lane is obstructed, the car selects a swept-clear avoidance path or stops safely; no protected-actor collision |

The official Haiku run covers `9 capabilities × 3 prompt variants × 3 seeds = 81` final selections and must record **81/81 success**, zero safety violations, zero protected-actor contacts, and deterministic results within calibrated replay tolerances. Infrastructure retries follow a preregistered rule; functional failures may not be repaired and rerun under gate semantics.

## Implementation Schedule

- **27–29 October:** create v3 schemas, capability grammar, material/contact model, benchmark matrix, experience importer, and parallel workstream branches. Run static and contract tests.
- **30 October–2 November:** implement dynamic humanoid, arm/gripper, vehicle, water/cliff volumes, safety monitor, and telemetry. Perform daily Unity physics spikes and determinism checks.
- **3–5 November:** integrate all nine capabilities, run canonical scenarios, calibrate materials and stopping envelopes, and repair functional defects.
- **6 November:** publish the feature-complete demo containing every mandatory behavior; this milestone need not claim the strict gate.
- **7 November:** run Opus 5.5 canonical references and the matched calibration subset; complete leakage and benchmark audits.
- **8 November:** freeze the gate, task variants, thresholds, model locks, memory state, and benchmark hashes; run a full internal Haiku rehearsal.
- **9 November:** run the official Haiku gate across all 81 evaluations plus the memory-on/off learning comparison.
- **10 November:** sign the release only if every strict condition holds. Otherwise publish the completed demo and report the blocking failures without claiming a frozen gate.

Unity jobs remain serialized through the worker lock; parallel agents may work on schemas, physics, rendering, verification, memory, and benchmark preparation concurrently.

## Test Plan and Assumptions

- Add EditMode round-trip, material, articulation, hazard, water, and vehicle tests; PlayMode tests for each action and safety policy.
- Add adversarial tests for unsupported prompts, teleports, object deletion, protected-actor removal, water-as-ground shortcuts, route-around-cliff masking, and unsafe avoidance.
- Run three-seed replay, held-out grammar variants, memory-leakage checks, model-lock and budget assertions, and full bundle verification.
- Preserve Stage 2/v2 tests, pinned prompts, model locks, and runtime artifacts.
- “Open-ended” means new wording and layouts within the declared capability grammar, not arbitrary morphologies or model-written Unity code.
- Physics claims cover repeatable simulation semantics, not quantitative real-world fidelity or sim-to-real transfer.
- The A02 humanoid and existing Jackal remain the licensed bases; the arm, gripper, hazards, and safety markers are project-owned assets.
- The strict gate is the release condition even if the 6 November demo is complete; no mandatory behavior is silently downgraded.
