// A FixedJoint is created only while both top-down pads touch the same target. Releasing removes
// that exact joint; the target is never teleported to the hand.

using System;
using System.Collections.Generic;
using SceneLab.V3.Episode;
using SceneLab.V3.Step;
using UnityEngine;

namespace SceneLab.V3.Grasp
{
    public sealed class ContactGatedGraspV3 : MonoBehaviour, IManualStepV3
    {
        public GraspPadV3[] pads = Array.Empty<GraspPadV3>();
        public GameObject target;
        // Body the FixedJoint attaches to (the gripper base). Defaults to the first pad's body.
        public ArticulationBody holder;
        // A FixedJoint, or a ConfigurableJoint with every motion locked when pivotAtSetDown is set (cap 4 humanoid): the
        // axis is then the holder's pad normal through the box centre, and FreePivot() releases that one rotation for the
        // set-down so the table can turn the box flat between the pads (S2, cap4_grasp_geometry_senior.md section 10).
        public Joint joint;
        public bool pivotAtSetDown;
        public bool pivotFreed;
        public float pivotFreedT = -1f;
        public const float PivotDamping = 0.05f;
        public const float PivotMaxTorqueNm = 50f;
        public bool graspRequested;
        public bool jointCreatedOnTwoPads;
        public bool jointRemovedAtRelease;
        public bool heldObjectTracksGripper = true;
        private string _lastDecision = "not_requested";
        // How many times each decision was set (every physics step sets one): a contact callback overwrites the gate's
        // verdict within the step, so the last value alone does not say why a joint was not made.
        public readonly Dictionary<string, int> decisionCounts = new Dictionary<string, int>();

        public string lastDecision
        {
            get => _lastDecision;
            set
            {
                _lastDecision = value;
                decisionCounts.TryGetValue(value, out int count);
                decisionCounts[value] = count + 1;
            }
        }

        public int lastPadContactCount;
        // The joint is made only on REAL contact: both pads at a contact-point separation of at most this
        // (m). A speculative contact reports pads still 6-14 mm off the box (contactOffset ~10 mm); the
        // joint then froze that gap and the forearm lay against the box. Lock entry
        // grasp_contact_max_separation_m (config/stage31.lock.json THRESHOLDS); a test keeps them equal.
        public const float PadContactSeparationM = 0.002f;
        // The joint is refused when any collider of ``armClearanceColliders`` (the forearms and upper
        // arms) is closer than this (m) to the target. Lock entry grasp_arm_clearance_m.
        public const float ArmClearanceM = 0.010f;
        public Collider[] armClearanceColliders = Array.Empty<Collider>();
        // The values at the latest creation attempt, logged on the joint's `created` row.
        public float lastPadSeparationLeftM = float.NaN;
        public float lastPadSeparationRightM = float.NaN;
        public float lastArmClearanceM = float.NaN;
        public int clearanceRefusals;
        public event Action<Joint> JointCreated;
        public event Action JointReleased;

        private readonly Dictionary<int, Collider> _padContacts = new Dictionary<int, Collider>();
        private float _lastTrackedError;
        private readonly ClosingStrokeSettleV3 _settle = new ClosingStrokeSettleV3();
        private float _lastPadSeparation = -1f;
        private Vector3 _lastObjectOffset;
        private bool _haveLastOffset;
        private ContactLoggerV3 _clock;

        // Episode time (seconds) the joint was created and removed; -1 until it happens.
        public float jointCreatedT = -1f;
        public float jointRemovedT = -1f;
        private int _previousSolverIterations = 6;
        private int _previousSolverVelocityIterations = 1;

        public void Configure(params GraspPadV3[] graspPads)
        {
            if (joint != null)
            {
                DestroyImmediate(joint);
            }
            pads = graspPads ?? Array.Empty<GraspPadV3>();
            for (int index = 0; index < pads.Length; index++)
            {
                pads[index].owner = this;
                pads[index].padIndex = index;
            }
            _padContacts.Clear();
            jointCreatedOnTwoPads = false;
            jointRemovedAtRelease = false;
        }

        public void RequestGrasp(GameObject graspTarget)
        {
            if (graspTarget == null)
            {
                throw new ArgumentNullException(nameof(graspTarget));
            }
            if (joint != null && target != graspTarget)
            {
                RequestRelease();
            }
            target = graspTarget;
            graspRequested = true;
            lastDecision = "requested";
            _settle.Reset();
            _haveLastOffset = false;
        }

        public void RequestRelease()
        {
            graspRequested = false;
            if (joint != null)
            {
                Rigidbody released = joint.gameObject.GetComponent<Rigidbody>();
                if (released != null)
                {
                    released.solverIterations = _previousSolverIterations;
                    released.solverVelocityIterations = _previousSolverVelocityIterations;
                }
                DestroyImmediate(joint);
                joint = null;
                jointRemovedAtRelease = true;
                jointRemovedT = EpisodeTime();
                JointReleased?.Invoke();
            }
            _padContacts.Clear();
        }

        public void RegisterContact(GraspPadV3 pad, Collider other)
        {
            lastPadContactCount = _padContacts.Count;
            if (pad == null || other == null)
            {
                return;
            }
            if (target == null || !BelongsToTarget(other, target))
            {
                return;
            }
            _padContacts[pad.padIndex] = other;
            lastPadContactCount = _padContacts.Count;
            lastDecision = "pad_contacts_" + _padContacts.Count;
        }

        // Called every physics step by the episode runner: measures the closing stroke and, once
        // both pads are on the object and the stroke has settled, creates the joint.
        public void StepPhysics(float deltaSeconds)
        {
            if (!graspRequested || joint != null || target == null || pads.Length < 2 ||
                deltaSeconds <= 0f)
            {
                _settle.Reset();
                _haveLastOffset = false;
                _lastPadSeparation = -1f;
                return;
            }
            Vector3 midpoint =
                (pads[0].transform.position + pads[1].transform.position) * 0.5f;
            Vector3 offset = target.transform.position - midpoint;
            float separation = Vector3.Distance(
                pads[0].transform.position,
                pads[1].transform.position);
            if (_haveLastOffset && _lastPadSeparation >= 0f)
            {
                float objectRate = (offset - _lastObjectOffset).magnitude / deltaSeconds;
                float padRate = Mathf.Abs(separation - _lastPadSeparation) / deltaSeconds;
                if (_padContacts.ContainsKey(0) && _padContacts.ContainsKey(1))
                {
                    _settle.Step(padRate, objectRate);
                }
                else
                {
                    _settle.Reset();
                }
            }
            _lastObjectOffset = offset;
            _lastPadSeparation = separation;
            _haveLastOffset = true;
            TryCreateJoint();
        }

        private float EpisodeTime()
        {
            if (_clock == null)
            {
                _clock = GetComponentInParent<ContactLoggerV3>();
            }
            return _clock == null ? -1f : (float)_clock.EpisodeTime;
        }

        public void UnregisterContact(GraspPadV3 pad, Collider other)
        {
            if (pad == null)
            {
                return;
            }
            _padContacts.Remove(pad.padIndex);
        }

        private void TryCreateJoint()
        {
            if (!graspRequested || joint != null || target == null || pads.Length < 2)
            {
                lastDecision = !graspRequested
                    ? "not_requested"
                    : joint != null
                        ? "joint_present"
                        : target == null
                            ? "no_target"
                            : "fewer_than_two_pads";
                return;
            }
            if (!_padContacts.ContainsKey(0) || !_padContacts.ContainsKey(1))
            {
                lastDecision = "waiting_for_both_pads";
                _settle.Reset();
                return;
            }
            if (!_settle.Settled)
            {
                lastDecision = "closing_stroke_not_settled";
                return;
            }

            // Both contacts must belong to the same target. A pad touching a table does not help.
            if (!BelongsToTarget(_padContacts[0], target) ||
                !BelongsToTarget(_padContacts[1], target))
            {
                lastDecision = "pad_contact_not_on_target";
                return;
            }

            // Real contact: the contact points of both pads must be touching, not merely within the offset.
            var gateRows = new (Collider pad, Collider other, float gap, Vector3 point, Vector3 normal)[2];
            for (int index = 0; index < 2; index++)
            {
                float gap = float.PositiveInfinity;
                Vector3 point = Vector3.zero;
                Vector3 normal = Vector3.up;
                Collider padCollider = null;
                pads[index].TryGetClosest(_padContacts[index], out gap, out point, out normal, out padCollider);
                gateRows[index] = (padCollider, _padContacts[index], gap, point, normal);
                if (index == 0)
                {
                    lastPadSeparationLeftM = gap;
                }
                else
                {
                    lastPadSeparationRightM = gap;
                }
            }
            if (!(lastPadSeparationLeftM <= PadContactSeparationM) ||
                !(lastPadSeparationRightM <= PadContactSeparationM))
            {
                lastDecision = "pad_contact_not_real";
                return;
            }
            // The rigid loop forearm -> hand -> joint -> target -> contact would fight for the whole carry.
            lastArmClearanceM = ArmClearance(target);
            if (lastArmClearanceM < ArmClearanceM)
            {
                lastDecision = "arm_clearance_too_small";
                clearanceRefusals++;
                return;
            }

            // The gate's own reading goes into the contact stream at the creation step, one `persist` row per
            // pad-object pair, so a verifier reads the separation the gate used (not a self-report).
            ContactLoggerV3 logger = GetComponentInParent<ContactLoggerV3>();
            if (logger != null)
            {
                foreach ((Collider pad, Collider other, float gap, Vector3 point, Vector3 normal) row in gateRows)
                {
                    logger.WriteGateRow(row.pad, row.other, row.gap, row.point, row.normal);
                }
            }

            joint = pivotAtSetDown ? (Joint)target.AddComponent<ConfigurableJoint>() : target.AddComponent<FixedJoint>();
            ArticulationBody connectedArticulation =
                holder != null ? holder : pads[0].GetComponentInParent<ArticulationBody>();
            Rigidbody connectedRigidbody = pads[0].GetComponentInParent<Rigidbody>();
            if (connectedArticulation != null)
            {
                joint.connectedArticulationBody = connectedArticulation;
            }
            else if (connectedRigidbody != null)
            {
                joint.connectedBody = connectedRigidbody;
            }
            else
            {
                DestroyImmediate(joint);
                joint = null;
                lastDecision = "no_connected_body";
                return;
            }
            // Both bodies are already at their contact poses. Let Unity derive the connected
            // anchor from that state; manually mixing transform spaces here injects a large
            // constraint impulse at the first physics step.
            joint.autoConfigureConnectedAnchor = true;
            joint.anchor = Vector3.zero;
            if (joint is ConfigurableJoint pivot)
            {
                // Everything locked until the set-down; the free axis is the holder's pad normal, through the box centre.
                Vector3 padNormal = (holder != null ? holder.transform : pads[0].transform).right;
                Vector3 axis = target.transform.InverseTransformDirection(padNormal).normalized;
                Vector3 secondary = Vector3.Cross(axis, Vector3.up);
                if (secondary.sqrMagnitude < 1e-4f)
                {
                    secondary = Vector3.Cross(axis, Vector3.forward);
                }
                pivot.axis = axis;
                pivot.secondaryAxis = secondary.normalized;
                pivot.xMotion = ConfigurableJointMotion.Locked;
                pivot.yMotion = ConfigurableJointMotion.Locked;
                pivot.zMotion = ConfigurableJointMotion.Locked;
                pivot.angularXMotion = ConfigurableJointMotion.Locked;
                pivot.angularYMotion = ConfigurableJointMotion.Locked;
                pivot.angularZMotion = ConfigurableJointMotion.Locked;
                pivotFreed = false;
                pivotFreedT = -1f;
            }
            // A rigid body held by an articulation link rotates in the hand under the default
            // solver settings (tens of degrees over a carry). Stiffen the pair for the hold.
            joint.enablePreprocessing = false;
            // Keep the pair's collision live: the pads stay in contact with the object, and a
            // filtered pair never reports its end, so the release would be missing from the
            // contact stream the verifier recomputes the grasp interval from.
            joint.enableCollision = true;
            Rigidbody targetBody = target.GetComponent<Rigidbody>();
            if (targetBody != null)
            {
                _previousSolverIterations = targetBody.solverIterations;
                _previousSolverVelocityIterations = targetBody.solverVelocityIterations;
                targetBody.solverIterations = 60;
                targetBody.solverVelocityIterations = 20;
                RuntimePhysicsSettingsV3.RecordGrasp(targetBody.gameObject);
            }
            if (connectedArticulation != null)
            {
                ArticulationBody root = connectedArticulation;
                for (Transform node = root.transform.parent; node != null; node = node.parent)
                {
                    ArticulationBody above = node.GetComponent<ArticulationBody>();
                    if (above != null)
                    {
                        root = above;
                    }
                }
                root.solverIterations = Mathf.Max(root.solverIterations, 60);
                root.solverVelocityIterations = Mathf.Max(root.solverVelocityIterations, 20);
                RuntimePhysicsSettingsV3.RecordGrasp(root.gameObject);
            }
            joint.breakForce = float.PositiveInfinity;
            joint.breakTorque = float.PositiveInfinity;
            jointCreatedOnTwoPads = true;
            jointCreatedT = EpisodeTime();
            lastDecision = "joint_created";
            JointCreated?.Invoke(joint);
        }

        // Release the one rotation about the pad axis (set-down pivot). A small damper keeps it from spinning.
        public void FreePivot()
        {
            if (pivotFreed || !(joint is ConfigurableJoint pivot))
            {
                return;
            }
            pivot.angularXMotion = ConfigurableJointMotion.Free;
            pivot.rotationDriveMode = RotationDriveMode.XYAndZ;
            pivot.angularXDrive = new JointDrive
            {
                positionSpring = 0f,
                positionDamper = PivotDamping,
                maximumForce = PivotMaxTorqueNm,
            };
            pivotFreed = true;
            pivotFreedT = EpisodeTime();
        }

        // Smallest distance (m) from the arm colliders to the target's colliders; +inf with none.
        private float ArmClearance(GameObject graspTarget)
        {
            float best = float.PositiveInfinity;
            Collider[] targetColliders = graspTarget.GetComponentsInChildren<Collider>();
            foreach (Collider arm in armClearanceColliders)
            {
                if (arm == null || !arm.enabled)
                {
                    continue;
                }
                foreach (Collider other in targetColliders)
                {
                    best = Mathf.Min(best, ColliderDistance(arm, other));
                }
            }
            return best;
        }

        // Distance between two convex colliders by alternating closest points (converges to the
        // distance for convex shapes; 0 when they touch or overlap).
        public static float ColliderDistance(Collider a, Collider b)
        {
            Vector3 onA = a.bounds.center;
            Vector3 onB = b.ClosestPoint(onA);
            for (int iteration = 0; iteration < 12; iteration++)
            {
                onA = a.ClosestPoint(onB);
                onB = b.ClosestPoint(onA);
            }
            return Vector3.Distance(onA, onB);
        }

        private static bool BelongsToTarget(Collider collider, GameObject graspTarget)
        {
            if (collider == null || graspTarget == null)
            {
                return false;
            }
            if (collider.transform.IsChildOf(graspTarget.transform))
            {
                return true;
            }
            Rigidbody body = collider.attachedRigidbody;
            if (body != null && body.transform.IsChildOf(graspTarget.transform))
            {
                return true;
            }
            ArticulationBody articulation = collider.attachedArticulationBody;
            return articulation != null &&
                   articulation.transform.IsChildOf(graspTarget.transform);
        }

        private void Update()
        {
            if (joint == null || target == null || pads.Length < 2)
            {
                return;
            }
            Vector3 midpoint = (pads[0].transform.position + pads[1].transform.position) * 0.5f;
            _lastTrackedError = Vector3.Distance(joint.anchor + target.transform.position, midpoint);
            heldObjectTracksGripper = _lastTrackedError < 0.10f;
        }

        private void OnDestroy()
        {
            if (joint != null)
            {
                DestroyImmediate(joint);
                joint = null;
            }
        }
    }
}
