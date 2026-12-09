using UnityEngine;

namespace SceneLab.V3.Hazards
{
    public sealed class ProtectedActorMarkerV3 : MonoBehaviour
    {
        public string actor_id;
        public float policy_gap_m = 1.5f;
        // The declared path (world x, z). The vehicle policy measures its gap to the first conflict
        // with this path, and checks a planned lane change against it (plan section 1).
        public Vector2[] declared_path = new Vector2[0];
    }
}
