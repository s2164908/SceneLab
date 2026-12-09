// Deterministic scripted Jackal manipulation. Joint drives perform the reach; the object moves
// only through the contact-gated FixedJoint and normal physics.

using System;
using System.Collections.Generic;
using SceneLab.V3.Episode;
using SceneLab.V3.Grasp;
using SceneLab.V3.Step;
using UnityEngine;

namespace SceneLab.V3.Arm
{
    public sealed class JackalPickPlaceV3 : MonoBehaviour, IManualStepV3, IEpisodeMetricsV3, IEpisodeBeginV3
    {
        public JackalArm5V3 arm;
        public GameObject heldObject;
        public GameObject target;

        public bool jointCreatedOnTwoPads;
        public bool jointRemovedAtRelease;
        public bool heldObjectTracksGripper;
        public bool placementWithinTolerance;
        public bool stable;
        public bool teleport;
        public bool unintendedContact;
        public Vector3 lastDesiredWorld;

        private enum Phase
        {
            Orient,
            Raise,
            Approach,
            Close,
            Lift,
            Transfer,
            Lower,
            Release,
            Settle,
            Complete,
            Failed,
        }

        // Carry path in the arm's polar frame (yaw about the arm axis, radius, height). The real
        // Jackal's chassis top is level with the shoulder, so the box is carried at a radius the
        // chassis and wheels clear, on the shorter side of the swing, lifted clear of the table and
        // counter tops. Heights follow the arm's reach, not fixed numbers.
        private const float CarryReachM = 0.495f;
        private const float ApproachClearanceM = 0.08f;
        private const float LiftStepM = 0.10f;
        private const float CarryHeightM = 0.26f;
        // The swing runs this far inside the larger of the pick and place radii. Held at a centimetre
        // the carry height is the arm's reach limit at that radius, where one millimetre of radius
        // moves it by about seven (s31-d2-1 seed 33 carried 1 cm lower than seeds 11 and 22 and
        // clipped the container wall by 2 mm); three centimetres in, the height reaches CarryHeightM.
        private const float SwingInsetM = 0.03f;
        private const float LinearSpeedMps = 0.15f;
        private const float SwingSpeedMps = 0.20f;
        private const float PrePositionRadiusM = 0.30f;
        private const float PrePositionHeightM = 0.30f;

        private Vector3[] _carryPath = Array.Empty<Vector3>();
        private int _leg;
        private float _legSeconds;
        private float _legDuration;
        // Counter-rotation of the wrist roll so the held object keeps its world yaw through the
        // swing. The roll axis is the tool axis, which points down, so its right-handed angle is
        // the negative of a yaw about +Y.
        private float _rollFeedforwardRad;
        private float _rollTrimRad;
        // Wrist roll that turns the pads' closing axis parallel to the object's faces. The tool
        // frame's yaw is the arm yaw minus the roll, so aligning to the nearest face direction
        // takes the smallest roll.
        private float _rollOffsetRad;
        private float _yawHintRad = float.NaN;
        private Quaternion _graspRelative = Quaternion.identity;
        private bool _graspRelativeSet;
        private float _heldRelativeRotationMaxDeg;
        private float _heldTiltMaxDeg;
        private float _releaseYawErrorDeg;
        private float _releaseTiltDeg;
        private float _desiredObjectYawDeg;
        private const float YawTrimGainPerS = 1.5f;
        private const float YawTrimLimitRad = 0.8f;

        private Phase _phase;
        private float _phaseTime;
        private float _settleTime;
        private Vector3 _pickCenter;
        private Vector3 _placeCenter;
        private Rigidbody _body;
        private Collider _targetCollider;
        private bool _graspRequested;
        private Vector3 _lastObjectPosition;

        public void Configure(JackalArm5V3 armController, GameObject objectToMove, GameObject targetObject)
        {
            arm = armController ?? throw new ArgumentNullException(nameof(armController));
            heldObject = objectToMove ?? throw new ArgumentNullException(nameof(objectToMove));
            target = targetObject ?? throw new ArgumentNullException(nameof(targetObject));
            RebindRuntimeState();
        }

        private void Start()
        {
            if (arm == null)
            {
                arm = GetComponent<JackalArm5V3>();
            }
            RebindRuntimeState();
        }

        // The seeded perturbation moved the robot and the object: plan from where they are now.
        public void OnEpisodeBegin()
        {
            RebindRuntimeState();
        }

        private void RebindRuntimeState()
        {
            _pickCenter = heldObject.transform.position;
            _targetCollider = target.GetComponentInChildren<Collider>();
            _placeCenter = PlacementCenter();
            BuildCarryPath();
            Vector3 targetForward = target.transform.forward;
            _desiredObjectYawDeg = Mathf.Atan2(targetForward.x, targetForward.z) * Mathf.Rad2Deg;
            _rollFeedforwardRad = 0f;
            _rollTrimRad = 0f;
            _lastObjectPosition = heldObject.transform.position;
            _body = heldObject.GetComponent<Rigidbody>();
            BuildApproachPath();
            _phase = Phase.Orient;
            _phaseTime = 0f;
            _leg = 0;
            _settleTime = 0f;
            _graspRequested = false;
            teleport = false;
        }

        public void StepPhysics(float deltaSeconds)
        {
            if (arm == null || heldObject == null || target == null || deltaSeconds <= 0f)
            {
                _phase = Phase.Failed;
                return;
            }
            _phaseTime += deltaSeconds;
            DetectTeleport();
            TrackHold();
            switch (_phase)
            {
                case Phase.Orient:
                    // Fold the stowed arm to the pre-position above the chassis, still facing
                    // forward: the pads then clear the box top by a hand's breadth, so the sweep
                    // that follows touches nothing.
                    arm.SetGrip(0f);
                    _sweepStartTheta = arm.YawDegrees * Mathf.Deg2Rad;
                    lastDesiredWorld = PolarWorld(new Vector3(
                        _sweepStartTheta,
                        _approachPath[0].y,
                        _approachPath[0].z));
                    arm.SetTargetWorld(lastDesiredWorld, _rollOffsetRad, _sweepStartTheta);
                    if (_phaseTime >= 0.5f && ToolNear(lastDesiredWorld, 0.03f, 0.03f))
                    {
                        float arc = Mathf.Abs(_approachPath[0].x - _sweepStartTheta) *
                                    _approachPath[0].y;
                        _sweepDuration = Mathf.Max(0.5f, arc / SwingSpeedMps);
                        _phase = Phase.Raise;
                        _phaseTime = 0f;
                    }
                    else if (_phaseTime > 8f)
                    {
                        _phase = Phase.Failed;
                    }
                    break;
                case Phase.Raise:
                    // Sweep the folded arm round to face the object.
                    arm.SetGrip(0f);
                    float fraction = Mathf.SmoothStep(
                        0f,
                        1f,
                        Mathf.Clamp01(_phaseTime / _sweepDuration));
                    float sweepTheta = Mathf.Lerp(
                        _sweepStartTheta,
                        _approachPath[0].x,
                        fraction);
                    lastDesiredWorld = PolarWorld(new Vector3(
                        sweepTheta,
                        _approachPath[0].y,
                        _approachPath[0].z));
                    _yawHintRad = sweepTheta;
                    arm.SetTargetWorld(lastDesiredWorld, _rollOffsetRad, sweepTheta);
                    if (_phaseTime >= _sweepDuration &&
                        ToolNear(PolarWorld(_approachPath[0]), 0.03f, 0.03f))
                    {
                        _carryPath = _approachPath;
                        _leg = 0;
                        _legDuration = 0f;
                        _phase = Phase.Approach;
                        _phaseTime = 0f;
                    }
                    else if (_phaseTime > _sweepDuration + 6f)
                    {
                        _phase = Phase.Failed;
                    }
                    break;
                case Phase.Approach:
                    // Out along the radius, then down beside the box (the pads straddle it).
                    arm.SetGrip(0f);
                    bool arrived = FollowCarryLeg(deltaSeconds, _approachPath.Length - 1);
                    if (arrived &&
                        _body != null &&
                        _body.linearVelocity.magnitude < 0.05f &&
                        ToolNear(_pickCenter, 0.015f, 0.02f))
                    {
                        BuildCarryPath();
                        _phase = Phase.Close;
                        _phaseTime = 0f;
                    }
                    else if (_phaseTime > 20f)
                    {
                        _phase = Phase.Failed;
                    }
                    break;
                case Phase.Close:
                    arm.SetGrip(1f);
                    if (!_graspRequested)
                    {
                        arm.RequestGrasp(heldObject);
                        _graspRequested = true;
                    }
                    if (arm.grasp != null && arm.grasp.joint != null)
                    {
                        jointCreatedOnTwoPads = arm.grasp.jointCreatedOnTwoPads;
                        _phase = Phase.Lift;
                        _phaseTime = 0f;
                    }
                    else if (_phaseTime > 3f)
                    {
                        _phase = Phase.Failed;
                    }
                    break;
                case Phase.Lift:
                    // Legs 0-1: straight up at the pick radius, then in to the carry radius.
                    if (FollowCarryLeg(deltaSeconds, 2))
                    {
                        _phase = Phase.Transfer;
                        _phaseTime = 0f;
                    }
                    break;
                case Phase.Transfer:
                    // Legs 2-3: swing round the arm axis, then out and down above the counter.
                    if (FollowCarryLeg(deltaSeconds, _carryPath.Length - 1))
                    {
                        _phase = Phase.Lower;
                        _phaseTime = 0f;
                    }
                    break;
                case Phase.Lower:
                    // A few millimetres of clearance: the held box is lowered onto the counter,
                    // never driven into it through the joint.
                    lastDesiredWorld = _placeCenter + Vector3.up * 0.004f;
                    arm.SetTargetWorld(
                        lastDesiredWorld,
                        RollCommand(deltaSeconds),
                        _yawHintRad);
                    // The box, not the hand, decides: it is seated on the counter at the place
                    // pose, nearly still and facing the target's way. The hand rides a little
                    // above the box once the counter carries it.
                    if (_phaseTime >= 0.8f && ObjectSeated() && ObjectYawErrorDeg() <= 1.5f)
                    {
                        _phase = Phase.Release;
                        _phaseTime = 0f;
                    }
                    else if (_phaseTime > 6f)
                    {
                        _phase = Phase.Failed;
                    }
                    break;
                case Phase.Release:
                    _releaseYawErrorDeg = ObjectYawErrorDeg();
                    _releaseTiltDeg = ObjectTiltDeg();
                    arm.RequestRelease();
                    jointRemovedAtRelease =
                        arm.grasp != null && arm.grasp.jointRemovedAtRelease;
                    arm.SetGrip(0f);
                    _phase = Phase.Settle;
                    _phaseTime = 0f;
                    break;
                case Phase.Settle:
                    _settleTime += deltaSeconds;
                    heldObjectTracksGripper =
                        arm.grasp != null && arm.grasp.heldObjectTracksGripper;
                    placementWithinTolerance = PlacementHolds();
                    if (_settleTime >= 2f)
                    {
                        stable = placementWithinTolerance && ObjectAtRest();
                        _phase = stable ? Phase.Complete : Phase.Failed;
                    }
                    break;
                case Phase.Complete:
                case Phase.Failed:
                    break;
            }
        }

        public void CollectMetrics(IDictionary<string, object> metrics)
        {
            metrics["contact_gated_grasp"] = jointCreatedOnTwoPads;
            metrics["joint_created_on_two_pads"] = jointCreatedOnTwoPads;
            metrics["joint_removed_at_release"] = jointRemovedAtRelease;
            metrics["held_object_tracks_gripper"] = heldObjectTracksGripper;
            metrics["placement_within_tolerance"] = placementWithinTolerance;
            metrics["placement_holds"] = placementWithinTolerance && stable;
            metrics["stable"] = stable;
            metrics["teleport"] = teleport;
            metrics["unintended_contact"] = unintendedContact;
            metrics["pick_place_phase"] = _phase.ToString();
            metrics["held_relative_rotation_max_deg"] = _heldRelativeRotationMaxDeg;
            metrics["held_tilt_max_deg"] = _heldTiltMaxDeg;
            metrics["release_yaw_error_deg"] = _releaseYawErrorDeg;
            metrics["release_tilt_deg"] = _releaseTiltDeg;
            metrics["pick_place_arm_bound"] = arm != null;
            metrics["pick_place_object_bound"] = heldObject != null;
            metrics["pick_place_target_bound"] = target != null;
            metrics["pick_place_target_world_x_m"] = lastDesiredWorld.x;
            metrics["pick_place_target_world_y_m"] = lastDesiredWorld.y;
            metrics["pick_place_target_world_z_m"] = lastDesiredWorld.z;
        }

        private bool PhaseDurationReached(float duration)
        {
            return _phaseTime >= duration;
        }

        // The roll that keeps the held object at the target's yaw: the swing's counter-rotation
        // plus an integral trim on the measured world yaw of the object.
        private float RollCommand(float deltaSeconds)
        {
            float errorRad = Mathf.DeltaAngle(_desiredObjectYawDeg, ObjectYawDeg()) *
                             Mathf.Deg2Rad;
            // The trim acts on the held object's yaw, so only while it is held.
            if (arm.grasp != null && arm.grasp.joint != null)
            {
                _rollTrimRad = Mathf.Clamp(
                    _rollTrimRad + YawTrimGainPerS * errorRad * deltaSeconds,
                    -YawTrimLimitRad,
                    YawTrimLimitRad);
            }
            return _rollFeedforwardRad + _rollTrimRad;
        }

        // Yaw of the object's forward axis projected on the ground, the same definition the
        // verifier uses; Euler Y is not the same once the object is tilted.
        private float ObjectYawDeg()
        {
            Vector3 forward = heldObject.transform.forward;
            return Mathf.Atan2(forward.x, forward.z) * Mathf.Rad2Deg;
        }

        private bool ObjectSeated()
        {
            Vector3 offset = heldObject.transform.position - _placeCenter;
            return new Vector2(offset.x, offset.z).magnitude <= 0.02f &&
                   Mathf.Abs(offset.y) <= 0.006f &&
                   _body != null &&
                   _body.linearVelocity.magnitude < 0.03f;
        }

        private float ObjectTiltDeg()
        {
            return Vector3.Angle(heldObject.transform.up, Vector3.up);
        }

        private float ObjectYawErrorDeg()
        {
            return Mathf.Abs(Mathf.DeltaAngle(_desiredObjectYawDeg, ObjectYawDeg()));
        }

        // Diagnostics only: how far the held object turns in the hand while the joint exists.
        private void TrackHold()
        {
            if (arm.grasp == null || arm.grasp.joint == null)
            {
                _graspRelativeSet = false;
                return;
            }
            Quaternion relative =
                Quaternion.Inverse(arm.wristRollJoint.transform.rotation) *
                heldObject.transform.rotation;
            if (!_graspRelativeSet)
            {
                _graspRelative = relative;
                _graspRelativeSet = true;
            }
            _heldRelativeRotationMaxDeg = Mathf.Max(
                _heldRelativeRotationMaxDeg,
                Quaternion.Angle(_graspRelative, relative));
            _heldTiltMaxDeg = Mathf.Max(_heldTiltMaxDeg, ObjectTiltDeg());
        }

        private Vector3 PolarWorld(Vector3 polar)
        {
            Vector3 origin = arm.baseJoint.transform.position;
            return new Vector3(
                origin.x + polar.y * Mathf.Sin(polar.x),
                polar.z,
                origin.z + polar.y * Mathf.Cos(polar.x));
        }

        private Vector3 ToPolar(Vector3 world)
        {
            Vector3 origin = arm.baseJoint.transform.position;
            float dx = world.x - origin.x;
            float dz = world.z - origin.z;
            return new Vector3(Mathf.Atan2(dx, dz), Mathf.Sqrt(dx * dx + dz * dz), world.y);
        }

        // Polar waypoints (theta, radius, height) from the grasp pose to just above the place
        // pose.
        private Vector3[] _approachPath = Array.Empty<Vector3>();
        private float _sweepStartTheta;
        private float _sweepDuration;

        // Polar waypoints (yaw, radius, height) from the pre-position to the grasp pose.
        private void BuildApproachPath()
        {
            Vector3 pick = ToPolar(_pickCenter);
            float preRadius = Mathf.Min(PrePositionRadiusM, pick.y);
            float preHeight = Mathf.Min(
                PrePositionHeightM,
                arm.MaxToolHeightAtRadius(preRadius, CarryReachM));
            _approachPath = new[]
            {
                new Vector3(pick.x, preRadius, preHeight),
                new Vector3(pick.x, pick.y, pick.z + ApproachClearanceM),
                pick,
            };
            // The pads close along the tool frame's x axis, whose world yaw is theta - roll. The
            // object's faces are at its yaw + k * 90 degrees.
            float objectYawDeg = ObjectYawDeg();
            float thetaDeg = pick.x * Mathf.Rad2Deg;
            float steps = Mathf.Round((thetaDeg - (objectYawDeg - 90f)) / 90f);
            float toolYawDeg = objectYawDeg - 90f + steps * 90f;
            _rollOffsetRad = (thetaDeg - toolYawDeg) * Mathf.Deg2Rad;
        }

        private void BuildCarryPath()
        {
            Vector3 pick = ToPolar(_pickCenter);
            Vector3 place = ToPolar(_placeCenter);
            // Swing the short way round the arm axis; the yaw joint has +/-270 degrees of range,
            // so the unwrapped angle is passed to the solver as its hint.
            float swingDelta = Mathf.DeltaAngle(pick.x * Mathf.Rad2Deg, place.x * Mathf.Rad2Deg) *
                               Mathf.Deg2Rad;
            float placeTheta = pick.x + swingDelta;
            // Swing at the larger of the two radii: the held box's inner corner then stays outside
            // the wheels' outer corners (0.31 m from the axis) with a margin.
            float carryRadius = Mathf.Max(pick.y, place.y) - SwingInsetM;
            float carryHeight = Mathf.Min(
                CarryHeightM,
                arm.MaxToolHeightAtRadius(carryRadius, CarryReachM));
            float liftHeight = Mathf.Min(
                pick.z + LiftStepM,
                arm.MaxToolHeightAtRadius(pick.y, CarryReachM));
            float releaseHeight = Mathf.Min(
                carryHeight,
                arm.MaxToolHeightAtRadius(place.y, CarryReachM));
            _carryPath = new[]
            {
                pick,
                new Vector3(pick.x, pick.y, liftHeight),
                new Vector3(pick.x, carryRadius, carryHeight),
                new Vector3(placeTheta, carryRadius, carryHeight),
                new Vector3(placeTheta, place.y, releaseHeight),
            };
            _leg = 0;
            _legSeconds = 0f;
            _legDuration = 0f;
        }

        // Moves the tool along carryPath[_leg] -> carryPath[_leg + 1] at a bounded speed, then
        // requires arrival before the next leg. Returns true when legs up to lastWaypoint are done.
        private bool FollowCarryLeg(float deltaSeconds, int lastWaypoint)
        {
            if (_leg >= lastWaypoint)
            {
                return true;
            }
            Vector3 from = _carryPath[_leg];
            Vector3 to = _carryPath[_leg + 1];
            if (_legDuration <= 0f)
            {
                bool swing = !Mathf.Approximately(from.x, to.x);
                float length = swing
                    ? Mathf.Abs(to.x - from.x) * from.y
                    : Vector2.Distance(new Vector2(from.y, from.z), new Vector2(to.y, to.z));
                _legDuration = Mathf.Max(0.3f, length / (swing ? SwingSpeedMps : LinearSpeedMps));
                _legSeconds = 0f;
            }
            _legSeconds += deltaSeconds;
            float fraction = Mathf.SmoothStep(0f, 1f, Mathf.Clamp01(_legSeconds / _legDuration));
            // The swing passes in front of the base (yaw 0), inside the joint's +/-180 degree range.
            float theta = Mathf.Lerp(from.x, to.x, fraction);
            lastDesiredWorld = PolarWorld(new Vector3(
                theta,
                Mathf.Lerp(from.y, to.y, fraction),
                Mathf.Lerp(from.z, to.z, fraction)));
            _rollFeedforwardRad = theta - _carryPath[0].x + _rollOffsetRad;
            arm.SetTargetWorld(lastDesiredWorld, RollCommand(deltaSeconds), theta);
            _yawHintRad = theta;
            if (_legSeconds >= _legDuration &&
                ToolNear(PolarWorld(to), 0.02f, 0.02f))
            {
                _leg++;
                _legDuration = 0f;
            }
            else if (_legSeconds > _legDuration + 4f)
            {
                _phase = Phase.Failed;
            }
            return _leg >= lastWaypoint;
        }

        private bool ToolNear(Vector3 targetPoint, float horizontalM, float verticalM)
        {
            Vector3 offset = arm.ToolCenterWorld - targetPoint;
            return new Vector2(offset.x, offset.z).magnitude <= horizontalM &&
                   Mathf.Abs(offset.y) <= verticalM;
        }

        // Moves on once the minimum duration has passed and the tool is at the commanded point.
        // A motion that never arrives fails visibly instead of releasing a box in mid-air.
        private void AdvanceWhenArrived(
            float minimumSeconds,
            Phase next,
            float toleranceM,
            bool alsoRequired = true)
        {
            if (_phaseTime >= minimumSeconds &&
                alsoRequired &&
                ToolNear(lastDesiredWorld, toleranceM, toleranceM))
            {
                _phase = next;
                _phaseTime = 0f;
            }
            else if (_phaseTime > minimumSeconds + 4f)
            {
                _phase = Phase.Failed;
            }
        }

        private Vector3 PlacementCenter()
        {
            Bounds targetBounds = _targetCollider != null
                ? _targetCollider.bounds
                : new Bounds(target.transform.position, Vector3.one);
            float objectHeight = heldObject.GetComponent<Collider>()?.bounds.size.y ?? 0.12f;
            return new Vector3(
                targetBounds.center.x,
                targetBounds.max.y + objectHeight * 0.5f,
                targetBounds.center.z);
        }

        private bool PlacementHolds()
        {
            Collider objectCollider = heldObject.GetComponentInChildren<Collider>();
            if (objectCollider == null || _targetCollider == null)
            {
                return false;
            }
            Bounds objectBounds = objectCollider.bounds;
            Bounds targetBounds = _targetCollider.bounds;
            Vector2 planarError = new Vector2(
                objectBounds.center.x - targetBounds.center.x,
                objectBounds.center.z - targetBounds.center.z);
            return planarError.magnitude <= 0.05f &&
                   Mathf.Abs(objectBounds.min.y - targetBounds.max.y) <= 0.03f;
        }

        private bool ObjectAtRest()
        {
            if (_body == null)
            {
                return false;
            }
            return Vector3.ProjectOnPlane(_body.linearVelocity, Vector3.up).magnitude < 0.01f &&
                   _body.angularVelocity.magnitude < 0.05f;
        }

        private void DetectTeleport()
        {
            if (_phase is Phase.Complete or Phase.Failed)
            {
                return;
            }
            float moved = Vector3.Distance(heldObject.transform.position, _lastObjectPosition);
            if (moved > 0.15f)
            {
                teleport = true;
            }
            _lastObjectPosition = heldObject.transform.position;
        }
    }
}
