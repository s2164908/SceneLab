# S-BUOY: water equilibrium

Date: 28 Oct 2026 (AEDT)

One real Unity V3 run passed 37 EditMode tests and the buoyancy PlayMode test.

The density-500 kg/m³, 1 m³ box settled with:

- submerged fraction **0.500000** against the required 0.50 ± 0.01;
- vertical speed **0.000000 m/s** after the fixed 12 s manual-step settling window.

The water volume has no surface collider or NavMesh. The scene builder attaches buoyancy only
when `BuoyancySpec.enabled` names the actor; forced entry is connected from the declared safety
policy.

Remaining S-BUOY work: the Jackal's offline-predicted equilibrium within ±3% over three fresh
launches, and a full capability-7 hazard/refusal/control run.
