// The Jackal's ArticulationBody skid-steer drive (S3-B25; 05 §5.1).
//
// Four velocity drives (stiffness 0) on the continuous wheel joints of the baked prefab, each driven in rad/s from
// a linear speed and a yaw rate: left wheels (v + w * track / 2) / r, right wheels (v - w * track / 2) / r, with
// w positive to the right (the sign of Vector3.SignedAngle about +y). Nothing here depends on how the importer
// oriented the robot: the forward and left directions come from the wheels' positions (front minus rear, left
// minus right, by link name), and each wheel's sign from its joint axis against the right direction, because
// in Unity's left-handed frame positive rotation about the right axis rolls the wheel forward.
//
// Template constants are JackalBody's (design judgment, retuned at 0.02 s). The units of ArticulationDrive.targetVelocity
// for a revolute joint (rad/s per the 6000.3 page, deg/s in the Nav2 example) are settled by the free-spin test
// (JackalDriveTests): TargetVelocityPerRadS is the factor between them.

using UnityEngine;

namespace SceneLab.V2.Jackal
{
    [DisallowMultipleComponent]
    public sealed class JackalDrive : MonoBehaviour
    {
        /// <summary>ArticulationDrive.targetVelocity per rad/s; JackalDriveTests.WheelDriveUnits_AreSettledByAFreeSpin checks it.</summary>
        public static float TargetVelocityPerRadS = Mathf.Rad2Deg;

        public ArticulationBody chassis;
        public ArticulationBody[] wheels = new ArticulationBody[4];
        public WheelContact[] contacts = new WheelContact[4];

        /// <summary>The spec's params.wheel_friction (0.1 to 1.5); the wheels' own friction, combined by the minimum.</summary>
        public float wheelFriction = 1.0f;

        private readonly float[] _sign = { 1f, 1f, 1f, 1f };
        private Vector3 _forwardLocal = Vector3.forward;
        private Vector3 _leftLocal = Vector3.left;
        private PhysicsMaterial _wheelMaterial;

        /// <summary>The chassis (the ArticulationBody root) is the robot's pose: the holder GameObject above it does not move.</summary>
        public Transform Root => chassis.transform;

        public Vector3 Position => chassis.transform.position;

        /// <summary>The chassis's forward direction projected on the ground plane, normalised.</summary>
        public Vector3 Forward
        {
            get
            {
                Vector3 f = chassis.transform.TransformDirection(_forwardLocal);
                f.y = 0f;
                return f.sqrMagnitude > 1e-12f ? f.normalized : Vector3.forward;
            }
        }

        /// <summary>The planar linear velocity of the chassis (m/s).</summary>
        public Vector3 Velocity
        {
            get
            {
                Vector3 v = chassis.linearVelocity;
                v.y = 0f;
                return v;
            }
        }

        /// <summary>The chassis's yaw rate in rad/s, positive to the right (the sign of Vector3.SignedAngle about +y).</summary>
        public float YawRateRadS => chassis.angularVelocity.y;

        public float WheelJointVelocity(int index)
        {
            return wheels[index].jointVelocity.dofCount > 0 ? wheels[index].jointVelocity[0] : 0f;
        }

        /// <summary>Finds the chassis and the four wheels by their URDF link names under <paramref name="prefabRoot"/>.</summary>
        public void Bind(Transform prefabRoot)
        {
            chassis = null;
            foreach (var body in prefabRoot.GetComponentsInChildren<ArticulationBody>(true))
            {
                if (body.name == JackalBody.ChassisLink)
                {
                    chassis = body;
                }
                int index = System.Array.IndexOf(JackalBody.WheelLinks, body.name);
                if (index >= 0)
                {
                    wheels[index] = body;
                    contacts[index] = body.GetComponent<WheelContact>() ?? body.gameObject.AddComponent<WheelContact>();
                }
            }
            if (chassis == null || System.Array.IndexOf(wheels, null) >= 0)
            {
                throw new System.InvalidOperationException("the Jackal prefab lacks its chassis or a wheel link");
            }
        }

        /// <summary>
        /// Sets the drives, the solver and the wheel material, and works out the forward and left directions and each
        /// wheel's sign. Call once after Bind, and again after a scene load (nothing it computes is serialized).
        /// </summary>
        public void Configure()
        {
            Vector3 Local(int i) => chassis.transform.InverseTransformPoint(wheels[i].transform.position);
            // wheels: 0 front left, 1 front right, 2 rear left, 3 rear right
            Vector3 front = 0.5f * (Local(0) + Local(1));
            Vector3 rear = 0.5f * (Local(2) + Local(3));
            Vector3 left = 0.5f * (Local(0) + Local(2)) - 0.5f * (Local(1) + Local(3));
            _forwardLocal = (front - rear).normalized;
            _leftLocal = left.normalized;
            Vector3 leftWorld = chassis.transform.TransformDirection(_leftLocal);

            chassis.immovable = false;
            chassis.solverIterations = JackalBody.SolverIterations;
            chassis.solverVelocityIterations = JackalBody.SolverVelocityIterations;
            chassis.sleepThreshold = 0f; // a sleeping body raises no OnCollisionStay (WheelContact)
            if (_wheelMaterial == null)
            {
                _wheelMaterial = new PhysicsMaterial("jackal_wheel")
                {
                    frictionCombine = PhysicsMaterialCombine.Minimum,
                    bounceCombine = PhysicsMaterialCombine.Minimum,
                    bounciness = 0f,
                };
            }
            _wheelMaterial.dynamicFriction = wheelFriction;
            _wheelMaterial.staticFriction = wheelFriction;
            for (int i = 0; i < wheels.Length; i++)
            {
                var wheel = wheels[i];
                wheel.jointType = ArticulationJointType.RevoluteJoint;
                wheel.twistLock = ArticulationDofLock.FreeMotion;
                wheel.jointFriction = JackalBody.JointFriction;
                wheel.sleepThreshold = 0f;
                var drive = wheel.xDrive;
                drive.driveType = ArticulationDriveType.Force;
                drive.stiffness = JackalBody.DriveStiffness;
                drive.damping = JackalBody.DriveDamping;
                drive.forceLimit = JackalBody.DriveForceLimitNm;
                drive.target = 0f;
                drive.targetVelocity = 0f;
                wheel.xDrive = drive;
                Vector3 axis = wheel.transform.rotation * wheel.anchorRotation * Vector3.right;
                // Unity's rotations are left-handed: positive rotation about the RIGHT axis (+x for a robot facing +z) takes the top
                // of the wheel forward, so a wheel whose joint axis points to the right drives forward with a positive velocity.
                // (The first real run, jm-r1, had this the other way round: the Jackal drove backwards into the wall and flipped.)
                _sign[i] = Vector3.Dot(axis, leftWorld) >= 0f ? -1f : 1f;
                foreach (var collider in wheel.GetComponentsInChildren<Collider>(true))
                {
                    collider.sharedMaterial = _wheelMaterial;
                }
            }
        }

        /// <summary>The wheel sign (+1 when positive joint rotation rolls the wheel forward).</summary>
        public float WheelSign(int index) => _sign[index];

        /// <summary>Wheel speeds in rad/s for a linear speed and a yaw rate (positive to the right).</summary>
        public static void WheelSpeeds(float linearMS, float yawRateRadS, out float left, out float right)
        {
            float half = 0.5f * JackalBody.TrackM;
            left = (linearMS + yawRateRadS * half) / JackalBody.WheelRadiusM;
            right = (linearMS - yawRateRadS * half) / JackalBody.WheelRadiusM;
        }

        /// <summary>Commands the four wheels; takes effect in the next physics step.</summary>
        public void Command(float linearMS, float yawRateRadS)
        {
            WheelSpeeds(linearMS, yawRateRadS, out float left, out float right);
            SetWheel(0, left);
            SetWheel(1, right);
            SetWheel(2, left);
            SetWheel(3, right);
        }

        /// <summary>Sets one wheel's speed in rad/s of forward rolling.</summary>
        public void SetWheel(int index, float radPerS)
        {
            var drive = wheels[index].xDrive;
            drive.targetVelocity = _sign[index] * radPerS * TargetVelocityPerRadS;
            wheels[index].xDrive = drive;
        }

        /// <summary>
        /// Adds the payload (05 §5.1): its mass goes on the chassis and the loaded robot's centre of mass is put
        /// <paramref name="comHeightM"/> above the ground, over the chassis's own centre of mass in plan. The height is the
        /// robot's, not the payload's alone, because that is how 05 §9.2 derives D10a's static tip-over angle (a centre of mass
        /// 0.6 m high tips a 0.262 m wheelbase at about 12 degrees, one 0.15 m high at about 41); a 2 kg payload at 0.6 m would
        /// by mass-weighting lift an 18.4 kg robot's centre of mass only to about 0.15 m. A zero height keeps the chassis's own.
        /// The wheels are bodies of their own, so the chassis (which carries the payload) takes the height that puts the
        /// mass-weighted mean of every body of the articulation at <paramref name="comHeightM"/>; the masses and the wheels'
        /// heights are read from the bodies, not assumed. Until 22 Oct the chassis's own centre of mass was put there, which left
        /// the loaded robot's 0.5 to 4.7 cm lower (the spec-apply audit; contract §9 and §17).
        /// </summary>
        public void ApplyPayload(float massKg, float comHeightM)
        {
            if (massKg > 0f)
            {
                chassis.mass += massKg;
            }
            if (comHeightM > 0f)
            {
                float groundY = chassis.transform.position.y - JackalBody.RootHeightM;
                float total = 0f;
                float others = 0f; // the other bodies' mass times their centre of mass's height above the ground
                foreach (var body in chassis.GetComponentsInChildren<ArticulationBody>(true))
                {
                    total += body.mass;
                    if (body != chassis)
                    {
                        others += body.mass * (body.transform.TransformPoint(body.centerOfMass).y - groundY);
                    }
                }
                Vector3 com = chassis.transform.TransformPoint(chassis.centerOfMass);
                com.y = groundY + (total * comHeightM - others) / chassis.mass;
                chassis.centerOfMass = chassis.transform.InverseTransformPoint(com);
            }
        }

        /// <summary>The loaded robot's centre of mass in the world: every body of the articulation, mass-weighted.</summary>
        public Vector3 LoadedCentreOfMass
        {
            get
            {
                float total = 0f;
                Vector3 sum = Vector3.zero;
                foreach (var body in chassis.GetComponentsInChildren<ArticulationBody>(true))
                {
                    total += body.mass;
                    sum += body.mass * body.transform.TransformPoint(body.centerOfMass);
                }
                return sum / total;
            }
        }
    }
}
