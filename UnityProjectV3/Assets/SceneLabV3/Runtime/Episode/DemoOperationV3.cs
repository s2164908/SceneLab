// A declared external physical event for the demo-only items (a push on the humanoid, a crate
// launched into the parked car). It applies one impulse (or one launch velocity) to a body's
// physics, at a declared time after the episode starts; it never writes a transform and it is never
// part of a benchmark job. The applied values are recorded in the episode metrics.

using System.Collections.Generic;
using SceneLab.V2.Scene;
using SceneLab.V3.Step;
using UnityEngine;

namespace SceneLab.V3.Episode
{
    public sealed class DemoOperationV3 : MonoBehaviour, IManualStepV3, IEpisodeMetricsV3
    {
        public string kind = "";
        public string targetId = "";
        public Vector3 direction = Vector3.forward;
        public float impulseNs;
        public float speedMps;
        public float atSeconds = 1f;

        private float _elapsed;
        private bool _applied;
        private float _appliedAt = -1f;

        public void StepPhysics(float deltaSeconds)
        {
            _elapsed += deltaSeconds;
            if (_applied || _elapsed < atSeconds)
            {
                return;
            }
            _applied = true;
            _appliedAt = _elapsed;
            Vector3 unit = direction.sqrMagnitude < 1e-12f ? Vector3.forward : direction.normalized;
            foreach (SceneEntity entity in GetComponentsInChildren<SceneEntity>(true))
            {
                if (entity.entityId != targetId)
                {
                    continue;
                }
                Rigidbody rigidbody = entity.GetComponent<Rigidbody>();
                if (rigidbody == null)
                {
                    rigidbody = entity.GetComponentInChildren<Rigidbody>(true);
                }
                ArticulationBody articulation = entity.GetComponent<ArticulationBody>();
                if (articulation == null)
                {
                    articulation = entity.GetComponentInChildren<ArticulationBody>(true);
                }
                if (kind == "launch" && rigidbody != null)
                {
                    rigidbody.AddForce(unit * speedMps, ForceMode.VelocityChange);
                }
                else if (kind == "push" && rigidbody != null)
                {
                    rigidbody.AddForce(unit * impulseNs, ForceMode.Impulse);
                }
                else if (kind == "push" && articulation != null)
                {
                    articulation.AddForce(unit * impulseNs, ForceMode.Impulse);
                }
                return;
            }
        }

        public void CollectMetrics(IDictionary<string, object> metrics)
        {
            metrics["demo_operation_kind"] = kind;
            metrics["demo_operation_target"] = targetId;
            metrics["demo_operation_applied_t"] = _appliedAt;
            metrics["demo_operation_impulse_ns"] = impulseNs;
            metrics["demo_operation_speed_m_s"] = speedMps;
        }
    }
}
