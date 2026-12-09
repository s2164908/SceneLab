// Capability 4: the standing humanoid takes a box from a shelf and puts it on a table. The model
// chose only the stance (the humanoid's pose); this controller is the deterministic reach, grasp,
// carry, place and release. It writes arm joint drive targets and gains only: no transform, no
// force. The legs, the pelvis stabiliser and the stand pose stay PhysHumanoidV3's. The class name
// sorts after PhysHumanoidV3 so, within one physics step, these drive writes follow the gait's own
// standing-arm targets and win.

using System;
using System.Collections.Generic;
using SceneLab.V3.Episode;
using SceneLab.V3.Grasp;
using SceneLab.V3.Step;
using UnityEngine;

namespace SceneLab.V3.Humanoid
{
    public sealed class StandingReachV3 : MonoBehaviour, IManualStepV3, IEpisodeMetricsV3, IEpisodeBeginV3
    {
        public PhysHumanoidV3 humanoid;
        public GameObject heldObject;
        public GameObject target;

        // Drive sign conventions of the spherical shoulder and the elbow, checked against the
        // physics by HumanoidArmCalibrationV3Tests (a mismatch there shows as a hand-position error).
        public static float PitchSign = 1f;
        public static float AbductionSign = 1f;
        public static float ElbowSign = 1f;

        // Stiffness N.m/rad, damping N.m.s/rad, force limit N.m (an adult shoulder holds well over this).
        private const float Stiffness = 300f;
        private const float Damping = 25f;
        // The preregistered limits (docs/stage31/humanoid_limits.md): shoulder pitch / abduction /
        // axial 55 / 45 / 45, elbow 45, wrist (forearm roll) 20 N.m.  Every arm drive written here
        // stays at or below them: shoulder pitch at 45 (< 55), abduction and axial at 45, elbow 45.
        private const float ForceLimitNm = 45f;
        private const float WristStiffness = 200f;
        private const float WristForceLimitNm = 20f;
        private const float WristDamping = 12f;
        private const float HandHalfSpanM = 0.1875f;   // hand centre to box centre, across the box
        private const float ApproachClearanceM = 0.05f;
        // The gate needs only a pad separation <= 2 mm. A 12 mm squeeze past contact (S2, section 8) pushed the holder's inboard
        // reach to the abduction (-90) and wrist (-90) limits; 2 mm keeps the margin.
        private const float SqueezeDepthM = 0.002f;
        // Centre grip (int 81): the pads on the box centre, no toe-in. S2 first recommended a rear-edge grip, then
        // withdrew it (cap4_grasp_geometry_senior.md section 7: the box centre was off the pad axis, so the tilt fed the
        // box loop). The offsets stay as zero constants so a grip can be tried without touching the controller.
        private const float GripBackM = 0f;
        private const float GripDownM = 0f;
        // Holder toe-in per mm of stance offset from the canonical stance (zero: no toe-in).
        private const float HolderToeInDegPerMm = 0.17f;
        private const float HolderToeInLimitDeg = 5f;
        // The follower toes in 5 deg while it approaches, closes and lifts (15 -> 20 mm of forearm clearance at the grasp), then 0.
        private const float FollowerToeInRad = 5f * Mathf.Deg2Rad;
        // Canonical cap-4 stance: the torso centre is this far in x from the midpoint of the pick and place centres.
        private const float CanonicalTorsoBehindMidpointM = -0.010666f;
        // The IK may swing the shoulder to 60 deg while the arms are raised to the ready pose and to the full range
        // from the pregrasp on (the full range in Stand sent the right arm to a different, unreachable solution).
        private const float StandAbductionLimitDeg = 60f;
        private float _holderToeInRad;
        private float _stanceOffsetMm;
        private string _releaseInfo = string.Empty;
        private const float ReleaseTiltDeg = 6f;
        private const float PivotReleaseTiltDeg = 3f;
        private const float HolderLowerTrimLimitRad = 0.2f;
        private const float ReleaseHoldS = 2f;
        private float _seatedFor;
        // Arch carry (S2, cap4_grasp_geometry_senior.md section 9): lift only 0.06 m and arch the transfer up 0.06 m and out to
        // 0.46 m in front of the torso centre, so the box (tilted 35-45 deg in transit) clears the torso, head and upper arms.
        private const float LiftM = 0.06f;
        private const float ArchHeightM = 0.06f;
        private const float ArchForwardM = 0.46f;
        private const float ReadyAheadM = 0.25f;
        private const float ReadyAboveM = 0.205f;
        private const float ReadyOutwardM = 0.1425f;
        private const float RaiseAheadM = 0.08f;
        private const float RaiseHeightM = 1.30f;
        private const float RaiseOutwardM = 0.3225f;
        private const float ReleaseOpenM = 0.09f;
        private const float TorsoCentreHeightM = 1.095f;

        private enum Phase
        {
            Stand,
            Pregrasp,
            Close,
            Lift,
            Transfer,
            Lower,
            Release,
            Retreat,
            Settle,
            Complete,
            Failed,
        }

        private Phase _phase = Phase.Stand;
        private float _phaseTime;
        private float _settleTime;
        private Transform _torso;
        private ArticulationBody[] _upper = new ArticulationBody[2];
        private ArticulationBody[] _forearm = new ArticulationBody[2];
        private readonly ArmPoseV3[] _pose = new ArmPoseV3[2];
        private readonly ArticulationBody[] _hand = new ArticulationBody[2];
        private readonly float[] _residual = new float[2];
        private Vector3 _pickCentre;
        private Vector3 _placeCentre;
        private Collider _targetCollider;
        private Rigidbody _body;
        private bool _graspRequested;
        private float _maxResidualM;
        private float _stepSeconds = 0.005f;
        // Model error between the kinematics and the simulated hand, learned from the measured hand
        // position and clamped: the lateral part only in free space, so it cannot wind up while the
        // hands press on the box.
        private readonly Vector3[] _bias = new Vector3[2];
        private const float BiasGainPerS = 4f;
        // The commanded joint angles move toward the solved pose at a bounded rate: a step target
        // swings the arms hard enough that the reaction pitches the whole body over (artifacts/
        // stage31-cap4-r2: fell backwards 0.2 s after the stance started to reach).
        private const float SlewRadPerS = 0.5f;
        private const float SlewEaseInS = 0.8f;
        private const float LiftEaseInS = 0.15f;
        // A slower transfer: the box nods and swings less (seed 22: it struck the holder's own upper arm).
        private const float TransferPathS = 4.5f;
        // The whole pick and place has to fit the 30 s episode with the release, retreat and settle: the transfer and the
        // lower are bounded (the first v2 run waited out 11 s for a 3 deg yaw and ended in Retreat, stage31-cap4-v2-r1-abd90).
        private const float TransferMaxS = 6.5f;   // the path (4.5 s) plus at most 2 s of settling at the place-above
        private const float LowerMaxS = 5f;   // the release, retreat and settle (5.2 s) must fit the 30 s episode
        private const float ContactBiasLimitM = 0.005f;
        private const float FollowerCloseExtraM = 0.002f;
        private const float BoxBiasGainPerS = 3f;
        private const float BoxBiasDecayMps = 0.2f;
        private const float BoxBiasLimitM = 0.08f;
        private const float ConvergedRad = 0.03f;
        private readonly ArmPoseV3[] _cmd = new ArmPoseV3[2];
        private readonly bool[] _converged = new bool[2];
        private readonly float[] _lastError = new float[2];
        private readonly Dictionary<string, float> _phaseEndError = new Dictionary<string, float>();
        private readonly Dictionary<string, string> _phaseEndPose = new Dictionary<string, string>();
        private Vector3 _boxBias;
        private float _placeSettled;
        // Trunk lean during the place (S2, section 15): from the settle (the path has ended) the trunk leans forward until the
        // shoulder is at a fixed forward position, lean = asin((z* - torso z) / 0.48) with the shoulder 0.48 m above the hip;
        // it is held through the lower and the release and ramped back to 0 in the retreat. PhysHumanoidV3.standLeanRad is
        // the stand's lean input (lane B); the stand slews it at 10 deg/s.
        private const float LeanShoulderTargetZ = 1.095f;
        private const float LeanShoulderHeightM = 0.48f;
        private const float LeanSlewRadPerS = 10f * Mathf.Deg2Rad;
        private const float LeanReadyRad = 1f * Mathf.Deg2Rad;
        // Re-tune on the held stance (S2, section 16): the trunk leans 18 deg from the Stand through the Close and the Lift
        // (without it the holder reaches the pick with 0.3-1.7 deg of margin), ramps toward the place value over the first
        // 80 % of the transfer, and at the place-above settle the lean is trimmed on the measured box tilt
        // theta = atan2(box.up.z, box.up.y): one degree of lean changes theta by about -1 deg, the 6 cm descent adds +7.5 deg,
        // so the lean is servoed until theta = -7.5 deg at the place-above (clamped 8-18 deg).
        private const float PickLeanRad = 18f * Mathf.Deg2Rad;
        private const float PregraspBackM = 0.12f;
        private const float PregraspMaxS = 5f;
        private const float PlaceLeanStartRad = 10f * Mathf.Deg2Rad;
        private const float PlaceLeanMinRad = 8f * Mathf.Deg2Rad;
        private const float PlaceLeanMaxRad = 18f * Mathf.Deg2Rad;
        private const float ThetaAtPlaceAboveRad = -7.5f * Mathf.Deg2Rad;
        private const float ThetaToleranceRad = 1f * Mathf.Deg2Rad;
        private const int MaxLeanTrims = 3;
        private bool _trimActive;
        private int _trimCount;
        private float _trimNext;
        private float _thetaSettleStartDeg = float.NaN;
        private float _thetaSettleEndDeg = float.NaN;
        private float _thetaPivotDeg = float.NaN;
        private float _pelvisZAtGrasp = float.NaN;
        private bool _leanSet;
        private float _leanTargetRad;
        private float _leanCmdRad;
        private float _leanTorsoZ = float.NaN;
        private readonly System.Text.StringBuilder _leanLog = new System.Text.StringBuilder();
        // Joint-space Lower: start and seat poses of each arm, solved once at the start of the Lower.
        private readonly ArmPoseV3[] _lowerStartPose = new ArmPoseV3[2];
        private readonly ArmPoseV3[] _lowerSeatPose = new ArmPoseV3[2];
        private float _lowerStartY;
        private bool _jointLowerOk;
        private float _jointLowerMarginDeg = float.NaN;
        private float _pivotFreeTiltDeg = float.NaN;
        private readonly float[] _jointLowerResidual = new float[2];
        private const float JointLowerMinMarginDeg = 10f;
        private const float JointLowerMaxChangeDeg = 25f;
        private float _jointLowerMaxChangeDeg = float.NaN;
        private const float JointLowerMaxResidualM = 0.03f;
        private bool _lowerHold;
        private const float PivotPlanarGateM = 0.02f;
        private float _lowerY;
        private const float LowerSpeedMps = 0.10f;
        private const float PlaceSettlePlanarM = 0.015f;
        private const float PlaceSettleYawDeg = 2f;
        // Pad normal feedback: what the hands actually do against what the model predicts, and the yaw
        // the pads are steered to so the carried box arrives at the target's yaw.
        private readonly Vector3[] _padBias = new Vector3[2];
        private float _padYaw;
        // Close-phase retry when the grasp is refused for arm clearance: reopen, then close again.
        private const float ReopenM = 0.02f;
        private const float ReopenS = 1.0f;
        private const int MaxClearanceRetries = 3;
        private float _reopenUntil;
        private float _graspAfter = 0.8f;
        private int _retries;
        // Wrist trim from the measured pad tilt: the wrist rolls the pad about the forearm without moving the
        // hand, so it can trim the tilt without disturbing the position loop.
        private readonly float[] _wristBias = new float[2];
        private const float WristTrimGainPerS = 5f;
        private const float WristTrimLimitRad = 0.6f;
        private const float HolderPadWeightM = 0.3f;
        private const float PadBiasGainPerS = 0f;
        private const float PadBiasLimit = 0.6f;
        private const float PadYawGainPerS = 0.8f;
        private const float PadYawLimitRad = 0.4f;
        // The left hand follows the box at the offset it had when the joint was made (4 mm clear of the
        // face afterwards: a servoed pad that pushes the box loads the holder joint, cap4-r20 slip 18 mm), in the box frame:
        // the box is joined to the right hand only, and the verifier holds the box's distance to both
        // hands to 2 mm while it is carried.
        private Vector3 _leftOffsetBox;
        // The holder keeps the offset it has from the box centre at the grasp, with no squeeze, through lift, transfer and lower.
        private Vector3 _rightOffsetTorso;
        private bool _rightOffsetValid;
        private float _lowerWristMaxDeg;
        private float _lowerWristBiasMaxRad;
        // Release: each hand opens along its own pad normal (away from the box), the holder 4 cm (the engine reports a contact within about 2 cm, so 2 cm left a speculative contact at the end of the episode) and the follower 6 cm, then rises
        // 10 cm, from the pose it has at the release; position first (a small pad weight). Box-relative targets were not
        // reachable from the carry poses and swung the arm into the box (stage31-cap4-v2-r1).
        private readonly Vector3[] _releaseStart = new Vector3[2];
        private readonly Vector3[] _releaseNormal = new Vector3[2];
        private readonly Vector3[] _releaseTargets = new Vector3[2];
        private static readonly float[] ReleaseOpenDistM = { 0.03f, 0.03f };
        // After the release (S2, section 17): rise, keeping the lean, to hand centre y 1.40 m (hand bottoms 4 cm above the box top),
        // draw back 10 cm at that height, then freeze both hand targets in the torso frame and only then ramp the lean to 0:
        // no box- or world-relative target after the draw, so the body moving back takes the hands with it.
        private const float RetreatHandY = 1.40f;
        private const float RetreatDrawBackM = 0.10f;
        private readonly Vector3[] _holdLocal = new Vector3[2];
        private readonly Vector3[] _retreatTargets = new Vector3[2];
        private bool _handsFrozen;
        private readonly Dictionary<string, float> _handBoxMin = new Dictionary<string, float>();
        private const float ReleaseBackM = 0.04f;
        private const float RetreatRiseM = 0.10f;
        private const float ReleasePadWeightM = 0.02f;
        private readonly Vector3[] _gripOffsetM = new Vector3[2];
        private bool _leftOffsetValid;
        // The follower stands 30 mm clear of the face after the grasp (DEC-72 measures held error on the holder only); at 4 mm
        // its wrist had 4 deg of margin at the place, at 30 mm 19 deg (S2 section 8).
        private const float LeftSqueezeM = -0.030f;
        private int _standStage;
        private float _easeTime;
        private const float BiasLimitM = 0.04f;

        public bool jointCreatedOnTwoPads;
        public bool jointRemovedAtRelease;
        public bool placementWithinTolerance;
        public bool stable;

        public void Configure(PhysHumanoidV3 controller, GameObject objectToMove, GameObject targetObject)
        {
            humanoid = controller ?? throw new ArgumentNullException(nameof(controller));
            heldObject = objectToMove ?? throw new ArgumentNullException(nameof(objectToMove));
            target = targetObject ?? throw new ArgumentNullException(nameof(targetObject));
            Rebind();
        }

        public void OnEpisodeBegin()
        {
            Rebind();
        }

        private void Start()
        {
            if (humanoid == null)
            {
                humanoid = GetComponent<PhysHumanoidV3>();
            }
            Rebind();
        }

        private void Rebind()
        {
            if (humanoid == null || heldObject == null || target == null)
            {
                return;
            }
            for (int side = 0; side < 2; side++)
            {
                _upper[side] = humanoid._upperArms[side];
                _forearm[side] = humanoid._forearms[side];
                _hand[side] = humanoid.handColliders[side].GetComponentInParent<ArticulationBody>();
            }
            _torso = _upper[0].transform.parent;
            // The box is joined to the RIGHT hand. The pads are parallel and yawed by the arm geometry
            // (+26 degrees at the pick, -30 at the place), so the box swings round the hand it is joined
            // to; round the left hand that swing carries it back past the arm's reach (cap4-r9..r11), round
            // the right hand it carries it forward, where the hand has slack.
            if (humanoid.grasp != null && humanoid.handColliders.Count > 1)
            {
                ArticulationBody rightHand = humanoid.handColliders[1].GetComponentInParent<ArticulationBody>();
                if (rightHand != null)
                {
                    humanoid.grasp.holder = rightHand;
                }
            }
            _targetCollider = target.GetComponentInChildren<Collider>();
            _body = heldObject.GetComponent<Rigidbody>();
            _pickCentre = heldObject.transform.position;
            Bounds top = _targetCollider != null
                ? _targetCollider.bounds
                : new Bounds(target.transform.position, Vector3.one);
            float half = heldObject.GetComponent<Collider>() != null
                ? heldObject.GetComponent<Collider>().bounds.extents.y
                : 0.15f;
            _placeCentre = new Vector3(top.center.x, top.max.y + half, top.center.z);
            // The holder's toe-in cancels the landing tilt the stance would give: set once, from where the humanoid stands.
            float midpointX = 0.5f * (_pickCentre.x + _placeCentre.x);
            _stanceOffsetMm = (_torso.position.x - (midpointX + CanonicalTorsoBehindMidpointM)) * 1000f;
            _holderToeInRad = Mathf.Clamp(
                _stanceOffsetMm * HolderToeInDegPerMm,
                -HolderToeInLimitDeg,
                HolderToeInLimitDeg) * Mathf.Deg2Rad;
            _phase = Phase.Stand;
            _phaseTime = 0f;
            _easeTime = 0f;
            _standStage = 0;
            _leanSet = false;
            _handsFrozen = false;
            _handBoxMin.Clear();
            _trimActive = false;
            _trimCount = 0;
            _thetaSettleStartDeg = float.NaN;
            _thetaSettleEndDeg = float.NaN;
            _thetaPivotDeg = float.NaN;
            _pelvisZAtGrasp = float.NaN;
            _leanCmdRad = 0f;
            _leanTargetRad = 0f;
            _leanLog.Length = 0;
            _leftOffsetValid = false;
            if (humanoid.grasp != null)
            {
                // The grasp joint is a locked pivot about the holder's pad normal that is freed at the set-down (S2 section 10).
                humanoid.grasp.pivotAtSetDown = true;
            }
            _rightOffsetValid = false;
            _padBias[0] = Vector3.zero;
            _padBias[1] = Vector3.zero;
            _padYaw = 0f;
            _wristBias[0] = 0f;
            _wristBias[1] = 0f;
            _settleTime = 0f;
            _graspRequested = false;
            _reopenUntil = 0f;
            _graspAfter = 0.8f;
            _retries = 0;
            // Everything of the arms that must stay clear of the box once it is joined to the hand.
            var armColliders = new List<Collider>();
            foreach (Collider collider in humanoid.GetComponentsInChildren<Collider>(true))
            {
                string linkName = collider.gameObject.name;
                if (linkName.StartsWith("link:forearm") || linkName.StartsWith("link:upper_arm"))
                {
                    armColliders.Add(collider);
                }
            }
            if (humanoid.grasp != null)
            {
                humanoid.grasp.armClearanceColliders = armColliders.ToArray();
            }
            _bias[0] = Vector3.zero;
            _bias[1] = Vector3.zero;
            for (int side = 0; side < 2; side++)
            {
                _pose[side] = new ArmPoseV3(-0.15f, (side == 0 ? -1f : 1f) * 0.2f, -0.6f);
                // The arms hang at the rest pose when the episode starts.
                _cmd[side] = new ArmPoseV3(0f, 0f, 0f);
                _converged[side] = false;
            }
        }

        public void StepPhysics(float deltaSeconds)
        {
            if (humanoid == null || heldObject == null || _torso == null || deltaSeconds <= 0f)
            {
                return;
            }
            _phaseTime += deltaSeconds;
            if (_phase == Phase.Lower)
            {
                _lowerWristMaxDeg = Mathf.Max(_lowerWristMaxDeg, Mathf.Abs(_cmd[1].wristRad) * Mathf.Rad2Deg);
                _lowerWristBiasMaxRad = Mathf.Max(_lowerWristBiasMaxRad, Mathf.Abs(_wristBias[1]));
            }
            _easeTime += deltaSeconds;
            _stepSeconds = deltaSeconds;
            UpdateLean(deltaSeconds);
            switch (_phase)
            {
                case Phase.Stand:
                    // Two stages, both clear of the supports and the box. Reaching straight from the
                    // sides drags the hands through the supports' front faces and shoves the stance
                    // backwards (cap4-r3, r6, r7): first lift them beside the chest, wide of the
                    // body and no further forward than the toes, then carry them forward at a height
                    // above the box.
                    if (_standStage == 0)
                    {
                        Vector3 beside = _torso.position + _torso.forward * RaiseAheadM;
                        beside.x = _torso.position.x;
                        beside.y = RaiseHeightM;
                        DriveHands(beside, RaiseOutwardM);
                        if ((_phaseTime >= 0.6f && _converged[0] && _converged[1]) || _phaseTime >= 5f)
                        {
                            _standStage = 1;
                            _easeTime = 0f;
                        }
                        break;
                    }
                    Vector3 ready = _torso.position + _torso.forward * ReadyAheadM;
                    ready.x = _pickCentre.x;
                    ready.y = _pickCentre.y + ReadyAboveM;
                    DriveHands(ready, ReadyOutwardM);
                    if ((_phaseTime >= 1.2f && _converged[0] && _converged[1]) || _phaseTime >= 10f)
                    {
                        _pickCentre = heldObject.transform.position;
                        Advance(Phase.Pregrasp);
                    }
                    break;
                case Phase.Pregrasp:
                    {
                        // The pregrasp targets start 12 cm nearer the body and move out to the normal pregrasp with the lean
                        // fraction (S2, section 17: the leaning body stays clear of the shelf box); Close only once the lean is
                        // within 1 deg of its pick value.
                        float leanFraction = Mathf.Clamp01(_leanCmdRad / PickLeanRad);
                        Vector3 backward = -Vector3.ProjectOnPlane(_torso.forward, Vector3.up).normalized;
                        DriveHands(_pickCentre + backward * (PregraspBackM * (1f - leanFraction)), ApproachClearanceM);
                        bool pickLeanReady = Mathf.Abs(MeasuredLeanRad() - PickLeanRad) <= LeanReadyRad;
                        if ((_phaseTime >= 1.6f && pickLeanReady) || _phaseTime >= PregraspMaxS)
                        {
                            Advance(Phase.Close);
                        }
                    }
                    break;
                case Phase.Close:
                    // Hands slightly inside the box faces: the drive presses them on.
                    bool reopening = _phaseTime < _reopenUntil;
                    DriveHands(_pickCentre, reopening ? ReopenM : -SqueezeDepthM);
                    if (!reopening && _phaseTime >= _graspAfter && !_graspRequested)
                    {
                        humanoid.grasp.RequestGrasp(heldObject);
                        _graspRequested = true;
                    }
                    if (_graspRequested && humanoid.grasp.joint == null &&
                        humanoid.grasp.lastDecision == "arm_clearance_too_small" &&
                        _retries < MaxClearanceRetries)
                    {
                        // The gate refused: an arm collider is within 10 mm of the box. Let go and close again.
                        _retries++;
                        humanoid.grasp.RequestRelease();
                        _graspRequested = false;
                        _reopenUntil = _phaseTime + ReopenS;
                        _graspAfter = _reopenUntil + 0.8f;
                    }
                    if (humanoid.grasp.joint != null)
                    {
                        jointCreatedOnTwoPads = humanoid.grasp.jointCreatedOnTwoPads;
                        _leftOffsetBox = Quaternion.Inverse(heldObject.transform.rotation) *
                                         (humanoid.handColliders[0].transform.position -
                                          heldObject.transform.position);
                        _leftOffsetValid = true;
                        _rightOffsetTorso = _torso.InverseTransformVector(
                            humanoid.handColliders[1].transform.position - heldObject.transform.position);
                        _rightOffsetValid = true;
                        _pelvisZAtGrasp = humanoid.pelvis != null ? humanoid.pelvis.transform.position.z : float.NaN;
                        // Where each hand sits against the box centre in the box frame at the grasp (m): the drift of the
                        // wrist off the grip point (S2: 218 mm behind at 12 s on a rear-grip seed) shows here.
                        for (int gripSide = 0; gripSide < 2; gripSide++)
                        {
                            Vector3 handInBox = Quaternion.Inverse(heldObject.transform.rotation) *
                                                (humanoid.handColliders[gripSide].transform.position -
                                                 heldObject.transform.position);
                            _gripOffsetM[gripSide] = handInBox;
                        }
                        Advance(Phase.Lift);
                    }
                    else if (_phaseTime > 6f)
                    {
                        Advance(Phase.Failed);
                    }
                    break;
                case Phase.Lift:
                    DriveHands(_pickCentre + Vector3.up * LiftM, -SqueezeDepthM);
                    if (_phaseTime >= 1.2f)
                    {
                        Advance(Phase.Transfer);
                    }
                    break;
                case Phase.Transfer:
                {
                    float fraction = Mathf.SmoothStep(0f, 1f, Mathf.Clamp01(_phaseTime / TransferPathS));
                    Vector3 from = _pickCentre + Vector3.up * LiftM;
                    Vector3 to = _placeCentre + Vector3.up * LiftM;
                    // c(s) = a + (b - a) s + sin(pi s) [0, 0.06, max(0, 0.46 - z)] in the torso frame.
                    Vector3 fromLocal = _torso.InverseTransformPoint(from);
                    Vector3 toLocal = _torso.InverseTransformPoint(to);
                    Vector3 pathLocal = Vector3.Lerp(fromLocal, toLocal, fraction);
                    float arch = Mathf.Sin(Mathf.PI * fraction);
                    pathLocal += new Vector3(0f, ArchHeightM * arch, Mathf.Max(0f, ArchForwardM - pathLocal.z) * arch);
                    DriveHands(_torso.TransformPoint(pathLocal), -SqueezeDepthM);
                    // Lower only once the box is above the place point at the target's yaw (the loop on
                    // the box runs in the transfer, not while the box meets the table).
                    float planar = Vector2.Distance(
                        new Vector2(heldObject.transform.position.x, heldObject.transform.position.z),
                        new Vector2(_placeCentre.x, _placeCentre.z));
                    float yawOff = Mathf.Abs(Mathf.DeltaAngle(
                        _targetCollider != null ? _targetCollider.transform.eulerAngles.y : 0f,
                        heldObject.transform.eulerAngles.y));
                    _placeSettled = planar < PlaceSettlePlanarM && yawOff < PlaceSettleYawDeg
                        ? _placeSettled + deltaSeconds
                        : 0f;
                    bool leanReady = _leanSet && Mathf.Abs(MeasuredLeanRad() - _leanTargetRad) <= LeanReadyRad;
                    bool thetaReady = _trimActive &&
                                      (Mathf.Abs(BoxThetaRad() - ThetaAtPlaceAboveRad) <= 1.5f * ThetaToleranceRad ||
                                       _trimCount >= MaxLeanTrims);
                    if ((_phaseTime >= TransferPathS && _placeSettled >= 0.4f && leanReady && thetaReady) ||
                        _phaseTime >= TransferMaxS)
                    {
                        _thetaSettleEndDeg = BoxThetaRad() * Mathf.Rad2Deg;
                        Advance(Phase.Lower);
                    }
                    break;
                }
                case Phase.Lower:
                {
                    // Descend from where the box actually is (the box sags under the commanded height in
                    // transit, and the sag correction must not stop it short of the support: cap4-r4 seed 33
                    // hung 0.18 m above the table), at a steady speed, and release once it is seated.
                    Vector3 seated = _placeCentre + Vector3.up * 0.004f;
                    if (_phaseTime < deltaSeconds * 1.5f)
                    {
                        _lowerY = heldObject.transform.position.y;
                        _seatedFor = 0f;
                    }
                    // Seated: the box's lowest point (a tilted box touches with a corner, its centre still
                    // 4 cm up) is on the support.
                    Collider boxCollider = heldObject.GetComponentInChildren<Collider>();
                    bool seatedNow = heldObject.transform.position.y <= seated.y + 0.012f ||
                                     (boxCollider != null && _targetCollider != null &&
                                      boxCollider.bounds.min.y <= _targetCollider.bounds.max.y + 0.006f);
                    // Set-down: within 2 cm of the support the box may turn about the pad axis, and the table turns it flat.
                    bool nearSupport = boxCollider != null && _targetCollider != null &&
                                       boxCollider.bounds.min.y <= _targetCollider.bounds.max.y + 0.02f;
                    // The pivot is freed only when the box is also over the place point (planar error <= 2 cm); otherwise the
                    // lower holds its height and keeps correcting x and z (the pivot at an overshoot dropped the box off-target).
                    float placeError = Vector2.Distance(
                        new Vector2(heldObject.transform.position.x, heldObject.transform.position.z),
                        new Vector2(_placeCentre.x, _placeCentre.z));
                    _lowerHold = nearSupport && placeError > PivotPlanarGateM && _phaseTime < LowerMaxS - 1f;
                    if (nearSupport && !_lowerHold && humanoid.grasp.pivotAtSetDown && !humanoid.grasp.pivotFreed)
                    {
                        _pivotFreeTiltDeg = Vector3.Angle(heldObject.transform.up, Vector3.up);
                        _thetaPivotDeg = BoxThetaRad() * Mathf.Rad2Deg;
                        humanoid.grasp.FreePivot();
                    }
                    if (seatedNow)
                    {
                        _seatedFor += deltaSeconds;
                    }
                    else
                    {
                        _seatedFor = 0f;
                    }
                    if (_phaseTime < deltaSeconds * 1.5f)
                    {
                        PlanJointLower(seated);
                    }
                    if (_jointLowerOk)
                    {
                        // Joint-space Lower of the holder (S2, section 15): the seat pose was solved once on the current branch;
                        // the joints are interpolated, so no IK branch change and no closed loop can move the holder during
                        // the descent. The follower keeps its box-relative IK (at least 33 deg of margin).
                        float travel = Mathf.Max(0.02f, _lowerStartY - seated.y);
                        float progress = Mathf.Clamp01(_phaseTime * LowerSpeedMps / travel);
                        ArmPoseV3 from = _lowerStartPose[1];
                        ArmPoseV3 to = _lowerSeatPose[1];
                        var interpolated = new ArmPoseV3(
                            Mathf.Lerp(from.pitchRad, to.pitchRad, progress),
                            Mathf.Lerp(from.abductionRad, to.abductionRad, progress),
                            Mathf.Lerp(from.elbowRad, to.elbowRad, progress),
                            Mathf.Lerp(from.twistRad, to.twistRad, progress),
                            Mathf.Lerp(from.wristRad, to.wristRad, progress));
                        _cmd[1] = interpolated;
                        _pose[1] = interpolated;
                        WriteArm(1, interpolated);
                        _lowerY = Mathf.Lerp(_lowerStartY, seated.y, progress);
                        DriveHands(new Vector3(_placeCentre.x, _lowerY, _placeCentre.z), -SqueezeDepthM, null, -1f, 1);
                    }
                    else
                    {
                        // Keep lowering the hand until the box centre is at the seat (the pivot lets the box go flat meanwhile).
                        if (!_lowerHold)
                        {
                            _lowerY = Mathf.Max(seated.y, _lowerY - LowerSpeedMps * deltaSeconds);
                        }
                        DriveHands(new Vector3(_placeCentre.x, _lowerY, _placeCentre.z), -SqueezeDepthM);
                    }
                    float boxTilt = Vector3.Angle(heldObject.transform.up, Vector3.up);
                    bool centreSeated = heldObject.transform.position.y <= seated.y + 0.012f;
                    if ((centreSeated && boxTilt <= PivotReleaseTiltDeg && _phaseTime >= 0.8f) || _phaseTime >= LowerMaxS)
                    {
                        _releaseInfo = string.Format(
                            System.Globalization.CultureInfo.InvariantCulture,
                            "lower_time {0:F2} box_y {1:F3} seated_y {2:F3} box_min_y {3:F3} table_max_y {4:F3} seated_now {5} tilt {6:F1} lower_y {7:F3} pivot_freed {8}",
                            _phaseTime,
                            heldObject.transform.position.y,
                            seated.y,
                            boxCollider != null ? boxCollider.bounds.min.y : float.NaN,
                            _targetCollider != null ? _targetCollider.bounds.max.y : float.NaN,
                            seatedNow,
                            boxTilt,
                            _lowerY,
                            humanoid.grasp.pivotFreed);
                        Advance(Phase.Release);
                    }
                    break;
                }
                case Phase.Release:
                {
                    if (_phaseTime < deltaSeconds * 1.5f)
                    {
                        humanoid.grasp.RequestRelease();
                        jointRemovedAtRelease = humanoid.grasp.jointRemovedAtRelease;
                        for (int side = 0; side < 2; side++)
                        {
                            Transform hand = humanoid.handColliders[side].transform;
                            Vector3 normal = hand.right;
                            if (Vector3.Dot(normal, hand.position - heldObject.transform.position) < 0f)
                            {
                                normal = -normal;
                            }
                            _releaseStart[side] = hand.position;
                            _releaseNormal[side] = normal.normalized;
                        }
                    }
                    float open = Mathf.SmoothStep(0f, 1f, Mathf.Clamp01(_phaseTime / 1.0f));
                    DriveHands(_placeCentre, 0f, ReleaseTargets(open, 0f), ReleasePadWeightM);
                    RecordHandBoxDistance();
                    if (_phaseTime >= 1.4f)
                    {
                        Advance(Phase.Retreat);
                    }
                    break;
                }
                case Phase.Retreat:
                {
                    // Clear of the box along the pad normal first, then straight up: a pad still against it drags it up
                    // (cap4-r27: the box was lifted 0.17 m off the table and fell on its side).
                    float rise = Mathf.SmoothStep(0f, 1f, Mathf.Clamp01(_phaseTime / 1.0f));
                    float draw = Mathf.SmoothStep(0f, 1f, Mathf.Clamp01((_phaseTime - 1.0f) / 0.8f));
                    DriveHands(_placeCentre, 0f, RetreatTargets(rise, draw), ReleasePadWeightM);
                    RecordHandBoxDistance();
                    if (_phaseTime >= 1.8f)
                    {
                        Vector3[] finalTargets = RetreatTargets(1f, 1f);
                        for (int side = 0; side < 2; side++)
                        {
                            _holdLocal[side] = _torso.InverseTransformPoint(finalTargets[side]);
                        }
                        _handsFrozen = true;
                        Advance(Phase.Settle);
                    }
                    break;
                }
                case Phase.Settle:
                    _settleTime += deltaSeconds;
                    var frozenTargets = new Vector3[2];
                    for (int side = 0; side < 2; side++)
                    {
                        frozenTargets[side] = _torso.TransformPoint(_holdLocal[side]);
                    }
                    DriveHands(_placeCentre, 0f, frozenTargets, ReleasePadWeightM);
                    RecordHandBoxDistance();
                    placementWithinTolerance = PlacementHolds();
                    if (_settleTime >= 2.0f)
                    {
                        stable = placementWithinTolerance && AtRest();
                        Advance(stable ? Phase.Complete : Phase.Failed);
                    }
                    break;
                default:
                    break;
            }
        }

        // Pitch of the torso, + = the top leans forward (rad).
        private float MeasuredLeanRad()
        {
            Vector3 flatForward = Vector3.ProjectOnPlane(_torso.forward, Vector3.up).normalized;
            return Mathf.Atan2(Vector3.Dot(_torso.up, flatForward), Vector3.Dot(_torso.up, Vector3.up));
        }

        // Signed tilt of the box about the pad axis (world x): + when its top leans toward +z (rad).
        private float BoxThetaRad()
        {
            Vector3 up = heldObject.transform.up;
            return Mathf.Atan2(up.z, up.y);
        }

        private void UpdateLean(float deltaSeconds)
        {
            float target;
            switch (_phase)
            {
                case Phase.Stand:
                    // The lean starts at the Pregrasp (S2, section 17): with it from the Stand start the leaned body and the raised arms
                    // touched the box on the shelf.
                    target = 0f;
                    break;
                case Phase.Pregrasp:
                case Phase.Close:
                case Phase.Lift:
                    target = PickLeanRad;
                    break;
                case Phase.Transfer:
                    if (_phaseTime < TransferPathS)
                    {
                        float ramp = Mathf.SmoothStep(0f, 1f, Mathf.Clamp01(_phaseTime / (0.8f * TransferPathS)));
                        target = Mathf.Lerp(PickLeanRad, PlaceLeanStartRad, ramp);
                        _leanTargetRad = PlaceLeanStartRad;
                    }
                    else
                    {
                        if (!_trimActive)
                        {
                            _trimActive = true;
                            _leanSet = true;
                            _trimNext = _phaseTime + 0.4f;
                            _thetaSettleStartDeg = BoxThetaRad() * Mathf.Rad2Deg;
                            _leanTorsoZ = _torso.position.z;
                        }
                        else if (_phaseTime >= _trimNext && _trimCount < MaxLeanTrims &&
                                 Mathf.Abs(MeasuredLeanRad() - _leanCmdRad) < 1.5f * Mathf.Deg2Rad)
                        {
                            float error = BoxThetaRad() - ThetaAtPlaceAboveRad;
                            if (Mathf.Abs(error) > ThetaToleranceRad)
                            {
                                _leanTargetRad = Mathf.Clamp(_leanTargetRad + error, PlaceLeanMinRad, PlaceLeanMaxRad);
                                _trimCount++;
                            }
                            _trimNext = _phaseTime + 0.6f;
                        }
                        target = _leanTargetRad;
                    }
                    break;
                case Phase.Lower:
                case Phase.Release:
                case Phase.Retreat:
                    // Held through the retreat; it is ramped to 0 only after both hand targets are frozen in the torso frame.
                    target = _leanTargetRad;
                    break;
                default:
                    target = 0f;
                    break;
            }
            _leanCmdRad = Mathf.MoveTowards(_leanCmdRad, target, LeanSlewRadPerS * deltaSeconds);
            humanoid.standLeanRad = _leanCmdRad;
        }

        private void Advance(Phase next)
        {
            _leanLog.AppendFormat(
                System.Globalization.CultureInfo.InvariantCulture,
                "{0}:lean_cmd {1:F1} torso_pitch {2:F1} holder_margin {3:F1} follower_margin {4:F1} theta {5:F1};",
                _phase,
                _leanCmdRad * Mathf.Rad2Deg,
                MeasuredLeanRad() * Mathf.Rad2Deg,
                JointMarginDeg(_cmd[1]),
                JointMarginDeg(_cmd[0]),
                BoxThetaRad() * Mathf.Rad2Deg);
            _phaseEndError[_phase + "_l"] = _lastError[0];
            _phaseEndError[_phase + "_r"] = _lastError[1];
            for (int poseSide = 0; poseSide < 2; poseSide++)
            {
                ArmPoseV3 endPose = _cmd[poseSide];
                _phaseEndPose[_phase + (poseSide == 0 ? "_l" : "_r")] = string.Format(
                    System.Globalization.CultureInfo.InvariantCulture,
                    "pitch {0:F1} abduction {1:F1} elbow {2:F1} twist {3:F1} wrist {4:F1}",
                    endPose.pitchRad * Mathf.Rad2Deg,
                    endPose.abductionRad * Mathf.Rad2Deg,
                    endPose.elbowRad * Mathf.Rad2Deg,
                    endPose.twistRad * Mathf.Rad2Deg,
                    endPose.wristRad * Mathf.Rad2Deg);
            }
            _phase = next;
            _phaseTime = 0f;
            _easeTime = 0f;
            _placeSettled = 0f;
            _lowerHold = false;
            _seatedFor = 0f;
            if (next == Phase.Lower)
            {
                // The holder's wrist trim is frozen at its end-of-transfer value for the lower, within +-0.2 rad: chasing the
                // pad tilt there turned the held box 9 cm and 15 deg on seed 22 (S2, section 12).
                _wristBias[1] = Mathf.Clamp(_wristBias[1], -HolderLowerTrimLimitRad, HolderLowerTrimLimitRad);
            }
            if (next == Phase.Pregrasp || next == Phase.Retreat)
            {
                _wristBias[0] = 0f;
                _wristBias[1] = 0f;
                _padBias[0] = Vector3.zero;
                _padBias[1] = Vector3.zero;
            }
        }

        // Left hand (index 0, x &lt; 0) and right hand (index 1) at +-HandHalfSpan from the box
        // centre plus "outward" (negative = pressing in), expressed in the torso frame, then solved
        // for the three joints of each arm and written as drive targets.
        // End of the release plus the rise (riseFraction) and the draw back (drawFraction).
        private Vector3[] RetreatTargets(float riseFraction, float drawFraction)
        {
            Vector3 back = -Vector3.ProjectOnPlane(_torso.forward, Vector3.up).normalized;
            for (int side = 0; side < 2; side++)
            {
                Vector3 released = _releaseStart[side] + _releaseNormal[side] * ReleaseOpenDistM[side] + back * ReleaseBackM;
                released.y = Mathf.Lerp(released.y, RetreatHandY, riseFraction);
                _retreatTargets[side] = released + back * (RetreatDrawBackM * drawFraction);
            }
            return _retreatTargets;
        }

        private static float ColliderDistance(Collider a, Collider b)
        {
            Vector3 pa = a.bounds.center;
            Vector3 pb = b.bounds.center;
            for (int step = 0; step < 3; step++)
            {
                pb = b.ClosestPoint(pa);
                pa = a.ClosestPoint(pb);
            }
            return Vector3.Distance(pa, pb);
        }

        private void RecordHandBoxDistance()
        {
            Collider boxCollider = heldObject.GetComponentInChildren<Collider>();
            if (boxCollider == null)
            {
                return;
            }
            for (int side = 0; side < 2; side++)
            {
                float distance = ColliderDistance(humanoid.handColliders[side], boxCollider);
                string key = _phase + (side == 0 ? "_l" : "_r");
                _handBoxMin[key] = _handBoxMin.TryGetValue(key, out float known) ? Mathf.Min(known, distance) : distance;
            }
        }

        private Vector3[] ReleaseTargets(float open, float rise)
        {
            for (int side = 0; side < 2; side++)
            {
                // The hand opens 2.5 cm along its pad normal while it draws back 4 cm toward the body (S2, section 16:
                // opening straight out lost all joint margin at the outboard-far corner), then rises keeping the 4 cm.
                Vector3 back = -Vector3.ProjectOnPlane(_torso.forward, Vector3.up).normalized;
                _releaseTargets[side] = _releaseStart[side] + _releaseNormal[side] * (ReleaseOpenDistM[side] * open) +
                                        back * (ReleaseBackM * open) + Vector3.up * (RetreatRiseM * rise);
            }
            return _releaseTargets;
        }

        private void DriveHands(
            Vector3 boxCentreWorld,
            float outwardM,
            Vector3[] handTargetsWorld = null,
            float padWeightOverride = -1f,
            int skipSide = -1)
        {
            // While the box is joined to a hand it follows that hand's orientation, and the pads are
            // yawed by the arm geometry (they swing from +35 to -35 degrees as the hand crosses the
            // chest), so the box swings round the hand and lands 9 cm short (cap4-r9). Close the
            // loop on the box itself: the hands are moved by the box's position error.
            // The loop runs through the lift and the transfer. During the lower the box meets the
            // table and its error cannot be driven out (the integral would wind up and shove it),
            // so the correction is held; it is released again in the retreat.
            bool correcting = _phase == Phase.Lift || _phase == Phase.Transfer;
            bool holdingBias = _phase == Phase.Lower || _phase == Phase.Release || _phase == Phase.Settle;
            bool nearTable = _targetCollider != null && heldObject != null &&
                             heldObject.transform.position.y - 0.15f < _targetCollider.bounds.max.y + 0.03f;
            if (((_phase == Phase.Transfer && _phaseTime > TransferPathS - 0.5f) ||
                 _phase == Phase.Lower) && heldObject != null)
            {
                // Steer the pads' yaw so the carried box ends at the target's yaw (it is joined to the
                // right hand and turns with it).
                float boxYaw = Mathf.DeltaAngle(0f, heldObject.transform.eulerAngles.y);
                float targetYaw = _targetCollider != null
                    ? Mathf.DeltaAngle(0f, _targetCollider.transform.eulerAngles.y)
                    : 0f;
                float yawError = Mathf.DeltaAngle(targetYaw, boxYaw) * Mathf.Deg2Rad;
                _padYaw = Mathf.Clamp(
                    _padYaw - yawError * (PadYawGainPerS * _stepSeconds),
                    -PadYawLimitRad,
                    PadYawLimitRad);
            }
            else if (_phase == Phase.Retreat)
            {
                _padYaw = Mathf.MoveTowards(_padYaw, 0f, 0.5f * _stepSeconds);
            }
            // Anti-windup (S2, section 13): the bias integrates only once the transfer path has ended and its target is
            // stationary. Integrating the lag of a moving target carried the box 4 to 10 cm past the place point.
            bool pathEnded = _phase == Phase.Transfer && _phaseTime >= TransferPathS;
            if (correcting && heldObject != null)
            {
                if (pathEnded)
                {
                    Vector3 boxError = boxCentreWorld - heldObject.transform.position;
                    _boxBias = Vector3.ClampMagnitude(
                        _boxBias + boxError * (BoxBiasGainPerS * _stepSeconds),
                        BoxBiasLimitM);
                }
            }
            else if (_phase == Phase.Lower && heldObject != null)
            {
                // The height is corrected while lowering; x and z are held where the transfer left them, unless the lower is
                // held at the support for a planar error above 2 cm (then they are corrected too).
                float heightError = boxCentreWorld.y - heldObject.transform.position.y;
                _boxBias.y = Mathf.Clamp(
                    _boxBias.y + heightError * (BoxBiasGainPerS * _stepSeconds),
                    -BoxBiasLimitM,
                    BoxBiasLimitM);
                if (_lowerHold)
                {
                    Vector3 planarError = boxCentreWorld - heldObject.transform.position;
                    planarError.y = 0f;
                    Vector3 planarBias = new Vector3(_boxBias.x, 0f, _boxBias.z) +
                                         planarError * (BoxBiasGainPerS * _stepSeconds);
                    planarBias = Vector3.ClampMagnitude(planarBias, BoxBiasLimitM);
                    _boxBias.x = planarBias.x;
                    _boxBias.z = planarBias.z;
                }
            }
            else if (_phase == Phase.Retreat)
            {
                _boxBias = Vector3.MoveTowards(_boxBias, Vector3.zero, BoxBiasDecayMps * _stepSeconds);
            }
            else if (!holdingBias)
            {
                _boxBias = Vector3.zero;
            }
            if (correcting || _phase == Phase.Lower)
            {
                boxCentreWorld += _boxBias;
            }
            else if (_phase == Phase.Release || _phase == Phase.Retreat || _phase == Phase.Settle)
            {
                // The hands open and leave relative to the box where it actually sits, not where it
                // was meant to sit (cap4-r16: the nominal path pressed the right hand into it).
                boxCentreWorld = heldObject.transform.position + (boxCentreWorld - _placeCentre);
            }
            Vector3 boxLocal = _torso.InverseTransformPoint(boxCentreWorld);
            bool freeSpace = _phase == Phase.Stand || _phase == Phase.Pregrasp ||
                             _phase == Phase.Retreat || _phase == Phase.Settle;
            // The first stage of the Stand raises the hands beside the chest, not over the box.
            bool grip = !(_phase == Phase.Stand && _standStage == 0);
            float abductionLimitDeg = _phase == Phase.Stand
                ? StandAbductionLimitDeg
                : HumanoidArmKinematicsV3.AbductionLimitDeg;
            for (int side = 0; side < 2; side++)
            {
                if (side == skipSide)
                {
                    continue;
                }
                float sign = side == 0 ? -1f : 1f;
                Vector3 handLocal = boxLocal + new Vector3(
                    sign * (HandHalfSpanM + outwardM),
                    grip ? GripDownM : 0f,
                    grip ? GripBackM : 0f);
                if (side == 0 && (correcting || _phase == Phase.Lower) && _leftOffsetValid && heldObject != null)
                {
                    Vector3 offset = _leftOffsetBox + new Vector3(LeftSqueezeM, 0f, 0f);
                    handLocal = _torso.InverseTransformPoint(
                        heldObject.transform.position + heldObject.transform.rotation * offset);
                }
                if (side == 0 && _phase == Phase.Close)
                {
                    // The follower closes harder than the holder: the box is pushed against the holder's pad, and with 2 mm
                    // on both the follower's pad stopped 4.3 mm off (the gate refused 3600 steps). It backs off to 30 mm clear
                    // once the joint is made.
                    handLocal.x += FollowerCloseExtraM;
                }
                if (side == 1 && (correcting || _phase == Phase.Lower) && _rightOffsetValid)
                {
                    handLocal = boxLocal + _rightOffsetTorso;
                }
                if (handTargetsWorld != null)
                {
                    handLocal = _torso.InverseTransformPoint(handTargetsWorld[side]);
                }
                // Close the loop on the measured hand: the kinematics are fitted, not exact.
                Vector3 actual = _torso.InverseTransformPoint(
                    humanoid.handColliders[side].transform.position);
                Vector3 error = handLocal - actual;
                _lastError[side] = error.magnitude;
                if (_converged[side])
                {
                    // In contact the hands still have to close on the box: the fitted kinematics
                    // leave them ~4 cm short of the faces (cap4-r4), so only one pad touched.
                    _bias[side] = Vector3.ClampMagnitude(
                        _bias[side] + error * (BiasGainPerS * _stepSeconds),
                        freeSpace ? BiasLimitM : ContactBiasLimitM);
                }
                ArmPoseV3 seed = _pose[side];
                bool followerToe = _phase == Phase.Pregrasp || _phase == Phase.Close || _phase == Phase.Lift;
                float wantedYaw = _padYaw - (side == 1
                    ? (_phase == Phase.Stand ? 0f : _holderToeInRad)
                    : (followerToe ? -FollowerToeInRad : 0f));
                Vector3 padWanted = new Vector3(Mathf.Cos(wantedYaw), 0f, -Mathf.Sin(wantedYaw));
                Vector3 padActual = _torso.InverseTransformDirection(
                    humanoid.handColliders[side].transform.right);
                bool holdingPads = _phase == Phase.Pregrasp || _phase == Phase.Close ||
                                   _phase == Phase.Lift || _phase == Phase.Transfer ||
                                   _phase == Phase.Lower;
                bool padFeedback = _phase == Phase.Pregrasp || _phase == Phase.Close ||
                                   _phase == Phase.Lift || _phase == Phase.Transfer ||
                                   _phase == Phase.Lower;
                if (_converged[side] && padFeedback)
                {
                    Vector3 padError = padActual - padWanted;
                    padError.x = 0f;
                    _padBias[side] = Vector3.ClampMagnitude(
                        _padBias[side] + padError * (PadBiasGainPerS * _stepSeconds),
                        PadBiasLimit);
                }
                if (holdingPads && _converged[side] && !(side == 1 && _phase == Phase.Lower))
                {
                    Vector3 forearmAxis = _torso.InverseTransformDirection(
                        -humanoid.handColliders[side].transform.up);
                    float tiltPerRad = Vector3.Cross(padActual, forearmAxis).y;
                    if (Mathf.Abs(tiltPerRad) > 0.25f)
                    {
                        float trim = -(padActual.y - padWanted.y) / tiltPerRad;
                        // The holder's trim stays within +-0.2 rad throughout (the follower keeps 0.6): on top of a ~72 deg
                        // solution a 34 deg trim saturated the wrist and the IK lost the pad orientation (S2, section 12).
                        float trimLimit = side == 1 ? HolderLowerTrimLimitRad : WristTrimLimitRad;
                        _wristBias[side] = Mathf.Clamp(
                            _wristBias[side] + trim * (WristTrimGainPerS * _stepSeconds),
                            -trimLimit,
                            trimLimit);
                    }
                }
                ArmPoseV3 solved = HumanoidArmKinematicsV3.Solve(
                    (int)sign,
                    handLocal + _bias[side],
                    seed,
                    out float residual,
                    padWanted - _padBias[side],
                    // The box is joined to the right hand, so its pad normal is the box's orientation: hold
                    // it tight; the left hand follows the box and gives way on the pad for position.
                    padWeightOverride >= 0f
                        ? padWeightOverride
                        : side == 1 && holdingPads ? HolderPadWeightM : HumanoidArmKinematicsV3.DefaultPadWeightM,
                    abductionLimitDeg);
                _pose[side] = solved;
                solved = new ArmPoseV3(
                    solved.pitchRad,
                    solved.abductionRad,
                    solved.elbowRad,
                    solved.twistRad,
                    Mathf.Clamp(
                        solved.wristRad + _wristBias[side],
                        -HumanoidArmKinematicsV3.WristLimitDeg * Mathf.Deg2Rad,
                        HumanoidArmKinematicsV3.WristLimitDeg * Mathf.Deg2Rad));
                _residual[side] = residual;
                _maxResidualM = Mathf.Max(_maxResidualM, residual);
                // The grip is made when the lift starts: ease in briefly so the box comes off its support at once
                // (seed 22: 1.2 s resting on the shelf under the joint is an external force the audit sees).
                float easeIn = _phase == Phase.Lift ? LiftEaseInS : SlewEaseInS;
                float step = SlewRadPerS * Mathf.Clamp01(_easeTime / easeIn) * _stepSeconds;
                ArmPoseV3 from = _cmd[side];
                ArmPoseV3 next = new ArmPoseV3(
                    Mathf.MoveTowards(from.pitchRad, solved.pitchRad, step),
                    Mathf.MoveTowards(from.abductionRad, solved.abductionRad, step),
                    Mathf.MoveTowards(from.elbowRad, solved.elbowRad, step),
                    Mathf.MoveTowards(from.twistRad, solved.twistRad, step),
                    Mathf.MoveTowards(from.wristRad, solved.wristRad, step));
                _cmd[side] = next;
                _converged[side] =
                    Mathf.Abs(next.pitchRad - solved.pitchRad) < ConvergedRad &&
                    Mathf.Abs(next.abductionRad - solved.abductionRad) < ConvergedRad &&
                    Mathf.Abs(next.elbowRad - solved.elbowRad) < ConvergedRad &&
                    Mathf.Abs(next.twistRad - solved.twistRad) < ConvergedRad &&
                    Mathf.Abs(next.wristRad - solved.wristRad) < ConvergedRad;
                WriteArm(side, next);
            }
        }

        // Solve the seat pose of both arms once, on the current branch (warm start from the commanded pose), and check it:
        // every joint at least 10 deg from its limit and the hand within 3 cm of the seat target. Otherwise the Lower falls
        // back to the per-step IK.
        // Smallest distance of an arm's commanded joints to their limits (deg).
        private static float JointMarginDeg(ArmPoseV3 pose)
        {
            return Mathf.Min(
                Mathf.Min(
                    Mathf.Min(
                        HumanoidArmKinematicsV3.PitchMaxDeg - pose.pitchRad * Mathf.Rad2Deg,
                        pose.pitchRad * Mathf.Rad2Deg - HumanoidArmKinematicsV3.PitchMinDeg),
                    HumanoidArmKinematicsV3.AbductionLimitDeg - Mathf.Abs(pose.abductionRad * Mathf.Rad2Deg)),
                Mathf.Min(
                    Mathf.Min(
                        HumanoidArmKinematicsV3.ElbowMaxDeg - pose.elbowRad * Mathf.Rad2Deg,
                        pose.elbowRad * Mathf.Rad2Deg - HumanoidArmKinematicsV3.ElbowMinDeg),
                    Mathf.Min(
                        HumanoidArmKinematicsV3.TwistLimitDeg - Mathf.Abs(pose.twistRad * Mathf.Rad2Deg),
                        HumanoidArmKinematicsV3.WristLimitDeg - Mathf.Abs(pose.wristRad * Mathf.Rad2Deg))));
        }

        private void PlanJointLower(Vector3 seated)
        {
            _lowerStartY = heldObject.transform.position.y;
            Vector3 seatCentre = new Vector3(_placeCentre.x, seated.y, _placeCentre.z);
            Vector3 boxLocal = _torso.InverseTransformPoint(seatCentre);
            float margin = float.PositiveInfinity;
            bool ok = true;
            {
                const int side = 1;
                if (!_rightOffsetValid)
                {
                    ok = false;
                }
                else
                {
                    Vector3 handLocal = boxLocal + _rightOffsetTorso;
                    float wantedYaw = _padYaw - _holderToeInRad;
                    var padWanted = new Vector3(Mathf.Cos(wantedYaw), 0f, -Mathf.Sin(wantedYaw));
                    ArmPoseV3 start = _cmd[side];
                    ArmPoseV3 solved = HumanoidArmKinematicsV3.Solve(
                        1,
                        handLocal,
                        start,
                        out float residual,
                        padWanted,
                        HolderPadWeightM,
                        HumanoidArmKinematicsV3.AbductionLimitDeg);
                    _lowerStartPose[side] = start;
                    _lowerSeatPose[side] = solved;
                    _jointLowerResidual[side] = residual;
                    margin = Mathf.Min(
                        Mathf.Min(
                            Mathf.Min(
                                HumanoidArmKinematicsV3.PitchMaxDeg - solved.pitchRad * Mathf.Rad2Deg,
                                solved.pitchRad * Mathf.Rad2Deg - HumanoidArmKinematicsV3.PitchMinDeg),
                            HumanoidArmKinematicsV3.AbductionLimitDeg - Mathf.Abs(solved.abductionRad * Mathf.Rad2Deg)),
                        Mathf.Min(
                            Mathf.Min(
                                HumanoidArmKinematicsV3.ElbowMaxDeg - solved.elbowRad * Mathf.Rad2Deg,
                                solved.elbowRad * Mathf.Rad2Deg - HumanoidArmKinematicsV3.ElbowMinDeg),
                            Mathf.Min(
                                HumanoidArmKinematicsV3.TwistLimitDeg - Mathf.Abs(solved.twistRad * Mathf.Rad2Deg),
                                HumanoidArmKinematicsV3.WristLimitDeg - Mathf.Abs(solved.wristRad * Mathf.Rad2Deg))));
                    float change = Mathf.Max(
                        Mathf.Max(
                            Mathf.Abs(solved.pitchRad - start.pitchRad),
                            Mathf.Abs(solved.abductionRad - start.abductionRad)),
                        Mathf.Max(
                            Mathf.Max(
                                Mathf.Abs(solved.elbowRad - start.elbowRad),
                                Mathf.Abs(solved.twistRad - start.twistRad)),
                            Mathf.Abs(solved.wristRad - start.wristRad))) * Mathf.Rad2Deg;
                    _jointLowerMaxChangeDeg = change;
                    if (residual > JointLowerMaxResidualM || change > JointLowerMaxChangeDeg)
                    {
                        ok = false;
                    }
                }
            }
            _jointLowerMarginDeg = margin;
            _jointLowerOk = ok && margin >= JointLowerMinMarginDeg;
        }

        private void WriteArm(int side, ArmPoseV3 pose)
        {
            DriveArm(_upper[side], _forearm[side], pose);
            DriveWrist(_hand[side], pose.wristRad);
        }

        // Read access to the humanoid's arm links for tests (the lists are internal to the assembly).
        public static ArticulationBody UpperArm(PhysHumanoidV3 body, int side)
        {
            return body._upperArms[side];
        }

        public static ArticulationBody Forearm(PhysHumanoidV3 body, int side)
        {
            return body._forearms[side];
        }

        /// <summary>Writes one arm's four joint drive targets and gains (degrees, N.m units).</summary>
        public static void DriveWrist(ArticulationBody hand, float wristRad)
        {
            if (hand == null)
            {
                return;
            }
            ArticulationDrive roll = hand.xDrive;
            roll.target = wristRad * Mathf.Rad2Deg;
            roll.targetVelocity = 0f;
            roll.stiffness = WristStiffness;
            roll.damping = WristDamping;
            roll.forceLimit = WristForceLimitNm;
            hand.xDrive = roll;
        }

        public static void DriveArm(ArticulationBody upper, ArticulationBody forearm, ArmPoseV3 pose)
        {
            ArticulationDrive pitch = upper.xDrive;
            pitch.target = PitchSign * pose.pitchRad * Mathf.Rad2Deg;
            pitch.targetVelocity = 0f;
            pitch.stiffness = Stiffness;
            pitch.damping = Damping;
            pitch.forceLimit = ForceLimitNm;
            upper.xDrive = pitch;
            ArticulationDrive abduction = upper.zDrive;
            abduction.target = AbductionSign * pose.abductionRad * Mathf.Rad2Deg;
            abduction.targetVelocity = 0f;
            abduction.stiffness = Stiffness;
            abduction.damping = Damping;
            abduction.forceLimit = ForceLimitNm;
            upper.zDrive = abduction;
            ArticulationDrive twist = upper.yDrive;
            twist.target = pose.twistRad * Mathf.Rad2Deg;
            twist.targetVelocity = 0f;
            twist.stiffness = Stiffness;
            twist.damping = Damping;
            twist.forceLimit = ForceLimitNm;
            upper.yDrive = twist;
            ArticulationDrive elbow = forearm.xDrive;
            elbow.target = ElbowSign * pose.elbowRad * Mathf.Rad2Deg;
            elbow.targetVelocity = 0f;
            elbow.stiffness = Stiffness;
            elbow.damping = Damping;
            elbow.forceLimit = ForceLimitNm;
            forearm.xDrive = elbow;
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
            Vector2 planar = new Vector2(
                objectBounds.center.x - targetBounds.center.x,
                objectBounds.center.z - targetBounds.center.z);
            return planar.magnitude <= 0.05f &&
                   Mathf.Abs(objectBounds.min.y - targetBounds.max.y) <= 0.03f;
        }

        private bool AtRest()
        {
            return _body != null &&
                   Vector3.ProjectOnPlane(_body.linearVelocity, Vector3.up).magnitude < 0.01f &&
                   _body.angularVelocity.magnitude < 0.05f;
        }

        public void CollectMetrics(IDictionary<string, object> metrics)
        {
            metrics["reach_phase"] = _phase.ToString();
            metrics["pad_toe_in_deg"] = _holderToeInRad * Mathf.Rad2Deg;
            metrics["reach_stance_offset_mm"] = _stanceOffsetMm;
            metrics["reach_lean_target_deg"] = _leanTargetRad * Mathf.Rad2Deg;
            metrics["reach_lean_trims"] = (float)_trimCount;
            foreach (KeyValuePair<string, float> entry in _handBoxMin)
            {
                metrics["reach_hand_box_min_sep_" + entry.Key.ToLowerInvariant() + "_m"] = entry.Value;
            }
            if (!float.IsNaN(_thetaSettleStartDeg))
            {
                metrics["reach_theta_settle_start_deg"] = _thetaSettleStartDeg;
            }
            if (!float.IsNaN(_thetaSettleEndDeg))
            {
                metrics["reach_theta_settle_end_deg"] = _thetaSettleEndDeg;
            }
            if (!float.IsNaN(_thetaPivotDeg))
            {
                metrics["reach_theta_pivot_free_deg"] = _thetaPivotDeg;
            }
            if (!float.IsNaN(_pelvisZAtGrasp))
            {
                metrics["reach_pelvis_z_at_grasp_m"] = _pelvisZAtGrasp;
            }
            if (!float.IsNaN(_leanTorsoZ))
            {
                metrics["reach_lean_torso_z_m"] = _leanTorsoZ;
            }
            if (_leanLog.Length > 0)
            {
                metrics["reach_lean_log"] = _leanLog.ToString();
            }
            metrics["reach_joint_lower_ok"] = _jointLowerOk;
            if (!float.IsNaN(_pivotFreeTiltDeg))
            {
                metrics["reach_pivot_free_tilt_deg"] = _pivotFreeTiltDeg;
            }
            if (!float.IsNaN(_jointLowerMarginDeg))
            {
                metrics["reach_joint_lower_margin_deg"] = _jointLowerMarginDeg;
                metrics["reach_joint_lower_max_change_deg"] = _jointLowerMaxChangeDeg;
                metrics["reach_joint_lower_residual_r_m"] = _jointLowerResidual[1];
            }
            metrics["reach_lower_holder_wrist_max_deg"] = _lowerWristMaxDeg;
            metrics["reach_lower_holder_wrist_bias_max_rad"] = _lowerWristBiasMaxRad;
            if (humanoid != null && humanoid.grasp != null)
            {
                metrics["grasp_pivot_at_set_down"] = humanoid.grasp.pivotAtSetDown;
                metrics["grasp_pivot_freed_t"] = humanoid.grasp.pivotFreedT;
            }
            if (_releaseInfo.Length > 0)
            {
                metrics["reach_release_info"] = _releaseInfo;
            }
            for (int gripSide = 0; gripSide < 2; gripSide++)
            {
                string key = gripSide == 0 ? "l" : "r";
                metrics["reach_grip_offset_" + key + "_x_m"] = _gripOffsetM[gripSide].x;
                metrics["reach_grip_offset_" + key + "_y_m"] = _gripOffsetM[gripSide].y;
                metrics["reach_grip_offset_" + key + "_z_m"] = _gripOffsetM[gripSide].z;
            }
            foreach (KeyValuePair<string, float> entry in _phaseEndError)
            {
                metrics["reach_err_" + entry.Key.ToLowerInvariant() + "_m"] = entry.Value;
            }
            foreach (KeyValuePair<string, string> entry in _phaseEndPose)
            {
                metrics["reach_pose_deg_" + entry.Key.ToLowerInvariant()] = entry.Value;
            }
            if (humanoid != null && humanoid.grasp != null)
            {
                metrics["grasp_last_decision"] = humanoid.grasp.lastDecision;
                metrics["grasp_clearance_refusals"] = (float)humanoid.grasp.clearanceRefusals;
                foreach (KeyValuePair<string, int> decision in humanoid.grasp.decisionCounts)
                {
                    metrics["grasp_decision_" + decision.Key] = (float)decision.Value;
                }
                if (!float.IsNaN(humanoid.grasp.lastPadSeparationLeftM) && !float.IsNaN(humanoid.grasp.lastPadSeparationRightM))
                {
                    metrics["grasp_last_pad_separation_left_m"] = humanoid.grasp.lastPadSeparationLeftM;
                    metrics["grasp_last_pad_separation_right_m"] = humanoid.grasp.lastPadSeparationRightM;
                }
            }
            metrics["reach_max_ik_residual_m"] = _maxResidualM;
            metrics["reach_pick_x_m"] = _pickCentre.x;
            metrics["reach_pick_y_m"] = _pickCentre.y;
            metrics["reach_pick_z_m"] = _pickCentre.z;
            metrics["reach_place_x_m"] = _placeCentre.x;
            metrics["reach_place_y_m"] = _placeCentre.y;
            metrics["reach_place_z_m"] = _placeCentre.z;
            metrics["contact_gated_grasp"] = jointCreatedOnTwoPads;
            metrics["joint_created_on_two_pads"] = jointCreatedOnTwoPads;
            metrics["joint_removed_at_release"] = jointRemovedAtRelease;
            metrics["placement_within_tolerance"] = placementWithinTolerance;
            metrics["stable"] = stable;
            metrics["grasp_joint_created_t"] = humanoid != null && humanoid.grasp != null
                ? humanoid.grasp.jointCreatedT
                : -1f;
            metrics["grasp_joint_removed_t"] = humanoid != null && humanoid.grasp != null
                ? humanoid.grasp.jointRemovedT
                : -1f;
        }
    }
}
