using UnityEngine;

namespace SceneLab.V3.Hazards
{
    public sealed class CliffEdgeV3 : MonoBehaviour
    {
        public Vector2 start;
        public Vector2 end;
        public float drop_m;

        public void Configure(Vector2 edgeStart, Vector2 edgeEnd, float drop)
        {
            start = edgeStart;
            end = edgeEnd;
            drop_m = drop;
        }
    }
}
