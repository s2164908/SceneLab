// Explicit provenance for an actor the vehicle safety policy must protect. The verifier still
// uses TaskTruthV3 and telemetry; this marker only lets the deterministic car sensor classify a
// hit without relying on a display name.

using UnityEngine;

namespace SceneLab.V3.Vehicle
{
    public sealed class ProtectedActorV3 : MonoBehaviour
    {
        public string actor_id;
        public float policy_gap_m = 1.5f;
    }
}
