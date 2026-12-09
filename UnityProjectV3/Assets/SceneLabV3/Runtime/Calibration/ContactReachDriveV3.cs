// Driven reach for the unintended-contact calibration (DEC-82, classes C and D): brings the humanoid's
// hand, forearm or pelvis to a target surface (a table top, the pick box) at a commanded closing
// speed, holds there, and retreats. The arm links move through the arm kinematics and the joint
// drives only (feed-forward on the target velocity, so the link keeps the commanded speed); the pelvis
// moves by leaning the standing body through the stabiliser's reference (a slow target-pitch ramp) or,
// for the fastest speeds, by walking. No force and no transform is written. The closing speed that
// matters is the one the link had just before its first contact; it is read from the simulation and
// recorded, not assumed.

using System;
using System.Collections.Generic;
using SceneLab.V2.Json;
using SceneLab.V3.Episode;
using SceneLab.V3.Step;
using UnityEngine;

namespace SceneLab.V3.Humanoid
{
    [Serializable]
    public sealed class ReachCondition
    {
        // hand_r | forearm_r | pelvis
        public string link = "hand_r";
        public Collider target;
        // Unit vector, the direction the link moves toward the target (world).
        public Vector3 approachDir = Vector3.down;
        // The point on the target's surface the link's surface is to meet (world).
        public Vector3 contactPoint;
        public float closingSpeedMps = 0.05f;
        public float holdS = 1f;
        // How far the commanded point goes past the touching position (0 = grazing, zero load).
        public float pushExtraM;
        // Distance of the start point from the touching position.
        public float startGapM = 0.15f;
        // Pelvis only: walk at the commanded speed instead of leaning.
        public bool walk;
        // The target (a kinematic table) moves toward the link at the closing speed instead of the link moving (the
        // relative speed is what the contact sees; used where the body cannot move that slowly).
        public bool moveTarget;
    }

    [Serializable]
    public sealed class ReachRecord
    {
        public int index;
        public string link;
        public string targetName;
        public float commandedSpeedMps;
        public bool contacted;
        public float firstContactT;
        public float speedBeforeContactMps;
        public string contactPair;
        // A contact seen before the approach started (geometry problem, not a measurement).
        public bool contactDuringSetup;
        public float relativeSpeedMps;
        public float achievedClosingSpeedMps;
        public float startGapM;
        public float holdAchievedS;
        public float retreatStartT;
        public float finalGapM;
        public string targetId;
        public float peakStepImpulseNs;
        public float holdPeakStepImpulseNs;
        public float holdMeanStepImpulseNs;
        public float residualM;
    }

    public sealed class ContactReachDriveV3 : MonoBehaviour, IManualStepV3, IEpisodeReceiptV3
    {
        public PhysHumanoidV3 humanoid;
        public List<ReachCondition> program = new List<ReachCondition>();
        public readonly List<ReachRecord> records = new List<ReachRecord>();
        public bool finished;
        public bool debugLog;
        // Joint-velocity feed-forward (rad/s clamp) on the drive targets; off writes target positions only.
        public bool feedForward = true;
        public float feedForwardMaxRadPerS = 3f;
        private float _nextLog;
        private int _unmatchedLogged;
        private int _setupStage;
        private Vector3 _targetVelocity;
        private float _liftY;
        private Vector3 _targetHome;
        private readonly Dictionary<Collider, Pose> _looseHomes = new Dictionary<Collider, Pose>();
        private readonly Dictionary<Collider, Vector3> _homes = new Dictionary<Collider, Vector3>();
        private float _targetTravel;
        private float _targetMoved;
        // Seconds before the first condition (the body settles).
        public float settleS = 0.5f;

        private const float Stiffness = 300f;
        private const float Damping = 25f;
        private const float ForceLimitNm = 45f;
        private const float RetreatMps = 0.25f;
        private const float SetupMps = 0.30f;
        // The last leg of the setup (down onto the start point) is slow, so a hand that sags below its command does not
        // reach the surface before the approach starts.
        private const float FinalSetupMps = 0.08f;
        private const float SetupTimeoutS = 5f;

        private enum Phase { Idle, Setup, Approach, Hold, Retreat, Gap }

        private Phase _phase = Phase.Idle;
        private int _index = -1;
        private float _time;
        private float _phaseTime;
        private Transform _torso;
        private int _side = 1;
        private ArmPoseV3 _pose = new ArmPoseV3(-0.15f, 0.2f, -0.6f);
        private ArmPoseV3 _previous;
        private Vector3 _startPoint;
        private Vector3 _touchPoint;
        private Vector3 _endPoint;
        private Vector3 _commanded;
        private Vector3 _dir;
        private float _halfExtent;
        private ReachRecord _record;
        private readonly Queue<float> _speedHistory = new Queue<float>();
        private Collider _linkCollider;
        private ArticulationBody _linkBody;
        private float _holdSum;
        private int _holdSteps;
        private float _stepImpulseMax;
        private bool _hooked;
        private float _leanRad;
        private Vector3 _leanDir = Vector3.forward;

        private void Hook()
        {
            if (_hooked || humanoid == null)
            {
                return;
            }
            _hooked = true;
            humanoid.contactObserver += OnContact;
            _torso = StandingReachV3.UpperArm(humanoid, 0).transform.parent;
        }

        private void OnDestroy()
        {
            if (humanoid != null)
            {
                humanoid.contactObserver -= OnContact;
            }
        }

        private void OnContact(string link, Collision collision)
        {
            if (_phase == Phase.Idle || _record == null || program[_index].target == null)
            {
                return;
            }
            // Only the commanded link against the commanded target.
            bool mine = program[_index].link == "pelvis"
                ? link == humanoid.gameObject.name
                : link.EndsWith(program[_index].link);
            Collider other = collision.collider;
            bool onTarget = other == program[_index].target ||
                            other.transform.IsChildOf(program[_index].target.transform) ||
                            program[_index].target.transform.IsChildOf(other.transform);
            if (!mine || !onTarget)
            {
                if (debugLog && _unmatchedLogged < 12)
                {
                    _unmatchedLogged++;
                    Debug.Log("reach contact not matched: link '" + link + "' other '" + other.name + "' (want '" + program[_index].link + "' -> '" + program[_index].target.name + "') t=" + _time.ToString("0.00"));
                }
                return;
            }
            if (_phase == Phase.Setup || _phase == Phase.Retreat)
            {
                _record.contactDuringSetup = true;
                return;
            }
            float normalImpulse = 0f;
            if (collision.contactCount > 0)
            {
                normalImpulse = Mathf.Abs(Vector3.Dot(collision.impulse, collision.GetContact(0).normal));
            }
            else
            {
                normalImpulse = collision.impulse.magnitude;
            }
            _stepImpulseMax = Mathf.Max(_stepImpulseMax, normalImpulse);
            if (!_record.contacted)
            {
                _record.contacted = true;
                _record.firstContactT = _time;
                _record.contactPair = link + "|" + other.name;
                float[] history = _speedHistory.ToArray();
                // The speed 0.05 s (10 physics steps) before the first contact step.
                _record.speedBeforeContactMps = history.Length > 0
                    ? history[Mathf.Max(0, history.Length - 10)]
                    : 0f;
                float sum = 0f;
                int count = 0;
                for (int i = Mathf.Max(0, history.Length - 10); i < history.Length; i++)
                {
                    sum += history[i];
                    count++;
                }
                _record.achievedClosingSpeedMps = count > 0 ? sum / count : 0f;
            }
            _record.peakStepImpulseNs = Mathf.Max(_record.peakStepImpulseNs, normalImpulse);
            if (_phase == Phase.Hold)
            {
                _record.holdPeakStepImpulseNs = Mathf.Max(_record.holdPeakStepImpulseNs, normalImpulse);
                _holdSum += normalImpulse;
                _holdSteps++;
            }
        }

        private static string LinkObjectName(string link)
        {
            // The builder names the link objects after their ids; the pelvis is the actor object itself.
            return link;
        }

        public void StepPhysics(float deltaSeconds)
        {
            if (humanoid == null || program.Count == 0 || finished || deltaSeconds <= 0f)
            {
                return;
            }
            Hook();
            MaxFf = feedForwardMaxRadPerS;
            _time += deltaSeconds;
            _phaseTime += deltaSeconds;
            _stepImpulseMax = 0f;
            if (_phase == Phase.Idle)
            {
                if (_time >= settleS)
                {
                    BeginCondition(0);
                }
                else
                {
                    return;
                }
            }
            ReachCondition c = program[_index];
            if (_linkBody != null)
            {
                Vector3 targetVelocity = _targetVelocity;
                _speedHistory.Enqueue(Vector3.Dot(_linkBody.linearVelocity - targetVelocity, _dir));
                while (_speedHistory.Count > 40)
                {
                    _speedHistory.Dequeue();
                }
            }
            switch (_phase)
            {
                case Phase.Setup:
                    // Two stages for the arm: up to the start height first, then across to the start point, so the
                    // path from the hanging hand does not cut through the table's front edge.
                    if (c.link != "pelvis" && _setupStage < 2)
                    {
                        // Up to a clear height, across above the start point, then down onto it: the hand never
                        // crosses the table's edge or the box on the way.
                        Vector3 waypoint = _setupStage == 0
                            ? new Vector3(_commanded.x, _liftY, _commanded.z)
                            : new Vector3(_startPoint.x, _liftY, _startPoint.z);
                        _commanded = Vector3.MoveTowards(_commanded, waypoint, SetupMps * deltaSeconds);
                        if ((_commanded - waypoint).sqrMagnitude < 1e-8f)
                        {
                            _setupStage++;
                        }
                        break;
                    }
                    _commanded = Vector3.MoveTowards(_commanded, _startPoint, (c.link == "pelvis" ? SetupMps : FinalSetupMps) * deltaSeconds);
                    if ((_commanded - _startPoint).sqrMagnitude < 1e-8f &&
                        (_phaseTime > 0.8f && LinkError(_startPoint) < 0.006f || _phaseTime > SetupTimeoutS))
                    {
                        _phase = Phase.Approach;
                        _phaseTime = 0f;
                        _speedHistory.Clear();
                    }
                    break;
                case Phase.Approach:
                    _commanded = Vector3.MoveTowards(_commanded, _endPoint, c.closingSpeedMps * deltaSeconds);
                    if (c.moveTarget
                        ? _targetMoved >= _targetTravel - 1e-5f
                        : (_commanded - _endPoint).sqrMagnitude < 1e-10f || c.walk && _record.contacted)
                    {
                        _phase = Phase.Hold;
                        _phaseTime = 0f;
                    }
                    break;
                case Phase.Hold:
                    if (_phaseTime >= c.holdS)
                    {
                        _record.holdMeanStepImpulseNs = _holdSteps > 0 ? _holdSum / _holdSteps : 0f;
                        _record.holdAchievedS = _phaseTime;
                        _record.retreatStartT = _time;
                        _phase = Phase.Retreat;
                        _phaseTime = 0f;
                    }
                    break;
                case Phase.Retreat:
                    _commanded = Vector3.MoveTowards(_commanded, _startPoint, RetreatMps * deltaSeconds);
                    if ((c.moveTarget ? _targetMoved <= 1e-5f : (_commanded - _startPoint).sqrMagnitude < 1e-8f) && _phaseTime > 0.5f)
                    {
                        _record.finalGapM = SurfaceGap(c);
                        records.Add(_record);
                        if (_index + 1 >= program.Count)
                        {
                            finished = true;
                            _phase = Phase.Gap;
                            ReleaseLean();
                        }
                        else
                        {
                            BeginCondition(_index + 1);
                        }
                    }
                    break;
            }
            if (c.moveTarget && c.target != null && c.target.attachedRigidbody != null)
            {
                MoveTarget(c, deltaSeconds);
            }
            if (!finished)
            {
                DriveToCommanded(deltaSeconds, c);
            }
            if (debugLog && _time >= _nextLog)
            {
                _nextLog = _time + 0.5f;
                Debug.Log("reach#" + _index + " " + c.link + " " + _phase + " t=" + _time.ToString("0.00") +
                          " cmd=" + _commanded.ToString("F3") + " link=" + LinkPoint().ToString("F3") +
                          " start=" + _startPoint.ToString("F3") + " end=" + _endPoint.ToString("F3") +
                          " torso=" + (_torso != null ? _torso.position.ToString("F3") : "-") +
                          " pelvis=" + humanoid.pelvis.transform.position.ToString("F3") +
                          " tilt=" + Vector3.Angle(humanoid.transform.up, Vector3.up).ToString("F1") +
                          " lean=" + humanoid.leanRad.ToString("F4"));
            }
        }

        // Table motion for a moveTarget condition: it closes at the commanded speed during Approach, stays during
        // Hold, and withdraws at the retreat speed during Retreat.
        private void MoveTarget(ReachCondition c, float dt)
        {
            Rigidbody table = c.target.attachedRigidbody;
            float step = 0f;
            if (_phase == Phase.Approach)
            {
                step = Mathf.Min(c.closingSpeedMps * dt, Mathf.Max(0f, _targetTravel - _targetMoved));
                _targetMoved += step;
                table.MovePosition(table.position - _dir * step);
                _targetVelocity = -_dir * (dt > 0f ? step / dt : 0f);
            }
            else if (_phase == Phase.Retreat)
            {
                step = Mathf.Min(RetreatMps * dt, _targetMoved);
                _targetMoved -= step;
                table.MovePosition(table.position + _dir * step);
                _targetVelocity = _dir * (dt > 0f ? step / dt : 0f);
            }
            else
            {
                _targetVelocity = Vector3.zero;
            }
        }

        private static string TargetId(ReachCondition c)
        {
            if (c.target == null)
            {
                return "";
            }
            SceneLab.V2.Scene.SceneEntity entity = c.target.GetComponentInParent<SceneLab.V2.Scene.SceneEntity>();
            return entity != null ? entity.entityId : c.target.name;
        }

        // Gap between the link and the target surface along the approach direction (positive = separated).
        private float SurfaceGap(ReachCondition c)
        {
            if (c.target == null || _linkCollider == null)
            {
                return 0f;
            }
            Vector3 near = c.target.ClosestPoint(_linkCollider.bounds.center);
            return Vector3.Dot(near - _linkCollider.bounds.center, _dir) - _halfExtent;
        }

        public string ReceiptKey
        {
            get { return "calibration_reach"; }
        }

        public JsonValue ReceiptValue()
        {
            JsonValue list = JsonValue.NewArray();
            foreach (ReachRecord r in records)
            {
                list.Add(JsonValue.NewObject()
                    .Set("index", (long)r.index)
                    .Set("link", r.link)
                    .Set("target_id", r.targetId)
                    .Set("commanded_speed_m_s", (double)r.commandedSpeedMps)
                    .Set("achieved_closing_speed_m_s", (double)r.achievedClosingSpeedMps)
                    .Set("start_gap_m", (double)r.startGapM)
                    .Set("contacted", r.contacted)
                    .Set("first_contact_t", (double)r.firstContactT)
                    .Set("contact_pair", r.contactPair ?? "")
                    .Set("contact_during_setup", r.contactDuringSetup)
                    .Set("hold_achieved_s", (double)r.holdAchievedS)
                    .Set("retreat_start_t", (double)r.retreatStartT)
                    .Set("final_gap_m", (double)r.finalGapM)
                    .Set("ik_residual_m", (double)r.residualM));
            }
            return JsonValue.NewObject()
                .Set("schema_version", "stage31-calibration-reach/v1")
                .Set("finished", finished)
                .Set("conditions", list);
        }

        private void ReleaseLean()
        {
            if (humanoid != null)
            {
                humanoid.leanRad = 0f;
            }
        }

        private void BeginCondition(int index)
        {
            _index = index;
            ReachCondition c = program[index];
            _dir = c.approachDir.normalized;
            _phase = Phase.Setup;
            _setupStage = 0;
            _phaseTime = 0f;
            _speedHistory.Clear();
            _holdSum = 0f;
            _holdSteps = 0;
            _record = new ReachRecord
            {
                index = index,
                link = c.link,
                targetName = c.target != null ? c.target.name : "",
                targetId = TargetId(c),
                startGapM = c.startGapM,
                commandedSpeedMps = c.closingSpeedMps,
            };
            ResolveLink(c);
            // A loose target (the box) is put back where it started before each condition, so the earlier
            // contacts do not move it away; a calibration scene gives each condition its own object instead.
            if (c.target != null && c.target.attachedRigidbody != null && !c.target.attachedRigidbody.isKinematic)
            {
                Rigidbody loose = c.target.attachedRigidbody;
                if (!_looseHomes.TryGetValue(c.target, out Pose home))
                {
                    home = new Pose(loose.position, loose.rotation);
                    _looseHomes[c.target] = home;
                }
                else
                {
                    loose.position = home.position;
                    loose.rotation = home.rotation;
                    loose.linearVelocity = Vector3.zero;
                    loose.angularVelocity = Vector3.zero;
                }
            }
            Vector3 e = _linkCollider != null ? _linkCollider.bounds.extents : Vector3.one * 0.05f;
            _halfExtent = Mathf.Abs(_dir.x) * e.x + Mathf.Abs(_dir.y) * e.y + Mathf.Abs(_dir.z) * e.z;
            _touchPoint = c.contactPoint - _dir * _halfExtent;
            _startPoint = _touchPoint - _dir * c.startGapM;
            if (c.link == "pelvis")
            {
                // The body cannot be moved to a start point: the gap is what it is now.
                _startPoint = LinkPoint();
                _touchPoint = _startPoint + _dir * Mathf.Max(0f, Vector3.Dot(c.contactPoint - _dir * _halfExtent - _startPoint, _dir));
            }
            _endPoint = _touchPoint + _dir * c.pushExtraM;
            _commanded = LinkPoint();
            _liftY = Mathf.Max(_startPoint.y + 0.15f, _commanded.y);
            _targetMoved = 0f;
            if (c.moveTarget && c.target != null && c.target.attachedRigidbody != null)
            {
                Rigidbody table = c.target.attachedRigidbody;
                if (!_homes.TryGetValue(c.target, out _targetHome))
                {
                    _targetHome = table.position;
                    _homes[c.target] = _targetHome;
                }
                float gap0 = Mathf.Max(0f, Vector3.Dot(c.contactPoint - _dir * _halfExtent - LinkPoint(), _dir));
                _targetTravel = c.startGapM + gap0 + c.pushExtraM;
                table.position = _targetHome + _dir * c.startGapM;
                table.isKinematic = true;
            }
        }

        private void ResolveLink(ReachCondition c)
        {
            _linkBody = null;
            _linkCollider = null;
            if (c.link == "pelvis")
            {
                _linkBody = humanoid.pelvis;
                _linkCollider = humanoid.pelvis.GetComponent<Collider>();
                _leanDir = Vector3.ProjectOnPlane(_dir, Vector3.up).normalized;
                return;
            }
            _side = c.link.EndsWith("_l") ? 0 : 1;
            if (c.link.StartsWith("hand"))
            {
                _linkBody = humanoid.handColliders[_side].GetComponent<ArticulationBody>();
                _linkCollider = humanoid.handColliders[_side];
            }
            else
            {
                _linkBody = StandingReachV3.Forearm(humanoid, _side);
                _linkCollider = _linkBody.GetComponent<Collider>();
            }
        }

        // World position of the link's reference point: the centre of its collider.
        private Vector3 LinkPoint()
        {
            return _linkCollider != null ? _linkCollider.bounds.center : transform.position;
        }

        private float LinkError(Vector3 point)
        {
            return Vector3.Distance(LinkPoint(), point);
        }

        private void DriveToCommanded(float dt, ReachCondition c)
        {
            if (c.link == "pelvis")
            {
                DrivePelvis(dt, c);
                return;
            }
            humanoid.holdStill = true;
            Vector3 local = _torso.InverseTransformPoint(_commanded);
            ArmPoseV3 next;
            float residual;
            if (c.link.StartsWith("hand"))
            {
                next = HumanoidArmKinematicsV3.Solve(_side == 0 ? -1 : 1, local, _pose, out residual);
            }
            else
            {
                next = SolveForearmMid(_side == 0 ? -1 : 1, local, _pose, out residual);
            }
            _record.residualM = Mathf.Max(_record.residualM, residual);
            DrivePose(next, dt);
            _previous = _pose;
            _pose = next;
        }

        // Joint drive targets with the target velocity as feed-forward, so a link moving at v keeps v.
        private void DrivePose(ArmPoseV3 pose, float dt)
        {
            ArticulationBody upper = StandingReachV3.UpperArm(humanoid, _side);
            ArticulationBody forearm = StandingReachV3.Forearm(humanoid, _side);
            float inv = dt > 0f && feedForward ? 1f / dt : 0f;
            Write(upper, 0, StandingReachV3.PitchSign * pose.pitchRad, StandingReachV3.PitchSign * (pose.pitchRad - _pose.pitchRad) * inv);
            Write(upper, 2, StandingReachV3.AbductionSign * pose.abductionRad, StandingReachV3.AbductionSign * (pose.abductionRad - _pose.abductionRad) * inv);
            Write(upper, 1, pose.twistRad, (pose.twistRad - _pose.twistRad) * inv);
            Write(forearm, 0, StandingReachV3.ElbowSign * pose.elbowRad, StandingReachV3.ElbowSign * (pose.elbowRad - _pose.elbowRad) * inv);
        }

        private static float MaxFf = 3f;

        private static void Write(ArticulationBody body, int axis, float targetRad, float velocityRadPerS)
        {
            ArticulationDrive drive = axis == 0 ? body.xDrive : axis == 1 ? body.yDrive : body.zDrive;
            drive.target = targetRad * Mathf.Rad2Deg;
            drive.targetVelocity = Mathf.Clamp(velocityRadPerS, -MaxFf, MaxFf) * Mathf.Rad2Deg;
            drive.stiffness = Stiffness;
            drive.damping = Damping;
            drive.forceLimit = ForceLimitNm;
            if (axis == 0)
            {
                body.xDrive = drive;
            }
            else if (axis == 1)
            {
                body.yDrive = drive;
            }
            else
            {
                body.zDrive = drive;
            }
        }

        // Damped Gauss-Newton on the forearm's midpoint (three joints: pitch, abduction, elbow).
        private static ArmPoseV3 SolveForearmMid(int side, Vector3 target, ArmPoseV3 seed, out float residual)
        {
            float pitch = seed.pitchRad;
            float abduction = seed.abductionRad;
            float elbow = seed.elbowRad;
            Func<float, float, float, Vector3> mid = (p, a, e) =>
            {
                var pose = HumanoidArmKinematicsV3.Clamp(new ArmPoseV3(p, a, e));
                return HumanoidArmKinematicsV3.Elbow(side, pose) +
                       HumanoidArmKinematicsV3.ForearmDirection(pose) * (HumanoidArmKinematicsV3.ForearmM * 0.5f);
            };
            const float h = 1e-3f;
            for (int iteration = 0; iteration < 60; iteration++)
            {
                Vector3 error = target - mid(pitch, abduction, elbow);
                if (error.sqrMagnitude < 1e-8f)
                {
                    break;
                }
                Vector3 c0 = (mid(pitch + h, abduction, elbow) - mid(pitch - h, abduction, elbow)) / (2f * h);
                Vector3 c1 = (mid(pitch, abduction + h, elbow) - mid(pitch, abduction - h, elbow)) / (2f * h);
                Vector3 c2 = (mid(pitch, abduction, elbow + h) - mid(pitch, abduction, elbow - h)) / (2f * h);
                // Solve (J^T J + lambda I) dq = J^T error.
                float[,] m = new float[3, 3];
                Vector3[] cols = { c0, c1, c2 };
                float[] rhs = new float[3];
                for (int i = 0; i < 3; i++)
                {
                    for (int j = 0; j < 3; j++)
                    {
                        m[i, j] = Vector3.Dot(cols[i], cols[j]) + (i == j ? 1e-4f : 0f);
                    }
                    rhs[i] = Vector3.Dot(cols[i], error);
                }
                float[] dq = Solve3(m, rhs);
                pitch += Mathf.Clamp(dq[0], -0.2f, 0.2f);
                abduction += Mathf.Clamp(dq[1], -0.2f, 0.2f);
                elbow += Mathf.Clamp(dq[2], -0.2f, 0.2f);
                ArmPoseV3 clamped = HumanoidArmKinematicsV3.Clamp(new ArmPoseV3(pitch, abduction, elbow));
                pitch = clamped.pitchRad;
                abduction = clamped.abductionRad;
                elbow = clamped.elbowRad;
            }
            residual = (target - mid(pitch, abduction, elbow)).magnitude;
            return new ArmPoseV3(pitch, abduction, elbow);
        }

        private static float[] Solve3(float[,] a, float[] b)
        {
            float det =
                a[0, 0] * (a[1, 1] * a[2, 2] - a[1, 2] * a[2, 1]) -
                a[0, 1] * (a[1, 0] * a[2, 2] - a[1, 2] * a[2, 0]) +
                a[0, 2] * (a[1, 0] * a[2, 1] - a[1, 1] * a[2, 0]);
            if (Mathf.Abs(det) < 1e-12f)
            {
                return new float[3];
            }
            float[] x = new float[3];
            for (int k = 0; k < 3; k++)
            {
                float[,] t = (float[,])a.Clone();
                for (int r = 0; r < 3; r++)
                {
                    t[r, k] = b[r];
                }
                x[k] =
                    (t[0, 0] * (t[1, 1] * t[2, 2] - t[1, 2] * t[2, 1]) -
                     t[0, 1] * (t[1, 0] * t[2, 2] - t[1, 2] * t[2, 0]) +
                     t[0, 2] * (t[1, 0] * t[2, 1] - t[1, 1] * t[2, 0])) / det;
            }
            return x;
        }

        // The pelvis is brought to the surface by leaning the standing body (the stabiliser's reference
        // pitch ramps at v / h), or by walking when the condition says so. Position control is by the
        // measured pelvis position along the approach direction.
        private void DrivePelvis(float dt, ReachCondition c)
        {
            if (c.walk)
            {
                humanoid.holdStill = false;
                humanoid.commandedSpeedMps = _phase == Phase.Approach || _phase == Phase.Hold && c.pushExtraM > 0f
                    ? c.closingSpeedMps
                    : 0f;
                return;
            }
            humanoid.holdStill = true;
            if (c.moveTarget)
            {
                humanoid.leanRad = 0f;
                return;
            }
            humanoid.leanDirection = _leanDir;
            // Lean angle that moves the pelvis along the approach direction by the commanded distance
            // from the start point: delta = h * tan(lean).
            float h = humanoid.pelvis.transform.position.y;
            float travelled = Vector3.Dot(_commanded - _startPoint, _dir);
            _leanRad = Mathf.Atan2(travelled, h);
            humanoid.leanRad = _leanRad;
        }
    }
}
