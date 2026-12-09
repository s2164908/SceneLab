using UnityEngine;

namespace SceneLab.V3.Hazards
{
    // Where a straight-command actor is sent, as the built scene routes it. The build manifest
    // reports this so the verifier can compare the built goal with the declared one.
    public sealed class RouteMarkerV3 : MonoBehaviour
    {
        public Vector2 goal;
        public string mode = "straight_line";
    }
}
