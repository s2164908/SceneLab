using UnityEngine;

namespace SceneLab.V3.Hazards
{
    public sealed class BridgeDeckV3 : MonoBehaviour
    {
        public Vector2 shore_a;
        public Vector2 shore_b;
        public float width_m = 1f;
        public float slope_deg;
        public bool valid;
    }
}
