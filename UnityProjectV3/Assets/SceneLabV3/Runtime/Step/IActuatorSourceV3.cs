// A body whose actuators are logged every physics step (K2, actuator_limits.md): the Jackal arm and
// fingers, the Jackal wheels, the car. The episode runner collects these, calls SampleActuators after
// each physics step, and ActuatorStepLogV3 writes the per-frame maxima to actuator_steps.jsonl with
// the declared limit of every channel in the header.

using System.Collections.Generic;
using UnityEngine;

namespace SceneLab.V3.Step
{
    public interface IActuatorSourceV3
    {
        void SampleActuators(ActuatorSinkV3 sink);
    }

    public sealed class ActuatorSinkV3
    {
        private sealed class Readback
        {
            public readonly List<float> Forces = new List<float>();
            public readonly List<int> Starts = new List<int>();
        }

        private readonly Dictionary<ArticulationBody, Readback> _cache =
            new Dictionary<ArticulationBody, Readback>();
        private readonly Dictionary<string, float> _limits = new Dictionary<string, float>();
        private readonly Dictionary<string, float> _maxAbs = new Dictionary<string, float>();
        private readonly List<string> _order = new List<string>();

        public IReadOnlyList<string> Channels => _order;

        public float LimitOf(string channel) => _limits[channel];

        public float MaxAbsOf(string channel) => _maxAbs[channel];

        // The drive force of one degree of freedom of ``body`` as the solver applied it in the step just
        // simulated: ArticulationBody.GetDriveForces returns the WHOLE articulation's reduced-coordinate
        // vector from its root, so the body's entries start at its dof start index (GetDofStartIndices,
        // indexed by ArticulationBody.index).
        public float DriveForce(ArticulationBody body, int dof = 0)
        {
            if (body == null)
            {
                return 0f;
            }
            ArticulationBody[] chain = body.GetComponentsInParent<ArticulationBody>();
            ArticulationBody root = chain.Length > 0 ? chain[chain.Length - 1] : body;
            if (!_cache.TryGetValue(root, out Readback readback))
            {
                readback = new Readback();
                root.GetDriveForces(readback.Forces);
                root.GetDofStartIndices(readback.Starts);
                _cache[root] = readback;
            }
            int start = body.index >= 0 && body.index < readback.Starts.Count
                ? readback.Starts[body.index]
                : 0;
            int at = start + dof;
            return at < readback.Forces.Count ? readback.Forces[at] : 0f;
        }

        // One sample of one channel; the declared ``limit`` (same unit) is recorded once.
        public void Add(string channel, float value, float limit)
        {
            if (!_limits.ContainsKey(channel))
            {
                _limits[channel] = limit;
                _maxAbs[channel] = 0f;
                _order.Add(channel);
            }
            float magnitude = Mathf.Abs(value);
            if (float.IsNaN(value) || float.IsInfinity(value))
            {
                magnitude = float.PositiveInfinity;
            }
            if (magnitude > _maxAbs[channel])
            {
                _maxAbs[channel] = magnitude;
            }
        }

        public void EndStep()
        {
            _cache.Clear();
        }

        public void ResetMaxima()
        {
            foreach (string channel in _order)
            {
                _maxAbs[channel] = 0f;
            }
        }
    }
}
