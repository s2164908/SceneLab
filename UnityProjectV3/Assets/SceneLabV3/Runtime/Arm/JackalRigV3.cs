// The as-built Stage 3.1 Jackal: the admitted A01 prefab (an ArticulationBody chassis root with four
// continuous wheel joints), wheel-ground traction from the wheel drives, an aluminium chassis,
// rubber wheels and every part attributed in the contact stream. The 5-DoF arm joins the same
// articulation on the URDF's mid_mount frame (the chassis top centre). Nothing pushes the chassis:
// the only external agent on it is wheel-ground friction.

using System;
using SceneLab.V2.Jackal;
using SceneLab.V3.Episode;
using SceneLab.V3.Materials;
using SceneLab.V3.Step;
using UnityEngine;

namespace SceneLab.V3.Arm
{
    public sealed class JackalRigV3 : MonoBehaviour, IActuatorSourceV3
    {
        // mid_mount_joint in jackal_description 0.8.10: chassis_link + (0, 0, chassis_height).
        public const float MidMountHeightM = 0.184f;
        // The chassis collider's centre above the floor: root height 0.0635 + 0.092
        // (src/scenelab/stage31/jackal_as_built.py CHASSIS_COLLIDER_CENTRE_HEIGHT_M).
        public const float ChassisCentreHeightM = 0.1555f;
        // The base footprint's front (chassis box 0.21 m, front wheel meshes 0.228 m) ahead of the chassis
        // link origin (src/scenelab/stage31/jackal_as_built.py BASE_FOOTPRINT_FRONT_M).
        public const float BaseFootprintFrontM = 0.229f;
        public const string ChassisPartId = "jackal_chassis";
        public const string ChassisMaterialId = "aluminium";
        public const string WheelMaterialId = "rubber";

        public static readonly string[] WheelPartIds =
        {
            "wheel_lf", "wheel_rf", "wheel_lr", "wheel_rr",
        };

        public JackalDrive drive;
        public ArticulationBody chassis;
        public string actorId = "jackal";
        // The V3 library materials. JackalDrive.Configure gives the wheels its own friction
        // material, so they are put back after every Configure.
        public PhysicsMaterial chassisMaterial;
        public PhysicsMaterial wheelMaterial;
        // A declared static Jackal (the cap 1 obstacle) is anchored; a dynamic one rolls on its wheels.
        public bool anchored;

        // The velocity drives of the four wheels: the drive force the solver applied in the step just
        // simulated against the 20 N m force limit (K2).
        public void SampleActuators(ActuatorSinkV3 sink)
        {
            string[] names = { "wheel_lf_nm", "wheel_rf_nm", "wheel_lr_nm", "wheel_rr_nm" };
            ArticulationBody[] bodies = drive != null ? drive.wheels : null;
            for (int index = 0; index < names.Length; index++)
            {
                ArticulationBody wheel = bodies != null && index < bodies.Length ? bodies[index] : null;
                sink.Add(names[index], sink.DriveForce(wheel), JackalBody.DriveForceLimitNm);
            }
        }

        public Transform MidMount { get; private set; }

        /// <summary>The chassis' own collision volume (the largest collider attributed to the chassis part).</summary>
        public Collider ChassisCollider { get; private set; }

        /// <summary>
        /// Instantiates <paramref name="prefab"/> under <paramref name="holder"/> at the holder's pose,
        /// facing the holder's +z and standing on its wheels. It is created at its final pose and never
        /// moved: an ArticulationBody root does not follow a later transform change.
        /// </summary>
        public static JackalRigV3 Assemble(
            GameObject holder,
            GameObject prefab,
            string actorId,
            PhysicsMaterialLibraryV3 materials,
            string chassisPartId,
            string chassisMaterialId)
        {
            Quaternion turn = TurnToFaceForward(prefab);
            Vector3 position = holder.transform.position +
                               holder.transform.up * JackalBody.RootHeightM;
            GameObject instance = UnityEngine.Object.Instantiate(
                prefab,
                position,
                holder.transform.rotation * turn,
                holder.transform);
            instance.name = JackalBody.PrefabId;

            var rig = holder.AddComponent<JackalRigV3>();
            rig.actorId = actorId;
            rig.drive = holder.AddComponent<JackalDrive>();
            rig.drive.Bind(instance.transform);
            rig.chassis = rig.drive.chassis;
            rig.Attribute(materials, chassisPartId, chassisMaterialId);
            rig.ChassisCollider = rig.FindChassisCollider();
            rig.Rebind();
            rig.MidMount = rig.CreateMidMount();
            return rig;
        }

        /// <summary>
        /// Sets the wheel drives and the solver again. Nothing JackalDrive computes is serialized, so
        /// every scene load needs it.
        /// </summary>
        public void Rebind()
        {
            drive.Configure();
            chassis.immovable = anchored;
            // The whole robot weighs on the ground: no link has gravity switched off.
            foreach (ArticulationBody link in chassis.GetComponentsInChildren<ArticulationBody>(true))
            {
                link.useGravity = true;
            }
            if (wheelMaterial == null)
            {
                return;
            }
            foreach (ArticulationBody wheel in drive.wheels)
            {
                foreach (Collider collider in wheel.GetComponentsInChildren<Collider>(true))
                {
                    collider.sharedMaterial = wheelMaterial;
                }
            }
        }

        private void Start()
        {
            Rebind();
            MidMount = transform.Find("mid_mount") != null
                ? transform.Find("mid_mount")
                : FindDescendant(transform, "mid_mount");
        }

        private static Quaternion TurnToFaceForward(GameObject prefab)
        {
            Vector3 front = Vector3.zero;
            Vector3 rear = Vector3.zero;
            int fronts = 0;
            int rears = 0;
            foreach (ArticulationBody body in prefab.GetComponentsInChildren<ArticulationBody>(true))
            {
                int index = Array.IndexOf(JackalBody.WheelLinks, body.name);
                if (index < 0)
                {
                    continue;
                }
                Vector3 local = prefab.transform.InverseTransformPoint(body.transform.position);
                if (index < 2)
                {
                    front += local;
                    fronts++;
                }
                else
                {
                    rear += local;
                    rears++;
                }
            }
            if (fronts != 2 || rears != 2)
            {
                throw new InvalidOperationException("the Jackal prefab lacks a wheel link");
            }
            Vector3 facing = front / fronts - rear / rears;
            facing.y = 0f;
            return Quaternion.FromToRotation(facing.normalized, Vector3.forward);
        }

        // Every collider provides contacts; the chassis is aluminium, the wheels rubber, and each part
        // is named so a contact row names its declared part and material.
        private void Attribute(
            PhysicsMaterialLibraryV3 materials,
            string chassisPartId,
            string chassisMaterialId)
        {
            foreach (Collider collider in chassis.GetComponentsInChildren<Collider>(true))
            {
                collider.providesContacts = true;
            }
            Tag(chassis.gameObject, chassisPartId, chassisMaterialId, materials);
            for (int index = 0; index < drive.wheels.Length; index++)
            {
                Tag(drive.wheels[index].gameObject, WheelPartIds[index], WheelMaterialId, materials);
            }
        }

        /// <summary>Mass of every link by the part id the contact stream uses.</summary>
        public System.Collections.Generic.SortedDictionary<string, float> LinkMassesKg()
        {
            var masses = new System.Collections.Generic.SortedDictionary<string, float>(
                StringComparer.Ordinal);
            foreach (ArticulationBody link in chassis.GetComponentsInChildren<ArticulationBody>(true))
            {
                ContactPartV3 part = link.GetComponent<ContactPartV3>();
                masses[part != null ? part.part_id : link.name] = link.mass;
            }
            return masses;
        }

        private Collider FindChassisCollider()
        {
            ContactPartV3 chassisPart = chassis.GetComponent<ContactPartV3>();
            Collider best = null;
            float bestVolume = 0f;
            foreach (Collider collider in chassis.GetComponentsInChildren<Collider>(true))
            {
                if (collider.GetComponentInParent<ContactPartV3>() != chassisPart)
                {
                    continue;
                }
                Vector3 size = collider.bounds.size;
                float volume = size.x * size.y * size.z;
                if (volume > bestVolume)
                {
                    bestVolume = volume;
                    best = collider;
                }
            }
            return best;
        }

        private void Tag(
            GameObject link,
            string partId,
            string materialId,
            PhysicsMaterialLibraryV3 materials)
        {
            ContactPartV3 part = link.GetComponent<ContactPartV3>() ??
                                 link.AddComponent<ContactPartV3>();
            part.actor_id = actorId;
            part.part_id = partId;
            part.material_id = materialId;
            // Callbacks of an articulation's colliders go to the GameObject that owns the body, so
            // each attributed link logs its own contacts (both sides of a pair are written).
            if (link.GetComponent<ContactForwarderV3>() == null)
            {
                link.AddComponent<ContactForwarderV3>();
            }
            if (materials != null &&
                materials.TryMaterial(materialId, out PhysicsMaterial material))
            {
                if (materialId == WheelMaterialId)
                {
                    wheelMaterial = material;
                }
                else if (link == chassis.gameObject)
                {
                    chassisMaterial = material;
                }
                foreach (Collider collider in link.GetComponentsInChildren<Collider>(true))
                {
                    if (collider.GetComponentInParent<ContactPartV3>() == part)
                    {
                        collider.sharedMaterial = material;
                    }
                }
            }
        }

        /// <summary>The URDF mid_mount frame: the chassis top centre, world-aligned like the holder.</summary>
        private Transform CreateMidMount()
        {
            Transform existing = FindDescendant(transform, "mid_mount");
            if (existing != null)
            {
                return existing;
            }
            var mount = new GameObject("mid_mount");
            mount.transform.SetParent(chassis.transform, false);
            mount.transform.position = chassis.transform.position + transform.up * MidMountHeightM;
            mount.transform.rotation = transform.rotation;
            return mount.transform;
        }

        private static Transform FindDescendant(Transform root, string name)
        {
            if (root.name == name)
            {
                return root;
            }
            foreach (Transform child in root)
            {
                Transform found = FindDescendant(child, name);
                if (found != null)
                {
                    return found;
                }
            }
            return null;
        }
    }
}
