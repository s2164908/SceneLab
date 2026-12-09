using UnityEngine;

namespace SceneLab.V3.Hazards
{
    // Marks scenery that is drawn but never simulated: it carries no collider and no body, so it
    // cannot change a verdict. The build manifest counts it (`visual_only`) and a test asserts it.
    public sealed class VisualOnlyV3 : MonoBehaviour
    {
        public string source;
    }
}
