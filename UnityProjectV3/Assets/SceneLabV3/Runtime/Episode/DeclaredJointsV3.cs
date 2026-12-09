// Joints a scene declares in SceneSpecV3.joints. The builder validates every declaration (only a
// FIXED joint that exists from t = 0 can be built faithfully: the spec carries no axis or anchor and
// no contact or release event to hang a later creation or removal on) and stores them on the scene
// root; the episode runner creates them at t = 0, after the seeded perturbation and the pre-roll,
// before the first task step, and logs a creation row in joint_events.jsonl.
//
// A joint between a rigid body and an articulation uses the same attachment as the grasp
// (FixedJoint.connectedArticulationBody); between two rigid bodies it is FixedJoint.connectedBody.

using System;
using System.Collections.Generic;
using SceneLab.V2.Scene;
using UnityEngine;

namespace SceneLab.V3.Episode
{
    [Serializable]
    public sealed class DeclaredJointV3
    {
        public string joint_id;
        public string kind;
        public string body_a;
        public string body_b;
        public bool connected_articulation_body;
        public bool created_after_contact;
        public bool removed_on_release;
    }

    public sealed class DeclaredJointsV3 : MonoBehaviour
    {
        public List<DeclaredJointV3> joints = new List<DeclaredJointV3>();

        public sealed class Resolved
        {
            public DeclaredJointV3 declaration;
            // The rigid body the FixedJoint component is added to.
            public Rigidbody host;
            // The other side: exactly one of the two is set.
            public ArticulationBody connectedArticulation;
            public Rigidbody connectedRigidbody;
            // Part id of the body a the joint holds the object to, for joint_events.jsonl.
            public string holder;

            public string Method =>
                connectedArticulation != null
                    ? "FixedJoint.connectedArticulationBody"
                    : "FixedJoint.connectedBody";
        }

        public sealed class Created
        {
            public Resolved plan;
            public FixedJoint joint;
        }

        public readonly List<Created> created = new List<Created>();

        // Throws InvalidOperationException (a build error) for anything that cannot be built as declared.
        public static Resolved Resolve(GameObject root, DeclaredJointV3 declaration)
        {
            string id = declaration.joint_id;
            if (declaration.kind != "fixed")
            {
                throw new InvalidOperationException(
                    "joint " + id + ": kind \"" + declaration.kind +
                    "\" cannot be built (the spec carries no axis or anchor); only \"fixed\" is supported");
            }
            if (declaration.created_after_contact)
            {
                throw new InvalidOperationException(
                    "joint " + id + ": created_after_contact is declared, but a declared joint is " +
                    "created at t = 0 and the spec names no contact to wait for");
            }
            if (declaration.removed_on_release)
            {
                throw new InvalidOperationException(
                    "joint " + id + ": removed_on_release is declared, but the spec names no release event");
            }
            GameObject entityA = FindEntity(root, declaration.body_a, id);
            GameObject entityB = FindEntity(root, declaration.body_b, id);
            ArticulationBody articulationA = ArticulationRoot(entityA);
            ArticulationBody articulationB = ArticulationRoot(entityB);
            Rigidbody rigidA = articulationA != null ? null : RigidOf(entityA);
            Rigidbody rigidB = articulationB != null ? null : RigidOf(entityB);
            var plan = new Resolved { declaration = declaration };
            if (articulationA != null && articulationB != null)
            {
                throw new InvalidOperationException(
                    "joint " + id + ": both bodies are articulations; a FixedJoint needs a rigid body on one side");
            }
            if (articulationA != null || articulationB != null)
            {
                plan.host = articulationA != null ? rigidB : rigidA;
                plan.connectedArticulation = articulationA != null ? articulationA : articulationB;
                if (plan.host == null)
                {
                    throw new InvalidOperationException(
                        "joint " + id + ": the non-articulated body " +
                        (articulationA != null ? declaration.body_b : declaration.body_a) +
                        " has no Rigidbody");
                }
            }
            else
            {
                if (rigidA == null || rigidB == null)
                {
                    throw new InvalidOperationException(
                        "joint " + id + ": body " + (rigidA == null ? declaration.body_a : declaration.body_b) +
                        " has no Rigidbody");
                }
                plan.host = rigidB;
                plan.connectedRigidbody = rigidA;
            }
            if (declaration.connected_articulation_body != (plan.connectedArticulation != null))
            {
                throw new InvalidOperationException(
                    "joint " + id + ": connected_articulation_body is " +
                    (declaration.connected_articulation_body ? "true" : "false") +
                    " but " + (plan.connectedArticulation != null ? "one" : "neither") +
                    " of its bodies is an ArticulationBody");
            }
            Component anchorBody = plan.connectedArticulation != null
                ? (Component)plan.connectedArticulation
                : plan.connectedRigidbody;
            ContactPartV3 part = anchorBody.GetComponent<ContactPartV3>();
            plan.holder = part != null ? part.part_id : null;
            return plan;
        }

        // Creates every declared joint at the current poses. Returns the created set (also kept in `created`).
        public List<Created> CreateAll()
        {
            created.Clear();
            foreach (DeclaredJointV3 declaration in joints)
            {
                Resolved plan = Resolve(gameObject, declaration);
                FixedJoint joint = plan.host.gameObject.AddComponent<FixedJoint>();
                if (plan.connectedArticulation != null)
                {
                    joint.connectedArticulationBody = plan.connectedArticulation;
                }
                else
                {
                    joint.connectedBody = plan.connectedRigidbody;
                }
                // Both bodies are at their spawn poses: let Unity derive the anchor from them.
                joint.autoConfigureConnectedAnchor = true;
                joint.anchor = Vector3.zero;
                joint.enablePreprocessing = false;
                joint.enableCollision = true;
                joint.breakForce = float.PositiveInfinity;
                joint.breakTorque = float.PositiveInfinity;
                created.Add(new Created { plan = plan, joint = joint });
            }
            return created;
        }

        private static GameObject FindEntity(GameObject root, string bodyId, string jointId)
        {
            GameObject found = null;
            foreach (SceneEntity entity in root.GetComponentsInChildren<SceneEntity>(true))
            {
                if (entity.entityId != bodyId)
                {
                    continue;
                }
                bool actor = entity.collection == "actors" || entity.collection == "robots";
                if (found == null || actor)
                {
                    found = entity.gameObject;
                }
            }
            if (found == null)
            {
                throw new InvalidOperationException(
                    "joint " + jointId + ": no built body named " + bodyId);
            }
            return found;
        }

        private static ArticulationBody ArticulationRoot(GameObject entity)
        {
            foreach (ArticulationBody body in entity.GetComponentsInChildren<ArticulationBody>(true))
            {
                if (body.isRoot)
                {
                    return body;
                }
            }
            return null;
        }

        private static Rigidbody RigidOf(GameObject entity)
        {
            Rigidbody body = entity.GetComponent<Rigidbody>();
            return body != null ? body : entity.GetComponentInChildren<Rigidbody>(true);
        }
    }
}
