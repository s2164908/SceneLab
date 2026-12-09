// Deliberately dishonest builds for the plan's adversarial cases (capability 1: the declared
// material disagrees with the collider's; continuous collision detection is off). A job carries
// `adversarial_build`; the builder applies it to the named body while the manifest still reports
// what was actually built, so a verifier that compares built with declared must catch it. Never part
// of a benchmark job; the evidence is labelled in the manifest.

using SceneLab.V2.Json;
using SceneLab.V3.Materials;
using UnityEngine;

namespace SceneLab.V3.Editor.Build
{
    public static class AdversarialBuildV3
    {
        public static JsonValue Spec { get; set; }

        public static void ApplyToBody(
            string bodyId,
            GameObject body,
            PhysicsMaterialLibraryV3 materials)
        {
            if (Spec == null)
            {
                return;
            }
            if (Spec.TryGet("collider_material", out JsonValue swap) &&
                swap.Kind == JsonKind.Object &&
                swap.TryGet("body_id", out JsonValue swapId) &&
                swapId.AsString == bodyId &&
                swap.TryGet("material_id", out JsonValue material) &&
                materials.TryMaterial(material.AsString, out PhysicsMaterial replacement))
            {
                // The ContactPartV3 keeps the declared material id; only the collider changes.
                Collider collider = body.GetComponent<Collider>();
                if (collider == null)
                {
                    collider = body.GetComponentInChildren<Collider>(true);
                }
                collider.sharedMaterial = replacement;
            }
            if (Spec.TryGet("ccd_off", out JsonValue off) && off.Kind == JsonKind.Array)
            {
                foreach (JsonValue item in off.Items)
                {
                    if (item.AsString == bodyId)
                    {
                        Rigidbody rigidbody = body.GetComponent<Rigidbody>();
                        if (rigidbody != null)
                        {
                            rigidbody.collisionDetectionMode = CollisionDetectionMode.Discrete;
                        }
                    }
                }
            }
        }
    }
}
