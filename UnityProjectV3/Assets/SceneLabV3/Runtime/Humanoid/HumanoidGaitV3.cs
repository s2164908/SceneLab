// Torque-only walking controller for the physical humanoid (Stage 3.1 lane B).
//
// A Raibert/SIMBICON-style state machine on the joint torques of the legs: one leg is the stance
// leg (a stiff, straight column that vaults the body; its hip carries a bounded thrust torque), the
// other is the swing leg (hip and knee track a foot-placement trajectory). The foot is placed from
// the measured forward speed (a capture-point law). Nothing here adds a force to any body or writes
// a pose: every output is a joint drive target, a joint torque, or (in PhysHumanoidV3) the DEC-61
// pelvis stabiliser torque, so the linear-momentum audit stays a pure-torque audit.
//
// Sign convention (Unity ArticulationBody revolute joints about the local X axis, verified by the
// calibration spike): a positive hip or knee angle swings the shank backward, so hip flexion is
// negative, knee flexion is positive and ankle plantar-flexion is positive.

using System;
using UnityEngine;

namespace SceneLab.V3.Humanoid
{
    [Serializable]
    public sealed class GaitParamsV3
    {
        public float minStepS = 0.22f;
        public float maxStepS = 0.70f;
        public float swingTimeS = 0.22f;
        public float clearanceM = 0.07f;
        public float pressM = 0.012f;
        public float thighM = 0.37f;
        public float shinM = 0.35f;
        public float ankleHeightM = 0.075f;
        public float advanceExp = 1.0f;
        public float apexFraction = 1.0f;
        public float legLengthM = 0.80f;
        // Foot placement: x = v * T / 2 + footSpeedGainS * (v - vDesired), clamped.
        public float footSpeedGainS = 0.0f;
        public float footMinM = 0.0f;
        public float speedRampMps2 = 0.8f;
        // The commanded deceleration the humanoid is asked to track; its measured tracking is the
        // frozen a_cal (an instantaneous stop command from 1.4 m/s tips the body over).
        public float brakeRampMps2 = 1.5f;
        public float footMaxM = 0.45f;
        public float footMinPerSpeedS = 0f;
        // Hurdle jump (capability 3): a compression-and-push stance, a tucked flight over the hurdle
        // and a landing posture. Distances are along the route heading.
        // Hurdle stepping (the default way over a hurdle): the free foot is placed before the hurdle
        // or beyond it, never on it, and the swing foot lifts over it.
        public float hurdleStep = 1f;
        public float hurdleJump = 0f;
        public float hurdleMarginM = 0.12f;
        public float hurdleStrideM = 1.0f;
        public float hurdleLaunchZoneM = 0.45f;
        public float hurdleLiftExtraM = 0.12f;
        public float legReachM = 0.74f;
        public float toeAheadM = 0.185f;
        public float heelBackM = 0.095f;
        public float jumpTriggerAheadM = 1.1f;
        public float jumpMinAheadM = 0.15f;
        public float jumpPelvisAtTakeoffM = 0.2f;
        public float jumpFlightFootSpanM = 0.7f;
        public float jumpMarginS = 0.12f;
        public float jumpVyRefMps = 2.0f;
        public float jumpCompressS = 0.05f;
        public float jumpCompressDeg = 30f;
        public float jumpKneePushNm = 240f;
        public float jumpAnklePushNm = 160f;
        public float tuckHipDeg = 75f;
        public float tuckKneeDeg = 100f;
        public float tuckKp = 1500f;
        public float tuckKd = 60f;
        public float releaseBeyondM = 0.5f;
        public float landHipDeg = 25f;
        public float landKneeDeg = 12f;
        // Swing leg
        public float swingHipKp = 2000f;
        public float swingHipKd = 89.4f;
        public float swingKneeKp = 2000f;
        public float swingKneeKd = 89.4f;
        public float swingKneeFlexDeg = 65f;
        public float swingAnkleKp = 140f;
        // Touchdown on rising ground (S1, cap 6 bridge entrance): on a rising plane (a ramp up) the swing sole is
        // pitched to it; across a rising edge (a ramp's crest onto a deck) it lands level from just above the
        // highest point under the foot instead of pressing below it, so a toe never meets a surface from the side.
        // Level ground (within 1 mm) and ground that falls toward the toe keep the old landing exactly.
        public float landingSlopeDeadbandM = 0.001f;
        public float landingSlopeMaxDeg = 15f;
        // Ground under the landing foot that is not one plane (an edge, such as a ramp's crest onto a deck): the
        // sole lands this far above the highest point under it instead of pressing into it.
        public float landingPlanarToleranceM = 0.002f;
        public float landingEdgeMarginM = 0.01f;
        // Stepping down (S1, cap 6 bridge exit): when the planned landing is on lower ground than the stance ankle's,
        // the stance knee yields so the hip comes down far enough for the swing leg to reach it; without it the
        // straight stance column held the hip too high, the swing foot hovered at full extension over the exit
        // ramp and the body toppled on one foot. Not on level ground or rising ground (byte-identical there).
        public float stepDownDeadbandM = 0.001f;
        public float stepDownMaxDropM = 0.10f;
        // Lower ground than this under the landing is an edge (a cliff, a pit), not a step: no yield (B's review).
        public float stepDownMaxStepM = 0.15f;
        public float swingAnkleKd = 8f;
        // Stance leg
        public float stanceHipKd = 15f;
        public float stanceKneeKp = 700f;
        public float stanceKneeKd = 45f;
        public float stanceKneeDeg = 3f;
        // Running: extension torque on the stance knee while the body is rising and below speed.
        public float kneePushNm = 0f;
        public float kneePushSpeedBandMps = 1.0f;
        public float stanceAnkleKp = 0f;
        public float stanceAnkleKd = 6f;
        // Ankle push-off (stance): plantar-flexion torque proportional to the speed error.
        public float thrustGainNmPerMps = 150f;
        public float thrustMaxNm = 100f;
        public float brakeMaxNm = 60f;
        // Forward push on a flat foot is a dorsiflexor-direction torque (centre of pressure behind
        // the body), capped by the heel lever; the remainder is a hip torque the pelvis
        // stabiliser must carry.
        public float reactionCancel = 1.0f;
        // Running push-off: when the stance foot trails behind the hip, a plantar-flexion torque
        // (heel lifts, the foot pivots on its toe) drives the body forward and up.
        public float pushoffNm = 0f;
        public float pushoffAngleRad = 0.12f;
        public float ankleThrustMaxNm = 60f;
        public float ankleBrakeMaxNm = 60f;
        // Standing
        public float standAnkleKp = 420f;
        public float standAnkleKd = 36f;
        public float standHipKp = 500f;
        public float standHipKd = 40f;
        // Limits (preregistered joint torque limits)
        // DEC-61 pelvis stabiliser law (pitch and roll torque on the pelvis only).
        public float stabKpNmPerRad = 900f;
        public float stabKdNmSPerRad = 90f;
        // Hip strategy: the stance hip also keeps the pelvis upright (SIMBICON), so the DEC-61
        // stabiliser only trims what the legs cannot supply.
        public float pitchHipKp = 0f;
        public float pitchHipKd = 0f;
        public float pitchHipMaxNm = 80f;
        // Spike-only: when > 0 the stabiliser is clamped here instead of at its bound, to measure the
        // torque a gait demands (never used in episodes).
        public float stabMeasureBoundNm = 0f;
        public float standLegAngleRad = 0.1f;
        public float yawKp = 1000f;
        public float yawKd = 80f;
        public float yawLimitNm = 80f;
        // The hip's total torque (pitch axis + yaw axis, as a vector) stays within hipLimitNm: the pitch axis is capped at
        // sqrt(hipLimitNm^2 - yawLimitNm^2) when this is on (K0 preregistration: the limit is on the total torque at a joint).
        public bool hipNormCap = true;

        // ---- Stand balance after a stop (S1's design, docs/stage31/humanoid_stand_balance.md). DEFAULT ON (DEC-94,
        // provisional, 29 Oct: paired cap 6 seeds 301-308, off 1 control fall in 16 runs, on 0). Off = the earlier
        // stand (thighs held vertical in the world, ankles to angle 0, the stabiliser holding the trunk). On: the stand
        // is entered only when the capture point is over the feet, the ankles place the centre of pressure by JOINT
        // torque, the hips hold the TRUNK upright, and a step is taken when even that cannot hold. All joint torque,
        // inside the preregistered limits (CapTotal); the stabiliser stays on but is not relied on.
        public bool standBalance = true;
        // Signs of the joint forces (checked by HumanoidStandBalanceTests): ankle + = plantar flexion, hip + = ?
        public float standAnkleSign = 1f;
        public float standHipSign = 1f;
        public float standCpGain = 1.5f;               // k: the capture point converges at k * omega
        public float standCpMinM = -0.076f;            // centre of pressure limits from the ankle line (80 % of the sole)
        public float standCpMaxM = 0.148f;
        public float standFootCentreM = 0.045f;        // foot centre ahead of the ankle axis
        public float standGateLoM = -0.03f;            // capture point window to ENTER the stand, from the ankle midpoint
        public float standGateHiM = 0.10f;
        public float standGateSpeedMps = 0.15f;
        public float standFootFlatDeg = 5f;
        public float standGateGiveUpS = 3f;            // after this long quiet the old thigh test is accepted again
        public float standTrunkKp = 600f;              // total, N m / rad
        public float standTrunkKd = 90f;               // total, N m s / rad
        public float standTrunkSlewDegPerS = 10f;
        public float standKneeSlewDegPerS = 20f;
        public float standHipStrategyRadPerM = 6f;
        public float standHipStrategyMaxDeg = 25f;
        public float standAnkleDamping = 5f;
        public float standStepAfterS = 0.02f;
        public float swingYawKp = 200f;
        public float swingYawKd = 15f;
        // The swing hip's reaction is cancelled by the stance hip (SIMBICON), and the stance hip also carries the speed
        // controller's hip share (thrustMaxNm - ankleThrustMaxNm = 40 N m) and its damping, all inside the hip pitch cap
        // (247.4). A swing hip allowed the full cap leaves the stance hip nothing to cancel with: the stance demand
        // saturates, the damping loses its authority and the stop recoils (S2's R1; seed 929, the cap-5 cliff stop).
        // 200 leaves the cap's remainder for the stance hip; with it the 128 walking stops had no fall at 1.2 and
        // 1.4 m/s (artifacts/stage31-hum-stopfix1: base 1 fall in 64, sh200 0 in 64).
        public float swingHipLimitNm = 200f;
        public float speedIntegralGain = 40f;
        public float speedIntegralMaxNm = 25f;
        public float easeQuintic = 1f;
        // Joint torque limits of the whole humanoid, one set for every capability (K0 preregistration):
        // hip 260, knee 240, ankle 160 N m, i.e. 3.3 / 3.1 / 2.0 N m per kg of the 78.4 kg body, inside
        // the peak joint moments reported for adult running at 3 to 4 m/s (order 2 to 3 N m/kg; see
        // docs/stage31/humanoid_limits.md for the sources to be verified).
        public float hipLimitNm = 260f;
        public float kneeLimitNm = 240f;
        public float ankleLimitNm = 160f;
        public float armKp = 40f;
        public float armKd = 5f;
        public float armLimitNm = 45f;
        public float armSwingGain = 0.6f;

        // Running profile (commanded speed of 2 m/s or more): the best of the clamped random search
        // validated on 8 jittered seeds, artifacts/stage31-hum-spike-run8 and -run9 (z58: 3.40 m/s
        // steady, 0 falls, lateral <= 0.07 m, stabiliser clamped at 80 N m). The joint torque limits
        // are the body's, the same in every capability, and are not touched here.
        public void ApplyRunProfile()
        {
            footMaxM = 0.76f;
            swingTimeS = 0.14f;
            minStepS = 0.14f;
            apexFraction = 1.114f;
            kneePushNm = 2.607f;
            stanceKneeKp = 1219.117f;
            stanceKneeDeg = 6.14f;
            thrustMaxNm = 345.194f;
            ankleThrustMaxNm = 150.0f;
            speedRampMps2 = 2.327f;
            swingHipKp = 3346.613f;
            clearanceM = 0.114f;
            footSpeedGainS = 0.157f;
            thrustGainNmPerMps = 349.203f;
            speedIntegralGain = 69.081f;
            speedIntegralMaxNm = 57.055f;
            pushoffNm = 106.505f;
            swingHipKd = 107.4f;
        }
    }

    public sealed class HumanoidGaitV3
    {
        public GaitParamsV3 p = new GaitParamsV3();

        public ArticulationBody pelvis;
        public ArticulationBody[] hip = new ArticulationBody[2];
        public ArticulationBody[] knee = new ArticulationBody[2];
        public ArticulationBody[] ankle = new ArticulationBody[2];
        public ArticulationBody[] shoulder = new ArticulationBody[2];
        public ArticulationBody[] elbow = new ArticulationBody[2];
        public ArticulationBody[] hand = new ArticulationBody[2];
        public Collider[] foot = new Collider[2];
        public int groundMask = ~0;
        // Capability 4: the manipulation controller (lane C) drives the arms; the gait leaves them.
        public bool armsControlledExternally;

        // Observable state
        public int stance;
        public float stateTime;
        public bool walking;
        public bool standing = true;
        public float forwardSpeed;
        public float pelvisPitchRad;
        public float headingErrorRad;
        public float yawTorqueNm;
        public float footTargetM;
        public float thrustNm;
        public readonly bool[] footContact = new bool[2];
        // Whole-body centre of mass and its velocity, set by the owner each step (stand balance).
        public Vector3 comWorld;
        public Vector3 comVelocity;
        public float totalMassKg = 78.4f;
        public bool comValid;
        // Stand balance diagnostics (reported in the audit).
        public float standCapturePointM;
        public float standCopWantedM;
        public float standTrunkRefRad;
        // Forward trunk lean the stand holds, commanded from outside (the standing reach, cap 4): rad, + = forward.
        // Added to the stand's trunk reference and so slewed at standTrunkSlewDegPerS; limited to +-StandLeanMaxDeg.
        // 0 (the default) is a strict no-op: the stand's outputs are bit-identical to the stand without this input.
        public float standLeanRad;
        public int standStepRequests;
        public int standGateRefusals;
        public readonly float[] footHeightM = new float[2];
        public readonly float[] groundYM = new float[2];
        public int stepsTaken;
        public float lastTouchdownAt = -1f;
        public readonly float[] hipTorqueNm = new float[2];
        // What the same joint would have been commanded BEFORE the total clamp (NaN = no clamp acted this step):
        // the drive's estimate within its full limit plus the unclamped joint force, i.e. the old behaviour.
        public readonly float[] hipPreClampNm = { float.NaN, float.NaN };
        public readonly float[] kneePreClampNm = { float.NaN, float.NaN };
        public readonly float[] anklePreClampNm = { float.NaN, float.NaN };
        public readonly float[] kneeTorqueNm = new float[2];
        public readonly float[] ankleTorqueNm = new float[2];

        private Vector3 _heading = Vector3.forward;
        private float _swingStartPhi;
        private float _rampedSpeed;
        private bool _stepPlanned;
        private float _speedIntegral;
        private float _quietTime;
        private float _standTime;
        private float _swingStartX;
        // Hurdle jump state: 0 idle, 1 jump stance, 2 flight, 3 landing, 4 done.
        public Transform hurdle;
        public float hurdleDepthM;
        public float hurdleHeightM;
        public int jumpState;
        public float jumpScale;
        public float takeoffAt = -1f;
        public float landedAt = -1f;
        public float takeoffSpeed;
        private float _jumpStateTime;
        private bool _landWorldSet;
        private bool _walkedFast;
        private bool _standFromWalk;
        private float _standRefOffsetM = float.NaN;
        private float _landWorldX;
        public bool hurdleSwingStarted;
        private float _clock;

        public void SetHeading(Vector3 heading)
        {
            Vector3 flat = Vector3.ProjectOnPlane(heading, Vector3.up);
            _heading = flat.sqrMagnitude > 1e-6f ? flat.normalized : Vector3.forward;
        }

        public Vector3 Heading
        {
            get { return _heading; }
        }

        public void Step(float dt, float desiredSpeed)
        {
            for (int leg = 0; leg < 2; leg++)
            {
                hipPreClampNm[leg] = float.NaN;
                kneePreClampNm[leg] = float.NaN;
                anklePreClampNm[leg] = float.NaN;
            }
            _clock += dt;
            Vector3 vel = Vector3.ProjectOnPlane(pelvis.linearVelocity, Vector3.up);
            forwardSpeed = Vector3.Dot(vel, _heading);
            Vector3 up = pelvis.transform.up;
            float pitch = Mathf.Atan2(Vector3.Dot(up, _heading), up.y);
            pelvisPitchRad = pitch;
            Vector3 flatForward = Vector3.ProjectOnPlane(pelvis.transform.forward, Vector3.up);
            headingErrorRad = flatForward.sqrMagnitude > 1e-4f
                ? Mathf.Deg2Rad * Vector3.SignedAngle(flatForward, _heading, Vector3.up)
                : 0f;
            SenseFeet();
            if (jumpState == 1 && stateTime > 0.03f && !footContact[0] && !footContact[1])
            {
                jumpState = 2;
                _jumpStateTime = 0f;
                takeoffAt = _clock;
                takeoffSpeed = forwardSpeed;
            }

            bool wantWalk = desiredSpeed > 0.05f || forwardSpeed > 0.25f;
            if (!wantWalk && standing)
            {
                _standTime += dt;
                if (!(p.standBalance && comValid && StandBalance(dt, pitch)))
                {
                    if (p.standBalance && comValid)
                    {
                        return;
                    }
                    Stand(pitch);
                    return;
                }
                // The capture point is outside the sole for long enough: one recovery step (walk at zero command).
                standStepRequests++;
                standing = false;
                walking = true;
                _quietTime = 0f;
                _rampedSpeed = Mathf.Max(0f, forwardSpeed);
                stance = 0;
                stateTime = 0f;
                _swingStartPhi = StanceAngle(1 - stance, pitch);
                _swingStartX = Vector3.Dot(
                    ankle[1 - stance].transform.position - hip[1 - stance].transform.position,
                    _heading);
                Walk(dt, desiredSpeed, pitch);
                return;
            }
            if (standing)
            {
                standing = false;
                walking = true;
                _rampedSpeed = Mathf.Max(0f, forwardSpeed);
                stance = 0;
                stateTime = 0f;
                _swingStartPhi = StanceAngle(1 - stance, pitch);
                _swingStartX = Vector3.Dot(
                    ankle[1 - stance].transform.position - hip[1 - stance].transform.position,
                    _heading);
            }
            else if (!wantWalk && forwardSpeed < 0.15f)
            {
                // Settle into the stand only once both legs are under the body: otherwise the
                // stand's stiff hip targets would snap them together and tip the body.
                _quietTime += dt;
                float legA = Mathf.Max(
                    Mathf.Abs(StanceAngle(0, pitch)),
                    Mathf.Abs(StanceAngle(1, pitch)));
                bool together = legA < p.standLegAngleRad ||
                                (_quietTime > 1.5f && legA < 3f * p.standLegAngleRad);
                if (p.standBalance && comValid)
                {
                    bool gate = StandGate();
                    together = gate || (_quietTime > p.standGateGiveUpS && legA < 3f * p.standLegAngleRad);
                    if (footContact[0] && footContact[1] && !together)
                    {
                        standGateRefusals++;
                    }
                }
                if (footContact[0] && footContact[1] && together)
                {
                    standing = true;
                    walking = false;
                    _standFromWalk = _walkedFast;
                    _walkedFast = false;
                    _standTime = 0f;
                    if (p.standBalance && comValid)
                    {
                        BeginStandBalance(pitch);
                        StandBalance(dt, pitch);
                    }
                    else
                    {
                        Stand(pitch);
                    }
                    return;
                }
            }
            else
            {
                _quietTime = 0f;
            }
            if (jumpState == 2 || jumpState == 3)
            {
                Flight(dt, pitch);
                return;
            }
            Walk(dt, desiredSpeed, pitch);
        }

        // Distance along the heading from a point to the hurdle's front face (negative once past it).
        private float HurdleFrontAhead(Vector3 point)
        {
            Vector3 toHurdle = hurdle.position - point;
            return Vector3.Dot(toHurdle, _heading) - hurdleDepthM * 0.5f;
        }

        private void PlanJump()
        {
            if (hurdle == null || jumpState != 0 || p.hurdleJump <= 0f)
            {
                return;
            }
            float front = HurdleFrontAhead(ankle[stance].transform.position);
            float dTakeoff = front - p.jumpPelvisAtTakeoffM;
            if (dTakeoff > p.jumpTriggerAheadM || dTakeoff < p.jumpMinAheadM)
            {
                return;
            }
            float v = Mathf.Max(forwardSpeed, 1f);
            float flightNeeded = (dTakeoff + p.jumpFlightFootSpanM + hurdleDepthM) / v + p.jumpMarginS;
            jumpScale = Mathf.Clamp(0.5f * 9.81f * flightNeeded / p.jumpVyRefMps, 0.4f, 1.3f);
            jumpState = 1;
            _jumpStateTime = 0f;
        }

        // Tucked flight over the hurdle, then a landing posture; ends at the first touchdown.
        private void Flight(float dt, float pitch)
        {
            _jumpStateTime += dt;
            bool anyContact = footContact[0] || footContact[1];
            float pelvisPast = -HurdleFrontAhead(pelvis.transform.position) - hurdleDepthM;
            if (jumpState == 2 && pelvisPast > p.releaseBeyondM)
            {
                jumpState = 3;
            }
            if (jumpState == 3 && anyContact && _jumpStateTime > 0.12f)
            {
                landedAt = _clock;
                jumpState = 4;
                stance = footContact[0] ? 0 : 1;
                stateTime = 0f;
                _stepPlanned = false;
                _swingStartX = Vector3.Dot(
                    ankle[1 - stance].transform.position - hip[1 - stance].transform.position,
                    _heading);
                return;
            }
            float hipFlex = (jumpState == 2 ? p.tuckHipDeg : p.landHipDeg) * Mathf.Deg2Rad;
            float kneeFlex = (jumpState == 2 ? p.tuckKneeDeg : p.landKneeDeg) * Mathf.Deg2Rad;
            for (int leg = 0; leg < 2; leg++)
            {
                Drive(hip[leg], -hipFlex - pitch, p.tuckKp, p.tuckKd, HipPitchLimit, ref hipTorqueNm[leg]);
                HipForce(leg, 0f, 0f);
                Drive(knee[leg], kneeFlex, p.tuckKp, p.tuckKd, p.kneeLimitNm, ref kneeTorqueNm[leg]);
                knee[leg].jointForce = new ArticulationReducedSpace(0f);
                Drive(
                    ankle[leg],
                    hipFlex - kneeFlex,
                    p.swingAnkleKp,
                    p.swingAnkleKd,
                    p.ankleLimitNm,
                    ref ankleTorqueNm[leg]);
                ankle[leg].jointForce = new ArticulationReducedSpace(0f);
            }
            Arms(pitch);
        }


        // World angle of a leg's thigh, positive when the foot is ahead of the hip.
        private float StanceAngle(int leg, float pitch)
        {
            return -(pitch + hip[leg].jointPosition[0]);
        }

        private void SenseFeet()
        {
            for (int leg = 0; leg < 2; leg++)
            {
                // Lowest corner of the foot's box in world space, from the published transform.
                Vector3 lowest = LowestPoint(foot[leg]);
                Vector3 origin = new Vector3(lowest.x, lowest.y + 0.4f, lowest.z);
                if (Physics.Raycast(
                        origin,
                        Vector3.down,
                        out RaycastHit hit,
                        1.2f,
                        groundMask,
                        QueryTriggerInteraction.Ignore))
                {
                    footHeightM[leg] = lowest.y - hit.point.y;
                    groundYM[leg] = hit.point.y;
                }
                else
                {
                    footHeightM[leg] = 5f;
                }
                footContact[leg] = footHeightM[leg] < 0.02f;
            }
        }

        // Smallest height of a foot sole above the given hurdle top among the feet whose box overlaps
        // the hurdle's footprint along the heading (+infinity when no foot is over it), and whether
        // both feet are on the far side of it.
        public float HurdleOverlapClearance(float top, out bool bothBeyond)
        {
            float front = Vector3.Dot(hurdle.position, _heading) - hurdleDepthM * 0.5f;
            float back = front + hurdleDepthM;
            float best = float.PositiveInfinity;
            bothBeyond = true;
            for (int leg = 0; leg < 2; leg++)
            {
                var box = (BoxCollider)foot[leg];
                Transform t = box.transform;
                float minX = float.PositiveInfinity;
                float maxX = float.NegativeInfinity;
                float minY = float.PositiveInfinity;
                for (int corner = 0; corner < 8; corner++)
                {
                    Vector3 local = box.center + Vector3.Scale(
                        box.size * 0.5f,
                        new Vector3(
                            (corner & 1) == 0 ? -1f : 1f,
                            (corner & 2) == 0 ? -1f : 1f,
                            (corner & 4) == 0 ? -1f : 1f));
                    Vector3 world = t.TransformPoint(local);
                    float x = Vector3.Dot(world, _heading);
                    minX = Mathf.Min(minX, x);
                    maxX = Mathf.Max(maxX, x);
                    minY = Mathf.Min(minY, world.y);
                }
                if (maxX > front && minX < back)
                {
                    best = Mathf.Min(best, minY - top);
                }
                if (minX <= back)
                {
                    bothBeyond = false;
                }
            }
            return best;
        }

        // The lowest world-space point of the two foot boxes.
        public float LowestFootY()
        {
            return Mathf.Min(LowestPoint(foot[0]).y, LowestPoint(foot[1]).y);
        }

        // How far the leading toe is ahead of a reference point, along the route heading.
        public float LeadingToeAhead(Vector3 reference)
        {
            float best = float.NegativeInfinity;
            for (int leg = 0; leg < 2; leg++)
            {
                var box = (BoxCollider)foot[leg];
                Transform t = box.transform;
                for (int corner = 0; corner < 8; corner++)
                {
                    Vector3 local = box.center + Vector3.Scale(
                        box.size * 0.5f,
                        new Vector3(
                            (corner & 1) == 0 ? -1f : 1f,
                            (corner & 2) == 0 ? -1f : 1f,
                            (corner & 4) == 0 ? -1f : 1f));
                    best = Mathf.Max(best, Vector3.Dot(t.TransformPoint(local) - reference, _heading));
                }
            }
            return best;
        }

        private static Vector3 LowestPoint(Collider collider)
        {
            var box = (BoxCollider)collider;
            Transform t = box.transform;
            Vector3 best = Vector3.zero;
            float bestY = float.PositiveInfinity;
            for (int corner = 0; corner < 8; corner++)
            {
                Vector3 local = box.center + Vector3.Scale(
                    box.size * 0.5f,
                    new Vector3(
                        (corner & 1) == 0 ? -1f : 1f,
                        (corner & 2) == 0 ? -1f : 1f,
                        (corner & 4) == 0 ? -1f : 1f));
                Vector3 world = t.TransformPoint(local);
                if (world.y < bestY)
                {
                    bestY = world.y;
                    best = world;
                }
            }
            return best;
        }

        // The stance hip's step-down drop this tick (m; 0 except when stepping down to lower ground).
        public float stepDownDropM;

        private void Walk(float dt, float desiredSpeed, float pitch)
        {
            stepDownDropM = 0f;
            stateTime += dt;
            int swing = 1 - stance;
            bool touched = footContact[swing] && stateTime >= p.minStepS && jumpState != 1;
            if (touched || stateTime >= (jumpState == 1 ? 0.6f : p.maxStepS))
            {
                stance = swing;
                swing = 1 - stance;
                stateTime = 0f;
                stepsTaken++;
                lastTouchdownAt = _clock;
                _swingStartPhi = StanceAngle(swing, pitch);
                _swingStartX = Vector3.Dot(
                    ankle[swing].transform.position - hip[swing].transform.position,
                    _heading);
                _stepPlanned = false;
                PlanJump();
            }

            // The speed command is slew-limited upward so the push-off does not fight a large
            // step in the setpoint (a downward change is honoured at once: braking).
            _rampedSpeed = desiredSpeed < _rampedSpeed
                ? Mathf.Max(desiredSpeed, _rampedSpeed - p.brakeRampMps2 * dt)
                : Mathf.Min(desiredSpeed, _rampedSpeed + p.speedRampMps2 * dt);
            desiredSpeed = _rampedSpeed;
            float v = forwardSpeed;

            // Foot placement from the orbital energy of the vault (a linear-inverted-pendulum
            // step): the next foot goes ahead of the pelvis by the distance that would take the
            // apex speed from v to apexFraction * the command. Planned once per step, at lift-off.
            if (!_stepPlanned)
            {
                float va = p.apexFraction * desiredSpeed;
                float mag = Mathf.Sqrt(Mathf.Max(0f, v * v - va * va) * p.legLengthM / 9.81f);
                // Signed: a body drifting backward gets its foot behind it.
                float x = (v >= 0f ? mag : -mag) + p.footSpeedGainS * (v - desiredSpeed);
                float xMin = desiredSpeed > 0.05f && v > 0f ? p.footMinM : -p.footMaxM;
                // Running: a minimum stride proportional to speed (without it the energy law keeps
                // stepping under the body whenever the body is below its target, and the cadence caps the speed).
                if (v > 0.5f)
                {
                    x = Mathf.Max(x, p.footMinPerSpeedS * v);
                }
                x = Mathf.Clamp(x, xMin, p.footMaxM);
                footTargetM = x;
                _landWorldSet = false;
                if (hurdle != null && p.hurdleStep > 0f && jumpState == 0)
                {
                    float front = Vector3.Dot(hurdle.position, _heading) - hurdleDepthM * 0.5f;
                    float back = front + hurdleDepthM;
                    float lo = front - (p.toeAheadM + p.hurdleMarginM);
                    float hi = back + (p.heelBackM + p.hurdleMarginM);
                    float stanceX = Vector3.Dot(ankle[stance].transform.position, _heading);
                    float startAnkleX = Vector3.Dot(ankle[swing].transform.position, _heading);
                    float landX = float.NaN;
                    if (stanceX < hi - 0.05f && stanceX > lo - 1.5f)
                    {
                        if (stanceX >= lo - p.hurdleLaunchZoneM)
                        {
                            // The stance foot is the launch foot: the free foot goes over to land beyond.
                            landX = hi;
                        }
                        else
                        {
                            // Approach: equalise the remaining strides so a foot lands in the launch zone.
                            float distance = lo - stanceX;
                            float strides = Mathf.Max(1f, Mathf.Round(distance / p.hurdleStrideM));
                            landX = stanceX + distance / strides;
                        }
                        _landWorldX = landX;
                        _landWorldSet = true;
                    }
                    if (!_landWorldSet)
                    {
                        float hipX = Vector3.Dot(hip[swing].transform.position, _heading);
                        landX = hipX + Mathf.Max(v, 1f) * p.swingTimeS + footTargetM;
                    }
                    if (!hurdleSwingStarted && startAnkleX < front && landX > back)
                    {
                        // The swing that goes over the hurdle: this is the take-off.
                        hurdleSwingStarted = true;
                        takeoffAt = _clock;
                        takeoffSpeed = forwardSpeed;
                    }
                }
                _stepPlanned = true;
            }
            // At a zero command the foot is re-aimed every step of the swing so its centre lands under the LIVE
            // capture point (the stand's own reference, standFootCentreM), instead of where the lift-off plan put it:
            // the stance leg keeps braking during the swing, the plan then lands the foot beyond the capture point and
            // the body is behind its feet when the stand takes over (S1, docs/stage31/cap5_stop_recoil.md). No effect
            // at a walking command, over a hurdle, or in a jump.
            // Only while braking to a stop: after the body has walked (not when it starts from rest, where the first
            // steps would otherwise change every later step of the walk).
            if (forwardSpeed > 0.3f)
            {
                _walkedFast = true;
            }
            if (desiredSpeed < 0.05f && _walkedFast && comValid && jumpState == 0 && !_landWorldSet)
            {
                float hipX = Vector3.Dot(hip[swing].transform.position, _heading);
                footTargetM = Mathf.Clamp(CapturePointX() - p.standFootCentreM - hipX, -p.footMaxM, p.footMaxM);
            }
            float u = Mathf.Clamp01(stateTime / p.swingTimeS);
            float smooth = u * u * (3f - 2f * u);
            float quintic = u * u * u * (10f - 15f * u + 6f * u * u);
            float ease = Mathf.Lerp(smooth, quintic, p.easeQuintic);
            float targetRel = footTargetM;
            if (_landWorldSet)
            {
                float hipNow = Vector3.Dot(hip[swing].transform.position, _heading);
                targetRel = Mathf.Clamp(_landWorldX - hipNow, -0.1f, p.legReachM);
            }
            float ax = Mathf.Lerp(_swingStartX, targetRel, Mathf.Pow(ease, p.advanceExp));
            float hipY = hip[swing].transform.position.y;
            // Ground under the planned landing (heel, ankle and toe) and the highest ground the
            // foot sweeps over on the way: a step up or down on the route, such as a bridge deck,
            // is cleared. No hit (e.g. beyond an edge) keeps the current level.
            float startGround = groundYM[swing];
            float targetGround = startGround;
            float pathMax = startGround;
            Vector3 hipWorld = hip[swing].transform.position;
            float probeFrom = Mathf.Min(_swingStartX, targetRel) - 0.1f;
            float probeTo = Mathf.Max(_swingStartX, targetRel) + 0.22f;
            for (float along = probeFrom; along <= probeTo + 1e-3f; along += 0.07f)
            {
                Vector3 probe = hipWorld + _heading * along;
                if (Physics.Raycast(
                        new Vector3(probe.x, hipY + 0.2f, probe.z),
                        Vector3.down,
                        out RaycastHit probeHit,
                        2.5f,
                        groundMask,
                        QueryTriggerInteraction.Ignore))
                {
                    pathMax = Mathf.Max(pathMax, probeHit.point.y);
                    if (along >= targetRel - 0.1f && along <= targetRel + 0.22f)
                    {
                        targetGround = Mathf.Max(targetGround == startGround ? float.NegativeInfinity : targetGround, probeHit.point.y);
                    }
                }
            }
            if (float.IsNegativeInfinity(targetGround))
            {
                targetGround = startGround;
            }
            float landingPress = p.pressM;
            landingSlopeRad = 0f;
            if (hurdle == null && jumpState == 0 &&
                LandingFrame(hipWorld, hipY, targetRel, out float slope, out float soleAtAnkle, out bool planar))
            {
                landingSlopeRad = slope;
                targetGround = soleAtAnkle;
                landingPress = planar ? p.pressM : -p.landingEdgeMarginM;
            }
            // How far the stance hip must come down for the swing leg (at the IK's full length) to reach a
            // planned landing ahead of the stance ankle on lower ground, eased in over the swing like the landing.
            stepDownDropM = 0f;
            if (hurdle == null && jumpState == 0 && GroundAt(ankle[stance].transform.position, hipY, out float stanceGround))
            {
                stepDownDropM = HumanoidTerrainV3.StepDownDrop(
                    Vector3.Dot(hipWorld + _heading * targetRel - ankle[stance].transform.position, _heading),
                    stanceGround,
                    targetGround,
                    p.stepDownDeadbandM,
                    targetRel,
                    hipY - targetGround - (p.ankleHeightM - landingPress),
                    p.thighM + p.shinM - 0.002f,
                    p.stepDownMaxDropM,
                    p.stepDownMaxStepM) * ease;
            }
            float stepUp = Mathf.Max(0f, pathMax - startGround);
            float groundY = Mathf.Lerp(startGround, targetGround, ease);
            float aboveAnkle = p.ankleHeightM + (p.clearanceM + (stepUp > 0.02f ? stepUp + 0.03f + (hurdle != null ? p.hurdleLiftExtraM : 0f) : 0f)) * Mathf.Sin(Mathf.PI * u);
            if (u >= 1f)
            {
                aboveAnkle = p.ankleHeightM - landingPress;
            }
            float ay = Mathf.Max(0.2f, hipY - groundY - aboveAnkle);
            SwingIk(ax, ay, out float hipAngle, out float kneeFlex);
            float hipTarget = -hipAngle - pitch;
            if (jumpState == 1)
            {
                // Jump stance: the free leg tucks at once.
                hipTarget = -p.tuckHipDeg * Mathf.Deg2Rad - pitch;
                kneeFlex = p.tuckKneeDeg * Mathf.Deg2Rad;
            }

            // Heading hold: the planted foot gives the pelvis a yaw reaction through the stance hip's
            // yaw joint; the swing hip points the next foot along the route.
            float yawErr = headingErrorRad;
            float stanceYawTau = Mathf.Clamp(
                -(p.yawKp * yawErr - p.yawKd * pelvis.angularVelocity.y),
                -p.yawLimitNm,
                p.yawLimitNm);
            yawTorqueNm = stanceYawTau;
            float swingYawTau = 0f;
            DriveYaw(hip[swing], Mathf.Clamp(yawErr, -0.3f, 0.3f), p.swingYawKp, p.swingYawKd, p.yawLimitNm);
            DriveYaw(hip[stance], 0f, 0f, p.yawKd, p.yawLimitNm);

            // ---- swing leg
            Drive(hip[swing], hipTarget, p.swingHipKp, p.swingHipKd, Mathf.Min(p.swingHipLimitNm, HipPitchLimit), ref hipTorqueNm[swing]);
            HipForce(swing, 0f, swingYawTau);
            Drive(knee[swing], kneeFlex, p.swingKneeKp, p.swingKneeKd, p.kneeLimitNm, ref kneeTorqueNm[swing]);
            knee[swing].jointForce = new ArticulationReducedSpace(0f);
            // Level sole, then tilted to the ground under the planned landing as the swing ends. A positive
            // ankle angle lowers the toe, so a rise ahead (toe higher than heel) is a negative offset.
            float footFlat = -(pitch + hipTarget + kneeFlex);
            // (Not over a hurdle: capability 3's take-off and landing keep their own foot law.)
            footFlat -= landingSlopeRad * ease;
            Drive(ankle[swing], footFlat, p.swingAnkleKp, p.swingAnkleKd, p.ankleLimitNm, ref ankleTorqueNm[swing]);
            ankle[swing].jointForce = new ArticulationReducedSpace(0f);

            // ---- stance leg: a straight column that vaults the body. The hip is free (damped)
            // apart from carrying the swing hip's reaction (SIMBICON), so the pelvis is not spun
            // by the swinging leg; the speed error is closed by an ankle torque (a flat foot
            // pushes the body forward with a dorsiflexor-direction torque, the centre of pressure
            // moving behind the body), and the remainder by a hip torque.
            if (desiredSpeed < 0.05f)
            {
                _speedIntegral = 0f;
            }
            _speedIntegral = Mathf.Clamp(
                _speedIntegral + p.speedIntegralGain * (desiredSpeed - v) * dt,
                -p.speedIntegralMaxNm,
                p.speedIntegralMaxNm);
            float thrust = Mathf.Clamp(
                (desiredSpeed - v) * p.thrustGainNmPerMps + _speedIntegral,
                -p.brakeMaxNm,
                p.thrustMaxNm);
            float ramp = Mathf.Clamp01(stateTime / 0.05f);
            thrustNm = thrust * ramp;
            float ankleTau = thrustNm >= 0f
                ? -Mathf.Min(thrustNm, p.ankleThrustMaxNm)
                : Mathf.Min(-thrustNm, p.ankleBrakeMaxNm);
            float hipTau = thrustNm >= 0f
                ? Mathf.Max(0f, thrustNm - p.ankleThrustMaxNm)
                : -Mathf.Max(0f, -thrustNm - p.ankleBrakeMaxNm);
            if (p.pushoffNm > 0f && thrustNm > 5f && StanceAngle(stance, pitch) < -p.pushoffAngleRad)
            {
                ankleTau = Mathf.Min(p.ankleLimitNm, p.pushoffNm);
            }
            Drive(hip[stance], 0f, 0f, p.stanceHipKd, HipPitchLimit, ref hipTorqueNm[stance]);
            float cancel = -p.reactionCancel * hipTorqueNm[swing];
            Vector3 rightAxis = Vector3.Cross(Vector3.up, _heading);
            float pitchRate = Vector3.Dot(pelvis.angularVelocity, rightAxis);
            float pitchFeedback = Mathf.Clamp(
                p.pitchHipKp * pitch + p.pitchHipKd * pitchRate,
                -p.pitchHipMaxNm,
                p.pitchHipMaxNm);
            // The raw demand (before the clamp) is what the pre-clamp column reports.
            float stanceHipRaw = hipTau + cancel + pitchFeedback;
            float stanceHipTau = Mathf.Clamp(stanceHipRaw, -HipPitchLimit, HipPitchLimit);
            HipForce(stance, stanceHipTau, stanceYawTau);
            hipTorqueNm[stance] = CapTotal(hip[stance], 0, hipTorqueNm[stance], stanceHipRaw, HipPitchLimit, out hipPreClampNm[stance]);
            if (hip[stance].dofCount >= 2)
            {
                // Yaw axis: the drive and the yaw joint force add, within the yaw limit.
                CapTotal(hip[stance], 1, 0f, stanceYawTau, p.yawLimitNm, out float yawBefore);
            }
            bool jumpPush = jumpState == 1 && stateTime >= p.jumpCompressS;
            float stanceKneeTarget = jumpState == 1 && !jumpPush
                ? p.jumpCompressDeg * Mathf.Deg2Rad
                : p.stanceKneeDeg * Mathf.Deg2Rad;
            if (stepDownDropM > 0f)
            {
                // Shorten the stance leg so the hip sits stepDownDropM lower over the same stance ankle.
                Vector3 leg = ankle[stance].transform.position - hip[stance].transform.position;
                float legAhead = Vector3.Dot(leg, _heading);
                float legDown = -leg.y - stepDownDropM;
                stanceKneeTarget = Mathf.Max(
                    stanceKneeTarget,
                    HumanoidTerrainV3.KneeFlexForLength(p.thighM, p.shinM, Mathf.Sqrt(legAhead * legAhead + legDown * legDown)));
            }
            Drive(
                knee[stance],
                stanceKneeTarget,
                p.stanceKneeKp,
                p.stanceKneeKd,
                p.kneeLimitNm,
                ref kneeTorqueNm[stance]);
            float push = 0f;
            if (jumpPush)
            {
                push = p.jumpKneePushNm * jumpScale;
            }
            else if (p.kneePushNm > 0f && pelvis.linearVelocity.y > 0f)
            {
                push = p.kneePushNm * Mathf.Clamp01((desiredSpeed - v) / p.kneePushSpeedBandMps);
            }
            float pushRaw = push;
            push = Mathf.Clamp(push, -p.kneeLimitNm, p.kneeLimitNm);
            knee[stance].jointForce = new ArticulationReducedSpace(-push);
            kneeTorqueNm[stance] = CapTotal(knee[stance], 0, kneeTorqueNm[stance], -pushRaw, p.kneeLimitNm, out kneePreClampNm[stance]);
            Drive(ankle[stance], 0f, p.stanceAnkleKp, p.stanceAnkleKd, p.ankleLimitNm, ref ankleTorqueNm[stance]);
            if (jumpPush)
            {
                ankleTau = p.jumpAnklePushNm * jumpScale;
            }
            float ankleTauRaw = ankleTau;
            ankleTau = Mathf.Clamp(ankleTau, -p.ankleLimitNm, p.ankleLimitNm);
            ankle[stance].jointForce = new ArticulationReducedSpace(ankleTau);
            ankleTorqueNm[stance] = CapTotal(ankle[stance], 0, ankleTorqueNm[stance], ankleTauRaw, p.ankleLimitNm, out anklePreClampNm[stance]);

            Arms(pitch);
        }

        private static void DriveWrist(ArticulationBody body)
        {
            if (body == null)
            {
                return;
            }
            ArticulationDrive d = body.xDrive;
            d.target = 0f;
            d.targetVelocity = 0f;
            d.stiffness = 20f * DriveUnit;
            d.damping = 3f * DriveUnit;
            d.forceLimit = 20f;
            body.xDrive = d;
        }

        // Holds the shoulder's axial rotation at zero (the arm swings like a pendulum, not a rotor).
        private void DriveAxial(ArticulationBody body)
        {
            if (body.dofCount < 3)
            {
                return;
            }
            ArticulationDrive d = body.yDrive;
            d.target = 0f;
            d.targetVelocity = 0f;
            d.stiffness = 40f * DriveUnit;
            d.damping = 5f * DriveUnit;
            d.forceLimit = 45f;
            body.yDrive = d;
        }

        // The hip is a two-DOF joint (pitch, yaw): joint force and yaw drive helpers.
        private void HipForce(int leg, float pitchTau, float yawTau)
        {
            ArticulationBody body = hip[leg];
            switch (body.dofCount)
            {
                case 1:
                    body.jointForce = new ArticulationReducedSpace(pitchTau);
                    break;
                case 2:
                    body.jointForce = new ArticulationReducedSpace(pitchTau, yawTau);
                    break;
                default:
                    body.jointForce = new ArticulationReducedSpace(pitchTau, yawTau, 0f);
                    break;
            }
        }

        private static void DriveYaw(ArticulationBody body, float targetRad, float kp, float kd, float limitNm)
        {
            if (body.dofCount < 2)
            {
                return;
            }
            ArticulationDrive d = body.yDrive;
            d.target = targetRad * Mathf.Rad2Deg;
            d.targetVelocity = 0f;
            d.stiffness = kp * DriveUnit;
            d.damping = kd * DriveUnit;
            d.forceLimit = limitNm;
            body.yDrive = d;
        }

        // The landing sole under uneven ground: five rays from heel to toe under the foot whose ankle lands
        // targetRel ahead of the swing hip. slope (rad, positive = toe higher) is the heel-to-toe pitch;
        // soleAtAnkle is the sole's height at the ankle with the sole at that pitch and no probed point above it;
        // planar is whether every point lies on that line (a ramp). Across an edge the sole stays level over the
        // highest point. False when a ray misses or the ground is level within the deadband: the old level landing
        // then applies unchanged.
        public float landingSlopeRad;

        private bool LandingFrame(
            Vector3 hipWorld,
            float hipY,
            float targetRel,
            out float slope,
            out float soleAtAnkle,
            out bool planar)
        {
            slope = 0f;
            soleAtAnkle = 0f;
            planar = true;
            Vector3 ankleXZ = hipWorld + _heading * targetRel;
            const int count = 5;
            float heelX = -p.heelBackM;
            float span = p.toeAheadM + p.heelBackM;
            for (int index = 0; index < count; index++)
            {
                float x = heelX + span * index / (count - 1);
                if (!GroundAt(ankleXZ + _heading * x, hipY, out float y))
                {
                    return false;
                }
                _landingX[index] = x;
                _landingY[index] = y;
            }
            return HumanoidTerrainV3.LandingFrame(
                _landingX,
                _landingY,
                count,
                p.landingSlopeDeadbandM,
                p.landingSlopeMaxDeg * Mathf.Deg2Rad,
                p.landingPlanarToleranceM,
                out slope,
                out soleAtAnkle,
                out planar);
        }

        private readonly float[] _landingX = new float[5];
        private readonly float[] _landingY = new float[5];

        private bool GroundAt(Vector3 point, float hipY, out float groundY)
        {
            if (Physics.Raycast(
                    new Vector3(point.x, hipY + 0.2f, point.z),
                    Vector3.down,
                    out RaycastHit hit,
                    2.5f,
                    groundMask,
                    QueryTriggerInteraction.Ignore))
            {
                groundY = hit.point.y;
                return true;
            }
            groundY = 0f;
            return false;
        }

        // Two-link sagittal IK for the ankle point (ax ahead of the hip, ay below it). Returns the
        // thigh angle from vertical (positive = foot ahead) and the knee flexion in radians.
        private void SwingIk(float ax, float ay, out float thighAngle, out float kneeFlex)
        {
            float l1 = p.thighM;
            float l2 = p.shinM;
            float d = Mathf.Sqrt(ax * ax + ay * ay);
            d = Mathf.Clamp(d, Mathf.Abs(l1 - l2) + 0.01f, l1 + l2 - 0.002f);
            float cosKnee = Mathf.Clamp((l1 * l1 + l2 * l2 - d * d) / (2f * l1 * l2), -1f, 1f);
            kneeFlex = Mathf.PI - Mathf.Acos(cosKnee);
            float cosBeta = Mathf.Clamp((l1 * l1 + d * d - l2 * l2) / (2f * l1 * d), -1f, 1f);
            thighAngle = Mathf.Atan2(ax, ay) + Mathf.Acos(cosBeta);
        }

        private const float Gravity = 9.81f;
        private bool _standInit;
        private float _outsideT;
        private readonly float[] _kneeTarget = new float[2];

        private float AnkleMidX()
        {
            return Vector3.Dot((ankle[0].transform.position + ankle[1].transform.position) * 0.5f, _heading);
        }

        // Height of the centre of mass above the ankle axes and omega = sqrt(g / h).
        private float Omega()
        {
            float ankleY = (ankle[0].transform.position.y + ankle[1].transform.position.y) * 0.5f;
            float h = Mathf.Max(0.4f, comWorld.y - ankleY);
            return Mathf.Sqrt(Gravity / h);
        }

        // Capture point less the ankle midpoint along the heading (NaN until the centre of mass is known); logged.
        public float CaptureOffsetM
        {
            get { return comValid ? CapturePointX() - AnkleMidX() : float.NaN; }
        }

        public string ModeName
        {
            get { return standing ? "stand" : walking ? "walk" : "other"; }
        }

        private float CapturePointX()
        {
            return Vector3.Dot(comWorld, _heading) + Vector3.Dot(comVelocity, _heading) / Omega();
        }

        private bool FeetFlat()
        {
            for (int leg = 0; leg < 2; leg++)
            {
                if (Vector3.Angle(foot[leg].transform.up, Vector3.up) > p.standFootFlatDeg)
                {
                    return false;
                }
            }
            return true;
        }

        // Stand entry: both feet flat, the body nearly still, the capture point over the feet (not the thighs alone).
        private bool StandGate()
        {
            Vector3 flat = Vector3.ProjectOnPlane(comVelocity, Vector3.up);
            if (!FeetFlat() || flat.magnitude > p.standGateSpeedMps)
            {
                return false;
            }
            float offset = CapturePointX() - AnkleMidX();
            return offset >= p.standGateLoM && offset <= p.standGateHiM;
        }

        private void BeginStandBalance(float pitch)
        {
            _standInit = true;
            _outsideT = 0f;
            standTrunkRefRad = pitch;
            // The centre-of-pressure reference of the stand, from the ankle midpoint. After a walk it is the foot centre
            // (standFootCentreM), as validated. A stand that begins where the body was placed (the spawn, nothing walked)
            // HOLDS the capture point it starts with (within the gate window, at most the foot centre) instead of
            // moving the body 4 to 5 cm forward to the foot centre in the first second: a table or a shelf placed at the
            // frozen distance from the humanoid is then not reached by the pelvis (cap 4, int 126 counted runs).
            _standRefOffsetM = p.standFootCentreM;
            if (!_standFromWalk && comValid)
            {
                _standRefOffsetM = Mathf.Clamp(
                    CapturePointX() - AnkleMidX(),
                    p.standGateLoM,
                    p.standFootCentreM);
            }
            for (int leg = 0; leg < 2; leg++)
            {
                _kneeTarget[leg] = knee[leg].jointPosition[0];
            }
        }

        // The stand's trunk reference target: the hip strategy's, plus the commanded lean. A lean of exactly 0 returns the
        // hip strategy's value untouched (same bits), so the default changes nothing.
        // Largest trunk lean the stand accepts from a controller (standLeanRad), degrees.
        public const float StandLeanMaxDeg = 20f;

        public static float StandTrunkTarget(float hipStrategyTarget, float leanRad)
        {
            if (leanRad == 0f)
            {
                return hipStrategyTarget;
            }
            return hipStrategyTarget + ClampedStandLean(leanRad);
        }

        public static float ClampedStandLean(float leanRad)
        {
            float limit = StandLeanMaxDeg * Mathf.Deg2Rad;
            return Mathf.Clamp(leanRad, -limit, limit);
        }

        // The balance stand. Returns true when a recovery step is needed.
        private bool StandBalance(float dt, float pitch)
        {
            if (!_standInit)
            {
                BeginStandBalance(pitch);
            }
            thrustNm = 0f;
            footTargetM = 0f;
            float c = AnkleMidX();
            float cRef = c + (float.IsNaN(_standRefOffsetM) ? p.standFootCentreM : _standRefOffsetM);
            float xi = CapturePointX();
            standCapturePointM = xi - c;
            // Centre-of-pressure placement from the capture point (relative to the ankle line).
            float wanted = (cRef + (1f + p.standCpGain) * (xi - cRef)) - c;
            standCopWantedM = wanted;
            float cop = Mathf.Clamp(wanted, p.standCpMinM, p.standCpMaxM);
            float excess = wanted - cop;
            float ankleTotal = p.standAnkleSign * totalMassKg * Gravity * cop;
            // Hip strategy: lean the trunk into the fall when the centre of pressure saturates.
            float refTarget = Mathf.Clamp(
                p.standHipStrategyRadPerM * excess,
                -p.standHipStrategyMaxDeg * Mathf.Deg2Rad,
                p.standHipStrategyMaxDeg * Mathf.Deg2Rad);
            standTrunkRefRad = Mathf.MoveTowards(
                standTrunkRefRad,
                StandTrunkTarget(refTarget, standLeanRad),
                p.standTrunkSlewDegPerS * Mathf.Deg2Rad * dt);
            Vector3 rightAxis = Vector3.Cross(Vector3.up, _heading);
            float pitchRate = Vector3.Dot(pelvis.angularVelocity, rightAxis);
            float trunkTotal = p.standHipSign *
                               (p.standTrunkKp * (pitch - standTrunkRefRad) + p.standTrunkKd * pitchRate);
            for (int leg = 0; leg < 2; leg++)
            {
                // Ankle: joint force only (drive stiffness 0, light damping).
                Drive(ankle[leg], 0f, 0f, p.standAnkleDamping, p.ankleLimitNm, ref ankleTorqueNm[leg]);
                float ankleTau = Mathf.Clamp(ankleTotal * 0.5f, -p.ankleLimitNm, p.ankleLimitNm);
                ankle[leg].jointForce = new ArticulationReducedSpace(ankleTau);
                ankleTorqueNm[leg] = CapTotal(ankle[leg], 0, ankleTorqueNm[leg], ankleTau, p.ankleLimitNm, out anklePreClampNm[leg]);
                // Hip: joint force holds the trunk against the legs.
                Drive(hip[leg], 0f, 0f, p.stanceHipKd, HipPitchLimit, ref hipTorqueNm[leg]);
                float hipRaw = trunkTotal * 0.5f;
                float hipTau = Mathf.Clamp(hipRaw, -HipPitchLimit, HipPitchLimit);
                HipForce(leg, hipTau, 0f);
                hipTorqueNm[leg] = CapTotal(hip[leg], 0, hipTorqueNm[leg], hipRaw, HipPitchLimit, out hipPreClampNm[leg]);
                DriveYaw(hip[leg], 0f, p.swingYawKp, p.swingYawKd, p.yawLimitNm);
                // Knee: the stance PD, its target slewed from the measured angle.
                float kneeGoal = p.stanceKneeDeg * Mathf.Deg2Rad;
                _kneeTarget[leg] = Mathf.MoveTowards(_kneeTarget[leg], kneeGoal, p.standKneeSlewDegPerS * Mathf.Deg2Rad * dt);
                Drive(
                    knee[leg],
                    _kneeTarget[leg],
                    p.stanceKneeKp,
                    p.stanceKneeKd,
                    p.kneeLimitNm,
                    ref kneeTorqueNm[leg]);
                knee[leg].jointForce = new ArticulationReducedSpace(0f);
            }
            Arms(pitch);
            // The capture point itself outside the sole for long enough: one recovery step.
            bool outside = standCapturePointM < p.standCpMinM || standCapturePointM > p.standCpMaxM;
            _outsideT = outside ? _outsideT + dt : 0f;
            return _outsideT > p.standStepAfterS;
        }

        private void Stand(float pitch)
        {
            thrustNm = 0f;
            footTargetM = 0f;
            for (int leg = 0; leg < 2; leg++)
            {
                // The same commanded lean as the balance stand's: the trunk is held (pitch - lean) from the thighs' vertical.
                float hipTarget = standLeanRad == 0f ? -pitch : -(pitch - ClampedStandLean(standLeanRad));
                Drive(hip[leg], hipTarget, p.standHipKp, p.standHipKd, HipPitchLimit, ref hipTorqueNm[leg]);
                HipForce(leg, 0f, 0f);
                DriveYaw(hip[leg], 0f, p.swingYawKp, p.swingYawKd, p.yawLimitNm);
                Drive(
                    knee[leg],
                    p.stanceKneeDeg * Mathf.Deg2Rad,
                    p.stanceKneeKp,
                    p.stanceKneeKd,
                    p.kneeLimitNm,
                    ref kneeTorqueNm[leg]);
                Drive(ankle[leg], 0f, p.standAnkleKp, p.standAnkleKd, p.ankleLimitNm, ref ankleTorqueNm[leg]);
                ankle[leg].jointForce = new ArticulationReducedSpace(0f);
                knee[leg].jointForce = new ArticulationReducedSpace(0f);
            }
            Arms(pitch);
        }

        private void Arms(float pitch)
        {
            if (armsControlledExternally)
            {
                return;
            }
            // Arms counter-swing the legs (an arm moves forward with the opposite leg), which
            // reduces the yaw reaction of the swinging legs. Shoulder flexion is negative.
            for (int side = 0; side < 2; side++)
            {
                if (shoulder[side] == null)
                {
                    continue;
                }
                float oppositeLegAhead = walking ? StanceAngle(1 - side, pitch) : 0f;
                DriveAxial(shoulder[side]);
                DriveWrist(hand[side]);
                float tau = 0f;
                Drive(
                    shoulder[side],
                    -p.armSwingGain * oppositeLegAhead,
                    p.armKp,
                    p.armKd,
                    p.armLimitNm,
                    ref tau);
                if (elbow[side] != null)
                {
                    Drive(elbow[side], -0.35f, p.armKp, p.armKd, p.armLimitNm, ref tau);
                }
            }
        }

        // Hip pitch-axis limit (see GaitParamsV3.hipNormCap).
        private float HipPitchLimit
        {
            get
            {
                if (!p.hipNormCap)
                {
                    return p.hipLimitNm;
                }
                float rest = p.hipLimitNm * p.hipLimitNm - p.yawLimitNm * p.yawLimitNm;
                return Mathf.Min(p.hipLimitNm, Mathf.Sqrt(Mathf.Max(0f, rest)));
            }
        }

        // The preregistered limit is on the TOTAL torque at a joint: the drive (PD) torque and the commanded joint
        // force add. The joint force is clamped to the limit and the drive's force limit is what is left, so the sum
        // cannot exceed the limit whatever the drive asks. Returns the estimated total (drive estimate clamped to
        // what is left, plus the joint force).
        private static float CapTotal(ArticulationBody body, int axis, float driveEstimateNm, float jointForceNm, float limitNm, out float beforeClampNm)
        {
            beforeClampNm = Mathf.Clamp(driveEstimateNm, -limitNm, limitNm) + jointForceNm;
            float ff = Mathf.Clamp(jointForceNm, -limitNm, limitNm);
            float left = Mathf.Max(0f, limitNm - Mathf.Abs(ff));
            ArticulationDrive d = axis == 0 ? body.xDrive : axis == 1 ? body.yDrive : body.zDrive;
            d.forceLimit = left;
            if (axis == 0)
            {
                body.xDrive = d;
            }
            else if (axis == 1)
            {
                body.yDrive = d;
            }
            else
            {
                body.zDrive = d;
            }
            return Mathf.Clamp(driveEstimateNm, -left, left) + ff;
        }

        // Writes an ArticulationDrive in torque units (N m per rad, N m s per rad) and returns the
        // estimated commanded torque for the audit.
        private static void Drive(
            ArticulationBody body,
            float targetRad,
            float kp,
            float kd,
            float limitNm,
            ref float torque)
        {
            ArticulationDrive d = body.xDrive;
            d.target = targetRad * Mathf.Rad2Deg;
            d.targetVelocity = 0f;
            d.stiffness = kp * DriveUnit;
            d.damping = kd * DriveUnit;
            d.forceLimit = limitNm;
            body.xDrive = d;
            float q = body.jointPosition[0];
            float w = body.jointVelocity[0];
            torque = Mathf.Clamp(kp * (targetRad - q) - kd * w, -limitNm, limitNm);
        }

        // Calibrated on the worker (artifacts/stage31-hum-spike-r4): drive stiffness and damping are
        // in N m per rad and N m s per rad, with the target in degrees.
        public static float DriveUnit = 1f;
    }
}
