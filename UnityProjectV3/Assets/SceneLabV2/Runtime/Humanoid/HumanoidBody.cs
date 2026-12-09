// The kinematic humanoid avatar's placeholder body (S3-B26; 05 §5.2).
//
// Until the operator admits the avatar (OD-11: Unity Starter Assets, or the CC0 fallback), the
// humanoid is built from owned primitives: a CharacterController, its kinematic mirror capsule, and
// limb capsules (upper arm, forearm and hand; thigh, shin and foot, each side) on the Limb layer,
// which the CharacterController ignores. The swing envelope, DM2b and the driver are written
// against this body; the admitted avatar replaces the meshes and drives the same capsules from its
// bones, so everything measured here is labelled placeholder until then.
//
// Every dimension is a template constant (design judgment, in metres), chosen from typical adult
// proportions for a 1.8 m figure.

using System.Collections.Generic;
using UnityEngine;

namespace SceneLab.V2.Humanoid
{
    public static class HumanoidBody
    {
        public const string PrefabId = "humanoid_kin_v1";
        public const string Driver = "humanoid_navmesh_cc_v1";
        /// <summary>
        /// The NavMesh agent type of the humanoid in ProjectSettings/NavMeshAreas.asset: radius
        /// <see cref="NavigationRadiusM"/>, height <see cref="Height"/>, step <see cref="StepOffset"/>, slope
        /// <see cref="SlopeLimitDeg"/>, voxel NavBake.VoxelSizeM. HumanoidBindingTests keeps the two in step.
        /// </summary>
        public const string AgentTypeName = PrefabId;

        public const float Height = 1.8f;
        public const float BodyRadius = 0.25f;
        /// <summary>The CharacterController's step offset, and the NavMesh agent's climb. The controller's step-up probe lifts the capsule by this much, so its top reaches (the root's height + Height + SkinWidth + StepOffset): with the root
        /// resting at 0.02 m that is 2.14 m at the default 0.30 m, above the underside (2.10 m) of the lintel of a 2.1 m door, and the controller then reported the lintel as a contact for every door a humanoid walked through (S3-B33: the clean
        /// humanoid failed DM2a); 0.25 m was not enough either, because on the draft apartment's 3 cm threshold the root stands at 0.05 m and the probe reached 2.12 m. At 0.20 m it tops out at 2.04 m on the bare floor and 2.07 m on the threshold, 3 cm under the lintel.</summary>
        public const float StepOffset = 0.20f;
        public const float SlopeLimitDeg = 45f;
        public const float SkinWidth = 0.02f;

        public const float ShoulderHeight = 1.45f;
        public const float ShoulderHalfWidth = 0.20f;
        public const float UpperArmLength = 0.30f;
        public const float ForearmLength = 0.26f;
        public const float HandLength = 0.18f;
        public const float UpperArmRadius = 0.045f;
        public const float ForearmRadius = 0.04f;
        public const float HandRadius = 0.045f;

        public const float HipHeight = 0.92f;
        public const float HipHalfWidth = 0.10f;
        public const float ThighLength = 0.45f;
        public const float ShinLength = 0.43f;
        public const float FootLength = 0.24f;
        public const float ThighRadius = 0.07f;
        public const float ShinRadius = 0.055f;
        public const float FootRadius = 0.045f;

        /// <summary>The ankle joint's height above the sole's ground level: the hip height less the thigh and the shin.</summary>
        public const float AnkleHeight = HipHeight - ThighLength - ShinLength;

        /// <summary>
        /// The placeholder's navigation radius r_h: its measured swing envelope plus 0.05 m must not
        /// exceed this (HumanoidPlaceholderTests). T9 re-measures it on the admitted avatar and G1b fixes it.
        /// </summary>
        public const float NavigationRadiusM = 0.45f;

        /// <summary>The capsules the swing envelope and DM2b read: forearms and hands (05 §5.2).</summary>
        public static readonly string[] EnvelopeSegments = { "forearm_l", "forearm_r", "hand_l", "hand_r" };

        public static string Limb(string segment) => "limb:" + segment;

        /// <summary>
        /// Builds the placeholder body under <paramref name="root"/> (the robot's GameObject, standing
        /// on its spawn pose) and returns the rig. <paramref name="limbLayer"/> and
        /// <paramref name="robotLayer"/> are template layer indices.
        /// </summary>
        public static HumanoidRig Build(GameObject root, int robotLayer, int limbLayer, Material material, float baseOffset)
        {
            AddController(root, robotLayer, baseOffset);

            var model = new GameObject("model");
            model.transform.SetParent(root.transform, false);
            model.transform.localPosition = new Vector3(0f, baseOffset, 0f);

            // A CharacterController resolves contact by sliding, so its own penetration stays near
            // zero; this kinematic mirror on the Limb layer is what DM2a's depth query reads (05 §11.2).
            var body = Capsule(model.transform, "body", BodyRadius, Height, limbLayer, material);
            body.transform.localPosition = new Vector3(0f, 0.5f * Height, 0f);

            var rig = root.AddComponent<HumanoidRig>();
            rig.model = model.transform;
            rig.body = body.GetComponent<CapsuleCollider>();
            var limbs = new List<CapsuleCollider>();

            var chest = Joint(model.transform, "chest", new Vector3(0f, ShoulderHeight, 0f));
            var pelvis = Joint(model.transform, "pelvis", new Vector3(0f, HipHeight, 0f));
            foreach (int side in new[] { -1, 1 })
            {
                string s = side < 0 ? "l" : "r";
                var shoulder = Joint(chest, "shoulder_" + s, new Vector3(side * ShoulderHalfWidth, 0f, 0f));
                limbs.Add(Segment(shoulder, "upper_arm_" + s, UpperArmLength, UpperArmRadius, limbLayer, material));
                var elbow = Joint(shoulder, "elbow_" + s, new Vector3(0f, -UpperArmLength, 0f));
                limbs.Add(Segment(elbow, "forearm_" + s, ForearmLength, ForearmRadius, limbLayer, material));
                var wrist = Joint(elbow, "wrist_" + s, new Vector3(0f, -ForearmLength, 0f));
                limbs.Add(Segment(wrist, "hand_" + s, HandLength, HandRadius, limbLayer, material));

                var hip = Joint(pelvis, "hip_" + s, new Vector3(side * HipHalfWidth, 0f, 0f));
                limbs.Add(Segment(hip, "thigh_" + s, ThighLength, ThighRadius, limbLayer, material));
                var knee = Joint(hip, "knee_" + s, new Vector3(0f, -ThighLength, 0f));
                limbs.Add(Segment(knee, "shin_" + s, ShinLength, ShinRadius, limbLayer, material));
                var ankle = Joint(knee, "ankle_" + s, new Vector3(0f, -ShinLength, 0f));
                var foot = Segment(ankle, "foot_" + s, FootLength, FootRadius, limbLayer, material);
                // The foot points forward (+z) from the ankle.
                foot.transform.localRotation = Quaternion.Euler(90f, 0f, 0f);
                // The capsule's lowest point is the sole, at the standing ground level (telemetry v2's foot_*_y).
                foot.transform.localPosition = new Vector3(0f, FootRadius - AnkleHeight, 0.5f * FootLength - FootRadius);
                limbs.Add(foot);

                if (side < 0)
                {
                    rig.shoulderL = shoulder;
                    rig.elbowL = elbow;
                    rig.hipL = hip;
                    rig.kneeL = knee;
                }
                else
                {
                    rig.shoulderR = shoulder;
                    rig.elbowR = elbow;
                    rig.hipR = hip;
                    rig.kneeR = knee;
                }
            }
            rig.limbs = limbs.ToArray();
            rig.pelvis = pelvis;
            rig.chest = chest;
            // Limb capsules are kinematic: one kinematic body on the model moves them all.
            var kinematic = model.AddComponent<Rigidbody>();
            kinematic.isKinematic = true;
            kinematic.useGravity = false;
            rig.Pose(0f, 0f, 0f);
            return rig;
        }

        /// <summary>The humanoid's one transform authority: a CharacterController of the template's size on the robot's own layer, lowered or raised by <paramref name="baseOffset"/> (D9).</summary>
        public static CharacterController AddController(GameObject root, int robotLayer, float baseOffset)
        {
            var controller = root.AddComponent<CharacterController>();
            controller.height = Height;
            controller.radius = BodyRadius;
            controller.center = new Vector3(0f, 0.5f * Height + baseOffset, 0f);
            controller.stepOffset = StepOffset;
            controller.slopeLimit = SlopeLimitDeg;
            controller.skinWidth = SkinWidth;
            root.layer = robotLayer;
            return controller;
        }

        private static Transform Joint(Transform parent, string name, Vector3 localPosition)
        {
            var joint = new GameObject("joint:" + name);
            joint.transform.SetParent(parent, false);
            joint.transform.localPosition = localPosition;
            return joint.transform;
        }

        // A capsule hanging down (-y) from its joint, length end to end, on the Limb layer.
        private static CapsuleCollider Segment(Transform joint, string name, float length, float radius, int layer, Material material)
        {
            var go = Capsule(joint, Limb(name), radius, length, layer, material);
            go.transform.localPosition = new Vector3(0f, -0.5f * length, 0f);
            return go.GetComponent<CapsuleCollider>();
        }

        private static GameObject Capsule(Transform parent, string name, float radius, float length, int layer, Material material)
        {
            var go = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            go.name = name;
            go.transform.SetParent(parent, false);
            // The primitive is 1 m wide and 2 m tall at scale 1; its collider follows the scale.
            float height = Mathf.Max(length, 2f * radius);
            go.transform.localScale = new Vector3(2f * radius, 0.5f * height, 2f * radius);
            go.layer = layer;
            if (material != null)
            {
                go.GetComponent<MeshRenderer>().sharedMaterial = material;
            }
            return go;
        }
    }
}
