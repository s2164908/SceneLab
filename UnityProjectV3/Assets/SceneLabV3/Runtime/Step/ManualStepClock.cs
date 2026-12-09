// Stage 3.1's exact physics clock: one 0.02 s frame is four 0.005 s simulations.

using UnityEngine;

namespace SceneLab.V3.Step
{
    public static class ManualStepClock
    {
        public const float FrameSeconds = 0.02f;
        public const float PhysicsStepSeconds = 0.005f;
        public const int StepsPerFrame = 4;

        private static bool _saved;
        private static SimulationMode _previousMode;
        private static int _previousIterations;
        private static int _previousVelocityIterations;
        private static float _previousFixedDelta;
        private static float _previousMaximumDelta;

        public static void Configure()
        {
            if (!_saved)
            {
                _previousMode = Physics.simulationMode;
                _previousIterations = Physics.defaultSolverIterations;
                _previousVelocityIterations = Physics.defaultSolverVelocityIterations;
                _previousFixedDelta = Time.fixedDeltaTime;
                _previousMaximumDelta = Time.maximumDeltaTime;
                _saved = true;
            }
            Physics.simulationMode = SimulationMode.Script;
            Physics.defaultSolverIterations = 8;
            Physics.defaultSolverVelocityIterations = 2;
            Time.fixedDeltaTime = FrameSeconds;
            Time.maximumDeltaTime = FrameSeconds;
        }

        // Puts back what Configure replaced. A test that configures the clock must restore it, or
        // the next fixture inherits script-mode physics and 8/2 solver iterations (restitution and
        // the humanoid stabiliser both depend on them).
        public static void Restore()
        {
            if (!_saved)
            {
                return;
            }
            Physics.simulationMode = _previousMode;
            Physics.defaultSolverIterations = _previousIterations;
            Physics.defaultSolverVelocityIterations = _previousVelocityIterations;
            Time.fixedDeltaTime = _previousFixedDelta;
            Time.maximumDeltaTime = _previousMaximumDelta;
            _saved = false;
        }

        // Called after every Physics.Simulate of StepFrame (the actuator log reads the solver's applied
        // drive forces here). Null outside an episode.
        public static System.Action AfterSimulate;

        public static void StepFrame(
            System.Collections.Generic.IReadOnlyList<IManualStepV3> controllers = null)
        {
            for (int i = 0; i < StepsPerFrame; i++)
            {
                if (controllers != null)
                {
                    SceneLab.V3.Episode.PhysicsAuditV3.Active?.BeforeControllers();
                    for (int index = 0; index < controllers.Count; index++)
                    {
                        controllers[index].StepPhysics(PhysicsStepSeconds);
                    }
                    SceneLab.V3.Episode.PhysicsAuditV3.Active?.AfterControllers();
                }
                Physics.Simulate(PhysicsStepSeconds);
                AfterSimulate?.Invoke();
            }
            PublishArticulationTransforms();
        }

        public static void PublishArticulationTransforms()
        {
            ArticulationBody[] bodies = Object.FindObjectsByType<ArticulationBody>(
                FindObjectsSortMode.None);
            System.Array.Sort(
                bodies,
                (left, right) => left.index.CompareTo(right.index));
            for (int index = 0; index < bodies.Length; index++)
            {
                bodies[index].PublishTransform();
            }
        }

        public static long StepsForFrames(long frames) => frames * StepsPerFrame;
    }
}
