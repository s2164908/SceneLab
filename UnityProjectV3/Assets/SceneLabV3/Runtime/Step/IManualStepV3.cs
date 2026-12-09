// Controllers advance in lockstep with the four manual Physics.Simulate calls in each 0.02 s
// episode frame. Keeping the callback at the physics boundary prevents a controller from applying
// forces for a frame that has not been simulated yet, or from acting on a stale pose.

namespace SceneLab.V3.Step
{
    public interface IManualStepV3
    {
        void StepPhysics(float deltaSeconds);
    }
}
