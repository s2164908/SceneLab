// The Clearpath Jackal as the template knows it (S3-B25; 05 §5.1).
//
// The robot is the baked prefab Assets/SceneLabV2/Catalogue/A01/jackal_ab_v1.prefab (URDF-Importer v0.5.2 in the
// offline import project, Urdf* scripts stripped, scripts/unity_v2_jackal_import.py): an ArticulationBody chain, the
// chassis the root and four continuous wheel joints, found here by their URDF link names. Every dimension below is
// A01's (jackal_description 0.8.10); every control constant is a template constant (design judgment) retuned at 0.02 s,
// since Unity's TurtleBot3 values were tuned at 0.01 s with 20/20 solver iterations.

namespace SceneLab.V2.Jackal
{
    public static class JackalBody
    {
        public const string PrefabId = "jackal_ab_v1";
        public const string Driver = "jackal_skid_steer_v1";
        public const string PrefabPath = "Assets/SceneLabV2/Catalogue/A01/jackal_ab_v1.prefab";

        /// <summary>The NavMesh agent type in ProjectSettings/NavMeshAreas.asset (NavBake.AgentTypeId); the registry and these constants are kept in step by a test.</summary>
        public const string AgentTypeName = PrefabId;

        public const string ChassisLink = "chassis_link";

        /// <summary>Front left, front right, rear left, rear right.</summary>
        public static readonly string[] WheelLinks =
        {
            "front_left_wheel_link", "front_right_wheel_link", "rear_left_wheel_link", "rear_right_wheel_link",
        };

        public const float WheelRadiusM = 0.098f;
        public const float WheelWidthM = 0.040f;
        public const float TrackM = 0.37559f;
        public const float WheelbaseM = 0.262f;
        public const float WheelAboveChassisM = 0.0345f;

        /// <summary>The chassis link's height above the ground when the wheels rest on it.</summary>
        public const float RootHeightM = WheelRadiusM - WheelAboveChassisM;

        public const float MassKg = 18.431f;

        // Navigation (05 §5.1): the radius was the collision footprint's half-diagonal plus 0.05 m, read at T2
        // (0.309 + 0.05 = 0.36 m from the URDF's colliders). The operator's G1b decision (DEC-46, 21 Oct) is
        // 0.455 m: 0.10 m beyond the half-diagonal at the 99th percentile of the measured tracking error
        // (artifacts/apartment-validation-r1/jackal_tracking/).
        public const float NavigationRadiusM = 0.455f;
        public const float AgentHeightM = 0.30f;
        public const float StepClimbM = 0.06f;
        public const float SlopeLimitDeg = 30f;

        // Reference controller, a stop-and-rotate follower with pure pursuit (gains frozen after T4).
        public const float MaxSpeedMS = 1.0f;
        public const float MaxYawRateRadS = 1.5f;
        public const float LookaheadM = 0.25f;
        public const float ReplanIntervalS = 1.0f;
        public const float RotateAboveDeg = 30f;
        public const float RotateDoneDeg = 2f;
        public const float AccelerationMS2 = 1.0f;
        public const float DecelerationMS2 = 2.0f;
        public const float CornerReachM = 0.08f;
        public const float WaypointReachM = 0.30f;
        public const float ArrivalM = 0.15f;

        // The held-out controller swap of seed 66 (05 §13: "NavMeshAgent-steered velocity commands with obstacle avoidance on"; S3-B35,
        // design judgment). The drive, the speed and yaw-rate limits, the accelerations, the replan interval and the arrival rule stay the
        // reference's; a NavMeshAgent (updatePosition off, high-quality avoidance, the jackal_ab_v1 agent type and radius) follows the path to
        // the next route point and its desired velocity, avoidance included, becomes the commands: a desired direction more than
        // SwapRotateAboveDeg off the heading is turned to in place at the full rate (JackalDriver.RotationCommand, because low rates stick),
        // else v = |desired| cos(error) and w = SwapHeadingGain * error, clamped. No stop-and-rotate at path vertices.
        public const float SwapRotateAboveDeg = 60f;
        public const float SwapHeadingGain = 2.0f;
        public const float SwapStoppingDistanceM = 0.10f;

        /// <summary>
        /// The stop-and-rotate turns at the full yaw rate and stops inside RotateDoneDeg plus this long's worth of the measured yaw rate:
        /// the wheels stick at low commanded rates (artifacts/jackal-rotation-r1: with an effective friction of 0.8 or more a command of
        /// 0.5 rad/s turned the chassis 0.5 degrees in 3 s, a command of 1.5 rad/s 30 to 60 percent of itself), so a proportional law
        /// that slows down on approach stalls before it arrives.
        /// </summary>
        public const float RotateBrakeLeadS = 0.05f;

        // The step rule (DEC-50, 23 Oct 2026; a reference-controller change after T4, from artifacts/threshold-flip-r1/): a stop-and-rotate is deferred
        // while any wheel is over a threshold or a curb, and the Jackal drives straight at StepCreepMS until every wheel is clear (StepClearanceM beyond the
        // wheel's radius), at most StepCreepMaxM, then turns. A stop-and-rotate with the rear wheels on the apartment's 3 cm threshold lifted them and rolled
        // the Jackal on 3 of 3 seeds before the rule, 0 of 3 with it. DEC-54 (25 Oct) implements it with the turn's swept circle: the creep goes on until a
        // turn in place would keep every wheel out of that band for the whole turn (the chassis centre farther than the wheel circle, about 0.229 m, from
        // each step's widened footprint), then the turn runs without re-checking; clearing the wheels alone let the turn sweep a rear wheel back to the
        // band's edge and the rule chattered between creeping and turning (artifacts/steprule-diag-r1/).
        public const float StepCreepMS = 0.3f;
        public const float StepClearanceM = 0.03f;
        public const float StepCreepMaxM = 0.6f;

        // Wheel drives: velocity drives with stiffness 0 (05 §5.1); damping and force limit are retuned at T4.
        public const float DriveStiffness = 0f;
        public const float DriveDamping = 50f;
        public const float DriveForceLimitNm = 20f;
        public const float JointFriction = 0.05f;

        // The articulation solver's position and velocity iterations. 20 left the chassis's first physics step after creation random
        // (a finite set of states, up to 6.7 cm and 5.7 degrees apart by the end of an episode across fresh launches, the pre-roll up to
        // 21 mm); 150 shrinks that: five fresh launches at the final head of the PR that adopted it differ by at most 43 mm and 3.4 degrees
        // (1.5 times less than at 20) and by 0.04 mm in the pre-roll (500 times less), with no bit-identical pair; the earlier trial's
        // five launches (at most 24 mm, one identical pair) were a different sample of the same random first step. It costs 0.2 s of wall
        // per episode, and T4 and the follower pass. 400 is the next lever (three launches: at most 7.6 mm and 1.1 degrees) if the burn-in
        // measures a tau too wide; 60 breaks T4. artifacts/jackal-solver-r1 and -r2, docs/unity_io_contract_v2.md section 8.
        public const int SolverIterations = 150;
        public const int SolverVelocityIterations = 150;
    }
}
