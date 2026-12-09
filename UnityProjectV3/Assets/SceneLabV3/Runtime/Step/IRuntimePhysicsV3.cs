// A component whose physics setup is made through properties or methods that the saved episode scene does not
// store (a wheel's vehicle substeps have no field and no getter; a body's solver iterations are not serialised).
// The component re-applies them when the scene loads (Awake) and again when the episode starts, and reports
// what is live so the episode receipt can show it (runtime_physics_settings).
// See docs/stage31/nonserialised_builder_properties.md.

using SceneLab.V2.Json;

namespace SceneLab.V3.Step
{
    public interface IRuntimePhysicsV3
    {
        // Idempotent; writes every non-serialised setting the component owns.
        void ApplyRuntimePhysics();

        // The values live in this process now (read back where Unity has a getter, the applied tuple where it has not).
        JsonValue ReadBackRuntimePhysics();
    }
}
